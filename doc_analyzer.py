# ============================================================================
# ARQUIVO: doc_analyzer.py (Versão 5.0 PNCF — Análise Rápida em Lote & Relatório de Pendências)
# O QUE ESTE ARQUIVO FAZ:
#   - Auto-identificação rápida de PDFs/JPGs/PNGs nos 33 documentos oficiais PNCF
#   - Motor determinístico instantâneo de enquadramento PNCF 2026 + sugestão
#     automática da melhor modalidade (Social / Jovem / Mais / Empreendedor)
#   - Análise individual de documentos via IA Gemini (REST) com extração de
#     dados para autopreenchimento em 1 clique e fallback contra 404/429/503
#   - Gerador IA de Parecer Consolidado UTE e Justificativa Técnica do Projeto
#     (adaptada às culturas e área útil escolhidas)
#   - Integração Agro Brasil + Sustentável (MAPA / RASOE) e mensagens WhatsApp
# ============================================================================

import base64
import io
import json
import math
import re
import time
import unicodedata
import urllib.error
import urllib.request
import zlib
from datetime import date, datetime, timedelta

from config import (
    CATALOGO_DOCS_PNCF,
    ESTADOS_NORTE,
    GRUPOS_DOCS_PNCF,
    LINHAS_PNCF_2026,
    MUNICIPIOS_SUDENE_MG,
    PARAMETROS_PNCF_2026,
)

TAMANHO_MAX_UPLOAD_BYTES = 12 * 1024 * 1024  # 12 MB por arquivo

GEMINI_MODELOS_PADRAO = [
    "gemini-3.0-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
]

GEMINI_BLOQUEADOS = (
    "tts",
    "audio",
    "image",
    "embedding",
    "live",
    "omni",
    "robotics",
    "computer-use",
    "gemini-2.5-flash",
)


def _norm_txt(texto):
    n = unicodedata.normalize("NFKD", str(texto or "").upper())
    return "".join(c for c in n if not unicodedata.combining(c)).strip()


def _parse_data_flex(valor):
    if not valor:
        return None
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if isinstance(valor, datetime):
        return valor.date()
    s = str(valor).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except Exception:
            pass
    return None


def _to_float(valor, padrao=0.0):
    if valor is None or valor == "":
        return float(padrao)
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip().replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return float(padrao)


def _fmt_brl(valor):
    v = _to_float(valor, 0.0)
    txt = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {txt}"


def calcular_idade_anos(data_nascimento, ref=None):
    dn = _parse_data_flex(data_nascimento)
    if not dn:
        return None
    hoje = ref or date.today()
    return hoje.year - dn.year - ((hoje.month, hoje.day) < (dn.month, dn.day))


def preparar_arquivo_para_upload(nome_arquivo, mime_type, raw_bytes):
    if not raw_bytes:
        return False, None, "Arquivo vazio."
    if len(raw_bytes) > TAMANHO_MAX_UPLOAD_BYTES:
        mb = len(raw_bytes) / (1024 * 1024)
        return False, None, f"Arquivo '{nome_arquivo}' excede 12 MB ({mb:.1f} MB). Compacte o PDF."
    ext = (nome_arquivo or "").rsplit(".", 1)[-1].lower() if "." in (nome_arquivo or "") else ""
    mime_map = {
        "pdf": "application/pdf",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    mt = (mime_type or "").lower().strip()
    if not mt or mt in ("application/octet-stream", "image/jpg"):
        mt = mime_map.get(ext, "application/pdf")
    return True, {"nome": nome_arquivo, "mime_type": mt, "bytes": raw_bytes, "tamanho": len(raw_bytes)}, ""


def _extrair_texto_rapido_pdf(raw_bytes, max_chars=6000):
    if not raw_bytes:
        return ""
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
        partes = []
        total = 0
        for p in reader.pages[:6]:
            t = p.extract_text() or ""
            if t:
                partes.append(t)
                total += len(t)
                if total >= max_chars:
                    break
        if partes:
            return "\n".join(partes)[:max_chars]
    except Exception:
        pass
    try:
        textos = []
        for m in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw_bytes, re.DOTALL):
            bloco = m.group(1)
            try:
                dec = zlib.decompress(bloco)
            except Exception:
                dec = bloco
            for s in re.findall(rb"\(([^()]{3,200})\)", dec):
                try:
                    textos.append(s.decode("latin1", errors="ignore"))
                except Exception:
                    pass
            if sum(len(x) for x in textos) >= max_chars:
                break
        return " ".join(textos)[:max_chars]
    except Exception:
        return ""


REGRAS_ID_PNCF = [
    ("Relatório Agro Brasil + Sustentável (RASOE / Conformidade Ambiental)",
     ("RASOE", "AGRO BRASIL", "SUSTENTAVEL", "MAPA", "DESMATAMENTO")),
    ("Extrato CNIS — Vínculos e Remunerações (Gov.br — Titular e Cônjuge)",
     ("CNIS", "EXTRATO PREVIDENCIARIO", "VINCULOS E REMUNERACOES", "MEU INSS", "NIT")),
    ("Comprovante do CadÚnico (Obrigatório PNCF Social)",
     ("CADUNICO", "CADASTRO UNICO", "FOLHA RESUMO", "NIS", "DATAPREV")),
    ("Carteira de Trabalho — CTPS Digital ou Física (Titular e Cônjuge)",
     ("CTPS", "CARTEIRA DE TRABALHO", "PREVIDENCIA SOCIAL")),
    ("Certidão de Quitação Eleitoral — TRE (Titular e Cônjuge)",
     ("QUITACAO ELEITORAL", "JUSTICA ELEITORAL", "TSE", "TITULO DE ELEITOR", "ELEICAO")),
    ("Comprovação de Experiência Rural (STTR + Ficha de Filiação / EMATER / Notas / Contratos)",
     ("EXPERIENCIA RURAL", "SINDICATO DOS TRABALHADORES", "STTR", "FICHA DE FILIACAO", "COMODATO", "ARRENDAMENTO", "PARCERIA")),
    ("Declaração de Consulta ao SICOR / BACEN (Modelo MDA)",
     ("SICOR", "CONSULTA AO SICOR", "BACEN", "SCR")),
    ("CAF / DAP Ativa (Opcional — Complementar)",
     ("CAF", "CADASTRO NACIONAL DA AGRICULTURA FAMILIAR", "DAP", "APTIDAO AO PRONAF")),
    ("Autodeclaração PNCF e Formulários Oficiais MDA",
     ("AUTODECLARACAO", "TERMO DE ENQUADRAMENTO", "DECLARACAO PNCF")),
    ("Declaração de Intenção de Venda Assinada pelo Vendedor (e Cônjuge)",
     ("INTENCAO DE VENDA", "PROMESSA DE COMPRA E VENDA", "OPCAO DE COMPRA")),
    ("Certidão de Ônus Reais, Gravames e Ações Reais e Reipersecutórias",
     ("ONUS REAIS", "CERTIDAO DE ONUS", "GRAVAMES", "ACOES REAIS")),
    ("Certidão Vintenária (Cadeia Dominial de 20 Anos)",
     ("VINTENARIA", "CADEIA DOMINIAL", "VINTE ANOS")),
    ("Matrícula Atualizada / Certidão de Inteiro Teor do Imóvel",
     ("MATRICULA", "INTEIRO TEOR", "REGISTRO DE IMOVEIS", "CRI")),
    ("CCIR Atualizado e Quitado (INCRA)",
     ("CCIR", "CERTIFICADO DE CADASTRO DE IMOVEL RURAL", "INCRA", "SNCR")),
    ("Certidão de Regularidade Fiscal do Imóvel Rural (CND ITR / CIB)",
     ("ITR", "CIB", "NIRF", "IMPOSTO SOBRE A PROPRIEDADE TERRITORIAL RURAL")),
    ("CAR — Recibo de Inscrição E Demonstrativo de Situação",
     ("SICAR", "CAR", "CADASTRO AMBIENTAL RURAL", "DEMONSTRATIVO DA SITUACAO", "RECIBO DE INSCRICAO")),
    ("Peças Técnicas Georreferenciadas (Planta + Memorial UTM SIRGAS 2000 + ART + SIGEF)",
     ("SIGEF", "MEMORIAL DESCRITIVO", "GEORREFERENCIAMENTO", "PLANTA TOPOGRAFICA", "SIRGAS")),
    ("Laudo de Avaliação do Imóvel Rural + ART do Laudo",
     ("LAUDO DE AVALIACAO", "AVALIACAO DO IMOVEL", "VALOR DA TERRA NUA", "VTN")),
    ("Parecer ou Ata do CMDRS (Conselho Municipal de Desenvolvimento Rural Sustentável)",
     ("CMDRS", "CONSELHO MUNICIPAL DE DESENVOLVIMENTO RURAL", "ATA DO CONSELHO")),
    ("Certificado CET + Plano de Assistência Técnica (PAT 5 anos) + Contrato ATER",
     ("CET", "PLANO DE ASSISTENCIA TECNICA", "CONTRATO DE ATER", "CREDENCIAMENTO ATER")),
    ("Projeto Técnico de Financiamento PNCF (SAT + SIB + Fluxo de Caixa) + ART/TRT",
     ("PROJETO TECNICO", "SUBPROJETO DE AQUISICAO", "SAT", "SIB", "PROJETO PNCF")),
    ("Comprovante de Protocolo Gov.br (Obter Crédito Fundiário) / PRONAF A",
     ("OBTER CREDITO", "PROTOCOLO PNCF", "PRONAF A")),
    ("Certidão de Regularidade do FGTS — CRF Caixa (Vendedor)",
     ("FGTS", "CRF", "REGULARIDADE DO EMPREGADOR")),
    ("Certidões Negativas de Ações Cíveis, Pessoais e Reipersecutórias (Vendedor e Cônjuge)",
     ("ACOES CIVEIS", "DISTRIBUIDOR CIVEL", "REIPERSECUTORIAS", "TJMG", "CERTIDAO CIVEL")),
    ("CND Federal e Dívida Ativa da União do Vendedor (RFB/PGFN)",
     ("DIVIDA ATIVA DA UNIAO", "PGFN", "TRIBUTOS FEDERAIS", "CND FEDERAL")),
    ("CND Estadual e Municipal do Vendedor",
     ("CND ESTADUAL", "CND MUNICIPAL", "SEF MG", "DEBITOS ESTADUAIS", "DEBITOS MUNICIPAIS")),
    ("Declaração e Comprovantes de Renda e Patrimônio (IRPF / Recibos / Declaração)",
     ("IRPF", "IMPOSTO DE RENDA", "DECLARACAO DE RENDA", "PATRIMONIO", "HOLERITE", "CONTRACHEQUE")),
    ("Comprovante de Estado Civil (Nascimento/Casamento/União Estável/Divórcio)",
     ("CASAMENTO", "NASCIMENTO", "UNIAO ESTAVEL", "DIVORCIO", "OBITO", "ESTADO CIVIL")),
    ("Comprovante de Residência Atualizado",
     ("RESIDENCIA", "CEMIG", "COPASA", "ENERGIA ELETRICA", "CONTA DE LUZ", "CONTA DE AGUA")),
    ("RG e CPF do Beneficiário (e Cônjuge)",
     ("CNH", "CARTEIRA NACIONAL DE HABILITACAO", "IDENTIDADE", "RG", "CPF", "CIN", "CHH")),
]


