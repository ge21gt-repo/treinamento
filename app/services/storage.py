import logging
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.config import settings

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("./uploads")
ALLOWED_MIME_TYPES: dict[str, list[str]] = {
    "video": ["video/mp4", "video/webm", "video/x-msvideo", "video/quicktime"],
    "pdf": ["application/pdf"],
    "audio": ["audio/mpeg", "audio/wav", "audio/ogg", "audio/mp4", "audio/flac"],
    "image": ["image/jpeg", "image/png", "image/webp", "image/gif"],
    "scorm": ["application/zip"],
    "document": [
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.ms-powerpoint",
        "application/vnd.oasis.opendocument.text",
        "application/vnd.oasis.opendocument.spreadsheet",
        "application/vnd.oasis.opendocument.presentation",
        "text/plain",
        "text/csv",
    ],
}
FLAT_ALLOWED = {mime for group in ALLOWED_MIME_TYPES.values() for mime in group}

# Issue #92: navegadores (principalmente no Windows) mandam variantes de
# Content-Type para o mesmo tipo. Normaliza para o valor canonico aceito.
MIME_ALIASES: dict[str, str] = {
    "application/x-zip-compressed": "application/zip",
    "application/x-zip": "application/zip",
    "application/x-pdf": "application/pdf",
    "application/acrobat": "application/pdf",
    "application/vnd.pdf": "application/pdf",
    # Issue #115/#140
    "application/csv": "text/csv",
    "text/x-csv": "text/csv",
    "audio/x-m4a": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/x-flac": "audio/flac",
}

# Issue #92: quando o Content-Type vem vazio ou generico
# (application/octet-stream), infere pelo tipo real da extensao do arquivo.
EXT_TO_MIME: dict[str, str] = {
    ".mp4": "video/mp4", ".webm": "video/webm", ".avi": "video/x-msvideo",
    ".pdf": "application/pdf",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".zip": "application/zip",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".ppt": "application/vnd.ms-powerpoint",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".mov": "video/quicktime",
    ".gif": "image/gif",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
}


def normalizar_mime(content_type: str | None, filename: str | None) -> str | None:
    """Resolve o Content-Type efetivo (issue #92): aplica aliases e, se vier
    vazio/octet-stream, infere pela extensao. Retorna None se nao reconhecer."""
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct and ct != "application/octet-stream":
        return MIME_ALIASES.get(ct, ct)
    ext = Path(filename or "").suffix.lower()
    return EXT_TO_MIME.get(ext)


async def _upload_local(file: UploadFile, folder: str) -> str:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = UPLOAD_DIR / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(file.filename or "file").suffix
    filename = f"{uuid.uuid4().hex}{ext}"
    path = target_dir / filename
    # Stream in chunks to avoid loading entire file in memory
    with open(path, "wb") as f:
        while chunk := await file.read(8 * 1024 * 1024):
            f.write(chunk)
    return f"/uploads/{folder}/{filename}"


async def _delete_local(url: str) -> None:
    path = UPLOAD_DIR / url.replace("/uploads/", "")
    if path.exists():
        path.unlink()


async def _upload_s3(file: UploadFile, folder: str, content_type: str | None = None) -> str:
    try:
        import aioboto3
    except ImportError:
        raise RuntimeError("aioboto3 is required for S3 storage")

    ext = Path(file.filename or "file").suffix
    key = f"{folder}/{uuid.uuid4().hex}{ext}"
    session = aioboto3.Session(
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
    )
    async with session.client("s3", endpoint_url=settings.S3_ENDPOINT or None) as s3:
        extra = {"ContentType": content_type or file.content_type}
        # Issue #115/#140: texto nao pode renderizar como pagina no navegador.
        if (content_type or "").startswith("text/"):
            extra["ContentDisposition"] = "attachment"
        # Stream in chunks to avoid loading entire file in memory
        await s3.upload_fileobj(file.file, settings.S3_BUCKET, key, ExtraArgs=extra)
    endpoint = settings.S3_ENDPOINT or f"https://{settings.S3_BUCKET}.s3.{settings.S3_REGION}.amazonaws.com"
    return f"{endpoint}/{key}"


async def _delete_s3(url: str) -> None:
    try:
        import aioboto3
    except ImportError:
        raise RuntimeError("aioboto3 is required for S3 storage")

    bucket, key = _parse_s3_url(url)
    session = aioboto3.Session(
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
    )
    async with session.client("s3", endpoint_url=settings.S3_ENDPOINT or None) as s3:
        await s3.delete_object(Bucket=bucket, Key=key)


def _parse_s3_url(url: str) -> tuple[str, str]:
    parts = url.replace("https://", "").split("/")
    bucket = parts[0].split(".")[0]
    key = "/".join(parts[1:])
    return bucket, key


async def validate_mime(file: UploadFile) -> str:
    mime = normalizar_mime(file.content_type, file.filename)
    if mime not in FLAT_ALLOWED:
        raise ValueError(f"Tipo de arquivo não permitido: {file.content_type}")
    return mime


