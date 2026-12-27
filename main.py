"""Climate report generator. Run it, name a natural area, get a report.

    python main.py                              asks for everything
    python main.py "Busse Woods, Illinois"      skips the first question
    python main.py "42.06, -87.87" --name "Oakton College" --yes
"""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
try:
    from climate_report import analysis, data, figures, llm, location, narrative, providers, report, stations
except ModuleNotFoundError as e:
    sys.exit(f"Missing package '{e.name}'. In the VS Code terminal run:  python -m pip install -r requirements.txt")

MAX_STATIONS = 12       # stop after this many stations fail the data check, at each record length


class NoUsableStation(ValueError):
    pass


def load_env():
    """Settings come from .env; .env.example supplies the defaults."""
    for f in (ROOT / ".env", ROOT / ".env.example"):
        for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
            k, eq, v = line.partition("=")
            if eq and not k.strip().startswith("#") and v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def save_choice(name):
    """Remember AI_PROVIDER in .env, leaving every other line alone."""
    f = ROOT / ".env"
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    lines = [x for x in lines if not x.strip().startswith("AI_PROVIDER=")] + [f"AI_PROVIDER={name}"]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")


def connect_chatgpt(yes):
    """A signed-in ChatGPT provider, or None with the reason printed."""
    gpt = providers.ChatGPT()
    state = gpt.status()
    if state == "missing":
        print(f"\nChatGPT sign-in needs OpenAI's Codex tool. Install it, then run this again:\n    {providers.INSTALL}")
        return None
    if state == "chatgpt":
        print("\nUsing your ChatGPT account (already signed in through Codex).")
        return gpt
    if yes:
        print("\nNo ChatGPT account is signed in. Run once without --yes to sign in.")
        return None
    if state == "other":
        answer = input("\nCodex is signed in with an API key or another method, not a ChatGPT account.\n"
                       "Switch Codex on this computer to your ChatGPT account? [y/N] ")
        if not answer.strip().lower().startswith("y"):
            return None
    print("\nOpening your browser to sign in to ChatGPT. Come back here when it says you are signed in.")
    if gpt.sign_in():
        print("Signed in.")
        return gpt
    print("Sign-in was not completed.")
    return None


def choose_provider(args):
    """Who writes the site-specific parts: a ChatGPT account, a Claude API key, or nobody."""
    names = {"1": "chatgpt", "2": "claude", "3": "none"}
    choice = "none" if args.no_llm else args.provider or os.environ.get("AI_PROVIDER", "").lower()
    asked = choice not in names.values()
    while True:
        if asked and args.yes:
            choice = ("chatgpt" if providers.ChatGPT().status() == "chatgpt" else
                      "claude" if providers.Claude.has_key() else "none")
        elif asked:
            print("\nWho should research the site and write the recommendations?\n"
                  "  1. ChatGPT  (sign in with your ChatGPT account)\n"
                  "  2. Claude   (needs an Anthropic API key in .env)\n"
                  "  3. Neither  (generic recommendations)")
            choice = names.get(input("Which one? [1] ").strip() or "1")
            if not choice:
                continue
        provider = None
        if choice == "chatgpt":
            provider = connect_chatgpt(args.yes)
        elif choice == "claude":
            if providers.Claude.has_key():
                provider = providers.Claude()
            else:
                print("\nThere is no ANTHROPIC_API_KEY in .env.")
        if provider or choice == "none" or args.yes:
            if asked and not args.yes and choice != "none":
                save_choice(choice)
            return provider
        asked = True


def choose_site(args, provider):
    query = args.location
    while True:
        query = query or input("\nEnter a U.S. ZIP code, place name, or coordinates: ").strip()
        if not query:
            continue
        query = query.strip()
        if location.ZIP_CODE.fullmatch(query):
            try:
                site = location.lookup_zip(query)
            except location.UnknownZIP as exc:
                if args.yes:
                    raise
                print(exc)
                query = None
                continue
            if args.name:
                site.name = args.name
            return site
        point = location.parse_coordinates(query)
        if point:
            name = args.name or ("" if args.yes else input("What should the report call this place? ").strip())
            return location.Site(name or f"{point[0]}, {point[1]}", *point)
        found = location.geocode(query)
        if not found and provider:
            print(f"No exact match. Asking {provider.product} for the official name...")
            try:
                for name in llm.suggest_places(query, provider):
                    found += location.geocode(name)
            except Exception as e:      # a naming hint is optional
                print(f"  (no suggestions: {e})")
        if not found:
            print("Not found. Try adding the city or state, or enter coordinates like 42.03, -88.00")
            if args.yes:
                sys.exit(1)
            query = None
            continue
        pick = 1
        if not args.yes:
            print()
            for i, s in enumerate(found, 1):
                print(f"  {i}. {s.address}")
            answer = input("Which one? [1, or 0 to search again] ").strip() or "1"
            if not answer.isdigit() or not 0 <= int(answer) <= len(found):
                answer = "0"
            pick = int(answer)
        if pick == 0:
            query = None
            continue
        site = found[pick - 1]
        if args.name:
            site.name = args.name
        elif not args.yes:
            site.name = input(f"Name to use in the report [{site.name}]: ").strip() or site.name
        return site


