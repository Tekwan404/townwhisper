package
{
    import olympus.core.widget.WidgetBase;

    [SWF(width="1024", height="768", frameRate="30")]
    public final class SpeechWorkshop extends WidgetBase
    {
        override public function Initialize():void
        {
            super.Initialize();
            mouseEnabled = false;
            mouseChildren = false;

            var first:SpeechBubble = new SpeechBubble();
            first.display("Мира", "Пойдём на крышу? Оттуда видно, как весь район зажигает свет.", false);
            addChild(first);

            var second:SpeechBubble = new SpeechBubble();
            second.x = 65;
            second.y = first.height + 16;
            second.display("Алекс", "Пойдём. Только дай мне захватить куртку.", true);
            addChild(second);
        }
    }
}
