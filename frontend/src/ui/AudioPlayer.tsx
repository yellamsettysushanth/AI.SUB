import { Pause, Play, Volume2, VolumeX } from "lucide-react";
import type * as React from "react";
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { clock } from "../lib/format";

const COUNT = 120;

/** Plays a recording. The waveform is measured from the sound itself. */
export function AudioPlayer({ src, duration, children }: { src: string; duration: number; children?: ReactNode }) {
  const audio = useRef<HTMLAudioElement>(null), track = useRef<HTMLDivElement>(null);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [time, setTime] = useState(0), [playing, setPlaying] = useState(false), [failed, setFailed] = useState(false);
  const [volume, setVolume] = useState(1), [muted, setMuted] = useState(false);

  useEffect(() => {
    const stop = new AbortController();
    setPeaks(null); setTime(0); setPlaying(false); setFailed(false);
    (async () => {
      const data = await (await fetch(src, { signal: stop.signal })).arrayBuffer();
      const sound = await new OfflineAudioContext(1, 1, 22050).decodeAudioData(data);
      const samples = sound.getChannelData(0), size = Math.max(1, Math.floor(samples.length / COUNT));
      const raw = Array.from({ length: COUNT }, (_, i) => {
        let most = 0;
        for (let k = i * size; k < (i + 1) * size && k < samples.length; k += 8) most = Math.max(most, Math.abs(samples[k]));
        return most;
      });
      const top = Math.max(...raw, 0.01);
      if (!stop.signal.aborted) setPeaks(raw.map((p) => p / top));
    })().catch(() => { /* the player also works without the waveform */ });
    return () => stop.abort();
  }, [src]);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => { setTime(audio.current?.currentTime ?? 0); frame = requestAnimationFrame(tick); };
    tick();
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  const goTo = (t: number) => { if (audio.current) { audio.current.currentTime = Math.min(duration, Math.max(0, t)); setTime(audio.current.currentTime); } };
  const seek = (e: PointerEvent) => { const box = track.current!.getBoundingClientRect(); goTo(((e.clientX - box.left) / box.width) * duration); };
  const keys = (e: KeyboardEvent) => {
    const step = { ArrowLeft: -2, ArrowRight: 2 }[e.key];
    if (step) { e.preventDefault(); goTo(time + step); }
  };
  const toggle = () => { const a = audio.current!; if (a.paused) a.play().catch(() => setFailed(true)); else a.pause(); };
  const Speaker = muted || volume === 0 ? VolumeX : Volume2;

  return (
    <div className="grid gap-4">
      <audio ref={audio} src={src} preload="metadata" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setTime(duration)} onError={() => setFailed(true)} />
      <div className="flex items-center gap-4 sm:gap-5">
        <button type="button" onClick={toggle} aria-label={playing ? "Pause" : "Play"} className="grid size-13 shrink-0 place-items-center rounded-full bg-ink text-bg transition-transform active:scale-95">
          {playing ? <Pause size={20} fill="currentColor" /> : <Play size={20} fill="currentColor" className="translate-x-px" />}
        </button>
        <div ref={track} role="slider" tabIndex={0} aria-label="Position" aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(time)} aria-valuetext={`${clock(time)} of ${clock(duration)}`}
          onKeyDown={keys} onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); seek(e); }} onPointerMove={(e) => { if (e.buttons) seek(e); }}
          className="flex h-14 min-w-0 flex-1 cursor-pointer touch-none items-center gap-px rounded sm:gap-0.5">
          {(peaks ?? Array.from({ length: COUNT }, () => 0.04)).map((p, i) => (
            <span key={i} style={{ height: `${Math.max(4, p * 100)}%` }} className={`min-w-0 flex-1 rounded-full ${i / COUNT < time / duration ? "bg-ink" : "bg-line-strong"}`} />
          ))}
        </div>
      </div>
      {failed && <p role="alert" className="text-bad">This recording can't be played. Reload the page and try again.</p>}
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <span className="num text-muted">{clock(time)} / {clock(duration)}</span>
        <span className="flex items-center gap-1">
          <button type="button" className="icon-btn" aria-label={muted ? "Sound on" : "Sound off"} onClick={() => { audio.current!.muted = !muted; setMuted(!muted); }}><Speaker size={18} /></button>
          <input type="range" min={0} max={1} step={0.05} value={muted ? 0 : volume} aria-label="Volume" className="w-20" style={{ "--fill": `${(muted ? 0 : volume) * 100}%` } as React.CSSProperties}
            onChange={(e) => { const v = Number(e.target.value); audio.current!.volume = v; audio.current!.muted = false; setMuted(false); setVolume(v); }} />
        </span>
        <span className="ml-auto flex flex-wrap items-center gap-2">{children}</span>
      </div>
    </div>
  );
}
