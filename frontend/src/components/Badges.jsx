import React from 'react'
import { AlertCircle, CheckCircle2, Lock, Loader2, ShieldAlert } from 'lucide-react'

export function SensitivityBadge({ level, score }) {
  const styles = {
    low: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    medium: 'bg-amber-50 text-amber-700 border-amber-200',
    high: 'bg-rose-50 text-rose-700 border-rose-200',
  }
  const normalized = (level || 'low').toLowerCase()
  const label = normalized.charAt(0).toUpperCase() + normalized.slice(1)

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${
        styles[normalized] || styles.low
      }`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          normalized === 'high'
            ? 'bg-rose-600'
            : normalized === 'medium'
              ? 'bg-amber-500'
              : 'bg-emerald-500'
        }`}
      />
      {label}
      {typeof score === 'number' ? ` (${score})` : ''}
    </span>
  )
}

export function EncryptionBadge({ status }) {
  const ok = status === 'encrypted'
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium border ${
        ok
          ? 'bg-blue-50 text-blue-700 border-blue-200'
          : 'bg-rose-50 text-rose-700 border-rose-200'
      }`}
    >
      <Lock className="w-3 h-3" />
      {ok ? 'AES-256 Encrypted' : status || 'Unencrypted'}
    </span>
  )
}

export function StatusBadge({ status }) {
  const s = (status || '').toLowerCase()
  const cls =
    s === 'success' || s === 'completed'
      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
      : s === 'warning'
        ? 'bg-amber-50 text-amber-700 border-amber-200'
        : 'bg-rose-50 text-rose-700 border-rose-200'
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium border ${cls}`}>
      {s === 'success' || s === 'completed' ? (
        <CheckCircle2 className="w-3 h-3" />
      ) : (
        <ShieldAlert className="w-3 h-3" />
      )}
      {status}
    </span>
  )
}

export function LoadingSpinner({ label = 'Loading...' }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-8 text-sm text-slate-500">
      <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorAlert({ message, onDismiss }) {
  if (!message) return null
  return (
    <div className="flex items-start justify-between gap-3 bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-lg text-sm">
      <div className="flex items-start gap-2.5">
        <AlertCircle className="w-4 h-4 mt-0.5 shrink-0 text-rose-600" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="text-xs font-medium text-rose-700 hover:text-rose-900"
        >
          Dismiss
        </button>
      )}
    </div>
  )
}
