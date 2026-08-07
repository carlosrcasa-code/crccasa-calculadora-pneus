from __future__ import annotations

from pathlib import Path
import math
import re
import sys

import pandas as pd

BASE = Path(__file__).resolve().with_name("base_medidas.csv")
REQUIRED = {
    "id", "medida", "construcao", "tecnologia", "unidade_largura",
    "largura_original", "largura_mm", "serie_efetiva", "aro_pol", "de_mm",
    "circunferencia_mm", "fonte_diametro", "observacao", "qualidade_fonte"
}


def clean_number(token: str) -> str:
    value = float(token)
    if value.is_integer():
        return str(int(value))
    return f"{value:.8f}".rstrip("0").rstrip(".")


def norm(value: object) -> str:
    s = str(value or "").upper().strip()
    for old, new in {",": ".", "–": "-", "—": "-", "−": "-", "×": "X", "*": "X"}.items():
        s = s.replace(old, new)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?:-|/)?(?:TL|TT|TUBELESS|TUBETYPE)$", "", s)
    return re.sub(r"\d+(?:\.\d+)?", lambda m: clean_number(m.group(0)), s)


def parse(text: str) -> dict:
    key = norm(text)
    body = re.sub(r"^(IF|VF)", "", key)
    result = {"key": key, "width": None, "series": None, "rim": None, "de": None}
    m = re.fullmatch(r"(\d+(?:\.\d+)?)X(\d+(?:\.\d+)?)(R|-)(\d+(?:\.\d+)?)", body)
    if m:
        od, width, rim = float(m.group(1)), float(m.group(2)), float(m.group(4))
        result.update(width=width*25.4, rim=rim, de=od*25.4)
        return result
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?(R|-)(\d+(?:\.\d+)?)", body)
    if m:
        width_raw = float(m.group(1)); series = float(m.group(2)) if m.group(2) else None; rim = float(m.group(4))
        width = width_raw if width_raw >= 100 else width_raw*25.4
        de = rim*25.4 + 2*width*series/100 if series is not None else None
        result.update(width=width, series=series, rim=rim, de=de)
    return result


def fail(message: str, errors: list[str]) -> None:
    errors.append(message)
    print("[ERRO]", message)


def ok(message: str) -> None:
    print("[OK]", message)


def main() -> int:
    errors: list[str] = []
    if not BASE.exists():
        fail("base_medidas.csv não encontrado", errors)
        return 1
    d = pd.read_csv(BASE, encoding="utf-8-sig")
    missing = REQUIRED - set(d.columns)
    if missing:
        fail("Colunas ausentes: " + ", ".join(sorted(missing)), errors)
    else:
        ok("Todas as colunas obrigatórias estão presentes")

    for col in ["largura_mm", "aro_pol", "de_mm", "circunferencia_mm"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
        if d[col].isna().any():
            fail(f"Há {int(d[col].isna().sum())} valor(es) ausente(s) em {col}", errors)
    if not errors:
        ok("Campos dimensionais essenciais estão preenchidos")

    d["key"] = d["medida"].map(norm)
    duplicates = d[d["key"].duplicated(keep=False)]
    if not duplicates.empty:
        fail("Medidas duplicadas após normalização: " + ", ".join(duplicates["medida"].astype(str).tolist()), errors)
    else:
        ok("Nenhuma medida duplicada após normalização")

    circ_error = (d["circunferencia_mm"] - d["de_mm"]*math.pi).abs()
    if (circ_error > 0.1).any():
        fail(f"Há {int((circ_error>0.1).sum())} inconsistência(s) de circunferência", errors)
    else:
        ok("Circunferência consistente com π × DE")

    expected = {
        "9.00-16": ("Diagonal", "Diagonal standard", "pol", 16.0),
        "66x43.00R25": ("Radial", "Flutuação radial", "pol", 25.0),
        "73x44.00R32": ("Radial", "Flutuação radial", "pol", 32.0),
    }
    for measure, values in expected.items():
        row = d[d["medida"].eq(measure)]
        if len(row) != 1:
            fail(f"Medida crítica ausente ou repetida: {measure}", errors)
            continue
        r = row.iloc[0]
        actual = (r["construcao"], r["tecnologia"], r["unidade_largura"], float(r["aro_pol"]))
        if actual != values:
            fail(f"Dados críticos incorretos em {measure}: {actual}", errors)
        else:
            ok(f"Medida crítica validada: {measure}")

    normalization_cases = {
        "18,4-30": "18.4-30",
        "20.50R25": "20.5R25",
        "6.50/80R12 TL": "6.5/80R12",
        "66×43.00R25": "66X43R25",
        "IF 380/90R46": "IF380/90R46",
    }
    for entered, expected_key in normalization_cases.items():
        actual = norm(entered)
        if actual != expected_key:
            fail(f"Normalização falhou: {entered} -> {actual}, esperado {expected_key}", errors)
        else:
            ok(f"Normalização: {entered} -> {actual}")

    parsed = parse("6.5/80R12")
    if not (parsed["rim"] == 12 and parsed["series"] == 80 and abs(parsed["width"] - 165.1) < 0.01 and parsed["de"] is not None):
        fail("Interpretação de 6.5/80R12 falhou", errors)
    else:
        ok("Interpretação e cálculo nominal de 6.5/80R12")

    parsed = parse("20.5R25")
    if not (parsed["rim"] == 25 and abs(parsed["width"] - 520.7) < 0.01 and parsed["de"] is None):
        fail("Interpretação de 20.5R25 falhou", errors)
    else:
        ok("20.5R25 é interpretada sem inventar DE quando a série não está explícita")

    if errors:
        print(f"\nRESULTADO: REPROVADO ({len(errors)} erro(s))")
        return 1
    print(f"\nRESULTADO: APROVADO ({len(d)} registros auditados)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
