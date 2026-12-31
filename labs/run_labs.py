"""Power engineering labs with the synthetic CSVs from ee-open-data-samples.

Run from any directory. The three modules use NumPy. Plotting requires Matplotlib.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
for slug in ("fft-thd", "pv-daily-features", "load-curve-dnn-fit"):
    sys.path.insert(0, str(HERE.parent / "tools" / slug / "python"))

from fft_thd import fft_thd
from pv_daily_features import pv_daily_features
from load_curve_dnn_fit import load_curve_dnn_fit


def sample(root, slug):
    flat = Path(root) / f"{slug}.csv"
    return flat if flat.is_file() else Path(root) / slug / "data.csv"


def harmonics(data=DATA, *, order=7):
    return fft_thd(sample(data, "harmonic-waveform"), f0=50, n_harmonics=order)


def solar(data=DATA, *, ramp_minutes=15):
    return {
        name: pv_daily_features(
            sample(data, "pv-daily"), power_col=name + "_p_kw",
            p_rated_kw=500, ramp_minutes=ramp_minutes,
        ).days[0]
        for name in ("sunny", "cloudy", "overcast")
    }


def load_fit(data=DATA, *, sector="residential", hidden=8, seed=0):
    return load_curve_dnn_fit(
        sample(data, "load-daily"), power_col=sector + "_p_kw",
        degree=5, hidden=hidden, epochs=2000, seed=seed, normalize="peak",
    )


INK = "#112f46"
MUTED = "#466278"
TEAL = "#00796d"
BLUE = "#305bb9"
AMBER = "#bb501a"
GRID = "#dce5ec"


def _panel(number, title, context):
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(11, 4.45), facecolor="white")
    fig.text(.065, .913, f"EE LAB    /    {number}", color=TEAL, weight="bold", size=10)
    fig.text(.952, .913, "SYNTHETIC DATA", color=MUTED, ha="right", size=9)
    fig.text(.065, .818, title, color=INK, weight="bold", size=19)
    fig.text(.065, .753, context, color=MUTED, size=11)
    return fig


def _axes(fig, pos, xlabel="", ylabel=""):
    ax = fig.add_axes(pos, facecolor="white")
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.tick_params(length=0, pad=6, labelsize=10, colors=MUTED)
    ax.set_xlabel(xlabel, labelpad=8, color=INK, size=10)
    ax.set_ylabel(ylabel, labelpad=7, color=INK, size=10)
    return ax


def plot_harmonics(wave):
    fig = _panel("01", f"Current distortion  /  {wave.thd_percent:.2f}% THD",
                 f"{wave.n_samples:,} samples at {wave.fs / 1000:g} kHz    ·    "
                 f"50 Hz fundamental    ·    harmonic orders 2 to {wave.n_harmonics}")
    ax = _axes(fig, [.084, .17, .425, .475], "Time (ms)", "Current (A)")
    ax.plot(1000 * wave.time, wave.signal, color=TEAL, lw=1.85, label="Sample")
    fund = wave.harmonics[0]
    y = fund.amplitude * np.sin(2 * np.pi * wave.f0 * wave.time + fund.phase_rad)
    ax.plot(1000 * wave.time, y, color=INK, lw=1.25, ls="--", label="Fundamental")
    ax.set(xlim=(0, 40), xticks=[0, 10, 20, 30, 40], ylim=(-145, 145))
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.17), ncol=2,
              frameon=False, fontsize=10, borderaxespad=0)
    ax = _axes(fig, [.610, .17, .343, .475], "Harmonic order", "Relative amplitude (%)")
    rows = wave.harmonics[1:]
    vals = [r.percent for r in rows]
    top = int(np.argmax(vals))
    bars = ax.bar([r.order for r in rows], vals, width=.59,
                  color=[AMBER if i == top else BLUE for i in range(len(rows))])
    ax.set_xticks([r.order for r in rows])
    ax.set_ylim(0, max(vals) * 1.30)
    if len(rows) <= 10:
        ax.bar_label(bars, labels=[f"{v:.1f}" if v >= .1 else "<0.1" for v in vals],
                     padding=5, color=INK, fontsize=10)
    return fig


def plot_solar(days):
    fig = _panel("02", "How much energy does one PV day deliver?",
                 "One 500 kW array    ·    three weather scenarios    ·    15-minute samples")
    ax = _axes(fig, [.083, .17, .47, .475], "Hour of day", "PV output (kW)")
    colors = [TEAL, BLUE, AMBER]
    for ((name, d), color, style) in zip(days.items(), colors, ["-", "--", ":"]):
        ax.plot(d.hour, d.power_kw, style, lw=2.1, color=color, label=name.capitalize())
    ax.set(xlim=(0, 24), xticks=range(0, 25, 4), ylim=(-12, 500))
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.17), ncol=3, frameon=False,
              columnspacing=1.2, fontsize=10, borderaxespad=0)
    ax = _axes(fig, [.68, .17, .268, .475], "Daily energy (kWh)")
    ax.grid(False)
    vals = [day.energy_kwh for day in days.values()]
    bars = ax.barh([key.capitalize() for key in days], vals, height=.42, color=colors)
    ax.set(xlim=(0, 4850), xticks=[0, 2000, 4000])
    ax.invert_yaxis()
    ax.bar_label(bars, labels=[f"{v:,.0f}" for v in vals], color=INK,
                 weight="bold", padding=5, fontsize=10)
    return fig


def plot_fit(fit, sector="residential"):
    fig = _panel("03", f"Fitting a {sector} load curve",
                 f"In-sample RMSE    ·    degree {fit.degree} polynomial  {fit.poly_rmse:.2f} kW"
                 f"    ·    {fit.hidden}-unit MLP  {fit.dnn_rmse:.2f} kW")
    ax = _axes(fig, [.086, .17, .46, .475], "Hour of day", "Demand (kW)")
    ax.scatter(fit.hour, fit.power_kw, s=9, color=INK, label="Data")
    ax.plot(fit.hour, fit.poly_kw, "--", lw=1.7, color=AMBER, label="Polynomial")
    ax.plot(fit.hour, fit.dnn_kw, lw=2, color=TEAL, label="MLP")
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.17), ncol=3, frameon=False,
              fontsize=10, borderaxespad=0)
    ax.set(xlim=(0, 24), xticks=range(0, 25, 4))
    ax = _axes(fig, [.66, .17, .291, .475], "Hour of day", "Fit minus sample (kW)")
    ax.axhline(0, color=INK, lw=1)
    ax.plot(fit.hour, fit.poly_residual_kw, "--", lw=1.35, color=AMBER)
    ax.plot(fit.hour, fit.dnn_residual_kw, lw=1.55, color=TEAL)
    ax.set(xlim=(0, 24), xticks=range(0, 25, 6))
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA,
                        help="A checkout of ee-open-data-samples/datasets or the bundled data folder")
    parser.add_argument("--out", type=Path, default=HERE / "output")
    options = parser.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    wave = harmonics(options.data)
    days = solar(options.data)
    fit = load_fit(options.data)
    print(f"01  THD (H2-H7) = {wave.thd_percent:.4f}% at {wave.fs:.0f} Hz sampling")
    for name, day in days.items():
        print(f"02  PV {name:<8} energy = {day.energy_kwh:.3f} kWh")
    print(f"03  In-sample RMSE, polynomial {fit.poly_rmse:.2f} kW, MLP {fit.dnn_rmse:.2f} kW")
    options.out.mkdir(exist_ok=True, parents=True)
    for slug, figure in (("harmonics", plot_harmonics(wave)), ("solar", plot_solar(days)),
                         ("load-fit", plot_fit(fit))):
        figure.savefig(options.out / f"{slug}.png", dpi=135)
        plt.close(figure)
    print(f"Plots saved in {options.out}")


if __name__ == "__main__":
    main()
