import uuid
from datetime import datetime

from pydantic import BaseModel, computed_field, field_validator, model_validator

from app.services.storage import resolve_file_url


NIVEIS_TRILHA = {"iniciante", "intermediario", "avancado"}


class TrilhaBase(BaseModel):
    titulo: str
    descricao: str | None = None
    imagem_capa_url: str | None = None
    nivel: str = "iniciante"
    carga_horaria_total: int | None = None
    publicada: bool = False

    @field_validator("nivel")
    @classmethod
    def validar_nivel(cls, v: str) -> str:
        if v not in NIVEIS_TRILHA:
            raise ValueError(f"nivel deve ser um de: {', '.join(sorted(NIVEIS_TRILHA))}")
        return v


class TrilhaCreate(TrilhaBase):
    pass


class TrilhaUpdate(BaseModel):
    titulo: str | None = None
    descricao: str | None = None
    imagem_capa_url: str | None = None
    nivel: str | None = None
    carga_horaria_total: int | None = None
    publicada: bool | None = None

    @field_validator("nivel")
    @classmethod
    def validar_nivel(cls, v: str | None) -> str | None:
        if v is not None and v not in NIVEIS_TRILHA:
            raise ValueError(f"nivel deve ser um de: {', '.join(sorted(NIVEIS_TRILHA))}")
        return v


class TrilhaRead(TrilhaBase):
    id: int
    criado_por: uuid.UUID | None = None
    criado_em: datetime
    atualizado_em: datetime
    # Issue #130: o catalogo precisa destes no cartao.
    total_cursos: int | None = None
    inscrito: bool | None = None
    progresso_pct: float | None = None

    model_config = {"from_attributes": True}


class CursoBase(BaseModel):
    trilha_id: int | None = None
    titulo: str
    descricao: str | None = None
    imagem_capa_url: str | None = None
    ordem: int = 0
    carga_horaria: int | None = None
    pre_requisito_curso_id: int | None = None
    publicado: bool = False
    obrigatorio: bool = False
    instrutor_id: uuid.UUID | None = None


class CursoCreate(CursoBase):
    pass


class CursoUpdate(BaseModel):
    trilha_id: int | None = None
    titulo: str | None = None
    descricao: str | None = None
    imagem_capa_url: str | None = None
    ordem: int | None = None
    carga_horaria: int | None = None
    publicado: bool | None = None
    obrigatorio: bool | None = None
    instrutor_id: uuid.UUID | None = None


class CursoRead(CursoBase):
    id: int
    criado_em: datetime
    atualizado_em: datetime

    model_config = {"from_attributes": True}


class ModuloBase(BaseModel):
    curso_id: int
    titulo: str
    descricao: str | None = None
    ordem: int = 0


class ModuloCreate(ModuloBase):
    pass


class ModuloUpdate(BaseModel):
    titulo: str | None = None
    descricao: str | None = None
    ordem: int | None = None


class ModuloRead(ModuloBase):
    id: int
    criado_em: datetime

    model_config = {"from_attributes": True}


class UnidadeBase(BaseModel):
    modulo_id: int
    titulo: str
    tipo: str
    ordem: int = 0
    duracao_estimada: int | None = None
    conteudo_url: str | None = None
    conteudo_texto: str | None = None
    formato_texto: str = "texto"
    url_externa: str | None = None


class _ValidaFormatoTexto(BaseModel):
    """Issue #85: formato_texto era str livre, o que permitia promover texto nao
    higienizado a HTML. So nos schemas de entrada: UnidadeRead nao valida, para
    nao quebrar a leitura de linha antiga gravada com outro valor."""

    @field_validator("formato_texto", check_fields=False)
    @classmethod
    def _formato_permitido(cls, v):
        from app.services.sanitize import FORMATOS_TEXTO

        if v is not None and v not in FORMATOS_TEXTO:
            raise ValueError(f"formato_texto deve ser um de {sorted(FORMATOS_TEXTO)}")
        return v


class UnidadeCreate(UnidadeBase, _ValidaFormatoTexto):
    pass


class UnidadeUpdate(_ValidaFormatoTexto):
    titulo: str | None = None
    tipo: str | None = None
    ordem: int | None = None
    duracao_estimada: int | None = None
    conteudo_url: str | None = None
    conteudo_texto: str | None = None
    formato_texto: str | None = None
    url_externa: str | None = None


