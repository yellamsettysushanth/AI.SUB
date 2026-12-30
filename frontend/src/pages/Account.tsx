import { useNavigate } from "react-router-dom";
import { call, post } from "../lib/api";
import { day } from "../lib/format";
import { useSession, useTitle } from "../lib/session";
import { toast } from "../studio/util.js";
import { Field, formValues, Problem, useAction } from "../ui/parts";

export default function Account() {
  useTitle("Account");
  const { session, refresh } = useSession(), navigate = useNavigate(), user = session.user!;
  const profile = useAction(async (v: Record<string, string>) => { await call("PATCH", "/auth/profile", v); await refresh(); toast("Name saved"); });
  const password = useAction(async (v: Record<string, string>) => { await post("/auth/password", v); toast("Password changed. Other devices were logged out."); });
  const logout = useAction(async () => { await post("/auth/logout"); navigate("/"); await refresh(); });
  const remove = useAction(async (v: Record<string, string>) => { await call("DELETE", "/auth/account", v); navigate("/"); await refresh(); toast("Your account was deleted"); });
  return (
    <main className="mx-auto grid max-w-[720px] gap-10 px-5 py-8 md:px-10 md:py-10">
      <div className="flex flex-wrap items-center justify-between gap-4"><div><h1>Account</h1><p className="mt-1 text-muted">{user.email}, since {day(user.created_at)}</p></div><button className="btn" onClick={() => logout.run()} disabled={logout.busy}>Log out</button></div>
      {logout.error && <Problem>{logout.error}</Problem>}
      <form className="card grid gap-5" onSubmit={(e) => profile.run(formValues(e))}>
        <h2>Your name</h2>{profile.error && <Problem>{profile.error}</Problem>}
        <Field label="Name" name="name" autoComplete="name" maxLength={80} defaultValue={user.name} />
        <button className="btn primary justify-self-start" disabled={profile.busy}>Save name</button>
      </form>
      <form className="card grid gap-5" onSubmit={(e) => { const form = e.currentTarget; password.run(formValues(e)).then(() => form.reset()); }}>
        <h2>Change password</h2>{password.error && <Problem>{password.error}</Problem>}
        <Field label="Current password" name="current" type="password" autoComplete="current-password" required />
        <Field label="New password" name="password" type="password" autoComplete="new-password" minLength={8} maxLength={72} required hint="At least 8 characters" />
        <button className="btn primary justify-self-start" disabled={password.busy}>Change password</button>
      </form>
      <details className="card">
        <summary className="cursor-pointer font-semibold">Delete account</summary>
        <form className="mt-4 grid gap-5" onSubmit={(e) => remove.run(formValues(e))}>
          <p className="text-muted">This cancels your plan at once and deletes your recordings, subtitle projects and login. It can't be undone.</p>
          {remove.error && <Problem>{remove.error}</Problem>}
          <Field label="Enter your password to confirm" name="password" id="f-delete" type="password" autoComplete="current-password" required />
          <button className="btn danger justify-self-start" disabled={remove.busy}>Delete my account</button>
        </form>
      </details>
    </main>
  );
}
