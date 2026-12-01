package gamedata.Gameplay.InteractionMenu
{
    public class InteractionCategory
    {
        public var displayText:Object;
        public var items:Array;
        public function get LoopCategory():InteractionCategory { return null; }
        public function ShouldDisplayNotification():Boolean { return false; }
    }
}
