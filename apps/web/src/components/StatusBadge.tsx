const STYLES: Record<string, string> = {
  Implemented: "border-emerald-300 bg-emerald-50 text-emerald-800",
  "In Development": "border-sky-300 bg-sky-50 text-sky-800",
  Planned: "border-slate-300 bg-slate-50 text-slate-700",
};

export function StatusBadge({ label }: { label: string }) {
  return (
    <span
      className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${
        STYLES[label] ?? STYLES.Planned
      }`}
    >
      {label}
    </span>
  );
}
