package
{
    internal final class TownwhisperNavigation
    {
        private static var stack:Array = [];

        public static function push(screenId:String, simId:String = "", filter:String = "all", page:int = 0):void
        {
            if (stack.length > 0)
            {
                var top:Object = stack[stack.length - 1];
                if (top.screenId == screenId && top.simId == simId)
                {
                    top.filter = filter;
                    top.page = page;
                    return;
                }
            }
            stack.push({screenId:screenId, simId:simId, filter:filter, page:page});
            if (stack.length > 16) stack.shift();
        }

        public static function pop():Object
        {
            if (stack.length <= 1)
            {
                stack = [];
                return null;
            }
            stack.pop();
            return stack[stack.length - 1];
        }

        public static function current():Object
        {
            return stack.length > 0 ? stack[stack.length - 1] : null;
        }

        public static function clear():void
        {
            stack = [];
        }

        public static function depth():int
        {
            return stack.length;
        }
    }
}
