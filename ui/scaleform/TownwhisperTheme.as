package
{
    import flash.display.Graphics;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.text.TextFormat;

    internal final class TownwhisperTheme
    {
        private static const GAME_TEXT_FONT:String = "$TextFont";
        public static const PANEL:uint = 0x192B37;
        public static const SURFACE:uint = 0x243E4C;
        public static const FIELD:uint = 0x12242E;
        public static const INK:uint = 0xFBF4E9;
        public static const MUTED:uint = 0xBBD0D1;
        public static const GOLD:uint = 0xF3CF8A;
        public static const EDGE:uint = 0x789C9C;
        public static const ERROR:uint = 0xFFA398;
        public static const BUTTON:uint = 0x355D57;
        public static const HOVER:uint = 0x44736A;
        public static const PRESSED:uint = 0x294841;
        public static const EMOTIONS:Object = {
            joy:[0x884927,0xF9DEC1], sadness:[0x47638A,0xDDEAF6], anger:[0x9D3A45,0xFFE0E5],
            flirt:[0xA13D70,0xFFE0ED], embarrassment:[0x974D48,0xFFDFD4], fear:[0x5F568D,0xE8E2FF],
            boredom:[0x46645C,0xE0F1E9], surprise:[0x925420,0xFFF0C8], neutral:[0x54635E,0xF6EFE0]
        };

        public static function formatText(field:TextField, size:Number, color:uint):void
        {
            field.embedFonts = true;
            field.defaultTextFormat = new TextFormat(GAME_TEXT_FONT, size, color);
        }

        public static function panel(owner:Sprite, width:Number, height:Number):void
        {
            owner.graphics.clear();
            owner.graphics.lineStyle(1, EDGE);
            owner.graphics.beginFill(PANEL);
            owner.graphics.drawRoundRect(0, 0, width, height, 40);
            owner.graphics.endFill();
            owner.filters = [new DropShadowFilter(8, 90, 0x111C24, .55, 16, 16)];
        }

        public static function button(owner:Sprite, x:Number, y:Number, width:Number, height:Number,
                                      callback:Function, selected:Boolean = false, base:uint = BUTTON):Sprite
        {
            var item:Sprite = new Sprite();
            item.x = x; item.y = y; item.buttonMode = true; item.mouseChildren = false;
            paint(item.graphics, width, height, base, selected);
            item.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void {
                paint(item.graphics, width, height, HOVER, selected);
            });
            item.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void {
                paint(item.graphics, width, height, base, selected);
            });
            item.addEventListener(MouseEvent.MOUSE_DOWN, function(e:MouseEvent):void {
                paint(item.graphics, width, height, PRESSED, selected);
            });
            item.addEventListener(MouseEvent.MOUSE_UP, function(e:MouseEvent):void {
                paint(item.graphics, width, height, HOVER, selected);
            });
            item.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { callback(); });
            owner.addChild(item);
            return item;
        }

        private static function paint(g:Graphics, width:Number, height:Number, color:uint, selected:Boolean):void
        {
            g.clear();
            g.lineStyle(1, selected ? GOLD : EDGE, selected ? .95 : .55);
            g.beginFill(color);
            g.drawRoundRect(0, 0, width, height, 24);
            g.endFill();
        }
    }
}
