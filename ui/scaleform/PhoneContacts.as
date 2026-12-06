package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.FocusEvent;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.events.TimerEvent;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.utils.Timer;
    import flash.utils.setTimeout;
    import olympus.io.CommunicationManager;

    internal final class PhoneContacts extends Sprite
    {
        private var search:TextField;
        private var debounce:Timer;
        private var data:Object;
        private var loading:Sprite;

        public function PhoneContacts(directory:Object, close:Function)
        {
            data = directory;
            MessengerVisuals.screen(this);

            // Unified 52px header
            TownwhisperComponents.screenHeader(
                this,
                data.inbox ? "Сообщения" : "Контакты",
                function():void {
                    if (data.inbox) close(); else go("inbox");
                },
                data.inbox ? "Переписки сима" : "Выберите собеседника",
                data.inbox ? "+" : "",
                data.inbox ? function():void { go("contacts"); } : null,
                "⚙",
                function():void { go("settings"); }
            );

            // Rounded search pill
            graphics.lineStyle(1, TownwhisperTheme.DIVIDER_COLOR, .42);
            MessengerVisuals.box(graphics, 12, 60, 336, 34, 17, TownwhisperTheme.FIELD);
            graphics.lineStyle();
            var lens:Shape = new Shape();
            lens.graphics.lineStyle(1.6, TownwhisperTheme.MUTED_COLOR);
            lens.graphics.drawCircle(29, 76, 4.5);
            lens.graphics.moveTo(32.5, 79.5);
            lens.graphics.lineTo(36.5, 83.5);
            addChild(lens);

            search = MessengerVisuals.label(this, data.query, 44, 66, 294, 14, TownwhisperTheme.INK_COLOR);
            search.autoSize = "none"; search.height = 23;
            search.type = TextFieldType.INPUT;
            search.selectable = search.mouseEnabled = true;
            search.maxChars = 40;
            var hint:TextField = MessengerVisuals.label(this, "Поиск по имени…", 44, 66, 294, 14, TownwhisperTheme.MUTED_COLOR);
            hint.visible = !search.text;

            debounce = new Timer(240, 1);
            debounce.addEventListener(TimerEvent.TIMER, searchNow);
            search.addEventListener(Event.CHANGE, function(e:Event):void {
                hint.visible = !search.text;
                debounce.reset();
                debounce.start();
            });
            search.addEventListener(FocusEvent.FOCUS_IN, function(e:FocusEvent):void {
                CommunicationManager.CallGameService("SetTextFieldInput", true);
                setTimeout(function():void {
                    if (stage && stage.focus == search) CommunicationManager.CallGameService("SetTextFieldInput", true);
                }, 0);
            });
            search.addEventListener(FocusEvent.FOCUS_OUT, releaseSearch);
            search.addEventListener(Event.REMOVED_FROM_STAGE, releaseSearch);
            search.addEventListener(KeyboardEvent.KEY_DOWN, consumeKey);
            search.addEventListener(KeyboardEvent.KEY_UP, consumeKey);

            var listTop:int = 104;
            if (data.error)
            {
                if (data.contacts.length)
                {
                    TownwhisperComponents.drawCard(this, 12, listTop, 336, 38, 12, TownwhisperTheme.ERROR_COLOR);
                    MessengerVisuals.fit(MessengerVisuals.label(this, "", 22, listTop + 10, 210, 12, TownwhisperTheme.ERROR_COLOR), data.error);
                    TownwhisperComponents.ghostButton(this, 240, listTop + 6, 98, 26, "Обновить", function():void { go("inbox"); });
                    listTop += 46;
                }
                else
                {
                    TownwhisperComponents.drawCard(this, 12, listTop + 12, 336, 96, 14, TownwhisperTheme.ERROR_COLOR);
                    MessengerVisuals.label(this, data.error, 24, listTop + 24, 312, 13, TownwhisperTheme.ERROR_COLOR, true);
                    TownwhisperComponents.primaryButton(this, 24, listTop + 68, 120, 28, "Повторить", function():void { go("inbox"); });
                }
            }
            else if (!data.contacts.length)
            {
                TownwhisperComponents.drawCard(this, 12, listTop + 12, 336, 86, 14);
                MessengerVisuals.label(this, data.query ? "По этому имени никого нет" :
                    data.inbox ? "Переписок пока нет" : "Контактов пока нет", 24, listTop + 24, 312, 14, TownwhisperTheme.INK_COLOR, false, true);
                MessengerVisuals.label(this, data.query ? "Попробуйте другое имя или очистите поиск." :
                    data.inbox ? "Нажмите «+» в шапке, чтобы написать первому симу." : "Познакомьтесь с симами в городе.",
                    24, listTop + 48, 312, 12, TownwhisperTheme.MUTED_COLOR, true);
            }

            // Readable vertical list for BOTH inbox and contacts
            for (var i:int = 0; i < data.contacts.length; i++)
                contactRow(data.contacts[i], listTop + i * 66, i + 1 < data.contacts.length);

            if (data.pages > 1)
            {
                if (data.page > 0) pager(12, "‹ Назад", "back");
                if (data.page + 1 < data.pages) pager(270, "Дальше ›", "next");
                var pg:TextField = MessengerVisuals.label(this, (data.page + 1) + " / " + data.pages, 124, 532, 112, 12, TownwhisperTheme.MUTED_COLOR);
                pg.defaultTextFormat.align = "center";
                pg.setTextFormat(pg.defaultTextFormat);
            }
        }

        public function get session():String { return data.session; }
        public function get query():String { return search.text.replace(/^\s+|\s+$/g, ""); }
        public function get searching():Boolean { return stage && stage.focus == search; }

        public function focusSearch():void
        {
            if (stage) { stage.focus = search; search.setSelection(search.length, search.length); }
        }

        private function searchNow(event:TimerEvent):void
        {
            CommunicationManager.PostServerCommand("townwhisper.phone_search", data.session + "x" + MessengerVisuals.hex(search.text));
        }

        private function releaseSearch(event:Event):void
        {
            if (event.type == Event.REMOVED_FROM_STAGE) debounce.stop();
            var view:Object = stage;
            setTimeout(function():void {
                var field:TextField = view ? view.focus as TextField : null;
                if (!field || field.type != TextFieldType.INPUT) CommunicationManager.CallGameService("SetTextFieldInput", false);
            }, 0);
        }

        private function consumeKey(event:KeyboardEvent):void { event.stopImmediatePropagation(); }

        private function go(page:String):void { CommunicationManager.PostServerCommand("townwhisper.phone_home", page); }

        private function open(contact:Object):void
        {
            if (!loading)
            {
                loading = new Sprite();
                loading.mouseEnabled = loading.mouseChildren = false;
                TownwhisperComponents.drawCard(loading, 12, 60, 336, 36, 14, TownwhisperTheme.GOLD_COLOR, .97);
                MessengerVisuals.label(loading, "Открываем переписку…", 24, 69, 300, 13, TownwhisperTheme.GOLD_COLOR, false, true);
                addChild(loading);
                setTimeout(function():void {
                    if (loading && loading.parent) loading.parent.removeChild(loading);
                    loading = null;
                }, 3000);
            }
            CommunicationManager.PostServerCommand("townwhisper.phone_select", data.session + "xmessagex" + contact.key);
        }

        private function contactRow(contact:Object, top:Number, drawLine:Boolean):void
        {
            var item:Sprite = new Sprite();
            item.x = 12; item.y = top;
            item.buttonMode = true;
            item.mouseChildren = false;
            var paintRow:Function = function(hovered:Boolean):void {
                item.graphics.clear();
                MessengerVisuals.box(item.graphics, 0, 0, 336, 62, 14,
                    hovered ? TownwhisperTheme.CARD_HOVER : TownwhisperTheme.SURFACE, hovered ? .96 : .52);
            };
            paintRow(false);
            item.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void { paintRow(true); });
            item.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void { paintRow(false); });
            item.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { open(contact); });
            addChild(item);

            if (contact.unread)
            {
                var ring:Shape = new Shape();
                ring.graphics.lineStyle(2, TownwhisperTheme.GOLD_COLOR, .9);
                ring.graphics.drawCircle(31, 31, 23);
                item.addChild(ring);
            }
            MessengerVisuals.portrait(item, contact.sim, 9, 9, 44);
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 62, 10, data.inbox ? 196 : 244, 15,
                TownwhisperTheme.INK_COLOR, false, Boolean(contact.unread || !data.inbox)), contact.name);

            var sub:String = data.inbox ? (contact.preview || "Открыть переписку") : "Написать сообщение";
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 62, 33, 244, 12, TownwhisperTheme.MUTED_COLOR), sub);

            if (data.inbox)
            {
                if (contact.stamp)
                    MessengerVisuals.fit(MessengerVisuals.label(item, "", 262, 11, 64, 11, TownwhisperTheme.MUTED_COLOR), contact.stamp);
                if (contact.unread)
                {
                    var mark:Shape = new Shape();
                    mark.graphics.beginFill(TownwhisperTheme.GOLD_COLOR);
                    mark.graphics.drawCircle(318, 40, 4.5);
                    mark.graphics.endFill();
                    item.addChild(mark);
                }
            }
            else
            {
                MessengerVisuals.label(item, "›", 314, 19, 18, 19, TownwhisperTheme.GOLD_COLOR);
            }

            if (drawLine) MessengerVisuals.divider(this, top + 64, 72, 342);
        }

        private function pager(x:int, label:String, direction:String):void
        {
            TownwhisperComponents.ghostButton(this, x, 526, 78, 30, label, function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_page", data.session + "x" + direction);
            });
        }
    }
}
