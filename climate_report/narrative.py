"""The report text.

Bryan Seiler's sentences from "Climate at Oakton College" (March 2026), with every number filled in
from the results and every claim (warming / cooling / no trend, faster / slower) chosen by the
statistics. No language model touches this file's output, so the Results section cannot
contain an invented figure. The parts that need local knowledge come from llm.py.
"""
import re
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from .analysis import loess

DEG = "°F"


# ---------- formatting ----------

def signed(v, d=3):
    s = f"{v:+.{d}f}".replace("-", "−")
    return s


def num(v, d=1):
    return f"{v:.{d}f}".replace("-", "−")


def pval(p):
    if p < 0.001:
        return "p < 0.001"
    return f"p = {p:.3f}"


def r2(v):
    return f"{v:.2f}" if v >= 0.0095 else f"{v:.4f}"


def join(items):
    items = list(items)
    if len(items) < 3:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def strength(r):
    a = abs(r)
    word = ("negligible" if a < 0.1 else "weak" if a < 0.3 else "moderate" if a < 0.52
            else "moderate to strong" if a < 0.7 else "strong")
    return word if a < 0.1 else f"{word} {'positive' if r > 0 else 'negative'}"


def article(word):
    return ("an " if word[0].lower() in "aeiou" else "a ") + word


def trend_word(t, up="warming", down="cooling"):
    return up if t.slope > 0 else down


def finding(t, unit=DEG + " per year", up="warming", down="cooling", d=3):
    """'a statistically significant warming trend of +0.077°F per year (R² = 0.34, p < 0.001)'"""
    stats = f"(R² = {r2(t.r2)}, {pval(t.p)})"
    if t.sig:
        return f"a statistically significant {trend_word(t, up, down)} trend of {signed(t.slope, d)}{unit} {stats}"
    return f"no statistically significant trend (slope = {signed(t.slope, d)}{unit}, R² = {r2(t.r2)}, {pval(t.p)})"


@dataclass
class Context:
    site: object
    station: object
    res: object
    author: str
    affiliation: str = ""
    elevation_gap: float = None      # station minus site, feet
    search_log: list = field(default_factory=list)
    llm: dict = None                 # sections written by llm.py, or None

    def __post_init__(self):
        self.name = self.site.name
        self.near = f"near {self.name}"
        self.st = self.station.short if self.station.airport else self.station.label
        r = self.res
        self.period = f"{r.start}–{r.end}"
        self.source = f"Source: NOAA, {self.station.label}."
        self.recent_n = r.end - r.recent_start
        # Which projection is the low one and which the high one
        a, b = float(r.annual.at(r.proj_year)), float(r.recent.at(r.proj_year))
        self.low, self.high = min(a, b), max(a, b)
        self.d50 = r.annual.slope * r.ahead
        self.d25 = r.recent.slope * r.ahead


# ---------- pieces that need a little arithmetic ----------

def loess_shape(res):
    """Compare the pace of the LOESS curve in the last 15 years with the years before."""
    cut = res.end - 15
    first = float(res.annual.series.index.min())
    last = float(res.annual.series.index.max())
    a, b, c = loess(res.annual.series, [first, cut, last])
    before, after = (b - a) / (cut - first), (c - b) / (last - cut)
    return cut, float(before), float(after)


def loess_text(c):
    cut, before, after = loess_shape(c.res)
    rates = (f"averaging {signed(before)}{DEG} per year from {c.res.start} to {cut} and "
             f"{signed(after)}{DEG} per year after {cut}")
    if after > 0 and after > 1.5 * max(before, 0.01):
        return (f"The LOESS curve revealed an important nonlinear pattern not captured by the linear model. "
                f"The smoothed temperature changed more slowly in the earlier record before accelerating after {cut}, {rates}. "
                f"This recent acceleration suggests that the rate of warming {c.near} may be intensifying, with the "
                f"most rapid temperature increases occurring within the last 15 years of the study period.")
    if after > 0 and before > 0 and after < before / 1.5:
        return (f"The LOESS curve revealed a nonlinear pattern not captured by the linear model. Temperatures rose "
                f"more quickly in the earlier part of the record than in the last 15 years, {rates}. The recent "
                f"pace of warming {c.near} is therefore slower than the long-term average.")
    if before > 0 >= after or before <= 0 < after:
        return (f"The LOESS curve revealed a change of direction that a single straight line cannot show, {rates}. "
                f"The linear trend should be read with that reversal in mind.")
    return (f"The LOESS curve broadly followed the straight-line model, {rates}. There is no strong sign that the "
            f"pace of change {c.near} has shifted during the study period.")


