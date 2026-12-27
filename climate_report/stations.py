"""Find weather stations: nearest international airport first, then everything else.

Station list and inventory: NOAA GHCN-Daily. Airport list: OurAirports.
"""
import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .net import fetch, fetch_first

NOAA = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/"
AWS = "https://noaa-ghcn-pds.s3.amazonaws.com/"
AIRPORTS = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"

AIRPORT_NAME = re.compile(r"\b(?:AP|ARPT|AIRPORT|INTL|INTERNATIONAL|FLD|FIELD|AFB)\b")
TEMP_INVENTORY_ROW = re.compile(r"^[^\n]{31}(?:TMAX|TMIN)[^\n]*", re.MULTILINE)
MATCH_MILES = 3.5       # a station this close to an airport's centre can be the airport's station
RADII = (75, 150)       # search this far, then widen


@dataclass
class Candidate:
    station_id: str
    station_name: str
    lat: float
    lon: float
    distance: float
    airport: str = ""
    kind: str = "weather station"       # international airport / airport / weather station
    first_year: int = 0
    last_year: int = 0

    @property
    def label(self):
        return self.airport or pretty(self.station_name)

    @property
    def short(self):
        """'Chicago O'Hare International Airport' -> 'Chicago O'Hare' for running text."""
        s = re.sub(r"\s*\([^)]*\)", "", self.label)
        return re.sub(r"\s+(International|Regional|Municipal|Intercontinental)?\s*(Airport|Airfield)$", "", s).strip()


@dataclass
class Search:
    candidates: list = field(default_factory=list)
    log: list = field(default_factory=list)


def pretty(name):
    name = re.sub(r"\bAP\b", "Airport", name.title().replace(" Ap", " Airport"))
    return re.sub(r"\bIntl\b", "International", name)


def distances(lat, lon, lats, lons):
    p1, p2 = np.radians(lat), np.radians(np.asarray(lats, float))
    dl = np.radians(np.asarray(lons, float) - lon)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(a))


def parse_stations(text):
    df = pd.read_fwf(io.StringIO(text), header=None, dtype=str,
                     colspecs=[(0, 11), (12, 20), (21, 30), (38, 40), (41, 71)],
                     names=["id", "lat", "lon", "state", "name"])
    return df.assign(lat=df.lat.astype(float), lon=df.lon.astype(float), name=df.name.fillna(""))


def parse_inventory(text):
    """First and last year in which each station reported BOTH daily highs and lows."""
    rows = []
    for match in TEMP_INVENTORY_ROW.finditer(text):
        line = match[0]
        rows.append((line[:11], line[31:35], int(line[36:40]), int(line[41:45])))
    df = pd.DataFrame(rows, columns=["id", "element", "first", "last"])
    g = df.groupby("id").agg(n=("element", "nunique"), first=("first", "max"), last=("last", "min"))
    return g[g.n == 2].drop(columns="n").reset_index()


def load_airports():
    a = pd.read_csv(io.StringIO(fetch(AIRPORTS)), usecols=["name", "type", "latitude_deg", "longitude_deg"],
                    low_memory=False, keep_default_na=False)
    a = a[a.type.isin(["large_airport", "medium_airport", "small_airport"])]
    # Outside the US many international airports do not carry the word (London Heathrow), so
    # OurAirports' "large_airport" class counts as international too.
    intl = (a.name.str.contains("International", case=False) & (a.type != "small_airport")) | (a.type == "large_airport")
    return a.assign(intl=intl)[["name", "type", "latitude_deg", "longitude_deg", "intl"]]


def load_ghcn():
    st = parse_stations(fetch_first([NOAA + "ghcnd-stations.txt", AWS + "ghcnd-stations.txt"]))
    inv = parse_inventory(fetch_first([NOAA + "ghcnd-inventory.txt", AWS + "ghcnd-inventory.txt"]))
    return st.merge(inv, on="id")


def find(site, start, end, ghcn, airports):
    """Rank usable stations. `log` records what was considered, for the user and the report."""
    out = Search()
    g = ghcn.assign(dist=distances(site.lat, site.lon, ghcn.lat, ghcn.lon))
    g = g[g.dist <= RADII[-1]]
    covers = (g["first"] <= start) & (g["last"] >= end)
    a = airports.assign(dist=distances(site.lat, site.lon, airports.latitude_deg, airports.longitude_deg))
    a = a[a.dist <= RADII[-1] + 5].sort_values("dist")

    def at_airport(row, pool):
        d = distances(row.latitude_deg, row.longitude_deg, pool.lat, pool.lon)
        near = pool.assign(apd=d)[d <= MATCH_MILES]
        named = near.name.str.contains(AIRPORT_NAME.pattern) | near.id.str.startswith("USW")
        return near[named].sort_values("apd")

    def candidate(s, airport="", kind="weather station"):
        return Candidate(s.id, s["name"], s.lat, s.lon, float(s.dist), airport, kind, int(s["first"]), int(s["last"]))

    usable, used = g[covers], set()

    # Step 1: the single nearest international airport.
    intl = a[a.intl]
    if len(intl):
        first = intl.iloc[0]
        hit = at_airport(first, usable)
        if len(hit):
            out.candidates.append(candidate(hit.iloc[0], first["name"], "international airport"))
            used.add(hit.iloc[0].id)
        else:
            old = at_airport(first, g)
            why = (f"its record only covers {old.iloc[0]['first']}-{old.iloc[0]['last']}" if len(old)
                   else "NOAA has no daily temperature station there")
            out.log.append(f"{first['name']} ({first.dist:.0f} mi) is the nearest international airport, but {why}.")

    # Step 2: every other airport by distance. Step 3: any other station. Then widen the circle.
    inner = 0
    for radius in RADII:
        for _, ap in a[(a.dist > inner) & (a.dist <= radius)].iterrows():
            for _, s in at_airport(ap, usable).head(1).iterrows():
                if s.id not in used:
                    used.add(s.id)
                    out.candidates.append(candidate(s, ap["name"], "international airport" if ap.intl else "airport"))
        rest = usable[(usable.dist > inner) & (usable.dist <= radius)].sort_values("dist")
        for _, s in rest.iterrows():
            if s.id not in used:
                used.add(s.id)
                out.candidates.append(candidate(s))
        inner = radius
    return out
