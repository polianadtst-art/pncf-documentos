# ============================================================================
# ARQUIVO: geo_tools.py (Versão 47.0 — Regularize Assessoria Rural)
# O QUE ESTE ARQUIVO FAZ:
#   Motor georreferenciado completo para Crédito Rural (SICOR / Res. CMN 5.193):
#   1. Conversões precisas WGS84/SIRGAS 2000 <-> UTM (Este, Norte, Fuso) e GMS.
#   2. Leitura completa de camadas do CAR (.ZIP com múltiplos Shapefiles:
#      Área do Imóvel, APP, Reserva Legal, Área Consolidada, Vegetação Nativa).
#   3. Validador Automático SICOR / Bancos:
#      - Topologia (auto-interseção de arestas, vértices duplicados, área > 0);
#      - Contenção da gleba financiada dentro do Perímetro do CAR;
#      - Alerta de sobreposição com APP ou Reserva Legal;
#      - Cruzamento produtivo (Área Demarcada vs. Pés de Café & Espaçamento).
#   4. Exportação em todos os formatos bancários/técnicos (zero libs extras):
#      - .KML, .KMZ, .GeoJSON, Shapefile .ZIP (SIRGAS 2000) e Excel de Vértices UTM.
#   5. Busca rápida de coordenadas/municípios e mapa interativo com desenho direto.
# ============================================================================

import io
import json
import math
import os
import re
import ssl
import struct
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

SIRGAS2000_PRJ_WKT = (
    'GEOGCS["SIRGAS 2000",DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",'
    'SPHEROID["GRS 1980",6378137,298.257222101,AUTHORITY["EPSG","7019"]],'
    'TOWGS84[0,0,0,0,0,0,0],AUTHORITY["EPSG","6674"]],'
    'PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],'
    'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],'
    'AUTHORITY["EPSG","4674"]]'
)

# Coordenadas de referência das sedes e polos regionais de MG para centralização imediata
COORDENADAS_SEDES_MG = {
    "MATRIZ — DIVINO (MG)": (-20.6122, -42.1525),
    "POÇOS DE CALDAS (MG)": (-21.7878, -46.5619),
    "VARGINHA (MG)": (-21.5514, -45.4303),
    "DIVINO": (-20.6122, -42.1525),
    "POCOS DE CALDAS": (-21.7878, -46.5619),
    "VARGINHA": (-21.5514, -45.4303),
    "CARANGOLA": (-20.7336, -42.0297),
    "MURIAE": (-21.1306, -42.3664),
    "MANHUACU": (-20.2581, -42.0336),
    "ANDRADAS": (-22.0672, -46.5692),
    "BOTELHOS": (-21.6442, -46.3944),
    "CAMPESTRE": (-21.7114, -46.2450),
    "MACHADO": (-21.6750, -45.9200),
    "ALFENAS": (-21.4292, -45.9472),
    "TRES PONTAS": (-21.3672, -45.5125),
    "ELOI MENDES": (-21.6094, -45.5653),
    "BOA ESPERANCA": (-21.0900, -45.5658),
    "GUADALUPE": (-21.7878, -46.5619),
    "GUAXUPE": (-21.3053, -46.7128),
    "MUZAMBINHO": (-21.3758, -46.5261),
    "CARMO DO RIO CLARO": (-20.9717, -46.1186),
    "SAO SEBASTIAO DO PARAISO": (-20.9169, -46.9914),
    "BELO HORIZONTE": (-19.9167, -43.9345),
}

ESTILO_CAMADAS_CAR = {
    "PERIMETRO_CAR": {"rotulo": "Perímetro do Imóvel (CAR)", "cor": "#0284C7", "fill": "#38BDF8", "opac": 0.08, "dash": "8, 6"},
    "APP": {"rotulo": "APP (Preservação Permanente)", "cor": "#DC2626", "fill": "#F87171", "opac": 0.25, "dash": "4, 4"},
    "RESERVA_LEGAL": {"rotulo": "Reserva Legal (RL)", "cor": "#15803D", "fill": "#166534", "opac": 0.22, "dash": "6, 4"},
    "AREA_CONSOLIDADA": {"rotulo": "Área Consolidada", "cor": "#D97706", "fill": "#FBBF24", "opac": 0.12, "dash": "3, 5"},
    "VEGETACAO_NATIVA": {"rotulo": "Vegetação Nativa", "cor": "#047857", "fill": "#34D399", "opac": 0.18, "dash": "5, 5"},
    "HIDROGRAFIA": {"rotulo": "Hidrografia / Nascente", "cor": "#2563EB", "fill": "#60A5FA", "opac": 0.25, "dash": "2, 4"},
    "OUTRA_CAMADA": {"rotulo": "Camada CAR Auxiliar", "cor": "#64748B", "fill": "#94A3B8", "opac": 0.12, "dash": "4, 4"},
}


def _norm_ascii(txt):
    n = unicodedata.normalize("NFKD", str(txt or "").upper())
    return "".join(c for c in n if not unicodedata.combining(c)).strip()


def _haversine_m(lat1, lon1, lat2, lon2):
    R = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * R * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def geo_dist_azimute(lat1, lon1, lat2, lon2):
    """Distância geodésica em metros e azimute (0° a 360°) de P1 para P2."""
    dist = _haversine_m(lat1, lon1, lat2, lon2)
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    az = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return round(dist, 2), az


def fmt_azimute(az_deg):
    g = int(az_deg)
    mf = (az_deg - g) * 60.0
    m = int(mf)
    s = int(round((mf - m) * 60.0))
    if s >= 60:
        s = 0
        m += 1
    if m >= 60:
        m = 0
        g = (g + 1) % 360
    return f"{g:03d}°{m:02d}'{s:02d}\""


def deg_para_gms(valor, eh_lat=True):
    hemi = ("N" if valor >= 0 else "S") if eh_lat else ("E" if valor >= 0 else "W")
    av = abs(float(valor))
    g = int(av)
    mf = (av - g) * 60.0
    m = int(mf)
    s = (mf - m) * 60.0
    return f"{g:02d}°{m:02d}'{s:05.2f}\"{hemi}".replace(".", ",")


