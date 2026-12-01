package
{
    import olympus.core.widget.WidgetBase;
    import olympus.io.CommunicationManager;

    [SWF(width="1024", height="768", frameRate="30")]
    public final class TownwhisperGfxProbe extends WidgetBase
    {
        private static const READY_COMMAND:String = "townwhisper.gfx_probe";
        private static const PING_MESSAGE:String = "TownwhisperGfxProbePing";

        override public function Initialize():void
        {
            super.Initialize();
            mouseEnabled = false;
            mouseChildren = false;
            CommunicationManager.AddMessageListenerByName(PING_MESSAGE, onPing, "TownwhisperGfxProbe");
            drawMarker(0x7142A1);
            CommunicationManager.PostServerCommand(READY_COMMAND, "initialized");
        }

        private function onPing(payload:Object):void
        {
            drawMarker(0x217052);
            CommunicationManager.PostServerCommand(READY_COMMAND, "roundtrip");
        }

        private function drawMarker(accent:uint):void
        {
            graphics.clear();
            graphics.lineStyle(2, 0xFFF1DE);
            graphics.beginFill(accent);
            graphics.drawRoundRect(0, 0, 128, 62, 18);
            graphics.endFill();
            graphics.lineStyle();
            graphics.beginFill(0xFFF1DE);
            graphics.moveTo(64, 13);
            graphics.lineTo(81, 31);
            graphics.lineTo(64, 49);
            graphics.lineTo(47, 31);
            graphics.lineTo(64, 13);
            graphics.endFill();
        }
    }
}