def choose_station(site, end, spans, yes):
    """Nearest international airport first, then outward, until one passes the data check."""
    print("\nLoading NOAA's station list (the first run downloads about 50 MB)...")
    ghcn, airports = stations.load_ghcn(), stations.load_airports()
    log = []
    for span in spans:
        start = end - span
        search = stations.find(site, start, end, ghcn, airports)
        for line in search.log:
            print("  -", line)
        tries = search.log[:]
        for c in search.candidates[:MAX_STATIONS]:
            print(f"  - Checking {c.label} ({c.kind}, {c.distance:.0f} mi)...", end=" ", flush=True)
            try:
                df = data.download(c.station_id, start, end)
                ok, why, _ = data.reliability(df, ["TMAX", "TMIN"], start, end)
            except (ConnectionError, ValueError, KeyError) as e:
                ok, why = False, f"its data could not be downloaded ({type(e).__name__})"
            print(why)
            if not ok:
                tries.append(f"{c.label} ({c.distance:.0f} mi) was rejected because {why}.")
                continue
            if not yes and input("    Use this station? [Y/n] ").strip().lower().startswith("n"):
                tries.append(f"{c.label} ({c.distance:.0f} mi) was passed over by the author.")
                continue
            return c, df, start, log + tries
        log.append(f"No station within {stations.RADII[-1]} miles had a reliable {span}-year record.")
        print(f"  {log[-1]}")
    raise NoUsableStation("No usable station found for this place.")


def report_slug(site):
    return re.sub(r"[^a-z0-9]+", "_", site.name.lower()).strip("_") or "site"


def generate_report(site, end, out, *, provider=None, yes=True, progress=lambda message: None):
    """Run the station analysis and write the same package for CLI and web users."""
    print(f"\n{site.name}  ({site.lat:.3f}, {site.lon:.3f})")
    progress("Finding a nearby NOAA station with a long, complete record…")
    station, df, start, log = choose_station(site, end, (50, 40, 30), yes)

    progress("Analyzing the weather record and checking trends…")
    print(f"\nRunning the tests on {station.label}, {start}-{end}...")
    res = analysis.run(df, start, end, site.southern)
    heights = location.elevations_ft([(site.lat, site.lon), (station.lat, station.lon)])
    ctx = narrative.Context(
        site, station, res, os.environ.get("REPORT_AUTHOR") or "Author", os.environ.get("REPORT_AFFILIATION", ""),
        heights[1] - heights[0] if heights else None, log)
    print(f"  Average temperature: {narrative.finding(res.annual)}")
    print(f"  Main signal: {narrative.signal(res)}")

    error = None
    if not provider:
        error = "no AI account was used"
    else:
        print(f"\nAsking {provider.product} for the site-specific parts...")
        try:
            ctx.llm = llm.write_sections(ctx, provider)
        except Exception as e:      # the statistics are still worth a report if the model fails
            error = str(e) if isinstance(e, providers.LLMError) else f"{type(e).__name__}: {e}"
    if error:
        print(f"\nNOTE: recommendations will be generic ({error}).")

    progress("Drawing charts and packaging the report…")
    out.mkdir(parents=True, exist_ok=True)
    print("\nDrawing figures and writing the report...")
    figs = figures.make_all(res, site.name, station.label, out / "figures")
    path = report.write_docx(narrative.build(ctx), figs, ctx, out / f"Climate_at_{report_slug(site)}.docx")
    pdf = report.to_pdf(path)
    report.write_checklist(ctx, ctx.llm, error, out / "review_checklist.md")
    df.to_csv(out / "station_data.csv", index=False)
    (out / "results.json").write_text(json.dumps(narrative.facts(ctx), indent=2, ensure_ascii=False), encoding="utf-8")
    return path, pdf


def main():
    ap = argparse.ArgumentParser(description="Generate a local climate report from NOAA data.")
    ap.add_argument("location", nargs="?", help="five-digit U.S. ZIP code, place name, or 'lat, lon'")
    ap.add_argument("--name", help="what the report should call the place")
    ap.add_argument("--end", type=int, default=date.today().year - 1, help="last year to analyze (default: last full year)")
    ap.add_argument("--no-llm", action="store_true", help="same as --provider none")
    ap.add_argument("--provider", choices=["chatgpt", "claude", "none"], help="who writes the recommendations (overrides the saved choice)")
    ap.add_argument("--yes", action="store_true", help="accept the first match and first good station")
    args = ap.parse_args()
    load_env()

    provider = choose_provider(args)
    site = choose_site(args, provider)
    out = ROOT / "outputs" / report_slug(site)
    path, pdf = generate_report(site, args.end, out, provider=provider, yes=args.yes)
    print(f"\nDone. Everything is in {out}")
    print(f"  Report:    {path.name}" + (f" and {pdf.name}" if pdf else ""))
    print("  Checklist: review_checklist.md  (read this before sharing the report)")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
    except (location.UnknownZIP, NoUsableStation) as e:
        sys.exit(str(e))
    except ConnectionError as e:
        sys.exit(f"\nA download failed. Check your internet connection and try again.\n{e}")
