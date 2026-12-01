package
{
    import olympus.io.CommunicationManager;

    internal final class HudFrames
    {
        private static const LIMIT:int = 2046;
        private var bytes:Array;
        private var deliver:Function;

        public function HudFrames(prefix:String, deliverFrame:Function, clear:Function)
        {
            deliver = deliverFrame;
            listen(prefix + "Begin", begin);
            listen(prefix + "End", finish);
            listen(prefix + "Clear", function(ignored:Object):void { bytes = null; clear(); });
            for (var code:int = 0; code < 256; code++)
                listen(prefix + "Byte" + ("0" + code.toString(16).toUpperCase()).substr(-2), byteListener(code));
        }

        private function listen(name:String, handler:Function):void
        {
            CommunicationManager.AddMessageListenerByName(name, handler, "SimInfoTray");
        }

        private function byteListener(value:int):Function
        {
            return function(ignored:Object):void { if (bytes && bytes.length < LIMIT) bytes.push(value); };
        }

        private function begin(ignored:Object):void { bytes = []; }

        private function finish(ignored:Object):void
        {
            if (!bytes) return;
            var packet:Array = bytes;
            bytes = null;
            try
            {
                var fields:Array = decode(packet).split("|");
                for (var i:int = 0; i < fields.length; i++)
                    fields[i] = fields[i].replace(/%7C/g, "|").replace(/%25/g, "%");
                deliver(fields);
            }
            catch (error:Error)
            {
                CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-wire-rejected");
            }
        }

        private function decode(packet:Array):String
        {
            var text:String = "";
            for (var i:int = 0; i < packet.length;)
            {
                var code:int = packet[i++];
                if (code < 128) text += String.fromCharCode(code);
                else
                {
                    if (code < 194 || code > 244) throw new Error("Unexpected UTF-8 lead byte");
                    var remaining:int = code < 224 ? 1 : code < 240 ? 2 : 3;
                    if (i + remaining > packet.length) throw new Error("Incomplete UTF-8 sequence");
                    code &= (1 << (6 - remaining)) - 1;
                    while (remaining--)
                    {
                        var next:int = packet[i++];
                        if ((next & 192) != 128) throw new Error("Unexpected UTF-8 continuation");
                        code = (code << 6) | (next & 63);
                    }
                    if (code < 65536) text += String.fromCharCode(code);
                    else
                    {
                        code -= 65536;
                        text += String.fromCharCode(55296 | (code >> 10), 56320 | (code & 1023));
                    }
                }
            }
            return text;
        }
    }
}
