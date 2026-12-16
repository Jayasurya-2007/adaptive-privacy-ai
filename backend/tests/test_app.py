import io
import os
from pathlib import Path
import sys
import tempfile
import pytest
from docx import Document as DocxBuilder
import pymupdf

# Ensure backend root is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Configure isolated test environment BEFORE importing app modules
TEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="apai_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_TMP_DIR / 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(TEST_TMP_DIR / "uploads")
os.environ["FAISS_DIR"] = str(TEST_TMP_DIR / "faiss")
os.environ["JWT_SECRET_KEY"] = "test_jwt_secret_key_for_automated_verification_only_123456"
os.environ["AES_MASTER_KEY"] = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

from fastapi.testclient import TestClient  # noqa: E402
from app.database.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import AuditLog, SensitiveEntity, User  # noqa: E402
from app.security.encryption import AESCipherError, decrypt_bytes, encrypt_bytes  # noqa: E402


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as c:
        yield c


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_aes_256_encryption_and_tamper_detection():
    secret_payload = b"Account Holder: Elena Rostova | SSN: 900-45-6789"
    blob, enc_ms = encrypt_bytes(secret_payload, associated_data=b"ctx:1")
    assert blob != secret_payload
    assert enc_ms >= 0.0

    recovered, dec_ms = decrypt_bytes(blob, associated_data=b"ctx:1")
    assert recovered == secret_payload
    assert dec_ms >= 0.0

    # Wrong associated data or corrupted byte must fail authentication
    with pytest.raises(AESCipherError):
        decrypt_bytes(blob, associated_data=b"ctx:2")

    tampered = bytearray(blob)
    tampered[-1] ^= 0xFF
    with pytest.raises(AESCipherError):
        decrypt_bytes(bytes(tampered), associated_data=b"ctx:1")


