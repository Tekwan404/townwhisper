package
{
    import flash.display.Bitmap;
    import flash.display.DisplayObject;
    import flash.display.DisplayObjectContainer;
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.display.Stage;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.events.KeyboardEvent;
    import flash.filters.DropShadowFilter;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.text.TextFormat;
    import flash.events.TimerEvent;
    import flash.geom.Matrix;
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
        private static const CONTACTS_ID:String = "13694543232286540471";
        private static const CONTACTS_HEX:String = "0xbe0cca8351ab42b7";
        private static const SETTINGS_ID:String = "11975403884092785944";
        private static const SETTINGS_HEX:String = "0xa6312e62592f0518";
        private static const STOCK_GRADIENTS:Array = [
            [0x4D94F5, 0x2A63C4],
            [0x63C987, 0x2F965A],
            [0xF2995E, 0xC95B34],
            [0x9D77F0, 0x6144B8],
            [0x56CBE0, 0x2B8AA8],
            [0xEB759D, 0xB83D69],
            [0xE8BA5A, 0xBD8528],
            [0x7689B3, 0x4A5B82]
        ];
        private static var hotkeyStage:Stage;
        private static var launcher:DisplayObject;
        private static var mounted:TownwhisperPhoneScreen;
        private static var pendingPage:Sprite;
        private static var pendingShown:Function;
        private static var pendingMessenger:Boolean;
        private static var pendingMotion:Boolean;
        private static var unreadCount:int;
        private static var gameClock:String = "";
        private static var gameDay:String = "";
        private static var activeMood:String = "fine";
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
            var parts:Array = (value || "").split("|");
            var timePart:String = parts.length > 0 ? String(parts[0]) : "";
            var dayPart:String = parts.length > 1 ? String(parts[1]) : "";
            var moodPart:String = parts.length > 2 ? String(parts[2]) : activeMood;
            var changed:Boolean = timePart != gameClock || dayPart != gameDay || moodPart != activeMood;
            gameClock = timePart;
            gameDay = dayPart;
            activeMood = moodPart || "fine";
            if (isOpen() && mounted.clock) mounted.clock.text = gameClock;
            if (changed && isOpen() && !mounted.activePage) mounted.draw();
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
            if (motion) MessengerVisuals.animate(content, 10);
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

            clock = MessengerVisuals.label(handset, gameClock, 20, 4, 62, 12, 0xF5F7FA, false, true);
            island = new PhoneIsland();
            island.x = 97;
            island.y = 4;
            handset.addChild(island);

            var closeBtn:Sprite = new Sprite();
            closeBtn.x = 342; closeBtn.y = 4;
            closeBtn.buttonMode = true; closeBtn.mouseChildren = false;
            MessengerVisuals.box(closeBtn.graphics, 0, 0, 24, 19, 9, 0x24314B, .95);
            centeredText(closeBtn, "×", 0, -1, 24, 15, 0xF5F7FA);
            closeBtn.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { closePhone(); });
            handset.addChild(closeBtn);

            // Subtle bottom home indicator pill
            var homeHit:Sprite = new Sprite();
            homeHit.x = 116; homeHit.y = 595;
            homeHit.buttonMode = true; homeHit.mouseChildren = false;
            var paintHomeBar:Function = function(alphaVal:Number):void {
                homeHit.graphics.clear();
                homeHit.graphics.beginFill(0xFFFFFF, 0);
                homeHit.graphics.drawRect(0, 0, 148, 20);
                homeHit.graphics.endFill();
                MessengerVisuals.box(homeHit.graphics, 20, 9, 108, 4.5, 3, 0xF5F7FA, alphaVal);
            };
            paintHomeBar(.52);
            homeHit.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void { paintHomeBar(.92); });
            homeHit.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void { paintHomeBar(.52); });
            homeHit.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { goHome(); });
            handset.addChild(homeHit);

            MessengerVisuals.animate(handset, 16);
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
                                     stage.stageHeight * ratio * .60 / (frameHeight * verticalScale),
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
                    if (category.items[itemIndex].affordance_id == selectedAffordance) page = int(itemIndex / 7);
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
            homeScreen.x = 0;
            homeScreen.y = 0;
            displayArea.addChild(homeScreen);

            var home:Boolean = !screens.length;
            var section:InteractionCategory = home ? null : screens[screens.length - 1] as InteractionCategory;
            var navTitle:String = home ? "Телефон" : section ? String(section.displayText) : "Действия";
            if (home) drawHome();
            else drawActions(section, navTitle);
            if (motion) MessengerVisuals.animate(homeScreen, 10);
        }

        private function drawHome():void
        {
            // Full-bleed twilight wallpaper background layer
            var wall:Bitmap = PhoneIconAtlas.wallpaper(TownwhisperTheme.themeId);
            var scale:Number = Math.max(MessengerVisuals.WIDTH / wall.width, MessengerVisuals.HEIGHT / wall.height);
            wall.scaleX = wall.scaleY = scale;
            wall.x = (MessengerVisuals.WIDTH - wall.width) * .5;
            wall.y = (MessengerVisuals.HEIGHT - wall.height) * .5;
            homeScreen.addChild(wall);

            // Soft dusk veil for legible icons & labels while keeping glowing town visible below
            var veil:Shape = new Shape();
            var m:Matrix = new Matrix();
            m.createGradientBox(MessengerVisuals.WIDTH, MessengerVisuals.HEIGHT, Math.PI * .5);
            veil.graphics.beginGradientFill(GradientType.LINEAR,
                [0x10182B, 0x151F35, 0x0E1526], [.42, .26, .58], [0, 140, 255], m);
            veil.graphics.drawRect(0, 0, MessengerVisuals.WIDTH, MessengerVisuals.HEIGHT);
            veil.graphics.endFill();
            homeScreen.addChild(veil);

            // Top Wide Widget Card: Game Time & Day left, Active Sim Mood right
            var widgetCard:Sprite = new Sprite();
            widgetCard.x = 12; widgetCard.y = 10;
            widgetCard.graphics.lineStyle(1, 0xFFFFFF, .22);
            widgetCard.graphics.beginFill(0x151F35, .80);
            widgetCard.graphics.drawRoundRect(0, 0, 336, 74, 18);
            widgetCard.graphics.endFill();
            widgetCard.graphics.lineStyle();
            homeScreen.addChild(widgetCard);

            var clockDisplay:String = gameClock || "--:--";
            MessengerVisuals.label(widgetCard, clockDisplay, 14, 10, 118, 26, 0xF5F7FA, false, true);
            var subLeft:String = (gameDay ? gameDay + " · " : "") + (unreadCount ? ("Новых: " + unreadCount) : "TownWhisper");
            MessengerVisuals.fit(MessengerVisuals.label(widgetCard, "", 14, 46, 178, 12,
                unreadCount ? 0x58DEC9 : 0xB4C4DF), subLeft);

            // Right side: active mood pill + quick sound & server status icon buttons
            var moodTxt:String = TownwhisperComponents.moodRu(activeMood);
            TownwhisperComponents.statusPill(widgetCard, 212, 12, 110, 22, moodTxt, 0x24314B, 0x58DEC9);
            heroIconBtn(widgetCard, 254, 40, quiet ? "sound_off" : "sound_on", toggleSilence);
            heroIconBtn(widgetCard, 290, 40, "status", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });

            // 4-column App Grid (TownWhisper native apps + Stock Sims 4 categories)
            nativeAppBar();

            // Stock Sims 4 Apps (4 columns x 2 rows = 8 per page, with visible wallpaper breathing room above dock!)
            var apps:Array = categories.slice();
            if (tools.length) apps.push(null);
            drawInlinePager(apps.length, 248);
            for (var index:int = page * 8; index < Math.min(apps.length, page * 8 + 8); index++)
                addApp(apps[index] as InteractionCategory, index);

            // Bottom Frosted Dock (4 glossy primary apps, leaving visible wallpaper gap y=408..480)
            var dock:Shape = new Shape();
            homeScreen.addChild(dock);
            dock.graphics.lineStyle(1, 0xFFFFFF, .22);
            dock.graphics.beginFill(0x151F35, .82);
            dock.graphics.drawRoundRect(12, 484, 336, 72, 22);
            dock.graphics.endFill();
            dock.graphics.lineStyle();

            dockApp(22, "inbox", "СМС", 0x58DEC9, 0x26A896);
            dockApp(104, "contacts", "Контакты", 0x5EA8F5, 0x2E6BC7);
            dockApp(186, "feed", "Лента", 0xF57B8C, 0xC4415A);
            dockApp(268, "settings", "Настройки", 0x8A9BB8, 0x536482);
        }

        private function heroIconBtn(owner:Sprite, x:Number, y:Number, glyphKind:String, onClick:Function):void
        {
            var b:Sprite = new Sprite();
            b.x = x; b.y = y;
            b.buttonMode = true; b.mouseChildren = false;
            MessengerVisuals.box(b.graphics, 0, 0, 28, 26, 10, 0x24314B, .95);
            var g:Shape = PhoneBody.appGlyph(glyphKind, 0xF5F7FA);
            g.scaleX = g.scaleY = .78;
            g.x = 4.6; g.y = 3.6;
            b.addChild(g);
            b.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { onClick(); });
            owner.addChild(b);
        }

        private function dockApp(x:Number, kind:String, title:String, cTop:uint, cBot:uint):void
        {
            var holder:Sprite = new Sprite();
            holder.x = x; holder.y = 491;
            holder.buttonMode = true; holder.mouseChildren = false;
            holder.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                CommunicationManager.PostServerCommand("townwhisper.phone_home", kind);
            });
            var icon:Sprite = PhoneBody.toyAppIcon(kind, cTop, cBot, 42);
            icon.x = 14; icon.y = 0;
            holder.addChild(icon);
            centeredText(holder, title, 0, 44, 70, 10, 0xF5F7FA);
            if (kind == "inbox" && unreadCount) unreadBadge(holder, 45, -3);
            homeScreen.addChild(holder);
        }

        private function unreadBadge(owner:Sprite, x:Number, y:Number):void
        {
            var badge:Shape = new Shape();
            MessengerVisuals.box(badge.graphics, x, y, 22, 16, 8, 0xFF5A73);
            owner.addChild(badge);
            var count:String = unreadCount > 99 ? "99+" : String(unreadCount);
            centeredText(owner, count, x, y + 1, 22, 10, 0xFFFFFF);
        }

        private function nativeAppBar():void
        {
            // 4-column glossy toy-volume TownWhisper app row (plus 2 on row 2 left)
            var apps:Array = [
                ["tree", "Связи", 0x5AD99E, 0x26996A],
                ["memory", "Память", 0x9C84FA, 0x5E46C7],
                ["sim", "Персонаж", 0xF7B959, 0xC97C24],
                ["coop", "Кооп", 0x5AC8F5, 0x2682BD],
                ["ui_config", "Таймеры", 0x5CE0CF, 0x2B968B]
            ];
            for (var i:int = 0; i < apps.length; i++)
            {
                var col:int = i % 4;
                var row:int = int(i / 4);
                var kind:String = apps[i][0];
                var title:String = apps[i][1];
                var cTop:uint = uint(apps[i][2]);
                var cBot:uint = uint(apps[i][3]);
                (function(targetKind:String, bx:Number, by:Number, btnTitle:String, ct:uint, cb:uint):void {
                    var cell:Sprite = new Sprite();
                    cell.x = bx; cell.y = by;
                    cell.buttonMode = true; cell.mouseChildren = false;
                    var ico:Sprite = PhoneBody.toyAppIcon(targetKind, ct, cb, 46);
                    ico.x = 17; ico.y = 0;
                    cell.addChild(ico);
                    centeredText(cell, btnTitle, 0, 49, 80, 11, 0xF5F7FA);
                    cell.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.phone_home", targetKind);
                    });
                    homeScreen.addChild(cell);
                })(kind, 12 + col * 85, 96 + row * 74, title, cTop, cBot);
            }
        }

        private function addApp(category:InteractionCategory, index:int):void
        {
            var slot:int = index % 8;
            var title:String = category ? String(category.displayText) : "Действия";
            var isMessenger:Boolean = category != null && (/^(общение|социальное|social|communication|chat)$/i.test(title) ||
                String(Object(category).CategoryInfo.key) == "105919");
            var col:int = slot % 4;
            var row:int = int(slot / 4);
            var cell:Sprite = new Sprite();
            cell.x = 12 + col * 85;
            cell.y = 264 + row * 72;
            cell.buttonMode = true;
            cell.mouseChildren = false;
            cell.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                if (isMessenger) CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                else openSection(category);
            });

            var grad:Array = STOCK_GRADIENTS[index % STOCK_GRADIENTS.length];
            if (isMessenger)
            {
                var mIco:Sprite = PhoneBody.toyAppIcon("inbox", 0x58DEC9, 0x26A896, 44);
                mIco.x = 18; mIco.y = 0;
                cell.addChild(mIco);
                centeredText(cell, "Чаты", 0, 47, 80, 10, 0xF5F7FA);
                if (unreadCount) unreadBadge(cell, 52, -3);
                homeScreen.addChild(cell);
                return;
            }

            var bg:Shape = new Shape();
            var mx:Matrix = new Matrix();
            mx.createGradientBox(44, 44, Math.PI * .38);
            bg.graphics.lineStyle(1, 0xFFFFFF, .25);
            bg.graphics.beginGradientFill(GradientType.LINEAR, grad, [1, 1], [0, 255], mx);
            bg.graphics.drawRoundRect(18, 0, 44, 44, 14);
            bg.graphics.endFill();
            bg.graphics.lineStyle();
            bg.graphics.beginFill(0xFFFFFF, .20);
            bg.graphics.drawRoundRect(22, 3, 36, 15, 10);
            bg.graphics.endFill();
            cell.addChild(bg);

            var icon:Bitmap = PhoneIconAtlas.forCategory(title, category == null);
            icon.width = icon.height = 32;
            icon.x = 24;
            icon.y = 6;
            cell.addChild(icon);
            centeredText(cell, title, 0, 47, 80, 10, 0xF5F7FA);
            if (category && category.ShouldDisplayNotification())
            {
                var dot:Shape = new Shape();
                MessengerVisuals.box(dot.graphics, 56, 2, 8, 8, 8, 0xF6C976);
                cell.addChild(dot);
            }
            homeScreen.addChild(cell);
        }

        private function drawActions(section:InteractionCategory, navTitle:String):void
        {
            MessengerVisuals.screen(homeScreen);
            TownwhisperComponents.screenHeader(homeScreen, navTitle, goBack, "Действия телефона");
            var entries:Array = (section ? section.items : tools).filter(function(entry:Object, index:int, all:Array):Boolean {
                if (entry is InteractionCategory) return true;
                var guid:String = String(entry.affordance_id).toLowerCase();
                return guid != CONTACTS_ID && guid != CONTACTS_HEX && guid != SETTINGS_ID && guid != SETTINGS_HEX;
            });
            for (var index:int = page * 7; index < Math.min(entries.length, page * 7 + 7); index++)
                addAction(entries[index], 62 + (index % 7) * 62);
            if (!entries.length)
            {
                TownwhisperComponents.drawLightCard(homeScreen, 12, 66, 336, 62, 14);
                MessengerVisuals.label(homeScreen, "Нет доступных действий", 24, 86, 312, 13, TownwhisperTheme.CARD_LIGHT_MUTED);
            }
            drawFooterPager(entries.length, 7);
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

            var row:Sprite = TownwhisperTheme.button(homeScreen, 12, top, 336, 54, callback,
                                                     highlighted, highlighted ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.CARD_LIGHT, 13);
            if (disabled) row.alpha = .62;
            var titleInk:uint = highlighted ? TownwhisperTheme.INK_ON_ACCENT : (disabled ? TownwhisperTheme.CARD_LIGHT_MUTED : TownwhisperTheme.CARD_LIGHT_INK);
            var lines:Array = SpeechLettering.wrap(title, 36);
            var y:int = detail || lines.length > 1 ? 8 : 17;
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, y, 286, 13, titleInk, false, !disabled), lines[0]);
            if (detail)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 28, 286, 11, TownwhisperTheme.CARD_LIGHT_MUTED), detail);
            else if (lines.length > 1)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 28, 286, 12, titleInk), lines.slice(1).join(" "));
            if (child) MessengerVisuals.label(row, "›", 312, 13, 18, 19, TownwhisperTheme.SHELL);
            else if (entry.display_notification)
            {
                var dot:Shape = new Shape();
                MessengerVisuals.box(dot.graphics, 314, 22, 7, 7, 7, TownwhisperTheme.ACCENT_COLOR);
                row.addChild(dot);
            }
        }

        private function drawInlinePager(total:int, top:int):void
        {
            var pages:int = Math.max(1, Math.ceil(total / 8));
            if (pages <= 1) return;
            MessengerVisuals.label(homeScreen, "ИГРОВЫЕ ПРИЛОЖЕНИЯ", 16, top, 180, 10, 0xC8D4EA, false, true);
            if (page > 0) TownwhisperComponents.iconButton(homeScreen, 260, top - 4, 22, "‹", function():void { page--; draw(true); });
            centeredText(homeScreen, (page + 1) + "/" + pages, 284, top - 1, 36, 10, 0xF5F7FA);
            if (page + 1 < pages) TownwhisperComponents.iconButton(homeScreen, 322, top - 4, 22, "›", function():void { page++; draw(true); });
        }

        private function drawFooterPager(total:int, perPage:int):void
        {
            var pages:int = Math.max(1, Math.ceil(total / perPage));
            if (pages <= 1) return;
            var top:int = 524;
            if (page > 0) TownwhisperComponents.ghostButton(homeScreen, 12, top, 78, 30, "‹ Назад", function():void { page--; draw(true); });
            centeredText(homeScreen, (page + 1) + " / " + pages, 120, top + 6, 120, 12, TownwhisperTheme.MUTED_COLOR);
            if (page + 1 < pages) TownwhisperComponents.ghostButton(homeScreen, 270, top, 78, 30, "Дальше ›", function():void { page++; draw(true); });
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

        private function toggleSilence():void
        {
            CommunicationManager.PostServerCommand("ui.toggle_silence_phone");
            quiet = !quiet;
            draw();
        }

        private function centeredText(target:Sprite, value:String, x:Number, y:Number, width:Number, size:int, color:uint = 0xFFFFFFFF):TextField
        {
            var field:TextField = MessengerVisuals.label(target, "", x, y, width, size, color);
            var format:TextFormat = field.defaultTextFormat;
            format.align = "center";
            field.defaultTextFormat = format;
            field.text = value;
            while (size > 9 && field.textWidth + 4 > field.width)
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