def latlon_para_utm_sirgas2000(lat, lon):
    """
    Converte (lat, lon) em graus decimais (SIRGAS 2000 / GRS80 / WGS84) para
    coordenadas UTM (Easting, Northing, Fuso_str ex.: '23S').
    """
    lat_f = float(lat)
    lon_f = float(lon)
    zona = int((lon_f + 180.0) // 6.0) + 1
    hemi = "S" if lat_f < 0 else "N"

    a = 6378137.0
    f = 1.0 / 298.257222101  # GRS80 (SIRGAS 2000)
    e2 = 2 * f - f * f
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996

    phi = math.radians(lat_f)
    lam = math.radians(lon_f)
    lam0 = math.radians((zona - 1) * 6 - 180 + 3)

    sin_p = math.sin(phi)
    cos_p = math.cos(phi)
    tan_p = math.tan(phi)

    N = a / math.sqrt(1.0 - e2 * sin_p * sin_p)
    T = tan_p * tan_p
    C = ep2 * cos_p * cos_p
    A = cos_p * (lam - lam0)

    M = a * (
        (1.0 - e2 / 4.0 - 3.0 * (e2 ** 2) / 64.0 - 5.0 * (e2 ** 3) / 256.0) * phi
        - (3.0 * e2 / 8.0 + 3.0 * (e2 ** 2) / 32.0 + 45.0 * (e2 ** 3) / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * (e2 ** 2) / 256.0 + 45.0 * (e2 ** 3) / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * (e2 ** 3) / 3072.0) * math.sin(6.0 * phi)
    )

    easting = 500000.0 + k0 * N * (
        A
        + (1.0 - T + C) * (A ** 3) / 6.0
        + (5.0 - 18.0 * T + T * T + 72.0 * C - 58.0 * ep2) * (A ** 5) / 120.0
    )
    northing = k0 * (
        M
        + N * tan_p * (
            (A ** 2) / 2.0
            + (5.0 - T + 9.0 * C + 4.0 * C * C) * (A ** 4) / 24.0
            + (61.0 - 58.0 * T + T * T + 600.0 * C - 330.0 * ep2) * (A ** 6) / 720.0
        )
    )
    if lat_f < 0:
        northing += 10000000.0

    return round(easting, 2), round(northing, 2), f"{zona}{hemi}"


def utm_sirgas2000_para_latlon(easting, northing, zona=23, hemisferio_sul=True):
    """Converte coordenadas UTM (SIRGAS 2000 / GRS80) para (lat, lon) em graus decimais."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2 * f - f * f
    e_prime2 = e2 / (1.0 - e2)
    k0 = 0.9996

    x = float(easting) - 500000.0
    y = float(northing) - (10000000.0 if hemisferio_sul else 0.0)

    lon0 = math.radians((int(zona) - 1) * 6 - 180 + 3)
    m = y / k0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * (e2 ** 2) / 64.0 - 5.0 * (e2 ** 3) / 256.0))

    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1 ** 3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * (e1 ** 2) / 16.0 - 55.0 * (e1 ** 4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1 ** 3) / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * (e1 ** 4) / 512.0) * math.sin(8.0 * mu)
    )

    sin_p = math.sin(phi1)
    cos_p = math.cos(phi1)
    tan_p = math.tan(phi1)
    n1 = a / math.sqrt(1.0 - e2 * (sin_p ** 2))
    t1 = tan_p ** 2
    c1 = e_prime2 * (cos_p ** 2)
    r1 = a * (1.0 - e2) / ((1.0 - e2 * (sin_p ** 2)) ** 1.5)
    d = x / (n1 * k0)

    lat = phi1 - (n1 * tan_p / r1) * (
        (d ** 2) / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * (c1 ** 2) - 9.0 * e_prime2) * (d ** 4) / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * (t1 ** 2) - 252.0 * e_prime2 - 3.0 * (c1 ** 2)) * (d ** 6) / 720.0
    )
    lon = lon0 + (
        d
        - (1.0 + 2.0 * t1 + c1) * (d ** 3) / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * (c1 ** 2) + 8.0 * e_prime2 + 24.0 * (t1 ** 2)) * (d ** 5) / 120.0
    ) / cos_p

    return round(math.degrees(lat), 7), round(math.degrees(lon), 7)


def calcular_metricas_gleba_geo(coords_lat_lon, tipo="Polígono"):
    """Calcula área (ha), perímetro (m) e centroide (lat, lon) a partir de lista [[lat, lon], ...]."""
    pts = []
    for p in (coords_lat_lon or []):
        try:
            pts.append([round(float(p[0]), 7), round(float(p[1]), 7)])
        except (TypeError, ValueError, IndexError):
            continue
    if not pts:
        return 0.0, 0.0, None, None

    pts_unicos = pts[:-1] if (len(pts) > 2 and pts[0] == pts[-1]) else pts
    lat0 = sum(p[0] for p in pts_unicos) / len(pts_unicos)
    lon0 = sum(p[1] for p in pts_unicos) / len(pts_unicos)

    if len(pts_unicos) < 2:
        return 0.0, 0.0, round(lat0, 6), round(lon0, 6)

    perim = 0.0
    for i in range(len(pts_unicos) - 1):
        perim += _haversine_m(pts_unicos[i][0], pts_unicos[i][1], pts_unicos[i + 1][0], pts_unicos[i + 1][1])
    if tipo == "Polígono" and len(pts_unicos) >= 3:
        perim += _haversine_m(pts_unicos[-1][0], pts_unicos[-1][1], pts_unicos[0][0], pts_unicos[0][1])

    area_ha = 0.0
    if tipo == "Polígono" and len(pts_unicos) >= 3:
        m_lat = 111132.92 - 559.82 * math.cos(2 * math.radians(lat0)) + 1.175 * math.cos(4 * math.radians(lat0))
        m_lon = 111412.84 * math.cos(math.radians(lat0)) - 93.5 * math.cos(3 * math.radians(lat0))
        xy = [((p[1] - lon0) * m_lon, (p[0] - lat0) * m_lat) for p in pts_unicos]
        soma = 0.0
        for i in range(len(xy)):
            x1, y1 = xy[i]
            x2, y2 = xy[(i + 1) % len(xy)]
            soma += (x1 * y2 - x2 * y1)
        area_ha = abs(soma) / 20000.0

    return round(area_ha, 4), round(perim, 2), round(lat0, 6), round(lon0, 6)


# ============================================================================
# 2. LEITURA COMPLETA DE TODAS AS CAMADAS DE UM ARQUIVO .ZIP DO CAR (SICAR)
# ============================================================================
def classificar_camada_car_por_nome(nome_shp):
    """Classifica o nome de um arquivo .shp do CAR em camada semântica padronizada."""
    nm = _norm_ascii(os.path.basename(str(nome_shp or "")))
    if any(k in nm for k in ("AREA_IMOVEL", "PERIMETRO", "IMOVEL")):
        return "PERIMETRO_CAR"
    if any(k in nm for k in ("RESERVA_LEGAL", "ARL", "RESERVA")):
        return "RESERVA_LEGAL"
    if any(k in nm for k in ("APP", "PRESERVACAO", "MARGEM", "TOPO_MORRO")):
        return "APP"
    if any(k in nm for k in ("CONSOLIDADA", "USO_CONSOLIDADO", "ANTROPIZADA")):
        return "AREA_CONSOLIDADA"
    if any(k in nm for k in ("VEGETACAO", "REMANESCENTE", "NATIVA")):
        return "VEGETACAO_NATIVA"
    if any(k in nm for k in ("HIDRO", "NASCENTE", "CORSO", "CURSO_DAGUA", "RIO")):
        return "HIDROGRAFIA"
    return "OUTRA_CAMADA"


def _ler_poligonos_shp_bytes(shp_bytes, zona_utm=23):
    """Extrai todos os polígonos de um arquivo .shp binário (puro Python struct)."""
    if len(shp_bytes) < 100:
        return []
    pos = 100
    poligonos = []
    while pos + 8 <= len(shp_bytes):
        _, content_len_words = struct.unpack(">ii", shp_bytes[pos:pos + 8])
        pos += 8
        content_bytes = content_len_words * 2
        if content_bytes <= 0 or pos + content_bytes > len(shp_bytes):
            break
        rec_data = shp_bytes[pos:pos + content_bytes]
        pos += content_bytes
        if len(rec_data) < 4:
            continue
        shape_type = struct.unpack("<i", rec_data[:4])[0]
        if shape_type in (5, 15, 25) and len(rec_data) >= 44:
            num_parts, num_points = struct.unpack("<ii", rec_data[36:44])
            if 44 + 4 * num_parts > len(rec_data):
                continue
            parts = list(struct.unpack(f"<{num_parts}i", rec_data[44:44 + 4 * num_parts]))
            pts_offset = 44 + 4 * num_parts
            raw_pts = []
            for i_pt in range(num_points):
                off = pts_offset + i_pt * 16
                if off + 16 > len(rec_data):
                    break
                x_v, y_v = struct.unpack("<dd", rec_data[off:off + 16])
                if abs(x_v) > 180.0 or abs(y_v) > 90.0:
                    lat_v, lon_v = utm_sirgas2000_para_latlon(x_v, y_v, zona=zona_utm, hemisferio_sul=True)
                else:
                    lat_v, lon_v = round(y_v, 7), round(x_v, 7)
                raw_pts.append([lat_v, lon_v])

            for p_i in range(num_parts):
                ini = parts[p_i]
                fim = parts[p_i + 1] if (p_i + 1 < num_parts) else len(raw_pts)
                anel = raw_pts[ini:fim]
                if len(anel) >= 3:
                    anel_clean = anel[:-1] if (len(anel) > 2 and anel[0] == anel[-1]) else anel
                    if len(anel_clean) >= 3:
                        poligonos.append(anel_clean)
    return poligonos


def importar_todas_camadas_car_zip(nome_arquivo, conteudo_bytes, zona_utm_padrao=23):
    """
    Lê TODOS os shapefiles (.shp) presentes em um arquivo .ZIP baixado do CAR/SICAR
    (inclusive .ZIPs aninhados que o portal público do CAR costuma gerar!).
    Retorna lista de camadas classificadas (PERIMETRO_CAR, APP, RESERVA_LEGAL, etc.).
    """
    camadas = []

    def _processar_zip_bytes(z_bytes, origem_label):
        with zipfile.ZipFile(io.BytesIO(z_bytes), "r") as zf:
            nomes = zf.namelist()
            # Detecta zona UTM se houver .prj
            zona_local = int(zona_utm_padrao)
            for nm in nomes:
                if nm.lower().endswith(".prj"):
                    prj_txt = zf.read(nm).decode("latin-1", errors="ignore").upper()
                    mz = re.search(r"ZONE[_\s]*(\d{2})S", prj_txt)
                    if mz:
                        zona_local = int(mz.group(1))
                        break

            for nm in nomes:
                nl = nm.lower()
                if nl.endswith(".zip"):
                    # O portal do CAR frequentemente empacota sub-zips (Area_do_Imovel.zip, APP.zip, etc.)
                    try:
                        _processar_zip_bytes(zf.read(nm), os.path.basename(nm))
                    except Exception:
                        pass
                elif nl.endswith(".shp"):
                    cls = classificar_camada_car_por_nome(nm)
                    if cls == "OUTRA_CAMADA":
                        cls_orig = classificar_camada_car_por_nome(origem_label)
                        if cls_orig != "OUTRA_CAMADA":
                            cls = cls_orig
                    est_c = ESTILO_CAMADAS_CAR.get(cls, ESTILO_CAMADAS_CAR["OUTRA_CAMADA"])
                    polys = _ler_poligonos_shp_bytes(zf.read(nm), zona_utm=zona_local)
                    for idx_p, pts in enumerate(polys, start=1):
                        a_ha, p_m, clat, clon = calcular_metricas_gleba_geo(pts, "Polígono")
                        rot_base = est_c["rotulo"]
                        nome_cam = rot_base if len(polys) == 1 else f"{rot_base} #{idx_p}"
                        camadas.append({
                            "camada_tipo": cls,
                            "nome": nome_cam,
                            "tipo": "Polígono",
                            "area_ha": a_ha,
                            "perimetro_m": p_m,
                            "centro_lat": clat,
                            "centro_lon": clon,
                            "vertices": len(pts),
                            "coordenadas": pts,
                            "cor": est_c["cor"],
                            "arquivo_origem": f"{origem_label} ({os.path.basename(nm)})",
                        })

    _processar_zip_bytes(conteudo_bytes, str(nome_arquivo or "CAR.zip"))

    # Ordena para garantir PERIMETRO_CAR primeiro
    ordem_cls = {
        "PERIMETRO_CAR": 0,
        "AREA_CONSOLIDADA": 1,
        "RESERVA_LEGAL": 2,
        "APP": 3,
        "VEGETACAO_NATIVA": 4,
        "HIDROGRAFIA": 5,
        "OUTRA_CAMADA": 6,
    }
    camadas.sort(key=lambda c: (ordem_cls.get(c["camada_tipo"], 9), -float(c.get("area_ha") or 0.0)))
    return camadas


# ============================================================================
# 3. VALIDADOR AUTOMÁTICO PARA BANCOS E SICOR (RES. CMN 5.193/2024)
# ============================================================================
def _orientacao(p, q, r):
    val = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if abs(val) < 1e-12:
        return 0
    return 1 if val > 0 else 2


def _no_segmento(p, q, r):
    return (
        min(p[0], r[0]) - 1e-12 <= q[0] <= max(p[0], r[0]) + 1e-12
        and min(p[1], r[1]) - 1e-12 <= q[1] <= max(p[1], r[1]) + 1e-12
    )


def _segmentos_se_cruzam(p1, q1, p2, q2):
    o1 = _orientacao(p1, q1, p2)
    o2 = _orientacao(p1, q1, q2)
    o3 = _orientacao(p2, q2, p1)
    o4 = _orientacao(p2, q2, q1)
    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _no_segmento(p1, p2, q1):
        return True
    if o2 == 0 and _no_segmento(p1, q2, q1):
        return True
    if o3 == 0 and _no_segmento(p2, p1, q2):
        return True
    if o4 == 0 and _no_segmento(p2, q1, q2):
        return True
    return False


def poligono_tem_auto_intersecao(coords):
    """Detecta cruzamento de arestas (bow-tie / laço) que causa rejeição no SICOR."""
    pts = list(coords or [])
    if len(pts) > 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    n = len(pts)
    if n < 4:
        return False
    # Limite de segurança para polígonos muito densos (> 400 vértices): simplifica passo
    if n > 400:
        passo = max(1, n // 200)
        pts = pts[::passo]
        n = len(pts)
    for i in range(n):
        a1 = pts[i]
        a2 = pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1 = pts[j]
            b2 = pts[(j + 1) % n]
            if _segmentos_se_cruzam(a1, a2, b1, b2):
                return True
    return False


def _dist_ponto_segmento_m(pt, a, b):
    """Distância aproximada em metros de um ponto (lat, lon) ao segmento AB."""
    lat0 = pt[0]
    m_lat = 111132.92
    m_lon = 111412.84 * math.cos(math.radians(lat0))
    px, py = (pt[1] - a[1]) * m_lon, (pt[0] - a[0]) * m_lat
    bx, by = (b[1] - a[1]) * m_lon, (b[0] - a[0]) * m_lat
    seg_len2 = bx * bx + by * by
    if seg_len2 < 1e-9:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * bx + py * by) / seg_len2))
    proj_x, proj_y = t * bx, t * by
    return math.hypot(px - proj_x, py - proj_y)


def ponto_dentro_poligono(pt, poligono, tolerancia_borda_m=15.0):
    """Ray-casting (lat, lon) com tolerância de borda em metros para precisão GPS/CAR."""
    poly = list(poligono or [])
    if len(poly) > 2 and poly[0] == poly[-1]:
        poly = poly[:-1]
    n = len(poly)
    if n < 3:
        return False

    y, x = float(pt[0]), float(pt[1])
    # Checa proximidade com a borda (evita falso negativo quando vértice toca exatamente o CAR)
    if tolerancia_borda_m > 0:
        for i in range(n):
            if _dist_ponto_segmento_m((y, x), poly[i], poly[(i + 1) % n]) <= tolerancia_borda_m:
                return True

    dentro = False
    j = n - 1
    for i in range(n):
        yi, xi = float(poly[i][0]), float(poly[i][1])
        yj, xj = float(poly[j][0]), float(poly[j][1])
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) + 1e-15) + xi):
            dentro = not dentro
        j = i
    return dentro


def limpar_vertices_duplicados_glebas(glebas):
    """Remove vértices consecutivos duplicados (< 0,3 m) e recalcula métricas de todas as glebas."""
    limpas = []
    removidos_total = 0
    for g in (glebas or []):
        g_novo = dict(g)
        coords = list(g.get("coordenadas") or [])
        tipo = g.get("tipo", "Polígono")
        if tipo == "Polígono" and len(coords) > 2 and coords[0] == coords[-1]:
            coords = coords[:-1]
        filtrados = []
        for pt in coords:
            if not filtrados:
                filtrados.append([round(float(pt[0]), 7), round(float(pt[1]), 7)])
            else:
                if _haversine_m(filtrados[-1][0], filtrados[-1][1], float(pt[0]), float(pt[1])) >= 0.3:
                    filtrados.append([round(float(pt[0]), 7), round(float(pt[1]), 7)])
                else:
                    removidos_total += 1
        if tipo == "Polígono" and len(filtrados) > 2 and _haversine_m(filtrados[0][0], filtrados[0][1], filtrados[-1][0], filtrados[-1][1]) < 0.3:
            filtrados.pop()
            removidos_total += 1
        a_ha, p_m, clat, clon = calcular_metricas_gleba_geo(filtrados, tipo)
        g_novo["coordenadas"] = filtrados
        g_novo["vertices"] = len(filtrados)
        g_novo["area_ha"] = a_ha
        g_novo["perimetro_m"] = p_m
        g_novo["centro_lat"] = clat
        g_novo["centro_lon"] = clon
        limpas.append(g_novo)
    return limpas, removidos_total


def estimar_area_cafe_por_producao(propriedades_lista):
    """
    Calcula a área estimada de café (ha) a partir dos lotes da Aba 2
    (Nº de Pés × Espaçamento entre linhas × Espaçamento entre plantas / 10.000).
    Retorna (area_estimada_ha, total_pes, detalhe_str).
    """
    area_est = 0.0
    pes_com_esp = 0
    total_pes_geral = 0

    for prop in (propriedades_lista or []):
        if not isinstance(prop, dict):
            continue
        lavs = prop.get("lavouras_cafe")
        if not isinstance(lavs, list) or not lavs:
            lavs = [{
                "num_pes": prop.get("num_pes"),
                "espacamento": prop.get("espacamento"),
            }]
        for lv in lavs:
            if not isinstance(lv, dict):
                continue
            try:
                np_v = int(float(lv.get("num_pes") or 0))
            except (TypeError, ValueError):
                np_v = 0
            if np_v <= 0:
                continue
            total_pes_geral += np_v
            esp_raw = str(lv.get("espacamento") or "").replace(",", ".")
            m_esp = re.search(r"(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)", esp_raw)
            if m_esp:
                d1 = float(m_esp.group(1))
                d2 = float(m_esp.group(2))
                # Converte centímetros para metros se alguém digitou ex.: 300 x 70
                if d1 > 15.0:
                    d1 /= 100.0
                if d2 > 15.0:
                    d2 /= 100.0
                if 0.2 <= d1 <= 10.0 and 0.2 <= d2 <= 10.0:
                    area_est += (np_v * d1 * d2) / 10000.0
                    pes_com_esp += np_v

    if pes_com_esp > 0 and area_est > 0:
        return round(area_est, 4), total_pes_geral, f"{pes_com_esp:,} pés com espaçamento informado ≈ {area_est:.2f} ha".replace(",", ".")
    return 0.0, total_pes_geral, ""


def validar_glebas_sicor(glebas, camadas_car=None, propriedades_lista=None):
    """
    Executa auditoria técnica completa (SICOR / BACEN / Res. CMN 5.193/2024):
      1. Topologia (auto-interseção, vértices duplicados, área > 0, limites Brasil).
      2. Contenção da gleba dentro do Perímetro do CAR (quando carregado).
      3. Alerta ambiental: sobreposição com APP ou Reserva Legal (quando carregadas).
      4. Cruzamento produtivo: Área demarcada vs. Pés de café & Espaçamento da Aba 2.
    """
    glebas = list(glebas or [])
    camadas_car = list(camadas_car or [])
    erros = []
    alertas = []
    aprovacoes = []
    tem_duplicados = False

    if not glebas:
        return {
            "status": "SEM_GLEBAS",
            "status_rotulo": "⚪ Nenhuma gleba demarcada",
            "erros": [],
            "alertas": [],
            "aprovacoes": [],
            "tem_duplicados": False,
            "area_demarcada_ha": 0.0,
            "area_cafe_estimada_ha": 0.0,
        }

    perimetros_car = [c for c in camadas_car if c.get("camada_tipo") == "PERIMETRO_CAR" and len(c.get("coordenadas") or []) >= 3]
    apps_car = [c for c in camadas_car if c.get("camada_tipo") == "APP" and len(c.get("coordenadas") or []) >= 3]
    rls_car = [c for c in camadas_car if c.get("camada_tipo") == "RESERVA_LEGAL" and len(c.get("coordenadas") or []) >= 3]

    area_total_ha = 0.0
    topologia_ok = True
    contida_car_ok = True
    ambiental_ok = True

    for idx_g, g in enumerate(glebas, start=1):
        nome_g = g.get("nome") or f"Gleba {idx_g}"
        tipo_g = g.get("tipo") or "Polígono"
        coords = list(g.get("coordenadas") or [])
        area_g = float(g.get("area_ha") or 0.0)
        area_total_ha += area_g

        # Limites geográficos do Brasil (Lat -34 a +6, Lon -74 a -32)
        fora_br = any(not (-34.5 <= float(p[0]) <= 6.0 and -74.5 <= float(p[1]) <= -32.0) for p in coords)
        if fora_br:
            erros.append(f"**{nome_g}:** Coordenadas fora do território brasileiro (verifique se Latitude e Longitude não estão invertidas).")
            topologia_ok = False

        if tipo_g == "Polígono":
            if len(coords) < 3 or area_g <= 0.0:
                erros.append(f"**{nome_g}:** Polígono inválido (menos de 3 vértices ou área igual a zero).")
                topologia_ok = False
                continue

            # Vértices consecutivos duplicados
            dups = 0
            for i in range(len(coords)):
                p_cur = coords[i]
                p_nxt = coords[(i + 1) % len(coords)]
                if _haversine_m(float(p_cur[0]), float(p_cur[1]), float(p_nxt[0]), float(p_nxt[1])) < 0.3:
                    dups += 1
            if dups > 0:
                tem_duplicados = True
                alertas.append(f"**{nome_g}:** Possui {dups} vértice(s) duplicado(s) consecutivamente (use o botão 'Limpar Vértices' antes de enviar ao SICOR).")

            # Auto-interseção de arestas
            if poligono_tem_auto_intersecao(coords):
                erros.append(f"**{nome_g}:** Polígono com **auto-interseção (linhas cruzadas)** — o SICOR/banco rejeita este arquivo. Redesenhe ou ajuste os vértices.")
                topologia_ok = False

            # Checagem se a gleba está contida no Perímetro do CAR (ignora se a própria gleba for o CAR inteiro)
            eh_proprio_car = "SICAR" in str(g.get("arquivo_origem") or "").upper() or "PERÍMETRO CAR" in str(nome_g).upper()
            if perimetros_car and not eh_proprio_car:
                amostra_pts = coords if len(coords) <= 60 else coords[::max(1, len(coords) // 60)]
                fora_car = 0
                for pt in amostra_pts:
                    if not any(ponto_dentro_poligono(pt, pc["coordenadas"], tolerancia_borda_m=18.0) for pc in perimetros_car):
                        fora_car += 1
                if fora_car > 0:
                    pct_fora = int(round((fora_car / len(amostra_pts)) * 100.0))
                    contida_car_ok = False
                    if pct_fora >= 25:
                        erros.append(f"**{nome_g}:** {pct_fora}% dos vértices extrapolam o **Perímetro do CAR** carregado — risco de bloqueio no SICOR.")
                    else:
                        alertas.append(f"**{nome_g}:** Pequena extrapolação de borda ({pct_fora}% dos vértices fora do Perímetro do CAR). Confira o alinhamento no mapa.")

            # Checagem ambiental (APP / Reserva Legal — Res. CMN 5.193/2024)
            if (apps_car or rls_car) and not eh_proprio_car:
                pts_check = list(coords[::max(1, len(coords) // 40)])
                if g.get("centro_lat") is not None and g.get("centro_lon") is not None:
                    pts_check.append([g["centro_lat"], g["centro_lon"]])
                toca_app = any(
                    ponto_dentro_poligono(pt, app_c["coordenadas"], tolerancia_borda_m=0.0)
                    for pt in pts_check for app_c in apps_car
                )
                toca_rl = any(
                    ponto_dentro_poligono(pt, rl_c["coordenadas"], tolerancia_borda_m=0.0)
                    for pt in pts_check for rl_c in rls_car
                )
                if toca_app:
                    ambiental_ok = False
                    erros.append(f"**{nome_g}:** Possível sobreposição com **APP (Área de Preservação Permanente)** do CAR — vedado pelo MCR / Res. CMN 5.193/2024.")
                if toca_rl:
                    ambiental_ok = False
                    erros.append(f"**{nome_g}:** Possível sobreposição com **Reserva Legal (RL)** do CAR — ajuste o polígono para excluir área protegida.")

    if topologia_ok:
        aprovacoes.append("Topologia SICOR válida (sem linhas cruzadas, coordenadas no Brasil e Datum SIRGAS 2000).")
    if perimetros_car and contida_car_ok:
        aprovacoes.append("Gleba(s) alinhada(s) dentro do Perímetro Oficial do CAR.")
    if (apps_car or rls_car) and ambiental_ok:
        aprovacoes.append("Nenhuma sobreposição detectada com camadas de APP ou Reserva Legal do CAR.")

    # Cruzamento produtivo com a Aba 2 (Nº de Pés × Espaçamento)
    area_cafe_est, tot_pes_a2, det_cafe = estimar_area_cafe_por_producao(propriedades_lista)
    if area_cafe_est > 0 and area_total_ha > 0:
        razao = area_total_ha / area_cafe_est
        if razao > 1.45 or razao < 0.55:
            alertas.append(
                f"**Cruzamento Produtivo (Aba 2 × Mapa):** Área demarcada (**{area_total_ha:.2f} ha**) difere da área estimada "
                f"pela lavoura de café ({det_cafe}). Confira se a gleba representa o imóvel inteiro ou apenas o talhão financiado.".replace(".", ",")
            )
        else:
            aprovacoes.append(f"Área demarcada ({area_total_ha:.2f} ha) compatível com a lavoura informada na Aba 2 ({det_cafe}).".replace(".", ","))

    if erros:
        st_code = "ERRO"
        st_rot = "🔴 Pendência Crítica SICOR"
    elif alertas:
        st_code = "ALERTA"
        st_rot = "🟡 Aprovado com Ressalvas"
    else:
        st_code = "OK"
        st_rot = "🟢 Aprovado p/ SICOR e Bancos"

    return {
        "status": st_code,
        "status_rotulo": st_rot,
        "erros": erros,
        "alertas": alertas,
        "aprovacoes": aprovacoes,
        "tem_duplicados": tem_duplicados,
        "area_demarcada_ha": round(area_total_ha, 4),
        "area_cafe_estimada_ha": area_cafe_est,
    }


# ============================================================================
# 4. EXPORTAÇÕES COMPLETAS (.KML, .KMZ, .GeoJSON, SHAPEFILE .ZIP, EXCEL UTM)
# ============================================================================
def _esc_xml(txt):
    return (
        str(txt or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def gerar_kml_completo(glebas, camadas_car=None, titulo_doc="Glebas Demarcadas — Regularize Assessoria Rural"):
    """Gera .KML estilizado contendo Glebas Financiadas e (opcionalmente) Camadas de Referência CAR."""
    def _placemark(g, style_id):
        coords = g.get("coordenadas") or []
        if not coords:
            return ""
        tipo = g.get("tipo", "Polígono")
        nome = _esc_xml(g.get("nome") or "Gleba")
        desc = _esc_xml(
            f"Área: {float(g.get('area_ha') or 0.0):.4f} ha | "
            f"Perímetro: {float(g.get('perimetro_m') or 0.0):.2f} m"
            + (f" | Obs: {g.get('observacao')}" if g.get("observacao") else "")
        )
        if tipo == "Polígono" and len(coords) >= 3:
            ring = list(coords)
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            c_str = " ".join(f"{p[1]},{p[0]},0" for p in ring)
            geom = f"<Polygon><tessellate>1</tessellate><outerBoundaryIs><LinearRing><coordinates>{c_str}</coordinates></LinearRing></outerBoundaryIs></Polygon>"
        elif tipo == "Linha" and len(coords) >= 2:
            c_str = " ".join(f"{p[1]},{p[0]},0" for p in coords)
            geom = f"<LineString><tessellate>1</tessellate><coordinates>{c_str}</coordinates></LineString>"
        else:
            p0 = coords[0]
            geom = f"<Point><coordinates>{p0[1]},{p0[0]},0</coordinates></Point>"
        return f"      <Placemark><name>{nome}</name><description>{desc}</description><styleUrl>#{style_id}</styleUrl>{geom}</Placemark>"

    pms_glebas = [x for x in (_placemark(g, "glebaFinanciada") for g in (glebas or [])) if x]
    pms_car = [x for x in (_placemark(c, "camadaCarRef") for c in (camadas_car or [])) if x]

    pasta_car = ""
    if pms_car:
        pasta_car = (
            "    <Folder>\n"
            "      <name>Camadas de Referência CAR</name>\n"
            + "\n".join(pms_car)
            + "\n    </Folder>\n"
        )

    kml_str = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>{_esc_xml(titulo_doc)}</name>
    <Style id="glebaFinanciada">
      <LineStyle><color>ff22c55e</color><width>3</width></LineStyle>
      <PolyStyle><color>66166534</color></PolyStyle>
    </Style>
    <Style id="camadaCarRef">
      <LineStyle><color>ffc78402</color><width>2</width></LineStyle>
      <PolyStyle><color>22f8bd38</color></PolyStyle>
    </Style>
    <Folder>
      <name>Glebas Financiadas / Demarcadas</name>
{chr(10).join(pms_glebas)}
    </Folder>
{pasta_car}  </Document>
</kml>
"""
    return kml_str.encode("utf-8")


def gerar_kmz_google_earth(glebas, camadas_car=None, titulo_doc="Glebas Demarcadas — Regularize Assessoria Rural"):
    """Empacota o KML completo em formato .KMZ compacto para Google Earth."""
    kml_bytes = gerar_kml_completo(glebas, camadas_car=camadas_car, titulo_doc=titulo_doc)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("doc.kml", kml_bytes)
    return buf.getvalue()


def gerar_geojson_glebas(glebas, camadas_car=None, numero_car="", cliente_nome=""):
    """Exporta Glebas (+ Camadas CAR se houver) em GeoJSON padrão RFC 7946 (SIRGAS 2000 / WGS84)."""
    features = []

    def _add_feat(item, papel):
        coords = list(item.get("coordenadas") or [])
        if not coords:
            return
        tipo = item.get("tipo", "Polígono")
        if tipo == "Polígono" and len(coords) >= 3:
            ring = [[float(p[1]), float(p[0])] for p in coords]
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            geom = {"type": "Polygon", "coordinates": [ring]}
        elif tipo == "Linha" and len(coords) >= 2:
            geom = {"type": "LineString", "coordinates": [[float(p[1]), float(p[0])] for p in coords]}
        else:
            geom = {"type": "Point", "coordinates": [float(coords[0][1]), float(coords[0][0])]}

        features.append({
            "type": "Feature",
            "properties": {
                "nome": item.get("nome", ""),
                "papel": papel,
                "camada_tipo": item.get("camada_tipo", papel),
                "geometria": tipo,
                "area_ha": round(float(item.get("area_ha") or 0.0), 4),
                "perimetro_m": round(float(item.get("perimetro_m") or 0.0), 2),
                "centro_lat": item.get("centro_lat"),
                "centro_lon": item.get("centro_lon"),
                "numero_car": numero_car,
                "produtor": cliente_nome,
                "datum": "SIRGAS 2000 (EPSG:4674)",
                "observacao": item.get("observacao", ""),
            },
            "geometry": geom,
        })

    for g in (glebas or []):
        _add_feat(g, "GLEBA_FINANCIADA")
    for c in (camadas_car or []):
        _add_feat(c, "REFERENCIA_CAR")

    fc = {
        "type": "FeatureCollection",
        "name": f"Regularize_Glebas_{re.sub(r'[^A-Za-z0-9_-]+', '_', cliente_nome or 'Proposta')}",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::4674"}},
        "features": features,
    }
    return json.dumps(fc, ensure_ascii=False, indent=2).encode("utf-8")


def _construir_dbf_bytes(registros):
    """Gera tabela dBASE III (.dbf) compatível com QGIS, ArcGIS e sistemas bancários."""
    campos = [
        ("ID", "N", 8, 0),
        ("NOME", "C", 60, 0),
        ("AREA_HA", "N", 14, 4),
        ("PERIM_M", "N", 14, 2),
        ("ORIGEM", "C", 40, 0),
    ]
    num_recs = len(registros)
    header_len = 32 + 32 * len(campos) + 1
    rec_len = 1 + sum(c[2] for c in campos)
    hoje = datetime.now()

    hdr = struct.pack(
        "<BBBBIHH20x",
        3,
        hoje.year - 1900,
        hoje.month,
        hoje.day,
        num_recs,
        header_len,
        rec_len,
    )
    field_descs = b""
    for nm, ftype, flen, fdec in campos:
        nm_b = nm.encode("ascii")[:11].ljust(11, b"\x00")
        field_descs += struct.pack("<11sc4xBB14x", nm_b, ftype.encode("ascii"), flen, fdec)
    field_descs += b"\r"

    body = bytearray()
    for r in registros:
        body.append(0x20)  # registro ativo
        id_s = str(int(r.get("id", 0))).rjust(8)[:8].encode("ascii")
        nome_s = _norm_ascii(r.get("nome", ""))[:60].ljust(60).encode("latin-1", errors="ignore")
        area_s = f"{float(r.get('area_ha') or 0.0):14.4f}"[:14].encode("ascii")
        perim_s = f"{float(r.get('perimetro_m') or 0.0):14.2f}"[:14].encode("ascii")
        orig_s = _norm_ascii(r.get("origem", ""))[:40].ljust(40).encode("latin-1", errors="ignore")
        body.extend(id_s + nome_s + area_s + perim_s + orig_s)
    body.append(0x1A)  # EOF dBASE
    return hdr + field_descs + bytes(body)


def gerar_shapefile_zip_sirgas2000(glebas, nome_base="glebas_regularize"):
    """
    Gera um pacote Shapefile completo (.ZIP contendo .shp, .shx, .dbf e .prj em
    SIRGAS 2000 / EPSG:4674) em puro Python — pronto para SICOR, Banco do Brasil, Sicoob e QGIS!
    """
    poligonos = [g for g in (glebas or []) if g.get("tipo", "Polígono") == "Polígono" and len(g.get("coordenadas") or []) >= 3]
    if not poligonos:
        raise ValueError("É necessário pelo menos 1 polígono fechado para exportar Shapefile (.shp).")

    shp_records = []
    shx_records = []
    dbf_rows = []
    all_xs, all_ys = [], []

    offset_words = 50  # Cabeçalho SHP = 100 bytes = 50 words (16-bit)

    for idx, g in enumerate(poligonos, start=1):
        pts = [[float(p[1]), float(p[0])] for p in g["coordenadas"]]  # (lon, lat)
        if pts[0] != pts[-1]:
            pts.append(pts[0])

        # Garante orientação horária (padrão ESRI para anel externo)
        area_signed = 0.0
        for i in range(len(pts) - 1):
            area_signed += (pts[i + 1][0] - pts[i][0]) * (pts[i + 1][1] + pts[i][1])
        if area_signed < 0:
            pts.reverse()

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
        all_xs.extend([xmin, xmax])
        all_ys.extend([ymin, ymax])

        rec_content = bytearray()
        rec_content.extend(struct.pack("<iddddii", 5, xmin, ymin, xmax, ymax, 1, len(pts)))
        rec_content.extend(struct.pack("<i", 0))  # parts[0] = 0
        for px, py in pts:
            rec_content.extend(struct.pack("<dd", px, py))

        content_words = len(rec_content) // 2
        rec_hdr = struct.pack(">ii", idx, content_words)
        shp_records.append(rec_hdr + bytes(rec_content))
        shx_records.append(struct.pack(">ii", offset_words, content_words))
        offset_words += 4 + content_words

        dbf_rows.append({
            "id": idx,
            "nome": g.get("nome") or f"Gleba {idx}",
            "area_ha": float(g.get("area_ha") or 0.0),
            "perimetro_m": float(g.get("perimetro_m") or 0.0),
            "origem": g.get("arquivo_origem") or "Regularize",
        })

    g_xmin, g_xmax = min(all_xs), max(all_xs)
    g_ymin, g_ymax = min(all_ys), max(all_ys)

    shp_len_words = offset_words
    shx_len_words = 50 + 4 * len(shx_records)

    def _make_hdr(file_len_words):
        return (
            struct.pack(">iiiiiii", 9994, 0, 0, 0, 0, 0, file_len_words)
            + struct.pack("<iidddddddd", 1000, 5, g_xmin, g_ymin, g_xmax, g_ymax, 0.0, 0.0, 0.0, 0.0)
        )

    shp_bytes = _make_hdr(shp_len_words) + b"".join(shp_records)
    shx_bytes = _make_hdr(shx_len_words) + b"".join(shx_records)
    dbf_bytes = _construir_dbf_bytes(dbf_rows)
    prj_bytes = SIRGAS2000_PRJ_WKT.encode("ascii")

    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", str(nome_base or "glebas")).strip("_")[:40] or "glebas"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{slug}.shp", shp_bytes)
        zf.writestr(f"{slug}.shx", shx_bytes)
        zf.writestr(f"{slug}.dbf", dbf_bytes)
        zf.writestr(f"{slug}.prj", prj_bytes)
    return buf.getvalue()


