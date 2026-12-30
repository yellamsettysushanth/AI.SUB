import { useState, type FormEvent } from "react";
import { call, get, post } from "../../lib/api";
import { toast } from "../../studio/util.js";
import { Field, formValues, Problem, useAction, useLoad } from "../../ui/parts";

type Row = { id: string; name: string; tagline: string; style: string; suited_for: string[]; provider_voice_id: string | null; provider_name: string | null; enabled: boolean; on_free_plan: boolean; from_env: boolean };
type Found = { voice_id: string; name: string; owner_id: string | null; description: string; preview_url: string | null };

/** Finds real voices and their IDs, so nobody has to copy or guess them. */
function Finder({ voice, onChosen }: { voice: Row; onChosen: () => void }) {
  const [found, setFound] = useState<Found[] | null>(null), [library, setLibrary] = useState(false);
  const search = useAction(async (e: FormEvent<HTMLFormElement>) => {
    const v = formValues(e), wide = v.where === "library";
    setLibrary(wide);
    setFound((await get<{ voices: Found[] }>(`/admin/voices/search?text=${encodeURIComponent(v.text)}&library=${wide ? 1 : 0}`)).voices);
  });
  const use = useAction(async (f: Found) => {
    if (library && f.owner_id) await post(`/admin/voices/${voice.id}/library`, { owner_id: f.owner_id, voice_id: f.voice_id, name: f.name });
    else await call("PUT", `/admin/voices/${voice.id}`, { provider_voice_id: f.voice_id });
    toast(`${voice.name} now uses “${f.name}”`); onChosen();
  });
  return (
    <div className="grid gap-4 rounded-xl border border-line bg-panel p-4">
      <form className="flex flex-wrap gap-2" onSubmit={search.run}>
        <input name="text" className="field-text min-w-40 flex-1" defaultValue={voice.name.replace("Premium Narrator", "deep narrator")} aria-label="Name or description" />
        <select name="where" className="select w-auto!" aria-label="Where to search"><option value="account">My ElevenLabs voices</option><option value="library">Public voice library</option></select>
        <button className="btn" disabled={search.busy}>Search</button>
      </form>
      {(search.error || use.error) && <Problem>{search.error || use.error}</Problem>}
      {found && !found.length && <p className="text-muted">Nothing found. {library ? "Try another word." : "Try the public voice library."}</p>}
      <ul className="max-h-96 divide-y divide-line overflow-auto">{found?.map((f) => (
        <li key={f.voice_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
          <div className="min-w-48 flex-1"><p className="font-medium">{f.name}</p><p className="text-sm text-muted">{f.description}</p><p className="font-mono text-sm text-muted">{f.voice_id}</p></div>
          {f.preview_url && <a className="link" href={f.preview_url} target="_blank" rel="noreferrer">Listen</a>}
          <button className="btn" disabled={use.busy} onClick={() => use.run(f)}>Use this voice</button>
        </li>))}</ul>
      {library && <p className="text-sm text-muted">Using a library voice adds it to your ElevenLabs account. Check that its license allows what your customers do with it.</p>}
    </div>
  );
}

function VoiceForm({ voice, onSaved }: { voice: Row; onSaved: () => void }) {
  const [finding, setFinding] = useState(false), id = (n: string) => `${voice.id}-${n}`;
  const save = useAction(async (v: Record<string, string>) => {
    await call("PUT", `/admin/voices/${voice.id}`, { name: v.name, tagline: v.tagline, style: v.style, suited_for: v.suited_for.split(",").map((s) => s.trim()).filter(Boolean), provider_voice_id: v.provider_voice_id.trim(), enabled: "enabled" in v, on_free_plan: "on_free_plan" in v });
    toast(`${voice.name} saved`); onSaved();
  });
  return (
    <section className="card grid content-start gap-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2"><h2>{voice.name}</h2>
        <p className={`text-sm ${voice.provider_voice_id || voice.from_env ? "text-muted" : "text-warn"}`}>{voice.provider_name ? `Uses “${voice.provider_name}”` : voice.from_env ? "Voice ID comes from the server settings" : voice.provider_voice_id ? "Ready" : "Needs a voice ID"}</p></div>
      <button type="button" className="btn justify-self-start" onClick={() => setFinding(!finding)}>{finding ? "Close search" : "Find a voice on ElevenLabs"}</button>
      {finding && <Finder voice={voice} onChosen={() => { setFinding(false); onSaved(); }} />}
      <form className="grid gap-5" onSubmit={(e) => save.run(formValues(e))} key={JSON.stringify(voice)}>
        {save.error && <Problem>{save.error}</Problem>}
        <Field label="Voice ID" id={id("vid")} name="provider_voice_id" defaultValue={voice.provider_voice_id ?? ""} autoComplete="off" spellCheck={false} hint="Checked with ElevenLabs when you save" />
        <Field label="Name" id={id("name")} name="name" defaultValue={voice.name} required maxLength={40} />
        <Field label="Description" id={id("tag")} name="tagline" defaultValue={voice.tagline} maxLength={80} />
        <Field label="Style" id={id("style")} name="style" defaultValue={voice.style} maxLength={200} />
        <Field label="Good for" id={id("suited")} name="suited_for" defaultValue={voice.suited_for.join(", ")} hint="Separate with commas" />
        <div className="grid gap-2.5"><label className="flex gap-3"><input type="checkbox" name="enabled" defaultChecked={voice.enabled} />Show this voice</label><label className="flex gap-3"><input type="checkbox" name="on_free_plan" defaultChecked={voice.on_free_plan} />Include it in the free plan</label></div>
        <button className="btn primary justify-self-start" disabled={save.busy}>Save {voice.name}</button>
      </form>
    </section>
  );
}

export function Voices() {
  const { data, error, reload } = useLoad(() => get<{ voices: Row[]; most: number }>("/admin/voices"), "voices");
  const add = useAction(async (v: Record<string, string>) => {
    await post("/admin/voices", { id: v.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 30), name: v.name, enabled: false });
    toast(`${v.name} added. Give it a voice ID, then show it.`); reload();
  });
  if (error) return <Problem>{error}</Problem>;
  return (
    <>
      <p className="max-w-[70ch] text-muted">The app shows {data?.most ?? 4} voices. To swap one, turn it off first, then turn another one on. Names here are your own labels. They don't make a voice the same as an ElevenLabs voice with that name.</p>
      <div className="grid items-start gap-6 lg:grid-cols-2">{data?.voices.map((v) => <VoiceForm key={v.id} voice={v} onSaved={reload} />)}</div>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => add.run(formValues(e))}><Field label="Add another voice" name="name" id="new-voice" required minLength={2} maxLength={40} placeholder="Name" /><button className="btn large" disabled={add.busy}>Add voice</button></form>
      {add.error && <Problem>{add.error}</Problem>}
    </>
  );
}
