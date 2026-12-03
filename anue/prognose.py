"""
Statistische Auswertung und Bedarfsprognose (§ 28 Abs. 2 Nr. 3 FIAusbV).

Zielgröße: geplanter Personalbedarf je Werktag und Standort (besetzte + offene
Schichten). Verglichen werden drei Modelle auf einem Hold-out (November):
  1. saisonal-naiv  – Wert des gleichen Wochentags der letzten Trainingswoche
  2. linear         – OLS mit linearem Trend + Wochentags-Dummies
  3. quadratisch    – OLS mit quadratischem Trend + Wochentags-Dummies
Das Modell mit dem kleinsten MAPE wird auf allen Daten neu geschätzt und für
Dezember fortgeschrieben; gegen die vertraglich verfügbare Kapazität gerechnet
ergibt sich die erwartete Unterdeckung (offene Schichten).
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd

FEIERTAGE_HH = {date(2025, 12, 25), date(2025, 12, 26), date(2026, 1, 1)}
TEST_AB = date(2025, 11, 1)


def bedarf_zeitreihe(e):
    b = e[~e["dq_r02"] & e["standort"].notna()]
    g = b.groupby(["standort", "datum"]).agg(bedarf=("einsatz_id", "count"), offen=("open_shift", "sum")).reset_index()
    g["wochentag"] = pd.to_datetime(g["datum"]).dt.dayofweek
    return g


def deskriptiv(ts):
    d = ts.groupby("standort")["bedarf"].agg(["count", "mean", "median", "std", "min", "max"]).reset_index()
    d["variationskoeffizient"] = d["std"] / d["mean"]
    wt = ts.pivot_table(index="standort", columns="wochentag", values="bedarf", aggfunc="mean")
    wt.columns = ["Mo", "Di", "Mi", "Do", "Fr"][: len(wt.columns)]
    korrelation = ts.groupby("standort").apply(
        lambda g: g["bedarf"].corr(g["offen"]) if g["offen"].std() > 0 else float("nan"), include_groups=False)
    d["korrelation_bedarf_offen"] = d["standort"].map(korrelation)
    return d, wt.reset_index()


def _design(datum, start, quadratisch):
    t = np.array([(d - start).days for d in datum], dtype=float) / 30.0
    wd = pd.to_datetime(pd.Series(datum)).dt.dayofweek.to_numpy()
    spalten = [np.ones_like(t), t] + ([t ** 2] if quadratisch else [])
    spalten += [(wd == k).astype(float) for k in range(1, 5)]
    return np.column_stack(spalten)


def _ols(X, y):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    y_hat = X @ beta
    r2 = 1 - ((y - y_hat) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return beta, r2


def _metriken(y, y_hat):
    fehler = np.abs(y - y_hat)
    return {"mae": float(fehler.mean()), "mape": float((fehler / np.maximum(y, 1)).mean())}


def modellvergleich(ts):
    zeilen, prognosen = [], []
    for standort, g in ts.groupby("standort"):
        g = g.sort_values("datum")
        start = g["datum"].min()
        train, test = g[g["datum"] < TEST_AB], g[g["datum"] >= TEST_AB]
        y_tr, y_te = train["bedarf"].to_numpy(float), test["bedarf"].to_numpy(float)

        letzte_woche = train.tail(5).set_index("wochentag")["bedarf"]
        naiv = test["wochentag"].map(letzte_woche).to_numpy(float)
        zeilen.append({"standort": standort, "modell": "saisonal-naiv", "r2_train": None, **_metriken(y_te, naiv)})
        prognosen.append(test.assign(modell="saisonal-naiv", prognose=naiv))

        for name, quad in [("linear", False), ("quadratisch", True)]:
            beta, r2 = _ols(_design(train["datum"], start, quad), y_tr)
            y_hat = _design(test["datum"], start, quad) @ beta
            zeilen.append({"standort": standort, "modell": name, "r2_train": r2, **_metriken(y_te, y_hat)})
            prognosen.append(test.assign(modell=name, prognose=y_hat))
    return pd.DataFrame(zeilen), pd.concat(prognosen, ignore_index=True)


def verfuegbarkeitsquote(e, vertraege_geprueft):
    """Anteil der vertraglich aktiven Personen, die an Engpasstagen tatsächlich eingesetzt wurden."""
    b = e[~e["dq_r02"] & ~e["open_shift"] & ~e["dq_r04"] & e["standort"].notna()]
    eingesetzt = b.groupby(["standort", "datum"])["mitarbeiter_id"].nunique()
    offen = e[e["open_shift"]].groupby(["standort", "datum"]).size()
    quoten = []
    for (standort, tag) in offen.index:
        aktiv = ((vertraege_geprueft["standort"] == standort)
                 & (vertraege_geprueft["vertragsbeginn"] <= tag) & (vertraege_geprueft["vertragsende"] >= tag)).sum()
        if aktiv:
            quoten.append(eingesetzt.get((standort, tag), 0) / aktiv)
    return float(np.mean(quoten)) if quoten else 0.9


def prognose_dezember(ts, vergleich, vertraege_geprueft, quote):
    zeilen = []
    tage = [date(2025, 12, 1) + timedelta(days=i) for i in range(31)]
    tage = [d for d in tage if d.weekday() < 5 and d not in FEIERTAGE_HH]
    for standort, g in ts.groupby("standort"):
        bestes = vergleich[vergleich["standort"] == standort].sort_values("mape").iloc[0]["modell"]
        if bestes == "saisonal-naiv":
            letzte = g.sort_values("datum").tail(5).set_index("wochentag")["bedarf"]
            y_hat = np.array([letzte.get(d.weekday(), letzte.mean()) for d in tage], dtype=float)
        else:
            quad = bestes == "quadratisch"
            start = g["datum"].min()
            beta, _ = _ols(_design(g["datum"], start, quad), g["bedarf"].to_numpy(float))
            y_hat = _design(tage, start, quad) @ beta
        for d, y in zip(tage, y_hat):
            aktiv = ((vertraege_geprueft["standort"] == standort)
                     & (vertraege_geprueft["vertragsbeginn"] <= d) & (vertraege_geprueft["vertragsende"] >= d)).sum()
            kapazitaet = aktiv * quote
            zeilen.append({"standort": standort, "datum": d, "modell": bestes, "prognose_bedarf": y,
                           "aktive_vertraege": int(aktiv), "kapazitaet": kapazitaet,
                           "unterdeckung": max(0.0, y - kapazitaet)})
    return pd.DataFrame(zeilen)
