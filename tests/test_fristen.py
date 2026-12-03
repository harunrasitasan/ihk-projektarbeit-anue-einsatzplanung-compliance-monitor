"""Unit-Tests der AÜG-Fristenlogik (Grenzfälle nach §§ 187, 188 BGB)."""

from datetime import date, timedelta

import pandas as pd
import pytest

from anue import fristen


@pytest.mark.parametrize("beginn, equal_pay, max_ende", [
    (date(2025, 6, 1), date(2026, 3, 1), date(2026, 11, 30)),     # Regelfall Monatsanfang
    (date(2025, 4, 1), date(2026, 1, 1), date(2026, 9, 30)),      # Jahreswechsel
    (date(2025, 3, 15), date(2025, 12, 15), date(2026, 9, 14)),   # Monatsmitte
    (date(2025, 5, 31), date(2026, 3, 1), date(2026, 11, 30)),    # § 188 Abs. 3 BGB: 31.02. existiert nicht
    (date(2024, 2, 29), date(2024, 11, 29), date(2025, 8, 28)),   # Schaltjahr
])
def test_fristen_monatsgenau(beginn, equal_pay, max_ende):
    assert fristen.equal_pay_ab(beginn) == equal_pay
    assert fristen.hoechstueberlassung_ende(beginn) == max_ende


def test_tage_faustregel_ist_falsch():
    """Die in der Quelle verwendete Regel 'Beginn + 274 Tage' trifft den Stichtag nicht."""
    beginn = date(2025, 6, 1)
    assert beginn + timedelta(days=274) != fristen.equal_pay_ab(beginn)


@pytest.mark.parametrize("vorher_ende, nachher_beginn, erwartet", [
    (date(2025, 2, 28), date(2025, 3, 1), True),    # nahtlos
    (date(2025, 2, 28), date(2025, 5, 1), True),    # 2 Monate Lücke
    (date(2025, 2, 28), date(2025, 6, 1), True),    # genau 3 Monate -> wird noch angerechnet
    (date(2025, 2, 28), date(2025, 6, 2), False),   # 3 Monate + 1 Tag -> Neubeginn
])
def test_unterbrechung_drei_monate(vorher_ende, nachher_beginn, erwartet):
    assert fristen.unterbrechung_anrechenbar(vorher_ende, nachher_beginn) is erwartet


def _konk(perioden):
    return pd.DataFrame([{"mitarbeiter_id": "M-1", "einsatz_beginn": b, "einsatz_ende": e} for b, e in perioden])


def test_kette_mit_anrechnung_verschiebt_fristbeginn():
    k = fristen.ueberlassungsketten(_konk([(date(2024, 10, 1), date(2025, 2, 28)),
                                           (date(2025, 5, 1), date(2026, 1, 31))]))
    assert len(k) == 1
    assert k.loc[0, "luecke_tage"] == 61                      # März + April werden nicht mitgezählt
    assert k.loc[0, "equal_pay_ab"] == date(2025, 9, 1)       # statt 01.02.2026 laut Einzelvertrag


def test_kette_neubeginn_nach_langer_unterbrechung():
    k = fristen.ueberlassungsketten(_konk([(date(2024, 9, 1), date(2025, 1, 31)),
                                           (date(2025, 6, 1), date(2026, 2, 28))]))
    assert len(k) == 2
    aktuell = fristen.kette_zum_stichtag(k, date(2025, 11, 30)).iloc[0]
    assert aktuell["kettenbeginn"] == date(2025, 6, 1)
    assert aktuell["equal_pay_ab"] == date(2026, 3, 1)


def test_abschnitte_eines_vertrags_werden_zusammengefasst():
    k = fristen.ueberlassungsketten(_konk([(date(2025, 1, 1), date(2025, 6, 30)),
                                           (date(2025, 7, 1), date(2025, 12, 31))]))
    assert len(k) == 1 and k.loc[0, "abschnitte"] == 2 and k.loc[0, "luecke_tage"] == 0


@pytest.mark.parametrize("resttage, ampel", [
    (-5, "erreicht"), (0, "erreicht"), (1, "rot"), (29, "rot"), (30, "gelb"), (60, "gelb"), (61, "grün"),
    (None, "unbekannt"),
])
def test_ampelschwellen(resttage, ampel):
    assert fristen.ampel(resttage) == ampel
