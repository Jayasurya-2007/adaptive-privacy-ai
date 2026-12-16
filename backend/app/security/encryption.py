import base64
import hashlib
import os
import time
from typing import Tuple
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.config import get_settings


MAGIC_HEADER = b"APAI1"  # Adaptive Privacy AI v1 encrypted payload header
NONCE_BYTES = 12


class AESCipherError(Exception):
    """Raised when AES-256 encryption or decryption fails or key is misconfigured."""


def _resolve_aes_256_key() -> bytes:
    settings = get_settings()
    raw = (settings.aes_master_key or "").strip()
    if not raw or raw.startswith("replace-with"):
        raise AESCipherError("AES_MASTER_KEY is not configured in environment variables.")

    # Accept 32-byte urlsafe/standard base64 key, 64-char hex, or derive 32 bytes via SHA-256
    try:
        decoded = base64.urlsafe_b64decode(raw.encode("utf-8"))
        if len(decoded) == 32:
            return decoded
    except Exception:
        pass

    if len(raw) == 64:
        try:
            hex_bytes = bytes.fromhex(raw)
            if len(hex_bytes) == 32:
                return hex_bytes
        except ValueError:
            pass

    if len(raw.encode("utf-8")) >= 32:
        return hashlib.sha256(raw.encode("utf-8")).digest()

    raise AESCipherError("AES_MASTER_KEY must provide at least 256 bits of entropy.")


def encrypt_bytes(plaintext: bytes, associated_data: bytes | None = None) -> Tuple[bytes, float]:
    """
    Encrypts bytes using AES-256-GCM with a random 96-bit nonce.
    Returns (ciphertext_blob, elapsed_ms).
    """
    start = time.perf_counter()
    try:
        key = _resolve_aes_256_key()
        nonce = os.urandom(NONCE_BYTES)
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data)
        blob = MAGIC_HEADER + nonce + ciphertext
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return blob, elapsed_ms
    except AESCipherError:
        raise
    except Exception as exc:
        raise AESCipherError(f"AES-256 encryption failed: {exc}") from exc


def decrypt_bytes(blob: bytes, associated_data: bytes | None = None) -> Tuple[bytes, float]:
    """
    Decrypts an AES-256-GCM blob produced by encrypt_bytes.
    Returns (plaintext_bytes, elapsed_ms).
    """
    start = time.perf_counter()
    try:
        if not blob.startswith(MAGIC_HEADER) or len(blob) <= len(MAGIC_HEADER) + NONCE_BYTES:
            raise AESCipherError("Encrypted payload header is invalid or corrupted.")
        key = _resolve_aes_256_key()
        offset = len(MAGIC_HEADER)
        nonce = blob[offset : offset + NONCE_BYTES]
        ciphertext = blob[offset + NONCE_BYTES :]
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
        return plaintext, elapsed_ms
    except AESCipherError:
        raise
    except Exception as exc:
        raise AESCipherError(f"AES-256 decryption failed: {exc}") from exc


def verify_aes_configuration() -> dict:
    """Checks whether AES-256 key configuration is valid without exposing the key."""
    try:
        key = _resolve_aes_256_key()
        return {
            "configured": True,
            "algorithm": "AES-256-GCM",
            "key_bits": len(key) * 8,
        }
    except AESCipherError as exc:
        return {
            "configured": False,
            "algorithm": "AES-256-GCM",
            "error": str(exc),
        }
