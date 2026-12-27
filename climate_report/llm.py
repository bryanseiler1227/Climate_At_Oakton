"""The language model's part: local knowledge and the recommendations.

Two steps, with ChatGPT or Claude (providers.py). (1) Search the web for what grows, lives, and is
managed at the site. (2) Write the site paragraph, recommendations, and implications from those notes
and the computed results. The code then checks the text. A number that is not in the results or the
notes, or a species whose source was not found in step 1, does not open, or never mentions it, sends
the text back once. What still fails is listed in review_checklist.md.
"""
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from .narrative import facts
from .net import HEADERS
from .providers import TEXT, LLMError, obj

STYLE = Path(__file__).resolve().parent.parent / "reference" / "original_recommendations.txt"

SCHEMA = obj(
    site_context=TEXT,
    recommendations={"type": "array", "items": obj(topic=TEXT, text=TEXT)},
    implications=TEXT,
    species={"type": "array", "items": obj(common_name=TEXT, scientific_name=TEXT, claim=TEXT, source_url=TEXT)})

RESEARCH = """Research this place for a climate and ecosystem management report: {site} ({address}; {lat}, {lon}).

Search for, preferring the managing agency, universities, extension services, and state or national agencies:
- who manages it, its habitats, and why it matters ecologically
- native species there that depend on winter cold, or are sensitive to heat or drought
- invasive species and pests present or expanding toward it, and what limits them
- whether prescribed fire or other active management is used

What the climate analysis found: {signal}.

Then write concise notes. Put the source URL beside every fact. If something could not be confirmed for this exact site,
say whether it holds for the county or region instead. Leave out anything you could not find a source for."""

WRITE = """Write three parts of a climate report about {site}, for the people who manage it.

<results>{facts}</results>

<research_notes>{notes}</research_notes>

<original_paper>These are the recommendations and conclusion Bryan Seiler wrote for a different place. Keep his structure,
sentence style, and as much of his wording as is still true here. Replace the Oakton species, activities, agencies, and
findings with ones that fit this site. Do not carry over a claim just because it appears here.
{original}</original_paper>

Write:
- site_context: one paragraph for the introduction. What this place is, who manages it, and why local climate data matters there.
- recommendations: three to five paragraphs, each with a short topic label. Do not repeat the topic label inside the text.
- implications: one paragraph for the conclusion on what the findings mean for managing this site.
- species: every species named anywhere above, with the claim made about it and the source URL from the notes.

Rules:
- Match the results. Where a trend is not significant, do not describe that thing as changing. If the record shows cooling or no
  trend, the recommendations must say so and not borrow warming impacts from the original paper.
- Name only species and practices found in the notes. If the notes only support the region, say "in the region".
- Use a number only if it appears in the results or the notes, written the same way. Most sentences need none.
- Hedge effects that are expected rather than observed ("may", "is likely to").
- Put scientific names in *asterisks*. No other markdown, and no URLs in the paragraphs.
{retry}"""


def suggest_places(query, provider):
    """When the map search finds nothing, ask for the likely official names. Results are still looked up on the map."""
    return provider.ask("A map search for this natural area found nothing. Give up to three spellings or official names, each with its "
                        f"city or county and state or country, that OpenStreetMap would recognise: {query!r}",
                        obj(names={"type": "array", "items": TEXT}))["names"][:3]


def open_page(url):
    """Text of a web page, '' if it exists but cannot be read here (blocked, PDF), or None if it does not exist."""
    host = urlparse(url).hostname or ""
    if not re.search(r"\.[a-z]{2,}$", host) or host.endswith((".local", ".localhost", ".internal")):
        return None
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
    except requests.RequestException:
        return ""
    if r.status_code in (404, 410):
        return None
    if not r.ok or "html" not in r.headers.get("content-type", ""):
        return ""
    return html.unescape(re.sub(r"<[^>]+>", " ", r.text))


def check_pages(species, opener=open_page):
    """Open each cited page. Returns (problems worth a rewrite, notes for the reviewer)."""
    problems, unread, pages = [], [], {}
    for s in species:
        url, name = s["source_url"], s["common_name"]
        if url not in pages:
            pages[url] = opener(url)
        page = pages[url]
        if page is None:
            problems.append(f"{name}: the source {url} does not exist.")
        elif len(page.split()) < 80:      # blocked, a PDF, or a page that needs JavaScript
            unread.append(f"{name}: {url} could not be read automatically, so open it yourself.")
        else:
            flat = " ".join(page.lower().split())
            if not any(n and n in flat for n in (name.lower().strip(), s["scientific_name"].strip("* ").lower())):
                problems.append(f"{name}: the page {url} does not mention it.")
    return problems, unread


NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def numbers(text):
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def check(out, results_text, notes, urls):
    """Problems a reader could be misled by. Empty list = passed."""
    problems = []
    body = "\n".join([out["site_context"], out["implications"]] + [r["text"] for r in out["recommendations"]])
    for n in sorted(numbers(body) - numbers(results_text) - numbers(notes)):
        problems.append(f"The number {n} is not in the results or the research notes.")
    named = {s["scientific_name"].strip("* ").lower() for s in out["species"]}
    for s in re.findall(r"\*([^*]+)\*", body):
        if s.strip().lower() not in named:
            problems.append(f"{s} is named in the text but missing from the species list.")
    for s in out["species"]:
        if s["source_url"].rstrip("/") not in {u.rstrip("/") for u in urls}:
            problems.append(f"{s['common_name']}: the source {s['source_url'] or '(none)'} was not among the pages found.")
    if not out["recommendations"]:
        problems.append("No recommendations were written.")
    return problems


def write_sections(ctx, provider, say=print, opener=open_page):
    """Return the sections dict that narrative.build() expects, plus anything the reviewer should check."""
    results = json.dumps(facts(ctx), ensure_ascii=False, indent=1)
    say(f"  {provider.product} is researching the site on the web (this can take several minutes)...")
    notes, urls = provider.research(RESEARCH.format(
        site=ctx.name, address=ctx.site.address or "address unknown", lat=round(ctx.site.lat, 4), lon=round(ctx.site.lon, 4),
        signal=facts(ctx)["primary_signal"]))
    if not notes.strip() or not urls:
        raise LLMError("the web research step returned nothing usable")
    retry, best = "", None
    for attempt in range(2):
        say("  Writing recommendations..." if attempt == 0 else "  Checks found problems; asking for a corrected version...")
        out = provider.ask(WRITE.format(site=ctx.name, facts=results, notes=notes,
                                        original=STYLE.read_text(encoding="utf-8"), retry=retry), SCHEMA)
        problems = check(out, results, notes, urls)
        wrong, unread = check_pages(out["species"], opener)
        problems += [w for w in wrong if w.split(":")[0] not in {p.split(":")[0] for p in problems}]
        if best is None or len(problems) < len(best["problems"]):
            best = {**out, "problems": problems, "unread": unread}
        if not problems:
            break
        retry = "\nA previous version failed these checks. Fix each one, removing the claim if it has no source:\n- " + "\n- ".join(problems)
    cited = {s["source_url"].rstrip("/") for s in best["species"]}
    best["sources"] = [{"url": u, "title": t or u} for u, t in urls.items() if u in notes or u.rstrip("/") in cited]
    best["notes"] = notes
    best["writer"] = {"product": provider.product, "company": provider.company, "url": provider.url, "model": provider.model}
    return best
