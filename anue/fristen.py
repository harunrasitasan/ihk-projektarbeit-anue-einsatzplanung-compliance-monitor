"""
AÜG-Fristenlogik: Equal Pay (§ 8 Abs. 4 AÜG) und Höchstüberlassungsdauer (§ 1 Abs. 1b AÜG).

Fristberechnung nach §§ 187 Abs. 2, 188 Abs. 2 und 3 BGB: Der erste Einsatztag
zählt mit, die Frist endet mit Ablauf des Tages vor dem entsprechenden Kalendertag
des letzten Monats; fehlt dieser Tag, endet sie am Monatsletzten.

Anrechnung: Frühere Überlassungen an denselben Entleiher werden angerechnet, wenn
die Unterbrechung nicht mehr als drei Monate beträgt. Die Unterbrechungszeit selbst
zählt nicht mit – der fiktive Fristbeginn verschiebt sich um die Lückentage.
"""

from datetime import date, timedelta

import pandas as pd
from dateutil.relativedelta import relativedelta

from . import config


def _als_datum(wert):
    if isinstance(wert, pd.Timestamp):
        return wert.date()
    return wert


def frist_ende(beginn, monate):
    """Letzter Tag einer Monatsfrist, die am Tag `beginn` (mitgezählt) startet."""
    beginn = _als_datum(beginn)
    ziel = beginn + relativedelta(months=monate)
    if ziel.day != beginn.day:  # z. B. 31.05. + 9 Monate -> 28.02.: Monatsletzter (§ 188 Abs. 3)
        return ziel
    return ziel - timedelta(days=1)


def equal_pay_ab(beginn, monate=config.EQUAL_PAY_MONATE):
    """Erster Tag mit Anspruch auf Equal Pay."""
    return frist_ende(beginn, monate) + timedelta(days=1)


def hoechstueberlassung_ende(beginn, monate=config.HOECHSTUEBERLASSUNG_MONATE):
    """Letzter zulässiger Überlassungstag."""
    return frist_ende(beginn, monate)


def unterbrechung_anrechenbar(vorher_ende, nachher_beginn, max_monate=config.MAX_UNTERBRECHUNG_MONATE):
    """True, wenn die Lücke zwischen zwei Einsätzen höchstens `max_monate` Monate beträgt."""
    vorher_ende, nachher_beginn = _als_datum(vorher_ende), _als_datum(nachher_beginn)
    luecke_beginn = vorher_ende + timedelta(days=1)
    if nachher_beginn <= luecke_beginn:
        return True
    return nachher_beginn - timedelta(days=1) <= frist_ende(luecke_beginn, max_monate)


def ueberlassungsketten(konkretisierungen):
    """
    Bildet je Mitarbeiter:in die Überlassungsketten aus den Konkretisierungen.

    Rückgabe je Kette: kettenbeginn, kettenende, nicht angerechnete Lückentage,
    fiktiver Fristbeginn sowie berechnete Equal-Pay- und Höchstüberlassungsfrist.
    """
    zeilen = []
    for ma_id, df in konkretisierungen.dropna(subset=["mitarbeiter_id"]).groupby("mitarbeiter_id"):
        perioden = sorted(zip(df["einsatz_beginn"].map(_als_datum), df["einsatz_ende"].map(_als_datum)))
        ketten = []
        for beginn, ende in perioden:
            if ketten and unterbrechung_anrechenbar(ketten[-1]["kettenende"], beginn):
                k = ketten[-1]
                luecke = (beginn - k["kettenende"]).days - 1
                k["luecke_tage"] += max(0, luecke)
                k["kettenende"] = max(k["kettenende"], ende)
                k["abschnitte"] += 1
            else:
                ketten.append({"kettenbeginn": beginn, "kettenende": ende, "luecke_tage": 0, "abschnitte": 1})
        for nr, k in enumerate(ketten, start=1):
            fiktiv = k["kettenbeginn"] + timedelta(days=k["luecke_tage"])
            zeilen.append({
                "mitarbeiter_id": ma_id,
                "kette_nr": nr,
                "kettenbeginn": k["kettenbeginn"],
                "kettenende": k["kettenende"],
                "abschnitte": k["abschnitte"],
                "luecke_tage": k["luecke_tage"],
                "fristbeginn_fiktiv": fiktiv,
                "equal_pay_ab": equal_pay_ab(fiktiv),
                "max_ueberlassungsende": hoechstueberlassung_ende(fiktiv),
            })
    return pd.DataFrame(zeilen)


def kette_zum_stichtag(ketten, stichtag=config.STICHTAG):
    """Je Mitarbeiter:in die zum Stichtag aktive (sonst die zuletzt begonnene) Kette."""
    if ketten.empty:
        return ketten
    k = ketten[ketten["kettenbeginn"] <= stichtag].copy()
    k["aktiv"] = k["kettenende"] >= stichtag
    k = k.sort_values(["mitarbeiter_id", "aktiv", "kettenbeginn"])
    return k.groupby("mitarbeiter_id").tail(1).reset_index(drop=True)


def ampel(resttage):
    if resttage is None or pd.isna(resttage):
        return "unbekannt"
    if resttage <= 0:
        return "erreicht"
    if resttage < config.AMPEL_ROT_BIS:
        return "rot"
    if resttage <= config.AMPEL_GELB_BIS:
        return "gelb"
    return "grün"
