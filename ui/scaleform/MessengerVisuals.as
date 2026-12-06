package
{
    import flash.display.Graphics;
    import flash.display.GradientType;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.TimerEvent;
    import flash.display.Shape;
    import flash.geom.Rectangle;
    import flash.geom.Matrix;
    import flash.text.TextField;
    import flash.text.TextFieldAutoSize;
    import flash.utils.Timer;
    import flash.utils.getDefinitionByName;
    import olympus.io.CommunicationManager;

    internal final class MessengerVisuals
    {
        public static const WIDTH:int = 360;
        public static const HEIGHT:int = 568;
        public static function get PANEL():uint { return TownwhisperTheme.PANEL; }
        public static function get SURFACE():uint { return TownwhisperTheme.SURFACE; }
        public static function get INK():uint { return TownwhisperTheme.INK_COLOR; }
        public static function get MUTED():uint { return TownwhisperTheme.MUTED_COLOR; }
        public static function get ACCENT():uint { return TownwhisperTheme.ACCENT_COLOR; }
        public static const MINT:uint = 0x58DEC9;
        public static const ERROR:uint = 0x542F38;
        public static function get LINE():uint { return TownwhisperTheme.DIVIDER_COLOR; }
        public static function get AMBER():uint { return TownwhisperTheme.GOLD_COLOR; }

        public static function screen(owner:Sprite):void
        {
            var g:Graphics = owner.graphics;
            var light:Matrix = new Matrix();
            light.createGradientBox(WIDTH, HEIGHT, Math.PI * .46);
            g.beginGradientFill(GradientType.LINEAR, TownwhisperTheme.palette.gradient,
                                [1, 1, 1], [0, 115, 255], light);
            g.drawRoundRect(0, 0, WIDTH, HEIGHT, 24);
            g.endFill();
        }

        public static function divider(owner:Sprite, y:Number, left:Number = 14, right:Number = 346):void
        {
            var line:Shape = new Shape();
            var g:Graphics = line.graphics;
            g.lineStyle(1, LINE, .38);
            g.moveTo(left, y);
            g.lineTo(right, y);
            owner.addChild(line);
        }

        public static function box(g:Graphics, x:Number, y:Number, w:Number, h:Number, r:Number, color:uint, alpha:Number = 1):void
        {
            g.beginFill(color, alpha);
            g.drawRoundRect(x, y, w, h, r);
            g.endFill();
        }

        public static function label(owner:Sprite, value:String, x:Number, y:Number, w:Number, size:int,
                                     color:uint = 0xFFFFFFFF, wrap:Boolean = false, bold:Boolean = false):TextField
        {
            var resolved:uint = color == 0xFFFFFFFF ? INK : color;
            var field:TextField = new TextField();
            field.x = x; field.y = y; field.width = w;
            field.multiline = field.wordWrap = wrap;
            if (wrap) field.autoSize = TextFieldAutoSize.LEFT;
            else field.height = size + 8;
            TownwhisperTheme.formatText(field, size, resolved, bold);
            field.text = value;
            field.selectable = field.mouseEnabled = false;
            owner.addChild(field);
            return field;
        }

        public static function chip(owner:Sprite, x:Number, y:Number, w:Number, value:String, action:Function):Sprite
        {
            var chip:Sprite = TownwhisperTheme.button(owner, x, y, w, 30, action, false, SURFACE, 12);
            label(chip, value, 8, 5, w - 16, 13);
            return chip;
        }

        public static function fit(field:TextField, value:String):void
        {
            field.text = value;
            while (value.length > 1 && field.textWidth + 4 > field.width)
            {
                value = value.slice(0, -1);
                field.text = value + "…";
            }
        }

        public static function portrait(owner:Sprite, simId:String, x:Number, y:Number, size:int):void
        {
            var holder:Sprite = new Sprite();
            holder.x = x; holder.y = y;
            holder.mouseEnabled = holder.mouseChildren = false;
            owner.addChild(holder);
            holder.graphics.beginFill(0x2B3B5C);
            holder.graphics.drawCircle(size / 2, size / 2, size / 2);
            holder.graphics.endFill();
            holder.graphics.beginFill(0x9EB0CE, .75);
            holder.graphics.drawCircle(size / 2, size * .37, size * .15);
            holder.graphics.drawRoundRect(size * .24, size * .56, size * .52, size * .28, size * .20);
            holder.graphics.endFill();
            try
            {
                var Image:Class = getDefinitionByName("olympus.controls.ImageResource") as Class;
                var Utils:Object = getDefinitionByName("olympus.utils.ImageUtils");
                var image:Object = new Image();
                image.imageRegion = new Rectangle(0, 0, size, size);
                var art:Sprite = image as Sprite;
                art.graphics.beginFill(SURFACE, 0);
                art.graphics.drawRect(0, 0, size, size);
                art.graphics.endFill();
                var clip:Shape = new Shape();
                clip.graphics.beginFill(0xFFFFFF);
                clip.graphics.drawCircle(size / 2, size / 2, size / 2);
                clip.graphics.endFill();
                holder.addChild(clip);
                art.mask = clip;
                function loadPortrait(e:Event):void
                {
                    art.removeEventListener(Event.ADDED_TO_STAGE, loadPortrait);
                    try
                    {
                        image.imageRegion = new Rectangle(0, 0, size, size);
                        image.smoothing = true;
                        Utils.LoadSimThumbnail(image, simId, Utils.SIM_THUMBNAIL_TYPE_FACE);
                    }
                    catch (loadError:Error) { portraitUnavailable(); }
                }
                art.addEventListener(Event.ADDED_TO_STAGE, loadPortrait);
                holder.addChild(art);
            }
            catch (error:Error)
            {
                portraitUnavailable();
            }
        }

        private static function portraitUnavailable():void
        {
            CommunicationManager.PostServerCommand("townwhisper.speech_status", "hud-portrait-unavailable");
        }

        public static function animate(owner:Sprite, rise:Number = 10):void
        {
            if (!TownwhisperTheme.effectsEnabled)
            {
                owner.alpha = 1;
                return;
            }
            var restingY:Number = owner.y;
            owner.alpha = .4;
            owner.y += rise;
            // ~168ms smooth ease-out slide-up (6 steps x 28ms), non-blocking
            var timer:Timer = new Timer(28, 6);
            timer.addEventListener(TimerEvent.TIMER, function(e:TimerEvent):void {
                var remaining:Number = 1 - timer.currentCount / 6;
                owner.alpha = 1 - .6 * remaining * remaining;
                owner.y = restingY + rise * remaining * remaining;
            });
            timer.start();
        }

        public static function hex(value:String):String
        {
            var encoded:String = "";
            for (var i:int = 0; i < value.length; i++) encoded += ("000" + value.charCodeAt(i).toString(16)).substr(-4);
            return encoded;
        }

        public static function gearIcon(g:Graphics):void
        {
            var c:uint = 0xF5F7FA;
            g.lineStyle(1.8, c, 1, true);
            g.drawCircle(16, 16, 5.5);
            g.drawCircle(16, 16, 2.2);
            for (var i:int = 0; i < 8; i++)
            {
                var angle:Number = i * Math.PI / 4;
                g.moveTo(16 + Math.cos(angle) * 5.5, 16 + Math.sin(angle) * 5.5);
                g.lineTo(16 + Math.cos(angle) * 8.2, 16 + Math.sin(angle) * 8.2);
            }
            g.lineStyle();
        }

        public static function dialogueIcon(g:Graphics):void
        {
            g.lineStyle(3, MINT, 1, true);
            g.drawRoundRect(17, 7, 57, 39, 15);
            g.moveTo(32, 46); g.lineTo(27, 55); g.lineTo(45, 46);
            g.lineStyle();
            g.beginFill(MINT);
            for (var i:int = 0; i < 3; i++) g.drawCircle(34 + i * 11, 27, 2.5);
            g.endFill();
        }
    }
}
