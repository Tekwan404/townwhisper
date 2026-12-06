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
            dusk: {
                shell:0x131D1A, edge:0x8F7556, gradient:[0x1F3632,0x172B28,0x11201E],
                panel:0x182B28, surface:0x223B36, cardHover:0x2B4842, field:0x11211E,
                accent:0x347061, hover:0x428373, ink:0xFBF4E9, muted:0xAABBB4,
                gold:0xF3CE92, err:0xFF9C91, inkOnAccent:0xFBF4E9, divider:0x35534D
            },
            sunrise: {
                shell:0x2B1E15, edge:0xC9905E, gradient:[0x573525,0x442A1E,0x2E1E17],
                panel:0x3B271E, surface:0x4D3428, cardHover:0x5D4032, field:0x291B15,
                accent:0x9B5A3A, hover:0xAE6A47, ink:0xFBF4E9, muted:0xDECBB9,
                gold:0xF5D29C, err:0xFFA398, inkOnAccent:0xFBF4E9, divider:0x664738
            },
            rain: {
                shell:0x141923, edge:0x7B93B3, gradient:[0x252F40,0x1D2534,0x141A26],
                panel:0x1C2533, surface:0x263345, cardHover:0x304056, field:0x131A24,
                accent:0x4B7096, hover:0x5B83AB, ink:0xEEF4F9, muted:0xA3B4C6,
                gold:0xB8D8F7, err:0xF59C9C, inkOnAccent:0xF7FBFF, divider:0x38485E
            },
            paper: {
                shell:0x2A3631, edge:0xB58D59, gradient:[0xF6EFE4,0xEFE5D5,0xE6D8C3],
                panel:0xFAF5EC, surface:0xEFE6D8, cardHover:0xE5D8C5, field:0xFFFFFF,
                accent:0x2E6B5C, hover:0x3A7E6D, ink:0x1A2521, muted:0x5A6A64,
                gold:0x8C5818, err:0xB63B30, inkOnAccent:0xFFFFFF, divider:0xD7C8B2
            },
            contrast: {
                shell:0x050608, edge:0xFFD452, gradient:[0x0E1218,0x090C10,0x050608],
                panel:0x0C1016, surface:0x171F2A, cardHover:0x222E3E, field:0x07090D,
                accent:0x00A39A, hover:0x18BDB4, ink:0xFFFFFF, muted:0xB8C7D9,
                gold:0xFFD452, err:0xFF6B6B, inkOnAccent:0x050608, divider:0x314054
            }
        };
        public static var themeId:String = "dusk";
        public static var phoneSize:String = "standard";
        public static var bubbleStyle:String = "paper";
        public static const INK:uint = 0xFBF4E9;
        public static const MUTED:uint = 0xAABBB4;
        public static const GOLD:uint = 0xF3CE92;
        public static const ERROR:uint = 0xFF9C91;

        public static function forTheme(id:String):Object
        {
            return PALETTES.hasOwnProperty(id) ? PALETTES[id] : PALETTES.dusk;
        }

        public static function get palette():Object { return forTheme(themeId); }
        public static function get PANEL():uint { return palette.panel; }
        public static function get SURFACE():uint { return palette.surface; }
        public static function get CARD_HOVER():uint { return palette.cardHover; }
        public static function get FIELD():uint { return palette.field; }
        public static function get EDGE():uint { return palette.edge; }
        public static function get ACCENT_COLOR():uint { return palette.accent; }
        public static function get DIVIDER_COLOR():uint { return palette.divider; }
        public static function get INK_COLOR():uint { return uint(palette.ink); }
        public static function get MUTED_COLOR():uint { return uint(palette.muted); }
        public static function get GOLD_COLOR():uint { return uint(palette.gold); }
        public static function get ERROR_COLOR():uint { return uint(palette.err); }
        public static function get INK_ON_ACCENT():uint { return uint(palette.inkOnAccent); }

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

        public static function formatText(field:TextField, size:Number, color:uint, bold:Boolean = false):void
        {
            field.embedFonts = true;
            field.defaultTextFormat = new TextFormat(GAME_TEXT_FONT, size, color, bold);
        }

        public static function panel(owner:Sprite, width:Number, height:Number):void
        {
            owner.graphics.clear();
            owner.graphics.lineStyle(1, EDGE, .48);
            owner.graphics.beginFill(PANEL, .97);
            owner.graphics.drawRoundRect(0, 0, width, height, 28);
            owner.graphics.endFill();
            owner.graphics.lineStyle();
            owner.filters = [new DropShadowFilter(8, 90, 0x090F12, .52, 16, 16)];
        }

        public static function button(owner:Sprite, x:Number, y:Number, width:Number, height:Number,
                                      callback:Function, selected:Boolean = false, base:uint = 0,
                                      radius:Number = -1):Sprite
        {
            var item:Sprite = new Sprite();
            var pal:Object = palette;
            if (!base) base = uint(pal.accent);
            var hoverFill:uint = selected ? uint(pal.hover) : (base == uint(pal.surface) ? uint(pal.cardHover) : withLight(base, 14));
            var pressFill:uint = withLight(base, -12);
            var r:Number = radius >= 0 ? radius : Math.min(16, height * .46);
            item.x = x; item.y = y; item.buttonMode = true; item.mouseChildren = false;
            paint(item.graphics, width, height, base, selected, r, false);
            item.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void {
                paint(item.graphics, width, height, hoverFill, selected, r, false);
            });
            item.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void {
                paint(item.graphics, width, height, base, selected, r, false);
            });
            item.addEventListener(MouseEvent.MOUSE_DOWN, function(e:MouseEvent):void {
                paint(item.graphics, width, height, pressFill, selected, r, true);
            });
            item.addEventListener(MouseEvent.MOUSE_UP, function(e:MouseEvent):void {
                paint(item.graphics, width, height, hoverFill, selected, r, false);
            });
            if (callback != null)
                item.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { callback(); });
            owner.addChild(item);
            return item;
        }

        private static function paint(g:Graphics, width:Number, height:Number, color:uint, selected:Boolean,
                                      radius:Number, pressed:Boolean):void
        {
            g.clear();
            var inset:Number = pressed ? 1 : 0;
            var strokeColor:uint = selected ? GOLD_COLOR : DIVIDER_COLOR;
            var strokeAlpha:Number = selected ? .82 : .38;
            g.lineStyle(1, strokeColor, strokeAlpha);
            g.beginFill(color, 1);
            g.drawRoundRect(0, inset, width, height - inset, radius);
            g.endFill();
            g.lineStyle();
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
