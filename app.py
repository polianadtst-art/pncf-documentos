# ============================================================================
# ARQUIVO: app.py (Versão 5.0 PNCF — Anexo Rápido, Análise em Lote & Relatório de Pendências)
# O QUE ESTE ARQUIVO FAZ:
#   Sistema web ágil, leve e intuitivo para Cadastro, Conferência Documental,
#   Montagem de Projeto Técnico por Cultura × Área Utilizada, Geo/CAR e PDFs
#   do Programa Nacional de Crédito Fundiário (PNCF / Terra Brasil — MDA 2026).
#   NOVIDADES V4.0:
#   - Painel explícito de Documentos Vencidos e/ou Reprovados na Aba 1 e Aba 2
#     (mostrando Grupo, Documento, Arquivo, Validade/Motivo) + filtro rápido
#     "🚨 Somente Vencidos / Reprovados" + contadores 🔴/❌ nos botões de grupo.
#   - CPF do Cônjuge (Beneficiário e Vendedor) visíveis na tela principal de
#     Cadastro, validados, extraídos pela IA e impressos nos PDFs oficiais.
#   - Configuração inicial corrigida: dossiê novo começa limpo (sem valores
#     fictícios de área, terra, SIB ou cultura), formulários com chaves dinâmicas
#     (sem dados presos ao trocar de dossiê) e Unidade Padrão configurável.
# ============================================================================

import hashlib
import hmac
import io
import json
import re
import secrets
import time
import unicodedata
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from sqlalchemy import create_engine, text

from config import (
    ADMIN_MASTER_EMAILS,
    AGENTES_FINANCEIROS_PNCF,
    CATALOGO_DOCS_PNCF,
    CONFIG_SISTEMA_PADRAO,
    EMPRESA,
    ESTADOS_CIVIS,
    ETAPAS_TRAMITACAO_PNCF,
    GRUPOS_DOCS_PNCF,
    LINHAS_PNCF_2026,
    PARAMETROS_PNCF_2026,
    PERFIS_AUTORIZACAO,
    SEDES_REGULARIZE,
    STATUS_DOSSIE_OPCOES,
)
from doc_analyzer import (
    analisar_documento_pncf_gemini_rapido,
    analisar_lote_documentos_pncf_gemini,
    avaliar_enquadramento_pncf,
    gerar_excel_relatorio_pendencias,
    gerar_justificativa_projeto_tecnico_ia,
    gerar_mensagem_whatsapp_pendencias_pncf,
    gerar_mensagem_whatsapp_representante_abs,
    gerar_parecer_consolidado_pncf_ia,
    identificar_documento_pncf,
    mapear_plano_correcao_abs,
    montar_relatorio_pendencias,
    preparar_arquivo_para_upload,
    verificar_validade_documento,
)
from geo_tools import (
    buscar_coordenada_local_online,
    calcular_metricas_gleba_geo,
    extrair_geometria_desenho_folium,
    gerar_excel_vertices_utm,
    gerar_kml_completo,
    gerar_kmz_google_earth,
    gerar_shapefile_zip_sirgas2000,
    importar_todas_camadas_car_zip,
    montar_html_mapa_satelite_avancado,
    resolver_centro_inicial_mapa,
    validar_glebas_sicor,
)
from pdf_generator import (
    DOCS_PDF_DISPONIVEIS,
    fmt_doc,
    fmt_moeda,
    gerar_pdf_pncf_bytes,
    parse_moeda_br,
)
from projeto_tecnico import (
    CATALOGO_CULTURAS_PNCF,
    calcular_projeto_tecnico,
    criar_item_cultura_padrao,
    gerar_excel_projeto_tecnico,
    sugerir_sib_automatico,
)

try:
    import folium
    from folium.plugins import Draw as FoliumDraw, MeasureControl as FoliumMeasure
    from streamlit_folium import st_folium
    TEM_FOLIUM_INTERATIVO = True
except Exception:
    TEM_FOLIUM_INTERATIVO = False

FUSO_BRASILIA = timezone(timedelta(hours=-3))

