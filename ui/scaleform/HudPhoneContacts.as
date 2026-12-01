package
{
    import flash.display.Stage;
    import flash.events.Event;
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
                listen("SimActivated", clear);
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
            if (fields[0] != "contacts" || !/^[0-9a-f]{32}$/.test(fields[1]) || fields.length < 4 ||
                fields.length > 28 || (fields.length - 4) % 4 != 0)
                throw new Error("Invalid contacts");
            var contacts:Array = [];
            for (var i:int = 4; i < fields.length; i += 4)
                contacts.push({id:fields[i], name:fields[i+1], friendship:fields[i+2], romance:fields[i+3]});
            clear();
            phone = new PhoneContacts({session:fields[1], page:int(fields[2]), pages:int(fields[3]), contacts:contacts}, clear);
            viewport.addChild(phone);
            viewport.addEventListener(Event.RESIZE, positionPhone);
            viewport.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            positionPhone();
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-phone-received");
        }

        private static function positionPhone(event:Event = null):void
        {
            var scale:Number = Math.min(1, (viewport.stageHeight - 80) / PhoneContacts.HEIGHT,
                                        (viewport.stageWidth - 36) / PhoneContacts.WIDTH);
            phone.scaleX = phone.scaleY = Math.max(.25, scale);
            phone.x = viewport.stageWidth - phone.width - 28;
            phone.y = viewport.stageHeight - phone.height - 66;
        }

        private static function onKey(event:KeyboardEvent):void
        {
            if (event.keyCode == Keyboard.ESCAPE) clear();
        }

        private static function clear(ignored:Object = null):void
        {
            if (!phone) return;
            viewport.removeEventListener(Event.RESIZE, positionPhone);
            viewport.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
            if (phone.parent) phone.parent.removeChild(phone);
            phone = null;
        }
    }
}
