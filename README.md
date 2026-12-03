# IHK-Projektarbeit: ANÜ-Einsatzplanung & Compliance-Monitor

**Datenanalyse und Konsolidierung von ANÜ-Verträgen, Konkretisierungen und BR-Listen zur Optimierung der Mitarbeitereinsatzplanung**

Betriebliche Projektarbeit zur Abschlussprüfung Teil 2 (Winter 2025/2026), Fachinformatiker, Fachrichtung Daten- und Prozessanalyse,
Handelskammer Hamburg · Harun Rasit Asan · Projektbetrieb: JAIDE GmbH, Hamburg · Umfang 40 Stunden

> Alle Auswertungen beruhen auf einer pseudonymisierten, strukturgleichen Testdatenbasis (keine Kundendaten).

- 📊 [Dashboard auf Tableau Public](https://public.tableau.com/app/profile/harun.rasit.asan7349/viz/ANUE_Dashboard/AN-Compliance-bersicht)

![Tableau-Dashboard](docs/tableau_dashboard.png)

## Worum es geht

Ein Logistikunternehmen setzt an zwei Lagerstandorten Leiharbeitnehmer ein. Die Disposition plante bisher mit
drei getrennten Excel-Quellen (BR-Listen, Vertragsliste, Konkretisierungen) und prüfte die AÜG-Fristen
(Equal Pay nach 9 Monaten, Höchstüberlassung nach 18 Monaten) von Hand – rund 16 Stunden pro Woche.

Das Projekt führt die Quellen in einer getesteten ETL-Strecke zusammen, prüft die Datenqualität mit einem
Regelkatalog, berechnet die Fristen nach BGB inklusive Anrechnung früherer Einsätze und stellt die
Kennzahlen in einem Tableau-Dashboard dar. Der wöchentliche Prüfaufwand soll damit laut Projektkalkulation
von rund 16 auf 2 Stunden sinken.

## Ablauf

![Soll-Prozess](docs/bpmn_soll.png)

## Datenmodell

![Datenmodell](docs/erm.png)

## Ergebnisse

| Kennzahl | Wert |
|---|---|
| Datensätze in der Zieltabelle | 1.679 (6 Monate, 18 Schicht-Sheets) |
| DQ-Score | 92,8 % (121 fehlerhafte Datensätze, 9 Zeilen- + 3 Vertragsregeln) |
| Verdeckte Equal-Pay-Ansprüche | 2 (M-008, M-009 – nur über Kettenberechnung sichtbar) |
| Überschreitung Höchstüberlassung | 1 geplanter Fall (M-002) |
| Falsche Fristen in der Vertragsliste | 5 |
| Auslastung HH-Lager2 / HH-Lager1 | bis 92 % / 39–51 % |
| Prognose Dezember HH-Lager2 | ca. 85 fehlende Schichten (≈ 5 Personen) |
| Automatisierte Tests | 62, alle bestanden |

## Aufbau

```
├── etl.py                 Einstieg: Extract → Transform → Fristen → DQ → KPI → Prognose → Load
├── generate_data.py       erzeugt die Testdatenbasis (fester Seed, bekannte Sollwerte)
├── anue/                  Module: config, extract, transform, fristen, dq, kpi, prognose, load, abbildungen
├── tests/                 Unit-Tests (Fristen, DQ-Regeln) und Ende-zu-Ende-Test gegen Sollwerte
├── sql/                   schema.sql (SQLite, Fremdschlüssel), analyse.sql (Auswertungen)
├── rohdaten/              pseudonymisierte Excel-Exporte + _ground_truth.json
├── tableau/               ANUE_Dashboard.twbx
└── docs/                  Dashboard, Soll-Prozess, Datenmodell
```

## Starten

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python generate_data.py   # Testdaten erzeugen
python etl.py             # Ergebnisse in output/ (CSV, XLSX, DQ-Report, SQLite)
pytest                    # 62 Tests
```

## Technik

Python 3 (pandas, openpyxl, matplotlib, pytest) · SQLite · Tableau Public · bpmn.io · Vorgehen nach CRISP-DM
