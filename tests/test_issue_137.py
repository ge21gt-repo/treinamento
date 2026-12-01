"""Issue #112 (#137) — o gestor inscreve e cancela a inscricao de outra pessoa.

O gestor tem `curso:inscrever_outros`, mas a rota exige `curso:inscrever` antes
de olhar `outros`; sem a permissao, ele tomava 403.
"""

from fastapi import status
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.auth import create_access_token


def _cliente(usuario) -> AsyncClient:
    token = create_access_token(data={"sub": str(usuario.id), "email": usuario.email})
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


async def test_gestor_inscreve_e_cancela_outra_pessoa(
    db_clean, admin_user, gestor_user, participante_user
):
    async with _cliente(admin_user) as admin:
        r = await admin.post("/api/v1/cursos", json={"titulo": "Curso 137", "ordem": 0})
        assert r.status_code == status.HTTP_201_CREATED, r.text
        curso_id = r.json()["id"]

    async with _cliente(gestor_user) as gestor:
        r = await gestor.post(
            "/api/v1/cursos/inscricoes",
            json={"curso_id": curso_id, "usuario_id": str(participante_user.id)},
        )
        assert r.status_code == status.HTTP_201_CREATED, r.text
        inscricao_id = r.json()["id"]
        assert r.json()["usuario_id"] == str(participante_user.id)

        r = await gestor.delete(f"/api/v1/cursos/inscricoes/{inscricao_id}")
        assert r.status_code == status.HTTP_204_NO_CONTENT, r.text


async def test_gestor_inscreve_a_si_mesmo(db_clean, admin_user, gestor_user):
    async with _cliente(admin_user) as admin:
        r = await admin.post("/api/v1/cursos", json={"titulo": "Curso 137b", "ordem": 0})
        curso_id = r.json()["id"]

    async with _cliente(gestor_user) as gestor:
        r = await gestor.post("/api/v1/cursos/inscricoes", json={"curso_id": curso_id})
        assert r.status_code == status.HTTP_201_CREATED, r.text
