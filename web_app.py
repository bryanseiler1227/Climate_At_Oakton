"""Local ZIP reports using the original Python station picker and Oakton report writer."""

import json
import os
import re
import secrets
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from cryptography.fernet import Fernet
from flask import Flask, render_template, request, send_file, session, url_for

from climate_report import figures, llm, location, narrative, providers, r_analysis, report
from climate_report.chat_account import Accounts, LinkedChatGPT, PLAN
from main import ROOT, choose_station, load_env

MAX_PENDING = 4
MAX_JOBS = 40
REPORT_LIFETIME = 60 * 60


class NoUsableStation(ValueError):
    pass


@dataclass
class Job:
    postal_code: str
    year: int
    owner: str = field(repr=False)
    mode: str
    id: str = field(default_factory=lambda: uuid4().hex)
    state: str = "queued"
    message: str = "Waiting for a report slot…"
    finished_at: float | None = None
    facts: dict | None = None
    downloads: dict[str, Path] = field(default_factory=dict)


def generate_report(job, out, provider, progress):
    progress(f"Looking up ZIP code {job.postal_code}…")
    site = location.lookup_zip(job.postal_code)
    progress(f"Checking NOAA stations near {site.name}…")
    try:
        station, df, start, log = choose_station(site, job.year, (50, 40, 30), yes=True)
    except SystemExit as exc:
        raise NoUsableStation("No usable station found for this ZIP code.") from exc

    progress(f"Analyzing {station.label} ({station.station_id}), {start}–{job.year}…")
    res = r_analysis.run(df, start, job.year, site, station, out)
    heights = location.elevations_ft([(site.lat, site.lon), (station.lat, station.lon)])
    ctx = narrative.Context(
        site, station, res, os.environ.get("REPORT_AUTHOR") or "Author", os.environ.get("REPORT_AFFILIATION", ""),
        heights[1] - heights[0] if heights else None, log)
    if provider:
        try:
            ctx.llm = llm.write_sections(ctx, provider, say=lambda message: progress(message.strip()))
        except Exception as exc:
            raise providers.LLMError("ChatGPT could not finish the research. Check your connection and plan access, "
                                     "then retry or select general recommendations.") from exc

    progress("Drawing figures and writing the report…")
    figs = figures.make_all(res, site.name, station.label, out / "figures")
    word = report.write_docx(narrative.build(ctx), figs, ctx, out / f"Climate_at_{job.postal_code}.docx")
    pdf = report.to_pdf(word)
    report.write_checklist(ctx, ctx.llm, None, out / "review_checklist.md")
    facts = narrative.facts(ctx)
    facts["recommendations"] = "ChatGPT" if ctx.llm else "general"
    results = out / "results.json"
    results.write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
    package = out / f"climate-report-{job.postal_code}.zip"
    with ZipFile(package, "w", ZIP_DEFLATED) as archive:
        for path in sorted(out.rglob("*")):
            if path.is_file() and path != package:
                archive.write(path, Path(package.stem) / path.relative_to(out))
    downloads = {"word": word, "results": results, "package": package,
                 "script": out / r_analysis.SCRIPT_NAME, "data": out / "station_data.csv"}
    if pdf:
        downloads["pdf"] = pdf
    return facts, downloads