class UnidadeRead(UnidadeBase):
    id: int
    criado_em: datetime

    @computed_field
    @property
    def url_acesso(self) -> str | None:
        if self.conteudo_url:
            return resolve_file_url(self.conteudo_url)
        return None

    model_config = {"from_attributes": True}


class InscricaoCreate(BaseModel):
    usuario_id: uuid.UUID | None = None
    curso_id: int


class InscricaoRead(BaseModel):
    id: int
    usuario_id: uuid.UUID
    curso_id: int
    status: str
    progresso_pct: float
    data_inscricao: datetime
    data_conclusao: datetime | None = None
    nota_final: float | None = None

    model_config = {"from_attributes": True}


class InscricaoTurmaRead(BaseModel):
    """Inscricao com nome/email do usuario, para a turma do instrutor (issue #87).

    Evita exigir a permissao `usuario:listar` no endpoint de inscricoes do curso:
    o nome vem do JOIN com `lms.usuarios`, nao de uma segunda chamada.
    """

    id: int
    usuario_id: uuid.UUID
    curso_id: int
    status: str
    progresso_pct: float
    data_inscricao: datetime
    data_conclusao: datetime | None = None
    nota_final: float | None = None
    usuario_nome: str
    usuario_email: str


class ProgressoUnidadeBase(BaseModel):
    usuario_id: uuid.UUID
    unidade_id: int


class ProgressoUnidadeCreate(ProgressoUnidadeBase):
    pass


class ProgressoUnidadeUpdate(BaseModel):
    status: str | None = None
    tempo_gasto: int | None = None


class ProgressoUnidadeRead(ProgressoUnidadeBase):
    id: int
    status: str
    tempo_gasto: int
    concluido_em: datetime | None = None
    criado_em: datetime

    model_config = {"from_attributes": True}


class AulaSincronaBase(BaseModel):
    curso_id: int
    titulo: str
    descricao: str | None = None
    data_hora: datetime
    data_hora_fim: datetime | None = None
    codigo_acesso: str | None = None
    link_externo: str | None = None
    duracao_minutos: int | None = None
    status: str = "agendada"
    teams_meeting_id: str | None = None
    gravacao_conteudo_id: int | None = None

    @field_validator("data_hora_fim")
    @classmethod
    def validar_data_fim(cls, v: datetime | None, info) -> datetime | None:
        if v is not None:
            inicio = info.data.get("data_hora")
            if inicio is not None and v <= inicio:
                raise ValueError("data_hora_fim deve ser posterior a data_hora")
        return v


class AulaSincronaCreate(AulaSincronaBase):
    criar_reuniao_teams: bool = False


class AulaSincronaUpdate(BaseModel):
    titulo: str | None = None
    descricao: str | None = None
    data_hora: datetime | None = None
    data_hora_fim: datetime | None = None
    codigo_acesso: str | None = None
    link_externo: str | None = None
    duracao_minutos: int | None = None
    status: str | None = None
    gravacao_conteudo_id: int | None = None

    @model_validator(mode="after")
    def validar_datas(self) -> "AulaSincronaUpdate":
        if self.data_hora_fim is not None and self.data_hora is not None and self.data_hora_fim <= self.data_hora:
            raise ValueError("data_hora_fim deve ser posterior a data_hora")
        return self


class AulaSincronaRead(AulaSincronaBase):
    id: int
    criado_por: uuid.UUID | None = None
    criado_em: datetime
    exige_codigo: bool = False
    codigo_acesso: str | None = None

    model_config = {"from_attributes": True}


class MensagemCursoCreate(BaseModel):
    texto: str


class MensagemCursoRead(BaseModel):
    id: int
    curso_id: int
    usuario_id: str
    texto: str
    criado_em: datetime

    model_config = {"from_attributes": True}


class CursoArvoreItem(BaseModel):
    id: int
    titulo: str
    tipo: str
    ordem: int
    conteudo_url: str | None = None
    url_externa: str | None = None

    @computed_field
    @property
    def url_acesso(self) -> str | None:
        if self.conteudo_url:
            return resolve_file_url(self.conteudo_url)
        return None


class ModuloArvoreRead(BaseModel):
    id: int
    titulo: str
    ordem: int
    unidades: list[CursoArvoreItem]


