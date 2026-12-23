"use client";

import {
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import { analyzeImage, getModels } from "@/lib/api-client";
import type {
  ApiErrorDetail,
  ImagingAnalyzeResponse,
  ImagingClassificationResult,
  IqaQualityFlag,
  ModelSummary,
} from "@/types/api";

const BLOODMNIST_MODEL_KEY = "vision-bloodmnist-resnet18";

const QUALITY_STYLES: Record<IqaQualityFlag, string> = {
  pass: "border-emerald-300 bg-emerald-50 text-emerald-800",
  warning: "border-amber-300 bg-amber-50 text-amber-900",
  reject: "border-red-300 bg-red-50 text-red-800",
};

type LocalModelState =
  | { kind: "checking" }
  | { kind: "verified"; model: ModelSummary }
  | { kind: "not_loaded" }
  | { kind: "offline" };

function QualityBadge({ flag }: { flag: IqaQualityFlag }) {
  return (
    <span
      className={`inline-block rounded border px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${QUALITY_STYLES[flag]}`}
    >
      {flag}
    </span>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatPct(prob: number): string {
  return `${(prob * 100).toFixed(2)}%`;
}

async function generateSyntheticCellFile(): Promise<File> {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas 2D context unavailable");
  }

  // Brightfield background with subtle optical grid texture
  ctx.fillStyle = "#cfc8d8";
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = "#c4bdd0";
  for (let y = 0; y < 256; y += 8) {
    for (let x = (y / 8) % 2 === 0 ? 0 : 4; x < 256; x += 8) {
      ctx.fillRect(x, y, 4, 4);
    }
  }

  // Synthetic cytoplasm ring
  ctx.beginPath();
  ctx.arc(128, 128, 72, 0, Math.PI * 2);
  ctx.fillStyle = "#9575b5";
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = "#6e4f91";
  ctx.stroke();

  // Synthetic textured nucleus
  ctx.beginPath();
  ctx.arc(124, 126, 40, 0, Math.PI * 2);
  ctx.fillStyle = "#3f2666";
  ctx.fill();

  ctx.fillStyle = "#5b3b8c";
  for (let dy = -28; dy <= 28; dy += 8) {
    for (let dx = -28; dx <= 28; dx += 8) {
      if (dx * dx + dy * dy <= 32 * 32) {
        ctx.fillRect(124 + dx, 126 + dy, 4, 4);
      }
    }
  }

  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("PNG encode failed"))), "image/png");
  });

  return new File([blob], "synthetic_cell_demo.png", { type: "image/png" });
}

