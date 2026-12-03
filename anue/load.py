"""Load: Zieltabelle, DQ-Report und Kennzahlen als CSV/XLSX sowie relationale SQLite-Datenbank."""

import logging
import os
import sqlite3

import pandas as pd

from . import config

log = logging.getLogger(__name__)

ZIEL_SPALTEN = [
    "einsatz_id", "datum", "monat", "kw", "schicht", "schicht_original", "standort", "mitarbeiter_id", "vorname",
    "vertrags_id", "konkretisierungs_id", "vertrags_id_wirksam", "rolle", "wochenstunden_plan",
    "wochenstunden_vertrag", "stunden_differenz", "vertragsbeginn", "vertragsende", "einsatz_seit",
    "kettenbeginn", "equal_pay_ab", "max_ueberlassungsende", "open_shift",
    "dq_r01", "dq_r02", "dq_r03", "dq_r04", "dq_r05", "dq_r06", "dq_r07", "dq_r08", "dq_r09",
    "dq_anzahl_fehler", "dq_fehlerhaft", "fehlergrund", "quelle_datei", "quelle_sheet", "quelle_zeile",
]


def exportiere_dateien(e, dq_uebersicht, vertraege_geprueft, kennzahlen, ausgabe=config.OUTPUT):
    os.makedirs(ausgabe, exist_ok=True)
    for alt in os.listdir(ausgabe):  # veraltete Kennzahl-Exporte früherer Läufe entfernen
        if alt.startswith("kpi_") and alt.endswith(".csv"):
            os.remove(os.path.join(ausgabe, alt))
    ziel = e[ZIEL_SPALTEN]
    ziel.to_csv(os.path.join(ausgabe, "einsaetze_konsolidiert.csv"), index=False, encoding="utf-8")
    ziel.to_excel(os.path.join(ausgabe, "einsaetze_konsolidiert.xlsx"), index=False)

    fehler = ziel[ziel["dq_fehlerhaft"]].sort_values(["fehlergrund", "datum"])
    with pd.ExcelWriter(os.path.join(ausgabe, "dq_report.xlsx")) as xw:
        dq_uebersicht.to_excel(xw, sheet_name="Regelübersicht", index=False)
        fehler.to_excel(xw, sheet_name="Fehlerliste", index=False)
        vertraege_geprueft[vertraege_geprueft["v_fehlerhaft"]].to_excel(xw, sheet_name="Vertragsprüfung", index=False)

    with pd.ExcelWriter(os.path.join(ausgabe, "kennzahlen.xlsx")) as xw:
        for name, df in kennzahlen.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
            df.to_csv(os.path.join(ausgabe, f"kpi_{name}.csv"), index=False, encoding="utf-8")
    log.info("Exporte geschrieben nach %s", ausgabe)


def lade_datenbank(e, dq_uebersicht, vertraege_geprueft, konk, schema_pfad, db_pfad):
    if os.path.exists(db_pfad):
        os.remove(db_pfad)
    con = sqlite3.connect(db_pfad)
    try:
        with open(schema_pfad, encoding="utf-8") as fh:
            con.executescript(fh.read())

        standorte = vertraege_geprueft[["standort", "kunde"]].drop_duplicates().rename(columns={"standort": "standort_id"})
        standorte.to_sql("standort", con, if_exists="append", index=False)

        ma = e[e["mitarbeiter_id"].notna() & ~e["dq_r09"]][["mitarbeiter_id", "vorname"]].drop_duplicates("mitarbeiter_id")
        ma = pd.concat([ma, konk[["mitarbeiter_id"]]]).drop_duplicates("mitarbeiter_id")
        ma.to_sql("mitarbeiter", con, if_exists="append", index=False)

        v = vertraege_geprueft.rename(columns={"standort": "standort_id"})[[
            "vertrags_id", "mitarbeiter_id", "standort_id", "rolle", "wochenstunden_vertrag", "vertragsbeginn",
            "vertragsende", "quelle_equal_pay_ab", "quelle_max_ueberlassungsende", "kette_equal_pay_ab",
            "kette_max_ueberlassungsende", "v01_frist_quelle_falsch", "v02_anrechnung_fehlt",
            "v03_ende_nach_hoechstueberlassung"]]
        v.to_sql("vertrag", con, if_exists="append", index=False)

        konk[["konkretisierungs_id", "vertrags_id", "mitarbeiter_id", "einsatz_beginn", "einsatz_ende",
              "wochenstunden"]].to_sql("konkretisierung", con, if_exists="append", index=False)

        einsatz = e.rename(columns={"standort": "standort_id", "vertrags_id": "vertrags_id_br"})[[
            "einsatz_id", "datum", "monat", "schicht", "standort_id", "mitarbeiter_id", "vertrags_id_br",
            "konkretisierungs_id", "wochenstunden_plan", "wochenstunden_vertrag", "stunden_differenz",
            "einsatz_seit", "equal_pay_ab", "max_ueberlassungsende", "open_shift",
            "dq_r01", "dq_r02", "dq_r03", "dq_r04", "dq_r05", "dq_r06", "dq_r07", "dq_r08", "dq_r09",
            "dq_fehlerhaft", "fehlergrund", "quelle_datei", "quelle_sheet", "quelle_zeile"]]
        einsatz.to_sql("einsatz", con, if_exists="append", index=False)
        dq_uebersicht.to_sql("dq_regel", con, if_exists="append", index=False)

        verletzungen = con.execute("PRAGMA foreign_key_check").fetchall()
        if verletzungen:
            raise RuntimeError(f"Fremdschlüsselverletzungen: {verletzungen[:5]}")
        con.commit()
    finally:
        con.close()
    log.info("SQLite-Datenbank geschrieben: %s", db_pfad)
