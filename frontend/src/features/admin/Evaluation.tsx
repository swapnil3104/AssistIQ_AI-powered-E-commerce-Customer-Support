import React, { useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { get, post } from "../../lib/api"

interface DatasetMeta {
  name: string
  version: string
  description: string
  corpus_name: string
  question_count: number
  checksum: string
}

interface EvaluationMetrics {
  sample_count: number
  hit_rate_at_k: number
  mrr: number
  context_precision: number
  context_recall: number
  faithfulness: number
  answer_relevancy: number
  avg_latency_ms: number
  p50_latency_ms: number
  p95_latency_ms: number
  failure_count: number
}

interface QuestionResult {
  question_id: string
  question: string
  category: string
  should_abstain: boolean
  expected_chunk_ids: string[]
  expected_document_ids: string[]
  retrieved_chunk_ids: string[]
  retrieved_document_ids: string[]
  top_score: number
  generated_answer: string
  reference_answer: string
  hit_rate_at_k: number
  mrr: number
  context_precision: number
  context_recall: number
  faithfulness: number
  answer_relevancy: number
  latency_ms: number
  failed: boolean
  failure_reasons: string[]
}

interface EvaluationRunSummary {
  id: number
  name: string
  dataset_name: string
  dataset_version: string
  dataset_checksum: string
  corpus_checksum: string
  retrieval_mode: "baseline" | "advanced"
  config: Record<string, unknown>
  config_hash: string
  model_name: string
  prompt_version: string
  index_version: string
  evaluator_backend: string
  metrics: EvaluationMetrics
  created_at: string | null
}

interface EvaluationRunDetail extends EvaluationRunSummary {
  results: QuestionResult[]
}

interface ComparisonPayload {
  baseline_run: EvaluationRunDetail
  advanced_run: EvaluationRunDetail
  comparison: {
    baseline_metrics: EvaluationMetrics
    advanced_metrics: EvaluationMetrics
    deltas: Record<string, number>
    improved_question_ids: string[]
    regressed_question_ids: string[]
    unchanged_count: number
  }
}

const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`
const fmtDelta = (v: number, isPercent = true) => {
  const sign = v > 0 ? "+" : ""
  return isPercent ? `${sign}${(v * 100).toFixed(1)}%` : `${sign}${v.toFixed(2)}`
}

export default function AdminEvaluation() {
  const [datasets, setDatasets] = useState<DatasetMeta[]>([])
  const [runs, setRuns] = useState<EvaluationRunSummary[]>([])
  const [selectedRun, setSelectedRun] = useState<EvaluationRunDetail | null>(null)
  const [comparison, setComparison] = useState<ComparisonPayload | null>(null)

  const [datasetName, setDatasetName] = useState("golden_v1")
  const [retrievalMode, setRetrievalMode] = useState<"baseline" | "advanced">("advanced")
  const [topK, setTopK] = useState(3)
  const [rrfK, setRrfK] = useState(60)
  const [enableReranker, setEnableReranker] = useState(true)
  const [evidenceThreshold, setEvidenceThreshold] = useState(0.18)

  const [showFailuresOnly, setShowFailuresOnly] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadInitial = async () => {
    setLoading(true)
    setError(null)
    try {
      const [dsRes, runsRes] = await Promise.all([
        get<{ datasets: DatasetMeta[] }>("/admin/evaluation/datasets"),
        get<{ runs: EvaluationRunSummary[] }>("/admin/evaluation/runs"),
      ])
      setDatasets(dsRes.datasets)
      setRuns(runsRes.runs)
      if (dsRes.datasets.length > 0) {
        setDatasetName(dsRes.datasets[0].name)
      }
      if (runsRes.runs.length > 0) {
        const detail = await get<EvaluationRunDetail>(
          `/admin/evaluation/runs/${runsRes.runs[0].id}`
        )
        setSelectedRun(detail)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evaluation data.")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadInitial()
  }, [])

  const handleSelectRun = async (runId: number) => {
    setError(null)
    try {
      const detail = await get<EvaluationRunDetail>(`/admin/evaluation/runs/${runId}`)
      setSelectedRun(detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load run details.")
    }
  }

  const handleRunEvaluation = async () => {
    setSubmitting(true)
    setError(null)
    try {
      const detail = await post<EvaluationRunDetail>("/admin/evaluation/runs", {
        dataset_name: datasetName,
        retrieval_mode: retrievalMode,
        top_k: topK,
        rrf_k: rrfK,
        enable_reranker: enableReranker,
        evidence_threshold: evidenceThreshold,
      })
      setSelectedRun(detail)
      setRuns((prev) => [detail, ...prev])
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation run failed.")
    } finally {
      setSubmitting(false)
    }
  }

  const handleCompare = async () => {
    setSubmitting(true)
    setError(null)
    try {
      const res = await post<ComparisonPayload>("/admin/evaluation/compare", {
        dataset_name: datasetName,
        top_k: topK,
        rrf_k: rrfK,
        enable_reranker: enableReranker,
        evidence_threshold: evidenceThreshold,
      })
      setComparison(res)
      setSelectedRun(res.advanced_run)
      setRuns((prev) => [res.advanced_run, res.baseline_run, ...prev])
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison run failed.")
    } finally {
      setSubmitting(false)
    }
  }

  const visibleResults = useMemo(() => {
    if (!selectedRun) return []
    return showFailuresOnly
      ? selectedRun.results.filter((r) => r.failed)
      : selectedRun.results
  }, [selectedRun, showFailuresOnly])

  return (
    <div className="min-h-screen bg-bg text-text p-6">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold">RAG Evaluation</h1>
            <p className="text-sm text-muted">
              Repeatable retrieval and answer-quality benchmarking against versioned golden datasets.
            </p>
          </div>
          <div className="flex gap-2">
            <Link
              to="/admin/overview"
              className="btn border border-border bg-surface text-text hover:bg-bg"
            >
              Admin Overview
            </Link>
            <Link
              to="/chat"
              className="btn border border-border bg-surface text-text hover:bg-bg"
            >
              Back to Chat
            </Link>
          </div>
        </div>

        {error && (
          <div className="bg-surface border border-red-500/40 text-red-600 rounded-card p-4 text-sm">
            {error}
          </div>
        )}

        {/* Controls */}
        <section className="bg-surface border border-border rounded-card p-5 space-y-4">
          <h2 className="text-base font-semibold">Run Configuration</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-4">
            <label className="text-sm space-y-1">
              <span className="text-muted block">Dataset</span>
              <select
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              >
                {datasets.length === 0 ? (
                  <option value="golden_v1">golden_v1</option>
                ) : (
                  datasets.map((ds) => (
                    <option key={ds.name} value={ds.name}>
                      {ds.name} (v{ds.version}, {ds.question_count}q)
                    </option>
                  ))
                )}
              </select>
            </label>

            <label className="text-sm space-y-1">
              <span className="text-muted block">Retrieval Mode</span>
              <select
                value={retrievalMode}
                onChange={(e) => setRetrievalMode(e.target.value as "baseline" | "advanced")}
                className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              >
                <option value="advanced">Advanced (Hybrid + RRF + Rerank)</option>
                <option value="baseline">Baseline (Single-stage)</option>
              </select>
            </label>

            <label className="text-sm space-y-1">
              <span className="text-muted block">Top-K</span>
              <input
                type="number"
                min={1}
                max={20}
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              />
            </label>

            <label className="text-sm space-y-1">
              <span className="text-muted block">RRF Constant (k)</span>
              <input
                type="number"
                min={1}
                max={200}
                value={rrfK}
                onChange={(e) => setRrfK(Number(e.target.value))}
                className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              />
            </label>

            <label className="text-sm space-y-1">
              <span className="text-muted block">Evidence Threshold</span>
              <input
                type="number"
                min={0}
                max={1}
                step={0.02}
                value={evidenceThreshold}
                onChange={(e) => setEvidenceThreshold(Number(e.target.value))}
                className="w-full rounded border border-border bg-bg px-3 py-2 text-sm"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
            <label className="inline-flex items-center gap-2 text-sm text-muted">
              <input
                type="checkbox"
                checked={enableReranker}
                onChange={(e) => setEnableReranker(e.target.checked)}
              />
              Enable reranking (advanced mode)
            </label>

            <div className="flex gap-2">
              <button
                type="button"
                disabled={submitting}
                onClick={handleRunEvaluation}
                className="btn border border-border bg-bg text-text hover:bg-surface disabled:opacity-50"
              >
                {submitting ? "Running..." : "Run Evaluation"}
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleCompare}
                className="btn bg-primary text-white disabled:opacity-50"
              >
                {submitting ? "Comparing..." : "Compare Baseline vs Advanced"}
              </button>
            </div>
          </div>
        </section>

        {/* Comparison Summary */}
        {comparison && (
          <section className="bg-surface border border-border rounded-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold">Baseline vs Advanced Comparison</h2>
              <span className="text-xs text-muted">
                Improved: {comparison.comparison.improved_question_ids.length} · Regressed:{" "}
                {comparison.comparison.regressed_question_ids.length} · Unchanged:{" "}
                {comparison.comparison.unchanged_count}
              </span>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
              {[
                ["Hit Rate@K", "hit_rate_at_k", true],
                ["MRR", "mrr", true],
                ["Precision", "context_precision", true],
                ["Recall", "context_recall", true],
                ["Faithfulness", "faithfulness", true],
                ["Relevancy", "answer_relevancy", true],
                ["Latency (ms)", "avg_latency_ms", false],
              ].map(([label, key, isPct]) => {
                const k = key as keyof EvaluationMetrics
                const baseVal = Number(comparison.comparison.baseline_metrics[k] ?? 0)
                const advVal = Number(comparison.comparison.advanced_metrics[k] ?? 0)
                const delta = Number(comparison.comparison.deltas[key as string] ?? 0)
                const positiveGood = key !== "avg_latency_ms"
                const isBetter = positiveGood ? delta > 0 : delta < 0
                return (
                  <div key={key as string} className="rounded border border-border bg-bg p-3">
                    <div className="text-xs text-muted">{label as string}</div>
                    <div className="text-lg font-bold mt-1">
                      {isPct ? fmtPct(advVal) : advVal.toFixed(2)}
                    </div>
                    <div className="text-xs text-muted">
                      base: {isPct ? fmtPct(baseVal) : baseVal.toFixed(2)}
                    </div>
                    <div
                      className={`text-xs font-medium mt-1 ${
                        delta === 0 ? "text-muted" : isBetter ? "text-green-600" : "text-red-600"
                      }`}
                    >
                      {fmtDelta(delta, Boolean(isPct))}
                    </div>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        {/* Run History */}
        <section className="bg-surface border border-border rounded-card p-5 space-y-3">
          <h2 className="text-base font-semibold">Run History</h2>
          {loading ? (
            <p className="text-sm text-muted">Loading evaluation runs...</p>
          ) : runs.length === 0 ? (
            <p className="text-sm text-muted">
              No evaluation runs recorded yet. Run an evaluation or compare baseline vs advanced above.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="border-b border-border text-muted">
                  <tr>
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3">Dataset</th>
                    <th className="py-2 pr-3">Config Hash</th>
                    <th className="py-2 pr-3">Hit@K</th>
                    <th className="py-2 pr-3">MRR</th>
                    <th className="py-2 pr-3">Faith.</th>
                    <th className="py-2 pr-3">Rel.</th>
                    <th className="py-2 pr-3">Failures</th>
                    <th className="py-2">Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => {
                    const isSelected = selectedRun?.id === run.id
                    return (
                      <tr
                        key={run.id}
                        onClick={() => handleSelectRun(run.id)}
                        className={`border-b border-border/60 cursor-pointer hover:bg-bg ${
                          isSelected ? "bg-bg font-medium" : ""
                        }`}
                      >
                        <td className="py-2 pr-3">#{run.id}</td>
                        <td className="py-2 pr-3 capitalize">{run.retrieval_mode}</td>
                        <td className="py-2 pr-3">
                          {run.dataset_name} v{run.dataset_version}
                        </td>
                        <td className="py-2 pr-3 font-mono text-xs">{run.config_hash}</td>
                        <td className="py-2 pr-3">{fmtPct(run.metrics.hit_rate_at_k)}</td>
                        <td className="py-2 pr-3">{fmtPct(run.metrics.mrr)}</td>
                        <td className="py-2 pr-3">{fmtPct(run.metrics.faithfulness)}</td>
                        <td className="py-2 pr-3">{fmtPct(run.metrics.answer_relevancy)}</td>
                        <td className="py-2 pr-3">
                          {run.metrics.failure_count}/{run.metrics.sample_count}
                        </td>
                        <td className="py-2">{run.metrics.avg_latency_ms.toFixed(2)} ms</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Failure & Question Inspection */}
        {selectedRun && (
          <section className="bg-surface border border-border rounded-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold">
                  Run #{selectedRun.id} Details ({selectedRun.retrieval_mode})
                </h2>
                <p className="text-xs text-muted">
                  Model: {selectedRun.model_name} · Prompt: {selectedRun.prompt_version} · Index:{" "}
                  {selectedRun.index_version} · Evaluator: {selectedRun.evaluator_backend} ·
                  Dataset SHA: {selectedRun.dataset_checksum.slice(0, 12)}
                </p>
              </div>
              <label className="inline-flex items-center gap-2 text-sm text-muted">
                <input
                  type="checkbox"
                  checked={showFailuresOnly}
                  onChange={(e) => setShowFailuresOnly(e.target.checked)}
                />
                Show failures only ({selectedRun.metrics.failure_count})
              </label>
            </div>

            {visibleResults.length === 0 ? (
              <p className="text-sm text-muted">
                {showFailuresOnly
                  ? "No failures in this evaluation run."
                  : "No question results available."}
              </p>
            ) : (
              <div className="space-y-3">
                {visibleResults.map((row) => (
                  <div
                    key={row.question_id}
                    className={`rounded border p-4 space-y-2 ${
                      row.failed ? "border-red-500/40 bg-red-500/5" : "border-border bg-bg"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-medium text-sm">
                        [{row.question_id}] {row.question}
                      </div>
                      <div className="flex flex-wrap gap-2 text-xs">
                        <span className="px-2 py-0.5 rounded border border-border">
                          {row.category}
                        </span>
                        {row.failed ? (
                          row.failure_reasons.map((reason) => (
                            <span
                              key={reason}
                              className="px-2 py-0.5 rounded bg-red-500/15 text-red-600"
                            >
                              {reason}
                            </span>
                          ))
                        ) : (
                          <span className="px-2 py-0.5 rounded bg-green-500/15 text-green-700">
                            pass
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-xs text-muted">
                      <div>Hit@K: {fmtPct(row.hit_rate_at_k)}</div>
                      <div>MRR: {fmtPct(row.mrr)}</div>
                      <div>Prec.: {fmtPct(row.context_precision)}</div>
                      <div>Recall: {fmtPct(row.context_recall)}</div>
                      <div>Faith.: {fmtPct(row.faithfulness)}</div>
                      <div>Rel.: {fmtPct(row.answer_relevancy)}</div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs pt-1">
                      <div>
                        <span className="font-semibold text-muted block">Expected chunks</span>
                        <span className="font-mono">
                          {row.expected_chunk_ids.length > 0
                            ? row.expected_chunk_ids.join(", ")
                            : "(abstain)"}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-muted block">Retrieved chunks</span>
                        <span className="font-mono">
                          {row.retrieved_chunk_ids.length > 0
                            ? row.retrieved_chunk_ids.join(", ")
                            : "(none)"}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-muted block">Reference answer</span>
                        <p className="text-text/90 mt-0.5">{row.reference_answer}</p>
                      </div>
                      <div>
                        <span className="font-semibold text-muted block">Generated answer</span>
                        <p className="text-text/90 mt-0.5">{row.generated_answer}</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  )
}
