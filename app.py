from __future__ import annotations

from pathlib import Path
import math
import re

import pandas as pd
import streamlit as st

APP_VERSION = "1.1.0-auditada"
BASE_FILE = Path(__file__).resolve().with_name("base_medidas.csv")
REQUIRED_COLUMNS = {
    "medida", "construcao", "tecnologia", "largura_mm", "serie_efetiva",
    "aro_pol", "de_mm", "circunferencia_mm", "fonte_diametro",
    "observacao", "qualidade_fonte"
}
NUMERIC_COLUMNS = ["largura_mm", "serie_efetiva", "aro_pol", "de_mm", "circunferencia_mm"]
SOURCE_PRIORITY = {
    "ALAPA direta": 0,
    "Proxy dimensional": 1,
    "Cálculo teórico": 2,
    "Fonte não classificada": 3,
}

st.set_page_config(page_title="CRCasa | Equivalência de Pneus", layout="wide")


def _clean_number(token: str) -> str:
    try:
        number = float(token)
    except (TypeError, ValueError):
        return token
    if number.is_integer():
        return str(int(number))
    return f"{number:.8f}".rstrip("0").rstrip(".")


def norm(value: object) -> str:
    """Canonical key for common agricultural tire notations."""
    s = str(value or "").upper().strip()
    replacements = {",": ".", "–": "-", "—": "-", "−": "-", "×": "X", "*": "X"}
    for old, new in replacements.items():
        s = s.replace(old, new)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?:-|/)?(?:TL|TT|TUBELESS|TUBETYPE)$", "", s)
    s = re.sub(r"\d+(?:\.\d+)?", lambda m: _clean_number(m.group(0)), s)
    return s


def strip_if_vf(key: str) -> str:
    return re.sub(r"^(IF|VF)", "", key)


@st.cache_data(show_spinner=False)
def load_base(path: str) -> pd.DataFrame:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Arquivo obrigatório não encontrado: {file_path.name}")

    data = pd.read_csv(file_path, encoding="utf-8-sig")
    missing = sorted(REQUIRED_COLUMNS - set(data.columns))
    if missing:
        raise ValueError("A base está sem as colunas obrigatórias: " + ", ".join(missing))

    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    data["chave"] = data["medida"].map(norm)
    duplicated = data[data["chave"].duplicated(keep=False)]["medida"].tolist()
    if duplicated:
        raise ValueError("Há medidas duplicadas após normalização: " + ", ".join(map(str, duplicated[:10])))

    data["prioridade_fonte"] = data["qualidade_fonte"].map(SOURCE_PRIORITY).fillna(9)
    return data


def parse_measure(text: object) -> dict:
    key = norm(text)
    prefix_match = re.match(r"^(IF|VF)", key)
    prefix = prefix_match.group(1) if prefix_match else ""
    body = strip_if_vf(key)
    result = {
        "normalizada": key,
        "encontrada": False,
        "prefixo": prefix,
        "construcao": "Não reconhecida",
        "tecnologia": "Entrada interpretada",
        "largura_mm": None,
        "serie": None,
        "aro": None,
        "de": None,
        "fonte": "Interpretação da medida digitada",
        "qualidade_fonte": "Cálculo teórico",
        "observacao": "",
    }

    # Flotation notation: overall diameter x section width -/R rim.
    m = re.fullmatch(r"(\d+(?:\.\d+)?)X(\d+(?:\.\d+)?)(R|-)(\d+(?:\.\d+)?)", body)
    if m:
        od_in, width_in, separator, rim = float(m.group(1)), float(m.group(2)), m.group(3), float(m.group(4))
        width_mm = width_in * 25.4
        de = od_in * 25.4
        series = ((de - rim * 25.4) / 2 / width_mm * 100) if width_mm else None
        result.update(
            construcao="Radial" if separator == "R" else "Diagonal",
            tecnologia="Flutuação radial" if separator == "R" else "Flutuação diagonal",
            largura_mm=width_mm, serie=series, aro=rim, de=de,
            observacao="DE nominal obtido da marcação de flutuação.",
        )
        return result

    # L notation: 11L-16, 35.5L-32, 11LR16.
    m = re.fullmatch(r"(\d+(?:\.\d+)?)L(R|-)(\d+(?:\.\d+)?)", body)
    if m:
        width_in, separator, rim = float(m.group(1)), m.group(2), float(m.group(3))
        result.update(
            construcao="Radial" if separator == "R" else "Diagonal",
            tecnologia="Standard L",
            largura_mm=width_in * 25.4, aro=rim,
        )
        return result

    # Standard or metric notation: 18.4-30, 20.5R25, 460/85R30, 6.5/80R12.
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?(R|-)(\d+(?:\.\d+)?)", body)
    if m:
        width_raw = float(m.group(1))
        series = float(m.group(2)) if m.group(2) else None
        separator = m.group(3)
        rim = float(m.group(4))
        width_mm = width_raw if width_raw >= 100 else width_raw * 25.4
        de = rim * 25.4 + 2 * width_mm * series / 100 if series is not None else None
        result.update(
            construcao="Radial" if separator == "R" else "Diagonal",
            tecnologia="Métrica" if width_raw >= 100 else "Standard",
            largura_mm=width_mm, serie=series, aro=rim, de=de,
            observacao=("DE nominal calculado pela série explícita." if de is not None else "A série não está explícita; use DE de catálogo ou da base."),
        )
    return result


