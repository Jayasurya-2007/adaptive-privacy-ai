import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  Cpu,
  FileText,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import api, { extractErrorMessage } from '../services/api'
import {
  ErrorAlert,
  LoadingSpinner,
  SensitivityBadge,
  StatusBadge,
} from '../components/Badges'

export default function DashboardPage() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadDashboard = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get('/dashboard')
      setData(res.data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load dashboard telemetry.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadDashboard()
  }, [])

  if (loading) return <LoadingSpinner label="Loading privacy dashboard..." />

  const sensitivityChartData = data
    ? [
        { name: 'Low (0-30)', count: data.sensitivity_counts.low, color: '#10b981' },
        { name: 'Medium (31-60)', count: data.sensitivity_counts.medium, color: '#f59e0b' },
        { name: 'High (61-100)', count: data.sensitivity_counts.high, color: '#ef4444' },
      ]
    : []

  const entityChartData = data
    ? Object.entries(data.entity_breakdown || {}).map(([key, value]) => ({
        category: key.replace('_', ' '),
        count: value,
      }))
    : []

  const aiConnected = data?.ai_status?.connected && data?.ai_status?.model_available

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Privacy Intelligence Overview</h1>
          <p className="text-sm text-slate-500">
            Real-time sensitivity classification, entity exposure, and local AI health.
          </p>
        </div>
        <Link
          to="/documents"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#0b152c] text-white text-sm font-medium hover:bg-[#122143] transition-colors self-start"
        >
          <Upload className="w-4 h-4" />
          <span>Upload Document</span>
        </Link>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {data && (
        <>
          {/* Summary Metric Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Total Documents</span>
                <FileText className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {data.total_documents}
              </div>
              <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
                <span className="text-emerald-600 font-medium">{data.sensitivity_counts.low} Low</span>
                <span>•</span>
                <span className="text-amber-600 font-medium">{data.sensitivity_counts.medium} Med</span>
                <span>•</span>
                <span className="text-rose-600 font-medium">{data.sensitivity_counts.high} High</span>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Detected Sensitive Entities</span>
                <ShieldAlert className="w-4 h-4 text-amber-600" />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {data.total_sensitive_entities}
              </div>
              <div className="mt-2 text-xs text-slate-500">
                Identified via Presidio &amp; policy recognizers
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Encryption At Rest</span>
                <Lock className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-lg font-semibold text-slate-900">
                {data.encryption_status.configured ? 'AES-256-GCM Active' : 'Misconfigured'}
              </div>
              <div className="mt-2 text-xs text-slate-500">
                {data.encryption_status.key_bits || 0}-bit authenticated encryption
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
                <span>Local AI Connection</span>
                <Cpu className={`w-4 h-4 ${aiConnected ? 'text-emerald-600' : 'text-amber-600'}`} />
              </div>
              <div className="mt-2 text-lg font-semibold text-slate-900">
                {aiConnected ? 'Ollama Connected' : data.ai_status.connected ? 'Model Missing' : 'Offline'}
              </div>
              <div className="mt-2 text-xs text-slate-500 truncate" title={data.ai_status.message}>
                Model: {data.ai_status.configured_model}
              </div>
            </div>
          </div>

          {/* Local AI Connection Banner when Ollama isn't running */}
          {!aiConnected && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 text-sm text-amber-900 flex items-start gap-3">
              <Cpu className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <div className="font-medium">Local Ollama Inference Status</div>
                <p className="text-xs text-amber-800 mt-0.5">
                  {data.ai_status.message} Document upload, AES-256 encryption, Presidio PII analysis, and FAISS indexing remain fully functional locally.
                </p>
              </div>
            </div>
          )}

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <h2 className="text-sm font-semibold text-slate-900 mb-1">
                Document Sensitivity Distribution
              </h2>
              <p className="text-xs text-slate-500 mb-4">
                Classification counts by Adaptive Privacy Engine risk tier
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={sensitivityChartData} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                      {sensitivityChartData.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <h2 className="text-sm font-semibold text-slate-900 mb-1">
                Detected PII Entities by Category
              </h2>
              <p className="text-xs text-slate-500 mb-4">
                Aggregated entity detections across your encrypted vault
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={entityChartData} margin={{ top: 10, right: 10, left: -15, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#475569' }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Recent Activity & Security Events */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <Activity className="w-4 h-4 text-blue-600" />
                  Recent Document Activity
                </h2>
                <Link to="/documents" className="text-xs font-medium text-blue-600 hover:text-blue-700">
                  View all
                </Link>
              </div>

              {data.recent_documents.length === 0 ? (
                <p className="text-sm text-slate-500 py-6 text-center">
                  No documents uploaded yet. Visit Documents to upload or import a synthetic sample.
                </p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {data.recent_documents.map((doc) => (
                    <div key={doc.id} className="py-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-slate-800 truncate">
                          {doc.filename}
                        </div>
                        <div className="text-xs text-slate-500">
                          {new Date(doc.uploaded_at).toLocaleString()}
                        </div>
                      </div>
                      <SensitivityBadge level={doc.privacy_level} score={doc.sensitivity_score} />
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-blue-600" />
                  Recent Security Events
                </h2>
                <Link to="/security" className="text-xs font-medium text-blue-600 hover:text-blue-700">
                  Security center
                </Link>
              </div>

              {data.recent_security_events.length === 0 ? (
                <p className="text-sm text-slate-500 py-6 text-center">No security events recorded.</p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {data.recent_security_events.map((ev) => (
                    <div key={ev.id} className="py-3 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-xs font-mono font-medium text-slate-800">
                          {ev.action}
                        </div>
                        <div className="text-xs text-slate-500 truncate mt-0.5">
                          {ev.details || 'Operation recorded'}
                        </div>
                      </div>
                      <StatusBadge status={ev.status} />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
