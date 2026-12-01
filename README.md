# Townwhisper

Townwhisper добавляет диалоги, память и социальные связи в The Sims 4. Сейчас идёт Фаза 0. Режим по умолчанию возвращает фиксированную тестовую реплику. [Дорожная карта](docs/roadmap.md) · [Исследование](docs/research.md) · [Архитектура](docs/architecture.md) · [Контракт](docs/api.md) · [Backlog и критерии 0.1](docs/backlog.md) · [Макет облачков](ui/speech-bubbles.html).

## Локальный запуск

Нужны Docker Desktop и отдельный серверный CPython 3.13. На Windows также проверен CPython 3.14. Если установлен только он, замените `py -3.13` на `py -3.14`. Откройте PowerShell в этой папке и выполните:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path .env)) {
    "PHASE0_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))" | Set-Content .env
}
$env:PHASE0_DB_PASSWORD = (Get-Content .env | ConvertFrom-StringData).PHASE0_DB_PASSWORD
$env:PHASE0_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:PHASE0_DSN = "postgresql://phase0:$($env:PHASE0_DB_PASSWORD)@127.0.0.1:55432/phase0"
docker compose up -d --wait
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:PHASE0_TOKEN
& .\.venv\Scripts\python.exe server.py
```

Файл `.env` хранит пароль одного локального Compose-тома. Порт PostgreSQL меняется одновременно в `PHASE0_DB_PORT` и DSN. Тесты выполняются в режиме `fixture`. Уберите `PHASE0_OPENAI_MODEL` из окружения перед запуском тестов.

## Прогон внутри игры

1. При закрытой игре скопируйте `DialogueProbe.ts4script` в папку `Mods` внутри пользовательских данных The Sims 4. Для пересборки используйте `python build_mod.py` из CPython 3.7 с аргументом целевого файла, например `& $python37 tools/build_mod.py DialogueProbe.ts4script`.
2. Включите пользовательские материалы и сценарные моды в настройках, затем перезапустите игру. Загрузите копию сохранения либо создайте временную игру и перейдите в режим жизни.
3. Откройте консоль `Ctrl+Shift+C`. Введите `dialogueprobe.info`. Ожидаются версия Python и идентификатор активного сима.
4. Введите `dialogueprobe.chat <локальный-токен>`. Берите токен из PowerShell. Он действует на время локального запуска сервера. Закройте консоль повторным `Ctrl+Shift+C`, кликните в текстовое поле, введите реплику и нажмите «Отправить». Ответ появится в диагностическом окне с портретом. Для проверки без игрового окна введите `dialogueprobe.start <локальный-токен>`, затем `dialogueprobe.poll`.
5. Проверьте совпадение UUID и реплики в PostgreSQL. Для команды ниже остановите только FastAPI и используйте то же окно PowerShell. При следующем прогоне оставьте сервер выключенным или смените активного сима до `poll` и проверьте, что игра остаётся отзывчивой.
6. Выйдите из временной игры без сохранения. Для отката удалите только установленный архив и верните исходную настройку сценарных модов.

```powershell
docker compose exec db psql -U phase0 -d phase0 -c "SELECT operation_id, response->>'source', response->>'reply' FROM phase0_turn ORDER BY created_at DESC LIMIT 5;"
```

## Проверка настоящей модели

После согласования расходов укажите `PHASE0_OPENAI_MODEL` с поддержкой Responses API и Structured Outputs и задайте `OPENAI_API_KEY` только в окружении сервера. Перезапустите сервер и повторите шаги. Ожидаемый источник `model`. Сервер передаёт провайдеру поле `prompt` без Sim ID. Команда `chat` использует введённый текст, команда `start` использует фиксированную фразу. Сценарий реальной модели требует отдельного прогона.
