"""
Kennzahlen gemäß Projektantrag:
  Auslastung       = Summe geplante Stunden / vertragliche Wochenstunden
  Open-Shift-Ratio = Zeilen ohne Mitarbeiter-ID / alle Zeilen (Besetzungsgrad = 1 - Ratio)
  9/18-Radar       = Resttage bis Equal Pay bzw. Höchstüberlassungsende (Ampel)
  Plan vs. Vertrag = |geplante – vertragliche Wochenstunden| (Hinweis > 2 h oder > 5 %)
  Schichtmix       = Verteilung Früh/Spät/Nacht je Standort
"""

import pandas as pd

from . import config, fristen


def _gueltig(e):
    """Basis für Kennzahlen: Dubletten werden nicht doppelt gezählt."""
    return e[~e["dq_r02"]]


def auslastung_je_ma_woche(e):
    b = _gueltig(e)
    b = b[~b["open_shift"] & b["wochenstunden_vertrag"].notna()].copy()
    b["woche"] = pd.to_datetime(b["datum"]).dt.to_period("W-SUN").dt.start_time
    g = b.groupby(["mitarbeiter_id", "standort", "woche"], dropna=True).agg(
        schichten=("einsatz_id", "count"), wochenstunden_vertrag=("wochenstunden_vertrag", "max")).reset_index()
    g["geplante_stunden"] = g["schichten"] * config.STUNDEN_JE_SCHICHT
    g["auslastung"] = g["geplante_stunden"] / g["wochenstunden_vertrag"]
    g["monat"] = g["woche"].dt.strftime("%Y-%m")
    return g


def auslastung_je_standort_monat(e):
    g = auslastung_je_ma_woche(e)
    return g.groupby(["standort", "monat"]).agg(
        auslastung=("auslastung", "mean"), mitarbeitende=("mitarbeiter_id", "nunique")).reset_index()


def open_shift_ratio(e, nach=("standort", "monat")):
    b = _gueltig(e)
    g = b.groupby(list(nach)).agg(zeilen=("einsatz_id", "count"), offene=("open_shift", "sum")).reset_index()
    g["open_shift_ratio"] = g["offene"] / g["zeilen"]
    g["besetzungsgrad"] = 1 - g["open_shift_ratio"]
    return g


def schichtmix(e):
    b = _gueltig(e)
    b = b[~b["open_shift"]]
    g = b.groupby(["standort", "schicht"]).size().rename("einsaetze").reset_index()
    g["anteil"] = g["einsaetze"] / g.groupby("standort")["einsaetze"].transform("sum")
    return g


def fristen_radar(ketten, vertraege_geprueft, stichtag=config.STICHTAG):
    """Je Mitarbeiter:in mit aktiver Überlassung: Resttage und Ampel für 9/18 Monate."""
    k = fristen.kette_zum_stichtag(ketten, stichtag)
    k = k[k["aktiv"]].copy()
    k["resttage_equal_pay"] = [(d - stichtag).days for d in k["equal_pay_ab"]]
    k["resttage_hoechstueberlassung"] = [(d - stichtag).days for d in k["max_ueberlassungsende"]]
    k["ampel_equal_pay"] = k["resttage_equal_pay"].map(fristen.ampel)
    k["ampel_hoechstueberlassung"] = k["resttage_hoechstueberlassung"].map(fristen.ampel)
    # Vergleich mit dem Wert der Quelle (aktueller Vertrag)
    aktuell = vertraege_geprueft[(vertraege_geprueft["vertragsbeginn"] <= stichtag)
                                 & (vertraege_geprueft["vertragsende"] >= stichtag)]
    aktuell = aktuell[["mitarbeiter_id", "vertrags_id", "vertragsende", "quelle_equal_pay_ab",
                       "quelle_max_ueberlassungsende"]]
    r = k.merge(aktuell, on="mitarbeiter_id", how="left")
    r["abweichung_quelle_tage"] = [
        (q - b).days if pd.notna(q) else None for q, b in zip(r["quelle_equal_pay_ab"], r["equal_pay_ab"])]
    return r.sort_values("resttage_hoechstueberlassung").reset_index(drop=True)


def plan_vs_vertrag_je_ma(e):
    b = _gueltig(e)
    b = b[~b["open_shift"] & b["stunden_differenz"].notna()]
    g = b.groupby("mitarbeiter_id").agg(
        max_abweichung=("stunden_differenz", lambda s: s.abs().max()),
        betroffene_einsaetze=("dq_r06", "sum"),
        wochenstunden_vertrag=("wochenstunden_vertrag", "max")).reset_index()
    return g[g["max_abweichung"] > 0].sort_values("max_abweichung", ascending=False)
