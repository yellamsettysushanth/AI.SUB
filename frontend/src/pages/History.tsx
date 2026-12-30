import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { get, type Generation } from "../lib/api";
import { useTitle } from "../lib/session";
import { Problem, useLoad } from "../ui/parts";
import { RecordingRow } from "../ui/RecordingRow";

const SIZE = 20;

export default function History() {
  useTitle("History");
  const [page, setPage] = useState(0), navigate = useNavigate();
  const { data, error, reload } = useLoad(() => get<{ generations: Generation[]; total: number; history_limit: number | null }>(`/generations?limit=${SIZE}&offset=${page * SIZE}`), String(page));
  const pages = data ? Math.ceil(data.total / SIZE) : 0;
  return (
    <main className="mx-auto grid max-w-[1100px] gap-6 px-5 py-8 md:px-10 md:py-10">
      <div className="grid gap-1"><h1>History</h1>{data?.history_limit && <p className="text-muted">Your plan shows your {data.history_limit} newest recordings. <Link className="link" to="/app/billing">See the plans</Link></p>}</div>
      {error && <Problem>{error}</Problem>}
      {data && !data.total && <p className="text-muted">There are no recordings yet. <Link className="link" to="/app">Make your first one</Link></p>}
      {data && data.total > 0 && <ul className="border-t border-line">{data.generations.map((g) => <RecordingRow key={g.id} item={g} onEdit={() => navigate("/app", { state: { edit: g } })} onDeleted={() => { if (data.generations.length === 1 && page) setPage(page - 1); else reload(); }} />)}</ul>}
      {pages > 1 && <div className="flex items-center gap-3"><button className="btn" disabled={!page} onClick={() => setPage(page - 1)}>Newer</button><span className="num text-muted">Page {page + 1} of {pages}</span><button className="btn" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Older</button></div>}
    </main>
  );
}
