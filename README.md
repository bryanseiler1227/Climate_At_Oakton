# Climate Report Generator

Enter a U.S. ZIP code, or name a forest preserve, park, or campus. The program finds the best nearby weather station, runs the tests from
*Climate at Oakton College* on its record, and writes a report in the same format.

## Website

From the project folder on macOS or Linux:

```sh
python -m pip install -r requirements-web.txt
python -m flask --app web_app run
```

Open [localhost:5000](http://127.0.0.1:5000), enter a five-digit U.S. ZIP code, and select **Generate report**. The report uses the ZIP directory's representative location. ZIP codes without a mapped location or areas without a suitable NOAA record return an explanation. The first report on a fresh server may take a few minutes while it downloads NOAA's station catalogs.

The site shows the main finding, station, and temperature trend. Download the Word report or a ZIP with all generated files, including the charts, station data, results, checklist, and a copy of the source code. A standalone source ZIP is also available at the top of the page. Generated files are temporary. Download them when the report is ready. PDFs are included if LibreOffice is available on the server.

The website generates reports with generic recommendations. Visitors can copy their populated report prompt and open ChatGPT to sign in on chatgpt.com and discuss the results. [OpenAI's website sign-in integration](https://developers.openai.com/siwc/website) is limited to approved partners and requires a registered client and callback URL. The existing Codex sign-in is available in the local CLI.

### Deploy from GitHub

Put this folder at the root of a GitHub repository and connect it to a Python web host. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site) serves static files, while this application runs Python to generate reports. The included [Render Blueprint](https://render.com/docs/infrastructure-as-code) defines a web service. In Render, choose **New → Blueprint** and select the GitHub repository and branch containing `render.yaml`.

Keep one server process and one instance for this version. It queues report jobs in that process, runs one report at a time, and holds downloads in temporary storage. A server restart clears pending jobs and downloads. Use another worker design and shared storage before scaling beyond one instance.

## Set up (once)

Needs Python 3.10 or newer. Open this folder in VS Code, then in the terminal:

```
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env
```

### Sign in with ChatGPT

The first time you run it, choose **1. ChatGPT**. Your browser opens, you sign in, and the program remembers the choice. Usage counts
against your ChatGPT plan's Codex limits, with no API key.

The sign-in is handled by Codex, OpenAI's command-line tool. If you don't have it: `npm install -g @openai/codex`. If you already use
Codex with ChatGPT, you are already signed in. The program never sees your password or token. It runs Codex from an empty folder with
its command, app, and browser tools turned off, so only web search is left.

- See who is signed in: `codex login status`
- Sign out: `codex logout` (this also signs out Codex everywhere else on this computer)
- Change the choice: edit `AI_PROVIDER` in `.env`, or add `--provider claude` for one run

This sign-in is for the local CLI.

### Or use Claude

Paste an Anthropic API key (from https://platform.claude.com) after `ANTHROPIC_API_KEY=` in `.env`. It is billed separately from a
Claude subscription. You can also choose neither, and the recommendations will be generic.

## Run

Press **F5** in VS Code (pick `.venv` as the interpreter if asked), or:

```
python main.py
python main.py 60016 --provider none --yes
python main.py "Busse Woods, Illinois"
python main.py "42.06, -87.87" --name "Oakton College" --yes
```

Options: `--provider chatgpt|claude|none` picks who writes the recommendations, `--end 2024` changes the last year, `--yes` accepts the first match and first good station.

Results go to `outputs/<place>/`: the Word report (plus a PDF if LibreOffice is installed), the figures, the data,
`results.json`, and `review_checklist.md`. Read the checklist before sharing a report.

## How the station is chosen

1. The nearest international airport.
2. Every other airport by distance, then every other NOAA station, within 75 miles; then the same out to 150 miles.

A station must have at least 90% of its years complete, where a complete year has 90% of its days and no month mostly missing. If
nothing has a 50-year record, it tries 40 and then 30. Each rejection and its reason is printed and written into the Methods section.

## Who writes what

| Part | Written by |
|---|---|
| Station choice, statistics, figures | Code |
| Abstract, Introduction, Methods, Results, Conclusion | Your original sentences, with numbers and claims filled in by code |
| Site description, recommendations, closing implications | ChatGPT or Claude, after a web search, using your recommendations as the model |

That text is checked by code: numbers must appear in the results or research notes, and the page cited for each species must exist and
mention it. That catches invented figures and sources. It does not prove a page supports the whole claim, so the checklist lists every
species claim with its link.

## Tests

`python -m pytest` reruns the analysis on the O'Hare temperatures from the original project and compares it with the published numbers.

Two differences from the paper are deliberate:

- The paper's cold and heat thresholds used `YEAR < 2025`, which leaves out 2025. This program includes the final year, so O'Hare's
  cold threshold trend is +0.177°F per year instead of +0.187. The conclusion does not change.
- Years with too many missing days are dropped. The R code averaged whatever was there.

## Files

`main.py` runs everything. In `climate_report/`: `location.py` (place search), `stations.py` (station search), `data.py` (NOAA download and
checks), `analysis.py` (the tests), `figures.py`, `narrative.py` (report text), `llm.py` (prompts and checks), `providers.py` (ChatGPT and Claude), `report.py` (Word file).

Data: NOAA GHCN-Daily, OurAirports, © OpenStreetMap contributors, Open-Meteo, Zippopotam.us.
