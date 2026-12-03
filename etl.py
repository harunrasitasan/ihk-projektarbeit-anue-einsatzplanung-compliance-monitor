"""
ETL-Pipeline: ANÜ-Verträge, Konkretisierungen & BR-Listen -> konsolidierte Zieltabelle,
DQ-Report, Kennzahlen, Bedarfsprognose und relationale Datenbank.

Projekt: Datenanalyse und Konsolidierung von ANÜ-Verträgen, Konkretisierungen und
         BR-Listen zur Optimierung der Mitarbeitereinsatzplanung
Autor:   Harun Rasit Asan

Aufruf:  python etl.py            (Rohdaten aus ./rohdaten, Ergebnisse nach ./output)
"""

import json
import logging
import os
import sys

from anue import abbildungen, config, dq, extract, fristen, kpi, load, prognose, transform


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    logging.getLogger("matplotlib").setLevel(logging.WARNING)
    log = logging.getLogger("etl")
    os.makedirs(config.OUTPUT, exist_ok=True)

    # Extract
    br_roh = extract.lade_br_listen(config.ROHDATEN)
    vertraege_roh = extract.lade_vertraege(config.ROHDATEN)
    konk_roh = extract.lade_konkretisierungen(config.ROHDATEN)

    # Transform
    br = transform.transformiere_br(br_roh)
    vertraege = transform.transformiere_vertraege(vertraege_roh)
    konk = transform.transformiere_konkretisierungen(konk_roh)
    ketten = fristen.ueberlassungsketten(konk)
    e = transform.konsolidiere(br, vertraege, konk, ketten)

    # Datenqualität
    e, dq_uebersicht = dq.pruefe_einsaetze(e)
    v = dq.pruefe_vertraege(vertraege, konk, ketten)

    # Kennzahlen
    radar = kpi.fristen_radar(ketten, v)
    kennzahlen = {
        "auslastung_standort_monat": kpi.auslastung_je_standort_monat(e),
        "auslastung_ma_woche": kpi.auslastung_je_ma_woche(e),
        "open_shift_standort_monat": kpi.open_shift_ratio(e, ("standort", "monat")),
        "open_shift_standort_schicht": kpi.open_shift_ratio(e, ("standort", "schicht")),
        "schichtmix": kpi.schichtmix(e),
        "fristen_radar": radar,
        "plan_vs_vertrag": kpi.plan_vs_vertrag_je_ma(e),
        "ueberlassungsketten": ketten,
    }

    # Statistik & Prognose
    ts = prognose.bedarf_zeitreihe(e)
    deskr, wochentage = prognose.deskriptiv(ts)
    vergleich, prognosen_test = prognose.modellvergleich(ts)
    quote = prognose.verfuegbarkeitsquote(e, v)
    dezember = prognose.prognose_dezember(ts, vergleich, v, quote)
    kennzahlen.update({"statistik_bedarf": deskr, "statistik_wochentag": wochentage,
                       "modellvergleich": vergleich, "prognose_dezember": dezember})

    # Load
    load.exportiere_dateien(e, dq_uebersicht, v, kennzahlen)
    load.lade_datenbank(e, dq_uebersicht, v, konk, config.SCHEMA, config.DB_PFAD)
    abbildungen.erzeuge(os.path.join(config.OUTPUT, "abbildungen"), ts, prognosen_test, dezember, dq_uebersicht,
                        radar, kennzahlen["open_shift_standort_monat"], kennzahlen["auslastung_standort_monat"])

    # Zusammenfassung
    zusammenfassung = {
        "zeilen_zieltabelle": int(len(e)),
        "offene_schichten": int(e["open_shift"].sum()),
        "fehlerhafte_datensaetze": int(e["dq_fehlerhaft"].sum()),
        "dq_score": round(1 - e["dq_fehlerhaft"].mean(), 4),
        "dq_regeln": dict(zip(dq_uebersicht["regel_id"], dq_uebersicht["anzahl"].astype(int))),
        "vertraege_v01_frist_quelle_falsch": int(v["v01_frist_quelle_falsch"].sum()),
        "vertraege_v02_anrechnung_fehlt": int(v["v02_anrechnung_fehlt"].sum()),
        "vertraege_v03_ende_nach_hoechstueberlassung": int(v["v03_ende_nach_hoechstueberlassung"].sum()),
        "verfuegbarkeitsquote": round(quote, 3),
        "prognose_unterdeckung_dezember": {
            s: round(float(g["unterdeckung"].sum()), 1) for s, g in dezember.groupby("standort")},
    }
    with open(os.path.join(config.OUTPUT, "zusammenfassung.json"), "w", encoding="utf-8") as fh:
        json.dump(zusammenfassung, fh, indent=2, ensure_ascii=False)
    log.info("Zusammenfassung:\n%s", json.dumps(zusammenfassung, indent=2, ensure_ascii=False))
    log.info("ETL abgeschlossen.")


if __name__ == "__main__":
    main()
