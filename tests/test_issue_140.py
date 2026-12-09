"""Issue #115 (#140) — ampliar os formatos aceitos no upload de conteudo.

Cada formato novo sobe pelas duas rotas (`/conteudos/upload` e
`/conteudos/materiais/upload`) e volta com o MIME canonico, inclusive quando o
Content-Type chega como alias ou generico. O grupo errado e 422, a lista
publicada em `/conteudos/formatos` casa com o `validate_mime`, e svg/mkv/exe
seguem recusados. Arquivos de texto sao servidos como download na URL assinada.
"""

import io

import pytest
from fastapi import status
from starlette.datastructures import Headers, UploadFile

from app.config import settings
from app.services.storage import (
    ALLOWED_MIME_TYPES,
    FLAT_ALLOWED,
    MIME_ALIASES,
    EXT_TO_MIME,
    normalizar_mime,
    resolve_file_url,
    validate_mime,
)

# (tipo_midia, extensao, MIME canonico, Content-Type enviado)
# enviado=None manda application/octet-stream (exercita o EXT_TO_MIME).
NOVOS = [
    ("document", "pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation", None),
    ("document", "ppt", "application/vnd.ms-powerpoint", None),
    ("document", "txt", "text/plain", None),
    ("document", "csv", "text/csv", "application/csv"),
    ("document", "odt", "application/vnd.oasis.opendocument.text", None),
    ("document", "ods", "application/vnd.oasis.opendocument.spreadsheet", None),
    ("document", "odp", "application/vnd.oasis.opendocument.presentation", None),
    ("video", "mov", "video/quicktime", None),
    ("image", "gif", "image/gif", None),
    ("audio", "m4a", "audio/mp4", "audio/x-m4a"),
    ("audio", "flac", "audio/flac", "audio/x-flac"),
]

ATUAIS = [
    "video/mp4",
    "video/webm",
    "video/x-msvideo",
    "application/pdf",
    "audio/mpeg",
    "audio/wav",
    "audio/ogg",
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/zip",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
]

GRUPO_ERRADO = {"document": "video", "video": "document", "image": "document", "audio": "document"}


async def _curso_unidade(client):
    r = await client.post("/api/v1/cursos", json={"titulo": "Curso 140", "ordem": 0})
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


def _arquivo(ext: str, content_type: str | None):
    return (f"a.{ext}", b"conteudo", content_type or "application/octet-stream")


def _starlette_upload(filename: str, content_type: str) -> UploadFile:
    return UploadFile(
        file=io.BytesIO(b"x"),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


@pytest.mark.parametrize("tipo,ext,canonico,enviado", NOVOS)
async def test_novo_formato_sobe_em_conteudos(client, tipo, ext, canonico, enviado):
    _, unidade_id = await _curso_unidade(client)
    r = await client.post(
        f"/api/v1/conteudos/upload?unidade_id={unidade_id}&tipo_midia={tipo}&titulo=X",
        files={"arquivo": _arquivo(ext, enviado)},
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text
    assert r.json()["mime_type"] == canonico, r.json()
    await client.delete(f"/api/v1/conteudos/{r.json()['id']}")


@pytest.mark.parametrize("tipo,ext,canonico,enviado", NOVOS)
async def test_novo_formato_sobe_em_materiais(client, tipo, ext, canonico, enviado):
    curso_id, _ = await _curso_unidade(client)
    r = await client.post(
        f"/api/v1/conteudos/materiais/upload?curso_id={curso_id}&titulo=X&tipo={tipo}",
        files={"arquivo": _arquivo(ext, enviado)},
    )
    assert r.status_code == status.HTTP_201_CREATED, r.text
    assert r.json()["mime_type"] == canonico, r.json()


@pytest.mark.parametrize("tipo,ext,canonico,enviado", NOVOS)
async def test_formato_no_grupo_errado_e_422(client, tipo, ext, canonico, enviado):
    r = await client.post(
        f"/api/v1/conteudos/upload?unidade_id=1&tipo_midia={GRUPO_ERRADO[tipo]}&titulo=X",
        files={"arquivo": _arquivo(ext, enviado)},
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text


@pytest.mark.parametrize(
    "filename,content_type",
    [
        ("a.svg", "image/svg+xml"),
        ("a.mkv", "video/x-matroska"),
        ("a.exe", "application/x-msdownload"),
    ],
)
async def test_fora_do_pedido_continua_recusado(client, filename, content_type):
    r = await client.post(
        "/api/v1/conteudos/upload?unidade_id=1&tipo_midia=video&titulo=X",
        files={"arquivo": (filename, b"x", content_type)},
    )
    assert r.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, r.text


async def test_formatos_publicados_iguais_ao_validate_mime(client):
    r = await client.get("/api/v1/conteudos/formatos")
    assert r.status_code == status.HTTP_200_OK, r.text
    corpo = r.json()
    assert corpo["formatos"] == ALLOWED_MIME_TYPES

    publicados = {mime for grupo in corpo["formatos"].values() for mime in grupo}
    assert publicados == FLAT_ALLOWED

    for mime in publicados:
        upload = _starlette_upload("a.bin", mime)
        assert await validate_mime(upload) == mime


async def test_aliases_normalizam():
    assert normalizar_mime("application/csv", "a.csv") == "text/csv"
    assert normalizar_mime("text/x-csv", "a.csv") == "text/csv"
    assert normalizar_mime("audio/x-m4a", "a.m4a") == "audio/mp4"
    assert normalizar_mime("audio/m4a", "a.m4a") == "audio/mp4"
    assert normalizar_mime("audio/x-flac", "a.flac") == "audio/flac"
    assert normalizar_mime("application/octet-stream", "a.mov") == "video/quicktime"


async def test_formatos_atuais_seguem_aceitos():
    for mime in ATUAIS:
        assert mime in FLAT_ALLOWED
        assert await validate_mime(_starlette_upload("a.bin", mime)) == mime
    # application/vnd.ms-excel continua aceito (o .xls depende dele)
    assert await validate_mime(_starlette_upload("a.xls", "application/vnd.ms-excel")) == (
        "application/vnd.ms-excel"
    )


def test_texto_na_url_assinada_forca_tipo_e_download():
    base = f"https://{settings.S3_BUCKET}.s3.{settings.S3_REGION}.amazonaws.com/documentos"
    for ext, mime in (("txt", "text/plain"), ("csv", "text/csv")):
        url = resolve_file_url(f"{base}/a.{ext}")
        assert "response-content-disposition=attachment" in url, url
        assert "response-content-type=text" in url, url
        assert mime.replace("/", "%2F") in url, url
