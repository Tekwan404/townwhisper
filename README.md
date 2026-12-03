# Townwhisper · играбельный прототип

Townwhisper добавляет в The Sims 4 разговоры из кругового меню, собственный телефон, облачка и память в пределах ветки сохранения. В игровом режиме Townwhisper показывает состояние подключения модели. [Игровая проверка](docs/playtest.md) · [Состояние этапов](PROGRESS.md) · [Сборка интерфейса](docs/scaleform-workshop.md).

## Запуск

На Windows с запущенным Docker Desktop выполни в каталоге проекта одну команду.

```powershell
.\start-prototype.ps1
```

Скрипт подготовит локальные параметры, поднимет PostgreSQL и API через Compose, выполнит миграции и запишет локальный токен для игрового мода. Если `.env` уже существует, используются его настройки и существующий том PostgreSQL. API и PostgreSQL доступны только на локальном интерфейсе. После первичной настройки сервер также запускается командой `docker compose up -d --build --wait`.

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

Для игрового прогона скопируй `Townwhisper.ts4script`, `Townwhisper.package` и локально собранный `TownwhisperPhoneHUD.package` в папку `Mods`. Включи пользовательский контент и сценарные моды, затем перезапусти игру. Открой временную игру или копию сохранения. Нажми **Townwhisper** на HUD или **Ctrl+Shift+T**. Для очного диалога выбери **«Townwhisper…»** в штатном круговом меню другого сима, затем **«Сказать · Townwhisper»**. Пакет `TownwhisperNativeUI.package` нужен только для старого отдельного виджета. Его можно убрать, если он остался от предыдущей сборки.

## Сборка и тесты

```powershell
& $python37 tools/build_mod.py Townwhisper.ts4script
python -m tools.build_menu_package Townwhisper.package
```

Для `.ts4script` нужен CPython 3.7 с игровым форматом байткода. Сервер использует CPython 3.13. Сборка GFx идёт из установленного `Data/Client/UI.package` и опубликованных исходников интерфейса. [Инструкция для GFx](docs/scaleform-workshop.md)

Для тестов используй чистую отдельную базу. Игровая сессия с fixture расходует тот же серверный лимит инициатив, который проверяют тесты. Перед запуском тестов укажи `PHASE0_DSN` для базы с миграциями и локальный `PHASE0_TOKEN`. Убери `TOWNWHISPER_MODEL` и `PHASE0_OPENAI_MODEL` из окружения тестов.

```powershell
python -m unittest discover -s tests -q
ruff check --select E9,F63,F7,F82 .
```

## Подключение модели

Провайдер и ключ задаются только в окружении Compose или локальном `.env`, который исключён из Git. Для Tooken Club заданы `TOWNWHISPER_BASE_URL=https://tooken.club/v1`, `TOWNWHISPER_MODEL=deepseek-v4-pro` и `TOWNWHISPER_ALLOW_PAID=1`. Значение `TOWNWHISPER_API_KEY` задаёт владелец. `TOWNWHISPER_MODEL_TIMEOUT` задаёт таймаут в секундах. `TOWNWHISPER_MODEL_CALL_LIMIT` задаёт максимум 50 HTTP-вызовов за один запуск процесса, включая повтор без JSON-режима. Локальные тестовые реплики доступны при `TOWNWHISPER_DEV=1`. [Контракт](docs/api.md).
