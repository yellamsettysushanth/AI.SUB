import { useSession } from "../lib/session";

/** Five bars of a voice, with a subtitle line underneath the last ones. */
export function Mark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#F4F2ED" />
      <g fill="#131316">
        <rect x="6" y="12" width="2.6" height="6" rx="1.3" /><rect x="10.35" y="7" width="2.6" height="16" rx="1.3" /><rect x="14.7" y="10" width="2.6" height="10" rx="1.3" />
        <rect x="19.05" y="5.5" width="2.6" height="13" rx="1.3" /><rect x="23.4" y="11" width="2.6" height="7" rx="1.3" />
      </g>
      <rect x="17.6" y="22.6" width="8.8" height="2.8" rx="1.4" fill="#7C5CFC" />
    </svg>
  );
}

export function Logo({ compact = false }: { compact?: boolean }) {
  const { session } = useSession();
  return <span className="flex items-center gap-2.5 text-lg font-semibold tracking-tight"><Mark />{compact ? <span className="visually-hidden">{session.brand}</span> : session.brand}</span>;
}
