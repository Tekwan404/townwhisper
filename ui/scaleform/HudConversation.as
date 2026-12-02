package
{
    import flash.display.GradientType;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.events.TimerEvent;
    import flash.filters.DropShadowFilter;
    import flash.geom.Matrix;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.text.TextFormat;
    import flash.ui.Keyboard;
    import flash.utils.Timer;
    import olympus.io.CommunicationManager;

    public final class HudConversation
    {
        private static const INK:uint = 0xFBF4E9;
        private static const GOLD:uint = 0xEED095;
        private static const WIDTH:int = 416;
        private static const HEIGHT:int = 208;
        private static const EMOTIONS:Object = {
            joy:[0x9E5E36,0xF9DEC1], sadness:[0x47638A,0xDDEAF6], anger:[0x9D3A45,0xFFE0E5],
            flirt:[0xA13D70,0xFFE0ED], embarrassment:[0x974D48,0xFFDFD4], fear:[0x5F568D,0xE8E2FF],
            boredom:[0x50736C,0xE0F1E9], surprise:[0x925420,0xFFF0C8], neutral:[0x54635E,0xF6EFE0]
        };
        private static var viewport:Stage;
        private static var frames:HudFrames;
        private static var readyTimer:Timer;
        private static var composer:Sprite;
        private static var input:TextField;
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
            if (fields[0] == "compose" && fields.length == 3 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                compose(fields[1], fields[2]);
                return;
            }
            if (fields[0] == "thread" && fields.length >= 5 && fields.length <= 13 &&
                fields.length % 2 == 1 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                thread(fields);
                return;
            }
            if (fields[0] == "settings" && fields.length == 5 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                options(fields);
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

        private static function compose(key:String, speaker:String):void
        {
            closeComposer();
            session = key;
            composer = new Sprite();
            composer.mouseEnabled = true;
            viewport.addChild(composer);
            var gradient:Matrix = new Matrix();
            gradient.createGradientBox(WIDTH, HEIGHT, 1.15);
            composer.graphics.beginGradientFill(GradientType.LINEAR, [0x303856, 0x1B424C, 0x10232F],
                                                [1, 1, 1], [0, 132, 255], gradient);
            composer.graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 38);
            composer.graphics.endFill();
            composer.filters = [new DropShadowFilter(9, 90, 0x101626, .65, 20, 20)];
            lettering(composer, "Разговор с", 20, 19, 1.3, GOLD);
            lettering(composer, speaker.substr(0, 31), 20, 39, 1.85, INK);
            button(composer, 364, 16, 32, "X", cancel);
            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 20;
            input.y = 70;
            input.width = 376;
            input.height = 76;
            input.background = true;
            input.backgroundColor = 0x132A38;
            input.defaultTextFormat = new TextFormat("Arial", 17, INK, false);
            input.maxChars = 1000;
            input.multiline = true;
            input.wordWrap = true;
            input.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            composer.addChild(input);
            styleIndex = 0;
            styleButton = button(composer, 20, 158, 114, STYLE_LABELS[styleIndex], changeStyle);
            lettering(composer, "До 500", 149, 169, 1.2, GOLD);
            button(composer, 243, 158, 153, "Отправить", send);
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            viewport.focus = input;
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-composer-received");
        }

        private static function thread(fields:Array):void
        {
            closeComposer();
            session = fields[1];
            threadMode = true;
            panelHeight = 386;
            composer = new Sprite();
            viewport.addChild(composer);
            composer.graphics.beginFill(0x183444);
            composer.graphics.drawRoundRect(0, 0, WIDTH, panelHeight, 34);
            composer.graphics.endFill();
            composer.filters = [new DropShadowFilter(9, 90, 0x101626, .65, 20, 20)];
            lettering(composer, fields[2].substr(0, 32), 20, 23, 1.62, INK);
            button(composer, 364, 13, 32, "X", cancel);

            var messageHeight:int = Math.min(222, Math.floor(226 / Math.max(1, (fields.length - 5) / 2)));
            for (var i:int = 5; i < fields.length; i += 2)
            {
                var outgoing:Boolean = fields[i] == "1";
                var x:int = outgoing ? 105 : 20;
                var y:int = 58 + (i - 5) / 2 * messageHeight;
                composer.graphics.beginFill(outgoing ? 0x335F60 : 0x25495F);
                composer.graphics.drawRoundRect(x, y, 291, messageHeight - 5, 18);
                composer.graphics.endFill();
                var message:TextField = new TextField();
                message.x = x + 9;
                message.y = y + 5;
                message.width = 272;
                message.height = messageHeight - 12;
                message.multiline = message.wordWrap = message.mouseWheelEnabled = true;
                message.defaultTextFormat = new TextFormat("Arial", 14, INK);
                message.text = fields[i + 1];
                composer.addChild(message);
            }
            if (fields.length == 5) lettering(composer, "Сообщений пока нет", 22, 73, 1.4, GOLD);
            var threadKey:String = session;
            if (fields[3] == "1") button(composer, 20, 340, 86, "Раньше", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", threadKey, "older");
            });
            if (fields[4] == "1") button(composer, 115, 340, 86, "Позже", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", threadKey, "newer");
            });

            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 20;
            input.y = 288;
            input.width = 376;
            input.height = 45;
            input.background = true;
            input.backgroundColor = 0x122934;
            input.defaultTextFormat = new TextFormat("Arial", 17, INK);
            input.maxChars = 1000;
            input.multiline = input.wordWrap = true;
            input.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            composer.addChild(input);
            button(composer, 243, 340, 153, "Отправить", send);
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            viewport.focus = input;
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-thread-received");
        }

        private static function changeStyle():void
        {
            styleIndex = (styleIndex + 1) % STYLES.length;
            styleButton.removeChildAt(0);
            var title:String = STYLE_LABELS[styleIndex];
            lettering(styleButton, title, (114 - title.length * 9) / 2, 11, 1.5, INK);
        }

        private static function options(fields:Array):void
        {
            closeComposer();
            panelHeight = 246;
            composer = new Sprite();
            viewport.addChild(composer);
            composer.graphics.beginFill(0x213C50);
            composer.graphics.drawRoundRect(0, 0, WIDTH, panelHeight, 38);
            composer.graphics.endFill();
            composer.filters = [new DropShadowFilter(9, 90, 0x101626, .65, 20, 20)];
            lettering(composer, "Настройки Townwhisper", 20, 22, 1.82, INK);
            button(composer, 364, 13, 32, "X", closeComposer);
            option(fields[1], "bubbles", "Облачки", 68, fields[2] == "1");
            option(fields[1], "autonomy", "Автономные разговоры", 110, fields[3] == "1");
            option(fields[1], "actions", "Действия симов", 152, fields[4] == "1");
            button(composer, 279, 198, 117, "Ещё", function():void {
                closeComposer();
                CommunicationManager.PostServerCommand("townwhisper.advanced", fields[1]);
            });
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-options-received");
        }

        private static function option(key:String, preference:String, title:String, y:Number, enabled:Boolean):void
        {
            lettering(composer, title, 20, y + 11, 1.45, INK);
            var item:Sprite = button(composer, 309, y, 87, enabled ? "ВКЛ" : "ВЫКЛ", function():void {
                enabled = !enabled;
                item.removeChildAt(0);
                lettering(item, enabled ? "ВКЛ" : "ВЫКЛ", enabled ? 30 : 26, 11, 1.5, INK);
                CommunicationManager.PostServerCommand("townwhisper.setting", key, preference, enabled ? "1" : "0");
            });
        }

        private static function positionComposer(event:Event = null):void
        {
            var scale:Number = Math.max(.25, Math.min(1, (viewport.stageWidth - 36) / WIDTH,
                                                       (viewport.stageHeight - 90) / panelHeight));
            composer.scaleX = composer.scaleY = scale;
            composer.x = (viewport.stageWidth - WIDTH * scale) / 2;
            composer.y = Math.max(12, viewport.stageHeight - panelHeight * scale - 90);
        }

        private static function onKey(event:KeyboardEvent):void
        {
            if (event.keyCode == Keyboard.ESCAPE) { event.stopImmediatePropagation(); cancel(); }
            else if (event.keyCode == Keyboard.ENTER && !event.shiftKey)
            {
                event.stopImmediatePropagation();
                send();
            }
        }

        private static function cancel():void
        {
            if (session) CommunicationManager.PostServerCommand(
                threadMode ? "townwhisper.phone_compose" : "townwhisper.compose", session, "cancel", "0");
            closeComposer();
        }

        private static function closeComposer():void
        {
            if (!composer) return;
            if (input)
            {
                if (viewport.focus == input) viewport.focus = null;
                input.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
            }
            viewport.removeEventListener(Event.RESIZE, positionComposer);
            viewport.removeChild(composer);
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
                input.textColor = 0xFFA099;
                return;
            }
            var key:String = session;
            var style:String = STYLES[styleIndex];
            var phone:Boolean = threadMode;
            var command:String = phone ? "townwhisper.phone_compose" : "townwhisper.compose";
            var count:int = 0;
            closeComposer();
            for (var i:int = 0; i < text.length; i += 24)
            {
                var part:String = "";
                for (var j:int = i; j < Math.min(i + 24, text.length); j++)
                    part += ("000" + text.charCodeAt(j).toString(16)).substr(-4);
                CommunicationManager.PostServerCommand(command, key, String(count++), part);
            }
            if (phone) CommunicationManager.PostServerCommand(command, key, "send", String(count));
            else CommunicationManager.PostServerCommand(command, key, "send", String(count), style);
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
            lettering(card, speaker.substr(0, 28), 41, 16, 1.65, palette[0]);
            body = new Shape();
            card.addChild(body);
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
            card.alpha = progress;
            card.scaleX = card.scaleY = .92 + .08 * progress;
            card.x = -175 * card.scaleX;
            card.y = -bubbleHeight * card.scaleY - 13;
        }

        private static function typeNext(event:TimerEvent):void
        {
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
            var item:Sprite = new Sprite();
            item.x = x;
            item.y = y;
            item.buttonMode = true;
            item.mouseChildren = false;
            item.graphics.beginFill(0x3B635E);
            item.graphics.drawRoundRect(0, 0, width, 33, 12);
            item.graphics.endFill();
            lettering(item, title, (width - title.length * 9) / 2, 11, 1.5, INK);
            item.addEventListener(MouseEvent.CLICK, function(event:MouseEvent):void { click(); });
            owner.addChild(item);
            return item;
        }
    }
}
