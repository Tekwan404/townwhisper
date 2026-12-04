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
        public static const SCREEN_TOP:int = 25;

        public static function frame():Shape
        {
            var shell:Shape = new Shape();
            var g:Graphics = shell.graphics;
            var look:Object = TownwhisperTheme.palette;
            var metal:Matrix = new Matrix();
            metal.createGradientBox(WIDTH, HEIGHT, Math.PI * .34);
            MessengerVisuals.box(g, 0, 110, 8, 41, 5, look.edge);
            MessengerVisuals.box(g, 0, 163, 8, 26, 5, look.edge);
            MessengerVisuals.box(g, WIDTH - 8, 132, 8, 47, 5, look.edge);
            g.lineStyle(1, look.edge, .85);
            g.beginGradientFill(GradientType.LINEAR, [look.edge, look.shell, look.edge],
                                [1, 1, 1], [0, 112, 255], metal);
            g.drawRoundRect(3, 0, WIDTH - 6, HEIGHT, 42);
            g.endFill();
            g.lineStyle();
            MessengerVisuals.box(g, 7, 4, WIDTH - 14, HEIGHT - 8, 37, 0x101719);
            g.beginGradientFill(GradientType.LINEAR, look.gradient, [1, 1, 1], [0, 126, 255], metal);
            g.drawRoundRect(10, SCREEN_TOP, WIDTH - 20, MessengerVisuals.HEIGHT, 26);
            g.endFill();
            g.lineStyle(1, 0xFFFFFF, .16);
            g.moveTo(20, 24);
            g.lineTo(WIDTH - 20, 24);
            g.lineStyle();
            MessengerVisuals.box(g, 173, 11, 34, 3, 3, look.edge);
            g.beginFill(0x567078);
            g.drawCircle(215, 12.5, 2.5);
            g.endFill();
            shell.filters = [new DropShadowFilter(7, 90, 0x101626, .65, 16, 16)];
            return shell;
        }

        public static function glyph(kind:String):Shape
        {
            var icon:Shape = new Shape();
            var g:Graphics = icon.graphics;
            var gold:uint = TownwhisperTheme.GOLD;
            var white:uint = TownwhisperTheme.INK;
            if (kind == "inbox")
            {
                MessengerVisuals.box(g, 2, 6, 25, 16, 8, gold);
                g.beginFill(gold);
                g.moveTo(9, 20); g.lineTo(7, 27); g.lineTo(17, 21); g.endFill();
                MessengerVisuals.box(g, 12, 1, 21, 15, 8, white);
                MessengerVisuals.box(g, 17, 7, 11, 2, 2, TownwhisperTheme.FIELD);
            }
            else if (kind == "contacts")
            {
                g.beginFill(gold);
                g.drawCircle(24, 10, 4);
                g.endFill();
                MessengerVisuals.box(g, 17, 16, 15, 9, 6, gold);
                g.beginFill(white);
                g.drawCircle(12, 8, 6);
                g.endFill();
                MessengerVisuals.box(g, 2, 16, 20, 12, 9, white);
            }
            else
            {
                for (var index:int = 0; index < 3; index++)
                {
                    var y:int = 5 + index * 9;
                    MessengerVisuals.box(g, 3, y, 28, 2, 2, white);
                    g.beginFill(index == 1 ? gold : white);
                    g.drawCircle(index == 1 ? 22 : 13, y + 1, 4);
                    g.endFill();
                }
            }
            return icon;
        }
    }
}
