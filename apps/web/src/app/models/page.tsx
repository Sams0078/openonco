import { ModelsList } from "@/components/ModelsList";

export default function ModelsPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-slate-900">Models</h1>
      <ModelsList />
    </div>
  );
}
