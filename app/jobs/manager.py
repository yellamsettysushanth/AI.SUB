"""Runs long jobs on background threads so web requests are never blocked."""
import logging
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

from ..errors import AppError, Cancelled

log = logging.getLogger(__name__)


class CancelToken:
    """Shared by a job and its FFmpeg processes. Cancelling stops both at once."""

    def __init__(self):
        self._event = threading.Event()
        self._procs: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def check(self):
        if self._event.is_set():
            raise Cancelled()

    def attach(self, proc: subprocess.Popen):
        with self._lock:
            self._procs.add(proc)
        if self.cancelled:
            self._kill(proc)

    def detach(self, proc: subprocess.Popen):
        with self._lock:
            self._procs.discard(proc)

    def cancel(self):
        self._event.set()
        with self._lock:
            procs = list(self._procs)
        for proc in procs:
            self._kill(proc)

    @staticmethod
    def _kill(proc):
        try:
            proc.kill()
        except OSError:
            pass


class JobManager:
    def __init__(self, transcribe_workers: int = 1, export_workers: int = 1):
        self._pools = {
            "process": ThreadPoolExecutor(transcribe_workers, thread_name_prefix="transcribe"),
            "export": ThreadPoolExecutor(export_workers, thread_name_prefix="export"),
        }
        self._running: dict[tuple, tuple] = {}
        self._lock = threading.Lock()

    def submit(self, kind: str, job_id: str, work, on_cancel, on_error):
        """Queue `work(token)`. The two callbacks record how it ended if it didn't succeed."""
        token = CancelToken()
        key = (kind, job_id)

        def run():
            try:
                token.check()
                work(token)
            except Cancelled:
                on_cancel()
            except AppError as err:
                # A killed FFmpeg process looks like a failure, so check for a cancel first.
                on_cancel() if token.cancelled else on_error(err.code, err.message)
            except Exception:
                if token.cancelled:
                    on_cancel()
                else:
                    log.exception("Job %s (%s) failed", job_id, kind)
                    on_error("unexpected", "Something unexpected went wrong. Check the app window for details.")
            finally:
                with self._lock:
                    if self._running.get(key, (None,))[0] is token:
                        del self._running[key]

        # Register while holding the lock, so a very quick job can't finish before it's registered.
        with self._lock:
            future = self._pools[kind].submit(run)
            self._running[key] = (token, future, on_cancel)

    def cancel(self, kind: str, job_id: str) -> bool:
        with self._lock:
            entry = self._running.get((kind, job_id))
        if not entry:
            return False
        token, future, on_cancel = entry
        token.cancel()
        if future.cancel():                              # it was still waiting in line
            with self._lock:
                self._running.pop((kind, job_id), None)
            on_cancel()
        return True

    def wait(self, job_id: str, timeout: float):
        """Wait for a cancelled job to let go of its files."""
        for kind in self._pools:
            with self._lock:
                entry = self._running.get((kind, job_id))
            if entry:
                try:
                    entry[1].result(timeout=timeout)
                except Exception:
                    pass

    def shutdown(self):
        with self._lock:
            entries = list(self._running.values())
        for token, *_ in entries:
            token.cancel()
        for pool in self._pools.values():
            pool.shutdown(wait=False, cancel_futures=True)
