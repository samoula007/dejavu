/** Every test on one scale, sorted, so the weak spots are at the bottom. */
export function Tests({ rows }: { rows: { name: string; found: number; n: number }[] }) {
  return (
    <ol>{[...rows].sort((a, b) => b.found / b.n - a.found / a.n).map((r) => (
      <li key={r.name} className="data grid grid-cols-[1fr_auto] items-center gap-x-4 py-1 text-small sm:grid-cols-[17rem_1fr_7rem]">
        <span>{r.name}</span>
        <span aria-hidden="true" className="relative order-3 col-span-2 block h-2 bg-field sm:order-none sm:col-span-1 sm:h-3"><span className="absolute inset-y-0 left-0 bg-ink" style={{ width: `${(r.found / r.n) * 100}%` }} /></span>
        <span className="text-right whitespace-nowrap">{r.found} of {r.n}</span>
      </li>))}</ol>
  );
}
