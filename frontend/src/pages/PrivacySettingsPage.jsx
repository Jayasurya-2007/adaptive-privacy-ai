import React, { useEffect, useState } from 'react'
import { Cpu, Loader2, Save, ShieldCheck } from 'lucide-react'
import api, { extractErrorMessage } from '../services/api'
import { ErrorAlert, LoadingSpinner } from '../components/Badges'

const ALL_CATEGORIES = [
  'NAME',
  'EMAIL',
  'PHONE_NUMBER',
  'ADDRESS',
  'BANK_ACCOUNT',
  'GOVERNMENT_ID',
]

const PRESET_MODES = [
  {
    key: 'low',
    title: 'Low Privacy Mode',
    desc: 'Masks high-risk financial & government IDs while preserving general contact fields.',
  },
  {
    key: 'medium',
    title: 'Medium Privacy Mode',
    desc: 'Masks email, phone, address, bank account, and government ID; keeps names readable.',
  },
  {
    key: 'high',
    title: 'High Privacy Mode',
    desc: 'Masks all 6 sensitive entity categories prior to local LLM inference.',
  },
  {
    key: 'custom',
    title: 'Custom Privacy Configuration',
    desc: 'Choose exact PII categories to mask and fine-tune entity scoring weights.',
  },
]

export default function PrivacySettingsPage() {
  const [docs, setDocs] = useState([])
  const [targetDocId, setTargetDocId] = useState('')
  const [policy, setPolicy] = useState(null)
  const [aiStatus, setAiStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [savedNotice, setSavedNotice] = useState('')

  const loadPolicyAndStatus = async (docIdValue) => {
    setLoading(true)
    setError('')
    try {
      const [policyRes, docsRes, dashRes] = await Promise.all([
        api.get('/privacy/policy', {
          params: docIdValue ? { document_id: Number(docIdValue) } : {},
        }),
        api.get('/documents'),
        api.get('/dashboard'),
      ])
      setPolicy(policyRes.data)
      setDocs(docsRes.data)
      setAiStatus(dashRes.data.ai_status)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load privacy settings.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPolicyAndStatus(targetDocId)
  }, [targetDocId])

  const handleModeChange = (modeKey) => {
    if (!policy) return
    let nextCategories = policy.masked_categories
    if (modeKey === 'low') nextCategories = ['BANK_ACCOUNT', 'GOVERNMENT_ID']
    if (modeKey === 'medium')
      nextCategories = ['EMAIL', 'PHONE_NUMBER', 'ADDRESS', 'BANK_ACCOUNT', 'GOVERNMENT_ID']
    if (modeKey === 'high') nextCategories = [...ALL_CATEGORIES]
    setPolicy({
      ...policy,
      privacy_level: modeKey,
      masked_categories: nextCategories,
    })
  }

  const toggleCategory = (cat) => {
    if (!policy) return
    const exists = policy.masked_categories.includes(cat)
    const updated = exists
      ? policy.masked_categories.filter((c) => c !== cat)
      : [...policy.masked_categories, cat]
    setPolicy({
      ...policy,
      privacy_level: 'custom',
      masked_categories: updated,
    })
  }

  const updateWeight = (cat, val) => {
    if (!policy) return
    const numeric = Math.max(0, Math.min(100, Number(val) || 0))
    setPolicy({
      ...policy,
      weights: { ...policy.weights, [cat]: numeric },
    })
  }

  const handleSave = async () => {
    if (!policy) return
    setSaving(true)
    setError('')
    setSavedNotice('')
    try {
      const res = await api.put('/privacy/policy', {
        document_id: targetDocId ? Number(targetDocId) : null,
        privacy_level: policy.privacy_level,
        masking_enabled: policy.masking_enabled,
        reversible_tokenization: policy.reversible_tokenization,
        local_ai_only: true,
        weights: policy.weights,
        masked_categories: policy.masked_categories,
      })
      setPolicy(res.data)
      setSavedNotice(
        'Privacy policy saved and document sensitivity scores recalculated.',
      )
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to save privacy settings.'))
    } finally {
      setSaving(false)
    }
  }

  if (loading || !policy) return <LoadingSpinner label="Loading privacy configuration..." />

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Privacy &amp; Policy Settings</h1>
          <p className="text-sm text-slate-500">
            Configure adaptive masking levels, scoring weights, and document-specific permissions.
          </p>
        </div>

        <select
          value={targetDocId}
          onChange={(e) => setTargetDocId(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm text-slate-800"
        >
          <option value="">Global Default Policy (All Documents)</option>
          {docs.map((d) => (
            <option key={d.id} value={d.id}>
              Document Override: {d.filename}
            </option>
          ))}
        </select>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {savedNotice && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-lg text-sm">
          {savedNotice}
        </div>
      )}

      {/* Local AI Processing Guarantee */}
      <div className="bg-[#0b152c] text-white rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400 shrink-0">
            <Cpu className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-semibold flex items-center gap-2">
              <span>Local AI Processing Indicator</span>
              <span className="px-2 py-0.5 rounded-full text-[11px] bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                100% Local Enforced
              </span>
            </div>
            <p className="text-xs text-slate-300 mt-1">
              {aiStatus?.message || 'External AI APIs are disabled. Embeddings (FAISS) and LLM inference (Ollama) run locally.'}
            </p>
          </div>
        </div>
        <div className="text-xs font-mono text-blue-300 shrink-0">
          Endpoint: {aiStatus?.base_url || 'http://localhost:11434'}
        </div>
      </div>

      {/* Mode Selection */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Privacy Protection Mode</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {PRESET_MODES.map((m) => {
            const active = policy.privacy_level === m.key
            return (
              <button
                key={m.key}
                type="button"
                onClick={() => handleModeChange(m.key)}
                className={`text-left p-4 rounded-xl border transition-colors ${
                  active
                    ? 'border-blue-600 bg-blue-50/50 ring-1 ring-blue-600'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="text-sm font-semibold text-slate-900">{m.title}</div>
                <div className="text-xs text-slate-500 mt-1">{m.desc}</div>
              </button>
            )
          })}
        </div>

        {/* Toggles */}
        <div className="pt-4 border-t border-slate-100 grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="flex items-start gap-3 p-3.5 rounded-lg border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={policy.masking_enabled}
              onChange={(e) => setPolicy({ ...policy, masking_enabled: e.target.checked })}
              className="mt-0.5 rounded border-slate-300 text-blue-600"
            />
            <div>
              <div className="text-sm font-medium text-slate-800">Enable PII Masking</div>
              <div className="text-xs text-slate-500">
                Redacts detected sensitive spans before context reaches the local LLM.
              </div>
            </div>
          </label>

          <label className="flex items-start gap-3 p-3.5 rounded-lg border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={policy.reversible_tokenization}
              onChange={(e) =>
                setPolicy({ ...policy, reversible_tokenization: e.target.checked })
              }
              className="mt-0.5 rounded border-slate-300 text-blue-600"
            />
            <div>
              <div className="text-sm font-medium text-slate-800">
                Reversible Tokenization (Indexed Placeholders)
              </div>
              <div className="text-xs text-slate-500">
                Assigns indexed tokens like [EMAIL_1] in memory for authorized document previews. Off by default.
              </div>
            </div>
          </label>
        </div>
      </div>

      {/* Category Checkboxes & Configurable Scoring Weights */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">PII Categories to Mask</h2>
          <p className="text-xs text-slate-500">
            Select which sensitive categories are replaced with placeholders during inference and preview.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
            {ALL_CATEGORIES.map((cat) => {
              const checked = policy.masked_categories.includes(cat)
              return (
                <label
                  key={cat}
                  className="flex items-center gap-2.5 p-2.5 rounded-lg border border-slate-200 cursor-pointer hover:bg-slate-50"
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleCategory(cat)}
                    className="rounded border-slate-300 text-blue-600"
                  />
                  <span className="text-xs font-mono font-medium text-slate-800">{cat}</span>
                </label>
              )
            })}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">
            Adaptive Sensitivity Weights (0–100)
          </h2>
          <p className="text-xs text-slate-500">
            Score = MIN(100, Sum of detected entity weights). Adjusting weights recalculates document risk levels.
          </p>
          <div className="space-y-2.5 pt-2">
            {ALL_CATEGORIES.map((cat) => (
              <div key={cat} className="flex items-center justify-between gap-4">
                <span className="text-xs font-mono text-slate-700">{cat}</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={policy.weights?.[cat] ?? 0}
                  onChange={(e) => updateWeight(cat, e.target.value)}
                  className="w-24 px-2.5 py-1.5 rounded-lg border border-slate-300 text-sm text-right font-mono"
                />
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          disabled={saving}
          onClick={handleSave}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#0b152c] text-white text-sm font-medium hover:bg-[#122143] disabled:opacity-50"
        >
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          <span>Save Privacy Policy</span>
        </button>
      </div>
    </div>
  )
}
