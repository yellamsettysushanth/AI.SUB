import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, post, type User } from "../lib/api";
import { useSession, useTitle } from "../lib/session";
import { Logo } from "../ui/Logo";
import { Field, formValues, NotSetUp, Problem, useAction } from "../ui/parts";

function Page({ title, text, children }: { title: string; text?: ReactNode; children: ReactNode }) {
  const { session } = useSession();
  useTitle(title);
  return (
    <div className="flex min-h-dvh flex-col px-5">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center"><Link to="/"><Logo /></Link></header>
      <main className="mx-auto grid w-full max-w-[400px] flex-1 content-center gap-7 pb-24">
        {session.setup.accounts ? <><div className="grid gap-2"><h1>{title}</h1>{text && <p className="text-muted">{text}</p>}</div>{children}</> : <NotSetUp part="accounts" title="Accounts aren't set up yet" />}
      </main>
    </div>
  );
}

/** Only addresses inside this app, so a prepared link can't send someone to another website. */
function safeNext(value: string | null) { return value && /^\/(app|admin)(\/[\w-]*)*$/.test(value) ? value : "/app"; }

/** Supabase puts the key from the email behind the # of the address. It is removed from the address bar at once. */
function useEmailKey() {
  const [key] = useState(() => {
    const values = new URLSearchParams(location.hash.slice(1));
    return { token: values.get("access_token"), failed: values.has("error") || values.has("error_code") };
  });
  useEffect(() => { if (location.hash) history.replaceState(history.state, "", location.pathname); }, []);
  return key;
}

export function Login() {
  const { session, refresh } = useSession(), [params] = useSearchParams(), next = safeNext(params.get("next"));
  const [email, setEmail] = useState(""), [code, setCode] = useState(""), [sent, setSent] = useState(false);
  const login = useAction(async (values: Record<string, string>) => {
    setCode("");
    try { await post("/auth/login", values); } catch (err) { setCode((err as ApiError).code); throw err; }
    await refresh();
  });
  const again = useAction(async () => { await post("/auth/resend", { email }); setSent(true); });
  if (session.user) return <Navigate to={next} replace />;
  return (
    <Page title="Log in">
      <form className="grid gap-5" onSubmit={(e) => login.run(formValues(e))}>
        {login.error && <Problem>{login.error}{code === "email_not_confirmed" && (sent ? <p>We sent the email again.</p> : <button type="button" className="link block" onClick={() => again.run()}>Send the email again</button>)}{again.error && <p>{again.error}</p>}</Problem>}
        <Field label="Email" name="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <button className="btn primary large" disabled={login.busy}>{login.busy ? "Logging in" : "Log in"}</button>
      </form>
      <p className="flex justify-between text-muted"><Link className="link" to="/forgot-password">Forgot password?</Link><Link className="link" to="/signup">Create an account</Link></p>
    </Page>
  );
}

export function SignUp() {
  const { session, refresh } = useSession(), [sentTo, setSentTo] = useState("");
  const signup = useAction(async (values: Record<string, string>) => {
    const reply = await post<{ user: User | null }>("/auth/signup", values);
    if (reply.user) await refresh(); else setSentTo(values.email);
  });
  if (session.user) return <Navigate to="/app" replace />;
  if (sentTo) return (
    <Page title="Check your email" text={<>We sent a link to <strong className="text-ink">{sentTo}</strong>. Open it to finish. If nothing arrives, look in the spam folder, or log in if you already have an account.</>}>
      <Link to="/login" className="btn large">Go to log in</Link>
    </Page>
  );
  return (
    <Page title="Create your account" text="The free plan needs no payment details.">
      <form className="grid gap-5" onSubmit={(e) => signup.run(formValues(e))}>
        {signup.error && <Problem>{signup.error}</Problem>}
        <Field label="Name" name="name" autoComplete="name" maxLength={80} required />
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="new-password" minLength={8} maxLength={72} required hint="At least 8 characters" />
        <button className="btn primary large" disabled={signup.busy}>{signup.busy ? "Creating your account" : "Create account"}</button>
      </form>
      <p className="text-muted">Already have an account? <Link className="link" to="/login">Log in</Link></p>
    </Page>
  );
}

export function Forgot() {
  const [sent, setSent] = useState(false);
  const forgot = useAction(async (values: Record<string, string>) => { await post("/auth/forgot", values); setSent(true); });
  if (sent) return <Page title="Check your email" text="If there is an account with this address, we sent a link to choose a new password."><Link to="/login" className="btn large">Go to log in</Link></Page>;
  return (
    <Page title="Reset your password" text="We'll email you a link to choose a new one.">
      <form className="grid gap-5" onSubmit={(e) => forgot.run(formValues(e))}>
        {forgot.error && <Problem>{forgot.error}</Problem>}
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <button className="btn primary large" disabled={forgot.busy}>Send the link</button>
      </form>
      <Link className="link justify-self-start" to="/login">Back to log in</Link>
    </Page>
  );
}

export function Reset() {
  const { refresh } = useSession(), navigate = useNavigate(), key = useEmailKey();
  const reset = useAction(async (values: Record<string, string>) => {
    await post("/auth/reset", { access_token: key.token, password: values.password });
    await refresh();
    navigate("/app", { replace: true });
  });
  if (!key.token) return <Page title="This link has expired" text="Links work once and only for a limited time."><Link to="/forgot-password" className="btn primary large">Send a new link</Link></Page>;
  return (
    <Page title="Choose a new password" text="You'll be logged out on all other devices.">
      <form className="grid gap-5" onSubmit={(e) => reset.run(formValues(e))}>
        {reset.error && <Problem>{reset.error}</Problem>}
        <Field label="New password" name="password" type="password" autoComplete="new-password" minLength={8} maxLength={72} required hint="At least 8 characters" />
        <button className="btn primary large" disabled={reset.busy}>Save password</button>
      </form>
    </Page>
  );
}

export function ConfirmEmail() {
  const { refresh } = useSession(), navigate = useNavigate(), key = useEmailKey(), started = useRef(false);
  const [failed, setFailed] = useState(!key.token);
  useEffect(() => {
    if (!key.token || started.current) return;
    started.current = true;
    post("/auth/confirm", { access_token: key.token }).then(refresh).then(() => navigate("/app", { replace: true })).catch(() => setFailed(true));
  }, [key.token, refresh, navigate]);
  return failed ? <Page title="This link has expired" text="Your email may already be confirmed. Try to log in. You can ask for a new link there."><Link to="/login" className="btn primary large">Log in</Link></Page>
    : <Page title="Confirming your email"><p className="text-muted" role="status">One moment.</p></Page>;
}
