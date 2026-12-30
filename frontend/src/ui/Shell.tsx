import { AudioLines, Captions, CircleUser, CreditCard, History, LogIn, Shield, type LucideIcon } from "lucide-react";
import { Link, Navigate, NavLink, Outlet, useLocation, useMatch } from "react-router-dom";
import { useSession } from "../lib/session";
import { Logo } from "./Logo";
import { Meter, NotSetUp } from "./parts";
import { NotFound } from "../pages/NotFound";

/** The frame around every page after logging in. While a video is open it shrinks to a narrow rail. */
export function Shell({ admin = false }: { admin?: boolean }) {
  const { session } = useSession(), location = useLocation();
  const project = useMatch("/app/subtitles/:id/*") !== null;
  const { user, usage, setup } = session;
  const subtitles = location.pathname.startsWith("/app/subtitles");

  if (setup.accounts && !user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  if (admin && user?.role !== "admin") return <NotFound />;

  const links: [string, string, LucideIcon, boolean][] = [
    ["/app", "Voices", AudioLines, true], ["/app/subtitles", "Subtitles", Captions, false],
    ...(user ? [["/app/history", "History", History, false], ["/app/billing", "Plan", CreditCard, false], ["/app/account", "Account", CircleUser, false]] as [string, string, LucideIcon, boolean][] : []),
    ...(user?.role === "admin" ? [["/admin", "Admin", Shield, false]] as [string, string, LucideIcon, boolean][] : []),
  ];

  return (
    <div className={`min-h-dvh md:grid ${project ? "md:grid-cols-[68px_minmax(0,1fr)]" : "md:grid-cols-[232px_minmax(0,1fr)]"}`}>
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-line bg-panel p-3 md:flex">
        <Link to="/" className="rounded-lg px-2 py-2.5"><Logo compact={project} /></Link>
        <nav aria-label="Main" className="mt-6 grid gap-1">
          {links.map(([to, label, Icon, end]) => (
            <NavLink key={to} to={to} end={end} title={project ? label : undefined}
              className={({ isActive }) => `flex h-11 items-center gap-3 rounded-lg px-3 font-medium transition-colors ${isActive ? "bg-raised text-ink" : "text-muted hover:text-ink"}`}>
              <Icon size={19} strokeWidth={1.8} className="shrink-0" /><span className={project ? "visually-hidden" : ""}>{label}</span>
            </NavLink>
          ))}
        </nav>
        {!project && (
          <div className="mt-auto grid gap-4 px-3 pb-2">
            {usage && <><div className="flex items-baseline justify-between"><span className="font-medium">{usage.plan.name}</span>{usage.plan.id !== "premium" && <Link to="/app/billing" className="text-sm text-accent-soft underline underline-offset-4">Upgrade</Link>}</div><Meter usage={usage} /></>}
            {user && <p className="truncate border-t border-line pt-4 text-sm text-muted" title={user.email}>{user.name || user.email}</p>}
          </div>
        )}
      </aside>

      {!project && (
        <header className="glass sticky top-0 z-10 flex h-14 items-center justify-between border-b border-line px-4 md:hidden">
          <Link to="/"><Logo /></Link>
          {usage ? <Link to="/app/billing" className="num text-sm text-muted">{usage.remaining.toLocaleString("en-IN")} left</Link> : null}
        </header>
      )}
      <div className={`min-w-0 ${project ? "" : "pb-20 md:pb-0"}`}>
        {setup.accounts || subtitles ? <Outlet /> : (
          <main className="mx-auto grid max-w-3xl gap-6 px-5 py-12">
            <h1>Voices need a short setup</h1>
            <p className="max-w-[60ch] text-muted">Accounts and characters are kept in your own Supabase project, and voices come from ElevenLabs. The subtitle editor already works without any of this.</p>
            <NotSetUp part="accounts" title="1. Accounts and database (Supabase)" />
            {!setup.voice && <NotSetUp part="voice" title="2. Voices (ElevenLabs)" />}
            <Link to="/app/subtitles" className="btn primary justify-self-start">Open the subtitle editor</Link>
          </main>
        )}
      </div>

      {!project && (
        <nav aria-label="Main" className="glass fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-line pb-[env(safe-area-inset-bottom)] md:hidden">
          {links.map(([to, label, Icon, end]) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `grid min-w-12 justify-items-center gap-0.5 px-1 py-2 text-xs ${isActive ? "text-ink" : "text-muted"}`}><Icon size={21} strokeWidth={1.8} />{label}</NavLink>
          ))}
          {!user && setup.accounts && <Link to="/login" className="grid justify-items-center gap-0.5 px-1 py-2 text-xs text-muted"><LogIn size={21} />Log in</Link>}
        </nav>
      )}
    </div>
  );
}
