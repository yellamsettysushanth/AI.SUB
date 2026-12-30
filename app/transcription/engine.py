"""Runs Faster-Whisper with accuracy-focused settings."""
import logging
import threading
from dataclasses import dataclass, field

import numpy as np

from ..errors import AppError
from ..media import audio
from . import models
from .hardware import Plan, make_plan

log = logging.getLogger(__name__)


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float           # the model's own probability for this word


@dataclass
class Segment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float
    words: list[Word] = field(default_factory=list)


class Engine:
    """Keeps one model in memory, because loading it takes longer than many transcriptions."""

    def __init__(self, config):
        self.config = config
        self._lock = threading.Lock()
        self._model = None
        self._plan: Plan | None = None
        self._gpu_broken = False

    def _load(self, quality: str, on_status) -> Plan:
        from faster_whisper import WhisperModel
        plan = make_plan(quality, self.config, force_cpu=self._gpu_broken)
        if self._model is not None and self._plan == plan:
            return plan
        self._model = None
        path = models.ensure(plan.model, self.config.MODELS_DIR, on_status)
        on_status(f"Loading the speech model on the {'graphics card' if plan.device == 'cuda' else 'processor'}")
        try:
            model = WhisperModel(path, device=plan.device, compute_type=plan.compute_type, cpu_threads=plan.cpu_threads)
            # Missing CUDA files only show up on first use, so test with one second of silence.
            list(model.transcribe(np.zeros(audio.RATE, np.float32), language="en", beam_size=1)[0])
        except Exception as err:
            if plan.device == "cuda":
                log.warning("The GPU can't be used, switching to the CPU: %s", err)
                self._gpu_broken = True
                return self._load(quality, on_status)
            log.exception("The speech model could not be loaded")
            if isinstance(err, MemoryError) or "alloc" in str(err).lower():
                raise AppError("out_of_memory", "There is not enough memory for this model. Choose the Fast setting.", 500)
            raise AppError("model_load", "The speech model could not be loaded. Delete the models folder and try again.", 500)
        self._model, self._plan = model, plan
        log.info("Using %s on %s (%s)", plan.model, plan.device, plan.compute_type)
        return plan

    def transcribe(self, path, chunks, quality, hotwords, token, on_status, on_progress) -> tuple[list[Segment], Plan]:
        """Transcribe every chunk. Progress counts the seconds of speech that are really finished."""
        with self._lock:
            token.check()
            plan = self._load(quality, on_status)
            on_status("Writing down what is said")
            total = sum(end - start for start, end in chunks) or 1.0
            done, results, index = 0.0, [], 0
            while index < len(chunks):
                start, end = chunks[index]
                token.check()
                try:
                    part = []
                    for segment in self._chunk(audio.read(path, start, end), start, hotwords):
                        token.check()
                        part.append(segment)
                        on_progress(min(1.0, (done + min(end, segment.end) - start) / total))
                except RuntimeError as err:
                    if plan.device != "cuda":
                        raise
                    log.warning("The GPU stopped working (%s). Continuing on the CPU.", err)
                    self._gpu_broken, self._model = True, None
                    plan = self._load(quality, on_status)
                    continue                                 # do this chunk again on the CPU
                results.extend(part)
                done += end - start
                index += 1
                on_progress(min(1.0, done / total))
            return results, plan

    def _chunk(self, samples, offset, hotwords):
        segments, _ = self._model.transcribe(
            samples,
            language="en",
            task="transcribe",
            beam_size=5,
            best_of=5,
            temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],     # only used when the first try looks bad
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
            no_speech_threshold=0.6,
            condition_on_previous_text=False,               # stops one mistake from repeating
            word_timestamps=True,
            hallucination_silence_threshold=2.0,
            hotwords=hotwords or None,
            vad_filter=True,
            vad_parameters={"threshold": 0.4, "min_speech_duration_ms": 120,
                            "min_silence_duration_ms": 600, "speech_pad_ms": 300},
        )
        for s in segments:
            words = [Word(w.word, float(w.start) + offset, float(w.end) + offset, float(w.probability)) for w in s.words or []]
            yield Segment(s.start + offset, s.end + offset, s.text.strip(), float(s.avg_logprob),
                          float(s.no_speech_prob), float(s.compression_ratio), words)