function ClassificationPanel({ classification }: { classification: ImagingClassificationResult }) {
  const sortedClasses = [...classification.classes].sort(
    (a, b) => b.probability - a.probability,
  );

  return (
    <section className="space-y-4 rounded border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-slate-900">
            Single-Cell Classification (BloodMNIST ONNX)
          </h2>
          <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-800">
            {classification.model_key} v{classification.model_version}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {classification.sha256_verified ? (
            <span
              title={
                classification.artifact_sha256
                  ? `Verified ONNX SHA-256: ${classification.artifact_sha256}`
                  : "SHA-256 verified by ModelRegistry"
              }
              className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800"
            >
              SHA-256 Verified
              {classification.artifact_sha256
                ? ` (${classification.artifact_sha256.slice(0, 10)}…)`
                : ""}
            </span>
          ) : (
            <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-900">
              Artifact Unavailable / Unverified
            </span>
          )}
          {classification.temperature !== null && (
            <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
              T = {classification.temperature}
            </span>
          )}
          {classification.execution_provider && (
            <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
              {classification.execution_provider === "CPUExecutionProvider"
                ? "ONNX CPU"
                : classification.execution_provider}
            </span>
          )}
          <span className="rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-700">
            Research Only
          </span>
        </div>
      </div>

      {/* Mandatory Single-Cell Patch / OOD Research Notice */}
      <div className="rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
        <p className="font-semibold">
          Single-Cell Patch Scope &amp; Out-of-Distribution (OOD) Warning:
        </p>
        <p className="mt-1">{classification.ood_warning}</p>
      </div>

      {classification.status === "completed" &&
        classification.predicted_label &&
        classification.top_probability !== null && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 rounded border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3">
              <div>
                <span className="text-xs text-slate-500">Top Predicted Cell Class</span>
                <p className="mt-0.5 text-sm font-semibold text-slate-900">
                  {classification.predicted_label}{" "}
                  <span className="font-mono text-xs font-normal text-slate-600">
                    ({classification.predicted_class})
                  </span>
                </p>
              </div>
              <div>
                <span className="text-xs text-slate-500">Calibrated Top Probability</span>
                <p className="mt-0.5 font-mono text-sm font-semibold text-slate-900">
                  {formatPct(classification.top_probability)}
                </p>
              </div>
              <div>
                <span className="text-xs text-slate-500">Model Input Resolution</span>
                <p className="mt-0.5 font-mono text-xs font-semibold text-slate-900">
                  {classification.input_resolution_px.join(" × ")} px RGB [0, 1]
                </p>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold text-slate-800">
                Calibrated 8-Class Probability Distribution
              </h3>
              <div className="mt-2.5 space-y-2">
                {sortedClasses.map((item) => {
                  const isTop = item.class_key === classification.predicted_class;
                  const widthPct = Math.max(0.5, Math.min(100, item.probability * 100));
                  return (
                    <div key={item.class_key} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span
                          className={
                            isTop ? "font-semibold text-slate-900" : "font-normal text-slate-700"
                          }
                        >
                          {item.label}{" "}
                          <span className="font-mono text-[11px] text-slate-500">
                            ({item.class_key})
                          </span>
                        </span>
                        <span
                          className={`font-mono ${
                            isTop ? "font-semibold text-slate-900" : "text-slate-600"
                          }`}
                        >
                          {formatPct(item.probability)}
                        </span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded bg-slate-100">
                        <div
                          style={{ width: `${widthPct}%` }}
                          className={`h-full rounded ${isTop ? "bg-slate-900" : "bg-slate-400"}`}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

      {classification.status === "abstained" && (
        <div className="rounded border border-slate-300 bg-slate-50 p-3 text-xs text-slate-800">
          <p className="font-semibold">Inference Abstained (IQA Gate)</p>
          <p className="mt-1 text-slate-700">{classification.message}</p>
        </div>
      )}

      {classification.status === "model_unavailable" && (
        <div className="rounded border border-slate-300 bg-slate-50 p-3 text-xs text-slate-800">
          <p className="font-semibold">
            Inference Skipped (<code>{classification.unavailable_reason ?? "unavailable"}</code>)
          </p>
          <p className="mt-1 text-slate-700">{classification.message}</p>
        </div>
      )}
    </section>
  );
}

export function ImagingWorkspace() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [isSyntheticSample, setIsSyntheticSample] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [subjectRef, setSubjectRef] = useState("");
  const [runBloodMnist, setRunBloodMnist] = useState(false);
  const [localModelState, setLocalModelState] = useState<LocalModelState>({ kind: "checking" });
  const [submitting, setSubmitting] = useState(false);
  const [response, setResponse] = useState<ImagingAnalyzeResponse | null>(null);
  const [errorBanner, setErrorBanner] = useState<{
    offline: boolean;
    status: number | null;
    message: string;
    details?: ApiErrorDetail[] | null;
  } | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const activeObjectUrlRef = useRef<string | null>(null);
  const userToggledModelRef = useRef(false);

  useEffect(() => {
    let active = true;
    getModels("vision").then((res) => {
      if (!active) return;
      if (!res.ok) {
        setLocalModelState(res.offline ? { kind: "offline" } : { kind: "not_loaded" });
        return;
      }
      const match = res.data.models.find(
        (m) => m.model_key === BLOODMNIST_MODEL_KEY && m.verified,
      );
      if (match) {
        setLocalModelState({ kind: "verified", model: match });
        if (!userToggledModelRef.current) {
          setRunBloodMnist(true);
        }
      } else {
        setLocalModelState({ kind: "not_loaded" });
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (activeObjectUrlRef.current) {
        URL.revokeObjectURL(activeObjectUrlRef.current);
      }
    };
  }, []);

  function assignFile(file: File | null, synthetic: boolean) {
    if (activeObjectUrlRef.current) {
      URL.revokeObjectURL(activeObjectUrlRef.current);
      activeObjectUrlRef.current = null;
    }
    setSelectedFile(file);
    setIsSyntheticSample(synthetic);
    setErrorBanner(null);

    if (file && file.type.startsWith("image/")) {
      const nextUrl = URL.createObjectURL(file);
      activeObjectUrlRef.current = nextUrl;
      setPreviewUrl(nextUrl);
    } else {
      setPreviewUrl(null);
    }
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    assignFile(file, false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0] ?? null;
    if (file) {
      assignFile(file, false);
    }
  }

  async function handleLoadSyntheticSample() {
    try {
      const sample = await generateSyntheticCellFile();
      assignFile(sample, true);
      setSubjectRef("SYNTHETIC_SMEAR_001");
    } catch {
      setErrorBanner({
        offline: false,
        status: null,
        message: "Could not generate local synthetic canvas image.",
      });
    }
  }

  function handleClear() {
    assignFile(null, false);
    setSubjectRef("");
    setResponse(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorBanner(null);

    if (!selectedFile) {
      setErrorBanner({
        offline: false,
        status: null,
        message: "Select a JPEG, PNG, WebP, or BMP image (or load the synthetic sample) first.",
      });
      return;
    }

    setSubmitting(true);
    const result = await analyzeImage(selectedFile, subjectRef, {
      runBloodMnist,
    });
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
          <h1 className="text-xl font-semibold text-slate-900">Blood Smear Imaging &amp; IQA</h1>
          <p className="mt-1 text-sm text-slate-600">
            Deterministic EXIF-stripping &amp; Image Quality Assessment baseline (
            <code>iqa_baseline_v0</code>) with optional local ONNX single-cell classification (
            <code>vision-bloodmnist-resnet18</code>). Synthetic or de-identified research images
            only — never upload real patient slides or PHI.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleLoadSyntheticSample}
            className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            Load Synthetic Cell Sample
          </button>
          <button
            type="button"
            onClick={handleClear}
            className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
          >
            Clear
          </button>
        </div>
      </div>

      {isSyntheticSample && (
        <div className="rounded border border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-700">
          <strong>Synthetic fixture loaded (synthetic_cell_demo.png):</strong> generated locally in
          your browser via HTML5 canvas (non-patient artificial geometry).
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
              : `Upload rejected${errorBanner.status ? ` (HTTP ${errorBanner.status})` : ""}`}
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
                  <code>{item.loc.filter((p) => p !== "body").join(".") || "upload"}</code>:{" "}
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
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={`flex flex-col items-center justify-center rounded border-2 border-dashed p-6 text-center md:col-span-2 ${
              dragActive
                ? "border-slate-500 bg-slate-100"
                : "border-slate-300 bg-slate-50 hover:border-slate-400"
            }`}
          >
            <p className="text-sm font-medium text-slate-800">
              Drag and drop a microscopy / single-cell crop here
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Accepted magic-byte formats: JPEG, PNG, WebP, BMP (synthetic or public de-identified
              research images only)
            </p>
            <label
              htmlFor="imaging-file-input"
              className="mt-3 cursor-pointer rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
            >
              Choose Image File
            </label>
            <input
              ref={fileInputRef}
              id="imaging-file-input"
              type="file"
              accept="image/png,image/jpeg,image/webp,image/bmp,.png,.jpg,.jpeg,.webp,.bmp"
              onChange={handleFileChange}
              className="sr-only"
            />
            {selectedFile && (
              <p className="mt-3 font-mono text-xs text-slate-700">
                Selected: {selectedFile.name} ({formatBytes(selectedFile.size)})
              </p>
            )}
          </div>

          <div className="flex flex-col items-center justify-center rounded border border-slate-200 bg-slate-50 p-4">
            <span className="mb-2 text-xs font-medium text-slate-600">
              Local Browser Preview (not sent externally)
            </span>
            {previewUrl ? (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img
                src={previewUrl}
                alt="Selected research image local preview"
                className="max-h-40 max-w-full rounded border border-slate-300 bg-white object-contain"
              />
            ) : (
              <div className="flex h-32 w-full items-center justify-center rounded border border-slate-200 bg-white text-xs text-slate-400">
                No image selected
              </div>
            )}
          </div>
        </div>

        {/* Optional Single-Cell BloodMNIST ONNX Toggle */}
        <div className="rounded border border-slate-200 bg-slate-50 p-3.5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <label
              htmlFor="run-bloodmnist-toggle"
              className="flex cursor-pointer items-start gap-2.5"
            >
              <input
                id="run-bloodmnist-toggle"
                type="checkbox"
                checked={runBloodMnist}
                onChange={(e) => {
                  userToggledModelRef.current = true;
                  setRunBloodMnist(e.target.checked);
                }}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900"
              />
              <div>
                <span className="text-xs font-semibold text-slate-900">
                  Run optional BloodMNIST single-cell classification (
                  <code>vision-bloodmnist-resnet18</code> v0.1.0)
                </span>
                <p className="mt-0.5 text-xs text-slate-600">
                  Executes local CPU ONNX Runtime inference on the EXIF-stripped in-memory image (8
                  normal peripheral blood cell classes, calibrated <code>T=0.96592</code>). Raw
                  image bytes are never saved.
                </p>
              </div>
            </label>

            <div>
              {localModelState.kind === "verified" && (
                <span
                  title={`SHA-256: ${localModelState.model.artifact_sha256}`}
                  className="inline-block rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                >
                  SHA-256 Verified Locally ({localModelState.model.artifact_sha256.slice(0, 8)}…)
                </span>
              )}
              {localModelState.kind === "not_loaded" && (
                <span className="inline-block rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  ONNX Artifact Not Loaded Locally (IQA Default)
                </span>
              )}
              {localModelState.kind === "offline" && (
                <span className="inline-block rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                  Registry Unreachable
                </span>
              )}
              {localModelState.kind === "checking" && (
                <span className="inline-block rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-500">
                  Checking ModelRegistry…
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 pt-4">
          <div className="flex items-center gap-2">
            <label htmlFor="imaging-subject-ref" className="text-xs font-medium text-slate-600">
              Opaque subject ref (optional, no PHI):
            </label>
            <input
              id="imaging-subject-ref"
              type="text"
              maxLength={128}
              value={subjectRef}
              onChange={(e) => setSubjectRef(e.target.value)}
              placeholder="SYNTHETIC_SMEAR_001"
              className="rounded border border-slate-300 px-2.5 py-1 font-mono text-xs text-slate-800"
            />
          </div>

          <button
            type="submit"
            disabled={submitting || !selectedFile}
            className="rounded border border-slate-900 bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {submitting
              ? runBloodMnist
                ? "Running IQA & ONNX Inference…"
                : "Validating & Assessing IQA…"
              : runBloodMnist
                ? "Run IQA + BloodMNIST Inference"
                : "Run Vision IQA Baseline"}
          </button>
        </div>
      </form>

      {response && (
        <div className="space-y-5">
          {/* Summary header */}
          <section className="rounded border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  Vision IQA &amp; Sanitization Summary
                </h2>
                <QualityBadge flag={response.result.iqa.quality_flag} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
                  EXIF Stripped
                </span>
                <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
                  {response.baseline.baseline_id}
                </span>
                <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700">
                  Device: {response.result.device_ready.selected_device.toUpperCase()}
                </span>
              </div>
            </div>

            <dl className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-4">
              <div className="sm:col-span-2">
                <dt className="text-slate-500">Saved Run ID</dt>
                <dd className="mt-0.5 break-all font-mono text-slate-900">{response.run_id}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Format &amp; Dimensions</dt>
                <dd className="mt-0.5 font-mono text-slate-900">
                  {response.result.metadata.image_format} — {response.result.iqa.width_px} ×{" "}
                  {response.result.iqa.height_px} px
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">SHA-256 Prefix (metadata only)</dt>
                <dd
                  title={response.result.metadata.image_sha256}
                  className="mt-0.5 font-mono text-slate-900"
                >
                  {response.result.metadata.image_sha256.slice(0, 16)}…
                </dd>
              </div>
            </dl>

            {response.result.iqa.issues.length > 0 && (
              <div className="mt-4 rounded border border-slate-200 bg-slate-50 p-3">
                <h3 className="text-xs font-semibold text-slate-800">
                  Detected IQA Issues ({response.result.iqa.issues.length})
                </h3>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-700">
                  {response.result.iqa.issues.map((issue) => (
                    <li key={issue}>{issue}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          {/* Optional BloodMNIST Single-Cell Classification Result */}
          {response.result.classification && (
            <ClassificationPanel classification={response.result.classification} />
          )}

          {/* Metrics grid */}
          <section className="rounded border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">
              Deterministic Image Quality &amp; Preprocessing Metrics
            </h2>
            <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Blur / Focus (Laplacian)</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {response.result.iqa.blur_score.toFixed(2)}
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Brightness Mean</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {response.result.iqa.brightness_mean.toFixed(1)} / 255
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Contrast (Std Dev)</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                  {response.result.iqa.contrast_std.toFixed(2)}
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Clipped Dark / Bright</dt>
                <dd className="mt-1 font-mono text-xs font-semibold text-slate-900">
                  {(response.result.iqa.dark_clipped_ratio * 100).toFixed(1)}% /{" "}
                  {(response.result.iqa.bright_clipped_ratio * 100).toFixed(1)}%
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Preprocess Tensor</dt>
                <dd className="mt-1 font-mono text-xs font-semibold text-slate-900">
                  {response.result.preprocess.tensor_shape_chw.join(" × ")} RGB
                </dd>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Compute Device Ready</dt>
                <dd className="mt-1 font-mono text-xs font-semibold text-slate-900">
                  {response.result.device_ready.selected_device} (CUDA:{" "}
                  {response.result.device_ready.cuda_available ? "yes" : "no"})
                </dd>
              </div>
            </dl>
          </section>

          {/* Warnings & Limitations */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <section className="rounded border border-amber-300 bg-amber-50 p-4">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                Warnings ({response.warnings.length})
              </h2>
              {response.warnings.length === 0 ? (
                <p className="mt-2 text-xs text-amber-900">
                  No metadata or quality warnings triggered on this frame.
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
