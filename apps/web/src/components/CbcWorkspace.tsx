"use client";

import { type FormEvent, useState } from "react";
import { analyzeCbc } from "@/lib/api-client";
import type {
  AgeBucket,
  ApiErrorDetail,
  CbcAnalyzeRequest,
  CbcAnalyzeResponse,
  CellCountUnit,
  HgbUnit,
  McvUnit,
  RangeFlag,
  RbcUnit,
  SexBucket,
} from "@/types/api";

type FormState = {
  wbc: string;
  wbcUnit: CellCountUnit;
  neutrophils: string;
  neutrophilsUnit: CellCountUnit;
  lymphocytes: string;
  lymphocytesUnit: CellCountUnit;
  hemoglobin: string;
  hemoglobinUnit: HgbUnit;
  platelets: string;
  plateletsUnit: CellCountUnit;
  rbc: string;
  rbcUnit: RbcUnit;
  mcv: string;
  mcvUnit: McvUnit;
  ageBucket: AgeBucket | "";
  sexBucket: SexBucket | "";
  subjectRef: string;
};

const EMPTY_FORM: FormState = {
  wbc: "",
  wbcUnit: "10^9/L",
  neutrophils: "",
  neutrophilsUnit: "10^9/L",
  lymphocytes: "",
  lymphocytesUnit: "10^9/L",
  hemoglobin: "",
  hemoglobinUnit: "g/dL",
  platelets: "",
  plateletsUnit: "10^9/L",
  rbc: "",
  rbcUnit: "10^12/L",
  mcv: "",
  mcvUnit: "fL",
  ageBucket: "",
  sexBucket: "",
  subjectRef: "",
};

// Strictly synthetic non-patient fixture (`SYNTHETIC_DEMO`) exercising unit conversions & flags.
const SYNTHETIC_EXAMPLE: FormState = {
  wbc: "13.4",
  wbcUnit: "10^9/L",
  neutrophils: "9.8",
  neutrophilsUnit: "10^9/L",
  lymphocytes: "1.1",
  lymphocytesUnit: "10^9/L",
  hemoglobin: "108",
  hemoglobinUnit: "g/L",
  platelets: "142000",
  plateletsUnit: "/µL",
  rbc: "3.7",
  rbcUnit: "10^12/L",
  mcv: "88",
  mcvUnit: "fL",
  ageBucket: "50-59",
  sexBucket: "female",
  subjectRef: "SYNTHETIC_DEMO_001",
};

const AGE_BUCKETS: AgeBucket[] = ["18-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+"];
const SEX_BUCKETS: SexBucket[] = ["female", "male", "unknown"];

const FLAG_STYLES: Record<RangeFlag, string> = {
  low: "border-amber-300 bg-amber-50 text-amber-900",
  normal: "border-emerald-300 bg-emerald-50 text-emerald-800",
  high: "border-red-300 bg-red-50 text-red-800",
};

function FlagBadge({ flag }: { flag: RangeFlag }) {
  return (
    <span
      className={`inline-block rounded border px-2 py-0.5 text-xs font-medium uppercase tracking-wide ${FLAG_STYLES[flag]}`}
    >
      {flag}
    </span>
  );
}

function formatRatio(value: number | null): string {
  return value === null ? "Skipped (zero denominator)" : value.toFixed(4);
}

