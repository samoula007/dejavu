/** Quotes a cell, and stops spreadsheets from running text that starts like a formula. */
export function cell(v: string | number | boolean | null | undefined): string {
  if (v === null || v === undefined) return "";
  if (typeof v !== "string") return String(v);
  const s = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v;
  return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}
export const line = (cells: Parameters<typeof cell>[0][]) => cells.map(cell).join(",") + "\r\n";
