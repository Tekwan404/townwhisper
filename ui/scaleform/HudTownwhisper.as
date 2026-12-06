package
{
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.KeyboardEvent;
    import flash.events.MouseEvent;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.ui.Keyboard;
    import olympus.io.CommunicationManager;

    /**
     * TownWhisper 1.3.1 — Compact unobtrusive HUD trigger + Quick Hub (Ctrl+Shift+T).
     */
    internal final class HudTownwhisper
    {
        public static const WIDTH:int = 450;
        public static const HEIGHT:int = 540;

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
        private var scrim:Sprite;
        private var panel:Sprite;
        private var contentLayer:Sprite;
        private var activeTab:int = 0;
        private var isOpen:Boolean = false;
        private var hudPosition:String = "bottom_right";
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

            scrim = new Sprite();
            scrim.visible = false;
            scrim.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { hide(); });
            rootLayer.addChild(scrim);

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
            triggerBtn.graphics.lineStyle(1.2, uint(pal.edge), .72);
            triggerBtn.graphics.beginFill(uint(pal.shell), .94);
            triggerBtn.graphics.drawRoundRect(0, 0, 128, 32, 16);
            triggerBtn.graphics.endFill();
            triggerBtn.graphics.lineStyle();
            MessengerVisuals.box(triggerBtn.graphics, 11, 12, 8, 8, 8, uint(pal.accent));
            MessengerVisuals.label(triggerBtn, "TownWhisper", 25, 7, 96, 12, 0xF5F7FA, false, true);
            triggerBtn.filters = [new DropShadowFilter(4, 90, 0x050914, .48, 8, 8)];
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
            else if (hudPosition == "top_right") { triggerBtn.x = Math.max(18, stageRef.stageWidth - 148); triggerBtn.y = 74; }
            else if (hudPosition == "mid_left") { triggerBtn.x = 18; triggerBtn.y = Math.max(84, stageRef.stageHeight * 0.44); }
            else { triggerBtn.x = Math.max(18, stageRef.stageWidth - 154); triggerBtn.y = Math.max(120, stageRef.stageHeight - 96); }

            if (scrim)
            {
                scrim.graphics.clear();
                scrim.graphics.beginFill(0x060A14, .32);
                scrim.graphics.drawRect(0, 0, stageRef.stageWidth, stageRef.stageHeight);
                scrim.graphics.endFill();
            }

            panel.scaleX = panel.scaleY = Math.min(1, (stageRef.stageWidth - 28) / WIDTH, (stageRef.stageHeight - 112) / HEIGHT);
            var pw:Number = WIDTH * panel.scaleX;
            var ph:Number = HEIGHT * panel.scaleY;
            var targetX:Number = hudPosition == "bottom_right" || hudPosition == "top_right" ?
                (stageRef.stageWidth - pw - 18) : Math.max(18, Math.min(triggerBtn.x, stageRef.stageWidth - pw - 18));
            var targetY:Number = hudPosition == "bottom_right" || hudPosition == "bottom_left" ?
                Math.max(18, triggerBtn.y - ph - 10) : Math.round((stageRef.stageHeight - ph) * 0.5);
            panel.x = Math.round(targetX);
            panel.y = Math.round(targetY);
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
            if (scrim) scrim.visible = isOpen;
            panel.visible = isOpen;
            if (isOpen) { position(); drawTab(activeTab); MessengerVisuals.animate(panel, 10); }
        }

        private function hide():void
        {
            isOpen = false;
            if (scrim != null) scrim.visible = false;
            if (panel != null) panel.visible = false;
        }

        private function drawTab(index:int):void
        {
            activeTab = index;
            TownwhisperTheme.panel(panel, WIDTH, HEIGHT);
            TownwhisperComponents.clearContainer(contentLayer);

            MessengerVisuals.label(contentLayer, "TownWhisper", 20, 14, 240, 18, 0xF5F7FA, false, true);
            MessengerVisuals.label(contentLayer, "Меню и настройки · Ctrl+Shift+T", 20, 36, 320, 11, 0x9EB0CE);
            TownwhisperComponents.iconButton(contentLayer, WIDTH - 48, 14, 30, "×", function():void { hide(); });

            TownwhisperComponents.segmentedBar(contentLayer, 16, 58, WIDTH - 32, 32, TABS, String(activeTab), function(k:String):void {
                drawTab(int(k));
            });

            var cw:int = WIDTH - 32;
            if (activeTab == 0)
            {
                addActionCard(16, 104, cw, "Поговорить с симом", "Начать живой диалог рядом", "talk", true);
                addActionCard(16, 174, cw, "Позвать в гости", "Запланировать визит домой", "visit", false);
                addActionCard(16, 244, cw, "Пригласить на свидание", "Выбрать время и место встречи", "date", false);
                addActionCard(16, 314, 204, "Обнять сима", "Тёплый жест", "hug", false);
                addActionCard(230, 314, 204, "Дать пять", "Дружеская реакция", "high_five", false);
                addActionCard(16, 384, cw, "Открыть телефон сима", "Входящие СМС и контакты", "inbox", false);
            }
            else if (activeTab == 1)
            {
                addActionCard(16, 104, cw, "Соцсеть TownFeed", "Лента постов и комментариев города", "feed", true);
                addActionCard(16, 174, cw, "Сообщения симов", "Выбрать собеседника для переписки", "messages", false);
                addCustomCard(16, 244, cw, "Открыть телефон в игре", "Перейти к входящим СМС", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                    hide();
                });
            }
            else if (activeTab == 2)
            {
                addActionCard(16, 104, cw, "Связи и слухи", "Фильтр отношений и слухи города", "tree", true);
                addActionCard(16, 174, cw, "Переписки", "Список диалогов активного сима", "messages", false);
            }
            else if (activeTab == 3)
            {
                addActionCard(16, 104, cw, "Профиль и характер", "История, привычки, цели, ползунки", "sim_editor", true);
                addActionCard(16, 174, cw, "Память V2", "Воспоминания, заметки и закрепление", "memory_v2", false);
                addActionCard(16, 244, cw, "Дневник пары", "История диалогов и моментов", "memory", false);
                addActionCard(16, 314, 204, "Отменить ход", "Откатить реплику", "undo", false);
                addActionCard(230, 314, 204, "Сбросить память", "Очистить пару", "reset", false);
                addActionCard(16, 384, cw, "Личность в игре", "Быстрая правка анкеты сима", "story", false);
            }
            else if (activeTab == 4)
            {
                addActionCard(16, 104, cw, "Комната Кооп", "Создать или войти по коду TW-XXXX", "coop", true);
                addActionCard(16, 174, cw, "Общая лента", "TownFeed общей ветки сохранения", "feed", false);
            }
            else
            {
                addActionCard(16, 104, cw, "Таймеры, тема и HUD", "Облачка, шрифт, прозрачность, 5 тем", "ui_settings", true);
                addActionCard(16, 174, cw, "Настройки мода", "Телефон, разговор, автономность, мир", "settings", false);
                addCustomCard(16, 244, cw, "Связь с сервером", "Проверить диагностику и локальный ключ", function():void {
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
                primary ? uint(pal.accent) : uint(pal.cardLight), 14);
            var ink:uint = primary ? uint(pal.inkOnAccent) : uint(pal.cardLightInk);
            var subInk:uint = primary ? uint(pal.inkOnAccent) : uint(pal.cardLightMuted);
            MessengerVisuals.fit(MessengerVisuals.label(card, "", 14, 11, w - 28, 14, ink, false, true), title);
            MessengerVisuals.fit(MessengerVisuals.label(card, "", 14, 34, w - 28, 11, subInk), sub);
        }
    }
}
