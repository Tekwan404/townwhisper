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
        private static const WIDTH:int = 608;
        private static const HEIGHT:int = 342;
        private static const TABS:Array = ["Разговор", "Сообщения", "Память", "Личность", "Настройки"];
        private static const HELP:Array = [
            "Выберите сима, напишите до 500 символов и задайте стиль реплики.",
            "Выберите знакомого, чтобы прочитать переписку или написать ему.",
            "Откройте память пары, найдите запись или измените историю.",
            "Измените черты речи, предысторию сима и заметки мира.",
            "Управляйте облачками, автономией, действиями, частотой и языком."
        ];
        private static var stage:Stage;
        private static var trigger:Sprite;
        private static var panel:Sprite;
        private static var page:Sprite;
        private static var tabBar:Sprite;
        private static var editor:Sprite;
        private static var helpText:TextField;
        private static var height:int = HEIGHT;
        private static var selected:int;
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
            button(panel, 548, 16, 40, "×", close);
            drawTab(selected, false);
            position();
            animate(panel, 160);
        }

        private static function drawTab(index:int, transition:Boolean = true):void
        {
            stopMotion();
            selected = index;
            if (editor) HudConversation.closeFromHub();
            if (page) panel.removeChild(page);
            if (tabBar) panel.removeChild(tabBar);
            page = new Sprite();
            tabBar = new Sprite();
            panel.addChild(page);
            panel.addChild(tabBar);
            for (var n:int = 0; n < TABS.length; n++)
            {
                var tab:Sprite = TownwhisperTheme.button(tabBar, 20 + n * 115, 68, 108, 42, choose(n), n == index);
                icon(tab, n, 10, 21);
                label(tab, TABS[n], 27, 11, 80, 13, TownwhisperTheme.INK);
            }
            label(page, index == 1 ? "Контакты и сообщения" : TABS[index], 20, 132, 510, 24, TownwhisperTheme.GOLD);
            helpText = label(page, HELP[index], 20, 178, 568, 16, TownwhisperTheme.MUTED);
            if (index == 0)
            {
                action(20, 222, 184, "Выбрать сима", "talk");
                action(212, 222, 180, "Позвать в гости", "visit");
                action(400, 222, 188, "На свидание", "date");
                action(20, 270, 184, "Обнять", "hug");
                action(212, 270, 180, "Дать пять", "high_five");
            }
            else if (index == 1)
            {
                action(20, 222, 204, "Открыть контакты", "messages");
                button(page, 232, 222, 204, "Открыть телефон", function():void {
                    close();
                    CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                });
            }
            else if (index == 2)
            {
                action(20, 222, 184, "Открыть память", "memory");
                action(212, 222, 180, "Отменить обмен", "undo");
                action(400, 222, 188, "Сбросить пару", "reset");
            }
            else if (index == 3) action(20, 222, 244, "Редактировать личность", "story");
            else
            {
                action(20, 222, 196, "Открыть настройки", "settings");
                button(page, 224, 222, 204, "Связь с сервером", function():void {
                    close();
                    CommunicationManager.PostServerCommand("townwhisper.status");
                });
            }
            if (transition) animate(page, 120);
        }

        private static function choose(index:int):Function
        {
            return function():void { if (selected != index) drawTab(index); };
        }

        private static function action(x:int, y:int, width:int, title:String, command:String):void
        {
            var item:Sprite = button(page, x, y, width, title, function():void {
                if (command != "settings") close();
                CommunicationManager.PostServerCommand("townwhisper.hub", command);
            });
            if (command == "visit" || command == "date")
            {
                var mark:Shape = new Shape();
                mark.x = width - 22; mark.y = 20;
                mark.graphics.lineStyle(1.5, TownwhisperTheme.GOLD);
                if (command == "visit")
                {
                    mark.graphics.moveTo(-6,0); mark.graphics.lineTo(0,-6); mark.graphics.lineTo(6,0);
                    mark.graphics.lineTo(5,5); mark.graphics.lineTo(-5,5); mark.graphics.lineTo(-6,0);
                }
                else
                {
                    mark.graphics.moveTo(0,5); mark.graphics.curveTo(-10,-2,-4,-5);
                    mark.graphics.curveTo(-1,-6,0,-2); mark.graphics.curveTo(4,-8,7,-3);
                    mark.graphics.curveTo(8,0,0,5);
                }
                item.addChild(mark);
            }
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

        private static function icon(owner:Sprite, kind:int, x:int, y:int):void
        {
            var shape:Shape = new Shape();
            shape.x = x; shape.y = y;
            shape.graphics.lineStyle(1.5, TownwhisperTheme.GOLD);
            if (kind == 0) shape.graphics.drawRoundRect(-4, -4, 12, 9, 4);
            if (kind == 1) { shape.graphics.drawRect(-4, -4, 12, 9); shape.graphics.moveTo(-4,-4); shape.graphics.lineTo(2,1); shape.graphics.lineTo(8,-4); }
            if (kind == 2) { shape.graphics.drawRect(-3,-6,10,12); shape.graphics.moveTo(0,-2); shape.graphics.lineTo(5,-2); }
            if (kind == 3) { shape.graphics.drawCircle(2,-4,3); shape.graphics.drawRoundRect(-4,1,12,6,4); }
            if (kind == 4) { shape.graphics.drawCircle(2,0,5); shape.graphics.drawCircle(2,0,2); }
            owner.addChild(shape);
        }

        public static function status(tab:String, state:String):void
        {
            if (!panel || !helpText || (tab == "messages" ? selected != 1 : selected != 2)) return;
            var text:String = HELP[selected];
            if (state == "loading") text = "Загружаем…";
            if (state == "error") text = "Не удалось загрузить. Попробуйте ещё раз.";
            if (state == "empty") text = "У этой пары пока нет записей.";
            helpText.text = text;
            helpText.textColor = state == "error" ? TownwhisperTheme.ERROR : TownwhisperTheme.MUTED;
        }

        public static function attach(detail:Sprite, detailWidth:int, detailHeight:int, tab:int):Boolean
        {
            if (!panel || selected != tab) return false;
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
            panel = page = tabBar = null;
            helpText = null;
        }
    }
}