def recent_text(c):
    r, a, b = c.res, c.res.annual, c.res.recent
    out = (f"Linear regression of annual average temperature from {r.recent_start} to {r.end} revealed "
           f"{finding(b)}. The correlation between year and average temperature was {num(b.r, 2)}, indicating "
           f"{article(strength(b.r))} relationship. ")
    lo, hi = b.slope_ci()
    overlap = lo <= a.slope <= hi
    if b.slope > a.slope:
        out += (f"Notably, the rate of {signed(b.slope)}{DEG} per year observed over the {c.recent_n}-year period is "
                f"steeper than the {signed(a.slope)}{DEG} per year observed over the full {r.span}-year record")
        out += (", suggesting that the pace of change has increased in recent decades. " if not overlap or b.sig else ". ")
    else:
        out += (f"The rate of {signed(b.slope)}{DEG} per year observed over the {c.recent_n}-year period is lower than "
                f"the {signed(a.slope)}{DEG} per year observed over the full {r.span}-year record, so the recent "
                f"record does not show accelerating warming. ")
    if overlap:
        out += (f"However, the full-record slope falls inside the 95% confidence interval of the recent slope "
                f"({signed(lo)} to {signed(hi)}{DEG} per year), so the difference between the two rates is suggestive "
                f"rather than conclusive.")
    return out.strip()


def projection_text(c):
    r, a, b = c.res, c.res.annual, c.res.recent
    p, e = r.proj_year, r.end

    def move(v):
        return f"{'an increase' if v >= 0 else 'a decrease'} of {num(abs(v))}{DEG}"
    out = (f"The {r.span}-year model projects an average annual temperature of {num(a.at(p))}{DEG} by {p}, representing "
           f"{move(c.d50)} from the {e} fitted baseline of {num(a.at(e))}{DEG}. A second projection using the "
           f"{c.recent_n}-year regression slope of {signed(b.slope)}{DEG} per year projects a {p} temperature of "
           f"{num(b.at(p))}{DEG}, {move(c.d25)} from the {e} baseline of {num(b.at(e))}{DEG}. Taken together, the two "
           f"models suggest that average annual temperature {c.near} is projected to reach between {num(c.low)}{DEG} and "
           f"{num(c.high)}{DEG} by {p}. ")
    if not a.sig:
        out += (f"Because the {r.span}-year trend is not statistically significant, these projections should be treated "
                f"as illustrations rather than forecasts.")
    elif c.d25 > c.d50:
        out += (f"The conservative {r.span}-year estimate is used as the primary projection throughout this paper, with "
                f"the {c.recent_n}-year estimate serving as an upper bound if recent warming continues.")
        if not b.sig:
            out += f" The {c.recent_n}-year trend is not itself statistically significant and carries less weight."
    else:
        out += (f"The {r.span}-year estimate is used as the primary projection throughout this paper, with the "
                f"{c.recent_n}-year estimate showing the outcome if the slower recent pace continues.")
    return out


def cold_text(c):
    r, t, a = c.res, c.res.cold, c.res.annual
    out = (f"Linear regression of the annual cold threshold from {r.start} to {r.end} revealed {finding(t)}. The "
           f"correlation between year and the cold threshold was {num(t.r, 2)}, indicating {article(strength(t.r))} relationship. ")
    if t.sign == 1 and a.sign == 1 and t.slope > a.slope:
        k = t.slope / a.slope
        times = "more than three times" if k > 3 else "more than twice" if k > 2 else f"{num(k)} times"
        out += (f"Notably, the warming rate of the cold threshold ({signed(t.slope)}{DEG} per year) is {times} the rate "
                f"observed in the annual average temperature ({signed(a.slope)}{DEG} per year), indicating that the "
                f"coldest days {c.near} are warming faster than the annual average would suggest. ")
    elif t.sign == 1 and a.sign == 1:
        out += (f"The cold threshold is warming more slowly than the annual average temperature ({signed(a.slope)}{DEG} "
                f"per year), so warming here is not concentrated in the coldest days. ")
    elif t.sign == 0:
        out += f"The coldest days of the year {c.near} have not changed in a way that can be separated from ordinary year-to-year variation. "
    if t.sig:
        out += (f"Over the {r.span}-year study period this represents {'an increase' if t.slope > 0 else 'a decrease'} of "
                f"approximately {num(abs(t.slope) * r.span)}{DEG} in the coldest stretch of each year, compared to the "
                f"{num(a.slope * r.span)}{DEG} change in average temperature.")
    return out.strip()


def cold_projection_text(c):
    r, t = c.res, c.res.cold
    v = t.slope * r.ahead
    out = (f"The model projects a cold threshold of {num(t.at(r.proj_year))}{DEG} by {r.proj_year}, compared with a fitted "
           f"baseline of {num(t.at(r.end))}{DEG} in {r.end}, a projected {'increase' if v >= 0 else 'decrease'} of "
           f"{num(abs(v))}{DEG} over the next {r.ahead} years. ")
    if not t.sig:
        return out + "Because the trend is not statistically significant, this projection carries little weight."
    if abs(v) > abs(c.d50):
        return out + (f"This is a larger change than the {num(abs(c.d50))}{DEG} projected for the annual average "
                      f"temperature over the same period.")
    return out.strip()


