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
