import { ArrowLeft } from "lucide-react";
import { useEffect, useRef, type MouseEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { BASE, openStudio } from "../studio/main.js";

/** The subtitle editor is plain JavaScript, so typing and dragging stay fast in videos with thousands of lines. */
export default function Subtitles() {
  const { id = "", page = "" } = useParams(), navigate = useNavigate();
  const view = useRef<HTMLDivElement>(null), slot = useRef<HTMLDivElement>(null);
  const path = id ? (page ? `${id}/${page}` : id) : "";
  useEffect(() => openStudio(view.current!, slot.current!, path, (to: string) => navigate(to)), [path, navigate]);
  const click = (e: MouseEvent) => {
    const link = (e.target as Element).closest?.("a");
    if (!link || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || link.hasAttribute("download")) return;
    const to = link.getAttribute("href") ?? "";
    if (to.startsWith(BASE)) { e.preventDefault(); navigate(to); }
  };
  return (
    <div className="flex min-h-full flex-col" onClick={click}>
      <div className={`h-14 items-center gap-2 border-b border-line bg-panel px-3 ${id ? "flex box-content" : "hidden"}`}>
        <Link to={BASE} className="icon-btn" aria-label="All subtitle projects" title="All subtitle projects"><ArrowLeft size={20} /></Link>
        <div ref={slot} className="min-w-0 flex-1" />
      </div>
      <main ref={view} className="flex min-h-0 flex-1 flex-col" />
    </div>
  );
}
