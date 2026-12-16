import React, { useEffect, useRef, useState } from 'react'
import {
  Eye,
  EyeOff,
  FileText,
  FlaskConical,
  Loader2,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react'
import api, { extractErrorMessage } from '../services/api'
import {
  EncryptionBadge,
  ErrorAlert,
  LoadingSpinner,
  SensitivityBadge,
  StatusBadge,
} from '../components/Badges'

export default function DocumentsPage() {
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [previewDoc, setPreviewDoc] = useState(null)
  const [revealOriginal, setRevealOriginal] = useState(false)
  const [previewLoading, setPreviewLoading] = useState(false)
  const fileInputRef = useRef(null)

  const fetchDocuments = async () => {
    setLoading(true)
    try {
      const res = await api.get('/documents')
      setDocs(res.data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to fetch documents.'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDocuments()
  }, [])

  const uploadFile = async (file) => {
    if (!file) return
    setError('')
    setNotice('')
    setUploading(true)
    const formData = new FormData()
    formData.append('file', file)
    try {
      const res = await api.post('/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setNotice(
        `Uploaded & AES-256 encrypted "${res.data.filename}" — Sensitivity Score: ${res.data.sensitivity_score}/100 (${res.data.privacy_level}).`,
      )
      await fetchDocuments()
    } catch (err) {
      setError(extractErrorMessage(err, 'Document upload failed.'))
    } finally {
      setUploading(false)
    }
  }

  const importSample = async (sampleKey) => {
    setError('')
    setNotice('')
    setUploading(true)
    try {
      const res = await api.post('/documents/import-sample', { sample_key: sampleKey })
      setNotice(
        `Imported synthetic sample "${res.data.filename}" — Score: ${res.data.sensitivity_score}/100 (${res.data.privacy_level}).`,
      )
      await fetchDocuments()
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to import sample document.'))
    } finally {
      setUploading(false)
    }
  }

  const openPreview = async (docId, showOriginal = false) => {
    setPreviewLoading(true)
    setError('')
    try {
      const res = await api.get(`/documents/${docId}/preview`, {
        params: { reveal_original: showOriginal },
      })
      setPreviewDoc(res.data)
      setRevealOriginal(showOriginal)
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to decrypt document preview.'))
    } finally {
      setPreviewLoading(false)
    }
  }

  const handleDelete = async (doc) => {
    if (
      !window.confirm(
        `Delete "${doc.filename}"? This revokes access, deletes the encrypted file, and purges all FAISS vector embeddings.`,
      )
    ) {
      return
    }
    setError('')
    setNotice('')
    try {
      const res = await api.delete(`/documents/${doc.id}`)
      setNotice(
        `Deleted "${doc.filename}" and purged ${res.data.purged_vector_chunks} FAISS vector chunks.`,
      )
      if (previewDoc?.id === doc.id) setPreviewDoc(null)
      await fetchDocuments()
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete document.'))
    }
  }

  const formatBytes = (bytes) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Document Vault</h1>
        <p className="text-sm text-slate-500">
          Upload PDF, DOCX, or TXT files. Documents are analyzed for PII, AES-256 encrypted at rest, and indexed locally in FAISS.
        </p>
      </div>

      <ErrorAlert message={error} onDismiss={() => setError('')} />

      {notice && (
        <div className="bg-blue-50 border border-blue-200 text-blue-900 px-4 py-3 rounded-lg text-sm flex items-center justify-between">
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice('')}
            className="text-xs font-medium text-blue-700 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Drag and Drop Upload Area */}
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          if (e.dataTransfer.files?.[0]) {
            uploadFile(e.dataTransfer.files[0])
          }
        }}
        className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors bg-white ${
          dragActive ? 'border-blue-600 bg-blue-50/40' : 'border-slate-300 hover:border-slate-400'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.txt"
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.[0]) uploadFile(e.target.files[0])
            e.target.value = ''
          }}
        />
        <div className="mx-auto w-11 h-11 rounded-full bg-slate-100 flex items-center justify-center text-blue-600 mb-3">
          {uploading ? (
            <Loader2 className="w-5 h-5 animate-spin" />
          ) : (
            <UploadCloud className="w-5 h-5" />
          )}
        </div>
        <p className="text-sm font-medium text-slate-800">
          {uploading
            ? 'Extracting text, scanning PII, encrypting with AES-256, and indexing...'
            : 'Drag and drop your PDF, DOCX, or TXT document here'}
        </p>
        <p className="text-xs text-slate-500 mt-1">Maximum file size: 15 MB</p>
        <button
          type="button"
          disabled={uploading}
          onClick={() => fileInputRef.current?.click()}
          className="mt-4 px-4 py-2 rounded-lg bg-[#0b152c] text-white text-xs font-medium hover:bg-[#122143] disabled:opacity-50"
        >
          Browse Local Files
        </button>

        {/* Quick Synthetic Sample Loaders */}
        <div className="mt-5 pt-4 border-t border-slate-100 flex flex-wrap items-center justify-center gap-2">
          <span className="text-xs text-slate-500 inline-flex items-center gap-1 mr-1">
            <FlaskConical className="w-3.5 h-3.5 text-blue-600" />
            Synthetic Samples:
          </span>
          <button
            type="button"
            disabled={uploading}
            onClick={() => importSample('public')}
            className="px-2.5 py-1 rounded-md border border-slate-200 text-xs text-slate-700 hover:bg-slate-50"
          >
            + Public Brief (Low)
          </button>
          <button
            type="button"
            disabled={uploading}
            onClick={() => importSample('resume')}
            className="px-2.5 py-1 rounded-md border border-slate-200 text-xs text-slate-700 hover:bg-slate-50"
          >
            + Synthetic Resume (Med)
          </button>
          <button
            type="button"
            disabled={uploading}
            onClick={() => importSample('bank')}
            className="px-2.5 py-1 rounded-md border border-slate-200 text-xs text-slate-700 hover:bg-slate-50"
          >
            + Bank Statement (High)
          </button>
        </div>
      </div>

      {/* Document Table */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">
            Stored Documents ({docs.length})
          </h2>
        </div>

        {loading ? (
          <LoadingSpinner label="Loading encrypted documents..." />
        ) : docs.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-500">
            Your vault is empty. Upload a document or load a synthetic sample above.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-3 px-4 font-semibold">Document</th>
                  <th className="py-3 px-4 font-semibold">Size / Pages</th>
                  <th className="py-3 px-4 font-semibold">Sensitivity</th>
                  <th className="py-3 px-4 font-semibold">Entities</th>
                  <th className="py-3 px-4 font-semibold">Encryption</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {docs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70">
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-2.5">
                        <FileText className="w-4 h-4 text-blue-600 shrink-0" />
                        <div>
                          <div className="font-medium text-slate-900">{doc.filename}</div>
                          <div className="text-xs text-slate-500">
                            {new Date(doc.uploaded_at).toLocaleString()}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-slate-600">
                      <div>{formatBytes(doc.file_size)}</div>
                      <div className="text-slate-400">
                        {doc.page_count} pg • {doc.chunk_count} chunks
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <SensitivityBadge level={doc.privacy_level} score={doc.sensitivity_score} />
                    </td>
                    <td className="py-3.5 px-4 text-xs font-medium text-slate-700">
                      {doc.entity_count} detected
                    </td>
                    <td className="py-3.5 px-4">
                      <EncryptionBadge status={doc.encryption_status} />
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge status={doc.processing_status} />
                    </td>
                    <td className="py-3.5 px-4 text-right space-x-2 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => openPreview(doc.id, false)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Preview
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(doc)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-rose-200 text-xs font-medium text-rose-700 hover:bg-rose-50"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Preview Modal */}
      {(previewDoc || previewLoading) && (
        <div className="fixed inset-0 z-50 bg-slate-950/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-3xl w-full max-h-[85vh] flex flex-col shadow-xl border border-slate-200">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  {previewDoc ? previewDoc.filename : 'Decrypting Document...'}
                </h3>
                {previewDoc && (
                  <p className="text-xs text-slate-500 mt-0.5">
                    Sensitivity Score: {previewDoc.sensitivity_score}/100 • {previewDoc.entity_count} entities masked
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                {previewDoc && (
                  <button
                    type="button"
                    onClick={() => openPreview(previewDoc.id, !revealOriginal)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {revealOriginal ? (
                      <>
                        <EyeOff className="w-3.5 h-3.5" />
                        Show Masked Only
                      </>
                    ) : (
                      <>
                        <Eye className="w-3.5 h-3.5" />
                        Reveal Original (Authorized)
                      </>
                    )}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setPreviewDoc(null)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="p-5 overflow-y-auto space-y-4">
              {previewLoading ? (
                <LoadingSpinner label="Decrypting AES-256 payload and applying privacy policy..." />
              ) : (
                <>
                  <div>
                    <div className="text-xs font-semibold text-blue-700 uppercase tracking-wider mb-1.5">
                      Protected / Masked Text
                    </div>
                    <pre className="p-4 rounded-lg bg-slate-900 text-slate-100 text-xs font-mono whitespace-pre-wrap leading-relaxed">
                      {previewDoc.masked_text}
                    </pre>
                  </div>
                  {revealOriginal && previewDoc.original_text && (
                    <div>
                      <div className="text-xs font-semibold text-rose-700 uppercase tracking-wider mb-1.5">
                        Original Unmasked Text (Audit Logged)
                      </div>
                      <pre className="p-4 rounded-lg bg-rose-50 border border-rose-200 text-slate-900 text-xs font-mono whitespace-pre-wrap leading-relaxed">
                        {previewDoc.original_text}
                      </pre>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
