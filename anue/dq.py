"""
Datenqualitäts-Engine: Regelkatalog, Prüfung, Quoten und priorisierter Fehlergrund.

Jede Regel ist einer DQ-Dimension zugeordnet (Vollständigkeit, Eindeutigkeit,
Gültigkeit, Konsistenz) und setzt ein boolesches Flag je Datensatz. Offene
Schichten (open_shift) sind ein fachlicher Zustand, kein Datenfehler, und werden
von den personenbezogenen Regeln ausgenommen.
"""

from datetime import date

import pandas as pd

from . import config, fristen

DUBLETTEN_SCHLUESSEL = ["datum", "schicht", "standort", "mitarbeiter_id", "vertrags_id",
                        "wochenstunden_plan", "einsatz_seit"]


def _besetzt(e):
    return ~e["open_shift"]


def r01_pflichtfeld(e):
    return e[["datum", "schicht", "standort"]].isna().any(axis=1)


def r02_dublette(e):
    return _besetzt(e) & e.duplicated(subset=DUBLETTEN_SCHLUESSEL, keep="first")


def r03_vertrag_unbekannt(e):
    return _besetzt(e) & e["vertrags_id"].notna() & ~e["br_vertrag_bekannt"]


def r04_ausserhalb_vertrag(e):
    pruefbar = _besetzt(e) & e["br_vertrag_bekannt"]
    ausserhalb = [
        bool(p) and (d < b or d > en)
        for p, d, b, en in zip(pruefbar, e["datum"], e["br_vertragsbeginn"], e["br_vertragsende"])
    ]
    return pd.Series(ausserhalb, index=e.index)


def r05_keine_konkretisierung(e):
    return _besetzt(e) & e["konkretisierungs_id"].isna()


def r06_plan_vs_vertrag(e):
    diff = e["stunden_differenz"].abs()
    relativ = diff / e["wochenstunden_vertrag"]
    return (_besetzt(e) & ((diff > config.TOLERANZ_STUNDEN) | (relativ > config.TOLERANZ_PROZENT))).fillna(False)


def r07_einsatz_seit_unplausibel(e):
    unplausibel = [
        s is None or pd.isna(s) or s < date(2000, 1, 1) or (pd.notna(d) and s > d)
        for s, d in zip(e["einsatz_seit"], e["datum"])
    ]
    return _besetzt(e) & pd.Series(unplausibel, index=e.index)


def r08_excel_fehlerwert(e):
    return _besetzt(e) & e["excel_fehler"].astype(bool)


def r09_platzhalter(e):
    return _besetzt(e) & e["vorname"].isin(config.PLATZHALTER).fillna(False)


# Reihenfolge = Priorität für den Fehlergrund (kritischste zuerst)
REGELN = [
    {"id": "R04", "name": "Einsatz außerhalb Vertragslaufzeit", "dimension": "Konsistenz",
     "massnahme": "Einsatz stoppen oder Vertrag verlängern", "fn": r04_ausserhalb_vertrag},
    {"id": "R05", "name": "Keine gültige Konkretisierung", "dimension": "Konsistenz",
     "massnahme": "Konkretisierung beim Personaldienstleister anfordern", "fn": r05_keine_konkretisierung},
    {"id": "R03", "name": "Vertrags-ID unbekannt", "dimension": "Konsistenz (referenzielle Integrität)",
     "massnahme": "Vertrags-ID in der BR-Liste korrigieren", "fn": r03_vertrag_unbekannt},
    {"id": "R06", "name": "Plan vs. Vertrag (> 2 h oder > 5 %)", "dimension": "Konsistenz",
     "massnahme": "Planung an vertragliche Wochenstunden anpassen", "fn": r06_plan_vs_vertrag},
    {"id": "R02", "name": "Dublette", "dimension": "Eindeutigkeit",
     "massnahme": "Doppelte Zeile in der BR-Liste löschen", "fn": r02_dublette},
    {"id": "R01", "name": "Pflichtfeld fehlt (Datum/Schicht/Standort)", "dimension": "Vollständigkeit",
     "massnahme": "Fehlendes Feld nachpflegen", "fn": r01_pflichtfeld},
    {"id": "R07", "name": "\"Einsatz seit\" unplausibel", "dimension": "Gültigkeit",
     "massnahme": "Einsatzbeginn aus Konkretisierung übernehmen", "fn": r07_einsatz_seit_unplausibel},
    {"id": "R08", "name": "Excel-Fehlerwert (#WERT!)", "dimension": "Gültigkeit",
     "massnahme": "Formelbezug in der Quelldatei reparieren", "fn": r08_excel_fehlerwert},
    {"id": "R09", "name": "Platzhalter im Namen", "dimension": "Vollständigkeit",
     "massnahme": "Namen aus Stammdaten übernehmen", "fn": r09_platzhalter},
]


