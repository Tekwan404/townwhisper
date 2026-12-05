package
{
    import flash.display.Shape;

    /**
     * TownWhisper 1.3.1 — Redesigned In-Game Scaleform Phone Chassis & Vector App Glyphs.
     * Matches the Dusk / Sunrise / Rain visual craft system directly inside The Sims 4 phone (380x618).
     */
    internal final class PhoneBody
    {
        public static const WIDTH:int = 380;
        public static const HEIGHT:int = 618;
        public static const SCREEN_TOP:int = 25;

        public static function frame(themeName:String = "dusk"):Shape
        {
            var pal:Object = TownwhisperTheme.palette(themeName);
            var s:Shape = new Shape();

            // Outer anodized metallic bezel
            s.graphics.lineStyle(2, pal.accent, 0.35);
            s.graphics.beginFill(pal.shell, 0.98);
            s.graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 38, 38);
            s.graphics.endFill();

            // Subtle inner dark rim
            s.graphics.lineStyle(1, pal.muted, 0.14);
            s.graphics.beginFill(pal.panel, 0.96);
            s.graphics.drawRoundRect(10, 10, WIDTH - 20, HEIGHT - 20, 30, 30);
            s.graphics.endFill();

            // Screen viewport surface (328x538 aligned)
            s.graphics.lineStyle(1, pal.accent, 0.18);
            s.graphics.beginFill(pal.shell, 0.98);
            s.graphics.drawRoundRect(24, SCREEN_TOP, WIDTH - 48, HEIGHT - 50, 22, 22);
            s.graphics.endFill();

            // Top camera pill with subtle lens dot
            s.graphics.lineStyle(0, 0, 0);
            s.graphics.beginFill(0x090F0E, 0.95);
            s.graphics.drawRoundRect((WIDTH - 72) * 0.5, 14, 72, 14, 14, 14);
            s.graphics.endFill();

            s.graphics.beginFill(0x3D6B7C, 0.85);
            s.graphics.drawCircle((WIDTH * 0.5) + 22, 21, 3.2);
            s.graphics.endFill();

            return s;
        }

        public static function glyph(kind:String, color:uint = 0xFBF4E9):Shape
        {
            var g:Shape = new Shape();
            g.graphics.lineStyle(1.8, color, 0.95);

            if (kind == "inbox")
            {
                // Chat speech bubble
                g.graphics.drawRoundRect(-10, -8, 20, 14, 5, 5);
                g.graphics.moveTo(-4, 6);
                g.graphics.lineTo(-8, 10);
                g.graphics.lineTo(1, 6);
            }
            else if (kind == "contacts")
            {
                // Person silhouette
                g.graphics.drawCircle(0, -5, 4.5);
                g.graphics.moveTo(-8, 9);
                g.graphics.curveTo(0, 1, 8, 9);
            }
            else if (kind == "feed")
            {
                // TownFeed social lines + spark
                g.graphics.moveTo(-9, -6); g.graphics.lineTo(9, -6);
                g.graphics.moveTo(-9, 0);  g.graphics.lineTo(4, 0);
                g.graphics.moveTo(-9, 6);  g.graphics.lineTo(8, 6);
            }
            else if (kind == "tree")
            {
                // Relationship tree nodes
                g.graphics.drawCircle(0, -7, 3);
                g.graphics.drawCircle(-7, 6, 3);
                g.graphics.drawCircle(7, 6, 3);
                g.graphics.moveTo(0, -4); g.graphics.lineTo(-5, 3.5);
                g.graphics.moveTo(0, -4); g.graphics.lineTo(5, 3.5);
            }
            else if (kind == "sim")
            {
                // Plumbob diamond for Sim customizer
                g.graphics.moveTo(0, -10);
                g.graphics.lineTo(7, 0);
                g.graphics.lineTo(0, 10);
                g.graphics.lineTo(-7, 0);
                g.graphics.lineTo(0, -10);
            }
            else if (kind == "coop")
            {
                // Two players side by side
                g.graphics.drawCircle(-4, -5, 3.5);
                g.graphics.drawCircle(5, -4, 3);
                g.graphics.moveTo(-10, 8); g.graphics.curveTo(-4, 1, 2, 8);
                g.graphics.moveTo(1, 8);   g.graphics.curveTo(6, 2, 11, 8);
            }
            else
            {
                // Settings sliders (default)
                g.graphics.moveTo(-9, -6); g.graphics.lineTo(9, -6);
                g.graphics.moveTo(-9, 0);  g.graphics.lineTo(9, 0);
                g.graphics.moveTo(-9, 6);  g.graphics.lineTo(9, 6);
                g.graphics.beginFill(color, 1);
                g.graphics.drawCircle(-3, -6, 2.2);
                g.graphics.drawCircle(4, 0, 2.2);
                g.graphics.drawCircle(-1, 6, 2.2);
                g.graphics.endFill();
            }
            return g;
        }
    }
}
