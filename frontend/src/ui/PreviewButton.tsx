import { LoaderCircle, Pause, Play } from "lucide-react";
import { usePreview } from "../lib/preview";
import type { Voice } from "../lib/api";

export function PreviewButton({ voice, label = false }: { voice: Voice; label?: boolean }) {
  const { playing, loading, toggle } = usePreview();
  const on = playing === voice.id, busy = loading === voice.id;
  const Icon = busy ? LoaderCircle : on ? Pause : Play;
  const text = on ? "Stop" : "Listen";
  return (
    <button type="button" disabled={!voice.ready} title={voice.ready ? undefined : "This voice isn't set up yet"} aria-label={`${text}: ${voice.name}`}
      onClick={(e) => { e.preventDefault(); e.stopPropagation(); toggle(voice.id); }}
      className={label ? "btn" : "grid size-10 shrink-0 place-items-center rounded-full border border-line-strong transition-colors hover:border-ink disabled:hover:border-line-strong"}>
      <Icon size={16} fill={busy ? "none" : "currentColor"} className={busy ? "animate-spin" : ""} />{label && text}
    </button>
  );
}