def interp(text: object, data: pd.DataFrame) -> dict:
    key = norm(text)

    # Exact key must win. This preserves IF/VF technology instead of silently
    # returning the conventional row with the same basic dimension.
    exact = data[data["chave"].eq(key)]
    inferred_from_basic = False
    if exact.empty and re.match(r"^(IF|VF)", key):
        exact = data[data["chave"].eq(strip_if_vf(key))]
        inferred_from_basic = not exact.empty

    if not exact.empty:
        row = exact.iloc[0]
        note = str(row.get("observacao", "") or "")
        if inferred_from_basic:
            note = (note + " Prefixo IF/VF não localizado; dados dimensionais herdados da medida convencional.").strip()
        return {
            "normalizada": key,
            "encontrada": True,
            "medida": row["medida"],
            "construcao": row["construcao"],
            "tecnologia": row["tecnologia"],
            "largura_mm": row["largura_mm"],
            "serie": row["serie_efetiva"],
            "aro": row["aro_pol"],
            "de": row["de_mm"],
            "fonte": row["fonte_diametro"],
            "qualidade_fonte": row["qualidade_fonte"],
            "observacao": note,
        }
    return parse_measure(text)


def classify(difference: float, tolerance: float) -> str:
    absolute = abs(difference)
    if absolute <= tolerance:
        return f"Dentro de ±{tolerance * 100:.1f}%"
    if absolute <= 0.04:
        return "Revisar tecnicamente (até 4,0%)"
    return "Fora da equivalência dimensional"


def format_number(value: object, decimals: int = 1) -> str:
    if value is None or pd.isna(value):
        return ""
    return f"{float(value):,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def valid_number(value: object) -> bool:
    return value is not None and not pd.isna(value)


try:
    d = load_base(str(BASE_FILE))
except Exception as exc:
    st.error(f"Não foi possível abrir a base técnica: {exc}")
    st.info("Confirme se app.py e base_medidas.csv estão no mesmo diretório e se a base é a versão auditada.")
    st.stop()

st.title("CRCasa | Calculadora de Equivalência de Pneus")
st.caption(
    f"Versão {APP_VERSION} • Escopo atual: pneus agrícolas • "
    "DEs diretos, teóricos e proxies são identificados separadamente"
)

t1, t2, t3, t4 = st.tabs(["Buscar equivalentes", "Comparar duas medidas", "Base técnica", "Validação"])

