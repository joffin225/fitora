"""Fitora desktop app (macOS): a native window around the local Fitora server, plus a first-launch assistant.

Started by Fitora.app/Contents/MacOS/Fitora, which has already created a Python environment containing pywebview.
Only the standard library and pywebview are imported at module level: everything else (FastAPI, PyTorch…) is
installed by the setup assistant on first launch.

FITORA_APP_HOME (default ~/Library/Application Support/Fitora):
  venv/  python/  cache/   private Python + AI engine (deleting the folder removes everything)
  data/                    wardrobe photos, database, trained models
  fitora.env               user settings (FITORA_* variables)
  setup_state.json         what the assistant has finished
  logs/                    launcher.log, fitora.log
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import webview

APP_DIR = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("FITORA_APP_HOME") or Path.home() / "Library/Application Support/Fitora")
UV = os.environ.get("FITORA_UV") or shutil.which("uv") or "uv"
LOCK = APP_DIR / "requirements.lock"
STATE_FILE = HOME / "setup_state.json"
ENV_FILE = HOME / "fitora.env"
DEFAULT_PORT = 47900
OLLAMA = "http://127.0.0.1:11434"
OLLAMA_ZIP = "https://github.com/ollama/ollama/releases/latest/download/Ollama-darwin.zip"
BUILD_INFO = json.loads((APP_DIR / "build_info.json").read_text()) if (APP_DIR / "build_info.json").exists() else {}
VERSION = BUILD_INFO.get("version", "dev")
REPO = BUILD_INFO.get("repo", "")
STEPS = ("engine", "ollama", "embeddings")

for d in (HOME, HOME / "logs", HOME / "data"):
    d.mkdir(parents=True, exist_ok=True)
log = logging.getLogger("fitora.desktop")
_h = RotatingFileHandler(HOME / "logs" / "fitora.log", maxBytes=2_000_000, backupCount=3)
_h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_h])


# ------------------------------------------------------------------ helpers
def lock_hash() -> str:
    return hashlib.sha256(LOCK.read_bytes()).hexdigest()[:16] if LOCK.exists() else "none"


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def write_state(**changes) -> None:
    STATE_FILE.write_text(json.dumps({**read_state(), **changes}, indent=2))


def read_env() -> dict[str, str]:
    out = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def write_env(**values) -> None:
    env = {**read_env(), **{k: str(v) for k, v in values.items()}}
    ENV_FILE.write_text("".join(f"{k}={v}\n" for k, v in env.items()))


def _yaml_value(section: str, key: str, default: str) -> str:
    text = (APP_DIR / "configs" / "settings.yaml").read_text()
    m = re.search(rf"^{section}:\s*\n(?:\s+.*\n)*?\s+{key}:\s*['\"]?([^'\"\s#]+)", text, re.M)
    return m.group(1) if m else default


def llm_model() -> str:
    return read_env().get("FITORA_LLM_MODEL") or _yaml_value("llm", "model", "qwen3-vl:8b-instruct")


def embedder() -> str:
    return read_env().get("FITORA_EMBEDDER") or _yaml_value("vision", "embedder", "marqo-fashionsiglip")


def http_json(url: str, data: dict | None = None, timeout: float = 5) -> dict:
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def ollama_running() -> bool:
    try:
        http_json(f"{OLLAMA}/api/version", timeout=2)
        return True
    except (OSError, ValueError):
        return False


def ollama_app() -> Path | None:
    for p in (Path("/Applications/Ollama.app"), Path.home() / "Applications/Ollama.app"):
        if p.exists():
            return p
    return None


def is_ready(s: dict | None = None) -> bool:
    s = s or read_state()
    return s.get("engine") == lock_hash() and s.get("embeddings") == "done" and s.get("ollama") in ("done", "skipped")


def dir_size(path: Path) -> int:
    try:
        return int(subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True, timeout=20).stdout.split()[0]) * 1024
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return 0


# ------------------------------------------------------------------ setup assistant
class Setup:
    def __init__(self):
        s = read_state()
        self.steps = {
            "engine": {"status": "done" if s.get("engine") == lock_hash() else "pending", "progress": None, "message": ""},
            "ollama": {"status": s.get("ollama", "pending"), "progress": None, "message": ""},
            "embeddings": {"status": s.get("embeddings", "pending"), "progress": None, "message": ""},
        }
        self.log_lines: list[str] = []
        self.auto_open = all(self.steps[k]["status"] in ("done", "skipped") for k in ("ollama", "embeddings"))
        self.started = False
        self.lock = threading.Lock()

    def set(self, step: str, **kw) -> None:
        with self.lock:
            self.steps[step].update(kw)
        if kw.get("status") in ("done", "skipped"):
            write_state(**{step: lock_hash() if step == "engine" else kw["status"]})

    def say(self, line: str) -> None:
        line = line.rstrip()
        if line:
            log.info("setup: %s", line)
            with self.lock:
                self.log_lines = (self.log_lines + [line])[-200:]

    def busy(self) -> bool:
        return any(s["status"] == "running" for s in self.steps.values())

    def snapshot(self) -> dict:
        with self.lock:
            return {"steps": json.loads(json.dumps(self.steps)), "log": self.log_lines[-12:], "ready": is_ready(),
                    "auto_open": self.auto_open, "llm_model": llm_model(), "embedder": embedder(), "version": VERSION,
                    "home": str(HOME)}

    def start(self) -> None:
        if self.started:
            return
        self.started = True
        threading.Thread(target=self._engine_then_embeddings, daemon=True).start()
        if self.steps["ollama"]["status"] not in ("done", "skipped"):
            threading.Thread(target=self.prepare_ollama, daemon=True).start()

    def _engine_then_embeddings(self) -> None:
        if self.steps["engine"]["status"] != "done":
            self.install_engine()
        if self.steps["engine"]["status"] == "done" and self.steps["embeddings"]["status"] != "done":
            self.download_embeddings()

    # step 1: AI engine from the pinned lock file
    def install_engine(self) -> None:
        self.set("engine", status="running", progress=0.0, message="Downloading the AI engine…")
        expected = int(BUILD_INFO.get("expected_cache_bytes") or 1_600_000_000)
        cache = Path(os.environ.get("UV_CACHE_DIR") or HOME / "cache")
        start, done = dir_size(cache), threading.Event()

        def watch():
            while not done.wait(3):
                grown = max(dir_size(cache) - start, 0)
                self.set("engine", progress=min(grown / expected, 0.97), message=f"Downloading and unpacking… {grown / 1e9:.1f} GB")

        threading.Thread(target=watch, daemon=True).start()
        self.say("$ uv pip sync requirements.lock")
        try:
            proc = subprocess.Popen([UV, "pip", "sync", "--python", sys.executable, str(LOCK)], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, env={**os.environ, "UV_CACHE_DIR": str(cache), "NO_COLOR": "1"})
            for line in proc.stdout:
                self.say(line)
            code = proc.wait()
        except OSError as exc:
            code = -1
            self.say(str(exc))
        done.set()
        if code == 0:
            self.set("engine", status="done", progress=1.0, message="Installed")
        else:
            self.set("engine", status="error", progress=None, message="Installation failed. Check your internet connection and click Retry.")

    # step 2: Ollama + the vision-language model (optional: Fitora works on embeddings alone)
    def prepare_ollama(self) -> None:
        self.set("ollama", status="running", progress=None, message="Looking for Ollama…")
        if not ollama_running():
            app = ollama_app()
            if app:
                subprocess.run(["open", "-g", str(app)], check=False)
            elif shutil.which("ollama"):
                subprocess.Popen([shutil.which("ollama"), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            else:
                self.set("ollama", status="action", message="Ollama (free, runs the vision model locally) is not installed.")
                return
            for _ in range(60):
                if ollama_running():
                    break
                time.sleep(1)
            else:
                self.set("ollama", status="error", message="Ollama did not start. Open the Ollama app, then click Retry.")
                return
        self.pull_model()

    def install_ollama(self) -> None:
        self.set("ollama", status="running", progress=0.0, message="Downloading Ollama…")
        target = Path.home() / "Applications"
        target.mkdir(exist_ok=True)
        tmp = HOME / "Ollama-darwin.zip"
        try:
            with urllib.request.urlopen(OLLAMA_ZIP, timeout=60) as r, open(tmp, "wb") as f:
                total, got = int(r.headers.get("Content-Length") or 0), 0
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        self.set("ollama", progress=got / total, message=f"Downloading Ollama… {got / 1e6:.0f} of {total / 1e6:.0f} MB")
            subprocess.run(["ditto", "-x", "-k", str(tmp), str(target)], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            self.say(f"Ollama download failed: {exc}")
            self.set("ollama", status="error", message="Couldn't download Ollama. Install it from ollama.com, then click Retry.")
            return
        finally:
            tmp.unlink(missing_ok=True)
        self.prepare_ollama()

    def pull_model(self) -> None:
        model = llm_model()
        try:
            if any(t.get("name") in (model, f"{model}:latest") for t in http_json(f"{OLLAMA}/api/tags").get("models", [])):
                self.set("ollama", status="done", progress=1.0, message=f"{model} is ready")
                write_env(FITORA_TAGGING="vlm")
                return
        except (OSError, ValueError):
            pass
        self.set("ollama", progress=0.0, message=f"Downloading the vision model {model}…")
        req = urllib.request.Request(f"{OLLAMA}/api/pull", data=json.dumps({"model": model, "stream": True}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                for raw in r:
                    msg = json.loads(raw or b"{}")
                    if msg.get("error"):
                        raise RuntimeError(msg["error"])
                    if msg.get("total") and msg.get("completed") is not None:
                        self.set("ollama", progress=msg["completed"] / msg["total"],
                                 message=f"Downloading {model}… {msg['completed'] / 1e9:.1f} of {msg['total'] / 1e9:.1f} GB")
        except (OSError, ValueError, RuntimeError) as exc:
            self.say(f"Model download failed: {exc}")
            self.set("ollama", status="error", message=f"Couldn't download {model}. Click Retry.")
            return
        write_env(FITORA_TAGGING="vlm")
        self.set("ollama", status="done", progress=1.0, message=f"{model} is ready")

    def skip_ollama(self) -> None:
        write_env(FITORA_TAGGING="zero-shot")
        self.set("ollama", status="skipped", message="Skipped: Fitora uses quick tags from image embeddings. Add Ollama later in Settings.")

    # step 3: fashion embedding model (needs the engine)
    def download_embeddings(self) -> None:
        key = embedder()
        self.set("embeddings", status="running", progress=None, message=f"Downloading the fashion model ({key})…")
        code = ("import sys; sys.path.insert(0, %r); from ai.vision.embedders import get_embedder; "
                "e = get_embedder(%r); print('dim', e.dim)") % (str(APP_DIR), key)
        try:
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=3600,
                                  env={**os.environ, "HF_HUB_DISABLE_PROGRESS_BARS": "1"})
            ok = proc.returncode == 0
            if not ok:
                self.say(proc.stderr[-800:])
        except (OSError, subprocess.TimeoutExpired) as exc:
            ok = False
            self.say(str(exc))
        if ok:
            self.set("embeddings", status="done", progress=1.0, message="Ready")
        else:
            self.set("embeddings", status="error", message="Couldn't download the fashion model. Click Retry.")


# ------------------------------------------------------------------ local server
class Server:
    def __init__(self):
        self.port = None
        self.server = None

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> str:
        if self.server:
            return self.url()
        port = DEFAULT_PORT
        with socket.socket() as s:
            busy = s.connect_ex(("127.0.0.1", port)) == 0
        if busy:
            try:
                if http_json(f"http://127.0.0.1:{port}/system/health").get("app") == "Fitora":
                    self.port = port
                    return self.url()
            except (OSError, ValueError):
                pass
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
        self.port = port
        os.environ.update({"FITORA_HOME": str(HOME / "data"), "FITORA_ENV_FILE": str(ENV_FILE), "FITORA_DESKTOP": "true"})
        sys.path.insert(0, str(APP_DIR))
        import uvicorn

        from backend.main import app

        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None))
        threading.Thread(target=self.server.run, daemon=True, name="fitora-server").start()
        for _ in range(300):
            if self.server.started:
                break
            time.sleep(0.05)
        log.info("Fitora %s serving on %s", VERSION, self.url())
        return self.url()

    def running_jobs(self) -> int:
        if not self.server:
            return 0
        try:
            jobs = json.loads(urllib.request.urlopen(f"{self.url()}jobs?limit=20", timeout=2).read())
            return sum(1 for j in jobs if j.get("status") in ("queued", "running"))
        except (OSError, ValueError):
            return 0


# ------------------------------------------------------------------ JS bridge
class Api:
    def __init__(self, setup: Setup, server: Server):
        self._setup, self._server, self._window = setup, server, None

    def status(self):
        self._setup.start()
        return self._setup.snapshot()

    def retry(self, step: str):
        target = {"engine": self._setup._engine_then_embeddings, "ollama": self._setup.prepare_ollama,
                  "embeddings": self._setup.download_embeddings}.get(step)
        if target:
            threading.Thread(target=target, daemon=True).start()
        return True

    def install_ollama(self):
        threading.Thread(target=self._setup.install_ollama, daemon=True).start()
        return True

    def skip(self, step: str):
        if step == "ollama":
            self._setup.skip_ollama()
        return True

    def open_url(self, url: str):
        if url.startswith(("https://", "http://127.0.0.1")):
            webbrowser.open(url)
        return True

    def open_app(self):
        if not is_ready():
            return {"ok": False}
        self._window.load_url(self._server.start())
        return {"ok": True}

    def reveal(self, what: str):
        target = {"data": HOME / "data", "logs": HOME / "logs"}.get(what)
        if target:
            subprocess.run(["open", str(target)], check=False)
        return True


def keep_awake(server: Server) -> None:
    """caffeinate -i while Fitora processes photos or trains, so an idle Mac doesn't sleep mid-job."""
    proc = None
    while True:
        busy = server.running_jobs() > 0
        if busy and proc is None:
            proc = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        elif not busy and proc is not None:
            proc.terminate()
            proc = None
        time.sleep(10)