def identificar_documento_pncf(nome_arquivo, mime_type="", raw_bytes=b"", grupo_forcado=None):
    base_nome = _norm_txt(nome_arquivo)
    eh_pdf = "pdf" in str(mime_type).lower() or str(nome_arquivo).lower().endswith(".pdf")
    texto_pdf = _norm_txt(_extrair_texto_rapido_pdf(raw_bytes, max_chars=4000)) if eh_pdf else ""

    eh_vendedor = any(k in base_nome for k in ("VENDEDOR", "PROPRIETARIO", "ALIENANTE", "CONTRATO SOCIAL", "CNPJ"))
    melhor_tipo = None
    melhor_score = 0

    for tipo_doc, palavras in REGRAS_ID_PNCF:
        info = CATALOGO_DOCS_PNCF.get(tipo_doc, {})
        if grupo_forcado and info.get("grupo") != grupo_forcado:
            continue
        score = 0
        for p in palavras:
            if p in base_nome:
                score += 4
            elif p in texto_pdf:
                score += 2
        if score > melhor_score:
            melhor_score = score
            melhor_tipo = tipo_doc

    if melhor_tipo and eh_vendedor and not grupo_forcado:
        mapa_v = {
            "RG e CPF do Beneficiário (e Cônjuge)": "RG e CPF do Vendedor e Cônjuge (ou Sócios/Representantes se PJ)",
            "Comprovante de Estado Civil (Nascimento/Casamento/União Estável/Divórcio)": "Comprovante de Estado Civil do Vendedor (PF) ou Contrato Social + CNPJ (PJ)",
            "Comprovante de Residência Atualizado": "Comprovante de Residência / Endereço do Vendedor",
        }
        melhor_tipo = mapa_v.get(melhor_tipo, melhor_tipo)

    if not melhor_tipo:
        melhor_tipo = "RG e CPF do Beneficiário (e Cônjuge)"
        if grupo_forcado:
            for k, v in CATALOGO_DOCS_PNCF.items():
                if v["grupo"] == grupo_forcado:
                    melhor_tipo = k
                    break

    info_f = CATALOGO_DOCS_PNCF.get(melhor_tipo, {"grupo": "BENEFICIARIO"})
    return {
        "tipo_documento": melhor_tipo,
        "grupo": info_f.get("grupo", "BENEFICIARIO"),
        "confianca": "ALTA" if melhor_score >= 4 else ("MEDIA" if melhor_score >= 2 else "BAIXA"),
    }


def verificar_validade_documento(doc_dict, ref=None):
    hoje = ref or date.today()
    dt_val = _parse_data_flex(doc_dict.get("data_validade"))
    if not dt_val:
        dt_em = _parse_data_flex(doc_dict.get("data_emissao"))
        dias_regra = (CATALOGO_DOCS_PNCF.get(doc_dict.get("tipo_documento", "")) or {}).get("validade_dias")
        if dt_em and dias_regra:
            dt_val = dt_em + timedelta(days=int(dias_regra))
    if not dt_val:
        return {"situacao": "SEM_VALIDADE", "rotulo": "", "dias_restantes": None}
    dias = (dt_val - hoje).days
    if dias < 0:
        return {"situacao": "VENCIDO", "rotulo": f"🔴 Vencido há {abs(dias)}d ({dt_val.strftime('%d/%m/%Y')})", "dias_restantes": dias}
    if dias <= 15:
        return {"situacao": "ALERTA", "rotulo": f"🟡 Vence em {dias}d ({dt_val.strftime('%d/%m/%Y')})", "dias_restantes": dias}
    return {"situacao": "VALIDO", "rotulo": f"🟢 Válido ({dias}d)", "dias_restantes": dias}


def verificar_elegibilidade_sudene_norte(municipio, uf):
    uf_norm = _norm_txt(uf)[:2]
    mun_norm = _norm_txt(municipio)
    if uf_norm in ESTADOS_NORTE:
        return True, f"Região Norte ({uf_norm}) — elegível ao PNCF Social."
    if uf_norm in {"AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"}:
        return True, f"Região Nordeste / SUDENE ({uf_norm}) — elegível ao PNCF Social."
    if uf_norm == "MG":
        if mun_norm in MUNICIPIOS_SUDENE_MG:
            return True, f"{municipio}/MG integra a área da SUDENE — elegível ao PNCF Social."
        return False, f"{municipio}/MG está fora da área mineira da SUDENE. Use PNCF Jovem, Mais ou Empreendedor."
    if uf_norm == "ES":
        return False, "Apenas municípios do Norte do ES integram a SUDENE; confirme no mapa oficial."
    return False, f"{municipio}/{uf_norm} está fora da Região Norte e SUDENE — utilize PNCF Jovem, Mais ou Empreendedor."


def sugerir_melhor_linha_pncf(dossie):
    """Retorna rapidamente a modalidade mais vantajosa (menores juros / maior bônus) elegível para o candidato."""
    idade = calcular_idade_anos(dossie.get("beneficiario_data_nasc"))
    renda = _to_float(dossie.get("renda_bruta_anual"), 0.0)
    pat_bruto = _to_float(dossie.get("patrimonio_bruto"), 0.0)
    val_casa = _to_float(dossie.get("valor_casa_moradia"), 0.0)
    val_her = _to_float(dossie.get("valor_cota_heranca"), 0.0) if dossie.get("compra_entre_herdeiros") else 0.0
    pat_af = max(0.0, pat_bruto - val_casa - val_her)
    mun = dossie.get("imovel_municipio") or dossie.get("beneficiario_municipio") or ""
    uf = dossie.get("imovel_uf") or dossie.get("beneficiario_uf") or "MG"
    ok_sud, _ = verificar_elegibilidade_sudene_norte(mun, uf)

    # Ordem de vantagem financeira (menor juros / maior bônus)
    if ok_sud and dossie.get("possui_cadunico") and renda <= LINHAS_PNCF_2026["PNCF Social"]["renda_max"] and pat_af <= LINHAS_PNCF_2026["PNCF Social"]["patrimonio_max"]:
        return "PNCF Social"
    if idade is not None and 16 <= idade <= 29 and renda <= LINHAS_PNCF_2026["PNCF Jovem"]["renda_max"] and pat_af <= LINHAS_PNCF_2026["PNCF Jovem"]["patrimonio_max"]:
        return "PNCF Jovem"
    if renda <= LINHAS_PNCF_2026["PNCF Mais"]["renda_max"] and pat_af <= LINHAS_PNCF_2026["PNCF Mais"]["patrimonio_max"]:
        return "PNCF Mais"
    if renda <= LINHAS_PNCF_2026["PNCF Empreendedor"]["renda_max"] and pat_af <= LINHAS_PNCF_2026["PNCF Empreendedor"]["patrimonio_max"]:
        return "PNCF Empreendedor"
    return None


def simular_parcela_pncf(valor_total, juros_aa_pct, prazo_anos, carencia_meses, bonus_pct):
    val = _to_float(valor_total, 0.0)
    if val <= 0:
        return {"parcela_anual_cheia": 0.0, "parcela_anual_com_bonus": 0.0, "anos_amortizacao": 0}
    prazo = max(1, min(int(_to_float(prazo_anos, 25)), 25))
    car_anos = math.ceil(max(0, min(int(_to_float(carencia_meses, 36)), 36)) / 12.0)
    n = max(1, prazo - car_anos)
    i = max(0.0, _to_float(juros_aa_pct, 2.5)) / 100.0
    pmt = (val / n) if i == 0 else val * (i * ((1 + i) ** n)) / (((1 + i) ** n) - 1)
    desc = max(0.0, min(_to_float(bonus_pct, 0.0), 100.0)) / 100.0
    return {
        "parcela_anual_cheia": round(pmt, 2),
        "parcela_anual_com_bonus": round(pmt * (1.0 - desc), 2),
        "anos_amortizacao": n,
    }


