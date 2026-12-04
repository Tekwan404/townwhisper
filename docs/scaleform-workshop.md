# Эксперимент с облачками в GFx

`ui/scaleform/SpeechBubble.as` рисует форму, тень, подпись, текст и направленный хвост средствами ActionScript. `SpeechWorkshop.as` показывает две демонстрационные реплики с разными акцентами. Они остаются на экране в режиме жизни, чтобы медленная загрузка семьи не скрыла демонстрацию к моменту проверки. `externs` описывает базовый тип для компилятора. В игре этот тип предоставляет клиент.

## Сборка

Использован Apache Royale 0.9.12 с JRE 17. `playerglobal.swc` нужен как внешняя библиотека компилятора. Рабочий файл конфигурации содержит `<royale-config/>`. Для `mxmlc` используйте отдельную временную папку, где лежат только два основных файла ActionScript.

```text
java -jar compc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc -source-path=ui/scaleform/externs -include-classes=olympus.core.widget.WidgetBase -output=widget-externs.swc
java -jar mxmlc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc,widget-externs.swc -source-path=workshop-as -swf-version=15 -compress=false -output=SpeechWorkshop.swf workshop-as/SpeechWorkshop.as
python tools/build_widget_package.py "<игра>/Data/Client/UI.package" SpeechWorkshop.swf TownwhisperWorkshop.package
```

Последняя команда читает текущий реестр виджетов из установки и строит отдельный пакет в указанной папке. Тестовый пакет меняет реестр целиком, поэтому предназначен для локального чистого профиля. Установленный `UI.package` открывается на чтение. В репозитории хранятся оригинальные исходники Townwhisper и упаковщик.

## Игровая проверка

У игры `1.129.39.1030 DX11` предыдущий пакет отображался в списке установленных пользовательских материалов. В первом проходе после входа в семью облачко на экране не появилось. Клиент вызывает `Initialize` после загрузки отдельного виджета, пока видимость новых виджетов может зависеть от завершения загрузки состояния игры. В новой сборке убран таймер демонстрации, добавлено объявление локальной библиотеки шрифтов и снят флаг сетевого доступа SWF. Видимость новой сборки и загрузку класса предстоит проверить отдельно.