def frost_text(c):
    """Two paragraphs, or one when the place hardly ever freezes."""
    r, t = c.res, c.res.frost_free
    if t.series.nunique() < 2 or t.series.mean() > 360:
        return [f"Freezing temperatures are rare or absent {c.near}: the station averaged {num(t.series.mean())} frost-free "
                f"days per year from {r.start} to {r.end}. A trend in frost-free days is therefore not a useful "
                f"measure of climate change at this location."], None
    word = "increase" if t.slope > 0 else "decrease"
    head = "a statistically significant " + word if t.sig else "no statistically significant trend"
    if t.sig:
        first = (f"Linear regression revealed {head} of {signed(t.slope)} frost-free days per year (R² = {r2(t.r2)}, "
                 f"{pval(t.p)}), with a correlation of {num(t.r, 2)} between year and frost-free day count. Over the "
                 f"{r.span}-year study period this represents approximately {num(abs(t.slope) * r.span, 0)} "
                 f"{'additional' if t.slope > 0 else 'fewer'} frost-free days compared to {r.start}.")
    else:
        first = (f"Linear regression revealed {head} in frost-free days (slope = {signed(t.slope)} days per year, R² = "
                 f"{r2(t.r2)}, {pval(t.p)}). The correlation between year and frost-free day count was {num(t.r, 2)}.")
    base0, base, proj = float(t.at(r.start)), float(t.at(r.end)), float(t.at(r.proj_year))
    if not t.sig:
        return [first], (f"Extending the line gives {num(proj)} frost-free days per year by {r.proj_year}, against a "
                         f"{r.end} baseline of {num(base)} days, but because the trend is not statistically significant "
                         f"this should not be read as a forecast.")
    if proj > 365:
        return [first], (f"The linear model reaches 365 frost-free days before {r.proj_year}. If the present trend holds, "
                         f"freezing nights {c.near} could largely disappear within the next {r.ahead} years.")
    total, frost0 = proj - base0, 365 - base0
    second = (f"The model projects {num(proj)} frost-free days per year by {r.proj_year}, compared with a {r.end} baseline "
              f"of {num(base)} days, {'an increase' if t.slope > 0 else 'a decrease'} of {num(abs(proj - base))} frost-free "
              f"days over the next {r.ahead} years. Combined with the {num(abs(base - base0), 0)} days already "
              f"{'gained' if t.slope > 0 else 'lost'} since {r.start}, {c.name} is on track to experience nearly "
              f"{num(abs(total), 0)} {'more' if t.slope > 0 else 'fewer'} frost-free days per year by {r.proj_year} than it "
              f"did {r.proj_year - r.start} years prior. Given the {r.start} fitted baseline of {num(base0, 0)} frost-free "
              f"days, it can be inferred that there were around {num(frost0, 0)} frost days in {r.start}. ")
    second += (f"The model therefore predicts a {num(abs(total) / frost0 * 100, 0)}% "
               f"{'reduction' if t.slope > 0 else 'increase'} in the number of frost days over the "
               f"{r.proj_year - r.start}-year period from {r.start} to {r.proj_year}.")
    return [first], second


def heat_text(c):
    r, t, a = c.res, c.res.heat, c.res.annual
    if not t.sig:
        lead = ("In contrast to the clear trend observed in the annual average, the" if a.sig else "The")
        return (f"{lead} heat threshold shows no statistically significant trend over the {r.span}-year study period. The "
                f"linear regression slope of {signed(t.slope)}{DEG} per year is insignificant (R² = {r2(t.r2)}, "
                f"{pval(t.p)}), and the correlation between year and heat threshold was {strength(t.r)} ({num(t.r, 2)}). "
                f"The fitted values stay close to a baseline of approximately {num(t.series.mean(), 0)}{DEG}.")
    return (f"The heat threshold shows {finding(t)}. The correlation between year and heat threshold was {num(t.r, 2)}. "
            f"Over the {r.span}-year study period this represents {'an increase' if t.slope > 0 else 'a decrease'} of "
            f"approximately {num(abs(t.slope) * r.span)}{DEG}, bringing the fitted threshold to {num(t.at(r.end))}{DEG} in "
            f"{r.end}. Summer heat {c.near} is therefore {'intensifying' if t.slope > 0 else 'easing'}, not only the "
            f"cooler part of the year changing.")


def decile_text(c):
    d = c.res.deciles

    def group(name, keys):
        ts = [d[k] for k in keys]
        slopes = join(signed(t.slope) for t in ts)
        ps = join(pval(t.p) for t in ts)
        each = " respectively" if len(ts) > 1 else ""
        n = sum(t.sig for t in ts)
        if n == len(ts):
            what = "statistically significant slopes" if n > 1 else "a statistically significant slope"
        elif n == 0:
            what = "no significant trend, with slopes" if len(ts) > 1 else "no significant trend, with a slope"
        else:
            sig = join(f"{k}th" for k in keys if d[k].sig)
            what = f"a mixed picture (only the {sig} significant), with slopes"
        return f"The {name} show{'s' if len(ts) == 1 else ''} {what} of {slopes}{DEG} per year{each} ({ps})."
    out = " ".join([
        group("lower deciles (10th through 30th percentile)", (10, 20, 30)),
        group("middle deciles (40th and 50th)", (40, 50)),
        group("upper-middle deciles (60th through 80th)", (60, 70, 80)),
        group("90th percentile, the hottest days of the year,", (90,))])
    pattern = decile_pattern(c.res)
    return out + " " + {
        "cool": f"This pattern suggests that warming {c.near} is occurring primarily in the cooler portion of the temperature distribution.",
        "hot": f"This pattern suggests that warming {c.near} is occurring primarily in the hotter portion of the temperature distribution.",
        "broad": f"This pattern suggests that warming {c.near} is spread across the temperature distribution rather than confined to cool or hot days.",
        "cooling": f"This pattern suggests that daily highs {c.near} are, on balance, falling rather than rising.",
        "none": f"Most of the distribution of daily highs {c.near} shows no reliable trend.",
    }[pattern]


