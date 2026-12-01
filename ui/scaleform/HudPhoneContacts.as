package
{
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.ui.Keyboard;
    import flash.utils.ByteArray;
    import olympus.io.CommunicationManager;

    internal final class HudPhoneContacts
    {
        private static const PREFIX:String = "TownwhisperHudPhone";
        private static const WIDGET:String = "SimInfoTray";
        private static var viewport:Stage;
        private static var incoming:ByteArray;
        private static var phone:PhoneContacts;

        public static function enable(stage:Stage):void
        {
            if (!stage) return;
            if (!viewport)
            {
                listen(PREFIX + "Begin", begin);
                listen(PREFIX + "End", finish);
                listen(PREFIX + "Clear", clear);
                listen("GameStateChanged", clear);
                listen("SimActivated", clear);
                listen("UiPhoneRing", clear);
                for (var code:int = 0; code < 256; code++)
                    listen(PREFIX + "Byte" + ("0" + code.toString(16).toUpperCase()).substr(-2), byteListener(code));
            }
            viewport = stage;
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-phone-ready");
        }

        private static function listen(name:String, handler:Function):void
        {
            CommunicationManager.AddMessageListenerByName(name, handler, WIDGET);
        }

        private static function byteListener(value:int):Function
        {
            return function(ignored:Object):void {
                if (incoming && incoming.length < 2046) incoming.writeByte(value);
            };
        }

        private static function begin(ignored:Object):void { incoming = new ByteArray(); }

        private static function finish(ignored:Object):void
        {
            if (!incoming) return;
            var packet:ByteArray = incoming;
            incoming = null;
            packet.position = 0;
            try
            {
                var data:Object = JSON.parse(packet.readUTFBytes(packet.length));
                if (!data || data.kind != "phone" || !(data.contacts is Array) || data.contacts.length > 6 ||
                    !/^[0-9a-f]{32}$/.test(data.session))
                    throw new Error("Invalid contacts");
                clear();
                phone = new PhoneContacts(data, clear);
                viewport.addChild(phone);
                viewport.addEventListener(Event.RESIZE, positionPhone);
                viewport.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
                positionPhone();
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-phone-received");
            }
            catch (error:Error)
            {
                clear();
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "rejected");
            }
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
            incoming = null;
            if (!phone) return;
            viewport.removeEventListener(Event.RESIZE, positionPhone);
            viewport.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
            if (phone.parent) phone.parent.removeChild(phone);
            phone = null;
        }
    }
}
