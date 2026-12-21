"use client";

import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api-client";
import type { HealthResponse } from "@/types/api";

type State =
  | { kind: "loading" }
  | { kind: "online"; data: HealthResponse }
  | { kind: "degraded"; message: string }
  | { kind: "offline" };

export function HealthCard() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let active = true;
    getHealth().then((result) => {
      if (!active) return;
      if (result.ok) setState({ kind: "online", data: result.data });
      else if (result.offline) setState({ kind: "offline" });
      else setState({ kind: "degraded", message: result.message });
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section className="rounded border border-slate-200 bg-white p-4">
      <h2 className="text-sm font-semibold text-slate-900">API status</h2>
      {state.kind === "loading" && <p className="mt-2 text-sm text-slate-500">Checking…</p>}
      {state.kind === "offline" && (
        <p className="mt-2 text-sm text-red-700">
          API Offline — start FastAPI (<code>uv run uvicorn app.main:app</code> in{" "}
          <code>apps/api</code>).
        </p>
      )}
      {state.kind === "degraded" && (
        <p className="mt-2 text-sm text-amber-800">API reachable but unhealthy: {state.message}</p>
      )}
      {state.kind === "online" && (
        <dl className="mt-2 grid grid-cols-3 gap-4 text-sm">
          <div>
            <dt className="text-slate-500">API</dt>
            <dd className="font-medium text-emerald-700">Online</dd>
          </div>
          <div>
            <dt className="text-slate-500">Database</dt>
            <dd className="font-medium text-emerald-700">{state.data.database.status}</dd>
          </div>
          <div>
            <dt className="text-slate-500">Registered models</dt>
            <dd className="font-medium text-slate-900">{state.data.registry.loaded_models}</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
