# Townwhisper 0.3 · тестовая сборка

Townwhisper добавляет диалоги в The Sims 4. Щёлкните по другому симу на участке и выберите «Поговорить · Townwhisper». Локальное приложение откроет чистый экран переписки. Через **Телефон → Общение → Контакты · Townwhisper** открывается домашний экран приложения с контактами и переписками. В режиме по умолчанию собеседник отвечает локальными репликами. [Дорожная карта](docs/roadmap.md) · [Исследование](docs/research.md) · [Архитектура](docs/architecture.md) · [Контракт](docs/api.md) · [Backlog](docs/backlog.md) · [Эксперимент GFx](docs/scaleform-workshop.md).

## Локальный запуск

FastAPI и PostgreSQL запускаются на том же ПК, что и игра. Нужны Docker Desktop и отдельный CPython 3.13. На Windows также проверен CPython 3.14. Если установлен только он, замените `py -3.13` на `py -3.14`. Выполните в PowerShell из папки проекта.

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
Get-Content -Raw db/002_branch_memory.sql | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U phase0 -d phase0
Get-Content -Raw db/003_turn_job.sql | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U phase0 -d phase0
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
$townwhisperConfig = Join-Path $env:LOCALAPPDATA 'Townwhisper'
New-Item -ItemType Directory -Force $townwhisperConfig | Out-Null
Set-Content -LiteralPath (Join-Path $townwhisperConfig 'local-token.txt') -Value $env:PHASE0_TOKEN -Encoding Ascii
& .\.venv\Scripts\python.exe server.py
```

Файл `.env` хранит пароль одного локального Compose-тома. Порт PostgreSQL меняется одновременно в `PHASE0_DB_PORT` и DSN. Тесты выполняются в режиме `fixture`. Уберите `TOWNWHISPER_MODEL` и `PHASE0_OPENAI_MODEL` из окружения перед запуском тестов.

## Прогон внутри игры

1. При закрытой игре скопируйте `DialogueProbe.ts4script` и `Townwhisper.package` в папку `Mods` внутри пользовательских данных The Sims 4.
2. Включите пользовательские материалы и сценарные моды в настройках, затем перезапустите игру. Загрузите копию сохранения либо создайте временную игру и перейдите в режим жизни.
3. Щёлкните по другому симу. Выберите «Поговорить · Townwhisper» в круговом меню. Введите текст и нажмите «Отправить».
4. В окне-компаньоне видны имя, отношения и переписка. Введите «Привет!» и отправьте сообщение. Следующее сообщение пишется в том же поле. В настройках приложения указан текущий режим ответов.
5. Для отката выйдите из временной игры без сохранения и уберите из `Mods` оба файла сборки.

Для проверки телефона выберите сима, у которого есть знакомые. Откройте **Телефон → Общение → Контакты · Townwhisper**. Внешнее приложение открывается в отдельном окне Edge с собственным профилем. При отсутствии Edge используется браузер по умолчанию. Выберите «Контакты», затем знакомого. Проверьте отправку сообщения знакомому вне участка. Для существующей ветки окно показывает до шести последних обменов. При смене активного сима или зоны подключение телефона истекает.

## Память и инициативы

1. В сохранённой игре напишите другому симу реплику с легко узнаваемым словом. Откройте **«Профиль · Townwhisper»** в круговом меню этого сима. Там показаны черты, отношения и последние реплики. Введите слово и нажмите «Найти».
2. Сохраните игру после разговора и снова загрузите тот же слот. Проверьте профиль. В новом слоте через «Сохранить как» история начинается отдельно. При обнаружении более раннего игрового времени для прежнего слота Townwhisper создаёт новую ветку без переноса реплик. В несохранённой игре диалоги доступны, а поиск по ветке появится после сохранения и загрузки.
3. Откройте **Телефон → Общение → «Инициативы · Townwhisper» → «Включить»**. Выполните обычное дружеское взаимодействие с симом, у которого дружба 20 или выше со стороны собеседника. Ожидается уведомление с предложением поговорить и кнопкой «Ответить». Повтор с тем же знакомым не создаёт второе уведомление в этой сессии.

Инициативы выключены по умолчанию. В одной сессии игры действуют общий двухминутный интервал и лимит из трёх уведомлений. Текст инициативы выбирается локально по дружбе и романтике. Обращение к модели происходит при отправке введённой игроком реплики.

Для пересборки выполните `& $python37 tools/build_mod.py DialogueProbe.ts4script` и `& .\.venv\Scripts\python.exe -m tools.build_menu_package Townwhisper.package`. Первый скрипт использует CPython 3.7. Второй запускается из папки проекта.

Чтобы проверить весь снимок в PostgreSQL, остановите FastAPI и выполните в том же окне PowerShell.

```powershell
docker compose exec db psql -U phase0 -d phase0 -c "SELECT request->'game_context' AS context, request->>'prompt' AS prompt, response->>'source' AS source, response->>'reply' AS reply FROM phase0_turn ORDER BY created_at DESC LIMIT 5;"
```

## Проверка настоящей модели

Для запуска модели остановите FastAPI через `Ctrl+C`. Пример ниже подключает DeepSeek V4 Pro через Tooken Club. Допустим и другой совместимый сервер Chat Completions. Ключ вводится в PowerShell 7 и остаётся в окружении процесса.

```powershell
$env:TOWNWHISPER_BASE_URL = 'https://tooken.club/v1'
$env:TOWNWHISPER_MODEL = 'deepseek-v4-pro'
$env:TOWNWHISPER_API_KEY = Read-Host "Ключ Tooken Club" -MaskInput
$env:TOWNWHISPER_ALLOW_PAID = '1'
$env:TOWNWHISPER_MODEL_TIMEOUT = '40'
& .\.venv\Scripts\python.exe server.py
```

Напишите симу через круговое меню. При отправке появится облачко с индикатором ожидания, затем с именем, репликой и эмоцией. Edge может открыть его в отдельном плавающем окне. При недоступности режима «картинка в картинке» облачко остаётся внутри телефона. Провайдер получает введённую реплику, имена персонажей, доступные черты, состояние отношений, до четырёх предыдущих обменов и до трёх релевантных записей той же ветки. Sim ID и локальный токен остаются на ПК. Привязка облачка к персонажу через GFx проверяется отдельно.
