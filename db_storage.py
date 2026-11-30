import io
import json
import re
import time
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


def _prioridade_modelo(nome: str) -> tuple:
    nome_low = nome.lower()
    match = re.match(r"^gemini-(\d+)(?:\.(\d+))?-flash(.*)$", nome_low)
    if match:
        major = int(match.group(1))
        minor = int(match.group(2) or 0)
        sufixo = match.group(3) or ""
        penalidade = 0
        if "lite" in sufixo:
            penalidade = 1
        elif "preview" in sufixo or "exp" in sufixo:
            penalidade = 2
        return (0, penalidade, -major, -minor, nome_low)
    return (1, 0, 0, 0, nome_low)


def _listar_modelos_flash(client) -> list[str]:
    padrao = [
        "gemini-3.8-flash",
        "gemini-3.0-flash",
        "gemini-3-flash-preview",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
    ]
    bloqueados = (
        "tts",
        "audio",
        "image",
        "embedding",
        "live",
        "omni",
        "robotics",
        "computer-use",
    )

    encontrados = []
    try:
        for m in client.models.list():
            nome = (getattr(m, "name", "") or "").replace("models/", "").strip()
            nome_low = nome.lower()
            acoes = getattr(m, "supported_actions", None) or []
            if (
                "flash" in nome_low
                and nome_low != "gemini-2.5-flash"
                and not any(b in nome_low for b in bloqueados)
                and (not acoes or "generateContent" in acoes)
            ):
                encontrados.append(nome)
    except Exception:
        pass

    ordenados = sorted(set(encontrados), key=_prioridade_modelo)
    lista_final = []
    for nome in ordenados + padrao:
        if nome not in lista_final:
            lista_final.append(nome)
    return lista_final[:6]


def _gerar_com_modelo_disponivel(client, contents, config):
    modelos = _listar_modelos_flash(client)
    erros_cota = []
    erros_temporarios = []
    ultimo_erro = None

    for modelo in modelos:
        try:
            return client.models.generate_content(
                model=modelo,
                contents=contents,
                config=config,
            )
        except Exception as e:
            ultimo_erro = e
            msg = str(e)
            if "404" in msg or "NOT_FOUND" in msg:
                continue
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                erros_cota.append(modelo)
                continue
            if (
                "503" in msg
                or "UNAVAILABLE" in msg
                or "500" in msg
                or "INTERNAL" in msg
                or "high demand" in msg.lower()
            ):
                erros_temporarios.append(modelo)
                time.sleep(1.5)
                continue
            raise

    # Se todos falharam por sobrecarga temporária (503), faz uma nova tentativa no primeiro modelo
    if erros_temporarios:
        time.sleep(2.5)
        try:
            return client.models.generate_content(
                model=erros_temporarios[0],
                contents=contents,
                config=config,
            )
        except Exception:
            raise RuntimeError(
                "Os servidores da IA estão com pico momentâneo de acessos (503). "
                "Aguarde alguns segundos, atualize a página (F5) e anexe o arquivo novamente, "
                "ou clique em Salvar Alterações para guardar o documento mesmo sem a análise."
            )

    if erros_cota:
        testados = ", ".join(erros_cota)
        raise RuntimeError(
            f"Sem cota gratuita disponível nos modelos testados ({testados}). "
            "Verifique o plano/faturamento da chave no Google AI Studio (aistudio.google.com/apikey)."
        )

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
