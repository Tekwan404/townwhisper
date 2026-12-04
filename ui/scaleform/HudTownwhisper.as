package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.text.TextField;
    import flash.ui.Keyboard;
    import flash.utils.getTimer;
    import olympus.io.CommunicationManager;

    internal final class HudTownwhisper
    {
        private static const WIDTH:int = 410;
        private static const HEIGHT:int = 248;
        private static var stage:Stage;
        private static var trigger:Sprite;
        private static var panel:Sprite;
        private static var page:Sprite;
        private static var editor:Sprite;
        private static var height:int = HEIGHT;
        private static var started:int;
        private static var duration:int;
        private static var animated:Sprite;

        public static function enable(view:Stage):void
        {
            if (stage === view && trigger) return;
            stage = view;
            trigger = button(overlay(view), 0, 0, 128, "Townwhisper", toggle);
            view.addEventListener(Event.RESIZE, position);
            view.addEventListener(KeyboardEvent.KEY_DOWN, key, false, 2);
            position();
        }

        private static function key(event:KeyboardEvent):void
        {
            if (panel && event.keyCode == Keyboard.ESCAPE)
            {
                event.stopImmediatePropagation();
                close();
            }
            else if (event.ctrlKey && event.shiftKey && event.keyCode == Keyboard.T &&
                     !(stage.focus is TextField))
            {
                event.stopImmediatePropagation();
                toggle();
            }
        }

        private static function toggle():void
        {
            if (panel) { close(); return; }
            panel = new Sprite();
            TownwhisperTheme.panel(panel, WIDTH, HEIGHT);
            stage.addChild(panel);
            var brand:Shape = new Shape();
            SpeechLettering.draw(brand.graphics, "Townwhisper", 20, 22, 2.25, TownwhisperTheme.INK);
            panel.addChild(brand);
            button(panel, 352, 16, 38, "×", close);
            page = new Sprite();
            panel.addChild(page);
            button(page, 20, 72, 370, "Открыть телефон", function():void {
                close();
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
            });
            button(page, 20, 124, 370, "Настройки", function():void {
                close();
                CommunicationManager.PostServerCommand("townwhisper.hub", "settings");
            });
            button(page, 20, 176, 370, "Связь с сервером", function():void {
                close();
                CommunicationManager.PostServerCommand("townwhisper.status");
            });
            position();
            animate(panel, 160);
        }

        private static function button(owner:Sprite, x:int, y:int, width:int, title:String, fn:Function):Sprite
        {
            var item:Sprite = TownwhisperTheme.button(owner, x, y, width, 40, fn);
            label(item, title, 8, 8, width - 16, 15, TownwhisperTheme.INK);
            return item;
        }

        private static function overlay(owner:Stage):Sprite
        {
            var layer:Sprite = new Sprite();
            owner.addChild(layer);
            return layer;
        }

        private static function label(owner:Sprite, text:String, x:Number, y:Number,
                                      width:Number, size:Number, color:uint):TextField
        {
            var field:TextField = new TextField();
            field.x = x; field.y = y; field.width = width; field.height = size + 8;
            TownwhisperTheme.formatText(field, size, color);
            field.text = text;
            field.mouseEnabled = false;
            owner.addChild(field);
            return field;
        }

        public static function attach(detail:Sprite, detailWidth:int, detailHeight:int, tab:int):Boolean
        {
            if (!panel || editor) return false;
            editor = detail;
            page.visible = false;
            panel.addChild(detail);
            detail.x = (WIDTH - detailWidth) / 2;
            detail.y = 126;
            height = Math.max(HEIGHT, detailHeight + 146);
            TownwhisperTheme.panel(panel, WIDTH, height);
            position();
            return true;
        }

        public static function owns(detail:Sprite):Boolean
        {
            return detail != null && detail === editor;
        }

        public static function release(detail:Sprite):void
        {
            if (!owns(detail)) return;
            editor = null;
            page.visible = true;
            height = HEIGHT;
            TownwhisperTheme.panel(panel, WIDTH, height);
            position();
        }

        private static function position(event:Event = null):void
        {
            trigger.x = 20;
            trigger.y = Math.max(80, stage.stageHeight * .48);
            if (!panel) return;
            var scale:Number = Math.min(1, (stage.stageWidth - 32) / WIDTH, (stage.stageHeight - 56) / height);
            panel.scaleX = panel.scaleY = Math.max(.25, scale);
            panel.x = (stage.stageWidth - WIDTH * panel.scaleX) / 2;
            panel.y = (stage.stageHeight - height * panel.scaleY) / 2;
        }

        private static function animate(item:Sprite, milliseconds:int):void
        {
            animated = item;
            started = getTimer(); duration = milliseconds;
            animated.alpha = .45;
            stage.addEventListener(Event.ENTER_FRAME, animateFrame);
        }

        private static function animateFrame(event:Event):void
        {
            var progress:Number = Math.min(1, (getTimer() - started) / duration);
            animated.alpha = 1 - .55 * (1 - progress) * (1 - progress);
            if (progress == 1) stopMotion();
        }

        private static function stopMotion():void
        {
            if (!animated) return;
            animated.alpha = 1;
            animated = null;
            stage.removeEventListener(Event.ENTER_FRAME, animateFrame);
        }

        public static function close():void
        {
            if (!panel) return;
            stopMotion();
            if (editor) HudConversation.closeFromHub();
            stage.removeChild(panel);
            panel = page = null;
        }
    }
}