def gerar_excel_vertices_utm(glebas, dados_proposta=None):
    """
    Gera planilha Excel (.xlsx) profissional com 2 abas:
      - 'Resumo_Glebas': Área (ha), Alqueires MG/SP, Perímetro (m), Centroide Lat/Lon e UTM SIRGAS 2000;
      - 'Memorial_Vertices_UTM': Todos os vértices com Decimal, GMS, UTM Este (E), UTM Norte (N),
        Fuso SIRGAS 2000, Azimute e Distância (m).
    """
    wb = openpyxl.Workbook()
    ws_res = wb.active
    ws_res.title = "Resumo_Glebas"

    fill_hdr = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
    font_hdr = Font(bold=True, color="FFFFFF", size=10)
    font_bold = Font(bold=True, size=10)

    d = dados_proposta or {}
    ws_res.append(["REGULARIZE ASSESSORIA RURAL — PLANILHA DE GEORREFERENCIAMENTO (SIRGAS 2000)"])
    ws_res["A1"].font = Font(bold=True, size=12, color="166534")
    ws_res.append([
        f"Produtor: {d.get('cliente_nome') or ''}",
        f"Nº CAR: {d.get('numero_car') or ''}",
        f"Imóvel: {d.get('imovel_beneficiado_texto') or ''}",
    ])
    ws_res.append([])

    cab_res = [
        "#", "Gleba / Talhão", "Geometria", "Área (ha)", "Alqueires MG", "Alqueires SP",
        "Perímetro (m)", "Vértices", "Centro Lat", "Centro Lon", "Centro UTM Este (E)",
        "Centro UTM Norte (N)", "Fuso SIRGAS 2000", "Origem", "Observação",
    ]
    ws_res.append(cab_res)
    for col_i in range(1, len(cab_res) + 1):
        c = ws_res.cell(row=4, column=col_i)
        c.fill = fill_hdr
        c.font = font_hdr
        c.alignment = Alignment(horizontal="center", vertical="center")

    tot_ha = 0.0
    tot_perim = 0.0
    for idx_g, g in enumerate(glebas or [], start=1):
        a_ha = round(float(g.get("area_ha") or 0.0), 4)
        p_m = round(float(g.get("perimetro_m") or 0.0), 2)
        tot_ha += a_ha
        tot_perim += p_m
        clat = g.get("centro_lat")
        clon = g.get("centro_lon")
        e_c, n_c, f_c = latlon_para_utm_sirgas2000(clat, clon) if (clat is not None and clon is not None) else ("", "", "")
        ws_res.append([
            idx_g,
            g.get("nome") or f"Gleba {idx_g}",
            g.get("tipo") or "Polígono",
            a_ha,
            round(a_ha / 4.84, 4) if a_ha > 0 else 0.0,
            round(a_ha / 2.42, 4) if a_ha > 0 else 0.0,
            p_m,
            int(g.get("vertices") or len(g.get("coordenadas") or [])),
            clat,
            clon,
            e_c,
            n_c,
            f_c,
            g.get("arquivo_origem") or "",
            g.get("observacao") or "",
        ])

    ws_res.append([
        "", "TOTAL GERAL", "", round(tot_ha, 4), round(tot_ha / 4.84, 4), round(tot_ha / 2.42, 4),
        round(tot_perim, 2), "", "", "", "", "", "", "", "",
    ])
    for col_i in range(1, 8):
        ws_res.cell(row=ws_res.max_row, column=col_i).font = font_bold

    # Aba 2: Memorial completo de vértices
    ws_v = wb.create_sheet("Memorial_Vertices_UTM")
    cab_v = [
        "Gleba / Talhão", "Vértice", "Segmento", "Latitude (Decimal)", "Longitude (Decimal)",
        "Latitude (GMS)", "Longitude (GMS)", "UTM Este (E - m)", "UTM Norte (N - m)",
        "Fuso SIRGAS 2000", "Azimute", "Distância (m)",
    ]
    ws_v.append(cab_v)
    for col_i in range(1, len(cab_v) + 1):
        c = ws_v.cell(row=1, column=col_i)
        c.fill = fill_hdr
        c.font = font_hdr
        c.alignment = Alignment(horizontal="center", vertical="center")

    for idx_g, g in enumerate(glebas or [], start=1):
        coords = list(g.get("coordenadas") or [])
        tipo_g = g.get("tipo") or "Polígono"
        nome_g = g.get("nome") or f"Gleba {idx_g}"
        n_pts = len(coords)
        for iv, pt in enumerate(coords):
            lat_i, lon_i = float(pt[0]), float(pt[1])
            e_i, n_i, f_i = latlon_para_utm_sirgas2000(lat_i, lon_i)
            tem_prox = (iv + 1 < n_pts) or (tipo_g == "Polígono" and n_pts >= 3)
            if tem_prox:
                prox = coords[(iv + 1) % n_pts]
                dist_m, az_d = geo_dist_azimute(lat_i, lon_i, float(prox[0]), float(prox[1]))
                az_s = fmt_azimute(az_d)
                seg_s = f"V{iv + 1} -> V{((iv + 1) % n_pts) + 1}"
            else:
                dist_m, az_s, seg_s = "", "", f"V{iv + 1}"
            ws_v.append([
                nome_g, f"V{iv + 1}", seg_s, round(lat_i, 7), round(lon_i, 7),
                deg_para_gms(lat_i, True), deg_para_gms(lon_i, False),
                e_i, n_i, f_i, az_s, dist_m,
            ])

    for ws_cur in (ws_res, ws_v):
        for col_cells in ws_cur.columns:
            max_len = max((len(str(cell.value or "")) for cell in col_cells), default=10)
            ws_cur.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 3, 12), 42)

    out_buf = io.BytesIO()
    wb.save(out_buf)
    return out_buf.getvalue()


