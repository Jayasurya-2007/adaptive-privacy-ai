from functools import lru_cache
import json
from pathlib import Path
import threading
from typing import Dict, List, Optional, Tuple
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer
from app.config import get_settings
from app.document.extractor import TextChunk
from app.security.encryption import decrypt_bytes, encrypt_bytes


_index_lock = threading.Lock()


@lru_cache
def get_embedding_model() -> SentenceTransformer:
    settings = get_settings()
    try:
        return SentenceTransformer(settings.embedding_model, local_files_only=True)
    except Exception:
        return SentenceTransformer(settings.embedding_model)


def embed_texts(texts: List[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, 384), dtype="float32")
    model = get_embedding_model()
    vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    return np.asarray(vectors, dtype="float32")


def _user_index_paths(user_id: int) -> Tuple[Path, Path]:
    settings = get_settings()
    base = Path(settings.faiss_dir)
    base.mkdir(parents=True, exist_ok=True)
    return base / f"user_{user_id}.faiss", base / f"user_{user_id}_chunks.enc"


def _load_user_store(user_id: int) -> Tuple[Optional[faiss.IndexFlatIP], List[Dict]]:
    index_path, meta_path = _user_index_paths(user_id)
    if not index_path.exists() or not meta_path.exists():
        return None, []
    index = faiss.read_index(str(index_path))
    encrypted_blob = meta_path.read_bytes()
    raw_json, _ = decrypt_bytes(encrypted_blob, associated_data=f"user:{user_id}:chunks".encode("utf-8"))
    metadata = json.loads(raw_json.decode("utf-8"))
    return index, metadata


def _save_user_store(user_id: int, index: Optional[faiss.IndexFlatIP], metadata: List[Dict]) -> None:
    index_path, meta_path = _user_index_paths(user_id)
    if index is None or not metadata:
        if index_path.exists():
            index_path.unlink()
        if meta_path.exists():
            meta_path.unlink()
        return

    faiss.write_index(index, str(index_path))
    payload = json.dumps(metadata, ensure_ascii=False).encode("utf-8")
    encrypted_blob, _ = encrypt_bytes(payload, associated_data=f"user:{user_id}:chunks".encode("utf-8"))
    meta_path.write_bytes(encrypted_blob)


def index_document_chunks(
    user_id: int,
    document_id: int,
    filename: str,
    chunks: List[TextChunk],
) -> int:
    if not chunks:
        return 0

    texts = [c.text for c in chunks]
    vectors = embed_texts(texts)
    dim = vectors.shape[1]

    new_entries = [
        {
            "document_id": document_id,
            "filename": filename,
            "page_number": c.page_number,
            "chunk_index": c.chunk_index,
            "text": c.text,
        }
        for c in chunks
    ]

    with _index_lock:
        index, metadata = _load_user_store(user_id)
        if index is None:
            index = faiss.IndexFlatIP(dim)
            metadata = []
        index.add(vectors)
        metadata.extend(new_entries)
        _save_user_store(user_id, index, metadata)

    return len(new_entries)


def remove_document_vectors(user_id: int, document_id: int) -> int:
    """
    Completely removes all vector embeddings and encrypted chunk metadata for `document_id`
    by rebuilding the user's FAISS index without that document's vectors.
    """
    with _index_lock:
        index, metadata = _load_user_store(user_id)
        if not metadata:
            return 0
        kept = [m for m in metadata if m["document_id"] != document_id]
        removed_count = len(metadata) - len(kept)
        if removed_count == 0:
            return 0
        if not kept:
            _save_user_store(user_id, None, [])
            return removed_count

        vectors = embed_texts([m["text"] for m in kept])
        rebuilt = faiss.IndexFlatIP(vectors.shape[1])
        rebuilt.add(vectors)
        _save_user_store(user_id, rebuilt, kept)
        return removed_count


def search_user_chunks(
    user_id: int,
    query: str,
    allowed_document_ids: Optional[List[int]] = None,
    top_k: int = 5,
) -> List[Tuple[Dict, float]]:
    with _index_lock:
        index, metadata = _load_user_store(user_id)

    if index is None or not metadata or index.ntotal == 0:
        return []

    query_vec = embed_texts([query])
    search_k = min(index.ntotal, max(top_k * 4, 20))
    scores, indices = index.search(query_vec, search_k)

    allowed_set = set(allowed_document_ids) if allowed_document_ids is not None else None
    results: List[Tuple[Dict, float]] = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0 or idx >= len(metadata):
            continue
        meta = metadata[idx]
        if allowed_set is not None and meta["document_id"] not in allowed_set:
            continue
        results.append((meta, round(float(score), 4)))
        if len(results) >= top_k:
            break
    return results
