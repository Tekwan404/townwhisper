package
{
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.filters.DropShadowFilter;
    import flash.geom.Matrix;
    import flash.text.TextField;
    import flash.text.TextFormat;

    internal final class TownwhisperTheme
    {
        private static const GAME_TEXT_FONT:String = "$TextFont";
        private static const PALETTES:Object = {
            dusk: {shell:0x172320, edge:0xA88661, gradient:[0x2B4D48,0x203D3A,0x162D2C],
                   panel:0x1C3330, surface:0x29443F, field:0x142A27, accent:0x366F62, hover:0x477D70,
                   ink:0xFBF4E9, muted:0xD5D0CA, gold:0xF5D29C, err:0xFFA398},
            sunrise: {shell:0x302117, edge:0xDFA16B, gradient:[0x69402D,0x533627,0x382921],
                      panel:0x432E24, surface:0x573A2E, field:0x33231E, accent:0x8B4F38, hover:0x9D6349,
                      ink:0xFBF4E9, muted:0xE4D8CC, gold:0xF5D29C, err:0xFFA398},
            rain: {shell:0x191B2F, edge:0xA89BD3, gradient:[0x3D3A60,0x312F52,0x22253D],
                   panel:0x2B2C46, surface:0x393B59, field:0x222338, accent:0x575180, hover:0x68608F,
                   ink:0xFBF4E9, muted:0xD5D0CA, gold:0xF5D29C, err:0xFFA398},
            paper: {shell:0x2B3A35, edge:0xB88B4E, gradient:[0xF6EFE4,0xEDE3D3,0xE2D5C2],
                    panel:0xFAF5EC, surface:0xEADFD0, field:0xFFFFFF, accent:0x2E6B5C, hover:0x3C7F6E,
                    ink:0x1A2521, muted:0x576761, gold:0x8C5818, err:0xB63B30},
            contrast: {shell:0x050608, edge:0xFFD452, gradient:[0x11151B,0x090C10,0x050608],
                       panel:0x0C1016, surface:0x171F2A, field:0x07090D, accent:0x00A39A, hover:0x19BDB4,
                       ink:0xFFFFFF, muted:0xB8C7D9, gold:0xFFD452, err:0xFF6B6B}
        };
        public static var themeId:String = "dusk";
        public static var phoneSize:String = "standard";
        public static var bubbleStyle:String = "paper";
        public static const INK:uint = 0xFBF4E9;
        public static const MUTED:uint = 0xD5D0CA;
        public static const GOLD:uint = 0xF5D29C;
        public static const ERROR:uint = 0xFFA398;

        public static function forTheme(id:String):Object
        {
            return PALETTES.hasOwnProperty(id) ? PALETTES[id] : PALETTES.dusk;
        }

        public static function get palette():Object { return forTheme(themeId); }
        public static function get PANEL():uint { return palette.panel; }
        public static function get SURFACE():uint { return palette.surface; }
        public static function get FIELD():uint { return palette.field; }
        public static function get EDGE():uint { return palette.edge; }
        public static function get INK_COLOR():uint { return uint(palette.ink || INK); }
        public static function get MUTED_COLOR():uint { return uint(palette.muted || MUTED); }
        public static function get GOLD_COLOR():uint { return uint(palette.gold || GOLD); }
        public static function get ERROR_COLOR():uint { return uint(palette.err || ERROR); }

        public static function sizeRatio(size:String):Number
        {
            return size == "compact" ? .85 : size == "large" ? 1.16 : 1;
        }

        public static function speechPalette(style:String, emotion:String, player:Boolean):Array
        {
            var color:Array = EMOTIONS.hasOwnProperty(emotion) ? EMOTIONS[emotion] : EMOTIONS.neutral;
            var accent:uint = player ? 0x315A52 : color[0];
            if (style == "night") return [accent, 0x172B35, 0xF7F1E8, color[1]];
            if (style == "contrast") return [0x161B1A, 0xFFF9E5, 0x171C1A, 0x231F15];
            return [accent, player ? 0xE7F1E8 : color[1], 0x232A27, accent];
        }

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
                                      callback:Function, selected:Boolean = false, base:uint = 0):Sprite
        {
            var item:Sprite = new Sprite();
            if (!base) base = palette.accent;
            item.x = x; item.y = y; item.buttonMode = true; item.mouseChildren = false;
            paint(item.graphics, width, height, base, selected);
            item.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void {
                paint(item.graphics, width, height, uint(palette.hover), selected);
            });
            item.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void {
                paint(item.graphics, width, height, base, selected);
            });
            item.addEventListener(MouseEvent.MOUSE_DOWN, function(e:MouseEvent):void {
                paint(item.graphics, width, height, FIELD, selected, true);
            });
            item.addEventListener(MouseEvent.MOUSE_UP, function(e:MouseEvent):void {
                paint(item.graphics, width, height, uint(palette.hover), selected);
            });
            item.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { callback(); });
            owner.addChild(item);
            return item;
        }

        private static function paint(g:Graphics, width:Number, height:Number, color:uint, selected:Boolean,
                                      pressed:Boolean = false):void
        {
            g.clear();
            var radius:Number = Math.min(20, height * .64);
            var inset:Number = pressed ? 2 : 0;
            var light:Matrix = new Matrix();
            light.createGradientBox(width, height, Math.PI / 2);
            g.lineStyle(1, selected ? GOLD : EDGE, selected ? .95 : .58);
            g.beginGradientFill(GradientType.LINEAR, [withLight(color, 28), color, withLight(color, -11)],
                                [1, 1, 1], [0, 110, 255], light);
            g.drawRoundRect(0, inset, width, height - inset, radius);
            g.endFill();
            if (!pressed)
            {
                g.lineStyle(1, 0xFFFFFF, .16);
                g.moveTo(radius * .65, 2);
                g.lineTo(width - radius * .65, 2);
            }
        }

        private static function withLight(color:uint, amount:int):uint
        {
            var red:uint = Math.max(0, Math.min(255, (color >> 16) + amount));
            var green:uint = Math.max(0, Math.min(255, ((color >> 8) & 255) + amount));
            var blue:uint = Math.max(0, Math.min(255, (color & 255) + amount));
            return (red << 16) | (green << 8) | blue;
        }
    }
}