def test_full_end_to_end_workflow_and_isolation(client: TestClient):
    # 1. Register User A and User B
    reg_a = client.post(
        "/api/auth/register",
        json={
            "username": "alice_research",
            "email": "alice@example.org",
            "password": "StrongPassword123!",
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    token_a = reg_a.json()["access_token"]

    reg_b = client.post(
        "/api/auth/register",
        json={
            "username": "bob_research",
            "email": "bob@example.org",
            "password": "StrongPassword456!",
        },
    )
    assert reg_b.status_code == 201, reg_b.text
    token_b = reg_b.json()["access_token"]

    # Verify password is bcrypt-hashed in SQLite
    db = SessionLocal()
    alice_row = db.query(User).filter(User.username == "alice_research").first()
    assert alice_row is not None
    assert alice_row.password_hash != "StrongPassword123!"
    assert alice_row.password_hash.startswith("$2")
    db.close()

    # Invalid login attempt
    bad_login = client.post(
        "/api/auth/login",
        json={"username_or_email": "alice_research", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # 2. Import all 3 synthetic sample documents as User A
    sample_public = client.post(
        "/api/documents/import-sample",
        json={"sample_key": "public"},
        headers=_auth_header(token_a),
    )
    assert sample_public.status_code == 201, sample_public.text
    pub_doc = sample_public.json()
    assert pub_doc["privacy_level"] == "low"
    assert pub_doc["sensitivity_score"] <= 30
    assert pub_doc["encryption_status"] == "encrypted"

    sample_resume = client.post(
        "/api/documents/import-sample",
        json={"sample_key": "resume"},
        headers=_auth_header(token_a),
    )
    assert sample_resume.status_code == 201, sample_resume.text
    resume_doc = sample_resume.json()
    assert resume_doc["privacy_level"] == "medium"
    assert 31 <= resume_doc["sensitivity_score"] <= 60

    sample_bank = client.post(
        "/api/documents/import-sample",
        json={"sample_key": "bank"},
        headers=_auth_header(token_a),
    )
    assert sample_bank.status_code == 201, sample_bank.text
    bank_doc = sample_bank.json()
    assert bank_doc["privacy_level"] == "high"
    assert bank_doc["sensitivity_score"] >= 61

    # 3. Upload real generated PDF and DOCX files
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page()
    page.insert_text(
        (72, 72),
        "Name: Clara Oswald\nEmail: clara.oswald@example.org\nPhone: (555) 312-9087",
    )
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    up_pdf = client.post(
        "/api/documents/upload",
        files={"file": ("clara_profile.pdf", pdf_bytes, "application/pdf")},
        headers=_auth_header(token_a),
    )
    assert up_pdf.status_code == 201, up_pdf.text
    assert up_pdf.json()["page_count"] == 1
    assert up_pdf.json()["entity_count"] >= 2

    docx_builder = DocxBuilder()
    docx_builder.add_paragraph("Public architecture note on AES-256-GCM encrypted document stores.")
    docx_buf = io.BytesIO()
    docx_builder.save(docx_buf)

    up_docx = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "architecture.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=_auth_header(token_a),
    )
    assert up_docx.status_code == 201, up_docx.text
    assert up_docx.json()["privacy_level"] == "low"

    # 4. Verify zero raw PII in SensitiveEntities and AuditLogs
    db = SessionLocal()
    entities = db.query(SensitiveEntity).all()
    for ent in entities:
        assert "900-45-6789" not in ent.masked_value
        assert "440019283746" not in ent.masked_value
        assert "elena.rostova.demo@example.org" not in ent.masked_value
        assert ent.masked_value.startswith("[") and ent.masked_value.endswith("]")

    logs = db.query(AuditLog).all()
    for log in logs:
        if log.details:
            assert "900-45-6789" not in log.details
            assert "440019283746" not in log.details
    db.close()

    # 5. User B cannot access User A's bank document
    forb_detail = client.get(f"/api/documents/{bank_doc['id']}", headers=_auth_header(token_b))
    assert forb_detail.status_code == 403

    forb_chat = client.post(
        "/api/chat",
        json={"question": "What is the balance?", "document_ids": [bank_doc["id"]]},
        headers=_auth_header(token_b),
    )
    assert forb_chat.status_code == 403

    # 6. Privacy analysis & masked preview for bank statement
    analysis_res = client.get(
        f"/api/privacy/analysis/{bank_doc['id']}",
        headers=_auth_header(token_a),
    )
    assert analysis_res.status_code == 200
    analysis = analysis_res.json()
    assert "900-45-6789" not in analysis["masked_text"]
    assert "440019283746" not in analysis["masked_text"]
    assert "elena.rostova.demo@example.org" not in analysis["masked_text"]
    assert "[GOVERNMENT_ID]" in analysis["masked_text"]
    assert "[BANK_ACCOUNT]" in analysis["masked_text"]

    # 7. RAG query retrieves masked sources cleanly
    chat_res = client.post(
        "/api/chat",
        json={
            "question": "What is the closing balance and payroll deposit?",
            "document_ids": [bank_doc["id"]],
            "mode": "qa",
        },
        headers=_auth_header(token_a),
    )
    assert chat_res.status_code == 200, chat_res.text
    chat_data = chat_res.json()
    assert chat_data["local_only"] is True
    assert chat_data["protected_context_applied"] is True
    assert len(chat_data["sources"]) >= 1
    assert chat_data["sources"][0]["document_id"] == bank_doc["id"]

    # 8. Dashboard & Security Overview reflect real counts
    dash_res = client.get("/api/dashboard", headers=_auth_header(token_a))
    assert dash_res.status_code == 200
    assert dash_res.json()["total_documents"] == 5

    sec_res = client.get("/api/security/overview", headers=_auth_header(token_a))
    assert sec_res.status_code == 200
    assert sec_res.json()["encrypted_documents_count"] == 5

    # 9. Delete bank document & verify vector purge
    del_res = client.delete(f"/api/documents/{bank_doc['id']}", headers=_auth_header(token_a))
    assert del_res.status_code == 200
    assert del_res.json()["purged_vector_chunks"] >= 1

    # 10. Research evaluation benchmark
    eval_res = client.post(
        "/api/evaluation/run",
        json={"include_rag_benchmark": False},
        headers=_auth_header(token_a),
    )
    assert eval_res.status_code == 200, eval_res.text
    ev = eval_res.json()
    assert ev["dataset_size"] == 5
    assert ev["pii_precision"] >= 0.8
    assert ev["pii_recall"] >= 0.8
    assert ev["classification_accuracy"] >= 0.8
    assert ev["avg_encryption_ms"] >= 0.0


def test_configurable_weights_reversible_tokens_and_validation(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "policy_tester",
            "email": "policy_tester@example.org",
            "password": "StrongPassword789!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    # Reject unsupported extension & empty file
    bad_ext = client.post(
        "/api/documents/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=_auth_header(token),
    )
    assert bad_ext.status_code == 400

    empty_file = client.post(
        "/api/documents/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=_auth_header(token),
    )
    assert empty_file.status_code == 400

    # Import synthetic resume (default Medium score)
    res_doc = client.post(
        "/api/documents/import-sample",
        json={"sample_key": "resume"},
        headers=_auth_header(token),
    )
    assert res_doc.status_code == 201
    doc_id = res_doc.json()["id"]
    initial_score = res_doc.json()["sensitivity_score"]
    assert 31 <= initial_score <= 60

    # Update configurable weights & enable reversible tokenization
    pol_res = client.put(
        "/api/privacy/policy",
        json={
            "document_id": doc_id,
            "privacy_level": "high",
            "masking_enabled": True,
            "reversible_tokenization": True,
            "local_ai_only": True,
            "weights": {
                "NAME": 15,
                "EMAIL": 25,
                "PHONE_NUMBER": 25,
                "ADDRESS": 30,
                "BANK_ACCOUNT": 30,
                "GOVERNMENT_ID": 30,
            },
            "masked_categories": ["NAME", "EMAIL", "PHONE_NUMBER", "ADDRESS"],
        },
        headers=_auth_header(token),
    )
    assert pol_res.status_code == 200, pol_res.text

    # Re-check analysis: score should now be elevated to high (>= 61) and indexed tokens present
    analysis = client.get(
        f"/api/privacy/analysis/{doc_id}",
        headers=_auth_header(token),
    )
    assert analysis.status_code == 200
    data = analysis.json()
    assert data["sensitivity_score"] >= 61
    assert data["privacy_level"] == "high"
    assert "[EMAIL_1]" in data["masked_text"]
    assert "jordan.vance.demo@example.com" not in data["masked_text"]

