import io
import zipfile
from datetime import date
import streamlit as st
from supabase import create_client, Client

BUCKET_NAME = "pncf-documentos"

@st.cache_resource
def get_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

def listar_processos():
    sb = get_supabase()
    res = sb.table("pncf_processos").select("*").order("criado_em", desc=True).execute()
    return res.data or []

def criar_processo(dados: dict):
    sb = get_supabase()
    # 1. Cria o processo
    res = sb.table("pncf_processos").insert(dados).execute()
    processo_id = res.data[0]["id"]

    # 2. Puxa o catálogo padrão e cria os 19 itens automaticamente para este processo
    catalogo = sb.table("pncf_catalogo_documentos").select("id").execute().data or []
    itens = [{"processo_id": processo_id, "catalogo_id": item["id"], "status": "Pendente"} for item in catalogo]
    if itens:
        sb.table("pncf_documentos_processo").insert(itens).execute()
    return processo_id

def listar_documentos_processo(processo_id: str):
    sb = get_supabase()
    res = (
        sb.table("pncf_documentos_processo")
        .select("*, pncf_catalogo_documentos(grupo, nome_documento, obrigatorio, possui_validade, ordem)")
        .eq("processo_id", processo_id)
        .execute()
    )
    dados = res.data or []
    # Ordena por grupo e ordem do catálogo
    dados.sort(key=lambda x: (x["pncf_catalogo_documentos"]["grupo"], x["pncf_catalogo_documentos"]["ordem"]))
    return dados

def upload_documento(cpf_limpo: str, grupo: str, nome_doc: str, uploaded_file) -> str:
    sb = get_supabase()
    grupo_pasta = grupo.replace(" ", "_").replace(".", "").replace("/", "_")
    extensao = uploaded_file.name.split(".")[-1].lower()
    nome_seguro = "".join(c if c.isalnum() else "_" for c in nome_doc)[:50]
    storage_path = f"{cpf_limpo}/{grupo_pasta}/{nome_seguro}.{extensao}"

    sb.storage.from_(BUCKET_NAME).upload(
        path=storage_path,
        file=uploaded_file.getvalue(),
        file_options={"content-type": uploaded_file.type, "upsert": "true"}
    )
    return storage_path

def atualizar_documento(doc_id: str, payload: dict):
    sb = get_supabase()
    sb.table("pncf_documentos_processo").update(payload).eq("id", doc_id).execute()

def gerar_url_visualizacao(storage_path: str, expira_segundos: int = 300) -> str:
    sb = get_supabase()
    res = sb.storage.from_(BUCKET_NAME).create_signed_url(storage_path, expira_segundos)
    return res["signedURL"]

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