def avaliar_enquadramento_pncf(dossie, docs_anexados=None, params_override=None):
    docs_anexados = docs_anexados or []
    params = dict(PARAMETROS_PNCF_2026)
    if isinstance(params_override, dict):
        params.update({k: v for k, v in params_override.items() if v is not None})

    linha_nome = dossie.get("linha_pncf") or "PNCF Mais"
    linha = LINHAS_PNCF_2026.get(linha_nome, LINHAS_PNCF_2026["PNCF Mais"])
    itens_ok, alertas, impedimentos = [], [], []

    # 1. Idade
    idade = calcular_idade_anos(dossie.get("beneficiario_data_nasc"))
    if idade is None:
        alertas.append("Informe a data de nascimento do beneficiário para validar a faixa etária.")
    elif idade < 16:
        impedimentos.append(f"Idade ({idade} anos) inferior ao mínimo legal (16 anos emancipado / 18 anos).")
    elif idade in (16, 17):
        if dossie.get("beneficiario_emancipado"):
            itens_ok.append(f"Jovem de {idade} anos emancipado (exige averbação de emancipação).")
        else:
            impedimentos.append(f"Beneficiário com {idade} anos exige emancipação registrada em cartório.")
    elif linha_nome == "PNCF Jovem" and idade >= 30:
        impedimentos.append(f"PNCF Jovem exige menos de 30 anos (candidato tem {idade} anos).")
    elif idade > 70:
        impedimentos.append(f"Idade ({idade} anos) acima do limite regulamentar de 70 anos.")
    else:
        itens_ok.append(f"Idade compatível com {linha_nome}: {idade} anos.")

    # 2. Experiência rural
    exp_anos = _to_float(dossie.get("experiencia_rural_anos"), 0.0)
    if linha_nome == "PNCF Jovem" and idade is not None and 16 <= idade <= 19:
        min_exp = params["experiencia_jovem_16_19_anos"]
        if exp_anos >= min_exp or dossie.get("escola_tecnica_ou_origem_familiar"):
            itens_ok.append(f"Experiência/origem rural atendida para jovem de {idade} anos.")
        else:
            impedimentos.append(f"Jovens 16–19 no PNCF Jovem exigem mín. {min_exp:.0f} anos de origem familiar ou escola técnica/CEFFA.")
    else:
        min_exp = params["experiencia_min_anos"]
        if exp_anos >= min_exp:
            itens_ok.append(f"Experiência rural ({exp_anos:.1f} anos) atende ao mínimo de {min_exp:.0f} anos nos últimos 15 anos.")
        else:
            impedimentos.append(f"Experiência rural ({exp_anos:.1f} anos) abaixo do mínimo obrigatório de {min_exp:.0f} anos nos últimos 15 anos.")

    # 3. Renda e Patrimônio
    renda = _to_float(dossie.get("renda_bruta_anual"), 0.0)
    if renda <= 0:
        alertas.append("Renda bruta familiar anual zerada — confirme com CNIS/IRPF.")
    elif renda <= linha["renda_max"]:
        itens_ok.append(f"Renda bruta anual ({_fmt_brl(renda)}) dentro do teto de {linha_nome} ({_fmt_brl(linha['renda_max'])}).")
    else:
        impedimentos.append(f"Renda bruta anual ({_fmt_brl(renda)}) ultrapassa o teto de {linha_nome} ({_fmt_brl(linha['renda_max'])}).")

    pat_bruto = _to_float(dossie.get("patrimonio_bruto"), 0.0)
    val_casa = _to_float(dossie.get("valor_casa_moradia"), 0.0)
    val_her = _to_float(dossie.get("valor_cota_heranca"), 0.0) if dossie.get("compra_entre_herdeiros") else 0.0
    pat_af = max(0.0, pat_bruto - val_casa - val_her)
    if pat_af <= linha["patrimonio_max"]:
        itens_ok.append(f"Patrimônio aferível ({_fmt_brl(pat_af)}) dentro do teto de {linha_nome} ({_fmt_brl(linha['patrimonio_max'])}).")
    else:
        impedimentos.append(f"Patrimônio aferível ({_fmt_brl(pat_af)}) ultrapassa o teto de {linha_nome} ({_fmt_brl(linha['patrimonio_max'])}).")

    # 4. SUDENE & CadÚnico
    mun_im = dossie.get("imovel_municipio") or dossie.get("beneficiario_municipio") or ""
    uf_im = dossie.get("imovel_uf") or dossie.get("beneficiario_uf") or "MG"
    if linha.get("exige_norte_ou_sudene"):
        ok_t, msg_t = verificar_elegibilidade_sudene_norte(mun_im, uf_im)
        (itens_ok if ok_t else impedimentos).append(msg_t)

    if linha.get("cadunico_obrigatorio"):
        if dossie.get("possui_cadunico"):
            dt_cad = _parse_data_flex(dossie.get("data_atualizacao_cadunico"))
            if dt_cad:
                dias_c = (date.today() - dt_cad).days
                if dias_c > params["cadunico_validade_dias"]:
                    impedimentos.append(f"CadÚnico atualizado há {dias_c} dias (> 2 anos). Manual 2026 exige atualização vigente.")
                else:
                    itens_ok.append(f"CadÚnico dentro da validade de 2 anos ({dt_cad.strftime('%d/%m/%Y')}).")
            else:
                alertas.append("Informe a data de atualização do CadÚnico (validade 2 anos).")
        else:
            impedimentos.append("PNCF Social exige inscrição ativa e atualizada no CadÚnico.")

    # 5. Impedimentos legais
    if dossie.get("ja_foi_beneficiario_reforma_pncf"):
        impedimentos.append("IMPEDIMENTO LEGAL: Já foi beneficiário de Reforma Agrária ou Crédito Fundiário.")
    if dossie.get("possui_imovel_acima_fmp"):
        impedimentos.append("IMPEDIMENTO LEGAL: Já possui imóvel rural com área >= FMP.")
    if dossie.get("ocupa_cargo_publico_incompativel"):
        impedimentos.append("IMPEDIMENTO LEGAL: Ocupa cargo público/eletivo incompatível.")
    if dossie.get("cnis_possui_auxilio_doenca"):
        alertas.append("Manual 2026 (item 7.11.2): CNIS consta auxílio-doença — anexar documento do INSS atestando a doença.")

    # 6. Composição Financeira (SAT/SIB/ATER)
    val_sat = _to_float(dossie.get("valor_sat_terra"), 0.0)
    val_sib = _to_float(dossie.get("valor_sib_investimentos"), 0.0)
    val_ac = _to_float(dossie.get("valor_despesas_acessorias"), 0.0)
    val_ap = _to_float(dossie.get("valor_ater_projeto"), 0.0)
    val_at = _to_float(dossie.get("valor_ater_pat"), 0.0)
    val_ater_tot = val_ap + val_at
    total_fin = val_sat + val_sib + val_ac + val_ater_tot
    teto_fin = params["teto_financiamento"]

    if total_fin <= 0:
        alertas.append("Valores do projeto (SAT / SIB / ATER) ainda não informados (preencha na Aba 2).")
    elif total_fin <= teto_fin:
        itens_ok.append(f"Financiamento total ({_fmt_brl(total_fin)}) dentro do teto 2026 ({_fmt_brl(teto_fin)}).")
    else:
        impedimentos.append(f"Financiamento total ({_fmt_brl(total_fin)}) excede o teto oficial 2026 de {_fmt_brl(teto_fin)}.")

    sib_pct = (val_sib / total_fin * 100.0) if total_fin > 0 else 0.0
    if total_fin > 0:
        if sib_pct > params["sib_max_pct"]:
            impedimentos.append(f"SIB ({sib_pct:.1f}%) ultrapassa o máximo regulamentar de 50%.")
        elif sib_pct < params["sib_min_pct"]:
            if dossie.get("dispensa_sib_oficio_6_2025"):
                itens_ok.append(f"SIB em {sib_pct:.1f}% — exceção Ofício Circular MDA nº 6/2025 aplicada.")
            else:
                impedimentos.append(f"SIB em {sib_pct:.1f}% (abaixo do mínimo de 10% do Dec. 11.585/2023). Ajuste o SIB ou marque a exceção do Ofício 6/2025.")
        else:
            itens_ok.append(f"SIB ({sib_pct:.1f}%) dentro da faixa regulamentar (10% a 50%).")

    if val_ater_tot > params["ater_teto_total"]:
        impedimentos.append(f"ATER total ({_fmt_brl(val_ater_tot)}) excede o teto de {_fmt_brl(params['ater_teto_total'])} (Res. nº 1/2025).")

    # 7. Imóvel
    area_ha = _to_float(dossie.get("imovel_area_ha"), 0.0)
    fmp_ha = max(params["fmp_minima_padrao_ha"], _to_float(dossie.get("imovel_fmp_ha"), params["fmp_minima_padrao_ha"]))
    if area_ha <= 0:
        alertas.append("Área total do imóvel (ha) não informada.")
    elif area_ha < fmp_ha:
        impedimentos.append(f"Área do imóvel ({area_ha:.2f} ha) inferior à FMP ({fmp_ha:.2f} ha; mín. 2,0 ha).")
    else:
        itens_ok.append(f"Área do imóvel ({area_ha:.2f} ha) >= FMP ({fmp_ha:.2f} ha).")

    if dossie.get("imovel_origem_reforma_pncf") and not dossie.get("beneficiario_unico_area_total") and not dossie.get("sucessao_rural"):
        impedimentos.append("Ofício Circular MDA nº 6/2025: Imóvel oriundo de Reforma Agrária/PNCF deve ir integralmente a beneficiário único (salvo sucessão rural).")

    # 7b. Validação de Cônjuge (quando Casado ou União Estável)
    ec_norm = _norm_txt(dossie.get("beneficiario_estado_civil"))
    if "CASAD" in ec_norm or "UNIAO ESTAVEL" in ec_norm:
        falt_conj = []
        if not str(dossie.get("conjuge_nome") or "").strip():
            falt_conj.append("Nome do Cônjuge")
        if not str(dossie.get("conjuge_cpf") or "").strip():
            falt_conj.append("CPF do Cônjuge")
        if falt_conj:
            alertas.append(f"Estado civil '{dossie.get('beneficiario_estado_civil')}': preencha {' e '.join(falt_conj)} (obrigatório para CNIS/CTPS/TRE e análise PNCF).")
        else:
            itens_ok.append("Dados do cônjuge/companheiro(a) (Nome e CPF) informados.")

    # 8. Documentos (detalhando exatamente quais estão vencidos, reprovados, ressalva ou a vencer)
    eh_pj = "PJ" in _norm_txt(dossie.get("vendedor_tipo")) or "JUR" in _norm_txt(dossie.get("vendedor_tipo"))
    tipos_an = {}
    docs_venc, docs_rep = [], []
    docs_vencidos_detalhes, docs_reprovados_detalhes = [], []
    docs_ressalva_detalhes, docs_a_vencer_detalhes = [], []

    for d in docs_anexados:
        t = d.get("tipo_documento") or "Documento"
        arq_n = d.get("nome_arquivo") or ""
        grp_cod = d.get("grupo") or (CATALOGO_DOCS_PNCF.get(t) or {}).get("grupo") or "BENEFICIARIO"
        grp_rot = GRUPOS_DOCS_PNCF.get(grp_cod, grp_cod)
        st_norm = _norm_txt(d.get("status_analise"))
        obs_txt = str(d.get("observacao") or "").strip()
        if not obs_txt:
            ia_d = d.get("analise_ia") or {}
            if isinstance(ia_d, dict):
                obs_txt = str(ia_d.get("resumo_analise") or "").strip()
        tipos_an.setdefault(t, []).append(d)

        vi = verificar_validade_documento(d)
        eh_venc = (vi["situacao"] == "VENCIDO") or (st_norm == "VENCIDO")
        if eh_venc:
            rot_v = vi["rotulo"] if vi["situacao"] == "VENCIDO" else "🔴 Status marcado como VENCIDO"
            desc_v = f"[{grp_rot.split('.')[0]}] {t} ({arq_n}) — {rot_v}"
            docs_venc.append(desc_v)
            docs_vencidos_detalhes.append({
                "id": d.get("id"),
                "grupo": grp_cod,
                "grupo_rotulo": grp_rot,
                "tipo_documento": t,
                "nome_arquivo": arq_n,
                "situacao": "VENCIDO",
                "validade": rot_v,
                "motivo": obs_txt or "Documento fora do prazo de validade — solicitar reemissão.",
            })
        elif vi["situacao"] == "ALERTA":
            docs_a_vencer_detalhes.append({
                "id": d.get("id"),
                "grupo": grp_cod,
                "grupo_rotulo": grp_rot,
                "tipo_documento": t,
                "nome_arquivo": arq_n,
                "situacao": "A VENCER",
                "validade": vi["rotulo"],
                "motivo": obs_txt or "Atenção ao prazo de validade antes do protocolo.",
            })

        if st_norm == "REPROVADO":
            mot_r = obs_txt or "Reprovado na conferência técnica"
            desc_r = f"[{grp_rot.split('.')[0]}] {t} ({arq_n}) — {mot_r}"
            docs_rep.append(desc_r)
            docs_reprovados_detalhes.append({
                "id": d.get("id"),
                "grupo": grp_cod,
                "grupo_rotulo": grp_rot,
                "tipo_documento": t,
                "nome_arquivo": arq_n,
                "situacao": "REPROVADO",
                "validade": vi["rotulo"] or "-",
                "motivo": mot_r,
            })
        elif st_norm == "RESSALVA":
            docs_ressalva_detalhes.append({
                "id": d.get("id"),
                "grupo": grp_cod,
                "grupo_rotulo": grp_rot,
                "tipo_documento": t,
                "nome_arquivo": arq_n,
                "situacao": "RESSALVA",
                "validade": vi["rotulo"] or "-",
                "motivo": obs_txt or "Requer revisão/complemento.",
            })

    docs_falt = []
    tot_obrig = 0
    tot_pres = 0
    for nd, meta in CATALOGO_DOCS_PNCF.items():
        cond = meta.get("condicao", "sempre")
        ob = bool(meta.get("obrigatorio"))
        if cond == "social_only":
            ob = (linha_nome == "PNCF Social")
        elif cond in ("pj_obrigatorio", "pj_ou_empregador"):
            ob = eh_pj
        if ob:
            tot_obrig += 1
            if nd in tipos_an:
                tot_pres += 1
            else:
                docs_falt.append(f"[{GRUPOS_DOCS_PNCF[meta['grupo']].split('.')[0]}] {nd}")

    if docs_venc:
        impedimentos.append(f"Documento(s) VENCIDO(S) ({len(docs_venc)}): " + " | ".join(docs_venc))
    if docs_rep:
        impedimentos.append(f"Documento(s) REPROVADO(S) ({len(docs_rep)}): " + " | ".join(docs_rep))
    if docs_falt:
        alertas.append(f"Checklist documental: {tot_pres}/{tot_obrig} obrigatórios anexados ({len(docs_falt)} pendente(s)).")
    elif tot_obrig > 0:
        itens_ok.append(f"Checklist completo: todos os {tot_obrig} documentos obrigatórios anexados!")

    status_geral = "INAPTO / IMPEDIMENTO CRÍTICO" if impedimentos else ("APTO COM PENDÊNCIAS" if (alertas or docs_falt) else "APTO PARA PROTOCOLO PNCF")
    linha_sugerida = sugerir_melhor_linha_pncf(dossie)
    sim = simular_parcela_pncf(total_fin, linha["juros_aa"], dossie.get("prazo_anos", 25), dossie.get("carencia_meses", 36), linha["bonus_adimplencia_pct"])

    return {
        "status_geral": status_geral,
        "linha_pncf": linha_nome,
        "linha_sugerida": linha_sugerida,
        "linha_info": linha,
        "idade_anos": idade,
        "patrimonio_aferivel": round(pat_af, 2),
        "resumo_financeiro": {
            "valor_sat_terra": round(val_sat, 2),
            "valor_sib_investimentos": round(val_sib, 2),
            "sib_pct": round(sib_pct, 2),
            "valor_despesas_acessorias": round(val_ac, 2),
            "valor_ater_projeto": round(val_ap, 2),
            "valor_ater_pat": round(val_at, 2),
            "valor_ater_total": round(val_ater_tot, 2),
            "total_financiado": round(total_fin, 2),
            "teto_financiamento": teto_fin,
            "saldo_teto": round(teto_fin - total_fin, 2),
            "juros_aa": linha["juros_aa"],
            "bonus_adimplencia_pct": linha["bonus_adimplencia_pct"],
            "parcela_anual_cheia": sim["parcela_anual_cheia"],
            "parcela_anual_com_bonus": sim["parcela_anual_com_bonus"],
            "anos_amortizacao": sim["anos_amortizacao"],
        },
        "itens_ok": itens_ok,
        "alertas": alertas,
        "impedimentos_criticos": impedimentos,
        "docs_faltantes_obrigatorios": docs_falt,
        "docs_vencidos": docs_venc,
        "docs_reprovados": docs_rep,
        "docs_vencidos_detalhes": docs_vencidos_detalhes,
        "docs_reprovados_detalhes": docs_reprovados_detalhes,
        "docs_ressalva_detalhes": docs_ressalva_detalhes,
        "docs_a_vencer_detalhes": docs_a_vencer_detalhes,
        "total_obrigatorios": tot_obrig,
        "total_obrigatorios_presentes": tot_pres,
    }


