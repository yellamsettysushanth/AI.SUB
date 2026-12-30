import { useReducedMotion } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";

const WORDS = "Every sentence you write already has a voice waiting inside it.".split(" ");

/** The idea of the product in one line: letters on top, the sound they become underneath. */
export function SpeechLine() {
  const still = useReducedMotion(), box = useRef<HTMLDivElement>(null), [at, setAt] = useState(4);
  const letters = useMemo(() => WORDS.map((word) => [...word].map((ch, i) => {
    const code = ch.toLowerCase().charCodeAt(0), vowel = "aeiouy".includes(ch.toLowerCase());
    return [0, 1].map((k) => Math.min(1, (vowel ? 0.62 : 0.2) + (((code * (k + 3) + i * 17) % 11) / 11) * 0.38) * (/[a-z]/i.test(ch) ? 1 : 0.12));
  })), []);
  useEffect(() => {
    if (still) return;
    let timer = 0, visible = true, now = 0;
    const watch = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    if (box.current) watch.observe(box.current);
    const step = () => {
      if (visible) { now = now >= WORDS.length + 2 ? 0 : now + 1; setAt(now); }
      timer = window.setTimeout(step, now > WORDS.length ? 900 : 150 + (WORDS[now - 1]?.length ?? 3) * 52);
    };
    timer = window.setTimeout(step, 700);
    return () => { clearTimeout(timer); watch.disconnect(); };
  }, [still]);
  return (
    <div ref={box} aria-hidden="true" className="flex flex-wrap items-end gap-x-[1.1vw] gap-y-6 text-[clamp(21px,2.45vw,38px)] leading-none tracking-tight">
      {WORDS.map((word, i) => {
        const spoken = i < at, now = i === at - 1;
        return (
          <span key={i} className="grid gap-[0.55em]">
            <span className={`transition-colors duration-200 ${now ? "text-ink" : spoken ? "text-muted" : "text-line-strong"}`}>{word}</span>
            <span className="flex h-[2.6em] items-center justify-between gap-[0.05em]">
              {letters[i].flat().map((h, k) => <span key={k} style={{ height: `${h * 100}%` }} className={`w-[0.09em] rounded-full transition-colors duration-200 ${now ? "bg-accent" : spoken ? "bg-muted" : "bg-line-strong"}`} />)}
            </span>
          </span>
        );
      })}
    </div>
  );
}
