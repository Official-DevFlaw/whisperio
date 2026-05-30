#!/usr/bin/env python3
"""
Whisperio Deployer — TUI-инсталлятор.
"""

import sys
import subprocess
import os
import re
import time

def _ensure(pkg: str, imp: str = None):
    try:
        __import__(imp or pkg)
    except ImportError:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", pkg,
             "--quiet", "--disable-pip-version-check"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

print("⚡ Initializing...", flush=True)
_ensure("textual>=0.47.0", "textual")
_ensure("requests")

import json
import shutil
import requests

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import (
    Button, Footer, Input, Label,
    RadioButton, RadioSet, RichLog, Static,
)

VALIDATORS = {
    "tg_token":      re.compile(r"^\d{5,}:[A-Za-z0-9_-]{35,}$"),
    "cf_api_token":  re.compile(r"^[A-Za-z0-9_-]{30,}$"),
    "cf_account_id": re.compile(r"^[a-f0-9]{32}$"),
    "render_api_key": re.compile(r"^rnd_[A-Za-z0-9]{20,}$"),
    "gh_token":      re.compile(r"^(gh[a-z]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})$"),
}

FIELD_NAMES = {
    "tg_token":      "Telegram Bot Token",
    "cf_api_token":  "Cloudflare API Token",
    "cf_account_id": "Cloudflare Account ID",
    "render_api_key": "Render API Key",
    "gh_token":      "GitHub Token",
}

# ── CSS ── Terminal Theme ──────────────────────────────────
APP_CSS = """
Screen {
    background: #0d0a07;
    layout: vertical;
}

#titlebar {
    height: 3;
    text-align: center;
    color: #c87941;
    text-style: bold;
    background: #151008;
    padding: 1 0;
}

#split {
    layout: horizontal;
    height: 1fr;
}

#form-panel {
    width: 48;
    background: #0d0a07;
    border-right: solid #5a3418;
    padding: 1 2 0 2;
    overflow-y: hidden;
    scrollbar-size: 0 0;
}

#log-panel {
    width: 1fr;
    background: #0a0806;
    padding: 1 2;
}

.field-label {
    color: #7a4a28;
    height: 1;
    margin: 0;
    padding: 0;
}

.lang-label {
    color: #7a4a28;
    height: 1;
    margin-top: 1;
    padding: 0;
}

.field-row {
    height: 1;
    layout: horizontal;
    width: 100%;
}

.field-status {
    width: 2;
    height: 1;
    color: #5a3418;
    text-align: right;
    padding: 0;
    margin: 0;
}

Input {
    height: 1;
    width: 1fr;
    border: none;
    background: #181108;
    color: #c87941;
    padding: 0 1;
    margin: 0;
}
Input:focus {
    background: #201608;
    color: #e09050;
}

RadioSet {
    layout: horizontal;
    background: transparent;
    border: none;
    height: 1;
    padding: 0;
    margin: 0;
    width: 100%;
}
RadioButton {
    height: 1;
    color: #7a4a28;
    background: transparent;
    padding: 0 2 0 0;
}
RadioButton:focus {
    background: #1a1108;
    color: #c87941;
}
RadioButton.-selected {
    color: #c87941;
    text-style: bold;
}

#deploy-btn {
    background: #181108;
    color: #c87941;
    width: 100%;
    margin-top: 2;
    border: solid #5a3418;
    height: 3;
    text-style: bold;
    content-align: center middle;
}
#deploy-btn:hover {
    background: #201608;
    color: #e09050;
    border: solid #c87941;
}
#deploy-btn:disabled {
    background: #0f0c07;
    color: #4a2e18;
    border: solid #2a1a0a;
}

#btn-row {
    height: 1;
    layout: horizontal;
    width: 100%;
    margin-top: 1;
}
#destroy-btn {
    width: 1fr;
    height: 1;
    background: #181108;
    color: #7a4a28;
    border: none;
    text-style: bold;
    content-align: center middle;
}
#destroy-btn:hover {
    color: #c84141;
    background: #1e0e08;
}
#destroy-btn:disabled {
    color: #3a2010;
}
#quit-btn {
    width: 1fr;
    height: 1;
    background: #181108;
    color: #7a4a28;
    border: none;
    content-align: center middle;
}
#quit-btn:hover {
    color: #c87941;
    background: #1e0e08;
}

RichLog {
    background: transparent;
    color: #9a5e30;
    height: 1fr;
    scrollbar-color: #3a2010;
    scrollbar-background: #0a0806;
    scrollbar-size-vertical: 1;
}

Footer {
    background: #0d0a07;
    color: #5a3418;
}
"""