def decile_pattern(res):
    d = res.deciles
    up = sum(t.sign == 1 for t in d.values())
    down = sum(t.sign == -1 for t in d.values())
    if down > up:
        return "cooling"
    if up < 3:
        return "none"
    low, high = np.mean([d[k].slope for k in (10, 20, 30)]), np.mean([d[k].slope for k in (70, 80, 90)])
    if low > 1.3 * high:
        return "cool"
    return "hot" if high > 1.3 * low else "broad"


def season_text(c):
    s = c.res.seasons
    order = sorted(s, key=lambda k: -s[k].slope)
    sig = [k for k in order if s[k].sig]
    if len(sig) == 4 and all(s[k].slope > 0 for k in sig):
        lead = "All four seasons show statistically significant warming trends, though the rate of warming differs by season."
    elif not sig:
        lead = "None of the four seasons shows a statistically significant trend."
    else:
        verb = "shows a statistically significant trend" if len(sig) == 1 else "show statistically significant trends"
        rest = [k.lower() for k in order if k not in sig]
        lead = f"{join(sig).capitalize() if len(sig) == 1 else join([sig[0]] + [k.lower() for k in sig[1:]])} {verb}"
        lead += f", while {join(rest)} {'does' if len(rest) == 1 else 'do'} not." if rest else "."

    def one(k):
        return f"{signed(s[k].slope)}{DEG} per year (R² = {r2(s[k].r2)}, {pval(s[k].p)})"
    top = order[0]
    if s[top].sign == 1:
        first = f"{top} exhibited the most pronounced warming at {one(top)}"
    else:
        first = f"The highest rate was in {top.lower()} at {one(top)}"
    return (f"{lead} {first}, followed by {order[1].lower()} at {one(order[1])} and {order[2].lower()} at {one(order[2])}, "
            f"while {order[3].lower()} had the lowest rate at {one(order[3])}.")


def season_projection_text(c):
    r = c.res
    parts = [f"{k} {num(t.at(r.proj_year))}{DEG} ({signed(t.slope * r.ahead, 1)}{DEG} from {r.end})" for k, t in r.seasons.items()]
    out = f"By {r.proj_year}, projected seasonal averages {c.near} are: {join(parts)}."
    weak = [k.lower() for k, t in r.seasons.items() if not t.sig]
    if weak:
        out += f" The projection{'s' if len(weak) > 1 else ''} for {join(weak)} rest{'' if len(weak) > 1 else 's'} on a trend that is not statistically significant."
    return out


def precip_text(c):
    r, t = c.res, c.res.precip
    if t is None:
        return [f"The precipitation record at this station was too incomplete to test ({r.notes['precip']}), so no "
                f"precipitation trend is reported."]
    curve = loess(t.series)
    yrs = t.series.index.values
    out = (f"Linear regression revealed {finding(t, ' inches per year', 'upward', 'downward')} in annual total "
           f"precipitation over the {r.span}-year study period. The correlation between year and total precipitation was "
           f"{num(t.r, 2)}. The LOESS curve ranges from {num(curve.min())} inches around {yrs[curve.argmin()]} to "
           f"{num(curve.max())} inches around {yrs[curve.argmax()]}")
    out += "." if t.sig else ", which reflects multi-year variation rather than a sustained directional trend."
    extra = (f"Heavy precipitation days, defined as days recording 1.00 inch or more, showed "
             f"{finding(r.heavy, ' days per year', 'upward', 'downward')}.")
    if r.snow is None:
        extra += f" Snowfall was not tested because the snowfall record is too incomplete ({r.notes['snow']})."
    elif r.snow.series.mean() < 0.5:
        extra += " Snowfall at this station is negligible and was not tested."
    else:
        extra += f" Annual snowfall showed {finding(r.snow, ' inches per year', 'upward', 'downward')}."
    return [out, extra]


def signal(res):
    """One-line answer to 'what kind of change is this?', used in the abstract and conclusion."""
    a, cold, heat = res.annual.sign, res.cold.sign, res.heat.sign
    if a == 1 and cold == 1 and heat == 0:
        return "a warming cold season, not intensifying summer heat"
    if a == 1 and cold == 1 and heat == 1:
        return "warming at both ends of the temperature range: milder cold and hotter heat"
    if a == 1 and heat == 1:
        return "intensifying heat rather than milder cold"
    if a == 1:
        return "a gradual rise in average temperature without a clear change in either extreme"
    if a == -1:
        return "a decline in average temperature"
    return "year-to-year variability without a statistically significant change in average temperature"


# ---------- sections used when no language model is available ----------