def check_updates(window) -> None:
    if not REPO:
        window.create_confirmation_dialog("Fitora", f"You're running Fitora {VERSION}.")
        return
    try:
        latest = http_json(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=8).get("tag_name", "")
    except (OSError, ValueError):
        latest = ""
    newer = latest and tuple(map(int, re.findall(r"\d+", latest)[:3])) > tuple(map(int, re.findall(r"\d+", VERSION)[:3] or [0]))
    if newer and window.create_confirmation_dialog("Update available", f"Fitora {latest.lstrip('v')} is available (you have {VERSION}). Open the download page?"):
        webbrowser.open(f"https://github.com/{REPO}/releases/latest")
    elif not newer:
        window.create_confirmation_dialog("Fitora is up to date", f"You're running the latest version ({VERSION}).")


def brand_process() -> None:
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle

        NSBundle.mainBundle().infoDictionary()["CFBundleName"] = "Fitora"
        icon = APP_DIR.parent / "Fitora.icns"
        if icon.exists():
            NSApplication.sharedApplication().setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(str(icon)))
    except Exception as exc:  # noqa: BLE001 - cosmetic only
        log.info("could not brand process: %s", exc)


def setup_url() -> str:
    return (APP_DIR / "desktop" / "setup.html").as_uri()


def main() -> None:
    brand_process()
    setup, server = Setup(), Server()
    api = Api(setup, server)
    start_url = server.start() if is_ready() else setup_url()
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.settings["ALLOW_FILE_URLS"] = True
    window = webview.create_window("Fitora", start_url, js_api=api, width=1380, height=900, min_size=(980, 640),
                                   background_color="#09080c", text_select=True)
    api._window = window

    def on_closing():
        busy = server.running_jobs()
        if busy:
            return window.create_confirmation_dialog("Quit Fitora?", f"{busy} background job(s) are running. They resume next time.")
        if setup.busy():
            return window.create_confirmation_dialog("Quit Fitora?", "Setup is still downloading. It continues where it left off next time.")
        return True

    window.events.closing += on_closing
    threading.Thread(target=keep_awake, args=(server,), daemon=True).start()
    from webview.menu import Menu, MenuAction, MenuSeparator

    menu = [Menu("Fitora", [
        MenuAction("Check for Updates…", lambda: check_updates(window)), MenuSeparator(),
        MenuAction("Open Data Folder", lambda: api.reveal("data")), MenuAction("Show Logs", lambda: api.reveal("logs")),
        MenuAction("Run Setup Assistant…", lambda: window.load_url(setup_url())), MenuSeparator(),
        MenuAction("Fitora Website", lambda: webbrowser.open(BUILD_INFO.get("site_url") or f"https://github.com/{REPO}")),
    ])]
    webview.start(private_mode=False, storage_path=str(HOME / "webview"), menu=menu)
    if server.server:
        server.server.should_exit = True


if __name__ == "__main__":
    main()
