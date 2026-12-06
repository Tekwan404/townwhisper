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
            var hasCmd:Boolean = Boolean(commandState && commandState.length > 0);
            var barH:Number = hasCmd ? 54 : 30;
            graphics.lineStyle(1, uint(pal.divider), .52);
            graphics.beginFill(uint(pal.panel), .90);
            graphics.drawRoundRect(0, 0, width, barH, 12);
            graphics.endFill();
            graphics.lineStyle();

            var bw:int = hasThought ? Math.floor((width - 20) / 3) : Math.floor((width - 14) / 2);
            pauseBtn = TownwhisperComponents.ghostButton(this, 6, 4, bw, 22, "⏸ Пауза", function():void {
                paused = !paused;
                setPauseLabel();
                if (onPause != null) onPause(paused);
            }, false);

            var bx:Number = 6 + bw + 4;
            if (hasThought)
            {
                TownwhisperComponents.ghostButton(this, bx, 4, bw, 22, "💭 Мысль", function():void {
                    showingThought = !showingThought;
                    if (onThought != null) onThought(showingThought);
                }, false);
                bx += bw + 4;
            }
            TownwhisperComponents.primaryButton(this, bx, 4, bw, 22, "Ответить", function():void {
                if (onWhisper != null) onWhisper();
            });

            if (hasCmd)
            {
                // Distinct system/world action status strip visually separate from the Sim's dialogue
                graphics.lineStyle(1, TownwhisperTheme.GOLD_COLOR, .48);
                MessengerVisuals.box(graphics, 6, 30, width - 12, 20, 8, uint(pal.field), .96);
                graphics.lineStyle();
                MessengerVisuals.box(graphics, 12, 37, 6, 6, 6, TownwhisperTheme.GOLD_COLOR);
                MessengerVisuals.fit(
                    MessengerVisuals.label(this, "", 22, 32, width - 34, 11, TownwhisperTheme.GOLD_COLOR, false, true),
                    "ДЕЙСТВИЕ · " + commandState
                );
            }
        }

        private function setPauseLabel():void
        {
            if (!pauseBtn) return;
            for (var i:int = 0; i < pauseBtn.numChildren; i++)
            {
                var tf:TextField = pauseBtn.getChildAt(i) as TextField;
                if (tf) tf.text = paused ? "▶ Пуск" : "⏸ Пауза";
            }
        }
    }
}