def fallback_sections(c):
    r = c.res
    warm_cold = r.cold.sign == 1 or r.frost_free.sign == 1
    recs = []
    if warm_cold:
        recs += [("Cold-dependent flora", "Special attention should be given to flora that requires sustained cold exposure for proper development. As minimum temperatures continue to rise, chilling hour requirements may go unmet in coming decades, threatening natural reproduction. Managers should audit all cold-dependent flora on the species list and develop contingency plans for species whose chilling requirements may no longer be reliably met."),
                 ("Invasive species", "Invasive species management will require heightened attention as cold intensity continues to decline. Species currently limited by cold winters may establish or expand, and pests that are killed back by hard freezes may survive in larger numbers.")]
    if r.heat.sign == 1:
        recs.append(("Heat stress", "Because the hottest days of the year are also warming, managers should plan for heat and moisture stress in vegetation, wildlife, and visitors during summer."))
    if r.annual.sign == 1:
        recs += [("Prescribed fire", "Where prescribed fire is used, shifting seasons and altered fuel moisture conditions may reduce the number of suitable burn windows each year, potentially increasing reliance on herbicide and manual labor."),
                 ("Range shifts", "Ecosystem managers should anticipate continued shifts in species ranges. Regular species monitoring and coordination with regional partners would strengthen the capacity to detect and respond to these changes as they unfold.")]
    if not recs:
        recs.append(("Monitoring", "The record does not show a clear temperature trend, so major changes in management are not supported by this analysis alone. Continued monitoring would allow a trend to be detected if one emerges."))
    return {"site_context": "", "recommendations": [{"topic": t, "text": x} for t, x in recs],
            "implications": "These findings have implications for ecosystem management, which are set out in the recommendations above.",
            "sources": [], "species": [], "generic": True}


# ---------- the whole report ----------

def abstract(c):
    r, a = c.res, c.res.annual
    p1 = (f"This paper analyzes {r.span} years of climate data from the {c.station.label} weather station to characterize "
          f"climate trends near {c.name} and support ecosystem management decision-making. Data were obtained from NOAA and "
          f"analyzed using linear regression and LOESS smoothing in Python.")
    p2 = f"Results indicate {finding(a)} in annual average temperature"
    if a.sig:
        p2 += f", projecting an average of {num(c.low)}{DEG} to {num(c.high)}{DEG} by {r.proj_year} based on {r.span}-year and {c.recent_n}-year models"
    p2 += (f". The annual cold threshold, defined as the 5th percentile of daily minimum temperatures, showed {finding(r.cold)}, "
           f"while the annual heat threshold showed {finding(r.heat)}. ")
    if r.frost_free.series.mean() <= 360 and r.frost_free.series.nunique() > 1:
        f = r.frost_free
        p2 += (f"The number of annual frost-free days has {'increased' if f.slope > 0 else 'decreased'} at {signed(f.slope)} days per year ({pval(f.p)}). "
               if f.sig else f"The number of annual frost-free days showed no statistically significant trend ({pval(f.p)}). ")
    if r.precip:
        p2 += f"Total annual precipitation showed {finding(r.precip, ' inches per year', 'upward', 'downward')}. "
    p3 = f"Collectively, these findings point to {signal(r)}, with implications for the management of {c.name} in the coming decades."
    return [p1, p2.strip(), p3]


def limitation(c):
    s = c.station
    paved = ("An airport is a large paved facility and may be subject to a localized urban heat island effect that could cause "
             "its recorded temperatures to differ modestly from conditions directly on site. " if s.airport else "")
    text = (f"A potential limitation of this analysis is the use of data from {s.label}, located approximately "
            f"{num(s.distance, 0)} miles from {c.name}. {paved}")
    if c.elevation_gap is not None and abs(c.elevation_gap) >= 500:
        text += (f"The station also sits roughly {abs(round(c.elevation_gap, -2)):,.0f} feet {'lower' if c.elevation_gap < 0 else 'higher'} "
                 f"than the site. Temperatures at the site itself will therefore differ from the values reported here, and the "
                 f"thresholds and frost-day counts in particular should be read as describing the station. ")
    if s.distance > 40:
        text += "At this distance local weather can differ noticeably, so the trends are a better guide than the absolute values. "
    text += ("NOAA daily records are also not adjusted for changes in instruments or station position over the decades. However, "
             "as the best-ranked nearby station with a sufficiently complete record spanning the full study period, it represents the most suitable "
             "data source found for this analysis. Future research could seek to validate these findings against monitoring data "
             "collected on site.")
    return text


