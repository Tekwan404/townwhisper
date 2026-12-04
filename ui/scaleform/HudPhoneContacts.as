package
{
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.KeyboardEvent;
    import flash.ui.Keyboard;
    import olympus.io.CommunicationManager;

    internal final class HudPhoneContacts
    {
        private static const PREFIX:String = "TownwhisperHudPhone";
        private static const WIDGET:String = "SimInfoTray";
        private static var viewport:Stage;
        private static var frames:HudFrames;
        private static var phone:PhoneContacts;

        public static function enable(stage:Stage):void
        {
            if (!stage) return;
            if (!viewport)
            {
                frames = new HudFrames(PREFIX, finish, clear);
                listen("GameStateChanged", clear);
                listen("SimActivated", onSimActivated);
                listen("UiPhoneRing", clear);
            }
            viewport = stage;
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-phone-ready");
        }

        private static function listen(name:String, handler:Function):void
        {
            CommunicationManager.AddMessageListenerByName(name, handler, WIDGET);
        }

        private static function finish(fields:Array):void
        {
            if (fields[0] == "home_clock" && fields.length == 2)
            {
                TownwhisperPhoneScreen.updateClock(fields[1]);
                return;
            }
            if (fields[0] == "messenger_badge" && fields.length == 2)
            {
                TownwhisperPhoneScreen.updateBadge(int(fields[1]));
                return;
            }
            if ((fields[0] != "messenger_list" && fields[0] != "messenger_grid") ||
                fields.length < 6 || fields.length > 42 || (fields.length - 6) % 6 != 0 ||
                !/^c[0-9a-f]{32}$/.test(fields[1])) throw new Error("Invalid contacts");
            var contacts:Array = [];
            for (var i:int = 6; i < fields.length; i += 6)
                contacts.push({key:fields[i], sim:fields[i+1], name:fields[i+2], preview:fields[i+3],
                               stamp:fields[i+4], unread:fields[i+5] == "1"});
            var sameDirectory:Boolean = phone && phone.session == fields[1];
            var refocus:Boolean = sameDirectory && phone.searching;
            if (refocus && phone.query != fields[4]) return;
            clear();
            phone = new PhoneContacts({session:fields[1], page:int(fields[2]), pages:int(fields[3]),
                                       query:fields[4], error:fields[5], contacts:contacts,
                                       inbox:fields[0] == "messenger_list"}, clear);
            viewport.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            TownwhisperPhoneScreen.present(phone, function():void {
                if (refocus && phone) phone.focusSearch();
                CommunicationManager.PostServerCommand("townwhisper.speech_status",
                    fields[0] == "messenger_list" ? "hud-inbox-received" : "hud-contact-grid-received");
            }, true, !sameDirectory);
        }

        private static function onSimActivated(ignored:Object = null):void
        {
            clear();
            TownwhisperPhoneScreen.updateBadge(0);
        }

        private static function onKey(event:KeyboardEvent):void
        {
            if (event.keyCode == Keyboard.ESCAPE) clear();
        }

        internal static function phoneDetached(page:Sprite):void
        {
            if (phone && page == phone) clear();
        }

        private static function clear(ignored:Object = null):void
        {
            if (!phone) return;
            viewport.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
            TownwhisperPhoneScreen.discard(phone);
            phone = null;
        }
    }
}
