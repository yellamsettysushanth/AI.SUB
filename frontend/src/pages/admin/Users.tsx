import { useEffect, useState } from "react";
import { call, get } from "../../lib/api";
import { day, number } from "../../lib/format";
import { useSession } from "../../lib/session";
import { ask, toast } from "../../studio/util.js";
import { Problem, useLoad } from "../../ui/parts";
import { Pager } from "./Pager";

type Row = { id: string; email: string; name: string; role: string; status: string; bonus_characters: number; created_at: string; characters: number; plan: string };

export function Users() {
  const { session } = useSession(), [typed, setTyped] = useState(""), [search, setSearch] = useState(""), [page, setPage] = useState(0);
  useEffect(() => { const t = setTimeout(() => { setSearch(typed); setPage(0); }, 300); return () => clearTimeout(t); }, [typed]);
  const { data, error, reload } = useLoad(() => get<{ users: Row[]; total: number; page_size: number }>(`/admin/users?page=${page}&search=${encodeURIComponent(search)}`), `${page}-${search}`);
  async function change(u: Row, body: object, done: string) { try { await call("PATCH", `/admin/users/${u.id}`, body); toast(done); } catch (err) { toast((err as Error).message, "error"); } reload(); }
  async function toggle(u: Row) {
    if (u.status === "active" && !(await ask(`Disable ${u.email}?`, "They are logged out and can't log in again until you enable the account. A running subscription is not cancelled.", [{ label: "Back", value: false }, { label: "Disable", value: true, kind: "danger" }]))) return;
    change(u, { status: u.status === "active" ? "disabled" : "active" }, u.status === "active" ? "Account disabled" : "Account enabled");
  }
  async function remove(u: Row) {
    if (!(await ask(`Delete ${u.email}?`, "This cancels their plan and deletes their login, recordings and subtitle projects. It can't be undone.", [{ label: "Keep", value: false }, { label: "Delete account", value: true, kind: "danger" }]))) return;
    try { await call("DELETE", `/admin/users/${u.id}`); toast("Account deleted"); } catch (err) { toast((err as Error).message, "error"); }
    reload();
  }
  return (
    <>
      <input type="search" className="field-text max-w-sm" placeholder="Search by email or name" aria-label="Search users" value={typed} onChange={(e) => setTyped(e.target.value)} />
      {error && <Problem>{error}</Problem>}
      {data && !data.users.length && <p className="text-muted">Nobody found.</p>}
      {data && data.users.length > 0 && <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>User</th><th>Plan</th><th>This month</th><th>Extra characters</th><th>Since</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
        <tbody>{data.users.map((u) => (
          <tr key={u.id} className={u.status === "disabled" ? "opacity-60" : ""}>
            <td><span className="font-medium">{u.email}</span><span className="block text-sm text-muted">{[u.name, u.role === "admin" && "Admin", u.status === "disabled" && "Disabled"].filter(Boolean).join(", ")}</span></td>
            <td>{u.plan}</td><td className="num">{number(u.characters)}</td>
            <td><input key={u.bonus_characters} type="number" min={0} step={1000} defaultValue={u.bonus_characters} aria-label={`Extra monthly characters for ${u.email}`} className="field-text num w-28 min-h-0!" onBlur={(e) => { const n = Math.max(0, Math.round(Number(e.target.value))); if (n !== u.bonus_characters) change(u, { bonus_characters: n }, "Extra characters saved"); }} /></td>
            <td className="num whitespace-nowrap text-muted">{day(u.created_at)}</td>
            <td className="whitespace-nowrap text-right">{u.id !== session.user?.id && <><button className="link mr-4" onClick={() => toggle(u)}>{u.status === "active" ? "Disable" : "Enable"}</button><button className="link" onClick={() => remove(u)}>Delete</button></>}</td>
          </tr>))}</tbody></table></div>}
      {data && <Pager page={page} total={data.total} size={data.page_size} onPage={setPage} />}
    </>
  );
}
