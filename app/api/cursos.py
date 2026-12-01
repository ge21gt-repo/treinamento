import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import _resolver_usuario, get_current_user, require_permissao
from app.config import settings
from app.database import async_session, get_db
from app.models.conteudo import Conteudo, EntregaAtividade
from app.models.curso import (
    AulaSincrona,
    Curso,
    Inscricao,
    MensagemAula,
    MensagemCurso,
    Modulo,
    PresencaAula,
    ProgressoUnidade,
    Unidade,
)
from app.models.usuario import Perfil, Usuario, UsuarioPerfil
from app.schemas.curso import (
    AtribuicaoCreate,
    AtribuicaoRead,
    AtribuicaoRecusado,
    AtribuicaoCreate,
    AtribuicaoRead,
    AtribuicaoRecusado,
    AcessarAulaRequest,
    AcessarAulaResponse,
    AulaSincronaCreate,
    AulaSincronaRead,
    AulaSincronaUpdate,
    CursoArvoreItem,
    CursoArvoreRead,
    CursoCreate,
    CursoRead,
    CursoUpdate,
    InscricaoCreate,
InscricaoRead,
    InscricaoTurmaRead,
    MensagemAulaCreate,
    MensagemAulaRead,
    ModuloArvoreRead,
    ModuloCreate,
    ModuloRead,
    ModuloUpdate,
    PresencaAulaRead,
    PresencaConsultaItem,
    PresencaRegistroRead,
    PresencaResumoRead,
    ProcessarGravacaoResponse,
    ProgressoUnidadeCreate,
    ProgressoUnidadeRead,
    ProgressoUnidadeUpdate,
    ReorderItem,
    UnidadeCreate,
    UnidadeRead,
    UnidadeUpdate,
)
from app.services import progresso as progresso_service
from app.services import teams as teams_service
from app.services.gamificacao import atribuir_xp as gamificacao_xp
from app.services.paginacao import apply_search, count_query
from app.services.rbac import Permissoes, has_permission
from app.services.storage import resolve_file_url

router = APIRouter(prefix="/cursos", tags=["Cursos"])


# --- Cursos ---


@router.get("", response_model=list[CursoRead])
async def listar_cursos(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    trilha_id: int | None = Query(None),
    instrutor_id: uuid.UUID | None = Query(None, description="Filtra pelos cursos de um instrutor (issue 32)"),
    q: str | None = Query(None, description="Busca textual por titulo"),
    publicado: bool | None = Query(None, description="Filtra por publicacao (issue #130)"),
    db: AsyncSession = Depends(get_db),
    response: Response = None,
    current_user: Usuario = Depends(get_current_user),
):
    # Consulta os perfis no banco em vez de tocar `current_user.perfis` (ver
    # MissingGreenlet no AGENTS.md).
    perfis = (
        await db.execute(
            select(Perfil.nome)
            .join(UsuarioPerfil, UsuarioPerfil.perfil_id == Perfil.id)
            .where(UsuarioPerfil.usuario_id == current_user.id)
        )
    ).scalars().all()
    gerencia = any(has_permission(p, Permissoes.CURSO_CRIAR) for p in perfis)

    query = select(Curso)
    if trilha_id is not None:
        query = query.where(Curso.trilha_id == trilha_id)
    if instrutor_id is not None:
        query = query.where(Curso.instrutor_id == instrutor_id)
    # Issue #130: rascunho so para quem gerencia cursos.
    if not gerencia:
        query = query.where(Curso.publicado.is_(True))
    elif publicado is not None:
        query = query.where(Curso.publicado.is_(publicado))
    query = apply_search(query, [Curso.titulo], q)
    total = await count_query(db, query)
    # Issue #130: ordem estavel (Postgres nao garante ordem sem ORDER BY).
    result = await db.execute(
        query.order_by(Curso.ordem.asc(), Curso.id.asc()).offset(skip).limit(limit)
    )
    items = result.scalars().all()
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("", response_model=CursoRead, status_code=status.HTTP_201_CREATED)
async def criar_curso(
    payload: CursoCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_CRIAR)),
):
    if payload.pre_requisito_curso_id:
        result = await db.execute(select(Curso).where(Curso.id == payload.pre_requisito_curso_id))
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Curso pre-requisito nao encontrado")
    curso = Curso(**payload.model_dump())
    db.add(curso)
    await db.commit()
    await db.refresh(curso)
    from app.services.auditoria import _serializar, registrar_auditoria

    await registrar_auditoria(
        db, tabela="cursos", registro_id=curso.id, acao="criar",
        dados_novos=_serializar(curso), usuario_id=current_user.id, request=request,
    )
    await db.commit()
    return curso


@router.get("/{curso_id}", response_model=CursoRead)
async def obter_curso(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(Curso).where(Curso.id == curso_id))
    curso = result.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    return curso


@router.get("/{curso_id}/inscricoes", response_model=list[InscricaoTurmaRead])
async def listar_inscricoes_curso(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_VER_INSCRICOES)),
):
    """Quem esta inscrito num curso, com nome/email do usuario (issue #87).

    O instrutor nao tem `usuario:listar`, entao o nome vem do JOIN com
    `lms.usuarios` nesta rota -- nao de uma segunda chamada.
    """
    curso = await db.get(Curso, curso_id)
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    result = await db.execute(
        select(Inscricao, Usuario.nome_completo, Usuario.email)
        .join(Usuario, Usuario.id == Inscricao.usuario_id)
        .where(Inscricao.curso_id == curso_id)
        .order_by(Inscricao.data_inscricao)
    )
    return [
        InscricaoTurmaRead(
            id=insc.id,
            usuario_id=insc.usuario_id,
            curso_id=insc.curso_id,
            status=insc.status,
            progresso_pct=insc.progresso_pct,
            data_inscricao=insc.data_inscricao,
            data_conclusao=insc.data_conclusao,
            nota_final=insc.nota_final,
            usuario_nome=nome,
            usuario_email=email,
        )
        for insc, nome, email in result.all()
    ]


@router.patch("/{curso_id}", response_model=CursoRead)
async def atualizar_curso(
    curso_id: int,
    payload: CursoUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_EDITAR)),
):
    result = await db.execute(select(Curso).where(Curso.id == curso_id))
    curso = result.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    from app.services.auditoria import _serializar

    dados_antes = _serializar(curso)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(curso, field, value)
    await db.commit()
    await db.refresh(curso)
    from app.services.auditoria import registrar_auditoria

    await registrar_auditoria(
        db, tabela="cursos", registro_id=curso.id, acao="atualizar",
        dados_anteriores=dados_antes, dados_novos=_serializar(curso),
        usuario_id=current_user.id, request=request,
    )
    await db.commit()
    return curso


@router.delete("/{curso_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_curso(
    curso_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_EXCLUIR)),
):
    result = await db.execute(select(Curso).where(Curso.id == curso_id))
    curso = result.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    from app.services.auditoria import _serializar

    dados_antes = _serializar(curso)
    await db.delete(curso)
    await db.commit()
    from app.services.auditoria import registrar_auditoria

    await registrar_auditoria(
        db, tabela="cursos", registro_id=curso_id, acao="excluir",
        dados_anteriores=dados_antes, usuario_id=current_user.id, request=request,
    )
    await db.commit()


@router.get("/{curso_id}/arvore", response_model=CursoArvoreRead)
async def arvore_curso(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(
        select(Curso).where(Curso.id == curso_id).options(selectinload(Curso.modulos).selectinload(Modulo.unidades))
    )
    curso = result.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    modulos = [
        ModuloArvoreRead(
            id=m.id,
            titulo=m.titulo,
            ordem=m.ordem,
            unidades=[
                CursoArvoreItem(
                    id=u.id,
                    titulo=u.titulo,
                    tipo=u.tipo,
                    ordem=u.ordem,
                    conteudo_url=u.conteudo_url,
                    url_externa=u.url_externa,
                )
                for u in m.unidades
            ],
        )
        for m in sorted(curso.modulos, key=lambda x: x.ordem)
    ]
    return CursoArvoreRead(id=curso.id, titulo=curso.titulo, modulos=modulos)


# --- Modulos ---


@router.get("/{curso_id}/modulos", response_model=list[ModuloRead])
async def listar_modulos(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(Modulo).where(Modulo.curso_id == curso_id).order_by(Modulo.ordem))
    return result.scalars().all()


@router.post("/modulos", response_model=ModuloRead, status_code=status.HTTP_201_CREATED)
async def criar_modulo(
    payload: ModuloCreate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_MODULO_CRIAR)),
):
    modulo = Modulo(**payload.model_dump())
    db.add(modulo)
    await db.commit()
    await db.refresh(modulo)
    return modulo


