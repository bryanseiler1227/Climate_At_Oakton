"""Web entry point for ZIP-based climate reports."""

import io
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from flask import Flask, render_template, request, send_file, url_for

from climate_report import location
from main import NoUsableStation, ROOT, generate_report, load_env

MAX_PENDING = 4
MAX_JOBS = 40
REPORT_LIFETIME = 60 * 60

SOURCE_FILES = (
    ".env.example", ".gitignore", "README.md", "main.py", "web_app.py",
    "requirements.txt", "requirements-web.txt", "render.yaml",
    "reference/original_recommendations.txt", "templates/index.html",
    "static/app.js", "static/styles.css", "static/forest.webp",
)
SOURCE_PATTERNS = ("climate_report/*.py", "tests/test_*.py", "tests/data/*.csv.gz")


@lru_cache(maxsize=1)
def source_archive():
    target = io.BytesIO()
    paths = [ROOT / name for name in SOURCE_FILES]
    for pattern in SOURCE_PATTERNS:
        paths.extend(sorted(ROOT.glob(pattern)))
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, Path("climate-report-generator") / path.relative_to(ROOT))
    return target.getvalue()


@dataclass
class Job:
    postal_code: str
    year: int
    id: str = field(default_factory=lambda: uuid4().hex)
    state: str = "queued"
    message: str = "Waiting for a report slot…"
    finished_at: float | None = None
    facts: dict | None = None
    downloads: dict[str, Path] = field(default_factory=dict)


def create_app():
    load_env()
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1024

    workspace = TemporaryDirectory(prefix="climate-reports-")
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="climate-report")
    jobs: dict[str, Job] = {}
    lock = Lock()

    def remove(job):
        shutil.rmtree(Path(workspace.name) / job.id, ignore_errors=True)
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

        out = Path(workspace.name) / job.id
        downloads = {}
        facts = None
        try:
            progress(f"Looking up ZIP code {job.postal_code}…")
            site = location.lookup_zip(job.postal_code)
            word, pdf = generate_report(site, job.year, out, progress=progress)
            results = out / "results.json"
            facts = json.loads(results.read_text(encoding="utf-8"))
            package = out / f"climate-report-{job.postal_code}.zip"
            with ZipFile(package, "w", ZIP_DEFLATED) as archive:
                for path in sorted(out.rglob("*")):
                    if path.is_file() and path != package:
                        archive.write(path, Path("report") / path.relative_to(out))
                archive.writestr("climate-report-source.zip", source_archive())
            downloads = {"word": word, "results": results, "package": package}
            if pdf:
                downloads["pdf"] = pdf
            state, message = "ready", "Your climate report is ready."
        except location.UnknownZIP as exc:
            state, message = "failed", str(exc)
        except NoUsableStation:
            state, message = "failed", "No nearby NOAA station had a usable long-term record for this ZIP code."
        except ConnectionError:
            app.logger.exception("Climate data download failed for ZIP %s", job.postal_code)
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
        if request.path.startswith("/reports/") or request.path == "/reports":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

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
        year = date.today().year - 1

        with lock:
            prune()
            for job in jobs.values():
                if (job.postal_code, job.year) == (postal_code, year) and job.state != "failed":
                    return details(job), 200 if job.state == "ready" else 202
            if sum(job.finished_at is None for job in jobs.values()) >= MAX_PENDING:
                return {"message": "All report slots are busy. Please try again in a few minutes."}, 429
            if len(jobs) >= MAX_JOBS:
                oldest = min((job for job in jobs.values() if job.finished_at is not None),
                             key=lambda job: job.finished_at)
                remove(oldest)
            job = Job(postal_code, year)
            jobs[job.id] = job
            executor.submit(run, job)
            return details(job), 202

    @app.get("/reports/<job_id>")
    def status(job_id):
        with lock:
            prune()
            job = jobs.get(job_id)
            if not job:
                return {"message": "This report has expired or is unavailable. Generate it again."}, 404
            return details(job)

    @app.get("/reports/<job_id>/download/<kind>")
    def download(job_id, kind):
        with lock:
            prune()
            job = jobs.get(job_id)
            path = job.downloads.get(kind) if job else None
            if not path:
                return {"message": "This download is unavailable. Generate the report again."}, 404
            return send_file(path, as_attachment=True)

    @app.get("/source.zip")
    def source():
        return send_file(io.BytesIO(source_archive()), mimetype="application/zip",
                         as_attachment=True, download_name="climate-report-source.zip")

    return app


app = create_app()