def build(c):
    """Return the report as a list of blocks: (kind, text) or ('fig', key, caption)."""
    r, L = c.res, c.llm or fallback_sections(c)
    P, blocks = r.proj_year, []
    fig = [0]

    def h1(t): blocks.append(("h1", t))
    def h2(t): blocks.append(("h2", t))
    def p(*ts): blocks.extend(("p", t) for t in ts if t)
    def f(key, cap):
        fig[0] += 1
        blocks.append(("fig", key, f"Figure {fig[0]}. {cap} {c.source}"))

    h1("Abstract")
    p(*abstract(c))

    h1("Introduction")
    p("Global mean temperatures have risen well above pre-industrial levels, with accelerating impacts on ecosystems. Most "
      "climate research has taken place at a global scale, focusing on topics such as species displacement and rising sea "
      "levels. While this work is critical, individuals responsible for managing local ecosystems require localized data to "
      f"inform their decisions. This paper uses statistical methods to analyze climate trends near {c.name} over the last "
      f"{r.span} years and projects future conditions to {P}.", L["site_context"],
      f"The focus of this paper is on providing actionable insight for those who manage {c.name} to support ecosystem "
      "management in the coming decades. Analyses include average annual temperature trends, decile averages, seasonal averages, "
      "temperature extremes, number of frost-free days, and precipitation patterns, providing a comprehensive picture of "
      "climate change as it relates to species habitability. Historical data are used to establish trends, which are then "
      f"projected {r.ahead} years into the future.")

    h1("Methods")
    miss = r.notes["missing_years"]
    if c.site.zip_code:
        p(f"The reference point for ZIP {c.site.zip_code} was taken from {c.site.coordinate_source} "
          f"({c.site.lat:.4f}, {c.site.lon:.4f}). The observations describe the selected weather station, "
          "which may also serve nearby ZIP codes.")
    p("Data were obtained from the National Centers for Environmental Information (NCEI), which makes historical climate records "
      "publicly available. The dataset is sourced from the National Oceanic and Atmospheric Administration (NOAA) station at "
      f"{c.station.label}, station identifier GHCND:{c.station.station_id}. Variables requested included daily minimum temperature "
      "(TMIN), daily maximum temperature (TMAX), daily total precipitation (PRCP), and daily snowfall (SNOW), spanning "
      f"{r.start} to {r.end}. Values that failed NOAA's own quality checks were excluded.")
    if c.search_log:
        p("Stations were considered starting with the nearest international airport and then moving to other airports and weather "
          "stations by distance. " + " ".join(c.search_log))
    p(f"A year was included only if at least 90% of its days were recorded and no month was mostly missing. "
      + (f"All {r.notes['years']} years met this standard for temperature. " if not miss else
         f"{r.notes['temp_years']} of {r.notes['years']} years met this standard for temperature; the excluded years were {join(map(str, miss))}. ")
      + "Daily average temperature was calculated as (TMAX + TMIN) / 2, consistent with standard practice. All temperature values are "
        "reported in degrees Fahrenheit. Heavy precipitation events were defined as days recording 1.00 inch or more of precipitation.",
      ("R computed the annual and seasonal series and linear regressions. Python produced the LOESS curves, figures and report. "
       "These methods follow the analysis developed for Climate at Oakton College "
       if r.notes.get("r_analysis") else
       "Data analysis and visualization were performed in Python, replicating the R analysis developed for Climate at Oakton College ")
      +
      "(Seiler, 2026). The paper utilizes two analytical methods. Linear regression was used to quantify the long-term rate of change "
      f"and produce a single slope interpretable as degrees Fahrenheit of change per year, which then served as the basis for {P} "
      "projections. Locally Estimated Scatterplot Smoothing (LOESS) was applied as a visualization technique to reveal nonlinear "
      "patterns and local variations in the rate of change. Trends with p < 0.05 are described as statistically significant.",
      "For analyses of temperature extremes, the 5th percentile of daily minimum temperatures and the 95th percentile of daily maximum "
      "temperatures were used rather than single-day extremes to reduce the influence of outliers. The annual value of each decile was "
      "calculated by ranking all daily maximum temperature observations within that calendar year and extracting the value at the "
      "corresponding percentile. For example, the 10th percentile value for a given year represents the daily maximum temperature below "
      "which 10% of that year's daily high temperatures fall.",
      "Seasonal temperature trends were calculated using three-month groupings. "
      + ("Because the site lies in the Southern Hemisphere, summer consisted of December, January, and February; fall of March, April, "
         "and May; winter of June, July, and August; and spring of September, October, and November. " if c.site.southern else
         "Winter consisted of December, January, and February; Spring of March, April, and May; Summer of June, July, and August; and "
         "Fall of September, October, and November. ")
      + "December of each year was assigned to the following calendar year's season to ensure each formed a coherent three-month block "
        "rather than being split across two calendar years.",
      limitation(c))

    h1("Results")
    a = r.annual
    h2(f"Annual Average Temperature Trend ({c.period})")
    p(f"The first analysis examined the annual average temperature at {c.st} over the full {r.span}-year study period using linear regression.")
    f("annual", f"Annual average temperature {c.near} ({c.period}) with linear regression line and 95% confidence interval.")
    p(f"Linear regression of annual average temperature from {r.start} to {r.end} revealed {finding(a)}. "
      + (f"Over the {r.span}-year study period this represents a total {'increase' if a.slope > 0 else 'decrease'} of approximately "
         f"{num(abs(a.slope) * r.span)}{DEG}. " if a.sig else "")
      + f"The correlation between year and average temperature was {num(a.r, 2)}, indicating {article(strength(a.r))} relationship.")

    h2("Nonlinear Trend Analysis (LOESS)")
    p(("The linear regression model confirmed a significant long-term trend; however, the rate of change over time warranted further "
       "investigation. " if a.sig else "A straight line can hide changes in direction, so the rate of change over time warranted further investigation. ")
      + "A LOESS smoothing curve was applied to the same dataset to identify whether the pace of change was constant.")
    f("loess", f"Annual average temperature {c.near} ({c.period}) with LOESS smoothing curve.")
    p(loess_text(c))

    h2(f"{c.recent_n}-Year Trend Analysis ({r.recent_start}–{r.end})")
    p(f"An additional regression restricted to the most recent {c.recent_n} years was run to characterize the recent rate of change more precisely.")
    f("recent", f"Annual average temperature {c.near} ({r.recent_start}–{r.end}) with linear regression line and 95% confidence interval.")
    p(recent_text(c))

    h2(f"{P} Temperature Projection")
    p(f"Two projections were produced to estimate the average annual temperature {c.near} in {P}, one based on the full {r.span}-year "
      f"trend and one based on the {c.recent_n}-year trend.")
    f("projection", f"Annual average temperature {c.near} ({c.period}) with dual {P} projection. Red solid line = {r.span}-year model "
      f"({num(a.at(P))}{DEG}); Orange dashed line = {c.recent_n}-year model ({num(r.recent.at(P))}{DEG}). Vertical dotted line marks "
      "boundary between observed data and projection.")
    p(projection_text(c))

    h2(f"Annual Cold Threshold ({c.period})")
    p("To capture trends on the lower end of the temperature spectrum, the cold threshold (defined as the 5th percentile of daily minimum "
      "temperature) was analyzed.")
    f("cold", f"Annual cold threshold (5th percentile of daily minimum temperatures) {c.near} ({c.period}). Red = linear regression; Green = LOESS.")
    p(cold_text(c), f"Using the {r.span}-year linear regression slope of {signed(r.cold.slope)}{DEG} per year as the basis for projection, "
      f"the model forecasts the annual cold threshold {c.near} in {P}.")
    f("cold_projection", f"Annual cold threshold {c.near} ({c.period}) with linear regression extended to {P}. The vertical dotted line "
      "marks the boundary between observed data and projection.")
    p(cold_projection_text(c))

    h2(f"Annual Frost-Free Days ({c.period})")
    p("The annual number of frost-free days, defined as days with a daily minimum temperature above 32°F, was analyzed.")
    first, second = frost_text(c)
    if second:
        f("frost", f"Annual frost-free days {c.near} ({c.period}), defined as days where TMIN > 32°F. Solid line = linear regression with "
          "95% confidence interval; Dotted line = LOESS.")
    p(*first)
    if second:
        f("frost_projection", f"Annual frost-free days {c.near} with {P} projection. Dashed line extends the linear trend beyond the {r.end} "
          "observation boundary.")
        p(second)

    h2(f"Annual Heat Threshold ({c.period})")
    p("To examine trends in summer heat intensity, the annual heat threshold was defined as the 95th percentile of daily maximum "
      "temperatures for each year.")
    f("heat", f"Annual heat threshold (95th percentile of daily maximum temperatures) {c.near} ({c.period}). Red = LOESS; Green = linear regression.")
    p(heat_text(c))

    h2(f"Temperature Trends by Decile ({c.period})")
    p("To investigate the heat threshold result more thoroughly, linear regression was run across all nine deciles of daily maximum "
      "temperature to determine at which points in the distribution a trend was present.")
    f("deciles", f"Daily high temperature deciles {c.near} ({c.period}). Each line represents the linear regression trend for one decile of "
      "daily maximum temperature.")
    p(decile_text(c))

    h2(f"Seasonal Temperature Trends ({c.period})")
    p("To examine how change is distributed across the four seasons, daily temperature data were grouped by season and year. Annual "
      "seasonal averages were then calculated and subjected to linear regression and LOESS.")
    f("seasons", f"Seasonal average temperature trends {c.near} ({c.period}). Solid lines = LOESS; Dashed lines = linear regression.")
    p(season_text(c))
    f("seasons_projection", f"Seasonal temperature trends {c.near} ({c.period}) with linear projections extended to {P}. Solid lines = "
      f"historical trend; Dashed lines = projection. Vertical dotted line marks {r.end}.")
    p(season_projection_text(c))

    h2(f"Annual Total Precipitation ({c.period})")
    if r.precip:
        p(f"Total precipitation was analyzed over the same period using the same station. Daily precipitation values were summed to produce annual totals.")
        f("precip", f"Annual total precipitation {c.near} ({c.period}). Solid line = linear regression with 95% confidence interval; Dotted line = LOESS.")
    p(*precip_text(c))

    h1("Management Recommendations")
    p(f"Individuals responsible for managing {c.name} should be aware that the primary climate signal in this record is {signal(r)}. The "
      f"following recommendations are intended to assist ecosystem managers in preparing for the ecological consequences.")
    p(*[x["text"] for x in L["recommendations"]])

    h1("Conclusion")
    p(f"This paper set out to provide the managers of {c.name} with a foundation for understanding how the regional climate has changed "
      f"over the past {r.span} years and what those changes mean for ecosystem management in the coming decades. " + summary(c),
      f"The primary climate signal {c.near} is therefore {signal(r)}.", L["implications"],
      f"This analysis is grounded in {r.notes['temp_years']} complete years of data from a station approximately "
      f"{num(c.station.distance, 0)} miles away. As conditions continue to evolve, it provides a quantitative baseline against which "
      "future observations can be compared, supporting data-driven ecosystem management for the decades ahead.")

    h1("References")
    refs = [f"National Oceanic and Atmospheric Administration. ({r.end + 1}). Daily summaries – {c.station.label} (Station "
            f"GHCND:{c.station.station_id}). National Centers for Environmental Information. https://www.ncei.noaa.gov/",
            "OpenStreetMap contributors. Location data, © OpenStreetMap contributors (ODbL). https://www.openstreetmap.org/copyright",
            "Seiler, B. (2026). Climate at Oakton College: A statistical analysis of climate patterns on the Oakton College campus at Des "
            "Plaines. https://github.com/bryanseiler1227/Climate_At_Oakton"]
    if not L.get("generic"):
        w = L["writer"]
        model = f" ({w['model']})" if w["model"] else ""
        refs.append(f"{w['company']}. ({date.today().year}). {w['product']}{model} [Large language model]. {w['url']}")
    refs += [f"{s['title']}. {s['url']}" for s in L["sources"]]
    blocks.extend(("ref", t) for t in sorted(refs, key=str.lower))

    h1("Acknowledgments")
    p("The statistics, figures, and Results text in this paper were generated by code from the station record. " +
      (f"The site description, management recommendations, and closing implications were drafted by {L['writer']['product']} "
       f"({L['writer']['company']}), a large language model, and should be reviewed by someone who knows the site before this paper is relied on." if not L.get("generic") else
       "The management recommendations are general and have not been adapted to the species present at this site."))
    return blocks


