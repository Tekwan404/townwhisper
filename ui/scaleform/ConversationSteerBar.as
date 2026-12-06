package
{
    import flash.display.Sprite;
    import flash.text.TextField;

    internal final class ConversationSteerBar extends Sprite
    {
        private var paused:Boolean = false;
        private var showingThought:Boolean = false;
        private var pauseBtn:Sprite;

        public function ConversationSteerBar(width:Number, hasThought:Boolean, commandState:String,
                                             onPause:Function, onThought:Function, onWhisper:Function)
        {
            super();
            var pal:Object = TownwhisperTheme.palette;
            var barH:Number = commandState ? 52 : 28;
            graphics.lineStyle(1, uint(pal.edge), .6);
            graphics.beginFill(uint(pal.panel), .92);
            graphics.drawRoundRect(0, 0, width, barH, 12);
            graphics.endFill();

            var bw:int = hasThought ? Math.floor((width - 20) / 3) : Math.floor((width - 14) / 2);
            pauseBtn = TownwhisperComponents.actionButton(this, 6, 3, bw, 22, "Пауза", function():void {
                paused = !paused;
                setPauseLabel();
                if (onPause != null) onPause(paused);
            }, false);

            var bx:Number = 6 + bw + 4;
            if (hasThought)
            {
                TownwhisperComponents.actionButton(this, bx, 3, bw, 22, "Мысль", function():void {
                    showingThought = !showingThought;
                    if (onThought != null) onThought(showingThought);
                }, false);
                bx += bw + 4;
            }
            TownwhisperComponents.actionButton(this, bx, 3, bw, 22, "Шепнуть", function():void {
                if (onWhisper != null) onWhisper();
            }, true);

            if (commandState)
            {
                TownwhisperComponents.statusPill(this, 6, 28, width - 12, 20, commandState, uint(pal.surface), TownwhisperTheme.GOLD_COLOR);
            }
        }

        private function setPauseLabel():void
        {
            if (!pauseBtn) return;
            for (var i:int = 0; i < pauseBtn.numChildren; i++)
            {
                var tf:TextField = pauseBtn.getChildAt(i) as TextField;
                if (tf) tf.text = paused ? "Пуск" : "Пауза";
            }
        }
    }
}
