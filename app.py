import re
from datetime import date
import streamlit as st
from db_storage import (
    listar_processos,
    criar_processo,
    listar_documentos_processo,
    upload_documento,
    atualizar_documento,
    gerar_url_visualizacao,
    gerar_dossie_zip,
    verificar_alerta_validade,
    analisar_documento_pncf,
)

st.set_page_config(page_title="PNCF - Análise e Arquivamento", layout="wide")

# --- ESTADOS INICIAIS ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False
if "form_novo_key" not in st.session_state:
    st.session_state.form_novo_key = 0
if "msg_sucesso_novo" not in st.session_state:
    st.session_state.msg_sucesso_novo = False

# --- LOGIN SIMPLES ---
if not st.session_state.autenticado:
    st.title("📂 Regularize | Análise e Arquivamento PNCF")
    with st.form("login"):
        email = st.text_input("E-mail")
        senha = st.text_input("Senha", type="password")
        if st.form_submit_button("Entrar"):
            if (
                email.strip() == st.secrets["ADMIN_EMAIL"].strip()
                and senha.strip() == st.secrets["ADMIN_PASSWORD"].strip()
            ):
                st.session_state.autenticado = True
                st.session_state.usuario = email.strip()
                st.rerun()
            else:
                st.error("E-mail ou senha incorretos.")
    st.stop()

# --- NAVEGAÇÃO TOPO ---
st.title("📂 Gestão de Documentos PNCF")
aba_lista, aba_novo = st.tabs(["📋 Dossiês e Análise", "➕ Novo Processo PNCF"])

# --- ABA 2: NOVO PROCESSO ---
with aba_novo:
    st.subheader("Cadastrar Novo Dossiê")

    if st.session_state.msg_sucesso_novo:
        st.success("Dossiê criado com sucesso! Acesse a aba '📋 Dossiês e Análise'.")
        st.session_state.msg_sucesso_novo = False

    with st.form(
        f"form_novo_processo_{st.session_state.form_novo_key}",
        clear_on_submit=False,
        enter_to_submit=False,
    ):
        col1, col2 = st.columns(2)
        proponente_nome = col1.text_input("Nome do Proponente *")
        proponente_cpf = col2.text_input("CPF do Proponente *", placeholder="000.000.000-00")

        col3, col4 = st.columns(2)
        conjuge_nome = col3.text_input("Nome do Cônjuge")
        municipio = col4.text_input("Município / UF *", placeholder="Ex: Poços de Caldas - MG")

        col5, col6, col7 = st.columns(3)
        linha_pncf = col5.selectbox(
            "Linha PNCF *",
            ["PNCF Social", "PNCF Mais", "PNCF Jovem", "PNCF Empreendedor"],
        )
        imovel_nome = col6.text_input("Nome do Imóvel")
        vendedor_nome = col7.text_input("Nome do Vendedor")

        if st.form_submit_button("Criar Dossiê e Gerar Checklist"):
            if not proponente_nome.strip() or not proponente_cpf.strip() or not municipio.strip():
                st.warning("Preencha os campos obrigatórios (*).")
            else:
                criar_processo({
                    "proponente_nome": proponente_nome.strip(),
                    "proponente_cpf": proponente_cpf.strip(),
                    "conjuge_nome": conjuge_nome.strip() or None,
                    "municipio": municipio.strip(),
                    "linha_pncf": linha_pncf,
                    "imovel_nome": imovel_nome.strip() or None,
                    "vendedor_nome": vendedor_nome.strip() or None,
                    "responsavel": st.session_state.usuario,
                })
                st.session_state.form_novo_key += 1
                st.session_state.msg_sucesso_novo = True
                st.rerun()

