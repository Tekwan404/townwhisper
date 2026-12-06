package
{
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.ui.Keyboard;
    import olympus.io.CommunicationManager;

    /**
     * TownWhisper 1.3.1 — Compact unobtrusive HUD trigger + Quick Hub (Ctrl+Shift+T).
     */
    internal final class HudTownwhisper
    {
        public static const WIDTH:int = 640;
        public static const HEIGHT:int = 336;

        public static const TABS:Array = [
            ["0", "Диалог"],
            ["1", "Лента"],
            ["2", "Связи"],
            ["3", "Персонаж"],
            ["4", "Кооп"],
            ["5", "Настройки"]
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

            triggerBtn = new Sprite();
            triggerBtn.buttonMode = true;
            triggerBtn.mouseChildren = false;
            triggerBtn.addEventListener(MouseEvent.CLICK, toggle);
            rootLayer.addChild(triggerBtn);
            paintTrigger();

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

        private function paintTrigger():void
        {
            if (!triggerBtn) return;
            TownwhisperComponents.clearContainer(triggerBtn);
            var pal:Object = TownwhisperTheme.forTheme(themeName);
            triggerBtn.graphics.clear();
            triggerBtn.graphics.lineStyle(1, uint(pal.edge), .55);
            triggerBtn.graphics.beginFill(uint(pal.panel), .90);
            triggerBtn.graphics.drawRoundRect(0, 0, 124, 30, 15);
            triggerBtn.graphics.endFill();
            triggerBtn.graphics.lineStyle();
            MessengerVisuals.box(triggerBtn.graphics, 10, 11, 8, 8, 8, uint(pal.gold));
            MessengerVisuals.label(triggerBtn, "TownWhisper", 24, 6, 94, 12, uint(pal.ink), false, true);
        }

        public function setHudPosition(pos:String):void
        {
            hudPosition = pos || "mid_left";
            position();
        }

        public function setTheme(name:String):void
        {
            themeName = name || "dusk";
            paintTrigger();
            if (isOpen) drawTab(activeTab);
        }

        public function position(event:Event = null):void
        {
            if (stageRef == null || triggerBtn == null) return;
            triggerBtn.visible = (hudPosition != "hidden");
            if (hudPosition == "top_left") { triggerBtn.x = 18; triggerBtn.y = 74; }
            else if (hudPosition == "bottom_left") { triggerBtn.x = 18; triggerBtn.y = Math.max(120, stageRef.stageHeight - 118); }
            else if (hudPosition == "top_right") { triggerBtn.x = Math.max(18, stageRef.stageWidth - 144); triggerBtn.y = 74; }
            else { triggerBtn.x = 18; triggerBtn.y = Math.max(84, stageRef.stageHeight * 0.44); }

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
            panel.graphics.lineStyle(1, uint(pal.edge), .52);
            panel.graphics.beginFill(uint(pal.panel), .97);
            panel.graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 22, 22);
            panel.graphics.endFill();
            panel.graphics.lineStyle();

            TownwhisperComponents.clearContainer(contentLayer);

            MessengerVisuals.label(contentLayer, "TownWhisper", 22, 16, 260, 19, uint(pal.ink), false, true);
            MessengerVisuals.label(contentLayer, "Быстрый доступ · Ctrl+Shift+T", 156, 21, 260, 12, uint(pal.muted));
            TownwhisperComponents.iconButton(contentLayer, WIDTH - 50, 14, 30, "×", function():void { hide(); });

            TownwhisperComponents.segmentedBar(contentLayer, 20, 56, WIDTH - 40, 34, TABS, String(activeTab), function(k:String):void {
                drawTab(int(k));
            });

            if (activeTab == 0)
            {
                addActionCard(20, 108, 192, "Поговорить с симом", "Начать живой диалог", "talk", true);
                addActionCard(224, 108, 192, "Позвать в гости", "Запланировать визит", "visit", false);
                addActionCard(428, 108, 192, "На свидание", "Выбрать время и место", "date", false);
                addActionCard(20, 182, 192, "Обнять сима", "Тёплый жест рядом", "hug", false);
                addActionCard(224, 182, 192, "Дать пять", "Дружеская реакция", "high_five", false);
                addActionCard(428, 182, 192, "Телефон сима", "Входящие и контакты", "inbox", false);
            }
            else if (activeTab == 1)
            {
                addActionCard(20, 108, 294, "Соцсеть TownFeed", "Лента постов и комментариев", "feed", true);
                addActionCard(326, 108, 294, "Сообщения симов", "Входящие и диалоги", "messages", false);
                addCustomCard(20, 182, 294, "Открыть телефон в игре", "Перейти к входящим СМС", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                    hide();
                });
            }
            else if (activeTab == 2)
            {
                addActionCard(20, 108, 294, "Связи и слухи", "Фильтр отношений и слухи города", "tree", true);
                addActionCard(326, 108, 294, "Переписки", "Список диалогов активного сима", "messages", false);
            }
            else if (activeTab == 3)
            {
                addActionCard(20, 108, 294, "Профиль и характер", "История, привычки, цели, ползунки", "sim_editor", true);
                addActionCard(326, 108, 294, "Память V2", "Воспоминания и заметки", "memory_v2", false);
                addActionCard(20, 182, 192, "Память в игре", "Лента воспоминаний", "memory", false);
                addActionCard(224, 182, 192, "Отменить ход", "Откатить последнюю реплику", "undo", false);
                addActionCard(428, 182, 192, "Сбросить память", "Очистить память пары", "reset", false);
                addActionCard(20, 256, 294, "Личность в игре", "Быстрая правка анкеты сима", "story", false);
            }
            else if (activeTab == 4)
            {
                addActionCard(20, 108, 294, "Комната Кооп", "Создать или войти по коду TW-XXXX", "coop", true);
                addActionCard(326, 108, 294, "Общая лента", "TownFeed общей ветки", "feed", false);
            }
            else
            {
                addActionCard(20, 108, 294, "Таймеры, тема и HUD", "Облачка, шрифт, прозрачность", "ui_settings", true);
                addActionCard(326, 108, 294, "Настройки мода", "Телефон, разговор, автономность", "settings", false);
                addCustomCard(20, 182, 294, "Связь с сервером", "Проверить диагностику и токен", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.status");
                    hide();
                });
            }
        }

        private function addActionCard(x:int, y:int, w:int, title:String, sub:String, command:String, primary:Boolean):void
        {
            addCustomCard(x, y, w, title, sub, function():void {
                CommunicationManager.PostServerCommand("townwhisper.hub", command);
                hide();
            }, primary);
        }

        private function addCustomCard(x:int, y:int, w:int, title:String, sub:String, onClick:Function, primary:Boolean = false):void
        {
            var pal:Object = TownwhisperTheme.forTheme(themeName);
            var card:Sprite = TownwhisperTheme.button(contentLayer, x, y, w, 62, onClick, primary,
                primary ? uint(pal.accent) : uint(pal.surface), 14);
            var ink:uint = primary ? uint(pal.inkOnAccent) : uint(pal.ink);
            var subInk:uint = primary ? uint(pal.inkOnAccent) : uint(pal.muted);
            MessengerVisuals.fit(MessengerVisuals.label(card, "", 14, 11, w - 28, 14, ink, false, true), title);
            MessengerVisuals.fit(MessengerVisuals.label(card, "", 14, 34, w - 28, 11, subInk), sub);
        }
    }
}
