package
{
    import flash.display.Bitmap;
    import flash.display.DisplayObject;
    import flash.display.DisplayObjectContainer;
    import flash.display.Graphics;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.events.KeyboardEvent;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.text.TextFormat;
    import flash.events.TimerEvent;
    import flash.geom.Point;
    import flash.geom.Rectangle;
    import flash.utils.Timer;
    import gamedata.Gameplay.InteractionMenu.InteractionCategory;
    import olympus.io.CommunicationManager;
    import widgets.Gameplay.SimInfoHUD.SimInfoTray.IPhoneScreen;

    [SWF(width="1024", height="768", frameRate="30")]
    public final class TownwhisperPhoneScreen extends Sprite implements IPhoneScreen
    {
        private static const WIDTH:int = 328;
        private static const HEIGHT:int = 538;
        private static const SCREEN_MARGIN:int = 18;
        private static const BUTTON_GAP_RATIO:Number = .009;
        private static const FALLBACK_BAR_RATIO:Number = .11;
        private static const GOLD:uint = TownwhisperTheme.GOLD;
        private static const INK:uint = TownwhisperTheme.INK;
        private static const MUTED:uint = TownwhisperTheme.MUTED;
        private static const CONTACTS_ID:String = "13694543232286540471";
        private static const CONTACTS_HEX:String = "0xbe0cca8351ab42b7";
        private static const SETTINGS_ID:String = "11975403884092785944";
        private static const SETTINGS_HEX:String = "0xa6312e62592f0518";
        private static const TILE_COLORS:Array = [0x31534C, 0x3E4567, 0x644843, 0x304B63, 0x375850, 0x504764];
        private static var hotkeyStage:Stage;
        private static var launcher:DisplayObject;
        private static var mounted:TownwhisperPhoneScreen;
        private static var pendingPage:Sprite;
        private static var pendingShown:Function;
        private static var pendingMessenger:Boolean;
        private static var pendingMotion:Boolean;
        private static var unreadCount:int;
        private static var gameClock:String = "";
        private var activePage:Sprite;
        private var handset:Sprite;
        private var shell:Shape;
        private var island:PhoneIsland;
        private var displayArea:Sprite;
        private var homeScreen:Sprite;
        private var clock:TextField;
        private var categories:Array;

        internal static function bindLauncher(button:DisplayObject):void
        {
            launcher = button;
        }

        internal static function dockPoint(stage:Stage):Point
        {
            if (launcher && launcher.stage == stage && launcher.visible)
            {
                var bounds:Rectangle = launcher.getBounds(stage);
                if (!bounds.isEmpty() && bounds.top >= stage.stageHeight * .5 && bounds.top <= stage.stageHeight)
                    return new Point(bounds.left, bounds.top - stage.stageHeight * BUTTON_GAP_RATIO);
            }
            return new Point(SCREEN_MARGIN, stage.stageHeight * (1 - FALLBACK_BAR_RATIO));
        }

        internal static function openBounds(stage:Stage):Rectangle
        {
            return isOpen() && mounted.stage == stage ? mounted.getBounds(stage) : null;
        }

        public static function isOpen():Boolean
        {
            return mounted != null && mounted.stage != null && mounted.parent != null && mounted.parent.visible;
        }

        public static function bindHotkey(stage:Stage):void
        {
            if (stage == hotkeyStage) return;
            if (hotkeyStage) hotkeyStage.removeEventListener(KeyboardEvent.KEY_DOWN, togglePhone, true);
            hotkeyStage = stage;
            hotkeyStage.addEventListener(KeyboardEvent.KEY_DOWN, togglePhone, true);
        }

        private static function togglePhone(event:KeyboardEvent):void
        {
            var field:TextField = hotkeyStage.focus as TextField;
            if (event.keyCode != 80 || !event.ctrlKey || !event.shiftKey || event.altKey ||
                (field && field.type == TextFieldType.INPUT)) return;
            event.stopImmediatePropagation();
            if (isOpen()) mounted.closePhone();
            else CommunicationManager.PostServerCommand("townwhisper.phone_toggle");
        }

        public static function present(content:Sprite, shown:Function, messenger:Boolean = false,
                                       motion:Boolean = true):void
        {
            if (isOpen())
            {
                mounted.showPage(content, messenger, motion);
                if (shown != null) shown();
            }
            else
            {
                pendingPage = content;
                pendingShown = shown;
                pendingMessenger = messenger;
                pendingMotion = motion;
                CommunicationManager.PostServerCommand("interactions.phone_choices");
            }
        }

        public static function discard(content:Sprite):void
        {
            if (pendingPage == content)
            {
                pendingPage = null;
                pendingShown = null;
            }
            if (mounted && mounted.activePage == content)
            {
                mounted.activePage = null;
                mounted.draw(true);
            }
        }

        public static function updateBadge(count:int):void
        {
            count = Math.max(0, count);
            if (unreadCount == count) return;
            unreadCount = count;
            if (isOpen() && !mounted.activePage) mounted.draw();
        }

        public static function updateClock(value:String):void
        {
            if (value == gameClock) return;
            gameClock = value;
            if (isOpen() && mounted.clock) mounted.clock.text = value;
        }

        public static function pushIsland(kind:String, title:String, cmd:String = "", arg:String = ""):void
        {
            if (isOpen() && mounted.island)
                mounted.island.notify(kind, title, cmd, arg);
        }

        public static function refreshAppearance():void
        {
            if (!isOpen()) return;
            mounted.refreshShell();
            mounted.fitViewport();
            if (!mounted.activePage) mounted.draw();
        }

        private function showPage(content:Sprite, messenger:Boolean, motion:Boolean):void
        {
            prepareHandset();
            var previous:Sprite = activePage;
            activePage = content;
            if (previous != content) HudPhoneContacts.phoneDetached(previous);
            clearDisplay();
            content.scaleX = content.scaleY = 1;
            content.x = content.y = 0;
            if (!messenger)
            {
                content.scaleX = content.scaleY = Math.min(WIDTH / content.width, HEIGHT / content.height);
                content.x = (MessengerVisuals.WIDTH - content.width) / 2;
                content.y = (MessengerVisuals.HEIGHT - content.height) / 2;
            }
            displayArea.addChild(content);
            if (motion) MessengerVisuals.animate(content, 9);
        }

        private function clearDisplay():void
        {
            // This Scaleform build throws #2006 for bulk removal on an empty display list.
            while (displayArea && displayArea.numChildren > 0)
                displayArea.removeChildAt(displayArea.numChildren - 1);
        }

        private function prepareHandset():void
        {
            if (handset) return;
            handset = new Sprite();
            addChild(handset);
            refreshShell();
            displayArea = new Sprite();
            displayArea.x = 10;
            displayArea.y = PhoneBody.SCREEN_TOP;
            displayArea.scrollRect = new Rectangle(0, 0, MessengerVisuals.WIDTH, MessengerVisuals.HEIGHT);
            handset.addChild(displayArea);
            clock = MessengerVisuals.label(handset, gameClock, 21, 2, 70, 13, TownwhisperTheme.INK_COLOR);
            island = new PhoneIsland();
            island.x = 96;
            island.y = 2;
            handset.addChild(island);
            var close:Sprite = TownwhisperTheme.button(handset, 335, 3, 29, 19, function():void { closePhone(); });
            centeredText(close, "×", 1, -2, 27, 16);
            var home:Sprite = TownwhisperTheme.button(handset, 128, 595, 124, 19, goHome, false, 0x202B2C);
            centeredText(home, "Домой", 2, 0, 120, 12);
            MessengerVisuals.animate(handset, 13);
        }

        private function refreshShell():void
        {
            if (!handset) return;
            if (shell) handset.removeChild(shell);
            shell = PhoneBody.frame();
            handset.addChildAt(shell, 0);
        }

        private function goHome():void
        {
            var content:Sprite = activePage;
            activePage = null;
            screens = [];
            previousPages = [];
            page = 0;
            HudConversation.phoneDetached(content);
            HudPhoneContacts.phoneDetached(content);
            TownwhisperInGamePanels.phoneDetached(content);
            CommunicationManager.PostServerCommand("townwhisper.phone_home", "home");
            draw(true);
        }

        private var tools:Array;
        private var selectAction:Function;
        private var closePhone:Function;
        private var screens:Array = [];
        private var previousPages:Array = [];
        private var page:int = 0;
        private var quiet:Boolean;
        private var selectedAffordance:String;
        private var layoutStage:Stage;
        private var opening:Timer;

        public static function Mount(panel:Object, current:DisplayObject, categories:Array, tools:Array,
                                     select:Function, selected:String, screenType:int, categoryIndex:int,
                                     close:Function):DisplayObject
        {
            var container:DisplayObjectContainer = panel as DisplayObjectContainer;
            HudConversation.Enable(container.stage);
            var surface:TownwhisperPhoneScreen = current as TownwhisperPhoneScreen;
            if (!surface)
            {
                var stockBackground:DisplayObject = panel.mcPhoneColorBg;
                surface = new TownwhisperPhoneScreen();
                if (current && current.parent == container) container.removeChild(current);
                container.addChild(surface);
                surface.addEventListener(Event.ADDED_TO_STAGE, surface.bindViewport);
                surface.addEventListener(Event.REMOVED_FROM_STAGE, surface.onDetach);
                panel.mcBg.visible = false;
                stockBackground.visible = false;
            }
            surface.bindViewport();
            surface.selectAction = select;
            surface.closePhone = close;
            surface.quiet = Boolean(CommunicationManager.CallGameService("GetPhoneSilence"));
            surface.selectedAffordance = selected;
            surface.SetData(categories, tools, screenType == 1 ? categoryIndex : -1);
            mounted = surface;
            if (pendingPage)
            {
                surface.showPage(pendingPage, pendingMessenger, pendingMotion);
                pendingPage = null;
                var shown:Function = pendingShown;
                pendingShown = null;
                if (shown != null) shown();
            }
            if (!surface.activePage)
            {
                CommunicationManager.PostServerCommand("townwhisper.appearance", "sync");
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "clock");
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "badge");
            }
            return surface;
        }

        private function bindViewport(event:Event = null):void
        {
            if (!stage) return;
            fitViewport();
            if (layoutStage == stage) return;
            layoutStage = stage;
            layoutStage.addEventListener(Event.RESIZE, fitViewport);
            opening = new Timer(50, 20);
            opening.addEventListener(TimerEvent.TIMER, fitViewport);
            opening.start();
        }

        private function fitViewport(event:Event = null):void
        {
            if (!stage || !parent) return;
            var origin:Point = parent.localToGlobal(new Point());
            var unit:Point = parent.localToGlobal(new Point(1, 1));
            var horizontalScale:Number = Math.abs(unit.x - origin.x);
            var verticalScale:Number = Math.abs(unit.y - origin.y);
            if (horizontalScale < .001 || verticalScale < .001) return;

            var dock:Point = dockPoint(stage);
            var bottom:Number = dock.y;
            var frameWidth:Number = PhoneBody.WIDTH;
            var frameHeight:Number = PhoneBody.HEIGHT;
            var ratio:Number = TownwhisperTheme.sizeRatio(TownwhisperTheme.phoneSize);
            var fit:Number = Math.min(ratio, stage.stageWidth * ratio * .28 / (frameWidth * horizontalScale),
                                     stage.stageHeight * ratio * .55 / (frameHeight * verticalScale),
                                     (bottom - SCREEN_MARGIN) / (frameHeight * verticalScale));
            if (fit <= 0) return;
            scaleX = scaleY = fit;
            var widthInStage:Number = frameWidth * fit * horizontalScale;
            var heightInStage:Number = frameHeight * fit * verticalScale;
            var left:Number = Math.max(SCREEN_MARGIN, Math.min(dock.x, stage.stageWidth - SCREEN_MARGIN - widthInStage));
            var top:Number = bottom - heightInStage;
            var placement:Point = parent.globalToLocal(new Point(left, top));
            x = placement.x;
            y = placement.y;
            HudConversation.positionComposer();
        }

        private function onDetach(event:Event):void
        {
            if (event.target != this) return;
            if (mounted == this) mounted = null;
            HudConversation.positionComposer();
            var content:Sprite = activePage;
            activePage = null;
            HudConversation.phoneDetached(content);
            HudPhoneContacts.phoneDetached(content);
            TownwhisperInGamePanels.phoneDetached(content);
            TownwhisperNavigation.clear();
            if (island) { island.dispose(); island = null; }
            CommunicationManager.PostServerCommand("townwhisper.phone_home", "home");
            clearDisplay();
            if (layoutStage)
            {
                layoutStage.removeEventListener(Event.RESIZE, fitViewport);
                layoutStage = null;
            }
            if (opening)
            {
                opening.stop();
                opening.removeEventListener(TimerEvent.TIMER, fitViewport);
                opening = null;
            }
        }

        public function SetData(menuCategories:Array, menuTools:Array, index:int,
                                transition:Boolean = false):InteractionCategory
        {
            categories = menuCategories;
            tools = menuTools;
            screens = [];
            previousPages = [];
            page = 0;
            if (index >= 0 && index < categories.length)
            {
                var category:InteractionCategory = categories[index] as InteractionCategory;
                screens.push(category);
                previousPages.push(0);
                for (var itemIndex:int = 0; itemIndex < category.items.length; itemIndex++)
                    if (category.items[itemIndex].affordance_id == selectedAffordance) page = int(itemIndex / 6);
                draw();
                return category;
            }
            draw();
            return null;
        }

        public function RefreshUIForCategories(changes:Array):void { draw(); }
        public function RetrieveCategoryPosition(index:int):Point { return null; }
        public function OnScreenSwitchComplete(index:int):void {}
        public function TryRemoveScreenFocus():void {}

        private function draw(motion:Boolean = false):void
        {
            if (activePage) return;
            prepareHandset();
            clearDisplay();
            homeScreen = new Sprite();
            homeScreen.x = (MessengerVisuals.WIDTH - WIDTH) / 2;
            homeScreen.y = 12;
            displayArea.addChild(homeScreen);

            var home:Boolean = !screens.length;
            var section:InteractionCategory = home ? null : screens[screens.length - 1] as InteractionCategory;
            var navTitle:String = home ? "Телефон" : section ? String(section.displayText) : "Действия";
            if (home) drawHome();
            else
            {
                label(homeScreen, navTitle, 20, 49, 2.4, TownwhisperTheme.INK_COLOR, 289);
                drawActions(section);
            }
            if (motion) MessengerVisuals.animate(homeScreen, 9);
        }

        private function drawHome():void
        {
            var hero:Sprite = new Sprite();
            hero.x = 16;
            hero.y = 5;
            hero.scrollRect = new Rectangle(0, 0, 296, 111);
            homeScreen.addChild(hero);
            var art:Bitmap = PhoneIconAtlas.wallpaper(TownwhisperTheme.themeId);
            art.width = 336; art.height = 111;
            hero.addChild(art);
            var border:Shape = new Shape();
            border.graphics.lineStyle(1, TownwhisperTheme.EDGE, .7);
            border.graphics.drawRect(0, 0, 295, 110);
            hero.addChild(border);
            label(hero, "Townwhisper", 12, 21, 2.35, TownwhisperTheme.INK_COLOR, 246);
            var inboxSize:String = unreadCount ? "Непрочитанных: " + unreadCount : "Входящие";
            label(hero, inboxSize, 15, 60, 1.25, TownwhisperTheme.GOLD_COLOR, 188);
            pill(17, 123, 105, 26, "Оформление", openAppearance);
            pill(128, 123, 88, 26, quiet ? "Без звука" : "Со звуком", toggleSilence);
            pill(222, 123, 89, 26, "Сервис", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });
            nativeAppBar();
            var dock:Shape = new Shape();
            homeScreen.addChild(dock);
            MessengerVisuals.box(dock.graphics, 12, 432, 304, 98, 25, TownwhisperTheme.FIELD);
            dockApp(23, "inbox", "СМС");
            dockApp(122, "contacts", "Контакты");
            dockApp(221, "settings", "Настройки");
            var apps:Array = categories.slice();
            if (tools.length) apps.push(null);
            drawPager(apps.length);
            for (var index:int = page * 6; index < Math.min(apps.length, page * 6 + 6); index++)
                addApp(apps[index] as InteractionCategory, index);
        }

        private function dockApp(x:Number, kind:String, title:String):void
        {
            var caption:TextField;
            var item:Sprite = widget(x, 442, 84, 75, TownwhisperTheme.palette.accent, function():void {
                caption.text = "Открываем…";
                CommunicationManager.PostServerCommand("townwhisper.phone_home", kind);
            });
            var icon:Shape = PhoneBody.glyph(kind);
            icon.x = 25; icon.y = 12;
            item.addChild(icon);
            caption = centeredText(item, title, 4, 50, 76, 14);
            if (kind == "inbox" && unreadCount) unreadBadge(item, 55, 3);
        }

        private function unreadBadge(owner:Sprite, x:Number, y:Number):void
        {
            var badge:Shape = new Shape();
            MessengerVisuals.box(badge.graphics, x, y, 26, 19, 19, GOLD);
            owner.addChild(badge);
            var count:String = unreadCount > 99 ? "99+" : String(unreadCount);
            var field:TextField = centeredText(owner, count, x + 1, y + 1, 24, 11);
            field.textColor = 0x242323;
        }

        private function nativeAppBar():void
        {
            var apps:Array = [
                ["feed", "Лента"],
                ["tree", "Связи"],
                ["memory", "Память"],
                ["sim", "Персонаж"],
                ["coop", "Кооп"],
                ["ui_config", "Настройки"]
            ];
            for (var i:int = 0; i < apps.length; i++)
            {
                var col:int = i % 3;
                var row:int = int(i / 3);
                var kind:String = apps[i][0];
                var title:String = apps[i][1];
                (function(targetKind:String, btnX:Number, btnY:Number, btnTitle:String):void {
                    pill(btnX, btnY, 96, 25, btnTitle, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.phone_home", targetKind);
                    });
                })(kind, 14 + col * 102, 154 + row * 28, title);
            }
        }

        private function addApp(category:InteractionCategory, index:int):void
        {
            var slot:int = index % 6;
            var title:String = category ? String(category.displayText) : "Действия";
            var isMessenger:Boolean = category != null && (/^(общение|социальное|social|communication|chat)$/i.test(title) ||
                String(Object(category).CategoryInfo.key) == "105919");
            var messageLabel:TextField;
            var tile:Sprite = widget(20 + (slot % 3) * 98, 214 + int(slot / 3) * 84, 91, 78,
                                     TILE_COLORS[index % TILE_COLORS.length],
                                     function():void {
                                         if (isMessenger)
                                         {
                                             messageLabel.text = "Открываем…";
                                             CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                                         }
                                         else openSection(category);
                                     });
            if (isMessenger)
            {
                var art:Shape = PhoneBody.glyph("inbox");
                art.scaleX = art.scaleY = 1.45;
                art.x = 22; art.y = 9;
                tile.addChild(art);
                messageLabel = centeredText(tile, "Сообщения", 5, 60, 81, 13);
                if (unreadCount) unreadBadge(tile, 61, 4);
                return;
            }
            var icon:Bitmap = PhoneIconAtlas.forCategory(title, category == null);
            icon.width = icon.height = 46;
            icon.x = 22.5;
            icon.y = 8;
            tile.addChild(icon);
            var lines:Array = SpeechLettering.wrap(title, 13);
            for (var line:int = 0; line < Math.min(2, lines.length); line++)
                centeredText(tile, lines[line], 5, 57 + line * 13, 81, 12);
            if (category && category.ShouldDisplayNotification())
            {
                var dot:Shape = new Shape();
                capsule(dot.graphics, 73, 9, 8, 8, GOLD);
                tile.addChild(dot);
            }
        }

        private function drawActions(section:InteractionCategory):void
        {
            actionChip(20, 7, 95, "‹ Назад", goBack);
            var entries:Array = (section ? section.items : tools).filter(function(entry:Object, index:int, all:Array):Boolean {
                if (entry is InteractionCategory) return true;
                var guid:String = String(entry.affordance_id).toLowerCase();
                return guid != CONTACTS_ID && guid != CONTACTS_HEX && guid != SETTINGS_ID && guid != SETTINGS_HEX;
            });
            drawPager(entries.length);
            for (var index:int = page * 6; index < Math.min(entries.length, page * 6 + 6); index++)
                addAction(entries[index], 104 + index % 6 * 60);
            if (!entries.length) label(homeScreen, "Нет доступных действий", 20, 112, 1.4, MUTED, 288);
        }

        private function addAction(entry:Object, top:Number):void
        {
            var child:InteractionCategory = entry as InteractionCategory;
            var disabled:Boolean = !child && entry.bDisabled;
            var callback:Function = disabled ? null : child ?
                function():void { openSection(child); } : function():void { selectAction(entry); };
            var title:String = child ? String(child.displayText) : String(entry.loc_string);
            var detail:String = disabled ? String(entry.disabled_text) : "";
            var highlighted:Boolean = !child && selectedAffordance && entry.affordance_id == selectedAffordance;
            var row:Sprite = widget(20, top, 288, 51, highlighted ? 0x6E554C : TownwhisperTheme.SURFACE, callback);
            var lines:Array = SpeechLettering.wrap(title, 38);
            var y:int = detail || lines.length > 1 ? 10 : 18;
            label(row, lines[0], 10, y - 3, 1.1, disabled ? MUTED : INK, 250);
            if (detail) label(row, detail, 10, 24, 1.1, MUTED, 250);
            else if (lines.length > 1) label(row, lines.slice(1).join(" "), 10, 24, 1.1, INK, 250);
            if (child) label(row, "›", 268, 14, 1.6, GOLD, 18);
            else if (entry.display_notification)
            {
                var dot:Shape = new Shape();
                capsule(dot.graphics, 273, 12, 6, 6, GOLD);
                row.addChild(dot);
            }
        }

        private function drawPager(total:int):void
        {
            var pages:int = Math.max(1, Math.ceil(total / 6));
            if (pages <= 1) return;
            var top:int = screens.length ? 473 : 389;
            if (page > 0) pill(65, top, 35, 29, "‹", function():void { page--; draw(true); });
            if (page + 1 < pages) pill(228, top, 35, 29, "›", function():void { page++; draw(true); });
            centeredText(homeScreen, (page + 1) + " / " + pages, 109, top + 5, 110, 14);
        }

        private function openSection(category:InteractionCategory):void
        {
            screens.push(category);
            previousPages.push(page);
            page = 0;
            draw(true);
        }

        private function goBack():void
        {
            screens.pop();
            page = int(previousPages.pop());
            draw(true);
        }
        private function openAppearance():void
        {
            CommunicationManager.PostServerCommand("townwhisper.appearance", "open");
        }

        private function toggleSilence():void
        {
            CommunicationManager.PostServerCommand("ui.toggle_silence_phone");
            quiet = !quiet;
            draw();
        }

        private function actionChip(x:Number, y:Number, width:Number, title:String, click:Function):void
        {
            var item:Sprite = widget(x, y, width, 31, 0x42665C, click);
            label(item, title, 10, 6, 1.4, INK, width - 18);
        }

        private function pill(x:Number, y:Number, width:Number, height:Number, title:String, click:Function):void
        {
            var item:Sprite = widget(x, y, width, height, TownwhisperTheme.SURFACE, click);
            centeredText(item, title, 3, (height - 18) / 2, width - 6, 13);
        }

        private function widget(x:Number, y:Number, width:Number, height:Number, tint:uint, click:Function):Sprite
        {
            if (click) return TownwhisperTheme.button(homeScreen, x, y, width, height, click, false, tint);
            var item:Sprite = new Sprite();
            item.x = x; item.y = y;
            capsule(item.graphics, 0, 0, width, height, tint);
            homeScreen.addChild(item);
            return item;
        }

        private function capsule(target:Graphics, x:Number, y:Number, width:Number, height:Number, tint:uint):void
        {
            target.beginFill(tint);
            target.drawRoundRect(x, y, width, height, 13);
            target.endFill();
        }

        private function label(target:Sprite, value:String, x:Number, y:Number, size:Number, color:uint,
                               width:Number = 180):void
        {
            MessengerVisuals.fit(MessengerVisuals.label(target, "", x, y, width, Math.round(size * 11), color), value);
        }

        private function centeredText(target:Sprite, value:String, x:Number, y:Number, width:Number, size:int):TextField
        {
            var field:TextField = MessengerVisuals.label(target, "", x, y, width, size);
            var format:TextFormat = field.defaultTextFormat;
            format.align = "center";
            field.defaultTextFormat = format;
            field.text = value;
            while (size > 11 && field.textWidth + 4 > field.width)
            {
                format.size = --size;
                field.defaultTextFormat = format;
                field.setTextFormat(format);
            }
            MessengerVisuals.fit(field, value);
            return field;
        }

    }
}
