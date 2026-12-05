package
{
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.text.TextFormat;
    import flash.ui.Keyboard;
    import olympus.io.CommunicationManager;

    /**
     * TownWhisper 1.3.1 — Unified 6-Section In-Game HUD Hub.
     * Replaces the confusing fragmented v1 trigger with a clearly labeled, repositionable
     * entry point (`TownWhisper · Меню`, Ctrl+Shift+T) giving 1-click access to:
     * 0: Диалог | 1: Лента и Телефон | 2: Дерево связей | 3: Персонаж и Память | 4: Кооп | 5: Настройки
     */
    internal final class HudTownwhisper
    {
        public static const WIDTH:int = 664;
        public static const HEIGHT:int = 360;

        public static const TABS:Array = [
            "Диалог",
            "Лента",
            "Связи",
            "Персонаж",
            "Кооп",
            "Настройки"
        ];

        private static var active:HudTownwhisper;

        public static function enable(view:Stage):void
        {
            if (active && active.stageRef == view) return;
            if (active) active.unmount();
            active = new HudTownwhisper();
            active.mount(view);
        }

        public static function close():void
        {
            if (active) active.hide();
        }

        public static function configure(position:String, theme:String):void
        {
            if (!active) return;
            active.setHudPosition(position);
            active.setTheme(theme);
        }

        private function unmount():void
        {
            stageRef.removeEventListener(Event.RESIZE, position);
            stageRef.removeEventListener(KeyboardEvent.KEY_DOWN, onKey);
            if (rootLayer.parent) rootLayer.parent.removeChild(rootLayer);
        }

        private var stageRef:Stage;
        private var rootLayer:Sprite;
        private var triggerBtn:Sprite;
        private var panel:Sprite;
        private var contentLayer:Sprite;
        private var activeTab:int = 0;
        private var isOpen:Boolean = false;
        private var hudPosition:String = "mid_left";
        private var themeName:String = "dusk";

        private function mount(view:Stage):void
        {
            stageRef = view;
            rootLayer = new Sprite();
            view.addChild(rootLayer);

            triggerBtn = makeButton(0, 0, 148, 36, "TownWhisper · Меню", toggle);
            rootLayer.addChild(triggerBtn);

            panel = new Sprite();
            panel.visible = false;
            rootLayer.addChild(panel);

            contentLayer = new Sprite();
            panel.addChild(contentLayer);

            view.addEventListener(Event.RESIZE, position);
            view.addEventListener(KeyboardEvent.KEY_DOWN, onKey);
            position();
            drawTab(0);
        }

        public function setHudPosition(pos:String):void
        {
            hudPosition = pos || "mid_left";
            position();
        }

        public function setTheme(name:String):void
        {
            themeName = name || "dusk";
            drawTab(activeTab);
        }

        public function position(event:Event = null):void
        {
            if (stageRef == null || triggerBtn == null) return;
            triggerBtn.visible = (hudPosition != "hidden");
            if (hudPosition == "top_left") { triggerBtn.x = 20; triggerBtn.y = 76; }
            else if (hudPosition == "bottom_left") { triggerBtn.x = 20; triggerBtn.y = Math.max(120, stageRef.stageHeight - 120); }
            else if (hudPosition == "top_right") { triggerBtn.x = Math.max(20, stageRef.stageWidth - 172); triggerBtn.y = 76; }
            else { triggerBtn.x = 20; triggerBtn.y = Math.max(84, stageRef.stageHeight * 0.44); }

            panel.scaleX = panel.scaleY = Math.min(1, (stageRef.stageWidth - 24) / WIDTH, (stageRef.stageHeight - 24) / HEIGHT);
            panel.x = Math.round((stageRef.stageWidth - WIDTH * panel.scaleX) * 0.5);
            panel.y = Math.round((stageRef.stageHeight - HEIGHT * panel.scaleY) * 0.5);
        }

        private function onKey(event:KeyboardEvent):void
        {
            if (event.keyCode == Keyboard.ESCAPE && isOpen) { event.stopImmediatePropagation(); hide(); return; }
            if (event.ctrlKey && event.shiftKey && event.keyCode == 84 && !(stageRef.focus is TextField))
            {
                event.stopImmediatePropagation();
                toggle();
            }
        }

        public function toggle(event:MouseEvent = null):void
        {
            isOpen = !isOpen;
            panel.visible = isOpen;
            if (isOpen) drawTab(activeTab);
        }

        private function hide():void
        {
            isOpen = false;
            if (panel != null) panel.visible = false;
        }

        private function drawTab(index:int):void
        {
            activeTab = index;
            var pal:Object = TownwhisperTheme.forTheme(themeName);
            panel.graphics.clear();
            panel.graphics.lineStyle(1.5, pal.accent, 0.45);
            panel.graphics.beginFill(pal.shell, 0.96);
            panel.graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 22, 22);
            panel.graphics.endFill();

            while (contentLayer.numChildren > 0) contentLayer.removeChildAt(0);

            var title:TextField = makeLabel(22, 16, 420, 22, true, TownwhisperTheme.INK, "TownWhisper");
            contentLayer.addChild(title);
            contentLayer.addChild(makeButton(WIDTH - 52, 14, 34, 30, "✕", function(e:MouseEvent):void { hide(); }));

            for (var i:int = 0; i < TABS.length; i++)
            {
                var tabIdx:int = i;
                var bx:int = 20 + i * 104;
                var btn:Sprite = makeButton(bx, 58, 98, 36, TABS[i], function(idx:int):Function {
                    return function(e:MouseEvent):void { drawTab(idx); };
                }(tabIdx), i == activeTab);
                contentLayer.addChild(btn);
            }

            if (activeTab == 0)
            {
                addAction(20, 120, 198, "Поговорить с симом", "talk");
                addAction(232, 120, 198, "Позвать в гости", "visit");
                addAction(444, 120, 198, "Пригласить на свидание", "date");
                addAction(20, 174, 198, "Обнять сима", "hug");
                addAction(232, 174, 198, "Дать пять", "high_five");
                addAction(444, 174, 198, "Открыть Студию (Web)", "studio");
            }
            else if (activeTab == 1)
            {
                addAction(20, 120, 298, "Открыть соцсеть TownFeed", "feed");
                addAction(336, 120, 306, "Открыть сообщения симов", "messages");
                contentLayer.addChild(makeButton(20, 174, 298, 42, "Открыть телефон в игре", function(e:MouseEvent):void {
                    CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                    hide();
                }));
            }
            else if (activeTab == 2)
            {
                addAction(20, 120, 306, "Открыть дерево связей и слухов", "tree");
                addAction(340, 120, 302, "Открыть переписки", "messages");
            }
            else if (activeTab == 3)
            {
                addAction(20, 120, 306, "Редактор сима (история, привычки, цели)", "sim_editor");
                addAction(340, 120, 302, "Менеджер памяти и дневник", "memory_studio");
                addAction(20, 174, 198, "Память в игре", "memory");
                addAction(232, 174, 198, "Отменить последний ход", "undo");
                addAction(444, 174, 198, "Сбросить память пары", "reset");
                addAction(20, 228, 230, "Редактировать личность в игре", "story");
            }
            else if (activeTab == 4)
            {
                addAction(20, 120, 306, "Открыть комнату совместной игры (Кооп)", "coop");
                addAction(340, 120, 302, "Общая лента TownFeed", "feed");
            }
            else
            {
                addAction(20, 120, 306, "Настройки UI, таймеров и LLM", "ui_settings");
                addAction(340, 120, 302, "Настройки в игре", "settings");
                contentLayer.addChild(makeButton(20, 174, 306, 42, "Проверить связь с сервером", function(e:MouseEvent):void {
                    CommunicationManager.PostServerCommand("townwhisper.status");
                }));
            }
        }

        private function addAction(x:int, y:int, w:int, label:String, command:String):void
        {
            contentLayer.addChild(makeButton(x, y, w, 42, label, function(e:MouseEvent):void {
                CommunicationManager.PostServerCommand("townwhisper.hub", command);
                hide();
            }));
        }

        private function makeLabel(x:int, y:int, w:int, size:int, bold:Boolean, color:uint, text:String):TextField
        {
            var tf:TextField = new TextField();
            tf.x = x; tf.y = y; tf.width = w; tf.height = size + 10;
            tf.selectable = false;
            tf.embedFonts = true;
            tf.defaultTextFormat = new TextFormat("$TextFont", size, color, bold);
            tf.text = text;
            return tf;
        }

        private function makeButton(x:int, y:int, w:int, h:int, text:String, onClick:Function, active:Boolean = false):Sprite
        {
            var pal:Object = TownwhisperTheme.forTheme(themeName);
            var s:Sprite = new Sprite();
            s.x = x; s.y = y; s.buttonMode = true; s.mouseChildren = false;
            s.graphics.lineStyle(1, active ? pal.accent : TownwhisperTheme.MUTED, active ? 0.9 : 0.25);
            s.graphics.beginFill(active ? pal.accent : pal.surface, 0.96);
            s.graphics.drawRoundRect(0, 0, w, h, 12, 12);
            s.graphics.endFill();

            var tf:TextField = new TextField();
            tf.x = 8; tf.y = Math.round((h - 19) * 0.5); tf.width = w - 16; tf.height = 22;
            tf.selectable = false;
            tf.embedFonts = true;
            tf.defaultTextFormat = new TextFormat("$TextFont", 13, TownwhisperTheme.INK, active);
            tf.text = text;
            s.addChild(tf);
            s.addEventListener(MouseEvent.CLICK, onClick);
            return s;
        }
    }
}