Из клиентских ресурсов удалось установить, что штатные облачка привязываются к кости `BALLOON` через `ObjectBoundElementManager`. Отдельное подключение этого механизма к Townwhisper ещё предстоит проверить. Критерий готовности эксперимента включает собственную графику в реальном игровом кадре, динамическую строку с кириллицей и привязку к симу при движении камеры. [Формат Scaleform GFx](https://simsedit.com/ui-mods/gfx/gfx-intro/)

### Диагностика ветки `townwhisper/gfx-dialogue`

- **Найдено.** `WidgetList.LoadFromXML` загружает `widgetlist.xml`. `LayoutManager.BeginWidgetLoad` запрашивает SWF по имени. `CommunicationManager.PostServerCommand` передаёт строковую команду серверной части игры. `NotificationsMain` подписан на `AddUiDialogNotification`. `ObjectBoundElementManager.BindElement` вызывает `BindDisplayObject` с идентификатором объекта и костью.
- **Предположение.** Зарегистрированный в локальном пакете виджет сможет загрузиться в режиме жизни и пройти обмен с Python. Флаг `initialized` подтверждает вызов `Initialize`, `roundtrip` подтверждает получение ответного события `SendUIMessage`. Для проверки запустить игру с тестовым пакетом и проверить `%LOCALAPPDATA%/Townwhisper/gfx-probe.trace` после загрузки семьи.
- **Проверено запуском на 1.129.39.1030.** Игра запускалась с установленным пакетом диагностики. Захват окна не дал кадра тестовой сцены, файл подтверждения не появился. Пользовательский скриншот подтвердил работу прежнего окна диалога и выявил пустое имя на стороне Python. Он не подтверждает загрузку собственного виджета. Возможность подключения GFx ещё открыта.

## Встроенный диалог Townwhisper

Текущая сборка использует `TownwhisperDialogue.as` и `SpeechLettering.as`. Виджет рисует собственную карточку, хвост, векторную эмоцию и кириллические буквы. Ответ, полученный в игровом потоке из фонового HTTP-запроса, передаётся виджету короткими сериями событий. При смене зоны передача отменяется. Если виджет ещё не подтвердил загрузку или собеседника нет на участке, реплика доставляется игровым уведомлением.

Для сборки поместите `TownwhisperDialogue.as`, `SpeechLettering.as`, `PhoneContacts.as` и `TownwhisperTheme.as` в отдельную папку `dialogue-as` и выполните команды из корня проекта с Apache Royale 0.9.12 и JRE 17.

```text
java -jar compc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc -source-path=ui/scaleform/externs -include-classes=olympus.core.widget.WidgetBase,olympus.io.CommunicationManager -output=dialogue-externs.swc
java -jar mxmlc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc,dialogue-externs.swc -source-path=dialogue-as -swf-version=15 -compress=false -output=TownwhisperDialogue.swf dialogue-as/TownwhisperDialogue.as
python tools/build_widget_package.py "<игра>/Data/Client/UI.package" TownwhisperDialogue.swf TownwhisperNativeUI.package --name TownwhisperDialogue
```

- **Найдено в 1.129.39.1030 DX11.** Клиент использует `BindDisplayObject` и `UnbindDisplayObject` в `ObjectBoundElementManager.as`, кость `BALLOON` в `ObjectBoundElementsMain.as` и `GameStateChanged` в `UIManager.as`. Со стороны игрового Python найдены `distributor.ops.SendUIMessage`, `Distributor.add_op_with_no_owner` и `Zone.on_teardown`.
- **Предположение.** Реестр из локального пакета подхватит игровой загрузчик, пользовательские события дойдут до виджета в порядке отправки, а клиент примет идентификатор сима для привязки. Заменяемый реестр может конфликтовать с другими UI-модами. После обновления игры соберите его снова из новой установки.
- **Проверено сборкой.** ActionScript 3 скомпилирован в SWF 15 и упакован в DBPF вместе с регистрацией для режима жизни. Автоматические тесты проверили UTF-8, ограничение размера сообщения, передачу 64-битного ID строкой и регистрацию кругового меню.
- **Проверено запуском.** Текущая сборка ожидает прогона на 1.129.39.1030 DX11. Видимость, перенос текста в кадре, привязка к симу, скрытие при смене зоны и плавность при передаче длинной реплики требуют проверки в игре.

В режиме жизни отправьте реплику через **Townwhisper → Разговор**. Для локального прогона запустите сервис с `TOWNWHISPER_DEV=1`. Проверьте перенос строки, читаемость на светлом и тёмном фоне, привязку при движении камеры и исчезновение при смене зоны. Затем откройте **«Поговорить · Townwhisper»** и отправьте свою реплику.

Файл `%LOCALAPPDATA%/Townwhisper/native-speech.trace` содержит только состояния. `ready` означает, что Python получил сигнал инициализации. `sent` означает, что игровые события переданы в Distributor. `received` означает, что виджет разобрал данные и вызвал привязку. Видимость и положение подтверждаются в игровом кадре.

Для проверки телефона откройте **Телефон → Общение → Контакты · Townwhisper**. Собственный экран виджета показывает по шесть знакомых и позволяет открыть ввод реплики. Щелчок по строке отправляет идентификатор сеанса и контакта через найденный `CommunicationManager.PostServerCommand`. Получение списка в GFx отмечается как `phone-received`. Если сеанс на стороне Python открыт до сигнала от GFx, в журнале появится `frame-widget-not-ready`, а игра откроет штатный список. Виджет повторяет удалённую команду инициализации в первые секунды, поскольку время доступности игрового канала при первичной загрузке виджета ещё предстоит проверить.

## Замена телефона в HUD

Отдельный локальный пакет `TownwhisperPhoneHUD.package` загружается по исходному ключу `SimInfoTray`. Упаковщик меняет байткод `PhonePanel.SetScreen` и добавляет новый экран. Остальные теги игрового ресурса копируются из установленного клиента без изменений. Исходный экран, методы игры и ресурсы EA не хранятся в репозитории. Пакет предназначен для локальной сборки и может конфликтовать с другими модами, заменяющими `SimInfoTray`.

- **Найдено в 1.129.39.1030 DX11.** `PhoneController.OnPhoneClick` запрашивает `interactions.phone_choices`. `SimInfoTrayMain` принимает `OpenPhoneMenu`, а `PhonePanel` строит категории и выполняет выбранное действие через `ExecutePhoneInteraction`. Штатная настройка тишины использует `GetPhoneSilence` и `ui.toggle_silence_phone`.
- **Проверено сборкой.** Итоговый GFx повторно декомпилирован. У `SetScreen` сохранены оба параметра, новый класс доступен в том же фильме, графические и служебные теги совпадают с локальным оригиналом. Проверка не требует сервера модели.
- **Проверено запуском на 1.129.39.1030 DX11.** Скриншот владельца подтверждает, что штатная кнопка открывает Townwhisper. В первой сборке левая часть корпуса выходила за границу кадра, а обводка иконок попадала на подписи. Исправленная сборка ограничивает габариты панели границами сцены и рисует подписи отдельным слоем. Для повторного прогона откройте телефон, измените размер окна или масштаб интерфейса, затем откройте раздел и вернитесь. Контакты и запуск штатного действия также требуют игрового прогона. Метки `hud-phone-ready` и `hud-phone-received` в журнале показывают этап доставки контактов.

Текущий экран рассчитан на Windows с мышью. Для управления геймпадом используется штатное представление. Входящие звонки отображаются через игровой контроллер. «Цвет» меняет тему Townwhisper на время игровой сессии, а стандартные настройки чехла и обоев в новой панели пока отсутствуют.

Сборка из корня проекта с Apache Royale 0.9.12, JRE 17 и JPEXS 26.6.0. Поместите `TownwhisperPhoneScreen.as`, `SpeechLettering.as`, `PhoneContacts.as`, `HudPhoneContacts.as`, `HudConversation.as`, `HudFrames.as`, `HudTownwhisper.as`, `TownwhisperTheme.as`, `PhoneIconAtlas.as` и папки `phone-icons` и `mx` во временную папку `phone-as`. Используйте ту же конфигурацию компилятора, что в сборке диалога.

Иконки сгенерированы через встроенный ImageGen как оригинальный атлас 3 × 3. Запрос описывал отдельные эмалевые пиктограммы в бирюзовых, латунных и коралловых тонах с прозрачным фоном, читаемые при размере 46 пикселей. Темы включают общение, дом, поездки, работу, развлечения, камеру, покупки, настройки и прочие разделы. Исходники для сборки в `ui/scaleform/phone-icons`. При сборке PNG переводятся в `DefineBitsLossless2` с сохранением альфа-канала. Упаковщик выдаёт иконкам отдельные идентификаторы и добавляет привязку к классам. [Теги SWF в Scaleform](https://help.autodesk.com/cloudhelp/ENU/Scaleform-Help/scaleform_help/flash_support/controltags.html)

```text
python -m tools.build_phone_override extract "<игра>/Data/Client/UI.package" SimInfoTray.gfx
java -jar ffdec.jar -swf2xml SimInfoTray.gfx SimInfoTray.xml
java -jar ffdec.jar -selectclass widgets.Gameplay.SimInfoHUD.SimInfoTray.PhonePanel -format script:pcode -export script phone-pcode SimInfoTray.gfx
python -m tools.build_phone_override hook SimInfoTray.xml phone-pcode/scripts/widgets/Gameplay/SimInfoHUD/SimInfoTray/PhonePanel.pcode SetScreen.pcode
java -jar ffdec.jar -replace SimInfoTray.gfx SimInfoTray-patched.gfx widgets.Gameplay.SimInfoHUD.SimInfoTray.PhonePanel SetScreen.pcode <индекс из предыдущей команды>
java -jar ffdec.jar -selectclass widgets.Gameplay.SimInfoHUD.SimInfoTray.SimInfoTrayMain -format script:pcode -export script phone-pcode SimInfoTray.gfx
python -m tools.build_phone_override hud-hook SimInfoTray.xml phone-pcode/scripts/widgets/Gameplay/SimInfoHUD/SimInfoTray/SimInfoTrayMain.pcode Initialize.pcode
java -jar ffdec.jar -replace SimInfoTray-patched.gfx SimInfoTray-hud.gfx widgets.Gameplay.SimInfoHUD.SimInfoTray.SimInfoTrayMain Initialize.pcode <индекс из предыдущей команды>
java -jar compc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc -source-path=ui/scaleform/externs -include-classes=widgets.Gameplay.SimInfoHUD.SimInfoTray.IPhoneScreen,gamedata.Gameplay.InteractionMenu.InteractionCategory,olympus.io.CommunicationManager -output=phone-externs.swc
java -jar mxmlc.jar -load-config=compiler.xml -external-library-path=playerglobal.swc,phone-externs.swc -source-path=phone-as -swf-version=15 -compress=false -output=TownwhisperPhoneScreen.swf phone-as/TownwhisperPhoneScreen.as
python -m tools.build_phone_override icon-args TownwhisperPhoneScreen.swf phone-as/phone-icons phone-icon-args.txt
java -jar ffdec.jar -replace TownwhisperPhoneScreen.swf TownwhisperPhoneScreen-linked.swf phone-icon-args.txt
python -m tools.build_phone_override pack SimInfoTray.gfx SimInfoTray-hud.gfx TownwhisperPhoneScreen-linked.swf TownwhisperPhoneHUD.package
```

### Личный разговор из кругового меню

- **Найдено в 1.129.39.1030 DX11.** Снимок игровых ресурсов содержит настройку `sim_Chat` (13998), основанную на `SocialSuperInteraction`. В игровых скриптах найдены `Sim.push_super_affordance`, `Sim.running_interactions_with_target_gen`, `SocialSuperInteraction.social_group` и `InteractionContext.SOURCE_SCRIPT`. Из HUD переиспользуются привязка `BALLOON` и передача команд через `PostServerCommand`.
- **Проверено сборкой.** В итоговом ресурсе `SimInfoTrayMain.Initialize` открывает игровые каналы Townwhisper. Ввод использует поле GFx и передаёт 16-битные символы короткими порциями. Контакты и реплики используют поля UTF-8. В журнале предыдущего игрового запуска видны `hud-phone-ready` и `rejected`. Причина отклонения внутри предыдущего декодера пока не установлена.
- **Предстоит проверить в игре.** В круговом меню выберите «Поговорить · Townwhisper» на симе в другой части участка, введите кириллицу и проверьте его приближение, сам разговор и облачко. Журнал отмечает `hud-dialogue-ready`, `hud-composer-received` и `hud-speech-bound`. Последняя метка подтверждает вызов привязки, её положение проверяется в кадре.

Запрос к модели начинается после входа собеседника в социальную группу рядом с активным симом. Снимок черт, настроения и отношений собирается в этот момент. Тон ответа влияет на оформление облачка. Текст модели используется для отображения. Если собеседник находится вне участка, контакты телефона продолжают доставлять его ответ уведомлением. Сближение и ответ проверяются в текущей зоне и для текущей пары.

### Обновление интерфейса 0.3.12

Домашний экран, входящие, контакты и переписка используют общий визуальный стиль. В чатах статус ожидания относится к запросу, а быстрые приглашения остаются над полем ввода. При обновлении той же страницы сохраняются черновик, выделение и позиция чтения выше нижнего края. Для новых веток включён короткий переход с прозрачностью. Закреплённое над симом облачко использует игровой шрифт и перенос по ширине, сохраняя маску эмоции, посимвольный вывод и разные формы реплик.


Домашний экран 0.3.18 использует `ui/scaleform/phone-icons/wallpaper.png`. Иллюстрация сделана встроенным ImageGen по запросу о ночном квартале у воды, с тёплыми окнами и тёмным полем слева для игровых часов. Сборочный PNG уменьшен до 592 × 196 и упакован как lossless-изображение вместе с иконками. Цифры времени и интерфейс рисует GFx поверх изображения.


В 0.3.20 к теме «Сумерки» добавлены «Тёплое утро» и «После дождя». Файлы `phone-icons/sunrise.png` и `phone-icons/rain.png` сделаны встроенным ImageGen по двум самостоятельным сюжетам. Это солнечный цветочный рынок с оранжереей и дождливый квартал с кинотеатром ар-деко. Слева в обеих иллюстрациях оставлена тёмная область для игровых часов. Сборочные изображения имеют размер 592 × 196. Каждая тема задаёт палитру экранов и управляет рамкой отдельно от размера телефона и оформления реплик.

В 0.3.21 шапка дневника использует `phone-icons/journal.png` размером 752 × 184. Иллюстрация открытого блокнота под лампой сделана встроенным ImageGen. Настройки и профиль используют шапки из выбранной темы. GFx получает отдельные поля профиля в `profile_v5`. Кадр `journal_detail` содержит данные записи из загруженной страницы в пределах лимита 2046 байт.

В 0.3.22 `PhoneBody` рисует корпус, боковые клавиши и иконки дока средствами ActionScript. `TownwhisperPhoneScreen` размещает приложения в единой области 360 × 568 внутри корпуса. Переход применяет прозрачность и сдвиг к экрану, а при открытии телефона анимируется корпус. Обновления той же переписки или результатов поиска обходятся без повторного перехода.
