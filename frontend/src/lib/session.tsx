import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { get, type Session } from "./api";

type Value = { session: Session; refresh: () => Promise<void> };
const Context = createContext<Value | null>(null);

export function useSession() {
  const value = useContext(Context);
  if (!value) throw new Error("useSession needs SessionProvider");
  return value;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [failed, setFailed] = useState("");
  const refresh = useCallback(async () => {
    try { setSession(await get<Session>("/session")); setFailed(""); }
    catch (err) { setFailed((err as Error).message); }
  }, []);
  useEffect(() => {
    refresh();
    window.addEventListener("logged-out", refresh);
    return () => window.removeEventListener("logged-out", refresh);
  }, [refresh]);
  const value = useMemo(() => session && { session, refresh }, [session, refresh]);
  if (!value) {
    return failed ? (
      <main className="grid min-h-dvh place-content-center gap-4 p-6 text-center">
        <p>{failed}</p><button className="btn justify-self-center" onClick={refresh}>Try again</button>
      </main>
    ) : <main className="min-h-dvh" aria-busy="true" />;
  }
  return <Context value={value}>{children}</Context>;
}

export function useTitle(title: string) {
  const { session } = useSession();
  useEffect(() => { document.title = title ? `${title} · ${session.brand}` : session.brand; }, [title, session.brand]);
}
