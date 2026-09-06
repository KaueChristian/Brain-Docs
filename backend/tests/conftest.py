"""
Configuração compartilhada dos testes.

As rotas de /api (ingest, chat) agora exigem sessão autenticada
(dependencies=[Depends(get_current_user_uuid)] em api/routes.py). Os testes
de integração dessas rotas não devem simular um login real (senha, bcrypt,
JWT) pois isso testaria o módulo de autenticação de novo, não a lógica de
ingestão/chat. Em vez disso, sobrescrevemos a dependência de autenticação
para todos os testes, simulando um usuário já autenticado com um UUID fixo.
"""
import pytest
from main import app
from services.auth import get_current_user_uuid

TEST_USER_UUID = "00000000-0000-0000-0000-000000000000"


def _fake_current_user_uuid():
    return TEST_USER_UUID


@pytest.fixture(autouse=True, scope="session")
def _override_auth():
    app.dependency_overrides[get_current_user_uuid] = _fake_current_user_uuid
    yield
    app.dependency_overrides.pop(get_current_user_uuid, None)
