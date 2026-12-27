"""The statistical tests from Oakton_Climate_Analysis.R, for any station.

R                                    here
lm(y ~ YEAR)                         trend()    ordinary least squares, slope, R2, p
cor(x, y)                            Trend.r
geom_smooth(method = "loess")        loess()    span 0.75, degree 2, tricube weights
quantile(x, p)                       pandas .quantile(p)   (same "type 7" rule as R)
predict(model, YEAR = 2050)          Trend.at(2050)
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from .data import MIN_DAY_SHARE, complete_years, reliability

ALPHA = 0.05


@dataclass
class Trend:
    """One linear regression of an annual series on year."""
    series: pd.Series
    slope: float
    intercept: float
    r: float
    r2: float
    p: float
    stderr: float

    @property
    def sig(self):
        return bool(self.p < ALPHA)

    @property
    def sign(self):
        return 0 if not self.sig else (1 if self.slope > 0 else -1)

    @property
    def resid_sd(self):
        x = self.series.index.values.astype(float)
        return float(np.sqrt(((self.series.values - self.at(x)) ** 2).sum() / (len(x) - 2)))

    def at(self, year):
        return self.intercept + self.slope * np.asarray(year, float)

    def slope_ci(self):
        t = stats.t.ppf(0.975, len(self.series) - 2)
        return self.slope - t * self.stderr, self.slope + t * self.stderr

    def band(self, years):
        """95% confidence interval of the fitted line (the grey ribbon in ggplot)."""
        x = self.series.index.values.astype(float)
        se = self.resid_sd * np.sqrt(1 / len(x) + (years - x.mean()) ** 2 / ((x - x.mean()) ** 2).sum())
        t = stats.t.ppf(0.975, len(x) - 2)
        return self.at(years) - t * se, self.at(years) + t * se


def trend(series):
    s = series.dropna().astype(float)
    if s.nunique() < 2:      # e.g. 365 frost-free days every year: no slope to test
        v = float(s.iloc[0])
        return Trend(s, 0.0, v, 0.0, 0.0, 1.0, 0.0)
    f = stats.linregress(s.index.values.astype(float), s.values)
    return Trend(s, f.slope, f.intercept, f.rvalue, f.rvalue ** 2, f.pvalue, f.stderr)


def loess(series, at=None, span=0.75, band=False):
    """Local quadratic regression with tricube weights: R's loess() defaults."""
    s = series.dropna()
    x, y = s.index.values.astype(float), s.values.astype(float)
    at = x if at is None else np.asarray(at, float)
    n, q = len(x), int(np.floor(len(x) * span + 1e-5))

    def weights(points):
        rows = []
        for x0 in points:
            d = np.abs(x - x0)
            h = np.sort(d)[q - 1]
            w = np.where(d < h, (1 - (d / h) ** 3) ** 3, 0)
            X = np.column_stack([np.ones(n), x - x0, (x - x0) ** 2])
            XtW = X.T * w
            rows.append(np.linalg.solve(XtW @ X, XtW)[0])
        return np.array(rows)

    L = weights(at)
    fit = L @ y
    if not band:
        return fit
    R = np.eye(n) - weights(x)
    M = R @ R.T
    d1, d2 = np.trace(M), np.trace(M @ M)
    sigma = np.sqrt(((R @ y) ** 2).sum() / d1)
    half = stats.t.ppf(0.975, d1 ** 2 / d2) * sigma * np.sqrt((L ** 2).sum(axis=1))
    return fit, fit - half, fit + half


def season_names(southern):
    """DJF is winter in the north and summer in the south."""
    if southern:
        return {"DJF": "Summer", "MAM": "Fall", "JJA": "Winter", "SON": "Spring"}
    return {"DJF": "Winter", "MAM": "Spring", "JJA": "Summer", "SON": "Fall"}


def seasonal_means(df, start, end, southern=False):
    """Season averages; December belongs to the following year's season, as in the paper."""
    d = df.dropna(subset=["TMAX", "TMIN"])
    month = d.DATE.dt.month
    block = month.map({12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
                       6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"})
    year = d.DATE.dt.year + (month == 12)
    g = ((d.TMAX + d.TMIN) / 2).groupby([block.rename("s"), year.rename("y")])
    mean, count = g.mean(), g.size()
    names = season_names(southern)
    result = {}
    for b in ("DJF", "MAM", "JJA", "SON"):
        ok = count[b] >= MIN_DAY_SHARE * 90
        result[names[b]] = mean[b][ok].loc[start:end]
    return {s: result[s] for s in ("Winter", "Spring", "Summer", "Fall")}


@dataclass
class Results:
    start: int
    end: int
    recent_start: int
    proj_year: int
    annual: Trend
    recent: Trend
    cold: Trend
    heat: Trend
    frost_free: Trend
    deciles: dict
    seasons: dict
    precip: Trend = None
    heavy: Trend = None
    snow: Trend = None
    notes: dict = None

    @property
    def span(self):
        return self.end - self.start

    @property
    def ahead(self):
        return self.proj_year - self.end


def run(df, start, end, southern=False):
    """Every test in the paper. Assumes the station already passed reliability()."""
    span = end - start
    recent_start = end - span // 2
    temp_years = complete_years(df, ["TMAX", "TMIN"], start, end)
    t = df[df.DATE.dt.year.isin(temp_years)].dropna(subset=["TMAX", "TMIN"])
    g = t.groupby(t.DATE.dt.year)
    mean = ((t.TMAX + t.TMIN) / 2).groupby(t.DATE.dt.year).mean()

    # Share of recorded days above 32F, times days in the year: a few missing days do not look like frost.
    length = pd.Series({y: 366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365 for y in temp_years})
    frost_free = g.TMIN.apply(lambda s: (s > 32).mean()) * length

    r = Results(
        start, end, recent_start, end + 25,
        annual=trend(mean), recent=trend(mean.loc[recent_start:]),
        cold=trend(g.TMIN.quantile(0.05)), heat=trend(g.TMAX.quantile(0.95)),
        frost_free=trend(frost_free),
        deciles={d * 10: trend(g.TMAX.quantile(d / 10)) for d in range(1, 10)},
        seasons={k: trend(v) for k, v in seasonal_means(df, start, end, southern).items()},
        notes={"temp_years": len(temp_years), "years": span + 1,
               "missing_years": [y for y in range(start, end + 1) if y not in temp_years]})

    ok, why, years = reliability(df, ["PRCP"], start, end)
    r.notes["precip"] = why
    if ok:
        p = df[df.DATE.dt.year.isin(years)]
        r.precip = trend(p.groupby(p.DATE.dt.year).PRCP.sum())
        r.heavy = trend(p.groupby(p.DATE.dt.year).PRCP.apply(lambda s: (s >= 1.0).sum()))
    ok, why, years = reliability(df, ["SNOW"], start, end)
    r.notes["snow"] = why
    if ok:
        p = df[df.DATE.dt.year.isin(years)]
        r.snow = trend(p.groupby(p.DATE.dt.year).SNOW.sum())
    return r
