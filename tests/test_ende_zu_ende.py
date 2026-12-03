"""
Ende-zu-Ende-Test (White-Box): Der Datengenerator protokolliert jeden eingebauten
Fehler in rohdaten/_ground_truth.json. Die Pipeline muss exakt diese Anzahl finden –
nicht mehr (keine Fehlalarme) und nicht weniger (keine übersehenen Fehler).
"""

import json
import os
import sqlite3

import pytest

from anue import config, dq, extract, fristen, kpi, load, transform


@pytest.fixture(scope="module")
def lauf():
    with open(os.path.join(config.ROHDATEN, "_ground_truth.json"), encoding="utf-8") as fh:
        truth = json.load(fh)
    br = transform.transformiere_br(extract.lade_br_listen(config.ROHDATEN))
    vertraege = transform.transformiere_vertraege(extract.lade_vertraege(config.ROHDATEN))
    konk = transform.transformiere_konkretisierungen(extract.lade_konkretisierungen(config.ROHDATEN))
    ketten = fristen.ueberlassungsketten(konk)
    e, uebersicht = dq.pruefe_einsaetze(transform.konsolidiere(br, vertraege, konk, ketten))
    v = dq.pruefe_vertraege(vertraege, konk, ketten)
    return {"truth": truth, "e": e, "uebersicht": uebersicht.set_index("regel_id"), "v": v,
            "konk": konk, "ketten": ketten}


def test_vollstaendigkeit_der_ladung(lauf):
    assert len(lauf["e"]) == lauf["truth"]["zeilen_br_gesamt"]
    assert len(lauf["v"]) == lauf["truth"]["vertraege"]
    assert len(lauf["konk"]) == lauf["truth"]["konkretisierungen"]


def test_typisierung_und_harmonisierung(lauf):
    e = lauf["e"]
    assert e["datum"].notna().all(), "Text-Datumswerte (TT.MM.JJJJ) müssen geparst werden"
    assert set(e["schicht"]) == {"Frühschicht", "Spätschicht", "Nachtschicht"}


@pytest.mark.parametrize("regel, schluessel", [
    ("R01", "pflichtfeld_fehlt"), ("R02", "dubletten"), ("R03", "unbekannte_vertrags_id"),
    ("R04", "einsatz_ausserhalb_vertrag"), ("R05", "einsatz_ausserhalb_vertrag"),
    ("R06", "plan_vs_vertrag"), ("R07", "einsatz_seit_unplausibel"), ("R08", "excel_fehlerwerte"),
    ("R09", "platzhalter_name"),
])
def test_regel_findet_genau_die_eingebauten_fehler(lauf, regel, schluessel):
    assert lauf["uebersicht"].loc[regel, "anzahl"] == lauf["truth"][schluessel]


def test_offene_schichten(lauf):
    assert int(lauf["e"]["open_shift"].sum()) == lauf["truth"]["open_shift"]


def test_vertragspruefung(lauf):
    v, truth = lauf["v"], lauf["truth"]
    assert v["v01_frist_quelle_falsch"].sum() == truth["vertrag_frist_tageregel"] + truth["vertrag_frist_wert_fehler"]
    assert sorted(v.loc[v["v02_anrechnung_fehlt"], "mitarbeiter_id"]) == truth["ketten_mit_anrechnung"]
    assert list(v.loc[v["v03_ende_nach_hoechstueberlassung"], "mitarbeiter_id"]) == \
        truth["vertrag_ende_nach_hoechstueberlassung"]


def test_neubeginn_nach_langer_unterbrechung(lauf):
    ma = lauf["truth"]["ketten_neubeginn"][0]
    assert (lauf["ketten"]["mitarbeiter_id"] == ma).sum() == 2


def test_radar_deckt_verdeckte_equal_pay_faelle_auf(lauf):
    radar = kpi.fristen_radar(lauf["ketten"], lauf["v"]).set_index("mitarbeiter_id")
    for ma in lauf["truth"]["ketten_mit_anrechnung"]:
        assert radar.loc[ma, "ampel_equal_pay"] == "erreicht"
        assert radar.loc[ma, "abweichung_quelle_tage"] > 0  # Quelle nennt einen zu späten Termin


def test_datenbank_referenzielle_integritaet(lauf, tmp_path):
    db = str(tmp_path / "test.db")
    load.lade_datenbank(lauf["e"], lauf["uebersicht"].reset_index(), lauf["v"], lauf["konk"], config.SCHEMA, db)
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM einsatz").fetchone()[0] == len(lauf["e"])
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    con.close()
