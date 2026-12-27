# RanobeLib Silero TTS Reader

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
2. Запустить `scripts\install_and_run.bat`.
3. В менеджере нажать **Установить / Починить всё**, затем **Запустить сервер**.
4. Открыть `browser://extensions` → Режим разработчика → Загрузить распакованное → выбрать `extension/`.
5. Открыть главу на ranobelib.me.

## Голоса

`baya`, `kseniya`, `xenia`, `aidar`, `eugene`, `random`.

## Лицензия

MIT.