export function CbcWorkspace() {
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [syntheticLoaded, setSyntheticLoaded] = useState(false);
  const [response, setResponse] = useState<CbcAnalyzeResponse | null>(null);
  const [errorBanner, setErrorBanner] = useState<{
    offline: boolean;
    status: number | null;
    message: string;
    details?: ApiErrorDetail[] | null;
  } | null>(null);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleLoadSynthetic() {
    setForm(SYNTHETIC_EXAMPLE);
    setSyntheticLoaded(true);
    setErrorBanner(null);
  }

  function handleReset() {
    setForm(EMPTY_FORM);
    setSyntheticLoaded(false);
    setResponse(null);
    setErrorBanner(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorBanner(null);

    const numericEntries = [
      ["wbc", form.wbc],
      ["neutrophils", form.neutrophils],
      ["lymphocytes", form.lymphocytes],
      ["hemoglobin", form.hemoglobin],
      ["platelets", form.platelets],
      ["rbc", form.rbc],
      ["mcv", form.mcv],
    ] as const;

    for (const [label, raw] of numericEntries) {
      if (raw.trim() === "" || !Number.isFinite(Number(raw))) {
        setErrorBanner({
          offline: false,
          status: null,
          message: `Please enter a finite numeric value for ${label.toUpperCase()}.`,
        });
        return;
      }
    }

    const payload: CbcAnalyzeRequest = {
      wbc: { value: Number(form.wbc), unit: form.wbcUnit },
      neutrophils: { value: Number(form.neutrophils), unit: form.neutrophilsUnit },
      lymphocytes: { value: Number(form.lymphocytes), unit: form.lymphocytesUnit },
      hemoglobin: { value: Number(form.hemoglobin), unit: form.hemoglobinUnit },
      platelets: { value: Number(form.platelets), unit: form.plateletsUnit },
      rbc: { value: Number(form.rbc), unit: form.rbcUnit },
      mcv: { value: Number(form.mcv), unit: form.mcvUnit },
      age_bucket: form.ageBucket || null,
      sex_bucket: form.sexBucket || null,
      subject_ref: form.subjectRef.trim() || null,
    };

    setSubmitting(true);
    const result = await analyzeCbc(payload);
    setSubmitting(false);

    if (result.ok) {
      setResponse(result.data);
    } else {
      setResponse(null);
      setErrorBanner({
        offline: result.offline,
        status: result.status,
        message: result.message,
        details: result.details,
      });
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">CBC Hematology Analysis</h1>
          <p className="mt-1 text-sm text-slate-600">
            Deterministic non-ML baseline (<code>rule_baseline_v0</code>) — general adult research
            reference range (draft — not for clinical diagnosis).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleLoadSynthetic}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            Load Synthetic Example
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
          >
            Clear
          </button>
        </div>
      </div>

      {syntheticLoaded && (
        <div className="rounded border border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-700">
          <strong>Synthetic fixture loaded (SYNTHETIC_DEMO_001):</strong> artificial values only
          (includes <code>g/L</code> and <code>/µL</code> inputs to exercise canonical unit
          conversion). Never enter real patient records or PHI.
        </div>
      )}

      {errorBanner && (
        <div
          role="alert"
          className="rounded border border-red-300 bg-red-50 p-4 text-sm text-red-900"
        >
          <p className="font-semibold">
            {errorBanner.offline
              ? "API Offline — could not reach FastAPI backend"
              : `Analysis rejected${errorBanner.status ? ` (HTTP ${errorBanner.status})` : ""}`}
          </p>
          <p className="mt-1 text-red-800">
            {errorBanner.offline ? (
              <>
                Ensure PostgreSQL is running and start FastAPI via{" "}
                <code>uv run uvicorn app.main:app</code> inside <code>apps/api</code>.
              </>
            ) : (
              errorBanner.message
            )}
          </p>
          {errorBanner.details && errorBanner.details.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-red-800">
              {errorBanner.details.map((item, idx) => (
                <li key={`${item.loc.join(".")}-${idx}`}>
                  <code>{item.loc.filter((p) => p !== "body").join(".") || "request"}</code>:{" "}
                  {item.msg}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="space-y-5 rounded border border-slate-200 bg-white p-5"
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {/* WBC */}
          <div>
            <label htmlFor="cbc-wbc" className="block text-xs font-medium text-slate-700">
              WBC
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-wbc"
                type="number"
                step="any"
                required
                value={form.wbc}
                onChange={(e) => updateField("wbc", e.target.value)}
                placeholder="6.5"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="WBC unit"
                value={form.wbcUnit}
                onChange={(e) => updateField("wbcUnit", e.target.value as CellCountUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="10^9/L">10^9/L</option>
                <option value="/µL">/µL</option>
              </select>
            </div>
          </div>

          {/* Neutrophils */}
          <div>
            <label htmlFor="cbc-neutrophils" className="block text-xs font-medium text-slate-700">
              Neutrophils (ANC)
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-neutrophils"
                type="number"
                step="any"
                required
                value={form.neutrophils}
                onChange={(e) => updateField("neutrophils", e.target.value)}
                placeholder="3.9"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="Neutrophils unit"
                value={form.neutrophilsUnit}
                onChange={(e) => updateField("neutrophilsUnit", e.target.value as CellCountUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="10^9/L">10^9/L</option>
                <option value="/µL">/µL</option>
              </select>
            </div>
          </div>

          {/* Lymphocytes */}
          <div>
            <label htmlFor="cbc-lymphocytes" className="block text-xs font-medium text-slate-700">
              Lymphocytes (ALC)
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-lymphocytes"
                type="number"
                step="any"
                required
                value={form.lymphocytes}
                onChange={(e) => updateField("lymphocytes", e.target.value)}
                placeholder="2.0"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="Lymphocytes unit"
                value={form.lymphocytesUnit}
                onChange={(e) => updateField("lymphocytesUnit", e.target.value as CellCountUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="10^9/L">10^9/L</option>
                <option value="/µL">/µL</option>
              </select>
            </div>
          </div>

          {/* Hemoglobin */}
          <div>
            <label htmlFor="cbc-hemoglobin" className="block text-xs font-medium text-slate-700">
              Hemoglobin
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-hemoglobin"
                type="number"
                step="any"
                required
                value={form.hemoglobin}
                onChange={(e) => updateField("hemoglobin", e.target.value)}
                placeholder="14.2"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="Hemoglobin unit"
                value={form.hemoglobinUnit}
                onChange={(e) => updateField("hemoglobinUnit", e.target.value as HgbUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="g/dL">g/dL</option>
                <option value="g/L">g/L</option>
              </select>
            </div>
          </div>

          {/* Platelets */}
          <div>
            <label htmlFor="cbc-platelets" className="block text-xs font-medium text-slate-700">
              Platelets
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-platelets"
                type="number"
                step="any"
                required
                value={form.platelets}
                onChange={(e) => updateField("platelets", e.target.value)}
                placeholder="240"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="Platelets unit"
                value={form.plateletsUnit}
                onChange={(e) => updateField("plateletsUnit", e.target.value as CellCountUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="10^9/L">10^9/L</option>
                <option value="/µL">/µL</option>
              </select>
            </div>
          </div>

          {/* RBC */}
          <div>
            <label htmlFor="cbc-rbc" className="block text-xs font-medium text-slate-700">
              RBC
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-rbc"
                type="number"
                step="any"
                required
                value={form.rbc}
                onChange={(e) => updateField("rbc", e.target.value)}
                placeholder="4.8"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <select
                aria-label="RBC unit"
                value={form.rbcUnit}
                onChange={(e) => updateField("rbcUnit", e.target.value as RbcUnit)}
                className="rounded-r border border-l-0 border-slate-300 bg-slate-50 px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="10^12/L">10^12/L</option>
                <option value="million/µL">million/µL</option>
              </select>
            </div>
          </div>

          {/* MCV */}
          <div>
            <label htmlFor="cbc-mcv" className="block text-xs font-medium text-slate-700">
              MCV
            </label>
            <div className="mt-1 flex">
              <input
                id="cbc-mcv"
                type="number"
                step="any"
                required
                value={form.mcv}
                onChange={(e) => updateField("mcv", e.target.value)}
                placeholder="89"
                className="w-full rounded-l border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
              <span className="inline-flex items-center rounded-r border border-l-0 border-slate-300 bg-slate-50 px-3 py-1.5 text-xs text-slate-700">
                fL
              </span>
            </div>
          </div>

          {/* Optional Sex Bucket */}
          <div>
            <label htmlFor="cbc-sex" className="block text-xs font-medium text-slate-700">
              Sex bucket (optional, for HGB/RBC draft intervals)
            </label>
            <select
              id="cbc-sex"
              value={form.sexBucket}
              onChange={(e) => updateField("sexBucket", e.target.value as SexBucket | "")}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
            >
              <option value="">Unspecified (combined adult range)</option>
              {SEX_BUCKETS.map((bucket) => (
                <option key={bucket} value={bucket}>
                  {bucket}
                </option>
              ))}
            </select>
          </div>

          {/* Optional Age Bucket */}
          <div>
            <label htmlFor="cbc-age" className="block text-xs font-medium text-slate-700">
              Coarse age bucket (optional)
            </label>
            <select
              id="cbc-age"
              value={form.ageBucket}
              onChange={(e) => updateField("ageBucket", e.target.value as AgeBucket | "")}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
            >
              <option value="">Unspecified</option>
              {AGE_BUCKETS.map((bucket) => (
                <option key={bucket} value={bucket}>
                  {bucket}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 pt-4">
          <div className="flex items-center gap-2">
            <label htmlFor="cbc-subject-ref" className="text-xs font-medium text-slate-600">
              Opaque subject ref (optional, no PHI):
            </label>
            <input
              id="cbc-subject-ref"
              type="text"
              maxLength={128}
              value={form.subjectRef}
              onChange={(e) => updateField("subjectRef", e.target.value)}
              placeholder="SYNTHETIC_DEMO_001"
              className="rounded border border-slate-300 px-2.5 py-1 text-xs font-mono text-slate-800"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="rounded border border-slate-900 bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {submitting ? "Analyzing & Saving…" : "Run Baseline Analysis"}
          </button>
        </div>
      </form>

      {response && (
        <div className="space-y-5">
          {/* Run summary header */}
          <section className="rounded border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">Baseline Run Summary</h2>
              <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
                {response.baseline.baseline_id}
              </span>
            </div>
            <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
              <div>
                <dt className="text-slate-500">Saved Run ID</dt>
                <dd className="mt-0.5 break-all font-mono text-slate-900">{response.run_id}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Flags Outside Draft Range</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {response.result.summary.abnormal_count} of {response.result.analytes.length}{" "}
                  analytes
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Reference Scope</dt>
                <dd className="mt-0.5 text-slate-700">
                  {response.baseline.reference_range_note}
                </dd>
              </div>
            </dl>
          </section>

          {/* Normalized CBC analytes table */}
          <section className="overflow-x-auto rounded border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="p-3">Analyte</th>
                  <th className="p-3">Submitted Input</th>
                  <th className="p-3">Canonical Value</th>
                  <th className="p-3">Draft Adult Reference Range</th>
                  <th className="p-3">Flag</th>
                </tr>
              </thead>
              <tbody>
                {response.result.analytes.map((item) => (
                  <tr key={item.analyte} className="border-t border-slate-100">
                    <td className="p-3 font-medium text-slate-900">{item.label}</td>
                    <td className="p-3 font-mono text-xs text-slate-600">
                      {item.input_value} {item.input_unit}
                      {item.unit_converted ? " (converted)" : ""}
                    </td>
                    <td className="p-3 font-mono text-xs font-medium text-slate-900">
                      {item.value} {item.canonical_unit}
                    </td>
                    <td className="p-3 font-mono text-xs text-slate-600">
                      {item.reference_low} – {item.reference_high} {item.canonical_unit}
                    </td>
                    <td className="p-3">
                      <FlagBadge flag={item.flag} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* Derived indices */}
          <section className="rounded border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Derived Hematology Indices</h2>
            <dl className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">NLR (Neutrophil / Lymphocyte)</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {formatRatio(response.result.derived_ratios.nlr)}
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">PLR (Platelet / Lymphocyte)</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {formatRatio(response.result.derived_ratios.plr)}
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">WBC / Platelet Index</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {formatRatio(response.result.derived_ratios.wbc_to_platelet)}
                </dd>
              </div>
            </dl>
          </section>

          {/* Warnings and Limitations callouts */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <section className="rounded border border-amber-300 bg-amber-50 p-4">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                Warnings ({response.warnings.length})
              </h2>
              {response.warnings.length === 0 ? (
                <p className="mt-2 text-xs text-amber-900">
                  No additional input or conversion warnings triggered.
                </p>
              ) : (
                <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-amber-900">
                  {response.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded border border-slate-300 bg-slate-50 p-4">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-800">
                Research Limitations ({response.limitations.length})
              </h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-700">
                {response.limitations.map((limitation) => (
                  <li key={limitation}>{limitation}</li>
                ))}
              </ul>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
