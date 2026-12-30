import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "../studio/util.js";

type Value = { playing: string | null; loading: string | null; toggle: (voice: string) => void; stop: () => void };
const Context = createContext<Value | null>(null);
export const usePreview = () => useContext(Context)!;

/** Plays the sample of one voice at a time. */
export function PreviewProvider({ children }: { children: ReactNode }) {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const stop = useCallback(() => { audio.current?.pause(); setPlaying(null); setLoading(null); }, []);
  const toggle = useCallback(async (voice: string) => {
    if (playing === voice || loading === voice) return stop();
    audio.current?.pause();
    setPlaying(null);
    setLoading(voice);
    const element = new Audio();
    audio.current = element;
    const mine = () => audio.current === element;
    try {
      const response = await fetch(`/api/voices/${voice}/preview`);
      if (!response.ok) throw new Error((await response.json().catch(() => null))?.error?.message);
      const url = URL.createObjectURL(await response.blob());
      element.src = url;
      element.onended = () => { URL.revokeObjectURL(url); if (mine()) setPlaying(null); };
      if (!mine()) return;
      await element.play();
      if (mine()) setPlaying(voice);
    } catch (err) {
      if (mine() && (err as Error).name !== "AbortError") toast((err as Error).message || "The preview can't be played right now.", "error");
    } finally { if (mine()) setLoading(null); }
  }, [playing, loading, stop]);
  useEffect(() => () => audio.current?.pause(), []);
  return <Context value={{ playing, loading, toggle, stop }}>{children}</Context>;
}