def pruefe_einsaetze(e):
    """Wendet alle Zeilenregeln an; liefert Zieltabelle mit Flags und Regelübersicht."""
    e = e.copy()
    for r in REGELN:
        e["dq_" + r["id"].lower()] = r["fn"](e).astype(bool)
    flags = ["dq_" + r["id"].lower() for r in REGELN]
    e["dq_anzahl_fehler"] = e[flags].sum(axis=1)
    e["dq_fehlerhaft"] = e["dq_anzahl_fehler"] > 0
    e["fehlergrund"] = "OK"
    for r in reversed(REGELN):  # höchste Priorität zuletzt -> überschreibt
        e.loc[e["dq_" + r["id"].lower()], "fehlergrund"] = r["name"]
    e.loc[e["open_shift"] & ~e["dq_fehlerhaft"], "fehlergrund"] = "Offene Schicht (kein DQ-Fehler)"

    n = len(e)
    uebersicht = pd.DataFrame([{
        "regel_id": r["id"], "regel": r["name"], "dimension": r["dimension"],
        "anzahl": int(e["dq_" + r["id"].lower()].sum()),
        "quote": e["dq_" + r["id"].lower()].sum() / n,
        "massnahme": r["massnahme"],
    } for r in REGELN]).sort_values("regel_id").reset_index(drop=True)
    return e, uebersicht


def pruefe_vertraege(vertraege, konk, ketten):
    """
    Vertragsebene:
      V01 Frist in der Quelle falsch berechnet (Abgleich mit Monatsfrist je Vertrag)
      V02 Anrechnung früherer Einsätze nicht berücksichtigt (Kette beginnt früher)
      V03 Vertragsende liegt nach dem Ende der Höchstüberlassungsdauer
    """
    ma_je_vertrag = konk.drop_duplicates("vertrags_id").set_index("vertrags_id")["mitarbeiter_id"]
    v = vertraege.copy()
    v["mitarbeiter_id"] = v["vertrags_id"].map(ma_je_vertrag)
    v["soll_equal_pay_ab"] = v["vertragsbeginn"].map(fristen.equal_pay_ab)
    v["soll_max_ueberlassungsende"] = v["vertragsbeginn"].map(fristen.hoechstueberlassung_ende)
    v["v01_frist_quelle_falsch"] = (v["quelle_equal_pay_ab"] != v["soll_equal_pay_ab"]) | \
                                   (v["quelle_max_ueberlassungsende"] != v["soll_max_ueberlassungsende"])

    # Kette, in der der Vertrag liegt
    k = ketten.merge(v[["vertrags_id", "mitarbeiter_id", "vertragsbeginn"]], on="mitarbeiter_id")
    k = k[(k["vertragsbeginn"] >= k["kettenbeginn"]) & (k["vertragsbeginn"] <= k["kettenende"])]
    k = k[["vertrags_id", "kettenbeginn", "luecke_tage", "equal_pay_ab", "max_ueberlassungsende"]].rename(
        columns={"equal_pay_ab": "kette_equal_pay_ab", "max_ueberlassungsende": "kette_max_ueberlassungsende"})
    v = v.merge(k, on="vertrags_id", how="left")
    v["v02_anrechnung_fehlt"] = (v["kettenbeginn"].notna()) & (v["kettenbeginn"] < v["vertragsbeginn"])
    v["v03_ende_nach_hoechstueberlassung"] = [
        pd.notna(m) and e > m for e, m in zip(v["vertragsende"], v["kette_max_ueberlassungsende"])]
    v["v_fehlerhaft"] = v[["v01_frist_quelle_falsch", "v02_anrechnung_fehlt", "v03_ende_nach_hoechstueberlassung"]].any(axis=1)
    return v