def summary(c):
    r, a = c.res, c.res.annual
    if a.sig:
        out = (f"Annual average temperatures {c.near} have {'risen' if a.slope > 0 else 'fallen'} at a statistically significant rate of "
               f"{signed(a.slope)}{DEG} per year since {r.start} ({pval(a.p)}). Projections place the {r.proj_year} annual average between "
               f"{num(c.low)}{DEG} and {num(c.high)}{DEG}. ")
    else:
        out = f"Annual average temperatures {c.near} showed no statistically significant trend since {r.start} ({pval(a.p)}). "
    s = max(r.seasons, key=lambda k: r.seasons[k].slope)
    if r.seasons[s].sign == 1:
        out += f"Among the seasons, {s.lower()} is warming fastest at {signed(r.seasons[s].slope)}{DEG} per year. "
    t = r.frost_free
    if t.sig and t.series.mean() <= 360:
        out += (f"The site has {'gained' if t.slope > 0 else 'lost'} approximately {num(abs(t.slope) * r.span, 0)} frost-free days since "
                f"{r.start} at a rate of {signed(t.slope)} days per year ({pval(t.p)}). ")
    if r.cold.sig:
        out += f"The annual cold threshold has {'risen' if r.cold.slope > 0 else 'fallen'} at {signed(r.cold.slope)}{DEG} per year ({pval(r.cold.p)}). "
    none = [n for n, t in [("the 95th percentile heat threshold", r.heat), ("total annual precipitation", r.precip),
                           ("heavy precipitation days", r.heavy), ("annual snowfall", r.snow)] if t is not None and not t.sig]
    if none:
        ps = {"the 95th percentile heat threshold": r.heat, "total annual precipitation": r.precip,
              "heavy precipitation days": r.heavy, "annual snowfall": r.snow}
        text = join(f"{n} ({pval(ps[n].p)})" for n in none)
        out += f"{text[0].upper() + text[1:]} showed no statistically significant trend."
    return out.strip()


