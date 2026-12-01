"""Sistema de Controle de Acesso Baseado em Roles (RBAC)"""


# Constantes de permissão
class Permissoes:
    """Constantes de permissão do sistema"""

    AVALIACAO_CRIAR = "avaliacao:criar"
    AVALIACAO_RESPONDER = "avaliacao:responder"
    AVALIACAO_EDITAR = "avaliacao:editar"
    AVALIACAO_EXCLUIR = "avaliacao:excluir"
    AVALIACAO_VISUALIZAR = "avaliacao:visualizar"
    AVALIACAO_AVALIAR = "avaliacao:avaliar"

    COMENTARIO_CRIAR = "comentario:criar"
    COMENTARIO_EDITAR = "comentario:editar"
    COMENTARIO_EXCLUIR = "comentario:excluir"
    COMENTARIO_VISUALIZAR = "comentario:visualizar"

    CURSO_CRIAR = "curso:criar"
    CURSO_EDITAR = "curso:editar"
    CURSO_EXCLUIR = "curso:excluir"
    CURSO_INSCREVER = "curso:inscrever"
    CURSO_INSCREVER_OUTROS = "curso:inscrever_outros"

    USUARIO_CRIAR = "usuario:criar"
    USUARIO_EDITAR = "usuario:editar"
    USUARIO_EXCLUIR = "usuario:excluir"
    USUARIO_LISTAR = "usuario:listar"

    RELATORIO_VISUALIZAR = "relatorio:visualizar"
    DASHBOARD_VISUALIZAR = "dashboard:visualizar"

    CREDENCIAMENTO_APROVAR = "credenciamento:aprovar"
    CREDENCIAMENTO_LISTAR = "credenciamento:listar"

    SANDBOX_TESTAR = "sandbox:testar"

    TRILHA_CRIAR = "trilha:criar"
    TRILHA_EDITAR = "trilha:editar"
    TRILHA_EXCLUIR = "trilha:excluir"
    TRILHA_INSCREVER = "trilha:inscrever"
    TRILHA_VER_PROGRESSO = "trilha:ver_progresso"

    CONTEUDO_CRIAR = "conteudo:criar"
    CONTEUDO_EDITAR = "conteudo:editar"
    CONTEUDO_EXCLUIR = "conteudo:excluir"
    CONTEUDO_VISUALIZAR = "conteudo:visualizar"

    MATERIAL_GERENCIAR = "material:gerenciar"

    ENTREGA_CRIAR = "entrega:criar"
    ENTREGA_VISUALIZAR = "entrega:visualizar"
    ENTREGA_CORRIGIR = "entrega:corrigir"

    SCORM_GERENCIAR = "scorm:gerenciar"
    SCORM_VISUALIZAR = "scorm:visualizar"

    AULA_PROCESSAR_GRAVACAO = "aula:processar_gravacao"
    AULA_VER_PRESENCA = "aula:ver_presenca"

    PERFIL_ATRIBUIR = "perfil:atribuir"
    PERFIL_CRIAR = "perfil:criar"
    PERFIL_EDITAR = "perfil:editar"
    PERFIL_EXCLUIR = "perfil:excluir"

    CURSO_MODULO_CRIAR = "curso:modulo_criar"
    CURSO_MODULO_EDITAR = "curso:modulo_editar"
    CURSO_MODULO_EXCLUIR = "curso:modulo_excluir"
    CURSO_UNIDADE_CRIAR = "curso:unidade_criar"
    CURSO_UNIDADE_EDITAR = "curso:unidade_editar"
    CURSO_UNIDADE_EXCLUIR = "curso:unidade_excluir"
    CURSO_AULA_CRIAR = "curso:aula_criar"
    CURSO_AULA_EDITAR = "curso:aula_editar"
    CURSO_AULA_EXCLUIR = "curso:aula_excluir"
    CURSO_VER_INSCRICOES = "curso:ver_inscricoes"
    CURSO_PROGRESSO_GERENCIAR = "curso:progresso_gerenciar"

    CERTIFICADO_CRIAR = "certificado:criar"
    CERTIFICADO_MODELO_CRIAR = "certificado:modelo_criar"
    CERTIFICADO_VISUALIZAR = "certificado:visualizar"

    DASHBOARD_RESUMO = "dashboard:resumo"
    DASHBOARD_METRICAS = "dashboard:metricas"
    DASHBOARD_LOGS = "dashboard:logs"
    DASHBOARD_STATS = "dashboard:stats"
    DASHBOARD_KPIS = "dashboard:kpis"
    DASHBOARD_GRAFICOS = "dashboard:graficos"
    DASHBOARD_RELATORIOS = "dashboard:relatorios"
    AUDITORIA_VISUALIZAR = "auditoria:visualizar"
    # Issue #125: le o resumo de uso dos tours de ajuda. So os dois perfis
    # de administracao, como a issue pede.
    AJUDA_METRICAS = "ajuda:metricas"
    DASHBOARD_METRICAS_USUARIO = "dashboard:metricas_usuario"

    GAMIFICACAO_GERENCIAR = "gamificacao:gerenciar"
    GAMIFICACAO_VISUALIZAR = "gamificacao:visualizar"
    GAMIFICACAO_CRIAR = "gamificacao:criar"
    GAMIFICACAO_EDITAR = "gamificacao:editar"
    GAMIFICACAO_LISTAR = "gamificacao:listar"

    SESSAO_CRIAR = "sessao:criar"
    SESSAO_EDITAR = "sessao:editar"
    SESSAO_EXCLUIR = "sessao:excluir"
    SESSAO_VISUALIZAR = "sessao:visualizar"
    SESSAO_GERENCIAR_PRESENCA = "sessao:gerenciar_presenca"
    SESSAO_VER_PRESENCA = "sessao:ver_presenca"

    FORUM_CRIAR = "forum:criar"
    FORUM_EDITAR = "forum:editar"
    FORUM_EXCLUIR = "forum:excluir"
    FORUM_VISUALIZAR = "forum:visualizar"
    FORUM_MODERAR = "forum:moderar"

    CHAT_ENVIAR = "chat:enviar"
    CHAT_VISUALIZAR = "chat:visualizar"
    CHAT_MODERAR = "chat:moderar"