@router.patch("/modulos/reorder", status_code=status.HTTP_204_NO_CONTENT)
async def reordenar_modulos(
    payload: list[ReorderItem],
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_MODULO_EDITAR)),
):
    """Issue #128: confere antes de aplicar, como a rota de questoes (#108).

    Antes aceitava id repetido (o ultimo valor vencia), id inexistente
    (ignorado em silencio, com 204 - o front achava que reordenou tudo) e
    modulos de cursos diferentes, renumerando como se fossem do mesmo curso.
    As conferencias vem todas antes do primeiro `setattr`: ou aplica tudo, ou
    nao aplica nada.
    """
    if not payload:
        return
    ids = [item.id for item in payload]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="Ha id repetido no corpo")
    result = await db.execute(select(Modulo).where(Modulo.id.in_(ids)))
    modulos = {m.id: m for m in result.scalars().all()}
    faltando = sorted(set(ids) - set(modulos))
    if faltando:
        raise HTTPException(status_code=422, detail=f"Modulo nao encontrado: {faltando}")
    if len({m.curso_id for m in modulos.values()}) > 1:
        raise HTTPException(status_code=422, detail="Todos os modulos devem ser do mesmo curso")
    for item in payload:
        modulos[item.id].ordem = item.ordem
    await db.commit()


@router.patch("/modulos/{modulo_id}", response_model=ModuloRead)
async def atualizar_modulo(
    modulo_id: int,
    payload: ModuloUpdate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_MODULO_EDITAR)),
):
    result = await db.execute(select(Modulo).where(Modulo.id == modulo_id))
    modulo = result.scalar_one_or_none()
    if not modulo:
        raise HTTPException(status_code=404, detail="Modulo nao encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(modulo, field, value)
    await db.commit()
    await db.refresh(modulo)
    return modulo


@router.delete("/modulos/{modulo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_modulo(
    modulo_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_MODULO_EXCLUIR)),
):
    result = await db.execute(select(Modulo).where(Modulo.id == modulo_id))
    modulo = result.scalar_one_or_none()
    if not modulo:
        raise HTTPException(status_code=404, detail="Modulo nao encontrado")
    await db.delete(modulo)
    await db.commit()


# --- Unidades ---


@router.get("/modulos/{modulo_id}/unidades", response_model=list[UnidadeRead])
async def listar_unidades(
    modulo_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(Unidade).where(Unidade.modulo_id == modulo_id).order_by(Unidade.ordem))
    return result.scalars().all()


@router.post("/unidades", response_model=UnidadeRead, status_code=status.HTTP_201_CREATED)
async def criar_unidade(
    payload: UnidadeCreate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_UNIDADE_CRIAR)),
):
    data = payload.model_dump()
    from app.services.sanitize import preparar_conteudo_texto

    try:
        data["conteudo_texto"] = preparar_conteudo_texto(data.get("conteudo_texto"), data.get("formato_texto"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    unidade = Unidade(**data)
    db.add(unidade)
    await db.commit()
    await db.refresh(unidade)
    return unidade


@router.patch("/unidades/reorder", status_code=status.HTTP_204_NO_CONTENT)
async def reordenar_unidades(
    payload: list[ReorderItem],
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_UNIDADE_EDITAR)),
):
    """Issue #128: confere antes de aplicar, como a rota de questoes (#108).

    Mesmo buraco do reordenar_modulos. Conferir o modulo ja cobre o curso:
    unidades do mesmo modulo sao, por construcao, do mesmo curso.
    """
    if not payload:
        return
    ids = [item.id for item in payload]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="Ha id repetido no corpo")
    result = await db.execute(select(Unidade).where(Unidade.id.in_(ids)))
    unidades = {u.id: u for u in result.scalars().all()}
    faltando = sorted(set(ids) - set(unidades))
    if faltando:
        raise HTTPException(status_code=422, detail=f"Unidade nao encontrada: {faltando}")
    if len({u.modulo_id for u in unidades.values()}) > 1:
        raise HTTPException(status_code=422, detail="Todas as unidades devem ser do mesmo modulo")
    for item in payload:
        unidades[item.id].ordem = item.ordem
    await db.commit()


@router.patch("/unidades/{unidade_id}", response_model=UnidadeRead)
async def atualizar_unidade(
    unidade_id: int,
    payload: UnidadeUpdate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_UNIDADE_EDITAR)),
):
    result = await db.execute(select(Unidade).where(Unidade.id == unidade_id))
    unidade = result.scalar_one_or_none()
    if not unidade:
        raise HTTPException(status_code=404, detail="Unidade nao encontrada")
    data = payload.model_dump(exclude_unset=True)
    from app.services.sanitize import preparar_conteudo_texto

    # Higieniza sobre os valores FINAIS da unidade: trocar so o formato para "html",
    # sem reenviar o texto, deixava passar o que foi gravado como texto puro (issue #85).
    formato = data.get("formato_texto", unidade.formato_texto)
    texto = data.get("conteudo_texto", unidade.conteudo_texto)
    try:
        data["conteudo_texto"] = preparar_conteudo_texto(texto, formato)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    for field, value in data.items():
        setattr(unidade, field, value)
    await db.commit()
    await db.refresh(unidade)
    return unidade


@router.delete("/unidades/{unidade_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_unidade(
    unidade_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_UNIDADE_EXCLUIR)),
):
    result = await db.execute(select(Unidade).where(Unidade.id == unidade_id))
    unidade = result.scalar_one_or_none()
    if not unidade:
        raise HTTPException(status_code=404, detail="Unidade nao encontrada")
    await db.delete(unidade)
    await db.commit()


# --- Aulas Síncronas ---


def _fim_efetivo(aula: AulaSincrona) -> datetime | None:
    """Fim da aula: data_hora_fim; senao inicio + duracao; senao None (#132)."""
    if aula.data_hora_fim is not None:
        return aula.data_hora_fim
    if aula.duracao_minutos:
        return aula.data_hora + timedelta(minutes=aula.duracao_minutos)
    return None


def _status_aula(aula: AulaSincrona, agora: datetime | None = None) -> str:
    """Status resolvido na leitura (#132).

    `cancelada` e decisao manual e sempre manda; o resto e calculado pelo
    horario. Nao grava no banco: a linha continua com o status salvo.
    """
    if aula.status == "cancelada":
        return "cancelada"
    agora = agora or datetime.now(timezone.utc)
    if agora < aula.data_hora:
        return "agendada"
    fim = _fim_efetivo(aula)
    if fim is not None and agora > fim:
        return "concluida"
    return "em_andamento"


async def _aula_read_para(
    db: AsyncSession,
    aula: AulaSincrona,
    usuario_id: uuid.UUID,
) -> AulaSincronaRead:
    """Monta AulaSincronaRead expondo codigo_acesso apenas para quem pode editar a aula (issue 25)."""
    pode_editar = await _user_has_permission(db, usuario_id, Permissoes.CURSO_AULA_EDITAR)
    return AulaSincronaRead(
        **AulaSincronaRead.model_validate(aula).model_dump(
            exclude={"exige_codigo", "codigo_acesso", "status"}
        ),
        status=_status_aula(aula),
        exige_codigo=bool(aula.codigo_acesso),
        codigo_acesso=aula.codigo_acesso if pode_editar else None,
    )


