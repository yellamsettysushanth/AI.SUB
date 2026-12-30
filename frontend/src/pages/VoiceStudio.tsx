import { AnimatePresence, motion } from "framer-motion";
import { Check, Copy, Download, Eraser, LoaderCircle, RotateCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { get, post, type Generation, type Voice, type VoiceSettings } from "../lib/api";
import { number } from "../lib/format";
import { useSession, useTitle } from "../lib/session";
import { toast } from "../studio/util.js";
import { AudioPlayer } from "../ui/AudioPlayer";
import { VoicePrint } from "../ui/Bars";
import { NotSetUp, Problem, Slider, useLoad } from "../ui/parts";
import { PreviewButton } from "../ui/PreviewButton";
import { RecordingRow } from "../ui/RecordingRow";
import { usePreview } from "../lib/preview";

const DEFAULTS: VoiceSettings = { speed: 1, stability: 0.5, similarity: 0.75, style: 0 };
type Draft = { text: string; voice: string; settings: VoiceSettings };

function readDraft(key: string): Partial<Draft> { try { return JSON.parse(localStorage.getItem(key) ?? "{}"); } catch { return {}; } }

function greeting() { const h = new Date().getHours(); return h < 5 ? "Good evening" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; }

export default function VoiceStudio() {
  const { session, refresh } = useSession(), { stop } = usePreview();
  const user = session.user!, usage = session.usage!, plan = usage.plan, controls = session.controls!;
  useTitle("Voices");
  const draftKey = `draft-${user.id}`, [saved] = useState(() => readDraft(draftKey));
  const [text, setText] = useState(typeof saved.text === "string" ? saved.text : "");
  const [settings, setSettings] = useState<VoiceSettings>({ ...DEFAULTS, ...saved.settings });
  const [chosen, setChosen] = useState(saved.voice ?? "");
  const [current, setCurrent] = useState<Generation | null>(null), [error, setError] = useState(""), [starting, setStarting] = useState(false);
  const voices = useLoad(() => get<{ voices: Voice[] }>("/voices").then((d) => d.voices), "voices");
  const recent = useLoad(() => get<{ generations: Generation[]; total: number }>("/generations?limit=4"), "recent");
  const area = useRef<HTMLTextAreaElement>(null), click = useRef<{ key: string; body: string } | null>(null);

  const allowed = (v: Voice) => plan.all_voices || v.on_free_plan;
  const voice = voices.data?.find((v) => v.id === chosen && allowed(v)) ?? voices.data?.find((v) => allowed(v) && v.ready) ?? voices.data?.find(allowed);
  const length = text.trim().length, most = plan.max_characters;
  const working = current?.status === "queued" || current?.status === "processing";
  const tooLong = length > most, noCredits = length > usage.remaining;

  useEffect(() => { try { localStorage.setItem(draftKey, JSON.stringify({ text: text.slice(0, 100000), voice: chosen, settings })); } catch { /* private window */ } }, [draftKey, text, chosen, settings]);

  // Ask for the real progress until the recording is finished.
  useEffect(() => {
    if (!current || !working) return;
    const timer = setTimeout(async () => {
      try {
        const { generation } = await get<{ generation: Generation }>(`/generations/${current.id}`);
        setCurrent(generation);
        if (generation.status === "done" || generation.status === "failed") { refresh(); recent.reload(); }
      } catch { setCurrent((c) => c && { ...c }); }
    }, 900);
    return () => clearTimeout(timer);
  }, [current, working]);

  // After a page reload, pick up a recording that is still being made.
  useEffect(() => { if (!current && recent.data) setCurrent(recent.data.generations.find((g) => g.status === "queued" || g.status === "processing") ?? null); }, [recent.data]);

  async function generate(input: { text: string; voice: string; settings: VoiceSettings }) {
    if (starting || working) return;
    stop();
    setError(""); setStarting(true);
    const body = JSON.stringify(input);
    // If the answer got lost on the way, the same click is sent again with the same key and is not made twice.
    if (click.current?.body !== body) click.current = { key: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`, body };
    try {
      const { generation } = await post<{ generation: Generation }>("/generations", { ...input, request_key: click.current.key });
      click.current = null;
      setCurrent(generation);
      refresh();
    } catch (err) {
      if ((err as { code?: string }).code !== "offline") click.current = null;
      setError((err as Error).message);
    } finally { setStarting(false); }
  }
  const again = (g: Generation) => generate({ text: g.text, voice: g.voice, settings: { speed: g.settings.speed, stability: g.settings.stability, similarity: g.settings.similarity_boost, style: g.settings.style ?? 0 } });
  const edit = (g: Generation) => {
    setText(g.text); setChosen(g.voice);
    setSettings({ speed: g.settings.speed, stability: g.settings.stability, similarity: g.settings.similarity_boost, style: g.settings.style ?? 0 });
    area.current?.focus(); area.current?.scrollIntoView({ block: "center" });
  };
  // "Edit text" in the history opens this page with that recording.
  const location = useLocation(), navigate = useNavigate();
  useEffect(() => {
    const from = (location.state as { edit?: Generation } | null)?.edit;
    if (from) { edit(from); navigate(".", { replace: true, state: null }); }
  }, [location.state]);
  const set = (key: keyof VoiceSettings) => (value: number) => setSettings((s) => ({ ...s, [key]: value }));

  if (!session.setup.voice) return <main className="grid gap-6 px-5 py-12 md:px-10"><h1>Voices</h1><NotSetUp part="voice" title="Connect ElevenLabs" /></main>;

  return (
    <main className="mx-auto grid max-w-[1240px] gap-8 px-5 py-8 md:px-10 md:py-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="font-normal!">{greeting()}{user.name && `, ${user.name.split(" ")[0]}`}</h1>
        {usage.generations_left !== null && <p className="num text-muted">{usage.generations_left} recordings left this month</p>}
      </div>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="grid min-w-0 gap-6">
          <section aria-label="Text" className="overflow-hidden rounded-2xl border border-line bg-panel focus-within:border-line-strong">
            <textarea ref={area} value={text} onChange={(e) => setText(e.target.value)} lang="en" spellCheck aria-label="Text to speak" placeholder="Write or paste your English text here"
              className="block min-h-[300px] w-full resize-y bg-transparent px-5 py-5 text-lg leading-relaxed outline-none placeholder:text-muted md:px-7 md:py-6" />
            <div className="flex flex-wrap items-center gap-2 border-t border-line px-3 py-3 md:px-5">
              <button type="button" className="icon-btn" aria-label="Copy text" title="Copy text" disabled={!text} onClick={() => navigator.clipboard.writeText(text).then(() => toast("Text copied"), () => toast("Your browser didn't allow copying.", "error"))}><Copy size={18} /></button>
              <button type="button" className="icon-btn" aria-label="Clear text" title="Clear text" disabled={!text} onClick={() => { setText(""); area.current?.focus(); }}><Eraser size={18} /></button>
              <p className={`num ml-1 text-sm ${tooLong || noCredits ? "text-warn" : "text-muted"}`} role="status">
                {number(length)} / {number(most)} characters{noCredits && !tooLong ? `, ${number(usage.remaining)} left this month` : ""}
              </p>
              <button type="button" className="btn primary large ml-auto max-sm:w-full" disabled={!length || tooLong || noCredits || starting || working || !voice?.ready} onClick={() => generate({ text: text.trim(), voice: voice!.id, settings })}>
                {(starting || working) && <LoaderCircle size={18} className="animate-spin" />}{working ? "Generating" : "Generate voice"}
              </button>
            </div>
          </section>
          {(tooLong || noCredits) && plan.id !== "premium" && <p className="text-muted">{tooLong ? `The ${plan.name} plan takes up to ${number(most)} characters at a time.` : "You need more characters for this text."} <Link className="link" to="/app/billing">See the plans</Link></p>}
          {voice && !voice.ready && <Problem>{voice.name} isn't set up yet. {user.role === "admin" ? <Link className="link" to="/admin/voices">Add its voice ID</Link> : "Choose another voice."}</Problem>}
          {error && <Problem>{error}</Problem>}

          <AnimatePresence mode="wait">
            {current && (
              <motion.section key={current.id + (working ? "w" : current.status)} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} aria-label="Your recording" className="card">
                {working ? (
                  <div role="status" className="grid gap-3">
                    <div className="flex justify-between"><span className="font-medium">{current.status === "queued" ? "Waiting for a free place" : `${current.voice_name} is reading your text`}</span>{current.progress > 0 && <span className="num text-muted">{Math.round(current.progress * 100)}%</span>}</div>
                    <div className="relative h-12 text-line-strong"><VoicePrint id={current.id} count={64} className="absolute inset-0 size-full" />
                      <div className="absolute inset-0 overflow-hidden text-accent transition-[clip-path] duration-500" style={{ clipPath: `inset(0 ${100 - current.progress * 100}% 0 0)` }}><VoicePrint id={current.id} count={64} className="size-full" /></div></div>
                    <p className="text-sm text-muted">Longer texts take longer. You can leave this page; the recording will be in your history.</p>
                  </div>
                ) : current.status === "failed" ? (
                  <div className="grid gap-4"><Problem>{current.error}</Problem><button type="button" className="btn justify-self-start" onClick={() => again(current)}>Try again</button></div>
                ) : (
                  <AudioPlayer src={`/api/generations/${current.id}/audio`} duration={current.duration ?? 0}>
                    <button type="button" className="btn" onClick={() => again(current)} title={`Uses ${number(current.characters)} characters`}><RotateCw size={16} />Make again</button>
                    {plan.downloads ? <a className="btn primary" href={`/api/generations/${current.id}/download`} download><Download size={16} />Download MP3</a> : <Link className="btn primary" to="/app/billing">Upgrade to download</Link>}
                  </AudioPlayer>
                )}
              </motion.section>
            )}
          </AnimatePresence>
        </div>

        <aside className="grid gap-6">
          <section aria-labelledby="voices-title">
            <h2 id="voices-title" className="mb-3">Voice</h2>
            {voices.error && <Problem>{voices.error}</Problem>}
            <div role="radiogroup" aria-labelledby="voices-title" className="grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
              {voices.data?.map((v) => {
                const on = v.id === voice?.id, open = allowed(v);
                return (
                  <label key={v.id} className={`flex items-center gap-3 rounded-xl border p-3 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-accent-soft ${on ? "border-accent bg-accent/10" : "border-line bg-panel hover:border-line-strong"}`}>
                    <input type="radio" name="voice" className="visually-hidden" checked={on} disabled={!open} onChange={() => setChosen(v.id)} />
                    <PreviewButton voice={v} />
                    <span className="min-w-0 flex-1"><span className="flex items-center gap-2 font-medium">{v.name}{on && <Check size={16} className="text-accent-soft" />}</span><span className="block text-sm text-muted">{v.tagline}</span></span>
                    {open ? <VoicePrint id={v.id} count={12} className={`h-7 w-12 ${on ? "text-accent-soft" : "text-line-strong"}`} /> : <Link to="/app/billing" className="text-sm text-accent-soft underline underline-offset-4">Pro</Link>}
                  </label>
                );
              })}
            </div>
          </section>
          <section aria-labelledby="settings-title" className="card grid gap-5 p-5!">
            <div className="flex items-baseline justify-between"><h2 id="settings-title">Delivery</h2><button type="button" className="link text-sm" onClick={() => setSettings(DEFAULTS)}>Reset</button></div>
            <Slider label="Speed" low="Slower" high="Faster" value={settings.speed} min={controls.speed.min} max={controls.speed.max} onChange={set("speed")} show={(v) => `${v.toFixed(2)}×`} />
            <Slider label="Stability" low="More expressive" high="More even" value={settings.stability} min={0} max={1} onChange={set("stability")} />
            <Slider label="Similarity" low="Looser" high="Closer to the voice" value={settings.similarity} min={0} max={1} onChange={set("similarity")} locked={!controls.similarity} />
            {controls.style_supported && <Slider label="Style" low="Neutral" high="Exaggerated" value={settings.style} min={0} max={1} onChange={set("style")} locked={!controls.style} />}
          </section>
        </aside>
      </div>

      <section aria-labelledby="recent-title">
        <div className="flex items-baseline justify-between border-b border-line pb-3"><h2 id="recent-title">Recent recordings</h2>{(recent.data?.total ?? 0) > 0 && <Link className="link" to="/app/history">All recordings</Link>}</div>
        {recent.error && <Problem>{recent.error}</Problem>}
        {recent.data && !recent.data.generations.length && <p className="py-6 text-muted">Your recordings will appear here. Write something above and choose a voice.</p>}
        <ul>{recent.data?.generations.map((g) => <RecordingRow key={g.id} item={g} onEdit={edit} onDeleted={() => { if (current?.id === g.id) setCurrent(null); recent.reload(); }} />)}</ul>
      </section>
    </main>
  );
}