# ============================================================================
# MOTOR IA GEMINI REST (DESCOBERTA DINÂMICA + FALLBACK 404/429/503)
# ============================================================================
def _extrair_json_resposta_gemini(texto_bruto):
    txt = str(texto_bruto or "").strip()
    if not txt:
        return None
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE).strip()
    try:
        return json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def _prioridade_modelo(nome):
    nl = nome.lower()
    m = re.match(r"^gemini-(\d+)(?:\.(\d+))?-flash(.*)$", nl)
    if m:
        maj, min_v, suf = int(m.group(1)), int(m.group(2) or 0), m.group(3) or ""
        pen = 0 if not suf else (1 if "lite" in suf else 2)
        return (0, pen, -maj, -min_v, nl)
    return (1, 0, 0, 0, nl)


_CACHE_MODELOS_FLASH = {"ts": 0.0, "key_hash": "", "modelos": [], "ultimo_ok": ""}


def _descobrir_modelos_flash_rest(api_key, timeout_seg=10):
    import hashlib
    kh = hashlib.sha256(str(api_key or "").encode("utf-8")).hexdigest()[:12]
    agora = time.time()
    if (
        _CACHE_MODELOS_FLASH["modelos"]
        and _CACHE_MODELOS_FLASH["key_hash"] == kh
        and (agora - _CACHE_MODELOS_FLASH["ts"]) < 1800
    ):
        return list(_CACHE_MODELOS_FLASH["modelos"])
    encontrados = []
    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": api_key},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout_seg) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        for m in data.get("models") or []:
            nome = str(m.get("name") or "").replace("models/", "").strip()
            nl = nome.lower()
            met = m.get("supportedGenerationMethods") or []
            if "flash" in nl and not any(b in nl for b in GEMINI_BLOQUEADOS) and (not met or "generateContent" in met):
                encontrados.append(nome)
    except Exception:
        pass
    ordenados = sorted(set(encontrados), key=_prioridade_modelo)
    final = []
    for n in ordenados + GEMINI_MODELOS_PADRAO:
        if n not in final:
            final.append(n)
    res_modelos = final[:6]
    _CACHE_MODELOS_FLASH["ts"] = agora
    _CACHE_MODELOS_FLASH["key_hash"] = kh
    _CACHE_MODELOS_FLASH["modelos"] = list(res_modelos)
    return res_modelos