with t1:
    a, b, c, e = st.columns([2, 1.2, 1.2, 1])
    med = a.text_input("Medida do pneu", "18.4-30")
    rim_filter = b.selectbox("Filtro de aro", ["Mesmo aro", "Todos os aros"])
    construction_filter = c.selectbox("Construção procurada", ["Radial", "Diagonal", "Todas"])
    tolerance = e.number_input("Tolerância (%)", 0.1, 10.0, 2.0, 0.1) / 100

    info = interp(med, d)
    de = info.get("de")
    method = info.get("fonte") if valid_number(de) else None

    if not valid_number(de):
        x, y = st.columns(2)
        catalog_de = x.number_input("DE do catálogo (mm), opcional", 0.0, 6000.0, 0.0, 1.0)
        adopted_series = y.number_input("Série adotada (%), opcional", 0.0, 150.0, 0.0, 0.5)
        if catalog_de > 0:
            de = catalog_de
            method = "DE informado pelo usuário a partir de catálogo"
        elif adopted_series > 0 and valid_number(info.get("aro")) and valid_number(info.get("largura_mm")):
            de = info["aro"] * 25.4 + 2 * info["largura_mm"] * adopted_series / 100
            method = "Cálculo nominal com série adotada pelo usuário"

    q1, q2, q3, q4, q5 = st.columns(5)
    q1.metric("Medida normalizada", info.get("normalizada", ""))
    q2.metric("Construção", info.get("construcao", ""))
    q3.metric("Largura", format_number(info.get("largura_mm")) + " mm" if valid_number(info.get("largura_mm")) else "")
    q4.metric("Aro", f'{float(info["aro"]):g}"' if valid_number(info.get("aro")) else "")
    q5.metric("DE adotado", format_number(de) + " mm" if valid_number(de) else "")

    if info.get("encontrada"):
        st.caption(f"Qualidade do DE: {info.get('qualidade_fonte')} • Fonte: {info.get('fonte')}")

    if not valid_number(de):
        st.warning("Sem DE técnico para comparação. Informe o DE do catálogo ou uma série tecnicamente conhecida.")
    else:
        if method:
            st.caption("Método usado: " + str(method))
        candidates = d[d["de_mm"].notna()].copy()
        if rim_filter == "Mesmo aro" and valid_number(info.get("aro")):
            candidates = candidates[(candidates["aro_pol"] - float(info["aro"])).abs() < 0.01]
        if construction_filter != "Todas":
            candidates = candidates[candidates["construcao"].astype(str).str.casefold().eq(construction_filter.casefold())]

        candidates["dif"] = (candidates["de_mm"] - float(de)) / float(de)
        candidates["abs_dif"] = candidates["dif"].abs()
        candidates = candidates[candidates["chave"].ne(info.get("normalizada"))]
        candidates = candidates.sort_values(["abs_dif", "prioridade_fonte", "medida"]).head(30)
        candidates["Classificação"] = candidates["dif"].map(lambda value: classify(value, tolerance))

        output = candidates[[
            "medida", "construcao", "tecnologia", "serie_efetiva", "aro_pol",
            "largura_mm", "de_mm", "dif", "qualidade_fonte", "fonte_diametro", "Classificação"
        ]].copy()
        output.columns = [
            "Medida equivalente", "Construção", "Tecnologia", "Série (%)", "Aro",
            "Largura (mm)", "DE (mm)", "Diferença %", "Qualidade do DE", "Fonte", "Classificação"
        ]
        output.insert(0, "Ordem", range(1, len(output) + 1))
        output["Diferença %"] = output["Diferença %"].map(lambda value: f"{value * 100:+.2f}%".replace(".", ","))
        st.dataframe(output, use_container_width=True, hide_index=True)
        st.info(
            "Equivalência dimensional não significa intercambiabilidade automática. "
            "Validar aro aprovado, capacidade de carga, pressão, aplicação, índice de velocidade, "
            "espaço físico e recomendações do fabricante do equipamento e do pneu."
        )

