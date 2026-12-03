"""
Erzeugt den pseudonymisierten Projektdatensatz (Rohdaten) reproduzierbar.

Die Rohdaten bilden Struktur, Kardinalitäten und typische Fehlerbilder der
produktiven Quellen nach (BR-Listen je Monat mit Schicht-Sheets, ANÜ-Vertrags-
liste, Konkretisierungen). Alle eingebauten Fehler werden zusätzlich in
rohdaten/_ground_truth.json protokolliert – das ist die Soll-Seite für die
White-Box-Tests der DQ-Regeln (tests/test_ende_zu_ende.py).

Aufruf:  python generate_data.py
"""

import json
import os
import random
from datetime import date, timedelta

import pandas as pd
from dateutil.relativedelta import relativedelta

SEED = 2025
ZEITRAUM_START = date(2025, 6, 1)
ZEITRAUM_ENDE = date(2025, 11, 30)
ROHDATEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rohdaten")

STANDORTE = {
    # Standort: {Schicht: Basisbedarf an Köpfen je Werktag}
    "HH-Lager1": {"Frühschicht": 3, "Spätschicht": 2, "Nachtschicht": 1},
    "HH-Lager2": {"Frühschicht": 2, "Spätschicht": 2},
}
# Wochentagsprofil (Mo..Fr) – Montag und Freitag sind Spitzentage im Lager
WOCHENTAG_FAKTOR = [1.25, 1.0, 0.85, 1.0, 1.2]
ABWESENHEITSQUOTE = 0.12  # Krankheit/Urlaub

ROLLEN = ["Kommissionierer", "Entlader", "Belader", "Staplerfahrer"]
VORNAMEN = [
    "Markus", "Tobias", "Daniel", "Florian", "Sebastian", "Patrick", "Kevin",
    "Mehmet", "Piotr", "Ionut", "Ahmad", "Dariusz", "Lukas", "Emre", "Andrei",
    "Jan", "Olena", "Bogdan", "Sven", "Yusuf", "Marta", "Kamil", "Nico",
    "Hassan", "Elif", "Mateusz", "Dennis", "Vasile", "Anna", "Tarek",
]

# Szenarien, die für die Compliance-Auswertung gezielt abgebildet werden.
# (MA-Index, Vertragsbeginn, Dauer in Monaten)  – None = zufällig
FESTE_VERTRAEGE = {
    0: [(date(2024, 6, 1), 18)],    # Höchstüberlassung endet am Stichtag
    1: [(date(2024, 7, 1), 21)],    # Vertragsende NACH Höchstüberlassung (geplanter Verstoß)
    2: [(date(2024, 8, 1), 16)],    # Höchstüberlassung in ca. 60 Tagen
    3: [(date(2025, 3, 1), 12)],    # Equal Pay ab 01.12.2025 (< 30 Tage)
    4: [(date(2025, 3, 15), 12)],   # Equal Pay ab 15.12.2025 (< 30 Tage)
    5: [(date(2025, 4, 1), 12)],    # Equal Pay ab 01.01.2026 (30–60 Tage)
    6: [(date(2025, 5, 31), 9)],    # Monatsende-Sonderfall (§ 188 Abs. 3 BGB)
    # Ketten mit Unterbrechung (§ 1 Abs. 1b / § 8 Abs. 4 AÜG: <= 3 Monate wird angerechnet)
    7: [(date(2024, 10, 1), 5), (date(2025, 5, 1), 9)],   # Lücke 2 Monate -> Anrechnung
    8: [(date(2024, 11, 1), 4), (date(2025, 6, 1), 9)],   # Lücke 3 Monate -> Anrechnung (Grenzfall)
    9: [(date(2024, 9, 1), 5), (date(2025, 6, 1), 9)],    # Lücke 4 Monate -> Neubeginn
}


def frist_ende(beginn, monate):
    """Fristende nach §§ 187 Abs. 2, 188 Abs. 2/3 BGB (Beginn des Tages zählt mit)."""
    ziel = beginn + relativedelta(months=monate)
    if ziel.day != beginn.day:  # Tag existiert im Zielmonat nicht -> Monatsletzter
        return ziel
    return ziel - timedelta(days=1)


def werktage(von, bis):
    tag = von
    while tag <= bis:
        if tag.weekday() < 5:
            yield tag
        tag += timedelta(days=1)


