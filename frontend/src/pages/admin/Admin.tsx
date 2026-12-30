import { NavLink, useParams } from "react-router-dom";
import { useTitle } from "../../lib/session";
import { NotFound } from "../NotFound";
import { Overview } from "./Overview";
import { Payments } from "./Payments";
import { Plans } from "./Plans";
import { Users } from "./Users";
import { Voices } from "./Voices";

const PAGES = { overview: ["Overview", Overview], users: ["Users", Users], plans: ["Plans", Plans], voices: ["Voices", Voices], payments: ["Payments", Payments] } as const;

export default function Admin() {
  const { page = "overview" } = useParams(), found = PAGES[page as keyof typeof PAGES];
  useTitle(found ? `Admin: ${found[0]}` : "Page not found");
  if (!found) return <NotFound inside />;
  const Page = found[1];
  return (
    <main className="mx-auto grid max-w-[1200px] gap-8 px-5 py-8 md:px-10 md:py-10">
      <h1>Admin</h1>
      <nav aria-label="Admin" className="-mt-3 flex gap-1 overflow-x-auto border-b border-line">
        {Object.entries(PAGES).map(([key, [label]]) => <NavLink key={key} to={`/admin/${key}`} className={({ isActive }) => `border-b-2 px-3 py-3 font-medium whitespace-nowrap ${isActive ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"}`}>{label}</NavLink>)}
      </nav>
      <Page />
    </main>
  );
}
