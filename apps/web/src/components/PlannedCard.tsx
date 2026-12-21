import { StatusBadge } from "@/components/StatusBadge";

export function PlannedCard({
  title,
  milestone,
  description,
}: {
  title: string;
  milestone: string;
  description: string;
}) {
  return (
    <div>
      <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
      <div className="mt-4 rounded border border-slate-200 bg-white p-4">
        <StatusBadge label="Planned" />
        <span className="ml-2 text-sm text-slate-600">{milestone}</span>
        <p className="mt-3 text-sm text-slate-600">{description}</p>
      </div>
    </div>
  );
}
