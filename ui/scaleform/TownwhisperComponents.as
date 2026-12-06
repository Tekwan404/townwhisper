package
{
    import flash.display.DisplayObjectContainer;
    import flash.display.Sprite;
    import flash.text.TextField;
    import flash.text.TextFormat;

    internal final class TownwhisperComponents
    {
        public static function clearContainer(container:DisplayObjectContainer):void
        {
            while (container && container.numChildren > 0)
                container.removeChildAt(container.numChildren - 1);
        }

        public static function drawCard(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                        radius:Number = 14, borderColor:uint = 0):void
        {
            var pal:Object = TownwhisperTheme.palette;
            var stroke:uint = borderColor ? borderColor : uint(pal.edge);
            owner.graphics.lineStyle(1, stroke, borderColor ? .85 : .42);
            owner.graphics.beginFill(uint(pal.surface), .94);
            owner.graphics.drawRoundRect(x, y, w, h, radius);
            owner.graphics.endFill();
            owner.graphics.lineStyle();
        }

        public static function actionButton(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                            title:String, onClick:Function, active:Boolean = false):Sprite
        {
            var pal:Object = TownwhisperTheme.palette;
            var tint:uint = active ? uint(pal.accent) : uint(pal.surface);
            var btn:Sprite = TownwhisperTheme.button(owner, x, y, w, h, onClick, active, tint);
            var tf:TextField = MessengerVisuals.label(btn, title, 4, Math.max(2, (h - 18) / 2), w - 8, 13, TownwhisperTheme.INK_COLOR);
            var fmt:TextFormat = tf.defaultTextFormat;
            fmt.align = "center";
            tf.defaultTextFormat = fmt;
            tf.setTextFormat(fmt);
            tf.text = title;
            return btn;
        }

        public static function statusPill(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                          label:String, tint:uint, inkColor:uint):Sprite
        {
            var pill:Sprite = new Sprite();
            pill.x = x;
            pill.y = y;
            MessengerVisuals.box(pill.graphics, 0, 0, w, h, Math.min(14, h * .5), tint);
            owner.addChild(pill);
            var tf:TextField = MessengerVisuals.label(pill, label, 6, Math.max(1, (h - 15) / 2), w - 12, 11, inkColor);
            var fmt:TextFormat = tf.defaultTextFormat;
            fmt.align = "center";
            tf.defaultTextFormat = fmt;
            tf.setTextFormat(fmt);
            tf.text = label;
            return pill;
        }

        public static function confirmBar(owner:Sprite, x:Number, y:Number, w:Number, promptText:String,
                                          confirmLabel:String, onConfirm:Function, onCancel:Function):void
        {
            drawCard(owner, x, y, w, 66, 12, TownwhisperTheme.ERROR_COLOR);
            MessengerVisuals.fit(MessengerVisuals.label(owner, promptText, x + 10, y + 7, w - 20, 12, TownwhisperTheme.ERROR_COLOR), promptText);
            actionButton(owner, x + 10, y + 32, Math.floor((w - 28) / 2), 26, confirmLabel, onConfirm, true);
            actionButton(owner, x + 18 + Math.floor((w - 28) / 2), y + 32, Math.floor((w - 28) / 2), 26, "Отмена", onCancel, false);
        }
    }
}
