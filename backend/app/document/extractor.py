from dataclasses import dataclass
import io
import os
from pathlib import Path
import re
import shutil
from typing import List, Tuple
import pymupdf
from docx import Document as DocxDocument
from PIL import Image
import pytesseract
from app.config import get_settings


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "application/octet-stream",
}


class DocumentExtractionError(Exception):
    """Raised when document validation or text extraction fails."""


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    used_ocr: bool = False


@dataclass
class TextChunk:
    page_number: int
    chunk_index: int
    text: str


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "document.txt").name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base).strip("._")
    return cleaned or "document.txt"


def validate_upload_file(filename: str, content_type: str | None, payload: bytes) -> Tuple[str, str]:
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentExtractionError(
            f"Unsupported file type '{ext}'. Allowed extensions: PDF, DOCX, TXT."
        )
    if len(payload) == 0:
        raise DocumentExtractionError("Uploaded file is empty.")
    if len(payload) > settings.max_upload_bytes:
        raise DocumentExtractionError(
            f"File exceeds maximum allowed size of {settings.max_upload_mb} MB."
        )
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype and ctype not in ALLOWED_CONTENT_TYPES:
        raise DocumentExtractionError(f"Unsupported MIME content type '{ctype}'.")
    return safe_name, ext


def _is_tesseract_available() -> bool:
    settings = get_settings()
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        return os.path.exists(settings.tesseract_cmd)
    return shutil.which("tesseract") is not None


def _ocr_pdf_page(page: pymupdf.Page) -> str:
    if not _is_tesseract_available():
        return ""
    pix = page.get_pixmap(dpi=200)
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(image).strip()


def extract_document_pages(filename: str, payload: bytes) -> Tuple[List[ExtractedPage], bool]:
    """
    Extracts text page-by-page from PDF, DOCX, or TXT.
    Uses Tesseract OCR as fallback on PDF pages with empty/scanned text when available.
    Returns (pages, ocr_unavailable_warning).
    """
    ext = Path(filename).suffix.lower()
    ocr_unavailable_warning = False

    if ext == ".txt":
        text = None
        for encoding in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                text = payload.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise DocumentExtractionError("Unable to decode TXT file content.")
        cleaned = text.strip()
        if not cleaned:
            raise DocumentExtractionError("TXT document contains no readable text.")
        return [ExtractedPage(page_number=1, text=cleaned, used_ocr=False)], False

    if ext == ".docx":
        try:
            doc = DocxDocument(io.BytesIO(payload))
            parts: List[str] = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        parts.append(row_text)
            full_text = "\n".join(parts).strip()
            if not full_text:
                raise DocumentExtractionError("DOCX document contains no readable text.")
            return [ExtractedPage(page_number=1, text=full_text, used_ocr=False)], False
        except DocumentExtractionError:
            raise
        except Exception as exc:
            raise DocumentExtractionError(f"Failed to parse DOCX file: {exc}") from exc

    if ext == ".pdf":
        try:
            pdf = pymupdf.open(stream=payload, filetype="pdf")
            pages: List[ExtractedPage] = []
            for idx, page in enumerate(pdf, start=1):
                raw_text = (page.get_text("text") or "").strip()
                used_ocr = False
                if not raw_text:
                    if _is_tesseract_available():
                        raw_text = _ocr_pdf_page(page)
                        used_ocr = bool(raw_text)
                    else:
                        ocr_unavailable_warning = True
                if raw_text:
                    pages.append(ExtractedPage(page_number=idx, text=raw_text, used_ocr=used_ocr))
            pdf.close()
            if not pages:
                if ocr_unavailable_warning:
                    raise DocumentExtractionError(
                        "Scanned PDF detected with no embedded text, and Tesseract OCR is not installed on this host."
                    )
                raise DocumentExtractionError("PDF document contains no extractable text.")
            return pages, ocr_unavailable_warning
        except DocumentExtractionError:
            raise
        except Exception as exc:
            raise DocumentExtractionError(f"Failed to parse PDF file: {exc}") from exc

    raise DocumentExtractionError(f"Unsupported extension '{ext}'.")


def chunk_pages(
    pages: List[ExtractedPage],
    chunk_size: int = 550,
    chunk_overlap: int = 80,
) -> List[TextChunk]:
    """Splits extracted pages into overlapping character chunks while preserving page references."""
    chunks: List[TextChunk] = []
    global_idx = 0
    for page in pages:
        text = re.sub(r"\n{3,}", "\n\n", page.text.strip())
        if not text:
            continue
        start = 0
        length = len(text)
        while start < length:
            end = min(length, start + chunk_size)
            if end < length:
                # Try breaking cleanly at a newline or space
                split_pos = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
                if split_pos > start + chunk_size // 2:
                    end = split_pos
            segment = text[start:end].strip()
            if segment:
                chunks.append(
                    TextChunk(
                        page_number=page.page_number,
                        chunk_index=global_idx,
                        text=segment,
                    )
                )
                global_idx += 1
            if end >= length:
                break
            start = max(end - chunk_overlap, start + 1)
    return chunks
