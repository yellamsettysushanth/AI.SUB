import { useMemo } from "react";

/** A fixed pattern for each voice, so you recognise it at a glance. It is a drawing, not a measurement. */
export function VoicePrint({ id, className = "", count = 28 }: { id: string; className?: string; count?: number }) {
  const bars = useMemo(() => {
    let seed = [...id].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
    const next = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 2 ** 32);
    const beat = 3 + Math.floor(next() * 5), depth = 0.35 + next() * 0.45;
    return Array.from({ length: count }, (_, i) => {
      const envelope = Math.sin((Math.PI * (i + 0.5)) / count) ** 0.6;
      return Math.max(0.08, envelope * (1 - depth + depth * Math.abs(Math.sin((i * Math.PI) / beat))) * (0.6 + next() * 0.4));
    });
  }, [id, count]);
  return (
    <svg viewBox={`0 0 ${count * 4} 32`} preserveAspectRatio="none" className={className} aria-hidden="true">
      {bars.map((h, i) => <rect key={i} x={i * 4 + 1} y={16 - h * 16} width="2" height={h * 32} rx="1" fill="currentColor" />)}
    </svg>
  );
}
