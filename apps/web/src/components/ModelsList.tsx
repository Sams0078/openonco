"use client";

import { useEffect, useState } from "react";
import { getModels } from "@/lib/api-client";
import type { ModelSummary } from "@/types/api";

type State =
  | { kind: "loading" }
  | { kind: "ready"; models: ModelSummary[] }
  | { kind: "error"; offline: boolean; message: string };

export function ModelsList() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    getModels().then((result) => {
      if (!active) return;
      if (result.ok) setState({ kind: "ready", models: result.data.models });
      else setState({ kind: "error", offline: result.offline, message: result.message });
    });
    return () => {
      active = false;
    };
  }, []);

  if (state.kind === "loading") return <p className="text-sm text-slate-500">Loading…</p>;
  if (state.kind === "error") {
    return (
      <p className="text-sm text-red-700">
        {state.offline ? "API Offline — cannot list models." : `Error: ${state.message}`}
      </p>
    );
  }
  if (state.models.length === 0) {
    return (
      <div className="rounded border border-slate-200 bg-white p-4 text-sm text-slate-600">
        No verified models are registered. Models appear here only after a manifest in{" "}
        <code>models/registry/</code> passes schema and SHA-256 verification (first trained models
        are planned for M2/M3).
      </div>
    );
  }
  return (
    <table className="w-full border border-slate-200 bg-white text-left text-sm">
      <thead className="bg-slate-50 text-slate-600">
        <tr>
          <th className="p-2">Model</th>
          <th className="p-2">Engine</th>
          <th className="p-2">Version</th>
          <th className="p-2">Status</th>
        </tr>
      </thead>
      <tbody>
        {state.models.map((m) => (
          <tr key={m.model_id} className="border-t border-slate-200">
            <td className="p-2 font-mono text-xs">{m.model_id}</td>
            <td className="p-2">{m.engine}</td>
            <td className="p-2">{m.version}</td>
            <td className="p-2">{m.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
