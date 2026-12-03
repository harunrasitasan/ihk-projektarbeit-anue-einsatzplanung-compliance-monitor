"""Transform: Standardisierung, Typisierung, Harmonisierung und Zusammenführung."""

import logging
import re

import pandas as pd

from . import config

log = logging.getLogger(__name__)

_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})


def spaltenname(name):
    """'Wochentl. Arbeitszeit' -> 'wochentl_arbeitszeit', 'Vertrags-ID' -> 'vertrags_id'."""
    name = str(name).strip().translate(_UMLAUTE).lower()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    return name.strip("_")


def bereinige_spalten(df):
    df = df.copy()
    df.columns = [spaltenname(c) for c in df.columns]
    return df


def markiere_excel_fehler(df, spalten):
    """Setzt technische Excel-Fehlerwerte (#WERT! ...) auf NA und markiert die Zeile."""
    df = df.copy()
    maske = df[spalten].isin(config.EXCEL_FEHLERWERTE)
    df["excel_fehler"] = maske.any(axis=1)
    df[spalten] = df[spalten].mask(maske)
    if df["excel_fehler"].any():
        log.info("Excel-Fehlerwerte -> NA: %d Zeilen", int(df["excel_fehler"].sum()))
    return df


def als_datum(serie):
    """Robustes Datums-Parsing für gemischte Excel-Werte (Datum oder Text 'TT.MM.JJJJ')."""
    return pd.to_datetime(serie, dayfirst=True, errors="coerce", format="mixed").dt.date


def bereinige_text(df, spalten):
    df = df.copy()
    for s in spalten:
        df[s] = df[s].astype("string").str.strip().replace({"": pd.NA})
    return df


def harmonisiere_schicht(serie):
    norm = serie.astype("string").str.strip().str.lower()
    ergebnis = norm.map(config.SCHICHT_MAPPING)
    unbekannt = norm.notna() & ergebnis.isna()
    if unbekannt.any():
        log.warning("Unbekannte Schichtbezeichnungen: %s", sorted(norm[unbekannt].unique()))
    return ergebnis.fillna(serie)


def transformiere_br(br):
    br = bereinige_spalten(br)
    br = br.rename(columns={
        "wochentl_arbeitszeit": "wochenstunden_plan",
        "9_monate": "quelle_9_monate",
        "18_monate": "quelle_18_monate",
    })
    br = markiere_excel_fehler(br, ["einsatz_seit", "quelle_9_monate", "quelle_18_monate"])
    br = bereinige_text(br, ["schicht", "standort", "mitarbeiter_id", "vorname", "vertrags_id", "taetigkeit"])
    for s in ["datum", "einsatz_seit", "quelle_9_monate", "quelle_18_monate"]:
        br[s] = als_datum(br[s])
    br["schicht_original"] = br["schicht"]
    br["schicht"] = harmonisiere_schicht(br["schicht"])
    br["wochenstunden_plan"] = pd.to_numeric(br["wochenstunden_plan"], errors="coerce")
    br["open_shift"] = br["mitarbeiter_id"].isna()
    br.insert(0, "einsatz_id", range(1, len(br) + 1))
    return br


def transformiere_vertraege(v):
    v = bereinige_spalten(v).rename(columns={
        "equal_pay_ab": "quelle_equal_pay_ab",
        "max_ueberlassungsende": "quelle_max_ueberlassungsende",
    })
    v = markiere_excel_fehler(v, ["quelle_equal_pay_ab", "quelle_max_ueberlassungsende"])
    v = bereinige_text(v, ["vertrags_id", "kunde", "standort", "rolle"])
    for s in ["vertragsbeginn", "vertragsende", "quelle_equal_pay_ab", "quelle_max_ueberlassungsende"]:
        v[s] = als_datum(v[s])
    v["wochenstunden_vertrag"] = pd.to_numeric(v["wochenstunden_vertrag"], errors="coerce")
    return v


def transformiere_konkretisierungen(k):
    k = bereinige_text(bereinige_spalten(k), ["konkretisierungs_id", "vertrags_id", "mitarbeiter_id", "rolle", "standort"])
    for s in ["einsatz_beginn", "einsatz_ende"]:
        k[s] = als_datum(k[s])
    k["wochenstunden"] = pd.to_numeric(k["wochenstunden"], errors="coerce")
    return k


def _intervall_join(links, rechts, schluessel, datum, von, bis, praefix_spalten):
    """Left Join über Schlüssel + Datumsintervall (je linker Zeile höchstens ein Treffer)."""
    m = links[["einsatz_id", schluessel, datum]].dropna().merge(rechts, on=schluessel, how="inner")
    m = m[(m[datum] >= m[von]) & (m[datum] <= m[bis])]
    m = m.sort_values(von).drop_duplicates("einsatz_id", keep="last")
    return links.merge(m[["einsatz_id"] + praefix_spalten], on="einsatz_id", how="left")


def konsolidiere(br, vertraege, konk, ketten):
    """Erzeugt die konsolidierte Zieltabelle: eine Zeile je geplantem Einsatz (BR-Zeile)."""
    e = br.copy()

    # 1) Konkretisierung über Mitarbeiter-ID + Einsatzdatum
    k = konk.rename(columns={"vertrags_id": "vertrags_id_konk", "rolle": "rolle_konk",
                             "standort": "standort_konk", "wochenstunden": "wochenstunden_konk"})
    e = _intervall_join(e, k, "mitarbeiter_id", "datum", "einsatz_beginn", "einsatz_ende",
                        ["konkretisierungs_id", "vertrags_id_konk", "rolle_konk", "einsatz_beginn", "einsatz_ende"])

    # 2) Vertrag: maßgeblich ist die Konkretisierung, sonst die Vertrags-ID der BR-Liste
    e["vertrags_id_wirksam"] = e["vertrags_id_konk"].fillna(e["vertrags_id"])
    vv = vertraege[["vertrags_id", "rolle", "wochenstunden_vertrag", "vertragsbeginn", "vertragsende"]]
    e = e.merge(vv.rename(columns={"vertrags_id": "vertrags_id_wirksam"}), on="vertrags_id_wirksam", how="left")

    # 3) Vertrag laut BR-Liste (für Referenz- und Laufzeitprüfung)
    vb = vertraege[["vertrags_id", "vertragsbeginn", "vertragsende"]].rename(columns={
        "vertragsbeginn": "br_vertragsbeginn", "vertragsende": "br_vertragsende"})
    e = e.merge(vb, on="vertrags_id", how="left")
    e["br_vertrag_bekannt"] = e["vertrags_id"].isin(vertraege["vertrags_id"])

    # 4) AÜG-Fristen der zum Einsatzdatum gültigen Überlassungskette
    kk = ketten[["mitarbeiter_id", "kettenbeginn", "kettenende", "fristbeginn_fiktiv",
                 "equal_pay_ab", "max_ueberlassungsende"]]
    e = _intervall_join(e, kk, "mitarbeiter_id", "datum", "kettenbeginn", "kettenende",
                        ["kettenbeginn", "fristbeginn_fiktiv", "equal_pay_ab", "max_ueberlassungsende"])

    e["stunden_differenz"] = e["wochenstunden_plan"] - e["wochenstunden_vertrag"]
    e["monat"] = pd.to_datetime(e["datum"]).dt.strftime("%Y-%m")
    e["kw"] = pd.to_datetime(e["datum"]).dt.isocalendar().week.astype("Int64")
    e = e.sort_values("einsatz_id").reset_index(drop=True)
    log.info("Zieltabelle: %d Zeilen, davon %d offene Schichten", len(e), int(e["open_shift"].sum()))
    return e
