"""The two ways to reach a language model.

ChatGPT   Signs in with your ChatGPT account through OpenAI's own Codex command-line tool. Codex opens the
          browser, keeps the sign-in, and refreshes it. This program never sees a password or token.
Claude    Uses an Anthropic API key from .env.

Each offers ask(prompt, schema) -> dict, and research(prompt) -> (notes, {url: title}).
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class LLMError(Exception):
    pass


TEXT = {"type": "string"}


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


# ---------- ChatGPT, through Codex ----------

CODEX_PLACES = ["~/.npm-global/bin/codex", "~/.local/bin/codex", "/opt/homebrew/bin/codex", "/usr/local/bin/codex",
                "/Applications/Codex.app/Contents/Resources/codex", "/Applications/ChatGPT.app/Contents/Resources/codex"]
INSTALL = "npm install -g @openai/codex"
# The report only needs text and web search, so everything that could touch this computer is switched off.
UNNEEDED = ["shell_tool", "unified_exec", "apps", "plugins", "hooks", "browser_use", "browser_use_external", "in_app_browser",
            "computer_use", "image_generation", "view_image"]


def find_codex():
    for c in ["codex", *CODEX_PLACES]:
        hit = shutil.which(os.path.expanduser(c))
        if hit:
            return hit
    return None


class ChatGPT:
    product, company, url = "ChatGPT", "OpenAI", "https://chatgpt.com"

    def __init__(self, codex=None, timeout=1200):
        self.codex = codex or find_codex()
        self.timeout = timeout
        self.model = os.environ.get("CHATGPT_MODEL", "")
        self._help = self._features = None

    def _env(self):
        """Leave API keys out, so usage goes to the ChatGPT plan and never to a key by accident."""
        return {k: v for k, v in os.environ.items() if k not in ("CODEX_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")}

    def _run(self, *args, **kw):
        return subprocess.run([self.codex, *args], env=self._env(), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", **kw)

    def status(self):
        """'missing' (no Codex), 'signed out', 'chatgpt', or 'other' (signed in with an API key or similar)."""
        if not self.codex:
            return "missing"
        try:
            r = self._run("login", "status", timeout=30)
        except (OSError, subprocess.SubprocessError):
            return "missing"
        text = (r.stdout + r.stderr).lower()
        if r.returncode != 0 or "not logged in" in text:
            return "signed out"
        return "chatgpt" if "using chatgpt" in text else "other"

    def sign_in(self):
        """Hand over to Codex's own sign-in page. Returns True once a ChatGPT account is signed in."""
        try:
            subprocess.run([self.codex, "login"], env=self._env(), timeout=600)
        except (OSError, subprocess.SubprocessError):
            return False
        return self.status() == "chatgpt"

    def _options(self, search):
        if self._help is None:
            self._help = self._run("exec", "--help", timeout=30).stdout
            listed = self._run("features", "list", timeout=30).stdout.split("\n")
            self._features = {line.split()[0] for line in listed if line.strip()}
        if "--output-schema" not in self._help:
            raise LLMError(f"this version of Codex is too old; update it with: {INSTALL}")
        opts = ["--skip-git-repo-check", "--sandbox", "read-only"]
        opts += [o for o in ("--ephemeral", "--ignore-user-config", "--ignore-rules") if o in self._help]
        for f in UNNEEDED:
            if f in self._features:
                opts += ["--disable", f]
        mode = "live" if search else "disabled"
        opts += ["--web-search", mode] if "--web-search" in self._help else ["-c", f'web_search="{mode}"']
        return opts + (["-m", self.model] if self.model else [])

    def ask(self, prompt, schema, search=False):
        if self.status() != "chatgpt":
            raise LLMError("no ChatGPT account is signed in")
        with tempfile.TemporaryDirectory() as tmp:      # an empty folder, so there is nothing to read
            work = Path(tmp) / "work"
            work.mkdir()
            (Path(tmp) / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
            answer = Path(tmp) / "answer.json"
            try:
                r = self._run("exec", *self._options(search), "--json", "--output-schema", str(Path(tmp) / "schema.json"),
                              "-o", str(answer), "-C", str(work), "-", input=prompt, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                raise LLMError(f"ChatGPT did not finish within {self.timeout // 60} minutes") from None
            text = answer.read_text(encoding="utf-8") if answer.exists() else ""
        if r.returncode != 0 or not text.strip():
            raise LLMError(self._reason(r))
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise LLMError("ChatGPT's answer was not in the expected format") from None

    @staticmethod
    def _reason(r):
        """The most useful line Codex gave: usage limit reached, sign-in expired, model not available..."""
        found = ""
        for line in r.stdout.splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(e, dict) and e.get("type") in ("error", "turn.failed"):
                err = e.get("error")
                found = e.get("message") or (err.get("message") if isinstance(err, dict) else err) or found
        last = [x for x in r.stderr.splitlines() if x.strip()][-1:]
        return "ChatGPT could not answer: " + str(found or (last[0] if last else f"Codex exited with code {r.returncode}"))[:400]

    def research(self, prompt):
        out = self.ask(prompt + "\n\nReturn the notes, and the title and exact URL of every page you used.",
                       obj(notes=TEXT, sources={"type": "array", "items": obj(title=TEXT, url=TEXT)}), search=True)
        return out["notes"], {s["url"]: s["title"] for s in out["sources"] if s["url"].startswith("http")}


# ---------- Claude, with an API key ----------

class Claude:
    product, company, url = "Claude", "Anthropic", "https://claude.ai"

    def __init__(self, client=None):
        self.model = os.environ.get("CLAUDE_MODEL") or "claude-sonnet-5-6"
        self._client = client

    @staticmethod
    def has_key():
        return bool(os.environ.get("ANTHROPIC_API_KEY"))

    @property
    def client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic()
        return self._client

    @staticmethod
    def _text(content):
        return "".join(b.text for b in content if b.type == "text")

    def ask(self, prompt, schema):
        msg = self.client.messages.create(
            model=self.model, max_tokens=12000, messages=[{"role": "user", "content": prompt}],
            output_config={"format": {"type": "json_schema", "schema": schema}})
        if msg.stop_reason != "end_turn":
            raise LLMError(f"Claude stopped early ({msg.stop_reason})")
        return json.loads(self._text(msg.content))

    def research(self, prompt):
        messages, notes, found = [{"role": "user", "content": prompt}], "", {}
        for _ in range(4):
            msg = self.client.messages.create(model=self.model, max_tokens=12000, messages=messages,
                                              tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}])
            for b in msg.content:
                if b.type == "web_search_tool_result" and isinstance(b.content, list):
                    found.update({x.url: x.title for x in b.content})
            notes += self._text(msg.content)
            if msg.stop_reason != "pause_turn":
                break
            messages.append({"role": "assistant", "content": msg.content})
        return notes, found
