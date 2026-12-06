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
        private static const WIDTH:int = 432;
        private static const HEIGHT:int = 236;
        private static var modalWidth:int = WIDTH;
        private static var inviteTrayOpen:Boolean = false;
        private static const EMOTIONS:Object = TownwhisperTheme.EMOTIONS;
        private static var viewport:Stage;
        private static var frames:HudFrames;
        private static var readyTimer:Timer;
        private static var composerScrim:Sprite;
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
                TownwhisperTheme.effectsEnabled = (effectsMode != "off");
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
            if (fields[0] == "pie_ring_v1" && fields.length >= 5)
            {
                TownwhisperPieRing.open(viewport, fields[1], fields[2], fields[3], fields[4]);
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
            modalWidth = WIDTH;
            panelHeight = 236;
            composerScrim = new Sprite();
            composerScrim.graphics.beginFill(0x060A14, .38);
            composerScrim.graphics.drawRect(0, 0, Math.max(100, viewport.stageWidth), Math.max(100, viewport.stageHeight));
            composerScrim.graphics.endFill();
            composerScrim.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { cancel(); });
            viewport.addChild(composerScrim);

            composer = new Sprite();
            composer.mouseEnabled = true;
            viewport.addChild(composer);
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            MessengerVisuals.label(composer, invitation == "visit" ? "В ГОСТИ" : invitation == "date" ?
                                   "СВИДАНИЕ" : "РАЗГОВОР С", 20, 12, 280, 11, TownwhisperTheme.ACCENT_COLOR, false, true);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 20, 28, 348, 20, 0xF5F7FA, false, true), speaker);
            TownwhisperComponents.iconButton(composer, WIDTH - 48, 14, 30, "×", cancel);

            // Matte Warm Cream input
            composer.graphics.lineStyle(1, 0xDCD5C7, .9);
            MessengerVisuals.box(composer.graphics, 20, 58, WIDTH - 40, 84, 12, TownwhisperTheme.CARD_LIGHT);
            composer.graphics.lineStyle();
            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = 28;
            input.y = 64;
            input.width = WIDTH - 56;
            input.height = 72;
            TownwhisperTheme.formatText(input, 15, TownwhisperTheme.CARD_LIGHT_INK);
            input.maxChars = 1000;
            input.multiline = true;
            input.wordWrap = true;
            bindInput();
            composer.addChild(input);
            var hint:TextField = MessengerVisuals.label(composer, "Напишите реплику…", 28, 66, WIDTH - 56, 13, TownwhisperTheme.CARD_LIGHT_MUTED);
            var counter:TextField = MessengerVisuals.label(composer, "0 / 500 · Enter — отправить", 20, 198, 210, 11, 0x9EB0CE);
            input.addEventListener(Event.CHANGE, function(e:Event):void {
                hint.visible = !input.text;
                var len:int = input.text.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, ".").length;
                counter.text = len + " / 500 · Enter — отправить";
                counter.textColor = len > 500 ? 0xFF8A9E : 0x9EB0CE;
            });

            styleIndex = Math.max(0, STYLES.indexOf(style));
            var toneHolder:Sprite = new Sprite();
            composer.addChild(toneHolder);
            var drawToneBar:Function = function():void {
                TownwhisperComponents.clearContainer(toneHolder);
                TownwhisperComponents.segmentedBar(toneHolder, 20, 150, WIDTH - 40, 28, [
                    ["normal", "Обычно"],
                    ["whisper", "Шёпот"],
                    ["shout", "Крик"],
                    ["thought", "Мысль"]
                ], STYLES[styleIndex], function(k:String):void {
                    var idx:int = STYLES.indexOf(k);
                    if (idx >= 0) { styleIndex = idx; drawToneBar(); }
                });
            };
            drawToneBar();

            TownwhisperComponents.ghostButton(composer, 232, 188, 86, 34, "Отмена", cancel);
            TownwhisperComponents.primaryButton(composer, 326, 188, 86, 34, "Отправить", send);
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

            // Solid Night-Blue chat header: Back left, Portrait+Name center, Overflow & Close right
            MessengerVisuals.box(composer.graphics, 0, 0, MessengerVisuals.WIDTH, 56, 0, TownwhisperTheme.SHELL);
            TownwhisperComponents.iconButton(composer, 12, 12, 32, "‹", function():void {
                sendThreadCommand("back");
                closeComposer();
            });
            MessengerVisuals.portrait(composer, fields[2], 50, 8, 40);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 96, 9, 178, 15, 0xF5F7FA, false, true), fields[3]);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 96, 30, 178, 11,
                phonePending ? TownwhisperTheme.ACCENT_COLOR : 0x9EB0CE),
                phonePending ? (pendingStatus == "Доставлено" ? "Загружаем ответ…" : "Печатает…") : "Профиль ›");
            var profileTarget:Sprite = new Sprite();
            profileTarget.buttonMode = true;
            profileTarget.graphics.beginFill(0xFFFFFF, 0);
            profileTarget.graphics.drawRect(50, 6, 224, 46);
            profileTarget.graphics.endFill();
            profileTarget.addEventListener(MouseEvent.CLICK, function(event:MouseEvent):void {
                sendThreadCommand("profile");
            });
            composer.addChild(profileTarget);

            var menu:Sprite = new Sprite();
            menu.visible = false;
            TownwhisperComponents.iconButton(composer, 282, 12, 30, "···", function():void { menu.visible = !menu.visible; });
            TownwhisperComponents.iconButton(composer, 318, 12, 30, "×", function():void {
                sendThreadCommand("back");
                closeComposer();
            });
            MessengerVisuals.divider(composer, 56, 12, 348);

            var scroller:Sprite = new Sprite();
            scroller.x = 12; scroller.y = 60;
            composer.addChild(scroller);
            var content:Sprite = new Sprite();
            scroller.addChild(content);
            var y:Number = 4;
            if (fields[4] == "1")
            {
                TownwhisperComponents.ghostButton(content, 108, y, 120, 26, "Ранее ↑", function():void { sendThreadCommand("older"); });
                y += 34;
            }
            var stamp:String = "";
            for (var i:int = fields[0] == "thread_v4" ? 20 : 11; i < fields.length; i += 5)
            {
                if (fields[i+2] && stamp != fields[i+2])
                {
                    stamp = fields[i+2];
                    var stampLabel:TextField = MessengerVisuals.label(content, stamp, 68, y, 200, 11, TownwhisperTheme.MUTED_COLOR);
                    var stampFormat:TextFormat = stampLabel.defaultTextFormat;
                    stampFormat.align = "center";
                    stampLabel.setTextFormat(stampFormat);
                    y += 22;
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
                TownwhisperComponents.ghostButton(content, 108, y, 120, 26, "Позже ↓", function():void { sendThreadCommand("newer"); });
                y += 34;
            }
            if (pendingText) y = addBubble(content, y, pendingText, true, pendingStatus, animatePending);
            animatePending = false;
            if (phonePending && pendingStatus != "Доставлено") y = typingDots(content, y);
            if (phoneError)
            {
                var errorCard:Sprite = new Sprite();
                errorCard.x = 2; errorCard.y = y;
                content.addChild(errorCard);
                var reason:TextField = MessengerVisuals.label(errorCard, phoneError, 12, 10, 304, 13, TownwhisperTheme.ERROR_ON_LIGHT, true, true);
                errorCard.graphics.lineStyle(1, TownwhisperTheme.ERROR_ON_LIGHT, .85);
                MessengerVisuals.box(errorCard.graphics, 0, 0, 330, reason.height + 50, 14, TownwhisperTheme.ERROR_LIGHT_BG);
                errorCard.graphics.lineStyle();
                TownwhisperComponents.primaryButton(errorCard, 12, reason.height + 14, 112, 28, "Повторить", retryPhone);
                y += reason.height + 58;
            }
            if (y <= 6)
            {
                MessengerVisuals.portrait(content, fields[2], 132, 48, 72);
                var emptyName:TextField = MessengerVisuals.label(content, fields[3], 24, 130, 288, 16, TownwhisperTheme.INK_COLOR, false, true);
                emptyName.defaultTextFormat.align = "center";
                emptyName.setTextFormat(emptyName.defaultTextFormat);
                var emptyHint:TextField = MessengerVisuals.label(content, "Напишите первое сообщение", 24, 154, 288, 13, TownwhisperTheme.MUTED_COLOR);
                emptyHint.defaultTextFormat.align = "center";
                emptyHint.setTextFormat(emptyHint.defaultTextFormat);
            }
            var hasInvites:Boolean = fields[12] == "1" && !phonePending && int(fields[11]) >= 0;
            var showTray:Boolean = hasInvites && inviteTrayOpen;
            var viewHeight:int = showTray ? 392 : 426;
            var maxScroll:Number = Math.max(0, y - viewHeight);
            threadScroll = keepScroll ? Math.min(threadScroll, maxScroll) :
                savedScroll >= 0 ? Math.min(savedScroll, maxScroll) : fields[5] == "1" ? 0 : maxScroll;
            threadScrollMax = maxScroll;
            scroller.scrollRect = new Rectangle(0, threadScroll, 336, viewHeight);
            scroller.addEventListener(MouseEvent.MOUSE_WHEEL, function(event:MouseEvent):void {
                event.stopPropagation();
                threadScroll = Math.max(0, Math.min(maxScroll, threadScroll - event.delta * 22));
                scroller.scrollRect = new Rectangle(0, threadScroll, 336, viewHeight);
                markDisplayed(fields);
            });

            MessengerVisuals.divider(composer, showTray ? 454 : 490, 12, 348);
            if (showTray)
            {
                TownwhisperComponents.ghostButton(composer, 12, 460, 134, 28, "Позвать в гости", function():void { inviteTrayOpen = false; showPlan("visit"); });
                if (fields[13] == "1")
                    TownwhisperComponents.ghostButton(composer, 152, 460, 118, 28, "На свидание", function():void { inviteTrayOpen = false; showPlan("date"); });
            }
            var inputLeft:int = hasInvites ? 52 : 12;
            var inputW:int = hasInvites ? 246 : 286;
            if (hasInvites)
            {
                TownwhisperComponents.iconButton(composer, 12, 504, 34, inviteTrayOpen ? "×" : "+", function():void {
                    inviteTrayOpen = !inviteTrayOpen;
                    thread(threadFields, true);
                }, inviteTrayOpen);
            }
            composer.graphics.lineStyle(1, 0xDCD5C7, .9);
            MessengerVisuals.box(composer.graphics, inputLeft, 498, inputW, 46, 22, TownwhisperTheme.CARD_LIGHT);
            composer.graphics.lineStyle();
            input = new TextField();
            input.type = TextFieldType.INPUT;
            input.x = inputLeft + 12; input.y = 504; input.width = inputW - 22; input.height = 35;
            input.multiline = input.wordWrap = true;
            input.maxChars = 1000;
            TownwhisperTheme.formatText(input, 15, TownwhisperTheme.CARD_LIGHT_INK);
            input.text = draft;
            bindInput();
            composer.addChild(input);
            var hint:TextField = MessengerVisuals.label(composer, "Сообщение…", inputLeft + 12, 511, inputW - 26, 14, TownwhisperTheme.CARD_LIGHT_MUTED);
            draftHint = hint;
            hint.visible = !draft && !keepFocus;
            input.addEventListener(FocusEvent.FOCUS_IN, function(e:FocusEvent):void { hint.visible = false; });
            input.addEventListener(FocusEvent.FOCUS_OUT, function(e:FocusEvent):void {
                hint.visible = !TextField(e.currentTarget).text;
                saveDraftToDisk();
            });
            input.addEventListener(Event.CHANGE, onDraftChanged);
            var sendButton:Sprite = TownwhisperTheme.button(composer, 304, 498, 44, 46, send, true, TownwhisperTheme.ACCENT_COLOR, 22);
            var arrow:Shape = new Shape();
            arrow.graphics.lineStyle(2.4, TownwhisperTheme.INK_ON_ACCENT, 1, true);
            arrow.graphics.moveTo(22, 32); arrow.graphics.lineTo(22, 14);
            arrow.graphics.moveTo(15, 21); arrow.graphics.lineTo(22, 14); arrow.graphics.lineTo(29, 21);
            sendButton.addChild(arrow);

            TownwhisperComponents.drawCard(menu, 198, 54, 150, 118, 14, TownwhisperTheme.ACCENT_COLOR, .98);
            TownwhisperComponents.ghostButton(menu, 206, 62, 134, 30, "Профиль сима", function():void { sendThreadCommand("profile"); });
            TownwhisperComponents.ghostButton(menu, 206, 98, 134, 30, "Память пары", function():void { sendThreadCommand("memory"); });
            TownwhisperComponents.ghostButton(menu, 206, 134, 134, 30, "Обновить чат", function():void { menu.visible = false; sendThreadCommand("refresh"); });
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
            var title:String = state == "countered" || state == "expired" || fields[16].indexOf("Предложено") == 0 ?
                "Встреча · другое время" : "Встреча · подтверждено";
            var stages:Array = [];
            if (state == "pending" || state == "claimed" || state == "fulfilled" ||
                state == "handed_off" || state == "unfulfilled") stages.push("План создан");
            if (state == "claimed" && fields[17] != "1") stages.push("Передаём игре");
            if (fields[17] == "1") stages.push("Принято игрой");
            if (fields[18] == "1") stages.push("Встреча идёт");
            if (state == "cancelled") stages.push("Отменено");
            if (state == "expired") stages.push("Истекло");
            if (state == "handed_off") stages.push("Ждёт подтверждения");
            if (state == "fulfilled" || state == "unfulfilled")
                stages.push("Итог: " + (fields[19] || "не подтверждена"));

            var card:Sprite = new Sprite();
            card.x = 2; card.y = y;
            owner.addChild(card);

            var detailText:String = (fields[16] ? fields[16] + "\n" : "") + stages.join("  →  ");
            var headField:TextField = MessengerVisuals.label(card, title, 16, 10, 300, 13, TownwhisperTheme.SHELL, false, true);
            var bodyField:TextField = MessengerVisuals.label(card, detailText, 16, 30, 300, 12, TownwhisperTheme.CARD_LIGHT_INK, true);
            var hasButtons:Boolean = !phonePending && (state == "countered" || state == "pending");
            var cardH:Number = 36 + bodyField.height + (hasButtons ? 40 : 8);

            TownwhisperComponents.drawLightCard(card, 0, 0, 330, cardH, 14, TownwhisperTheme.ACCENT_COLOR);
            MessengerVisuals.box(card.graphics, 0, 8, 4, cardH - 16, 2, TownwhisperTheme.ACCENT_COLOR);

            if (hasButtons)
            {
                var btnY:Number = 36 + bodyField.height + 4;
                if (state == "countered")
                {
                    TownwhisperComponents.primaryButton(card, 16, btnY, 146, 28, "Принять время", function():void {
                        sendThreadCommand("acceptplan");
                    });
                    TownwhisperComponents.lightGhostButton(card, 168, btnY, 146, 28, "Отменить", function():void {
                        sendThreadCommand("cancelplan");
                    });
                }
                else
                {
                    TownwhisperComponents.lightGhostButton(card, 16, btnY, 148, 28, "Отменить план", function():void {
                        sendThreadCommand("cancelplan");
                    });
                }
            }
            return y + cardH + 10;
        }

        private static function showPlan(kind:String):void
        {
            var parent:Sprite = composer;
            var sheet:Sprite = new Sprite();
            sheet.graphics.beginFill(0x000000, .48);
            sheet.graphics.drawRect(0, 0, MessengerVisuals.WIDTH, MessengerVisuals.HEIGHT);
            sheet.graphics.endFill();
            var day:int = 0;
            var hour:int = (int(threadFields[11]) / 60 + 1) % 24;
            var dayKeys:Array = ["now", "today", "tomorrow"];
            var dayItems:Array = [["now", "Сейчас"], ["today", "Сегодня"], ["tomorrow", "Завтра"]];
            var segHolder:Sprite = new Sprite();
            var hourField:TextField;
            var hint:TextField;
            var update:Function = function():void {
                TownwhisperComponents.clearContainer(segHolder);
                TownwhisperComponents.segmentedBar(segHolder, 24, 162, 312, 32, dayItems, dayKeys[day], function(k:String):void {
                    day = Math.max(0, dayKeys.indexOf(k));
                    update();
                });
                hourField.text = day == 0 ? "Текущее время" : ("0" + hour).substr(-2) + ":00";
                hint.text = day == 1 && hour * 60 < int(threadFields[11]) ? "Этот час уже прошёл" : "";
            };

            TownwhisperComponents.drawCard(sheet, 10, 96, 340, 340, 20, TownwhisperTheme.GOLD_COLOR, .98);
            MessengerVisuals.label(sheet, kind == "visit" ? "Позвать в гости" : "Позвать на свидание",
                24, 112, 300, 18, TownwhisperTheme.INK_COLOR, false, true);
            MessengerVisuals.label(sheet, "День", 24, 142, 100, 12, TownwhisperTheme.MUTED_COLOR);
            sheet.addChild(segHolder);

            MessengerVisuals.label(sheet, "Время", 24, 210, 100, 12, TownwhisperTheme.MUTED_COLOR);
            TownwhisperComponents.drawCard(sheet, 24, 230, 312, 42, 12);
            TownwhisperComponents.iconButton(sheet, 32, 236, 30, "−", function():void { if (day > 0) { hour = (hour + 23) % 24; update(); } });
            hourField = MessengerVisuals.label(sheet, "", 76, 240, 208, 16, TownwhisperTheme.INK_COLOR, false, true);
            hourField.defaultTextFormat.align = "center";
            hourField.setTextFormat(hourField.defaultTextFormat);
            TownwhisperComponents.iconButton(sheet, 298, 236, 30, "+", function():void { if (day > 0) { hour = (hour + 1) % 24; update(); } });

            MessengerVisuals.label(sheet, "Место", 24, 286, 100, 12, TownwhisperTheme.MUTED_COLOR);
            MessengerVisuals.label(sheet, kind == "visit" ? "У вас дома" : "Выбор места в игре", 24, 306, 312, 14, TownwhisperTheme.INK_COLOR);
            hint = MessengerVisuals.label(sheet, "", 24, 340, 312, 12, TownwhisperTheme.ERROR_COLOR);

            TownwhisperComponents.ghostButton(sheet, 24, 384, 124, 34, "Отмена", function():void { parent.removeChild(sheet); });
            TownwhisperComponents.primaryButton(sheet, 158, 384, 178, 34, "Предложить", function():void {
                if (hint.text) return;
                parent.removeChild(sheet);
                sendThreadCommand("planx" + kind + "," + dayKeys[day] + "," + hour);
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
            var width:Number = Math.max(88, Math.min(260, text.length * 7.6 + 34));
            bubble.x = outgoing ? 332 - width : 2;
            bubble.y = y;
            owner.addChild(bubble);
            var textColor:uint = outgoing ? TownwhisperTheme.INK_ON_ACCENT : TownwhisperTheme.CARD_LIGHT_INK;
            var line:TextField = MessengerVisuals.label(bubble, text, 13, 8, width - 26, 14, textColor, true);
            var height:Number = Math.max(34, line.height + 16);
            var color:uint = outgoing ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.CARD_LIGHT;
            if (!outgoing) bubble.graphics.lineStyle(1, 0xDCD5C7, .85);
            MessengerVisuals.box(bubble.graphics, 0, 0, width, height, 18, color);
            bubble.graphics.lineStyle();
            if (!grouped)
                MessengerVisuals.box(bubble.graphics, outgoing ? width - 10 : 0, height - 10, 10, 10, 4, color);
            if (status)
            {
                MessengerVisuals.label(bubble, status, Math.max(4, width - 84), height + 2, 84, 10, TownwhisperTheme.MUTED_COLOR);
                height += 16;
            }
            if (animate) MessengerVisuals.animate(bubble);
            return y + height + (grouped ? 4 : 9);
        }

        private static function addCard(owner:Sprite, y:Number, value:String, choose:Boolean):Number
        {
            var card:Sprite = new Sprite();
            card.x = 2; card.y = y;
            owner.addChild(card);
            var split:int = value.indexOf(" · ");
            var title:String = split >= 0 ? value.slice(0, split) : value;
            var detail:String = split >= 0 ? value.slice(split + 3) : "";
            MessengerVisuals.label(card, title, 40, 8, 276, 13, TownwhisperTheme.SHELL, false, true);
            var detailLine:TextField = MessengerVisuals.label(card, detail, 40, 27, 276, 12, TownwhisperTheme.CARD_LIGHT_INK, true);
            var bottom:Number = detail ? 34 + detailLine.height : 32;
            var height:Number = bottom + (choose ? 38 : 6);
            TownwhisperComponents.drawLightCard(card, 0, 0, 330, height, 14, TownwhisperTheme.ACCENT_COLOR);
            MessengerVisuals.box(card.graphics, 0, 8, 4, height - 16, 2, TownwhisperTheme.ACCENT_COLOR);
            card.graphics.lineStyle(1.4, TownwhisperTheme.SHELL);
            card.graphics.drawRoundRect(14, 12, 18, 16, 4);
            card.graphics.moveTo(14, 18); card.graphics.lineTo(32, 18);
            card.graphics.moveTo(19, 10); card.graphics.lineTo(19, 15);
            card.graphics.moveTo(27, 10); card.graphics.lineTo(27, 15);
            card.graphics.lineStyle();
            if (choose) TownwhisperComponents.primaryButton(card, 40, bottom, 154, 28, "Выбрать место", function():void {
                sendThreadCommand("dateplace");
            });
            return y + height + 9;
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
            panelHeight = 186;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, WIDTH, panelHeight);
            MessengerVisuals.label(composer, fields[2], 20, 20, 376, 18, TownwhisperTheme.INK_COLOR, false, true);
            MessengerVisuals.label(composer, "Память пары · " + fields[3], 20, 56, 376, 14, TownwhisperTheme.MUTED_COLOR);
            TownwhisperComponents.ghostButton(composer, 20, 124, 152, 36, "Отмена", closeComposer);
            TownwhisperComponents.primaryButton(composer, 244, 124, 152, 36, "Удалить", function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "erase-" + fields[1]);
                closeComposer();
            });
            presentPage("hud-confirm-received");
        }

        private static function status(fields:Array):void
        {
            closeComposer();
            var diagnostics:Boolean = fields[0] == "status_debug";
            composer = new Sprite();
            MessengerVisuals.screen(composer);
            TownwhisperComponents.screenHeader(composer, "Связь с сервером", closeComposer,
                diagnostics ? ("Сборка " + fields[3] + " · Игра " + fields[4]) : "Диагностика",
                "↻", function():void { CommunicationManager.PostServerCommand("townwhisper.status"); });
            TownwhisperComponents.drawCard(composer, 12, 62, 336, 86, 14);
            MessengerVisuals.label(composer, fields[1], 24, 72, 312, 16, TownwhisperTheme.GOLD_COLOR, false, true);
            MessengerVisuals.label(composer, fields[2], 24, 100, 312, 13, TownwhisperTheme.INK_COLOR, true);
            if (diagnostics)
            {
                TownwhisperComponents.drawCard(composer, 12, 158, 336, 344, 14);
                var events:TextField = panelText(fields.slice(5).join("\n"), 22, 168, 316, 324, 11);
                events.mouseWheelEnabled = true;
                events.selectable = true;
            }
            TownwhisperComponents.primaryButton(composer, 12, 514, 336, 36, "Проверить снова", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });
            presentPage("hud-status-received", null, true);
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
            composer = new Sprite();
            appearanceSurface = composer;
            MessengerVisuals.screen(composer);
            var isDirty:Boolean = appearanceDraft[0] != TownwhisperTheme.themeId ||
                                  appearanceDraft[1] != TownwhisperTheme.phoneSize ||
                                  appearanceDraft[2] != TownwhisperTheme.bubbleStyle;
            TownwhisperComponents.screenHeader(composer, "Оформление", closeAppearance,
                status || (isDirty ? "Есть несохранённые изменения" : "Текущая тема"));

            var themes:Array = [
                ["dusk", "Сумерки"],
                ["sunrise", "Рассвет"],
                ["rain", "Дождь"],
                ["paper", "Бумага"],
                ["contrast", "Контраст"]
            ];
            for (var index:int = 0; index < themes.length; index++)
            {
                var r:int = int(index / 2);
                var c:int = index % 2;
                var w:int = index == 4 ? 336 : 164;
                TownwhisperComponents.swatchCard(
                    composer, 12 + c * 172, 62 + r * 54, w, 46,
                    themes[index][0], themes[index][1], appearanceDraft[0] == themes[index][0],
                    function(tk:String):void { selectAppearance(0, tk); }
                );
            }

            MessengerVisuals.label(composer, "Размер телефона", 14, 232, 240, 12, TownwhisperTheme.MUTED_COLOR);
            TownwhisperComponents.segmentedBar(composer, 12, 250, 336, 30, [
                ["compact", "Компакт"],
                ["standard", "Обычный"],
                ["large", "Крупный"]
            ], appearanceDraft[1], function(v:String):void { selectAppearance(1, v); });

            MessengerVisuals.label(composer, "Стиль реплик в игре", 14, 290, 240, 12, TownwhisperTheme.MUTED_COLOR);
            TownwhisperComponents.segmentedBar(composer, 12, 308, 336, 30, [
                ["paper", "Светлые"],
                ["night", "Ночные"],
                ["contrast", "Контраст"]
            ], appearanceDraft[2], function(v:String):void { selectAppearance(2, v); });

            var look:Object = TownwhisperTheme.forTheme(appearanceDraft[0]);
            var colors:Array = TownwhisperTheme.speechPalette(appearanceDraft[2], "joy", false);
            TownwhisperComponents.drawCard(composer, 12, 350, 336, 146, 16);
            MessengerVisuals.box(composer.graphics, 24, 362, 312, 64, 12, uint(look.shell));
            var art:Bitmap = PhoneIconAtlas.wallpaper(appearanceDraft[0]);
            art.x = 28; art.y = 366; art.width = 304; art.height = 56;
            composer.addChild(art);
            MessengerVisuals.label(composer, "18:45  ·  Предпросмотр", 38, 382, 240, 16, 0xFBF4E9, false, true);

            var sample:Shape = new Shape();
            sample.graphics.lineStyle(appearanceDraft[2] == "contrast" ? 2 : 1, colors[3]);
            MessengerVisuals.box(sample.graphics, 24, 438, 312, 44, 14, colors[1]);
            composer.addChild(sample);
            MessengerVisuals.label(composer, "Увидимся вечером у парка?", 36, 449, 286, 14, colors[2]);

            if (!appearancePending)
            {
                TownwhisperComponents.ghostButton(composer, 12, 512, 114, 36, "Отмена", closeAppearance);
                TownwhisperComponents.primaryButton(composer, 134, 512, 214, 36, "Применить", saveAppearance);
            }
            else
            {
                TownwhisperComponents.statusPill(composer, 12, 514, 336, 32, "Сохраняем…", TownwhisperTheme.SURFACE, TownwhisperTheme.GOLD_COLOR);
            }
            presentPage("", null, true);
        }

        private static function selectAppearance(field:int, value:String):void
        {
            if (appearancePending || appearanceDraft[field] == value) return;
            appearanceDraft[field] = value;
            displayAppearance("Есть несохранённые изменения");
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

        private static function options(fields:Array, tab:int = 0, acknowledge:Boolean = true, notice:String = ""):void
        {
            closeComposer(!acknowledge);
            composer = new Sprite();
            MessengerVisuals.screen(composer);
            TownwhisperComponents.screenHeader(composer, "Настройки", closeComposer,
                notice || "Параметры мода", "Тема", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.appearance", "open");
                });

            var tabKeys:Array = ["0", "1", "2"];
            TownwhisperComponents.segmentedBar(composer, 12, 60, 336, 30, [
                ["0", "Телефон"],
                ["1", "Разговор"],
                ["2", "Мир"]
            ], tabKeys[tab], function(k:String):void {
                options(fields, int(k), false);
            });

            var group:Array = OPTION_GROUPS[tab];
            var rows:Array = [];
            for (var r:int = 0; r < group.length; r++)
            {
                var idx:int = fields.indexOf(group[r][0], 2);
                if (idx >= 2) rows.push([idx, group[r]]);
            }
            var cardTop:int = 100;
            var rowH:int = 64;
            TownwhisperComponents.drawLightCard(composer, 12, cardTop, 336, rows.length * rowH + 6, 16);
            for (var row:int = 0; row < rows.length; row++)
            {
                option(fields, int(rows[row][0]), rows[row][1], cardTop + 3 + row * rowH, tab, row + 1 < rows.length);
            }
            presentPage(acknowledge ? "hud-options-received" : "", null, true, acknowledge);
        }

        private static function option(fields:Array, index:int, copy:Array, y:Number, tab:int, drawLine:Boolean):void
        {
            var key:String = fields[index];
            var previous:String = fields[index + 1];
            var textW:int = key == "reply_language" ? 172 : 230;
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 24, y + 10, textW, 14, TownwhisperTheme.CARD_LIGHT_INK, false, true), copy[1]);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 24, y + 32, textW, 11, TownwhisperTheme.CARD_LIGHT_MUTED), copy[2]);

            if (key == "ordinary_socials")
            {
                TownwhisperComponents.statusPill(composer, 246, y + 20, 88, 22, "Недоступно", 0xEAE4D8, TownwhisperTheme.CARD_LIGHT_MUTED);
            }
            else if (key == "reply_language")
            {
                TownwhisperComponents.segmentedBar(composer, 202, y + 17, 134, 28, [
                    ["auto", "Авто"],
                    ["ru", "РУ"],
                    ["en", "EN"]
                ], previous, function(next:String):void {
                    if (next == previous) return;
                    fields[index + 1] = next;
                    CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, next);
                    options(fields, tab, false, "Сохранено");
                });
            }
            else if (key == "autonomy_limit")
            {
                var curLimit:int = int(previous);
                TownwhisperComponents.lightGhostButton(composer, 250, y + 17, 26, 26, "−", function():void {
                    var nxt:String = String(Math.max(0, curLimit - 1));
                    fields[index + 1] = nxt;
                    CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, nxt);
                    options(fields, tab, false, "Сохранено");
                });
                var valTf:TextField = MessengerVisuals.label(composer, String(curLimit), 278, y + 20, 30, 14, TownwhisperTheme.SHELL, false, true);
                valTf.defaultTextFormat.align = "center";
                valTf.setTextFormat(valTf.defaultTextFormat);
                TownwhisperComponents.lightGhostButton(composer, 310, y + 17, 26, 26, "+", function():void {
                    var nxt:String = String(Math.min(12, curLimit + 1));
                    fields[index + 1] = nxt;
                    CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, nxt);
                    options(fields, tab, false, "Сохранено");
                });
            }
            else
            {
                var enabled:Boolean = previous == "1";
                TownwhisperComponents.toggleSwitch(composer, 292, y + 19, enabled, function(on:Boolean):void {
                    var next:String = on ? "1" : "0";
                    fields[index + 1] = next;
                    CommunicationManager.PostServerCommand("townwhisper.setting", fields[1], key, next);
                    options(fields, tab, false, "Сохранено");
                });
            }
            if (drawLine)
            {
                composer.graphics.lineStyle(1, 0xDCD5C7, .85);
                composer.graphics.moveTo(24, y + 63);
                composer.graphics.lineTo(336, y + 63);
                composer.graphics.lineStyle();
            }
        }

        private static function contactProfile(fields:Array, showRelationships:Boolean = false,
                                               acknowledge:Boolean = true):void
        {
            closeComposer(!acknowledge);
            var key:String = fields[1];
            var mw:int = 560;
            var mh:int = 620;
            composer = new Sprite();
            TownwhisperTheme.panel(composer, mw, mh);

            // Solid Night-Blue Hero Header
            MessengerVisuals.portrait(composer, fields[2], 22, 16, 56);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 90, 18, 404, 20, 0xF5F7FA, false, true), fields[3]);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 90, 44, 404, 13, TownwhisperTheme.ACCENT_COLOR), fields[4] || "Профиль сима");
            TownwhisperComponents.iconButton(composer, mw - 48, 18, 32, "×", function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xclose");
                closeComposer();
            });

            TownwhisperComponents.segmentedBar(composer, 20, 86, mw - 40, 32, [
                ["about", "О симе"],
                ["rel", "Связи"],
                ["memory", "Память"],
                ["history", "История"]
            ], showRelationships ? "rel" : "about", function(k:String):void {
                if (k == "about") contactProfile(fields, false, false);
                else if (k == "rel") contactProfile(fields, true, false);
                else CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "x" + k);
            });

            if (showRelationships)
            {
                if (fields.length == 9) profileFact("Связи", "У сима пока нет выраженных отношений.", 20, 132, mw - 40, 84);
                for (var index:int = 9; index < fields.length; index += 5)
                {
                    var rIdx:int = int((index - 9) / 5);
                    if (rIdx >= 12) break;
                    var col:int = rIdx % 2;
                    var row:int = int(rIdx / 2);
                    relationshipRow(key, fields[index], fields[index + 1], Number(fields[index + 2]),
                                    Number(fields[index + 3]), fields[index + 4], 20 + col * 264, 132 + row * 68, 256);
                }
            }
            else
            {
                profileFact("Ваши отношения", fields[5], 20, 132, 254, 152);
                profileFact("Настроение", fields[6], 286, 132, 254, 152);
                profileFact("Работа и занятия", fields[7], 20, 296, 254, 152);
                profileFact("Черты характера", fields[8], 286, 296, 254, 152);
            }

            // Persistent bottom bar
            MessengerVisuals.divider(composer, mh - 66, 20, mw - 20);
            TownwhisperComponents.primaryButton(composer, 20, mh - 52, 254, 36, "Написать СМС", function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xsms");
            });
            TownwhisperComponents.ghostButton(composer, 286, mh - 52, 254, 36, "Моменты и события", function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xmoments");
            });
            presentCenterModal(acknowledge ? "hud-profile-received" : "", mw, mh);
        }

        private static function profileFact(title:String, value:String, x:Number, y:Number, w:Number, h:Number):void
        {
            TownwhisperComponents.drawLightCard(composer, x, y, w, h, 14);
            MessengerVisuals.label(composer, title, x + 14, y + 10, w - 28, 12, TownwhisperTheme.CARD_LIGHT_MUTED, false, true);
            var content:TextField = MessengerVisuals.label(composer, value || "Нет сведений", x + 14, y + 30, w - 28, 14, TownwhisperTheme.CARD_LIGHT_INK, true);
            content.autoSize = "none";
            content.height = h - 40;
            content.mouseWheelEnabled = true;
        }

        private static function relationshipRow(key:String, sim:String, name:String, friendship:Number, romance:Number,
                                                role:String, x:Number, y:Number, w:Number):void
        {
            var row:Sprite = TownwhisperTheme.button(composer, x, y, w, 60, function():void {
                CommunicationManager.PostServerCommand("townwhisper.profile_nav", key + "xrel-" + sim);
            }, false, TownwhisperTheme.CARD_LIGHT, 14);
            MessengerVisuals.portrait(row, sim, 8, 10, 40);
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 56, 7, w - 82, 13, TownwhisperTheme.CARD_LIGHT_INK, false, true), name);
            MessengerVisuals.label(row, "›", w - 20, 18, 16, 18, TownwhisperTheme.SHELL);
            relationshipMeter(row, 56, 30, "Др", friendship, 0x2D9E78);
            relationshipMeter(row, 152, 30, "Рм", romance, 0xD15685);
        }

        private static function relationshipMeter(row:Sprite, x:Number, y:Number, name:String, value:Number, tint:uint):void
        {
            var width:Number = 36;
            MessengerVisuals.label(row, name, x, y, 20, 10, TownwhisperTheme.CARD_LIGHT_MUTED);
            var track:Shape = new Shape();
            MessengerVisuals.box(track.graphics, x + 20, y + 5, width, 5, 3, 0xDDD6C8);
            var extent:Number = Math.min(1, Math.abs(value) / 100) * width;
            if (extent > 0) MessengerVisuals.box(track.graphics, x + 20, y + 5, extent, 5, 3,
                                                value < 0 ? TownwhisperTheme.ERROR_ON_LIGHT : tint);
            row.addChild(track);
            MessengerVisuals.label(row, (value > 0 ? "+" : "") + value, x + 60, y, 30, 10, TownwhisperTheme.CARD_LIGHT_INK);
        }

        private static function journal(fields:Array):void
        {
            var key:String = fields[1];
            var mode:String = fields[3];
            var moments:Boolean = mode == "moments";
            var mw:int = 560;
            var mh:int = 620;
            journalBanner(key, fields[2], "Дневник и память", mw, mh);
            var title:String = moments ? "Подтверждённые события" : mode == "history" ? "Разговоры и СМС" : "Память пары";
            var navItems:Array = [
                ["memory", "Память"],
                ["history", "История"],
                ["moments", "Моменты"]
            ];
            if (fields[6] == "1") navItems.push(["profile", "Профиль"]);
            var statusField:TextField = MessengerVisuals.label(composer, title, 20, 114, mw - 40, 12, TownwhisperTheme.ACCENT_COLOR, false, true);
            var navigate:Function = function(action:String):void {
                if (action == mode) return;
                statusField.text = "Открываем…";
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", key + "x" + action);
            };
            TownwhisperComponents.segmentedBar(composer, 20, 72, mw - 40, 32, navItems, mode, navigate);
            if (fields.length == 7)
                profileFact(title, moments ? "Подтверждённых событий пока нет." : "Записей пока нет.", 20, 138, mw - 40, 88);
            else if (fields.length > 11)
                MessengerVisuals.box(composer.graphics, 29, 156, 2, Math.min(6, (fields.length - 11) / 4) * 64, 1, TownwhisperTheme.DIVIDER_COLOR, .65);
            for (var i:int = 7; i < fields.length; i += 4)
            {
                if ((i - 7) / 4 >= 6) break;
                journalRow(fields.slice(i, i + 4), (i - 7) / 4, mode + "-" + fields[4], navigate, mw);
            }
            MessengerVisuals.divider(composer, mh - 56, 20, mw - 20);
            if (Number(fields[4]) > 1)
                TownwhisperComponents.ghostButton(composer, 20, mh - 44, 110, 32, "‹ Новее", function():void { navigate("newer"); });
            var pgLbl:TextField = MessengerVisuals.label(composer, "Страница " + fields[4], 200, mh - 37, 160, 12, 0x9EB0CE);
            pgLbl.defaultTextFormat.align = "center";
            pgLbl.setTextFormat(pgLbl.defaultTextFormat);
            if (fields[5] == "1")
                TownwhisperComponents.ghostButton(composer, mw - 130, mh - 44, 110, 32, "Раньше ›", function():void { navigate("older"); });
            presentCenterModal("hud-memory-received", mw, mh);
        }

        private static function journalBanner(key:String, name:String, title:String, mw:int, mh:int):void
        {
            closeComposer();
            composer = new Sprite();
            TownwhisperTheme.panel(composer, mw, mh);
            MessengerVisuals.label(composer, title, 22, 16, mw - 90, 20, 0xF5F7FA, false, true);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 22, 42, mw - 90, 13, TownwhisperTheme.ACCENT_COLOR), name);
            TownwhisperComponents.iconButton(composer, mw - 48, 18, 32, "×", function():void {
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", key + "xclose");
                closeComposer();
            });
        }

        private static function journalRow(fields:Array, index:int, page:String, navigate:Function, mw:int):void
        {
            var y:Number = 138 + index * 64;
            MessengerVisuals.box(composer.graphics, 25, y + 20, 10, 10, 10, TownwhisperTheme.ACCENT_COLOR);
            var rowW:int = mw - 64;
            var row:Sprite = TownwhisperTheme.button(composer, 44, y, rowW, 56, function():void {
                navigate("row-" + page + "-" + index);
            }, false, TownwhisperTheme.CARD_LIGHT, 14);
            var caption:String = fields[0] + (fields[1] ? " · " + fields[1] : "");
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 6, rowW - 38, 11, TownwhisperTheme.CARD_LIGHT_MUTED, false, true), caption);
            var exchange:Boolean = Boolean(fields[2] && fields[3]);
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, exchange ? 21 : 26, rowW - 38, 13, TownwhisperTheme.CARD_LIGHT_INK, false, true), fields[2] || fields[3]);
            if (exchange)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 37, rowW - 38, 11, TownwhisperTheme.CARD_LIGHT_MUTED), fields[3]);
            MessengerVisuals.label(row, "›", rowW - 22, 16, 16, 19, TownwhisperTheme.SHELL);
        }

        private static function journalDetail(fields:Array):void
        {
            var mw:int = 560;
            var mh:int = 620;
            journalBanner(fields[1], fields[2], "Запись дневника", mw, mh);
            MessengerVisuals.fit(MessengerVisuals.label(composer, "", 22, 72, mw - 44, 13, TownwhisperTheme.ACCENT_COLOR, false, true), fields[3]);
            var window:Sprite = new Sprite();
            window.x = 20;
            window.y = 98;
            window.scrollRect = new Rectangle(0, 0, mw - 40, mh - 166);
            composer.addChild(window);
            TownwhisperComponents.drawLightCard(window, 0, 0, mw - 40, mh - 166, 14);
            var article:Sprite = new Sprite();
            window.addChild(article);
            var y:Number = 12;
            for (var index:int = 4; index < 8; index++)
            {
                if (!fields[index]) continue;
                if (index == 7)
                {
                    MessengerVisuals.label(article, "Заметка разговора", 16, y, mw - 72, 12, TownwhisperTheme.CARD_LIGHT_MUTED, false, true);
                    y += 22;
                }
                var paragraph:TextField = MessengerVisuals.label(article, fields[index], 16, y, mw - 72, 14,
                    index == 4 ? TownwhisperTheme.SHELL : TownwhisperTheme.CARD_LIGHT_INK, true, index == 4);
                y += paragraph.height + 14;
            }
            TownwhisperComponents.ghostButton(composer, 20, mh - 50, 136, 34, "‹ К записям", function():void {
                CommunicationManager.PostServerCommand("townwhisper.journal_nav", fields[1] + "xlist");
            });
            var limit:Number = Math.max(0, y - (mh - 166));
            if (limit > 0)
            {
                var scroll:Function = function(delta:Number):void {
                    article.y = -Math.max(0, Math.min(limit, -article.y + delta));
                };
                window.addEventListener(MouseEvent.MOUSE_WHEEL, function(event:MouseEvent):void {
                    scroll(-event.delta * 22);
                    event.stopPropagation();
                });
                TownwhisperComponents.iconButton(composer, mw - 92, mh - 50, 32, "↑", function():void { scroll(-105); });
                TownwhisperComponents.iconButton(composer, mw - 52, mh - 50, 32, "↓", function():void { scroll(105); });
            }
            presentCenterModal("hud-memory-received", mw, mh);
        }

        private static function presentCenterModal(ack:String, mw:int, mh:int):void
        {
            modalWidth = mw;
            panelHeight = mh;
            composerScrim = new Sprite();
            composerScrim.graphics.beginFill(0x060A14, .42);
            composerScrim.graphics.drawRect(0, 0, Math.max(100, viewport.stageWidth), Math.max(100, viewport.stageHeight));
            composerScrim.graphics.endFill();
            composerScrim.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { closeComposer(); });
            viewport.addChild(composerScrim);
            viewport.addChild(composer);
            viewport.addEventListener(Event.RESIZE, positionComposer);
            positionComposer();
            MessengerVisuals.animate(composer, 10);
            if (ack != "") CommunicationManager.PostServerCommand("townwhisper.speech_status", ack);
        }

        private static function profile(name:String, summary:String, ack:String = "hud-profile-received",
                                        profileKey:String = ""):void
        {
            closeComposer();
            composer = new Sprite();
            MessengerVisuals.screen(composer);
            TownwhisperComponents.screenHeader(composer, name, closeComposer, "Сводка",
                profileKey ? "Профиль" : "",
                profileKey ? function():void { CommunicationManager.PostServerCommand("townwhisper.profile_nav", profileKey + "xprofile"); } : null);
            TownwhisperComponents.drawCard(composer, 12, 62, 336, 488, 14);
            panelText(summary, 24, 74, 312, 464, 14).mouseWheelEnabled = true;
            presentPage(ack, null, true);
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
            TownwhisperTheme.formatText(field, size, TownwhisperTheme.INK_COLOR);
            field.text = text;
            field.mouseEnabled = field.multiline;
            (owner || composer).addChild(field);
            return field;
        }

        internal static function positionComposer(event:Event = null):void
        {
            if (!composer || threadMode || composer.parent != viewport) return;
            if (composerScrim)
            {
                composerScrim.graphics.clear();
                composerScrim.graphics.beginFill(0x060A14, .38);
                composerScrim.graphics.drawRect(0, 0, Math.max(100, viewport.stageWidth), Math.max(100, viewport.stageHeight));
                composerScrim.graphics.endFill();
            }
            var mw:Number = modalWidth > 0 ? modalWidth : WIDTH;
            var scale:Number = Math.min(1.05, (viewport.stageWidth - 36) / mw, (viewport.stageHeight - 36) / panelHeight);
            if (scale <= 0) return;
            composer.scaleX = composer.scaleY = scale;
            composer.x = Math.round((viewport.stageWidth - mw * scale) * .5);
            composer.y = Math.round((viewport.stageHeight - panelHeight * scale) * .5);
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
            if (composerScrim)
            {
                if (composerScrim.parent) composerScrim.parent.removeChild(composerScrim);
                composerScrim = null;
            }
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
            MessengerVisuals.label(thoughtBox, "МЫСЛЬ СИМА", 12, 6, bubbleWidth - 24, 10, TownwhisperTheme.GOLD_COLOR, false, true);
            var thoughtTf:TextField = MessengerVisuals.label(thoughtBox, speechThought, 12, 22, bubbleWidth - 24, 12, TownwhisperTheme.INK_COLOR, true);
            var boxH:Number = Math.max(48, Math.ceil(thoughtTf.textHeight) + 32);
            thoughtBox.graphics.lineStyle(1, TownwhisperTheme.GOLD_COLOR, .72);
            thoughtBox.graphics.beginFill(uint(pal.panel), .94);
            thoughtBox.graphics.drawRoundRect(0, 0, bubbleWidth, boxH, 16);
            thoughtBox.graphics.endFill();
            thoughtBox.graphics.lineStyle();
            thoughtBox.x = -bubbleWidth / 2;
            thoughtBox.y = -(bubbleHeight + boxH + 22);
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
            TownwhisperPieRing.close();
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