def create_app(*, local=False, storage=None):
    load_env()
    app = Flask(__name__)
    workspace = TemporaryDirectory(prefix="climate-reports-")
    app.extensions["report_workspace"] = workspace
    work = Path(workspace.name)
    root = Path(storage or (ROOT / ".climate-account" if local else work / "accounts"))
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    secret = root / "session.key"
    if not secret.exists():
        with secret.open("xb") as f:
            f.write(secrets.token_bytes(32))
    app.config.update(MAX_CONTENT_LENGTH=1024, SECRET_KEY=secret.read_bytes(),
                      SESSION_COOKIE_NAME="climate_session", SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=not local, SESSION_COOKIE_HTTPONLY=True)
    accounts = Accounts(app, local, root)
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="climate-report")
    jobs: dict[str, Job] = {}
    lock = Lock()

    @app.before_request
    def guard():
        if local and (request.remote_addr != "127.0.0.1" or not re.fullmatch(r"127\.0\.0\.1:\d+", request.host)
                      or request.headers.get("X-Forwarded-For")):
            return {"message": "Use the local address at 127.0.0.1."}, 403
        if accounts.enabled:
            origin = request.host_url.rstrip("/") if local else accounts.origin
            if request.method == "POST" and request.headers.get("Origin") != origin:
                return {"message": "Open the report page and try again."}, 403
        if "owner" not in session:
            session["owner"] = Fernet.generate_key().decode()
            session.permanent = True

    def remove(job):
        shutil.rmtree(work / job.id, ignore_errors=True)
        del jobs[job.id]

    def prune():
        now = monotonic()
        for job in list(jobs.values()):
            if job.finished_at is not None and now - job.finished_at >= REPORT_LIFETIME:
                remove(job)

    def run(job):
        def progress(message):
            with lock:
                job.state, job.message = "running", message

        out = work / job.id
        downloads = {}
        facts = None
        try:
            provider = None
            if job.mode == "codex":
                provider = providers.ChatGPT()
                if provider.status() != "chatgpt":
                    raise providers.LLMError("Sign in to ChatGPT through Codex and reload this page.")
            elif job.mode == "linked":
                provider = LinkedChatGPT(accounts, job.owner)
            facts, downloads = generate_report(job, out, provider, progress)
            state, message = "ready", "Your climate report is ready."
        except (location.UnknownZIP, NoUsableStation, providers.LLMError) as exc:
            state, message = "failed", str(exc)
        except ConnectionError:
            state, message = "failed", "A climate data service is temporarily unavailable. Please try again."
        except Exception:
            app.logger.exception("Report generation failed for ZIP %s", job.postal_code)
            state, message = "failed", "The report could not be generated. Please try again."
        if state == "failed":
            shutil.rmtree(out, ignore_errors=True)
        with lock:
            job.state, job.message = state, message
            job.facts, job.downloads = facts, downloads
            job.finished_at = monotonic()

    def details(job):
        response = {"id": job.id, "zip": job.postal_code, "state": job.state, "message": job.message}
        if job.state == "ready":
            response["facts"] = job.facts
            response["downloads"] = {kind: url_for("download", job_id=job.id, kind=kind)
                                     for kind in job.downloads}
        return response

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        account = accounts.read(session["owner"]) if accounts.enabled else None
        return render_template("index.html", enabled=accounts.enabled, account=bool(account),
                               linked=bool(account and PLAN in account.get("scope", "").split()),
                               codex=local and providers.ChatGPT().status() == "chatgpt",
                               failed=request.args.get("auth") == "failed")

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

    @app.post("/reports")
    def start():
        payload = request.get_json(silent=True)
        postal_code = payload.get("zip") if isinstance(payload, dict) else None
        if not isinstance(postal_code, str) or not location.ZIP_CODE.fullmatch(postal_code.strip()):
            return {"message": "Enter a five-digit U.S. ZIP code."}, 400
        postal_code = postal_code.strip()
        mode = payload.get("mode", "general")
        owner = session["owner"]
        if mode == "linked" and accounts.enabled:
            account = accounts.read(owner)
            if not account or PLAN not in account.get("scope", "").split():
                return {"message": "Connect ChatGPT and authorize plan usage first."}, 401
        elif mode != "general" and not (local and mode == "codex"):
            return {"message": "This research option is unavailable."}, 400

        with lock:
            prune()
            for job in jobs.values():
                if (job.owner, job.postal_code, job.mode) == (owner, postal_code, mode) and job.finished_at is None:
                    return details(job), 202
            if sum(job.finished_at is None for job in jobs.values()) >= MAX_PENDING:
                return {"message": "All report slots are busy. Please try again in a few minutes."}, 429
            if len(jobs) >= MAX_JOBS:
                remove(min((job for job in jobs.values() if job.finished_at is not None), key=lambda j: j.finished_at))
            job = Job(postal_code, date.today().year - 1, owner, mode)
            jobs[job.id] = job
            executor.submit(run, job)
            return details(job), 202

    @app.get("/reports/<job_id>")
    def status(job_id):
        with lock:
            prune()
            job = jobs.get(job_id)
            if not job or job.owner != session["owner"]:
                return {"message": "This report has expired or is unavailable. Generate it again."}, 404
            return details(job)

    @app.get("/reports/<job_id>/download/<kind>")
    def download(job_id, kind):
        with lock:
            prune()
            job = jobs.get(job_id)
            path = job.downloads.get(kind) if job and job.owner == session["owner"] else None
            if not path:
                return {"message": "This download is unavailable. Generate the report again."}, 404
            return send_file(path, as_attachment=True)

    return app


if __name__ == "__main__":
    import logging

    # Keep OAuth callback query strings out of local access logs.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    # macOS can abort a forked worker when a download reads system proxy settings.
    app = create_app(local=True)
    print("Open http://127.0.0.1:8000/ to generate a climate report.", flush=True)
    app.run(host="127.0.0.1", port=8000, threaded=True, debug=False, use_reloader=False)