# ============================================================================
# 5. BUSCA RÁPIDA DE LOCALIZAÇÃO (MUNICÍPIO / COMUNIDADE / COORDENADA)
#    E EXTRAÇÃO DE GEOMETRIA DESENHADA NO FOLIUM
# ============================================================================
def resolver_centro_inicial_mapa(glebas, camadas_car=None, sede_ativa="", cidade_cliente=""):
    """Determina o melhor centro (lat, lon, zoom) inicial para abrir o mapa."""
    pts = []
    for g in (glebas or []):
        for p in (g.get("coordenadas") or []):
            pts.append((float(p[0]), float(p[1])))
    if not pts:
        for c in (camadas_car or []):
            for p in (c.get("coordenadas") or []):
                pts.append((float(p[0]), float(p[1])))
    if pts:
        lat_c = sum(p[0] for p in pts) / len(pts)
        lon_c = sum(p[1] for p in pts) / len(pts)
        return lat_c, lon_c, 15

    cid_n = _norm_ascii(cidade_cliente)
    if cid_n in COORDENADAS_SEDES_MG:
        lat_c, lon_c = COORDENADAS_SEDES_MG[cid_n]
        return lat_c, lon_c, 13

    if sede_ativa in COORDENADAS_SEDES_MG:
        lat_c, lon_c = COORDENADAS_SEDES_MG[sede_ativa]
        return lat_c, lon_c, 12

    return -20.6122, -42.1525, 12


