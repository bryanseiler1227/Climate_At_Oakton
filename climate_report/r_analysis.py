"""Run the report's portable R script and load its results for document rendering."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from .analysis import Results, Trend
from .data import ELEMENTS, MIN_DAY_SHARE, MIN_MONTH_DAYS, MIN_YEAR_SHARE


SCRIPT_NAME = "climate_analysis.R"
SCRIPT_BODY = Path(__file__).with_name("r") / "analysis.R"


def run(df, start, end, site, station, out):
    rscript = shutil.which("Rscript")
    if not rscript:
        raise RuntimeError("Rscript is required for the website. Install R and add it to PATH.")

    out.mkdir(parents=True, exist_ok=True)
    if "STATION" in df and not df.STATION.eq(station.station_id).fillna(False).all():
        raise ValueError("Station data does not match the selected NOAA station.")
    daily = df[["DATE", *ELEMENTS]].assign(STATION=station.station_id)
    daily.to_csv(out / "station_data.csv", index=False)
    script = out / SCRIPT_NAME
    script.write_text(
        "# Local Climate Report statistical analysis\n"
        "# Run: Rscript climate_analysis.R\n"
        "# Keep station_data.csv beside this script.\n\n"
        f"site_name <- {json.dumps(site.name, ensure_ascii=False)}\n"
        f"station_id <- {json.dumps(station.station_id, ensure_ascii=False)}\n"
        f"station_name <- {json.dumps(station.label, ensure_ascii=False)}\n"
        f"start_year <- {start}L\n"
        f"end_year <- {end}L\n"
        f"southern_hemisphere <- {'TRUE' if site.southern else 'FALSE'}\n"
        f"min_day_share <- {MIN_DAY_SHARE}\n"
        f"min_month_days <- {MIN_MONTH_DAYS}L\n"
        f"min_year_share <- {MIN_YEAR_SHARE}\n\n"
        + SCRIPT_BODY.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    try:
        subprocess.run(
            [rscript, "--vanilla", os.fspath(script.resolve())],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=True, timeout=60,
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"R analysis failed: {exc.stderr.strip()}") from exc

    results_dir = out / "r_results"
    fits = pd.read_csv(results_dir / "trends.csv").set_index("metric")
    series = pd.read_csv(results_dir / "annual_series.csv")
    coverage = pd.read_csv(results_dir / "coverage.csv").set_index("metric")["reason"]

    trends = {}
    for metric, group in series.groupby("metric"):
        row = fits.loc[metric]
        observations = group.set_index("year")["value"]
        trends[metric] = Trend(observations, row.slope, row.intercept, row.r, row.r2, row.p, row.stderr)

    available = set(trends["annual"].series.index)
    return Results(
        start, end, end - (end - start) // 2, end + 25,
        annual=trends["annual"], recent=trends["recent"], cold=trends["cold"],
        heat=trends["heat"], frost_free=trends["frost_free"],
        deciles={d: trends[f"decile_{d}"] for d in range(10, 100, 10)},
        seasons={s: trends[f"season_{s}"] for s in ("Winter", "Spring", "Summer", "Fall")},
        precip=trends.get("precip"), heavy=trends.get("heavy"), snow=trends.get("snow"),
        notes={
            "temp_years": len(available), "years": end - start + 1,
            "missing_years": sorted(set(range(start, end + 1)) - available),
            "precip": coverage["precip"], "snow": coverage["snow"], "r_analysis": True,
        },
    )
