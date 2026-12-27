#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Один файл: раскладывает проект, пушит в GitHub и полностью создаёт/заполняет Wiki.
Использует уже существующие на диске content.js, styles.css, silero_manager.py.
"""

import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

REPO_URL = "https://github.com/alastra-source/ranobelib-silero-tts.git"
WIKI_URL = "https://github.com/alastra-source/ranobelib-silero-tts.wiki.git"
WEB_WIKI = "https://github.com/alastra-source/ranobelib-silero-tts/wiki"

BASE = Path(r"C:\Users\Alastr\Downloads\ranobelib-tts")
if not BASE.exists():
    BASE = Path.cwd()
WIKI_DIR = BASE / "_wiki_repo"

MANIFEST = {
    "manifest_version": 3,
    "name": "RanobeLib Silero TTS Reader",
    "version": "2.2.0",
    "description": "Озвучка ranobelib.me через локальный Silero TTS",
    "permissions": ["storage"],
    "host_permissions": ["*://*.ranobelib.me/*", "http://localhost:8001/*"],
    "content_scripts": [{
        "matches": ["*://*.ranobelib.me/*/read/*"],
        "js": ["content.js"],
        "css": ["styles.css"],
        "run_at": "document_idle"
    }]
}

README = """# RanobeLib Silero TTS Reader

Автоозвучка и автопереход глав на ranobelib.me локальным нейросетевым голосом Silero TTS.

## Состав

- `extension/` — расширение Manifest V3 для Яндекс.Браузера / Chromium
- `manager/silero_manager.py` — менеджер установки, диагностики и запуска сервера
- `scripts/` — bat-файлы для быстрого запуска

## Требования

- Windows 10/11
- Python 3.11
- Яндекс.Браузер или Chromium

## Установка

1. Установить Python 3.11 (галочка Add to PATH).
2. Запустить `scripts\\install_and_run.bat`.
3. В менеджере нажать **Установить / Починить всё**, затем **Запустить сервер**.
4. Открыть `browser://extensions` → Режим разработчика → Загрузить распакованное → выбрать `extension/`.
5. Открыть главу на ranobelib.me.

## Голоса

`baya`, `kseniya`, `xenia`, `aidar`, `eugene`, `random`.

## Лицензия

MIT.
"""

GITIGNORE = """__pycache__/
*.py[cod]
venv/
.venv/
silero_venv/
*.pt
*.pth
langs.json
test.wav
samples/
native_host.log
silero_launcher.json
*.log
*.tmp
*.wav
Thumbs.db
.DS_Store
.vscode/
.idea/
.env
"""

LICENSE = """MIT License

Copyright (c) 2026 Alastr

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

BAT_START = """@echo off
cd /d "%~dp0.."
python manager\\silero_manager.py
pause
"""

BAT_INSTALL = """@echo off
cd /d "%~dp0.."
py -3.11 manager\\silero_manager.py
if errorlevel 1 python manager\\silero_manager.py
pause
"""

WIKI_PAGES = {}

WIKI_PAGES["Home.md"] = """# RanobeLib Silero TTS Reader — Wiki

Добро пожаловать в документацию проекта **RanobeLib Silero TTS Reader**.

Инструмент озвучивает главы на [ranobelib.me](https://ranobelib.me) локальным нейросетевым голосом **Silero TTS** и автоматически переходит на следующую главу.

## Навигация

- [Быстрый старт](Quick-Start)
- [Подробная установка](Installation)
- [Руководство по расширению](Extension-Guide)
- [Менеджер Silero TTS](Manager-Guide)
- [Голоса и синтез](Voices-and-TTS)
- [Решение проблем](Troubleshooting)
- [Для разработчиков](Developer-Guide)
- [FAQ](FAQ)

## Возможности

- 🎙 Локальный русский голос Silero (`v3_1_ru.pt`), без облаков и API-ключей.
- 🔁 Автопереход на следующую главу.
- 🎛 Панель управления: пауза, стоп, скорость, выбор голоса.
- 🩺 Диагностика и авто-исправление установки.
- 🖥 Менеджер на Tkinter.

## Репозиторий

- GitHub: `https://github.com/alastra-source/ranobelib-silero-tts`
- Лицензия: MIT
"""

