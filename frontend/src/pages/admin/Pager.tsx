export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.ceil(total / size);
  if (pages < 2) return null;
  return <div className="flex items-center gap-3"><button className="btn" disabled={!page} onClick={() => onPage(page - 1)}>Back</button><span className="num text-muted">Page {page + 1} of {pages}</span><button className="btn" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>Next</button></div>;
}
