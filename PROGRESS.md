# Играбельный прототип Townwhisper

Ветка `feature/playable-prototype`. Целевая игра — The Sims 4 1.129.39.1030 DX11.

| Этап | Состояние | Где искать |
|---|---|---|
| A | Реализовано, нужен игровой прогон | `ui/scaleform/HudConversation.as` |
| B | Реализовано, нужен игровой прогон | `mod/phase0_dialogue.py` |
| C | Контракт и провайдер готовы | `townwhisper_provider.py`, `server.py` |
| D | Досье, память и удаление реализованы | `mod/phase0_context.py`, `townwhisper_memory.py` |
| E | Триггер и почасовой бюджет реализованы | `mod/townwhisper_director.py` |
| F | Переключатели реализованы | `mod/townwhisper_settings.py` |

Предыдущий игровой журнал подтвердил приём поля ввода и вызов `BindDisplayObject`. Координаты и видимость облачка проверяются в игровом кадре.