WIKI_PAGES["Quick-Start.md"] = """# Быстрый старт

## Требования
- Windows 10/11
- Python 3.11
- Яндекс.Браузер / Chromium

## Шаги
1. Установить Python 3.11 (Add python.exe to PATH).
2. `git clone https://github.com/alastra-source/ranobelib-silero-tts.git`
3. `scripts\\install_and_run.bat` → **Установить / Починить всё** → **Запустить сервер**.
4. `browser://extensions` → Режим разработчика → Загрузить распакованное → папка `extension/`.
5. Открыть главу на ranobelib.me.
"""

WIKI_PAGES["Installation.md"] = """# Подробная установка

| Компонент | Требование |
|---|---|
| ОС | Windows 10/11 |
| Python | 3.11 |
| RAM | от 4 ГБ |
| Диск | ~1 ГБ |
| Браузер | Яндекс.Браузер / Chrome / Edge |

1. Установите Python 3.11.
2. `git clone https://github.com/alastra-source/ranobelib-silero-tts.git`
3. `scripts\\install_and_run.bat` → «Установить / Починить всё».
4. «Запустить сервер» → статус `🟢 Сервер запущен :8001`.
5. Проверка: `http://localhost:8001/health`.
6. Загрузите `extension/` в браузер.
"""

WIKI_PAGES["Extension-Guide.md"] = """# Расширение

## Панель
- Прогресс `X / Y` чанков.
- Кнопки: ⏮, ▶/⏸, ⏹, ⏭.
- Настройки: скорость, автостарт, автопереход, задержка.
- Инструменты: тест сервера, перезагрузка контента, копирование диагностики.

## Поиск контента
Селекторы: `.reader-container`, `.chapter-content`, `.text-content`, `.reader__content`, `.chapter__content`, `article` и эвристика.

## Автопереход
Номер главы из URL `/c(\\d+)`, поиск ссылки `N+1`.
"""

WIKI_PAGES["Manager-Guide.md"] = """# Менеджер Silero TTS

Запуск: `scripts\\start_manager.bat` или `python manager\\silero_manager.py`.

## Кнопки
- 🚀 Установить / Починить всё
- 🩺 Диагностика
- 🛠 Авто-исправление
- 📋 Копировать отчёт
- ▶ / ⏹ Запуск / остановка сервера

## Конфиг
`%USERPROFILE%\\silero_launcher.json`
"""

WIKI_PAGES["Voices-and-TTS.md"] = """# Голоса и синтез

Модель: `v3_1_ru.pt`, 48 кГц, CPU.

| Голос | Пол |
|---|---|
| baya | женский (по умолчанию) |
| kseniya | женский |
| xenia | женский |
| aidar | мужской |
| eugene | мужской |
| random | случайный |

Чанки до ~240 символов в расширении, до 600 в сервере.
"""

WIKI_PAGES["Troubleshooting.md"] = """# Решение проблем

- `No module named 'requests'` → `pip install requests` в venv.
- `torchaudio has no attribute 'set_audio_backend'` → `pip install torchaudio-compat`.
- `TypeError: exceptions must derive from BaseException` → перезапустить «Установить / Починить всё».
- 404 на `/synthesize` → применить патчи через менеджер.
- `Extension context invalidated` → обновить страницу `F5` и расширение.
- Порт 8001 занят → сменить порт в менеджере и `content.js`.
"""

WIKI_PAGES["Developer-Guide.md"] = """# Для разработчиков

## API
- `GET /health` → `{"status":"ok","speakers":[...]}`
- `POST /synthesize` → `{"text","speaker","language","speed"}` → WAV

## Патчи
- `tts.py` — оффлайн `list_languages`, русская модель по умолчанию.
- `server.py` — `/health`, `/synthesize`, исправленный `HTTPException`.

## Селекторы
Контент: `.reader-container`, `.chapter-content`, `.text-content`, `article`.
Следующая глава: `a[href*="/read/"]`, номер `/c(\\d+)/i`.
"""

