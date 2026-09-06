"""
GOV-2: /api/ingest e /api/chat devem recusar requisições sem sessão válida.

Este teste desliga momentaneamente o dependency_override de autenticação
(aplicado globalmente em conftest.py) para confirmar que a proteção real
está em vigor no router, e não apenas mascarada pelo override dos demais
testes.
"""
from fastapi.testclient import TestClient
from main import app
from services.auth import get_current_user_uuid

client = TestClient(app)


def test_chat_without_session_is_rejected():
    previous = app.dependency_overrides.pop(get_current_user_uuid, None)
    try:
        response = client.post("/api/chat", json={"question": "teste"})
        assert response.status_code == 401
    finally:
        if previous is not None:
            app.dependency_overrides[get_current_user_uuid] = previous


def test_ingest_without_session_is_rejected():
    previous = app.dependency_overrides.pop(get_current_user_uuid, None)
    try:
        response = client.post(
            "/api/ingest",
            files=[("files", ("test.txt", b"conteudo", "text/plain"))]
        )
        assert response.status_code == 401
    finally:
        if previous is not None:
            app.dependency_overrides[get_current_user_uuid] = previous
