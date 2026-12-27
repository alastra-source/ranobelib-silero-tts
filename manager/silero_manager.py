#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Silero TTS Manager — установка, диагностика, авто-фикс, запуск и тест голоса.
Обычный Python + Tkinter (без сборки в exe).
"""

import io
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

APP_TITLE = "Silero TTS Manager"
APP_VERSION = "2.0"

VENV_DIR = Path(r"C:\silero_venv")
VENV_PY = VENV_DIR / "Scripts" / "python.exe"
SITE_PKG = VENV_DIR / "Lib" / "site-packages" / "silero_api_server"
CONFIG_PATH = Path.home() / "silero_launcher.json"
DEFAULT_PORT = 8001

DEFAULT_CONFIG = {
    "port": DEFAULT_PORT,
    "speaker": "baya",
    "speed": 1.0,
    "text": "Привет! Это тест голоса для озвучки книг.",
    "auto_start": False,
}

SPEAKERS_FALLBACK = ["baya", "kseniya", "xenia", "aidar", "eugene", "random"]

try:
    import winsound
except Exception:
    winsound = None


# ============================================================
# ПАТЧИ (те же, что ставили руками)
# ============================================================
PATCHED_TTS_PY = r'''# V3 patched (offline langs + ru default)
import os, time, shutil, json
import torch, torch.package, torchaudio
from loguru import logger
from pydub import AudioSegment
from pathlib import Path

class SileroTtsService:
    def __init__(self, sample_path, lang="v3_1_ru.pt"):
        self.sample_text = "Съешь же ещё этих мягких французских булок, да выпей чаю."
        self.sample_path = Path(sample_path)
        self.sessions_path = None
        self.device = torch.device("cpu")
        torch.set_num_threads(4)
        try:
            if hasattr(torchaudio, "set_audio_backend"):
                torchaudio.set_audio_backend("soundfile")
        except Exception as e:
            logger.warning(f"set_audio_backend skipped: {e}")
        if not self.sample_path.exists():
            self.sample_path.mkdir(parents=True, exist_ok=True)
        self.sample_rate = 48000
        self.max_char_length = 600
        self.langs = self.list_languages()
        self.load_model(lang)
        try:
            logger.info(f"Available speakers: {self.model.speakers}")
        except Exception:
            pass

    def load_model(self, lang_model="v3_1_ru.pt"):
        if lang_model not in self.langs:
            raise Exception(f"{lang_model} not in {list(self.langs.keys())}")
        self.model_file = Path(lang_model)
        if not self.model_file.is_file():
            logger.warning(f"Downloading Silero {lang_model} model...")
            torch.hub.download_url_to_file(self.langs[lang_model], self.model_file)
            logger.info("Model download completed.")
        self.model = torch.package.PackageImporter(self.model_file).load_pickle("tts_models", "model")
        self.model.to(self.device)

    def generate(self, speaker, text, session=""):
        if len(text) > self.max_char_length:
            chunks = self.split_text(text)
            out = AudioSegment.empty()
            for c in chunks:
                p = Path(self.model.save_wav(text=c, speaker=speaker, sample_rate=self.sample_rate))
                out += AudioSegment.silent(300) + AudioSegment.from_file(p)
            out.export("test.wav", format="wav")
            audio_path = Path("test.wav")
        else:
            audio_path = Path(self.model.save_wav(text=text, speaker=speaker, sample_rate=self.sample_rate))
        if session:
            self.save_session_audio(audio_path, session, speaker)
        return audio_path

    def split_text(self, text):
        res, buf = [], ""
        for w in text.split(" "):
            w = w.replace("\n", " ") + " "
            if len(buf + w) > self.max_char_length:
                res.append(buf); buf = ""
            buf += w
        if buf.strip(): res.append(buf)
        return res

    def save_session_audio(self, audio_path, session, speaker):
        if not self.sessions_path:
            raise Exception("Session not initialized")
        p = self.sessions_path / session
        p.mkdir(exist_ok=True)
        shutil.copy(audio_path, p / f"tts_{session}_{int(time.time())}_{speaker}.wav")

    def get_speakers(self):
        return self.model.speakers

    def generate_samples(self):
        for speaker in self.model.speakers:
            f = self.sample_path / f"{speaker}.wav"
            if not f.exists():
                a = Path(self.model.save_wav(text=self.sample_text, speaker=speaker, sample_rate=self.sample_rate))
                a.rename(f)

    def update_sample_text(self, text):
        if text: self.sample_text = text

    def init_sessions_path(self, sessions_path="sessions"):
        self.sessions_path = Path(sessions_path)
        self.sessions_path.mkdir(exist_ok=True)

    def list_languages(self):
        base = "https://models.silero.ai/models/tts"
        return {
            "v3_1_ru.pt": f"{base}/ru/v3_1_ru.pt",
            "v3_en.pt": f"{base}/en/v3_en.pt",
            "v3_de.pt": f"{base}/de/v3_de.pt",
            "v3_es.pt": f"{base}/es/v3_es.pt",
            "v3_fr.pt": f"{base}/fr/v3_fr.pt",
            "v3_ua.pt": f"{base}/ua/v3_ua.pt",
        }
'''

PATCHED_SERVER_PY = r'''import pathlib, os
from fastapi import FastAPI, Response, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
from silero_api_server.tts import SileroTtsService
from loguru import logger
from typing import Optional

module_path = pathlib.Path(__file__).resolve().parent
os.chdir(module_path)
SAMPLE_PATH = pathlib.Path("samples")

tts_service = SileroTtsService(f"{module_path}//{SAMPLE_PATH}")
app = FastAPI()

if not SAMPLE_PATH.exists():
    SAMPLE_PATH.mkdir(parents=True, exist_ok=True)

if len(list(SAMPLE_PATH.iterdir())) == 0:
    tts_service.generate_samples()

app.mount("/samples", StaticFiles(directory=module_path.joinpath(SAMPLE_PATH)), name="samples")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Voice(BaseModel):
    speaker: str
    text: str
    session: Optional[str] = None

class SampleText(BaseModel):
    text: Optional[str] = None

class SessionPayload(BaseModel):
    path: Optional[str] = None

class Language(BaseModel):
    id: str

class SynthesizeReq(BaseModel):
    text: str
    speaker: str = "baya"
    language: str = "ru"
    speed: float = 1.0

@app.get("/health")
def health():
    return {"status": "ok", "speakers": tts_service.get_speakers()}

@app.get("/tts/speakers")
def speakers(request: Request):
    voices = []
    for speaker in tts_service.get_speakers():
        voices.append({
            "name": speaker,
            "voice_id": speaker,
            "preview_url": f"{str(request.base_url)}{SAMPLE_PATH}/{speaker}.wav"
        })
    return voices

@app.post("/synthesize")
def synthesize(req: SynthesizeReq):
    try:
        text = (req.text or "").replace("*", "").strip()
        if not text:
            raise ValueError("empty text")
        speakers = tts_service.get_speakers()
        spk = req.speaker if req.speaker in speakers else ("baya" if "baya" in speakers else speakers[0])
        audio = tts_service.generate(speaker=spk, text=text)
        return FileResponse(audio, media_type="audio/wav")
    except Exception as e:
        logger.error(f"/synthesize error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/tts/generate")
def generate(voice: Voice):
    voice.text = voice.text.replace("*", "")
    try:
        if voice.session:
            audio = tts_service.generate(voice.speaker, voice.text, voice.session)
        else:
            audio = tts_service.generate(voice.speaker, voice.text)
        return FileResponse(audio)
    except Exception as e:
        logger.error(e)
        raise HTTPException(status_code=500, detail=f"{voice.speaker} generation failed: {e}")

@app.get("/tts/sample")
def play_sample(speaker: str):
    return FileResponse(f"{SAMPLE_PATH}/{speaker}.wav", status_code=200)

@app.post("/tts/generate-samples")
def generate_samples(sample_text: Optional[str] = ""):
    tts_service.update_sample_text(sample_text)
    tts_service.generate_samples()
    return Response("Generated samples", status_code=200)

@app.post("/tts/session")
def init_session(sessionPayload: SessionPayload):
    tts_service.init_sessions_path(sessionPayload.path)
    return Response(f"Session path created at {sessionPayload.path}")

@app.get("/tts/language")
def get_languages():
    return JSONResponse(list(tts_service.langs.keys()), status_code=200)

@app.post("/tts/language")
def set_language(language: Language):
    tts_service.load_model(language.id)
    return Response(status_code=200)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
'''


# ============================================================
# Helpers
# ============================================================
def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return {**DEFAULT_CONFIG, **json.load(f)}
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def run_cmd(cmd, timeout=180, cwd=None):
    """Возвращает (код, вывод)."""
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=cwd,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        return -1, f"Таймаут {timeout} сек"
    except Exception as e:
        return -2, str(e)


def check_health(port, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/health", timeout=timeout) as r:
            if r.status == 200:
                data = json.loads(r.read().decode("utf-8"))
                return data.get("speakers") or []
    except Exception:
        pass
    return None


def synth(port, text, speaker, speed, timeout=30):
    data = json.dumps({
        "text": text, "speaker": speaker, "language": "ru", "speed": speed
    }).encode("utf-8")
    req = urllib.request.Request(
        f"http://localhost:{port}/synthesize",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def adjust_speed(wav_bytes, speed):
    if abs(speed - 1.0) < 0.02:
        return wav_bytes
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            params = w.getparams()
            frames = w.readframes(w.getnframes())
        new_params = params._replace(framerate=int(params.framerate * speed))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams(new_params)
            w.writeframes(frames)
        return buf.getvalue()
    except Exception:
        return wav_bytes


# ============================================================
# Ядро: установка / диагностика / авто-фикс
# ============================================================
class ManagerLogic:
    def __init__(self, log_cb):
        self.log_cb = log_cb

    def log(self, msg):
        self.log_cb(str(msg))

    # ---------- Поиск базового Python 3.11 ----------
    def find_base_python(self):
        candidates = [
            ["py", "-3.11", "--version"],
            ["py", "-3", "--version"],
            [sys.executable, "--version"],
        ]
        for c in candidates:
            code, out = run_cmd(c, timeout=10)
            if code == 0 and "Python 3." in out:
                return c[:-1]  # команда без --version
        return None

    # ---------- Установка пакетов ----------
    def install_packages(self):
        if not VENV_PY.exists():
            return False, "Нет venv"

        cmds = [
            [str(VENV_PY), "-m", "pip", "install", "--upgrade", "pip"],
            [str(VENV_PY), "-m", "pip", "install", "--upgrade",
             "silero-api-server", "requests", "torchaudio-compat"],
        ]
        for cmd in cmds:
            self.log("[pip] " + " ".join(cmd))
            code, out = run_cmd(cmd, timeout=600)
            self.log(out.strip()[-2000:])
            if code != 0:
                return False, f"pip failed ({code})"
        return True, "Пакеты установлены"

    # ---------- Патчи ----------
    def apply_patches(self):
        if not SITE_PKG.exists():
            return False, "Пакет silero_api_server не установлен"
        (SITE_PKG / "tts.py").write_text(PATCHED_TTS_PY, encoding="utf-8")
        (SITE_PKG / "server.py").write_text(PATCHED_SERVER_PY, encoding="utf-8")
        return True, "Патчи применены"

    # ---------- Полная установка / починка ----------
    def full_install_or_repair(self):
        self.log("=== Установка / авто-фикс ===")

        # 1. Найти базовый Python
        base = self.find_base_python()
        if not base:
            return False, "Не найден Python 3.11 (нужен для venv)"
        self.log("Базовый Python: " + " ".join(base))

        # 2. Создать venv
        if not VENV_PY.exists():
            self.log("Создание venv C:\\silero_venv ...")
            VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
            code, out = run_cmd(base + ["-m", "venv", str(VENV_DIR)], timeout=120)
            self.log(out.strip())
            if code != 0 or not VENV_PY.exists():
                return False, "Не удалось создать venv"
        else:
            self.log("venv уже существует")

        # 3. Пакеты
        ok, msg = self.install_packages()
        if not ok:
            return False, msg

        # 4. Патчи
        ok, msg = self.apply_patches()
        if not ok:
            return False, msg

        # 5. Проверка импорта (без запуска сервера/скачивания модели)
        code, out = run_cmd(
            [str(VENV_PY), "-c", "import fastapi, uvicorn, torch, torchaudio, requests, silero_api_server; print('IMPORT_OK')"],
            timeout=120,
        )
        if "IMPORT_OK" not in out:
            self.log(out[-1500:])
            return False, "Импорт не прошёл после установки"
        self.log("Импорт OK")
        return True, "Всё установлено/исправлено"

    # ---------- Диагностика ----------
    def diagnostics(self, port):
        report = {}
        report["venv_python"] = str(VENV_PY.exists())
        report["site_pkg"] = str(SITE_PKG.exists())

        # Патчи
        tts_ok = False
        srv_ok = False
        if (SITE_PKG / "tts.py").exists():
            t = (SITE_PKG / "tts.py").read_text(encoding="utf-8", errors="replace")
            tts_ok = "v3_1_ru.pt" in t and "models.silero.ai/models/tts/ru" in t
        if (SITE_PKG / "server.py").exists():
            s = (SITE_PKG / "server.py").read_text(encoding="utf-8", errors="replace")
            srv_ok = "/synthesize" in s and "/health" in s
        report["patch_tts"] = tts_ok
        report["patch_server"] = srv_ok

        # Модель
        model = SITE_PKG / "v3_1_ru.pt"
        report["model_exists"] = model.exists()
        report["model_size_mb"] = round(model.stat().st_size / (1024 * 1024), 1) if model.exists() else 0

        # Пакеты / импорт
        if VENV_PY.exists():
            code, out = run_cmd(
                [str(VENV_PY), "-c",
                 "import importlib; mods=['fastapi','uvicorn','torch','torchaudio','requests','pydub','soundfile'];"
                 "missing=[m for m in mods if importlib.util.find_spec(m) is None];"
                 "print('MISSING:'+','.join(missing))"],
                timeout=30,
            )
            report["missing_modules"] = out.strip().replace("MISSING:", "") if "MISSING:" in out else out.strip()
        else:
            report["missing_modules"] = "нет venv"

        # Сервер
        speakers = check_health(port)
        report["server_running"] = speakers is not None
        report["speakers"] = speakers or []

        return report

    def report_to_text(self, r, port):
        lines = []
        lines.append("=== Silero TTS Manager — Диагностика ===")
        lines.append(f"Время: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Порт: {port}")
        lines.append(f"venv python: {'OK' if r['venv_python']=='True' else 'НЕТ'} ({VENV_PY})")
        lines.append(f"site-packages: {'OK' if r['site_pkg']=='True' else 'НЕТ'}")
        lines.append(f"Патч tts.py: {'OK' if r['patch_tts'] else 'НЕТ'}")
        lines.append(f"Патч server.py: {'OK' if r['patch_server'] else 'НЕТ'}")
        lines.append(f"Модель v3_1_ru.pt: {'OK' if r['model_exists'] else 'НЕТ'} ({r['model_size_mb']} МБ)")
        lines.append(f"Отсутствующие модули: {r['missing_modules'] or 'нет'}")
        lines.append(f"Сервер: {'ЗАПУЩЕН' if r['server_running'] else 'ОСТАНОВЛЕН'}")
        lines.append(f"Голоса: {', '.join(r['speakers']) if r['speakers'] else '-'}")
        lines.append("=== / Диагностика ===")
        return "\n".join(lines)


# ============================================================
# GUI
# ============================================================
class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.proc = None
        self.running_external = False
        self.log_queue = queue.Queue()
        self.logic = ManagerLogic(self.log)
        self.busy = False

        self._build_ui()
        self._poll_logs()
        self.root.after(200, self._initial_check)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------- UI ----------
    def _build_ui(self):
        self.root.title(f"{APP_TITLE} v{APP_VERSION}")
        self.root.geometry("760x680")
        self.root.minsize(680, 600)

        try:
            ttk.Style().theme_use("vista")
        except Exception:
            pass

        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)

        # --- Верхняя панель статуса ---
        top = ttk.Frame(main)
        top.pack(fill="x")

        self.status_var = tk.StringVar(value="⚪ Проверка...")
        self.status_lbl = ttk.Label(top, textvariable=self.status_var,
                                    font=("Segoe UI", 11, "bold"))
        self.status_lbl.pack(side="left")

        self.start_btn = ttk.Button(top, text="▶ Запустить сервер", command=self.toggle_server)
        self.start_btn.pack(side="right")

        port_f = ttk.Frame(top)
        port_f.pack(side="right", padx=10)
        ttk.Label(port_f, text="Порт:").pack(side="left")
        self.port_var = tk.StringVar(value=str(self.cfg["port"]))
        ttk.Spinbox(port_f, from_=1024, to=65535, width=7, textvariable=self.port_var).pack(side="left", padx=4)

        # --- Кнопки установки ---
        inst = ttk.LabelFrame(main, text="Установка и восстановление", padding=8)
        inst.pack(fill="x", pady=(8, 0))

        self.btn_install = ttk.Button(inst, text="🚀 Установить / Починить всё", command=self.do_full_install)
        self.btn_install.pack(side="left")

        self.btn_diag = ttk.Button(inst, text="🩺 Диагностика", command=self.do_diagnostics)
        self.btn_diag.pack(side="left", padx=6)

        self.btn_autofix = ttk.Button(inst, text="🛠 Авто-исправление", command=self.do_autofix)
        self.btn_autofix.pack(side="left", padx=6)

        self.btn_copy = ttk.Button(inst, text="📋 Копировать отчёт", command=self.copy_report)
        self.btn_copy.pack(side="right")

        # --- Notebook ---
        nb = ttk.Notebook(main)
        nb.pack(fill="both", expand=True, pady=(8, 0))
        self.nb = nb

        # Вкладка 1: Тест голоса
        tab1 = ttk.Frame(nb, padding=8)
        nb.add(tab1, text="🎛 Тест голоса")
        self._build_voice_tab(tab1)

        # Вкладка 2: Диагностика
        tab2 = ttk.Frame(nb, padding=8)
        nb.add(tab2, text="🩺 Диагностика")
        self._build_diag_tab(tab2)

        # Вкладка 3: Лог
        tab3 = ttk.Frame(nb, padding=8)
        nb.add(tab3, text="📜 Лог сервера")
        self._build_log_tab(tab3)

        # Нижняя панель
        bottom = ttk.Frame(main)
        bottom.pack(fill="x", pady=(8, 0))
        self.autostart_var = tk.BooleanVar(value=self.cfg.get("auto_start", False))
        ttk.Checkbutton(bottom, text="Автозапуск сервера при открытии",
                        variable=self.autostart_var,
                        command=self._on_autostart).pack(side="left")
        ttk.Button(bottom, text="Сброс настроек", command=self.reset_settings).pack(side="right")

    def _build_voice_tab(self, parent):
        r1 = ttk.Frame(parent); r1.pack(fill="x")
        ttk.Label(r1, text="Голос:").pack(side="left")
        self.speaker_var = tk.StringVar(value=self.cfg["speaker"])
        self.speaker_combo = ttk.Combobox(
            r1, textvariable=self.speaker_var,
            values=SPEAKERS_FALLBACK, state="readonly", width=15)
        self.speaker_combo.pack(side="left", padx=6)
        ttk.Button(r1, text="⟳", width=3, command=self.refresh_speakers).pack(side="left")
        self.speaker_hint = ttk.Label(r1, text="", foreground="#666")
        self.speaker_hint.pack(side="left", padx=8)

        r2 = ttk.Frame(parent); r2.pack(fill="x", pady=(10, 0))
        ttk.Label(r2, text="Скорость:").pack(side="left")
        self.speed_var = tk.DoubleVar(value=self.cfg["speed"])
        ttk.Scale(r2, from_=0.6, to=1.6, variable=self.speed_var,
                  orient="horizontal", length=260,
                  command=lambda _: self.speed_lbl.config(text=f"{self.speed_var.get():.2f}")).pack(side="left", padx=6)
        self.speed_lbl = ttk.Label(r2, text=f"{self.cfg['speed']:.2f}")
        self.speed_lbl.pack(side="left")

        r3 = ttk.Frame(parent); r3.pack(fill="x", pady=(10, 0))
        ttk.Label(r3, text="Текст для проверки:").pack(anchor="w")
        self.text_widget = tk.Text(r3, height=5, wrap="word", font=("Segoe UI", 10))
        self.text_widget.insert("1.0", self.cfg["text"])
        self.text_widget.pack(fill="x", pady=(4, 0))

        r4 = ttk.Frame(parent); r4.pack(fill="x", pady=(10, 0))
        self.test_btn = ttk.Button(r4, text="🔊 Озвучить", command=self.test_voice)
        self.test_btn.pack(side="left")
        self.test_status = ttk.Label(r4, text="", foreground="#666")
        self.test_status.pack(side="left", padx=10)

    def _build_diag_tab(self, parent):
        self.diag_text = scrolledtext.ScrolledText(
            parent, wrap="word", font=("Consolas", 9),
            state="disabled", height=20)
        self.diag_text.pack(fill="both", expand=True)
        self.last_report_text = ""

    def _build_log_tab(self, parent):
        self.log_widget = scrolledtext.ScrolledText(
            parent, wrap="word", font=("Consolas", 9),
            state="disabled", background="#1e1e1e", foreground="#d4d4d4")
        self.log_widget.pack(fill="both", expand=True)

    # ---------- Logging ----------
    def log(self, msg):
        self.log_queue.put(str(msg))

    def _poll_logs(self):
        try:
            while True:
                m = self.log_queue.get_nowait()
                self.log_widget.configure(state="normal")
                self.log_widget.insert("end", m + "\n")
                self.log_widget.see("end")
                self.log_widget.configure(state="disabled")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_logs)

    def _set_status(self, text, color="#666"):
        self.status_var.set(text)
        self.status_lbl.config(foreground=color)

    def _set_busy(self, busy, text=""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_install, self.btn_diag, self.btn_autofix, self.btn_copy, self.start_btn, self.test_btn):
            b.config(state=state)
        if text:
            self._set_status(text, "#b8860b")

    # ---------- Initial / health ----------
    def _initial_check(self):
        port = self._get_port() or DEFAULT_PORT
        speakers = check_health(port)
        if speakers is not None:
            self.running_external = True
            self._set_status("🟢 Сервер уже запущен", "#1a7f37")
            self.start_btn.config(text="⏹ Остановить")
            if speakers:
                self.speaker_combo.config(values=speakers)
                self.speaker_hint.config(text=f"голосов: {len(speakers)}")
        else:
            self._set_status("⚪ Сервер остановлен", "#666")
            if self.cfg.get("auto_start"):
                self.root.after(300, self.start_server)

    def _get_port(self):
        try:
            p = int(self.port_var.get())
            if 1024 <= p <= 65535:
                return p
        except Exception:
            pass
        return None

    def _save_settings(self):
        self.cfg["port"] = self._get_port() or self.cfg["port"]
        self.cfg["speaker"] = self.speaker_var.get() or "baya"
        self.cfg["speed"] = round(self.speed_var.get(), 2)
        self.cfg["text"] = self.text_widget.get("1.0", "end-1c").strip() or DEFAULT_CONFIG["text"]
        save_config(self.cfg)

    def _on_autostart(self):
        self.cfg["auto_start"] = self.autostart_var.get()
        save_config(self.cfg)

    # ---------- Server start / stop ----------
    def toggle_server(self):
        if self.proc is not None or self.running_external:
            self.stop_server()
        else:
            self.start_server()

    def start_server(self):
        port = self._get_port()
        if port is None:
            messagebox.showerror("Ошибка", "Некорректный порт")
            return
        if not VENV_PY.exists():
            if messagebox.askyesno("Нет окружения", "venv не найден. Установить всё сейчас?"):
                self.do_full_install()
            return

        if check_health(port) is not None:
            self.running_external = True
            self._set_status("🟢 Сервер уже запущен (внешний)", "#1a7f37")
            self.start_btn.config(text="⏹ Остановить")
            return

        self._save_settings()
        self._set_status("🟡 Запуск сервера...", "#b8860b")
        self.start_btn.config(state="disabled")
        self.log(f"[launcher] {VENV_PY} -u -m silero_api_server -p {port}")

        try:
            self.proc = subprocess.Popen(
                [str(VENV_PY), "-u", "-m", "silero_api_server", "-p", str(port)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                text=True, encoding="utf-8", errors="replace",
            )
        except Exception as e:
            self.log(f"[launcher] Ошибка запуска: {e}")
            self._set_status("🔴 Ошибка запуска", "#c62828")
            self.start_btn.config(state="normal")
            return

        threading.Thread(target=self._read_output, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._wait_ready, args=(port,), daemon=True).start()

    def _read_output(self, proc):
        try:
            for line in proc.stdout:
                self.log(line.rstrip())
        except Exception:
            pass
        self.root.after(0, self._on_proc_exit)

    def _wait_ready(self, port):
        for _ in range(360):
            if self.proc is None or self.proc.poll() is not None:
                return
            speakers = check_health(port)
            if speakers is not None:
                self.root.after(0, lambda: self._on_ready(speakers))
                return
            time.sleep(0.5)
        self.root.after(0, self._on_timeout)

    def _on_ready(self, speakers):
        if speakers:
            self.speaker_combo.config(values=speakers)
            self.speaker_hint.config(text=f"голосов: {len(speakers)}")
        self._set_status(f"🟢 Сервер запущен :{self._get_port()}", "#1a7f37")
        self.start_btn.config(state="normal", text="⏹ Остановить")

    def _on_timeout(self):
        if self.proc is not None and self.proc.poll() is None:
            self._set_status("🟡 Сервер не отвечает", "#b8860b")
        self.start_btn.config(state="normal", text="⏹ Остановить")

    def _on_proc_exit(self):
        if self.proc is not None and self.proc.poll() is not None:
            self.proc = None
        if not self.running_external:
            self._set_status("⚪ Сервер остановлен", "#666")
            self.start_btn.config(state="normal", text="▶ Запустить сервер")

    def stop_server(self):
        if self.running_external:
            self._set_status("🟡 Внешний сервер — закрой его вручную", "#b8860b")
            self.running_external = False
            self.start_btn.config(text="▶ Запустить сервер")
            return
        if self.proc is None:
            return
        self._set_status("🟡 Остановка...", "#b8860b")
        try:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        except Exception as e:
            self.log(f"[launcher] {e}")
        self.proc = None
        self._set_status("⚪ Сервер остановлен", "#666")
        self.start_btn.config(text="▶ Запустить сервер")

    # ---------- Install / diagnostics / fix ----------
    def do_full_install(self):
        if self.busy:
            return
        self._set_busy(True, "🟡 Установка / починка...")
        self.nb.select(2)

        def worker():
            ok, msg = self.logic.full_install_or_repair()
            self.root.after(0, lambda: self._finish_action(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def do_diagnostics(self):
        if self.busy:
            return
        self._set_busy(True, "🩺 Диагностика...")
        self.nb.select(1)

        def worker():
            port = self._get_port() or DEFAULT_PORT
            r = self.logic.diagnostics(port)
            text = self.logic.report_to_text(r, port)
            self.root.after(0, lambda: self._show_diag(text))
            self.root.after(0, lambda: self._finish_action(True, "Диагностика готова"))

        threading.Thread(target=worker, daemon=True).start()

    def do_autofix(self):
        if self.busy:
            return
        self._set_busy(True, "🛠 Авто-исправление...")
        self.nb.select(2)

        def worker():
            port = self._get_port() or DEFAULT_PORT
            self.logic.log("=== Авто-исправление ===")
            r = self.logic.diagnostics(port)
            need_install = (
                r["venv_python"] != "True" or
                not r["site_pkg"] or
                not r["patch_tts"] or
                not r["patch_server"] or
                (r["missing_modules"] and r["missing_modules"] != "нет venv")
            )
            if need_install:
                self.logic.log("Найдены проблемы — запускаю установку/починку...")
                ok, msg = self.logic.full_install_or_repair()
                if not ok:
                    self.root.after(0, lambda: self._finish_action(False, msg))
                    return
            else:
                self.logic.log("Окружение и патчи в порядке.")

            # Если сервер не запущен — попробуем поднять
            if check_health(port) is None:
                self.logic.log("Сервер не запущен — запускаю...")
                self.root.after(0, self.start_server)
            self.root.after(0, lambda: self._finish_action(True, "Авто-исправление завершено"))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_action(self, ok, msg):
        self._set_busy(False)
        if ok:
            self._set_status("🟢 " + msg, "#1a7f37")
            messagebox.showinfo("Готово", msg)
        else:
            self._set_status("🔴 " + msg, "#c62828")
            messagebox.showerror("Ошибка", msg)

    def _show_diag(self, text):
        self.last_report_text = text
        self.diag_text.configure(state="normal")
        self.diag_text.delete("1.0", "end")
        self.diag_text.insert("1.0", text)
        self.diag_text.configure(state="disabled")

    def copy_report(self):
        if not self.last_report_text:
            # Сразу собрать
            port = self._get_port() or DEFAULT_PORT
            r = self.logic.diagnostics(port)
            self.last_report_text = self.logic.report_to_text(r, port)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.last_report_text)
            messagebox.showinfo("Скопировано", "Отчёт диагностики в буфере обмена")
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    # ---------- Voice test ----------
    def refresh_speakers(self):
        port = self._get_port()
        if port is None:
            return
        sp = check_health(port)
        if sp:
            self.speaker_combo.config(values=sp)
            self.speaker_hint.config(text=f"голосов: {len(sp)}", foreground="#1a7f37")
        else:
            self.speaker_hint.config(text="сервер не отвечает", foreground="#c62828")

    def test_voice(self):
        port = self._get_port()
        if port is None:
            messagebox.showerror("Ошибка", "Некорректный порт")
            return
        if check_health(port) is None:
            messagebox.showwarning("Сервер", "Сервер не запущен. Нажми «Запустить сервер».")
            return
        text = self.text_widget.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Текст", "Введите текст")
            return
        speaker = self.speaker_var.get() or "baya"
        speed = round(self.speed_var.get(), 2)
        self._save_settings()

        self.test_btn.config(state="disabled")
        self.test_status.config(text="Генерация...", foreground="#666")

        def worker():
            try:
                wav = synth(port, text, speaker, speed)
                wav = adjust_speed(wav, speed)
                tmp = Path(tempfile.gettempdir()) / f"silero_test_{int(time.time())}.wav"
                tmp.write_bytes(wav)
                self.root.after(0, lambda: self.test_status.config(text=f"Играет: {speaker}", foreground="#1a7f37"))
                if winsound:
                    winsound.PlaySound(str(tmp), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
                else:
                    os.startfile(str(tmp))
                try:
                    tmp.unlink()
                except Exception:
                    pass
                self.root.after(0, lambda: self.test_status.config(text="Готово ✓", foreground="#1a7f37"))
            except urllib.error.HTTPError as e:
                err = f"HTTP {e.code}: {e.read().decode('utf-8','replace')[:200]}"
                self.root.after(0, lambda: self.test_status.config(text="Ошибка: " + err, foreground="#c62828"))
            except Exception as e:
                self.root.after(0, lambda: self.test_status.config(text=f"Ошибка: {e}", foreground="#c62828"))
            finally:
                self.root.after(0, lambda: self.test_btn.config(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    # ---------- Misc ----------
    def reset_settings(self):
        if not messagebox.askyesno("Сброс", "Сбросить настройки?"):
            return
        self.cfg = dict(DEFAULT_CONFIG)
        save_config(self.cfg)
        self.port_var.set(str(self.cfg["port"]))
        self.speaker_var.set(self.cfg["speaker"])
        self.speed_var.set(self.cfg["speed"])
        self.speed_lbl.config(text=f"{self.cfg['speed']:.2f}")
        self.text_widget.delete("1.0", "end")
        self.text_widget.insert("1.0", self.cfg["text"])
        self.autostart_var.set(self.cfg.get("auto_start", False))
        self._set_status("⚪ Настройки сброшены", "#666")

    def on_close(self):
        self._save_settings()
        if self.proc is not None and self.proc.poll() is None:
            if not messagebox.askyesno("Выход", "Сервер запущен. Остановить и выйти?"):
                return
            try:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            except Exception:
                pass
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()