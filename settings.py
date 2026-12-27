"""Load and save settings.json, and start the app with Windows."""

import json
import logging
import os
import winreg

log = logging.getLogger("whisper_brew")

DEFAULTS = {
    "setup_done": False,       # The first-run guide is complete
    "ui_language": "auto",     # Interface language, or "auto" to follow Windows
    "microphone": "",          # Device name, or empty for the Windows default
    "hotkey": "f8",            # Hold to speak
    "language": "pt",          # Speech language, or "auto" to detect it
    "device": "auto",          # "auto" uses the GPU when it works, then the CPU
    "log_transcripts": False,  # Save dictated text in whisper_brew.log
    # Help Whisper recognize technical terms.
    "initial_prompt": ("Claude, Claude Code, Python, Rust, LangGraph, LangChain, RAG, LLM, API, "
                       "deploy, commit, pull request, Laravel, Docker, Terraform, n8n, prompt."),
}
CHOICES = {
    "ui_language": ("auto", "pt", "en", "es"),
    "language": ("pt", "en", "es", "auto"),
    "device": ("auto", "cuda", "cpu"),
}


def load_settings(path):
    """Return valid settings. Use the default for anything missing or invalid."""
    settings = dict(DEFAULTS)
    try:
        # utf-8-sig also accepts files that Windows editors save with a BOM.
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return settings
    except (OSError, ValueError):
        log.exception("Could not read %s. Using defaults", path.name)
        return settings

    if not isinstance(saved, dict):
        log.warning("%s must contain a JSON object. Using defaults", path.name)
        return settings
    for key, default in DEFAULTS.items():
        if key not in saved:
            continue
        value = saved[key]
        if type(value) is not type(default) or (key in CHOICES and value not in CHOICES[key]):
            log.warning("Invalid value for %s in %s. Using the default", key, path.name)
            continue
        settings[key] = value
    return settings


def save_settings(path, settings):
    """Replace the file in one step so that a crash cannot truncate it."""
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, path)


# ---------- Start with Windows ----------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "WhisperBrew"  # The uninstaller removes this value


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
    except OSError:
        return False


def start_with_windows(on, script):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, f'wscript.exe "{script}"')
        elif starts_with_windows():
            winreg.DeleteValue(key, RUN_NAME)