# ============================================================================
# 1. CONFIGURAÇÃO DA PÁGINA E IDENTIDADE VISUAL REGULARIZE
# ============================================================================
st.set_page_config(
    page_title=f"Sistema PNCF | {EMPRESA['nome_fantasia']}",
    page_icon="🌱",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        padding-top: 3.6rem !important;
        padding-bottom: 2.5rem !important;
        overflow: visible !important;
    }
    div[data-testid="stMainBlockContainer"] > div,
    div[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"],
    div[data-testid="stMainBlockContainer"] > div > div[data-testid="stVerticalBlock"] {
        overflow: visible !important;
    }
    div[data-testid="stVerticalBlock"] > div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-btn_nav_"]),
    div[data-testid="stVerticalBlock"] > div[data-testid="stLayoutWrapper"]:has(div[class*="st-key-btn_nav_"]) {
        position: sticky !important;
        top: 3.4rem !important;
        z-index: 999 !important;
        background-color: #FFFFFF !important;
        padding: 0.42rem 0.25rem 0.52rem 0.25rem !important;
        margin-bottom: 0.7rem !important;
        border-bottom: 2px solid #CBD5E1 !important;
        box-shadow: 0 4px 10px -4px rgba(15, 23, 42, 0.14) !important;
    }
    div[class*="st-key-btn_nav_"] button {
        border-radius: 9px !important;
        padding: 0.40rem 0.18rem !important;
        min-height: 2.45rem !important;
        font-size: 0.80rem !important;
        font-weight: 600 !important;
        white-space: nowrap !important;
    }
    div[class*="st-key-btn_nav_"] button[kind="secondary"] {
        background-color: #F8FAFC !important;
        border: 1px solid #CBD5E1 !important;
        color: #1E293B !important;
    }
    div[class*="st-key-btn_nav_"] button[kind="secondary"]:hover {
        background-color: #F0FDF4 !important;
        border-color: #166534 !important;
        color: #166534 !important;
    }
    div[class*="st-key-btn_nav_"] button[kind="primary"] {
        background-color: #166534 !important;
        border: 1px solid #14532D !important;
        color: #FFFFFF !important;
        box-shadow: 0 2px 6px rgba(22, 101, 52, 0.28) !important;
    }
    div[class*="st-key-btn_nav_"] button[kind="primary"] p {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================================
# 2. CONEXÃO POSTGRESQL (SUPABASE) — INICIALIZAÇÃO 1 ÚNICA VEZ (@cache_resource)
# ============================================================================
def gerar_hash_senha(senha_plana):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha_plana.encode("utf-8"), salt.encode("utf-8"), 150000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verificar_senha_hash(senha_plana, hash_salvo):
    try:
        partes = str(hash_salvo or "").split("$")
        if len(partes) != 3 or partes[0] != "pbkdf2_sha256":
            return False
        _, salt, hexdig = partes
        dk = hashlib.pbkdf2_hmac("sha256", senha_plana.encode("utf-8"), salt.encode("utf-8"), 150000)
        return hmac.compare_digest(dk.hex(), hexdig)
    except Exception:
        return False


@st.cache_resource(show_spinner="Conectando ao banco de dados...")
def conectar_banco():
    if "DATABASE_URL" not in st.secrets:
        st.error(
            "❌ Configuração pendente: 'DATABASE_URL' não foi encontrada nos Secrets do Streamlit.\n\n"
            "Acesse **Manage app -> Settings -> Secrets** e cole a mesma `DATABASE_URL` do Supabase "
            "utilizada no Sistema Carta Proposta."
        )
        st.stop()

    url = str(st.secrets["DATABASE_URL"]).strip()
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    eng = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)

    with eng.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pncf_usuarios (
                email VARCHAR(180) PRIMARY KEY,
                nome VARCHAR(180) NOT NULL DEFAULT '',
                senha_hash VARCHAR(255) NOT NULL,
                perfil VARCHAR(40) NOT NULL DEFAULT 'ATENDENTE',
                sede_unidade VARCHAR(80) NOT NULL DEFAULT 'POÇOS DE CALDAS (MG)',
                ativo BOOLEAN NOT NULL DEFAULT TRUE,
                permissoes JSONB NOT NULL DEFAULT '{}'::jsonb,
                criado_por VARCHAR(180) DEFAULT 'sistema',
                criado_em TIMESTAMP DEFAULT NOW(),
                ultimo_acesso TIMESTAMP
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pncf_configuracoes (
                chave VARCHAR(100) PRIMARY KEY,
                valor JSONB NOT NULL DEFAULT '{}'::jsonb,
                atualizado_por VARCHAR(180) DEFAULT 'sistema',
                atualizado_em TIMESTAMP DEFAULT NOW()
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pncf_auditoria (
                id SERIAL PRIMARY KEY,
                data_hora TIMESTAMP DEFAULT NOW(),
                usuario_email VARCHAR(180) NOT NULL,
                acao VARCHAR(120) NOT NULL,
                detalhes TEXT DEFAULT ''
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pncf_dossies (
                id SERIAL PRIMARY KEY,
                sede_regularize VARCHAR(80) NOT NULL DEFAULT 'POÇOS DE CALDAS (MG)',
                linha_pncf VARCHAR(60) NOT NULL DEFAULT 'PNCF Mais',
                etapa_tramitacao VARCHAR(120) NOT NULL DEFAULT '01. Pré-Enquadramento & Triagem Inicial',
                status_dossie VARCHAR(60) NOT NULL DEFAULT 'EM TRIAGEM',
                beneficiario_nome VARCHAR(200) NOT NULL DEFAULT '',
                beneficiario_cpf VARCHAR(30) NOT NULL DEFAULT '',
                imovel_nome VARCHAR(200) DEFAULT '',
                imovel_municipio VARCHAR(120) DEFAULT '',
                imovel_uf VARCHAR(10) DEFAULT 'MG',
                valor_total_financiado NUMERIC(15,2) DEFAULT 0,
                dados_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                glebas_kml JSONB NOT NULL DEFAULT '[]'::jsonb,
                camadas_car JSONB NOT NULL DEFAULT '[]'::jsonb,
                parecer_ia_consolidado JSONB NOT NULL DEFAULT '{}'::jsonb,
                criado_por VARCHAR(180) DEFAULT '',
                criado_em TIMESTAMP DEFAULT NOW(),
                atualizado_por VARCHAR(180) DEFAULT '',
                atualizado_em TIMESTAMP DEFAULT NOW()
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pncf_dossie_documentos (
                id SERIAL PRIMARY KEY,
                dossie_id INTEGER NOT NULL REFERENCES pncf_dossies(id) ON DELETE CASCADE,
                grupo VARCHAR(40) NOT NULL DEFAULT 'BENEFICIARIO',
                tipo_documento VARCHAR(200) NOT NULL,
                nome_arquivo VARCHAR(255) NOT NULL,
                mime_type VARCHAR(120) NOT NULL DEFAULT 'application/pdf',
                tamanho_bytes INTEGER NOT NULL DEFAULT 0,
                conteudo_bytes BYTEA NOT NULL,
                data_emissao DATE,
                data_validade DATE,
                status_analise VARCHAR(30) NOT NULL DEFAULT 'PENDENTE',
                analise_ia JSONB NOT NULL DEFAULT '{}'::jsonb,
                observacao TEXT DEFAULT '',
                enviado_por VARCHAR(180) DEFAULT '',
                enviado_em TIMESTAMP DEFAULT NOW()
            )
        """))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_pncf_docs_did ON pncf_dossie_documentos (dossie_id)"))

        senha_padrao = str(st.secrets.get("ADMIN_PASSWORD", "Regularize27pncf")).strip()
        email_master = ADMIN_MASTER_EMAILS[0].lower()
        row = conn.execute(text("SELECT email FROM pncf_usuarios WHERE email = :e"), {"e": email_master}).fetchone()
        if not row:
            conn.execute(
                text("""
                    INSERT INTO pncf_usuarios (email, nome, senha_hash, perfil, sede_unidade, ativo, permissoes, criado_por)
                    VALUES (:e, :n, :h, 'ADMIN', :sede, TRUE, CAST(:p AS JSONB), 'sistema')
                """),
                {
                    "e": email_master,
                    "n": "Admin Master Regularize",
                    "h": gerar_hash_senha(senha_padrao),
                    "sede": EMPRESA.get("sede_padrao", "POÇOS DE CALDAS (MG)"),
                    "p": json.dumps(PERFIS_AUTORIZACAO["ADMIN"]["permissoes"]),
                },
            )

    return eng


engine = conectar_banco()


# ============================================================================
# 3. SEGURANÇA, CACHE DE LEITURAS E LOGIN
# ============================================================================
def eh_admin_master(email):
    return str(email or "").strip().lower() in {e.lower() for e in ADMIN_MASTER_EMAILS}


def registrar_auditoria(acao, detalhes="", email_usuario=None):
    email = (email_usuario or st.session_state.get("usuario_email") or "sistema").strip().lower()
    try:
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO pncf_auditoria (usuario_email, acao, detalhes) VALUES (:e, :a, :d)"),
                {"e": email, "a": acao[:120], "d": str(detalhes or "")[:1500]},
            )
    except Exception:
        pass


@st.cache_data(ttl=180, show_spinner=False)
def carregar_configuracoes_sistema():
    emp = dict(EMPRESA)
    sys_cfg = dict(CONFIG_SISTEMA_PADRAO)
    params_pncf = dict(PARAMETROS_PNCF_2026)
    try:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT chave, valor FROM pncf_configuracoes")).fetchall()
        for ch, val in rows:
            if isinstance(val, str):
                val = json.loads(val)
            if ch == "empresa" and isinstance(val, dict):
                emp.update(val)
            elif ch == "sistema" and isinstance(val, dict):
                sys_cfg.update(val)
            elif ch == "parametros_pncf" and isinstance(val, dict):
                params_pncf.update(val)
    except Exception:
        pass
    return {"empresa": emp, "sistema": sys_cfg, "parametros_pncf": params_pncf}


def salvar_config_sistema(chave, valor_dict, acao_log):
    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO pncf_configuracoes (chave, valor, atualizado_por, atualizado_em)
                VALUES (:c, CAST(:v AS JSONB), :u, NOW())
                ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor, atualizado_por = EXCLUDED.atualizado_por, atualizado_em = NOW()
            """),
            {"c": chave, "v": json.dumps(valor_dict, ensure_ascii=False), "u": st.session_state.get("usuario_email", "sistema")},
        )
    carregar_configuracoes_sistema.clear()
    registrar_auditoria(acao_log, f"Chave: {chave}")


def verificar_login():
    if st.session_state.get("autenticado"):
        return

    st.markdown("### 🌱 Regularize Assessoria Rural — Sistema PNCF (v5.0)")
    st.caption("Programa Nacional de Crédito Fundiário (Terra Brasil — MDA 2026)")

    with st.form("form_login_pncf", enter_to_submit=True):
        email = st.text_input("E-mail de Acesso", placeholder="regularizesulmg@gmail.com")
        senha = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("🔐 Entrar no Sistema PNCF", type="primary")

    if entrar:
        em = email.strip().lower()
        pw = senha.strip()
        if not em or not pw:
            st.error("Informe e-mail e senha.")
            st.stop()

        sec_email = str(st.secrets.get("ADMIN_EMAIL", "")).strip().lower()
        sec_pass = str(st.secrets.get("ADMIN_PASSWORD", "")).strip()
        autenticado_ok = False
        user_info = None

        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT email, nome, senha_hash, perfil, sede_unidade, ativo, permissoes FROM pncf_usuarios WHERE LOWER(email) = :e"),
                {"e": em},
            ).fetchone()

        if row:
            if not row[5] and not eh_admin_master(em):
                st.error("Usuário desativado. Contate o Administrador.")
                st.stop()
            if verificar_senha_hash(pw, row[2]) or (sec_email and em == sec_email and pw == sec_pass):
                autenticado_ok = True
                perms = row[6] if isinstance(row[6], dict) else (json.loads(row[6]) if row[6] else {})
                user_info = {
                    "email": row[0],
                    "nome": row[1] or row[0],
                    "perfil": "ADMIN" if eh_admin_master(em) else row[3],
                    "sede_unidade": row[4] or EMPRESA.get("sede_padrao", "POÇOS DE CALDAS (MG)"),
                    "permissoes": PERFIS_AUTORIZACAO["ADMIN"]["permissoes"] if eh_admin_master(em) else perms,
                }
        elif sec_email and em == sec_email and pw == sec_pass:
            autenticado_ok = True
            user_info = {
                "email": em,
                "nome": "Administrador Regularize",
                "perfil": "ADMIN",
                "sede_unidade": EMPRESA.get("sede_padrao", "POÇOS DE CALDAS (MG)"),
                "permissoes": PERFIS_AUTORIZACAO["ADMIN"]["permissoes"],
            }

        if autenticado_ok and user_info:
            st.session_state["autenticado"] = True
            st.session_state["usuario_email"] = user_info["email"]
            st.session_state["usuario_nome"] = user_info["nome"]
            st.session_state["usuario_perfil"] = user_info["perfil"]
            st.session_state["usuario_sede"] = user_info["sede_unidade"]
            st.session_state["usuario_permissoes"] = user_info["permissoes"]
            try:
                with engine.begin() as conn:
                    conn.execute(text("UPDATE pncf_usuarios SET ultimo_acesso = NOW() WHERE LOWER(email) = :e"), {"e": em})
            except Exception:
                pass
            registrar_auditoria("LOGIN", f"Sede: {user_info['sede_unidade']}", em)
            st.rerun()
        else:
            st.error("E-mail ou senha incorretos.")

    st.stop()


verificar_login()

CFG = carregar_configuracoes_sistema()
EMPRESA_ATUAL = CFG["empresa"]
SISTEMA_ATUAL = CFG["sistema"]
PARAMS_PNCF_ATUAL = CFG["parametros_pncf"]
usuario_atual = st.session_state["usuario_email"]
eh_master = eh_admin_master(usuario_atual)
perms_atual = st.session_state.get("usuario_permissoes", {})


def tem_permissao(chave):
    if eh_master or st.session_state.get("usuario_perfil") == "ADMIN":
        return True
    return bool(perms_atual.get(chave, False))


def obter_chave_gemini():
    return str(st.secrets.get("GEMINI_API_KEY", "")).strip()


# ============================================================================
# 4. CRUD POSTGRESQL COM CACHE LEVE E CONFIGURAÇÃO INICIAL LIMPA
# ============================================================================
def buscar_cep_online(cep_texto):
    dig = re.sub(r"\D", "", str(cep_texto or ""))
    if len(dig) != 8:
        return None
    for url in (f"https://viacep.com.br/ws/{dig}/json/", f"https://brasilapi.com.br/api/cep/v1/{dig}"):
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if data and not data.get("erro"):
                return {
                    "logradouro": data.get("logradouro") or data.get("street") or "",
                    "bairro": data.get("bairro") or data.get("neighborhood") or "",
                    "cidade": data.get("localidade") or data.get("city") or "",
                    "uf": data.get("uf") or data.get("state") or "MG",
                }
        except Exception:
            continue
    return None


def validar_cpf_simples(valor):
    dig = re.sub(r"\D", "", str(valor or ""))
    if len(dig) != 11 or dig == dig[0] * 11:
        return False
    for pos in (9, 10):
        soma = sum(int(dig[i]) * ((pos + 1) - i) for i in range(pos))
        d_val = (soma * 10) % 11
        if d_val == 10:
            d_val = 0
        if d_val != int(dig[pos]):
            return False
    return True


def dossie_vazio():
    """Retorna um dossiê 100% limpo, sem valores fictícios pré-preenchidos."""
    sede_def = (
        st.session_state.get("usuario_sede")
        or EMPRESA_ATUAL.get("sede_padrao")
        or "POÇOS DE CALDAS (MG)"
    )
    if sede_def not in SEDES_REGULARIZE:
        sede_def = "POÇOS DE CALDAS (MG)"
    return {
        "id": None,
        "sede_regularize": sede_def,
        "linha_pncf": "PNCF Mais",
        "etapa_tramitacao": ETAPAS_TRAMITACAO_PNCF[0],
        "status_dossie": STATUS_DOSSIE_OPCOES[0],
        "agente_financeiro": AGENTES_FINANCEIROS_PNCF[0],
        # Beneficiário & Cônjuge (limpos)
        "beneficiario_nome": "",
        "beneficiario_cpf": "",
        "beneficiario_data_nasc": "",
        "beneficiario_emancipado": False,
        "beneficiario_estado_civil": "Solteiro(a)",
        "conjuge_nome": "",
        "conjuge_cpf": "",
        "beneficiario_telefone": "",
        "beneficiario_email": "",
        "beneficiario_cep": "",
        "beneficiario_endereco": "",
        "beneficiario_municipio": "",
        "beneficiario_uf": EMPRESA_ATUAL.get("uf_padrao", "MG"),
        # Elegibilidade PNCF (zerados — sem pré-aprovar nada automaticamente)
        "experiencia_rural_anos": 0.0,
        "escola_tecnica_ou_origem_familiar": False,
        "renda_bruta_anual": 0.0,
        "patrimonio_bruto": 0.0,
        "valor_casa_moradia": 0.0,
        "compra_entre_herdeiros": False,
        "valor_cota_heranca": 0.0,
        "possui_cadunico": False,
        "data_atualizacao_cadunico": "",
        "numero_caf_dap": "",
        "ja_foi_beneficiario_reforma_pncf": False,
        "possui_imovel_acima_fmp": False,
        "ocupa_cargo_publico_incompativel": False,
        "cnis_possui_auxilio_doenca": False,
        # Vendedor & Cônjuge Vendedor
        "vendedor_tipo": "Pessoa Física (PF)",
        "vendedor_nome": "",
        "vendedor_cpf_cnpj": "",
        "vendedor_conjuge": "",
        "vendedor_conjuge_cpf": "",
        "vendedor_municipio": "",
        "vendedor_telefone": "",
        # Imóvel Rural & Uso do Solo (zerados — sem 10 ha fictícios)
        "imovel_nome": "",
        "imovel_municipio": "",
        "imovel_uf": EMPRESA_ATUAL.get("uf_padrao", "MG"),
        "imovel_matricula": "",
        "imovel_cartorio": "",
        "imovel_area_ha": 0.0,
        "imovel_fmp_ha": 2.0,
        "uso_solo_rl_ha": 0.0,
        "uso_solo_app_ha": 0.0,
        "uso_solo_benfeitorias_ha": 0.0,
        "imovel_ccir": "",
        "imovel_cib_itr": "",
        "imovel_car": "",
        "imovel_origem_reforma_pncf": False,
        "beneficiario_unico_area_total": True,
        "sucessao_rural": False,
        # Projeto Técnico & Composição Financeira (zerados — sem café ou R$ 200 mil fictícios)
        "projeto_culturas": [],
        "projeto_sib_itens": [],
        "projeto_justificativa_ia": {},
        "custo_vida_familiar_anual": 18000.0,
        "outras_rendas_familiares_anuais": 0.0,
        "valor_sat_terra": 0.0,
        "valor_sib_investimentos": 0.0,
        "dispensa_sib_oficio_6_2025": False,
        "descricao_sib": "",
        "valor_despesas_acessorias": 0.0,
        "valor_ater_projeto": 0.0,
        "valor_ater_pat": 0.0,
        "prazo_anos": 25,
        "carencia_meses": 36,
        # ATER / CET / CMDRS / OS
        "ater_entidade": EMPRESA_ATUAL.get("nome_fantasia", "Regularize Assessoria Rural"),
        "ater_cet": EMPRESA_ATUAL.get("registro_cet", ""),
        "ater_tecnico": EMPRESA_ATUAL.get("responsavel_tecnico_padrao", ""),
        "ater_registro": EMPRESA_ATUAL.get("crea_cfta_padrao", ""),
        "ater_art_numero": "",
        "cmdrs_status": "Pendente",
        "protocolo_govbr": "",
        "valor_honorarios_particulares": 0.0,
        "forma_pagamento_os": "PIX / Transferência",
        "observacoes_os": "",
        "observacoes_internas": "",
        "glebas_kml": [],
        "camadas_car": [],
        "parecer_ia_consolidado": {},
    }


if "dossie_atual" not in st.session_state:
    st.session_state["dossie_atual"] = dossie_vazio()
if "_up_ver" not in st.session_state:
    st.session_state["_up_ver"] = 0
if "_form_ver" not in st.session_state:
    st.session_state["_form_ver"] = 0


def resetar_forms_visuais():
    st.session_state["_form_ver"] = int(st.session_state.get("_form_ver", 0)) + 1


@st.cache_data(ttl=120, show_spinner=False)
def listar_docs_meta_db(dossie_id):
    if not dossie_id:
        return []
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT id, dossie_id, grupo, tipo_documento, nome_arquivo, mime_type, tamanho_bytes,
                       data_emissao, data_validade, status_analise, analise_ia, observacao, enviado_por, enviado_em
                FROM pncf_dossie_documentos
                WHERE dossie_id = :did
                ORDER BY grupo, tipo_documento, id DESC
            """),
            {"did": int(dossie_id)},
        ).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r[0], "dossie_id": r[1], "grupo": r[2], "tipo_documento": r[3],
            "nome_arquivo": r[4], "mime_type": r[5], "tamanho_bytes": r[6],
            "data_emissao": r[7].isoformat() if r[7] else None,
            "data_validade": r[8].isoformat() if r[8] else None,
            "status_analise": r[9],
            "analise_ia": r[10] if isinstance(r[10], dict) else (json.loads(r[10]) if r[10] else {}),
            "observacao": r[11] or "",
            "enviado_por": r[12] or "",
            "enviado_em": r[13],
        })
    return out


def obter_doc_unico_bytes_db(doc_id):
    with engine.connect() as conn:
        r = conn.execute(
            text("""
                SELECT id, tipo_documento, nome_arquivo, mime_type, conteudo_bytes
                FROM pncf_dossie_documentos WHERE id = :id
            """),
            {"id": int(doc_id)},
        ).fetchone()
    if not r:
        return None
    b = r[4]
    return {
        "id": r[0], "tipo_documento": r[1], "nome_arquivo": r[2], "mime_type": r[3],
        "conteudo_bytes": b.tobytes() if isinstance(b, memoryview) else bytes(b),
    }


def listar_docs_bytes_por_ids(dossie_id, doc_ids=None):
    with engine.connect() as conn:
        if doc_ids:
            rows = conn.execute(
                text("""
                    SELECT id, grupo, tipo_documento, nome_arquivo, mime_type, conteudo_bytes,
                           data_emissao, data_validade, status_analise, observacao
                    FROM pncf_dossie_documentos
                    WHERE dossie_id = :did AND id = ANY(:ids)
                    ORDER BY id ASC
                """),
                {"did": int(dossie_id), "ids": [int(i) for i in doc_ids]},
            ).fetchall()
        else:
            rows = conn.execute(
                text("""
                    SELECT id, grupo, tipo_documento, nome_arquivo, mime_type, conteudo_bytes,
                           data_emissao, data_validade, status_analise, observacao
                    FROM pncf_dossie_documentos
                    WHERE dossie_id = :did
                    ORDER BY id ASC
                """),
                {"did": int(dossie_id)},
            ).fetchall()
    out = []
    for r in rows:
        b = r[5]
        out.append({
            "id": r[0], "grupo": r[1], "tipo_documento": r[2], "nome_arquivo": r[3],
            "mime_type": r[4], "conteudo_bytes": b.tobytes() if isinstance(b, memoryview) else bytes(b),
            "data_emissao": r[6].isoformat() if r[6] else None,
            "data_validade": r[7].isoformat() if r[7] else None,
            "status_analise": r[8], "observacao": r[9] or "",
        })
    return out


def listar_todos_docs_com_bytes_para_zip(dossie_id):
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT id, grupo, tipo_documento, nome_arquivo, mime_type, conteudo_bytes,
                       data_emissao, data_validade, status_analise
                FROM pncf_dossie_documentos WHERE dossie_id = :did
                ORDER BY grupo, tipo_documento, id DESC
            """),
            {"did": int(dossie_id)},
        ).fetchall()
    out = []
    for r in rows:
        b = r[5]
        out.append({
            "id": r[0], "grupo": r[1], "tipo_documento": r[2], "nome_arquivo": r[3],
            "mime_type": r[4], "conteudo_bytes": b.tobytes() if isinstance(b, memoryview) else bytes(b),
            "data_emissao": r[6].isoformat() if r[6] else None,
            "data_validade": r[7].isoformat() if r[7] else None,
            "status_analise": r[8],
        })
    return out


