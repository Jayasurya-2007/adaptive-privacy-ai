import React, { useState } from 'react'
import { FlaskConical, Loader2, Play } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import api, { extractErrorMessage } from '../services/api'
import { ErrorAlert, SensitivityBadge } from '../components/Badges'

export default function EvaluationPage() {
  const [report, setReport] = useState(null)
  const [includeRag, setIncludeRag] = useState(false)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  const runBenchmark = async () => {
    setRunning(true)
    setError('')
    try {
      const res = await api.post('/evaluation/run', {
        include_rag_benchmark: includeRag,
      })
      setReport(res.data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Benchmark execution failed.'))
    } finally {
      setRunning(false)
    }
  }

  const comparisonData = report
    ? Object.entries(report.privacy_protection_comparison).map(([mode, pct]) => ({
        mode: mode.toUpperCase(),
        redactionCoverage: pct,
      }))
    : []

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Research Evaluation Suite</h1>
          <p className="text-sm text-slate-500">
            Compute live PII precision/recall, classification accuracy, AES-256 latency, and embedding retrieval relevance on synthetic test cases.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-slate-700 bg-white border border-slate-200 px-3 py-2 rounded-lg cursor-pointer">
            <input
              type="checkbox"
              checked={includeRag}
              onChange={(e) => setIncludeRag(e.target.checked)}
              className="rounded border-slate-300 text-blue-600"
            />
            <span>Include Live Ollama Latency Test</span>
          </label>
          <button
            type="button"
            disabled={running}
            onClick={runBenchmark}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#0b152c] text-white text-sm font-medium hover:bg-[#122143] disabled:opacity-50"
          >
            {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>{running ? 'Running Live Benchmark...' : 'Run Evaluation'}</span>
          </button>
        </div>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {!report ? (
        <div className="bg-white border border-slate-200 rounded-xl p-12 text-center">
          <FlaskConical className="w-8 h-8 text-blue-600 mx-auto mb-3" />
          <h2 className="text-sm font-semibold text-slate-900">Ready to Execute Evaluation</h2>
          <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
            Click Run Evaluation to test Presidio detection, sensitivity scoring, AES-256-GCM timings, and SentenceTransformer retrieval on the synthetic dataset in real time.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="text-xs text-slate-500 font-medium">PII Detection Precision / Recall</div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {(report.pii_precision * 100).toFixed(1)}% / {(report.pii_recall * 100).toFixed(1)}%
              </div>
              <div className="mt-1 text-xs text-slate-500">
                F1 Score: {(report.pii_f1 * 100).toFixed(1)}% ({report.dataset_size} test cases)
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="text-xs text-slate-500 font-medium">Classification Accuracy &amp; Relevance</div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {(report.classification_accuracy * 100).toFixed(1)}%
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Avg Retrieval Cosine Similarity: {report.avg_retrieval_relevance.toFixed(3)}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="text-xs text-slate-500 font-medium">AES-256 &amp; AI Latency</div>
              <div className="mt-2 text-lg font-semibold text-slate-900">
                Enc {report.avg_encryption_ms} ms / Dec {report.avg_decryption_ms} ms
              </div>
              <div className="mt-1 text-xs text-slate-500 truncate" title={report.ollama_status}>
                {report.ollama_tested
                  ? `Ollama Latency: ${report.avg_ai_latency_ms} ms`
                  : report.ollama_status}
              </div>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
            <h2 className="text-sm font-semibold text-slate-900 mb-1">
              Privacy Protection Comparison by Policy Mode (%)
            </h2>
            <p className="text-xs text-slate-500 mb-4">
              Percentage of sensitive entities redacted across Low, Medium, and High privacy modes
            </p>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparisonData} margin={{ top: 10, right: 20, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="mode" tick={{ fontSize: 12, fill: '#475569' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: '#475569' }} />
                  <Tooltip />
                  <Bar dataKey="redactionCoverage" name="Redacted (%)" fill="#2563eb" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 text-sm font-semibold text-slate-900">
              Per-Document Benchmark Breakdown
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[11px]">
                    <th className="py-3 px-4 font-semibold">Case</th>
                    <th className="py-3 px-4 font-semibold">Expected</th>
                    <th className="py-3 px-4 font-semibold">Predicted</th>
                    <th className="py-3 px-4 font-semibold">TP / FP / FN</th>
                    <th className="py-3 px-4 font-semibold">Precision</th>
                    <th className="py-3 px-4 font-semibold">Recall</th>
                    <th className="py-3 px-4 font-semibold">AES Enc / Dec</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {report.cases.map((c) => (
                    <tr key={c.case_name}>
                      <td className="py-3 px-4 font-medium text-slate-800">{c.case_name}</td>
                      <td className="py-3 px-4">
                        <SensitivityBadge level={c.expected_level} />
                      </td>
                      <td className="py-3 px-4">
                        <SensitivityBadge level={c.predicted_level} score={c.sensitivity_score} />
                      </td>
                      <td className="py-3 px-4 font-mono">
                        {c.true_positives} / {c.false_positives} / {c.false_negatives}
                      </td>
                      <td className="py-3 px-4 font-mono">{(c.precision * 100).toFixed(1)}%</td>
                      <td className="py-3 px-4 font-mono">{(c.recall * 100).toFixed(1)}%</td>
                      <td className="py-3 px-4 font-mono">
                        {c.encryption_ms} ms / {c.decryption_ms} ms
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
