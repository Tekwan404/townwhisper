package
{
    import flash.display.DisplayObject;
    import flash.display.Shape;
    import flash.display.Bitmap;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.FocusEvent;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.geom.Point;
    import flash.geom.Rectangle;
    import flash.events.TimerEvent;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.text.TextFormat;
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
        private static var threadFields:Array;
        private static var threadScroll:Number;
        private static var threadScrollMax:Number;
        private static var threadViews:Object = {};
        private static var threadViewOrder:Array = [];
        private static var phonePending:Boolean;
        private static var pendingText:String = "";
        private static var pendingStatus:String = "";
        private static var animatePending:Boolean;
        private static var phoneError:String = "";
        private static var dotsTimer:Timer;
        private static var draftTimer:Timer;
        private static var draftHint:TextField;
        private static var panelHeight:int = HEIGHT;
        private static var styleButton:Sprite;
        private static const STYLES:Array = ["normal", "whisper", "shout", "thought"];
        private static const STYLE_LABELS:Array = ["Обычно", "Шёпот", "Крик", "Мысль"];
        private static var anchor:Sprite;
        private static var card:Sprite;
        private static var steerBar:ConversationSteerBar;
        private static var thoughtBox:Sprite;
        private static var speechThought:String = "";
        private static var speechCommandLabel:String = "";
        private static var activeCanReply:Boolean = false;
        private static var activeContinuation:String = "";
        private static var holdPaused:Boolean;
        private static var holdRemainingMs:Number;
        private static var expiresStartedAt:Number;
        private static var fade:Timer;
        private static var expires:Timer;
        private static var pending:Array = [];
        private static const SPEECH_SIZES:Object = {
            compact:[260, 380], standard:[315, 432], wide:[385, 510], large:[445, 580]
        };
        private static var speechSize:Array = SPEECH_SIZES.standard;
        private static var bubbleWidth:int = 315;
        private static var bubbleMode:String = "auto";
        private static var bubbleSeconds:int = 12;
        private static var bubbleFont:Number = 1;
        private static var bubbleOpacity:Number = .96;
        private static var effectsMode:String = "full";
        private static var body:TextField;
        private static var appearanceKey:String = "";
        private static var appearanceDraft:Array;
        private static var appearanceSurface:Sprite;
        private static var appearancePending:Boolean;
        private static var speechTicket:String = "";
        private static var speechText:String;
        private static var revealTimer:Timer;
        private static var revealIndex:int;
        private static var bubbleHeight:int;
        private static var emotionIcon:Shape;
        private static var typing:Shape;
        private static var typingTicks:int;

        public static function Enable(stage:Stage, phoneButton:DisplayObject = null):void
        {
            if (!stage) return;
            if (phoneButton) TownwhisperPhoneScreen.bindLauncher(phoneButton);
            if (!viewport)
            {
                frames = new HudFrames("TownwhisperHudDialogue", show, clear);
                stage.addEventListener(Event.ACTIVATE, syncStudio);
                for each (var eventName:String in ["GameStateChanged", "UiPhoneRing"])
                    CommunicationManager.AddMessageListenerByName(eventName, clear, "SimInfoTray");
                CommunicationManager.AddMessageListenerByName("SimActivated", onSimActivated, "SimInfoTray");
            }
            viewport = stage;
            HudPhoneContacts.enable(stage);
            HudTownwhisper.enable(stage);
            TownwhisperPhoneScreen.bindHotkey(stage);
            announce();
            syncStudio();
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

        private static function syncStudio(event:Event = null):void
        {
            CommunicationManager.PostServerCommand("townwhisper.sync_ui");
        }

        private static function onSimActivated(ignored:Object):void { clear(); announce(); syncStudio(); }

        private static function show(fields:Array):void
        {
            if (TownwhisperInGamePanels.instance.handleFrame(fields[0], fields.slice(1))) return;
            if (fields[0] == "studio_ui" && (fields.length == 9 || fields.length == 10))
            {
                HudTownwhisper.configure(fields[1], fields[2]);
                applyAppearance(fields[2], TownwhisperTheme.phoneSize, TownwhisperTheme.bubbleStyle);
                if (SPEECH_SIZES.hasOwnProperty(fields[3])) speechSize = SPEECH_SIZES[fields[3]];
                bubbleMode = fields[4];
                bubbleSeconds = Math.max(3, Math.min(30, int(fields[5])));
                bubbleFont = Math.max(.85, Math.min(1.30, Number(fields[6]) / 100));
                bubbleOpacity = Math.max(.70, Math.min(1, Number(fields[7]) / 100));
                effectsMode = fields[8];
                return;
            }
            if (fields[0] == "appearance_state" && fields.length == 4)
            {
                applyAppearance(fields[1], fields[2], fields[3]);
                return;
            }
            if (fields[0] == "appearance_editor" && fields.length == 5 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                closeComposer();
                appearanceKey = fields[1];
                appearanceDraft = fields.slice(2);
                appearancePending = false;
                displayAppearance("");
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-appearance-received");
                return;
            }
            if (fields[0] == "appearance_result" && (fields.length == 6 || fields.length == 3))
            {
                if (fields[1] == appearanceKey && appearanceSurface == composer && TownwhisperPhoneScreen.isOpen())
                {
                    appearancePending = false;
                    if (fields[2] == "ok" && fields.length == 6)
                    {
                        appearanceDraft = fields.slice(3);
                        applyAppearance(fields[3], fields[4], fields[5]);
                        displayAppearance("Сохранено");
                    }
                    else displayAppearance("Не удалось сохранить");
                }
                return;
            }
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
            if (fields[0] == "thread_event" && fields.length == 4 && threadMode && fields[1] == session)
            {
                phoneError = fields[2] == "error" ? fields[3] : "";
                phonePending = fields[2] == "pending" || fields[2] == "delivered";
                pendingStatus = fields[2] == "delivered" ? "Доставлено" : "Отправлено";
                thread(threadFields, true);
                return;
            }
            if (fields[0] == "thread_draft" && fields.length == 3 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                if (threadMode && threadFields && threadFields[8] == fields[1] && input && !input.text)
                {
                    var savedView:Object = threadViews[fields[1]];
                    if (!savedView || !savedView.draft)
                    {
                        input.text = fields[2];
                        if (draftHint) draftHint.visible = !fields[2];
                    }
                }
                return;
            }
            if ((fields[0] == "thread_v4" && fields.length >= 20 && fields.length <= 50 &&
                (fields.length - 20) % 5 == 0 || fields[0] == "thread_v3" && fields.length >= 11 && fields.length <= 41 &&
                (fields.length - 11) % 5 == 0) && /^[0-9a-f]{32}$/.test(fields[1]) &&
                /^[0-9a-f]{32}$/.test(fields[8]))
            {
                thread(fields);
                return;
            }
            if (fields[0] == "confirm_erase" && fields.length == 4 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                confirmation(fields);
                return;
            }
            if (fields[0] == "memory" && (fields.length == 3 || fields.length == 4))
            {
                profile(fields[1], fields[2], "hud-memory-received", fields[3] || "");
                return;
            }
            if (fields[0] == "status" && fields.length == 3 ||
                fields[0] == "status_debug" && fields.length >= 5 && fields.length <= 25)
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
            if (fields[0] == "profile_v5" && fields.length >= 9 && fields.length <= 49 &&
                (fields.length - 9) % 5 == 0 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                contactProfile(fields);
                return;
            }
            if (fields[0] == "journal" && fields.length >= 7 && fields.length <= 31 &&
                (fields.length - 7) % 4 == 0 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                journal(fields);
                return;
            }
            if (fields[0] == "journal_detail" && fields.length == 8 && /^[0-9a-f]{32}$/.test(fields[1]))
            {
                journalDetail(fields);
                return;
            }
            if (fields[0] == "profile" && fields.length == 3)
            {
                profile(fields[1], fields[2]);
                return;
            }
            if (fields[0] == "speech_meta" && fields.length >= 3)
            {
                speechThought = String(fields[1] || "");
                speechCommandLabel = String(fields[2] || "");
                if (anchor) rebuildSteerBar();
                return;
            }
            if (fields[0] == "speech" && (fields.length == 5 || fields.length == 6 || fields.length == 8 || fields.length == 9 || fields.length == 10) &&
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
            MessengerVisuals.label(composer, invitation == "visit" ? "В гости" : invitation == "date" ?
                                   "Свидание" : "Разговор с", 20, 14, 280, 14, GOLD);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 20, 37, 334, 23), speaker);
            MessengerVisuals.chip(composer, 362, 16, 34, "×", cancel);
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
            if (invitation != "") MessengerVisuals.label(composer, "Через час?", 146, 166, 93, 13, GOLD);
            button(composer, 243, 158, 153, "Отправить", send);
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            focusInput();
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-composer-received");
        }

        private static function thread(fields:Array, keepState:Boolean = false):void
        {
            var sameThread:Boolean = threadMode && session == fields[1];
            var samePage:Boolean = sameThread && threadFields[4] == fields[4] && threadFields[5] == fields[5];
            var keepScroll:Boolean = samePage && threadScrollMax - threadScroll > 24;
            var wasSending:Boolean = sameThread && phonePending && pendingText != "";
            var saved:Object = threadViews[fields[8]];
            var draft:String = sameThread && input ? input.text : saved ? saved.draft : "";
            var savedScroll:Number = !sameThread && saved && saved.page == fields[5] ? saved.scroll : -1;
            var keepFocus:Boolean = sameThread && input && viewport.focus == input;
            var selectionStart:int = keepFocus ? input.selectionBeginIndex : draft.length;
            var selectionEnd:int = keepFocus ? input.selectionEndIndex : draft.length;
            closeComposer(sameThread);
            threadFields = fields;
            if (!keepState)
            {
                phonePending = fields[7] != "";
                pendingText = phonePending || fields[10] ?
                    (sameThread ? pendingText : saved ? saved.pending : "") : "";
                pendingStatus = fields[7] == "delivered" ? "Доставлено" : "Отправлено";
                phoneError = fields[10];
            }
            session = fields[1];
            threadMode = true;
            composer = new Sprite();
            MessengerVisuals.screen(composer);
            MessengerVisuals.divider(composer, 62);
            MessengerVisuals.divider(composer, 450);
            MessengerVisuals.chip(composer, 14, 17, 35, "<", function():void { sendThreadCommand("back"); closeComposer(); });
            MessengerVisuals.portrait(composer, fields[2], 58, 9, 48);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 111, 12, 108, 17), fields[3]);
            MessengerVisuals.label(composer, phonePending ?
                (pendingStatus == "Доставлено" ? "Загружаем ответ…" : "Ждём ответ…") : "Профиль",
                111, 36, 108, 12, MessengerVisuals.MUTED);
            var profileTarget:Sprite = new Sprite();
            profileTarget.buttonMode = true;
            profileTarget.graphics.beginFill(0xFFFFFF, 0);
            profileTarget.graphics.drawRect(57, 8, 162, 48);
            profileTarget.graphics.endFill();
            profileTarget.addEventListener(MouseEvent.CLICK, function(event:MouseEvent):void {
                sendThreadCommand("profile");
            });
            composer.addChild(profileTarget);
            var menu:Sprite = new Sprite();
            menu.visible = false;
            MessengerVisuals.chip(composer, 306, 17, 39, "···", function():void {
                menu.visible = !menu.visible;
            });

            var refresh:Sprite = MessengerVisuals.chip(composer, 220, 17, 81, "",
                function():void { sendThreadCommand("refresh"); });
            var refreshMark:Shape = new Shape();
            refreshMark.graphics.lineStyle(1.6, MessengerVisuals.INK);
            refreshMark.graphics.moveTo(26, 14);
            refreshMark.graphics.curveTo(24, 8, 18, 9);
            refreshMark.graphics.curveTo(11, 10, 13, 17);
            refreshMark.graphics.curveTo(16, 24, 23, 21);
            refreshMark.graphics.moveTo(20, 14);
            refreshMark.graphics.lineTo(26, 15);
            refreshMark.graphics.lineTo(27, 9);
            refresh.addChild(refreshMark);
            refreshMark.x = -4;
            MessengerVisuals.label(refresh, "Обновить", 23, 7, 57, 12);
            var scroller:Sprite = new Sprite();
            scroller.x = 13; scroller.y = 67;
            composer.addChild(scroller);
            var content:Sprite = new Sprite();
            scroller.addChild(content);
            var y:Number = 2;
            if (fields[4] == "1")
            {
                MessengerVisuals.chip(content, 104, y, 122, "Ранее ↑", function():void { sendThreadCommand("older"); });
                y += 38;
            }
            var stamp:String = "";
            for (var i:int = fields[0] == "thread_v4" ? 20 : 11; i < fields.length; i += 5)
            {
                if (fields[i+2] && stamp != fields[i+2])
                {
                    stamp = fields[i+2];
                    var stampLabel:TextField = MessengerVisuals.label(content, stamp, 65, y, 204, 12, MessengerVisuals.MUTED);
                    var stampFormat:TextFormat = stampLabel.defaultTextFormat;
                    stampFormat.align = "center";
                    stampLabel.setTextFormat(stampFormat);
                    y += 23;
                }
                var outgoing:Boolean = fields[i] == "1";
                var grouped:Boolean = i + 5 < fields.length && fields[i+5] == fields[i] &&
                                      fields[i+7] == fields[i+2] && !fields[i+4];
                var status:String = fields[i+3] == "read" ? "Прочитано" :
                    fields[i+3] == "delivered" ? "Доставлено" : "";
                if (fields[i+1])
                    y = addBubble(content, y, fields[i+1], outgoing, grouped ? "" : status,
                                  !keepState && wasSending && i + 5 == fields.length, grouped);
                if (fields[i+4]) y = addCard(content, y, fields[i+4], false);
            }
            if (fields[14] && fields[5] == "0" && fields[15] != "declined" && fields[15] != "needs_time")
                y = meetingCard(content, y, fields);
            if (fields[6] == "1" && fields[13] != "0") y = addCard(content, y, "Свидание · выберите место", true);
            if (fields[5] == "1")
            {
                MessengerVisuals.chip(content, 104, y, 122, "Позже ↓", function():void { sendThreadCommand("newer"); });
                y += 38;
            }
            if (pendingText) y = addBubble(content, y, pendingText, true, pendingStatus, animatePending);
            animatePending = false;
            if (phonePending && pendingStatus != "Доставлено") y = typingDots(content, y);
            if (phoneError)
            {
                var errorCard:Sprite = new Sprite();
                errorCard.x = 3; errorCard.y = y;
                content.addChild(errorCard);
                var reason:TextField = MessengerVisuals.label(errorCard, phoneError, 12, 8, 262, 15, MessengerVisuals.INK, true);
                MessengerVisuals.box(errorCard.graphics, 0, 0, 289, reason.height + 54, 25, MessengerVisuals.ERROR);
                MessengerVisuals.chip(errorCard, 12, reason.height + 14, 105, "Повторить", retryPhone);
                y += reason.height + 62;
            }
            if (y <= 3) MessengerVisuals.label(content, "Напишите первое сообщение", 50, 37, 278, 16, MessengerVisuals.MUTED);
            const viewHeight:int = 383;
            var maxScroll:Number = Math.max(0, y - viewHeight);
            threadScroll = keepScroll ? Math.min(threadScroll, maxScroll) :
                savedScroll >= 0 ? Math.min(savedScroll, maxScroll) : fields[5] == "1" ? 0 : maxScroll;
            threadScrollMax = maxScroll;
            scroller.scrollRect = new Rectangle(0, threadScroll, 334, viewHeight);
            scroller.addEventListener(MouseEvent.MOUSE_WHEEL, function(event:MouseEvent):void {
                event.stopPropagation();
                threadScroll = Math.max(0, Math.min(maxScroll, threadScroll - event.delta * 22));
                scroller.scrollRect = new Rectangle(0, threadScroll, 334, viewHeight);
                markDisplayed(fields);
            });

            if (fields[12] == "1" && !phonePending && int(fields[11]) >= 0)
            {
                MessengerVisuals.chip(composer, 14, 462, 136, "Позвать в гости", function():void { showPlan("visit"); });
                if (fields[13] == "1")
                    MessengerVisuals.chip(composer, 158, 462, 132, "На свидание", function():void { showPlan("date"); });
            }
            MessengerVisuals.box(composer.graphics, 14, 503, 283, 48, 23, MessengerVisuals.SURFACE);
            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 24; input.y = 508; input.width = 262; input.height = 37;
            input.multiline = input.wordWrap = true;
            input.maxChars = 1000;
            TownwhisperTheme.formatText(input, 16, MessengerVisuals.INK);
            input.text = draft;
            bindInput();
            composer.addChild(input);
            var hint:TextField = MessengerVisuals.label(composer, "Сообщение", 24, 516, 245, 15, MessengerVisuals.MUTED);
            draftHint = hint;
            hint.visible = !draft && !keepFocus;
            input.addEventListener(FocusEvent.FOCUS_IN, function(e:FocusEvent):void { hint.visible = false; });
            input.addEventListener(FocusEvent.FOCUS_OUT, function(e:FocusEvent):void {
                hint.visible = !TextField(e.currentTarget).text;
                saveDraftToDisk();
            });
            input.addEventListener(Event.CHANGE, onDraftChanged);
            var sendButton:Sprite = TownwhisperTheme.button(composer, 307, 503, 40, 48, send, true, MessengerVisuals.ACCENT);
            var arrow:Shape = new Shape();
            arrow.graphics.lineStyle(2.5, MessengerVisuals.INK, 1, true);
            arrow.graphics.moveTo(20, 33); arrow.graphics.lineTo(20, 13);
            arrow.graphics.moveTo(12, 21); arrow.graphics.lineTo(20, 13); arrow.graphics.lineTo(28, 21);
            sendButton.addChild(arrow);

            MessengerVisuals.box(menu.graphics, 183, 56, 158, 86, 20, MessengerVisuals.PANEL);
            MessengerVisuals.chip(menu, 192, 65, 138, "Профиль", function():void { sendThreadCommand("profile"); });
            MessengerVisuals.chip(menu, 192, 103, 138, "Память", function():void { sendThreadCommand("memory"); });
            composer.addChild(menu);
            TownwhisperPhoneScreen.present(composer, function():void {
                if (keepFocus)
                {
                    focusInput();
                    input.setSelection(selectionStart, selectionEnd);
                }
                if (!keepState)
                {
                    CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-thread-received");
                    markDisplayed(fields);
                }
            }, true, !sameThread);
        }

        private static function meetingCard(owner:Sprite, y:Number, fields:Array):Number
        {
            var state:String = fields[15];
            var decision:String = state == "countered" || state == "expired" || fields[16].indexOf("Предложено") == 0 ?
                "Сим предложил другое время" : "Сим согласился";
            y = addCard(owner, y, decision + (fields[16] ? "\n" + fields[16] : ""), false);
            if (state == "pending" || state == "claimed" || state == "fulfilled" ||
                state == "handed_off" || state == "unfulfilled")
                y = addCard(owner, y, "План создан", false);
            if (state == "claimed" && fields[17] != "1")
                y = addCard(owner, y, "Передаём встречу игре", false);
            if (fields[17] == "1") y = addCard(owner, y, "Игра приняла встречу", false);
            if (fields[18] == "1") y = addCard(owner, y, "Встреча началась", false);
            if (state == "cancelled") y = addCard(owner, y, "План отменён", false);
            if (state == "expired") y = addCard(owner, y, "Предложение истекло", false);
            if (state == "handed_off") y = addCard(owner, y, "Начало и итог ждут подтверждения игры", false);
            if (state == "fulfilled" || state == "unfulfilled")
                y = addCard(owner, y, "Итог · " + (fields[19] || "Встреча не подтверждена."), false);
            if (!phonePending && (state == "countered" || state == "pending"))
            {
                if (state == "countered")
                    MessengerVisuals.chip(owner, 12, y, 132, "Принять время", function():void {
                        sendThreadCommand("acceptplan");
                    });
                MessengerVisuals.chip(owner, 170, y, 149, "Отменить план", function():void {
                    sendThreadCommand("cancelplan");
                });
                y += 37;
            }
            return y;
        }

        private static function showPlan(kind:String):void
        {
            var parent:Sprite = composer;
            var sheet:Sprite = new Sprite();
            sheet.graphics.beginFill(0x000000, .24);
            sheet.graphics.drawRect(0, 0, MessengerVisuals.WIDTH, MessengerVisuals.HEIGHT);
            sheet.graphics.endFill();
            var day:int = 0;
            var hour:int = (int(threadFields[11]) / 60 + 1) % 24;
            var days:Array = ["Сейчас", "Сегодня", "Завтра"];
            var dayField:TextField;
            var hourField:TextField;
            var hint:TextField;
            var update:Function = function():void {
                dayField.text = days[day];
                hourField.text = day == 0 ? "Текущее время" : ("0" + hour).substr(-2) + ":00";
                hint.text = day == 1 && hour * 60 < int(threadFields[11]) ? "Этот час уже прошёл" : "";
            };
            MessengerVisuals.box(sheet.graphics, 9, 64, 342, 388, 24, MessengerVisuals.PANEL);
            MessengerVisuals.label(sheet, kind == "visit" ? "Позвать в гости" : "Позвать на свидание", 27, 85, 296, 22);
            MessengerVisuals.label(sheet, "День", 27, 137, 100, 15, MessengerVisuals.MUTED);
            dayField = MessengerVisuals.label(sheet, "", 107, 160, 146, 18);
            MessengerVisuals.chip(sheet, 28, 156, 49, "‹", function():void { day = (day + 2) % 3; update(); });
            MessengerVisuals.chip(sheet, 278, 156, 49, "›", function():void { day = (day + 1) % 3; update(); });
            MessengerVisuals.label(sheet, "Время", 27, 204, 100, 15, MessengerVisuals.MUTED);
            hourField = MessengerVisuals.label(sheet, "", 107, 228, 163, 18);
            MessengerVisuals.chip(sheet, 28, 223, 49, "−", function():void { if (day > 0) { hour = (hour + 23) % 24; update(); } });
            MessengerVisuals.chip(sheet, 278, 223, 49, "+", function():void { if (day > 0) { hour = (hour + 1) % 24; update(); } });
            MessengerVisuals.label(sheet, "Место", 27, 272, 100, 15, MessengerVisuals.MUTED);
            MessengerVisuals.label(sheet, kind == "visit" ? "У вас дома" : "Выбор места в игре", 27, 298, 296, 18);
            hint = MessengerVisuals.label(sheet, "", 27, 340, 296, 15, MessengerVisuals.MUTED);
            MessengerVisuals.chip(sheet, 27, 389, 104, "Назад", function():void { parent.removeChild(sheet); });
            MessengerVisuals.chip(sheet, 159, 389, 167, "Предложить", function():void {
                if (hint.text) return;
                parent.removeChild(sheet);
                sendThreadCommand("planx" + kind + "," + ["now", "today", "tomorrow"][day] + "," + hour);
            });
            if (viewport.focus == input) viewport.focus = null;
            parent.addChild(sheet);
            update();
        }

        private static function markDisplayed(fields:Array):void
        {
            if (fields[9] && threadScrollMax - threadScroll <= 3)
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + fields[1] + "xseenx" + fields[9]);
        }

        private static function retryPhone():void
        {
            if (phonePending) return;
            phoneError = "";
            phonePending = true;
            pendingStatus = "Отправлено";
            sendThreadCommand("retry");
            thread(threadFields, true);
        }

        private static function sendThreadCommand(action:String):void
        {
            CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + session + "x" + action);
        }

        private static function addBubble(owner:Sprite, y:Number, text:String, outgoing:Boolean, status:String,
                                          animate:Boolean = false, grouped:Boolean = false):Number
        {
            var bubble:Sprite = new Sprite();
            var width:Number = Math.max(87, Math.min(256, text.length * 7.7 + 37));
            bubble.x = outgoing ? 331 - width : 2;
            bubble.y = y;
            owner.addChild(bubble);
            var line:TextField = MessengerVisuals.label(bubble, text, 12, 6, width - 24, 16, MessengerVisuals.INK, true);
            var height:Number = Math.max(33, line.height + 15);
            var color:uint = outgoing ? MessengerVisuals.ACCENT : MessengerVisuals.SURFACE;
            MessengerVisuals.box(bubble.graphics, 0, 0, width, height, 24, color);
            if (!grouped)
                MessengerVisuals.box(bubble.graphics, outgoing ? width - 12 : 0, height - 12, 12, 12, 5, color);
            if (status)
            {
                MessengerVisuals.label(bubble, status, Math.max(6, width - 84), height + 1, 84, 11, MessengerVisuals.MUTED);
                height += 17;
            }
            if (animate) MessengerVisuals.animate(bubble);
            return y + height + (grouped ? 3 : 8);
        }

        private static function addCard(owner:Sprite, y:Number, value:String, choose:Boolean):Number
        {
            var card:Sprite = new Sprite();
            card.x = 3; card.y = y;
            owner.addChild(card);
            var split:int = value.indexOf(" · ");
            var title:String = split >= 0 ? value.slice(0, split) : value;
            var detail:String = split >= 0 ? value.slice(split + 3) : "";
            MessengerVisuals.label(card, title, 43, 8, 217, 16, MessengerVisuals.AMBER);
            var detailLine:TextField = MessengerVisuals.label(card, detail, 43, 31, 218, 14, MessengerVisuals.INK, true);
            var bottom:Number = detail ? 38 + detailLine.height : 36;
            var height:Number = bottom + (choose ? 40 : 4);
            MessengerVisuals.box(card.graphics, 0, 0, 275, height, 23, 0x323A42);
            card.graphics.lineStyle(1.5, MessengerVisuals.AMBER);
            card.graphics.drawRoundRect(14, 14, 19, 17, 4);
            card.graphics.moveTo(14, 20); card.graphics.lineTo(33, 20);
            card.graphics.moveTo(19, 12); card.graphics.lineTo(19, 17);
            card.graphics.moveTo(28, 12); card.graphics.lineTo(28, 17);
            card.graphics.lineStyle();
            if (choose) MessengerVisuals.chip(card, 43, bottom, 154, "Выбрать место", function():void {
                sendThreadCommand("dateplace");
            });
            return y + height + 8;
        }

        private static function typingDots(owner:Sprite, y:Number):Number
        {
            var item:Sprite = new Sprite();
            item.x = 3; item.y = y;
            owner.addChild(item);
            MessengerVisuals.box(item.graphics, 0, 0, 60, 32, 24, MessengerVisuals.SURFACE);
            var dots:Array = [];
            for (var i:int = 0; i < 3; i++)
            {
                var dot:Shape = new Shape();
                dot.graphics.beginFill(MessengerVisuals.MUTED);
                dot.graphics.drawCircle(17 + 13 * i, 16, 3.5);
                dot.graphics.endFill();
                item.addChild(dot);
                dots.push(dot);
            }
            dotsTimer = new Timer(180);
            dotsTimer.addEventListener(TimerEvent.TIMER, function(event:TimerEvent):void {
                for (var j:int = 0; j < dots.length; j++)
                    dots[j].alpha = j == dotsTimer.currentCount % 3 ? 1 : .40;
            });
            item.addEventListener(Event.REMOVED_FROM_STAGE, function(event:Event):void {
                if (dotsTimer) dotsTimer.stop();
            });
            dotsTimer.start();
            return y + 39;
        }

        private static function changeStyle():void
        {
            styleIndex = (styleIndex + 1) % STYLES.length;
            TextField(styleButton.getChildAt(0)).text = STYLE_LABELS[styleIndex];
        }

        private static const OPTION_GROUPS:Array = [
            [
                ["phone_messages", "Переписка", "Разговоры по СМС в телефоне"],
                ["messenger_replaces_stock", "Открывать Townwhisper", "Вместо штатного окна общения"],
                ["phone_initiative", "Входящие от симов", "Симы могут писать первыми"],
                ["invitations", "Приглашения", "Поездки, визиты и встречи"]
            ],
            [
                ["bubbles", "Облачка", "Реплики над говорящими симами"],
                ["reply_language", "Язык ответов", "Меняется при каждом нажатии"],
                ["actions", "Действия симов", "Жесты и игровые реакции"],
                ["weighted_outcomes", "Вес разговора", "Учитывать контекст отношений"],
                ["ordinary_socials", "Штатные действия", "Реплики в обычных действиях"]
            ],
            [
                ["autonomy", "Свободные разговоры", "Симы могут заговорить первыми"],
                ["contextual_autonomy", "Поводы для разговора", "Учитывать происходящее в игре"],
                ["autonomy_limit", "Инициатив в час", "Частота входящих реплик"],
                ["memory_panel", "Память пары", "Дневник у собеседника"],
                ["promises", "Договорённости", "Исполнение игровых обещаний"],
                ["story_notes", "Заметки о мире", "Личные заметки и события мира"]
            ]
        ];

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
            var diagnostics:Boolean = fields[0] == "status_debug";
            panelHeight = diagnostics ? 460 : 240;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText("Связь с сервером", 20, 20, 332, 36, 24);
            button(composer, 364, 13, 32, "×", closeComposer);
            panelText(fields[1], 20, 81, 376, 28, 19);
            panelText(fields[2], 20, 117, 376, 27, 16);
            if (diagnostics)
            {
                panelText("Сборка " + fields[3] + " · Игра " + fields[4], 20, 151, 376, 25, 14);
                var events:TextField = panelText(fields.slice(5).join("\n"), 20, 184, 376, 214, 13);
                events.mouseWheelEnabled = true;
                events.selectable = true;
            }
            button(composer, 20, diagnostics ? 406 : 174, 178, "Проверить снова", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });
            presentPage("hud-status-received");
        }

        private static function applyAppearance(theme:String, size:String, bubbleStyle:String):void
        {
            TownwhisperTheme.themeId = theme;
            TownwhisperTheme.phoneSize = size;
            TownwhisperTheme.bubbleStyle = bubbleStyle;
            TownwhisperPhoneScreen.refreshAppearance();
        }

        private static function displayAppearance(status:String):void
        {
            closeComposer(true);
            panelHeight = 544;
            composer = new Sprite();
            appearanceSurface = composer;
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText("Оформление", 20, 18, 304, 31, 23);
            button(composer, 364, 13, 32, "×", closeAppearance);

            var themes:Array = [["dusk", "Сумерки"], ["sunrise", "Тёплое утро"], ["rain", "После дождя"]];
            for (var index:int = 0; index < themes.length; index++)
                appearanceThemeCard(themes[index][0], themes[index][1], 20 + 127 * index);

            var look:Object = TownwhisperTheme.forTheme(appearanceDraft[0]);
            MessengerVisuals.box(composer.graphics, 20, 158, 376, 122, 18, 0x111B22);
            var previewWidth:int = Math.min(364, Math.round(318 * TownwhisperTheme.sizeRatio(appearanceDraft[1])));
            var previewX:Number = (WIDTH - previewWidth) / 2;
            MessengerVisuals.box(composer.graphics, previewX, 167, previewWidth, 104, 13, look.shell);
            var art:Bitmap = PhoneIconAtlas.wallpaper(appearanceDraft[0]);
            art.x = previewX + 5; art.y = 172;
            art.width = previewWidth - 10; art.height = 94;
            composer.addChild(art);
            var frame:Shape = new Shape();
            frame.graphics.lineStyle(1.4, look.edge);
            frame.graphics.drawRoundRect(previewX, 167, previewWidth, 104, 13);
            composer.addChild(frame);
            MessengerVisuals.label(composer, "18:45", previewX + 20, 184, 110, 31);
            MessengerVisuals.label(composer, "Предпросмотр телефона", previewX + 20, 222, 196, 13);

            panelText("Размер телефона", 21, 292, 342, 25, 16);
            appearanceChoices(1, [["compact", "Компактный"], ["standard", "Обычный"], ["large", "Крупный"]], 320);
            panelText("Реплики в игре", 21, 364, 342, 25, 16);
            appearanceChoices(2, [["paper", "Светлые"], ["night", "Ночные"], ["contrast", "Контраст"]], 392);
            var colors:Array = TownwhisperTheme.speechPalette(appearanceDraft[2], "joy", false);
            var sample:Shape = new Shape();
            sample.graphics.lineStyle(appearanceDraft[2] == "contrast" ? 2 : 1, colors[3]);
            MessengerVisuals.box(sample.graphics, 20, 435, 375, 39, 13, colors[1]);
            composer.addChild(sample);
            MessengerVisuals.label(composer, "Увидимся вечером?", 32, 443, 331, 16, colors[2]);

            panelText(status, 21, 497, 232, 24, 13);
            if (!appearancePending)
                MessengerVisuals.chip(composer, 249, 490, 146, "Применить", saveAppearance);
            presentPage("", null, true);
        }

        private static function appearanceThemeCard(id:String, title:String, x:int):void
        {
            var selected:Boolean = appearanceDraft[0] == id;
            var look:Object = TownwhisperTheme.forTheme(id);
            var card:Sprite = TownwhisperTheme.button(composer, x, 66, 121, 76, function():void {
                selectAppearance(0, id);
            }, selected, look.surface);
            var art:Bitmap = PhoneIconAtlas.wallpaper(id);
            art.x = 5; art.y = 5;
            art.width = 111; art.height = 40;
            card.addChild(art);
            MessengerVisuals.label(card, title, 8, 48, 108, 13);
        }

        private static function appearanceChoices(field:int, values:Array, y:int):void
        {
            for (var index:int = 0; index < values.length; index++)
                appearanceChoice(field, values[index][0], values[index][1], 20 + 127 * index, y);
        }

        private static function appearanceChoice(field:int, id:String, title:String, x:int, y:int):void
        {
            var selected:Boolean = appearanceDraft[field] == id;
            var control:Sprite = TownwhisperTheme.button(composer, x, y, 121, 32, function():void {
                selectAppearance(field, id);
            }, selected, selected ? TownwhisperTheme.palette.accent : TownwhisperTheme.SURFACE);
            MessengerVisuals.label(control, title, 9, 6, 106, 13);
        }

        private static function selectAppearance(field:int, value:String):void
        {
            if (appearancePending || appearanceDraft[field] == value) return;
            appearanceDraft[field] = value;
            displayAppearance("Предпросмотр");
        }

        private static function saveAppearance():void
        {
            if (appearancePending) return;
            appearancePending = true;
            CommunicationManager.PostServerCommand("townwhisper.appearance", appearanceKey + "xapplyx" + appearanceDraft.join("x"));
            displayAppearance("Сохраняем…");
        }

        private static function closeAppearance():void
        {
            CommunicationManager.PostServerCommand("townwhisper.appearance", appearanceKey + "xclose");
            appearanceKey = "";
            appearanceSurface = null;
            closeComposer();
        }

        private static function options(fields:Array, tab:int = 0, acknowledge:Boolean = true):void
        {
            closeComposer(!acknowledge);
            panelHeight = 560;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelBanner(PhoneIconAtlas.wallpaper(TownwhisperTheme.themeId), 100, .48);
            panelText("Настройки", 28, 27, 214, 39, 28);
            MessengerVisuals.label(composer, "Townwhisper", 29, 66, 144, 15, GOLD);
            button(composer, 356, 22, 38, "×", closeComposer);
            MessengerVisuals.chip(composer, 244, 68, 150, "Оформление", function():void {
                CommunicationManager.PostServerCommand("townwhisper.appearance", "open");
            });
            panelTab(20, 128, 120, "Телефон", tab == 0, function():void { options(fields, 0, false); });
            panelTab(148, 128, 120, "Разговор", tab == 1, function():void { options(fields, 1, false); });
            panelTab(276, 128, 120, "Мир", tab == 2, function():void { options(fields, 2, false); });
            var group:Array = OPTION_GROUPS[tab];
            for (var row:int = 0; row < group.length; row++)
            {
                var index:int = fields.indexOf(group[row][0], 2);
                if (index >= 2) option(fields, index, group[row], 175 + row * 60, tab);
            }
            presentPage(acknowledge ? "hud-options-received" : "", null, true, acknowledge);
        }

        private static function option(fields:Array, index:int, copy:Array, y:Number, tab:int):void
        {
            var key:String = fields[index];
            var previous:String = fields[index + 1];
            MessengerVisuals.box(composer.graphics, 20, y, 376, 53, 14, TownwhisperTheme.SURFACE);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 31, y + 5, 226, 16), copy[1]);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 31, y + 29, 229, 13,
                                                       TownwhisperTheme.MUTED), copy[2]);
            if (key == "ordinary_socials")
            {
                MessengerVisuals.label(composer, "Недоступно", 273, y + 16, 110, 14, TownwhisperTheme.MUTED);
                return;
            }
            var scalar:Boolean = key == "autonomy_limit" || key == "reply_language";
            var enabled:Boolean = !scalar && previous == "1";
            var item:Sprite = TownwhisperTheme.button(composer, 268, y + 9, 117, 34, function():void {
                var next:String = key == "autonomy_limit" ? String((int(previous) + 1) % 13) :
                    key == "reply_language" ? (previous == "auto" ? "ru" : previous == "ru" ? "en" : "auto") :
                    previous == "1" ? "0" : "1";
                fields[index + 1] = next;
                CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, next);
                options(fields, tab, false);
            }, enabled, enabled ? TownwhisperTheme.palette.accent : TownwhisperTheme.FIELD);
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 9, 6, scalar ? 97 : 89, 14),
                                 optionLabel(key, previous));
            if (!scalar)
            {
                var light:Shape = new Shape();
                light.graphics.beginFill(enabled ? GOLD : TownwhisperTheme.EDGE);
                light.graphics.drawCircle(101, 17, 4);
                light.graphics.endFill();
                item.addChild(light);
            }
        }

        private static function optionLabel(key:String, value:String):String
        {
            if (key == "reply_language") return value == "ru" ? "Русский" : value == "en" ? "English" : "Авто";
            if (key == "autonomy_limit") return value;
            return value == "1" ? "Включено" : "Выключено";
        }

        private static function contactProfile(fields:Array, showRelationships:Boolean = false,
                                               acknowledge:Boolean = true):void
        {
            closeComposer(!acknowledge);
            var key:String = fields[1];
            panelHeight = 560;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelBanner(PhoneIconAtlas.wallpaper(TownwhisperTheme.themeId), 100, .58);
            var portraitRing:Shape = new Shape();
            MessengerVisuals.box(portraitRing.graphics, 26, 22, 78, 78, 78, GOLD);
            composer.addChild(portraitRing);
            MessengerVisuals.portrait(composer, fields[2], 29, 25, 72);
            MessengerVisuals.label(composer, "Профиль сима", 116, 22, 222, 14, GOLD);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 116, 44, 233, 24), fields[3]);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 116, 78, 248, 15), fields[4]);
            button(composer, 356, 22, 38, "×", function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xclose");
                closeComposer();
            });
            panelTab(20, 119, 88, "О симе", !showRelationships, function():void { contactProfile(fields, false, false); });
            panelTab(116, 119, 88, "Связи", showRelationships, function():void { contactProfile(fields, true, false); });
            panelTab(212, 119, 88, "Память", false, function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xmemory");
            });
            panelTab(308, 119, 88, "История", false, function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xhistory");
            });
            if (showRelationships)
            {
                if (fields.length == 9) profileFact("Связи", "У сима пока нет выраженных отношений.", 162);
                for (var index:int = 9; index < fields.length; index += 5)
                    relationshipRow(key, fields[index], fields[index + 1], Number(fields[index + 2]),
                                    Number(fields[index + 3]), fields[index + 4], 156 + (index - 9) / 5 * 49);
            }
            else
            {
                profileFact("Ваши отношения", fields[5], 165);
                profileFact("Настроение", fields[6], 246);
                profileFact("Работа", fields[7], 327);
                profileFact("Черты характера", fields[8], 408);
                button(composer, 20, 505, 184, "Написать", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xsms");
                });
                button(composer, 212, 505, 184, "Моменты", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xmoments");
                });
            }
            presentPage(acknowledge ? "hud-profile-received" : "", null, true);
        }

        private static function panelBanner(art:Bitmap, height:Number, shade:Number):void
        {
            var banner:Sprite = new Sprite();
            banner.x = 20;
            banner.y = 14;
            var scale:Number = Math.max(376 / art.width, height / art.height);
            art.scaleX = art.scaleY = scale;
            art.x = (376 - art.width) / 2;
            art.y = (height - art.height) / 2;
            banner.addChild(art);
            var overlay:Shape = new Shape();
            overlay.graphics.beginFill(0x101A1D, shade);
            overlay.graphics.drawRect(0, 0, 376, height);
            overlay.graphics.endFill();
            banner.addChild(overlay);
            banner.scrollRect = new Rectangle(0, 0, 376, height);
            banner.mouseEnabled = banner.mouseChildren = false;
            composer.addChild(banner);
        }

        private static function panelTab(x:Number, y:Number, width:Number, title:String,
                                         selected:Boolean, select:Function):void
        {
            var item:Sprite = TownwhisperTheme.button(composer, x, y, width, 32, select, selected,
                selected ? TownwhisperTheme.palette.accent : TownwhisperTheme.FIELD);
            MessengerVisuals.label(item, title, 9, 5, width - 16, 14, selected ? GOLD : INK);
        }

        private static function profileFact(title:String, value:String, y:Number):void
        {
            MessengerVisuals.box(composer.graphics, 20, y, 376, 73, 16, TownwhisperTheme.SURFACE);
            MessengerVisuals.label(composer, title, 31, y + 7, 344, 14, GOLD);
            var content:TextField = panelText(value || "Нет сведений", 31, y + 27, 354, 43, 16);
            content.selectable = false;
            content.mouseWheelEnabled = true;
        }

        private static function relationshipRow(key:String, sim:String, name:String, friendship:Number, romance:Number,
                                                role:String, y:Number):void
        {
            var row:Sprite = TownwhisperTheme.button(composer, 20, y, 376, 46, function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xrel-" + sim);
            }, false, TownwhisperTheme.SURFACE);
            MessengerVisuals.portrait(row, sim, 7, 5, 36);
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 51, 4, role ? 187 : 278, 15), name);
            if (role)
            {
                var tag:Shape = new Shape();
                MessengerVisuals.box(tag.graphics, 242, 4, 99, 18, 8, TownwhisperTheme.FIELD);
                row.addChild(tag);
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 249, 5, 85, 11, TownwhisperTheme.GOLD), role);
            }
            MessengerVisuals.label(row, "›", 351, 9, 20, 19, TownwhisperTheme.GOLD);
            relationshipMeter(row, 51, "Дружба", friendship, 0x7FC8AA);
            relationshipMeter(row, 200, "Романтика", romance, 0xE2A6B1);
        }

        private static function relationshipMeter(row:Sprite, x:Number, name:String, value:Number, tint:uint):void
        {
            var width:Number = 41;
            MessengerVisuals.label(row, name, x, 24, 67, 11, TownwhisperTheme.MUTED);
            var track:Shape = new Shape();
            MessengerVisuals.box(track.graphics, x + 65, 29, width, 5, 3, TownwhisperTheme.FIELD);
            var extent:Number = Math.min(1, Math.abs(value) / 100) * width;
            if (extent > 0) MessengerVisuals.box(track.graphics, x + 65, 29, extent, 5, 3,
                                                value < 0 ? 0xE6A27D : tint);
            row.addChild(track);
            MessengerVisuals.label(row, (value > 0 ? "+" : "") + value, x + 110, 24, 31, 11);
        }

        private static function journal(fields:Array):void
        {
            var key:String = fields[1];
            var mode:String = fields[3];
            var moments:Boolean = mode == "moments";
            journalBanner(key, fields[2], "Дневник");
            var title:String = moments ? "Подтверждённые события" : mode == "history" ? "Разговоры и СМС" : "Память пары";
            var status:TextField = MessengerVisuals.label(composer, title, 21, 143, 375, 15, GOLD);
            var navigate:Function = function(action:String):void {
                if (action == mode) return;
                status.text = "Открываем…";
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", key + "x" + action);
            };
            panelTab(20, 106, 88, "Память", mode == "memory", function():void { navigate("memory"); });
            panelTab(116, 106, 88, "История", mode == "history", function():void { navigate("history"); });
            panelTab(212, 106, 88, "Моменты", moments, function():void { navigate("moments"); });
            if (fields[6] == "1")
                panelTab(308, 106, 88, "Профиль", false, function():void { navigate("profile"); });
            if (fields.length == 7)
                profileFact(title, moments ? "Подтверждённых событий пока нет." : "Записей пока нет.", 176);
            else
                MessengerVisuals.box(composer.graphics, 25, 187, 2, (fields.length - 11) / 4 * 56, 2, TownwhisperTheme.EDGE);
            for (var i:int = 7; i < fields.length; i += 4)
            {
                journalRow(fields.slice(i, i + 4), (i - 7) / 4, mode + "-" + fields[4], navigate);
            }
            if (Number(fields[4]) > 1)
                panelTab(20, 515, 108, "‹  Новее", false, function():void { navigate("newer"); });
            MessengerVisuals.label(composer, "Страница " + fields[4], 158, 521, 134, 14, TownwhisperTheme.MUTED);
            if (fields[5] == "1")
                panelTab(288, 515, 108, "Раньше  ›", false, function():void { navigate("older"); });
            presentPage("hud-memory-received", null, true);
        }

        private static function journalBanner(key:String, name:String, title:String):void
        {
            closeComposer();
            panelHeight = 560;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelBanner(PhoneIconAtlas.journalArt(), 84, .25);
            MessengerVisuals.label(composer, title, 30, 24, 320, 24);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 30, 57, 259, 16, GOLD), name);
            button(composer, 350, 24, 38, "×", function():void {
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", key + "xclose");
                closeComposer();
            });
        }

        private static function journalRow(fields:Array, index:int, page:String, navigate:Function):void
        {
            var y:Number = 172 + index * 56;
            MessengerVisuals.box(composer.graphics, 21, y + 15, 10, 10, 10, GOLD);
            var row:Sprite = TownwhisperTheme.button(composer, 40, y, 356, 50, function():void {
                navigate("row-" + page + "-" + index);
            }, false, TownwhisperTheme.SURFACE);
            var caption:String = fields[0] + (fields[1] ? "  ·  " + fields[1] : "");
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 12, 4, 310, 12, GOLD), caption);
            var exchange:Boolean = Boolean(fields[2] && fields[3]);
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 12, exchange ? 17 : 23, 310, 14), fields[2] || fields[3]);
            if (exchange)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 12, 32, 310, 12, TownwhisperTheme.MUTED), fields[3]);
            MessengerVisuals.label(row, "›", 330, 11, 18, 21, GOLD);
        }

        private static function journalDetail(fields:Array):void
        {
            journalBanner(fields[1], fields[2], "Запись дневника");
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 22, 117, 372, 15, GOLD), fields[3]);
            var window:Sprite = new Sprite();
            window.x = 20;
            window.y = 145;
            window.scrollRect = new Rectangle(0, 0, 376, 356);
            composer.addChild(window);
            MessengerVisuals.box(window.graphics, 0, 0, 376, 356, 14, TownwhisperTheme.FIELD);
            var article:Sprite = new Sprite();
            window.addChild(article);
            var y:Number = 8;
            for (var index:int = 4; index < 8; index++)
            {
                if (!fields[index]) continue;
                if (index == 7)
                {
                    MessengerVisuals.label(article, "Заметка разговора", 12, y, 343, 14, GOLD);
                    y += 24;
                }
                var paragraph:TextField = MessengerVisuals.label(article, fields[index], 12, y, 351, 16,
                    index == 4 ? GOLD : INK, true);
                y += paragraph.height + 15;
            }
            panelTab(20, 515, 150, "‹  К записям", false, function():void {
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", fields[1] + "xlist");
            });
            var limit:Number = Math.max(0, y - 356);
            if (limit > 0)
            {
                var scroll:Function = function(delta:Number):void {
                    article.y = -Math.max(0, Math.min(limit, -article.y + delta));
                };
                window.addEventListener(MouseEvent.MOUSE_WHEEL, function(event:MouseEvent):void {
                    scroll(-event.delta * 22);
                    event.stopPropagation();
                });
                panelTab(261, 515, 61, "↑", false, function():void { scroll(-105); });
                panelTab(332, 515, 64, "↓", false, function():void { scroll(105); });
            }
            presentPage("hud-memory-received", null, true);
        }

        private static function profile(name:String, summary:String, ack:String = "hud-profile-received",
                                        profileKey:String = ""):void
        {
            closeComposer();
            panelHeight = 284;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            panelText(name, 20, 20, profileKey ? 270 : 336, 32, 20);
            if (profileKey)
                MessengerVisuals.chip(composer, 305, 16, 86, "Профиль", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.profile_nav", profileKey + "xprofile");
                });
            else
                button(composer, 364, 13, 32, "×", closeComposer);
            panelText(summary, 20, 60, 376, 204, 16).mouseWheelEnabled = true;
            presentPage(ack);
        }

        private static function presentPage(ack:String, shown:Function = null, expanded:Boolean = false,
                                            motion:Boolean = true):void
        {
            TownwhisperPhoneScreen.present(composer, function():void {
                if (shown != null) shown();
                if (ack != "") CommunicationManager.PostServerCommand("townwhisper.speech_status", ack);
            }, expanded, motion);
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

        internal static function positionComposer(event:Event = null):void
        {
            if (!composer || threadMode || composer.parent != viewport) return;
            var dock:Point = TownwhisperPhoneScreen.dockPoint(viewport);
            var phone:Rectangle = TownwhisperPhoneScreen.openBounds(viewport);
            var scale:Number = Math.min(Number(speechSize[1]) / WIDTH, viewport.stageWidth * .52 / WIDTH, viewport.stageHeight * .48 / panelHeight,
                                        (dock.y - 12) / panelHeight);
            if (scale <= 0) return;
            var right:Number = viewport.stageWidth - WIDTH * scale - 12;
            var left:Number = phone ? phone.right + 12 : dock.x;
            composer.scaleX = composer.scaleY = scale;
            composer.x = Math.max(12, Math.min(left, right));
            composer.y = dock.y - panelHeight * scale;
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
            var target:TextField = (event ? event.currentTarget as TextField : null) || input;
            if (target && capturedInput != target)
            {
                capturedInput = target;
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

        internal static function lockExternalInput(field:TextField):void
        {
            if (!viewport || !field) return;
            field.addEventListener(FocusEvent.FOCUS_IN, onFocus);
            field.addEventListener(FocusEvent.FOCUS_OUT, onBlur);
            field.addEventListener(Event.REMOVED_FROM_STAGE, onBlur);
            field.addEventListener(KeyboardEvent.KEY_DOWN, consumeKey);
            field.addEventListener(KeyboardEvent.KEY_UP, consumeKey);
        }

        internal static function unlockExternalInput(field:TextField):void
        {
            if (!field) return;
            if (capturedInput == field) onBlur();
            if (viewport && viewport.focus == field) viewport.focus = null;
            field.removeEventListener(FocusEvent.FOCUS_IN, onFocus);
            field.removeEventListener(FocusEvent.FOCUS_OUT, onBlur);
            field.removeEventListener(Event.REMOVED_FROM_STAGE, onBlur);
            field.removeEventListener(KeyboardEvent.KEY_DOWN, consumeKey);
            field.removeEventListener(KeyboardEvent.KEY_UP, consumeKey);
        }

        public static function closeFromHub():void { cancel(); }

        internal static function phoneDetached(page:Sprite):void
        {
            if (page && page == composer) cancel();
        }

        private static function cancel():void
        {
            if (session) CommunicationManager.PostServerCommand(
                threadMode ? "townwhisper.phone_compose" : "townwhisper.compose", "s" + session + "xcancel");
            closeComposer();
        }

        private static function onDraftChanged(event:Event = null):void
        {
            if (!threadMode || !input) return;
            if (draftTimer) { draftTimer.stop(); draftTimer = null; }
            draftTimer = new Timer(1200, 1);
            draftTimer.addEventListener(TimerEvent.TIMER_COMPLETE, function(e:TimerEvent):void {
                saveDraftToDisk();
            });
            draftTimer.start();
        }

        private static function saveDraftToDisk():void
        {
            if (!threadMode || !session || !input || phonePending) return;
            var text:String = input.text.replace(/^\s+|\s+$/g, "").substr(0, 500);
            var count:int = 0;
            for (var i:int = 0; i < text.length; i += 24)
            {
                var part:String = "";
                for (var j:int = i; j < Math.min(i + 24, text.length); j++)
                    part += ("000" + text.charCodeAt(j).toString(16)).substr(-4);
                CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + session + "xdchunkx" + String(count++) + "x" + part);
            }
            CommunicationManager.PostServerCommand("townwhisper.phone_compose", "s" + session + "xdsavex" + String(count));
        }

        private static function closeComposer(replacing:Boolean = false):void
        {
            if (!composer) return;
            if (draftTimer) { draftTimer.stop(); draftTimer = null; }
            if (threadMode && input && !replacing)
            {
                saveDraftToDisk();
                var key:String = threadFields[8];
                var known:int = threadViewOrder.indexOf(key);
                if (known >= 0) threadViewOrder.splice(known, 1);
                var scroll:Number = threadScrollMax - threadScroll > 3 ? threadScroll : -1;
                threadViews[key] = {draft:input.text, pending:pendingText, scroll:scroll, page:threadFields[5]};
                threadViewOrder.push(key);
                if (threadViewOrder.length > 16) delete threadViews[threadViewOrder.shift()];
            }
            if (dotsTimer) { dotsTimer.stop(); dotsTimer = null; }
            if (input)
            {
                onBlur();
                if (viewport.focus == input) viewport.focus = null;
                input.removeEventListener(FocusEvent.FOCUS_IN, onFocus);
                input.removeEventListener(FocusEvent.FOCUS_OUT, onBlur);
                input.removeEventListener(Event.REMOVED_FROM_STAGE, onBlur);
                input.removeEventListener(Event.CHANGE, onDraftChanged);
                input.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
                input.removeEventListener(KeyboardEvent.KEY_UP, consumeKey);
            }
            draftHint = null;
            viewport.removeEventListener(Event.RESIZE, positionComposer);
            if (!replacing) TownwhisperPhoneScreen.discard(composer);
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
            if (!input) return;
            if (threadMode && (phonePending || input.text.replace(/\s/g, "").length == 0))
            {
                if (!phonePending)
                {
                    phoneError = "Введите сообщение";
                    thread(threadFields, true);
                }
                return;
            }
            if (input.text.replace(/\s/g, "").length == 0) return;
            var text:String = input.text;
            if (text.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, ".").length > 500)
            {
                input.textColor = TownwhisperTheme.ERROR;
                return;
            }
            if (draftTimer) { draftTimer.stop(); draftTimer = null; }
            var key:String = session;
            var style:String = STYLES[styleIndex];
            var phone:Boolean = threadMode;
            var command:String = phone ? "townwhisper.phone_compose" : "townwhisper.compose";
            var count:int = 0;
            if (phone)
            {
                pendingText = text;
                animatePending = true;
                pendingStatus = "Отправлено";
                phoneError = "";
                phonePending = true;
                input.text = "";
                thread(threadFields, true);
            }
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
            speech(fields[1], fields[2], fields[3], fields[4], fields[5] || "normal",
                   fields[6] == "player", fields[7] || "", fields[8] || "", fields[9] || "paper");
        }

        private static function speech(objectId:String, speaker:String, text:String, emotion:String, style:String,
                                       player:Boolean, continuation:String, ticket:String, visualStyle:String):void
        {
            if (!EMOTIONS.hasOwnProperty(emotion)) emotion = "neutral";
            var colors:Array = TownwhisperTheme.speechPalette(visualStyle, emotion, player);
            var accent:uint = colors[0];
            var paper:uint = colors[1];
            var stroke:uint = colors[3];
            bubbleWidth = int(speechSize[0]);
            speechText = text;
            speechTicket = /^p[0-9a-f]{32}$/.test(ticket) ? ticket : "";
            revealIndex = 0;
            anchor = new Sprite();
            var canReply:Boolean = !player && /^[0-9a-f]{32}$/.test(continuation);
            anchor.mouseEnabled = false;
            anchor.mouseChildren = true;
            card = new Sprite();
            card.mouseEnabled = true;
            holdPaused = false;
            holdRemainingMs = 0;
            expiresStartedAt = 0;
            if (bubbleMode == "manual") card.addEventListener(MouseEvent.CLICK, function(event:MouseEvent):void {
                if (event.target == card) beginExit();
            });
            card.addEventListener(MouseEvent.ROLL_OVER, onSpeechHoverIn);
            card.addEventListener(MouseEvent.ROLL_OUT, onSpeechHoverOut);
            body = MessengerVisuals.label(card, text, 16, 38, bubbleWidth - 32, Math.round(18 * bubbleFont), colors[2], true);
            var textHeight:int = Math.ceil(body.textHeight) + 6;
            body.autoSize = "none";
            body.height = textHeight;
            body.text = player ? text : "";
            var height:int = 48 + textHeight;
            bubbleHeight = height;
            card.x = -bubbleWidth / 2;
            card.y = -height - 13;
            card.graphics.lineStyle(visualStyle == "contrast" ? 2.5 : 1.5, stroke, .9);
            card.graphics.beginFill(paper, style == "whisper" ? .92 : 1);
            card.graphics.drawRoundRect(0, 0, bubbleWidth, height, style == "shout" ? 9 : style == "thought" ? 42 : 22);
            card.graphics.endFill();
            var trim:Shape = new Shape();
            MessengerVisuals.box(trim.graphics, 12, 8, canReply ? bubbleWidth - 138 : bubbleWidth - 24, 24, 10, accent);
            card.addChild(trim);
            var tail:Shape = new Shape();
            tail.graphics.beginFill(paper);
            var center:Number = bubbleWidth / 2;
            if (style == "thought")
            {
                tail.graphics.drawCircle(center, height + 3, 5);
                tail.graphics.drawCircle(center, height + 13, 3);
            }
            else
            {
                tail.graphics.moveTo(center - 12, height - 2);
                tail.graphics.curveTo(center - 7, height + 1, center + (style == "shout" ? 7 : 0), height + 15);
                tail.graphics.curveTo(center + 7, height + 1, center + 12, height - 2);
                tail.graphics.lineTo(center - 12, height - 2);
            }
            tail.graphics.endFill();
            card.addChild(tail);
            var face:Shape = new Shape();
            face.graphics.lineStyle(1.4, 0xFFFFFF);
            face.graphics.drawCircle(23, 23, 7);
            drawMood(face, emotion);
            if (effectsMode != "off") card.addChild(face);
            emotionIcon = face;
            MessengerVisuals.fit(MessengerVisuals.label(card, "", 36, 11, canReply ? bubbleWidth - 174 : bubbleWidth - 63, 15, 0xFFFFFF), speaker);
            if (canReply)
            {
                var reply:Sprite = MessengerVisuals.chip(card, bubbleWidth - 111, 6, 100, "Продолжить", function():void {
                    if (reply.parent) reply.parent.removeChild(reply);
                    CommunicationManager.PostServerCommand("townwhisper.continue", "r" + continuation);
                });
                reply.scaleY = .86;
            }
            if (!player)
            {
                typing = new Shape();
                for (var dot:int = 0; dot < 3; dot++)
                {
                    typing.graphics.beginFill(stroke, .45 + .18 * dot);
                    typing.graphics.drawCircle(22 + dot * 9, 48, 2.5);
                    typing.graphics.endFill();
                }
                card.addChild(typing);
                typingTicks = 0;
            }
            card.filters = effectsMode == "off" ? [] : [new DropShadowFilter(3, 90, 0x251A2C, effectsMode == "subtle" ? .22 : .43, 12, 12)];
            card.alpha = 0;
            anchor.addChild(card);
            activeCanReply = !player && canReply;
            activeContinuation = continuation;
            if (!player) rebuildSteerBar();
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
            if (!player)
            {
                revealTimer = new Timer(22);
                revealTimer.addEventListener(TimerEvent.TIMER, typeNext);
                revealTimer.start();
            }
            if (bubbleMode != "manual")
            {
                var lifetime:Number = bubbleMode == "fixed" ? bubbleSeconds * 1000 :
                    Math.min(26000, Math.max(6000, 5200 + text.length * 55));
                holdRemainingMs = lifetime;
                expiresStartedAt = new Date().getTime();
                expires = new Timer(lifetime, 1);
                expires.addEventListener(TimerEvent.TIMER_COMPLETE, beginExit);
                expires.start();
            }
            CommunicationManager.PostServerCommand("townwhisper.speech_status",
                player ? "hud-player-speech-bound" : "hud-speech-bound");
            if (canReply)
                CommunicationManager.PostServerCommand("townwhisper.reply_ready", "r" + continuation);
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
            card.alpha = bubbleOpacity * (1 - (1 - progress) * (1 - progress));
            var pulse:Number = progress < .58 ? .8 + .35 * progress / .58 : 1.15 - .15 * (progress - .58) / .42;
            emotionIcon.scaleX = emotionIcon.scaleY = pulse;
            emotionIcon.x = 23 * (1 - pulse);
            emotionIcon.y = 23 * (1 - pulse);
            card.scaleX = card.scaleY = .92 + .08 * progress;
            card.x = -bubbleWidth / 2 * card.scaleX;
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
            revealIndex = Math.min(speechText.length, revealIndex + 3);
            if (revealIndex < speechText.length)
            {
                var last:int = speechText.charCodeAt(revealIndex - 1);
                if (last >= 0xD800 && last <= 0xDBFF) revealIndex++;
            }
            body.text = speechText.substr(0, revealIndex);
            if (speechTicket && body.text.length)
            {
                CommunicationManager.PostServerCommand("townwhisper.speech_presented", speechTicket);
                speechTicket = "";
            }
            if (revealIndex >= speechText.length) revealTimer.stop();
        }

        private static function beginExit(event:TimerEvent = null):void
        {
            fade.removeEventListener(TimerEvent.TIMER, reveal);
            fade = new Timer(35, 6);
            fade.addEventListener(TimerEvent.TIMER, fadeOut);
            fade.start();
        }

        private static function fadeOut(event:TimerEvent):void
        {
            card.alpha = bubbleOpacity * (1 - fade.currentCount / 6);
            if (fade.currentCount == 6) { dismissSpeech(); nextSpeech(); }
        }

        private static function rebuildSteerBar():void
        {
            if (!anchor) return;
            if (steerBar && steerBar.parent == anchor) anchor.removeChild(steerBar);
            steerBar = new ConversationSteerBar(
                bubbleWidth,
                speechThought.length > 0,
                speechCommandLabel,
                function(pausedNow:Boolean):void {
                    holdPaused = pausedNow;
                    if (pausedNow) pauseExpiresTimer();
                    else resumeExpiresTimer();
                },
                toggleThoughtCloud,
                function():void {
                    if (activeCanReply) CommunicationManager.PostServerCommand("townwhisper.continue", "r" + activeContinuation);
                    else CommunicationManager.PostServerCommand("townwhisper.talk");
                }
            );
            steerBar.x = -bubbleWidth / 2;
            steerBar.y = 4;
            anchor.addChild(steerBar);
        }

        private static function toggleThoughtCloud(show:Boolean):void
        {
            if (!anchor) return;
            if (thoughtBox && thoughtBox.parent == anchor) anchor.removeChild(thoughtBox);
            thoughtBox = null;
            if (!show || !speechThought) return;
            thoughtBox = new Sprite();
            var pal:Object = TownwhisperTheme.palette;
            thoughtBox.graphics.lineStyle(1, TownwhisperTheme.GOLD_COLOR, .8);
            thoughtBox.graphics.beginFill(uint(pal.panel), .95);
            thoughtBox.graphics.drawRoundRect(0, 0, bubbleWidth, 58, 16);
            thoughtBox.graphics.endFill();
            MessengerVisuals.label(thoughtBox, "💭 " + speechThought, 10, 6, bubbleWidth - 20, 12, TownwhisperTheme.GOLD_COLOR, true);
            thoughtBox.x = -bubbleWidth / 2;
            thoughtBox.y = -(bubbleHeight + 78);
            anchor.addChild(thoughtBox);
        }

        private static function pauseExpiresTimer():void
        {
            if (!expires || !expires.running) return;
            var elapsed:Number = new Date().getTime() - expiresStartedAt;
            holdRemainingMs = Math.max(1500, holdRemainingMs - elapsed);
            expires.stop();
        }

        private static function resumeExpiresTimer():void
        {
            if (holdPaused || bubbleMode == "manual" || !expires || expires.running || holdRemainingMs <= 0) return;
            expires.removeEventListener(TimerEvent.TIMER_COMPLETE, beginExit);
            expiresStartedAt = new Date().getTime();
            expires = new Timer(holdRemainingMs, 1);
            expires.addEventListener(TimerEvent.TIMER_COMPLETE, beginExit);
            expires.start();
        }

        private static function onSpeechHoverIn(event:MouseEvent):void
        {
            if (bubbleMode != "manual") pauseExpiresTimer();
        }

        private static function onSpeechHoverOut(event:MouseEvent):void
        {
            if (bubbleMode != "manual" && !holdPaused) resumeExpiresTimer();
        }

        private static function dismissSpeech(event:TimerEvent = null):void
        {
            if (!anchor) return;
            if (card)
            {
                card.removeEventListener(MouseEvent.ROLL_OVER, onSpeechHoverIn);
                card.removeEventListener(MouseEvent.ROLL_OUT, onSpeechHoverOut);
            }
            steerBar = null;
            thoughtBox = null;
            speechThought = "";
            speechCommandLabel = "";
            activeCanReply = false;
            activeContinuation = "";
            holdPaused = false;
            holdRemainingMs = 0;
            if (fade) { fade.stop(); fade.removeEventListener(TimerEvent.TIMER, reveal); fade.removeEventListener(TimerEvent.TIMER, fadeOut); fade = null; }
            if (expires) { expires.stop(); expires.removeEventListener(TimerEvent.TIMER_COMPLETE, beginExit); expires = null; }
            if (revealTimer) { revealTimer.stop(); revealTimer.removeEventListener(TimerEvent.TIMER, typeNext); revealTimer = null; }
            CommunicationManager.CallGameService("UnbindDisplayObject", {displayObject:anchor});
            if (anchor.parent) anchor.parent.removeChild(anchor);
            anchor = card = null;
            body = null;
            speechText = null;
            speechTicket = "";
            emotionIcon = typing = null;
        }

        private static function clear(ignored:Object = null):void
        {
            pending.length = 0;
            HudTownwhisper.close();
            TownwhisperInGamePanels.clear();
            closeComposer();
            dismissSpeech();
        }

        private static function button(owner:Sprite, x:Number, y:Number, width:Number, title:String, click:Function):Sprite
        {
            var item:Sprite = TownwhisperTheme.button(owner, x, y, width, 36, click);
            var label:TextField = MessengerVisuals.label(item, title, 3, 7, width - 6, 16, INK);
            var format:TextFormat = label.defaultTextFormat;
            format.align = "center";
            label.defaultTextFormat = format;
            label.setTextFormat(format);
            return item;
        }
    }
}
