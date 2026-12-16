# ============================================================================
# ARQUIVO: app.py (Versão 2.0 PNCF — Regularize Assessoria Rural)
# O QUE ESTE ARQUIVO FAZ:
#   Sistema web ágil, multiusuário e completo para Cadastro, Análise Documental
#   com IA, Montagem de Projeto Técnico por Cultura e Área Útil (SAT/SIB/PAT +
#   Fluxo de Caixa 10 Anos), Georreferenciamento (CAR/KML/SIRGAS 2000) e
#   Emissão de PDFs/ZIP para o Programa Nacional de Crédito Fundiário (PNCF).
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
    analisar_documento_pncf_gemini,
    avaliar_enquadramento_pncf,
    gerar_justificativa_projeto_tecnico_ia,
    gerar_mensagem_whatsapp_pendencias_pncf,
    gerar_mensagem_whatsapp_representante_abs,
    gerar_parecer_consolidado_pncf_ia,
    identificar_documento_pncf,
    mapear_plano_correcao_abs,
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
    limpar_vertices_duplicados_glebas,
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
# 1. CONFIGURAÇÃO DA PÁGINA E IDENTIDADE VISUAL REGULARIZE (BASE V47)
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
        padding-top: 3.7rem !important;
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
        top: 3.45rem !important;
        z-index: 999 !important;
        background-color: #FFFFFF !important;
        padding: 0.45rem 0.25rem 0.55rem 0.25rem !important;
        margin-bottom: 0.75rem !important;
        border-bottom: 2px solid #CBD5E1 !important;
        box-shadow: 0 4px 10px -4px rgba(15, 23, 42, 0.14) !important;
    }
    div[class*="st-key-btn_nav_"] button {
        border-radius: 9px !important;
        padding: 0.42rem 0.2rem !important;
        min-height: 2.5rem !important;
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
# 2. CONEXÃO POSTGRESQL (SUPABASE) E TABELAS ISOLADAS PNCF
# ============================================================================
@st.cache_resource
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

    return eng


engine = conectar_banco()


# ============================================================================
# 3. SEGURANÇA, USUÁRIOS, ADMIN MASTER E CONFIGURAÇÕES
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


def garantir_admin_master_db():
    senha_padrao = str(st.secrets.get("ADMIN_PASSWORD", "Regularize27pncf")).strip()
    email_master = ADMIN_MASTER_EMAILS[0].lower()
    try:
        with engine.begin() as conn:
            row = conn.execute(text("SELECT email FROM pncf_usuarios WHERE email = :e"), {"e": email_master}).fetchone()
            if not row:
                conn.execute(
                    text("""
                        INSERT INTO pncf_usuarios (email, nome, senha_hash, perfil, sede_unidade, ativo, permissoes, criado_por)
                        VALUES (:e, :n, :h, 'ADMIN', 'POÇOS DE CALDAS (MG)', TRUE, CAST(:p AS JSONB), 'sistema')
                    """),
                    {
                        "e": email_master,
                        "n": "Admin Master Regularize",
                        "h": gerar_hash_senha(senha_padrao),
                        "p": json.dumps(PERFIS_AUTORIZACAO["ADMIN"]["permissoes"]),
                    },
                )
    except Exception:
        pass


garantir_admin_master_db()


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
    registrar_auditoria(acao_log, f"Chave: {chave}")


def verificar_login():
    if st.session_state.get("autenticado"):
        return

    st.markdown("### 🌱 Regularize Assessoria Rural — Sistema Ágil de Gestão e Projeto Técnico PNCF")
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
                    "sede_unidade": row[4] or "POÇOS DE CALDAS (MG)",
                    "permissoes": PERFIS_AUTORIZACAO["ADMIN"]["permissoes"] if eh_admin_master(em) else perms,
                }
        elif sec_email and em == sec_email and pw == sec_pass:
            autenticado_ok = True
            user_info = {
                "email": em,
                "nome": "Administrador Regularize",
                "perfil": "ADMIN",
                "sede_unidade": "POÇOS DE CALDAS (MG)",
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
# 4. FUNÇÕES AUXILIARES E PERSISTÊNCIA POSTGRESQL
# ============================================================================
def buscar_cep_online(cep_texto):
    dig = re.sub(r"\D", "", str(cep_texto or ""))
    if len(dig) != 8:
        return None
    for url in (f"https://viacep.com.br/ws/{dig}/json/", f"https://brasilapi.com.br/api/cep/v1/{dig}"):
        try:
            with urllib.request.urlopen(url, timeout=6) as resp:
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
    sede_def = st.session_state.get("usuario_sede") or "POÇOS DE CALDAS (MG)"
    if sede_def not in SEDES_REGULARIZE:
        sede_def = "POÇOS DE CALDAS (MG)"
    return {
        "id": None,
        "sede_regularize": sede_def,
        "linha_pncf": "PNCF Mais",
        "etapa_tramitacao": ETAPAS_TRAMITACAO_PNCF[0],
        "status_dossie": STATUS_DOSSIE_OPCOES[0],
        "agente_financeiro": AGENTES_FINANCEIROS_PNCF[0],
        # Beneficiário
        "beneficiario_nome": "",
        "beneficiario_cpf": "",
        "beneficiario_data_nasc": "",
        "beneficiario_emancipado": False,
        "beneficiario_estado_civil": "Casado(a)",
        "conjuge_nome": "",
        "conjuge_cpf": "",
        "beneficiario_telefone": "",
        "beneficiario_email": "",
        "beneficiario_cep": "",
        "beneficiario_endereco": "",
        "beneficiario_municipio": SEDES_REGULARIZE[sede_def]["cidade_padrao"],
        "beneficiario_uf": "MG",
        # Elegibilidade PNCF
        "experiencia_rural_anos": 5.0,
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
        # Vendedor
        "vendedor_tipo": "Pessoa Física (PF)",
        "vendedor_nome": "",
        "vendedor_cpf_cnpj": "",
        "vendedor_conjuge": "",
        "vendedor_municipio": "",
        "vendedor_telefone": "",
        # Imóvel Rural & Uso do Solo
        "imovel_nome": "",
        "imovel_municipio": SEDES_REGULARIZE[sede_def]["cidade_padrao"],
        "imovel_uf": "MG",
        "imovel_matricula": "",
        "imovel_cartorio": "",
        "imovel_area_ha": 10.0,
        "imovel_fmp_ha": 2.0,
        "uso_solo_rl_ha": 2.0,
        "uso_solo_app_ha": 0.5,
        "uso_solo_benfeitorias_ha": 0.5,
        "imovel_ccir": "",
        "imovel_cib_itr": "",
        "imovel_car": "",
        "imovel_origem_reforma_pncf": False,
        "beneficiario_unico_area_total": True,
        "sucessao_rural": False,
        # Projeto Técnico Produtivo (Culturas x Área & Fluxo de Caixa)
        "projeto_culturas": [
            criar_item_cultura_padrao("Café Arábica — Lavoura Formada (Produção)", 4.0),
        ],
        "projeto_sib_itens": [],
        "projeto_justificativa_ia": {},
        "custo_vida_familiar_anual": 18000.0,
        "outras_rendas_familiares_anuais": 0.0,
        # Composição Financeira SAT / SIB / ATER
        "valor_sat_terra": 200000.0,
        "valor_sib_investimentos": 45000.0,
        "dispensa_sib_oficio_6_2025": False,
        "descricao_sib": "",
        "valor_despesas_acessorias": 12000.0,
        "valor_ater_projeto": 7000.0,
        "valor_ater_pat": 12500.0,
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
        # Estruturas auxiliares
        "glebas_kml": [],
        "camadas_car": [],
        "parecer_ia_consolidado": {},
    }


if "dossie_atual" not in st.session_state:
    st.session_state["dossie_atual"] = dossie_vazio()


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


def listar_docs_dossie_db(dossie_id, incluir_bytes=False):
    if not dossie_id:
        return []
    col_b = ", conteudo_bytes" if incluir_bytes else ""
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT id, dossie_id, grupo, tipo_documento, nome_arquivo, mime_type, tamanho_bytes,
                       data_emissao, data_validade, status_analise, analise_ia, observacao, enviado_por, enviado_em{col_b}
                FROM pncf_dossie_documentos
                WHERE dossie_id = :did
                ORDER BY grupo, tipo_documento, id DESC
            """),
            {"did": int(dossie_id)},
        ).fetchall()
    out = []
    for r in rows:
        item = {
            "id": r[0], "dossie_id": r[1], "grupo": r[2], "tipo_documento": r[3],
            "nome_arquivo": r[4], "mime_type": r[5], "tamanho_bytes": r[6],
            "data_emissao": r[7].isoformat() if r[7] else None,
            "data_validade": r[8].isoformat() if r[8] else None,
            "status_analise": r[9],
            "analise_ia": r[10] if isinstance(r[10], dict) else (json.loads(r[10]) if r[10] else {}),
            "observacao": r[11] or "",
            "enviado_por": r[12] or "",
            "enviado_em": r[13],
        }
        if incluir_bytes:
            b = r[14]
            item["conteudo_bytes"] = b.tobytes() if isinstance(b, memoryview) else bytes(b)
        out.append(item)
    return out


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


def excluir_doc_dossie_db(doc_id):
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM pncf_dossie_documentos WHERE id=:id"), {"id": int(doc_id)})


def aplicar_extracao_ia_no_dossie(dossie, docs_lista):
    """Preenche automaticamente campos vazios do dossiê usando dados extraídos pela IA dos documentos."""
    campos_mapa = [
        "beneficiario_nome", "beneficiario_cpf", "beneficiario_data_nasc",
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

        # Inclui PDFs principais + Planilha Excel do Projeto Técnico no pacote
        pdf_resumo = gerar_pdf_pncf_bytes(
            dossie,
            [DOCS_PDF_DISPONIVEIS[0], DOCS_PDF_DISPONIVEIS[1], DOCS_PDF_DISPONIVEIS[2], DOCS_PDF_DISPONIVEIS[3]],
            docs_anexados=docs_com_bytes,
            empresa_cfg=EMPRESA_ATUAL,
        )
        zf.writestr("00_PROJETO_TECNICO_PARECER_E_CHECKLIST_REGULARIZE.pdf", pdf_resumo)

        res_pt = calcular_projeto_tecnico(dossie, PARAMS_PNCF_ATUAL)
        xlsx_pt = gerar_excel_projeto_tecnico(dossie, res_pt)
        zf.writestr("00_PLANILHA_PROJETO_TECNICO_FLUXO_CAIXA_PNCF.xlsx", xlsx_pt)

    buf.seek(0)
    return buf.getvalue()


# ============================================================================
# 5. BARRA LATERAL E NAVEGAÇÃO CONGELADA NO TOPO
# ============================================================================
d = st.session_state["dossie_atual"]
docs_atuais = listar_docs_dossie_db(d.get("id"), incluir_bytes=False) if d.get("id") else []
eval_pncf = avaliar_enquadramento_pncf(d, docs_atuais, PARAMS_PNCF_ATUAL)
res_pt_global = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)

with st.sidebar:
    st.markdown(f"### 🌱 {EMPRESA_ATUAL['nome_fantasia']}")
    st.caption(f"👤 **{st.session_state['usuario_nome']}** (`{st.session_state['usuario_perfil']}`)")
    st.caption(f"📍 {st.session_state['usuario_sede']}")
    st.divider()
    if d.get("id"):
        st.success(
            f"📂 Dossiê **#{d['id']}**\n\n"
            f"**{d.get('beneficiario_nome', '')}**\n\n"
            f"Modalidade: `{d.get('linha_pncf', '')}`\n\n"
            f"Docs Obrig.: `{eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']}`\n\n"
            f"Projeto: `{res_pt_global['status_viabilidade']}`"
        )
    else:
        st.info("🆕 Novo Dossiê PNCF (salve para anexar documentos)")
    if st.session_state.get("ultimo_salvamento"):
        st.caption(f"🕒 Salvo às {st.session_state['ultimo_salvamento']}")

    c_sb1, c_sb2 = st.columns(2)
    if c_sb1.button("💾 Salvar", use_container_width=True, type="primary"):
        salvar_dossie_db(d, silencioso=False)
    if c_sb2.button("🆕 Novo", use_container_width=True):
        st.session_state["dossie_atual"] = dossie_vazio()
        st.rerun()

    st.divider()
    if st.button("🚪 Sair", use_container_width=True):
        for k in ("autenticado", "usuario_email", "usuario_nome", "usuario_perfil", "usuario_sede", "usuario_permissoes"):
            st.session_state.pop(k, None)
        st.rerun()

ABAS = [
    ("📋 1. Análise Ágil & Docs", "Triagem rápida PNCF, cadastro, upload em lote e conferência IA em 1 clique"),
    ("🌾 2. Projeto Técnico", "Montar projeto por Cultura × Área Útil, SIB automático, Fluxo 10 Anos e PAT"),
    ("🗺️ 3. Geo & CAR", "Mapa Satélite, CAR ZIP, KML/KMZ, Shapefile SIRGAS 2000 e Excel UTM"),
    ("🖨️ 4. PDFs & ZIP", "8 PDFs P&B Regularize, Excel do Projeto e Pacote ZIP Obter Crédito"),
    ("🗂️ 5. Histórico", "Carteira de Dossiês PNCF, filtros e Excel"),
]
if tem_permissao("gerenciar_usuarios"):
    ABAS.append(("🔐 6. Usuários", "Gestão de Equipe e Permissões"))
if eh_master:
    ABAS.append(("⚙️ 7. Sistema", "Admin Master: Empresa, Tetos PNCF e Auditoria"))

nomes_abas = [a[0] for a in ABAS]
if "_nav_aba" not in st.session_state or st.session_state["_nav_aba"] not in nomes_abas:
    st.session_state["_nav_aba"] = nomes_abas[0]


def ir_para_aba(destino):
    if SISTEMA_ATUAL.get("auto_save_padrao", True) and str(st.session_state["dossie_atual"].get("beneficiario_nome") or "").strip():
        salvar_dossie_db(st.session_state["dossie_atual"], silencioso=True)
    st.session_state["_nav_aba"] = destino


cols_nav = st.columns(len(ABAS), gap="small")
for idx, (rotulo, dica) in enumerate(ABAS):
    ativo = (st.session_state["_nav_aba"] == rotulo)
    cols_nav[idx].button(
        rotulo, key=f"btn_nav_{idx}",
        type="primary" if ativo else "secondary",
        help=dica, on_click=ir_para_aba, args=(rotulo,), use_container_width=True,
    )

if str(SISTEMA_ATUAL.get("aviso_equipe") or "").strip():
    st.info(f"📢 **Aviso da Administração:** {SISTEMA_ATUAL['aviso_equipe']}")

aba_ativa = st.session_state["_nav_aba"]


# ============================================================================
# ABA 1: ANÁLISE ÁGIL (SEMÁFORO + CADASTRO EXPRESSO + UPLOAD EM LOTE + IA)
# ============================================================================
if aba_ativa == "📋 1. Análise Ágil & Docs":
    # SEMÁFORO DE TRIAGEM INSTANTÂNEA NO TOPO
    col_sem, col_sug = st.columns([3.0, 1.4])
    st_cor = eval_pncf["status_geral"]
    with col_sem:
        if "INAPTO" in st_cor:
            st.error(f"⛔ **Triagem Instantânea:** {st_cor} | {len(eval_pncf['impedimentos_criticos'])} impedimento(s) | Docs obrig.: {eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']}")
        elif "PENDÊNCIAS" in st_cor:
            st.warning(f"⚠️ **Triagem Instantânea:** {st_cor} | Docs obrig.: {eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']} | Projeto: {res_pt_global['status_viabilidade']}")
        else:
            st.success(f"✅ **Triagem Instantânea:** {st_cor} | Docs obrig.: {eval_pncf['total_obrigatorios_presentes']}/{eval_pncf['total_obrigatorios']} | Projeto: {res_pt_global['status_viabilidade']}")

    with col_sug:
        linha_sug = eval_pncf.get("linha_sugerida")
        if linha_sug and linha_sug != d.get("linha_pncf"):
            if st.button(f"⚡ Trocar para {linha_sug}", use_container_width=True, type="primary"):
                d["linha_pncf"] = linha_sug
                st.rerun()
        else:
            if st.button("💾 Salvar Dossiê", use_container_width=True, type="primary", key="btn_top_save_a1"):
                salvar_dossie_db(d, silencioso=False)

    sub_dados, sub_docs = st.tabs([
        "⚡ Triagem & Cadastro Rápido",
        f"📎 Central Ágil de Documentos & IA ({len(docs_atuais)} anexos)",
    ])

    with sub_dados:
        c1, c2, c3, c4 = st.columns(4)
        sedes_lista = list(SEDES_REGULARIZE.keys())
        d["sede_regularize"] = c1.selectbox("Unidade Regularize", sedes_lista, index=sedes_lista.index(d["sede_regularize"]) if d["sede_regularize"] in sedes_lista else 0)
        linhas_lista = list(LINHAS_PNCF_2026.keys())
        d["linha_pncf"] = c2.selectbox("Modalidade PNCF *", linhas_lista, index=linhas_lista.index(d["linha_pncf"]) if d["linha_pncf"] in linhas_lista else 2)
        d["agente_financeiro"] = c3.selectbox("Agente Financeiro", AGENTES_FINANCEIROS_PNCF, index=AGENTES_FINANCEIROS_PNCF.index(d["agente_financeiro"]) if d["agente_financeiro"] in AGENTES_FINANCEIROS_PNCF else 0)
        d["status_dossie"] = c4.selectbox("Status do Dossiê", STATUS_DOSSIE_OPCOES, index=STATUS_DOSSIE_OPCOES.index(d["status_dossie"]) if d["status_dossie"] in STATUS_DOSSIE_OPCOES else 0)

        l_info = LINHAS_PNCF_2026[d["linha_pncf"]]
        st.caption(
            f"📌 **{l_info['nome_completo']}** — Renda máx.: **{fmt_moeda(l_info['renda_max'])}** | "
            f"Patrimônio máx.: **{fmt_moeda(l_info['patrimonio_max'])}** | Juros: **{l_info['juros_aa']:.1f}% a.a.** | "
            f"Bônus: **{l_info['bonus_adimplencia_pct']:.0f}%** | Abrangência: **{l_info['abrangencia']}**"
        )

        st.markdown("#### 1. Beneficiário e Critérios de Elegibilidade (Triagem em 30 segundos)")
        b1, b2, b3, b4 = st.columns([2.2, 1.2, 1.1, 1.2])
        d["beneficiario_nome"] = b1.text_input("Nome Completo do Beneficiário *", value=d["beneficiario_nome"])
        d["beneficiario_cpf"] = b2.text_input("CPF *", value=d["beneficiario_cpf"], placeholder="000.000.000-00")
        if d["beneficiario_cpf"] and not validar_cpf_simples(d["beneficiario_cpf"]):
            b2.caption("⚠️ Confira dígitos do CPF")
        dt_nasc_v = datetime.strptime(d["beneficiario_data_nasc"], "%Y-%m-%d").date() if d.get("beneficiario_data_nasc") else None
        nv_nasc = b3.date_input("Data de Nascimento *", value=dt_nasc_v, min_value=date(1940, 1, 1), max_value=date.today(), format="DD/MM/YYYY")
        d["beneficiario_data_nasc"] = nv_nasc.isoformat() if nv_nasc else ""
        d["beneficiario_estado_civil"] = b4.selectbox("Estado Civil", ESTADOS_CIVIS, index=ESTADOS_CIVIS.index(d["beneficiario_estado_civil"]) if d["beneficiario_estado_civil"] in ESTADOS_CIVIS else 0)

        r1, r2, r3, r4 = st.columns(4)
        d["experiencia_rural_anos"] = r1.number_input("Experiência Rural (anos nos últ. 15) *", min_value=0.0, max_value=50.0, step=0.5, value=float(d.get("experiencia_rural_anos") or 0.0))
        d["renda_bruta_anual"] = r2.number_input("Renda Bruta Familiar Anual (R$) *", min_value=0.0, step=1000.0, value=float(d.get("renda_bruta_anual") or 0.0), format="%.2f")
        d["patrimonio_bruto"] = r3.number_input("Patrimônio Total Bruto (R$)", min_value=0.0, step=5000.0, value=float(d.get("patrimonio_bruto") or 0.0), format="%.2f")
        d["valor_casa_moradia"] = r4.number_input("(-) Casa de Moradia (excluída) (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_casa_moradia") or 0.0), format="%.2f")

        r5, r6, r7, r8 = st.columns(4)
        d["compra_entre_herdeiros"] = r5.checkbox("Compra entre herdeiros?", value=bool(d.get("compra_entre_herdeiros")))
        d["valor_cota_heranca"] = r6.number_input("(-) Cota-parte da Herança (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_cota_heranca") or 0.0), disabled=not d["compra_entre_herdeiros"], format="%.2f")
        d["possui_cadunico"] = r7.checkbox("Inscrito no CadÚnico? (Obrig. Social)", value=bool(d.get("possui_cadunico")))
        dt_cad_v = datetime.strptime(d["data_atualizacao_cadunico"], "%Y-%m-%d").date() if d.get("data_atualizacao_cadunico") else None
        nv_cad = r8.date_input("Atualização CadÚnico (val. 2 anos)", value=dt_cad_v, format="DD/MM/YYYY", disabled=not d["possui_cadunico"])
        d["data_atualizacao_cadunico"] = nv_cad.isoformat() if nv_cad else ""

        ck1, ck2, ck3 = st.columns(3)
        d["beneficiario_emancipado"] = ck1.checkbox("Emancipado registrado (16–17 anos)", value=bool(d.get("beneficiario_emancipado")))
        d["escola_tecnica_ou_origem_familiar"] = ck1.checkbox("Origem agricultura familiar / CEFFA (Jovem 16–19)", value=bool(d.get("escola_tecnica_ou_origem_familiar")))
        d["ja_foi_beneficiario_reforma_pncf"] = ck2.checkbox("⛔ Já foi beneficiário de Reforma Agrária / PNCF?", value=bool(d.get("ja_foi_beneficiario_reforma_pncf")))
        d["possui_imovel_acima_fmp"] = ck2.checkbox("⛔ Já possui imóvel rural >= FMP?", value=bool(d.get("possui_imovel_acima_fmp")))
        d["ocupa_cargo_publico_incompativel"] = ck3.checkbox("⛔ Ocupa cargo público/eletivo incompatível?", value=bool(d.get("ocupa_cargo_publico_incompativel")))
        d["cnis_possui_auxilio_doenca"] = ck3.checkbox("⚠️ CNIS consta auxílio-doença? (Exige doc. INSS)", value=bool(d.get("cnis_possui_auxilio_doenca")))

        with st.expander("📞 Dados Complementares do Beneficiário (Cônjuge, Endereço, CEP, CAF/DAP)", expanded=False):
            b5, b6, b7, b8 = st.columns([2.0, 1.2, 1.2, 1.4])
            d["conjuge_nome"] = b5.text_input("Nome do Cônjuge / Companheiro(a)", value=d["conjuge_nome"])
            d["conjuge_cpf"] = b6.text_input("CPF do Cônjuge", value=d["conjuge_cpf"], placeholder="000.000.000-00")
            d["beneficiario_telefone"] = b7.text_input("WhatsApp / Telefone", value=d["beneficiario_telefone"])
            d["beneficiario_email"] = b8.text_input("E-mail", value=d["beneficiario_email"])
            ce1, ce2, ce3, ce4 = st.columns([1.0, 2.2, 1.4, 0.7])
            d["beneficiario_cep"] = ce1.text_input("CEP", value=d["beneficiario_cep"], placeholder="37701-000")
            if ce1.button("🔎 Buscar CEP", key="btn_cep_ben"):
                end = buscar_cep_online(d["beneficiario_cep"])
                if end:
                    d["beneficiario_endereco"] = f"{end['logradouro']}, {end['bairro']}".strip(", ")
                    d["beneficiario_municipio"] = end["cidade"]
                    d["beneficiario_uf"] = end["uf"]
                    st.rerun()
            d["beneficiario_endereco"] = ce2.text_input("Endereço / Comunidade Rural", value=d["beneficiario_endereco"])
            d["beneficiario_municipio"] = ce3.text_input("Município de Residência", value=d["beneficiario_municipio"])
            d["beneficiario_uf"] = ce4.text_input("UF", value=d["beneficiario_uf"], max_chars=2)
            d["numero_caf_dap"] = st.text_input("Nº CAF / DAP (Opcional — complementar)", value=d.get("numero_caf_dap", ""))

        st.markdown("#### 2. Imóvel Rural e Vendedor")
        i1, i2, i3, i4 = st.columns([2.0, 1.5, 0.6, 1.2])
        d["imovel_nome"] = i1.text_input("Denominação do Imóvel Rural *", value=d["imovel_nome"])
        d["imovel_municipio"] = i2.text_input("Município do Imóvel *", value=d["imovel_municipio"])
        d["imovel_uf"] = i3.text_input("UF", value=d["imovel_uf"], max_chars=2, key="uf_imov_a1")
        d["imovel_area_ha"] = i4.number_input("Área Total do Imóvel (ha) *", min_value=0.0, step=0.5, value=float(d.get("imovel_area_ha") or 0.0), format="%.2f")

        i5, i6, i7, i8 = st.columns(4)
        d["imovel_fmp_ha"] = i5.number_input("FMP Município (mín. 2,0 ha)", min_value=2.0, step=0.5, value=max(2.0, float(d.get("imovel_fmp_ha") or 2.0)), format="%.2f")
        d["imovel_matricula"] = i6.text_input("Nº Matrícula (CRI)", value=d["imovel_matricula"])
        d["imovel_ccir"] = i7.text_input("CCIR (INCRA)", value=d["imovel_ccir"])
        d["imovel_car"] = i8.text_input("Recibo CAR", value=d["imovel_car"], placeholder="MG-...")

        v1, v2, v3, v4 = st.columns([1.2, 2.0, 1.3, 1.5])
        d["vendedor_tipo"] = v1.selectbox("Tipo Vendedor", ["Pessoa Física (PF)", "Pessoa Jurídica (PJ)"], index=0 if "PF" in str(d.get("vendedor_tipo", "")) else 1)
        d["vendedor_nome"] = v2.text_input("Nome / Razão Social do Vendedor", value=d["vendedor_nome"])
        d["vendedor_cpf_cnpj"] = v3.text_input("CPF / CNPJ Vendedor", value=d["vendedor_cpf_cnpj"])
        d["vendedor_conjuge"] = v4.text_input("Cônjuge / Rep. Legal Vendedor", value=d["vendedor_conjuge"])

        with st.expander("📋 Detalhes extras do Imóvel / Vendedor (Cartório, CIB/ITR, Origem Reforma Agrária)", expanded=False):
            ex1, ex2, ex3, ex4 = st.columns(4)
            d["imovel_cartorio"] = ex1.text_input("Cartório / Comarca", value=d["imovel_cartorio"])
            d["imovel_cib_itr"] = ex2.text_input("CIB / NIRF (ITR)", value=d["imovel_cib_itr"])
            d["vendedor_municipio"] = ex3.text_input("Domicílio do Vendedor", value=d["vendedor_municipio"])
            d["vendedor_telefone"] = ex4.text_input("Telefone do Vendedor", value=d["vendedor_telefone"])
            im_c1, im_c2, im_c3 = st.columns(3)
            d["imovel_origem_reforma_pncf"] = im_c1.checkbox("Imóvel oriundo de Reforma Agrária / PNCF?", value=bool(d.get("imovel_origem_reforma_pncf")))
            d["beneficiario_unico_area_total"] = im_c2.checkbox("Área total para beneficiário único", value=bool(d.get("beneficiario_unico_area_total", True)))
            d["sucessao_rural"] = im_c3.checkbox("Sucessão Rural?", value=bool(d.get("sucessao_rural")))

        # Diagnóstico imediato de impedimentos na mesma tela
        if eval_pncf["impedimentos_criticos"]:
            with st.expander(f"⛔ Ver {len(eval_pncf['impedimentos_criticos'])} Impedimento(s) Crítico(s) Detectados", expanded=True):
                for imp in eval_pncf["impedimentos_criticos"]:
                    st.error(imp)

        c_b1, c_b2 = st.columns(2)
        if c_b1.button("💾 Salvar Dossiê PNCF", type="primary", use_container_width=True):
            salvar_dossie_db(d, silencioso=False)
        if c_b2.button("🌾 Avançar -> Montar Projeto Técnico (Cultura × Área)", use_container_width=True):
            ir_para_aba("🌾 2. Projeto Técnico")
            st.rerun()

    # --- SUB-ABA 1B: CENTRAL ÁGIL DE DOCUMENTOS & ANÁLISE IA EM LOTE ---
    with sub_docs:
        if not d.get("id"):
            st.warning("⚠️ Informe o **Nome do Beneficiário** e clique em **💾 Salvar Dossiê** para liberar o upload em lote e a análise rápida por IA.")
        else:
            st.subheader("⚡ Upload em Lote + Auto-Classificação + Análise IA")
            u1, u2, u3 = st.columns([1.4, 1.8, 1.4])
            modo_id = u1.radio("Classificação", ["🤖 Automática", "📋 Manual"], horizontal=True)
            tipo_manual = u2.selectbox("Tipo PNCF", list(CATALOGO_DOCS_PNCF.keys())) if "Manual" in modo_id else None
            analisar_ao_subir = u3.checkbox("🤖 Rodar IA ao enviar", value=bool(obter_chave_gemini()))

            arquivos_up = st.file_uploader(
                "Arraste TODOS os PDFs e fotos do cliente de uma vez (até 12 MB/arquivo)",
                type=["pdf", "jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True,
                key=f"up_lote_{d['id']}",
            )

            if arquivos_up and st.button(f"🚀 Gravar e Analisar {len(arquivos_up)} Arquivo(s)", type="primary"):
                chave_ia = obter_chave_gemini()
                prog = st.progress(0, text="Iniciando processamento...")
                total_arqs = len(arquivos_up)
                for idx_a, arq in enumerate(arquivos_up, 1):
                    prog.progress(idx_a / total_arqs, text=f"Processando {idx_a}/{total_arqs}: {arq.name}...")
                    ok_p, info_p, err_p = preparar_arquivo_para_upload(arq.name, arq.type, arq.getvalue())
                    if not ok_p:
                        st.error(err_p)
                        continue
                    if tipo_manual:
                        tipo_doc = tipo_manual
                        grupo = CATALOGO_DOCS_PNCF[tipo_doc]["grupo"]
                    else:
                        ident = identificar_documento_pncf(info_p["nome"], info_p["mime_type"], info_p["bytes"])
                        tipo_doc, grupo = ident["tipo_documento"], ident["grupo"]

                    analise_ia, status_ini, dt_em, dt_val, obs_ini = {}, "PENDENTE", None, None, ""
                    if analisar_ao_subir and chave_ia:
                        ok_ia, res_ia, err_ia, mod_u = analisar_documento_pncf_gemini(
                            {"conteudo_bytes": info_p["bytes"], "mime_type": info_p["mime_type"], "tipo_documento": tipo_doc},
                            d, chave_ia,
                        )
                        if ok_ia and isinstance(res_ia, dict):
                            analise_ia = res_ia
                            analise_ia["_modelo"] = mod_u
                            st_s = str(res_ia.get("status_sugerido") or "PENDENTE").upper()
                            status_ini = st_s if st_s in ("APROVADO", "RESSALVA", "REPROVADO", "VENCIDO", "PENDENTE") else "PENDENTE"
                            dt_em, dt_val = res_ia.get("data_emissao"), res_ia.get("data_validade")
                            obs_ini = str(res_ia.get("resumo_analise") or "")
                        else:
                            analise_ia = {"erro_ia": err_ia}
                        if idx_a < total_arqs:
                            time.sleep(1.2)  # pausa leve para proteger contra limite RPM gratuito

                    inserir_doc_dossie_db(
                        d["id"], grupo, tipo_doc, info_p["nome"], info_p["mime_type"],
                        info_p["bytes"], analise_ia, status_ini, dt_em, dt_val, obs_ini,
                    )
                prog.empty()
                st.success(f"✅ {total_arqs} arquivo(s) processado(s) e salvo(s)!")
                st.rerun()

            # Barra de ações em lote para agilidade extrema
            ac1, ac2, ac3 = st.columns(3)
            pendentes_ia = [x for x in docs_atuais if x["status_analise"] == "PENDENTE" or (x.get("analise_ia") or {}).get("erro_ia")]
            if ac1.button(f"🤖 Analisar Todos Pendentes ({len(pendentes_ia)})", use_container_width=True, disabled=not pendentes_ia):
                chave_ia = obter_chave_gemini()
                docs_b_map = {x["id"]: x for x in listar_docs_dossie_db(d["id"], incluir_bytes=True)}
                prog = st.progress(0, text="Analisando fila com IA...")
                for i_p, item_p in enumerate(pendentes_ia, 1):
                    prog.progress(i_p / len(pendentes_ia), text=f"Analisando {i_p}/{len(pendentes_ia)}: {item_p['nome_arquivo']}")
                    full_doc = docs_b_map.get(item_p["id"])
                    if not full_doc:
                        continue
                    ok_i, r_i, e_i, mod_u = analisar_documento_pncf_gemini(full_doc, d, chave_ia)
                    if ok_i and isinstance(r_i, dict):
                        r_i["_modelo"] = mod_u
                        st_s = str(r_i.get("status_sugerido") or "PENDENTE").upper()
                        atualizar_doc_dossie_db(
                            item_p["id"],
                            st_s if st_s in ("APROVADO", "RESSALVA", "REPROVADO", "VENCIDO", "PENDENTE") else "PENDENTE",
                            r_i.get("data_emissao") or item_p.get("data_emissao"),
                            r_i.get("data_validade") or item_p.get("data_validade"),
                            r_i.get("resumo_analise") or item_p.get("observacao", ""),
                            analise_ia=r_i,
                        )
                    if i_p < len(pendentes_ia):
                        time.sleep(1.2)
                prog.empty()
                st.rerun()

            if ac2.button("✨ Autopreencher Dossiê via IA", use_container_width=True, help="Preenche campos vazios (CPF, nascimento, matrícula, área, CAR, CCIR) a partir dos documentos já lidos pela IA"):
                preench = aplicar_extracao_ia_no_dossie(d, docs_atuais)
                if preench:
                    salvar_dossie_db(d, silencioso=True)
                    st.success(f"Campos preenchidos automaticamente: {', '.join(set(preench))}")
                    st.rerun()
                else:
                    st.info("Nenhum campo vazio novo encontrado nas leituras da IA.")

            filtro_docs = ac3.selectbox("Filtro Rápido", ["Todos os Anexos", "⚠️ Somente Pendentes / Ressalva / Reprovado / Vencido"], label_visibility="collapsed")

            # Agro Brasil + Sustentável (MAPA / RASOE)
            with st.expander("🌱 Agro Brasil + Sustentável (MAPA) — Autorização de Representante & Plano RASOE"):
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

            # Abas dos 4 grupos oficiais + WhatsApp
            tabs_g = st.tabs(list(GRUPOS_DOCS_PNCF.values()) + ["📱 WhatsApp Pendências"])
            for idx_g, (cod_g, tit_g) in enumerate(GRUPOS_DOCS_PNCF.items()):
                with tabs_g[idx_g]:
                    docs_g = [x for x in docs_atuais if x["grupo"] == cod_g]
                    if "Somente" in filtro_docs:
                        docs_g = [x for x in docs_g if x["status_analise"] != "APROVADO" or verificar_validade_documento(x)["situacao"] == "VENCIDO"]

                    itens_cat = sorted([(k, v) for k, v in CATALOGO_DOCS_PNCF.items() if v["grupo"] == cod_g], key=lambda x: x[1]["ordem"])
                    anexados_set = {x["tipo_documento"] for x in docs_atuais if x["grupo"] == cod_g}
                    falt_g = [k for k, v in itens_cat if k not in anexados_set]
                    if falt_g:
                        with st.expander(f"📋 Faltando neste grupo ({len(falt_g)} itens)"):
                            for fn in falt_g:
                                st.markdown(f"- **{fn}** — _{CATALOGO_DOCS_PNCF[fn]['dica']}_")

                    if not docs_g:
                        st.info("Nenhum documento exibido neste filtro/grupo.")
                    for doc_it in docs_g:
                        val_i = verificar_validade_documento(doc_it)
                        icon_st = {"APROVADO": "✅", "RESSALVA": "⚠️", "REPROVADO": "❌", "VENCIDO": "🔴"}.get(doc_it["status_analise"], "⏳")
                        with st.container(border=True):
                            h1, h2 = st.columns([2.8, 2.2])
                            h1.markdown(f"{icon_st} **{doc_it['tipo_documento']}**  \n📄 `{doc_it['nome_arquivo']}` | Status: `{doc_it['status_analise']}` {val_i['rotulo']}")
                            # Botões de decisão rápida em 1 clique!
                            q1, q2, q3, q4, q5 = h2.columns(5)
                            if q1.button("✅", key=f"ok_{doc_it['id']}", help="Aprovar em 1 clique", use_container_width=True):
                                atualizar_doc_dossie_db(doc_it["id"], "APROVADO", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                                st.rerun()
                            if q2.button("⚠️", key=f"rs_{doc_it['id']}", help="Marcar Ressalva", use_container_width=True):
                                atualizar_doc_dossie_db(doc_it["id"], "RESSALVA", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                                st.rerun()
                            if q3.button("❌", key=f"rp_{doc_it['id']}", help="Reprovar em 1 clique", use_container_width=True):
                                atualizar_doc_dossie_db(doc_it["id"], "REPROVADO", doc_it.get("data_emissao"), doc_it.get("data_validade"), doc_it.get("observacao", ""))
                                st.rerun()
                            if q4.button("🤖", key=f"ia_{doc_it['id']}", help="Analisar / Reanalisar com IA", use_container_width=True):
                                docs_b = [x for x in listar_docs_dossie_db(d["id"], incluir_bytes=True) if x["id"] == doc_it["id"]]
                                if docs_b:
                                    with st.spinner("🤖 Analisando..."):
                                        ok_i, r_i, e_i, mod_u = analisar_documento_pncf_gemini(docs_b[0], d, obter_chave_gemini())
                                    if ok_i and isinstance(r_i, dict):
                                        r_i["_modelo"] = mod_u
                                        st_s = str(r_i.get("status_sugerido") or doc_it["status_analise"]).upper()
                                        atualizar_doc_dossie_db(
                                            doc_it["id"],
                                            st_s if st_s in ("PENDENTE", "APROVADO", "RESSALVA", "REPROVADO", "VENCIDO") else doc_it["status_analise"],
                                            r_i.get("data_emissao") or doc_it.get("data_emissao"),
                                            r_i.get("data_validade") or doc_it.get("data_validade"),
                                            r_i.get("resumo_analise") or doc_it.get("observacao", ""),
                                            analise_ia=r_i,
                                        )
                                        st.rerun()
                                    else:
                                        st.warning(e_i)
                            if q5.button("🗑️", key=f"dl_{doc_it['id']}", help="Excluir arquivo", use_container_width=True):
                                excluir_doc_dossie_db(doc_it["id"])
                                st.rerun()

                            ia_d = doc_it.get("analise_ia") or {}
                            if ia_d.get("resumo_analise"):
                                st.caption(f"🤖 **IA ({ia_d.get('_modelo', 'Gemini')}):** {ia_d['resumo_analise']}")
                                if ia_d.get("pendencias"):
                                    st.markdown("**Pendências IA:** " + " • ".join(ia_d["pendencias"]))
                            elif ia_d.get("erro_ia"):
                                st.caption(f"⚠️ {ia_d['erro_ia']}")

                            with st.expander("Editar classificação, validade, observação ou baixar arquivo"):
                                e1, e2, e3 = st.columns([2.0, 1.0, 1.0])
                                novo_t = e1.selectbox("Classificação PNCF", list(CATALOGO_DOCS_PNCF.keys()), index=list(CATALOGO_DOCS_PNCF.keys()).index(doc_it["tipo_documento"]) if doc_it["tipo_documento"] in CATALOGO_DOCS_PNCF else 0, key=f"td_{doc_it['id']}")
                                sts_opts = ["PENDENTE", "APROVADO", "RESSALVA", "REPROVADO", "VENCIDO"]
                                novo_s = e2.selectbox("Status", sts_opts, index=sts_opts.index(doc_it["status_analise"]) if doc_it["status_analise"] in sts_opts else 0, key=f"st_{doc_it['id']}")
                                vcur = datetime.strptime(doc_it["data_validade"], "%Y-%m-%d").date() if doc_it.get("data_validade") else None
                                nval = e3.date_input("Validade", value=vcur, format="DD/MM/YYYY", key=f"vl_{doc_it['id']}")
                                nobs = st.text_input("Observação", value=doc_it.get("observacao") or "", key=f"ob_{doc_it['id']}")
                                ed1, ed2 = st.columns(2)
                                if ed1.button("💾 Salvar Edição", key=f"sv_{doc_it['id']}", type="primary"):
                                    atualizar_doc_dossie_db(doc_it["id"], novo_s, doc_it.get("data_emissao"), nval.isoformat() if nval else None, nobs, tipo_doc=novo_t, grupo=CATALOGO_DOCS_PNCF[novo_t]["grupo"])
                                    st.rerun()
                                if ed2.button("⬇️ Baixar Original", key=f"pr_{doc_it['id']}"):
                                    docs_b = [x for x in listar_docs_dossie_db(d["id"], incluir_bytes=True) if x["id"] == doc_it["id"]]
                                    if docs_b:
                                        st.download_button("📄 Clique para Baixar", data=docs_b[0]["conteudo_bytes"], file_name=doc_it["nome_arquivo"], mime=doc_it["mime_type"], key=f"go_{doc_it['id']}")

            with tabs_g[-1]:
                st.subheader("📱 Mensagem Pronta de Pendências PNCF para WhatsApp")
                st.code(gerar_mensagem_whatsapp_pendencias_pncf(d, eval_pncf), language=None)


# ============================================================================
# ABA 2: MONTADOR DE PROJETO TÉCNICO (CULTURA × ÁREA ÚTIL + SAT/SIB + FLUXO 10 ANOS)
# ============================================================================
elif aba_ativa == "🌾 2. Projeto Técnico":
    st.subheader("🌾 Montador de Projeto Técnico Produtivo PNCF — Cultura × Área Útil × Capacidade de Pagamento")

    # 1. QUADRO DE USO DO SOLO
    st.markdown("#### 1. Quadro de Uso do Solo do Imóvel")
    s1, s2, s3, s4, s5 = st.columns([1.2, 1.1, 1.0, 1.1, 1.2])
    d["imovel_area_ha"] = s1.number_input("Área Total do Imóvel (ha)", min_value=0.0, step=0.5, value=float(d.get("imovel_area_ha") or 0.0), format="%.2f", key="pt_area_tot")
    d["uso_solo_rl_ha"] = s2.number_input("Reserva Legal (ha)", min_value=0.0, step=0.2, value=float(d.get("uso_solo_rl_ha") or 0.0), format="%.2f")
    d["uso_solo_app_ha"] = s3.number_input("APP (ha)", min_value=0.0, step=0.2, value=float(d.get("uso_solo_app_ha") or 0.0), format="%.2f")
    d["uso_solo_benfeitorias_ha"] = s4.number_input("Sede / Estradas / Inapr. (ha)", min_value=0.0, step=0.1, value=float(d.get("uso_solo_benfeitorias_ha") or 0.0), format="%.2f")
    with s5:
        st.write("")
        if st.button("📐 Aplicar 20% RL (MG)", use_container_width=True):
            d["uso_solo_rl_ha"] = round(float(d.get("imovel_area_ha") or 0.0) * 0.20, 2)
            st.rerun()

    pt_calc = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)
    us = pt_calc["uso_solo"]
    u1, u2, u3, u4 = st.columns(4)
    u1.metric("Área Útil Agrícola", f"{us['area_util_ha']:.2f} ha", f"RL: {us['rl_pct']:.1f}% da área")
    u2.metric("Área Utilizada nas Culturas", f"{us['area_alocada_ha']:.2f} ha")
    u3.metric("Saldo de Área Livre", f"{us['saldo_area_ha']:.2f} ha", delta_color="normal" if us["saldo_area_ha"] >= 0 else "inverse")
    u4.metric("Mão de Obra Estimada", f"{pt_calc['totais_plenos']['mao_obra_dh_ano']:.0f} DH/ano", f"≈ {pt_calc['totais_plenos']['uth_estimada']:.1f} UTH")

    for al_s in us["alertas_solo"]:
        st.warning(f"⚠️ {al_s}")

    # 2. SELETOR DE CULTURAS × ÁREA A SER UTILIZADA
    st.divider()
    st.markdown("#### 2. Escolha as Culturas / Atividades Produtivas e a Área a Ser Utilizada (ha)")
    ad1, ad2, ad3 = st.columns([2.6, 1.0, 1.2])
    nova_cult = ad1.selectbox("Selecionar Cultura / Atividade Produtiva (Coeficientes MG)", list(CATALOGO_CULTURAS_PNCF.keys()))
    area_sug = max(0.5, round(us["saldo_area_ha"], 2)) if us["saldo_area_ha"] > 0 else 2.0
    nova_area = ad2.number_input("Área a Utilizar (ha)", min_value=0.1, max_value=500.0, step=0.5, value=float(area_sug), format="%.2f")
    with ad3:
        st.write("")
        if st.button("➕ Adicionar Cultura", type="primary", use_container_width=True):
            d.setdefault("projeto_culturas", []).append(criar_item_cultura_padrao(nova_cult, nova_area))
            st.rerun()

    st.caption("✏️ **Dica:** Você pode editar diretamente na tabela abaixo a área (ha), produtividade, preço de venda, custo operacional (COE/ha) ou apagar linhas para ajustar à realidade do imóvel.")
    lista_cult = d.get("projeto_culturas") or []
    df_cult = pd.DataFrame(lista_cult) if lista_cult else pd.DataFrame(columns=["cultura", "area_ha", "unidade", "produtividade_ha", "preco_unitario", "custo_ha_ano", "mao_obra_dh_ha"])
    df_cult_edit = st.data_editor(
        df_cult,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "cultura": st.column_config.SelectboxColumn("Cultura / Atividade", options=list(CATALOGO_CULTURAS_PNCF.keys()), width="large"),
            "area_ha": st.column_config.NumberColumn("Área (ha)", min_value=0.0, step=0.25, format="%.2f"),
            "unidade": st.column_config.TextColumn("Unidade", width="small"),
            "produtividade_ha": st.column_config.NumberColumn("Prod./ha", min_value=0.0, format="%.1f"),
            "preco_unitario": st.column_config.NumberColumn("Preço Unit. (R$)", min_value=0.0, format="R$ %.2f"),
            "custo_ha_ano": st.column_config.NumberColumn("COE/ha/ano (R$)", min_value=0.0, format="R$ %.2f"),
            "mao_obra_dh_ha": st.column_config.NumberColumn("DH/ha", min_value=0.0, format="%.0f"),
        },
        key="editor_culturas_pncf",
    )
    # Sincroniza edições imediatamente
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

    # 3. COMPOSIÇÃO FINANCEIRA (SAT + SIB AUTOMÁTICO POR CULTURA/ÁREA + ATER)
    st.divider()
    st.markdown("#### 3. Composição Financeira (SAT + SIB + Despesas Acessórias + ATER — Teto R$ 306.044,77)")
    f1, f2, f3 = st.columns(3)
    d["valor_sat_terra"] = f1.number_input("SAT — Aquisição da Terra (R$)", min_value=0.0, step=5000.0, value=float(d.get("valor_sat_terra") or 0.0), format="%.2f")
    d["valor_sib_investimentos"] = f2.number_input("SIB — Investimentos Básicos (R$)", min_value=0.0, step=1000.0, value=float(d.get("valor_sib_investimentos") or 0.0), format="%.2f")
    d["valor_despesas_acessorias"] = f3.number_input("Despesas Acessórias — ITBI, Cartório, Geo (R$)", min_value=0.0, step=500.0, value=float(d.get("valor_despesas_acessorias") or 0.0), format="%.2f")

    f4, f5, f6, f7 = st.columns(4)
    d["valor_ater_projeto"] = f4.number_input("ATER Projeto (teto R$ 7.000)", min_value=0.0, step=500.0, value=float(d.get("valor_ater_projeto") or 0.0), format="%.2f")
    d["valor_ater_pat"] = f5.number_input("ATER PAT 5 anos (teto R$ 12.500)", min_value=0.0, step=500.0, value=float(d.get("valor_ater_pat") or 0.0), format="%.2f")
    d["prazo_anos"] = f6.number_input("Prazo (máx. 25 anos)", min_value=1, max_value=25, value=int(d.get("prazo_anos") or 25))
    d["carencia_meses"] = f7.number_input("Carência (máx. 36 meses)", min_value=0, max_value=36, value=int(d.get("carencia_meses") or 36))

    sb_c1, sb_c2 = st.columns([1.8, 2.2])
    if sb_c1.button("⚡ Sugerir SIB Automático para as Culturas e Área (10%–50%)", type="primary", use_container_width=True):
        sug = sugerir_sib_automatico(d, d["projeto_culturas"], PARAMS_PNCF_ATUAL)
        d["projeto_sib_itens"] = sug["itens_sib"]
        d["valor_sib_investimentos"] = sug["total_sib_sugerido"]
        if sug.get("nota_ajuste"):
            st.info(sug["nota_ajuste"])
        st.rerun()
    d["dispensa_sib_oficio_6_2025"] = sb_c2.checkbox("Exceção Ofício Circular MDA nº 6/2025 (dispensa mín. 10% SIB p/ beneficiário único c/ infraestrutura)", value=bool(d.get("dispensa_sib_oficio_6_2025")))

    if d.get("projeto_sib_itens"):
        with st.expander(f"🛠️ Itens Detalhados do SIB ({len(d['projeto_sib_itens'])} itens — editável)", expanded=True):
            df_sib = st.data_editor(
                pd.DataFrame(d["projeto_sib_itens"]),
                num_rows="dynamic", use_container_width=True, hide_index=True,
                column_config={
                    "item": st.column_config.TextColumn("Descrição do Item SIB", width="large"),
                    "unidade": st.column_config.TextColumn("Quant./Ref.", width="small"),
                    "valor": st.column_config.NumberColumn("Valor (R$)", min_value=0.0, format="R$ %.2f"),
                },
                key="editor_sib_pncf",
            )
            sib_list = [{"item": str(r.get("item") or ""), "unidade": str(r.get("unidade") or ""), "valor": float(r.get("valor") or 0.0)} for _, r in df_sib.iterrows() if str(r.get("item") or "").strip()]
            d["projeto_sib_itens"] = sib_list
            soma_sib = round(sum(x["valor"] for x in sib_list), 2)
            if abs(soma_sib - float(d["valor_sib_investimentos"] or 0)) > 1.0 and st.button(f"🔄 Aplicar soma dos itens ({fmt_moeda(soma_sib)}) no valor do SIB"):
                d["valor_sib_investimentos"] = soma_sib
                st.rerun()

    # 4. FLUXO DE CAIXA 10 ANOS & VIABILIDADE ECONÔMICA
    st.divider()
    st.markdown("#### 4. Projeção Econômico-Financeira & Capacidade de Pagamento (10 Anos)")
    cv1, cv2 = st.columns(2)
    d["custo_vida_familiar_anual"] = cv1.number_input("Manutenção / Custo de Vida Familiar Anual (R$/ano)", min_value=0.0, step=1000.0, value=float(d.get("custo_vida_familiar_anual") or 18000.0), format="%.2f")
    d["outras_rendas_familiares_anuais"] = cv2.number_input("Outras Rendas Familiares Anuais Comprováveis (R$/ano)", min_value=0.0, step=1000.0, value=float(d.get("outras_rendas_familiares_anuais") or 0.0), format="%.2f")

    pt_live = calcular_projeto_tecnico(d, PARAMS_PNCF_ATUAL)
    eval_live = avaliar_enquadramento_pncf(d, docs_atuais, PARAMS_PNCF_ATUAL)
    fl = eval_live["resumo_financeiro"]

    if pt_live["status_viabilidade"] == "VIÁVEL ECONOMICAMENTE":
        st.success(f"✅ **VEREDITO DO PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio na Amortização: **{pt_live['icd_medio']:.2f}x** (Capacidade de pagamento cobre com folga a parcela anual PNCF).")
    elif "AJUSTADA" in pt_live["status_viabilidade"]:
        st.warning(f"⚠️ **VEREDITO DO PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio: **{pt_live['icd_medio']:.2f}x**.")
    else:
        st.error(f"⛔ **VEREDITO DO PROJETO TÉCNICO: {pt_live['status_viabilidade']}** — ICD Médio: **{pt_live['icd_medio']:.2f}x**.")

    for al_v in pt_live["alertas_viabilidade"]:
        st.caption(f"• {al_v}")

    km1, km2, km3, km4 = st.columns(4)
    km1.metric("Total Financiado", fmt_moeda(fl["total_financiado"]), f"SIB: {fl['sib_pct']:.1f}% | Saldo teto: {fmt_moeda(fl['saldo_teto'])}")
    km2.metric("Receita Bruta (Plena)", fmt_moeda(pt_live["totais_plenos"]["receita_bruta"]), f"Margem: {fmt_moeda(pt_live['totais_plenos']['margem_liquida'])}")
    km3.metric("Parcela PNCF c/ Bônus", fmt_moeda(pt_live["parcela_anual_com_bonus"]), f"Cheia: {fmt_moeda(pt_live['parcela_anual_cheia'])}")
    km4.metric("ICD Médio (Amort.)", f"{pt_live['icd_medio']:.2f}x", f"Carência: {pt_live['anos_carencia']} ano(s)")

    df_fc = pd.DataFrame(pt_live["fluxo_10_anos"])
    if not df_fc.empty:
        df_chart = df_fc.set_index("ano")[["receita_bruta", "custo_operacional", "parcela_pncf_bonus", "saldo_liquido"]]
        df_chart.columns = ["Receita Bruta", "Custo Operacional", "Parcela PNCF", "Saldo Líquido"]
        st.bar_chart(df_chart, height=280)
        with st.expander("📊 Ver Tabela Completa do Fluxo de Caixa (Ano 1 ao Ano 10)", expanded=False):
            st.dataframe(df_fc, use_container_width=True, hide_index=True)

    # 5. ATER / CET / TRAMITAÇÃO & EXPORTAÇÃO DIRETA DO PROJETO TÉCNICO
    with st.expander("🏛️ Dados de ATER (CET / RT / ART), CMDRS, Tramitação (9 Etapas) e Cronograma PAT 5 Anos"):
        a1, a2, a3, a4 = st.columns(4)
        d["ater_entidade"] = a1.text_input("Entidade ATER", value=d.get("ater_entidade", EMPRESA_ATUAL["nome_fantasia"]))
        d["ater_cet"] = a2.text_input("Nº Certificado CET", value=d.get("ater_cet", ""))
        d["ater_tecnico"] = a3.text_input("Responsável Técnico", value=d.get("ater_tecnico", ""))
        d["ater_registro"] = a4.text_input("CREA / CFTA", value=d.get("ater_registro", ""))
        a5, a6, a7, a8 = st.columns(4)
        d["ater_art_numero"] = a5.text_input("Nº ART / TRT", value=d.get("ater_art_numero", ""))
        d["cmdrs_status"] = a6.selectbox("CMDRS", ["Pendente", "Solicitado", "Aprovado com Ata Anexada"], index=["Pendente", "Solicitado", "Aprovado com Ata Anexada"].index(d.get("cmdrs_status", "Pendente")) if d.get("cmdrs_status") in ["Pendente", "Solicitado", "Aprovado com Ata Anexada"] else 0)
        d["protocolo_govbr"] = a7.text_input("Protocolo Gov.br", value=d.get("protocolo_govbr", ""))
        d["etapa_tramitacao"] = a8.selectbox("Etapa Tramitação", ETAPAS_TRAMITACAO_PNCF, index=ETAPAS_TRAMITACAO_PNCF.index(d["etapa_tramitacao"]) if d["etapa_tramitacao"] in ETAPAS_TRAMITACAO_PNCF else 0)
        st.dataframe(pd.DataFrame(pt_live["cronograma_pat"]), use_container_width=True, hide_index=True)

    ex_b1, ex_b2, ex_b3, ex_b4 = st.columns(4)
    if ex_b1.button("💾 Salvar Projeto Técnico", type="primary", use_container_width=True):
        salvar_dossie_db(d, silencioso=False)
    if ex_b2.button("🤖 Redigir Justificativa IA", use_container_width=True):
        with st.spinner("🤖 Redigindo justificativa agronômica e ambiental..."):
            ok_j, res_j, err_j, mod_j = gerar_justificativa_projeto_tecnico_ia(d, pt_live, obter_chave_gemini())
        if ok_j and isinstance(res_j, dict):
            d["projeto_justificativa_ia"] = res_j
            salvar_dossie_db(d, silencioso=True)
            st.success(f"✅ Justificativa técnica gerada ({mod_j}) e integrada ao PDF!")
        else:
            st.warning(err_j)
    ex_b3.download_button(
        "📄 Baixar PDF Projeto Técnico",
        data=gerar_pdf_pncf_bytes(d, [DOCS_PDF_DISPONIVEIS[1]], docs_atuais, EMPRESA_ATUAL),
        file_name=f"Projeto_Tecnico_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.pdf",
        mime="application/pdf", use_container_width=True,
    )
    ex_b4.download_button(
        "📊 Baixar Excel Projeto (.xlsx)",
        data=gerar_excel_projeto_tecnico(d, pt_live),
        file_name=f"Projeto_Tecnico_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True,
    )

    if isinstance(d.get("projeto_justificativa_ia"), dict) and d["projeto_justificativa_ia"].get("justificativa_agronomica"):
        with st.expander("📝 Texto da Justificativa Agronômica Gerada (incluso no PDF)", expanded=True):
            st.write(d["projeto_justificativa_ia"].get("justificativa_agronomica", ""))
            st.write(d["projeto_justificativa_ia"].get("sustentabilidade_ambiental", ""))
            st.write(d["projeto_justificativa_ia"].get("analise_capacidade_pagamento", ""))


# ============================================================================
# ABA 3: GEORREFERENCIAMENTO & CAR (SIRGAS 2000 UTM — MOTOR V47)
# ============================================================================
elif aba_ativa == "🗺️ 3. Geo & CAR":
    st.subheader("🗺️ Georreferenciamento do Imóvel Rural (CAR ZIP, KML, Mapa Satélite & SIRGAS 2000 UTM)")

    g1, g2 = st.columns(2)
    with g1:
        up_car = st.file_uploader("📥 Importar ZIP do CAR (Shapefile SICAR)", type=["zip"], key="up_car_pncf")
        if up_car and st.button("🔄 Importar Camadas do CAR e Puxar Uso do Solo", type="primary"):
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
                salvar_dossie_db(d, silencioso=True)
                st.success(f"✅ {len(camadas)} camada(s) do CAR importada(s) e Áreas (Total/RL/APP) atualizadas no Projeto Técnico!")
                st.rerun()
            else:
                st.warning("Não foram encontrados shapefiles de polígono dentro do ZIP.")

    with g2:
        busca_loc = st.text_input("🔎 Centralizar Mapa por Município / Coordenada", value=f"{d.get('imovel_municipio', '')}, {d.get('imovel_uf', 'MG')}")
        if st.button("📍 Buscar Coordenada"):
            res_loc = buscar_coordenada_local_online(busca_loc)
            if res_loc:
                st.session_state["_geo_centro"] = (res_loc[0], res_loc[1])
                st.success(f"Mapa centralizado em {res_loc[2]}")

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
        out_map = st_folium(m, height=430, width=None, key="mapa_pncf_folium")
        if out_map and out_map.get("last_active_drawing"):
            tipo_g, coords_g = extrair_geometria_desenho_folium(out_map["last_active_drawing"])
            if tipo_g == "Polígono" and coords_g:
                if st.button("➕ Adicionar Polígono Desenhado ao Imóvel", type="primary"):
                    a_ha, p_m, clat, clon = calcular_metricas_gleba_geo(coords_g, "Polígono")
                    d.setdefault("glebas_kml", []).append({
                        "nome": f"{d.get('imovel_nome') or 'Imóvel PNCF'} — Gleba {len(d.get('glebas_kml') or []) + 1}",
                        "tipo": "Polígono",
                        "coordenadas": coords_g,
                        "area_ha": a_ha,
                        "perimetro_m": p_m,
                        "centro_lat": clat,
                        "centro_lon": clon,
                        "vertices": len(coords_g),
                        "arquivo_origem": "Desenho Satélite",
                    })
                    salvar_dossie_db(d, silencioso=True)
                    st.rerun()
    else:
        components.html(montar_html_mapa_satelite_avancado(d.get("glebas_kml") or [], d.get("camadas_car") or [], centro_lat, centro_lon, zoom_ini), height=460)

    glebas = d.get("glebas_kml") or []
    if glebas:
        val_sicor = validar_glebas_sicor(glebas, d.get("camadas_car") or [])
        st.info(f"**Validação Topológica / Ambiental (SICOR):** {val_sicor['status_rotulo']} | Área total demarcada: **{val_sicor['area_demarcada_ha']:.2f} ha**")
        for er in val_sicor["erros"]:
            st.error(er)
        for al in val_sicor["alertas"]:
            st.warning(al)

        st.dataframe(pd.DataFrame([{"Nome": g.get("nome"), "Área (ha)": round(float(g.get("area_ha") or 0), 4), "Perímetro (m)": round(float(g.get("perimetro_m") or 0), 1), "Vértices": len(g.get("coordenadas") or [])} for g in glebas]), use_container_width=True, hide_index=True)
        e1, e2, e3, e4, e5 = st.columns(5)
        e1.download_button("⬇️ KML", data=gerar_kml_completo(glebas, d.get("camadas_car")), file_name="imovel_pncf.kml", mime="application/vnd.google-earth.kml+xml", use_container_width=True)
        e2.download_button("⬇️ KMZ", data=gerar_kmz_google_earth(glebas, d.get("camadas_car")), file_name="imovel_pncf.kmz", mime="application/vnd.google-earth.kmz", use_container_width=True)
        e3.download_button("⬇️ Shapefile SIRGAS 2000", data=gerar_shapefile_zip_sirgas2000(glebas, "imovel_pncf"), file_name="imovel_pncf_sirgas2000.zip", mime="application/zip", use_container_width=True)
        e4.download_button("⬇️ Excel Vértices UTM", data=gerar_excel_vertices_utm(glebas, {"cliente_nome": d.get("beneficiario_nome"), "numero_car": d.get("imovel_car"), "imovel_beneficiado_texto": d.get("imovel_nome")}), file_name="vertices_utm_pncf.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
        if e5.button("🗑️ Limpar Glebas", use_container_width=True):
            d["glebas_kml"] = []
            salvar_dossie_db(d, silencioso=True)
            st.rerun()


# ============================================================================
# ABA 4: 8 PDFs OFICIAIS (100% P&B REGULARIZE) & PACOTE ZIP OBTER CRÉDITO
# ============================================================================
elif aba_ativa == "🖨️ 4. PDFs & ZIP":
    st.subheader("🖨️ Impressão de Documentos Oficiais PNCF (100% P&B com Marca d'Água Regularize)")
    selecionados = st.multiselect("Selecione os documentos para gerar o PDF:", DOCS_PDF_DISPONIVEIS, default=DOCS_PDF_DISPONIVEIS[:4])

    c_p1, c_p2, c_p3 = st.columns(3)
    with c_p1:
        if st.button("📄 Gerar PDF Oficial PNCF", type="primary", use_container_width=True):
            if not selecionados:
                st.warning("Selecione pelo menos um documento.")
            else:
                pdf_b = gerar_pdf_pncf_bytes(d, selecionados, docs_atuais, EMPRESA_ATUAL)
                nome_arq = f"Dossie_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.pdf"
                st.download_button("⬇️ Baixar PDF Gerado", data=pdf_b, file_name=nome_arq, mime="application/pdf", use_container_width=True)

    with c_p2:
        st.download_button(
            "📊 Baixar Planilha Excel do Projeto Técnico",
            data=gerar_excel_projeto_tecnico(d, res_pt_global),
            file_name=f"Projeto_Tecnico_PNCF_{re.sub(r'[^a-zA-Z0-9]+', '_', d.get('beneficiario_nome') or 'Regularize')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    with c_p3:
        if not d.get("id"):
            st.info("Salve o dossiê para montar o pacote ZIP Obter Crédito.")
        elif st.button("📦 Montar Pacote ZIP Gov.br (4 Pastas + PDF + Excel)", use_container_width=True):
            docs_bytes = listar_docs_dossie_db(d["id"], incluir_bytes=True)
            zip_b = gerar_zip_pacote_obter_credito(d, docs_bytes)
            cpf_num = re.sub(r"\D", "", d.get("beneficiario_cpf") or "dossie")
            st.download_button("⬇️ Baixar Pacote ZIP Completo", data=zip_b, file_name=f"Pacote_ObterCredito_PNCF_{cpf_num}.zip", mime="application/zip", use_container_width=True)


# ============================================================================
# ABA 5: HISTÓRICO & CARTEIRA DE DOSSIÊS PNCF
# ============================================================================
elif aba_ativa == "🗂️ 5. Histórico":
    st.subheader("🗂️ Carteira de Dossiês PNCF Cadastrados")
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, sede_regularize, linha_pncf, beneficiario_nome, beneficiario_cpf,
                   imovel_nome, imovel_municipio, imovel_uf, valor_total_financiado,
                   etapa_tramitacao, status_dossie, atualizado_em, criado_por
            FROM pncf_dossies ORDER BY atualizado_em DESC, id DESC
        """)).fetchall()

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
        f_linha = f2.multiselect("Filtrar Modalidade", list(LINHAS_PNCF_2026.keys()))
        f_status = f3.multiselect("Filtrar Status", STATUS_DOSSIE_OPCOES)
        if busca:
            mask = df["Beneficiário"].str.contains(busca, case=False, na=False) | df["CPF"].str.contains(busca, case=False, na=False) | df["Imóvel"].str.contains(busca, case=False, na=False)
            df = df[mask]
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
                    st.session_state["_nav_aba"] = ABAS[0][0]
                    st.rerun()
            if tem_permissao("exportar_excel"):
                bio = io.BytesIO()
                df.to_excel(bio, index=False)
                c_h2.download_button("📊 Exportar Carteira (.xlsx)", data=bio.getvalue(), file_name="carteira_pncf_regularize.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
            if tem_permissao("excluir_dossie") and c_h3.button("🗑️ Excluir Dossiê", use_container_width=True):
                did_del = opcs[sel]
                with engine.begin() as conn:
                    conn.execute(text("DELETE FROM pncf_dossies WHERE id=:id"), {"id": did_del})
                registrar_auditoria("EXCLUIR_DOSSIE_PNCF", f"ID {did_del}")
                if d.get("id") == did_del:
                    st.session_state["dossie_atual"] = dossie_vazio()
                st.rerun()


# ============================================================================
# ABA 6: USUÁRIOS
# ============================================================================
elif aba_ativa == "🔐 6. Usuários" and tem_permissao("gerenciar_usuarios"):
    st.subheader("🔐 Gestão de Usuários e Permissões (Sistema PNCF)")
    with engine.connect() as conn:
        usrs = conn.execute(text("SELECT email, nome, perfil, sede_unidade, ativo, ultimo_acesso FROM pncf_usuarios ORDER BY email")).fetchall()
    st.dataframe(pd.DataFrame(usrs, columns=["E-mail", "Nome", "Perfil", "Unidade", "Ativo", "Último Acesso"]), use_container_width=True, hide_index=True)

    with st.form("form_novo_usr_pncf", enter_to_submit=False):
        st.markdown("**Cadastrar / Atualizar Usuário**")
        u1, u2, u3, u4 = st.columns(4)
        u_email = u1.text_input("E-mail *").strip().lower()
        u_nome = u2.text_input("Nome Completo *")
        u_perfil = u3.selectbox("Perfil", list(PERFIS_AUTORIZACAO.keys()))
        u_sede = u4.selectbox("Unidade Regularize", list(SEDES_REGULARIZE.keys()))
        u_senha = st.text_input("Senha *", type="password")
        if st.form_submit_button("💾 Salvar Usuário", type="primary"):
            if not u_email or not u_senha:
                st.warning("Informe e-mail e senha.")
            else:
                with engine.begin() as conn:
                    conn.execute(
                        text("""
                            INSERT INTO pncf_usuarios (email, nome, senha_hash, perfil, sede_unidade, ativo, permissoes, criado_por)
                            VALUES (:e, :n, :h, :p, :s, TRUE, CAST(:pm AS JSONB), :cp)
                            ON CONFLICT (email) DO UPDATE SET
                                nome=EXCLUDED.nome, senha_hash=EXCLUDED.senha_hash,
                                perfil=EXCLUDED.perfil, sede_unidade=EXCLUDED.sede_unidade,
                                permissoes=EXCLUDED.permissoes
                        """),
                        {
                            "e": u_email, "n": u_nome or u_email, "h": gerar_hash_senha(u_senha),
                            "p": u_perfil, "s": u_sede,
                            "pm": json.dumps(PERFIS_AUTORIZACAO[u_perfil]["permissoes"]),
                            "cp": usuario_atual,
                        },
                    )
                registrar_auditoria("SALVAR_USUARIO", f"{u_email} ({u_perfil} / {u_sede})")
                st.success("Usuário salvo!")
                st.rerun()


# ============================================================================
# ABA 7: CONFIGURAÇÕES DO SISTEMA (EXCLUSIVO ADMIN MASTER)
# ============================================================================
elif aba_ativa == "⚙️ 7. Sistema" and eh_master:
    st.subheader("⚙️ Configurações Globais — Exclusivo Admin Master")
    t_emp, t_par, t_aud = st.tabs(["🏢 Empresa & CET", "📐 Tetos PNCF & Avisos", "📜 Auditoria"])

    with t_emp:
        with st.form("form_cfg_emp", enter_to_submit=False):
            e1, e2 = st.columns(2)
            nf = e1.text_input("Nome Fantasia", value=EMPRESA_ATUAL.get("nome_fantasia", ""))
            rs = e2.text_input("Razão Social", value=EMPRESA_ATUAL.get("razao_social", ""))
            e3, e4 = st.columns(2)
            cnpj = e3.text_input("CNPJ", value=EMPRESA_ATUAL.get("cnpj", ""))
            tels = e4.text_input("Telefones", value=EMPRESA_ATUAL.get("telefones", ""))
            endc = st.text_input("Endereço Completo", value=EMPRESA_ATUAL.get("endereco_completo", ""))
            e5, e6, e7 = st.columns(3)
            cet = e5.text_input("Registro CET Padrão", value=EMPRESA_ATUAL.get("registro_cet", ""))
            rt = e6.text_input("Responsável Técnico Padrão", value=EMPRESA_ATUAL.get("responsavel_tecnico_padrao", ""))
            cr = e7.text_input("CREA / CFTA Padrão", value=EMPRESA_ATUAL.get("crea_cfta_padrao", ""))
            if st.form_submit_button("💾 Salvar Dados da Empresa", type="primary"):
                novo_emp = dict(EMPRESA_ATUAL)
                novo_emp.update({"nome_fantasia": nf, "razao_social": rs, "cnpj": cnpj, "telefones": tels, "endereco_completo": endc, "registro_cet": cet, "responsavel_tecnico_padrao": rt, "crea_cfta_padrao": cr})
                salvar_config_sistema("empresa", novo_emp, "ATUALIZAR_EMPRESA")
                st.success("Atualizado!")
                st.rerun()

    with t_par:
        with st.form("form_cfg_pncf", enter_to_submit=False):
            p1, p2, p3 = st.columns(3)
            teto_f = p1.number_input("Teto Financiamento PNCF (R$)", value=float(PARAMS_PNCF_ATUAL["teto_financiamento"]), step=1000.0, format="%.2f")
            teto_a = p2.number_input("Teto ATER Total (R$)", value=float(PARAMS_PNCF_ATUAL["ater_teto_total"]), step=500.0, format="%.2f")
            aviso = p3.text_input("Aviso Global para Equipe", value=SISTEMA_ATUAL.get("aviso_equipe", ""))
            restr_u = st.checkbox("Restringir Histórico por Unidade Regularize", value=bool(SISTEMA_ATUAL.get("restringir_dados_por_unidade", True)))
            if st.form_submit_button("💾 Salvar Parâmetros", type="primary"):
                np = dict(PARAMS_PNCF_ATUAL)
                np.update({"teto_financiamento": teto_f, "ater_teto_total": teto_a})
                ns = dict(SISTEMA_ATUAL)
                ns.update({"aviso_equipe": aviso, "restringir_dados_por_unidade": restr_u})
                salvar_config_sistema("parametros_pncf", np, "ATUALIZAR_PARAMETROS_PNCF")
                salvar_config_sistema("sistema", ns, "ATUALIZAR_SISTEMA")
                st.success("Parâmetros atualizados!")
                st.rerun()

    with t_aud:
        with engine.connect() as conn:
            logs = conn.execute(text("SELECT data_hora, usuario_email, acao, detalhes FROM pncf_auditoria ORDER BY id DESC LIMIT 100")).fetchall()
        st.dataframe(pd.DataFrame(logs, columns=["Data/Hora", "Usuário", "Ação", "Detalhes"]), use_container_width=True, hide_index=True)
