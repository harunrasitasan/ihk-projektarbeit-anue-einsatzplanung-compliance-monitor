"""Unit-Tests der DQ-Regeln mit minimalen Datensätzen (je Regel Positiv- und Negativfall)."""

from datetime import date

import pandas as pd
import pytest

from anue import dq


def zeile(**abweichungen):
    basis = {
        "einsatz_id": 1, "datum": date(2025, 10, 6), "schicht": "Frühschicht", "standort": "HH-Lager1",
        "mitarbeiter_id": "M-001", "vorname": "Markus", "vertrags_id": "V-601", "br_vertrag_bekannt": True,
        "br_vertragsbeginn": date(2025, 1, 1), "br_vertragsende": date(2025, 12, 31),
        "konkretisierungs_id": "K-001", "wochenstunden_plan": 38.0, "wochenstunden_vertrag": 38.0,
        "stunden_differenz": 0.0, "einsatz_seit": date(2025, 1, 1), "excel_fehler": False, "open_shift": False,
    }
    basis.update(abweichungen)
    if "wochenstunden_plan" in abweichungen or "wochenstunden_vertrag" in abweichungen:
        basis["stunden_differenz"] = basis["wochenstunden_plan"] - basis["wochenstunden_vertrag"]
    return basis


def df(*zeilen):
    d = pd.DataFrame(zeilen)
    d["einsatz_id"] = range(1, len(d) + 1)
    return d


def test_saubere_zeile_ohne_befund():
    e, _ = dq.pruefe_einsaetze(df(zeile()))
    assert not e.loc[0, "dq_fehlerhaft"] and e.loc[0, "fehlergrund"] == "OK"


def test_r01_pflichtfeld():
    assert dq.r01_pflichtfeld(df(zeile(standort=None))).iloc[0]


def test_r02_dublette_erste_zeile_bleibt():
    flags = dq.r02_dublette(df(zeile(), zeile()))
    assert list(flags) == [False, True]


def test_r02_offene_schichten_sind_keine_dubletten():
    offen = dict(mitarbeiter_id=None, vertrags_id=None, open_shift=True)
    assert not dq.r02_dublette(df(zeile(**offen), zeile(**offen))).any()


def test_r03_unbekannte_vertrags_id():
    assert dq.r03_vertrag_unbekannt(df(zeile(vertrags_id="V-699", br_vertrag_bekannt=False))).iloc[0]


@pytest.mark.parametrize("datum, erwartet", [
    (date(2024, 12, 31), True), (date(2025, 1, 1), False), (date(2025, 12, 31), False), (date(2026, 1, 1), True)])
def test_r04_vertragslaufzeit_grenzen(datum, erwartet):
    assert dq.r04_ausserhalb_vertrag(df(zeile(datum=datum))).iloc[0] == erwartet


def test_r05_keine_konkretisierung():
    assert dq.r05_keine_konkretisierung(df(zeile(konkretisierungs_id=None))).iloc[0]


@pytest.mark.parametrize("plan, vertrag, erwartet", [
    (40.0, 38.0, True),    # genau 2 h, aber 5,3 % -> 5-%-Regel greift
    (39.5, 38.0, False),   # 1,5 h und 3,9 % -> innerhalb Toleranz
    (40.5, 38.0, True),    # > 2 h
    (31.75, 30.0, True),   # 1,75 h, aber 5,8 % -> 5-%-Regel
    (31.5, 30.0, False),   # genau 5 % -> noch zulässig
    (35.0, 38.0, True),    # Unterplanung wird ebenfalls erkannt (Betrag der Abweichung)
    (37.0, 38.0, False),   # 1 h Unterplanung -> innerhalb Toleranz
])
def test_r06_toleranzband(plan, vertrag, erwartet):
    assert dq.r06_plan_vs_vertrag(df(zeile(wochenstunden_plan=plan, wochenstunden_vertrag=vertrag))).iloc[0] == erwartet


@pytest.mark.parametrize("seit, erwartet", [
    (date(1900, 1, 1), True), (None, True), (date(2025, 10, 7), True), (date(2025, 10, 6), False)])
def test_r07_einsatz_seit(seit, erwartet):
    assert dq.r07_einsatz_seit_unplausibel(df(zeile(einsatz_seit=seit))).iloc[0] == erwartet


def test_r08_excel_fehler_nur_bei_besetzten_schichten():
    d = df(zeile(excel_fehler=True), zeile(excel_fehler=True, open_shift=True, mitarbeiter_id=None))
    assert list(dq.r08_excel_fehlerwert(d)) == [True, False]


def test_r09_platzhalter():
    assert dq.r09_platzhalter(df(zeile(vorname="x"))).iloc[0]


def test_fehlergrund_priorisiert_kritischsten_fehler():
    e, _ = dq.pruefe_einsaetze(df(zeile(vorname="x", konkretisierungs_id=None, datum=date(2026, 1, 5))))
    assert e.loc[0, "dq_anzahl_fehler"] == 3
    assert e.loc[0, "fehlergrund"] == "Einsatz außerhalb Vertragslaufzeit"


def test_offene_schicht_ist_fachlicher_zustand():
    e, _ = dq.pruefe_einsaetze(df(zeile(mitarbeiter_id=None, vertrags_id=None, vorname=None,
                                         konkretisierungs_id=None, open_shift=True, br_vertrag_bekannt=False)))
    assert not e.loc[0, "dq_fehlerhaft"]
    assert e.loc[0, "fehlergrund"] == "Offene Schicht (kein DQ-Fehler)"
