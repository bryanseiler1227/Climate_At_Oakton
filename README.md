# Climate Report Generator

Enter a U.S. ZIP code, or name a forest preserve, park, or campus. The program finds the best nearby weather station, runs the tests from
*Climate at Oakton College* on its record, and writes a report in the same format.

## Run the ZIP report website on your computer

Install Python 3.10 or newer and [R](https://cran.r-project.org/). Verify that `Rscript --version` works. From the project folder on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt
python web_app.py
```

Open [127.0.0.1:8000](http://127.0.0.1:8000), enter five digits including any leading zero, and generate a report. The first run downloads the NOAA station catalogs. ZIPs with no geographic match or usable station return an explanation.

The site uses a representative point from the [2024 Census ZIP Code Tabulation Area Gazetteer](https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip). The bundled compressed table contains GEOID, INTPTLAT and INTPTLONG. Zippopotam.us provides postal names and fallback points. A ZIP point may differ from an exact location such as a mountain summit. Nearby ZIP codes can share a qualifying station. Expand the station details to check the location, distance, elevation difference when available, and rejected stations.

**ChatGPT.** The local website detects a ChatGPT session through Codex, like Peer Reviewly. For a direct connection select **Sign in with ChatGPT**, complete the OpenAI sign-in and authorize plan usage. The local app stores encrypted credentials in `.climate-account` using a key held in the browser session. Disconnect a linked account before clearing its cookies. Codex sign-in is managed independently through the CLI. Use the local version only on a trusted single-user machine and keep it bound to the loopback address.

With either ChatGPT option, generating a report sends the ZIP location and calculated facts to ChatGPT for web research and recommendations using your plan. A research failure is shown on the page. Select **General recommendations** to run without AI. Review the checklist before sharing any report.

**Download and reproduce.** Save the ZIP when the report is ready. It includes the Word report, figures, review checklist, results JSON, station observations, the exact R script executed for this run and its output tables. An optional PDF is included when LibreOffice is installed. Unzip the package and run `Rscript climate_analysis.R` from the extracted folder. The script uses base R to rebuild `r_results/annual_series.csv`, `trends.csv` and `coverage.csv` from `station_data.csv`. Python handles station selection, NOAA quality flags, LOESS smoothing, figures and document assembly. The CLI retains the original Python statistics workflow.

### Hosted service

The Docker configuration installs Python and R. Use the Render Blueprint on the `zip-code-website` branch and a single web instance. The server processes one report at a time. Files are temporary, available to the requesting browser for up to an hour, and cleared on restart. Hosted mode offers general reports by default. It has no access to a visitor's local Codex login.

[Hosted ChatGPT plan access](https://developers.openai.com/siwc/token-sharing-open-source) requires OpenAI approval. For an approved client with plan usage, configure `CLIMATE_ORIGIN` as the exact public HTTPS origin, register its `/auth/callback` URL, and set `OPENAI_CLIENT_ID` and, for a confidential client using client_secret_post, `OPENAI_CLIENT_SECRET` in the hosting service. Hosted credentials are temporary. The local registration flow is only enabled by the loopback launcher.

## Original Python CLI setup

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

## Run the CLI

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
