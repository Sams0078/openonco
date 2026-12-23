"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { deleteRun, getRunDetail, listRuns } from "@/lib/api-client";
import type {
  HistoryEngineFilter,
  ImagingClassificationResult,
  IqaQualityFlag,
  RangeFlag,
  RunDetailItem,
  RunSummaryItem,
} from "@/types/api";

const PAGE_SIZE = 20;

type TabValue = "all" | HistoryEngineFilter;

type ListState =
  | { kind: "loading" }
  | { kind: "ready"; runs: RunSummaryItem[]; total: number; limit: number; offset: number }
  | { kind: "error"; offline: boolean; status: number | null; message: string };

type DetailState =
  | { kind: "closed" }
  | { kind: "loading"; runId: string }
  | { kind: "ready"; detail: RunDetailItem }
  | { kind: "error"; runId: string; message: string };

const TABS: { value: TabValue; label: string }[] = [
  { value: "all", label: "All" },
  { value: "hematology", label: "Hematology (CBC)" },
  { value: "vision", label: "Vision (Imaging)" },
];

const RANGE_BADGE: Record<RangeFlag, string> = {
  low: "border-amber-300 bg-amber-50 text-amber-900",
  normal: "border-emerald-300 bg-emerald-50 text-emerald-800",
  high: "border-red-300 bg-red-50 text-red-800",
};

const QUALITY_BADGE: Record<IqaQualityFlag, string> = {
  pass: "border-emerald-300 bg-emerald-50 text-emerald-800",
  warning: "border-amber-300 bg-amber-50 text-amber-900",
  reject: "border-red-300 bg-red-50 text-red-800",
};

