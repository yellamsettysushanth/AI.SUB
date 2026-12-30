"""Deletes projects on request and removes old ones automatically."""
import logging
import shutil
import threading
import time

from .store import ACTIVE, EXPORT_ACTIVE

log = logging.getLogger(__name__)


class Cleaner:
    def __init__(self, store, manager, retention_hours: int):
        self.store, self.manager = store, manager
        self.retention = retention_hours * 3600
        self._stop = threading.Event()

    def start(self):
        threading.Thread(target=self._loop, name="cleanup", daemon=True).start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while True:
            try:
                self.sweep()
            except Exception:
                log.exception("Cleanup failed")
            if self._stop.wait(900):
                return

    def sweep(self):
        now = time.time()
        for job in self.store.list():
            busy = job["state"] in ACTIVE or job["export"]["state"] in EXPORT_ACTIVE
            if not busy and now - job["updated"] > self.retention:
                log.info("Removing expired project %s", job["id"])
                self.delete(job["id"])
        # Folders without a job are leftovers from a delete that Windows blocked earlier.
        for folder in self.store.jobs_dir.iterdir():
            if folder.is_dir() and self.store.get(folder.name) is None and now - folder.stat().st_mtime > 60:
                shutil.rmtree(folder, ignore_errors=True)

    def delete(self, job_id: str):
        """The project disappears at once. Its files go as soon as nothing is using them."""
        self.manager.cancel("process", job_id)
        self.manager.cancel("export", job_id)
        self.store.remove(job_id)
        threading.Thread(target=self._remove_files, args=(job_id,), daemon=True).start()

    def _remove_files(self, job_id: str):
        self.manager.wait(job_id, timeout=120)
        folder = self.store.dir(job_id)
        for _ in range(10):
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                return
            time.sleep(1)
        log.warning("Files of deleted project %s are still in use. They will be removed later.", job_id)