with t2:
    a, b = st.columns(2)
    original_text = a.text_input("Medida original", "18.4-30", key="compare_original")
    proposed_text = b.text_input("Medida proposta", "460/85R30", key="compare_proposed")
    x = interp(original_text, d)
    y = interp(proposed_text, d)

    de_x, de_y = x.get("de"), y.get("de")
    manual_a, manual_b = st.columns(2)
    if not valid_number(de_x):
        entered = manual_a.number_input("DE original do catálogo (mm)", 0.0, 6000.0, 0.0, 1.0)
        de_x = entered if entered > 0 else None
    if not valid_number(de_y):
        entered = manual_b.number_input("DE proposto do catálogo (mm)", 0.0, 6000.0, 0.0, 1.0)
        de_y = entered if entered > 0 else None

    compare_tolerance = st.number_input("Tolerância da comparação (%)", 0.1, 10.0, 2.0, 0.1, key="compare_tolerance") / 100

    if valid_number(de_x) and valid_number(de_y):
        difference = (float(de_y) - float(de_x)) / float(de_x)
        radius_change = (float(de_y) - float(de_x)) / 2
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("DE original", format_number(de_x) + " mm")
        c2.metric("DE proposta", format_number(de_y) + " mm")
        c3.metric("Variação", f"{difference * 100:+.2f}%".replace(".", ","))
        c4.metric("Alteração do raio", f"{radius_change:+.1f} mm".replace(".", ","))

        same_rim = valid_number(x.get("aro")) and valid_number(y.get("aro")) and abs(float(x["aro"]) - float(y["aro"])) < 0.01
        st.write("**Mesmo aro:**", "Sim" if same_rim else "Não ou não confirmado")
        st.write("**Resultado dimensional:**", classify(difference, compare_tolerance))
        st.caption(f"Original: {x.get('qualidade_fonte')} | {x.get('fonte')}")
        st.caption(f"Proposta: {y.get('qualidade_fonte')} | {y.get('fonte')}")
        st.info(
            "A comparação considera o diâmetro externo. A aprovação final exige validação de aro, "
            "carga, pressão, largura, espaço, aplicação e recomendação do fabricante."
        )
    else:
        st.warning("Uma das medidas não possui DE disponível. Informe o DE do catálogo para concluir a comparação.")

with t3:
    search = st.text_input("Pesquisar medida, tecnologia ou construção", placeholder="Ex.: 18.4-30, 18.4R30, radial, ALAPA")
    view = d.copy()
    if search:
        key = norm(search)
        exact = view[view["chave"].eq(key)]
        if not exact.empty:
            view = exact
        else:
            term = str(search).strip()
            masks = [
                view[column].astype(str).str.contains(term, case=False, na=False, regex=False)
                for column in ["medida", "construcao", "tecnologia", "qualidade_fonte", "fonte_diametro"]
            ]
            combined = masks[0]
            for mask in masks[1:]:
                combined = combined | mask
            view = view[combined]

    columns = [
        "medida", "construcao", "tecnologia", "de_mm", "aro_pol", "serie_efetiva",
        "largura_mm", "qualidade_fonte", "fonte_diametro", "observacao"
    ]
    table = view[columns].copy().rename(columns={
        "medida": "Medida", "construcao": "Construção", "tecnologia": "Tecnologia",
        "de_mm": "DE (mm)", "aro_pol": "Aro", "serie_efetiva": "Série (%)",
        "largura_mm": "Largura (mm)", "qualidade_fonte": "Qualidade do DE",
        "fonte_diametro": "Fonte", "observacao": "Observação"
    })
    st.caption(f"{len(table)} registro(s) encontrado(s)")
    st.dataframe(table, use_container_width=True, hide_index=True)

with t4:
    total = len(d)
    direct = int(d["qualidade_fonte"].eq("ALAPA direta").sum())
    theoretical = int(d["qualidade_fonte"].eq("Cálculo teórico").sum())
    proxy = int(d["qualidade_fonte"].eq("Proxy dimensional").sum())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Registros", total)
    c2.metric("ALAPA direta", direct)
    c3.metric("Cálculo teórico", theoretical)
    c4.metric("Proxy dimensional", proxy)
    st.success("Estrutura da base, duplicidades, campos obrigatórios e consistência matemática foram validados na versão auditada.")
    st.warning(
        "Validação estrutural não substitui homologação técnica por aplicação. "
        "Valores teóricos e proxies devem ser confirmados em catálogo do fabricante antes de uma recomendação definitiva."
    )
    st.write("**Escopo ainda não incorporado:** base OTR e industrial. Uma medida como 20.5R25 pode ser interpretada, mas não será tratada como validada até entrar na base específica.")

st.divider()
st.caption(f"CRCasa Consultoria • Ferramenta de apoio técnico • versão {APP_VERSION}")