def _chamar_gemini_rest(parts, api_key, timeout_seg=50):
    chave = str(api_key or "").strip()
    if not chave:
        return False, None, "Chave GEMINI_API_KEY não configurada nos Secrets do Streamlit.", ""

    modelos = _descobrir_modelos_flash_rest(chave)
    ult_ok = _CACHE_MODELOS_FLASH.get("ultimo_ok") or ""
    if ult_ok and ult_ok in modelos:
        modelos = [ult_ok] + [m for m in modelos if m != ult_ok]
    body = json.dumps(
        {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        },
        ensure_ascii=False,
    ).encode("utf-8")

    erros, temporarios = [], []
    for modelo in modelos:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": chave}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_seg) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            cands = data.get("candidates") or []
            if not cands:
                erros.append(f"{modelo}: vazio")
                continue
            partes_r = ((cands[0].get("content") or {}).get("parts")) or []
            texto = "\n".join(str(p.get("text") or "") for p in partes_r if p.get("text"))
            _CACHE_MODELOS_FLASH["ultimo_ok"] = modelo
            parsed = _extrair_json_resposta_gemini(texto)
            return True, (parsed if isinstance(parsed, dict) else {"resumo_analise": texto}), "", modelo
        except urllib.error.HTTPError as e:
            code = e.code
            erros.append(f"{modelo}: HTTP {code}")
            if code in (400, 401, 403):
                return False, None, f"Erro de autenticação Gemini (HTTP {code}). Confira GEMINI_API_KEY.", modelo
            if code in (404, 429):
                continue
            if code in (500, 503):
                temporarios.append(modelo)
                time.sleep(1.5)
                continue
            return False, None, f"Erro HTTP {code} ({modelo}).", modelo
        except Exception as exc:
            erros.append(f"{modelo}: {exc}")
            continue

    if temporarios:
        time.sleep(2.5)
        modelo = temporarios[0]
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": chave}, method="POST")
            with urllib.request.urlopen(req, timeout=timeout_seg) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            partes_r = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            texto = "\n".join(str(p.get("text") or "") for p in partes_r if p.get("text"))
            parsed = _extrair_json_resposta_gemini(texto)
            return True, (parsed if isinstance(parsed, dict) else {"resumo_analise": texto}), "", modelo
        except Exception:
            pass

    return False, None, "Análise IA indisponível no momento (" + "; ".join(erros) + "). O motor de regras PNCF continua ativo.", ""


def analisar_documento_pncf_gemini(doc_registro, dossie, api_key):
    raw_bytes = doc_registro.get("conteudo_bytes")
    if isinstance(raw_bytes, memoryview):
        raw_bytes = raw_bytes.tobytes()
    if not raw_bytes:
        return False, None, "Conteúdo do arquivo não encontrado.", ""

    mime = doc_registro.get("mime_type") or "application/pdf"
    tipo_doc = doc_registro.get("tipo_documento") or "Documento PNCF"
    dica_doc = (CATALOGO_DOCS_PNCF.get(tipo_doc) or {}).get("dica", "")
    hoje = date.today().isoformat()

    prompt = f"""
Você é analista técnico sênior do PNCF (Terra Brasil — MDA 2026).
Analise o documento anexado (PDF/imagem) de forma objetiva e extraia os dados-chave para agilizar o cadastro.

DOSSIÊ:
- Beneficiário: {dossie.get('beneficiario_nome') or 'A preencher'} | CPF: {dossie.get('beneficiario_cpf') or 'A preencher'}
- Cônjuge: {dossie.get('conjuge_nome') or 'Não informado'} | CPF Cônjuge: {dossie.get('conjuge_cpf') or 'Não informado'}
- Modalidade: {dossie.get('linha_pncf') or 'PNCF Mais'}
- Imóvel: {dossie.get('imovel_nome') or 'A preencher'} | Município/UF: {dossie.get('imovel_municipio') or ''}/{dossie.get('imovel_uf') or 'MG'} | Matrícula: {dossie.get('imovel_matricula') or ''} | Área: {dossie.get('imovel_area_ha') or 0} ha
- Vendedor: {dossie.get('vendedor_nome') or 'A preencher'} ({dossie.get('vendedor_cpf_cnpj') or ''}) | Cônjuge Vendedor: {dossie.get('vendedor_conjuge') or 'Não informado'} (CPF: {dossie.get('vendedor_conjuge_cpf') or ''})
- Tipo esperado: {tipo_doc}
- Regra MDA/UTE: {dica_doc}
- Data atual: {hoje}

Responda EXCLUSIVAMENTE em JSON válido:
{{
  "status_sugerido": "APROVADO" ou "RESSALVA" ou "REPROVADO" ou "VENCIDO",
  "compativel_pncf": true ou false,
  "data_emissao": "YYYY-MM-DD" ou null,
  "data_validade": "YYYY-MM-DD" ou null,
  "resumo_analise": "Parecer objetivo em até 3 frases.",
  "dados_extraidos": {{
    "beneficiario_nome": null,
    "beneficiario_cpf": null,
    "beneficiario_data_nasc": null,
    "conjuge_nome": null,
    "conjuge_cpf": null,
    "vendedor_nome": null,
    "vendedor_cpf_cnpj": null,
    "vendedor_conjuge": null,
    "vendedor_conjuge_cpf": null,
    "imovel_nome": null,
    "imovel_matricula": null,
    "imovel_area_ha": null,
    "imovel_car": null,
    "imovel_ccir": null,
    "imovel_cib_itr": null
  }},
  "pontos_ok": ["conformidades encontradas"],
  "pendencias": ["divergências, faltas ou impedimentos; vazia se ok"]
}}
"""
    parts = [
        {"inline_data": {"mime_type": mime, "data": base64.b64encode(raw_bytes).decode("ascii")}},
        {"text": prompt},
    ]
    return _chamar_gemini_rest(parts, api_key)


def gerar_parecer_consolidado_pncf_ia(dossie, resultado_regras, docs_resumo, api_key):
    prompt = f"""
Você é Coordenador Técnico de ATER especializado no PNCF (Terra Brasil — MDA 2026).
Elabore um Parecer Técnico Consolidado objetivo para protocolo no Gov.br (Obter Crédito Fundiário) e UTE.

DOSSIÊ:
- Beneficiário: {dossie.get('beneficiario_nome')} | Linha: {dossie.get('linha_pncf')}
- Imóvel: {dossie.get('imovel_nome')} ({dossie.get('imovel_municipio')}/{dossie.get('imovel_uf')}, {dossie.get('imovel_area_ha')} ha)
- Resultado Triagem: {resultado_regras.get('status_geral')}
- Financeiro: {json.dumps(resultado_regras.get('resumo_financeiro'), ensure_ascii=False)}
- Impedimentos: {json.dumps(resultado_regras.get('impedimentos_criticos'), ensure_ascii=False)}
- Alertas: {json.dumps(resultado_regras.get('alertas'), ensure_ascii=False)}
- Documentos: {json.dumps(docs_resumo, ensure_ascii=False)}

Responda EXCLUSIVAMENTE em JSON válido:
{{
  "conclusao_executiva": "Síntese clara em 1 parágrafo (3 a 5 linhas).",
  "plano_acao_prioritario": ["passos ordenados do que regularizar"],
  "observacoes_ute_agente": "Recomendações práticas para evitar diligência na UTE e no Agente Financeiro."
}}
"""
    return _chamar_gemini_rest([{"text": prompt}], api_key, timeout_seg=45)


def gerar_justificativa_projeto_tecnico_ia(dossie, resultado_pt, api_key):
    culturas_txt = [
        f"{c['cultura']} ({c['area_ha']} ha, prod. {c['produtividade_ha']} {c['unidade']}/ha, margem {c['margem_liquida_plena']})"
        for c in resultado_pt.get("resumo_culturas", [])
    ]
    prompt = f"""
Você é Engenheiro Agrônomo / Técnico ATER credenciado no CET elaborando o Memorial Descritivo do Projeto Técnico PNCF (MDA 2026).
Redija uma justificativa técnica agronômica, socioeconômica e ambiental objetiva, pronta para constar no PDF oficial do Projeto Técnico.

DADOS DO PROJETO:
- Beneficiário: {dossie.get('beneficiario_nome')} | Linha: {dossie.get('linha_pncf')} | Experiência rural: {dossie.get('experiencia_rural_anos')} anos
- Imóvel: {dossie.get('imovel_nome')} ({dossie.get('imovel_municipio')}/{dossie.get('imovel_uf')})
- Uso do Solo: Área Total {resultado_pt['uso_solo']['area_total_ha']} ha | RL {resultado_pt['uso_solo']['rl_ha']} ha | APP {resultado_pt['uso_solo']['app_ha']} ha | Área Útil {resultado_pt['uso_solo']['area_util_ha']} ha
- Culturas escolhidas: {json.dumps(culturas_txt, ensure_ascii=False)}
- Total Financiado: R$ {resultado_pt['total_financiado']:.2f} | Parcela c/ Bônus: R$ {resultado_pt['parcela_anual_com_bonus']:.2f}/ano
- Status Viabilidade: {resultado_pt['status_viabilidade']} | ICD Médio: {resultado_pt['icd_medio']}x

Responda EXCLUSIVAMENTE em JSON válido:
{{
  "justificativa_agronomica": "2 parágrafos objetivos justificando a escolha das culturas, aptidão regional, uso racional da área útil e manejo sustentável.",
  "sustentabilidade_ambiental": "1 parágrafo abordando conservação de solo/água, Reserva Legal/APP, CAR e boas práticas.",
  "analise_capacidade_pagamento": "1 parágrafo demonstrando como o escalonamento produtivo e a carência garantem a adimplência e a geração de renda familiar."
}}
"""
    return _chamar_gemini_rest([{"text": prompt}], api_key, timeout_seg=45)


