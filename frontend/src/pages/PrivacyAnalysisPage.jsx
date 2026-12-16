import React, { useEffect, useState } from 'react'
import { Eye, EyeOff, ShieldAlert, ShieldCheck } from 'lucide-react'
import api, { extractErrorMessage } from '../services/api'
import { ErrorAlert, LoadingSpinner, SensitivityBadge } from '../components/Badges'

export default function PrivacyAnalysisPage() {
  const [docs, setDocs] = useState([])
  const [selectedDocId, setSelectedDocId] = useState('')
  const [analysis, setAnalysis] = useState(null)
  const [includeOriginal, setIncludeOriginal] = useState(false)
  const [loadingDocs, setLoadingDocs] = useState(true)
  const [loadingAnalysis, setLoadingAnalysis] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/documents')
      .then((res) => {
        setDocs(res.data)
        if (res.data.length > 0) {
          setSelectedDocId(String(res.data[0].id))
        }
      })
      .catch((err) => setError(extractErrorMessage(err, 'Failed to load documents.')))
      .finally(() => setLoadingDocs(false))
  }, [])

  useEffect(() => {
    if (!selectedDocId) {
      setAnalysis(null)
      return
    }
    setLoadingAnalysis(true)
    setError('')
    api
      .get(`/privacy/analysis/${selectedDocId}`, {
        params: { include_original: includeOriginal },
      })
      .then((res) => setAnalysis(res.data))
      .catch((err) => setError(extractErrorMessage(err, 'Failed to analyze document privacy.')))
      .finally(() => setLoadingAnalysis(false))
  }, [selectedDocId, includeOriginal])

  if (loadingDocs) return <LoadingSpinner label="Loading documents for privacy analysis..." />

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Adaptive Privacy Analysis</h1>
          <p className="text-sm text-slate-500">
            Inspect sensitivity scoring, detected PII categories, recommendations, and masked vs. original comparisons.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-600"
          >
            {docs.length === 0 ? (
              <option value="">No documents available</option>
            ) : (
              docs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename} ({d.privacy_level.toUpperCase()})
                </option>
              ))
            )}
          </select>

          {selectedDocId && (
            <button
              type="button"
              onClick={() => setIncludeOriginal((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              {includeOriginal ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              <span>{includeOriginal ? 'Hide Original' : 'Compare Original'}</span>
            </button>
          )}
        </div>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {docs.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-10 text-center text-sm text-slate-500">
          Upload a document in the Documents vault first to inspect its privacy analysis.
        </div>
      ) : loadingAnalysis ? (
        <LoadingSpinner label="Running Adaptive Privacy Engine analysis..." />
      ) : (
        analysis && (
          <div className="space-y-6">
            {/* Top Score & Categories */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-500">
                    Document Sensitivity Score
                  </span>
                  <SensitivityBadge
                    level={analysis.privacy_level}
                    score={analysis.sensitivity_score}
                  />
                </div>
                <div className="mt-3 flex items-baseline gap-1.5">
                  <span className="text-3xl font-bold text-slate-900">
                    {analysis.sensitivity_score}
                  </span>
                  <span className="text-sm text-slate-400">/ 100</span>
                </div>
                <div className="mt-3 w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      analysis.privacy_level === 'high'
                        ? 'bg-rose-600'
                        : analysis.privacy_level === 'medium'
                          ? 'bg-amber-500'
                          : 'bg-emerald-500'
                    }`}
                    style={{ width: `${analysis.sensitivity_score}%` }}
                  />
                </div>
                <div className="mt-2 flex justify-between text-[11px] text-slate-400">
                  <span>0–30 Low</span>
                  <span>31–60 Medium</span>
                  <span>61–100 High</span>
                </div>
              </div>

              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                <div className="text-xs font-medium text-slate-500">
                  Detected PII Categories ({analysis.total_entities} total)
                </div>
                {Object.keys(analysis.categories).length === 0 ? (
                  <p className="mt-4 text-sm text-emerald-700 flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4" />
                    No sensitive entities detected in this document.
                  </p>
                ) : (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {Object.entries(analysis.categories).map(([cat, count]) => (
                      <span
                        key={cat}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 text-slate-800 text-xs font-mono"
                      >
                        <span>{cat}</span>
                        <span className="px-1.5 py-0.5 rounded bg-blue-600 text-white text-[10px]">
                          {count}
                        </span>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                <div className="text-xs font-medium text-slate-500 mb-2">
                  Privacy Recommendations
                </div>
                <ul className="space-y-2 text-xs text-slate-700">
                  {analysis.recommendations.map((rec, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <ShieldAlert className="w-3.5 h-3.5 text-blue-600 shrink-0 mt-0.5" />
                      <span>{rec}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Text Comparison */}
            <div
              className={`grid gap-5 ${
                includeOriginal && analysis.original_text ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1'
              }`}
            >
              {includeOriginal && analysis.original_text && (
                <div className="bg-white border border-rose-200 rounded-xl overflow-hidden shadow-xs">
                  <div className="px-4 py-3 bg-rose-50 border-b border-rose-200 text-xs font-semibold text-rose-800">
                    Original Unmasked Text (Audit Logged — Never Sent to LLM)
                  </div>
                  <pre className="p-4 text-xs font-mono text-slate-800 whitespace-pre-wrap leading-relaxed max-h-[460px] overflow-y-auto">
                    {analysis.original_text}
                  </pre>
                </div>
              )}

              <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-xs">
                <div className="px-4 py-3 bg-[#0b152c] text-white text-xs font-semibold flex items-center justify-between">
                  <span>
                    Protected Text Preview (Mode: {analysis.applied_policy.privacy_level.toUpperCase()})
                  </span>
                  <span className="text-blue-300 font-normal">
                    {analysis.applied_policy.masking_enabled ? 'Masking Active' : 'Masking Disabled'}
                  </span>
                </div>
                <pre className="p-4 text-xs font-mono text-slate-800 whitespace-pre-wrap leading-relaxed max-h-[460px] overflow-y-auto">
                  {analysis.masked_text}
                </pre>
              </div>
            </div>
          </div>
        )
      )}
    </div>
  )
}
