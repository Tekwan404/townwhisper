# Контракт прототипа

`POST http://127.0.0.1:8765/v1/dialogue/turn` принимает UTF-8 JSON и заголовок `Authorization: Bearer <локальный токен>`. Прокси и перенаправления отключены в игровом клиенте. Адрес фиксирован и относится к локальной проверке.

```json
{
  "schema_version": 1,
  "operation_id": "711cf5c0-f5fd-4210-9b75-5287b8411f0e",
  "sim_id": "18446744073709551615",
  "actor_sim_id": "1234567890123456789",
  "prompt": "Say hello in one sentence."
}
```

`prompt` содержит 1–500 символов после удаления пробелов по краям. `sim_id` обозначает адресата, а необязательное `actor_sim_id` обозначает активного сима. Каждый ID содержит 1–20 цифр. Записи от старого клиента воспроизводятся без этих дополнительных полей.

Диалог отправляет необязательный объект `game_context` со снимком на момент отправки. Поле `recipient_name` обязательно внутри объекта. Поля `actor_name`, `age`, `mood`, `personality_traits`, `equipped_traits` и `relationship` заполняются по данным игры. В `relationship` входят `friendship`, `romance` и список игровых признаков связи `bits` со стороны собеседника к активному симу. Снимок хранится в существующем JSONB запроса.

Кнопка «Ответить» добавляет `previous_operation_id` с UUID последнего сохранённого ответа. Сервер читает по этой ссылке до четырёх предыдущих обменов в хронологическом порядке. Он сверяет обоих участников и необязательный `branch_id` на каждом шаге. Недоступный или несовместимый предшественник возвращает 409. Запрос модели содержит текст игрока, предыдущие реплики, контекст персонажа и до трёх результатов поиска по словам в пределах той же ветки и пары участников.

`POST /v1/memory` использует тот же локальный токен и принимает `branch_id`, `actor_sim_id`, `sim_id` и необязательную строку `query` до 80 символов. Ответ содержит последний сохранённый `profile` и до шести свежих `turns`. Поиск учитывает вхождение строки в реплику или ответ без учёта регистра. Пустой запрос показывает последние записи. Старые диалоги без ветки сохраняются в БД.

При успешной записи сервер возвращает HTTP 200.

```json
{
  "schema_version": 1,
  "operation_id": "711cf5c0-f5fd-4210-9b75-5287b8411f0e",
  "source": "fixture",
  "reply": "Local test reply. Dialogue persistence is active."
}
```

Источник `fixture` или `model`. Реплика содержит 1–400 символов. Ответ провайдера содержит поля `say` и `emotion`. Сервер переносит `say` в существующее поле `reply` и сохраняет `emotion` из списка `joy`, `sadness`, `anger`, `flirt`, `embarrassment`, `fear`, `boredom`, `surprise`, `neutral`. Неизвестная эмоция становится `neutral`. У старых записей поле эмоции может отсутствовать.

Клиент проверяет версию, UUID и форму ответа. Повтор идентичной операции возвращает сохранённую реплику. Ошибки API включают 401 при неверном токене, 409 при несовпадении запроса для того же UUID, 422 при ошибке валидации, 502 при отказе провайдера и 503 при недоступности хранилища. Провал после обработки провайдером и до записи может привести к повторному платному вызову при явном повторе операции.

## Расширение играбельного прототипа

`TurnRequest` принимает `speech_style` из `normal`, `whisper`, `shout`, `thought`, необязательный `scene_id` и флаг `autonomous: true`. `prompt` поддерживает до 500 символов. Один игровой групповой обмен использует общий `scene_id` и отдельный `operation_id` для каждого адресата. Сцена без явного `previous_operation_id` использует последние четыре обмена из соответствующей пары и ветки. Новый контракт провайдера содержит `say`, `emotion`, `action`, `memory` и `importance`. В клиентском REST-ответе текст сохраняется в поле `reply`. Белый список действий — `none`, `hug`, `high_five`. Значимость задаётся целым числом 0–3.

В `game_context` добавлены `mood_reason`, `careers`, `location`, `nearby`, `game_time` и `needs`. Сервер хранит их в записи обмена и отправляет модели только при включённом провайдере. Для следующего запроса извлекаются до трёх значимых событий той же пары и ветки.

`POST /v1/memory/erase` принимает `branch_id`, `actor_sim_id`, `sim_id` и `mode` (`last` или `pair`). Возвращает число удалённых записей в `erased`. Сброс пары захватывает оба направления. Повтор удалённого идентификатора операции возвращает 409. При исчерпании бюджета новых автономных запросов сервер возвращает 429. Успешный повтор уже завершённой операции воспроизводит сохранённый результат.

`GET /health` показывает состояние процесса и источник `model`, `offline` или `fixture` в режиме разработки.

## Сцена и последствия реплики

`POST /v1/dialogue/scene` принимает `{"turns": [TurnRequest, TurnRequest]}` с двумя или тремя адресатами. У всех строк совпадают `actor_sim_id`, `scene_id`, ветка, реплика и стиль. ID адресатов и операций различаются. Шёпот и мысли остаются одиночными запросами. Ответ `{"replies": [TurnResponse, ...]}` упорядочен как запрос. Новые строки формируются одним вызовом Chat Completions и фиксируются атомарно. Повтор сохранённой сцены читает PostgreSQL без модели. При ошибке JSON допускается один исправляющий вызов. Суммарная стоимость в токенах зависит от количества собеседников и их досье.

