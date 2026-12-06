package
{
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Shape;
    import flash.geom.Matrix;
    import flash.filters.DropShadowFilter;

    internal final class PhoneBody
    {
        public static const WIDTH:int = 380;
        public static const HEIGHT:int = 618;
        public static const SCREEN_TOP:int = 26;

        public static function frame():Shape
        {
            var shell:Shape = new Shape();
            var g:Graphics = shell.graphics;
            var look:Object = TownwhisperTheme.palette;
            var metal:Matrix = new Matrix();
            metal.createGradientBox(WIDTH, HEIGHT, Math.PI * .34);

            // Side hardware keys
            MessengerVisuals.box(g, 0, 108, 6, 38, 4, uint(look.edge), .7);
            MessengerVisuals.box(g, 0, 158, 6, 26, 4, uint(look.edge), .7);
            MessengerVisuals.box(g, WIDTH - 6, 130, 6, 46, 4, uint(look.edge), .7);

            // Anodized outer frame
            g.lineStyle(1, uint(look.edge), .65);
            g.beginGradientFill(GradientType.LINEAR, [uint(look.edge), uint(look.shell), uint(look.edge)],
                                [1, 1, 1], [0, 120, 255], metal);
            g.drawRoundRect(3, 0, WIDTH - 6, HEIGHT, 40);
            g.endFill();
            g.lineStyle();

            // Inner bezel
            MessengerVisuals.box(g, 7, 4, WIDTH - 14, HEIGHT - 8, 35, 0x0E1517);

            // Screen viewport surface
            g.beginGradientFill(GradientType.LINEAR, look.gradient, [1, 1, 1], [0, 126, 255], metal);
            g.drawRoundRect(10, SCREEN_TOP, WIDTH - 20, MessengerVisuals.HEIGHT, 28);
            g.endFill();

            // Subtle top specular highlight
            g.lineStyle(1, 0xFFFFFF, .12);
            g.moveTo(24, 25);
            g.lineTo(WIDTH - 24, 25);
            g.lineStyle();

            shell.filters = [new DropShadowFilter(8, 90, 0x0B1018, .62, 16, 16)];
            return shell;
        }

        public static function appGlyph(kind:String, color:uint = 0xFBF4E9):Shape
        {
            var icon:Shape = new Shape();
            var g:Graphics = icon.graphics;
            var gold:uint = TownwhisperTheme.GOLD;

            if (kind == "inbox")
            {
                g.lineStyle(2, color, 1, true);
                g.drawRoundRect(3, 5, 18, 13, 5);
                g.moveTo(7, 18); g.lineTo(5, 22); g.lineTo(12, 18);
                g.lineStyle();
                MessengerVisuals.box(g, 7, 9, 10, 2, 1, gold);
                MessengerVisuals.box(g, 7, 13, 6, 2, 1, color);
            }
            else if (kind == "contacts")
            {
                g.beginFill(color);
                g.drawCircle(10, 8, 3.8);
                g.drawRoundRect(4, 13.5, 12, 7, 5);
                g.endFill();
                g.beginFill(gold);
                g.drawCircle(17.5, 9.5, 2.7);
                g.drawRoundRect(14, 14, 7, 6, 4);
                g.endFill();
            }
            else if (kind == "settings" || kind == "ui_config")
            {
                g.lineStyle(2, color, 1, true);
                g.moveTo(4, 7); g.lineTo(20, 7);
                g.moveTo(4, 12); g.lineTo(20, 12);
                g.moveTo(4, 17); g.lineTo(20, 17);
                g.lineStyle();
                g.beginFill(gold);
                g.drawCircle(9, 7, 2.6);
                g.drawCircle(15, 12, 2.6);
                g.drawCircle(10, 17, 2.6);
                g.endFill();
            }
            else if (kind == "feed")
            {
                g.lineStyle(1.8, color, 1, true);
                g.drawRoundRect(4, 4, 16, 16, 4);
                g.moveTo(7, 9); g.lineTo(17, 9);
                g.moveTo(7, 13); g.lineTo(15, 13);
                g.moveTo(7, 16.5); g.lineTo(12, 16.5);
                g.lineStyle();
                g.beginFill(gold);
                g.drawCircle(17, 16, 2);
                g.endFill();
            }
            else if (kind == "tree")
            {
                g.lineStyle(1.6, color, .9, true);
                g.moveTo(12, 7); g.lineTo(6, 17);
                g.moveTo(12, 7); g.lineTo(18, 17);
                g.lineStyle();
                g.beginFill(gold);
                g.drawCircle(12, 6.5, 3);
                g.endFill();
                g.beginFill(color);
                g.drawCircle(6, 17, 2.6);
                g.drawCircle(18, 17, 2.6);
                g.endFill();
            }
            else if (kind == "memory")
            {
                g.lineStyle(1.8, color, 1, true);
                g.moveTo(6, 4); g.lineTo(18, 4); g.lineTo(18, 20);
                g.lineTo(12, 16); g.lineTo(6, 20); g.lineTo(6, 4);
                g.lineStyle();
                MessengerVisuals.box(g, 9, 8, 6, 2, 1, gold);
            }
            else if (kind == "sim")
            {
                g.lineStyle(1.8, color, 1, true);
                g.drawCircle(12, 8.5, 3.8);
                g.moveTo(5, 19.5);
                g.curveTo(12, 13, 19, 19.5);
                g.lineStyle();
                g.beginFill(gold);
                g.drawCircle(18, 6, 2.2);
                g.endFill();
            }
            else if (kind == "coop")
            {
                g.lineStyle(1.8, color, 1, true);
                g.drawCircle(8.5, 10, 3);
                g.drawCircle(15.5, 10, 3);
                g.moveTo(3.5, 19); g.curveTo(8.5, 14, 13, 19);
                g.moveTo(11, 19); g.curveTo(15.5, 14, 20.5, 19);
                g.lineStyle();
            }
            else if (kind == "sound_on" || kind == "sound_off")
            {
                g.beginFill(color);
                g.moveTo(5, 10); g.lineTo(9, 10); g.lineTo(13, 6);
                g.lineTo(13, 18); g.lineTo(9, 14); g.lineTo(5, 14); g.lineTo(5, 10);
                g.endFill();
                if (kind == "sound_on")
                {
                    g.lineStyle(1.6, gold, 1, true);
                    g.moveTo(16, 9); g.curveTo(18.5, 12, 16, 15);
                    g.lineStyle();
                }
                else
                {
                    g.lineStyle(1.8, 0xFF9C91, 1, true);
                    g.moveTo(15, 9); g.lineTo(20, 15);
                    g.moveTo(20, 9); g.lineTo(15, 15);
                    g.lineStyle();
                }
            }
            else if (kind == "status")
            {
                g.lineStyle(1.8, color, .9, true);
                g.moveTo(4, 15); g.lineTo(8, 15); g.lineTo(10.5, 7); g.lineTo(14, 17); g.lineTo(16.5, 12); g.lineTo(20, 12);
                g.lineStyle();
            }
            else
            {
                g.beginFill(color);
                g.drawCircle(12, 12, 4);
                g.endFill();
            }
            return icon;
        }

        public static function glyph(kind:String):Shape
        {
            return appGlyph(kind, TownwhisperTheme.INK);
        }
    }
}
