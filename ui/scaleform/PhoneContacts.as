package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.FocusEvent;
    import flash.events.KeyboardEvent;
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
            MessengerVisuals.chip(this, 16, 20, 34, "<", function():void {
                if (data.inbox) close(); else go("inbox");
            });
            var settings:Sprite = MessengerVisuals.chip(this, 306, 20, 38, "", function():void { go("settings"); });
            var gear:Sprite = new Sprite();
            MessengerVisuals.gearIcon(gear.graphics);
            settings.addChild(gear);
            MessengerVisuals.label(this, data.inbox ? "Сообщения" : "Новое сообщение", 60, 20, 236, 22);
            MessengerVisuals.box(graphics, 16, 62, 328, 35, 18, MessengerVisuals.SURFACE);
            var lens:Shape = new Shape();
            lens.graphics.lineStyle(1.6, MessengerVisuals.MUTED);
            lens.graphics.drawCircle(32, 78, 4.5);
            lens.graphics.moveTo(35, 81);
            lens.graphics.lineTo(39, 85);
            addChild(lens);
            search = MessengerVisuals.label(this, data.query, 48, 68, 285, 16);
            search.autoSize = "none"; search.height = 24;
            search.type = TextFieldType.INPUT;
            search.selectable = search.mouseEnabled = true;
            search.maxChars = 40;
            var hint:TextField = MessengerVisuals.label(this, "Поиск по имени", 48, 68, 285, 16, MessengerVisuals.MUTED);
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
            if (data.inbox)
            {
                MessengerVisuals.chip(this, 16, 106, 166, "+ Новое сообщение", function():void { go("contacts"); });
                MessengerVisuals.divider(this, 142);
            }
            if (data.error)
            {
                if (data.contacts.length)
                    MessengerVisuals.chip(this, 190, 106, 156, "Обновить список", function():void { go("inbox"); });
                else
                {
                    MessengerVisuals.label(this, data.error, 18, 164, 322, 16, MessengerVisuals.MUTED, true);
                    MessengerVisuals.chip(this, 18, 205, 106, "Повторить", function():void { go("inbox"); });
                }
            }
            else if (!data.contacts.length)
                MessengerVisuals.label(this, data.query ? "По этому имени никого нет" :
                    data.inbox ? "Начните новую переписку" : "Контактов пока нет", 20, 164, 320, 16, MessengerVisuals.MUTED);
            for (var i:int = 0; i < data.contacts.length; i++)
                if (data.inbox) row(data.contacts[i], 145 + i * 64);
                else cell(data.contacts[i], i);
            if (data.page > 0) pager(16, "<", "back");
            if (data.page + 1 < data.pages) pager(310, ">", "next");
            if (data.pages > 1)
                MessengerVisuals.label(this, (data.page + 1) + " / " + data.pages, 159, 533, 75, 14, MessengerVisuals.MUTED);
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
                MessengerVisuals.box(loading.graphics, 16, 100, 328, 39, 18, MessengerVisuals.PANEL);
                MessengerVisuals.label(loading, "Открываем переписку…", 24, 107, 300, 16, MessengerVisuals.MINT);
                addChild(loading);
                setTimeout(function():void {
                    if (loading.parent) loading.parent.removeChild(loading);
                    loading = null;
                }, 3000);
            }
            CommunicationManager.PostServerCommand("townwhisper.phone_select", data.session + "xmessagex" + contact.key);
        }

        private function row(contact:Object, top:Number):void
        {
            var item:Sprite = TownwhisperTheme.button(this, 14, top, 332, 58, function():void { open(contact); },
                                                        false, MessengerVisuals.SURFACE);
            MessengerVisuals.portrait(item, contact.sim, 8, 7, 44);
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 64, 6, 188, 17,
                                 contact.unread ? MessengerVisuals.INK : MessengerVisuals.MUTED), contact.name);
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 64, 30, 240, 13), contact.preview);
            MessengerVisuals.fit(MessengerVisuals.label(item, "", 255, 7, 70, 12, MessengerVisuals.MUTED), contact.stamp);
            if (contact.unread)
            {
                var mark:Shape = new Shape();
                mark.graphics.beginFill(MessengerVisuals.MINT);
                mark.graphics.drawCircle(316, 40, 4);
                mark.graphics.endFill();
                item.addChild(mark);
            }
        }

        private function cell(contact:Object, i:int):void
        {
            var x:int = 16 + (i % 3) * 112;
            var y:int = 114 + int(i / 3) * 151;
            var item:Sprite = TownwhisperTheme.button(this, x, y, 104, 138, function():void { open(contact); },
                                                        false, MessengerVisuals.SURFACE);
            MessengerVisuals.portrait(item, contact.sim, 16, 10, 72);
            MessengerVisuals.label(item, elide(contact.name, 24), 7, 89, 90, 14, MessengerVisuals.INK, true);
        }

        private function pager(x:int, label:String, direction:String):void
        {
            MessengerVisuals.chip(this, x, 528, 33, label, function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_page", data.session + "x" + direction);
            });
        }

        private function elide(value:String, limit:int):String
        {
            return value.length > limit ? value.substr(0, limit - 1) + "…" : value;
        }
    }
}
