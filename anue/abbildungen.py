"""Abbildungen (statische PNGs, ergänzend zum Tableau-Dashboard)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

AMPEL = {"erreicht": "#7f1d1d", "rot": "#dc2626", "gelb": "#f59e0b", "grün": "#16a34a", "unbekannt": "#9ca3af"}
STANDORT_FARBE = {"HH-Lager1": "#2563eb", "HH-Lager2": "#f97316"}

plt.rcParams.update({"font.family": "Arial", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def _speichern(fig, ordner, name):
    fig.tight_layout()
    fig.savefig(os.path.join(ordner, name), dpi=200)
    plt.close(fig)


def erzeuge(ordner, ts, prognosen_test, dezember, dq_uebersicht, radar, open_shift_monat, auslastung_monat):
    os.makedirs(ordner, exist_ok=True)

    # 1) Bedarfszeitreihe mit Hold-out-Prognose und Dezember-Fortschreibung
    fig, axes = plt.subplots(2, 1, figsize=(8, 5.2), sharex=True)
    for ax, (standort, g) in zip(axes, ts.groupby("standort")):
        g = g.sort_values("datum")
        ax.plot(pd.to_datetime(g["datum"]), g["bedarf"], color="#9ca3af", lw=0.8, label="Ist-Bedarf")
        ax.plot(pd.to_datetime(g["datum"]), g["bedarf"].rolling(5, min_periods=1).mean(),
                color=STANDORT_FARBE[standort], lw=1.6, label="gleitender Ø (5 Tage)")
        d = dezember[dezember["standort"] == standort]
        ax.plot(pd.to_datetime(d["datum"]), d["prognose_bedarf"], "--", color="#111827", lw=1.3,
                label=f"Prognose Dez. ({d['modell'].iloc[0]})")
        ax.plot(pd.to_datetime(d["datum"]), d["kapazitaet"], ":", color="#dc2626", lw=1.3, label="verfügbare Kapazität")
        ax.axvline(pd.Timestamp("2025-11-01"), color="#6b7280", lw=0.6)
        ax.set_title(standort, loc="left", fontsize=9, fontweight="bold")
        ax.set_ylabel("Schichten / Tag")
        ax.legend(fontsize=7, ncol=4, loc="upper left", frameon=False)
    _speichern(fig, ordner, "abb_bedarf_prognose.png")

    # 2) DQ-Quoten je Regel
    d = dq_uebersicht.sort_values("anzahl")
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.barh(d["regel_id"] + "  " + d["regel"], d["anzahl"], color="#2563eb")
    for y, (n, q) in enumerate(zip(d["anzahl"], d["quote"])):
        ax.text(n + 0.5, y, f"{n} ({q:.1%})", va="center", fontsize=7)
    ax.set_xlabel("betroffene Datensätze")
    _speichern(fig, ordner, "abb_dq_regeln.png")

    # 3) Fristen-Radar
    r = radar.sort_values("resttage_hoechstueberlassung").head(12)
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4), sharey=True)
    for ax, spalte, ampel, titel in [
        (axes[0], "resttage_equal_pay", "ampel_equal_pay", "Resttage bis Equal Pay"),
        (axes[1], "resttage_hoechstueberlassung", "ampel_hoechstueberlassung", "Resttage bis Höchstüberlassung"),
    ]:
        ax.barh(r["mitarbeiter_id"], r[spalte], color=[AMPEL[a] for a in r[ampel]])
        for y, (wert, status) in enumerate(zip(r[spalte], r[ampel])):
            ax.text(wert + (4 if wert >= 0 else -4), y, f"{wert} ({status})", va="center",
                    ha="left" if wert >= 0 else "right", fontsize=6.5)
        ax.margins(x=0.25)
        ax.axvline(0, color="#111827", lw=0.6)
        ax.set_title(titel, loc="left", fontsize=9, fontweight="bold")
    axes[0].invert_yaxis()
    _speichern(fig, ordner, "abb_fristen_radar.png")

    # 4) Open-Shift-Ratio je Monat
    p = open_shift_monat.pivot(index="monat", columns="standort", values="open_shift_ratio")
    fig, ax = plt.subplots(figsize=(7, 2.8))
    for s in p.columns:
        ax.plot(p.index, p[s] * 100, marker="o", color=STANDORT_FARBE.get(s), label=s)
    ax.set_ylabel("Open-Shift-Ratio in %")
    ax.legend(frameon=False, fontsize=7)
    _speichern(fig, ordner, "abb_open_shift.png")

    # 5) Auslastung je Standort und Monat
    p = auslastung_monat.pivot(index="monat", columns="standort", values="auslastung")
    fig, ax = plt.subplots(figsize=(7, 2.8))
    for s in p.columns:
        ax.plot(p.index, p[s] * 100, marker="o", color=STANDORT_FARBE.get(s), label=s)
    ax.axhline(100, color="#6b7280", lw=0.6, ls="--")
    ax.set_ylabel("Auslastung in %")
    ax.legend(frameon=False, fontsize=7)
    _speichern(fig, ordner, "abb_auslastung.png")

    # 6) Modellvergleich Hold-out November
    fig, axes = plt.subplots(1, 2, figsize=(8, 2.8), sharey=True)
    for ax, (standort, g) in zip(axes, prognosen_test.groupby("standort")):
        ist = g[g["modell"] == "linear"].sort_values("datum")
        ax.plot(pd.to_datetime(ist["datum"]), ist["bedarf"], color="#111827", lw=1.4, label="Ist")
        for modell, farbe in [("saisonal-naiv", "#9ca3af"), ("linear", "#2563eb"), ("quadratisch", "#f97316")]:
            m = g[g["modell"] == modell].sort_values("datum")
            ax.plot(pd.to_datetime(m["datum"]), m["prognose"], lw=1, color=farbe, label=modell)
        ax.set_title(f"{standort} – Hold-out Nov. 2025", loc="left", fontsize=9, fontweight="bold")
        ax.tick_params(axis="x", labelrotation=45, labelsize=7)
    axes[0].legend(frameon=False, fontsize=7)
    _speichern(fig, ordner, "abb_modellvergleich.png")
