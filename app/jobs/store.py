"""Keeps every job in memory and on disk (one folder with a job.json per job)."""
import copy
import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

ACTIVE = ("queued", "processing")
EXPORT_ACTIVE = ("queued", "rendering")
_HIDDEN = ("owner", "source", "fingerprint")


def write_json(path: Path, data) -> None:
    """Write to a temporary file first, so a crash never leaves a half-written file."""
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: another thread is reading the file right now
            if attempt == 4:
                raise
            time.sleep(0.05)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


class JobStore:
    def __init__(self, jobs_dir: Path):
        self.jobs_dir = Path(jobs_dir)
        self._jobs: dict[str, dict] = {}
        self.changed = threading.Condition(threading.RLock())
        self._load()

    # ---------- startup ----------
    def _load(self):
        for folder in self.jobs_dir.iterdir():
            job = read_json(folder / "job.json") if folder.is_dir() else None
            if not job or job.get("id") != folder.name:
                continue
            if job["state"] in ACTIVE:
                job.update(state="failed", progress=None, error={
                    "code": "interrupted",
                    "message": "The app was closed while this video was being processed. Start it again to continue.",
                })
            if job["export"]["state"] in EXPORT_ACTIVE:
                job["export"].update(state="failed", progress=None, error={
                    "code": "interrupted",
                    "message": "The app was closed during the export. Export the video again.",
                })
            self._jobs[job["id"]] = job
            self._save(job)

    # ---------- basic operations ----------
    def dir(self, job_id: str) -> Path:
        return self.jobs_dir / job_id

    def create(self, **fields) -> dict:
        now = time.time()
        job = {
            "id": uuid.uuid4().hex, "version": 1, "created": now, "updated": now,
            "state": "uploading", "stage": "upload", "progress": 0.0, "message": "", "error": None,
            "media": None, "options": {}, "result": None,
            "export": {"state": "none", "progress": None, "message": "", "error": None},
            **fields,
        }
        self.dir(job["id"]).mkdir(parents=True)
        with self.changed:
            self._jobs[job["id"]] = job
            self._save(job)
        return copy.deepcopy(job)

    def get(self, job_id: str):
        with self.changed:
            job = self._jobs.get(job_id)
            return copy.deepcopy(job) if job else None

    def list(self, owner: str | None = None) -> list[dict]:
        with self.changed:
            jobs = [copy.deepcopy(j) for j in self._jobs.values() if owner in (None, j["owner"])]
        return sorted(jobs, key=lambda j: j["updated"], reverse=True)

    def update(self, job_id: str, export: dict | None = None, save: bool = True, **fields):
        """Change a job and wake everyone who is watching it. Ignored if the job was deleted."""
        with self.changed:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            job.update(fields)
            if export:
                job["export"].update(export)
            job["version"] += 1
            job["updated"] = time.time()
            if save:
                self._save(job)
            self.changed.notify_all()
            return copy.deepcopy(job)

    def claim(self, job_id: str, allowed: tuple, export: bool = False, **fields):
        """Move a job to a new state only if it is in an allowed one. This stops double starts."""
        with self.changed:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            current = job["export"]["state"] if export else job["state"]
            if current not in allowed:
                return None
            return self.update(job_id, export=fields) if export else self.update(job_id, **fields)

    def remove(self, job_id: str):
        with self.changed:
            self._jobs.pop(job_id, None)
            self.changed.notify_all()
        try:
            (self.dir(job_id) / "job.json").unlink(missing_ok=True)
        except OSError:
            log.warning("Could not remove job.json for %s yet", job_id)

    def wait_for_change(self, job_id: str, version: int, timeout: float):
        with self.changed:
            self.changed.wait_for(
                lambda: job_id not in self._jobs or self._jobs[job_id]["version"] != version, timeout
            )
            return self.get(job_id)

    def _save(self, job: dict):
        try:
            write_json(self.dir(job["id"]) / "job.json", job)
        except OSError:
            log.warning("Could not save job %s", job["id"], exc_info=True)

    # ---------- what the browser may see ----------
    @staticmethod
    def public(job: dict) -> dict:
        view = {k: v for k, v in job.items() if k not in _HIDDEN}
        view["export"] = {k: v for k, v in job["export"].items() if k != "key"}
        return view