# ============================================================================
# AGRO BRASIL + SUSTENTÁVEL (MAPA / RASOE) & WHATSAPP
# ============================================================================
REGRAS_CORRECAO_AGRO_BRASIL_SUSTENTAVEL = [
    (("CAR", "SICAR", "SOBREPOSICAO", "RESERVA LEGAL", "APP", "PENDENTE", "CANCELADO"),
     "SICAR / SEMAD-MG (CAR)",
     "Retificar o CAR, adequar Reserva Legal/APP ou sanar sobreposição com imóveis confrontantes."),
    (("DESMATAMENTO", "PRODES", "DETER", "SUPRESSAO", "ALERTA"),
     "SEMAD-MG / IEF (Autorização Ambiental)",
     "Manual PNCF 2026: áreas com alerta de desmatamento exigem Autorização de Supressão de Vegetação (ASV) ou comprovação de regularidade/PRADA."),
    (("IBAMA", "ICMBIO", "EMBARGO", "INFRACAO", "UC"),
     "IBAMA / ICMBio",
     "Consultar o Termo de Embargo e comprovar desembargo/regularização ambiental antes da aquisição."),
    (("TERRA INDIGENA", "QUILOMBOLA", "FUNAI", "INCRA", "SIGEF", "ASSENTAMENTO"),
     "INCRA / FUNAI / Palmares",
     "Verificar sobreposição no SIGEF; imóveis sobrepostos a TI/Quilombo são impeditivos no PNCF."),
    (("TRABALHO ESCRAVO", "LISTA SUJA", "MTE"),
     "Ministério do Trabalho e Emprego (MTE)",
     "Impedimento socioambiental grave — verificar situação cadastral do vendedor/imóvel."),
]


def mapear_plano_correcao_abs(pendencias_lista):
    plano = []
    for item in (pendencias_lista or []):
        norm = _norm_txt(item)
        orgao = "Órgão Ambiental / Fundiário Competente"
        acao = "Analisar a pendência do Relatório RASOE e anexar comprovação de regularidade."
        for palavras, org, proc in REGRAS_CORRECAO_AGRO_BRASIL_SUSTENTAVEL:
            if any(p in norm for p in palavras):
                orgao, acao = org, proc
                break
        plano.append({"pendencia": str(item), "orgao": orgao, "acao": acao})
    return plano


def gerar_mensagem_whatsapp_representante_abs(dossie, cpf_rep="", nome_rep=""):
    nome_cli = dossie.get("vendedor_nome") or dossie.get("beneficiario_nome") or "Produtor(a)"
    car = dossie.get("imovel_car") or "(informar nº do CAR)"
    return (
        f"Olá, {nome_cli}! Tudo bem?\n"
        f"Para conferirmos a regularidade ambiental do imóvel (CAR: {car}) no portal *Agro Brasil + Sustentável (MAPA)* "
        f"para o processo do PNCF, por favor autorize nossa equipe como representante:\n\n"
        f"1️⃣ Acesse: https://agrobrasil.agricultura.gov.br e entre com sua conta *Gov.br*.\n"
        f"2️⃣ Clique em *Meus Representantes* -> *Adicionar Representante*.\n"
        f"3️⃣ Informe o CPF: *{cpf_rep or 'informar CPF do técnico'}* ({nome_rep or 'Regularize Assessoria Rural'}).\n\n"
        f"Assim que confirmar, me avise por aqui para emitirmos o Relatório RASOE. Obrigado!"
    )




# ============================================================================
# OTIMIZAÇÃO DE VELOCIDADE: COMPRESSÃO DE IMAGEM + TEXTO PDF + ANÁLISE EM LOTE
# ============================================================================
def _otimizar_conteudo_para_ia(raw_bytes, mime_type, nome_arquivo=""):
    """
    Acelera drasticamente a análise IA:
    - Imagens grandes (fotos de celular 3-10 MB) são redimensionadas para max 1400px JPEG q=80 (~200 KB).
    - PDFs digitais com texto legível (>= 250 caracteres) enviam texto limpo em vez de PDF base64 pesado.
    - PDFs digitalizados/escaneados enviam os bytes do PDF diretamente.
    Retorna (modo, dados, mime_final) onde modo é 'text' ou 'inline'.
    """
    if isinstance(raw_bytes, memoryview):
        raw_bytes = raw_bytes.tobytes()
    mt = str(mime_type or "application/pdf").lower().strip()

    # 1. PDF digital -> tenta extração rápida de texto
    if "pdf" in mt or str(nome_arquivo).lower().endswith(".pdf"):
        txt_pdf = _extrair_texto_rapido_pdf(raw_bytes, max_chars=7500).strip()
        # Verifica se há texto alfanumérico real suficiente (evita PDFs escaneados com só lixo)
        palavras_validas = re.findall(r"[A-Za-zÀ-ÿ0-9]{3,}", txt_pdf)
        if len(txt_pdf) >= 250 and len(palavras_validas) >= 35:
            return "text", txt_pdf, "text/plain"
        return "inline", raw_bytes, "application/pdf"

    # 2. Imagens -> redimensiona com Pillow para envio super rápido
    if mt.startswith("image/"):
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(raw_bytes))
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            max_side = 1400
            if max(img.size) > max_side:
                img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=80, optimize=True)
            comp = out.getvalue()
            if len(comp) < len(raw_bytes):
                return "inline", comp, "image/jpeg"
        except Exception:
            pass
        return "inline", raw_bytes, ("image/jpeg" if mt == "image/jpg" else mt)

    return "inline", raw_bytes, mt


def analisar_documento_pncf_gemini_rapido(doc_registro, dossie, api_key):
    """Versão otimizada da análise individual (comprime imagem / usa texto PDF quando disponível)."""
    raw_bytes = doc_registro.get("conteudo_bytes")
    if isinstance(raw_bytes, memoryview):
        raw_bytes = raw_bytes.tobytes()
    if not raw_bytes:
        return False, None, "Conteúdo do arquivo não encontrado.", ""

    tipo_doc = doc_registro.get("tipo_documento") or "Documento PNCF"
    nome_arq = doc_registro.get("nome_arquivo") or ""
    dica_doc = (CATALOGO_DOCS_PNCF.get(tipo_doc) or {}).get("dica", "")
    hoje = date.today().isoformat()

    modo, dado_opt, mime_opt = _otimizar_conteudo_para_ia(raw_bytes, doc_registro.get("mime_type"), nome_arq)

    prompt = f"""Analista técnico PNCF (MDA 2026). Data hoje: {hoje}.
Dossiê: Beneficiário={dossie.get('beneficiario_nome') or 'A preencher'} | CPF={dossie.get('beneficiario_cpf') or ''} | Cônjuge={dossie.get('conjuge_nome') or ''} ({dossie.get('conjuge_cpf') or ''}) | Modalidade={dossie.get('linha_pncf') or 'PNCF Mais'} | Imóvel={dossie.get('imovel_nome') or ''} ({dossie.get('imovel_municipio') or ''}/{dossie.get('imovel_uf') or 'MG'}, {dossie.get('imovel_area_ha') or 0} ha, Matr.={dossie.get('imovel_matricula') or ''}) | Vendedor={dossie.get('vendedor_nome') or ''} ({dossie.get('vendedor_cpf_cnpj') or ''}).
Documento esperado: {tipo_doc} ({nome_arq}). Regra: {dica_doc}.
Se houver qualquer pendência, vencimento ou reprovação, descreva EXATAMENTE o motivo objetivo em "motivo_pendencia" e "pendencias".
Responda APENAS JSON válido:
{{
  "status_sugerido": "APROVADO"|"RESSALVA"|"REPROVADO"|"VENCIDO",
  "compativel_pncf": true|false,
  "data_emissao": "YYYY-MM-DD"|null,
  "data_validade": "YYYY-MM-DD"|null,
  "resumo_analise": "Parecer objetivo em até 2 frases.",
  "motivo_pendencia": "Motivo claro da pendência/reprovação/vencimento ou string vazia se APROVADO.",
  "dados_extraidos": {{"beneficiario_nome":null,"beneficiario_cpf":null,"beneficiario_data_nasc":null,"conjuge_nome":null,"conjuge_cpf":null,"vendedor_nome":null,"vendedor_cpf_cnpj":null,"vendedor_conjuge":null,"vendedor_conjuge_cpf":null,"imovel_nome":null,"imovel_matricula":null,"imovel_area_ha":null,"imovel_car":null,"imovel_ccir":null,"imovel_cib_itr":null}},
  "pontos_ok": ["..."],
  "pendencias": ["..."]
}}"""

    if modo == "text":
        parts = [{"text": f"{prompt}\n\n--- CONTEÚDO EXTRAÍDO DO PDF ({nome_arq}) ---\n{dado_opt}"}]
    else:
        parts = [
            {"inline_data": {"mime_type": mime_opt, "data": base64.b64encode(dado_opt).decode("ascii")}},
            {"text": prompt},
        ]
    return _chamar_gemini_rest(parts, api_key, timeout_seg=45)