class CursoArvoreRead(BaseModel):
    id: int
    titulo: str
    modulos: list[ModuloArvoreRead]


class ReorderItem(BaseModel):
    id: int
    ordem: int


class InscricaoTrilhaCreate(BaseModel):
    trilha_id: int


class InscricaoTrilhaRead(BaseModel):
    id: int
    usuario_id: uuid.UUID
    trilha_id: int
    status: str
    progresso_pct: float
    data_inscricao: datetime
    data_conclusao: datetime | None = None

    model_config = {"from_attributes": True}


class InscricaoTrilhaTurmaRead(BaseModel):
    """Inscricao em trilha com nome/email do usuario, para turmas do gestor (issue #80).

    Mesmo padrão do `InscricaoTurmaRead` dos cursos (#87): nome vem do JOIN com
    `lms.usuarios`, sem exigir a permissão `usuario:listar`.
    """

    id: int
    usuario_id: uuid.UUID
    trilha_id: int
    status: str
    progresso_pct: float
    data_inscricao: datetime
    data_conclusao: datetime | None = None
    usuario_nome: str
    usuario_email: str


class TrilhaProgressoRead(BaseModel):
    inscricao_id: int | None = None
    trilha_id: int
    titulo: str
    nivel: str
    carga_horaria_total: int | None = None
    total_cursos: int
    cursos_concluidos: int
    progresso_pct: float
    status: str
    data_inscricao: datetime | None = None
    data_conclusao: datetime | None = None

    model_config = {"from_attributes": True}


class PresencaRegistroRead(BaseModel):
    email: str
    nome: str
    tempo_segundos: int
    tempo_formatado: str


class ProcessarGravacaoResponse(BaseModel):
    success: bool
    error: str | None = None
    conteudo_id: int | None = None
    url: str | None = None


class AcessarAulaRequest(BaseModel):
    # Aula sem codigo_acesso e um estado valido (issue 47) -- nao ha o que o
    # cliente mandar nesse caso.
    codigo_acesso: str | None = None


class AcessarAulaResponse(BaseModel):
    aula_id: int
    titulo: str
    link_externo: str | None = None
    data_hora: datetime
    data_hora_fim: datetime | None = None


class PresencaAulaRead(BaseModel):
    id: int
    aula_id: int
    usuario_id: uuid.UUID
    hora_entrada: datetime
    hora_saida: datetime | None = None
    tempo_permanencia_seg: int | None = None
    presente: bool
    saida_estimada: bool = False

    model_config = {"from_attributes": True}


class PresencaResumoRead(BaseModel):
    total_presencas: int
    total_presentes: int
    media_tempo_seg: float = 0.0
    tempo_total_seg: int = 0


class PresencaConsultaItem(BaseModel):
    id: int
    aula_id: int
    aula_titulo: str = ""
    curso_id: int | None = None
    curso_titulo: str = ""
    usuario_id: uuid.UUID
    usuario_nome: str = ""
    email: str = ""
    hora_entrada: datetime
    hora_saida: datetime | None = None
    tempo_permanencia_seg: int | None = None
    presente: bool
    saida_estimada: bool = False


class MensagemAulaCreate(BaseModel):
    texto: str


class MensagemAulaRead(BaseModel):
    id: int
    aula_id: int
    usuario_id: str
    usuario_nome: str = ""
    usuario_perfil: str | None = None
    texto: str
    excluida: bool = False
    criado_em: datetime

    model_config = {"from_attributes": True}

class AtribuicaoCreate(BaseModel):
    """Atribui um curso a um conjunto de usuarios (issue #111 / #136)."""

    usuario_ids: list[uuid.UUID]

    @field_validator("usuario_ids")
    @classmethod
    def validar_usuario_ids(cls, v: list[uuid.UUID]) -> list[uuid.UUID]:
        unicos = list(dict.fromkeys(v))
        if not unicos:
            raise ValueError("usuario_ids nao pode ser vazio")
        if len(unicos) > 200:
            raise ValueError("usuario_ids aceita no maximo 200 usuarios por chamada")
        return unicos


class AtribuicaoRecusado(BaseModel):
    usuario_id: uuid.UUID
    motivo: str


class AtribuicaoRead(BaseModel):
    inscritos: list[uuid.UUID] = []
    ja_inscritos: list[uuid.UUID] = []
    recusados: list[AtribuicaoRecusado] = []

