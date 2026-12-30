import { Link } from "react-router-dom";
import { useTitle } from "../lib/session";

export function NotFound({ inside = false }: { inside?: boolean }) {
  useTitle("Page not found");
  return (
    <main className={`grid content-center justify-items-start gap-4 p-8 ${inside ? "" : "mx-auto min-h-dvh max-w-xl"}`}>
      <h1>This page does not exist</h1>
      <p className="text-muted">The address may be mistyped, or the page was removed.</p>
      <Link to={inside ? "/app" : "/"} className="btn primary">{inside ? "Go to voices" : "Go to the start page"}</Link>
    </main>
  );
}