def analisar_lote_documentos_pncf_gemini(lista_docs_com_bytes, dossie, api_key, progress_cb=None):
    """
    Analisa TODOS os documentos anexados em LOTE ACELERADO (até 4 docs por chamada à IA,
    com compressão de imagem e texto de PDF digital).
    Retorna dict {doc_id: {"ok": bool, "resultado": dict|None, "erro": str, "modelo": str}}.
    """
    resultados = {}
    if not lista_docs_com_bytes:
        return resultados

    chave = str(api_key or "").strip()
    if not chave:
        for doc in lista_docs_com_bytes:
            resultados[doc["id"]] = {"ok": False, "resultado": None, "erro": "GEMINI_API_KEY não configurada.", "modelo": ""}
        return resultados

    # Prepara e agrupa em sub-lotes de até 4 docs e no máximo 4.5 MB de bytes inline
    sublotes = []
    lote_atual = []
    bytes_atual = 0

    for doc in lista_docs_com_bytes:
        raw_b = doc.get("conteudo_bytes")
        if isinstance(raw_b, memoryview):
            raw_b = raw_b.tobytes()
        if not raw_b:
            resultados[doc["id"]] = {"ok": False, "resultado": None, "erro": "Arquivo vazio.", "modelo": ""}
            continue
        modo, dado_opt, mime_opt = _otimizar_conteudo_para_ia(raw_b, doc.get("mime_type"), doc.get("nome_arquivo", ""))
        tam_est = len(dado_opt) if modo == "inline" else len(dado_opt.encode("utf-8"))
        item_prep = {
            "doc": doc, "id": doc["id"], "modo": modo, "dado": dado_opt, "mime": mime_opt, "tam": tam_est,
        }
        if lote_atual and (len(lote_atual) >= 4 or (bytes_atual + tam_est) > 4_500_000):
            sublotes.append(lote_atual)
            lote_atual = []
            bytes_atual = 0
        lote_atual.append(item_prep)
        bytes_atual += tam_est

    if lote_atual:
        sublotes.append(lote_atual)

    hoje = date.today().isoformat()
    total_lotes = max(1, len(sublotes))

    for idx_lote, sublote in enumerate(sublotes, 1):
        if progress_cb:
            nomes_l = ", ".join(x["doc"].get("nome_arquivo", "")[:22] for x in sublote)
            progress_cb((idx_lote - 1) / total_lotes, f"Analisando lote {idx_lote}/{total_lotes} ({len(sublote)} doc(s): {nomes_l})...")

        # Se o sublote tiver apenas 1 documento, chama diretamente a função rápida
        if len(sublote) == 1:
            it = sublote[0]
            ok_1, r_1, e_1, m_1 = analisar_documento_pncf_gemini_rapido(it["doc"], dossie, chave)
            resultados[it["id"]] = {"ok": ok_1, "resultado": r_1, "erro": e_1, "modelo": m_1}
            continue

        # Monta prompt multi-documento (1 única chamada analisa até 4 docs de uma vez!)
        lista_meta = []
        parts = []
        for pos, it in enumerate(sublote, 1):
            doc = it["doc"]
            tdoc = doc.get("tipo_documento") or "Documento PNCF"
            dica = (CATALOGO_DOCS_PNCF.get(tdoc) or {}).get("dica", "")
            lista_meta.append(f"- DOC_ID={it['id']} | Arquivo={doc.get('nome_arquivo','')} | Tipo esperado={tdoc} | Regra={dica}")
            if it["modo"] == "text":
                parts.append({"text": f"=== INÍCIO DOC_ID={it['id']} ({tdoc} / {doc.get('nome_arquivo','')}) ===\n{it['dado']}\n=== FIM DOC_ID={it['id']} ==="})
            else:
                parts.append({"text": f"=== ANEXO BINÁRIO DOC_ID={it['id']} ({tdoc} / {doc.get('nome_arquivo','')}) ==="})
                parts.append({"inline_data": {"mime_type": it["mime"], "data": base64.b64encode(it["dado"]).decode("ascii")}})

        cab_prompt = f"""Você é analista técnico sênior do PNCF (Terra Brasil — MDA 2026). Data atual: {hoje}.
Analise TODOS os {len(sublote)} documentos abaixo pertencentes ao mesmo dossiê PNCF e devolva o parecer individual de cada DOC_ID.

DADOS DO DOSSIÊ:
- Beneficiário: {dossie.get('beneficiario_nome') or 'A preencher'} | CPF: {dossie.get('beneficiario_cpf') or ''}
- Cônjuge: {dossie.get('conjuge_nome') or 'Não informado'} | CPF Cônjuge: {dossie.get('conjuge_cpf') or ''}
- Modalidade: {dossie.get('linha_pncf') or 'PNCF Mais'}
- Imóvel: {dossie.get('imovel_nome') or 'A preencher'} ({dossie.get('imovel_municipio') or ''}/{dossie.get('imovel_uf') or 'MG'}, {dossie.get('imovel_area_ha') or 0} ha, Matr.: {dossie.get('imovel_matricula') or ''})
- Vendedor: {dossie.get('vendedor_nome') or 'A preencher'} ({dossie.get('vendedor_cpf_cnpj') or ''}) | Cônjuge Vendedor: {dossie.get('vendedor_conjuge') or ''} ({dossie.get('vendedor_conjuge_cpf') or ''})

LISTA DE DOCUMENTOS DESTE LOTE:
{chr(10).join(lista_meta)}

REGRAS:
1. Para cada DOC_ID, verifique legibilidade, correspondência cadastral, validade em {hoje} e requisitos PNCF 2026.
2. Se status for RESSALVA, REPROVADO ou VENCIDO, preencha obrigatoriamente "motivo_pendencia" com explicação objetiva e específica.
3. Responda EXCLUSIVAMENTE em JSON válido no formato:
{{
  "analises": [
    {{
      "doc_id": 123,
      "status_sugerido": "APROVADO"|"RESSALVA"|"REPROVADO"|"VENCIDO",
      "compativel_pncf": true|false,
      "data_emissao": "YYYY-MM-DD"|null,
      "data_validade": "YYYY-MM-DD"|null,
      "resumo_analise": "Parecer objetivo em até 2 frases.",
      "motivo_pendencia": "Motivo objetivo da pendência/reprovação/vencimento ou vazio se aprovado.",
      "dados_extraidos": {{"beneficiario_nome":null,"beneficiario_cpf":null,"beneficiario_data_nasc":null,"conjuge_nome":null,"conjuge_cpf":null,"vendedor_nome":null,"vendedor_cpf_cnpj":null,"vendedor_conjuge":null,"vendedor_conjuge_cpf":null,"imovel_nome":null,"imovel_matricula":null,"imovel_area_ha":null,"imovel_car":null,"imovel_ccir":null,"imovel_cib_itr":null}},
      "pontos_ok": ["..."],
      "pendencias": ["..."]
    }}
  ]
}}"""
        parts.insert(0, {"text": cab_prompt})

        ok_b, res_b, err_b, mod_b = _chamar_gemini_rest(parts, chave, timeout_seg=55)
        mapeados = {}
        if ok_b and isinstance(res_b, dict):
            lista_resp = res_b.get("analises") if isinstance(res_b.get("analises"), list) else []
            for item_r in lista_resp:
                if isinstance(item_r, dict) and item_r.get("doc_id") is not None:
                    try:
                        mapeados[int(item_r["doc_id"])] = item_r
                    except Exception:
                        pass

        # Preenche os que retornaram no lote e faz fallback individual só se algum faltou
        for it in sublote:
            did_i = it["id"]
            if did_i in mapeados:
                resultados[did_i] = {"ok": True, "resultado": mapeados[did_i], "erro": "", "modelo": mod_b}
            else:
                ok_fb, r_fb, e_fb, m_fb = analisar_documento_pncf_gemini_rapido(it["doc"], dossie, chave)
                resultados[did_i] = {"ok": ok_fb, "resultado": r_fb, "erro": e_fb or err_b, "modelo": m_fb}

        if idx_lote < total_lotes:
            time.sleep(0.5)

    if progress_cb:
        progress_cb(1.0, "Análise concluída!")
    return resultados


# ============================================================================
# RELATÓRIO COMPLETO DE PENDÊNCIAS PNCF (COM MOTIVO EXPLÍCITO DE CADA ITEM)
# ============================================================================
def _extrair_motivo_doc(doc_dict, fallback_padrao=""):
    partes = []
    obs = str(doc_dict.get("observacao") or "").strip()
    ia = doc_dict.get("analise_ia") or {}
    if isinstance(ia, dict):
        mot_ia = str(ia.get("motivo_pendencia") or "").strip()
        pends_ia = [str(p).strip() for p in (ia.get("pendencias") or []) if str(p).strip()]
        res_ia = str(ia.get("resumo_analise") or "").strip()
        if mot_ia:
            partes.append(mot_ia)
        if pends_ia:
            txt_p = "; ".join(pends_ia)
            if txt_p not in " ".join(partes):
                partes.append(txt_p)
        if not partes and res_ia:
            partes.append(res_ia)
    if obs and obs not in " ".join(partes):
        partes.insert(0, obs)
    return " | ".join(partes) if partes else fallback_padrao