# Mapeamento de perfil → permissões (baseado na lógica de produto)
PERFIL_PERMISSOES = {
    "administrador_geral": [
        # Todas as permissões
        Permissoes.AJUDA_METRICAS,
        Permissoes.AVALIACAO_CRIAR,
        Permissoes.AVALIACAO_RESPONDER,
        Permissoes.AVALIACAO_EDITAR,
        Permissoes.AVALIACAO_EXCLUIR,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.AVALIACAO_AVALIAR,
        Permissoes.COMENTARIO_CRIAR,
        Permissoes.COMENTARIO_EDITAR,
        Permissoes.COMENTARIO_EXCLUIR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.CURSO_CRIAR,
        Permissoes.CURSO_EDITAR,
        Permissoes.CURSO_EXCLUIR,
        Permissoes.CURSO_INSCREVER,
        Permissoes.CURSO_INSCREVER_OUTROS,
        Permissoes.USUARIO_CRIAR,
        Permissoes.USUARIO_EDITAR,
        Permissoes.USUARIO_EXCLUIR,
        Permissoes.USUARIO_LISTAR,
        Permissoes.RELATORIO_VISUALIZAR,
        Permissoes.DASHBOARD_VISUALIZAR,
        Permissoes.CREDENCIAMENTO_APROVAR,
        Permissoes.CREDENCIAMENTO_LISTAR,
        Permissoes.SANDBOX_TESTAR,
        Permissoes.TRILHA_CRIAR,
        Permissoes.TRILHA_EDITAR,
        Permissoes.TRILHA_EXCLUIR,
        Permissoes.TRILHA_INSCREVER,
        Permissoes.TRILHA_VER_PROGRESSO,
        Permissoes.CONTEUDO_CRIAR,
        Permissoes.CONTEUDO_EDITAR,
        Permissoes.CONTEUDO_EXCLUIR,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.MATERIAL_GERENCIAR,
        Permissoes.ENTREGA_CRIAR,
        Permissoes.ENTREGA_VISUALIZAR,
        Permissoes.ENTREGA_CORRIGIR,
        Permissoes.SCORM_GERENCIAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.AULA_PROCESSAR_GRAVACAO,
        Permissoes.AULA_VER_PRESENCA,
        Permissoes.PERFIL_ATRIBUIR,
        Permissoes.PERFIL_CRIAR,
        Permissoes.PERFIL_EDITAR,
        Permissoes.PERFIL_EXCLUIR,
        Permissoes.CURSO_MODULO_CRIAR,
        Permissoes.CURSO_MODULO_EDITAR,
        Permissoes.CURSO_MODULO_EXCLUIR,
        Permissoes.CURSO_UNIDADE_CRIAR,
        Permissoes.CURSO_UNIDADE_EDITAR,
        Permissoes.CURSO_UNIDADE_EXCLUIR,
        Permissoes.CURSO_AULA_CRIAR,
        Permissoes.CURSO_AULA_EDITAR,
        Permissoes.CURSO_AULA_EXCLUIR,
        Permissoes.CURSO_VER_INSCRICOES,
        Permissoes.CURSO_PROGRESSO_GERENCIAR,
        Permissoes.CERTIFICADO_CRIAR,
        Permissoes.CERTIFICADO_MODELO_CRIAR,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.DASHBOARD_LOGS,
        Permissoes.DASHBOARD_METRICAS_USUARIO,
        Permissoes.DASHBOARD_RESUMO,
        Permissoes.DASHBOARD_METRICAS,
        Permissoes.DASHBOARD_STATS,
        Permissoes.DASHBOARD_KPIS,
        Permissoes.DASHBOARD_GRAFICOS,
        Permissoes.DASHBOARD_RELATORIOS,
        Permissoes.AUDITORIA_VISUALIZAR,
        Permissoes.GAMIFICACAO_GERENCIAR,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.GAMIFICACAO_CRIAR,
        Permissoes.GAMIFICACAO_EDITAR,
        Permissoes.GAMIFICACAO_LISTAR,
        Permissoes.SESSAO_CRIAR,
        Permissoes.SESSAO_EDITAR,
        Permissoes.SESSAO_EXCLUIR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_GERENCIAR_PRESENCA,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_CRIAR,
        Permissoes.FORUM_EDITAR,
        Permissoes.FORUM_EXCLUIR,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.FORUM_MODERAR,
        Permissoes.CHAT_ENVIAR,
        Permissoes.CHAT_MODERAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
    "administrador": [
        Permissoes.AJUDA_METRICAS,  # issue #125
        # Todas exceto auditoria (mesmo de admin_geral por enquanto)
        Permissoes.AVALIACAO_CRIAR,
        Permissoes.AVALIACAO_RESPONDER,
        Permissoes.AVALIACAO_EDITAR,
        Permissoes.AVALIACAO_EXCLUIR,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.AVALIACAO_AVALIAR,
        Permissoes.COMENTARIO_CRIAR,
        Permissoes.COMENTARIO_EDITAR,
        Permissoes.COMENTARIO_EXCLUIR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.CURSO_CRIAR,
        Permissoes.CURSO_EDITAR,
        Permissoes.CURSO_EXCLUIR,
        Permissoes.CURSO_INSCREVER,
        Permissoes.CURSO_INSCREVER_OUTROS,
        Permissoes.USUARIO_CRIAR,
        Permissoes.USUARIO_EDITAR,
        Permissoes.USUARIO_EXCLUIR,
        Permissoes.USUARIO_LISTAR,
        Permissoes.RELATORIO_VISUALIZAR,
        Permissoes.DASHBOARD_VISUALIZAR,
        Permissoes.CREDENCIAMENTO_APROVAR,
        Permissoes.CREDENCIAMENTO_LISTAR,
        Permissoes.SANDBOX_TESTAR,
        Permissoes.TRILHA_CRIAR,
        Permissoes.TRILHA_EDITAR,
        Permissoes.TRILHA_EXCLUIR,
        Permissoes.TRILHA_INSCREVER,
        Permissoes.TRILHA_VER_PROGRESSO,
        Permissoes.CONTEUDO_CRIAR,
        Permissoes.CONTEUDO_EDITAR,
        Permissoes.CONTEUDO_EXCLUIR,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.MATERIAL_GERENCIAR,
        Permissoes.ENTREGA_CRIAR,
        Permissoes.ENTREGA_VISUALIZAR,
        Permissoes.ENTREGA_CORRIGIR,
        Permissoes.SCORM_GERENCIAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.AULA_PROCESSAR_GRAVACAO,
        Permissoes.AULA_VER_PRESENCA,
        Permissoes.PERFIL_ATRIBUIR,
        Permissoes.PERFIL_CRIAR,
        Permissoes.PERFIL_EDITAR,
        Permissoes.PERFIL_EXCLUIR,
        Permissoes.CURSO_MODULO_CRIAR,
        Permissoes.CURSO_MODULO_EDITAR,
        Permissoes.CURSO_MODULO_EXCLUIR,
        Permissoes.CURSO_UNIDADE_CRIAR,
        Permissoes.CURSO_UNIDADE_EDITAR,
        Permissoes.CURSO_UNIDADE_EXCLUIR,
        Permissoes.CURSO_AULA_CRIAR,
        Permissoes.CURSO_AULA_EDITAR,
        Permissoes.CURSO_AULA_EXCLUIR,
        Permissoes.CURSO_VER_INSCRICOES,
        Permissoes.CURSO_PROGRESSO_GERENCIAR,
        Permissoes.CERTIFICADO_CRIAR,
        Permissoes.CERTIFICADO_MODELO_CRIAR,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.DASHBOARD_LOGS,
        Permissoes.DASHBOARD_METRICAS_USUARIO,
        Permissoes.DASHBOARD_RESUMO,
        Permissoes.DASHBOARD_METRICAS,
        Permissoes.DASHBOARD_STATS,
        Permissoes.GAMIFICACAO_GERENCIAR,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.GAMIFICACAO_CRIAR,
        Permissoes.GAMIFICACAO_EDITAR,
        Permissoes.GAMIFICACAO_LISTAR,
        Permissoes.SESSAO_CRIAR,
        Permissoes.SESSAO_EDITAR,
        Permissoes.SESSAO_EXCLUIR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_GERENCIAR_PRESENCA,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_CRIAR,
        Permissoes.FORUM_EDITAR,
        Permissoes.FORUM_EXCLUIR,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.FORUM_MODERAR,
        Permissoes.CHAT_ENVIAR,
        Permissoes.CHAT_MODERAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
    "instrutor": [
        # Pode criar/editar avaliações e comentários, cursos, sandbox
        Permissoes.AVALIACAO_CRIAR,
        Permissoes.AVALIACAO_RESPONDER,
        Permissoes.AVALIACAO_EDITAR,
        Permissoes.AVALIACAO_EXCLUIR,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.AVALIACAO_AVALIAR,
        Permissoes.CREDENCIAMENTO_APROVAR,
        Permissoes.CREDENCIAMENTO_LISTAR,
        Permissoes.COMENTARIO_CRIAR,
        Permissoes.COMENTARIO_EDITAR,
        Permissoes.COMENTARIO_EXCLUIR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.CURSO_CRIAR,
        Permissoes.CURSO_EDITAR,
        Permissoes.CURSO_EXCLUIR,
        Permissoes.CURSO_INSCREVER,
        Permissoes.SANDBOX_TESTAR,
        Permissoes.TRILHA_CRIAR,
        Permissoes.TRILHA_EDITAR,
        Permissoes.TRILHA_EXCLUIR,
        Permissoes.TRILHA_INSCREVER,
        Permissoes.TRILHA_VER_PROGRESSO,
        Permissoes.CONTEUDO_CRIAR,
        Permissoes.CONTEUDO_EDITAR,
        Permissoes.CONTEUDO_EXCLUIR,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.MATERIAL_GERENCIAR,
        Permissoes.ENTREGA_VISUALIZAR,
        Permissoes.ENTREGA_CORRIGIR,
        Permissoes.SCORM_GERENCIAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.AULA_PROCESSAR_GRAVACAO,
        Permissoes.AULA_VER_PRESENCA,
        Permissoes.CURSO_MODULO_CRIAR,
        Permissoes.CURSO_MODULO_EDITAR,
        Permissoes.CURSO_MODULO_EXCLUIR,
        Permissoes.CURSO_UNIDADE_CRIAR,
        Permissoes.CURSO_UNIDADE_EDITAR,
        Permissoes.CURSO_UNIDADE_EXCLUIR,
        Permissoes.CURSO_AULA_CRIAR,
        Permissoes.CURSO_AULA_EDITAR,
        Permissoes.CURSO_AULA_EXCLUIR,
        Permissoes.CURSO_VER_INSCRICOES,
        Permissoes.CURSO_PROGRESSO_GERENCIAR,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.DASHBOARD_METRICAS_USUARIO,
        Permissoes.DASHBOARD_RESUMO,
        Permissoes.DASHBOARD_STATS,
        Permissoes.DASHBOARD_METRICAS,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.GAMIFICACAO_LISTAR,
        Permissoes.SESSAO_CRIAR,
        Permissoes.SESSAO_EDITAR,
        Permissoes.SESSAO_EXCLUIR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_GERENCIAR_PRESENCA,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_CRIAR,
        Permissoes.FORUM_EDITAR,
        Permissoes.FORUM_EXCLUIR,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.FORUM_MODERAR,
        Permissoes.CHAT_ENVIAR,
        Permissoes.CHAT_MODERAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
    "auditor": [
        # Apenas visualização (relatórios, dashboards, avaliações, comentários, conteúdos)
        Permissoes.RELATORIO_VISUALIZAR,
        Permissoes.DASHBOARD_VISUALIZAR,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.GAMIFICACAO_LISTAR,
        Permissoes.DASHBOARD_RESUMO,
        Permissoes.DASHBOARD_METRICAS,
        Permissoes.DASHBOARD_LOGS,
        Permissoes.DASHBOARD_STATS,
        Permissoes.AUDITORIA_VISUALIZAR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
    "gestor": [
        # Criar usuários (subordinados), inscrever outros, visualizar (mas não criar avaliações/comentários)
        Permissoes.USUARIO_CRIAR,
        Permissoes.USUARIO_LISTAR,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.GAMIFICACAO_LISTAR,
        Permissoes.DASHBOARD_RESUMO,
        Permissoes.DASHBOARD_METRICAS,
        Permissoes.DASHBOARD_STATS,
        Permissoes.DASHBOARD_KPIS,
        Permissoes.DASHBOARD_GRAFICOS,
        Permissoes.DASHBOARD_RELATORIOS,
        Permissoes.CURSO_VER_INSCRICOES,
        # Issue #112 (#137): o gestor inscreve e cancela inscricao de outra
        # pessoa pela rota antiga; sem `curso:inscrever` a dependencia da rota
        # negava antes de olhar `inscrever_outros`.
        Permissoes.CURSO_INSCREVER,
        Permissoes.CURSO_INSCREVER_OUTROS,
        Permissoes.RELATORIO_VISUALIZAR,
        Permissoes.DASHBOARD_VISUALIZAR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.TRILHA_INSCREVER,
        Permissoes.TRILHA_VER_PROGRESSO,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.ENTREGA_VISUALIZAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_CRIAR,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.CHAT_ENVIAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
    "participante": [
        # Apenas inscrever em cursos, responder avaliações, visualizar
        Permissoes.CURSO_INSCREVER,
        Permissoes.CERTIFICADO_VISUALIZAR,
        Permissoes.GAMIFICACAO_VISUALIZAR,
        Permissoes.AVALIACAO_RESPONDER,
        Permissoes.AVALIACAO_VISUALIZAR,
        Permissoes.COMENTARIO_VISUALIZAR,
        Permissoes.TRILHA_INSCREVER,
        Permissoes.TRILHA_VER_PROGRESSO,
        Permissoes.CONTEUDO_VISUALIZAR,
        Permissoes.ENTREGA_CRIAR,
        Permissoes.ENTREGA_VISUALIZAR,
        Permissoes.SCORM_VISUALIZAR,
        Permissoes.SESSAO_VISUALIZAR,
        Permissoes.SESSAO_VER_PRESENCA,
        Permissoes.FORUM_CRIAR,
        # forum:editar/excluir so valem sobre o proprio topico/resposta (issue 50) --
        # a checagem de autoria (ou forum:moderar) e feita na rota, nao aqui.
        Permissoes.FORUM_EDITAR,
        Permissoes.FORUM_EXCLUIR,
        Permissoes.FORUM_VISUALIZAR,
        Permissoes.CHAT_ENVIAR,
        Permissoes.CHAT_VISUALIZAR,
    ],
}


def get_user_permissions(perfil_nome: str) -> list[str]:
    """
    Retorna a lista de permissões para um perfil específico
    conforme a lógica de produto definida
    """
    return PERFIL_PERMISSOES.get(perfil_nome, [])


def has_permission(perfil_nome: str, permissao: str) -> bool:
    """
    Verifica se um perfil tem uma permissão específica
    """
    permissoes = get_user_permissions(perfil_nome)
    return permissao in permissoes


def can_create_avaliacao(perfil_nome: str) -> bool:
    """Verifica se perfil pode criar avaliações (regra: gestor NÃO pode)"""
    return has_permission(perfil_nome, Permissoes.AVALIACAO_CRIAR)


def can_create_comentario(perfil_nome: str) -> bool:
    """Verifica se perfil pode criar comentários (regra: gestor NÃO pode)"""
    return has_permission(perfil_nome, Permissoes.COMENTARIO_CRIAR)


def can_use_sandbox(perfil_nome: str) -> bool:
    """Verifica se perfil pode usar sandbox (regra: apenas instrutor)"""
    return has_permission(perfil_nome, Permissoes.SANDBOX_TESTAR)


# Hierarquia de criacao/atribuicao de usuarios por perfil (issue #116).
# Quem executa -> lista de perfis que pode criar e atribuir.
CRIACAO_PERMITIDA: dict[str, list[str]] = {
    "administrador_geral": [
        "administrador_geral",
        "administrador",
        "gestor",
        "instrutor",
        "auditor",
        "participante",
    ],
    "administrador": ["administrador", "gestor", "instrutor", "participante"],
    "gestor": ["instrutor", "participante"],
}


def can_create_perfil(criador_perfil: str, alvo_perfil: str) -> bool:
    """Valida se um perfil pode criar/atribuir outro perfil (issue #116).

    - administrador_geral -> todos os perfis
    - administrador -> administrador, gestor, instrutor e participante (nao auditor)
    - gestor -> instrutor e participante
    - instrutor, auditor e participante -> ninguem

    A mesma matriz serve para criar usuario (#116) e para trocar o perfil de
    alguem existente (#117).
    """
    return alvo_perfil in CRIACAO_PERMITIDA.get(criador_perfil, [])