function formatTimestamp(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

function renderCompactSummary(run: RunSummaryItem): string {
  const s = run.summary;
  if (!s) return run.status;
  if (run.engine === "hematology") {
    const abn = typeof s.abnormal_count === "number" ? s.abnormal_count : null;
    const base = typeof s.baseline_id === "string" ? s.baseline_id : "cbc";
    return abn !== null ? `${base} — ${abn} flagged outside draft range` : base;
  }
  if (run.engine === "vision") {
    const q = typeof s.quality_flag === "string" ? s.quality_flag.toUpperCase() : "IQA";
    const fmt = typeof s.image_format === "string" ? s.image_format : "";
    const w = typeof s.width_px === "number" ? s.width_px : null;
    const h = typeof s.height_px === "number" ? s.height_px : null;
    const dims = w !== null && h !== null ? `${w}×${h}` : "";
    let clsNote = "";
    if (s.classification && typeof s.classification === "object") {
      const clsObj = s.classification as Record<string, unknown>;
      if (
        clsObj.status === "completed" &&
        typeof clsObj.predicted_label === "string" &&
        typeof clsObj.top_probability === "number"
      ) {
        clsNote = `BloodMNIST: ${clsObj.predicted_label} (${(clsObj.top_probability * 100).toFixed(1)}%)`;
      } else if (clsObj.status === "abstained") {
        clsNote = "BloodMNIST: Abstained";
      } else if (clsObj.status === "model_unavailable") {
        clsNote = "BloodMNIST: Unavailable";
      }
    }
    return [`IQA: ${q}`, clsNote, fmt, dims].filter(Boolean).join(" · ");
  }
  return run.status;
}

function formatRatio(val: number | null | undefined): string {
  if (val === null || val === undefined) return "Skipped (zero denominator)";
  return val.toFixed(4);
}

export function HistoryWorkspace() {
  const [tab, setTab] = useState<TabValue>("all");
  const [offset, setOffset] = useState(0);
  const [reloadNonce, setReloadNonce] = useState(0);
  const [listState, setListState] = useState<ListState>({ kind: "loading" });
  const [detailState, setDetailState] = useState<DetailState>({ kind: "closed" });
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const engineFilter: HistoryEngineFilter | undefined = tab === "all" ? undefined : tab;
    listRuns({ engine: engineFilter, limit: PAGE_SIZE, offset }).then((res) => {
      if (!active) return;
      if (res.ok) {
        setListState({
          kind: "ready",
          runs: res.data.runs,
          total: res.data.total,
          limit: res.data.limit,
          offset: res.data.offset,
        });
      } else {
        setListState({
          kind: "error",
          offline: res.offline,
          status: res.status,
          message: res.message,
        });
      }
    });
    return () => {
      active = false;
    };
  }, [tab, offset, reloadNonce]);

  function handleSelectTab(nextTab: TabValue) {
    if (nextTab === tab) return;
    setActionError(null);
    setDetailState({ kind: "closed" });
    setListState({ kind: "loading" });
    setOffset(0);
    setTab(nextTab);
  }

  function handleChangePage(nextOffset: number) {
    setActionError(null);
    setListState({ kind: "loading" });
    setOffset(Math.max(0, nextOffset));
  }

  function handleRefresh() {
    setActionError(null);
    setListState({ kind: "loading" });
    setReloadNonce((n) => n + 1);
  }

  async function handleViewDetail(runId: string) {
    if (
      (detailState.kind === "ready" && detailState.detail.run_id === runId) ||
      (detailState.kind === "loading" && detailState.runId === runId)
    ) {
      setDetailState({ kind: "closed" });
      return;
    }
    setActionError(null);
    setDetailState({ kind: "loading", runId });
    const res = await getRunDetail(runId);
    if (res.ok) {
      setDetailState({ kind: "ready", detail: res.data.run });
    } else {
      setDetailState({
        kind: "error",
        runId,
        message: res.offline ? "API Offline — could not fetch run detail." : res.message,
      });
    }
  }

  async function handleDelete(runId: string) {
    setActionError(null);
    setDeletingId(runId);
    const res = await deleteRun(runId);
    setDeletingId(null);

    if (!res.ok) {
      setActionError(
        res.offline
          ? "API Offline — could not delete run."
          : `Failed to delete run: ${res.message}`,
      );
      return;
    }

    if (
      (detailState.kind === "ready" && detailState.detail.run_id === runId) ||
      (detailState.kind === "loading" && detailState.runId === runId)
    ) {
      setDetailState({ kind: "closed" });
    }

    // If we deleted the last row on a non-zero page, step back one page.
    if (listState.kind === "ready" && listState.runs.length === 1 && offset >= PAGE_SIZE) {
      handleChangePage(offset - PAGE_SIZE);
    } else {
      setListState({ kind: "loading" });
      setReloadNonce((n) => n + 1);
    }
  }

  async function handleCopyId(runId: string) {
    try {
      await navigator.clipboard.writeText(runId);
      setCopiedId(runId);
      setTimeout(() => {
        setCopiedId((curr) => (curr === runId ? null : curr));
      }, 1500);
    } catch {
      // Clipboard API restricted in some contexts; tooltip still shows full ID.
    }
  }

  const activeDetailId =
    detailState.kind === "ready"
      ? detailState.detail.run_id
      : detailState.kind === "loading"
        ? detailState.runId
        : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Analysis Run History</h1>
          <p className="mt-1 text-sm text-slate-600">
            Persisted PostgreSQL research runs across Hematology (CBC) and Blood-Smear Vision (IQA
            metadata only — zero raw image bytes stored).
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {/* Filter tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3">
        {TABS.map((item) => {
          const active = tab === item.value;
          return (
            <button
              key={item.value}
              type="button"
              onClick={() => handleSelectTab(item.value)}
              className={`rounded border px-3 py-1.5 text-xs font-medium ${
                active
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {actionError && (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-3 text-xs text-red-900"
        >
          {actionError}
        </div>
      )}

      {listState.kind === "loading" && (
        <div className="rounded border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading analysis run history…
        </div>
      )}

      {listState.kind === "error" && (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <p className="font-semibold">
            {listState.offline
              ? "API Offline — could not load run history"
              : `History query failed${listState.status ? ` (HTTP ${listState.status})` : ""}`}
          </p>
          <p className="mt-1 text-red-800">
            {listState.offline ? (
              <>
                Ensure PostgreSQL is running and start FastAPI via{" "}
                <code>uv run uvicorn app.main:app</code> inside <code>apps/api</code>.
              </>
            ) : (
              listState.message
            )}
          </p>
        </div>
      )}

      {listState.kind === "ready" && listState.runs.length === 0 && (
        <div className="rounded border border-slate-200 bg-white p-6 text-sm text-slate-600">
          <p className="font-medium text-slate-900">No persisted analysis runs found.</p>
          <p className="mt-1 text-xs text-slate-600">
            Submit a synthetic CBC panel or blood-smear image to persist a research run to
            PostgreSQL.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/cbc"
              className="rounded border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100"
            >
              Go to CBC Analysis
            </Link>
            <Link
              href="/imaging"
              className="rounded border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100"
            >
              Go to Blood Smear Imaging
            </Link>
          </div>
        </div>
      )}

      {listState.kind === "ready" && listState.runs.length > 0 && (
        <div className="space-y-3">
          <div className="overflow-x-auto rounded border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="p-3">Timestamp</th>
                  <th className="p-3">Engine</th>
                  <th className="p-3">Run ID</th>
                  <th className="p-3">Subject Ref</th>
                  <th className="p-3">Summary</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {listState.runs.map((run) => {
                  const isViewing = activeDetailId === run.run_id;
                  const isDeleting = deletingId === run.run_id;
                  return (
                    <tr
                      key={run.run_id}
                      className={`border-t border-slate-100 ${isViewing ? "bg-slate-50" : ""}`}
                    >
                      <td className="whitespace-nowrap p-3 font-mono text-xs text-slate-600">
                        {formatTimestamp(run.created_at)}
                      </td>
                      <td className="p-3">
                        <span className="inline-block rounded border border-slate-300 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-800">
                          {run.engine}
                        </span>
                      </td>
                      <td className="p-3">
                        <div className="flex items-center gap-1.5">
                          <span
                            title={run.run_id}
                            className="font-mono text-xs text-slate-900"
                          >
                            {run.run_id.slice(0, 8)}…
                          </span>
                          <button
                            type="button"
                            onClick={() => handleCopyId(run.run_id)}
                            title="Copy full Run ID"
                            className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] text-slate-600 hover:bg-slate-100"
                          >
                            {copiedId === run.run_id ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </td>
                      <td className="p-3 font-mono text-xs text-slate-600">
                        {run.subject_ref ?? "—"}
                      </td>
                      <td className="p-3 text-xs text-slate-700">{renderCompactSummary(run)}</td>
                      <td className="whitespace-nowrap p-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleViewDetail(run.run_id)}
                            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                          >
                            {isViewing ? "Hide" : "View"}
                          </button>
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => handleDelete(run.run_id)}
                            className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                          >
                            {isDeleting ? "Deleting…" : "Delete"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>
              Showing {listState.offset + 1}–{listState.offset + listState.runs.length} of{" "}
              {listState.total} runs
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={listState.offset === 0}
                onClick={() => handleChangePage(listState.offset - PAGE_SIZE)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={listState.offset + listState.limit >= listState.total}
                onClick={() => handleChangePage(listState.offset + PAGE_SIZE)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Inline Detail Drawer / Panel */}
      {detailState.kind === "loading" && (
        <section className="rounded border border-slate-300 bg-white p-4 text-xs text-slate-500">
          Loading detail for run <code>{detailState.runId}</code>…
        </section>
      )}

      {detailState.kind === "error" && (
        <section className="rounded border border-red-300 bg-red-50 p-4 text-xs text-red-900">
          Could not load detail for <code>{detailState.runId}</code>: {detailState.message}
        </section>
      )}

      {detailState.kind === "ready" && (
        <section className="space-y-4 rounded border border-slate-300 bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Run Detail — <span className="font-mono">{detailState.detail.run_id}</span>
              </h2>
              <p className="mt-0.5 text-xs text-slate-600">
                Engine: <code>{detailState.detail.engine}</code> · Created:{" "}
                {formatTimestamp(detailState.detail.created_at)} · Subject Ref:{" "}
                <code>{detailState.detail.subject_ref ?? "none"}</code> · Research Only:{" "}
                <code>true</code>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setDetailState({ kind: "closed" })}
              className="rounded border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Close Detail
            </button>
          </div>

          {/* Linked CBC record view */}
          {detailState.detail.cbc_record && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-4 text-xs text-slate-600">
                <span>
                  Age bucket: <code>{detailState.detail.cbc_record.age_bucket ?? "unspecified"}</code>
                </span>
                <span>
                  Sex bucket: <code>{detailState.detail.cbc_record.sex_bucket ?? "unspecified"}</code>
                </span>
                {detailState.detail.cbc_record.analytes.reference_range_note && (
                  <span>
                    Scope: {detailState.detail.cbc_record.analytes.reference_range_note}
                  </span>
                )}
              </div>

              {detailState.detail.cbc_record.analytes.normalized && (
                <div className="overflow-x-auto rounded border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <tr>
                        <th className="p-2.5">Analyte</th>
                        <th className="p-2.5">Submitted Input</th>
                        <th className="p-2.5">Canonical Value</th>
                        <th className="p-2.5">Draft Adult Range</th>
                        <th className="p-2.5">Flag</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(detailState.detail.cbc_record.analytes.normalized).map(
                        ([name, entry]) => {
                          const inputMeta =
                            detailState.detail.cbc_record?.analytes.input_metadata?.[name];
                          return (
                            <tr key={name} className="border-t border-slate-100">
                              <td className="p-2.5 font-medium uppercase text-slate-900">{name}</td>
                              <td className="p-2.5 font-mono text-slate-600">
                                {inputMeta
                                  ? `${inputMeta.input_value} ${inputMeta.input_unit}${
                                      inputMeta.unit_converted ? " (converted)" : ""
                                    }`
                                  : "—"}
                              </td>
                              <td className="p-2.5 font-mono font-medium text-slate-900">
                                {entry.value} {entry.canonical_unit}
                              </td>
                              <td className="p-2.5 font-mono text-slate-600">
                                {entry.reference_low} – {entry.reference_high}{" "}
                                {entry.canonical_unit}
                              </td>
                              <td className="p-2.5">
                                <span
                                  className={`inline-block rounded border px-2 py-0.5 text-[11px] font-medium uppercase ${
                                    RANGE_BADGE[entry.flag] ?? "border-slate-300 bg-slate-50"
                                  }`}
                                >
                                  {entry.flag}
                                </span>
                              </td>
                            </tr>
                          );
                        },
                      )}
                    </tbody>
                  </table>
                </div>
              )}

              {detailState.detail.cbc_record.derived && (
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                    <dt className="text-slate-500">NLR</dt>
                    <dd className="mt-1 font-mono font-semibold text-slate-900">
                      {formatRatio(detailState.detail.cbc_record.derived.nlr)}
                    </dd>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                    <dt className="text-slate-500">PLR</dt>
                    <dd className="mt-1 font-mono font-semibold text-slate-900">
                      {formatRatio(detailState.detail.cbc_record.derived.plr)}
                    </dd>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                    <dt className="text-slate-500">WBC / Platelet Index</dt>
                    <dd className="mt-1 font-mono font-semibold text-slate-900">
                      {formatRatio(detailState.detail.cbc_record.derived.wbc_to_platelet)}
                    </dd>
                  </div>
                </dl>
              )}
            </div>
          )}

          {/* Linked Imaging record view */}
          {detailState.detail.imaging_record && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                {detailState.detail.imaging_record.iqa?.quality_flag && (
                  <span
                    className={`rounded border px-2 py-0.5 text-xs font-semibold uppercase ${
                      QUALITY_BADGE[detailState.detail.imaging_record.iqa.quality_flag] ??
                      "border-slate-300 bg-slate-50"
                    }`}
                  >
                    Quality: {detailState.detail.imaging_record.iqa.quality_flag}
                  </span>
                )}
                {detailState.detail.imaging_record.iqa?.exif_stripped && (
                  <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
                    EXIF Stripped (No Raw Bytes Stored)
                  </span>
                )}
              </div>

              <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <dt className="text-slate-500">Format &amp; Dimensions</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {detailState.detail.imaging_record.image_format} —{" "}
                    {detailState.detail.imaging_record.width_px} ×{" "}
                    {detailState.detail.imaging_record.height_px} px
                  </dd>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <dt className="text-slate-500">Blur / Focus Score</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {detailState.detail.imaging_record.iqa?.blur_score?.toFixed(2) ?? "—"}
                  </dd>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <dt className="text-slate-500">Brightness / Contrast</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {detailState.detail.imaging_record.iqa?.brightness_mean?.toFixed(1) ?? "—"} /{" "}
                    {detailState.detail.imaging_record.iqa?.contrast_std?.toFixed(2) ?? "—"}
                  </dd>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <dt className="text-slate-500">Compute Device</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {detailState.detail.imaging_record.iqa?.device_ready?.selected_device ?? "—"}
                  </dd>
                </div>
                <div className="col-span-2 rounded border border-slate-200 bg-slate-50 p-3 sm:col-span-4">
                  <dt className="text-slate-500">Image SHA-256 Digest</dt>
                  <dd className="mt-1 break-all font-mono text-slate-900">
                    {detailState.detail.imaging_record.image_sha256}
                  </dd>
                </div>
              </dl>

              {detailState.detail.imaging_record.iqa?.issues &&
                detailState.detail.imaging_record.iqa.issues.length > 0 && (
                  <div className="rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    <p className="font-semibold">Recorded IQA Issues:</p>
                    <ul className="mt-1 list-disc space-y-1 pl-4">
                      {detailState.detail.imaging_record.iqa.issues.map((issue) => (
                        <li key={issue}>{issue}</li>
                      ))}
                    </ul>
                  </div>
                )}

              {(() => {
                const persistedCls: ImagingClassificationResult | null =
                  detailState.detail.imaging_record.classification ??
                  detailState.detail.imaging_record.iqa?.classification ??
                  null;
                if (!persistedCls) return null;

                const sorted = [...(persistedCls.classes ?? [])].sort(
                  (a, b) => b.probability - a.probability,
                );

                return (
                  <div className="space-y-3 rounded border border-slate-200 bg-slate-50 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-slate-900">
                          Single-Cell Classification (BloodMNIST ONNX)
                        </span>
                        <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-700">
                          {persistedCls.model_key} v{persistedCls.model_version}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {persistedCls.sha256_verified && (
                          <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
                            SHA-256 Verified
                          </span>
                        )}
                        {persistedCls.temperature !== null && (
                          <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-700">
                            T = {persistedCls.temperature}
                          </span>
                        )}
                        <span className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-semibold uppercase text-slate-700">
                          {persistedCls.status}
                        </span>
                      </div>
                    </div>

                    {persistedCls.status === "completed" &&
                      persistedCls.predicted_label &&
                      persistedCls.top_probability !== null && (
                        <div className="space-y-3">
                          <p className="text-slate-800">
                            Top Predicted Class:{" "}
                            <strong className="text-slate-900">
                              {persistedCls.predicted_label}
                            </strong>{" "}
                            <span className="font-mono text-slate-600">
                              ({persistedCls.predicted_class},{" "}
                              {(persistedCls.top_probability * 100).toFixed(2)}%)
                            </span>
                          </p>
                          {sorted.length > 0 && (
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {sorted.map((item) => {
                                const isTop = item.class_key === persistedCls.predicted_class;
                                const pct = Math.max(0.5, Math.min(100, item.probability * 100));
                                return (
                                  <div
                                    key={item.class_key}
                                    className="rounded border border-slate-200 bg-white p-2"
                                  >
                                    <div className="flex items-center justify-between">
                                      <span
                                        className={
                                          isTop
                                            ? "font-semibold text-slate-900"
                                            : "text-slate-700"
                                        }
                                      >
                                        {item.label}
                                      </span>
                                      <span className="font-mono text-slate-700">
                                        {(item.probability * 100).toFixed(2)}%
                                      </span>
                                    </div>
                                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded bg-slate-100">
                                      <div
                                        style={{ width: `${pct}%` }}
                                        className={`h-full rounded ${
                                          isTop ? "bg-slate-900" : "bg-slate-400"
                                        }`}
                                      />
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}

                    {persistedCls.status !== "completed" && (
                      <p className="text-slate-700">{persistedCls.message}</p>
                    )}

                    <p className="text-[11px] text-slate-600">{persistedCls.ood_warning}</p>
                  </div>
                );
              })()}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
