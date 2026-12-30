"""The complete workflow: upload -> audio -> speech -> subtitles -> preview, and later the export."""
import hashlib
import json
import logging
import shutil
import threading
import time
import uuid
from pathlib import Path

from .errors import AppError
from .jobs.cleanup import Cleaner
from .jobs.manager import JobManager
from .jobs.store import ACTIVE, EXPORT_ACTIVE, JobStore, read_json, write_json
from .media import audio, ffmpeg, preview
from .media.probe import MediaInfo, check_signature, probe
from .rendering.render import render
from .subtitles.segmenter import build
from .subtitles.style import default_for
from .transcription import speech
from .transcription.engine import Engine

log = logging.getLogger(__name__)
MB = 1024 * 1024


class Services:
    """Everything the routes need, created once per app."""

    def __init__(self, config):
        self.config = config
        ffmpeg.configure(config.FFMPEG_PATH)
        self.store = JobStore(config.JOBS_DIR)
        self.manager = JobManager(config.TRANSCRIBE_WORKERS, config.EXPORT_WORKERS)
        self.engine = Engine(config)
        self.cleaner = Cleaner(self.store, self.manager, config.JOB_RETENTION_HOURS)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def lock(self, job_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(job_id, threading.Lock())

    def require_space(self, needed: int):
        free = shutil.disk_usage(self.config.JOBS_DIR).free
        if free < needed + self.config.MIN_FREE_DISK_MB * MB:
            raise AppError("disk_full", "There is not enough free disk space for this video. Free up some space and try again.", 507)

    # ---------- progress that is saved rarely but shown often ----------
    def _progress(self, job_id: str, export: bool = False):
        last = [0.0, -1.0]

        def report(value: float):
            now = time.monotonic()
            if value < 1 and (now - last[0] < 0.2 or abs(value - last[1]) < 0.002):
                return
            last[0], last[1] = now, value
            fields = {"progress": round(value, 4)}
            self.store.update(job_id, save=False, **({"export": fields} if export else fields))
        return report

    # ---------- after the last piece of an upload ----------
    def finish_upload(self, job: dict) -> dict:
        folder = self.store.dir(job["id"])
        source = folder / job["source"]
        try:
            check_signature(source)
            info = probe(source)
            if not info.has_audio:
                raise AppError("no_audio", "This video has no sound, so there is nothing to transcribe.", 422)
        except AppError:
            self.cleaner.delete(job["id"])
            raise
        write_json(folder / "media.json", info.__dict__)
        return self.store.update(job["id"], state="uploaded", stage="upload", progress=1.0,
                                 message="Upload complete", media=info.public())

    def info(self, job_id: str) -> MediaInfo:
        saved = read_json(self.store.dir(job_id) / "media.json")
        if "has_duration" in saved:                          # projects made before this name changed
            saved["clean_timeline"] = saved.pop("has_duration")
        return MediaInfo(**saved)

    # ---------- transcription ----------
    def start_transcription(self, job: dict, options: dict) -> dict:
        ffmpeg.require("ffmpeg")
        claimed = self.store.claim(job["id"], ("uploaded", "ready", "failed", "cancelled"), state="queued", stage="extract",
                                   progress=None, message="Waiting to start", error=None, options=options)
        if claimed is None:
            raise AppError("busy", "This video is already being processed.", 409)
        job_id = job["id"]
        self.manager.submit(
            "process", job_id, lambda token: self._process(job_id, options, token),
            lambda: self._cancelled(job_id),
            lambda code, message: self.store.update(job_id, state="failed", progress=None, error={"code": code, "message": message}),
        )
        return claimed

    def _cancelled(self, job_id: str):
        """A project that already had subtitles keeps them when a second run is cancelled."""
        job = self.store.get(job_id)
        if job and job["result"]:
            self.store.update(job_id, state="ready", stage="edit", progress=1.0, message="Cancelled")
        else:
            self.store.update(job_id, state="cancelled", progress=None, message="Cancelled")

    def _process(self, job_id: str, options: dict, token):
        folder, info = self.store.dir(job_id), self.info(job_id)
        job = self.store.get(job_id)
        if job is None:
            return
        source, wav = folder / job["source"], folder / "audio.wav"

        def stage(name, message, progress=0.0):
            token.check()
            self.store.update(job_id, state="processing", stage=name, message=message, progress=progress)

        def status(message):
            self.store.update(job_id, save=False, message=message)

        # The same video with the same options always gives the same result, so reuse it.
        key = hashlib.sha256(json.dumps([options, self.config.WHISPER_MODEL], sort_keys=True).encode()).hexdigest()
        cached = read_json(folder / "transcript.json")
        try:
            if cached and cached["key"] == key:
                result = cached
            else:
                stage("extract", "Taking the sound out of the video")
                self.require_space(int(info.duration * 32000))
                audio.extract(source, wav, info, options["normalize"], options["denoise"], token, self._progress(job_id))

                stage("analyze", "Finding where people speak")
                regions, peaks = speech.analyze(wav, token, self._progress(job_id))
                if not regions:                             # try again for very quiet or sung speech
                    regions, peaks = speech.analyze(wav, token, self._progress(job_id), threshold=0.2)
                write_json(folder / "peaks.json", {"rate": speech.PEAKS_PER_SECOND, "peaks": peaks})

                stage("transcribe", "Getting the speech model ready", None)
                segments, plan = [], None
                if regions:
                    segments, plan = self.engine.transcribe(
                        wav, speech.plan_chunks(regions, peaks), options["quality"], options["hotwords"], token,
                        status, self._progress(job_id))
                result = {
                    "key": key, "segments": build(segments, regions, info.width, info.height, info.duration),
                    "model": Path(plan.model).name if plan else None, "device": plan.device if plan else None,
                }
                write_json(folder / "transcript.json", result)
        finally:
            wav.unlink(missing_ok=True)

        stage("preview", "Preparing the video for the editor")
        name = preview.make(source, folder, info, token, self._progress(job_id))
        try:
            preview.thumbnail(source, folder, info, token)
        except AppError:
            log.warning("No thumbnail for %s", job_id)

        old = read_json(folder / "subtitles.json") or {}
        write_json(folder / "subtitles.json", {"segments": result["segments"], "revision": uuid.uuid4().hex,
                                               "style": old.get("style") or default_for(info.width, info.height)})
        count = len(result["segments"])
        self.store.update(
            job_id, state="ready", stage="edit", progress=1.0,
            message=f"{count} subtitles ready" if count else "No speech was found in this video. You can still add subtitles yourself.",
            result={"segments": count, "review": sum(bool(s["review"]) for s in result["segments"]),
                    "model": result["model"], "device": result["device"], "preview": name})

    # ---------- export ----------
    @staticmethod
    def export_key(saved: dict, quality: str) -> str:
        """Identifies one exact combination of subtitles, style and quality."""
        plain = [[s["start"], s["end"], s["text"]] for s in saved["segments"] if s["text"].strip()]
        look = {k: v for k, v in saved["style"].items() if k != "preset"}
        return hashlib.sha256(json.dumps([plain, look, quality], sort_keys=True).encode()).hexdigest()

    def start_export(self, job: dict, quality: str) -> dict:
        ffmpeg.require("ffmpeg")
        folder, job_id = self.store.dir(job["id"]), job["id"]
        saved = read_json(folder / "subtitles.json") or {}
        segments = [s for s in saved.get("segments", []) if s["text"].strip()]
        if not segments:
            raise AppError("no_subtitles", "There are no subtitles to export yet. Add at least one.", 422)
        key = self.export_key(saved, quality)
        if job["export"]["state"] == "done" and job["export"].get("key") == key and (folder / "export.mp4").exists():
            return self.store.update(job_id, export={"stale": False})   # nothing changed since the last export
        self.require_space(int((folder / job["source"]).stat().st_size * 1.5))
        claimed = self.store.claim(job_id, ("none", "done", "failed", "cancelled"), export=True, state="queued",
                                   progress=None, message="Waiting to start", error=None, quality=quality, key=key)
        if claimed is None:
            raise AppError("busy", "This video is already being exported.", 409)

        def work(token):
            self.store.update(job_id, export={"state": "rendering", "progress": 0.0, "message": "Drawing the subtitles into the video"})
            result = render(folder / job["source"], self.info(job_id), segments, saved["style"], quality,
                            self.config.VIDEO_ENCODER, folder / "render", folder / "export.mp4", token, self._progress(job_id, export=True))
            now = read_json(folder / "subtitles.json") or saved      # edits made while exporting
            self.store.update(job_id, export={"state": "done", "progress": 1.0, "message": "Download ready",
                                              "stale": self.export_key(now, quality) != key, **result})

        self.manager.submit(
            "export", job_id, work,
            lambda: self.store.update(job_id, export={"state": "cancelled", "progress": None, "message": "Export cancelled"}),
            lambda code, message: self.store.update(job_id, export={"state": "failed", "progress": None, "error": {"code": code, "message": message}}),
        )
        return claimed

    def cancel(self, job: dict) -> dict:
        kinds = [k for k, busy in (("process", job["state"] in ACTIVE), ("export", job["export"]["state"] in EXPORT_ACTIVE)) if busy]
        if not kinds:
            raise AppError("not_running", "Nothing is running for this project.", 409)
        for kind in kinds:
            self.manager.cancel(kind, job["id"])
            if kind == "process":
                self.store.update(job["id"], save=False, message="Cancelling")
            else:
                self.store.update(job["id"], save=False, export={"message": "Cancelling"})
        return self.store.get(job["id"]) or job
