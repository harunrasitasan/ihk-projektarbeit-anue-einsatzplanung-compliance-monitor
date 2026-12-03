-- Relationales Zielmodell (SQLite; mit minimalen Anpassungen PostgreSQL-kompatibel)
-- Entitäten: Mitarbeiter, Vertrag, Konkretisierung, Einsatz (Schicht), Standort, Kunde

PRAGMA foreign_keys = ON;

CREATE TABLE standort (
    standort_id     TEXT PRIMARY KEY,           -- z. B. HH-Lager1
    kunde           TEXT NOT NULL
);

CREATE TABLE mitarbeiter (
    mitarbeiter_id  TEXT PRIMARY KEY,           -- künstlicher Schlüssel M-xxx (Pseudonym)
    vorname         TEXT                        -- pseudonymisiert
);

CREATE TABLE vertrag (
    vertrags_id                  TEXT PRIMARY KEY,
    mitarbeiter_id               TEXT REFERENCES mitarbeiter(mitarbeiter_id),
    standort_id                  TEXT NOT NULL REFERENCES standort(standort_id),
    rolle                        TEXT NOT NULL,
    wochenstunden_vertrag        REAL NOT NULL CHECK (wochenstunden_vertrag > 0),
    vertragsbeginn               DATE NOT NULL,
    vertragsende                 DATE NOT NULL,
    quelle_equal_pay_ab          DATE,          -- Wert laut Vertragsliste
    quelle_max_ueberlassungsende DATE,
    kette_equal_pay_ab           DATE,          -- berechnet (Monatsfrist + Anrechnung)
    kette_max_ueberlassungsende  DATE,
    v01_frist_quelle_falsch      INTEGER NOT NULL,
    v02_anrechnung_fehlt         INTEGER NOT NULL,
    v03_ende_nach_hoechstueberlassung INTEGER NOT NULL,
    CHECK (vertragsende >= vertragsbeginn)
);

CREATE TABLE konkretisierung (
    konkretisierungs_id TEXT PRIMARY KEY,
    vertrags_id         TEXT NOT NULL REFERENCES vertrag(vertrags_id),
    mitarbeiter_id      TEXT NOT NULL REFERENCES mitarbeiter(mitarbeiter_id),
    einsatz_beginn      DATE NOT NULL,
    einsatz_ende        DATE NOT NULL,
    wochenstunden       REAL NOT NULL
);

-- Faktentabelle: eine Zeile je geplantem Einsatz (BR-Zeile) inkl. DQ-Flags
CREATE TABLE einsatz (
    einsatz_id          INTEGER PRIMARY KEY,
    datum               DATE NOT NULL,
    monat               TEXT NOT NULL,
    schicht             TEXT NOT NULL CHECK (schicht IN ('Frühschicht', 'Spätschicht', 'Nachtschicht')),
    standort_id         TEXT REFERENCES standort(standort_id),
    mitarbeiter_id      TEXT REFERENCES mitarbeiter(mitarbeiter_id),
    vertrags_id_br      TEXT,                   -- Rohwert aus BR-Liste (kann ungültig sein)
    konkretisierungs_id TEXT REFERENCES konkretisierung(konkretisierungs_id),
    wochenstunden_plan  REAL,
    wochenstunden_vertrag REAL,
    stunden_differenz   REAL,
    einsatz_seit        DATE,
    equal_pay_ab        DATE,
    max_ueberlassungsende DATE,
    open_shift          INTEGER NOT NULL,
    dq_r01 INTEGER NOT NULL, dq_r02 INTEGER NOT NULL, dq_r03 INTEGER NOT NULL,
    dq_r04 INTEGER NOT NULL, dq_r05 INTEGER NOT NULL, dq_r06 INTEGER NOT NULL,
    dq_r07 INTEGER NOT NULL, dq_r08 INTEGER NOT NULL, dq_r09 INTEGER NOT NULL,
    dq_fehlerhaft       INTEGER NOT NULL,
    fehlergrund         TEXT NOT NULL,
    quelle_datei        TEXT NOT NULL,
    quelle_sheet        TEXT NOT NULL,
    quelle_zeile        INTEGER NOT NULL
);

CREATE TABLE dq_regel (
    regel_id   TEXT PRIMARY KEY,
    regel      TEXT NOT NULL,
    dimension  TEXT NOT NULL,
    anzahl     INTEGER NOT NULL,
    quote      REAL NOT NULL,
    massnahme  TEXT NOT NULL
);

CREATE INDEX ix_einsatz_ma_datum ON einsatz (mitarbeiter_id, datum);
CREATE INDEX ix_einsatz_standort_monat ON einsatz (standort_id, monat);