@router.get("/{curso_id}/aulas", response_model=list[AulaSincronaRead])
async def listar_aulas(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    result = await db.execute(
        select(AulaSincrona).where(AulaSincrona.curso_id == curso_id).order_by(AulaSincrona.data_hora)
    )
    aulas = result.scalars().all()
    return [await _aula_read_para(db, a, current_user.id) for a in aulas]


@router.post("/{curso_id}/aulas", response_model=AulaSincronaRead, status_code=status.HTTP_201_CREATED)
async def criar_aula(
    curso_id: int,
    payload: AulaSincronaCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_AULA_CRIAR)),
):
    # Codigo em branco significa "sem barreira", nao "gere um pra mim" (issue 47).
    data = payload.model_dump(exclude={"criar_reuniao_teams"})
    if not data.get("data_hora_fim") and data.get("duracao_minutos"):
        data["data_hora_fim"] = data["data_hora"] + timedelta(minutes=data["duracao_minutos"])
    aula = AulaSincrona(**data, criado_por=current_user.id)
    if payload.criar_reuniao_teams:
        if not teams_service._is_configured():
            raise HTTPException(
                status_code=422,
                detail="Integracao Teams nao configurada neste ambiente. "
                "Defina TEAMS_TENANT_ID, TEAMS_CLIENT_ID, TEAMS_CLIENT_SECRET e "
                "TEAMS_ORGANIZER_EMAIL antes de criar reunioes.",
            )
        reuniao = await teams_service.criar_reuniao(
            titulo=aula.titulo,
            data_hora=aula.data_hora,
            duracao_minutos=aula.duracao_minutos or 60,
        )
        if reuniao:
            aula.teams_meeting_id = reuniao.get("meeting_id")
            aula.link_externo = reuniao.get("join_url")
    db.add(aula)
    await db.commit()
    await db.refresh(aula)

    from zoneinfo import ZoneInfo

    from app.services.notificacoes import notificar_inscritos

    # Corpo escrito uma vez e lido por toda a turma -- converte para o fuso de
    # exibicao no momento de montar o texto, nunca para o do container/UTC
    # cru (issue 40).
    hora_local = aula.data_hora.astimezone(ZoneInfo(settings.TIMEZONE_EXIBICAO))
    await notificar_inscritos(
        db,
        curso_id=curso_id,
        tipo="aula_agendada",
        titulo=f"Aula agendada: {aula.titulo}",
        corpo=f"Novo encontro em {hora_local.strftime('%d/%m/%Y %H:%M')}.",
        referencia_tipo="aula",
        referencia_id=aula.id,
        background_tasks=background_tasks,
    )
    await db.commit()
    return await _aula_read_para(db, aula, current_user.id)


