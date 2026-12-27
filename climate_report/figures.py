"""The 13 figures from the paper, in the same ggplot theme_minimal look."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .analysis import loess

BLUE, RED, GREEN, ORANGE = "steelblue", "firebrick", "darkgreen", "darkorange"
SEASON = {"Winter": BLUE, "Spring": "mediumseagreen", "Summer": RED, "Fall": ORANGE}
DOTS = (0, (1, 1.6))

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "Liberation Sans", "DejaVu Sans"],
    "axes.edgecolor": "none", "axes.grid": True, "grid.color": "#ebebeb", "axes.axisbelow": True,
    "xtick.color": "#4d4d4d", "ytick.color": "#4d4d4d", "xtick.major.size": 0, "ytick.major.size": 0,
    "font.size": 9.5, "savefig.dpi": 200})


def make_all(res, site, station, folder):
    """Draw every figure that applies. Returns {key: path}."""
    folder.mkdir(parents=True, exist_ok=True)
    paths, near, period = {}, f"Near {site}", f"({res.start}-{res.end})"
    x = np.arange(res.start, res.end + 1)

    def draw(key, title, ylabel, body, note="", legend=None):
        fig, ax = plt.subplots(figsize=(6.5, 4))
        body(ax)
        sub = f"Source: NOAA | Station: {station}"
        size = min(11.5, 11.5 * 78 / max(len(title), 1))
        ax.text(0, 1.085, title, transform=ax.transAxes, fontsize=size)
        ax.text(0, 1.025, sub + (f" | {note}" if note else ""), transform=ax.transAxes,
                fontsize=min(8.5, 8.5 * 108 / len(sub + note)))
        ax.set_xlabel("Year")
        ax.set_ylabel(ylabel)
        if legend:
            ax.legend(title=legend, frameon=False, loc="center left", bbox_to_anchor=(1, 0.5))
        path = folder / f"{key}.png"
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        paths[key] = path

    def points(ax, t, **k):
        ax.scatter(t.series.index, t.series.values, s=k.get("s", 18), color=k.get("color", BLUE),
                   alpha=k.get("alpha", 1), linewidths=0, zorder=3)

    def line(ax, t, color=RED, band=False, a=res.start, b=res.end, **k):
        xs = np.linspace(a, b, 60)
        if band:
            ax.fill_between(xs, *t.band(xs), color="#999999", alpha=0.4, linewidth=0)
        ax.plot(xs, t.at(xs), color=color, **{"lw": 1.7, **k})

    def smooth(ax, t, color=RED, band=False, **k):
        xs = np.linspace(t.series.index.min(), t.series.index.max(), 100)
        if band:
            fit, lo, hi = loess(t.series, xs, band=True)
            ax.fill_between(xs, lo, hi, color="#999999", alpha=0.4, linewidth=0)
        else:
            fit = loess(t.series, xs)
        ax.plot(xs, fit, color=color, **{"lw": 1.7, **k})

    def boundary(ax):
        ax.axvline(res.end, color="#7f7f7f", ls=":", lw=1)
        ax.text(res.end + 1, 0.03, str(res.end), color="#7f7f7f", transform=ax.get_xaxis_transform())

    F, T = "Temperature (F)", "Average Temperature (F)"
    annual = f"Annual Average Temperature {near}"

    draw("annual", f"{annual} {period}", T, lambda ax: (points(ax, res.annual), line(ax, res.annual, band=True)))
    draw("loess", f"{annual} {period}", T, lambda ax: (points(ax, res.annual), smooth(ax, res.annual, band=True)))
    draw("recent", f"{annual} ({res.recent_start}-{res.end})", T,
         lambda ax: (points(ax, res.recent), line(ax, res.recent, band=True, a=res.recent_start)))

    def dual(ax):
        points(ax, res.annual)
        line(ax, res.annual, b=res.proj_year, label=f"{res.span}-Year Model")
        line(ax, res.recent, ORANGE, b=res.proj_year, ls="--", label=f"{res.end - res.recent_start}-Year Model")
        boundary(ax)
    draw("projection", f"{annual} with Dual {res.proj_year} Projection", T, dual, legend="Projection")

    draw("cold", f"Annual Cold Threshold (5th Percentile) {near} {period}", F,
         lambda ax: (points(ax, res.cold), line(ax, res.cold), smooth(ax, res.cold, GREEN)),
         "Red = Linear | Green = LOESS")
    draw("cold_projection", f"Annual Cold Threshold {near} with {res.proj_year} Projection", F,
         lambda ax: (points(ax, res.cold), line(ax, res.cold, b=res.proj_year, ls="--", lw=1.2), boundary(ax)))

    if res.frost_free.series.nunique() > 1:
        days = "Number of Days Where TMIN > 32°F"
        draw("frost", f"Annual Frost-Free Days {near} {period}", days,
             lambda ax: (points(ax, res.frost_free), line(ax, res.frost_free, band=True),
                         smooth(ax, res.frost_free, ls=DOTS, lw=2)), "Solid = Linear | Dotted = LOESS")
        draw("frost_projection", f"Annual Frost-Free Days {near} with {res.proj_year} Projection", days,
             lambda ax: (points(ax, res.frost_free), line(ax, res.frost_free),
                         line(ax, res.frost_free, a=res.end, b=res.proj_year, ls="--"),
                         smooth(ax, res.frost_free, ls=DOTS, lw=2), boundary(ax)), "Dashed = Projection")

    draw("heat", f"Annual Heat Threshold (95th Percentile) {near} {period}", F,
         lambda ax: (points(ax, res.heat), smooth(ax, res.heat, band=True), line(ax, res.heat, GREEN)),
         "Red = LOESS | Green = Linear")

    def dec(ax):
        colors = plt.get_cmap("plasma")(np.linspace(0, 0.92, 9))
        for c, (d, t) in zip(colors[::-1], reversed(res.deciles.items())):
            points(ax, t, s=6, color=c, alpha=0.4)
            line(ax, t, c, label=f"{d}th")
    draw("deciles", f"Daily High Temperature Deciles {near} {period}", F, dec, "Lines = Linear", legend="Percentile")

    warm_first = sorted(res.seasons, key=lambda s: -res.seasons[s].series.mean())

    def seasons(ax):
        for s in warm_first:
            points(ax, res.seasons[s], s=11, color=SEASON[s], alpha=0.6)
            smooth(ax, res.seasons[s], SEASON[s], label=s)
            line(ax, res.seasons[s], SEASON[s], ls="--", lw=1.2)
    draw("seasons", f"Seasonal Temperature Trends {near} {period}", T, seasons,
         "Solid = LOESS | Dashed = Linear", legend="Season")

    def seasons_proj(ax):
        for s in warm_first:
            points(ax, res.seasons[s], s=11, color=SEASON[s], alpha=0.6)
            line(ax, res.seasons[s], SEASON[s], lw=1.4, label=s)
            line(ax, res.seasons[s], SEASON[s], a=res.end, b=res.proj_year, ls="--", lw=1.4)
        boundary(ax)
    draw("seasons_projection", f"Seasonal Temperature Trends {near} with {res.proj_year} Projections", T, seasons_proj,
         "Dashed = Projection", legend="Season")

    if res.precip:
        draw("precip", f"Annual Total Precipitation {near} {period}", "Total Precipitation (inches)",
             lambda ax: (points(ax, res.precip), line(ax, res.precip, band=True),
                         smooth(ax, res.precip, ls=DOTS, lw=2)), "Solid = Linear | Dotted = LOESS")
    return paths
