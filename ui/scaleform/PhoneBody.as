package
{
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.filters.DropShadowFilter;
    import flash.geom.Matrix;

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
            metal.createGradientBox(WIDTH, HEIGHT, Math.PI * .32);

            // Side hardware buttons
            MessengerVisuals.box(g, 0, 108, 6, 38, 4, uint(look.edge), .85);
            MessengerVisuals.box(g, 0, 158, 6, 26, 4, uint(look.edge), .85);
            MessengerVisuals.box(g, WIDTH - 6, 130, 6, 46, 4, uint(look.edge), .85);

            // Outer Night-Blue / anodized metallic shell
            g.lineStyle(1.4, uint(look.edge), .78);
            g.beginGradientFill(GradientType.LINEAR,
                [TownwhisperTheme.withLight(uint(look.shell), 24), uint(look.shell), TownwhisperTheme.withLight(uint(look.shell), -8)],
                [1, 1, 1], [0, 128, 255], metal);
            g.drawRoundRect(3, 0, WIDTH - 6, HEIGHT, 40);
            g.endFill();
            g.lineStyle();

            // Dark inner bezel
            MessengerVisuals.box(g, 7, 4, WIDTH - 14, HEIGHT - 8, 35, 0x0B111F);

            // Screen viewport surface
            g.beginGradientFill(GradientType.LINEAR, look.gradient, [1, 1, 1], [0, 126, 255], metal);
            g.drawRoundRect(10, SCREEN_TOP, WIDTH - 20, MessengerVisuals.HEIGHT, 26);
            g.endFill();

            // Soft top specular gleam
            g.lineStyle(1, 0xFFFFFF, .22);
            g.moveTo(28, 2);
            g.lineTo(WIDTH - 28, 2);
            g.lineStyle();

            shell.filters = [new DropShadowFilter(10, 90, 0x050914, .68, 18, 18)];
            return shell;
        }

        /**
         * Glossy toy-volume squircle app icon (top-left light, soft gradient, specular highlight, shadow).
         */
        public static function toyAppIcon(kind:String, topColor:uint, bottomColor:uint, size:Number = 46):Sprite
        {
            var icon:Sprite = new Sprite();
            icon.mouseEnabled = icon.mouseChildren = false;
            var g:Graphics = icon.graphics;
            var m:Matrix = new Matrix();
            m.createGradientBox(size, size, Math.PI * .38);
            var r:Number = Math.round(size * .32);

            g.lineStyle(1, 0xFFFFFF, .26);
            g.beginGradientFill(GradientType.LINEAR, [topColor, bottomColor], [1, 1], [0, 255], m);
            g.drawRoundRect(0, 0, size, size, r);
            g.endFill();
            g.lineStyle();

            // Soft upper specular pill sheen (toy volume)
            g.beginFill(0xFFFFFF, .22);
            g.drawRoundRect(4, 3, size - 8, size * .36, r * .75);
            g.endFill();

            var sym:Shape = appGlyph(kind, 0xFFFFFF);
            var scale:Number = (size * .58) / 24;
            sym.scaleX = sym.scaleY = scale;
            sym.x = (size - 24 * scale) * .5;
            sym.y = (size - 24 * scale) * .5 + 1;
            icon.addChild(sym);

            if (TownwhisperTheme.effectsEnabled)
                icon.filters = [new DropShadowFilter(3, 90, 0x060B17, .42, 6, 6)];
            return icon;
        }

        public static function appGlyph(kind:String, color:uint = 0xFFFFFF):Shape
        {
            var icon:Shape = new Shape();
            var g:Graphics = icon.graphics;
            var highlight:uint = 0x58DEC9;

            if (kind == "inbox")
            {
                g.beginFill(color, .95);
                g.drawRoundRect(3, 4, 18, 13, 6);
                g.moveTo(7, 17); g.lineTo(5, 21.5); g.lineTo(12, 17);
                g.endFill();
                MessengerVisuals.box(g, 7, 8, 10, 2, 1, 0x151F35);
                MessengerVisuals.box(g, 7, 12, 6, 2, 1, 0x151F35);
            }
            else if (kind == "contacts")
            {
                g.beginFill(color, .96);
                g.drawCircle(10, 8, 3.8);
                g.drawRoundRect(4, 13.5, 12, 7, 5);
                g.endFill();
                g.beginFill(color, .62);
                g.drawCircle(17.5, 9.5, 2.7);
                g.drawRoundRect(14, 14, 7, 6, 4);
                g.endFill();
            }
            else if (kind == "settings" || kind == "ui_config")
            {
                g.lineStyle(2.2, color, 1, true);
                g.moveTo(4, 7); g.lineTo(20, 7);
                g.moveTo(4, 12); g.lineTo(20, 12);
                g.moveTo(4, 17); g.lineTo(20, 17);
                g.lineStyle();
                g.beginFill(color);
                g.drawCircle(9, 7, 2.8);
                g.drawCircle(15, 12, 2.8);
                g.drawCircle(10, 17, 2.8);
                g.endFill();
            }
            else if (kind == "feed")
            {
                g.lineStyle(2, color, 1, true);
                g.drawRoundRect(4, 4, 16, 16, 4);
                g.moveTo(7.5, 9); g.lineTo(16.5, 9);
                g.moveTo(7.5, 13); g.lineTo(14.5, 13);
                g.moveTo(7.5, 16.5); g.lineTo(11.5, 16.5);
                g.lineStyle();
                g.beginFill(color);
                g.drawCircle(16.5, 16, 2);
                g.endFill();
            }
            else if (kind == "tree")
            {
                g.lineStyle(1.8, color, .9, true);
                g.moveTo(12, 7); g.lineTo(6, 17);
                g.moveTo(12, 7); g.lineTo(18, 17);
                g.lineStyle();
                g.beginFill(color);
                g.drawCircle(12, 6.5, 3.2);
                g.drawCircle(6, 17, 2.8);
                g.drawCircle(18, 17, 2.8);
                g.endFill();
            }
            else if (kind == "memory")
            {
                g.beginFill(color, .95);
                g.moveTo(6, 4); g.lineTo(18, 4); g.lineTo(18, 20);
                g.lineTo(12, 16); g.lineTo(6, 20); g.lineTo(6, 4);
                g.endFill();
                MessengerVisuals.box(g, 9, 8, 6, 2, 1, 0x3A3478);
            }
            else if (kind == "sim")
            {
                g.beginFill(color, .96);
                g.drawCircle(12, 8.2, 4);
                g.drawRoundRect(5.5, 13.8, 13, 6.5, 6);
                g.endFill();
            }
            else if (kind == "coop")
            {
                g.lineStyle(2, color, 1, true);
                g.drawCircle(8.5, 9.5, 3);
                g.drawCircle(15.5, 9.5, 3);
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
                    g.lineStyle(1.8, highlight, 1, true);
                    g.moveTo(16, 9); g.curveTo(18.8, 12, 16, 15);
                    g.lineStyle();
                }
                else
                {
                    g.lineStyle(1.8, 0xFF8A9E, 1, true);
                    g.moveTo(15, 9); g.lineTo(20, 15);
                    g.moveTo(20, 9); g.lineTo(15, 15);
                    g.lineStyle();
                }
            }
            else if (kind == "status")
            {
                g.lineStyle(2, highlight, 1, true);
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
            return appGlyph(kind, 0xFFFFFF);
        }
    }
}