async def validate_size(file: UploadFile) -> int:
    """Valida o tamanho e retorna o total de bytes (issue #101)."""
    total = 0
    while chunk := await file.read(8 * 1024 * 1024):
        total += len(chunk)
        if total > settings.MAX_UPLOAD_SIZE:
            raise ValueError(f"Arquivo excede o limite de {settings.MAX_UPLOAD_SIZE // (1024 * 1024)}MB")
    await file.seek(0)
    return total


async def upload_file(file: UploadFile, folder: str) -> tuple[str, int]:
    """Envia o arquivo e retorna (url, tamanho_bytes) (issue #101)."""
    mime = await validate_mime(file)
    tamanho = await validate_size(file)
    if settings.STORAGE_BACKEND == "s3":
        return await _upload_s3(file, folder, content_type=mime), tamanho
    return await _upload_local(file, folder), tamanho


async def _upload_bytes_s3(content: bytes, filename: str, folder: str, content_type: str = "application/octet-stream") -> str:
    try:
        import aioboto3
    except ImportError:
        raise RuntimeError("aioboto3 is required for S3 storage")

    ext = Path(filename).suffix
    key = f"{folder}/{uuid.uuid4().hex}{ext}"
    session = aioboto3.Session(
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
    )
    async with session.client("s3", endpoint_url=settings.S3_ENDPOINT or None) as s3:
        await s3.put_object(Bucket=settings.S3_BUCKET, Key=key, Body=content, ContentType=content_type)
    endpoint = settings.S3_ENDPOINT or f"https://{settings.S3_BUCKET}.s3.{settings.S3_REGION}.amazonaws.com"
    return f"{endpoint}/{key}"


async def _upload_bytes_local(content: bytes, filename: str, folder: str) -> str:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = UPLOAD_DIR / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix
    name = f"{uuid.uuid4().hex}{ext}"
    path = target_dir / name
    path.write_bytes(content)
    return f"/uploads/{folder}/{name}"


async def upload_bytes(content: bytes, filename: str, folder: str, content_type: str = "application/octet-stream") -> str:
    if settings.STORAGE_BACKEND == "s3":
        return await _upload_bytes_s3(content, filename, folder, content_type=content_type)
    return await _upload_bytes_local(content, filename, folder)


async def delete_file(url: str) -> None:
    if settings.STORAGE_BACKEND == "s3":
        await _delete_s3(url)
    else:
        await _delete_local(url)


async def get_presigned_url(key: str, expires_in: int = 3600) -> str | None:
    if settings.STORAGE_BACKEND != "s3":
        return None
    try:
        import aioboto3
    except ImportError:
        return None
    session = aioboto3.Session(
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
    )
    async with session.client("s3", endpoint_url=settings.S3_ENDPOINT or None) as s3:
        url = await s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.S3_BUCKET, "Key": key},
            ExpiresIn=expires_in,
        )
        return url


_s3_client = None


def _get_s3_client():
    global _s3_client
    if _s3_client is None:
        import boto3
        _s3_client = boto3.client(
            "s3",
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT or None,
        )
    return _s3_client


_TEXT_MIME_TYPES = {"text/plain", "text/csv"}


def resolve_file_url(stored_url: str, expires_in: int = 3600) -> str:
    """Converte URL armazenada (S3 direta) em URL assinada (presigned).
    Para storage local, retorna a URL original.
    """
    if settings.STORAGE_BACKEND != "s3":
        return stored_url
    if not stored_url or "amazonaws.com" not in stored_url:
        return stored_url
    try:
        bucket, key = _parse_s3_url(stored_url)
        client = _get_s3_client()
        params = {"Bucket": bucket, "Key": key}
        # Issue #115/#140: a URL assinada forca o tipo e o download de texto
        # (nosniff nao e configuravel via presign).
        mime = EXT_TO_MIME.get(Path(key).suffix.lower())
        if mime in _TEXT_MIME_TYPES:
            params["ResponseContentType"] = f"{mime}; charset=utf-8"
            params["ResponseContentDisposition"] = "attachment"
        return client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expires_in,
        )
    except Exception as e:
        # generate_presigned_url e local/offline -- nao confere se o bucket
        # existe de verdade, entao isto raramente pega um bucket morto (o link
        # sai "valido" e so falha no navegador). Fica como defesa pra outras
        # falhas (credencial invalida, etc.) nao ficarem 100% silenciosas.
        logger.warning("Falha ao gerar URL assinada para %s: %s", stored_url, e)
        return stored_url


async def verificar_bucket_disponivel() -> bool:
    """Smoke-test de boot: confere que o bucket configurado responde (issue 46).

    So loga um aviso -- nunca derruba o start. O objetivo e avisar no deploy que
    o bucket sumiu/mudou, em vez de o primeiro aluno que clicar num link achar
    isso sozinho.
    """
    if settings.STORAGE_BACKEND != "s3":
        return True
    try:
        import aioboto3

        session = aioboto3.Session(
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
        )
        async with session.client("s3", endpoint_url=settings.S3_ENDPOINT or None) as s3:
            await s3.head_bucket(Bucket=settings.S3_BUCKET)
        return True
    except Exception as e:
        logger.warning(
            "Bucket S3 '%s' nao respondeu no boot (%s) -- uploads/downloads podem falhar.",
            settings.S3_BUCKET,
            e,
        )
        return False
