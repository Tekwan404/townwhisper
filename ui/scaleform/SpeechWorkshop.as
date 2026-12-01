package
{
    import flash.events.TimerEvent;
    import flash.utils.Timer;
    import olympus.core.widget.WidgetBase;

    [SWF(width="1024", height="768", frameRate="30")]
    public final class SpeechWorkshop extends WidgetBase
    {
        private var bubble:SpeechBubble;
        private var lifetime:Timer;

        override public function Initialize():void
        {
            super.Initialize();
            mouseEnabled = false;
            mouseChildren = false;

            bubble = new SpeechBubble();
            bubble.x = 0;
            bubble.y = 0;
            addChild(bubble);
            bubble.display("Мира", "Пойдём на крышу? Оттуда видно, как весь район зажигает свет.", false);

            lifetime = new Timer(12000, 1);
            lifetime.addEventListener(TimerEvent.TIMER_COMPLETE, dismiss);
            lifetime.start();
        }

        private function dismiss(event:TimerEvent):void
        {
            lifetime.removeEventListener(TimerEvent.TIMER_COMPLETE, dismiss);
            if (bubble.parent == this)
            {
                removeChild(bubble);
            }
        }
    }
}
