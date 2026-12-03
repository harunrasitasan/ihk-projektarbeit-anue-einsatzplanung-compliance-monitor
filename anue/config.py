"""Zentrale Konfiguration der ETL-Strecke (fachliche Parameter an einer Stelle)."""

import os
from datetime import date

BASIS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROHDATEN = os.environ.get("ANUE_ROHDATEN", os.path.join(BASIS, "rohdaten"))
OUTPUT = os.environ.get("ANUE_OUTPUT", os.path.join(BASIS, "output"))
DB_PFAD = os.environ.get("ANUE_DB", os.path.join(OUTPUT, "anue.db"))
SCHEMA = os.path.join(BASIS, "sql", "schema.sql")

# Auswertungsstichtag (Ende des Betrachtungszeitraums)
STICHTAG = date(2025, 11, 30)

# AÜG-Fristen in Monaten (§ 8 Abs. 4, § 1 Abs. 1b AÜG); abweichende Tarifregelungen
# (z. B. Branchenzuschlagstarife) sind im Projekt ausdrücklich nicht berücksichtigt.
EQUAL_PAY_MONATE = 9
HOECHSTUEBERLASSUNG_MONATE = 18
MAX_UNTERBRECHUNG_MONATE = 3  # Unterbrechungen <= 3 Monate werden angerechnet

# Ampelschwellen für das 9/18-Monats-Radar (Resttage)
AMPEL_ROT_BIS = 30
AMPEL_GELB_BIS = 60

# Plan-gegen-Vertrag: Hinweis ab > 2 h ODER > 5 % Abweichung
TOLERANZ_STUNDEN = 2.0
TOLERANZ_PROZENT = 0.05

# Netto-Arbeitszeit je Schicht (8 h abzüglich 30 min Pause) für die Auslastung
STUNDEN_JE_SCHICHT = 7.5

# Harmonisierung der Schichtbezeichnungen aus den Quell-Sheets
SCHICHT_MAPPING = {
    "frühschicht": "Frühschicht", "früh": "Frühschicht", "f": "Frühschicht", "frueh": "Frühschicht",
    "spätschicht": "Spätschicht", "spät": "Spätschicht", "s": "Spätschicht", "spaet": "Spätschicht",
    "nachtschicht": "Nachtschicht", "nacht": "Nachtschicht", "n": "Nachtschicht",
}

EXCEL_FEHLERWERTE = ["#WERT!", "#VALUE!", "#NV", "#N/A", "#BEZUG!", "#REF!", "#DIV/0!"]
PLATZHALTER = ["x", "X", "-", "?", "xx"]
