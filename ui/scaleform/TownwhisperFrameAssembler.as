package
{
    import flash.utils.getTimer;

    internal final class TownwhisperFrameAssembler
    {
        private static var buffers:Object = {};
        private static const EXPIRY_MS:int = 15000;

        public static function push(screenId:String, revision:int, requestId:String,
                                    partIdx:int, partCount:int, payload:String):String
        {
            if (partCount <= 1) return payload;
            if (partCount > 32 || partIdx < 0 || partIdx >= partCount) return null;

            var key:String = screenId + ":" + revision + ":" + requestId;
            var now:int = getTimer();
            purgeExpired(now);

            var entry:Object = buffers[key];
            if (!entry || entry.partCount != partCount)
            {
                entry = {partCount:partCount, parts:[], received:0, updatedAt:now};
                buffers[key] = entry;
            }
            if (entry.parts[partIdx] === undefined) entry.received++;
            entry.parts[partIdx] = payload;
            entry.updatedAt = now;

            if (entry.received < partCount) return null;
            var joined:String = "";
            for (var i:int = 0; i < partCount; i++)
            {
                if (entry.parts[i] === undefined) return null;
                joined += String(entry.parts[i]);
            }
            delete buffers[key];
            return joined;
        }

        private static function purgeExpired(now:int):void
        {
            for (var k:String in buffers)
                if (now - int(buffers[k].updatedAt) > EXPIRY_MS)
                    delete buffers[k];
        }

        public static function clear():void
        {
            buffers = {};
        }
    }
}
