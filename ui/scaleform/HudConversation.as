package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.FocusEvent;
    import flash.events.KeyboardEvent;
    import flash.events.TimerEvent;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.ui.Keyboard;
    import flash.utils.Timer;
    import flash.utils.setTimeout;
    import olympus.io.CommunicationManager;

    public final class HudConversation
    {
        private static const INK:uint = TownwhisperTheme.INK;
        private static const GOLD:uint = TownwhisperTheme.GOLD;
        private static const WIDTH:int = 416;
        private static const HEIGHT:int = 208;
        private static const EMOTIONS:Object = TownwhisperTheme.EMOTIONS;
        private static var viewport:Stage;
        private static var frames:HudFrames;
        private static var readyTimer:Timer;
        private static var composer:Sprite;
        private static var input:TextField;
        private static var capturedInput:TextField;
        private static var session:String;
        private static var styleIndex:int;
        private static var threadMode:Boolean;
        private static var panelHeight:int = HEIGHT;
        private static var styleButton:Sprite;
        private static const STYLES:Array = ["normal", "whisper", "shout", "thought"];
        private static const STYLE_LABELS:Array = ["Обычно", "Шёпот", "Крик", "Мысль"];
        private static var anchor:Sprite;
        private static var card:Sprite;
        private static var fade:Timer;
        private static var expires:Timer;
        private static var pending:Array = [];
        private static var body:Shape;
        private static var lines:Array;
        private static var revealTimer:Timer;
        private static var revealLine:int;
        private static var revealColumn:int;
        private static var bubbleHeight:int;
        private static var emotionIcon:Shape;
        private static var typing:Shape;
        private static var typingTicks:int;

        public static function Enable(stage:Stage):void
        {
            if (!stage) return;
            if (!viewport)
            {
                frames = new HudFrames("TownwhisperHudDialogue", show, clear);
                for each (var eventName:String in ["GameStateChanged", "UiPhoneRing"])
                    CommunicationManager.AddMessageListenerByName(eventName, clear, "SimInfoTray");
                CommunicationManager.AddMessageListenerByName("SimActivated", onSimActivated, "SimInfoTray");
            }
            viewport = stage;
            HudPhoneContacts.enable(stage);
            TownwhisperPhoneScreen.bindHotkey(stage);
            announce();
            if (!readyTimer)
            {
                readyTimer = new Timer(1500, 4);
                readyTimer.addEventListener(TimerEvent.TIMER, announce);
                readyTimer.start();
            }
        }

        private static function announce(event:TimerEvent = null):void
        {
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-dialogue-ready");
        }

        private static function onSimActivated(ignored:Object):void { clear(); announce(); }

        private static function show(fields:Array):void
        {
            if (fields[0] == "hub_state" && fields.length == 3 &&
                (fields[1] == "memory" || fields[1] == "messages"))
            {
                return;
            }
            if (fields[0] == "compose" && (fields.length == 3 || fields.length == 5) && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                compose(fields[1], fields[2], fields[3] || "", fields[4] || "normal");
                return;
            }
            if (fields[0] == "thread" && fields.length >= 6 && fields.length <= 14 &&
                fields.length % 2 == 0 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                thread(fields);
                return;
            }
            if (fields[0] == "confirm_erase" && fields.length == 4 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                confirmation(fields);
                return;
            }
            if (fields[0] == "memory" && fields.length == 3)
            {
                profile(fields[1], fields[2], "hud-memory-received");
                return;
            }
            if (fields[0] == "status" && fields.length >= 5 && fields.length <= 25)
            {
                status(fields);
                return;
            }
            if (fields[0] == "settings" && fields.length >= 4 && fields.length % 2 == 0 &&
                /^[0-9a-f]{32}$/.test(fields[1]))
            {
                options(fields);
                return;
            }
            if (fields[0] == "profile" && fields.length == 3)
            {
                profile(fields[1], fields[2]);
                return;
            }
            if (fields[0] == "speech" && (fields.length == 5 || fields.length == 6) &&
                /^[1-9][0-9]{0,19}$/.test(fields[1]))
            {
                if (pending.length >= 6) throw new Error("Speech queue full");
                pending.push(fields);
                if (!anchor) nextSpeech();
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-speech-queued");
                return;
            }
            throw new Error("Invalid dialogue frame");
        }

        private static function compose(key:String, speaker:String, invitation:String, style:String):void
        {
            closeComposer();
            session = key;
            composer = new Sprite();
            composer.mouseEnabled = true;
            viewport.addChild(composer);
            TownwhisperTheme.panel(composer, WIDTH, HEIGHT);
            lettering(composer, invitation == "visit" ? "В гости" : invitation == "date" ? "Свидание" : "Разговор с", 20, 19, 1.3, GOLD);
            lettering(composer, speaker.substr(0, 31), 20, 39, 1.85, INK);
            button(composer, 364, 16, 32, "X", cancel);
            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 20;
            input.y = 70;
            input.width = 376;
            input.height = 76;
            input.background = true;
            input.backgroundColor = TownwhisperTheme.FIELD;
            TownwhisperTheme.formatText(input, 17, INK);
            input.maxChars = 1000;
            input.multiline = true;
            input.wordWrap = true;
            bindInput();
            composer.addChild(input);
            styleIndex = Math.max(0, STYLES.indexOf(style));
            styleButton = button(composer, 20, 158, 114, STYLE_LABELS[styleIndex], changeStyle);
            lettering(composer, invitation == "" ? "До 500" : "Через час?", 145, 169, 1.05, GOLD);
            button(composer, 243, 158, 153, "Отправить", send);
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            focusInput();
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-composer-received");
        }

        private static function thread(fields:Array):void
        {
            closeComposer();
            session = fields[1];
            threadMode = true;
            panelHeight = 386;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            lettering(composer, fields[2].substr(0, 32), 20, 23, 1.62, INK);
            button(composer, 364, 13, 32, "X", cancel);

            var messageHeight:int = Math.min(222, Math.floor(193 / Math.max(1, (fields.length - 6) / 2)));
            for (var i:int = 6; i < fields.length; i += 2)
            {
                var outgoing:Boolean = fields[i] == "1";
                var x:int = outgoing ? 105 : 20;
                var y:int = 91 + (i - 6) / 2 * messageHeight;
                composer.graphics.beginFill(outgoing ? 0x335F60 : 0x25495F);
                composer.graphics.drawRoundRect(x, y, 291, messageHeight - 5, 18);
                composer.graphics.endFill();
                var message:TextField = new TextField();
                message.x = x + 9;
                message.y = y + 5;
                message.width = 272;
                message.height = messageHeight - 12;
                message.multiline = message.wordWrap = message.mouseWheelEnabled = true;
                TownwhisperTheme.formatText(message, 14, INK);
                message.text = fields[i + 1];
                composer.addChild(message);
            }
            if (fields.length == 6) lettering(composer, "Сообщений пока нет", 22, 103, 1.4, GOLD);
            var threadKey:String = session;
            button(composer, 20, 52, 94, "Профиль", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + threadKey + "x" + "profile");
            });
            button(composer, 123, 52, 94, "Память", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + threadKey + "x" + "memory");
            });
            if (fields[5] == "1") button(composer, 230, 52, 166, "Выбрать место", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + threadKey + "xdateplace");
            });
            if (fields[3] == "1") button(composer, 20, 340, 86, "Раньше", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + threadKey + "x" + "older");
            });
            if (fields[4] == "1") button(composer, 115, 340, 86, "Позже", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + threadKey + "x" + "newer");
            });

            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 20;
            input.y = 288;
            input.width = 376;
            input.height = 45;
            input.background = true;
            input.backgroundColor = TownwhisperTheme.FIELD;
            TownwhisperTheme.formatText(input, 17, INK);
            input.maxChars = 1000;
            input.multiline = input.wordWrap = true;
            bindInput();
            composer.addChild(input);
            button(composer, 243, 340, 153, "Отправить", send);
            presentPage("hud-thread-received", focusInput);
        }

        private static function changeStyle():void
        {
            styleIndex = (styleIndex + 1) % STYLES.length;
            styleButton.removeChildAt(0);
            var title:String = STYLE_LABELS[styleIndex];
            lettering(styleButton, title, (114 - title.length * 9) / 2, 11, 1.5, INK);
        }

        private static const OPTION_LABELS:Object = {
            bubbles:"Облачки", autonomy:"Автономные разговоры", actions:"Действия симов",
            weighted_outcomes:"Вес разговора", story_notes:"Заметки личности и мира",
            memory_panel:"Панель памяти", promises:"Исполнение обещаний", invitations:"Приглашения",
            phone_messages:"Переписка по телефону", phone_initiative:"Первое сообщение от сима",
            contextual_autonomy:"Контекстная автономия", autonomy_limit:"Запросов за час",
            reply_language:"Язык ответов", replace_stock_communication:"Заменить штатную связь", ordinary_socials:"Реплики штатных действий"
        };

        private static function confirmation(fields:Array):void
        {
            closeComposer();
            panelHeight = 178;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText(fields[2], 20, 20, 376, 30, 20);
            panelText("Память пары · " + fields[3], 20, 59, 376, 30, 16);
            button(composer, 20, 116, 150, "Отмена", closeComposer);
            button(composer, 244, 116, 152, "Удалить", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "erase-" + fields[1]);
                closeComposer();
            });
            presentPage("hud-confirm-received");
        }

        private static function status(fields:Array):void
        {
            closeComposer();
            panelHeight = 414;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText("Состояние Townwhisper", 20, 17, 332, 30, 20);
            button(composer, 364, 13, 32, "X", closeComposer);
            panelText("Сборка " + fields[1] + " · Игра " + fields[2], 20, 52, 376, 25, 14);
            panelText("Сервер: " + fields[3], 20, 78, 376, 24, 15);
            panelText("Модель: " + fields[4], 20, 102, 376, 24, 14);
            var events:TextField = panelText(fields.slice(5).join("\n"), 20, 139, 376, 254, 13);
            events.mouseWheelEnabled = true;
            events.selectable = true;
            presentPage("hud-status-received");
        }

        private static function options(fields:Array, page:int = 0):void
        {
            closeComposer();
            panelHeight = 378;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText("Настройки Townwhisper", 20, 20, 336, 31, 20);
            button(composer, 364, 13, 32, "X", closeComposer);
            var start:int = 2 + page * 12;
            for (var i:int = start; i < Math.min(start + 12, fields.length); i += 2)
                option(fields, i, 57 + (i - start) * 21);
            if (page > 0) button(composer, 20, 327, 105, "Назад", function():void { options(fields, page - 1); });
            if (start + 12 < fields.length)
                button(composer, 291, 327, 105, "Далее", function():void { options(fields, page + 1); });
            panelText((page + 1) + " / " + Math.ceil((fields.length - 2) / 12), 187, 332, 80, 28, 15);
            presentPage(page == 0 ? "hud-options-received" : "");
        }

        private static function option(fields:Array, index:int, y:Number):void
        {
            var key:String = fields[index];
            panelText(OPTION_LABELS[key] || key, 20, y + 4, 250, 30, 15);
            if (key == "ordinary_socials")
            {
                panelText("Недоступно", 280, y + 4, 115, 30, 15);
                return;
            }
            var item:Sprite = TownwhisperTheme.button(composer, 278, y, 118, 33, function():void {
                var previous:String = fields[index + 1];
                var next:String = key == "autonomy_limit" ? String((int(previous) + 1) % 13) :
                    key == "reply_language" ? (previous == "auto" ? "ru" : previous == "ru" ? "en" : "auto") :
                    previous == "1" ? "0" : "1";
                fields[index + 1] = next;
                value.text = optionLabel(key, next);
                CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, next);
            });
            var value:TextField = panelText(optionLabel(key, fields[index + 1]), 12, 4, 104, 28, 15, item);
        }

        private static function optionLabel(key:String, value:String):String
        {
            if (key == "reply_language") return value == "ru" ? "Русский" : value == "en" ? "English" : "Авто";
            if (key == "autonomy_limit") return value;
            return value == "1" ? "Включено" : "Выключено";
        }

        private static function profile(name:String, summary:String, ack:String = "hud-profile-received"):void
        {
            closeComposer();
            panelHeight = 284;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText(name, 20, 20, 336, 32, 20);
            button(composer, 364, 13, 32, "X", closeComposer);
            panelText(summary, 20, 60, 376, 204, 16).mouseWheelEnabled = true;
            presentPage(ack);
        }

        private static function presentPage(ack:String, shown:Function = null):void
        {
            TownwhisperPhoneScreen.present(composer, function():void {
                if (shown != null) shown();
                if (ack != "") CommunicationManager.PostServerCommand("townwhisper.speech_status", ack);
            });
        }

        private static function panelText(text:String, x:Number, y:Number, width:Number, height:Number,
                                          size:Number, owner:Sprite = null):TextField
        {
            var field:TextField = new TextField();
            field.x = x; field.y = y; field.width = width; field.height = height;
            field.multiline = field.wordWrap = height > 40;
            TownwhisperTheme.formatText(field, size, INK);
            field.text = text;
            field.mouseEnabled = field.multiline;
            (owner || composer).addChild(field);
            return field;
        }

        private static function positionComposer(event:Event = null):void
        {
            if (!composer) return;
            var scale:Number = Math.min(1, viewport.stageWidth * .22 / WIDTH, viewport.stageHeight * .30 / panelHeight);
            composer.scaleX = composer.scaleY = scale;
            var reserve:Number = TownwhisperPhoneScreen.isOpen() ? viewport.stageWidth * .22 + 12 : 0;
            composer.x = viewport.stageWidth - WIDTH * scale - 18 - reserve;
            composer.y = viewport.stageHeight - panelHeight * scale - 66;
        }

        private static function bindInput():void
        {
            input.addEventListener(FocusEvent.FOCUS_IN, onFocus);
            input.addEventListener(FocusEvent.FOCUS_OUT, onBlur);
            input.addEventListener(Event.REMOVED_FROM_STAGE, onBlur);
            input.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            input.addEventListener(KeyboardEvent.KEY_UP, consumeKey);
        }

        private static function focusInput():void
        {
            if (!input || !input.stage) return;
            viewport.focus = input;
            if (viewport.focus == input) onFocus();
        }

        private static function onFocus(event:FocusEvent = null):void
        {
            if (input && capturedInput != input)
            {
                capturedInput = input;
                CommunicationManager.CallGameService("SetTextFieldInput", true);
                var focused:TextField = capturedInput;
                setTimeout(function():void {
                    if (capturedInput == focused && viewport.focus == focused)
                        CommunicationManager.CallGameService("SetTextFieldInput", true);
                }, 0);
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-input-locked");
            }
        }

        private static function onBlur(event:Event = null):void
        {
            if (!capturedInput || (event && event.currentTarget != capturedInput)) return;
            capturedInput = null;
            setTimeout(function():void {
                var field:TextField = viewport.focus as TextField;
                if (!capturedInput && (!field || field.type != TextFieldType.INPUT))
                    CommunicationManager.CallGameService("SetTextFieldInput", false);
            }, 0);
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-input-released");
        }

        private static function consumeKey(event:KeyboardEvent):void { event.stopImmediatePropagation(); }

        private static function onKey(event:KeyboardEvent):void
        {
            consumeKey(event);
            if (event.keyCode == Keyboard.ESCAPE)
            {
                event.preventDefault();
                cancel();
            }
            else if (event.keyCode == Keyboard.ENTER && !event.shiftKey)
            {
                event.preventDefault();
                send();
            }
        }

        public static function closeFromHub():void { cancel(); }

        private static function cancel():void
        {
            if (session) CommunicationManager.PostServerCommand(
                threadMode ? "townwhisper.phone_compose" : "townwhisper.compose", "s" + session + "xcancel");
            closeComposer();
        }

        private static function closeComposer():void
        {
            if (!composer) return;
            if (input)
            {
                onBlur();
                if (viewport.focus == input) viewport.focus = null;
                input.removeEventListener(FocusEvent.FOCUS_IN, onFocus);
                input.removeEventListener(FocusEvent.FOCUS_OUT, onBlur);
                input.removeEventListener(Event.REMOVED_FROM_STAGE, onBlur);
                input.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
                input.removeEventListener(KeyboardEvent.KEY_UP, consumeKey);
            }
            viewport.removeEventListener(Event.RESIZE, positionComposer);
            TownwhisperPhoneScreen.discard(composer);
            if (composer.parent) composer.parent.removeChild(composer);
            composer = null;
            styleButton = null;
            input = null;
            session = null;
            threadMode = false;
            panelHeight = HEIGHT;
        }

        private static function send():void
        {
            if (!input || input.text.replace(/\s/g, "").length == 0) return;
            var text:String = input.text;
            if (text.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, ".").length > 500)
            {
                input.textColor = TownwhisperTheme.ERROR;
                return;
            }
            var key:String = session;
            var style:String = STYLES[styleIndex];
            var phone:Boolean = threadMode;
            var command:String = phone ? "townwhisper.phone_compose" : "townwhisper.compose";
            var count:int = 0;
            if (phone) input.text = "";
            else closeComposer();
            for (var i:int = 0; i < text.length; i += 24)
            {
                var part:String = "";
                for (var j:int = i; j < Math.min(i + 24, text.length); j++)
                    part += ("000" + text.charCodeAt(j).toString(16)).substr(-4);
                CommunicationManager.PostServerCommand(command, "s" + key + "x" + String(count++) + "x" + part);
            }
            CommunicationManager.PostServerCommand(command, "s" + key + "xsendx" + count + (phone ? "" : ("x" + style)));
        }

        private static function nextSpeech():void
        {
            if (!pending.length) return;
            var fields:Array = pending.shift();
            speech(fields[1], fields[2], fields[3], fields[4], fields.length == 6 ? fields[5] : "normal");
        }

        private static function speech(objectId:String, speaker:String, text:String, emotion:String, style:String):void
        {
            if (!EMOTIONS.hasOwnProperty(emotion)) emotion = "neutral";
            var palette:Array = EMOTIONS[emotion];
            lines = SpeechLettering.wrap(text, 33);
            revealLine = revealColumn = 0;
            var height:int = 51 + lines.length * 15;
            bubbleHeight = height;
            anchor = new Sprite();
            anchor.mouseEnabled = anchor.mouseChildren = false;
            card = new Sprite();
            card.x = -175;
            card.y = -height - 13;
            card.graphics.lineStyle(1, palette[0], .85);
            card.graphics.beginFill(palette[1], style == "whisper" ? .88 : 1);
            card.graphics.drawRoundRect(0, 0, 350, height, style == "shout" ? 9 : style == "thought" ? 48 : 30);
            card.graphics.endFill();
            var tail:Shape = new Shape();
            tail.graphics.beginFill(palette[1]);
            if (style == "thought")
            {
                tail.graphics.drawCircle(175, height + 3, 5);
                tail.graphics.drawCircle(175, height + 13, 3);
            }
            else
            {
                tail.graphics.moveTo(163, height - 2);
                tail.graphics.lineTo(style == "shout" ? 183 : 175, height + 12);
                tail.graphics.lineTo(187, height - 2);
                tail.graphics.lineTo(163, height - 2);
            }
            tail.graphics.endFill();
            card.addChild(tail);
            var face:Shape = new Shape();
            face.graphics.lineStyle(2, palette[0]);
            face.graphics.drawCircle(23, 23, 10);
            drawMood(face, emotion);
            card.addChild(face);
            emotionIcon = face;
            lettering(card, speaker.substr(0, 28), 41, 16, 1.65, palette[0]);
            body = new Shape();
            card.addChild(body);
            typing = new Shape();
            for (var dot:int = 0; dot < 3; dot++)
            {
                typing.graphics.beginFill(palette[0], .45 + .18 * dot);
                typing.graphics.drawCircle(22 + dot * 9, 49, 2.5);
                typing.graphics.endFill();
            }
            card.addChild(typing);
            typingTicks = 0;
            card.filters = [new DropShadowFilter(3, 90, 0x251A2C, .43, 12, 12)];
            card.alpha = 0;
            anchor.addChild(card);
            viewport.addChild(anchor);
            CommunicationManager.CallGameService("BindDisplayObject", {
                displayObject:anchor, objectId:objectId, attachPoint:"BALLOON",
                worldOffset:{x:0,y:0,z:0}, viewOffset:{x:0,y:.13,z:0}, screenOffset:{x:0,y:0,z:-.1},
                isOccludedByWorld:false, isScaledByCamera:false, minScale:0, maxVisibleScale:10,
                lockVisibility:false, lockToScreenEdge:false, lockToScreenEdgeScale:{x:1,y:1,z:1,w:1},
                adjustScreenPositionForMargin:true
            });
            fade = new Timer(30, 6);
            fade.addEventListener(TimerEvent.TIMER, reveal);
            fade.start();
            revealTimer = new Timer(25);
            revealTimer.addEventListener(TimerEvent.TIMER, typeNext);
            revealTimer.start();
            expires = new Timer(Math.min(26000, Math.max(9500, 5000 + text.length * 65)), 1);
            expires.addEventListener(TimerEvent.TIMER_COMPLETE, beginExit);
            expires.start();
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-speech-bound");
        }

        private static function drawMood(face:Shape, emotion:String):void
        {
            var g:* = face.graphics;
            g.moveTo(19, 21); g.lineTo(emotion == "anger" ? 21 : 20, emotion == "anger" ? 23 : 21);
            g.moveTo(26, 21); g.lineTo(27, emotion == "embarrassment" ? 23 : 21);
            if (emotion == "surprise" || emotion == "fear")
                g.drawEllipse(21, 25, 4, emotion == "fear" ? 3 : 5);
            else
            {
                g.moveTo(19, 26);
                g.curveTo(23, emotion == "sadness" || emotion == "anger" ? 21 :
                              emotion == "neutral" || emotion == "boredom" ? 26 : 32, 27, 26);
            }
            if (emotion == "sadness") { g.moveTo(19, 23); g.lineTo(18, 25); }
            if (emotion == "flirt") { g.moveTo(25, 22); g.lineTo(28, 20); }
            if (emotion == "boredom") { g.moveTo(18, 19); g.lineTo(21, 19); }
            if (emotion == "embarrassment") { g.moveTo(17, 25); g.lineTo(18, 24); }
        }

        private static function reveal(event:TimerEvent):void
        {
            var progress:Number = fade.currentCount / 6;
            card.alpha = 1 - (1 - progress) * (1 - progress);
            var pulse:Number = progress < .58 ? .8 + .35 * progress / .58 : 1.15 - .15 * (progress - .58) / .42;
            emotionIcon.scaleX = emotionIcon.scaleY = pulse;
            emotionIcon.x = 23 * (1 - pulse);
            emotionIcon.y = 23 * (1 - pulse);
            card.scaleX = card.scaleY = .92 + .08 * progress;
            card.x = -175 * card.scaleX;
            card.y = -bubbleHeight * card.scaleY - 13;
        }

        private static function typeNext(event:TimerEvent):void
        {
            if (typing)
            {
                typingTicks++;
                if (typingTicks < 9) return;
                card.removeChild(typing);
                typing = null;
            }
            var remaining:int = 2;
            while (remaining > 0 && revealLine < lines.length)
            {
                var line:String = lines[revealLine];
                var count:int = Math.min(remaining, line.length - revealColumn);
                if (count > 0)
                    SpeechLettering.draw(body.graphics, line.substr(revealColumn, count),
                                          18 + revealColumn * 8.88, 42 + revealLine * 15, 1.48, 0x272132);
                remaining -= count;
                revealColumn += count;
                if (revealColumn >= line.length) { revealLine++; revealColumn = 0; }
            }
            if (revealLine >= lines.length) revealTimer.stop();
        }

        private static function beginExit(event:TimerEvent):void
        {
            fade.removeEventListener(TimerEvent.TIMER, reveal);
            fade = new Timer(35, 6);
            fade.addEventListener(TimerEvent.TIMER, fadeOut);
            fade.start();
        }

        private static function fadeOut(event:TimerEvent):void
        {
            card.alpha = 1 - fade.currentCount / 6;
            if (fade.currentCount == 6) { dismissSpeech(); nextSpeech(); }
        }

        private static function dismissSpeech(event:TimerEvent = null):void
        {
            if (!anchor) return;
            if (fade) { fade.stop(); fade.removeEventListener(TimerEvent.TIMER, reveal); fade.removeEventListener(TimerEvent.TIMER, fadeOut); fade = null; }
            if (expires) { expires.stop(); expires.removeEventListener(TimerEvent.TIMER_COMPLETE, beginExit); expires = null; }
            if (revealTimer) { revealTimer.stop(); revealTimer.removeEventListener(TimerEvent.TIMER, typeNext); revealTimer = null; }
            CommunicationManager.CallGameService("UnbindDisplayObject", {displayObject:anchor});
            if (anchor.parent) anchor.parent.removeChild(anchor);
            anchor = card = null;
            emotionIcon = typing = null;
        }

        private static function clear(ignored:Object = null):void { pending.length = 0; closeComposer(); dismissSpeech(); }

        private static function lettering(owner:Sprite, text:String, x:Number, y:Number, size:Number, color:uint):void
        {
            var layer:Shape = new Shape();
            SpeechLettering.draw(layer.graphics, text, x, y, size, color);
            owner.addChild(layer);
        }

        private static function button(owner:Sprite, x:Number, y:Number, width:Number, title:String, click:Function):Sprite
        {
            var item:Sprite = TownwhisperTheme.button(owner, x, y, width, 36, click);
            lettering(item, title, Math.max(4, (width - title.length * 9) / 2), 11, 1.5, INK);
            return item;
        }
    }
}