# --- ABA 1: LISTA E ANÁLISE ---
with aba_lista:
    processos = listar_processos()
    if not processos:
        st.info("Nenhum processo cadastrado ainda. Crie o primeiro na aba '➕ Novo Processo PNCF'.")
        st.stop()

    opcoes = {
        f"{p['proponente_nome']} ({p['proponente_cpf']}) - {p['municipio']}": p
        for p in processos
    }
    selecao = st.selectbox("Selecione o Dossiê para Análise:", list(opcoes.keys()))
    proc = opcoes[selecao]
    cpf_limpo = re.sub(r"\D", "", proc["proponente_cpf"])

    documentos = listar_documentos_processo(proc["id"])

    # Métricas rápidas
    total = len(documentos)
    aprovados = sum(1 for d in documentos if d["status"] == "Aprovado")
    pendentes = sum(1 for d in documentos if d["status"] in ("Pendente", "Reprovado", "Vencido"))

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Linha", proc["linha_pncf"])
    m2.metric("Aprovados", f"{aprovados}/{total}")
    m3.metric("Pendências", pendentes)

    with m4:
        arquivos_salvos = [d for d in documentos if d.get("storage_path")]
        if arquivos_salvos:
            if st.button("📦 Preparar Dossiê (.zip)"):
                zip_bytes = gerar_dossie_zip(arquivos_salvos)
                st.download_button(
                    label="⬇️ Baixar Dossiê ZIP",
                    data=zip_bytes,
                    file_name=f"Dossie_PNCF_{cpf_limpo}.zip",
                    mime="application/zip",
                )

    st.divider()

    # Abas por Grupo de Documentos
    grupos = ["1. Proponente", "2. Vendedor", "3. Imóvel", "4. Técnico / UTE"]
    abas_grupos = st.tabs(grupos + ["📱 Pendências WhatsApp"])

    status_opcoes = [
        "Pendente",
        "Em Análise",
        "Aprovado",
        "Reprovado",
        "Vencido",
        "Não se aplica",
    ]

    for idx, grupo in enumerate(grupos):
        with abas_grupos[idx]:
            docs_grupo = [
                d for d in documentos if d["pncf_catalogo_documentos"]["grupo"] == grupo
            ]
            for doc in docs_grupo:
                cat = doc["pncf_catalogo_documentos"]
                alerta = verificar_alerta_validade(doc.get("data_validade"))
                titulo_exp = f"**{cat['nome_documento']}** — Status: `{doc['status']}` {alerta}"

                val_atual = (
                    date.fromisoformat(doc["data_validade"])
                    if doc.get("data_validade")
                    else None
                )
                status_inicial = doc["status"] if doc["status"] in status_opcoes else "Pendente"

                st.session_state.setdefault(f"st_{doc['id']}", status_inicial)
                st.session_state.setdefault(f"val_{doc['id']}", val_atual)
                st.session_state.setdefault(f"obs_{doc['id']}", doc.get("observacao_analise") or "")

                with st.expander(titulo_exp):
                    c1, c2 = st.columns([1, 1])

                    # Coluna esquerda: Upload, Visualização e Análise Automática IA
                    with c1:
                        if doc.get("storage_path"):
                            url = gerar_url_visualizacao(doc["storage_path"])
                            if url:
                                st.markdown(
                                    f"📄 Arquivo atual: [{doc.get('nome_arquivo_original', 'Abrir documento')}]({url})"
                                )
                        arquivo = st.file_uploader(
                            "Anexar/Substituir arquivo (PDF, JPG, PNG)",
                            type=["pdf", "jpg", "jpeg", "png"],
                            key=f"up_{doc['id']}",
                        )

                        if arquivo is not None:
                            assinatura_arq = f"{arquivo.name}_{arquivo.size}"
                            chave_ultimo = f"ultimo_arq_{doc['id']}"
                            chave_ia = f"analise_ia_{doc['id']}"

                            if st.session_state.get(chave_ultimo) != assinatura_arq:
                                ext = arquivo.name.split(".")[-1].lower()
                                mime_map = {
                                    "pdf": "application/pdf",
                                    "jpg": "image/jpeg",
                                    "jpeg": "image/jpeg",
                                    "png": "image/png",
                                }
                                mime_type = arquivo.type or mime_map.get(
                                    ext, "application/octet-stream"
                                )
                                with st.spinner("🤖 Analisando documento pelos critérios do PNCF..."):
                                    try:
                                        resultado = analisar_documento_pncf(
                                            arquivo.getvalue(),
                                            mime_type,
                                            cat["nome_documento"],
                                            grupo,
                                            proc,
                                        )
                                    except Exception as e:
                                        resultado = {
                                            "erro": f"Não foi possível concluir a análise automática: {e}"
                                        }

                                st.session_state[chave_ultimo] = assinatura_arq
                                st.session_state[chave_ia] = resultado

                                if resultado and not resultado.get("erro"):
                                    st_sug = resultado.get("status_sugerido")
                                    if st_sug in status_opcoes:
                                        st.session_state[f"st_{doc['id']}"] = st_sug
                                    val_sug = resultado.get("data_validade")
                                    if val_sug and isinstance(val_sug, str):
                                        try:
                                            st.session_state[f"val_{doc['id']}"] = date.fromisoformat(
                                                val_sug
                                            )
                                        except ValueError:
                                            pass
                                    resumo = (resultado.get("resumo_analise") or "").strip()
                                    if resumo:
                                        st.session_state[f"obs_{doc['id']}"] = resumo

                            resultado_ia = st.session_state.get(chave_ia)
                            if resultado_ia:
                                if resultado_ia.get("erro"):
                                    st.warning(resultado_ia["erro"])
                                else:
                                    if resultado_ia.get("compativel_pncf"):
                                        st.success(
                                            f"✅ Conforme PNCF: {resultado_ia.get('resumo_analise', '')}"
                                        )
                                    else:
                                        st.error(
                                            f"⚠️ Atenção PNCF: {resultado_ia.get('resumo_analise', '')}"
                                        )
                                    if resultado_ia.get("pontos_ok"):
                                        st.markdown(
                                            "**Pontos conformes:**\n"
                                            + "\n".join(f"- {p}" for p in resultado_ia["pontos_ok"])
                                        )
                                    if resultado_ia.get("pendencias"):
                                        st.markdown(
                                            "**Pendências / Alertas:**\n"
                                            + "\n".join(f"- {p}" for p in resultado_ia["pendencias"])
                                        )

                    # Coluna direita: Status, Validade e Observação
                    with c2:
                        novo_status = st.selectbox(
                            "Status",
                            status_opcoes,
                            key=f"st_{doc['id']}",
                        )
                        nova_validade = st.date_input(
                            "Data de Validade (se aplicável)",
                            format="DD/MM/YYYY",
                            key=f"val_{doc['id']}",
                        )
                        obs = st.text_input(
                            "Observação da Análise",
                            key=f"obs_{doc['id']}",
                        )

                    if st.button("💾 Salvar Alterações", key=f"btn_{doc['id']}"):
                        try:
                            payload = {
                                "status": novo_status,
                                "data_validade": nova_validade.isoformat() if nova_validade else None,
                                "observacao_analise": obs.strip() or None,
                                "analisado_por": st.session_state.usuario,
                            }
                            if arquivo is not None:
                                caminho = upload_documento(
                                    cpf_limpo, grupo, cat["nome_documento"], arquivo
                                )
                                payload["storage_path"] = caminho
                                payload["nome_arquivo_original"] = arquivo.name

                            atualizar_documento(doc["id"], payload)
                            st.success("Documento salvo com sucesso!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Erro ao salvar/enviar documento: {e}")

    # Aba final: Texto pronto para WhatsApp
    with abas_grupos[-1]:
        st.subheader("Resumo de Pendências para Enviar ao Produtor")
        lista_pend = [
            d for d in documentos if d["status"] in ("Pendente", "Reprovado", "Vencido")
        ]
        if not lista_pend:
            st.success("Nenhuma pendência! Dossiê pronto.")
        else:
            linhas = [
                f"Olá, {proc['proponente_nome']}! Tudo bem?",
                "Segue a lista de documentos pendentes para o processo do PNCF:\n",
            ]
            for d in lista_pend:
                nome = d["pncf_catalogo_documentos"]["nome_documento"]
                motivo = f" ({d['observacao_analise']})" if d.get("observacao_analise") else ""
                linhas.append(f"- {nome}{motivo}")
            linhas.append(
                "\nPode enviar por aqui mesmo (foto legível ou PDF). Qualquer dúvida estou à disposição!"
            )
            st.code("\n".join(linhas), language=None)