def buscar_coordenada_local_online(consulta):
    """
    Busca (lat, lon, rotulo) a partir de:
      - Coordenada digitada diretamente (ex.: '-21.7878, -46.5619');
      - Tabela local rápida de cidades MG;
      - Geocodificação online Nominatim (OpenStreetMap).
    """
    q = str(consulta or "").strip()
    if not q:
        return None

    # 1. Coordenada direta 'lat, lon'
    m_coord = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d+(?:[.,]\d+)?)\s*", q)
    if m_coord:
        lat_v = float(m_coord.group(1).replace(",", "."))
        lon_v = float(m_coord.group(2).replace(",", "."))
        if -90.0 <= lat_v <= 90.0 and -180.0 <= lon_v <= 180.0:
            return lat_v, lon_v, f"Coordenada ({lat_v:.6f}, {lon_v:.6f})"

    # 2. Tabela local instantânea de cidades de MG
    q_norm = _norm_ascii(q.split("-")[0].split(",")[0])
    if q_norm in COORDENADAS_SEDES_MG:
        lat_c, lon_c = COORDENADAS_SEDES_MG[q_norm]
        return lat_c, lon_c, f"{q.strip()} (MG)"

    # 3. Nominatim OpenStreetMap (Brasil)
    q_full = q if ("BRASIL" in _norm_ascii(q) or "MG" in _norm_ascii(q)) else f"{q}, Minas Gerais, Brasil"
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
        "q": q_full,
        "format": "json",
        "limit": 1,
        "countrycodes": "br",
    })
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RegularizeAssessoriaRural/45.0 (contato@regularize.com.br)"},
        method="GET",
    )
    try:
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            arr = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(arr, list) and arr:
            item = arr[0]
            return float(item["lat"]), float(item["lon"]), str(item.get("display_name") or q)[:90]
    except Exception:
        pass
    return None