@router.get("/aulas/proximas", response_model=list[AulaSincronaRead])
async def aulas_proximas(
    passadas: bool = Query(False, description="Somente aulas ja encerradas (issue #132)"),
    limit: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Aulas dos cursos do usuario (#132).

    - sem `passadas`: as que ainda **nao terminaram** (inclui a que esta rolando;
      antes a de hoje sumia quando o horario passava);
    - `passadas=true`: so as encerradas, da mais recente para a mais antiga,
      sem as canceladas;
    - `status` vem calculado na leitura (`_status_aula`).
    """
    agora = datetime.now(timezone.utc)
    inscricoes = select(Inscricao.curso_id).where(Inscricao.usuario_id == current_user.id)
    # Fim efetivo: data_hora_fim; senao inicio + duracao; senao o proprio inicio.
    fim_efetivo = func.coalesce(
        AulaSincrona.data_hora_fim,
        AulaSincrona.data_hora + AulaSincrona.duracao_minutos * text("interval '1 minute'"),
        AulaSincrona.data_hora,
    )
    query = select(AulaSincrona).where(AulaSincrona.curso_id.in_(inscricoes))
    if passadas:
        query = query.where(fim_efetivo < agora, AulaSincrona.status != "cancelada")
        query = query.order_by(AulaSincrona.data_hora.desc())
    else:
        query = query.where(fim_efetivo >= agora).order_by(AulaSincrona.data_hora)
    result = await db.execute(query.limit(limit))
    aulas = result.scalars().all()
    return [await _aula_read_para(db, a, current_user.id) for a in aulas]

@router.patch("/aulas/{aula_id}", response_model=AulaSincronaRead)
async def atualizar_aula(
    aula_id: int,
    payload: AulaSincronaUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_AULA_EDITAR)),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    data = payload.model_dump(exclude_unset=True)
    if "duracao_minutos" in data and "data_hora_fim" not in data:
        inicio = data.get("data_hora") or aula.data_hora
        data["data_hora_fim"] = inicio + timedelta(minutes=data["duracao_minutos"])
    for field, value in data.items():
        setattr(aula, field, value)
    await db.commit()
    await db.refresh(aula)
    return await _aula_read_para(db, aula, current_user.id)


@router.delete("/aulas/{aula_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_AULA_EXCLUIR)),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    await db.delete(aula)
    await db.commit()


# --- Chat SSE ---


def _serializar_mensagem(msg) -> dict:
    return {
        "id": msg.id,
        "usuario_id": str(msg.usuario_id),
        "texto": msg.texto,
        "criado_em": msg.criado_em.isoformat(),
    }


def _last_id_inicial(request: Request, desde_id: int) -> int:
    """Ponto de partida do stream: `desde_id` e, se vier, o Last-Event-ID do SSE."""
    last_id = desde_id
    header_id = request.headers.get("last-event-id")
    if header_id:
        try:
            last_id = max(last_id, int(header_id))
        except ValueError:
            pass
    return last_id


async def _stream_eventos(db: AsyncSession, curso_id: int, last_id: int, ultimas: int, request: Request):
    """Gerador do SSE (issue #110).

    O primeiro envio traz so as `ultimas` mensagens mais recentes; o laco
    seguinte continua por `id > last_id`, com `id:` em cada evento para o SSE
    reconectar sozinho via Last-Event-ID.
    """
    import asyncio

    # Issue #110 (ajuste): em reconexao (last_id > 0) o `ultimas` NAO pode ser
    # aplicado, senao as mensagens do meio somem quando a pessoa perdeu mais de
    # N mensagens. O primeiro carregamento (last_id == 0) continua limitado.
    if ultimas > 0 and last_id == 0:
        result = await db.execute(
            select(MensagemCurso)
            .where(MensagemCurso.curso_id == curso_id, MensagemCurso.id > last_id)
            .order_by(MensagemCurso.criado_em.desc(), MensagemCurso.id.desc())
            .limit(ultimas)
        )
        primeiras = list(result.scalars().all())
        primeiras.reverse()
        for msg in primeiras:
            last_id = msg.id
            yield f"id: {msg.id}\ndata: {json.dumps(_serializar_mensagem(msg))}\n\n"
    elif last_id > 0:
        # Reconexao: manda tudo o que faltou de uma vez (sem `ultimas`), em
        # ordem, antes de entrar no laco de novidades.
        result = await db.execute(
            select(MensagemCurso)
            .where(MensagemCurso.curso_id == curso_id, MensagemCurso.id > last_id)
            .order_by(MensagemCurso.criado_em, MensagemCurso.id)
        )
        for msg in result.scalars().all():
            last_id = msg.id
            yield f"id: {msg.id}\ndata: {json.dumps(_serializar_mensagem(msg))}\n\n"

    while True:
        if await request.is_disconnected():
            break
        result = await db.execute(
            select(MensagemCurso)
            .where(MensagemCurso.curso_id == curso_id, MensagemCurso.id > last_id)
            .order_by(MensagemCurso.criado_em, MensagemCurso.id)
        )
        novas = result.scalars().all()
        for msg in novas:
            last_id = msg.id
            yield f"id: {msg.id}\ndata: {json.dumps(_serializar_mensagem(msg))}\n\n"
        await asyncio.sleep(1)


@router.get("/{curso_id}/chat/stream")
async def stream_chat(
    curso_id: int,
    request: Request,
    desde_id: int = Query(0, ge=0, description="So mensagens com id maior que este (issue #110)"),
    ultimas: int = Query(50, ge=0, le=200, description="Historico inicial: N mais recentes (0 = nenhum)"),
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if not await _checar_inscrito_ou_permissao(db, curso_id, current_user.id, Permissoes.CHAT_MODERAR):
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    from fastapi.responses import StreamingResponse

    last_id = _last_id_inicial(request, desde_id)
    return StreamingResponse(
        _stream_eventos(db, curso_id, last_id, ultimas, request),
        media_type="text/event-stream",
    )

# --- Chat ---


@router.get("/{curso_id}/chat", response_model=list[dict])
async def listar_chat(
    curso_id: int,
    usuario_id: uuid.UUID | None = Query(None, description="Filtra mensagens de um usuario (issue #78)"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if not await _checar_inscrito_ou_permissao(db, curso_id, current_user.id, Permissoes.CHAT_MODERAR):
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    from app.models.curso import MensagemCurso

    filtros = [MensagemCurso.curso_id == curso_id]
    if usuario_id is not None:
        filtros.append(MensagemCurso.usuario_id == usuario_id)
    result = await db.execute(
        select(MensagemCurso)
        .where(*filtros)
        .order_by(MensagemCurso.criado_em.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    msgs = result.scalars().all()
    msgs.reverse()
    return [
        {"id": m.id, "usuario_id": str(m.usuario_id), "texto": m.texto, "criado_em": m.criado_em.isoformat()}
        for m in msgs
    ]


@router.post("/{curso_id}/chat", status_code=status.HTTP_201_CREATED)
async def enviar_mensagem(
    curso_id: int,
    payload: dict,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CHAT_ENVIAR)),
):
    if not await _checar_inscrito_ou_permissao(db, curso_id, current_user.id, Permissoes.CHAT_MODERAR):
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    from app.models.curso import MensagemCurso

    texto = payload.get("texto", "").strip()
    if not texto:
        raise HTTPException(status_code=422, detail="Texto nao pode ser vazio")
    if len(texto) > 2000:
        raise HTTPException(status_code=422, detail="Texto muito longo (max 2000)")
    msg = MensagemCurso(curso_id=curso_id, usuario_id=current_user.id, texto=texto)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return {"id": msg.id, "usuario_id": str(msg.usuario_id), "texto": msg.texto, "criado_em": msg.criado_em.isoformat()}


# Ordem de destaque no chat da aula (issue 35) -- participante e auditor ficam sem selo.
_HIERARQUIA_CHAT_AULA = ("administrador_geral", "administrador", "instrutor", "gestor")


async def _perfis_de_maior_hierarquia(
    db: AsyncSession, usuario_ids: set[uuid.UUID]
) -> dict[uuid.UUID, str | None]:
    """Perfil de maior hierarquia de cada usuario, para destacar quem fala no chat (issue 35)."""
    if not usuario_ids:
        return {}
    from app.models.usuario import Perfil, UsuarioPerfil

    result = await db.execute(
        select(UsuarioPerfil.usuario_id, Perfil.nome)
        .join(Perfil, Perfil.id == UsuarioPerfil.perfil_id)
        .where(UsuarioPerfil.usuario_id.in_(usuario_ids))
    )
    perfis_por_usuario: dict[uuid.UUID, list[str]] = {}
    for usuario_id, nome in result.all():
        perfis_por_usuario.setdefault(usuario_id, []).append(nome)

    def _maior(perfis: list[str]) -> str | None:
        for candidato in _HIERARQUIA_CHAT_AULA:
            if candidato in perfis:
                return candidato
        return None

    return {uid: _maior(nomes) for uid, nomes in perfis_por_usuario.items()}


async def _checar_inscrito_ou_permissao(
    db: AsyncSession, curso_id: int, usuario_id: uuid.UUID, permissao_bypass: str
) -> bool:
    """Inscrito no curso, ou tem a permissao de bypass (quem modera nao se inscreve) -- issue 43."""
    inscrito = await db.execute(
        select(Inscricao).where(Inscricao.curso_id == curso_id, Inscricao.usuario_id == usuario_id)
    )
    if inscrito.scalar_one_or_none():
        return True
    return await _user_has_permission(db, usuario_id, permissao_bypass)


async def _user_has_permission(db: AsyncSession, usuario_id: uuid.UUID, permissao: str) -> bool:
    from sqlalchemy.orm import selectinload

    from app.models.usuario import UsuarioPerfil

    result = await db.execute(
        select(UsuarioPerfil).where(UsuarioPerfil.usuario_id == usuario_id).options(selectinload(UsuarioPerfil.perfil))
    )
    ups = result.scalars().all()
    for up in ups:
        if up.perfil and up.perfil.permissoes and permissao in up.perfil.permissoes:
            return True
    return False


# --- Inscricoes ---


@router.post("/inscricoes", response_model=InscricaoRead, status_code=status.HTTP_201_CREATED)
async def inscrever(
    payload: InscricaoCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER)),
):
    usuario_id = payload.usuario_id or current_user.id
    if usuario_id != current_user.id:
        has_outros = await _user_has_permission(db, current_user.id, Permissoes.CURSO_INSCREVER_OUTROS)
        if not has_outros:
            raise HTTPException(status_code=403, detail="Sem permissao para inscrever outros usuarios")

    curso = await db.execute(select(Curso).where(Curso.id == payload.curso_id))
    curso = curso.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")

    existente = await db.execute(
        select(Inscricao).where(
            Inscricao.usuario_id == usuario_id,
            Inscricao.curso_id == payload.curso_id,
        )
    )
    if existente.scalars().first():
        raise HTTPException(status_code=409, detail="Usuario ja inscrito neste curso")

    if curso.pre_requisito_curso_id:
        prereq = await db.execute(
            select(Inscricao).where(
                Inscricao.curso_id == curso.pre_requisito_curso_id,
                Inscricao.usuario_id == usuario_id,
                Inscricao.status == "concluido",
            )
        )
        if not prereq.scalars().first():
            raise HTTPException(status_code=403, detail="Pre-requisito nao concluido")

    inscricao = Inscricao(usuario_id=usuario_id, curso_id=payload.curso_id)
    db.add(inscricao)
    await db.commit()
    await db.refresh(inscricao)
    from app.services.auditoria import _serializar, auditar_escrita

    await auditar_escrita(
        db, "inscricoes", inscricao.id, "criar",
        dados_novos=_serializar(inscricao), usuario_id=current_user.id, request=request,
    )
    return inscricao


@router.get("/inscricoes/minhas", response_model=list[InscricaoRead])
async def listar_minhas_inscricoes(
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER)),
):
    result = await db.execute(
        select(Inscricao).where(Inscricao.usuario_id == current_user.id).order_by(Inscricao.data_inscricao.desc())
    )
    return result.scalars().all()


@router.get("/inscricoes/{usuario_id}", response_model=list[InscricaoRead])
async def listar_inscricoes_usuario(
    usuario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_VER_INSCRICOES)),
):
    result = await db.execute(
        select(Inscricao).where(Inscricao.usuario_id == usuario_id).order_by(Inscricao.data_inscricao.desc())
    )
    return result.scalars().all()


@router.delete("/inscricoes/{inscricao_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancelar_inscricao(
    inscricao_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER)),
):
    result = await db.execute(select(Inscricao).where(Inscricao.id == inscricao_id))
    inscricao = result.scalar_one_or_none()
    if not inscricao:
        raise HTTPException(status_code=404, detail="Inscricao nao encontrada")
    if inscricao.usuario_id != current_user.id:
        has_outros = await _user_has_permission(db, current_user.id, Permissoes.CURSO_INSCREVER_OUTROS)
        if not has_outros:
            raise HTTPException(status_code=403, detail="Sem permissao para cancelar inscricao de outro usuario")
    from app.services.auditoria import _serializar

    dados_antes = _serializar(inscricao)
    await db.delete(inscricao)
    await db.commit()
    from app.services.auditoria import auditar_escrita

    await auditar_escrita(
        db, "inscricoes", inscricao_id, "excluir",
        dados_anteriores=dados_antes, usuario_id=current_user.id, request=request,
    )


@router.post("/{curso_id}/atribuicoes", response_model=AtribuicaoRead)
async def atribuir_curso(
    curso_id: int,
    payload: AtribuicaoCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER_OUTROS)),
):
    """Atribui o curso a uma lista de usuarios (issue #111 / #136).

    Idempotente: quem ja esta inscrito volta em `ja_inscritos`; um recusado
    nao aborta o lote. Exige apenas `curso:inscrever_outros`, para o gestor
    passar sem depender de `curso:inscrever`.
    """
    curso = await db.get(Curso, curso_id)
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")

    ids = payload.usuario_ids
    resultado = AtribuicaoRead()

    usuarios = {
        u.id: u
        for u in (await db.execute(select(Usuario).where(Usuario.id.in_(ids)))).scalars()
    }
    inscritos_ids = set(
        (
            await db.execute(
                select(Inscricao.usuario_id).where(
                    Inscricao.curso_id == curso_id, Inscricao.usuario_id.in_(ids)
                )
            )
        ).scalars()
    )

    from sqlalchemy.dialects.postgresql import insert as pg_insert

    for uid in ids:
        user = usuarios.get(uid)
        if not user:
            resultado.recusados.append(
                AtribuicaoRecusado(usuario_id=uid, motivo="usuario_nao_encontrado")
            )
            continue
        if not user.ativo:
            resultado.recusados.append(
                AtribuicaoRecusado(usuario_id=uid, motivo="usuario_inativo")
            )
            continue
        if uid in inscritos_ids:
            resultado.ja_inscritos.append(uid)
            continue
        if curso.pre_requisito_curso_id:
            concluiu = await db.scalar(
                select(func.count(Inscricao.id)).where(
                    Inscricao.curso_id == curso.pre_requisito_curso_id,
                    Inscricao.usuario_id == uid,
                    Inscricao.status == "concluido",
                )
            )
            if not concluiu:
                resultado.recusados.append(
                    AtribuicaoRecusado(usuario_id=uid, motivo="pre_requisito_pendente")
                )
                continue
        try:
            stmt = (
                pg_insert(Inscricao)
                .values(usuario_id=uid, curso_id=curso_id)
                .on_conflict_do_nothing()
            )
            res = await db.execute(stmt)
            if res.rowcount:
                resultado.inscritos.append(uid)
            else:
                resultado.ja_inscritos.append(uid)
        except IntegrityError:
            resultado.ja_inscritos.append(uid)

    await db.commit()

    from app.services.auditoria import _serializar, registrar_auditoria

    for uid in resultado.inscritos:
        inscricao = (
            await db.execute(
                select(Inscricao).where(
                    Inscricao.curso_id == curso_id, Inscricao.usuario_id == uid
                )
            )
        ).scalar_one()
        await registrar_auditoria(
            db, tabela="inscricoes", registro_id=inscricao.id, acao="criar",
            dados_novos=_serializar(inscricao), usuario_id=current_user.id, request=request,
        )
    if resultado.inscritos:
        await db.commit()

    return resultado


# --- Progresso ---


@router.post("/unidades/{unidade_id}/concluir", response_model=ProgressoUnidadeRead)
async def concluir_unidade(
    unidade_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER)),
):
    try:
        progresso = await progresso_service.concluir_unidade(
            db,
            usuario_id=current_user.id,
            unidade_id=unidade_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    await gamificacao_xp(db, usuario_id=current_user.id, evento="unidade_concluida", referencia_id=unidade_id)

    await db.commit()
    await db.refresh(progresso)
    return progresso


@router.post("/progresso", response_model=ProgressoUnidadeRead, status_code=status.HTTP_201_CREATED)
async def criar_progresso(
    payload: ProgressoUnidadeCreate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_PROGRESSO_GERENCIAR)),
):
    progresso = ProgressoUnidade(**payload.model_dump())
    db.add(progresso)
    await db.commit()
    await db.refresh(progresso)
    return progresso


@router.patch("/progresso/{progresso_id}", response_model=ProgressoUnidadeRead)
async def atualizar_progresso(
    progresso_id: int,
    payload: ProgressoUnidadeUpdate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_PROGRESSO_GERENCIAR)),
):
    result = await db.execute(select(ProgressoUnidade).where(ProgressoUnidade.id == progresso_id))
    progresso = result.scalar_one_or_none()
    if not progresso:
        raise HTTPException(status_code=404, detail="Progresso nao encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(progresso, field, value)
    await db.commit()
    await db.refresh(progresso)
    return progresso


@router.get("/{curso_id}/consumo")
async def consumo_curso(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CURSO_INSCREVER)),
):
    curso = await db.execute(select(Curso).where(Curso.id == curso_id))
    curso = curso.scalar_one_or_none()
    if not curso:
        raise HTTPException(status_code=404, detail="Curso nao encontrado")

    modulos = await db.execute(select(Modulo).where(Modulo.curso_id == curso_id).order_by(Modulo.ordem))
    modulos = modulos.scalars().all()

    unidades = await db.execute(
        select(Unidade).where(Unidade.modulo_id.in_([m.id for m in modulos])).order_by(Unidade.ordem)
    )
    unidades_list = unidades.scalars().all()

    unidade_ids = [u.id for u in unidades_list]

    conteudos = await db.execute(select(Conteudo).where(Conteudo.unidade_id.in_(unidade_ids)).order_by(Conteudo.ordem))
    conteudos_list = conteudos.scalars().all()

    progressos = await db.execute(
        select(ProgressoUnidade).where(
            ProgressoUnidade.usuario_id == current_user.id,
            ProgressoUnidade.unidade_id.in_(unidade_ids),
        )
    )
    progressos_map = {p.unidade_id: p for p in progressos.scalars().all()}

    entregas = await db.execute(
        select(EntregaAtividade).where(
            EntregaAtividade.usuario_id == current_user.id,
            EntregaAtividade.unidade_id.in_(unidade_ids),
        )
    )
    entregas_list = entregas.scalars().all()

    modulos_data = []
    for m in modulos:
        unids = [u for u in unidades_list if u.modulo_id == m.id]
        unidades_data = []
        concluidas_no_modulo = 0
        for u in unids:
            cts = [c for c in conteudos_list if c.unidade_id == u.id]
            progresso = progressos_map.get(u.id)
            if progresso and progresso.status == "concluido":
                concluidas_no_modulo += 1
            entrega = [e for e in entregas_list if e.unidade_id == u.id]
            unidades_data.append(
                {
                    "id": u.id,
                    "titulo": u.titulo,
                    "tipo": u.tipo,
                    "ordem": u.ordem,
                    "conteudo_url": u.conteudo_url,
                    "conteudo_texto": u.conteudo_texto,
                    "formato_texto": u.formato_texto,
                    "url_externa": u.url_externa,
                    # Este dicionario e montado a mao, fora do ConteudoRead, entao
                    # precisa repetir a regra da issue 46: conteudo cujo arquivo nao
                    # existe mais nao recebe URL, e a tela precisa saber disso para
                    # nao mostrar o erro cru do armazenamento (issue #111).
                    "conteudos": [
                        {
                            "id": c.id,
                            "tipo_midia": c.tipo_midia,
                            "mime_type": c.mime_type,
                            "titulo": c.titulo,
                            "disponivel": c.disponivel,
                            "url_arquivo": resolve_file_url(c.url_arquivo) if c.disponivel else None,
                            # Issue #133: a capa precisa ser repetida aqui (a rota
                            # monta o dicionario a mao, nao usa o ConteudoRead).
                            "capa_url": c.capa_url,
                            "capa_acesso": resolve_file_url(c.capa_url) if (c.capa_url and c.disponivel) else None,
                        }
                        for c in cts
                    ],
                    "progresso": {
                        "status": progresso.status if progresso else "nao_iniciado",
                        "concluido_em": progresso.concluido_em.isoformat()
                        if progresso and progresso.concluido_em
                        else None,
                    },
                    "entrega": {
                        "id": entrega[0].id,
                        "status": entrega[0].status,
                        "nota": float(entrega[0].nota) if entrega and entrega[0].nota else None,
                        "feedback": entrega[0].feedback if entrega else None,
                    }
                    if entrega
                    else None,
                }
            )
        total_no_modulo = len(unids)
        modulos_data.append(
            {
                "id": m.id,
                "titulo": m.titulo,
                "ordem": m.ordem,
                "total_unidades": total_no_modulo,
                "unidades_concluidas": concluidas_no_modulo,
                "progresso_pct": round((concluidas_no_modulo / total_no_modulo * 100), 2) if total_no_modulo else 0,
                "unidades": unidades_data,
            }
        )

    return {
        "id": curso.id,
        "titulo": curso.titulo,
        "descricao": curso.descricao,
        "modulos": modulos_data,
    }


@router.get("/{curso_id}/progresso/{usuario_id}")
async def progresso_usuario_curso(
    curso_id: int,
    usuario_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CURSO_VER_INSCRICOES)),
):
    curso = await db.execute(select(Curso).where(Curso.id == curso_id))
    if not curso.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Curso nao encontrado")
    return await progresso_service.progresso_curso_detalhado(db, usuario_id=usuario_id, curso_id=curso_id)


async def _processar_gravacao_lazy(
    db: AsyncSession, aula: AulaSincrona, background_tasks: BackgroundTasks | None = None
) -> dict | None:
    """Dispara a gravacao automaticamente se a aula ja terminou e ainda nao gravou.

    Idempotente: nao faz nada se ja existir gravacao, se nao houver reuniao Teams
    vinculada, ou se a aula ainda nao terminou. Falhas sao silenciosas (retry
    natural no proximo acesso).
    """
    if aula.gravacao_conteudo_id is not None:
        return None
    if not aula.teams_meeting_id:
        return None

    if aula.data_hora_fim and aula.data_hora_fim > datetime.now(timezone.utc):
        return None

    resultado = await teams_service.processar_gravacao(
        meeting_id=aula.teams_meeting_id,
        titulo_aula=aula.titulo,
        db_session=db,
    )
    if resultado.get("success"):
        aula.gravacao_conteudo_id = resultado.get("conteudo_id")
        await db.commit()
        from app.services.notificacoes import notificar_inscritos

        await notificar_inscritos(
            db,
            curso_id=aula.curso_id,
            tipo="gravacao_disponivel",
            titulo=f"Gravacao disponivel: {aula.titulo}",
            corpo="A gravacao desta aula ja esta disponivel.",
            referencia_tipo="aula",
            referencia_id=aula.id,
            background_tasks=background_tasks,
        )
        await db.commit()
    return resultado


@router.post("/aulas/{aula_id}/processar-gravacao", response_model=ProcessarGravacaoResponse)
async def processar_gravacao_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.AULA_PROCESSAR_GRAVACAO)),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    if not aula.teams_meeting_id:
        raise HTTPException(status_code=400, detail="Aula nao possui reuniao Teams vinculada")

    resultado = await teams_service.processar_gravacao(
        meeting_id=aula.teams_meeting_id,
        titulo_aula=aula.titulo,
        db_session=db,
    )

    if resultado["success"]:
        aula.gravacao_conteudo_id = resultado["conteudo_id"]
        await db.commit()

    return resultado


@router.get("/aulas/{aula_id}/presenca", response_model=list[PresencaRegistroRead])
async def listar_presenca_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.AULA_VER_PRESENCA)),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    if not aula.teams_meeting_id:
        raise HTTPException(status_code=400, detail="Aula nao possui reuniao Teams vinculada")

    return await teams_service.sincronizar_presenca(
        meeting_id=aula.teams_meeting_id,
        aula_id=aula.id,
    )


@router.post("/aulas/{aula_id}/acessar", response_model=AcessarAulaResponse)
async def acessar_aula(
    aula_id: int,
    payload: AcessarAulaRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    if aula.codigo_acesso and payload.codigo_acesso != aula.codigo_acesso:
        raise HTTPException(status_code=403, detail="Codigo de acesso invalido")

    inscrito = await db.execute(
        select(Inscricao).where(Inscricao.curso_id == aula.curso_id, Inscricao.usuario_id == current_user.id)
    )
    if not inscrito.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    await _processar_gravacao_lazy(db, aula, background_tasks)

    return AcessarAulaResponse(
        aula_id=aula.id,
        titulo=aula.titulo,
        link_externo=aula.link_externo,
        data_hora=aula.data_hora,
        data_hora_fim=aula.data_hora_fim,
    )


@router.post("/aulas/{aula_id}/entrar", response_model=PresencaAulaRead, status_code=status.HTTP_201_CREATED)
async def entrar_aula(
    aula_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    inscrito = await db.execute(
        select(Inscricao).where(Inscricao.curso_id == aula.curso_id, Inscricao.usuario_id == current_user.id)
    )
    if not inscrito.scalar_one_or_none():
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    # evita duplicar entrada aberta (chamar entrar 2x = 1 linha)
    aberta = await db.execute(
        select(PresencaAula).where(
            PresencaAula.aula_id == aula_id,
            PresencaAula.usuario_id == current_user.id,
            PresencaAula.hora_saida.is_(None),
        )
    )
    if aberta.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Entrada ja registrada nesta aula")

    xff = request.headers.get("x-forwarded-for", "")
    ip_acesso = xff.split(",")[0].strip() if xff else (request.client.host if request.client else None)

    presenca = PresencaAula(
        aula_id=aula.id,
        usuario_id=current_user.id,
        hora_entrada=datetime.now(timezone.utc),
        ip_acesso=ip_acesso,
    )
    db.add(presenca)
    await db.commit()
    await db.refresh(presenca)
    await _broadcast_presenca(aula_id, "entrou", current_user)
    return presenca


@router.post("/aulas/{aula_id}/sair", response_model=PresencaAulaRead)
async def sair_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    presenca_result = await db.execute(
        select(PresencaAula)
        .where(
            PresencaAula.aula_id == aula_id,
            PresencaAula.usuario_id == current_user.id,
            PresencaAula.hora_saida.is_(None),
        )
        .order_by(PresencaAula.hora_entrada.desc())
    )
    presenca = presenca_result.scalars().first()
    if not presenca:
        raise HTTPException(status_code=404, detail="Entrada nao encontrada para esta aula")

    agora = datetime.now(timezone.utc)
    presenca.hora_saida = agora
    presenca.tempo_permanencia_seg = max(0, int((agora - presenca.hora_entrada).total_seconds()))
    presenca.presente = presenca.tempo_permanencia_seg >= 60
    await db.commit()
    await db.refresh(presenca)
    await _broadcast_presenca(aula_id, "saiu", current_user)
    return presenca


async def _fechar_presencas_lazy(db: AsyncSession, aula: AulaSincrona) -> None:
    """Fecha automaticamente presencas abertas de uma aula ja encerrada.

    Quando a aula ja terminou (data_hora_fim no passado), presencas sem
    hora_saida sao fechadas com hora_saida = data_hora_fim e tempo de
    permanencia calculado. Idempotente: presencas ja fechadas nao sao
    alteradas. Lazy: dispara apenas ao consultar/relatar (sem cron).
    """
    if not aula.data_hora_fim or aula.data_hora_fim > datetime.now(timezone.utc):
        return

    result = await db.execute(
        select(PresencaAula).where(
            PresencaAula.aula_id == aula.id,
            PresencaAula.hora_saida.is_(None),
        )
    )
    presencas = result.scalars().all()
    MIN_PERMANENCIA_SEG = 60
    for presenca in presencas:
        # Quem entrou antes do inicio da aula nao pode contar o intervalo todo ate
        # o fim (issue 36) -- o piso e o inicio real da aula, nao a hora_entrada.
        inicio = max(presenca.hora_entrada, aula.data_hora)
        presenca.hora_saida = aula.data_hora_fim
        presenca.tempo_permanencia_seg = max(0, int((aula.data_hora_fim - inicio).total_seconds()))
        presenca.saida_estimada = True
        presenca.presente = presenca.tempo_permanencia_seg >= MIN_PERMANENCIA_SEG
    if presencas:
        await db.commit()


@router.get("/aulas/{aula_id}/presencas", response_model=list[PresencaAulaRead])
async def listar_presencas_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.AULA_VER_PRESENCA)),
):
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    await _fechar_presencas_lazy(db, aula)

    result = await db.execute(
        select(PresencaAula).where(PresencaAula.aula_id == aula_id).order_by(PresencaAula.hora_entrada)
    )
    return result.scalars().all()


@router.get("/aulas/minhas-presencas", response_model=list[PresencaAulaRead])
async def minhas_presencas(
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Presencas do participante logado (issue 25, ponto 8) — sem permissao admin."""
    result = await db.execute(
        select(PresencaAula)
        .where(PresencaAula.usuario_id == current_user.id)
        .order_by(PresencaAula.hora_entrada.desc())
    )
    return result.scalars().all()


@router.get("/aulas/presencas", response_model=dict)
async def consultar_presencas_admin(
    curso_id: int | None = Query(None, description="Filtra por curso"),
    usuario_id: uuid.UUID | None = Query(None, description="Filtra por participante"),
    de: datetime | None = Query(None, description="Inicio do periodo (ISO)"),
    ate: datetime | None = Query(None, description="Fim do periodo (ISO)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    response: Response = None,
    _: Usuario = Depends(require_permissao(Permissoes.AULA_VER_PRESENCA)),
):
    """Consulta administrativa de presencas (TI2-94).

    Filtros: curso, participante e periodo (de/ate). Retorna itens paginados
    (X-Total-Count) + resumo agregado do resultado filtrado.
    """
    query = select(PresencaAula)
    if curso_id is not None:
        query = query.join(AulaSincrona, AulaSincrona.id == PresencaAula.aula_id).where(
            AulaSincrona.curso_id == curso_id
        )
    if usuario_id is not None:
        query = query.where(PresencaAula.usuario_id == usuario_id)
    if de is not None:
        query = query.where(PresencaAula.hora_entrada >= de)
    if ate is not None:
        query = query.where(PresencaAula.hora_entrada <= ate)

    total = await count_query(db, query)
    result = await db.execute(query.order_by(PresencaAula.hora_entrada.desc()).offset(skip).limit(limit))
    rows = result.scalars().all()

    aula_ids = {p.aula_id for p in rows}
    aulas = {}
    if aula_ids:
        aulas_res = await db.execute(select(AulaSincrona).where(AulaSincrona.id.in_(aula_ids)))
        aulas = {a.id: a for a in aulas_res.scalars().all()}

    curso_ids = {a.curso_id for a in aulas.values()}
    cursos = {}
    if curso_ids:
        cursos_res = await db.execute(select(Curso).where(Curso.id.in_(curso_ids)))
        cursos = {c.id: c for c in cursos_res.scalars().all()}

    user_ids = {p.usuario_id for p in rows}
    usuarios = {}
    if user_ids:
        us_res = await db.execute(select(Usuario).where(Usuario.id.in_(user_ids)))
        usuarios = {u.id: u for u in us_res.scalars().all()}

    itens = [
        PresencaConsultaItem(
            id=p.id,
            aula_id=p.aula_id,
            aula_titulo=aulas[p.aula_id].titulo if p.aula_id in aulas else "",
            curso_id=aulas[p.aula_id].curso_id if p.aula_id in aulas else None,
            curso_titulo=cursos[aulas[p.aula_id].curso_id].titulo
            if p.aula_id in aulas and aulas[p.aula_id].curso_id in cursos
            else "",
            usuario_id=p.usuario_id,
            usuario_nome=usuarios[p.usuario_id].nome_completo if p.usuario_id in usuarios else "",
            email=usuarios[p.usuario_id].email if p.usuario_id in usuarios else "",
            hora_entrada=p.hora_entrada,
            hora_saida=p.hora_saida,
            tempo_permanencia_seg=p.tempo_permanencia_seg,
            presente=p.presente,
            saida_estimada=p.saida_estimada,
        )
        for p in rows
    ]

    todas = (await db.execute(query.order_by(PresencaAula.hora_entrada))).scalars().all()
    tempos = [p.tempo_permanencia_seg or 0 for p in todas]
    resumo = PresencaResumoRead(
        total_presencas=len(todas),
        total_presentes=sum(1 for p in todas if p.presente),
        media_tempo_seg=round(sum(tempos) / len(tempos), 2) if tempos else 0.0,
        tempo_total_seg=sum(tempos),
    )

    response.headers["X-Total-Count"] = str(total)
    return {"itens": itens, "resumo": resumo}


@router.get("/aulas/{aula_id}", response_model=AulaSincronaRead)
async def obter_aula(
    aula_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    """Leitura de uma aula isolada (issue 48) -- ex.: para a notificacao de aula levar a algum lugar.

    Precisa vir depois de todas as rotas GET /aulas/<literal> (proximas,
    minhas-presencas, presencas) -- Starlette casa por padrao de path, nao
    espera a conversao de tipo falhar para tentar a proxima rota, entao um
    {aula_id} declarado antes intercepta esses literais e responde 422.
    """
    aula = await db.get(AulaSincrona, aula_id)
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    return await _aula_read_para(db, aula, current_user.id)


@router.get("/aulas/{aula_id}/presencas/relatorio")
async def relatorio_presencas_aula(
    aula_id: int,
    formato: str = Query("csv", pattern="^(csv|pdf)$"),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.AULA_VER_PRESENCA)),
):
    """Relatorio de presencas da aula em CSV (TI2-93).

    Fecha presencas em aberto (lazy) antes de gerar, para o relatorio refletir
    a situacao final da aula.
    """
    result = await db.execute(select(AulaSincrona).where(AulaSincrona.id == aula_id))
    aula = result.scalar_one_or_none()
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    await _fechar_presencas_lazy(db, aula)

    presencas = (
        await db.execute(
            select(PresencaAula).where(PresencaAula.aula_id == aula_id).order_by(PresencaAula.hora_entrada)
        )
    ).scalars().all()

    usuarios_ids = {p.usuario_id for p in presencas}
    usuarios = {}
    if usuarios_ids:
        rows = await db.execute(select(Usuario).where(Usuario.id.in_(usuarios_ids)))
        usuarios = {u.id: u for u in rows.scalars().all()}

    if formato == "pdf":
        return await _relatorio_presencas_pdf(aula, presencas, usuarios)

    return _relatorio_presencas_csv(aula, presencas, usuarios)


def _relatorio_presencas_csv(
    aula: AulaSincrona,
    presencas: list[PresencaAula],
    usuarios: dict,
) -> Response:
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["Relatorio de presenca - Aula", aula.titulo])
    writer.writerow(["Data", aula.data_hora.strftime("%d/%m/%Y %H:%M")])
    writer.writerow([])
    writer.writerow(["Participante", "Email", "Entrada", "Saida", "Tempo (min)", "Presente", "Saida estimada"])

    for p in presencas:
        usuario = usuarios.get(p.usuario_id)
        nome = usuario.nome_completo if usuario else "Desconhecido"
        email = usuario.email if usuario else ""
        tempo = (p.tempo_permanencia_seg or 0) // 60
        writer.writerow(
            [
                nome,
                email,
                p.hora_entrada.strftime("%d/%m/%Y %H:%M"),
                p.hora_saida.strftime("%d/%m/%Y %H:%M") if p.hora_saida else "em aberto",
                tempo,
                "Sim" if p.presente else "Nao",
                "Sim" if p.saida_estimada else "Nao",
            ]
        )

    filename = f"presencas_aula_{aula.id}.csv"
    return Response(
        content=b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _relatorio_presencas_pdf(
    aula: AulaSincrona,
    presencas: list[PresencaAula],
    usuarios: dict,
) -> Response:
    """Relatorio PDF de presenca (TI2-93, parte 2) via reportlab."""
    import io

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=f"Presencas - {aula.titulo}")
    styles = getSampleStyleSheet()

    elementos = [
        Paragraph(f"Relatorio de presenca - Aula: {aula.titulo}", styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"Data: {aula.data_hora.strftime('%d/%m/%Y %H:%M')}", styles["Normal"]),
        Spacer(1, 12),
    ]

    cabecalho = ["Participante", "Email", "Entrada", "Saida", "Tempo (min)", "Presente", "Saida estimada"]
    linhas = [cabecalho]
    for p in presencas:
        usuario = usuarios.get(p.usuario_id)
        nome = usuario.nome_completo if usuario else "Desconhecido"
        email = usuario.email if usuario else ""
        tempo = (p.tempo_permanencia_seg or 0) // 60
        linhas.append(
            [
                nome,
                email,
                p.hora_entrada.strftime("%d/%m/%Y %H:%M"),
                p.hora_saida.strftime("%d/%m/%Y %H:%M") if p.hora_saida else "em aberto",
                tempo,
                "Sim" if p.presente else "Nao",
                "Sim" if p.saida_estimada else "Nao",
            ]
        )

    tabela = Table(linhas)
    tabela.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF1F8")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elementos.append(tabela)

    doc.build(elementos)
    buffer.seek(0)
    filename = f"presencas_aula_{aula.id}.pdf"
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Chat em tempo real da aula (US-13) ---

# Issue 25 (P11): conexoes em memoria do processo — broadcast alcanca apenas
# o worker local. Em dev (1 worker) funciona; com replicas, migrar para um
# pub/sub (ex: Redis) antes de subir em producao.
_ws_connections: dict[int, set[WebSocket]] = {}


async def _broadcast_presenca(aula_id: int, acao: str, usuario: Usuario) -> None:
    """Avisa quem esta no socket da aula que alguem entrou ou saiu (issue 27)."""
    payload = {
        "type": "presenca",
        "acao": acao,  # "entrou" | "saiu"
        "usuario_id": str(usuario.id),
        "usuario_nome": usuario.nome_completo,
    }
    for conn in list(_ws_connections.get(aula_id, ())):
        try:
            await conn.send_json(payload)
        except Exception:
            _ws_connections.get(aula_id, set()).discard(conn)


@router.websocket("/aulas/{aula_id}/chat/ws")
async def chat_aula_websocket(websocket: WebSocket, aula_id: int):
    """WebSocket de chat em tempo real da aula (US-13, T-13.1).

    Autentica via token JWT no subprotocolo (recomendado, nao vaza em log)
    ou na query string (?token=...) como fallback, valida que a aula existe
    e faz broadcast das mensagens para todos os conectados na aula.
    """
    token = None
    if websocket.headers.get("sec-websocket-protocol"):
        token = websocket.headers["sec-websocket-protocol"].split(",")[0].strip()
    if not token:
        token = websocket.query_params.get("token")

    try:
        async with async_session() as db:
            aula = await db.get(AulaSincrona, aula_id)
            if not aula:
                await websocket.close(code=4404)
                return
            # Aceita o token local (HS256) E o do Keycloak (RS256), com o mesmo
            # resolvedor do REST. Antes so o HS256 passava, e quem entrava pelo
            # Keycloak caia em 4401 ("conexao perdida" no chat da aula).
            try:
                usuario = await _resolver_usuario(token or "", db)
            except Exception:
                await websocket.close(code=4401)
                return
            usuario_id = usuario.id
            if not await _checar_inscrito_ou_permissao(db, aula.curso_id, usuario_id, Permissoes.CHAT_MODERAR):
                await websocket.close(code=4403)
                return
            await websocket.accept()
            connections = _ws_connections.setdefault(aula_id, set())
            connections.add(websocket)
            # presenca_inicial vem da presenca de verdade (PresencaAula em aberto),
            # nao de quem tem o socket do chat conectado -- as duas populacoes sao
            # diferentes e nao devem ser misturadas (issue 41).
            presencas_abertas = await db.execute(
                select(PresencaAula.usuario_id, Usuario.nome_completo)
                .join(Usuario, Usuario.id == PresencaAula.usuario_id)
                .where(PresencaAula.aula_id == aula_id, PresencaAula.hora_saida.is_(None))
            )
            await websocket.send_json(
                {
                    "type": "presenca_inicial",
                    "presentes": [
                        {"usuario_id": str(uid), "usuario_nome": nome}
                        for uid, nome in presencas_abertas.all()
                    ],
                }
            )
            try:
                while True:
                    data = await websocket.receive_json()
                    agora = datetime.now(timezone.utc)
                    from app.models.usuario import UsuarioAulaSilenciado

                    sil_registro = await db.execute(
                        select(UsuarioAulaSilenciado).where(
                            UsuarioAulaSilenciado.usuario_id == usuario_id,
                            UsuarioAulaSilenciado.aula_id == aula_id,
                        )
                    )
                    sil_por_aula = sil_registro.scalar_one_or_none()
                    silenciado_ate = sil_por_aula.silenciado_ate if sil_por_aula else None
                    if silenciado_ate and silenciado_ate > agora:
                        await websocket.send_json(
                            {
                                "type": "erro",
                                "detail": "Voce esta silenciado no chat ate "
                                + silenciado_ate.isoformat(),
                            }
                        )
                        continue
                    texto = (data.get("texto") or "").strip()
                    if not texto or len(texto) > 2000:
                        await websocket.send_json({"type": "erro", "detail": "Texto invalido (max 2000)"})
                        continue
                    msg = MensagemAula(
                        aula_id=aula_id,
                        usuario_id=usuario.id,
                        texto=texto,
                    )
                    db.add(msg)
                    await db.commit()
                    await db.refresh(msg)
                    perfis = await _perfis_de_maior_hierarquia(db, {usuario.id})
                    payload_out = {
                        "type": "mensagem",
                        "id": msg.id,
                        "aula_id": msg.aula_id,
                        "usuario_id": str(msg.usuario_id),
                        "usuario_nome": usuario.nome_completo,
                        "usuario_perfil": perfis.get(usuario.id),
                        "texto": msg.texto,
                        "criado_em": msg.criado_em.isoformat(),
                    }
                    for conn in list(connections):
                        try:
                            await conn.send_json(payload_out)
                        except Exception:
                            connections.discard(conn)
            except WebSocketDisconnect:
                pass
            finally:
                connections.discard(websocket)
                # Quem fechou a aba tambem precisa ser avisado aos demais, senao a
                # lista de quem esta na sala so atualiza ao recarregar (issue 41).
                await _broadcast_presenca(aula_id, "saiu", usuario)
    except Exception:
        try:
            await websocket.close(code=4500)
        except Exception:
            pass


@router.get("/aulas/{aula_id}/chat", response_model=list[MensagemAulaRead])
async def listar_chat_aula(
    aula_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CHAT_VISUALIZAR)),
):
    aula = await db.get(AulaSincrona, aula_id)
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    if not await _checar_inscrito_ou_permissao(db, aula.curso_id, current_user.id, Permissoes.CHAT_MODERAR):
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    result = await db.execute(
        select(MensagemAula)
        .where(MensagemAula.aula_id == aula_id, MensagemAula.excluida.is_(False))
        .order_by(MensagemAula.criado_em.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    msgs = result.scalars().all()
    msgs.reverse()

    usuarios_ids = {m.usuario_id for m in msgs}
    usuarios = {}
    if usuarios_ids:
        rows = await db.execute(select(Usuario).where(Usuario.id.in_(usuarios_ids)))
        usuarios = {u.id: u.nome_completo for u in rows.scalars().all()}
    perfis = await _perfis_de_maior_hierarquia(db, usuarios_ids)

    return [
        MensagemAulaRead(
            id=m.id,
            aula_id=m.aula_id,
            usuario_id=str(m.usuario_id),
            usuario_nome=usuarios.get(m.usuario_id, ""),
            usuario_perfil=perfis.get(m.usuario_id),
            texto=m.texto,
            excluida=m.excluida,
            criado_em=m.criado_em,
        )
        for m in msgs
    ]


@router.post("/aulas/{aula_id}/chat", response_model=MensagemAulaRead, status_code=status.HTTP_201_CREATED)
async def enviar_mensagem_aula(
    aula_id: int,
    payload: MensagemAulaCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Usuario = Depends(require_permissao(Permissoes.CHAT_ENVIAR)),
):
    aula = await db.get(AulaSincrona, aula_id)
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")
    if not await _checar_inscrito_ou_permissao(db, aula.curso_id, current_user.id, Permissoes.CHAT_MODERAR):
        raise HTTPException(status_code=403, detail="Usuario nao esta inscrito no curso")

    agora = datetime.now(timezone.utc)
    from app.models.usuario import UsuarioAulaSilenciado

    sil_registro = await db.execute(
        select(UsuarioAulaSilenciado).where(
            UsuarioAulaSilenciado.usuario_id == current_user.id,
            UsuarioAulaSilenciado.aula_id == aula_id,
        )
    )
    sil_por_aula = sil_registro.scalar_one_or_none()
    if sil_por_aula and sil_por_aula.silenciado_ate and sil_por_aula.silenciado_ate > agora:
        raise HTTPException(
            status_code=403,
            detail=f"Usuario silenciado no chat ate {sil_por_aula.silenciado_ate.isoformat()}",
        )

    texto = payload.texto.strip()
    if not texto:
        raise HTTPException(status_code=422, detail="Texto nao pode ser vazio")
    if len(texto) > 2000:
        raise HTTPException(status_code=422, detail="Texto muito longo (max 2000)")

    msg = MensagemAula(aula_id=aula_id, usuario_id=current_user.id, texto=texto)
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    perfis = await _perfis_de_maior_hierarquia(db, {current_user.id})
    return MensagemAulaRead(
        id=msg.id,
        aula_id=msg.aula_id,
        usuario_id=str(msg.usuario_id),
        usuario_nome=current_user.nome_completo,
        usuario_perfil=perfis.get(current_user.id),
        texto=msg.texto,
        excluida=msg.excluida,
        criado_em=msg.criado_em,
    )


# --- Moderacao do chat da aula (US-13, T-13.4) ---


@router.delete("/aulas/{aula_id}/chat/{mensagem_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_mensagem_aula(
    aula_id: int,
    mensagem_id: int,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CHAT_MODERAR)),
):
    """Exclui (logicamente) uma mensagem do chat da aula. Apenas moderadores."""
    aula = await db.get(AulaSincrona, aula_id)
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    result = await db.execute(
        select(MensagemAula).where(MensagemAula.id == mensagem_id, MensagemAula.aula_id == aula_id)
    )
    msg = result.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Mensagem nao encontrada")

    msg.excluida = True
    await db.commit()


@router.patch("/aulas/{aula_id}/chat/silenciar/{usuario_id}", response_model=dict)
async def silenciar_usuario_chat(
    aula_id: int,
    usuario_id: uuid.UUID,
    silenciado_ate: datetime | None = Query(None, description="ISO; null ou ausente = silenciar por 24h"),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_permissao(Permissoes.CHAT_MODERAR)),
):
    """Silencia um usuario no chat. Sem silenciado_ate, silencia por 24h."""
    aula = await db.get(AulaSincrona, aula_id)
    if not aula:
        raise HTTPException(status_code=404, detail="Aula nao encontrada")

    usuario = await db.get(Usuario, usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario nao encontrado")

    from app.models.usuario import UsuarioAulaSilenciado

    ate = silenciado_ate or datetime.now(timezone.utc) + timedelta(hours=24)
    existente = await db.execute(
        select(UsuarioAulaSilenciado).where(
            UsuarioAulaSilenciado.usuario_id == usuario_id,
            UsuarioAulaSilenciado.aula_id == aula_id,
        )
    )
    registro = existente.scalar_one_or_none()
    if registro:
        registro.silenciado_ate = ate
    else:
        db.add(UsuarioAulaSilenciado(usuario_id=usuario_id, aula_id=aula_id, silenciado_ate=ate))
    await db.commit()
    return {"usuario_id": str(usuario.id), "aula_id": aula_id, "silenciado_ate": ate.isoformat()}
