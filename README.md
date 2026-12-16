# YouTube Audio Cutter

Локальная утилита: ссылка на ролик, время начала и время конца → MP3. По умолчанию файлы сохраняются в системную папку **Загрузки / Downloads**.

## Установка из релиза

Нужны **Python 3.11+**, **FFmpeg** с `ffprobe` и **Deno 2.3+** или **Node.js 22+** в `PATH` ([требования YouTube в yt-dlp](https://github.com/yt-dlp/yt-dlp/wiki/EJS)). Установщик не трогает системный Python: Python-пакеты ставятся в собственное окружение приложения. Права администратора не нужны.

- macOS: FFmpeg можно поставить через `brew install ffmpeg`.
- Linux: установите FFmpeg и поддержку `venv` через пакетный менеджер; на Debian/Ubuntu это пакеты `ffmpeg` и `python3-venv` для соответствующего системного Python.
- Windows: установите FFmpeg, добавьте его каталог `bin` в `PATH` и используйте `py -3` или `python` из установленного Python.

Замените `OWNER/REPO` на адрес опубликованного репозитория и при необходимости поменяйте версию. Скачивайте файлы в папку, где их удобно проверить, а не запускайте скачанный код прямо из `curl`.

### macOS и Linux

```sh
release="https://github.com/OWNER/REPO/releases/download/v0.1.0"
curl --proto '=https' -fLO "$release/youtube-audio-cutter.pyz" &&
curl --proto '=https' -fLO "$release/youtube-audio-cutter.pyz.sha256" &&
if command -v sha256sum >/dev/null; then
    sha256sum -c youtube-audio-cutter.pyz.sha256
else
    shasum -a 256 -c youtube-audio-cutter.pyz.sha256
fi &&
python3 youtube-audio-cutter.pyz install
```

Для запуска по имени добавьте `$HOME/.local/bin` в `PATH` или запускайте `~/.local/bin/youtube-audio-cutter`.

### Windows (PowerShell)

```powershell
$release = "https://github.com/OWNER/REPO/releases/download/v0.1.0"
curl.exe --proto "=https" -fLO "$release/youtube-audio-cutter.pyz"
if ($LASTEXITCODE -ne 0) { throw "Не удалось скачать приложение." }
curl.exe --proto "=https" -fLO "$release/youtube-audio-cutter.pyz.sha256"
if ($LASTEXITCODE -ne 0) { throw "Не удалось скачать контрольную сумму." }
$expected = (Get-Content youtube-audio-cutter.pyz.sha256).Split(" ")[0]
if ((Get-FileHash youtube-audio-cutter.pyz -Algorithm SHA256).Hash -ne $expected) { throw "SHA-256 не совпадает." }
py -3 youtube-audio-cutter.pyz install
```

Для запуска по имени добавьте каталог `%LOCALAPPDATA%\youtube-audio-cutter\bin` в пользовательский `Path` или запускайте `& "$env:LOCALAPPDATA\youtube-audio-cutter\bin\youtube-audio-cutter.cmd"`.

После установки скачанные `.pyz` и `.sha256` можно удалить. Установщик не меняет `PATH`, настройки терминала или реестр.

## Использование

```sh
youtube-audio-cutter
youtube-audio-cutter 'https://youtu.be/VIDEO_ID' 01:05 01:27.500
youtube-audio-cutter config
youtube-audio-cutter config --output-dir "Готовые отрывки"
youtube-audio-cutter config --reset
```

Поддерживаются секунды, `MM:SS` и `HH:MM:SS` с миллисекундами. Относительный путь в настройках сохраняется как абсолютный относительно текущей папки. Программа создаст папку при сохранении MP3.

yt-dlp запрашивает звуковую дорожку в указанном диапазоне, а FFmpeg сразу кодирует отрывок в MP3. Готовый MP3 с теми же таймкодами используется повторно. Нужен доступный завершённый ролик. Используйте утилиту для роликов, которые вам разрешено скачивать.

## Вызов из другой программы

Передайте `--output-dir` для записи в конкретную папку на время одного вызова. С `--json` stdout содержит объект с именем готового файла в поле `file`. Флаг `--mono-48k` записывает MP3 в моно с частотой 48 кГц.

```sh
youtube-audio-cutter --json --mono-48k --output-dir /path/to/clips -- 'https://youtu.be/VIDEO_ID' 01:05 01:12
```

## Удаление

```sh
youtube-audio-cutter uninstall
```

Команда удаляет запускатель, окружение с зависимостями и конфиг. Скачанные MP3, системные Python/FFmpeg и настройки `PATH` не затрагиваются. Если запускатель недоступен, скачайте архив заново и выполните `python3 youtube-audio-cutter.pyz uninstall` (на Windows — `py -3 youtube-audio-cutter.pyz uninstall`).

## Из исходников

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

На Windows используйте `.venv\Scripts\python.exe` вместо `.venv/bin/python`. В PyCharm выберите Python из проектной `.venv` и запустите `run.py` без аргументов. Настройки доступны теми же аргументами `config` при запуске `run.py`.

## Сборка релиза

```sh
python3 build_release.py
```

В `dist/` появятся один архив для всех платформ и его SHA-256. Загрузите оба файла в GitHub Release с тегом версии из `const.py`, например `v0.1.0`. Для первого локального прогона можно запустить `python3 dist/youtube-audio-cutter.pyz install` без публикации.
