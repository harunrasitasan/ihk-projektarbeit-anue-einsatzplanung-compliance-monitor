"""Extract: Einlesen der drei Quellbestände (BR-Listen, Verträge, Konkretisierungen)."""

import glob
import logging
import os

import pandas as pd

log = logging.getLogger(__name__)


def lade_br_listen(rohdaten):
    """Liest alle BR-Listen (eine Datei je Monat, ein Sheet je Schicht) inkl. Herkunft."""
    teile = []
    for pfad in sorted(glob.glob(os.path.join(rohdaten, "BR_*_pseudo.xlsx"))):
        monat = os.path.basename(pfad)[3:10]
        for sheet, df in pd.read_excel(pfad, sheet_name=None, dtype=object).items():
            df["quelle_datei"] = os.path.basename(pfad)
            df["quelle_sheet"] = sheet
            df["quelle_zeile"] = df.index + 2  # Excel-Zeile (inkl. Kopfzeile)
            df["monat_datei"] = monat
            teile.append(df)
            log.info("BR %s / %-12s %4d Zeilen", monat, sheet, len(df))
    br = pd.concat(teile, ignore_index=True)
    log.info("BR-Listen gesamt: %d Zeilen aus %d Sheets", len(br), len(teile))
    return br


def lade_vertraege(rohdaten):
    df = pd.read_excel(os.path.join(rohdaten, "ANUE_Vertraege_pseudo.xlsx"), dtype=object)
    log.info("Verträge: %d", len(df))
    return df


def lade_konkretisierungen(rohdaten):
    df = pd.read_excel(os.path.join(rohdaten, "Konkretisierungen_pseudo.xlsx"), dtype=object)
    log.info("Konkretisierungen: %d", len(df))
    return df