Ответ может содержать целочисленные `friendship_delta` и `romance_delta` от −2 до 2. Игровой клиент повторно проверяет диапазон, контекст, расстояние и разрешение в настройках. Романтика меняется у взрослых симов с уже существующим положительным счётом романтики. Эмоция может добавить 45-минутный временный модификатор настроения. Операция запоминается локально перед применением, чтобы повтор ответа не применил эффекты ещё раз. «Отменить последний обмен» удаляет данные диалога в PostgreSQL. Изменения, применённые в игровом сохранении, этим действием не откатываются.

### Story notes

`POST /v1/story` accepts `branch_id`, `sim_id`, `mode` (`read` or `write`). For writes, `notes` contains `speech_traits` (240 characters), `background` (800) and `world_notes` (1000). Both modes return the same notes object. Send an empty string to clear a field. `use_story: true` on a scoped dialogue request includes the recipient notes and world notes as structured story data.

`POST /v1/memory/entries` accepts the memory scope, a literal substring `query` and optional `offset`. The optional `view: "moments"` restricts entries to confirmed visits and sorts by receipt time. The default `view: "all"` returns the existing journal sorted by turn creation. Each page contains up to six entries with operation IDs, `occurred_at`, and `has_more`. Both participant directions are visible. `POST /v1/memory/erase` also accepts `mode: "entry"` with `operation_id`. Erasure removes the exchange and associated memory, and retains a content-free replay tombstone.

`POST /v1/dialogue/action-receipt` accepts `branch_id`, `actor_sim_id`, `sim_id`, `operation_id`, `action` and `outcome`. The action must match the stored in-person turn. Supported outcomes are `queued` and `rejected`. An identical retry returns the saved outcome. A mismatched scope, action or outcome returns HTTP 409. Entries expose `action`, `action_outcome` and `promise_kind` when applicable. `queued` records acceptance into the native queue. Confirmation of a completed animation is outside this contract.

### Promises

A scoped turn with `allow_plans: true` and an integer `game_minute` accepts an optional validated plan. Its fields are `kind` (`visit` or `phone_message`), `with_role: "player"`, `in_minutes` (5–1440), and `subject` (1–160 characters). The server binds both participants to the turn. A private aside or autonomous turn cannot schedule a promise.

`POST /v1/promises/due` takes `branch_id`, `actor_sim_id`, and `game_minute`. It claims one due promise at a time. `POST /v1/promises/receipt` takes that scope, `operation_id` and `result` (`message_shown`, `visit_unavailable` or `sim_unavailable`). A claim with no receipt expires after 15 game minutes. An unclaimed promise expires after 180 game minutes past due. An unsupported visit remains unfulfilled.

### In-game phone chat

A dialogue turn with `channel: "phone"` requires a branch and two distinct Sims. It stores a regular pair exchange with scripted world effects disabled. An autonomous phone turn stores only the reply as an incoming chat message. `POST /v1/phone/thread` takes the memory scope and returns the latest 12 messages in chronological order as `{outgoing, body}`, including delivered phone promises and visit follow-up messages.

The native phone requests `display_receipt: true` and receives a `seen_cursor` for the latest activity. After rendering that activity it posts the same pair scope and cursor to `POST /v1/phone/seen`. The server compares the cursor to the latest activity before writing the read marker.

If both attempts produce invalid dialogue, or the process has used its provider call budget, the dialogue endpoint returns its local fixture with `source: "fixture"` in developer mode. Player mode, HTTP failures, and transport failures use an error response.

### Invitations

`POST /v1/invitations` accepts an authenticated pair and operation ID, `kind: "visit" | "date"`, `when: "now" | "later" | "unspecified"`, `place: "home" | "current_lot"`, the game minute, and a bounded snapshot of eligibility, age, work, relationship and mood. A visit uses `home`. A later request can supply `delay_minutes` up to one Sim week. Its default is 60 Sim minutes. The result contains `accepted`, `reply`, and `due_minute`. A busy Sim can return `offered_minute` with a null `due_minute` until the player sends a new invitation. The game can independently reject the action at delivery.

An `arrived` receipt can include `visit_sms_limit` from 0 to 12. A recent friendship snapshot, the pair's read marker, a two-minute cooldown, and a rolling hourly cap determine whether the receipt is worded as an incoming thank-you SMS. The recorded outcome remains `arrived`, and no provider call is made.

The scheduler reports `arrived` only after seeing the guest on the home lot. `date_queued` records `handed_off`, meaning the game accepted the native interaction. The venue and subsequent outcome belong to the game's date flow. An unsupported or rejected native action records `visit_unavailable` or `date_unavailable` and adds a follow-up message to the thread.

Player-mode dialogue returns HTTP 424 when no model is configured. Tests and local mock replies require `TOWNWHISPER_DEV=1`. Invalid model output or exhausted provider budget returns a model error in player mode.
