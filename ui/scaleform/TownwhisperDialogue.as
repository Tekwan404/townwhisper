package
{
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.TimerEvent;
    import flash.filters.DropShadowFilter;
    import flash.geom.Point;
    import flash.utils.ByteArray;
    import flash.utils.Timer;
    import olympus.core.widget.WidgetBase;
    import olympus.io.CommunicationManager;

    [SWF(width="1024", height="768", frameRate="30")]
    public final class TownwhisperDialogue extends WidgetBase
    {
        private static const WIDGET:String = "TownwhisperDialogue";
        private static const STATUS:String = "townwhisper.speech_status";
        private static const PLAY:uint = 270579719;
        private static const EMOTIONS:Object = {
            joy:[0x8B4F1F, 0xFFEBD0], sadness:[0x405D8A, 0xDFEAFE], anger:[0x9D3A45, 0xFFE0E5],
            flirt:[0xA13D70, 0xFFE0ED], embarrassment:[0x974D48, 0xFFDFD4], fear:[0x5F568D, 0xE8E2FF],
            boredom:[0x50736C, 0xE0F1E9], surprise:[0x925420, 0xFFF0C8], neutral:[0x704580, 0xF5E9FF]
        };
        private var incoming:ByteArray;
        private var anchor:Sprite;
        private var lifetime:Timer;
        private var phone:PhoneContacts;
        private var announceTimer:Timer;

        override public function Initialize():void
        {
            super.Initialize();
            mouseEnabled = false;
            listen("TownwhisperSpeechBegin", beginFrame);
            listen("TownwhisperSpeechEnd", endFrame);
            listen("TownwhisperSpeechClear", onClear);
            listen("GameStateChanged", onGameState);
            for (var code:int = 0; code < 256; code++)
            {
                var byteName:String = ("0" + code.toString(16).toUpperCase()).substr(-2);
                listen("TownwhisperSpeechByte" + byteName, byteListener(code));
            }
            addEventListener(Event.REMOVED_FROM_STAGE, onDetach);
            announce();
            announceTimer = new Timer(1800, 3);
            announceTimer.addEventListener(TimerEvent.TIMER, announce);
            announceTimer.start();
        }

        private function announce(event:TimerEvent = null):void
        {
            CommunicationManager.PostServerCommand(STATUS, "ready");
        }

        private function listen(name:String, handler:Function):void
        {
            CommunicationManager.AddMessageListenerByName(name, handler, WIDGET);
        }

        private function byteListener(value:int):Function
        {
            return function(ignored:Object):void {
                if (incoming && incoming.length < 2046) incoming.writeByte(value);
            };
        }

        private function beginFrame(ignored:Object):void { incoming = new ByteArray(); }

        private function endFrame(ignored:Object):void
        {
            if (!incoming) return;
            var packet:ByteArray = incoming;
            incoming = null;
            packet.position = 0;
            try
            {
                var data:Object = JSON.parse(packet.readUTFBytes(packet.length));
                if (data && data.kind == "phone")
                {
                    if (!(data.contacts is Array) || data.contacts.length > 6 ||
                        !/^[0-9a-f]{32}$/.test(data.session))
                        throw new Error("Invalid contacts");
                    showPhone(data);
                    CommunicationManager.PostServerCommand(STATUS, "phone-received");
                    return;
                }
                if (!data || !/^[1-9][0-9]{0,19}$/.test(data.object_id) || !(data.text is String) ||
                    !(data.speaker is String) || data.text.length < 1 || data.text.length > 800)
                    throw new Error("Invalid speech");
                present(data.object_id, data.speaker, data.text, data.emotion);
                CommunicationManager.PostServerCommand(STATUS, "received");
            }
            catch (error:Error)
            {
                dismiss();
                CommunicationManager.PostServerCommand(STATUS, "rejected");
            }
        }

        private function present(objectId:String, speaker:String, text:String, emotion:String):void
        {
            dismiss();
            if (!EMOTIONS.hasOwnProperty(emotion)) emotion = "neutral";
            var palette:Array = EMOTIONS[emotion];
            var accent:uint = palette[0], paper:uint = palette[1];
            var lines:Array = SpeechLettering.wrap(text, 28);
            var height:Number = 47 + lines.length * 17;
            var card:Sprite = new Sprite();
            card.x = -165;
            card.y = -height - 13;
            card.filters = [new DropShadowFilter(5, 90, 0x1B1229, .45, 13, 13)];
            card.graphics.lineStyle(2, 0xFFFBF3);
            card.graphics.beginFill(paper);
            card.graphics.drawRoundRect(0, 0, 330, height, 33);
            card.graphics.endFill();
            card.graphics.lineStyle();
            card.graphics.beginFill(paper);
            card.graphics.moveTo(151, height - 2);
            card.graphics.lineTo(165, height + 12);
            card.graphics.lineTo(179, height - 2);
            card.graphics.endFill();
            card.graphics.lineStyle(2, accent);
            card.graphics.drawCircle(23, 21, 10);
            card.graphics.moveTo(19, 20);
            card.graphics.lineTo(20, 20);
            card.graphics.moveTo(26, 20);
            card.graphics.lineTo(27, 20);
            card.graphics.moveTo(19, 24);
            var mouth:int = emotion == "sadness" || emotion == "anger" || emotion == "fear" ? 20 : 29;
            card.graphics.curveTo(23, mouth, 27, 24);
            card.graphics.lineStyle();
            SpeechLettering.draw(card.graphics, speaker.substr(0, 26), 43, 13, 1.8, accent);
            for (var line:int = 0; line < lines.length; line++)
                SpeechLettering.draw(card.graphics, lines[line], 17, 36 + line * 17, 1.75, 0x2B2038);
            anchor = new Sprite();
            anchor.mouseEnabled = false;
            anchor.mouseChildren = false;
            anchor.addChild(card);
            addChild(anchor);
            CommunicationManager.CallGameService("BindDisplayObject", {
                displayObject:anchor, objectId:objectId, attachPoint:"BALLOON",
                worldOffset:{x:0, y:0, z:0}, viewOffset:{x:0, y:0.13, z:0}, screenOffset:{x:0, y:0, z:-0.1},
                isOccludedByWorld:false, isScaledByCamera:false, minScale:0, maxVisibleScale:10,
                lockVisibility:false, lockToScreenEdge:false, lockToScreenEdgeScale:{x:1,y:1,z:1,w:1},
                adjustScreenPositionForMargin:true
            });
            lifetime = new Timer(Math.min(26000, Math.max(10000, 6400 + text.length * 59)), 1);
            lifetime.addEventListener(TimerEvent.TIMER_COMPLETE, onSpeechExpired);
            lifetime.start();
        }

        private function onGameState(state:Object):void { if (uint(state) != PLAY) onClear(); }
        private function onClear(ignored:Object = null):void { incoming = null; dismiss(); hidePhone(); }
        private function onSpeechExpired(event:TimerEvent):void { dismiss(); }
        private function onDetach(event:Event):void
        {
            onClear();
            if (announceTimer)
            {
                announceTimer.stop();
                announceTimer.removeEventListener(TimerEvent.TIMER, announce);
                announceTimer = null;
            }
            CommunicationManager.PostServerCommand(STATUS, "unloaded");
        }

        private function dismiss():void
        {
            if (lifetime)
            {
                lifetime.stop();
                lifetime.removeEventListener(TimerEvent.TIMER_COMPLETE, onSpeechExpired);
                lifetime = null;
            }
            if (!anchor) return;
            CommunicationManager.CallGameService("UnbindDisplayObject", {displayObject:anchor});
            removeChild(anchor);
            anchor = null;
        }

        private function showPhone(data:Object):void
        {
            hidePhone();
            phone = new PhoneContacts(data, hidePhone);
            addChild(phone);
            stage.addEventListener(Event.RESIZE, positionPhone);
            positionPhone();
        }

        private function positionPhone(event:Event = null):void
        {
            var scale:Number = Math.min(1, (stage.stageHeight - 80) / PhoneContacts.HEIGHT,
                                        (stage.stageWidth - 36) / PhoneContacts.WIDTH);
            phone.scaleX = phone.scaleY = Math.max(.25, scale);
            var corner:Point = globalToLocal(new Point(stage.stageWidth - 28, stage.stageHeight - 66));
            phone.x = corner.x - phone.width;
            phone.y = corner.y - phone.height;
        }

        private function hidePhone():void
        {
            if (!phone) return;
            if (stage) stage.removeEventListener(Event.RESIZE, positionPhone);
            removeChild(phone);
            phone = null;
        }
    }
}