class DeployerApp(App):
    """Whisperio TUI Deployer — creates a new GitHub repo."""

    CSS = APP_CSS
    TITLE = "Whisperio"
    BINDINGS = [Binding("ctrl+c", "quit", "Quit")]

    _deploying: reactive[bool] = reactive(False)

    _render_service_id = None
    _repo_full_name = None      

    # ── Compose ───────────────────────────────────────────────────────
    def compose(self) -> ComposeResult:
        yield Static("*  W H I S P E R I O  *", id="titlebar")

        with Horizontal(id="split"):
            with Vertical(id="form-panel"):
                yield Label("▸ Telegram Bot Token", classes="field-label")
                with Horizontal(classes="field-row"):
                    yield Input(placeholder="1234567890:AAFxxxxxxx", id="tg_token", password=True)
                    yield Label("", id="st_tg_token", classes="field-status")

                yield Label("▸ Cloudflare API Token", classes="field-label")
                with Horizontal(classes="field-row"):
                    yield Input(placeholder="token from CF Dashboard", id="cf_api_token", password=True)
                    yield Label("", id="st_cf_api_token", classes="field-status")

                yield Label("▸ Cloudflare Account ID", classes="field-label")
                with Horizontal(classes="field-row"):
                    yield Input(placeholder="32-char hex ID", id="cf_account_id")
                    yield Label("", id="st_cf_account_id", classes="field-status")

                yield Label("▸ Render API Key", classes="field-label")
                with Horizontal(classes="field-row"):
                    yield Input(placeholder="rnd_xxxxxxxxxxxxxxxx", id="render_api_key", password=True)
                    yield Label("", id="st_render_api_key", classes="field-status")

                yield Label("▸ GitHub Token", classes="field-label")
                with Horizontal(classes="field-row"):
                    yield Input(placeholder="ghp_xxxxxxxxxxxxxxxx", id="gh_token", password=True)
                    yield Label("", id="st_gh_token", classes="field-status")

                yield Label("▸ Bot language", classes="lang-label")
                with RadioSet(id="lang_select"):
                    yield RadioButton("Русский", value=True, id="lang_ru")
                    yield RadioButton("English", id="lang_en")

                yield Button("► DEPLOY", id="deploy-btn", variant="primary")
                with Horizontal(id="btn-row"):
                    yield Button("✕ DESTROY", id="destroy-btn")
                    yield Button("■ QUIT", id="quit-btn")

            with Vertical(id="log-panel"):
                yield RichLog(id="log", highlight=True, markup=True, wrap=True, auto_scroll=True)

        yield Footer()

    # ── Mount ─────────────────────────────────────────────────────────
    def on_mount(self) -> None:
        log = self.query_one("#log", RichLog)
        filled = 0
        state_file = ".whisperio_state.json"
        
        if os.path.exists(state_file):
            try:
                with open(state_file, "r") as f:
                    state = json.load(f)
                for key in ["tg_token", "cf_api_token", "cf_account_id", "render_api_key", "gh_token"]:
                    if key in state and state[key]:
                        self.query_one(f"#{key}", Input).value = state[key]
                        filled += 1
                self._render_service_id = state.get("render_service_id")
                self._repo_full_name = state.get("repo_full_name")
            except Exception:
                pass
        
        if filled == 0:
            env_map = {
                "tg_token": "TG_TOKEN", "cf_api_token": "CF_API_TOKEN",
                "cf_account_id": "CF_ACCOUNT_ID", "render_api_key": "RENDER_API_KEY",
                "gh_token": "GH_TOKEN",
            }
            for wid, env_key in env_map.items():
                val = os.getenv(env_key, "").strip()
                if val:
                    self.query_one(f"#{wid}", Input).value = val
                    filled += 1

        log.write("[bold #c87941]* WHISPERIO DEPLOYER — SYSTEM READY *[/]")
        if filled:
            log.write(f"[#c87941]> {filled} credential(s) loaded[/]")
        log.write("[#5a3418]> Fill in the fields and press ► DEPLOY[/]")

    def on_input_changed(self, event: Input.Changed) -> None:
        fid = event.input.id
        if fid not in VALIDATORS:
            return
        status = self.query_one(f"#st_{fid}", Label)
        val = event.value.strip()
        if not val:
            status.update("")
        elif VALIDATORS[fid].match(val):
            status.update("[#5a9a3a]✓[/]")
        else:
            status.update("[#c84141]✗[/]")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "deploy-btn" and not self._deploying:
            self._start_deploy()
        elif event.button.id == "destroy-btn" and not self._deploying:
            self._start_destroy()
        elif event.button.id == "quit-btn":
            self.exit()

    def _start_deploy(self) -> None:
        log = self.query_one("#log", RichLog)
        fields = {}
        errors = []
        for fid, name in FIELD_NAMES.items():
            val = self.query_one(f"#{fid}", Input).value.strip()
            if not val:
                errors.append(f"{name}: empty")
            elif not VALIDATORS[fid].match(val):
                errors.append(f"{name}: invalid format")
            fields[fid] = val

        if errors:
            log.write(f"\n[bold #c84141]* VALIDATION FAILED *[/]")
            for e in errors:
                log.write(f"[#c84141]> {e}[/]")
            return

        lang_set = self.query_one("#lang_select", RadioSet)
        pressed = lang_set.pressed_button
        bot_lang = "ru" if (pressed is None or pressed.id == "lang_ru") else "en"

        self._deploying = True
        self.query_one("#deploy-btn", Button).disabled = True
        self.query_one("#destroy-btn", Button).disabled = True

        self._run_deploy(fields, bot_lang)

    @work(thread=True)
    def _run_deploy(self, f: dict, bot_lang: str) -> None:
        log = self.query_one("#log", RichLog)

        def out(msg: str) -> None:
            self.call_from_thread(log.write, msg)

        def unlock() -> None:
            self.call_from_thread(setattr, self.query_one("#deploy-btn", Button), "disabled", False)
            self.call_from_thread(setattr, self.query_one("#destroy-btn", Button), "disabled", False)
            self._deploying = False

        try:
            # ── 1: Create GitHub repo ─────────────────────────────────
            out("\n[bold #c87941]* STEP 1/5 — CREATE GITHUB REPO *[/]")
            repo_name = f"tg-whisper-bot-{int(time.time())}"
            gh_h = {
                "Authorization": f"token {f['gh_token']}",
                "Accept": "application/vnd.github.v3+json",
            }
            r = requests.post(
                "https://api.github.com/user/repos", headers=gh_h,
                json={"name": repo_name, "private": False, "auto_init": False}, timeout=15,
            )
            if r.status_code not in (200, 201):
                raise RuntimeError(f"GitHub API {r.status_code}: {r.text[:200]}")

            data = r.json()
            self._repo_full_name = data["full_name"]
            clone_url = data["clone_url"]
            repo_url = clone_url.replace(".git", "")
            push_url = clone_url.replace("https://", f"https://{f['gh_token']}@")
            out(f"[#9a6830]> Created: [#c87941]{self._repo_full_name}[/][/]")

            # ── 2: Push code ──────────────────────────────────────────
            out("\n[bold #c87941]* STEP 2/5 — PUSH TO GITHUB *[/]")
            if os.path.exists(".git"):
                shutil.rmtree(".git")

            for cmd, label in [
                (["git", "init"],                                                     "git init"),
                (["git", "add", "bot_app.py", "requirements.txt", ".python-version"], "git add"),
                (["git", "commit", "-m", "Deploy via Whisperio"],                     "git commit"),
                (["git", "branch", "-M", "main"],                                     "git branch"),
                (["git", "remote", "add", "origin", push_url],                        "git remote"),
                (["git", "push", "-u", "origin", "main"],                             "git push"),
            ]:
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode != 0:
                    raise RuntimeError(f"[{label}] {r.stderr.strip()}")
                out(f"  [#5a3418]> {label} ... OK[/]")
            out("[#9a6830]> Push complete[/]")

            # ── 3: Render Owner ID ────────────────────────────────────
            out("\n[bold #c87941]* STEP 3/5 — RENDER OWNER ID *[/]")
            rh = {
                "Authorization": f"Bearer {f['render_api_key']}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            r = requests.get("https://api.render.com/v1/owners", headers=rh, timeout=15)
            r.raise_for_status()
            owner_id = r.json()[0]["owner"]["id"]
            out(f"[#9a6830]> Owner ID: [#c87941]{owner_id}[/][/]")

            # ── 4: Create Render service ──────────────────────────────
            out("\n[bold #c87941]* STEP 4/5 — CREATE RENDER SERVICE *[/]")
            payload = {
                "type": "web_service", "name": "tg-whisper-bot",
                "ownerId": owner_id, "repo": repo_url, "branch": "main",
                "autoDeploy": "yes",
                "serviceDetails": {
                    "env": "python", "plan": "free",
                    "envSpecificDetails": {
                        "buildCommand": "pip install -r requirements.txt",
                        "startCommand": "python bot_app.py",
                    },
                },
                "envVars": [
                    {"key": "TG_TOKEN",      "value": f["tg_token"]},
                    {"key": "CF_API_TOKEN",  "value": f["cf_api_token"]},
                    {"key": "CF_ACCOUNT_ID", "value": f["cf_account_id"]},
                    {"key": "BOT_LANG",      "value": bot_lang},
                ],
            }
            r = requests.post("https://api.render.com/v1/services", headers=rh, json=payload, timeout=30)
            if r.status_code not in (200, 201):
                raise RuntimeError(f"Render {r.status_code}: {r.text[:300]}")

            svc = r.json()
            self._render_service_id = svc["service"]["id"]
            bot_url = svc["service"]["serviceDetails"]["url"]
            out(f"[#9a6830]> Service created  ID: [#c87941]{self._render_service_id}[/][/]")
            out(f"[#5a3418]> URL: [#c87941]{bot_url}[/][/]")

            # ── 5: Cloudflare Worker ──────────────────────────────────
            out("\n[bold #c87941]* STEP 5/5 — CLOUDFLARE PINGER *[/]")
            worker_js = f"""\
export default {{
  async scheduled(event, env, ctx) {{
    const res = await fetch("{bot_url}");
    console.log("Ping Render, status:", res.status);
  }},
  async fetch(request) {{
    return new Response("Pinger active!");
  }}
}};"""
            wn = "render-bot-pinger"
            url = f"https://api.cloudflare.com/client/v4/accounts/{f['cf_account_id']}/workers/scripts/{wn}"
            meta = json.dumps({"main_module": "worker.js", "compatibility_date": "2024-01-01"})
            r = requests.put(url, headers={"Authorization": f"Bearer {f['cf_api_token']}"},
                             files={"metadata": ("metadata", meta, "application/json"),
                                    "worker.js": ("worker.js", worker_js, "application/javascript+module")},
                             timeout=20)
            if r.status_code != 200:
                raise RuntimeError(f"CF Worker {r.status_code}: {r.text[:300]}")
            out("[#9a6830]> Worker uploaded[/]")

            cron_url = f"{url}/schedules"
            r = requests.put(cron_url,
                             headers={"Authorization": f"Bearer {f['cf_api_token']}", "Content-Type": "application/json"},
                             json=[{"cron": "*/10 * * * *"}], timeout=15)
            if r.status_code == 200:
                out("[#9a6830]> Cron set — ping every 10 min[/]")
            else:
                out(f"[#a06020]> WARNING: Cron failed: {r.text[:100]}[/]")

            # ── 6: Setup Telegram Bot ─────────────────────────────────
            out("\n[bold #c87941]* STEP 6/6 — SETUP TELEGRAM BOT *[/]")
            try:
                tg_base = f"https://api.telegram.org/bot{f['tg_token']}"
                requests.post(f"{tg_base}/setMyName", json={"name": "🤖 Whisperio"}, timeout=10)
                
                if bot_lang == "ru":
                    short_desc = "🎙 Бот перевода голосовых в текст (Cloudflare AI)\n🌐 GitHub: https://github.com/Official-DevFlaw"
                    desc = "✨ * WHISPERIO * ✨\n\nПривет! Я продвинутый бот для быстрого перевода голосовых сообщений в текст с помощью Cloudflare Whisper AI 🚀\n\nВозможности:\n• 🎙 Перевод голосовых в текст\n• 📃 Краткое содержание голосового\n• 📢 Готовые варианты ответов\n\n🐙 GitHub: https://github.com/Official-DevFlaw/whisperio"
                else:
                    short_desc = "🎙 Voice-to-Text bot (Cloudflare AI)\n🌐 GitHub: https://github.com/Official-DevFlaw"
                    desc = "✨ * WHISPERIO * ✨\n\nWelcome! I am an advanced Voice-to-Text bot utilizing Cloudflare's Whisper AI for lightning-fast transcriptions 🚀\n\nCapabilities:\n• 🎙 Summary of the audio\n• 📃 Transcribes audio files\n• 📢 Sample answers\n\n🐙 GitHub: https://github.com/Official-DevFlaw/whisperio"

                requests.post(f"{tg_base}/setMyShortDescription", json={"short_description": short_desc}, timeout=10)
                requests.post(f"{tg_base}/setMyDescription", json={"description": desc}, timeout=10)

                if os.path.exists("logo.png"):
                    with open("logo.png", "rb") as photo:
                        payload = {"photo": json.dumps({"type": "static", "photo": "attach://logo"})}
                        requests.post(f"{tg_base}/setMyProfilePhoto", data=payload, files={"logo": photo}, timeout=15)
                out("[#9a6830]> Telegram bot profile configured[/]")
                
                # Fetch bot username for final URL
                bot_info = requests.get(f"{tg_base}/getMe", timeout=10).json()
                bot_username = bot_info.get("result", {}).get("username", "UnknownBot")
            except Exception as e:
                bot_username = "UnknownBot"
                out(f"[#a06020]> WARNING: Telegram config failed: {e}[/]")

            # ── Save State ────────────────────────────────────────────
            with open(".whisperio_state.json", "w") as sf:
                json.dump({
                    "tg_token": f["tg_token"],
                    "cf_api_token": f["cf_api_token"],
                    "cf_account_id": f["cf_account_id"],
                    "render_api_key": f["render_api_key"],
                    "gh_token": f["gh_token"],
                    "render_service_id": self._render_service_id,
                    "repo_full_name": self._repo_full_name
                }, sf)

            # ── Done ──────────────────────────────────────────────────
            ld = "RU" if bot_lang == "ru" else "EN"
            sep = "─" * 44
            out(f"\n[#5a3418]{sep}[/]")
            out("[bold #c87941]  * DEPLOYMENT COMPLETE *[/]")
            out(f"[#5a3418]{sep}[/]")
            out(f"  [#7a4a28]BOT  :[/] [#c87941]https://t.me/{bot_username}[/]")
            out(f"  [#7a4a28]REPO :[/] [#c87941]{self._repo_full_name}[/]")
            out(f"  [#7a4a28]API  :[/] [#c87941]{bot_url}[/]")
            out(f"  [#7a4a28]LANG :[/] [#c87941]{ld}[/]")
            out(f"  [#7a4a28]PING :[/] [#c87941]every 10 min[/]")
            out(f"[#5a3418]{sep}[/]")
            out("[#5a3418]> Build started on Render. ETA: 2-5 min.[/]")
            out("[#5a3418]> Press ✕ DESTROY to tear everything down.[/]")

        except Exception as exc:
            out(f"\n[bold #c84141]* ERROR *[/] [#c84141]{exc}[/]")

        unlock()

    # ── DESTROY ───────────────────────────────────────────────────────
    def _start_destroy(self) -> None:
        log = self.query_one("#log", RichLog)
        if not self._render_service_id and not self._repo_full_name:
            log.write("[#c84141]> Nothing to destroy — deploy first[/]")
            return

        cf_token = self.query_one("#cf_api_token", Input).value.strip()
        cf_id    = self.query_one("#cf_account_id", Input).value.strip()
        rk       = self.query_one("#render_api_key", Input).value.strip()
        gh       = self.query_one("#gh_token", Input).value.strip()

        if not all([cf_token, cf_id, rk, gh]):
            log.write("[#c84141]> Need all tokens in form to authenticate[/]")
            return

        self._deploying = True
        self.query_one("#deploy-btn", Button).disabled = True
        self.query_one("#destroy-btn", Button).disabled = True
        self._run_destroy(cf_token, cf_id, rk, gh)

    @work(thread=True)
    def _run_destroy(self, cf_token: str, cf_id: str, render_key: str, gh_token: str) -> None:
        log = self.query_one("#log", RichLog)

        def out(msg: str) -> None:
            self.call_from_thread(log.write, msg)

        def unlock() -> None:
            self.call_from_thread(setattr, self.query_one("#deploy-btn", Button), "disabled", False)
            self.call_from_thread(setattr, self.query_one("#destroy-btn", Button), "disabled", False)
            self._deploying = False

        out("\n[bold #c84141]* DESTROY — TEARING DOWN *[/]")

        # 1. Cloudflare Worker
        wn = "render-bot-pinger"
        url = f"https://api.cloudflare.com/client/v4/accounts/{cf_id}/workers/scripts/{wn}"
        try:
            r = requests.delete(url, headers={"Authorization": f"Bearer {cf_token}"}, timeout=15)
            if r.status_code in (200, 204):
                out("[#9a6830]> Cloudflare Worker deleted[/]")
            else:
                out(f"[#a06020]> CF Worker: {r.status_code} {r.text[:100]}[/]")
        except Exception as e:
            out(f"[#c84141]> CF Worker error: {e}[/]")

        # 2. Render Service
        if self._render_service_id:
            try:
                r = requests.delete(
                    f"https://api.render.com/v1/services/{self._render_service_id}",
                    headers={"Authorization": f"Bearer {render_key}", "Accept": "application/json"},
                    timeout=15,
                )
                if r.status_code in (200, 204):
                    out("[#9a6830]> Render service deleted[/]")
                else:
                    out(f"[#a06020]> Render: {r.status_code} {r.text[:100]}[/]")
            except Exception as e:
                out(f"[#c84141]> Render error: {e}[/]")

        # 3. GitHub Repo
        if self._repo_full_name:
            try:
                r = requests.delete(
                    f"https://api.github.com/repos/{self._repo_full_name}",
                    headers={
                        "Authorization": f"token {gh_token}",
                        "Accept": "application/vnd.github.v3+json",
                    },
                    timeout=15,
                )
                if r.status_code in (200, 204):
                    out(f"[#9a6830]> GitHub repo {self._repo_full_name} deleted[/]")
                elif r.status_code == 403:
                    out(f"[#a06020]> WARNING: GitHub 403 (No delete_repo permission?)[/]")
                    out(f"[#a06020]> Please delete {self._repo_full_name} manually.[/]")
                elif r.status_code == 404:
                    out(f"[#a06020]> GitHub repo {self._repo_full_name} already deleted or not found[/]")
                else:
                    out(f"[#a06020]> GitHub: {r.status_code} {r.text[:100]}[/]")
            except Exception as e:
                out(f"[#c84141]> GitHub error: {e}[/]")

        # Remove State File
        try:
            if os.path.exists(".whisperio_state.json"):
                os.remove(".whisperio_state.json")
        except Exception:
            pass

        self._render_service_id = None
        self._repo_full_name = None
        out("[#5a3418]> Teardown complete[/]")
        unlock()


def main() -> None:
    DeployerApp().run()

if __name__ == "__main__":
    main()