WIKI_PAGES["FAQ.md"] = """# FAQ

**Бесплатно?** Да, всё локально.
**Нужен интернет?** Только для первой установки и скачивания модели.
**Почему Python 3.11?** Совместимость `silero-api-server` и `torch`/`torchaudio`.
**Можно голос Алисы?** Нет, встроенная озвучка Яндекса недоступна расширениям.
**Работает на Linux/macOS?** Сервер — да, менеджер и bat — под Windows.
"""

WIKI_PAGES["_Sidebar.md"] = """### 📚 RanobeLib Silero TTS Wiki

- [Главная](Home)
- [Быстрый старт](Quick-Start)
- [Установка](Installation)
- [Расширение](Extension-Guide)
- [Менеджер](Manager-Guide)
- [Голоса и синтез](Voices-and-TTS)
- [Решение проблем](Troubleshooting)
- [Для разработчиков](Developer-Guide)
- [FAQ](FAQ)
"""

WIKI_PAGES["_Footer.md"] = "RanobeLib Silero TTS Reader — локальная озвучка ранобэ голосом Silero TTS. Лицензия MIT.\n"


def run(cmd, cwd=None, check=True, timeout=180):
    print("[cmd]", " ".join(cmd))
    p = subprocess.run(
        cmd, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    if p.stdout:
        print(p.stdout.strip())
    if check and p.returncode != 0:
        raise RuntimeError(f"code {p.returncode}: {' '.join(cmd)}")
    return p


def find_file(name, extra_dirs=()):
    dirs = [BASE, BASE.parent, Path.cwd(), Path(r"C:\Users\Alastr\Downloads\ranobelib-tts")] + list(extra_dirs)
    for d in dirs:
        p = d / name
        if p.exists() and p.is_file():
            return p
    return None


def patch_content_js(js):
    js = js.replace("speaker: 'v5_ru'", "speaker: 'baya'")
    js = js.replace('speaker: "v5_ru"', 'speaker: "baya"')
    if "playbackRate" not in js and "new Audio(url)" in js:
        js = js.replace("const audio = new Audio(url);", "const audio = new Audio(url);\n        audio.playbackRate = settings.rate;")
    return js


def prepare_project():
    print("=" * 64)
    print(f" Проект: {BASE}")
    (BASE / "extension").mkdir(exist_ok=True)
    (BASE / "manager").mkdir(exist_ok=True)
    (BASE / "scripts").mkdir(exist_ok=True)

    # silero_manager.py
    sm_src = find_file("silero_manager.py")
    if not sm_src:
        raise FileNotFoundError("silero_manager.py не найден. Положите его в папку проекта.")
    dst = BASE / "manager" / "silero_manager.py"
    if sm_src.resolve() != dst.resolve():
        shutil.copy2(sm_src, dst)
    print("[+] manager/silero_manager.py")

    # content.js
    cj_src = find_file("content.js")
    if not cj_src:
        raise FileNotFoundError("content.js не найден.")
    js = patch_content_js(cj_src.read_text(encoding="utf-8", errors="replace"))
    (BASE / "extension" / "content.js").write_text(js, encoding="utf-8", newline="\n")
    print("[+] extension/content.js")

    # styles.css
    css_src = find_file("styles.css")
    if css_src:
        shutil.copy2(css_src, BASE / "extension" / "styles.css")
    else:
        (BASE / "extension" / "styles.css").write_text("", encoding="utf-8")
    print("[+] extension/styles.css")

    # manifest, readme, license, gitignore
    import json
    (BASE / "extension" / "manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    (BASE / "README.md").write_text(README, encoding="utf-8", newline="\n")
    (BASE / ".gitignore").write_text(GITIGNORE, encoding="utf-8", newline="\n")
    (BASE / "LICENSE").write_text(LICENSE, encoding="utf-8", newline="\n")
    (BASE / "scripts" / "start_manager.bat").write_text(BAT_START, encoding="utf-8", newline="\n")
    (BASE / "scripts" / "install_and_run.bat").write_text(BAT_INSTALL, encoding="utf-8", newline="\n")
    print("[+] manifest.json, README.md, .gitignore, LICENSE, scripts/*.bat")

    # Удаляем лишнее
    for name in ("native", "background.js", "python start_silero.py", "Silero Launcher.bat"):
        p = BASE / name
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            print(f"[-] удалена папка {name}")
        elif p.exists():
            p.unlink()
            print(f"[-] удалён {name}")


def push_repo():
    print("=" * 64)
    print(" Git: коммит и push репозитория")
    if not (BASE / ".git").exists():
        run(["git", "init"], cwd=BASE)
    run(["git", "branch", "-M", "main"], cwd=BASE, check=False)
    run(["git", "config", "user.name", "alastra-source"], cwd=BASE, check=False)
    run(["git", "config", "user.email", "alastra-source@users.noreply.github.com"], cwd=BASE, check=False)
    run(["git", "add", "-A"], cwd=BASE)
    st = run(["git", "status", "--porcelain"], cwd=BASE, check=False)
    if st.stdout.strip():
        run(["git", "commit", "-m", "Full project: extension, manager, docs"], cwd=BASE)
    run(["git", "remote", "remove", "origin"], cwd=BASE, check=False)
    run(["git", "remote", "add", "origin", REPO_URL], cwd=BASE)
    run(["git", "push", "-u", "origin", "main", "--force"], cwd=BASE, timeout=240)
    print("[+] Репозиторий обновлён")


def fill_wiki():
    print("=" * 64)
    print(" GitHub Wiki: клон, очистка, заполнение, push")

    if WIKI_DIR.exists():
        shutil.rmtree(WIKI_DIR, ignore_errors=True)

    ok = False
    for attempt in range(1, 4):
        try:
            run(["git", "clone", WIKI_URL, str(WIKI_DIR)], timeout=120)
            ok = True
            break
        except Exception:
            print(f"[!] Клонировать Wiki не удалось (попытка {attempt})")
            if attempt == 1:
                print("    Wiki ещё не инициализирована на GitHub.")
                print("    Открываю страницу Wiki в браузере...")
                try:
                    webbrowser.open(WEB_WIKI)
                except Exception:
                    print(f"    Откройте вручную: {WEB_WIKI}")
                input("    Создайте первую страницу (кнопка Create the first page) и нажмите Enter здесь... ")
            else:
                time.sleep(3)

    if not ok:
        print("[!] Wiki не доступна для клонирования. Пропускаю.")
        return

    # Удаляем всё, кроме .git
    for item in WIKI_DIR.iterdir():
        if item.name == ".git":
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)

    # Пишем страницы
    for name, content in WIKI_PAGES.items():
        (WIKI_DIR / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"  [+] {name}")

    run(["git", "config", "user.name", "Wiki AutoBot"], cwd=WIKI_DIR, check=False)
    run(["git", "config", "user.email", "wiki-bot@users.noreply.github.com"], cwd=WIKI_DIR, check=False)
    run(["git", "add", "-A"], cwd=WIKI_DIR)
    st = run(["git", "status", "--porcelain"], cwd=WIKI_DIR, check=False)
    if st.stdout.strip():
        run(["git", "commit", "-m", "Auto-generate full Wiki documentation"], cwd=WIKI_DIR)
        run(["git", "push", "origin", "HEAD"], cwd=WIKI_DIR, timeout=180)
        print("[+] Wiki заполнена и отправлена")
    else:
        print("[i] Wiki уже актуальна")


def main():
    print("=" * 64)
    print(" RanobeLib Silero TTS: полный деплой (репо + Wiki)")
    print("=" * 64)
    try:
        prepare_project()
        push_repo()
        fill_wiki()
    except Exception as e:
        print("\n❌ Ошибка:", e)
        sys.exit(1)
    print("\n✅ Готово!")
    print("Репозиторий:", REPO_URL)
    print("Wiki:", WEB_WIKI)


if __name__ == "__main__":
    main()