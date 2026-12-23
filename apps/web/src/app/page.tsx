import { HealthCard } from "@/components/HealthCard";
import { StatusBadge } from "@/components/StatusBadge";

// Statuses use the repository taxonomy; only verified work is labelled Implemented.
const MILESTONES: { item: string; milestone: string; status: string }[] = [
  { item: "Repository skeleton, docs, manifest schema", milestone: "M0", status: "Implemented" },
  { item: "FastAPI core: /health, /models, error envelope", milestone: "M1", status: "Implemented" },
  { item: "Model registry loader (SHA-256, fail-closed)", milestone: "M1", status: "Implemented" },
  {
    item: "PostgreSQL schema + Alembic migrations",
    milestone: "M1",
    status: "Implemented",
  },
  { item: "This web shell", milestone: "M1", status: "Implemented" },
  { item: "CI workflows (api-ci, web-ci)", milestone: "M1", status: "Implemented" },
  {
    item: "Deterministic CBC baseline engine (rule_baseline_v0) + /cbc workspace",
    milestone: "M2",
    status: "Implemented",
  },
  {
    item: "Vision EXIF-safe upload & IQA baseline (iqa_baseline_v0) + /imaging workspace",
    milestone: "M3",
    status: "Implemented",
  },
  {
    item: "Analysis run history API (/runs) + interactive /history workspace",
    milestone: "M4",
    status: "Implemented",
  },
  {
    item: "Offline BloodMNIST PyTorch training, calibration & SHA-256 manifest export",
    milestone: "M5",
    status: "Implemented",
  },
  {
    item: "SHA-256 verified BloodMNIST ONNX Runtime single-cell inference in /imaging",
    milestone: "M5.2",
    status: "Implemented",
  },
  {
    item: "Offline trained CBC hematology & leukemia/smear ML classifiers",
    milestone: "V1.0+",
    status: "Planned",
  },
  {
    item: "Dockerfiles & Docker Compose local release packaging",
    milestone: "M4",
    status: "Planned",
  },
];

export default function OverviewPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">OpenOnco</h1>
        <p className="mt-1 text-sm text-slate-600">
          Open-source, local-first research platform for blood-cancer screening research. Research
          software only — not a medical device.
        </p>
      </div>

      <HealthCard />

      <section>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Prototype milestone status</h2>
        <table className="w-full border border-slate-200 bg-white text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="p-2">Deliverable</th>
              <th className="p-2">Milestone</th>
              <th className="p-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {MILESTONES.map((row) => (
              <tr key={row.item} className="border-t border-slate-200">
                <td className="p-2">{row.item}</td>
                <td className="p-2">{row.milestone}</td>
                <td className="p-2">
                  <StatusBadge label={row.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
