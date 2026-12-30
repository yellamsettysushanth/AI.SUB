import { CircleAlert } from "lucide-react";
import type * as React from "react";
import { useEffect, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { number } from "../lib/format";
import { useSession } from "../lib/session";
import type { Usage } from "../lib/api";

export function Problem({ children }: { children: ReactNode }) {
  return <div role="alert" className="notice error"><CircleAlert size={20} className="mt-0.5 shrink-0 text-bad" /><div>{children}</div></div>;
}

export function Field({ label, hint, ...input }: { label: string; hint?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  const id = input.id ?? `f-${input.name}`;
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="font-medium">{label}</label>
      <input className="field-text" aria-describedby={hint ? `${id}-hint` : undefined} {...input} id={id} />
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}

/** Runs an action once at a time and keeps its error message. */
export function useAction<A extends unknown[]>(action: (...args: A) => Promise<void>) {
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  async function run(...args: A) {
    if (busy) return;
    setBusy(true); setError("");
    try { await action(...args); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  return { run, busy, error, setError };
}

export function formValues(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
}

/** Loads something when the page opens. `reload` fetches it again. */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | null>(null), [error, setError] = useState(""), [turn, setTurn] = useState(0);
  useEffect(() => {
    let current = true;
    load().then((d) => { if (current) { setData(d); setError(""); } }).catch((err) => current && setError(err.message));
    return () => { current = false; };
  }, [key, turn]);
  return { data, error, setData, reload: () => setTurn((t) => t + 1) };
}

export function Slider({ label, low, high, value, min, max, step = 0.05, onChange, locked, show }: {
  label: string; low: string; high: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; locked?: boolean; show?: (v: number) => string;
}) {
  const fill = `${((value - min) / (max - min)) * 100}%`;
  return (
    <div className="grid gap-1">
      <div className="flex justify-between"><label htmlFor={`s-${label}`} className="font-medium">{label}</label>
        {locked ? <Link to="/app/billing" className="text-sm text-accent-soft underline underline-offset-4">Premium</Link> : <output className="num text-muted">{show ? show(value) : `${Math.round(value * 100)}%`}</output>}</div>
      <input id={`s-${label}`} type="range" min={min} max={max} step={step} value={value} disabled={locked} onChange={(e) => onChange(Number(e.target.value))} style={{ "--fill": fill } as CSSProperties} className="w-full disabled:cursor-default disabled:opacity-40" />
      <div className="flex justify-between text-sm text-muted"><span>{low}</span><span>{high}</span></div>
    </div>
  );
}

export function Meter({ usage }: { usage: Usage }) {
  const share = usage.limit ? Math.min(1, usage.used / usage.limit) : 1;
  return (
    <div className="grid gap-2">
      <div className="h-1.5 overflow-hidden rounded-full bg-raised" role="meter" aria-label="Characters used" aria-valuemin={0} aria-valuemax={usage.limit} aria-valuenow={usage.used}>
        <div className={`h-full rounded-full ${share > 0.9 ? "bg-warn" : "bg-ink"}`} style={{ width: `${share * 100}%` }} />
      </div>
      <p className="num text-sm text-muted"><span className="text-ink">{number(usage.remaining)}</span> of {number(usage.limit)} characters left</p>
    </div>
  );
}

/** Shown instead of a feature whose keys are missing. Names of settings only appear on the owner's own computer. */
export function NotSetUp({ part, title }: { part: "accounts" | "voice" | "payments"; title: string }) {
  const { session } = useSession();
  const names = session.missing?.[part];
  return (
    <div className="card grid max-w-xl gap-3">
      <h2>{title}</h2>
      {names?.length ? (<>
        <p className="text-muted">Add these lines to the <code>.env</code> file, then restart the app. README.md explains where to find each value.</p>
        <ul className="grid gap-1 rounded-lg border border-line bg-bg p-4 font-mono text-[15px]">{names.map((n) => <li key={n}>{n}=</li>)}</ul>
      </>) : <p className="text-muted">The site owner has to finish the setup first. Please come back later.</p>}
    </div>
  );
}