def montar_relatorio_pendencias(dossie, eval_res, docs_anexados=None):
    """
    Consolida TODAS as pendências do dossiê PNCF com o MOTIVO explícito e AÇÃO recomendada:
      1. Impedimentos críticos de enquadramento / cadastro
      2. Documentos VENCIDOS
      3. Documentos REPROVADOS
      4. Documentos com RESSALVA
      5. Documentos obrigatórios FALTANTES (com regra MDA/UTE exigida)
      6. Alertas de cadastro / documentos a vencer (15 dias)
    """
    docs_anexados = docs_anexados or []
    itens = []

    # 1. Impedimentos de enquadramento (excluindo os resumos genéricos de docs vencidos/reprovados pois já serão listados individualmente)
    for imp in (eval_res.get("impedimentos_criticos") or []):
        if imp.startswith("Documento(s) VENCIDO(S)") or imp.startswith("Documento(s) REPROVADO(S)"):
            continue
        itens.append({
            "prioridade": "ALTA",
            "categoria": "IMPEDIMENTO PNCF",
            "grupo": "Enquadramento",
            "item": "Requisito Obrigatório de Elegibilidade / Operação",
            "arquivo": "-",
            "motivo_pendencia": imp,
            "acao_recomendada": "Regularizar requisito cadastral/financeiro antes do protocolo no Gov.br.",
        })

    # Mapa auxiliar de docs por ID
    docs_por_id = {d.get("id"): d for d in docs_anexados if d.get("id") is not None}

    # 2. Documentos VENCIDOS
    for dv in (eval_res.get("docs_vencidos_detalhes") or []):
        doc_orig = docs_por_id.get(dv.get("id"), {})
        motivo_det = _extrair_motivo_doc(doc_orig, "Prazo de validade expirado conforme normas UTE/MDA.")
        itens.append({
            "prioridade": "ALTA",
            "categoria": "DOC. VENCIDO",
            "grupo": dv["grupo_rotulo"].split("(")[0].strip(),
            "item": dv["tipo_documento"],
            "arquivo": dv["nome_arquivo"],
            "motivo_pendencia": f"{dv['validade']} — {motivo_det}",
            "acao_recomendada": "Solicitar reemissão atualizada do documento e substituir no dossiê.",
        })

    # 3. Documentos REPROVADOS
    for dr in (eval_res.get("docs_reprovados_detalhes") or []):
        doc_orig = docs_por_id.get(dr.get("id"), {})
        motivo_det = _extrair_motivo_doc(doc_orig, dr.get("motivo") or "Documento reprovado na conferência técnica.")
        itens.append({
            "prioridade": "ALTA",
            "categoria": "DOC. REPROVADO",
            "grupo": dr["grupo_rotulo"].split("(")[0].strip(),
            "item": dr["tipo_documento"],
            "arquivo": dr["nome_arquivo"],
            "motivo_pendencia": motivo_det,
            "acao_recomendada": "Corrigir a divergência apontada ou enviar nova via legível/completa.",
        })

    # 4. Documentos com RESSALVA
    for rs in (eval_res.get("docs_ressalva_detalhes") or []):
        doc_orig = docs_por_id.get(rs.get("id"), {})
        motivo_det = _extrair_motivo_doc(doc_orig, rs.get("motivo") or "Requer conferência ou complemento.")
        itens.append({
            "prioridade": "MÉDIA",
            "categoria": "DOC. COM RESSALVA",
            "grupo": rs["grupo_rotulo"].split("(")[0].strip(),
            "item": rs["tipo_documento"],
            "arquivo": rs["nome_arquivo"],
            "motivo_pendencia": motivo_det,
            "acao_recomendada": "Conferir ressalva com o analista/produtor e complementar se necessário.",
        })

    # 5. Documentos obrigatórios FALTANTES (com motivo baseado na regra oficial do catálogo)
    linha_nome = dossie.get("linha_pncf") or "PNCF Mais"
    eh_pj = "PJ" in _norm_txt(dossie.get("vendedor_tipo")) or "JUR" in _norm_txt(dossie.get("vendedor_tipo"))
    tipos_an = {d.get("tipo_documento") for d in docs_anexados}
    for nome_doc, meta in CATALOGO_DOCS_PNCF.items():
        cond = meta.get("condicao", "sempre")
        ob = bool(meta.get("obrigatorio"))
        if cond == "social_only":
            ob = (linha_nome == "PNCF Social")
        elif cond in ("pj_obrigatorio", "pj_ou_empregador"):
            ob = eh_pj
        if ob and nome_doc not in tipos_an:
            grp_curto = GRUPOS_DOCS_PNCF[meta["grupo"]].split("(")[0].strip()
            itens.append({
                "prioridade": "ALTA",
                "categoria": "DOC. FALTANTE",
                "grupo": grp_curto,
                "item": nome_doc,
                "arquivo": "Não anexado",
                "motivo_pendencia": f"Documento obrigatório não anexado ao dossiê ({linha_nome}). Exigência: {meta['dica']}",
                "acao_recomendada": "Solicitar ao produtor/vendedor/cartório e anexar em PDF ou foto legível.",
            })

    # 6. Documentos a vencer nos próximos 15 dias + alertas cadastrais
    for av in (eval_res.get("docs_a_vencer_detalhes") or []):
        itens.append({
            "prioridade": "MÉDIA",
            "categoria": "VENCE EM BREVE",
            "grupo": av["grupo_rotulo"].split("(")[0].strip(),
            "item": av["tipo_documento"],
            "arquivo": av["nome_arquivo"],
            "motivo_pendencia": f"Documento próximo do vencimento ({av['validade']}).",
            "acao_recomendada": "Priorizar protocolo no Gov.br antes do vencimento ou providenciar nova via.",
        })

    for al in (eval_res.get("alertas") or []):
        if al.startswith("Checklist documental:"):
            continue
        itens.append({
            "prioridade": "MÉDIA",
            "categoria": "ALERTA CADASTRAL",
            "grupo": "Cadastro / Projeto",
            "item": "Informação Pendente / Atenção",
            "arquivo": "-",
            "motivo_pendencia": al,
            "acao_recomendada": "Completar ou conferir a informação na Aba 1 (Cadastro) ou Aba 3 (Projeto).",
        })

    contagem = {
        "total": len(itens),
        "impedimentos": sum(1 for x in itens if x["categoria"] == "IMPEDIMENTO PNCF"),
        "vencidos": sum(1 for x in itens if x["categoria"] == "DOC. VENCIDO"),
        "reprovados": sum(1 for x in itens if x["categoria"] == "DOC. REPROVADO"),
        "ressalvas": sum(1 for x in itens if x["categoria"] == "DOC. COM RESSALVA"),
        "faltantes": sum(1 for x in itens if x["categoria"] == "DOC. FALTANTE"),
        "alertas": sum(1 for x in itens if x["categoria"] in ("VENCE EM BREVE", "ALERTA CADASTRAL")),
    }
    return {"itens": itens, "contagem": contagem}


def gerar_excel_relatorio_pendencias(dossie, relatorio_pend):
    """Exporta Relatório de Pendências PNCF com Motivo da Pendência para Excel (.xlsx)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Relatorio_Pendencias_PNCF"

    fill_hdr = PatternFill(start_color="991B1B", end_color="991B1B", fill_type="solid")
    font_hdr = Font(bold=True, color="FFFFFF", size=10)
    font_tit = Font(bold=True, color="991B1B", size=12)

    ws.append(["REGULARIZE ASSESSORIA RURAL — RELATÓRIO DE PENDÊNCIAS PNCF"])
    ws["A1"].font = font_tit
    ws.append([
        f"Beneficiário: {dossie.get('beneficiario_nome', '')}",
        f"CPF: {dossie.get('beneficiario_cpf', '')}",
        f"Modalidade: {dossie.get('linha_pncf', '')}",
        f"Emitido em: {date.today().strftime('%d/%m/%Y')}",
    ])
    c = relatorio_pend["contagem"]
    ws.append([
        f"Total Pendências: {c['total']} | Impedimentos: {c['impedimentos']} | Vencidos: {c['vencidos']} | Reprovados: {c['reprovados']} | Ressalvas: {c['ressalvas']} | Faltantes: {c['faltantes']}"
    ])
    ws.append([])

    cab = ["Prioridade", "Categoria", "Grupo", "Documento / Item", "Arquivo", "Motivo da Pendência", "Ação Recomendada"]
    ws.append(cab)
    for col_i in range(1, len(cab) + 1):
        cell = ws.cell(row=5, column=col_i)
        cell.fill = fill_hdr
        cell.font = font_hdr
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for item in relatorio_pend["itens"]:
        ws.append([
            item["prioridade"], item["categoria"], item["grupo"], item["item"],
            item["arquivo"], item["motivo_pendencia"], item["acao_recomendada"],
        ])

    for col_cells in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col_cells), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 3, 14), 58)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def gerar_mensagem_whatsapp_pendencias_pncf(dossie, resultado_regras, docs_anexados=None):
    nome = dossie.get("beneficiario_nome") or "Produtor(a)"
    linha = dossie.get("linha_pncf") or "PNCF"
    rel = montar_relatorio_pendencias(dossie, resultado_regras, docs_anexados or [])
    itens = rel["itens"]

    linhas = [
        f"Olá, {nome}! Tudo bem?",
        f"Segue o *Relatório de Pendências* do seu processo de Crédito Fundiário (*{linha}* — Regularize Assessoria Rural):\n",
    ]
    if not itens:
        linhas.append("✅ Nenhuma pendência encontrada! Dossiê completo e pronto para protocolo.")
        return "\n".join(linhas)

    secoes = [
        ("DOC. VENCIDO", "🔴 *Documentos Vencidos (precisam ser reemitidos):*"),
        ("DOC. REPROVADO", "❌ *Documentos Reprovados (precisam ser corrigidos/reenviados):*"),
        ("DOC. COM RESSALVA", "⚠️ *Documentos com Ressalva:*"),
        ("DOC. FALTANTE", "📄 *Documentos Obrigatórios Faltantes:*"),
        ("IMPEDIMENTO PNCF", "⛔ *Pendências de Enquadramento / Cadastro:*"),
    ]
    for cod_cat, titulo in secoes:
        grupo_it = [x for x in itens if x["categoria"] == cod_cat]
        if grupo_it:
            linhas.append(titulo)
            for g in grupo_it:
                motivo = g.get("motivo_pendencia") or ""
                if cod_cat == "DOC. FALTANTE":
                    linhas.append(f"- {g['item']}")
                else:
                    linhas.append(f"- *{g['item']}* — _Motivo:_ {motivo}")
            linhas.append("")

    linhas.append("Pode enviar os documentos corrigidos/faltantes por aqui mesmo em PDF ou foto bem legível (sem cortar as bordas). Qualquer dúvida estou à disposição!")
    return "\n".join(linhas)