def main():
    rnd = random.Random(SEED)
    truth = {}

    # ── Mitarbeitende ────────────────────────────────────────────────────────
    mitarbeiter = []
    for i in range(30):
        mitarbeiter.append({
            "ma_id": f"M-{i + 1:03d}",
            "vorname": VORNAMEN[i],
            "standort": "HH-Lager1" if i % 4 != 3 else "HH-Lager2",
            "rolle": ROLLEN[i % 4],
            "stunden": rnd.choice([38, 38, 38, 38, 35, 40, 30]),
        })
    mitarbeiter[11]["stunden"] = 38  # Toleranzfall Plan/Vertrag (1,5 h < 2 h und < 5 %)
    mitarbeiter[23]["stunden"] = 30  # 5-%-Regel (1,75 h = 5,8 %)

    # ── Verträge ─────────────────────────────────────────────────────────────
    vertraege, vid = [], 601
    for i, ma in enumerate(mitarbeiter):
        plan = FESTE_VERTRAEGE.get(i)
        if plan is None:
            beginn = date(2024, 12, 1) + relativedelta(months=rnd.randint(0, 9))
            if rnd.random() < 0.3:
                beginn = beginn.replace(day=15)
            plan = [(beginn, rnd.randint(6, 12))]
        for beginn, dauer in plan:
            vertraege.append({
                "Vertrags_ID": f"V-{vid}",
                "Mitarbeiter_ID": ma["ma_id"],
                "Kunde": "Kunde X Logistik",
                "Standort": ma["standort"],
                "Rolle": ma["rolle"],
                "Wochenstunden_Vertrag": ma["stunden"],
                "Vertragsbeginn": beginn,
                "Vertragsende": frist_ende(beginn, dauer),
                # Quelle rechnet je Vertrag (ohne Anrechnung früherer Einsätze)
                "Equal_Pay_ab": frist_ende(beginn, 9) + timedelta(days=1),
                "Max_Ueberlassungsende": frist_ende(beginn, 18),
            })
            vid += 1

    # Fehlerbild: Fristen in der Quelle per "Tage-Faustregel" (274/548 Tage) berechnet
    tage_regel = [v for v in vertraege if v["Mitarbeiter_ID"] in ("M-013", "M-016", "M-021", "M-027")]
    for v in tage_regel:
        v["Equal_Pay_ab"] = v["Vertragsbeginn"] + timedelta(days=274)
        v["Max_Ueberlassungsende"] = v["Vertragsbeginn"] + timedelta(days=548)
    # Fehlerbild: Excel-Formelfehler in der Vertragsliste
    vertraege[19]["Equal_Pay_ab"] = "#WERT!"
    truth["vertrag_frist_tageregel"] = len(tage_regel)
    truth["vertrag_frist_wert_fehler"] = 1
    truth["vertrag_ende_nach_hoechstueberlassung"] = ["M-002"]
    truth["ketten_mit_anrechnung"] = ["M-008", "M-009"]
    truth["ketten_neubeginn"] = ["M-010"]

    # ── Konkretisierungen (1–2 Abschnitte je Vertrag) ────────────────────────
    konkretisierungen, kid = [], 1
    for v in vertraege:
        abschnitte = [(v["Vertragsbeginn"], v["Vertragsende"])]
        dauer = (v["Vertragsende"] - v["Vertragsbeginn"]).days
        if dauer > 200:
            mitte = v["Vertragsbeginn"] + relativedelta(months=6)
            abschnitte = [(v["Vertragsbeginn"], mitte - timedelta(days=1)), (mitte, v["Vertragsende"])]
        for beginn, ende in abschnitte:
            if beginn > ZEITRAUM_ENDE:  # künftige Abschnitte sind noch nicht konkretisiert
                continue
            konkretisierungen.append({
                "Konkretisierungs_ID": f"K-{kid:03d}",
                "Vertrags_ID": v["Vertrags_ID"],
                "Mitarbeiter_ID": v["Mitarbeiter_ID"],
                "Rolle": v["Rolle"],
                "Einsatz_Beginn": beginn,
                "Einsatz_Ende": ende,
                "Wochenstunden": v["Wochenstunden_Vertrag"],
                "Standort": v["Standort"],
            })
            kid += 1

    # ── BR-Listen: Bedarf je Tag/Standort/Schicht, Besetzung aus aktivem Pool ─
    ma_by_id = {m["ma_id"]: m for m in mitarbeiter}
    zeilen = []
    for tag in werktage(ZEITRAUM_START, ZEITRAUM_ENDE):
        trend = 1 + 0.6 * ((tag - ZEITRAUM_START).days / 182) ** 2  # Peak-Saison Q4
        for standort, schichten in STANDORTE.items():
            pool = [k for k in konkretisierungen
                    if k["Standort"] == standort and k["Einsatz_Beginn"] <= tag <= k["Einsatz_Ende"]
                    and rnd.random() > ABWESENHEITSQUOTE]
            rnd.shuffle(pool)
            for schicht, basis in schichten.items():
                bedarf = max(0, round(basis * trend * WOCHENTAG_FAKTOR[tag.weekday()] + rnd.gauss(0, 0.5)))
                for _ in range(bedarf):
                    if pool:
                        k = pool.pop()
                        v = next(x for x in vertraege if x["Vertrags_ID"] == k["Vertrags_ID"])
                        kette = [x for x in vertraege if x["Mitarbeiter_ID"] == k["Mitarbeiter_ID"]]
                        seit = min(x["Vertragsbeginn"] for x in kette if x["Vertragsbeginn"] <= tag)
                        zeilen.append({
                            "Datum": tag, "Schicht": schicht, "Standort": standort,
                            "Mitarbeiter-ID": k["Mitarbeiter_ID"], "Name": "x",
                            "Vorname": ma_by_id[k["Mitarbeiter_ID"]]["vorname"],
                            "Vertrags-ID": k["Vertrags_ID"],
                            "Tätigkeit": f"{k['Rolle']} - Verteilung",
                            "Wochentl. Arbeitszeit": float(v["Wochenstunden_Vertrag"]),
                            "Einsatz seit": seit,
                        })
                    else:  # Bedarf nicht gedeckt -> offene Schicht
                        zeilen.append({
                            "Datum": tag, "Schicht": schicht, "Standort": standort,
                            "Mitarbeiter-ID": None, "Name": None, "Vorname": None,
                            "Vertrags-ID": None, "Tätigkeit": "offen",
                            "Wochentl. Arbeitszeit": None, "Einsatz seit": None,
                        })
    br = pd.DataFrame(zeilen)
    truth["open_shift"] = int(br["Mitarbeiter-ID"].isna().sum())

    def stichprobe(maske, n, seed):
        return br[maske].sample(n=n, random_state=seed).index

    besetzt = br["Mitarbeiter-ID"].notna()

    # Fehlerbild: Überplanung der Wochenstunden (Plan vs. Vertrag)
    m7 = br["Mitarbeiter-ID"].eq("M-007") & (br["Datum"] >= date(2025, 9, 1))
    br.loc[m7, "Wochentl. Arbeitszeit"] = br.loc[m7, "Wochentl. Arbeitszeit"] + 7
    m24 = br["Mitarbeiter-ID"].eq("M-024") & (br["Datum"] >= date(2025, 10, 1))
    br.loc[m24, "Wochentl. Arbeitszeit"] = 31.75
    m12 = br["Mitarbeiter-ID"].eq("M-012") & (br["Datum"] >= date(2025, 10, 1))
    br.loc[m12, "Wochentl. Arbeitszeit"] = 39.5  # innerhalb Toleranz -> kein Fehler
    truth["plan_vs_vertrag"] = int(m7.sum() + m24.sum())

    # Fehlerbild: unbekannte Vertrags-ID (Tippfehler)
    idx = stichprobe(besetzt, 6, 1)
    br.loc[idx, "Vertrags-ID"] = "V-699"
    truth["unbekannte_vertrags_id"] = len(idx)

    # Fehlerbild: unplausibles "Einsatz seit" (Excel-Standarddatum bzw. leer)
    rest = besetzt & ~br.index.isin(idx)
    idx_1900 = stichprobe(rest, 5, 2)
    br.loc[idx_1900, "Einsatz seit"] = date(1900, 1, 1)
    rest &= ~br.index.isin(idx_1900)
    idx_leer = stichprobe(rest, 7, 3)
    br.loc[idx_leer, "Einsatz seit"] = None
    truth["einsatz_seit_unplausibel"] = len(idx_1900) + len(idx_leer)
    truth["excel_fehlerwerte"] = len(idx_leer)

    # Fehlerbild: Platzhalter im Vornamen
    rest &= ~br.index.isin(idx_leer)
    idx_x = stichprobe(rest, 10, 4)
    br.loc[idx_x, "Vorname"] = "x"
    truth["platzhalter_name"] = len(idx_x)

    # Fehlerbild: fehlendes Pflichtfeld Standort
    rest &= ~br.index.isin(idx_x)
    idx_std = stichprobe(rest, 3, 5)
    br.loc[idx_std, "Standort"] = None
    truth["pflichtfeld_fehlt"] = len(idx_std)
    sauber = rest & ~br.index.isin(idx_std) & ~m7 & ~m24  # Kandidaten für Dubletten

    # Fehlerbild: Einsätze nach Vertragsende (Vertrag ausgelaufen, MA weiter eingeplant)
    extra = []
    for v in vertraege:
        if ZEITRAUM_START <= v["Vertragsende"] < ZEITRAUM_ENDE - timedelta(days=14) and len(extra) < 8:
            tag = v["Vertragsende"] + timedelta(days=1)
            while tag.weekday() >= 5:
                tag += timedelta(days=1)
            for t in [tag, tag + timedelta(days=1 if tag.weekday() < 4 else 3)]:
                if len(extra) < 8:
                    extra.append({
                        "Datum": t, "Schicht": "Frühschicht", "Standort": v["Standort"],
                        "Mitarbeiter-ID": v["Mitarbeiter_ID"], "Name": "x",
                        "Vorname": ma_by_id[v["Mitarbeiter_ID"]]["vorname"],
                        "Vertrags-ID": v["Vertrags_ID"], "Tätigkeit": f"{v['Rolle']} - Verteilung",
                        "Wochentl. Arbeitszeit": float(v["Wochenstunden_Vertrag"]),
                        "Einsatz seit": v["Vertragsbeginn"],
                    })
    br = pd.concat([br, pd.DataFrame(extra)], ignore_index=True)
    truth["einsatz_ausserhalb_vertrag"] = len(extra)

    # Excel-Formelspalten 9/18 Monate (=EDATUM) – #WERT! bei fehlendem Datum
    def edatum(seit, monate):
        if seit is None or pd.isna(seit):
            return "#WERT!"
        return seit + relativedelta(months=monate)
    br["9 Monate"] = [edatum(s, 9) for s in br["Einsatz seit"]]
    br["18 Monate"] = [edatum(s, 18) for s in br["Einsatz seit"]]

    # Fehlerbild: Dubletten (doppelt erfasste Zeilen)
    dup = br.loc[sauber[sauber].index].sample(n=15, random_state=6)
    br = pd.concat([br, dup], ignore_index=True)
    truth["dubletten"] = len(dup)

    # Uneinheitliche Schichtbezeichnungen je Monat (Harmonisierung im ETL)
    varianten = {
        "2025-07": {"Frühschicht": "Früh", "Spätschicht": "Spät", "Nachtschicht": "Nacht"},
        "2025-09": {"Frühschicht": "F", "Spätschicht": "S", "Nachtschicht": "N"},
        "2025-10": {"Spätschicht": "Spaet"},
    }

    # ── Schreiben ────────────────────────────────────────────────────────────
    os.makedirs(ROHDATEN, exist_ok=True)
    for f in os.listdir(ROHDATEN):
        if f.endswith(".xlsx") or f.endswith(".json"):
            os.remove(os.path.join(ROHDATEN, f))

    br["Monat"] = [d.strftime("%Y-%m") for d in br["Datum"]]
    for monat, df_m in br.groupby("Monat"):
        df_m = df_m.sort_values(["Datum", "Standort"]).drop(columns="Monat")
        pfad = os.path.join(ROHDATEN, f"BR_{monat}_pseudo.xlsx")
        with pd.ExcelWriter(pfad, engine="openpyxl") as xw:
            for schicht in ["Frühschicht", "Spätschicht", "Nachtschicht"]:
                sheet = df_m[df_m["Schicht"] == schicht].copy()
                if sheet.empty:
                    continue
                sheet["Schicht"] = sheet["Schicht"].replace(varianten.get(monat, {}))
                if monat == "2025-09":  # Datumsangaben in diesem Monat als Text exportiert
                    sheet["Datum"] = [d.strftime("%d.%m.%Y") for d in sheet["Datum"]]
                sheet.to_excel(xw, sheet_name=schicht, index=False)

    pd.DataFrame(vertraege).drop(columns="Mitarbeiter_ID").to_excel(
        os.path.join(ROHDATEN, "ANUE_Vertraege_pseudo.xlsx"), index=False)
    pd.DataFrame(konkretisierungen).to_excel(
        os.path.join(ROHDATEN, "Konkretisierungen_pseudo.xlsx"), index=False)

    truth["zeilen_br_gesamt"] = len(br)
    truth["vertraege"] = len(vertraege)
    truth["konkretisierungen"] = len(konkretisierungen)
    with open(os.path.join(ROHDATEN, "_ground_truth.json"), "w", encoding="utf-8") as fh:
        json.dump(truth, fh, indent=2, ensure_ascii=False)

    print(f"BR-Zeilen: {len(br)} | Verträge: {len(vertraege)} | Konkretisierungen: {len(konkretisierungen)}")
    print(json.dumps(truth, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