def extrair_geometria_desenho_folium(feature_geojson):
    """Converte o GeoJSON retornado por `streamlit-folium` (Draw) para (tipo, coords_lat_lon)."""
    if not isinstance(feature_geojson, dict):
        return None, []
    geom = feature_geojson.get("geometry") if "geometry" in feature_geojson else feature_geojson
    if not isinstance(geom, dict):
        return None, []
    gtype = str(geom.get("type") or "")
    coords = geom.get("coordinates") or []

    if gtype == "Polygon" and coords and isinstance(coords[0], list):
        pts = [[round(float(p[1]), 7), round(float(p[0]), 7)] for p in coords[0] if len(p) >= 2]
        if len(pts) > 2 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return ("Polígono", pts) if len(pts) >= 3 else (None, [])
    if gtype == "LineString" and coords:
        pts = [[round(float(p[1]), 7), round(float(p[0]), 7)] for p in coords if len(p) >= 2]
        return ("Linha", pts) if len(pts) >= 2 else (None, [])
    if gtype == "Point" and len(coords) >= 2:
        return "Ponto", [[round(float(coords[1]), 7), round(float(coords[0]), 7)]]
    return None, []


def montar_html_mapa_satelite_avancado(glebas, camadas_car=None, centro_lat=-20.6122, centro_lon=-42.1525, zoom=13):
    """
    Mapa interativo de satélite completo (fallback quando streamlit-folium ainda não estiver
    instalado): Google Satélite, Google Híbrido, Esri, OSM, camadas CAR coloridas, GPS,
    cálculo de área (ha e alqueires MG) e perímetro AO VIVO enquanto clica e botão Desfazer.
    """
    dados_glebas = json.dumps(glebas or [], ensure_ascii=False)
    dados_car = json.dumps(camadas_car or [], ensure_ascii=False)
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
      <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
      <style>
        html, body {{ margin: 0; padding: 0; font-family: Arial, sans-serif; }}
        #map {{ width: 100%; height: 420px; border-radius: 10px; border: 1px solid #CBD5E1; }}
        #painel-coords {{
          margin-top: 6px; padding: 8px 10px; background: #F8FAFC; border: 1px solid #CBD5E1;
          border-radius: 8px; font-size: 12px; color: #1E293B; display: flex; gap: 6px; align-items: center; flex-wrap: wrap;
        }}
        #badge-area {{
          background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;
          border-radius: 6px; padding: 4px 8px; font-weight: 700; font-size: 12px;
        }}
        #txt-pontos {{
          flex: 1; min-width: 200px; font-family: monospace; font-size: 11px; padding: 4px 6px;
          border: 1px solid #94A3B8; border-radius: 6px; background: #FFFFFF;
        }}
        .btn-m {{
          background: #166534; color: #FFFFFF; border: none; border-radius: 6px;
          padding: 5px 9px; font-size: 12px; cursor: pointer; font-weight: 600;
        }}
        .btn-m-sec {{
          background: #E2E8F0; color: #1E293B; border: none; border-radius: 6px;
          padding: 5px 9px; font-size: 12px; cursor: pointer; font-weight: 600;
        }}
      </style>
    </head>
    <body>
      <div id="map"></div>
      <div id="painel-coords">
        <span id="badge-area">📐 Área ao vivo: 0,0000 ha</span>
        <input id="txt-pontos" type="text" readonly placeholder="Clique no mapa para demarcar os cantos da gleba..." />
        <button class="btn-m" onclick="copiarPontos()">📋 Copiar</button>
        <button class="btn-m-sec" onclick="desfazerPonto()">↩️ Desfazer</button>
        <button class="btn-m-sec" onclick="limparRascunho()">🧹 Limpar</button>
        <button class="btn-m-sec" onclick="irMeuGPS()">📍 Meu GPS</button>
      </div>
      <script>
        const glebas = {dados_glebas};
        const camadasCar = {dados_car};
        const gHib = L.tileLayer('https://mt1.google.com/vt/lyrs=y&x={{x}}&y={{y}}&z={{z}}', {{ maxZoom: 20, attribution: 'Google Híbrido' }});
        const gSat = L.tileLayer('https://mt1.google.com/vt/lyrs=s&x={{x}}&y={{y}}&z={{z}}', {{ maxZoom: 20, attribution: 'Google Satélite' }});
        const esriSat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{ maxZoom: 19, attribution: 'Esri Satélite' }});
        const osm = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{ maxZoom: 19, attribution: 'OpenStreetMap' }});

        const map = L.map('map', {{ center: [{centro_lat}, {centro_lon}], zoom: {zoom}, layers: [gHib] }});
        L.control.layers({{ '🛰️ Google Híbrido': gHib, '🛰️ Google Satélite': gSat, '🌍 Esri Satélite': esriSat, '🗺️ Mapa Ruas': osm }}).addTo(map);

        const grupoTudo = L.featureGroup().addTo(map);

        camadasCar.forEach(function(c) {{
          const pts = c.coordenadas || [];
          if (pts.length < 3) return;
          const cor = c.cor || '#0284C7';
          const dash = c.camada_tipo === 'PERIMETRO_CAR' ? '8, 6' : '4, 4';
          const opac = c.camada_tipo === 'PERIMETRO_CAR' ? 0.08 : 0.22;
          L.polygon(pts, {{ color: cor, weight: 2.5, dashArray: dash, fillColor: cor, fillOpacity: opac }})
            .bindPopup('<b>' + (c.nome || 'Camada CAR') + '</b><br/>Área: ' + Number(c.area_ha || 0).toFixed(4) + ' ha')
            .addTo(grupoTudo);
        }});

        glebas.forEach(function(g, idx) {{
          const pts = g.coordenadas || [];
          if (!pts.length) return;
          const popup = '<b>' + (g.nome || ('Gleba ' + (idx + 1))) + '</b><br/>Área: <b>' + Number(g.area_ha || 0).toFixed(4) + ' ha</b><br/>Perímetro: ' + Number(g.perimetro_m || 0).toFixed(1) + ' m';
          if (g.tipo === 'Polígono' && pts.length >= 3) {{
            L.polygon(pts, {{ color: '#22C55E', weight: 3, fillColor: '#166534', fillOpacity: 0.35 }}).bindPopup(popup).addTo(grupoTudo);
          }} else if (g.tipo === 'Linha' && pts.length >= 2) {{
            L.polyline(pts, {{ color: '#FACC15', weight: 4 }}).bindPopup(popup).addTo(grupoTudo);
          }} else {{
            L.marker(pts[0]).bindPopup(popup).addTo(grupoTudo);
          }}
        }});

        if (grupoTudo.getLayers().length > 0) {{
          map.fitBounds(grupoTudo.getBounds(), {{ padding: [25, 25], maxZoom: 17 }});
        }}

        let rascunhoPts = [];
        const rascunhoGrupo = L.featureGroup().addTo(map);

        function calcAreaHa(pts) {{
          if (pts.length < 3) return 0;
          const lat0 = pts.reduce((a, p) => a + p[0], 0) / pts.length;
          const lon0 = pts.reduce((a, p) => a + p[1], 0) / pts.length;
          const mLat = 111132.92 - 559.82 * Math.cos(2 * lat0 * Math.PI / 180);
          const mLon = 111412.84 * Math.cos(lat0 * Math.PI / 180);
          const xy = pts.map(p => [(p[1] - lon0) * mLon, (p[0] - lat0) * mLat]);
          let s = 0;
          for (let i = 0; i < xy.length; i++) {{
            const j = (i + 1) % xy.length;
            s += xy[i][0] * xy[j][1] - xy[j][0] * xy[i][1];
          }}
          return Math.abs(s) / 20000.0;
        }}

        function atualizarRascunho() {{
          rascunhoGrupo.clearLayers();
          rascunhoPts.forEach(function(pt, i) {{
            const mk = L.circleMarker(pt, {{ radius: 5, color: '#EF4444', fillColor: '#FFFFFF', fillOpacity: 1, weight: 2 }})
              .bindTooltip('V' + (i + 1))
              .addTo(rascunhoGrupo);
          }});
          if (rascunhoPts.length >= 3) {{
            L.polygon(rascunhoPts, {{ color: '#EF4444', weight: 2.5, dashArray: '5,5', fillColor: '#EF4444', fillOpacity: 0.22 }}).addTo(rascunhoGrupo);
          }} else if (rascunhoPts.length === 2) {{
            L.polyline(rascunhoPts, {{ color: '#EF4444', weight: 2.5, dashArray: '5,5' }}).addTo(rascunhoGrupo);
          }}
          const ha = calcAreaHa(rascunhoPts);
          const alq = ha / 4.84;
          document.getElementById('badge-area').innerText = '📐 ' + ha.toFixed(4).replace('.', ',') + ' ha (' + alq.toFixed(2).replace('.', ',') + ' alq. MG)';
          document.getElementById('txt-pontos').value = rascunhoPts.map(p => p[0].toFixed(6) + ', ' + p[1].toFixed(6)).join(' ; ');
        }}

        map.on('click', function(e) {{
          rascunhoPts.push([e.latlng.lat, e.latlng.lng]);
          atualizarRascunho();
        }});
        function desfazerPonto() {{ rascunhoPts.pop(); atualizarRascunho(); }}
        function limparRascunho() {{ rascunhoPts = []; atualizarRascunho(); }}
        function irMeuGPS() {{
          if (navigator.geolocation) {{
            navigator.geolocation.getCurrentPosition(function(pos) {{
              map.setView([pos.coords.latitude, pos.coords.longitude], 16);
              L.circleMarker([pos.coords.latitude, pos.coords.longitude], {{ radius: 7, color: '#2563EB', fillColor: '#60A5FA', fillOpacity: 0.9 }}).bindPopup('📍 Sua localização atual').addTo(map);
            }});
          }}
        }}
        function copiarPontos() {{
          const el = document.getElementById('txt-pontos');
          if (!el.value) return;
          if (navigator.clipboard && navigator.clipboard.writeText) {{ navigator.clipboard.writeText(el.value); }}
          else {{ el.select(); document.execCommand('copy'); }}
        }}
      </script>
    </body>
    </html>
    """
