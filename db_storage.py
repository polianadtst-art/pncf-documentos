import io
import json
import re
import unicodedata
import zipfile
from datetime import date
import streamlit as st
from supabase import create_client, Client
from google import genai
from google.genai import types

BUCKET_NAME = "pncf-documentos"


def _sanitizar_nome(texto: str, max_len: int = 50) -> str:
    sem_acento = (
        unicodedata.normalize("NFKD", texto or "")
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    limpo = re.sub(r"[^a-zA-Z0-9_-]+", "_", sem_acento).strip("_")
    return (limpo or "arquivo")[:max_len]


@st.cache_resource
def get_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


def listar_processos():
    sb = get_supabase()
    res = sb.table("pncf_processos").select("*").order("criado_em", desc=True).execute()
    return res.data or []


def criar_processo(dados: dict):
    sb = get_supabase()
    res = sb.table("pncf_processos").insert(dados).execute()
    processo_id = res.data[0]["id"]

    catalogo = sb.table("pncf_catalogo_documentos").select("id").execute().data or []
    itens = [
        {"processo_id": processo_id, "catalogo_id": item["id"], "status": "Pendente"}
        for item in catalogo
    ]
    if itens:
        sb.table("pncf_documentos_processo").insert(itens).execute()
    return processo_id


def listar_documentos_processo(processo_id: str):
    sb = get_supabase()
    res = (
        sb.table("pncf_documentos_processo")
        .select(
            "*, pncf_catalogo_documentos(grupo, nome_documento, obrigatorio, possui_validade, ordem)"
        )
        .eq("processo_id", processo_id)
        .execute()
    )
    dados = res.data or []
    dados.sort(
        key=lambda x: (
            x["pncf_catalogo_documentos"]["grupo"],
            x["pncf_catalogo_documentos"]["ordem"],
        )
    )
    return dados


def upload_documento(cpf_limpo: str, grupo: str, nome_doc: str, uploaded_file) -> str:
    sb = get_supabase()
    cpf_pasta = _sanitizar_nome(cpf_limpo or "sem_cpf", max_len=20)
    grupo_pasta = _sanitizar_nome(grupo, max_len=40)
    nome_seguro = _sanitizar_nome(nome_doc, max_len=50)
    extensao = _sanitizar_nome(uploaded_file.name.split(".")[-1].lower(), max_len=10)
    storage_path = f"{cpf_pasta}/{grupo_pasta}/{nome_seguro}.{extensao}"
    content_type = uploaded_file.type or "application/octet-stream"

    sb.storage.from_(BUCKET_NAME).upload(
        path=storage_path,
        file=uploaded_file.getvalue(),
        file_options={"content-type": content_type, "upsert": "true"},
    )
    return storage_path


def atualizar_documento(doc_id: str, payload: dict):
    sb = get_supabase()
    sb.table("pncf_documentos_processo").update(payload).eq("id", doc_id).execute()


def gerar_url_visualizacao(storage_path: str, expira_segundos: int = 300) -> str:
    sb = get_supabase()
    res = sb.storage.from_(BUCKET_NAME).create_signed_url(storage_path, expira_segundos)
    return res.get("signedURL") or res.get("signedUrl") or ""


def gerar_dossie_zip(documentos: list) -> bytes:
    sb = get_supabase()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for doc in documentos:
            if doc.get("storage_path"):
                conteudo = sb.storage.from_(BUCKET_NAME).download(doc["storage_path"])
                caminho_no_zip = doc["storage_path"].split("/", 1)[-1]
                zf.writestr(caminho_no_zip, conteudo)
    buffer.seek(0)
    return buffer.getvalue()


def verificar_alerta_validade(data_validade_str: str | None) -> str:
    if not data_validade_str:
        return ""
    validade = date.fromisoformat(data_validade_str)
    dias = (validade - date.today()).days
    if dias < 0:
        return f"🔴 Vencido há {abs(dias)} dias"
    if dias <= 15:
        return f"🟡 Vence em {dias} dias"
    return f"🟢 Válido ({dias} dias)"


def _gerar_com_modelo_disponivel(client, contents, config):
    modelos_tentativa = [
        "gemini-3.0-flash",
        "gemini-3-flash-preview",
        "gemini-flash-latest",
    ]
    ultimo_erro = None

    for modelo in modelos_tentativa:
        try:
            return client.models.generate_content(
                model=modelo,
                contents=contents,
                config=config,
            )
        except Exception as e:
            ultimo_erro = e
            if "404" not in str(e) and "NOT_FOUND" not in str(e):
                raise

    # Se nenhum dos nomes padrão responder, localiza automaticamente o modelo Flash ativo na conta
    try:
        candidatos = []
        bloqueados = ("tts", "audio", "image", "embedding", "live", "2.5-flash")
        for m in client.models.list():
            nome = (getattr(m, "name", "") or "").replace("models/", "")
            nome_low = nome.lower()
            acoes = getattr(m, "supported_actions", None) or []
            if (
                "flash" in nome_low
                and not any(b in nome_low for b in bloqueados)
                and (not acoes or "generateContent" in acoes)
                and nome not in modelos_tentativa
            ):
                candidatos.append(nome)

        for nome_modelo in sorted(candidatos, reverse=True):
            try:
                return client.models.generate_content(
                    model=nome_modelo,
                    contents=contents,
                    config=config,
                )
            except Exception as e:
                ultimo_erro = e
                if "404" not in str(e) and "NOT_FOUND" not in str(e):
                    raise
    except Exception:
        pass

    raise ultimo_erro


def analisar_documento_pncf(
    file_bytes: bytes,
    mime_type: str,
    nome_doc: str,
    grupo: str,
    dados_processo: dict,
) -> dict:
    api_key = (
        st.secrets.get("GEMINI_API_KEY", "").strip()
        if "GEMINI_API_KEY" in st.secrets
        else ""
    )
    if not api_key:
        return {
            "erro": "Para ativar a análise automática com IA, adicione GEMINI_API_KEY nos Secrets do Streamlit."
        }

    if not mime_type or mime_type == "image/jpg":
        mime_type = "image/jpeg"

    client = genai.Client(api_key=api_key)
    hoje = date.today().isoformat()

    prompt = f"""
Você é um analista técnico especialista no Programa Nacional de Crédito Fundiário (PNCF - Brasil).
Analise o documento anexado (imagem ou PDF) e verifique se está de acordo para enquadramento de beneficiário do PNCF.

Dados do dossiê cadastrado:
- Proponente: {dados_processo.get('proponente_nome') or 'Não informado'}
- CPF: {dados_processo.get('proponente_cpf') or 'Não informado'}
- Cônjuge: {dados_processo.get('conjuge_nome') or 'Não informado'}
- Município/UF: {dados_processo.get('municipio') or 'Não informado'}
- Linha PNCF pretendida: {dados_processo.get('linha_pncf') or 'Não informada'}
- Imóvel: {dados_processo.get('imovel_nome') or 'Não informado'}
- Vendedor: {dados_processo.get('vendedor_nome') or 'Não informado'}
- Grupo do checklist: {grupo}
- Documento esperado neste campo: {nome_doc}
- Data atual: {hoje}

Critérios obrigatórios de análise:
1. Legibilidade e correspondência: o arquivo está legível, completo e corresponde ao documento esperado ({nome_doc})?
2. Conferência cadastral: nome, CPF, município, imóvel e vendedor batem com o dossiê?
3. Critérios de enquadramento do PNCF aplicáveis ao tipo de documento:
   - Identidade/Nascimento: idade entre 18 e 65 anos (ou 18 a 29 anos para PNCF Jovem).
   - Experiência rural (CAF/DAP, CTPS, declarações de sindicato/EMATER/ATER, notas): comprovação de pelo menos 5 anos nos últimos 15 anos.
   - Renda e patrimônio (IRPF, CNIS, CAF/DAP, declarações): compatibilidade com os limites da linha {dados_processo.get('linha_pncf')}.
   - Certidões / Situação cadastral / Imóvel: regularidade fiscal/cadastral, ausência de impedimentos (ex.: não ser proprietário rural acima da fração mínima nem beneficiário anterior de reforma agrária/crédito fundiário) e validade vigente em {hoje}.

Responda EXCLUSIVAMENTE em JSON válido com esta estrutura:
{{
  "status_sugerido": "Aprovado" ou "Reprovado" ou "Vencido" ou "Em Análise",
  "compativel_pncf": true ou false,
  "data_validade": "YYYY-MM-DD" ou null,
  "resumo_analise": "Parecer técnico objetivo em português (até 3 frases) para registro na observação da análise.",
  "pontos_ok": ["lista curta do que está em conformidade"],
  "pendencias": ["lista curta de divergências, falhas ou impedimentos; vazia se estiver tudo certo"]
}}
"""

    response = _gerar_com_modelo_disponivel(
        client=client,
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1,
        ),
    )

    texto = (response.text or "").strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    return json.loads(texto)
