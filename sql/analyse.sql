-- Operative Analyseabfragen auf output/anue.db (SQLite >= 3.25, Window Functions)
-- Aufruf: sqlite3 output/anue.db < sql/analyse.sql

.headers on
.mode column

-- 1) Equal-Pay-Frühwarnung: aktive Verträge nach Resttagen (Ampel <30 / 30–60 / >60)
SELECT v.mitarbeiter_id,
       v.vertrags_id,
       v.kette_equal_pay_ab                                         AS equal_pay_ab,
       CAST(julianday(v.kette_equal_pay_ab) - julianday('2025-11-30') AS INTEGER) AS resttage,
       CASE
           WHEN julianday(v.kette_equal_pay_ab) <= julianday('2025-11-30') THEN 'erreicht'
           WHEN julianday(v.kette_equal_pay_ab) - julianday('2025-11-30') < 30 THEN 'rot'
           WHEN julianday(v.kette_equal_pay_ab) - julianday('2025-11-30') <= 60 THEN 'gelb'
           ELSE 'grün'
       END                                                          AS ampel,
       v.quelle_equal_pay_ab
FROM vertrag v
WHERE '2025-11-30' BETWEEN v.vertragsbeginn AND v.vertragsende
ORDER BY resttage;

-- 2) Höchstüberlassung: Verträge, deren Laufzeit über das zulässige Ende hinausgeht
SELECT mitarbeiter_id, vertrags_id, vertragsende, kette_max_ueberlassungsende,
       CAST(julianday(vertragsende) - julianday(kette_max_ueberlassungsende) AS INTEGER) AS tage_ueber_grenze
FROM vertrag
WHERE v03_ende_nach_hoechstueberlassung = 1;

-- 3) Open-Shift-Ratio und Besetzungsgrad je Standort und Monat
SELECT standort_id, monat,
       COUNT(*)                                        AS schichten,
       SUM(open_shift)                                 AS offen,
       ROUND(100.0 * SUM(open_shift) / COUNT(*), 1)    AS open_shift_ratio_pct
FROM einsatz
WHERE dq_r02 = 0 AND standort_id IS NOT NULL
GROUP BY standort_id, monat
ORDER BY standort_id, monat;

-- 4) Schichtmix je Standort (Anteil an allen besetzten Einsätzen)
SELECT standort_id, schicht, COUNT(*) AS einsaetze,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY standort_id), 1) AS anteil_pct
FROM einsatz
WHERE open_shift = 0 AND dq_r02 = 0 AND standort_id IS NOT NULL
GROUP BY standort_id, schicht
ORDER BY standort_id, einsaetze DESC;

-- 5) DQ-Regelübersicht mit Quote
SELECT regel_id, regel, dimension, anzahl, ROUND(100 * quote, 2) AS quote_pct, massnahme
FROM dq_regel
ORDER BY anzahl DESC;

-- 6) DQ-Trend: Fehlerquote je Monat (verbessert sich die Datenpflege?)
SELECT monat,
       COUNT(*)                                         AS zeilen,
       SUM(dq_fehlerhaft)                               AS fehlerhaft,
       ROUND(100.0 * SUM(dq_fehlerhaft) / COUNT(*), 1)  AS fehlerquote_pct,
       ROUND(100.0 * SUM(dq_fehlerhaft) / COUNT(*)
             - LAG(100.0 * SUM(dq_fehlerhaft) / COUNT(*)) OVER (ORDER BY monat), 1) AS veraenderung_pp
FROM einsatz
GROUP BY monat
ORDER BY monat;

-- 7) Priorisierte Fehlerliste für die Disposition (Rückverfolgung bis zur Quellzeile)
SELECT fehlergrund, datum, standort_id, mitarbeiter_id, vertrags_id_br, quelle_datei, quelle_sheet, quelle_zeile
FROM einsatz
WHERE dq_fehlerhaft = 1
ORDER BY CASE fehlergrund
             WHEN 'Einsatz außerhalb Vertragslaufzeit' THEN 1
             WHEN 'Keine gültige Konkretisierung'      THEN 2
             WHEN 'Vertrags-ID unbekannt'              THEN 3
             WHEN 'Plan vs. Vertrag (> 2 h oder > 5 %)' THEN 4
             ELSE 5
         END, datum
LIMIT 25;

-- 8) Top-10 Mitarbeitende nach Einsatztagen (Rang je Standort)
SELECT *
FROM (SELECT standort_id, mitarbeiter_id, COUNT(*) AS einsatztage,
             RANK() OVER (PARTITION BY standort_id ORDER BY COUNT(*) DESC) AS rang
      FROM einsatz
      WHERE open_shift = 0 AND dq_r02 = 0 AND standort_id IS NOT NULL
      GROUP BY standort_id, mitarbeiter_id)
WHERE rang <= 5
ORDER BY standort_id, rang;
