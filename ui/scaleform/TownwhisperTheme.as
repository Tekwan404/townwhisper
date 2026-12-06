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
                shell:0x151F35, edge:0x3C4F78, gradient:[0x1D2B48,0x151F35,0x0F1728],
                panel:0x151F35, surface:0x24314B, cardHover:0x2F3F60, field:0x10182B,
                cardLight:0xF7F4ED, cardLightHover:0xEFEAE0, cardLightInk:0x20283A, cardLightMuted:0x5E6A80,
                accent:0x58DEC9, hover:0x6FEAD7, ink:0xF5F7FA, muted:0x9EB0CE,
                gold:0xF6C976, err:0xB72E46, errLight:0xFDECEF, errDark:0xFF8A9E,
                inkOnAccent:0x121C30, divider:0x334569
            },
            sunrise: {
                shell:0x2E2232, edge:0xA87A74, gradient:[0x4A3346,0x372638,0x251A28],
                panel:0x2E2232, surface:0x423044, cardHover:0x513B54, field:0x221826,
                cardLight:0xFAF4EC, cardLightHover:0xF2E8DC, cardLightInk:0x261F28, cardLightMuted:0x6B5E6E,
                accent:0xF4A66A, hover:0xFFB77F, ink:0xFAF5F0, muted:0xD3BFC6,
                gold:0xF9D58B, err:0xB72E46, errLight:0xFDECEF, errDark:0xFF96A6,
                inkOnAccent:0x23171F, divider:0x5E4760
            },
            rain: {
                shell:0x15202E, edge:0x58769C, gradient:[0x223347,0x192638,0x111A28],
                panel:0x15202E, surface:0x23344A, cardHover:0x2D425C, field:0x101924,
                cardLight:0xF3F6FA, cardLightHover:0xE7EEF6, cardLightInk:0x1B2636, cardLightMuted:0x586A80,
                accent:0x6EC6F5, hover:0x88D2FA, ink:0xF2F7FC, muted:0x9DB2C9,
                gold:0xB8DCFA, err:0xB72E46, errLight:0xFDECEF, errDark:0xFF8F9E,
                inkOnAccent:0x111D2B, divider:0x364C68
            },
            paper: {
                shell:0x24314B, edge:0x8C9BB8, gradient:[0xF7F4ED,0xEFEAE0,0xE6DFD2],
                panel:0xF7F4ED, surface:0xEAE4D8, cardHover:0xDFD7C8, field:0xFFFFFF,
                cardLight:0xFFFFFF, cardLightHover:0xF4F0E8, cardLightInk:0x20283A, cardLightMuted:0x5E6A80,
                accent:0x2E8C7D, hover:0x39A190, ink:0x20283A, muted:0x5E6A80,
                gold:0x9A661A, err:0xB72E46, errLight:0xFDECEF, errDark:0xB72E46,
                inkOnAccent:0xFFFFFF, divider:0xCFC6B6
            },
            contrast: {
                shell:0x070A12, edge:0xFFD452, gradient:[0x101624,0x0A0E18,0x06080E],
                panel:0x0A0E18, surface:0x182133, cardHover:0x23304A, field:0x060910,
                cardLight:0xFFFDF7, cardLightHover:0xF2EFE4, cardLightInk:0x0B0F1A, cardLightMuted:0x3C4659,
                accent:0x58DEC9, hover:0x7AF0DE, ink:0xFFFFFF, muted:0xC2D0E6,
                gold:0xFFD452, err:0xB72E46, errLight:0xFFE6EA, errDark:0xFF7086,
                inkOnAccent:0x070A12, divider:0x3B4C6B
            }
        };
        public static var themeId:String = "dusk";
        public static var phoneSize:String = "standard";
        public static var bubbleStyle:String = "paper";
        public static var effectsEnabled:Boolean = true;
        public static const INK:uint = 0xF5F7FA;
        public static const MUTED:uint = 0x9EB0CE;
        public static const GOLD:uint = 0xF6C976;
        public static const ERROR:uint = 0xFF8A9E;

        public static function forTheme(id:String):Object
        {
            return PALETTES.hasOwnProperty(id) ? PALETTES[id] : PALETTES.dusk;
        }

        public static function get palette():Object { return forTheme(themeId); }
        public static function get SHELL():uint { return uint(palette.shell); }
        public static function get PANEL():uint { return uint(palette.panel); }
        public static function get SURFACE():uint { return uint(palette.surface); }
        public static function get CARD_HOVER():uint { return uint(palette.cardHover); }
        public static function get CARD_LIGHT():uint { return uint(palette.cardLight); }
        public static function get CARD_LIGHT_HOVER():uint { return uint(palette.cardLightHover); }
        public static function get CARD_LIGHT_INK():uint { return uint(palette.cardLightInk); }
        public static function get CARD_LIGHT_MUTED():uint { return uint(palette.cardLightMuted); }
        public static function get FIELD():uint { return uint(palette.field); }
        public static function get EDGE():uint { return uint(palette.edge); }
        public static function get ACCENT_COLOR():uint { return uint(palette.accent); }
        public static function get DIVIDER_COLOR():uint { return uint(palette.divider); }
        public static function get INK_COLOR():uint { return uint(palette.ink); }
        public static function get MUTED_COLOR():uint { return uint(palette.muted); }
        public static function get GOLD_COLOR():uint { return uint(palette.gold); }
        public static function get ERROR_COLOR():uint { return uint(palette.errDark); }
        public static function get ERROR_ON_LIGHT():uint { return uint(palette.err); }
        public static function get ERROR_LIGHT_BG():uint { return uint(palette.errLight); }
        public static function get INK_ON_ACCENT():uint { return uint(palette.inkOnAccent); }

        public static function sizeRatio(size:String):Number
        {
            return size == "compact" ? .85 : size == "large" ? 1.16 : 1;
        }

        public static function speechPalette(style:String, emotion:String, player:Boolean):Array
        {
            var color:Array = EMOTIONS.hasOwnProperty(emotion) ? EMOTIONS[emotion] : EMOTIONS.neutral;
            var accent:uint = player ? 0x257A70 : color[0];
            if (style == "night") return [accent, 0x151F35, 0xF5F7FA, color[1]];
            if (style == "contrast") return [0x151F35, 0xFFFDF7, 0x0B0F1A, 0x20283A];
            return [accent, player ? 0xE7F8F5 : 0xF7F4ED, 0x20283A, accent];
        }

        public static const EMOTIONS:Object = {
            joy:[0x2D8E6E,0xF7F4ED], sadness:[0x3F6194,0xF2F5FA], anger:[0xB72E46,0xFDF2F4],
            flirt:[0xB8467A,0xFDF2F7], embarrassment:[0xA8574E,0xFCF4F1], fear:[0x5B5294,0xF4F2FC],
            boredom:[0x51687D,0xF3F5F8], surprise:[0xB87324,0xFCF7EE], neutral:[0x3B5378,0xF7F4ED]
        };

        public static function formatText(field:TextField, size:Number, color:uint, bold:Boolean = false):void
        {
            field.embedFonts = true;
            field.defaultTextFormat = new TextFormat(GAME_TEXT_FONT, size, color, bold);
        }

        public static function panel(owner:Sprite, width:Number, height:Number):void
        {
            owner.graphics.clear();
            var m:Matrix = new Matrix();
            m.createGradientBox(width, height, Math.PI * .5);
            owner.graphics.lineStyle(1.2, EDGE, .62);
            owner.graphics.beginGradientFill(GradientType.LINEAR, [withLight(SHELL, 14), SHELL], [1, 1], [0, 255], m);
            owner.graphics.drawRoundRect(0, 0, width, height, 22);
            owner.graphics.endFill();
            // Subtle top specular highlight
            owner.graphics.lineStyle(1, 0xFFFFFF, .18);
            owner.graphics.moveTo(22, 1.5);
            owner.graphics.lineTo(width - 22, 1.5);
            owner.graphics.lineStyle();
            owner.filters = [new DropShadowFilter(10, 90, 0x060A14, .58, 20, 20)];
        }

        public static function button(owner:Sprite, x:Number, y:Number, width:Number, height:Number,
                                      callback:Function, selected:Boolean = false, base:uint = 0,
                                      radius:Number = -1):Sprite
        {
            var item:Sprite = new Sprite();
            var pal:Object = palette;
            if (!base) base = uint(pal.accent);
            var isPrimary:Boolean = base == uint(pal.accent);
            var hoverFill:uint = isPrimary ? uint(pal.hover) :
                (base == uint(pal.cardLight) ? uint(pal.cardLightHover) :
                (base == uint(pal.surface) ? uint(pal.cardHover) : withLight(base, 14)));
            var pressFill:uint = withLight(base, -14);
            var r:Number = radius >= 0 ? radius : Math.min(12, height * .42);
            item.x = x; item.y = y; item.buttonMode = true; item.mouseChildren = false;
            paint(item.graphics, width, height, base, selected, r, false, isPrimary);
            item.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void {
                paint(item.graphics, width, height, hoverFill, selected, r, false, isPrimary);
            });
            item.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void {
                paint(item.graphics, width, height, base, selected, r, false, isPrimary);
            });
            item.addEventListener(MouseEvent.MOUSE_DOWN, function(e:MouseEvent):void {
                paint(item.graphics, width, height, pressFill, selected, r, true, isPrimary);
            });
            item.addEventListener(MouseEvent.MOUSE_UP, function(e:MouseEvent):void {
                paint(item.graphics, width, height, hoverFill, selected, r, false, isPrimary);
            });
            if (callback != null)
                item.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { callback(); });
            owner.addChild(item);
            return item;
        }

        private static function paint(g:Graphics, width:Number, height:Number, color:uint, selected:Boolean,
                                      radius:Number, pressed:Boolean, isPrimary:Boolean):void
        {
            g.clear();
            var inset:Number = pressed ? 2 : 0;
            var m:Matrix = new Matrix();
            m.createGradientBox(width, height, Math.PI * .5);
            var strokeColor:uint = isPrimary ? 0xA8F6EA : (selected ? ACCENT_COLOR : DIVIDER_COLOR);
            var strokeAlpha:Number = isPrimary ? .55 : (selected ? .85 : .40);
            g.lineStyle(1, strokeColor, strokeAlpha);
            g.beginGradientFill(GradientType.LINEAR, [withLight(color, isPrimary ? 16 : 8), color], [1, 1], [0, 255], m);
            g.drawRoundRect(0, inset, width, height - inset, radius);
            g.endFill();
            if (!pressed && isPrimary)
            {
                g.lineStyle(1, 0xFFFFFF, .35);
                g.moveTo(Math.min(radius, 10), 1.5);
                g.lineTo(width - Math.min(radius, 10), 1.5);
            }
            g.lineStyle();
        }

        public static function withLight(color:uint, amount:int):uint
        {
            var red:uint = Math.max(0, Math.min(255, (color >> 16) + amount));
            var green:uint = Math.max(0, Math.min(255, ((color >> 8) & 255) + amount));
            var blue:uint = Math.max(0, Math.min(255, (color & 255) + amount));
            return (red << 16) | (green << 8) | blue;
        }
    }
}
