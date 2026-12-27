"""Download one station's daily record and check that it is good enough to use."""
import calendar
import io

import numpy as np
import pandas as pd

from .net import fetch

API = "https://www.ncei.noaa.gov/access/services/data/v1"
MIRROR = "https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{}.csv"
ELEMENTS = ["TMAX", "TMIN", "PRCP", "SNOW"]

MIN_DAY_SHARE = 0.90     # a year (or season) counts only if 90% of its days were recorded
MIN_MONTH_DAYS = 20      # ...and no month is mostly missing, which would bias an annual mean
MIN_YEAR_SHARE = 0.90    # a station counts only if 90% of its years pass


def parse_api(text, station_id=None):
    """NCEI Access Data Service CSV, already in degrees F and inches."""
    df = pd.read_csv(io.StringIO(text), low_memory=False)
    if station_id and (df.empty or not df["STATION"].eq(station_id).fillna(False).all()):
        raise ValueError("Unexpected NOAA station in daily summaries")
    out = pd.DataFrame({"DATE": pd.to_datetime(df["DATE"])})
    for e in ELEMENTS:
        v = pd.to_numeric(df[e], errors="coerce") if e in df else pd.Series(np.nan, index=df.index)
        flags = df.get(e + "_ATTRIBUTES")
        if flags is not None:      # "measurement,quality,source": a quality letter means NOAA's check failed
            q = flags.fillna("").astype(str).str.split(",").str[1].fillna("").str.strip()
            v = v.where(q == "")
        out[e] = v.astype(float)
    return out


def parse_mirror(text, us, station_id=None):
    """GHCN by-station CSV: tenths of a degree C, tenths of a mm, mm."""
    df = pd.read_csv(io.StringIO(text), header=None, dtype=str, usecols=range(6),
                     names=["ID", "DATE", "E", "V", "M", "Q"], low_memory=False)
    df = df[df.E.isin(ELEMENTS) & df.Q.fillna("").str.strip().eq("")]
    if station_id and (df.empty or not df.ID.eq(station_id).fillna(False).all()):
        raise ValueError("Unexpected NOAA station in mirror data")
    w = df.assign(V=df.V.astype(float), DATE=pd.to_datetime(df.DATE)).pivot_table(
        index="DATE", columns="E", values="V").reindex(columns=ELEMENTS)
    digits = 0 if us else 1    # US observers record whole degrees F
    for e in ("TMAX", "TMIN"):
        w[e] = (w[e] * 0.18 + 32).round(digits)
    w["PRCP"] = (w.PRCP / 254).round(2)
    w["SNOW"] = (w.SNOW / 25.4).round(1)
    return w.reset_index().rename_axis(columns=None)


def download(station_id, start, end):
    """Daily data from December before `start` (needed for the first winter) to `end`."""
    first, last = f"{start - 1}-12-01", f"{end}-12-31"
    try:
        text = fetch(API, {"dataset": "daily-summaries", "stations": station_id, "startDate": first,
                           "endDate": last, "dataTypes": ",".join(ELEMENTS), "units": "standard",
                           "includeAttributes": "true", "format": "csv"}, timeout=300)
        df = parse_api(text, station_id)
    except (ConnectionError, KeyError, ValueError):
        df = parse_mirror(fetch(MIRROR.format(station_id), timeout=300), station_id.startswith("US"), station_id)
    df = df[(df.DATE >= first) & (df.DATE <= last)]
    return df.drop_duplicates("DATE").sort_values("DATE").reset_index(drop=True)


def complete_years(df, columns, start, end):
    """Years in which all `columns` were recorded on enough days, in every month."""
    ok = df.dropna(subset=columns)
    y, m = ok.DATE.dt.year, ok.DATE.dt.month
    counts = ok.groupby([y.rename("y"), m.rename("m")]).size().unstack(fill_value=0).reindex(columns=range(1, 13), fill_value=0)
    good = [int(yr) for yr, row in counts.iterrows()
            if start <= yr <= end and row.min() >= MIN_MONTH_DAYS
            and row.sum() >= MIN_DAY_SHARE * (366 if calendar.isleap(int(yr)) else 365)]
    return good


def reliability(df, columns, start, end):
    """(is it usable, one-line reason, list of complete years)."""
    good = complete_years(df, columns, start, end)
    total = end - start + 1
    text = f"{len(good)} of {total} years are complete"
    if len(good) < MIN_YEAR_SHARE * total:
        return False, text, good
    decade = 10
    if sum(y > end - decade for y in good) < 8 or sum(y < start + decade for y in good) < 8:
        return False, text + ", but too many gaps fall at one end of the record", good
    return True, text, good
