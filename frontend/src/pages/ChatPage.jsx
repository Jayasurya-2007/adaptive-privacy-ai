import React, { useEffect, useState } from 'react'
import {
  Bot,
  Cpu,
  FileText,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  User as UserIcon,
} from 'lucide-react'
import api, { extractErrorMessage } from '../services/api'
import { ErrorAlert, LoadingSpinner, SensitivityBadge } from '../components/Badges'

export default function ChatPage() {
  const [docs, setDocs] = useState([])
  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [mode, setMode] = useState('qa')
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([api.get('/documents'), api.get('/chat/history')])
      .then(([docsRes, histRes]) => {
        setDocs(docsRes.data)
        const reversed = [...histRes.data].reverse()
        const mapped = reversed.map((h) => ({
          id: h.id,
          question: h.question,
          answer: h.answer,
          sources: h.sources || [],
          privacy_mode: h.privacy_mode,
          latency_ms: h.latency_ms,
          ollama_available: !h.answer.startsWith('Local AI Inference Unavailable'),
        }))
        setMessages(mapped)
      })
      .catch((err) => setError(extractErrorMessage(err, 'Failed to load chat workspace.')))
      .finally(() => setLoading(false))
  }, [])

  const toggleDocSelection = (docId) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId],
    )
  }

  const sendQuery = async (overrideQuestion, overrideMode) => {
    const q = (overrideQuestion ?? question).trim()
    const m = overrideMode ?? mode
    if (!q || sending) return
    setError('')
    setSending(true)
    try {
      const res = await api.post('/chat', {
        question: q,
        document_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
        mode: m,
      })
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          question: q,
          answer: res.data.answer,
          sources: res.data.sources || [],
          privacy_mode: res.data.privacy_mode,
          latency_ms: res.data.latency_ms,
          ollama_available: res.data.ollama_available,
        },
      ])
      if (!overrideQuestion) setQuestion('')
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to process RAG query.'))
    } finally {
      setSending(false)
    }
  }

  const clearHistory = async () => {
    try {
      await api.delete('/chat/history')
      setMessages([])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to clear chat history.'))
    }
  }

  if (loading) return <LoadingSpinner label="Initializing local RAG chat..." />

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
      {/* Left Document Scope Panel */}
      <div className="lg:col-span-1 space-y-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-semibold text-slate-900">Document Scope</h2>
            {selectedDocIds.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedDocIds([])}
                className="text-xs text-blue-600 hover:underline"
              >
                All ({docs.length})
              </button>
            )}
          </div>
          <p className="text-xs text-slate-500 mb-3">
            Select specific documents or leave unselected to query all documents.
          </p>

          {docs.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">No documents uploaded.</p>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {docs.map((doc) => {
                const checked = selectedDocIds.includes(doc.id)
                return (
                  <label
                    key={doc.id}
                    className={`flex items-start gap-2.5 p-2.5 rounded-lg border cursor-pointer transition-colors ${
                      checked
                        ? 'border-blue-500 bg-blue-50/50'
                        : 'border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleDocSelection(doc.id)}
                      className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-600"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-medium text-slate-800 truncate">
                        {doc.filename}
                      </div>
                      <div className="mt-1">
                        <SensitivityBadge level={doc.privacy_level} score={doc.sensitivity_score} />
                      </div>
                    </div>
                  </label>
                )
              })}
            </div>
          )}
        </div>

        <div className="bg-[#0b152c] text-slate-200 rounded-xl p-4 text-xs space-y-2">
          <div className="flex items-center gap-2 font-semibold text-white">
            <ShieldCheck className="w-4 h-4 text-blue-400" />
            <span>Privacy-Filtered RAG</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            Retrieved FAISS chunks are masked according to your active Privacy Policy before reaching local Llama 3.2 via Ollama.
          </p>
        </div>
      </div>

      {/* Right Chat Workspace */}
      <div className="lg:col-span-3 flex flex-col bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden min-h-[600px]">
        <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-blue-600" />
            <span className="text-sm font-semibold text-slate-900">AI Document Assistant</span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-[11px] font-medium text-slate-600">
              <Cpu className="w-3 h-3 text-blue-600" />
              Local Ollama (Llama 3.2)
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={sending || docs.length === 0}
              onClick={() =>
                sendQuery('Summarize the key points across the selected documents.', 'summarize')
              }
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5 text-blue-600" />
              Summarize
            </button>
            <button
              type="button"
              disabled={sending || docs.length === 0}
              onClick={() =>
                sendQuery('Extract key dates, amounts, roles, and structured facts.', 'extract')
              }
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <FileText className="w-3.5 h-3.5 text-blue-600" />
              Extract Key Info
            </button>
            {messages.length > 0 && (
              <button
                type="button"
                onClick={clearHistory}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-rose-200 text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Clear
              </button>
            )}
          </div>
        </div>

        <div className="p-4">
          <ErrorAlert message={error} onDismiss={() => setError('')} />
        </div>

        {/* Messages */}
        <div className="flex-1 px-5 pb-5 space-y-5 overflow-y-auto max-h-[520px]">
          {messages.length === 0 ? (
            <div className="py-16 text-center text-sm text-slate-500">
              Ask a question about your uploaded documents. Sources and page references will appear below each answer.
            </div>
          ) : (
            messages.map((msg) => (
              <div key={msg.id} className="space-y-3">
                <div className="flex justify-end">
                  <div className="max-w-2xl bg-[#0b152c] text-white rounded-xl px-4 py-2.5 text-sm flex items-start gap-2.5">
                    <UserIcon className="w-4 h-4 mt-0.5 text-blue-300 shrink-0" />
                    <span>{msg.question}</span>
                  </div>
                </div>

                <div className="flex justify-start">
                  <div className="max-w-3xl w-full bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                    <div className="flex items-start gap-2.5">
                      <Bot className="w-4 h-4 mt-1 text-blue-600 shrink-0" />
                      <div className="text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">
                        {msg.answer}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-slate-500">
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        Policy: {msg.privacy_mode}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white border border-slate-200">
                        Latency: {msg.latency_ms} ms
                      </span>
                      {!msg.ollama_available && (
                        <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200">
                          Ollama Fallback Notice
                        </span>
                      )}
                    </div>

                    {msg.sources && msg.sources.length > 0 && (
                      <div className="pt-2 border-t border-slate-200 space-y-2">
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                          Retrieved Protected Sources ({msg.sources.length})
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          {msg.sources.map((src, idx) => (
                            <div
                              key={idx}
                              className="bg-white border border-slate-200 rounded-lg p-2.5 text-xs"
                            >
                              <div className="flex items-center justify-between font-medium text-slate-800">
                                <span className="truncate">{src.filename}</span>
                                <span className="text-[11px] text-blue-600 shrink-0 ml-2">
                                  Pg {src.page_number} • {(src.relevance_score * 100).toFixed(0)}%
                                </span>
                              </div>
                              <p className="mt-1 text-[11px] font-mono text-slate-600 line-clamp-3">
                                {src.masked_excerpt}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Input Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            sendQuery()
          }}
          className="p-4 border-t border-slate-200 bg-slate-50 flex flex-col sm:flex-row gap-2.5"
        >
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="px-3 py-2.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-700"
          >
            <option value="qa">Q&amp;A</option>
            <option value="summarize">Summarize</option>
            <option value="extract">Extract</option>
          </select>
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question grounded in your documents..."
            className="flex-1 px-3.5 py-2.5 rounded-lg border border-slate-300 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
          />
          <button
            type="submit"
            disabled={sending || !question.trim()}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-[#0b152c] text-white text-sm font-medium hover:bg-[#122143] disabled:opacity-50"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            <span>Ask</span>
          </button>
        </form>
      </div>
    </div>
  )
}