def facts(c):
    """Everything the language model is allowed to know about the results."""
    r = c.res

    def one(t, unit):
        if t is None:
            return "not tested: record too incomplete"
        return {"per_year": f"{signed(t.slope)} {unit}", "p": pval(t.p), "significant": t.sig,
                "change_over_record": signed(t.slope * r.span, 1), f"projected_change_by_{r.proj_year}": signed(t.slope * r.ahead, 1),
                f"value_{r.end}": num(t.at(r.end)), f"value_{r.proj_year}": num(t.at(r.proj_year))}
    return {
        "site": c.name, "address": c.site.address, "coordinates": [round(c.site.lat, 3), round(c.site.lon, 3)],
        "station": c.station.label, "station_distance_miles": round(c.station.distance), "period": c.period,
        "station_id": c.station.station_id, "station_coordinates": [c.station.lat, c.station.lon],
        "station_selection": c.search_log, "elevation_difference_ft": c.elevation_gap,
        "zip": c.site.zip_code, "coordinate_source": c.site.coordinate_source,
        "primary_signal": signal(r), "decile_pattern": decile_pattern(r),
        "annual_average_temperature": one(r.annual, "F"), "recent_average_temperature": one(r.recent, "F"),
        "cold_threshold_5th_percentile": one(r.cold, "F"), "heat_threshold_95th_percentile": one(r.heat, "F"),
        "frost_free_days": one(r.frost_free, "days"),
        "seasons": {k: one(t, "F") for k, t in r.seasons.items()},
        "annual_precipitation": one(r.precip, "inches"), "heavy_precipitation_days": one(r.heavy, "days"),
        "annual_snowfall": one(r.snow, "inches")}


def plain(blocks):
    return "\n\n".join(re.sub(r"\*", "", b[1]) for b in blocks if b[0] in ("h1", "h2", "p"))
