import React, { useEffect, useState } from 'react'
import { AlertTriangle, FileCheck, KeyRound, Lock, ShieldCheck } from 'lucide-react'
import api, { extractErrorMessage } from '../services/api'
import { ErrorAlert, LoadingSpinner, StatusBadge } from '../components/Badges'

export default function SecurityCenterPage() {
  const [overview, setOverview] = useState(null)
  const [activeTab, setActiveTab] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/security/overview')
      .then((res) => setOverview(res.data))
      .catch((err) => setError(extractErrorMessage(err, 'Failed to load security audit telemetry.')))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingSpinner label="Loading security audit center..." />

  const tabs = overview
    ? [
        { key: 'all', label: 'All Audit Logs', items: overview.audit_logs },
        { key: 'logins', label: 'Login History', items: overview.login_events },
        { key: 'access', label: 'Document Access', items: overview.document_access_events },
        { key: 'policies', label: 'Policy Decisions', items: overview.policy_decisions },
        { key: 'unauthorized', label: 'Unauthorized Attempts', items: overview.unauthorized_events },
      ]
    : []

  const currentItems = tabs.find((t) => t.key === activeTab)?.items || []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Security Center &amp; Audit Logs</h1>
        <p className="text-sm text-slate-500">
          Cryptographic storage status, authentication history, policy enforcement, and access audit trail.
        </p>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {overview && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Encryption Engine</span>
                <Lock className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-lg font-semibold text-slate-900">
                {overview.encryption_algorithm}
              </div>
              <div className="mt-1 text-xs text-emerald-600 font-medium">
                {overview.encryption_configured ? 'Master key validated via env' : 'Key error'}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Encrypted Documents</span>
                <FileCheck className="w-4 h-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {overview.encrypted_documents_count} / {overview.total_documents_count}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {overview.failed_encryption_count} unencrypted / failed
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Policy Decisions Logged</span>
                <ShieldCheck className="w-4 h-4 text-blue-600" />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {overview.policy_decisions.length}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Zero raw PII stored in audit logs
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>Unauthorized Attempts</span>
                <AlertTriangle
                  className={`w-4 h-4 ${
                    overview.unauthorized_attempts_count > 0 ? 'text-rose-600' : 'text-slate-400'
                  }`}
                />
              </div>
              <div className="mt-2 text-2xl font-semibold text-slate-900">
                {overview.unauthorized_attempts_count}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Blocked cross-user or invalid token requests
              </div>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap gap-2">
              {tabs.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setActiveTab(tab.key)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                    activeTab === tab.key
                      ? 'bg-[#0b152c] text-white'
                      : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {tab.label} ({tab.items.length})
                </button>
              ))}
            </div>

            {currentItems.length === 0 ? (
              <div className="py-10 text-center text-sm text-slate-500">
                No events recorded in this category.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                      <th className="py-3 px-4 font-semibold">Timestamp</th>
                      <th className="py-3 px-4 font-semibold">Action</th>
                      <th className="py-3 px-4 font-semibold">Doc ID</th>
                      <th className="py-3 px-4 font-semibold">Status</th>
                      <th className="py-3 px-4 font-semibold">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-xs">
                    {currentItems.map((log) => (
                      <tr key={log.id} className="hover:bg-slate-50">
                        <td className="py-3 px-4 whitespace-nowrap text-slate-500">
                          {new Date(log.timestamp).toLocaleString()}
                        </td>
                        <td className="py-3 px-4 font-mono font-medium text-slate-800">
                          {log.action}
                        </td>
                        <td className="py-3 px-4 text-slate-600">
                          {log.document_id ? `#${log.document_id}` : '—'}
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge status={log.status} />
                        </td>
                        <td className="py-3 px-4 text-slate-600 max-w-md">{log.details || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
