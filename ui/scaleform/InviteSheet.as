package
{
    import flash.display.Sprite;

    internal final class InviteSheet extends Sprite
    {
        private var locked:Boolean = false;

        public function InviteSheet(width:Number, title:String, detail:String, statusText:String,
                                    onAccept:Function, onDecline:Function, onLater:Function = null)
        {
            super();
            var pal:Object = TownwhisperTheme.palette;
            TownwhisperComponents.drawCard(this, 0, 0, width, 128, 16, TownwhisperTheme.GOLD_COLOR, .97);
            MessengerVisuals.box(graphics, 12, 0, width - 24, 3, 2, TownwhisperTheme.GOLD_COLOR);

            MessengerVisuals.fit(MessengerVisuals.label(this, title, 14, 10, width - 28, 14, TownwhisperTheme.GOLD_COLOR, false, true), title);
            MessengerVisuals.label(this, detail, 14, 32, width - 28, 12, TownwhisperTheme.INK_COLOR, true);
            if (statusText)
                TownwhisperComponents.statusPill(this, 14, 66, width - 28, 20, statusText, uint(pal.field), TownwhisperTheme.MUTED_COLOR);

            var bw:int = onLater != null ? Math.floor((width - 40) / 3) : Math.floor((width - 34) / 2);
            TownwhisperComponents.primaryButton(this, 14, 94, bw, 26, "Принять", function():void {
                if (locked) return;
                locked = true;
                if (onAccept != null) onAccept();
            });
            TownwhisperComponents.ghostButton(this, 20 + bw, 94, bw, 26, "Отклонить", function():void {
                if (locked) return;
                locked = true;
                if (onDecline != null) onDecline();
            }, false);
            if (onLater != null)
            {
                TownwhisperComponents.ghostButton(this, 26 + bw * 2, 94, bw, 26, "Позже", function():void {
                    if (locked) return;
                    if (onLater != null) onLater();
                }, false);
            }
        }
    }
}
