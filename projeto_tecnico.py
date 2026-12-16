# ============================================================================
# ARQUIVO: projeto_tecnico.py (Versão 2.0 PNCF — Regularize Assessoria Rural)
# O QUE ESTE ARQUIVO FAZ:
#   Montador completo de Projeto Técnico Agronômico e Viabilidade Econômica
#   do PNCF (SAT + SIB + Uso do Solo + Culturas x Área Útil + Fluxo de Caixa
#   10 Anos + Capacidade de Pagamento + PAT 5 Anos + Exportação Excel .xlsx).
# ============================================================================

import io
import math
from datetime import date

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from config import LINHAS_PNCF_2026, PARAMETROS_PNCF_2026

# ============================================================================
# 1. CATÁLOGO AGRONÔMICO MG / PNCF (16 SISTEMAS PRODUTIVOS — EDITÁVEIS NA TELA)
# ============================================================================
CATALOGO_CULTURAS_PNCF = {
    "Café Arábica — Lavoura Formada (Produção)": {
        "grupo": "Cultura Permanente",
        "unidade": "sc 60kg",
        "produtividade_padrao": 32.0,
        "preco_unitario_padrao": 1350.0,
        "custo_ha_ano": 19500.0,
        "custo_implantacao_ha": 4500.0,
        "mao_obra_dh_ha": 55.0,
        "curva_producao": [0.85, 1.00, 0.88, 1.00, 0.90, 1.00, 0.90, 1.00, 0.90, 1.00],
        "curva_custo": [0.95, 1.00, 0.95, 1.00, 0.96, 1.00, 0.96, 1.00, 0.96, 1.00],
        "manejo_resumo": "Manejo nutricional via análise de solo/foliar, calagem, adubação parcelada (NPK + micronutrientes), controle integrado de ferrugem/bicho-mineiro/broca, colheita seletiva e secagem em terreiro.",
        "sib_itens": [
            ("Calagem, gessagem e adubação corretiva de manutenção (insumos/ha)", "por_ha", 3200.0),
            ("Terreiro concretado / melhorias pós-colheita e secagem", "fixo", 18000.0),
            ("Pulverizador costal motorizado / derriçadora / roçadeira e EPIs", "fixo", 9500.0),
        ],
        "pat_foco": "Análise de solo, manejo da bienalidade, controle de pragas/doenças e qualidade de bebida.",
    },
    "Café Arábica — Implantação (Nova Lavoura)": {
        "grupo": "Cultura Permanente (Implantação)",
        "unidade": "sc 60kg",
        "produtividade_padrao": 35.0,
        "preco_unitario_padrao": 1350.0,
        "custo_ha_ano": 18500.0,
        "custo_implantacao_ha": 16500.0,
        "mao_obra_dh_ha": 65.0,
        "curva_producao": [0.00, 0.15, 0.55, 0.90, 1.00, 0.92, 1.00, 0.92, 1.00, 0.95],
        "curva_custo": [0.65, 0.70, 0.85, 0.95, 1.00, 0.96, 1.00, 0.96, 1.00, 0.98],
        "manejo_resumo": "Preparo conservacionista do solo, sulcamento em nível, mudas certificadas tolerantes à ferrugem, adubação de plantio e formação (compatível com 36 meses de carência do PNCF).",
        "sib_itens": [
            ("Preparo de solo, calagem, fosfatagem e mudas certificadas de café (por ha)", "por_ha", 11500.0),
            ("Equipamentos de tratos culturais (pulverizador, roçadeira, EPIs)", "fixo", 8500.0),
            ("Estrutura inicial de pós-colheita / terreiro", "fixo", 14000.0),
        ],
        "pat_foco": "Acompanhamento de plantio, replantio, condução de formação nos 3 anos de carência e 1ª safra comercial.",
    },
    "Café Conilon / Robusta — Produção": {
        "grupo": "Cultura Permanente",
        "unidade": "sc 60kg",
        "produtividade_padrao": 42.0,
        "preco_unitario_padrao": 1150.0,
        "custo_ha_ano": 21000.0,
        "custo_implantacao_ha": 6000.0,
        "mao_obra_dh_ha": 58.0,
        "curva_producao": [0.85, 0.95, 1.00, 0.95, 1.00, 0.95, 1.00, 0.95, 1.00, 1.00],
        "curva_custo": [0.95, 1.00, 1.00, 0.98, 1.00, 0.98, 1.00, 0.98, 1.00, 1.00],
        "manejo_resumo": "Poda programada de ciclo, condução de hastes produtivas, adubação parcelada e manejo hídrico/nutricional.",
        "sib_itens": [
            ("Correção de solo, adubação e poda/renovação de talhões (por ha)", "por_ha", 3800.0),
            ("Kit irrigação localizada / bombeamento e terreiro", "fixo", 19000.0),
        ],
        "pat_foco": "Poda programada de ciclo, manejo de broca e otimização nutricional.",
    },
    "Pecuária Leiteira (Pastagem + Volumoso)": {
        "grupo": "Pecuária",
        "unidade": "litros",
        "produtividade_padrao": 4800.0,
        "preco_unitario_padrao": 2.45,
        "custo_ha_ano": 6400.0,
        "custo_implantacao_ha": 4200.0,
        "mao_obra_dh_ha": 28.0,
        "curva_producao": [0.75, 0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.85, 0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Pastejo rotacionado com piquetes cercados, capineira/silagem para o período seco, controle sanitário (brucelose/aftosa/mastite) e melhoramento genético do rebanho.",
        "sib_itens": [
            ("Reforma/adubação de pastagens e implantação de piquetes + capineira (por ha)", "por_ha", 2800.0),
            ("Adequação de curral/sala de ordenha, ordenhadeira mecânica e resfriador", "fixo", 22000.0),
            ("Cercas divisórias, bebedouros e cochos de suplementação", "fixo", 8500.0),
        ],
        "pat_foco": "Manejo rotacionado, qualidade do leite (IN 76/77), planejamento forrageiro da seca e controle zootécnico.",
    },
    "Pecuária de Corte (Cria / Recria / Engorda)": {
        "grupo": "Pecuária",
        "unidade": "@ (arroba)",
        "produtividade_padrao": 16.0,
        "preco_unitario_padrao": 295.0,
        "custo_ha_ano": 2400.0,
        "custo_implantacao_ha": 2600.0,
        "mao_obra_dh_ha": 10.0,
        "curva_producao": [0.70, 0.85, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.85, 0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Recuperação de pastagens degradadas, mineralização estratégica, divisão de piquetes, estação de monta e calendário sanitário oficial.",
        "sib_itens": [
            ("Recuperação e calagem de pastagens (por ha)", "por_ha", 2200.0),
            ("Cercas perimetrais/divisórias, tronco/curral e bebedouros", "fixo", 18000.0),
        ],
        "pat_foco": "Taxa de lotação sustentável, ganho de peso diário (GMD), sanidade e controle de custos por arroba.",
    },
    "Milho Grão (Safra)": {
        "grupo": "Cultura Anual",
        "unidade": "sc 60kg",
        "produtividade_padrao": 125.0,
        "preco_unitario_padrao": 68.0,
        "custo_ha_ano": 5200.0,
        "custo_implantacao_ha": 1800.0,
        "mao_obra_dh_ha": 12.0,
        "curva_producao": [0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [1.00] * 10,
        "manejo_resumo": "Plantio direto na palha, correção de acidez, sementes híbridas adaptadas à região, adubação de base/cobertura e controle de lagarta-do-cartucho e cigarrinha.",
        "sib_itens": [
            ("Correção de solo (calcário/gesso) e preparo conservacionista (por ha)", "por_ha", 1800.0),
            ("Paiol / silo bolsa / pequenos implementos e pulverizador", "fixo", 14000.0),
        ],
        "pat_foco": "Época de plantio (ZARC), manejo integrado de pragas e armazenagem pós-colheita.",
    },
    "Milho Silagem (Integração Pecuária)": {
        "grupo": "Forrageira / Anual",
        "unidade": "tonelada",
        "produtividade_padrao": 45.0,
        "preco_unitario_padrao": 240.0,
        "custo_ha_ano": 6500.0,
        "custo_implantacao_ha": 2000.0,
        "mao_obra_dh_ha": 15.0,
        "curva_producao": [0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [1.00] * 10,
        "manejo_resumo": "Híbridos de alto teor de matéria seca, corte no ponto ideal (32%-35% MS), compactação e vedação em silo trincheira/superfície.",
        "sib_itens": [
            ("Calagem e preparo de área para lavoura de silagem (por ha)", "por_ha", 2000.0),
            ("Construção/adequação de silo trincheira e ensiladeira", "fixo", 16000.0),
        ],
        "pat_foco": "Ponto de corte, qualidade fermentativa da silagem e balanceamento de dieta.",
    },
    "Feijão (Águas / Seca)": {
        "grupo": "Cultura Anual",
        "unidade": "sc 60kg",
        "produtividade_padrao": 32.0,
        "preco_unitario_padrao": 240.0,
        "custo_ha_ano": 4600.0,
        "custo_implantacao_ha": 1600.0,
        "mao_obra_dh_ha": 18.0,
        "curva_producao": [0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [1.00] * 10,
        "manejo_resumo": "Sementes fiscalizadas, inoculação, rotação de culturas e controle preventivo de antracnose/mofo-branco.",
        "sib_itens": [
            ("Correção de solo e insumos de implantação (por ha)", "por_ha", 1600.0),
            ("Pulverizador, lonas e estrutura de beneficiamento/armazenagem", "fixo", 12000.0),
        ],
        "pat_foco": "Zoneamento agrícola (ZARC), manejo fitossanitário e comercialização.",
    },
    "Soja": {
        "grupo": "Cultura Anual",
        "unidade": "sc 60kg",
        "produtividade_padrao": 58.0,
        "preco_unitario_padrao": 125.0,
        "custo_ha_ano": 4700.0,
        "custo_implantacao_ha": 1900.0,
        "mao_obra_dh_ha": 8.0,
        "curva_producao": [0.92, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [1.00] * 10,
        "manejo_resumo": "Sistema de plantio direto, inoculação com Bradyrhizobium, manejo de ferrugem asiática e rotação com gramíneas.",
        "sib_itens": [
            ("Calagem, gessagem e construção de fertilidade (por ha)", "por_ha", 1900.0),
            ("Galpão de insumos e implementos de apoio", "fixo", 16000.0),
        ],
        "pat_foco": "Fertilidade de perfil de solo, MIP e gestão de risco climático.",
    },
    "Banana (Prata / Nanica)": {
        "grupo": "Fruticultura",
        "unidade": "tonelada",
        "produtividade_padrao": 24.0,
        "preco_unitario_padrao": 2400.0,
        "custo_ha_ano": 24000.0,
        "custo_implantacao_ha": 12000.0,
        "mao_obra_dh_ha": 75.0,
        "curva_producao": [0.35, 0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.75, 0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Mudas micropropagadas livres de pragas, manejo de família (mãe/filha/neta), desfolha sanitária, controle de Sigatoka e climatização/caixaria.",
        "sib_itens": [
            ("Mudas micropropagadas, preparo de solo e irrigação localizada (por ha)", "por_ha", 10500.0),
            ("Casa de embalagem (packing house) e caixas plásticas", "fixo", 15000.0),
        ],
        "pat_foco": "Manejo de touceira, nutrição potássica, controle de Sigatoka e pós-colheita.",
    },
    "Abacate / Fruticultura Perene": {
        "grupo": "Fruticultura",
        "unidade": "tonelada",
        "produtividade_padrao": 16.0,
        "preco_unitario_padrao": 3200.0,
        "custo_ha_ano": 18500.0,
        "custo_implantacao_ha": 11000.0,
        "mao_obra_dh_ha": 48.0,
        "curva_producao": [0.00, 0.10, 0.45, 0.80, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.60, 0.65, 0.80, 0.92, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Pomar com mudas enxertadas certificadas, podas de formação, controle de podridão radicular e consórcio com culturas anuais nos 2 primeiros anos.",
        "sib_itens": [
            ("Mudas enxertadas, covas, adubação e irrigação (por ha)", "por_ha", 9500.0),
            ("Galpão de apoio / classificação e equipamentos de pulverização", "fixo", 15000.0),
        ],
        "pat_foco": "Poda de condução, consórcio intercalar na carência e certificação de qualidade.",
    },
    "Batata / Alho / Cebola (Alto Valor)": {
        "grupo": "Olericultura Intensiva",
        "unidade": "tonelada",
        "produtividade_padrao": 26.0,
        "preco_unitario_padrao": 2100.0,
        "custo_ha_ano": 34000.0,
        "custo_implantacao_ha": 9500.0,
        "mao_obra_dh_ha": 85.0,
        "curva_producao": [0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [1.00] * 10,
        "manejo_resumo": "Sementes certificadas, irrigação por aspersão/gotejamento, rotação obrigatória de talhões e rastreabilidade (INC 02/2018).",
        "sib_itens": [
            ("Sistema de irrigação e preparo intensivo de solo (por ha)", "por_ha", 8500.0),
            ("Galpão de cura/seleção e pulverizador", "fixo", 18000.0),
        ],
        "pat_foco": "Rotação sanitária, manejo hídrico preciso e rastreabilidade de lotes.",
    },
    "Hortaliças / Olericultura Diversificada": {
        "grupo": "Olericultura Familiar",
        "unidade": "caixas/unidades eq.",
        "produtividade_padrao": 1800.0,
        "preco_unitario_padrao": 32.0,
        "custo_ha_ano": 29000.0,
        "custo_implantacao_ha": 14000.0,
        "mao_obra_dh_ha": 140.0,
        "curva_producao": [0.85, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Canteiros rotacionados (folhosas, tomate, pimentão, legumes), irrigação por gotejamento/microaspersão, compostagem e acesso a feiras, PNAE e PAA.",
        "sib_itens": [
            ("Kit irrigação por gotejamento, estufa/sombrite e adubação orgânica (por ha)", "por_ha", 12500.0),
            ("Bancada de higienização, caixaria e motocultivador", "fixo", 15000.0),
        ],
        "pat_foco": "Escalonamento de plantio semanal, caderno de campo (rastreabilidade) e acesso ao PNAE/PAA.",
    },
    "Mandioca / Raízes": {
        "grupo": "Cultura Alimentar / Agroindústria",
        "unidade": "tonelada",
        "produtividade_padrao": 22.0,
        "preco_unitario_padrao": 850.0,
        "custo_ha_ano": 7800.0,
        "custo_implantacao_ha": 3200.0,
        "mao_obra_dh_ha": 42.0,
        "curva_producao": [0.60, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Manivas-semente sadias, conservação de solo, capina seletiva e possibilidade de agregação de valor (descascada/farinha/polvilho).",
        "sib_itens": [
            ("Preparo do solo, calagem e manivas selecionadas (por ha)", "por_ha", 2800.0),
            ("Pequena unidade de processamento/higienização ou depósito", "fixo", 14000.0),
        ],
        "pat_foco": "Seleção de cultivares de mesa/indústria, controle de plantas daninhas e agregação de valor.",
    },
    "Eucalipto / Silvicultura": {
        "grupo": "Silvicultura",
        "unidade": "m³ (estéreo/sólido)",
        "produtividade_padrao": 240.0,
        "preco_unitario_padrao": 120.0,
        "custo_ha_ano": 1400.0,
        "custo_implantacao_ha": 5800.0,
        "mao_obra_dh_ha": 14.0,
        "curva_producao": [0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 1.00, 0.00, 0.00, 0.00],
        "curva_custo": [1.00, 0.50, 0.35, 0.30, 0.30, 0.30, 1.20, 0.40, 0.30, 0.30],
        "manejo_resumo": "Clones adaptados, combate rigoroso à formiga cortadeira, aceiros preventivos contra incêndios e corte no 7º ano (recomenda-se combinar com atividade de fluxo anual).",
        "sib_itens": [
            ("Mudas clonais, preparo de solo, formicida e adubação de plantio (por ha)", "por_ha", 5200.0),
            ("Aceiros, cercas de proteção e equipamentos de manejo", "fixo", 8000.0),
        ],
        "pat_foco": "Controle de formigas, prevenção a incêndios e integração com culturas de receita anual.",
    },
    "Avicultura Caipira / Suinocultura / Apicultura (Pequenas Áreas)": {
        "grupo": "Pequenos Animais / Agregação",
        "unidade": "lotes/unidades eq.",
        "produtividade_padrao": 1200.0,
        "preco_unitario_padrao": 28.0,
        "custo_ha_ano": 17500.0,
        "custo_implantacao_ha": 12000.0,
        "mao_obra_dh_ha": 90.0,
        "curva_producao": [0.80, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "curva_custo": [0.90, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
        "manejo_resumo": "Sistema intensivo de alta renda por hectare (galinha poedeira/frango caipira, apiário ou suinocultura familiar) com biosseguridade e venda direta local.",
        "sib_itens": [
            ("Instalações (galpão/aviário/caixas de abelha/piquetes)", "fixo", 22000.0),
            ("Comedouros, bebedouros, chocadeira/centrífuga e equipamentos", "fixo", 8500.0),
        ],
        "pat_foco": "Biosseguridade, formulação econômica de ração, regularização sanitária (SIM/IMA) e venda direta.",
    },
}


def _flt(val, padrao=0.0):
    try:
        if val is None or val == "":
            return float(padrao)
        return float(val)
    except Exception:
        return float(padrao)


def criar_item_cultura_padrao(nome_cultura, area_ha=2.0):
    ref = CATALOGO_CULTURAS_PNCF.get(nome_cultura) or list(CATALOGO_CULTURAS_PNCF.values())[0]
    return {
        "cultura": nome_cultura,
        "area_ha": round(max(0.0, _flt(area_ha, 2.0)), 2),
        "unidade": ref["unidade"],
        "produtividade_ha": float(ref["produtividade_padrao"]),
        "preco_unitario": float(ref["preco_unitario_padrao"]),
        "custo_ha_ano": float(ref["custo_ha_ano"]),
        "mao_obra_dh_ha": float(ref["mao_obra_dh_ha"]),
        "observacao": "",
    }


def calcular_uso_solo(dossie, itens_culturas=None):
    area_total = max(0.0, _flt(dossie.get("imovel_area_ha"), 0.0))
    rl_ha = max(0.0, _flt(dossie.get("uso_solo_rl_ha"), round(area_total * 0.20, 2) if area_total > 0 else 0.0))
    app_ha = max(0.0, _flt(dossie.get("uso_solo_app_ha"), 0.0))
    benf_ha = max(0.0, _flt(dossie.get("uso_solo_benfeitorias_ha"), round(min(0.5, area_total * 0.03), 2) if area_total > 0 else 0.0))

    area_restrita = rl_ha + app_ha + benf_ha
    area_util = max(0.0, round(area_total - area_restrita, 4))

    itens = itens_culturas if itens_culturas is not None else (dossie.get("projeto_culturas") or [])
    area_alocada = round(sum(max(0.0, _flt(x.get("area_ha"), 0.0)) for x in itens), 4)
    saldo_area = round(area_util - area_alocada, 4)

    rl_pct = (rl_ha / area_total * 100.0) if area_total > 0 else 0.0
    alertas_solo = []
    if area_total <= 0:
        alertas_solo.append("Informe a Área Total do Imóvel (ha) na Aba 1 ou no Quadro de Uso do Solo.")
    else:
        if rl_pct < 19.9:
            alertas_solo.append(f"Reserva Legal informada ({rl_pct:.1f}%) está abaixo dos 20% mínimos de MG — confirme no Demonstrativo do CAR (ou compensação/consolidada).")
        if area_restrita > area_total:
            alertas_solo.append("Soma de Reserva Legal + APP + Benfeitorias excede a Área Total do imóvel.")
        if area_alocada > area_util + 0.01:
            alertas_solo.append(f"A área alocada nas culturas ({area_alocada:.2f} ha) excede a Área Útil Agrícola disponível ({area_util:.2f} ha) em {abs(saldo_area):.2f} ha!")

    return {
        "area_total_ha": round(area_total, 4),
        "rl_ha": round(rl_ha, 4),
        "rl_pct": round(rl_pct, 2),
        "app_ha": round(app_ha, 4),
        "benfeitorias_ha": round(benf_ha, 4),
        "area_util_ha": round(area_util, 4),
        "area_alocada_ha": round(area_alocada, 4),
        "saldo_area_ha": round(saldo_area, 4),
        "alertas_solo": alertas_solo,
    }


def sugerir_sib_automatico(dossie, itens_culturas=None, params_override=None):
    """
    Sugere automaticamente os itens do SIB (Subprojeto de Investimentos Básicos)
    baseados nas culturas escolhidas e hectares utilizados, respeitando a faixa
    regulamentar de 10% a 50% do financiamento e o teto oficial de R$ 306.044,77.
    """
    params = dict(PARAMETROS_PNCF_2026)
    if isinstance(params_override, dict):
        params.update({k: v for k, v in params_override.items() if v is not None})

    itens = itens_culturas if itens_culturas is not None else (dossie.get("projeto_culturas") or [])
    val_sat = max(0.0, _flt(dossie.get("valor_sat_terra"), 0.0))
    val_acess = max(0.0, _flt(dossie.get("valor_despesas_acessorias"), 0.0))
    val_ater = max(0.0, _flt(dossie.get("valor_ater_projeto"), 7000.0)) + max(0.0, _flt(dossie.get("valor_ater_pat"), 12500.0))
    teto_fin = float(params["teto_financiamento"])

    base_sem_sib = val_sat + val_acess + val_ater
    margem_max_teto = max(0.0, teto_fin - base_sem_sib)
    # Limites regulamentares: SIB >= 10% do total => SIB >= base_sem_sib / 9; SIB <= 50% do total => SIB <= base_sem_sib
    sib_min_regra = round(base_sem_sib / 9.0, 2) if base_sem_sib > 0 else 15000.0
    sib_max_regra = min(margem_max_teto, base_sem_sib if base_sem_sib > 0 else margem_max_teto)

    sugestoes = []
    for item in itens:
        cult = item.get("cultura") or ""
        area = max(0.0, _flt(item.get("area_ha"), 0.0))
        ref = CATALOGO_CULTURAS_PNCF.get(cult)
        if not ref or area <= 0:
            continue
        for desc, modo, val_ref in ref.get("sib_itens", []):
            if modo == "por_ha":
                v_calc = round(val_ref * area, 2)
                sugestoes.append({
                    "item": f"[{cult.split('—')[0].strip()}] {desc}",
                    "unidade": f"{area:.2f} ha",
                    "valor": v_calc,
                })
            else:
                sugestoes.append({
                    "item": f"[{cult.split('—')[0].strip()}] {desc}",
                    "unidade": "1 cj/unid",
                    "valor": round(val_ref, 2),
                })

    # Infraestrutura básica familiar obrigatória (água/energia/moradia) se houver espaço
    if not sugestoes:
        sugestoes.append({"item": "Infraestrutura produtiva básica, correção de solo e equipamentos iniciais", "unidade": "1 cj", "valor": 25000.0})

    total_bruto = sum(s["valor"] for s in sugestoes)
    if total_bruto < sib_min_regra and sib_max_regra >= sib_min_regra:
        diff = round(sib_min_regra - total_bruto + 1000.0, 2)
        diff = min(diff, max(0.0, sib_max_regra - total_bruto))
        if diff > 100:
            sugestoes.append({
                "item": "Infraestrutura básica familiar (abastecimento de água, energia rural, melhorias habitacionais / cercas)",
                "unidade": "1 cj",
                "valor": round(diff, 2),
            })
            total_bruto = sum(s["valor"] for s in sugestoes)

    # Se ultrapassar o teto ou 50%, ajusta proporcionalmente para caber no teto oficial PNCF
    nota_ajuste = ""
    if sib_max_regra > 0 and total_bruto > sib_max_regra:
        fator = sib_max_regra / total_bruto
        for s in sugestoes:
            s["valor"] = round(s["valor"] * fator, 2)
        total_bruto = round(sum(s["valor"] for s in sugestoes), 2)
        nota_ajuste = f"Valores ajustados proporcionalmente para respeitar o limite disponível dentro do teto PNCF (R$ {teto_fin:,.2f}).".replace(",", "X").replace(".", ",").replace("X", ".")
    elif margem_max_teto <= 0:
        nota_ajuste = "Atenção: SAT + Despesas Acessórias + ATER já atingiram ou superaram o teto de R$ 306.044,77. Reduza o valor da terra (SAT) para comportar o SIB."

    return {
        "itens_sib": sugestoes,
        "total_sib_sugerido": round(total_bruto, 2),
        "sib_min_regra": round(sib_min_regra, 2),
        "sib_max_disponivel": round(max(0.0, sib_max_regra), 2),
        "nota_ajuste": nota_ajuste,
    }


def montar_cronograma_pat_5anos(itens_culturas=None):
    itens = itens_culturas or []
    nomes_cult = [x.get("cultura", "") for x in itens if _flt(x.get("area_ha"), 0) > 0]
    focos = []
    for nc in nomes_cult:
        ref = CATALOGO_CULTURAS_PNCF.get(nc)
        if ref and ref.get("pat_foco") not in focos:
            focos.append(f"{nc.split('—')[0].strip()}: {ref['pat_foco']}")
    resumo_foco = " | ".join(focos) if focos else "Implantação do sistema produtivo, manejo de solo e gestão familiar."

    return [
        {
            "ano": "Ano 1 (Implantação)",
            "visitas_previstas": "6 visitas técnicas",
            "acoes_principais": f"Coleta de análise de solo, implantação física do SIB, organização documental/financeira e início do manejo. Foco: {resumo_foco}",
            "entregas": "Relatório de Implantação SIB + Caderno de Campo + Laudo de Vistoria Inicial.",
        },
        {
            "ano": "Ano 2 (Consolidação)",
            "visitas_previstas": "5 visitas técnicas",
            "acoes_principais": "Acompanhamento nutricional/sanitário das culturas, correções de manejo, controle de custos operacionais e preparação para saída da carência.",
            "entregas": "Relatório Técnico Anual (Ano 2) + Balanço Produtivo Parcial.",
        },
        {
            "ano": "Ano 3 (Pré-Amortização)",
            "visitas_previstas": "4 visitas técnicas",
            "acoes_principais": "Otimização da colheita/produção, acesso a mercados (cooperativas, PNAE, PAA, venda direta) e reserva financeira para a 1ª parcela PNCF.",
            "entregas": "Relatório Técnico Anual (Ano 3) + Plano de Comercialização e Pagamento.",
        },
        {
            "ano": "Ano 4 (Amortização com Bônus)",
            "visitas_previstas": "3 visitas técnicas",
            "acoes_principais": "Acompanhamento de adimplência (garantia do bônus de 20%/40%), manutenção da fertilidade do solo e conformidade ambiental do CAR.",
            "entregas": "Relatório Técnico Anual (Ano 4) + Avaliação de Indicadores Econômicos.",
        },
        {
            "ano": "Ano 5 (Autonomia Produtiva)",
            "visitas_previstas": "3 visitas técnicas",
            "acoes_principais": "Consolidação da gestão autônoma pela família, renovação de planejamento plurianual e encerramento do contrato PAT.",
            "entregas": "Relatório Final de Encerramento do PAT (5 anos) para UTE / MDA.",
        },
    ]


def calcular_projeto_tecnico(dossie, params_override=None):
    """
    Executa todos os cálculos agronômicos e o Fluxo de Caixa de 10 Anos do Projeto Técnico PNCF.
    """
    params = dict(PARAMETROS_PNCF_2026)
    if isinstance(params_override, dict):
        params.update({k: v for k, v in params_override.items() if v is not None})

    linha_nome = dossie.get("linha_pncf") or "PNCF Mais"
    linha = LINHAS_PNCF_2026.get(linha_nome, LINHAS_PNCF_2026["PNCF Mais"])

    itens = dossie.get("projeto_culturas") or []
    uso_solo = calcular_uso_solo(dossie, itens)

    # Cálculos por cultura (em regime pleno)
    resumo_culturas = []
    tot_rec_plena = 0.0
    tot_coe_pleno = 0.0
    tot_dh_ano = 0.0

    for item in itens:
        area = max(0.0, _flt(item.get("area_ha"), 0.0))
        if area <= 0:
            continue
        cult = item.get("cultura") or "Cultura"
        ref = CATALOGO_CULTURAS_PNCF.get(cult, {})
        prod_ha = max(0.0, _flt(item.get("produtividade_ha"), ref.get("produtividade_padrao", 0.0)))
        preco = max(0.0, _flt(item.get("preco_unitario"), ref.get("preco_unitario_padrao", 0.0)))
        coe_ha = max(0.0, _flt(item.get("custo_ha_ano"), ref.get("custo_ha_ano", 0.0)))
        dh_ha = max(0.0, _flt(item.get("mao_obra_dh_ha"), ref.get("mao_obra_dh_ha", 20.0)))

        prod_total = round(area * prod_ha, 2)
        rec_bruta = round(prod_total * preco, 2)
        coe_total = round(area * coe_ha, 2)
        margem = round(rec_bruta - coe_total, 2)
        dh_total = round(area * dh_ha, 1)

        tot_rec_plena += rec_bruta
        tot_coe_pleno += coe_total
        tot_dh_ano += dh_total

        resumo_culturas.append({
            "cultura": cult,
            "area_ha": round(area, 2),
            "unidade": item.get("unidade") or ref.get("unidade", "un"),
            "produtividade_ha": prod_ha,
            "producao_total_plena": prod_total,
            "preco_unitario": preco,
            "receita_bruta_plena": rec_bruta,
            "custo_ha_ano": coe_ha,
            "custo_total_pleno": coe_total,
            "margem_liquida_plena": margem,
            "mao_obra_dh_ano": dh_total,
            "manejo_resumo": ref.get("manejo_resumo", ""),
            "curva_producao": ref.get("curva_producao", [1.0] * 10),
            "curva_custo": ref.get("curva_custo", [1.0] * 10),
        })

    # Composição financeira do financiamento PNCF
    val_sat = max(0.0, _flt(dossie.get("valor_sat_terra"), 0.0))
    val_sib = max(0.0, _flt(dossie.get("valor_sib_investimentos"), 0.0))
    val_acess = max(0.0, _flt(dossie.get("valor_despesas_acessorias"), 0.0))
    val_ater_proj = max(0.0, _flt(dossie.get("valor_ater_projeto"), 0.0))
    val_ater_pat = max(0.0, _flt(dossie.get("valor_ater_pat"), 0.0))
    total_fin = round(val_sat + val_sib + val_acess + val_ater_proj + val_ater_pat, 2)

    prazo = max(1, min(int(_flt(dossie.get("prazo_anos"), 25)), 25))
    carencia_meses = max(0, min(int(_flt(dossie.get("carencia_meses"), 36)), 36))
    anos_carencia = math.ceil(carencia_meses / 12.0)
    anos_amort = max(1, prazo - anos_carencia)

    juros = float(linha["juros_aa"]) / 100.0
    bonus = float(linha["bonus_adimplencia_pct"]) / 100.0
    if total_fin <= 0:
        pmt_cheia = 0.0
    elif juros == 0:
        pmt_cheia = total_fin / anos_amort
    else:
        pmt_cheia = total_fin * (juros * ((1 + juros) ** anos_amort)) / (((1 + juros) ** anos_amort) - 1)
    pmt_cheia = round(pmt_cheia, 2)
    pmt_bonus = round(pmt_cheia * (1.0 - bonus), 2)

    custo_vida_anual = max(0.0, _flt(dossie.get("custo_vida_familiar_anual"), 18000.0))
    outras_rendas_anuais = max(0.0, _flt(dossie.get("outras_rendas_familiares_anuais"), 0.0))

    # Fluxo de caixa projetado (Ano 1 ao Ano 10)
    fluxo_10_anos = []
    saldo_acum = 0.0
    icds_amort = []
    anos_negativos_amort = 0

    for ano in range(1, 11):
        idx = ano - 1
        rec_ano = 0.0
        coe_ano = 0.0
        for rc in resumo_culturas:
            fp = rc["curva_producao"][idx] if idx < len(rc["curva_producao"]) else 1.0
            fc = rc["curva_custo"][idx] if idx < len(rc["curva_custo"]) else 1.0
            rec_ano += rc["receita_bruta_plena"] * fp
            coe_ano += rc["custo_total_pleno"] * fc

        rec_ano = round(rec_ano, 2)
        coe_ano = round(coe_ano, 2)
        margem_prod = round(rec_ano - coe_ano, 2)
        cap_pag = round(margem_prod + outras_rendas_anuais - custo_vida_anual, 2)
        parcela_ano = 0.0 if ano <= anos_carencia else pmt_bonus
        saldo_liq = round(cap_pag - parcela_ano, 2)
        saldo_acum = round(saldo_acum + saldo_liq, 2)

        icd = round(cap_pag / parcela_ano, 2) if parcela_ano > 0 else None
        if parcela_ano > 0:
            if icd is not None:
                icds_amort.append(icd)
            if saldo_liq < 0:
                anos_negativos_amort += 1

        fluxo_10_anos.append({
            "ano": ano,
            "fase": "Carência" if ano <= anos_carencia else "Amortização",
            "receita_bruta": rec_ano,
            "custo_operacional": coe_ano,
            "margem_produtiva": margem_prod,
            "outras_rendas": round(outras_rendas_anuais, 2),
            "custo_vida_familiar": round(custo_vida_anual, 2),
            "capacidade_pagamento": cap_pag,
            "parcela_pncf_bonus": parcela_ano,
            "saldo_liquido": saldo_liq,
            "saldo_acumulado": saldo_acum,
            "icd": icd,
        })

    icd_medio = round(sum(icds_amort) / len(icds_amort), 2) if icds_amort else 0.0

    # Veredito Técnico de Viabilidade
    alertas_viab = list(uso_solo["alertas_solo"])
    if not resumo_culturas:
        status_viab = "PENDENTE DE CULTURAS"
        alertas_viab.append("Adicione pelo menos uma cultura/atividade produtiva e a área a ser utilizada (ha).")
    elif total_fin <= 0:
        status_viab = "PENDENTE DE VALORES SAT/SIB"
        alertas_viab.append("Informe os valores do SAT e SIB para calcular a capacidade de pagamento.")
    elif anos_negativos_amort > 0 or icd_medio < 1.15:
        status_viab = "INVIÁVEL / REVER PROJETO"
        alertas_viab.append(
            f"Capacidade de pagamento insuficiente na amortização (ICD médio: {icd_medio:.2f}x; recomendado >= 1,25x). "
            "Avalie aumentar área produtiva, combinar culturas de maior margem, incluir atividade de fluxo rápido ou renegociar o valor da terra (SAT)."
        )
    elif icd_medio < 1.35:
        status_viab = "VIÁVEL COM MARGEM AJUSTADA"
        alertas_viab.append(
            f"Projeto positivo, mas com folga moderada (ICD médio: {icd_medio:.2f}x). Recomenda-se diversificação ou reforço de assistência técnica (PAT)."
        )
    else:
        status_viab = "VIÁVEL ECONOMICAMENTE"

    if tot_dh_ano > 600:
        alertas_viab.append(
            f"Demanda estimada de mão de obra ({tot_dh_ano:.0f} dias-homem/ano ≈ {tot_dh_ano/260:.1f} UTH) — "
            "comprove força de trabalho familiar disponível ou preveja contratação temporária na safra dentro do COE."
        )

    return {
        "status_viabilidade": status_viab,
        "icd_medio": icd_medio,
        "anos_carencia": anos_carencia,
        "anos_amortizacao": anos_amort,
        "parcela_anual_cheia": pmt_cheia,
        "parcela_anual_com_bonus": pmt_bonus,
        "total_financiado": total_fin,
        "uso_solo": uso_solo,
        "resumo_culturas": resumo_culturas,
        "totais_plenos": {
            "receita_bruta": round(tot_rec_plena, 2),
            "custo_operacional": round(tot_coe_pleno, 2),
            "margem_liquida": round(tot_rec_plena - tot_coe_pleno, 2),
            "mao_obra_dh_ano": round(tot_dh_ano, 1),
            "uth_estimada": round(tot_dh_ano / 260.0, 2),
        },
        "fluxo_10_anos": fluxo_10_anos,
        "cronograma_pat": montar_cronograma_pat_5anos(resumo_culturas),
        "alertas_viabilidade": alertas_viab,
    }


def gerar_excel_projeto_tecnico(dossie, resultado_pt):
    """Exporta planilha Excel (.xlsx) completa do Projeto Técnico PNCF com 4 abas formatadas."""
    wb = openpyxl.Workbook()
    fill_hdr = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
    fill_sub = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    font_hdr = Font(bold=True, color="FFFFFF", size=10)
    font_title = Font(bold=True, color="166534", size=12)
    font_bold = Font(bold=True, size=10)
    thin = Side(border_style="thin", color="CBD5E1")
    border_all = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _estilizar_cab(ws, row_idx, n_cols):
        for c in range(1, n_cols + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.fill = fill_hdr
            cell.font = font_hdr
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border_all

    # --- ABA 1: RESUMO SAT/SIB & VIABILIDADE ---
    ws1 = wb.active
    ws1.title = "Resumo_SAT_SIB"
    ws1.append(["REGULARIZE ASSESSORIA RURAL — PROJETO TÉCNICO DE FINANCIAMENTO PNCF (MDA 2026)"])
    ws1["A1"].font = font_title
    ws1.append([f"Beneficiário: {dossie.get('beneficiario_nome', '')}", f"CPF: {dossie.get('beneficiario_cpf', '')}", f"Modalidade: {dossie.get('linha_pncf', '')}"])
    ws1.append([f"Imóvel: {dossie.get('imovel_nome', '')}", f"Município/UF: {dossie.get('imovel_municipio', '')}/{dossie.get('imovel_uf', 'MG')}", f"Emitido em: {date.today().strftime('%d/%m/%Y')}"])
    ws1.append([])

    ws1.append(["Componente do Financiamento PNCF", "Valor (R$)", "Observação Regulamentar"])
    _estilizar_cab(ws1, 5, 3)
    linhas_fin = [
        ("SAT — Aquisição de Terras / Imóvel Rural", _flt(dossie.get("valor_sat_terra")), "Valor negociado conforme Laudo de Avaliação"),
        ("SIB — Subprojeto de Investimentos Básicos", _flt(dossie.get("valor_sib_investimentos")), "Faixa obrigatória: 10% a 50% (salvo exceção Of. Circ. 6/2025)"),
        ("Despesas Acessórias (ITBI, Cartório, Georref.)", _flt(dossie.get("valor_despesas_acessorias")), "Tributos, registro e peças técnicas"),
        ("ATER — Elaboração do Projeto Técnico", _flt(dossie.get("valor_ater_projeto")), "Teto referência Res. nº 1/2025: R$ 7.000,00"),
        ("ATER — Acompanhamento PAT (5 anos)", _flt(dossie.get("valor_ater_pat")), "Teto referência Res. nº 1/2025: R$ 12.500,00"),
        ("TOTAL DO FINANCIAMENTO SOLICITADO", resultado_pt["total_financiado"], f"Teto oficial 2026: R$ {PARAMETROS_PNCF_2026['teto_financiamento']:,.2f}"),
        ("Parcela Anual Cheia Estimada", resultado_pt["parcela_anual_cheia"], f"Carência: {resultado_pt['anos_carencia']} ano(s) | Amortização: {resultado_pt['anos_amortizacao']} anos"),
        ("Parcela Anual com Bônus de Adimplência", resultado_pt["parcela_anual_com_bonus"], f"Viabilidade: {resultado_pt['status_viabilidade']} (ICD Médio: {resultado_pt['icd_medio']:.2f}x)"),
    ]
    for lf in linhas_fin:
        ws1.append(list(lf))
        ws1.cell(row=ws1.max_row, column=2).number_format = 'R$ #,##0.00'
    ws1.cell(row=11, column=1).font = font_bold
    ws1.cell(row=11, column=2).font = font_bold

    # Itens detalhados do SIB se existirem
    sib_itens = dossie.get("projeto_sib_itens") or []
    if sib_itens:
        ws1.append([])
        ws1.append(["Detalhamento dos Investimentos Básicos (SIB)", "Quant. / Ref.", "Valor Estimado (R$)"])
        _estilizar_cab(ws1, ws1.max_row, 3)
        for si in sib_itens:
            ws1.append([si.get("item", ""), si.get("unidade", ""), _flt(si.get("valor"))])
            ws1.cell(row=ws1.max_row, column=3).number_format = 'R$ #,##0.00'

    # --- ABA 2: USO DO SOLO & CULTURAS ---
    ws2 = wb.create_sheet("Uso_Solo_Culturas")
    us = resultado_pt["uso_solo"]
    ws2.append(["QUADRO DE USO DO SOLO DO IMÓVEL RURAL"])
    ws2["A1"].font = font_title
    ws2.append(["Categoria de Uso do Solo", "Área (ha)", "% da Área Total"])
    _estilizar_cab(ws2, 2, 3)
    tot_a = us["area_total_ha"] or 1.0
    for cat, val_a in [
        ("Área Total do Imóvel (Matrícula / CAR)", us["area_total_ha"]),
        ("Reserva Legal (RL)", us["rl_ha"]),
        ("APP — Área de Preservação Permanente", us["app_ha"]),
        ("Benfeitorias, Sede, Estradas e Inaproveitável", us["benfeitorias_ha"]),
        ("ÁREA ÚTIL AGRÍCOLA DISPONÍVEL", us["area_util_ha"]),
        ("Área Total Utilizada nas Culturas do Projeto", us["area_alocada_ha"]),
        ("Saldo de Área Agrícola Livre", us["saldo_area_ha"]),
    ]:
        ws2.append([cat, val_a, round(val_a / tot_a, 4) if us["area_total_ha"] > 0 else 0])
        ws2.cell(row=ws2.max_row, column=2).number_format = '0.00'
        ws2.cell(row=ws2.max_row, column=3).number_format = '0.0%'

    ws2.append([])
    ws2.append(["ATIVIDADES PRODUTIVAS PREVISTAS (REGIME PLENO)"])
    ws2.cell(row=ws2.max_row, column=1).font = font_title
    cab_c = ["Cultura / Atividade", "Área (ha)", "Unidade", "Prod./ha", "Produção Total", "Preço Unit. (R$)", "Receita Bruta (R$)", "COE/ha (R$)", "COE Total (R$)", "Margem Líquida (R$)", "Mão Obra (DH/ano)"]
    ws2.append(cab_c)
    _estilizar_cab(ws2, ws2.max_row, len(cab_c))
    for rc in resultado_pt["resumo_culturas"]:
        ws2.append([
            rc["cultura"], rc["area_ha"], rc["unidade"], rc["produtividade_ha"], rc["producao_total_plena"],
            rc["preco_unitario"], rc["receita_bruta_plena"], rc["custo_ha_ano"], rc["custo_total_pleno"],
            rc["margem_liquida_plena"], rc["mao_obra_dh_ano"],
        ])
        for col_m in (6, 7, 8, 9, 10):
            ws2.cell(row=ws2.max_row, column=col_m).number_format = 'R$ #,##0.00'

    # --- ABA 3: FLUXO DE CAIXA 10 ANOS ---
    ws3 = wb.create_sheet("Fluxo_Caixa_10_Anos")
    ws3.append(["PROJEÇÃO ECONÔMICO-FINANCEIRA E CAPACIDADE DE PAGAMENTO (10 ANOS)"])
    ws3["A1"].font = font_title
    cab_fc = [
        "Ano", "Fase", "Receita Bruta (R$)", "Custo Operacional (R$)", "Margem Produtiva (R$)",
        "Outras Rendas (R$)", "Custo Vida Familiar (R$)", "Capacidade Pagamento (R$)",
        "Parcela PNCF c/ Bônus (R$)", "Saldo Líquido Anual (R$)", "Saldo Acumulado (R$)", "ICD (x)",
    ]
    ws3.append(cab_fc)
    _estilizar_cab(ws3, 2, len(cab_fc))
    for fl in resultado_pt["fluxo_10_anos"]:
        ws3.append([
            fl["ano"], fl["fase"], fl["receita_bruta"], fl["custo_operacional"], fl["margem_produtiva"],
            fl["outras_rendas"], fl["custo_vida_familiar"], fl["capacidade_pagamento"],
            fl["parcela_pncf_bonus"], fl["saldo_liquido"], fl["saldo_acumulado"], fl["icd"] if fl["icd"] is not None else "Carência",
        ])
        for col_m in range(3, 12):
            ws3.cell(row=ws3.max_row, column=col_m).number_format = 'R$ #,##0.00'

    # --- ABA 4: CRONOGRAMA PAT 5 ANOS ---
    ws4 = wb.create_sheet("Cronograma_PAT_5Anos")
    ws4.append(["PLANO DE ASSISTÊNCIA TÉCNICA E EXTENSÃO RURAL (PAT — 5 ANOS)"])
    ws4["A1"].font = font_title
    cab_pat = ["Período", "Visitas Previstas", "Ações Técnicas Prioritárias", "Entregas / Relatórios UTE"]
    ws4.append(cab_pat)
    _estilizar_cab(ws4, 2, 4)
    for pt in resultado_pt["cronograma_pat"]:
        ws4.append([pt["ano"], pt["visitas_previstas"], pt["acoes_principais"], pt["entregas"]])

    for ws_cur in (ws1, ws2, ws3, ws4):
        for col_cells in ws_cur.columns:
            max_len = max((len(str(c.value or "")) for c in col_cells), default=10)
            ws_cur.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 3, 13), 50)

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out.getvalue()
