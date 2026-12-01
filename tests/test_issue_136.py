"""Issue #111 (#136) — curso obrigatorio e atribuicao em lote.

Cobre o campo `obrigatorio` no CRUD, o `POST /cursos/{id}/atribuicoes`
(idempotente, recusados sem abortar o lote), o pre-requisito, os 422/403/404 e
o gestor passando com `curso:inscrever_outros`.
"""

import uuid

from fastapi import status
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.main import app
from app.models.usuario import Usuario, UsuarioPerfil
from app.services.auth import create_access_token, hash_password


def _cliente(usuario) -> AsyncClient:
    token = create_access_token(data={"sub": str(usuario.id), "email": usuario.email})
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {token}"},
    )


async def _usuario(perfil: str = "participante", ativo: bool = True):
    engine = create_async_engine(settings.DATABASE_URL)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    usuario_id = uuid.uuid4()
    email = f"{perfil}.{usuario_id.hex[:8]}@test.com"
    try:
        async with maker() as sessao:
            sessao.add(
                Usuario(
                    id=usuario_id,
                    nome_completo=perfil,
                    email=email,
                    senha_hash=hash_password("test123"),
                    ativo=ativo,
                    status_credenciamento="aprovado",
                    aceite_lgpd=True,
                )
            )
            await sessao.flush()
            perfil_id = (
                await sessao.execute(
                    text("SELECT id FROM lms.perfis WHERE nome = :nome"), {"nome": perfil}
                )
            ).scalar_one()
            sessao.add(UsuarioPerfil(usuario_id=usuario_id, perfil_id=perfil_id))
            await sessao.commit()
    finally:
        await engine.dispose()
    return usuario_id, email


async def _curso(client, **extra) -> int:
    r = await client.post(
        "/api/v1/cursos", json={"titulo": "Curso 136", "ordem": 0, **extra}
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text
    return r.json()["id"]


async def test_curso_obrigatorio_no_crud(client):
    curso_id = await _curso(client, obrigatorio=True)

    r = await client.get(f"/api/v1/cursos/{curso_id}")
    assert r.status_code == status.HTTP_200_OK, r.text
    assert r.json()["obrigatorio"] is True

    r = await client.patch(f"/api/v1/cursos/{curso_id}", json={"obrigatorio": False})
    assert r.status_code == status.HTTP_200_OK, r.text
    assert r.json()["obrigatorio"] is False


async def test_atribuicao_em_lote_com_recusados(client, participante_user):
    curso_id = await _curso(client)
    ja_inscrito, _ = await _usuario()
    inativo, _ = await _usuario(ativo=False)

    r = await client.post(
        "/api/v1/cursos/inscricoes",
        json={"curso_id": curso_id, "usuario_id": str(ja_inscrito)},
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text

    fantasma = uuid.uuid4()
    r = await client.post(
        f"/api/v1/cursos/{curso_id}/atribuicoes",
        json={
            "usuario_ids": [
                str(participante_user.id),
                str(participante_user.id),  # repetido conta uma vez
                str(ja_inscrito),
                str(inativo),
                str(fantasma),
            ]
        },
    )
    assert r.status_code == status.HTTP_200_OK, r.text
    corpo = r.json()
    assert corpo["inscritos"] == [str(participante_user.id)], corpo
    assert corpo["ja_inscritos"] == [str(ja_inscrito)], corpo
    motivos = {item["usuario_id"]: item["motivo"] for item in corpo["recusados"]}
    assert motivos[str(inativo)] == "usuario_inativo"
    assert motivos[str(fantasma)] == "usuario_nao_encontrado"

    # idempotente: de novo, todo mundo em ja_inscritos
    r = await client.post(
        f"/api/v1/cursos/{curso_id}/atribuicoes",
        json={"usuario_ids": [str(participante_user.id)]},
    )
    assert r.status_code == status.HTTP_200_OK, r.text
    assert r.json()["inscritos"] == []
    assert r.json()["ja_inscritos"] == [str(participante_user.id)]


async def test_atribuicao_recusa_pre_requisito_pendente(client, participante_user):
    base = await _curso(client, titulo="Base")
    avancado = await _curso(
        client, titulo="Avancado", pre_requisito_curso_id=base
    )

    r = await client.post(
        f"/api/v1/cursos/{avancado}/atribuicoes",
        json={"usuario_ids": [str(participante_user.id)]},
    )
    assert r.status_code == status.HTTP_200_OK, r.text
    assert r.json()["inscritos"] == []
    assert r.json()["recusados"][0]["motivo"] == "pre_requisito_pendente"


async def test_atribuicao_validacoes(client):
    curso_id = await _curso(client)

    r = await client.post(
        f"/api/v1/cursos/{curso_id}/atribuicoes", json={"usuario_ids": []}
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text

    muitos = [str(uuid.uuid4()) for _ in range(201)]
    r = await client.post(
        f"/api/v1/cursos/{curso_id}/atribuicoes", json={"usuario_ids": muitos}
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text

    r = await client.post(
        "/api/v1/cursos/999999999/atribuicoes", json={"usuario_ids": [str(uuid.uuid4())]}
    )
    assert r.status_code == status.HTTP_404_NOT_FOUND, r.text


async def test_atribuicao_gestor_passa_e_participante_nao(
    db_clean, admin_user, gestor_user, participante_user
):
    async with _cliente(admin_user) as admin:
        curso_id = await _curso(admin)

    alvo, _ = await _usuario()

    async with _cliente(gestor_user) as gestor:
        r = await gestor.post(
            f"/api/v1/cursos/{curso_id}/atribuicoes", json={"usuario_ids": [str(alvo)]}
        )
        assert r.status_code == status.HTTP_200_OK, r.text
        assert r.json()["inscritos"] == [str(alvo)]

    async with _cliente(participante_user) as participante:
        r = await participante.post(
            f"/api/v1/cursos/{curso_id}/atribuicoes", json={"usuario_ids": [str(alvo)]}
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN, r.text
