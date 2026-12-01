"""Issue #113 (#138) — tipo x MIME, mime normalizado, /formatos e /consumo.

- o `tipo_midia` escolhido precisa casar com o MIME real do arquivo;
- o `mime_type` gravado e o normalizado (ex.: x-zip-compressed -> zip);
- `GET /conteudos/formatos` publica a mesma lista do `validate_mime`;
- o `/consumo` devolve `mime_type`.
"""

from fastapi import status

from app.config import settings
from app.services.storage import ALLOWED_MIME_TYPES

_PDF = ("a.pdf", b"%PDF-1.4 teste", "application/pdf")
_PNG = ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")
_ZIP_WINDOWS = ("p.zip", b"PK\x03\x04teste", "application/x-zip-compressed")


async def _curso_unidade(client):
    r = await client.post("/api/v1/cursos", json={"titulo": "Curso 138", "ordem": 0})
    assert r.status_code == status.HTTP_201_CREATED, r.text
    curso_id = r.json()["id"]
    r = await client.post(
        "/api/v1/cursos/modulos", json={"curso_id": curso_id, "titulo": "M", "ordem": 0}
    )
    modulo_id = r.json()["id"]
    r = await client.post(
        "/api/v1/cursos/unidades",
        json={"modulo_id": modulo_id, "titulo": "U", "tipo": "conteudo", "ordem": 0},
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text
    return curso_id, r.json()["id"]


async def test_upload_recusa_tipo_midia_invalido(client):
    r = await client.post(
        "/api/v1/conteudos/upload?unidade_id=1&tipo_midia=qualquer&titulo=X",
        files={"arquivo": _PNG},
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text


async def test_upload_recusa_mime_fora_do_grupo(client):
    r = await client.post(
        "/api/v1/conteudos/upload?unidade_id=1&tipo_midia=video&titulo=X",
        files={"arquivo": _PDF},
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text


async def test_material_upload_recusa_mime_fora_do_grupo(client):
    r = await client.post(
        "/api/v1/conteudos/materiais/upload?curso_id=1&titulo=X&tipo=video",
        files={"arquivo": _PDF},
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text


async def test_upload_grava_mime_normalizado(client):
    _, unidade_id = await _curso_unidade(client)

    r = await client.post(
        f"/api/v1/conteudos/upload?unidade_id={unidade_id}&tipo_midia=scorm&titulo=ZIP",
        files={"arquivo": _ZIP_WINDOWS},
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text
    conteudo = r.json()
    assert conteudo["mime_type"] == "application/zip", conteudo

    await client.delete(f"/api/v1/conteudos/{conteudo['id']}")


async def test_formatos_publica_a_mesma_lista(client):
    r = await client.get("/api/v1/conteudos/formatos")
    assert r.status_code == status.HTTP_200_OK, r.text
    corpo = r.json()
    assert corpo["formatos"] == ALLOWED_MIME_TYPES
    assert corpo["tamanho_max_bytes"] == settings.MAX_UPLOAD_SIZE


async def test_consumo_traz_mime_type(client):
    curso_id, unidade_id = await _curso_unidade(client)
    r = await client.post(
        "/api/v1/conteudos",
        json={
            "unidade_id": unidade_id,
            "tipo_midia": "pdf",
            "titulo": "Doc",
            "url_arquivo": "https://exemplo/a.pdf",
            "mime_type": "application/pdf",
            "ordem": 0,
        },
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text

    r = await client.get(f"/api/v1/cursos/{curso_id}/consumo")
    assert r.status_code == status.HTTP_200_OK, r.text
    conteudo = r.json()["modulos"][0]["unidades"][0]["conteudos"][0]
    assert conteudo["mime_type"] == "application/pdf", conteudo
