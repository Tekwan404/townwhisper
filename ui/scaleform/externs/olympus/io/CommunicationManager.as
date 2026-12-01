package olympus.io
{
    public class CommunicationManager
    {
        public static function PostServerCommand(command:String, ... args):Object { return null; }
        public static function CallGameService(name:String, args:Object = null, optional:Boolean = false):Object { return null; }
        public static function AddMessageListenerByName(
            name:String, listener:Function, widget:String, valueClass:Class = null
        ):Boolean { return false; }
    }
}
