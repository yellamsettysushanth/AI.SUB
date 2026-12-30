import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, Download, PenLine, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { call, type Generation } from "../lib/api";
import { clock, dayTime, number } from "../lib/format";
import { useSession } from "../lib/session";
import { ask, toast } from "../studio/util.js";
import { AudioPlayer } from "./AudioPlayer";
import { Problem } from "./parts";

export function RecordingRow({ item, onEdit, onDeleted }: { item: Generation; onEdit?: (g: Generation) => void; onDeleted: () => void }) {
  const { session } = useSession(), [open, setOpen] = useState(false);
  const downloads = session.usage!.plan.downloads, done = item.status === "done";
  async function remove() {
    const sure = await ask("Delete this recording?", "The sound and its text will be removed. The characters it used are not returned.", [{ label: "Keep", value: false }, { label: "Delete", value: true, kind: "danger" }]);
    if (!sure) return;
    try { await call("DELETE", `/generations/${item.id}`); onDeleted(); } catch (err) { toast((err as Error).message, "error"); }
  }
  return (
    <li className="border-b border-line">
      <div className="flex items-center gap-3 py-3">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="grid min-w-0 flex-1 gap-x-6 gap-y-0.5 rounded text-left md:grid-cols-[minmax(0,1fr)_150px_150px_56px] md:items-center">
          <span className="truncate font-medium">{item.text}</span>
          <span className="text-sm text-muted">{item.voice_name}</span>
          <span className="num text-sm text-muted">{dayTime(item.created_at)}</span>
          <span className={`num text-sm ${item.status === "failed" ? "text-bad" : "text-muted"}`}>{done ? clock(item.duration ?? 0) : item.status === "failed" ? "Failed" : "Working"}</span>
        </button>
        <button type="button" className="icon-btn" aria-label={open ? "Close" : "Open and play"} title={open ? "Close" : "Open and play"} onClick={() => setOpen(!open)}><ChevronDown size={19} className={`transition-transform ${open ? "rotate-180" : ""}`} /></button>
      </div>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.2 }} className="overflow-hidden">
            <div className="mb-4 grid gap-5 rounded-xl border border-line bg-panel p-4 md:p-5">
              <p className="max-h-60 max-w-[75ch] overflow-auto whitespace-pre-wrap text-muted">{item.text}</p>
              {item.status === "failed" && <Problem>{item.error}</Problem>}
              {done && <AudioPlayer src={`/api/generations/${item.id}/audio`} duration={item.duration ?? 0} />}
              <div className="flex flex-wrap items-center gap-2">
                <span className="num mr-auto text-sm text-muted">{number(item.characters)} characters, speed {item.settings.speed}×</span>
                {onEdit && <button type="button" className="btn" onClick={() => onEdit(item)}><PenLine size={16} />Edit text</button>}
                {done && (downloads ? <a className="btn" href={`/api/generations/${item.id}/download`} download><Download size={16} />Download MP3</a> : <Link className="btn" to="/app/billing">Upgrade to download</Link>)}
                <button type="button" className="btn" onClick={remove}><Trash2 size={16} />Delete</button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  );
}