@st.cache_data(ttl=90, show_spinner=False)
def listar_historico_dossies_db():
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, sede_regularize, linha_pncf, beneficiario_nome, beneficiario_cpf,
                   imovel_nome, imovel_municipio, imovel_uf, valor_total_financiado,
                   etapa_tramitacao, status_dossie, atualizado_em, criado_por
            FROM pncf_dossies ORDER BY atualizado_em DESC, id DESC
        """)).fetchall()
    return [list(r) for r in rows]


def salvar_dossie_db(dossie, silencioso=False):
    if not tem_permissao("criar_editar_dossie"):
        if not silencioso:
            st.warning("Seu perfil é somente consulta.")
        return dossie.get("id")
    if not str(dossie.get("beneficiario_nome") or "").strip():
        if not silencioso:
            st.warning("Informe pelo menos o **Nome do Beneficiário** antes de salvar o dossiê.")
        return dossie.get("id")

    total_fin = (
        parse_moeda_br(dossie.get("valor_sat_terra"))
        + parse_moeda_br(dossie.get("valor_sib_investimentos"))
        + parse_moeda_br(dossie.get("valor_despesas_acessorias"))
        + parse_moeda_br(dossie.get("valor_ater_projeto"))
        + parse_moeda_br(dossie.get("valor_ater_pat"))
    )
    payload_dados = {k: v for k, v in dossie.items() if k not in ("glebas_kml", "camadas_car", "parecer_ia_consolidado", "id")}
    params = {
        "sede": dossie.get("sede_regularize") or "POÇOS DE CALDAS (MG)",
        "linha": dossie.get("linha_pncf") or "PNCF Mais",
        "etapa": dossie.get("etapa_tramitacao") or ETAPAS_TRAMITACAO_PNCF[0],
        "status": dossie.get("status_dossie") or STATUS_DOSSIE_OPCOES[0],
        "bnome": str(dossie.get("beneficiario_nome") or "").strip(),
        "bcpf": fmt_doc(dossie.get("beneficiario_cpf")),
        "inome": str(dossie.get("imovel_nome") or "").strip(),
        "imun": str(dossie.get("imovel_municipio") or "").strip(),
        "iuf": str(dossie.get("imovel_uf") or "MG").strip()[:2].upper(),
        "vtot": round(total_fin, 2),
        "djson": json.dumps(payload_dados, ensure_ascii=False, default=str),
        "glebas": json.dumps(dossie.get("glebas_kml") or [], ensure_ascii=False),
        "car": json.dumps(dossie.get("camadas_car") or [], ensure_ascii=False),
        "pia": json.dumps(dossie.get("parecer_ia_consolidado") or {}, ensure_ascii=False),
        "usr": usuario_atual,
    }
    with engine.begin() as conn:
        if dossie.get("id"):
            params["id"] = int(dossie["id"])
            conn.execute(
                text("""
                    UPDATE pncf_dossies SET
                        sede_regularize=:sede, linha_pncf=:linha, etapa_tramitacao=:etapa,
                        status_dossie=:status, beneficiario_nome=:bnome, beneficiario_cpf=:bcpf,
                        imovel_nome=:inome, imovel_municipio=:imun, imovel_uf=:iuf,
                        valor_total_financiado=:vtot, dados_json=CAST(:djson AS JSONB),
                        glebas_kml=CAST(:glebas AS JSONB), camadas_car=CAST(:car AS JSONB),
                        parecer_ia_consolidado=CAST(:pia AS JSONB),
                        atualizado_por=:usr, atualizado_em=NOW()
                    WHERE id=:id
                """),
                params,
            )
            did = params["id"]
        else:
            row = conn.execute(
                text("""
                    INSERT INTO pncf_dossies (
                        sede_regularize, linha_pncf, etapa_tramitacao, status_dossie,
                        beneficiario_nome, beneficiario_cpf, imovel_nome, imovel_municipio, imovel_uf,
                        valor_total_financiado, dados_json, glebas_kml, camadas_car, parecer_ia_consolidado,
                        criado_por, atualizado_por
                    ) VALUES (
                        :sede, :linha, :etapa, :status, :bnome, :bcpf, :inome, :imun, :iuf,
                        :vtot, CAST(:djson AS JSONB), CAST(:glebas AS JSONB), CAST(:car AS JSONB),
                        CAST(:pia AS JSONB), :usr, :usr
                    ) RETURNING id
                """),
                params,
            ).fetchone()
            did = int(row[0])
            dossie["id"] = did
            registrar_auditoria("CRIAR_DOSSIE_PNCF", f"ID {did} — {params['bnome']}")

    listar_historico_dossies_db.clear()
    st.session_state["ultimo_salvamento"] = datetime.now(FUSO_BRASILIA).strftime("%H:%M:%S")
    if not silencioso:
        st.toast(f"💾 Dossiê #{did} salvo!", icon="✅")
    return did


def carregar_dossie_db(dossie_id):
    with engine.connect() as conn:
        row = conn.execute(
            text("""
                SELECT id, sede_regularize, linha_pncf, etapa_tramitacao, status_dossie,
                       beneficiario_nome, beneficiario_cpf, imovel_nome, imovel_municipio, imovel_uf,
                       dados_json, glebas_kml, camadas_car, parecer_ia_consolidado
                FROM pncf_dossies WHERE id = :id
            """),
            {"id": int(dossie_id)},
        ).fetchone()
    if not row:
        return None
    d_out = dossie_vazio()
    extra = row[10] if isinstance(row[10], dict) else (json.loads(row[10]) if row[10] else {})
    d_out.update(extra)
    d_out["id"] = row[0]
    d_out["sede_regularize"] = row[1]
    d_out["linha_pncf"] = row[2]
    d_out["etapa_tramitacao"] = row[3]
    d_out["status_dossie"] = row[4]
    d_out["beneficiario_nome"] = row[5]
    d_out["beneficiario_cpf"] = row[6]
    d_out["imovel_nome"] = row[7]
    d_out["imovel_municipio"] = row[8]
    d_out["imovel_uf"] = row[9]
    d_out["glebas_kml"] = row[11] if isinstance(row[11], list) else (json.loads(row[11]) if row[11] else [])
    d_out["camadas_car"] = row[12] if isinstance(row[12], list) else (json.loads(row[12]) if row[12] else [])
    d_out["parecer_ia_consolidado"] = row[13] if isinstance(row[13], dict) else (json.loads(row[13]) if row[13] else {})
    return d_out


def inserir_doc_dossie_db(dossie_id, grupo, tipo_doc, nome_arq, mime_type, raw_bytes, analise_ia=None, status_an="PENDENTE", dt_em=None, dt_val=None, obs=""):
    with engine.begin() as conn:
        row = conn.execute(
            text("""
                INSERT INTO pncf_dossie_documentos (
                    dossie_id, grupo, tipo_documento, nome_arquivo, mime_type, tamanho_bytes,
                    conteudo_bytes, data_emissao, data_validade, status_analise, analise_ia, observacao, enviado_por
                ) VALUES (
                    :did, :grp, :tipo, :nome, :mime, :tam, :bts, :dem, :dval, :st, CAST(:ia AS JSONB), :obs, :usr
                ) RETURNING id
            """),
            {
                "did": int(dossie_id), "grp": grupo, "tipo": tipo_doc, "nome": nome_arq[:250],
                "mime": mime_type, "tam": len(raw_bytes), "bts": raw_bytes,
                "dem": dt_em or None, "dval": dt_val or None, "st": status_an,
                "ia": json.dumps(analise_ia or {}, ensure_ascii=False),
                "obs": obs or "", "usr": usuario_atual,
            },
        ).fetchone()
    listar_docs_meta_db.clear()
    return int(row[0])


def atualizar_doc_dossie_db(doc_id, status_an, dt_em=None, dt_val=None, obs="", analise_ia=None, tipo_doc=None, grupo=None):
    sets = ["status_analise=:st", "data_emissao=:dem", "data_validade=:dval", "observacao=:obs"]
    params = {"id": int(doc_id), "st": status_an, "dem": dt_em or None, "dval": dt_val or None, "obs": obs or ""}
    if analise_ia is not None:
        sets.append("analise_ia=CAST(:ia AS JSONB)")
        params["ia"] = json.dumps(analise_ia, ensure_ascii=False)
    if tipo_doc:
        sets.append("tipo_documento=:td")
        params["td"] = tipo_doc
    if grupo:
        sets.append("grupo=:gr")
        params["gr"] = grupo
    with engine.begin() as conn:
        conn.execute(text(f"UPDATE pncf_dossie_documentos SET {', '.join(sets)} WHERE id=:id"), params)
    listar_docs_meta_db.clear()


def excluir_doc_dossie_db(doc_id):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM pncf_dossie_documentos WHERE id=:id"), {"id": int(doc_id)})
    listar_docs_meta_db.clear()


def aplicar_extracao_ia_no_dossie(dossie, docs_lista):
    campos_mapa = [
        "beneficiario_nome", "beneficiario_cpf", "beneficiario_data_nasc",
        "conjuge_nome", "conjuge_cpf",
        "vendedor_nome", "vendedor_cpf_cnpj", "vendedor_conjuge", "vendedor_conjuge_cpf",
        "imovel_nome", "imovel_matricula", "imovel_area_ha",
        "imovel_car", "imovel_ccir", "imovel_cib_itr",
    ]
    preenchidos = []
    for doc_it in (docs_lista or []):
        ext = (doc_it.get("analise_ia") or {}).get("dados_extraidos") or {}
        if not isinstance(ext, dict):
            continue
        for c in campos_mapa:
            val_ext = ext.get(c)
            if val_ext in (None, "", 0, "null"):
                continue
            atual = dossie.get(c)
            if c == "imovel_area_ha":
                if not atual or float(atual) <= 0:
                    try:
                        dossie[c] = float(str(val_ext).replace(",", "."))
                        preenchidos.append(c)
                    except Exception:
                        pass
            elif not str(atual or "").strip():
                dossie[c] = str(val_ext).strip()
                preenchidos.append(c)
    return preenchidos


def gerar_zip_pacote_obter_credito(dossie, docs_com_bytes):
    pasta_map = {
        "BENEFICIARIO": "01_Beneficiario",
        "VENDEDOR": "02_Vendedor",
        "IMOVEL": "03_Imovel_Rural",
        "PROJETO_ATER_UTE": "04_Projeto_ATER_UTE",
    }
    buf = io.BytesIO()
    usados = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for d_item in docs_com_bytes:
            pasta = pasta_map.get(d_item.get("grupo"), "05_Outros")
            limpo = re.sub(r"[^a-zA-Z0-9._-]+", "_", unicodedata.normalize("NFKD", d_item["nome_arquivo"]).encode("ascii", "ignore").decode("ascii"))
            tipo_limpo = re.sub(r"[^a-zA-Z0-9_-]+", "_", unicodedata.normalize("NFKD", d_item["tipo_documento"]).encode("ascii", "ignore").decode("ascii"))[:45]
            caminho = f"{pasta}/{tipo_limpo}__{limpo}"
            if caminho in usados:
                caminho = f"{pasta}/{d_item['id']}_{tipo_limpo}__{limpo}"
            usados.add(caminho)
            zf.writestr(caminho, d_item["conteudo_bytes"])

        pdf_resumo = gerar_pdf_pncf_bytes(
            dossie,
            [DOCS_PDF_DISPONIVEIS[0], DOCS_PDF_DISPONIVEIS[1], DOCS_PDF_DISPONIVEIS[2], DOCS_PDF_DISPONIVEIS[3]],
            docs_anexados=docs_com_bytes,
            empresa_cfg=EMPRESA_ATUAL,
        )
        zf.writestr("00_PROJETO_TECNICO_PARECER_E_CHECKLIST_REGULARIZE.pdf", pdf_resumo)
        res_pt = calcular_projeto_tecnico(dossie, PARAMS_PNCF_ATUAL)
        zf.writestr("00_PLANILHA_PROJETO_TECNICO_FLUXO_CAIXA_PNCF.xlsx", gerar_excel_projeto_tecnico(dossie, res_pt))

    buf.seek(0)
    return buf.getvalue()


def eh_doc_obrigatorio(meta, linha_nome, eh_pj):
    cond = meta.get("condicao", "sempre")
    if cond == "social_only":
        return linha_nome == "PNCF Social"
    if cond in ("pj_obrigatorio", "pj_ou_empregador"):
        return eh_pj
    return bool(meta.get("obrigatorio"))


def renderizar_painel_vencidos_reprovados(eval_res, mostrar_botao_ir=False):
    """Exibe painel claro com a lista exata de documentos VENCIDOS, REPROVADOS e A VENCER."""
    venc = eval_res.get("docs_vencidos_detalhes") or []
    rep = eval_res.get("docs_reprovados_detalhes") or []
    avenc = eval_res.get("docs_a_vencer_detalhes") or []

    if not (venc or rep or avenc):
        return

    if venc or rep:
        titulo_al = f"🚨 ATENÇÃO: {len(venc)} Documento(s) VENCIDO(S) e {len(rep)} REPROVADO(S)"
        with st.container(border=True):
            st.error(f"**{titulo_al}**")
            linhas_tab = []
            for item in venc:
                linhas_tab.append({
                    "Situação": "🔴 VENCIDO",
                    "Grupo": item["grupo_rotulo"].split("(")[0].strip(),
                    "Documento": item["tipo_documento"],
                    "Arquivo": item["nome_arquivo"],
                    "Validade / Motivo": f"{item['validade']} — {item['motivo']}",
                })
            for item in rep:
                linhas_tab.append({
                    "Situação": "❌ REPROVADO",
                    "Grupo": item["grupo_rotulo"].split("(")[0].strip(),
                    "Documento": item["tipo_documento"],
                    "Arquivo": item["nome_arquivo"],
                    "Validade / Motivo": item["motivo"],
                })
            st.dataframe(pd.DataFrame(linhas_tab), use_container_width=True, hide_index=True)
            if mostrar_botao_ir:
                if st.button("📎 Abrir Documentos Vencidos / Reprovados na Aba Docs →", key="btn_ir_venc_rep", type="primary"):
                    st.session_state["_aba_id"] = "documentos"
                    st.session_state["rad_filtro_docs"] = "🚨 Vencidos / Reprovados (todos os grupos)"
                    st.rerun()

    if avenc:
        with st.expander(f"🟡 {len(avenc)} Documento(s) vencendo nos próximos 15 dias", expanded=False):
            for av in avenc:
                st.warning(f"**{av['tipo_documento']}** (`{av['nome_arquivo']}`) — {av['validade']}")


# ============================================================================
# 5. BARRA LATERAL E NAVEGAÇÃO PRINCIPAL (7 ABAS LIMPAS)
# ============================================================================
d = st.session_state["dossie_atual"]
docs_atuais = listar_docs_meta_db(d.get("id")) if d.get("id") else []
eval_pncf = avaliar_enquadramento_pncf(d, docs_atuais, PARAMS_PNCF_ATUAL)

qtd_alertas_doc = len(eval_pncf.get("docs_vencidos_detalhes") or []) + len(eval_pncf.get("docs_reprovados_detalhes") or [])
rot_docs = f"📎 2. Docs ({eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']})"
if qtd_alertas_doc > 0:
    rot_docs += f" 🚨{qtd_alertas_doc}"

ABAS = [
    ("📋 1. Cadastro", "Triagem rápida, Beneficiário, Cônjuge, Vendedor e Imóvel"),
    (rot_docs, "Checklist direto: anexe, valide e veja vencidos/reprovados"),
    ("🌾 3. Projeto", "Projeto Técnico por Cultura × Área, SIB automático e Fluxo 10 Anos"),
    ("🗺️ 4. Geo & CAR", "Mapa Satélite, CAR ZIP, KML/KMZ, Shapefile SIRGAS 2000 e UTM"),
    ("🖨️ 5. PDFs & ZIP", "8 PDFs P&B Regularize, Excel do Projeto e Pacote Gov.br"),
    ("🗂️ 6. Histórico", "Carteira de Dossiês PNCF"),
]
IDS_ABAS = ["cadastro", "documentos", "projeto", "geo", "pdfs", "historico"]
if tem_permissao("gerenciar_usuarios") or eh_master:
    ABAS.append(("⚙️ 7. Admin", "Usuários, Empresa/CET, Tetos PNCF e Auditoria"))
    IDS_ABAS.append("admin")

if "_aba_id" not in st.session_state or st.session_state["_aba_id"] not in IDS_ABAS:
    st.session_state["_aba_id"] = "cadastro"


def ir_para_aba(aba_id):
    st.session_state["_aba_id"] = aba_id


with st.sidebar:
    st.markdown(f"### 🌱 {EMPRESA_ATUAL['nome_fantasia']}")
    st.caption(f"👤 **{st.session_state['usuario_nome']}** (`{st.session_state['usuario_perfil']}`)")
    st.caption(f"📍 {st.session_state['usuario_sede']}")
    st.divider()
    if d.get("id"):
        n_v = len(eval_pncf.get("docs_vencidos_detalhes") or [])
        n_r = len(eval_pncf.get("docs_reprovados_detalhes") or [])
        extra_sb = f"\n\n🚨 Vencidos: `{n_v}` | Reprovados: `{n_r}`" if (n_v or n_r) else ""
        st.success(
            f"📂 Dossiê **#{d['id']}**\n\n"
            f"**{d.get('beneficiario_nome', '')}**\n\n"
            f"Linha: `{d.get('linha_pncf', '')}`\n\n"
            f"Obrigatórios: `{eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']}`"
            + extra_sb
        )
    else:
        st.info("🆕 Novo Dossiê PNCF (em branco)")
    if st.session_state.get("ultimo_salvamento"):
        st.caption(f"🕒 Salvo às {st.session_state['ultimo_salvamento']}")

    c_sb1, c_sb2 = st.columns(2)
    if c_sb1.button("💾 Salvar", use_container_width=True, type="primary"):
        salvar_dossie_db(d, silencioso=False)
    if c_sb2.button("🆕 Novo", use_container_width=True):
        st.session_state["dossie_atual"] = dossie_vazio()
        resetar_forms_visuais()
        for k_tmp in ("_pdf_pronto", "_xlsx_pronto", "_zip_pronto", "_pt_pdf_bytes", "_pt_xlsx_bytes", "_rel_pend_pdf", "_rel_pend_xlsx"):
            st.session_state.pop(k_tmp, None)
        st.rerun()

    st.divider()
    if st.button("🚪 Sair", use_container_width=True):
        for k in ("autenticado", "usuario_email", "usuario_nome", "usuario_perfil", "usuario_sede", "usuario_permissoes"):
            st.session_state.pop(k, None)
        st.rerun()

cols_nav = st.columns(len(ABAS), gap="small")
for idx, ((rotulo, dica), aid) in enumerate(zip(ABAS, IDS_ABAS)):
    ativo = (st.session_state["_aba_id"] == aid)
    cols_nav[idx].button(
        rotulo, key=f"btn_nav_{idx}",
        type="primary" if ativo else "secondary",
        help=dica, on_click=ir_para_aba, args=(aid,), use_container_width=True,
    )

if str(SISTEMA_ATUAL.get("aviso_equipe") or "").strip():
    st.info(f"📢 **Aviso:** {SISTEMA_ATUAL['aviso_equipe']}")

aba_id = st.session_state["_aba_id"]
form_tag = f"{d.get('id') or 'novo'}_{st.session_state['_form_ver']}"


# ============================================================================
# ABA 1: CADASTRO E TRIAGEM RÁPIDA (COM CPF DO CÔNJUGE VISÍVEL + INÍCIO LIMPO)
# ============================================================================
if aba_id == "cadastro":
    eh_novo_vazio = (d.get("id") is None) and (not str(d.get("beneficiario_nome") or "").strip())

    if eh_novo_vazio:
        st.info("🆕 **Novo Dossiê PNCF** — Preencha os dados essenciais abaixo e clique em **💾 Salvar Cadastro** para ativar a triagem PNCF e liberar o anexo de documentos.")
    else:
        c_sem, c_act = st.columns([3.0, 1.4])
        st_cor = eval_pncf["status_geral"]
        with c_sem:
            if "INAPTO" in st_cor:
                st.error(f"⛔ **Triagem PNCF:** {st_cor} — {len(eval_pncf['impedimentos_criticos'])} impedimento(s)")
            elif "PENDÊNCIAS" in st_cor:
                st.warning(f"⚠️ **Triagem PNCF:** {st_cor} — Obrigatórios: {eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']}")
            else:
                st.success(f"✅ **Triagem PNCF:** {st_cor}")
        with c_act:
            linha_sug = eval_pncf.get("linha_sugerida")
            if linha_sug and linha_sug != d.get("linha_pncf"):
                if st.button(f"⚡ Migrar para {linha_sug}", type="primary", use_container_width=True):
                    d["linha_pncf"] = linha_sug
                    resetar_forms_visuais()
                    if d.get("id"):
                        salvar_dossie_db(d, silencioso=True)
                    st.rerun()
            elif d.get("id"):
                if st.button("📎 Ir para Anexar Docs →", type="primary", use_container_width=True):
                    ir_para_aba("documentos")
                    st.rerun()

        # Mostra explicitamente QUAIS documentos estão vencidos e/ou reprovados
        renderizar_painel_vencidos_reprovados(eval_pncf, mostrar_botao_ir=True)

        if eval_pncf["impedimentos_criticos"]:
            with st.expander(f"⛔ Ver todos os {len(eval_pncf['impedimentos_criticos'])} Impedimento(s) Crítico(s)", expanded=True):
                for imp in eval_pncf["impedimentos_criticos"]:
                    st.error(imp)

    with st.form(f"form_cadastro_pncf_v4_{form_tag}", enter_to_submit=False):
        st.markdown("#### 1. Modalidade, Beneficiário e Cônjuge")
        c1, c2, c3, c4 = st.columns(4)
        sedes_lista = list(SEDES_REGULARIZE.keys())
        sede_v = c1.selectbox("Unidade Regularize", sedes_lista, index=sedes_lista.index(d["sede_regularize"]) if d["sede_regularize"] in sedes_lista else 0)
        linhas_lista = list(LINHAS_PNCF_2026.keys())
        linha_v = c2.selectbox("Modalidade PNCF *", linhas_lista, index=linhas_lista.index(d["linha_pncf"]) if d["linha_pncf"] in linhas_lista else 2)
        ag_v = c3.selectbox("Agente Financeiro", AGENTES_FINANCEIROS_PNCF, index=AGENTES_FINANCEIROS_PNCF.index(d["agente_financeiro"]) if d["agente_financeiro"] in AGENTES_FINANCEIROS_PNCF else 0)
        st_v = c4.selectbox("Status do Dossiê", STATUS_DOSSIE_OPCOES, index=STATUS_DOSSIE_OPCOES.index(d["status_dossie"]) if d["status_dossie"] in STATUS_DOSSIE_OPCOES else 0)

        b1, b2, b3, b4 = st.columns([2.2, 1.2, 1.1, 1.2])
        bnome = b1.text_input("Nome Completo do Beneficiário *", value=d["beneficiario_nome"])
        bcpf = b2.text_input("CPF do Beneficiário *", value=d["beneficiario_cpf"], placeholder="000.000.000-00")
        dt_n_val = datetime.strptime(d["beneficiario_data_nasc"], "%Y-%m-%d").date() if d.get("beneficiario_data_nasc") else None
        bnasc = b3.date_input("Data de Nascimento *", value=dt_n_val, min_value=date(1940, 1, 1), max_value=date.today(), format="DD/MM/YYYY")
        bec = b4.selectbox("Estado Civil", ESTADOS_CIVIS, index=ESTADOS_CIVIS.index(d["beneficiario_estado_civil"]) if d["beneficiario_estado_civil"] in ESTADOS_CIVIS else 0)

        # Cônjuge (Nome e CPF) SEMPRE VISÍVEIS na tela principal!
        cj1, cj2, cj3, cj4 = st.columns([2.0, 1.3, 1.2, 1.4])
        cnome = cj1.text_input("Nome do Cônjuge / Companheiro(a)", value=d["conjuge_nome"], placeholder="Se casado(a) ou união estável")
        ccpf = cj2.text_input("CPF do Cônjuge", value=d["conjuge_cpf"], placeholder="000.000.000-00")
        btel = cj3.text_input("WhatsApp / Telefone", value=d["beneficiario_telefone"], placeholder="(35) 99999-9999")
        bmail = cj4.text_input("E-mail", value=d["beneficiario_email"])

        st.markdown("#### 2. Critérios de Elegibilidade PNCF (Dec. 11.585/2023 & Manual 2026)")
        r1, r2, r3, r4 = st.columns(4)
        exp_a = r1.number_input("Experiência Rural (anos nos últ. 15) *", min_value=0.0, max_value=50.0, step=0.5, value=float(d.get("experiencia_rural_anos") or 0.0))
        renda_v = r2.number_input("Renda Bruta Familiar Anual (R$) *", min_value=0.0, step=1000.0, value=float(d.get("renda_bruta_anual") or 0.0), format="%.2f")
        pat_b = r3.number_input("Patrimônio Total Bruto (R$)", min_value=0.0, step=5000.0, value=float(d.get("patrimonio_bruto") or 0.0), format="%.2f")
        v_casa = r4.number_input("(-) Casa de Moradia (excluída) (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_casa_moradia") or 0.0), format="%.2f")

        r5, r6, r7, r8 = st.columns(4)
        comp_her = r5.checkbox("Compra entre herdeiros?", value=bool(d.get("compra_entre_herdeiros")))
        v_her = r6.number_input("(-) Cota-parte Herança (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_cota_heranca") or 0.0), format="%.2f")
        p_cad = r7.checkbox("Inscrito no CadÚnico? (Obrig. Social)", value=bool(d.get("possui_cadunico")))
        dt_cad_v = datetime.strptime(d["data_atualizacao_cadunico"], "%Y-%m-%d").date() if d.get("data_atualizacao_cadunico") else None
        dt_cad = r8.date_input("Atualização CadÚnico (val. 2 anos)", value=dt_cad_v, format="DD/MM/YYYY")

        ck1, ck2, ck3 = st.columns(3)
        emanc = ck1.checkbox("Emancipado registrado (16–17 anos)", value=bool(d.get("beneficiario_emancipado")))
        esc_t = ck1.checkbox("Origem agricultura familiar / CEFFA (Jovem 16–19)", value=bool(d.get("escola_tecnica_ou_origem_familiar")))
        ja_ben = ck2.checkbox("⛔ Já foi beneficiário Reforma Agrária / PNCF?", value=bool(d.get("ja_foi_beneficiario_reforma_pncf")))
        im_fmp = ck2.checkbox("⛔ Já possui imóvel rural >= FMP?", value=bool(d.get("possui_imovel_acima_fmp")))
        cargo_p = ck3.checkbox("⛔ Ocupa cargo público/eletivo incompatível?", value=bool(d.get("ocupa_cargo_publico_incompativel")))
        cnis_ad = ck3.checkbox("⚠️ CNIS consta auxílio-doença? (Exige doc. INSS)", value=bool(d.get("cnis_possui_auxilio_doenca")))

        with st.expander("🏠 Endereço de Residência e CAF/DAP (opcional)", expanded=False):
            ce1, ce2, ce3, ce4 = st.columns([1.0, 2.2, 1.4, 0.7])
            bcep = ce1.text_input("CEP", value=d["beneficiario_cep"], placeholder="37701-000")
            bend = ce2.text_input("Endereço / Comunidade Rural", value=d["beneficiario_endereco"])
            bmun = ce3.text_input("Município Residência", value=d["beneficiario_municipio"], placeholder="Ex: Poços de Caldas")
            buf = ce4.text_input("UF", value=d["beneficiario_uf"], max_chars=2)
            caf_v = st.text_input("Nº CAF / DAP (Opcional)", value=d.get("numero_caf_dap", ""))

        st.markdown("#### 3. Imóvel Rural e Vendedor")
        i1, i2, i3, i4 = st.columns([2.0, 1.5, 0.6, 1.2])
        inome = i1.text_input("Nome do Imóvel Rural *", value=d["imovel_nome"])
        imun = i2.text_input("Município do Imóvel *", value=d["imovel_municipio"], placeholder="Ex: Poços de Caldas")
        iuf = i3.text_input("UF Imóvel", value=d["imovel_uf"], max_chars=2)
        iarea = i4.number_input("Área Total (ha) *", min_value=0.0, step=0.5, value=float(d.get("imovel_area_ha") or 0.0), format="%.2f")

        i5, i6, i7, i8 = st.columns(4)
        ifmp = i5.number_input("FMP Município (mín. 2,0 ha)", min_value=2.0, step=0.5, value=max(2.0, float(d.get("imovel_fmp_ha") or 2.0)), format="%.2f")
        imat = i6.text_input("Nº Matrícula (CRI)", value=d["imovel_matricula"])
        iccir = i7.text_input("CCIR (INCRA)", value=d["imovel_ccir"])
        icar = i8.text_input("Recibo CAR", value=d["imovel_car"], placeholder="MG-...")

        v1, v2, v3 = st.columns([1.2, 2.2, 1.5])
        vtipo = v1.selectbox("Tipo Vendedor", ["Pessoa Física (PF)", "Pessoa Jurídica (PJ)"], index=0 if "PF" in str(d.get("vendedor_tipo", "")) else 1)
        vnome = v2.text_input("Nome / Razão Social do Vendedor", value=d["vendedor_nome"])
        vcpf = v3.text_input("CPF / CNPJ do Vendedor", value=d["vendedor_cpf_cnpj"], placeholder="000.000.000-00")

        vc1, vc2, vc3 = st.columns([2.2, 1.5, 1.2])
        vconj = vc1.text_input("Nome do Cônjuge / Rep. Legal do Vendedor", value=d["vendedor_conjuge"])
        vconj_cpf = vc2.text_input("CPF do Cônjuge / Rep. Legal Vendedor", value=d.get("vendedor_conjuge_cpf", ""), placeholder="000.000.000-00")
        vtel = vc3.text_input("Telefone do Vendedor", value=d["vendedor_telefone"])

        with st.expander("📋 Cartório, CIB/ITR, Domicílio Vendedor e Origem Reforma Agrária", expanded=False):
            ex1, ex2, ex3 = st.columns(3)
            icart = ex1.text_input("Cartório / Comarca", value=d["imovel_cartorio"])
            icib = ex2.text_input("CIB / NIRF (ITR)", value=d["imovel_cib_itr"])
            vmun = ex3.text_input("Município Domicílio Vendedor", value=d["vendedor_municipio"])
            im_c1, im_c2, im_c3 = st.columns(3)
            iorig = im_c1.checkbox("Imóvel oriundo de Reforma Agrária / PNCF?", value=bool(d.get("imovel_origem_reforma_pncf")))
            ibun = im_c2.checkbox("Área total p/ beneficiário único", value=bool(d.get("beneficiario_unico_area_total", True)))
            isuc = im_c3.checkbox("Sucessão Rural?", value=bool(d.get("sucessao_rural")))

        fb1, fb2 = st.columns(2)
        salvar_cad = fb1.form_submit_button("💾 Salvar Cadastro e Atualizar Triagem", type="primary", use_container_width=True)
        salvar_e_docs = fb2.form_submit_button("💾 Salvar e Ir para Anexar Documentos →", use_container_width=True)

    if salvar_cad or salvar_e_docs:
        if bcpf.strip() and not validar_cpf_simples(bcpf):
            st.warning("⚠️ Atenção: o CPF do Beneficiário informado parece ter dígitos inválidos — verifique antes do protocolo.")
        if ccpf.strip() and not validar_cpf_simples(ccpf):
            st.warning("⚠️ Atenção: o CPF do Cônjuge do Beneficiário parece ter dígitos inválidos.")
        if vconj_cpf.strip() and not validar_cpf_simples(vconj_cpf):
            st.warning("⚠️ Atenção: o CPF do Cônjuge do Vendedor parece ter dígitos inválidos.")

        d.update({
            "sede_regularize": sede_v, "linha_pncf": linha_v, "agente_financeiro": ag_v, "status_dossie": st_v,
            "beneficiario_nome": bnome.strip(), "beneficiario_cpf": fmt_doc(bcpf) if bcpf.strip() else "",
            "beneficiario_data_nasc": bnasc.isoformat() if bnasc else "", "beneficiario_estado_civil": bec,
            "conjuge_nome": cnome.strip(), "conjuge_cpf": fmt_doc(ccpf) if ccpf.strip() else "",
            "beneficiario_telefone": btel.strip(), "beneficiario_email": bmail.strip(),
            "experiencia_rural_anos": exp_a, "renda_bruta_anual": renda_v, "patrimonio_bruto": pat_b,
            "valor_casa_moradia": v_casa, "compra_entre_herdeiros": comp_her, "valor_cota_heranca": v_her,
            "possui_cadunico": p_cad, "data_atualizacao_cadunico": dt_cad.isoformat() if dt_cad else "",
            "beneficiario_emancipado": emanc, "escola_tecnica_ou_origem_familiar": esc_t,
            "ja_foi_beneficiario_reforma_pncf": ja_ben, "possui_imovel_acima_fmp": im_fmp,
            "ocupa_cargo_publico_incompativel": cargo_p, "cnis_possui_auxilio_doenca": cnis_ad,
            "beneficiario_cep": bcep.strip(), "beneficiario_endereco": bend.strip(),
            "beneficiario_municipio": bmun.strip(), "beneficiario_uf": (buf.strip().upper()[:2] or "MG"),
            "numero_caf_dap": caf_v.strip(),
            "imovel_nome": inome.strip(), "imovel_municipio": imun.strip(),
            "imovel_uf": (iuf.strip().upper()[:2] or "MG"), "imovel_area_ha": iarea, "imovel_fmp_ha": ifmp,
            "imovel_matricula": imat.strip(), "imovel_ccir": iccir.strip(), "imovel_car": icar.strip(),
            "vendedor_tipo": vtipo, "vendedor_nome": vnome.strip(),
            "vendedor_cpf_cnpj": fmt_doc(vcpf) if vcpf.strip() else "",
            "vendedor_conjuge": vconj.strip(),
            "vendedor_conjuge_cpf": fmt_doc(vconj_cpf) if vconj_cpf.strip() else "",
            "imovel_cartorio": icart.strip(), "imovel_cib_itr": icib.strip(),
            "vendedor_municipio": vmun.strip(), "vendedor_telefone": vtel.strip(),
            "imovel_origem_reforma_pncf": iorig, "beneficiario_unico_area_total": ibun, "sucessao_rural": isuc,
        })
        did = salvar_dossie_db(d, silencioso=False)
        resetar_forms_visuais()
        if salvar_e_docs and did:
            st.session_state["_aba_id"] = "documentos"
        st.rerun()


# ============================================================================
# ABA 2: CHECKLIST DIRETO DE DOCUMENTOS + PAINEL DE VENCIDOS / REPROVADOS
# ============================================================================
elif aba_id == "documentos":
    if not d.get("id"):
        st.warning("⚠️ Salve o cadastro do beneficiário na aba **📋 1. Cadastro** primeiro para liberar os anexos.")
        if st.button("← Voltar para Cadastro", type="primary"):
            ir_para_aba("cadastro")
            st.rerun()
        st.stop()

    # Estados leves dos painéis de ação (sem renderizar dezenas de uploaders pesados)
    st.session_state.setdefault("_painel_anexar_aberto", False)
    st.session_state.setdefault("_anexar_tipo_alvo", "🤖 Identificação Automática (vários arquivos)")
    st.session_state.setdefault("_painel_relatorio_aberto", False)

    tot_ob = max(1, eval_pncf["total_obrigatorios"])
    pres_ob = eval_pncf["total_obrigatorios_presentes"]
    todos_obrig_anexados = (pres_ob >= eval_pncf["total_obrigatorios"] and eval_pncf["total_obrigatorios"] > 0)

    docs_pendentes_ia = [
        x for x in docs_atuais
        if x["status_analise"] == "PENDENTE" or (x.get("analise_ia") or {}).get("erro_ia")
    ]
    rel_pend_atual = montar_relatorio_pendencias(d, eval_pncf, docs_atuais)
    qtd_pend_rel = rel_pend_atual["contagem"]["total"]

    st.markdown(f"### 📎 Documentos & Análise — **{d.get('beneficiario_nome', '')}** (`{d.get('linha_pncf', '')}`)")
    st.progress(
        min(1.0, pres_ob / tot_ob),
        text=f"Obrigatórios anexados: {pres_ob}/{eval_pncf['total_obrigatorios']} | Total de arquivos: {len(docs_atuais)} | Aguardando análise IA: {len(docs_pendentes_ia)}",
    )

    # ========================================================================
    # BARRA PRINCIPAL DE 3 BOTÕES CLAROS (ANEXAR | ANALISAR TUDO | RELATÓRIO)
    # ========================================================================
    b_anx, b_anl, b_rel = st.columns([1.25, 1.55, 1.35])

    with b_anx:
        rot_btn_anx = "✖️ Fechar Anexador" if st.session_state["_painel_anexar_aberto"] else "📎 Anexar Documentos"
        if st.button(rot_btn_anx, type="primary" if not st.session_state["_painel_anexar_aberto"] else "secondary", use_container_width=True, key="btn_top_anexar"):
            st.session_state["_painel_anexar_aberto"] = not st.session_state["_painel_anexar_aberto"]
            if st.session_state["_painel_anexar_aberto"]:
                st.session_state["_painel_relatorio_aberto"] = False
            st.rerun()

    with b_anl:
        if not docs_atuais:
            st.button("🤖 Analisar Documentos (anexe primeiro)", disabled=True, use_container_width=True, key="btn_top_analisar_dis")
            clicar_analisar_todos = False
        elif todos_obrig_anexados:
            rot_anl = f"🚀 Analisar Dossiê Completo ({len(docs_pendentes_ia) or len(docs_atuais)} docs)"
            clicar_analisar_todos = st.button(rot_anl, type="primary", use_container_width=True, key="btn_top_analisar_ok")
        else:
            rot_anl = (
                f"🤖 Analisar Pendentes ({len(docs_pendentes_ia)}/{len(docs_atuais)})"
                if docs_pendentes_ia
                else f"🤖 Reanalisar Todos ({len(docs_atuais)} docs)"
            )
            clicar_analisar_todos = st.button(rot_anl, type="primary" if docs_pendentes_ia else "secondary", use_container_width=True, key="btn_top_analisar_parcial")

    with b_rel:
        rot_rel = (
            "✖️ Fechar Relatório"
            if st.session_state["_painel_relatorio_aberto"]
            else f"📋 Relatório de Pendências ({qtd_pend_rel})"
        )
        if st.button(rot_rel, type="secondary", use_container_width=True, key="btn_top_relatorio"):
            st.session_state["_painel_relatorio_aberto"] = not st.session_state["_painel_relatorio_aberto"]
            if st.session_state["_painel_relatorio_aberto"]:
                st.session_state["_painel_anexar_aberto"] = False
            st.rerun()

    # Nota rápida orientando o fluxo em 2 passos
    if docs_atuais and not todos_obrig_anexados and docs_pendentes_ia:
        st.caption(
            f"💡 **Fluxo rápido:** Continue clicando em **📎 Anexar Documentos** até subir tudo (o envio é instantâneo, sem travar). "
            f"Quando terminar — ou agora mesmo — clique em **🤖 Analisar** para conferir tudo em lote."
        )
    elif todos_obrig_anexados and docs_pendentes_ia:
        st.success("✅ **Todos os documentos obrigatórios estão anexados!** Clique em **🚀 Analisar Dossiê Completo** acima para rodar a análise rápida em lote.")

    # ========================================================================
    # EXECUÇÃO DA ANÁLISE RÁPIDA EM LOTE (BOTÃO ANALISAR)
    # ========================================================================
    if clicar_analisar_todos:
        chave_ia = obter_chave_gemini()
        if not chave_ia:
            st.error("❌ Chave `GEMINI_API_KEY` não configurada nos Secrets do Streamlit.")
        else:
            ids_alvo = [x["id"] for x in docs_pendentes_ia] if docs_pendentes_ia else [x["id"] for x in docs_atuais]
            t_ini = time.time()
            prog_bar = st.progress(0.0, text=f"Carregando {len(ids_alvo)} documento(s) do banco...")
            docs_para_ia = listar_docs_bytes_por_ids(d["id"], ids_alvo)

            def _upd_prog(frac, msg):
                prog_bar.progress(min(1.0, max(0.0, float(frac))), text=msg)

            res_lote = analisar_lote_documentos_pncf_gemini(docs_para_ia, d, chave_ia, progress_cb=_upd_prog)

            qtd_ok, qtd_err = 0, 0
            sts_validos = ("PENDENTE", "APROVADO", "RESSALVA", "REPROVADO", "VENCIDO")
            for doc_src in docs_para_ia:
                did_doc = doc_src["id"]
                info_r = res_lote.get(did_doc) or {}
                if info_r.get("ok") and isinstance(info_r.get("resultado"), dict):
                    r_ia = info_r["resultado"]
                    r_ia["_modelo"] = info_r.get("modelo", "")
                    st_s = str(r_ia.get("status_sugerido") or "PENDENTE").upper()
                    if st_s not in sts_validos:
                        st_s = "PENDENTE"
                    mot_p = str(r_ia.get("motivo_pendencia") or "").strip()
                    res_p = str(r_ia.get("resumo_analise") or "").strip()
                    pends_l = [str(p).strip() for p in (r_ia.get("pendencias") or []) if str(p).strip()]
                    if st_s in ("REPROVADO", "VENCIDO", "RESSALVA"):
                        obs_final = mot_p or ("; ".join(pends_l)) or res_p
                    else:
                        obs_final = res_p or doc_src.get("observacao", "")
                    atualizar_doc_dossie_db(
                        did_doc, st_s,
                        r_ia.get("data_emissao") or doc_src.get("data_emissao"),
                        r_ia.get("data_validade") or doc_src.get("data_validade"),
                        obs_final, analise_ia=r_ia,
                    )
                    qtd_ok += 1
                else:
                    atualizar_doc_dossie_db(
                        did_doc, doc_src["status_analise"],
                        doc_src.get("data_emissao"), doc_src.get("data_validade"),
                        doc_src.get("observacao", ""),
                        analise_ia={"erro_ia": info_r.get("erro", "Falha temporária na IA")},
                    )
                    qtd_err += 1

            # Autopreenchimento automático do cadastro com os dados extraídos
            docs_atualizados_pos = listar_docs_meta_db(d["id"])
            preench_auto = aplicar_extracao_ia_no_dossie(d, docs_atualizados_pos)
            if preench_auto:
                salvar_dossie_db(d, silencioso=True)
                resetar_forms_visuais()

            dur = time.time() - t_ini
            prog_bar.empty()
            st.session_state["_msg_pos_analise"] = (
                f"✅ Análise em lote concluída em **{dur:.1f}s** ({qtd_ok} analisado(s)"
                + (f", {qtd_err} com aviso de rede/cota" if qtd_err else "")
                + (f" | Campos preenchidos automaticamente: {', '.join(set(preench_auto))}" if preench_auto else "")
                + ")."
            )
            st.session_state["_painel_relatorio_aberto"] = True
            st.rerun()

    if st.session_state.get("_msg_pos_analise"):
        st.success(st.session_state.pop("_msg_pos_analise"))

    # ========================================================================
    # PAINEL 1: ANEXAR DOCUMENTOS (INSTANTÂNEO — ZERO ESPERA DE IA!)
    # ========================================================================
    if st.session_state["_painel_anexar_aberto"]:
        with st.container(border=True):
            st.markdown("#### 📎 Anexar Documentos (Envio Rápido — sem esperar IA)")
            opcs_destino = ["🤖 Identificação Automática (vários arquivos)"] + list(CATALOGO_DOCS_PNCF.keys())
            alvo_atual = st.session_state.get("_anexar_tipo_alvo", opcs_destino[0])
            idx_alvo = opcs_destino.index(alvo_atual) if alvo_atual in opcs_destino else 0

            an1, an2 = st.columns([2.2, 1.2])
            dest_escolhido = an1.selectbox("Onde salvar os arquivos:", opcs_destino, index=idx_alvo, key="sel_dest_anexar")
            st.session_state["_anexar_tipo_alvo"] = dest_escolhido
            eh_auto = dest_escolhido.startswith("🤖")
            an2.caption("⚡ Os arquivos são gravados na hora no banco. Depois que anexar tudo, clique em **🤖 Analisar** no topo.")

            arqs_novos = st.file_uploader(
                "Selecione um ou vários arquivos (PDF, JPG, PNG — até 12 MB cada)",
                type=["pdf", "jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True,
                key=f"up_painel_v5_{d['id']}_{st.session_state['_up_ver']}",
            )
            c_sv1, c_sv2 = st.columns([2.0, 1.0])
            if c_sv1.button(
                f"💾 Salvar {len(arqs_novos) if arqs_novos else ''} Documento(s) Agora",
                type="primary",
                disabled=not arqs_novos,
                use_container_width=True,
                key="btn_confirmar_anexar_v5",
            ):
                salvos_cnt = 0
                for arq in arqs_novos:
                    ok_p, info_p, err_p = preparar_arquivo_para_upload(arq.name, arq.type, arq.getvalue())
                    if not ok_p:
                        st.error(err_p)
                        continue
                    if eh_auto:
                        ident = identificar_documento_pncf(info_p["nome"], info_p["mime_type"], info_p["bytes"])
                        tipo_doc, grupo = ident["tipo_documento"], ident["grupo"]
                    else:
                        tipo_doc = dest_escolhido
                        grupo = CATALOGO_DOCS_PNCF[tipo_doc]["grupo"]
                    inserir_doc_dossie_db(d["id"], grupo, tipo_doc, info_p["nome"], info_p["mime_type"], info_p["bytes"], {}, "PENDENTE", None, None, "")
                    salvos_cnt += 1
                st.session_state["_up_ver"] += 1
                st.session_state["_anexar_tipo_alvo"] = opcs_destino[0]
                st.toast(f"✅ {salvos_cnt} arquivo(s) anexado(s) instantaneamente!", icon="📎")
                st.rerun()
            if c_sv2.button("Fechar", use_container_width=True, key="btn_fechar_anexar_v5"):
                st.session_state["_painel_anexar_aberto"] = False
                st.rerun()

    # ========================================================================
    # PAINEL 2: RELATÓRIO COMPLETO DE PENDÊNCIAS (COM MOTIVO + PDF + EXCEL + WPP)
    # ========================================================================
    if st.session_state["_painel_relatorio_aberto"]:
        with st.container(border=True):
            cnt = rel_pend_atual["contagem"]
            st.markdown(f"#### 📋 Relatório de Pendências PNCF — **{cnt['total']} pendência(s) encontrada(s)**")
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("🔴 Vencidos", cnt["vencidos"])
            m2.metric("❌ Reprovados", cnt["reprovados"])
            m3.metric("⚠️ Ressalvas", cnt["ressalvas"])
            m4.metric("📄 Obrig. Faltantes", cnt["faltantes"])
            m5.metric("⛔ Impedimentos", cnt["impedimentos"])

            if not rel_pend_atual["itens"]:
                st.success("✅ **Nenhuma pendência!** Dossiê completo e pronto para protocolo no Gov.br (Obter Crédito Fundiário).")
            else:
                df_pend = pd.DataFrame([
                    {
                        "Prioridade": x["prioridade"],
                        "Categoria": x["categoria"],
                        "Grupo": x["grupo"],
                        "Documento / Item": x["item"],
                        "Arquivo": x["arquivo"],
                        "Motivo da Pendência": x["motivo_pendencia"],
                        "Ação Recomendada": x["acao_recomendada"],
                    }
                    for x in rel_pend_atual["itens"]
                ])
                st.dataframe(df_pend, use_container_width=True, hide_index=True)

            r_b1, r_b2, r_b3 = st.columns(3)
            slug_p = re.sub(r"[^a-zA-Z0-9]+", "_", d.get("beneficiario_nome") or "Regularize")
            if r_b1.button("📄 Gerar Relatório de Pendências (PDF)", type="primary", use_container_width=True, key="btn_gerar_pdf_pend"):
                st.session_state["_rel_pend_pdf"] = gerar_pdf_pncf_bytes(d, [DOCS_PDF_DISPONIVEIS[8]], docs_atuais, EMPRESA_ATUAL)
            if r_b2.button("📊 Gerar Relatório em Excel (.xlsx)", use_container_width=True, key="btn_gerar_xlsx_pend"):
                st.session_state["_rel_pend_xlsx"] = gerar_excel_relatorio_pendencias(d, rel_pend_atual)
            mostrar_wpp_mot = r_b3.toggle("📱 Mostrar WhatsApp com Motivos", value=False, key="tog_wpp_mot")

            dl_r1, dl_r2 = st.columns(2)
            if st.session_state.get("_rel_pend_pdf"):
                dl_r1.download_button(
                    "⬇️ Baixar PDF Relatório de Pendências",
                    data=st.session_state["_rel_pend_pdf"],
                    file_name=f"Relatorio_Pendencias_PNCF_{slug_p}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="dl_pdf_pend_go",
                )
            if st.session_state.get("_rel_pend_xlsx"):
                dl_r2.download_button(
                    "⬇️ Baixar Excel Relatório de Pendências",
                    data=st.session_state["_rel_pend_xlsx"],
                    file_name=f"Relatorio_Pendencias_PNCF_{slug_p}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                    key="dl_xlsx_pend_go",
                )
            if mostrar_wpp_mot:
                st.code(gerar_mensagem_whatsapp_pendencias_pncf(d, eval_pncf, docs_atuais), language=None)

    # Painel resumido de vencidos/reprovados (quando o relatório completo está fechado)
    if not st.session_state["_painel_relatorio_aberto"]:
        renderizar_painel_vencidos_reprovados(eval_pncf, mostrar_botao_ir=False)

    st.divider()

    # ========================================================================
    # CHECKLIST LEVE E RÁPIDO POR GRUPO (ZERO LAG DE UPLOADERS MÚLTIPLOS)
    # ========================================================================
    if "_grupo_doc_ativo" not in st.session_state or st.session_state["_grupo_doc_ativo"] not in GRUPOS_DOCS_PNCF:
        st.session_state["_grupo_doc_ativo"] = "BENEFICIARIO"

    anexos_por_tipo = {}
    venc_por_grupo = {k: 0 for k in GRUPOS_DOCS_PNCF}
    rep_por_grupo = {k: 0 for k in GRUPOS_DOCS_PNCF}
    for doc_it in docs_atuais:
        anexos_por_tipo.setdefault(doc_it["tipo_documento"], []).append(doc_it)
    for dv in (eval_pncf.get("docs_vencidos_detalhes") or []):
        if dv["grupo"] in venc_por_grupo:
            venc_por_grupo[dv["grupo"]] += 1
    for dr in (eval_pncf.get("docs_reprovados_detalhes") or []):
        if dr["grupo"] in rep_por_grupo:
            rep_por_grupo[dr["grupo"]] += 1

    eh_pj = "PJ" in str(d.get("vendedor_tipo", "")).upper() or "JUR" in str(d.get("vendedor_tipo", "")).upper()
    linha_atual = d.get("linha_pncf") or "PNCF Mais"

    g_cols = st.columns(4)
    for idx_g, (cod_g, tit_g) in enumerate(GRUPOS_DOCS_PNCF.items()):
        itens_g = [(k, v) for k, v in CATALOGO_DOCS_PNCF.items() if v["grupo"] == cod_g]
        ob_g = [k for k, v in itens_g if eh_doc_obrigatorio(v, linha_atual, eh_pj)]
        ok_g = sum(1 for k in ob_g if k in anexos_por_tipo)
        curto = tit_g.split("(")[0].strip()
        al_str = ""
        if venc_por_grupo[cod_g]:
            al_str += f" 🔴{venc_por_grupo[cod_g]}"
        if rep_por_grupo[cod_g]:
            al_str += f" ❌{rep_por_grupo[cod_g]}"
        if g_cols[idx_g].button(
            f"{curto} ({ok_g}/{len(ob_g)}){al_str}",
            key=f"btn_grp_{cod_g}",
            type="primary" if st.session_state["_grupo_doc_ativo"] == cod_g else "secondary",
            use_container_width=True,
        ):
            st.session_state["_grupo_doc_ativo"] = cod_g
            st.rerun()

    filtro_opcoes = [
        "Todos do grupo",
        "🚨 Vencidos / Reprovados (todos os grupos)",
        "⚪ Somente o que falta anexar",
        "📎 Somente já anexados",
    ]
    filtro_chk = st.radio("Exibir:", filtro_opcoes, horizontal=True, key="rad_filtro_docs")
    grp_ativo = st.session_state["_grupo_doc_ativo"]

    if filtro_chk == "🚨 Vencidos / Reprovados (todos os grupos)":
        itens_para_exibir = []
        for cod_g in GRUPOS_DOCS_PNCF:
            for k, v in sorted([(k, v) for k, v in CATALOGO_DOCS_PNCF.items() if v["grupo"] == cod_g], key=lambda x: x[1]["ordem"]):
                lista_an = anexos_por_tipo.get(k, [])
                tem_prob = any(
                    (str(x.get("status_analise") or "").upper() in ("REPROVADO", "VENCIDO"))
                    or (verificar_validade_documento(x)["situacao"] == "VENCIDO")
                    for x in lista_an
                )
                if tem_prob:
                    itens_para_exibir.append((cod_g, k, v))
        if not itens_para_exibir:
            st.success("✅ Nenhum documento vencido ou reprovado neste dossiê!")
    else:
        itens_para_exibir = [
            (grp_ativo, k, v)
            for k, v in sorted([(k, v) for k, v in CATALOGO_DOCS_PNCF.items() if v["grupo"] == grp_ativo], key=lambda x: x[1]["ordem"])
        ]

    for idx_item, (cod_grp_item, nome_doc, meta) in enumerate(itens_para_exibir, 1):
        obrig = eh_doc_obrigatorio(meta, linha_atual, eh_pj)
        lista_an = anexos_por_tipo.get(nome_doc, [])

        if filtro_chk == "⚪ Somente o que falta anexar" and lista_an:
            continue
        if filtro_chk == "📎 Somente já anexados" and not lista_an:
            continue

        tag_ob = "Obrigatório" if obrig else "Opcional"
        if not lista_an:
            badge = "⚪ Falta anexar"
        else:
            st_ult = lista_an[0]["status_analise"]
            val_i = verificar_validade_documento(lista_an[0])
            eh_v = val_i["situacao"] == "VENCIDO" or st_ult == "VENCIDO"
            ico = "🔴" if eh_v else {"APROVADO": "✅", "RESSALVA": "⚠️", "REPROVADO": "❌"}.get(st_ult, "⏳")
            rot_st = "VENCIDO" if eh_v else ("AGUARDANDO ANÁLISE" if st_ult == "PENDENTE" else st_ult)
            badge = f"{ico} {rot_st} ({len(lista_an)} arq.) {val_i['rotulo']}"

        pref_grp = f"[{GRUPOS_DOCS_PNCF[cod_grp_item].split('.')[0]}] " if filtro_chk.startswith("🚨") else ""
        expandir_auto = filtro_chk.startswith("🚨")

        with st.expander(f"{idx_item}. {pref_grp}**{nome_doc}** — `{tag_ob}` | {badge}", expanded=expandir_auto):
            hdr_c1, hdr_c2 = st.columns([3.2, 1.2])
            hdr_c1.caption(f"📌 **Regra PNCF / UTE:** {meta['dica']}")
            if hdr_c2.button("📎 Anexar neste item", key=f"btn_pick_{cod_grp_item}_{idx_item}", use_container_width=True):
                st.session_state["_anexar_tipo_alvo"] = nome_doc
                st.session_state["_painel_anexar_aberto"] = True
                st.session_state["_painel_relatorio_aberto"] = False
                st.rerun()

            for doc_it in lista_an:
                with st.container(border=True):
                    c_info, c_btns = st.columns([2.6, 2.4])
                    val_i = verificar_validade_documento(doc_it)
                    c_info.markdown(f"📄 **`{doc_it['nome_arquivo']}`** — Status: **`{doc_it['status_analise']}`** {val_i['rotulo']}")

                    b1, b2, b3, b4, b5, b6 = c_btns.columns(6)
                    if b1.button("✅", key=f"ok_{doc_it['id']}", help="Aprovar", use_container_width=True):
                        atualizar_doc_dossie_db(doc_it["id"], "APROVADO", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                        st.rerun()
                    if b2.button("⚠️", key=f"rs_{doc_it['id']}", help="Ressalva", use_container_width=True):
                        atualizar_doc_dossie_db(doc_it["id"], "RESSALVA", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                        st.rerun()
                    if b3.button("❌", key=f"rp_{doc_it['id']}", help="Reprovar", use_container_width=True):
                        atualizar_doc_dossie_db(doc_it["id"], "REPROVADO", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                        st.rerun()
                    if b4.button("🤖", key=f"ia_{doc_it['id']}", help="Analisar só este documento", use_container_width=True):
                        doc_unico = obter_doc_unico_bytes_db(doc_it["id"])
                        if doc_unico:
                            with st.spinner("🤖 Analisando..."):
                                ok_i, r_i, e_i, mod_u = analisar_documento_pncf_gemini_rapido(doc_unico, d, obter_chave_gemini())
                            if ok_i and isinstance(r_i, dict):
                                r_i["_modelo"] = mod_u
                                st_s = str(r_i.get("status_sugerido") or doc_it["status_analise"]).upper()
                                mot_u = str(r_i.get("motivo_pendencia") or "").strip()
                                obs_u = mot_u or r_i.get("resumo_analise") or doc_it.get("observacao", "")
                                atualizar_doc_dossie_db(
                                    doc_it["id"],
                                    st_s if st_s in ("PENDENTE", "APROVADO", "RESSALVA", "REPROVADO", "VENCIDO") else doc_it["status_analise"],
                                    r_i.get("data_emissao") or doc_it.get("data_emissao"),
                                    r_i.get("data_validade") or doc_it.get("data_validade"),
                                    obs_u, analise_ia=r_i,
                                )
                                st.rerun()
                            else:
                                st.warning(e_i)
                    if b5.button("⬇️", key=f"dl_{doc_it['id']}", help="Baixar arquivo", use_container_width=True):
                        st.session_state["_dl_doc_unico_id"] = doc_it["id"]
                    if b6.button("🗑️", key=f"rm_{doc_it['id']}", help="Excluir", use_container_width=True):
                        excluir_doc_dossie_db(doc_it["id"])
                        st.rerun()

                    if st.session_state.get("_dl_doc_unico_id") == doc_it["id"]:
                        doc_b = obter_doc_unico_bytes_db(doc_it["id"])
                        if doc_b:
                            st.download_button(
                                f"📥 Confirmar Download: {doc_b['nome_arquivo']}",
                                data=doc_b["conteudo_bytes"],
                                file_name=doc_b["nome_arquivo"],
                                mime=doc_b["mime_type"],
                                key=f"dl_go_{doc_it['id']}",
                            )

                    ia_d = doc_it.get("analise_ia") or {}
                    motivo_exib = str(doc_it.get("observacao") or "").strip() or str(ia_d.get("motivo_pendencia") or "").strip() or str(ia_d.get("resumo_analise") or "").strip()
                    if motivo_exib:
                        if doc_it["status_analise"] in ("REPROVADO", "VENCIDO", "RESSALVA"):
                            st.markdown(f"**Motivo da Pendência:** {motivo_exib}")
                        else:
                            st.caption(f"🤖 **Parecer:** {motivo_exib}")
                    elif ia_d.get("erro_ia"):
                        st.caption(f"⚠️ {ia_d['erro_ia']}")

                    if st.toggle("✏️ Editar status / validade / motivo da pendência", value=False, key=f"tog_ed_{doc_it['id']}"):
                        with st.form(f"form_ed_doc_{doc_it['id']}", enter_to_submit=False):
                            ed1, ed2, ed3, ed4 = st.columns([0.9, 0.9, 1.8, 0.8])
                            sts_l = ["PENDENTE", "APROVADO", "RESSALVA", "REPROVADO", "VENCIDO"]
                            n_st = ed1.selectbox("Status", sts_l, index=sts_l.index(doc_it["status_analise"]) if doc_it["status_analise"] in sts_l else 0)
                            vcur = datetime.strptime(doc_it["data_validade"], "%Y-%m-%d").date() if doc_it.get("data_validade") else None
                            nval = ed2.date_input("Validade", value=vcur, format="DD/MM/YYYY")
                            nobs = ed3.text_input("Motivo da Pendência / Observação", value=doc_it.get("observacao") or "")
                            ed4.write("")
                            if ed4.form_submit_button("💾 Salvar", use_container_width=True):
                                atualizar_doc_dossie_db(doc_it["id"], n_st, doc_it.get("data_emissao"), nval.isoformat() if nval else None, nobs)
                                st.rerun()

    if grp_ativo == "IMOVEL" and not filtro_chk.startswith("🚨"):
        st.divider()
        with st.expander("🌱 Agro Brasil + Sustentável (MAPA / RASOE) — Autorização de Representante", expanded=False):
            st.markdown(f"**Portal:** [agrobrasil.agricultura.gov.br](https://agrobrasil.agricultura.gov.br) | **CAR:** `{d.get('imovel_car') or 'Não informado'}` | **Vendedor:** `{fmt_doc(d.get('vendedor_cpf_cnpj')) or 'Não informado'}`")
            ca1, ca2 = st.columns(2)
            cpf_rep = ca1.text_input("CPF Representante Regularize", key="abs_cpf_rep")
            nome_rep = ca2.text_input("Nome Representante", value=d.get("ater_tecnico") or EMPRESA_ATUAL["nome_fantasia"], key="abs_nome_rep")
            st.code(gerar_mensagem_whatsapp_representante_abs(d, cpf_rep, nome_rep), language=None)
            rasoe_docs = [x for x in docs_atuais if "RASOE" in x["tipo_documento"]]
            if rasoe_docs:
                pends_r = (rasoe_docs[0].get("analise_ia") or {}).get("pendencias") or []
                if pends_r:
                    st.dataframe(pd.DataFrame(mapear_plano_correcao_abs(pends_r)), use_container_width=True, hide_index=True)


# ============================================================================
# ABA 3: PROJETO TÉCNICO (CULTURA × ÁREA + SIB AUTOMÁTICO + FLUXO 10 ANOS)
# ============================================================================
elif aba_id == "projeto":
    st.subheader("🌾 Montador Ágil de Projeto Técnico PNCF (Cultura × Área Utilizada)")

    with st.form(f"form_uso_solo_v4_{form_tag}", enter_to_submit=False):
        st.markdown("#### 1. Uso do Solo do Imóvel")
        s1, s2, s3, s4 = st.columns(4)
        a_tot = s1.number_input("Área Total (ha)", min_value=0.0, step=0.5, value=float(d.get("imovel_area_ha") or 0.0), format="%.2f")
        a_rl = s2.number_input("Reserva Legal (ha)", min_value=0.0, step=0.2, value=float(d.get("uso_solo_rl_ha") or 0.0), format="%.2f")
        a_app = s3.number_input("APP (ha)", min_value=0.0, step=0.2, value=float(d.get("uso_solo_app_ha") or 0.0), format="%.2f")
        a_bnf = s4.number_input("Sede / Estradas (ha)", min_value=0.0, step=0.1, value=float(d.get("uso_solo_benfeitorias_ha") or 0.0), format="%.2f")
        us_b1, us_b2 = st.columns(2)
        ok_solo = us_b1.form_submit_button("✅ Atualizar Uso do Solo", use_container_width=True)
        ok_rl20 = us_b2.form_submit_button("📐 Calcular 20% Reserva Legal (MG)", use_container_width=True)

    if ok_solo or ok_rl20:
        d["imovel_area_ha"] = a_tot
        d["uso_solo_rl_ha"] = round(a_tot * 0.20, 2) if ok_rl20 else a_rl
        d["uso_solo_app_ha"] = a_app
        d["uso_solo_benfeitorias_ha"] = a_bnf
        resetar_forms_visuais()
        st.rerun()

    pt_calc = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)
    us = pt_calc["uso_solo"]
    u1, u2, u3, u4 = st.columns(4)
    u1.metric("Área Útil Agrícola", f"{us['area_util_ha']:.2f} ha", f"RL: {us['rl_pct']:.1f}%")
    u2.metric("Área nas Culturas", f"{us['area_alocada_ha']:.2f} ha")
    u3.metric("Saldo Livre", f"{us['saldo_area_ha']:.2f} ha")
    u4.metric("Mão de Obra", f"{pt_calc['totais_plenos']['mao_obra_dh_ano']:.0f} DH/ano", f"≈ {pt_calc['totais_plenos']['uth_estimada']:.1f} UTH")

    for al_s in us["alertas_solo"]:
        st.warning(f"⚠️ {al_s}")

    st.divider()
    st.markdown("#### 2. Culturas / Atividades e Área a Utilizar (ha)")
    with st.form(f"form_add_cult_v4_{form_tag}", enter_to_submit=False):
        ad1, ad2, ad3 = st.columns([2.6, 1.0, 1.2])
        nova_cult = ad1.selectbox("Escolher Cultura / Atividade (MG)", list(CATALOGO_CULTURAS_PNCF.keys()))
        area_sug = max(0.5, round(us["saldo_area_ha"], 2)) if us["saldo_area_ha"] > 0 else 2.0
        nova_area = ad2.number_input("Área (ha)", min_value=0.1, max_value=500.0, step=0.5, value=float(area_sug), format="%.2f")
        ad3.write("")
        if ad3.form_submit_button("➕ Adicionar Cultura", type="primary", use_container_width=True):
            d.setdefault("projeto_culturas", []).append(criar_item_cultura_padrao(nova_cult, nova_area))
            resetar_forms_visuais()
            st.rerun()

    lista_cult = d.get("projeto_culturas") or []
    df_cult = pd.DataFrame(lista_cult) if lista_cult else pd.DataFrame(columns=["cultura", "area_ha", "unidade", "produtividade_ha", "preco_unitario", "custo_ha_ano", "mao_obra_dh_ha"])
    with st.form(f"form_tab_cult_v4_{form_tag}", enter_to_submit=False):
        df_cult_edit = st.data_editor(
            df_cult, num_rows="dynamic", use_container_width=True, hide_index=True,
            column_config={
                "cultura": st.column_config.SelectboxColumn("Cultura / Atividade", options=list(CATALOGO_CULTURAS_PNCF.keys()), width="large"),
                "area_ha": st.column_config.NumberColumn("Área (ha)", min_value=0.0, step=0.25, format="%.2f"),
                "unidade": st.column_config.TextColumn("Unidade", width="small"),
                "produtividade_ha": st.column_config.NumberColumn("Prod./ha", min_value=0.0, format="%.1f"),
                "preco_unitario": st.column_config.NumberColumn("Preço Unit. (R$)", min_value=0.0, format="R$ %.2f"),
                "custo_ha_ano": st.column_config.NumberColumn("COE/ha/ano (R$)", min_value=0.0, format="R$ %.2f"),
                "mao_obra_dh_ha": st.column_config.NumberColumn("DH/ha", min_value=0.0, format="%.0f"),
            },
            key=f"editor_culturas_v4_{form_tag}",
        )
        if st.form_submit_button("✅ Aplicar Alterações da Tabela de Culturas", use_container_width=True):
            cult_limpas = []
            for _, row_c in df_cult_edit.iterrows():
                nm_c = str(row_c.get("cultura") or "").strip()
                if not nm_c:
                    continue
                ref_c = CATALOGO_CULTURAS_PNCF.get(nm_c, {})
                cult_limpas.append({
                    "cultura": nm_c,
                    "area_ha": float(row_c.get("area_ha") or 0.0),
                    "unidade": str(row_c.get("unidade") or ref_c.get("unidade", "un")),
                    "produtividade_ha": float(row_c.get("produtividade_ha") or ref_c.get("produtividade_padrao", 0.0)),
                    "preco_unitario": float(row_c.get("preco_unitario") or ref_c.get("preco_unitario_padrao", 0.0)),
                    "custo_ha_ano": float(row_c.get("custo_ha_ano") or ref_c.get("custo_ha_ano", 0.0)),
                    "mao_obra_dh_ha": float(row_c.get("mao_obra_dh_ha") or ref_c.get("mao_obra_dh_ha", 20.0)),
                })
            d["projeto_culturas"] = cult_limpas
            resetar_forms_visuais()
            st.rerun()

    st.divider()
    with st.form(f"form_fin_pncf_v4_{form_tag}", enter_to_submit=False):
        st.markdown("#### 3. Composição Financeira (SAT + SIB + ATER — Teto R$ 306.044,77) & Família")
        f1, f2, f3 = st.columns(3)
        v_sat = f1.number_input("SAT — Aquisição da Terra (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_sat_terra") or 0.0), format="%.2f")
        v_sib = f2.number_input("SIB — Investimentos Básicos (R$)", min_value=0.0, step=1000.0, value=float(d.get("valor_sib_investimentos") or 0.0), format="%.2f")
        v_ac = f3.number_input("Despesas Acessórias (ITBI/Cartório/Geo)", min_value=0.0, step=500.0, value=float(d.get("valor_despesas_acessorias") or 0.0), format="%.2f")

        f4, f5, f6, f7 = st.columns(4)
        v_ap = f4.number_input("ATER Projeto (teto R$ 7.000)", min_value=0.0, step=500.0, value=float(d.get("valor_ater_projeto") or 0.0), format="%.2f")
        v_at = f5.number_input("ATER PAT 5 anos (teto R$ 12.500)", min_value=0.0, step=500.0, value=float(d.get("valor_ater_pat") or 0.0), format="%.2f")
        v_prz = f6.number_input("Prazo (máx. 25 anos)", min_value=1, max_value=25, value=int(d.get("prazo_anos") or 25))
        v_car = f7.number_input("Carência (máx. 36 meses)", min_value=0, max_value=36, value=int(d.get("carencia_meses") or 36))

        cv1, cv2, cv3 = st.columns([1.2, 1.2, 1.8])
        v_cv = cv1.number_input("Custo Vida Familiar (R$/ano)", min_value=0.0, step=1000.0, value=float(d.get("custo_vida_familiar_anual") or 18000.0), format="%.2f")
        v_or = cv2.number_input("Outras Rendas (R$/ano)", min_value=0.0, step=1000.0, value=float(d.get("outras_rendas_familiares_anuais") or 0.0), format="%.2f")
        v_disp = cv3.checkbox("Exceção Ofício Circular MDA nº 6/2025 (SIB < 10%)", value=bool(d.get("dispensa_sib_oficio_6_2025")))

        with st.expander("🏛️ ATER (CET / RT / ART), CMDRS e Etapa de Tramitação", expanded=False):
            a1, a2, a3, a4 = st.columns(4)
            ae = a1.text_input("Entidade ATER", value=d.get("ater_entidade", EMPRESA_ATUAL["nome_fantasia"]))
            acet = a2.text_input("Nº CET", value=d.get("ater_cet", ""))
            atec = a3.text_input("Responsável Técnico", value=d.get("ater_tecnico", ""))
            areg = a4.text_input("CREA / CFTA", value=d.get("ater_registro", ""))
            a5, a6, a7, a8 = st.columns(4)
            aart = a5.text_input("Nº ART / TRT", value=d.get("ater_art_numero", ""))
            acmd = a6.selectbox("CMDRS", ["Pendente", "Solicitado", "Aprovado com Ata Anexada"], index=["Pendente", "Solicitado", "Aprovado com Ata Anexada"].index(d.get("cmdrs_status", "Pendente")) if d.get("cmdrs_status") in ["Pendente", "Solicitado", "Aprovado com Ata Anexada"] else 0)
            aprt = a7.text_input("Protocolo Gov.br", value=d.get("protocolo_govbr", ""))
            aetp = a8.selectbox("Etapa Tramitação", ETAPAS_TRAMITACAO_PNCF, index=ETAPAS_TRAMITACAO_PNCF.index(d["etapa_tramitacao"]) if d["etapa_tramitacao"] in ETAPAS_TRAMITACAO_PNCF else 0)

        bf1, bf2, bf3 = st.columns(3)
        ok_fin = bf1.form_submit_button("💾 Salvar e Recalcular Viabilidade", type="primary", use_container_width=True)
        ok_sib_auto = bf2.form_submit_button("⚡ Sugerir SIB Automático (10%–50%)", use_container_width=True)
        ok_ater_teto = bf3.form_submit_button("📐 Aplicar Tetos ATER (7 mil + 12,5 mil)", use_container_width=True)

    if ok_fin or ok_sib_auto or ok_ater_teto:
        d.update({
            "valor_sat_terra": v_sat, "valor_sib_investimentos": v_sib, "valor_despesas_acessorias": v_ac,
            "valor_ater_projeto": 7000.0 if ok_ater_teto else v_ap,
            "valor_ater_pat": 12500.0 if ok_ater_teto else v_at,
            "prazo_anos": v_prz, "carencia_meses": v_car,
            "custo_vida_familiar_anual": v_cv, "outras_rendas_familiares_anuais": v_or,
            "dispensa_sib_oficio_6_2025": v_disp,
            "ater_entidade": ae, "ater_cet": acet, "ater_tecnico": atec, "ater_registro": areg,
            "ater_art_numero": aart, "cmdrs_status": acmd, "protocolo_govbr": aprt, "etapa_tramitacao": aetp,
        })
        if ok_sib_auto:
            sug = sugerir_sib_automatico(d, d["projeto_culturas"], PARAMS_PNCF_ATUAL)
            d["projeto_sib_itens"] = sug["itens_sib"]
            d["valor_sib_investimentos"] = sug["total_sib_sugerido"]
        if d.get("id"):
            salvar_dossie_db(d, silencioso=True)
        resetar_forms_visuais()
        st.rerun()

    if d.get("projeto_sib_itens"):
        with st.expander(f"🛠️ Itens Detalhados do SIB ({len(d['projeto_sib_itens'])} itens)", expanded=False):
            st.dataframe(pd.DataFrame(d["projeto_sib_itens"]), use_container_width=True, hide_index=True)

    pt_live = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)
    fl = avaliar_enquadramento_pncf(d, docs_atuais, PARAMS_PNCF_ATUAL)["resumo_financeiro"]

    st.divider()
    if pt_live["status_viabilidade"] == "VIÁVEL ECONOMICAMENTE":
        st.success(f"✅ **PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio: **{pt_live['icd_medio']:.2f}x**")
    elif "AJUSTADA" in pt_live["status_viabilidade"] or "PENDENTE" in pt_live["status_viabilidade"]:
        st.warning(f"⚠️ **PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio: **{pt_live['icd_medio']:.2f}x**")
    else:
        st.error(f"⛔ **PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio: **{pt_live['icd_medio']:.2f}x**")

    km1, km2, km3, km4 = st.columns(4)
    km1.metric("Total Financiado", fmt_moeda(fl["total_financiado"]), f"SIB: {fl['sib_pct']:.1f}% | Saldo teto: {fmt_moeda(fl['saldo_teto'])}")
    km2.metric("Receita Bruta (Plena)", fmt_moeda(pt_live["totais_plenos"]["receita_bruta"]), f"Margem: {fmt_moeda(pt_live['totais_plenos']['margem_liquida'])}")
    km3.metric("Parcela PNCF c/ Bônus", fmt_moeda(pt_live["parcela_anual_com_bonus"]), f"Cheia: {fmt_moeda(pt_live['parcela_anual_cheia'])}")
    km4.metric("ICD Médio (Amort.)", f"{pt_live['icd_medio']:.2f}x", f"Carência: {pt_live['anos_carencia']} ano(s)")

    df_fc = pd.DataFrame(pt_live["fluxo_10_anos"])
    if not df_fc.empty and pt_live["totais_plenos"]["receita_bruta"] > 0:
        df_chart = df_fc.set_index("ano")[["receita_bruta", "custo_operacional", "parcela_pncf_bonus", "saldo_liquido"]]
        df_chart.columns = ["Receita Bruta", "Custo Operacional", "Parcela PNCF", "Saldo Líquido"]
        st.bar_chart(df_chart, height=250)
        with st.expander("📊 Tabela Fluxo de Caixa (10 Anos) & Cronograma PAT (5 Anos)", expanded=False):
            st.dataframe(df_fc, use_container_width=True, hide_index=True)
            st.dataframe(pd.DataFrame(pt_live["cronograma_pat"]), use_container_width=True, hide_index=True)

    ex1, ex2, ex3 = st.columns(3)
    if ex1.button("🤖 Redigir Justificativa Agronômica IA", use_container_width=True):
        with st.spinner("🤖 Redigindo justificativa..."):
            ok_j, res_j, err_j, mod_j = gerar_justificativa_projeto_tecnico_ia(d, pt_live, obter_chave_gemini())
        if ok_j and isinstance(res_j, dict):
            d["projeto_justificativa_ia"] = res_j
            if d.get("id"):
                salvar_dossie_db(d, silencioso=True)
            st.success(f"Justificativa gerada ({mod_j})!")
        else:
            st.warning(err_j)
    if ex2.button("📄 Gerar PDF do Projeto Técnico", type="primary", use_container_width=True):
        st.session_state["_pt_pdf_bytes"] = gerar_pdf_pncf_bytes(d, [DOCS_PDF_DISPONIVEIS[1]], docs_atuais, EMPRESA_ATUAL)
    if ex3.button("📊 Gerar Excel do Projeto (.xlsx)", use_container_width=True):
        st.session_state["_pt_xlsx_bytes"] = gerar_excel_projeto_tecnico(d, pt_live)

    dl_c1, dl_c2 = st.columns(2)
    if st.session_state.get("_pt_pdf_bytes"):
        dl_c1.download_button(
            "⬇️ Baixar PDF Projeto Técnico",
            data=st.session_state["_pt_pdf_bytes"],
            file_name=f"Projeto_Tecnico_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.pdf",
            mime="application/pdf", use_container_width=True,
        )
    if st.session_state.get("_pt_xlsx_bytes", "_rel_pend_pdf", "_rel_pend_xlsx"):
        dl_c2.download_button(
            "⬇️ Baixar Excel Projeto (.xlsx)",
            data=st.session_state["_pt_xlsx_bytes"],
            file_name=f"Projeto_Tecnico_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
        )


# ============================================================================
# ABA 4: GEORREFERENCIAMENTO & CAR (SIRGAS 2000 UTM)
# ============================================================================
elif aba_id == "geo":
    st.subheader("🗺️ Georreferenciamento do Imóvel Rural (CAR ZIP, KML, Mapa & SIRGAS 2000)")
    g1, g2 = st.columns(2)
    with g1:
        up_car = st.file_uploader("📥 Importar ZIP do CAR (Shapefile SICAR)", type=["zip"], key="up_car_v4")
        if up_car and st.button("🔄 Importar CAR e Preencher Uso do Solo", type="primary"):
            camadas = importar_todas_camadas_car_zip(up_car.name, up_car.getvalue())
            if camadas:
                d["camadas_car"] = camadas
                perims = [c for c in camadas if c.get("camada_tipo") == "PERIMETRO_CAR"]
                rls = [c for c in camadas if c.get("camada_tipo") == "RESERVA_LEGAL"]
                apps = [c for c in camadas if c.get("camada_tipo") == "APP"]
                if perims:
                    d["glebas_kml"] = perims
                    d["imovel_area_ha"] = round(sum(float(c.get("area_ha") or 0) for c in perims), 2)
                if rls:
                    d["uso_solo_rl_ha"] = round(sum(float(c.get("area_ha") or 0) for c in rls), 2)
                if apps:
                    d["uso_solo_app_ha"] = round(sum(float(c.get("area_ha") or 0) for c in apps), 2)
                if d.get("id"):
                    salvar_dossie_db(d, silencioso=True)
                resetar_forms_visuais()
                st.success(f"✅ {len(camadas)} camada(s) importada(s) e Uso do Solo atualizado!")
                st.rerun()
    with g2:
        with st.form("form_busca_geo_v4", enter_to_submit=True):
            busca_loc = st.text_input("🔎 Centralizar Mapa por Município / Coordenada", value=f"{d.get('imovel_municipio', '')}, {d.get('imovel_uf', 'MG')}".strip(", "))
            if st.form_submit_button("📍 Buscar Coordenada"):
                res_loc = buscar_coordenada_local_online(busca_loc)
                if res_loc:
                    st.session_state["_geo_centro"] = (res_loc[0], res_loc[1])

    centro_lat, centro_lon, zoom_ini = resolver_centro_inicial_mapa(
        d.get("glebas_kml") or [], d.get("camadas_car") or [],
        d.get("sede_regularize") or "", d.get("imovel_municipio") or "",
    )
    if st.session_state.get("_geo_centro"):
        centro_lat, centro_lon = st.session_state["_geo_centro"]

    if TEM_FOLIUM_INTERATIVO:
        m = folium.Map(location=[centro_lat, centro_lon], zoom_start=zoom_ini, tiles=None)
        folium.TileLayer(tiles="https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", attr="Google Hybrid", name="Satélite Google").add_to(m)
        for cam in (d.get("camadas_car") or []):
            pts_c = cam.get("coordenadas") or []
            if len(pts_c) >= 3:
                folium.Polygon(locations=pts_c, color=cam.get("cor", "#0284C7"), fill=True, fill_opacity=0.15, tooltip=f"{cam.get('nome')} ({cam.get('area_ha', 0):.2f} ha)").add_to(m)
        for gl in (d.get("glebas_kml") or []):
            pts_g = gl.get("coordenadas") or []
            if len(pts_g) >= 3:
                folium.Polygon(locations=pts_g, color="#16A34A", fill=True, fill_opacity=0.25, tooltip=f"{gl.get('nome', 'Gleba')} ({gl.get('area_ha', 0):.2f} ha)").add_to(m)
        FoliumDraw(export=False, draw_options={"polygon": True, "polyline": False, "rectangle": True, "circle": False, "marker": False, "circlemarker": False}).add_to(m)
        FoliumMeasure().add_to(m)
        out_map = st_folium(m, height=410, width=None, key="mapa_pncf_v4")
        if out_map and out_map.get("last_active_drawing"):
            tipo_g, coords_g = extrair_geometria_desenho_folium(out_map["last_active_drawing"])
            if tipo_g == "Polígono" and coords_g and st.button("➕ Salvar Polígono Desenhado", type="primary"):
                a_ha, p_m, clat, clon = calcular_metricas_gleba_geo(coords_g, "Polígono")
                d.setdefault("glebas_kml", []).append({
                    "nome": f"{d.get('imovel_nome') or 'Imóvel PNCF'} — Gleba {len(d.get('glebas_kml') or []) + 1}",
                    "tipo": "Polígono", "coordenadas": coords_g, "area_ha": a_ha, "perimetro_m": p_m,
                    "centro_lat": clat, "centro_lon": clon, "vertices": len(coords_g), "arquivo_origem": "Satélite",
                })
                if d.get("id"):
                    salvar_dossie_db(d, silencioso=True)
                st.rerun()
    else:
        components.html(montar_html_mapa_satelite_avancado(d.get("glebas_kml") or [], d.get("camadas_car") or [], centro_lat, centro_lon, zoom_ini), height=440)

    glebas = d.get("glebas_kml") or []
    if glebas:
        val_sicor = validar_glebas_sicor(glebas, d.get("camadas_car") or [])
        st.info(f"**Validação SICOR:** {val_sicor['status_rotulo']} | Área demarcada: **{val_sicor['area_demarcada_ha']:.2f} ha**")
        e1, e2, e3, e4, e5 = st.columns(5)
        e1.download_button("⬇️ KML", data=gerar_kml_completo(glebas, d.get("camadas_car")), file_name="imovel_pncf.kml", use_container_width=True)
        e2.download_button("⬇️ KMZ", data=gerar_kmz_google_earth(glebas, d.get("camadas_car")), file_name="imovel_pncf.kmz", use_container_width=True)
        e3.download_button("⬇️ Shapefile SIRGAS", data=gerar_shapefile_zip_sirgas2000(glebas, "imovel_pncf"), file_name="imovel_pncf_sirgas2000.zip", use_container_width=True)
        if e4.button("⬇️ Excel UTM", use_container_width=True):
            st.session_state["_utm_xlsx"] = gerar_excel_vertices_utm(glebas, {"cliente_nome": d.get("beneficiario_nome"), "numero_car": d.get("imovel_car"), "imovel_beneficiado_texto": d.get("imovel_nome")})
        if e5.button("🗑️ Limpar", use_container_width=True):
            d["glebas_kml"] = []
            if d.get("id"):
                salvar_dossie_db(d, silencioso=True)
            st.rerun()
        if st.session_state.get("_utm_xlsx"):
            st.download_button("📥 Baixar Excel Vértices UTM", data=st.session_state["_utm_xlsx"], file_name="vertices_utm_pncf.xlsx")


# ============================================================================
# ABA 5: 8 PDFs P&B REGULARIZE, EXCEL & PACOTE ZIP OBTER CRÉDITO
# ============================================================================
elif aba_id == "pdfs":
    st.subheader("🖨️ Impressão de PDFs Oficiais (100% P&B com Marca d'Água) & Pacote Gov.br")
    selecionados = st.multiselect("Selecione os documentos para o PDF:", DOCS_PDF_DISPONIVEIS, default=DOCS_PDF_DISPONIVEIS[:4])

    c1, c2, c3 = st.columns(3)
    if c1.button("📄 Gerar PDF Oficial PNCF", type="primary", use_container_width=True):
        with st.spinner("Gerando PDF..."):
            st.session_state["_pdf_pronto"] = gerar_pdf_pncf_bytes(d, selecionados or [DOCS_PDF_DISPONIVEIS[0]], docs_atuais, EMPRESA_ATUAL)
    if c2.button("📊 Gerar Excel do Projeto Técnico", use_container_width=True):
        with st.spinner("Gerando Excel..."):
            res_pt = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)
            st.session_state["_xlsx_pronto"] = gerar_excel_projeto_tecnico(d, res_pt)
    if c3.button("📦 Montar Pacote ZIP Gov.br (4 Pastas)", use_container_width=True, disabled=not d.get("id")):
        with st.spinner("Montando pacote ZIP com todos os arquivos..."):
            docs_b = listar_todos_docs_com_bytes_para_zip(d["id"])
            st.session_state["_zip_pronto"] = gerar_zip_pacote_obter_credito(d, docs_b)

    slug_nome = re.sub(r"[^a-zA-Z0-9]+", "_", d.get("beneficiario_nome") or "Regularize")
    d1, d2, d3 = st.columns(3)
    if st.session_state.get("_pdf_pronto"):
        d1.download_button("⬇️ Baixar PDF Gerado", data=st.session_state["_pdf_pronto"], file_name=f"Dossie_PNCF_{slug_nome}.pdf", mime="application/pdf", use_container_width=True)
    if st.session_state.get("_xlsx_pronto"):
        d2.download_button("⬇️ Baixar Excel Projeto", data=st.session_state["_xlsx_pronto"], file_name=f"Projeto_Tecnico_PNCF_{slug_nome}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    if st.session_state.get("_zip_pronto"):
        d3.download_button("⬇️ Baixar Pacote ZIP Completo", data=st.session_state["_zip_pronto"], file_name=f"Pacote_ObterCredito_{slug_nome}.zip", mime="application/zip", use_container_width=True)


# ============================================================================
# ABA 6: HISTÓRICO & CARTEIRA DE DOSSIÊS
# ============================================================================
elif aba_id == "historico":
    st.subheader("🗂️ Carteira de Dossiês PNCF")
    rows = listar_historico_dossies_db()
    if not rows:
        st.info("Nenhum dossiê PNCF cadastrado ainda.")
    else:
        df = pd.DataFrame(rows, columns=[
            "ID", "Unidade", "Linha PNCF", "Beneficiário", "CPF", "Imóvel",
            "Município", "UF", "Valor Total (R$)", "Etapa", "Status", "Atualizado Em", "Criado Por",
        ])
        if SISTEMA_ATUAL.get("restringir_dados_por_unidade") and not eh_master and st.session_state.get("usuario_perfil") != "ADMIN":
            df = df[df["Unidade"] == st.session_state["usuario_sede"]]
        if not tem_permissao("ver_historico_todos"):
            df = df[df["Criado Por"].str.lower() == usuario_atual.lower()]

        f1, f2, f3 = st.columns(3)
        busca = f1.text_input("🔎 Buscar Beneficiário, CPF ou Imóvel")
        f_linha = f2.multiselect("Modalidade", list(LINHAS_PNCF_2026.keys()))
        f_status = f3.multiselect("Status", STATUS_DOSSIE_OPCOES)
        if busca:
            m = df["Beneficiário"].str.contains(busca, case=False, na=False) | df["CPF"].str.contains(busca, case=False, na=False) | df["Imóvel"].str.contains(busca, case=False, na=False)
            df = df[m]
        if f_linha:
            df = df[df["Linha PNCF"].isin(f_linha)]
        if f_status:
            df = df[df["Status"].isin(f_status)]

        st.dataframe(df.drop(columns=["Criado Por"]), use_container_width=True, hide_index=True)

        if not df.empty:
            opcs = {f"#{r['ID']} — {r['Beneficiário']} ({r['Linha PNCF']} | {r['Município']}/{r['UF']})": int(r["ID"]) for _, r in df.iterrows()}
            sel = st.selectbox("Selecionar dossiê:", list(opcs.keys()))
            c_h1, c_h2, c_h3 = st.columns(3)
            if c_h1.button("📂 Abrir Dossiê", type="primary", use_container_width=True):
                carregado = carregar_dossie_db(opcs[sel])
                if carregado:
                    st.session_state["dossie_atual"] = carregado
                    resetar_forms_visuais()
                    for k_tmp in ("_pdf_pronto", "_xlsx_pronto", "_zip_pronto", "_pt_pdf_bytes", "_pt_xlsx_bytes", "_rel_pend_pdf", "_rel_pend_xlsx"):
                        st.session_state.pop(k_tmp, None)
                    st.session_state["_aba_id"] = "cadastro"
                    st.rerun()
            if tem_permissao("exportar_excel") and c_h2.button("📊 Preparar Excel Carteira", use_container_width=True):
                bio = io.BytesIO()
                df.to_excel(bio, index=False)
                st.session_state["_hist_xlsx"] = bio.getvalue()
            if tem_permissao("excluir_dossie") and c_h3.button("🗑️ Excluir Dossiê", use_container_width=True):
                did_del = opcs[sel]
                with engine.begin() as conn:
                    conn.execute(text("DELETE FROM pncf_dossies WHERE id=:id"), {"id": did_del})
                listar_historico_dossies_db.clear()
                registrar_auditoria("EXCLUIR_DOSSIE_PNCF", f"ID {did_del}")
                if d.get("id") == did_del:
                    st.session_state["dossie_atual"] = dossie_vazio()
                    resetar_forms_visuais()
                st.rerun()
            if st.session_state.get("_hist_xlsx"):
                st.download_button("⬇️ Baixar Excel da Carteira", data=st.session_state["_hist_xlsx"], file_name="carteira_pncf_regularize.xlsx")


# ============================================================================
# ABA 7: ADMINISTRAÇÃO (USUÁRIOS + CONFIGURAÇÕES INICIAIS)
# ============================================================================
elif aba_id == "admin" and (tem_permissao("gerenciar_usuarios") or eh_master):
    st.subheader("⚙️ Administração & Configurações Iniciais do Sistema PNCF")
    tabs_adm = ["🔐 Usuários"] + (["🏢 Empresa, Unidade & CET", "📐 Tetos PNCF", "📜 Auditoria"] if eh_master else [])
    t_obj = st.tabs(tabs_adm)

    with t_obj[0]:
        with engine.connect() as conn:
            usrs = conn.execute(text("SELECT email, nome, perfil, sede_unidade, ativo, ultimo_acesso FROM pncf_usuarios ORDER BY email")).fetchall()
        st.dataframe(pd.DataFrame(usrs, columns=["E-mail", "Nome", "Perfil", "Unidade", "Ativo", "Último Acesso"]), use_container_width=True, hide_index=True)
        with st.form("form_usr_v4", enter_to_submit=False):
            u1, u2, u3, u4 = st.columns(4)
            u_email = u1.text_input("E-mail *").strip().lower()
            u_nome = u2.text_input("Nome Completo *")
            u_perfil = u3.selectbox("Perfil", list(PERFIS_AUTORIZACAO.keys()))
            u_sede = u4.selectbox("Unidade Regularize", list(SEDES_REGULARIZE.keys()))
            u_senha = st.text_input("Senha *", type="password")
            if st.form_submit_button("💾 Salvar Usuário", type="primary"):
                if u_email and u_senha:
                    with engine.begin() as conn:
                        conn.execute(
                            text("""
                                INSERT INTO pncf_usuarios (email, nome, senha_hash, perfil, sede_unidade, ativo, permissoes, criado_por)
                                VALUES (:e, :n, :h, :p, :s, TRUE, CAST(:pm AS JSONB), :cp)
                                ON CONFLICT (email) DO UPDATE SET nome=EXCLUDED.nome, senha_hash=EXCLUDED.senha_hash,
                                perfil=EXCLUDED.perfil, sede_unidade=EXCLUDED.sede_unidade, permissoes=EXCLUDED.permissoes
                            """),
                            {"e": u_email, "n": u_nome or u_email, "h": gerar_hash_senha(u_senha), "p": u_perfil, "s": u_sede, "pm": json.dumps(PERFIS_AUTORIZACAO[u_perfil]["permissoes"]), "cp": usuario_atual},
                        )
                    st.success("Usuário salvo!")
                    st.rerun()

    if eh_master:
        with t_obj[1]:
            with st.form("form_emp_v4", enter_to_submit=False):
                e1, e2 = st.columns(2)
                nf = e1.text_input("Nome Fantasia", value=EMPRESA_ATUAL.get("nome_fantasia", ""))
                rs = e2.text_input("Razão Social", value=EMPRESA_ATUAL.get("razao_social", ""))
                e3, e4, e5 = st.columns(3)
                cnpj = e3.text_input("CNPJ", value=EMPRESA_ATUAL.get("cnpj", ""))
                tels = e4.text_input("Telefones", value=EMPRESA_ATUAL.get("telefones", ""))
                sedes_l = list(SEDES_REGULARIZE.keys())
                sede_pad = e5.selectbox("Unidade Padrão Novos Dossiês", sedes_l, index=sedes_l.index(EMPRESA_ATUAL.get("sede_padrao", sedes_l[1])) if EMPRESA_ATUAL.get("sede_padrao") in sedes_l else 1)
                endc = st.text_input("Endereço Completo", value=EMPRESA_ATUAL.get("endereco_completo", ""))
                e6, e7, e8 = st.columns(3)
                cet = e6.text_input("Registro CET Padrão", value=EMPRESA_ATUAL.get("registro_cet", ""))
                rt = e7.text_input("Responsável Técnico Padrão", value=EMPRESA_ATUAL.get("responsavel_tecnico_padrao", ""))
                cr = e8.text_input("CREA / CFTA Padrão", value=EMPRESA_ATUAL.get("crea_cfta_padrao", ""))
                if st.form_submit_button("💾 Salvar Configurações da Empresa", type="primary"):
                    novo_emp = dict(EMPRESA_ATUAL)
                    novo_emp.update({
                        "nome_fantasia": nf, "razao_social": rs, "cnpj": cnpj, "telefones": tels,
                        "sede_padrao": sede_pad, "endereco_completo": endc,
                        "registro_cet": cet, "responsavel_tecnico_padrao": rt, "crea_cfta_padrao": cr,
                    })
                    salvar_config_sistema("empresa", novo_emp, "ATUALIZAR_EMPRESA")
                    st.success("Configurações atualizadas!")
                    st.rerun()

        with t_obj[2]:
            with st.form("form_par_v4", enter_to_submit=False):
                p1, p2, p3 = st.columns(3)
                teto_f = p1.number_input("Teto Financiamento PNCF (R$)", value=float(PARAMS_PNCF_ATUAL["teto_financiamento"]), step=1000.0, format="%.2f")
                teto_a = p2.number_input("Teto ATER Total (R$)", value=float(PARAMS_PNCF_ATUAL["ater_teto_total"]), step=500.0, format="%.2f")
                aviso = p3.text_input("Aviso Global Equipe", value=SISTEMA_ATUAL.get("aviso_equipe", ""))
                restr_u = st.checkbox("Restringir Histórico por Unidade", value=bool(SISTEMA_ATUAL.get("restringir_dados_por_unidade", True)))
                if st.form_submit_button("💾 Salvar Parâmetros", type="primary"):
                    np = dict(PARAMS_PNCF_ATUAL)
                    np.update({"teto_financiamento": teto_f, "ater_teto_total": teto_a})
                    ns = dict(SISTEMA_ATUAL)
                    ns.update({"aviso_equipe": aviso, "restringir_dados_por_unidade": restr_u})
                    salvar_config_sistema("parametros_pncf", np, "ATUALIZAR_PARAMETROS_PNCF")
                    salvar_config_sistema("sistema", ns, "ATUALIZAR_SISTEMA")
                    st.success("Parâmetros atualizados!")
                    st.rerun()

        with t_obj[3]:
            with engine.connect() as conn:
                logs = conn.execute(text("SELECT data_hora, usuario_email, acao, detalhes FROM pncf_auditoria ORDER BY id DESC LIMIT 100")).fetchall()
            st.dataframe(pd.DataFrame(logs, columns=["Data/Hora", "Usuário", "Ação", "Detalhes"]), use_container_width=True, hide_index=True)
