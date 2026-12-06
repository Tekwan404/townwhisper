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
        private static const TILE_COLORS:Array = [0x2C4D46, 0x394061, 0x5B413C, 0x2B455C, 0x32524B, 0x4A415E];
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
            if (motion) MessengerVisuals.animate(content, 8);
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

            clock = MessengerVisuals.label(handset, gameClock, 20, 4, 62, 12, 0xFBF4E9, false, true);
            island = new PhoneIsland();
            island.x = 97;
            island.y = 4;
            handset.addChild(island);

            var closeBtn:Sprite = new Sprite();
            closeBtn.x = 342; closeBtn.y = 4;
            closeBtn.buttonMode = true; closeBtn.mouseChildren = false;
            MessengerVisuals.box(closeBtn.graphics, 0, 0, 24, 19, 9, 0x1D282A, .9);
            centeredText(closeBtn, "×", 0, -1, 24, 15, 0xFBF4E9);
            closeBtn.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { closePhone(); });
            handset.addChild(closeBtn);

            // Sleek home indicator bar in bottom bezel
            var homeHit:Sprite = new Sprite();
            homeHit.x = 116; homeHit.y = 595;
            homeHit.buttonMode = true; homeHit.mouseChildren = false;
            var paintHomeBar:Function = function(alphaVal:Number):void {
                homeHit.graphics.clear();
                homeHit.graphics.beginFill(0xFFFFFF, 0);
                homeHit.graphics.drawRect(0, 0, 148, 20);
                homeHit.graphics.endFill();
                MessengerVisuals.box(homeHit.graphics, 20, 9, 108, 4.5, 3, 0xFBF4E9, alphaVal);
            };
            paintHomeBar(.48);
            homeHit.addEventListener(MouseEvent.ROLL_OVER, function(e:MouseEvent):void { paintHomeBar(.88); });
            homeHit.addEventListener(MouseEvent.ROLL_OUT, function(e:MouseEvent):void { paintHomeBar(.48); });
            homeHit.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { goHome(); });
            handset.addChild(homeHit);

            MessengerVisuals.animate(handset, 12);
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
            homeScreen.x = 0;
            homeScreen.y = 0;
            displayArea.addChild(homeScreen);

            var home:Boolean = !screens.length;
            var section:InteractionCategory = home ? null : screens[screens.length - 1] as InteractionCategory;
            var navTitle:String = home ? "Телефон" : section ? String(section.displayText) : "Действия";
            if (home) drawHome();
            else drawActions(section, navTitle);
            if (motion) MessengerVisuals.animate(homeScreen, 8);
        }

        private function drawHome():void
        {
            // Zone 1: Ambient Hero Widget (336x86)
            var hero:Sprite = new Sprite();
            hero.x = 12; hero.y = 8;
            hero.scrollRect = new Rectangle(0, 0, 336, 86);
            homeScreen.addChild(hero);
            var art:Bitmap = PhoneIconAtlas.wallpaper(TownwhisperTheme.themeId);
            art.width = 360; art.height = 104;
            art.x = -12; art.y = -8;
            hero.addChild(art);
            var scrim:Shape = new Shape();
            var m:Matrix = new Matrix();
            m.createGradientBox(336, 86, Math.PI * .22);
            scrim.graphics.beginGradientFill(GradientType.LINEAR, [0x0D1615, 0x0D1615, 0x0D1615],
                                             [.78, .48, .22], [0, 145, 255], m);
            scrim.graphics.drawRoundRect(0, 0, 336, 86, 18);
            scrim.graphics.endFill();
            scrim.graphics.lineStyle(1, TownwhisperTheme.EDGE, .42);
            scrim.graphics.drawRoundRect(0, 0, 335, 85, 18);
            hero.addChild(scrim);

            var heroTap:Sprite = new Sprite();
            heroTap.buttonMode = true;
            heroTap.graphics.beginFill(0xFFFFFF, 0);
            heroTap.graphics.drawRect(0, 0, 250, 86);
            heroTap.graphics.endFill();
            heroTap.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
            });
            hero.addChild(heroTap);

            MessengerVisuals.label(hero, "TownWhisper", 14, 14, 224, 20, 0xFBF4E9, false, true);
            var subText:String = unreadCount ? ("Новых сообщений: " + unreadCount) : "Город на связи · Входящие ›";
            MessengerVisuals.fit(MessengerVisuals.label(hero, "", 14, 46, 232, 13,
                unreadCount ? 0xF3CE92 : 0xD5E2DD), subText);

            // Compact top-right icon actions inside hero (Sound + Server Status)
            heroIconBtn(hero, 264, 12, quiet ? "sound_off" : "sound_on", toggleSilence);
            heroIconBtn(hero, 298, 12, "status", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });

            // Zone 2: TownWhisper Native Apps (3x2 illustrated icon grid)
            nativeAppBar();

            // Zone 3: Stock Sims 4 Apps
            var apps:Array = categories.slice();
            if (tools.length) apps.push(null);
            MessengerVisuals.label(homeScreen, "ПРИЛОЖЕНИЯ ИГРЫ", 16, 252, 180, 10, TownwhisperTheme.MUTED_COLOR, false, true);
            drawInlinePager(apps.length, 248);
            for (var index:int = page * 6; index < Math.min(apps.length, page * 6 + 6); index++)
                addApp(apps[index] as InteractionCategory, index);

            // Zone 4: Floating Frosted Dock (3 primary apps)
            var dock:Shape = new Shape();
            homeScreen.addChild(dock);
            dock.graphics.lineStyle(1, TownwhisperTheme.DIVIDER_COLOR, .42);
            dock.graphics.beginFill(TownwhisperTheme.FIELD, .92);
            dock.graphics.drawRoundRect(12, 486, 336, 70, 20);
            dock.graphics.endFill();
            dock.graphics.lineStyle();
            dockApp(22, "inbox", "СМС");
            dockApp(131, "contacts", "Контакты");
            dockApp(240, "settings", "Настройки");
        }

        private function heroIconBtn(owner:Sprite, x:Number, y:Number, glyphKind:String, onClick:Function):void
        {
            var b:Sprite = new Sprite();
            b.x = x; b.y = y;
            b.buttonMode = true; b.mouseChildren = false;
            MessengerVisuals.box(b.graphics, 0, 0, 28, 28, 14, 0x101A19, .72);
            var g:Shape = PhoneBody.appGlyph(glyphKind, 0xFBF4E9);
            g.scaleX = g.scaleY = .8;
            g.x = 4.4; g.y = 4.4;
            b.addChild(g);
            b.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { onClick(); });
            owner.addChild(b);
        }

        private function dockApp(x:Number, kind:String, title:String):void
        {
            var caption:TextField;
            var item:Sprite = TownwhisperTheme.button(homeScreen, x, 493, 98, 56, function():void {
                caption.text = "…";
                CommunicationManager.PostServerCommand("townwhisper.phone_home", kind);
            }, kind == "inbox" && unreadCount > 0, TownwhisperTheme.SURFACE, 15);
            var icon:Shape = PhoneBody.appGlyph(kind, TownwhisperTheme.INK_COLOR);
            icon.x = 37; icon.y = 7;
            item.addChild(icon);
            caption = centeredText(item, title, 4, 34, 90, 11, TownwhisperTheme.INK_COLOR);
            if (kind == "inbox" && unreadCount) unreadBadge(item, 68, 3);
        }

        private function unreadBadge(owner:Sprite, x:Number, y:Number):void
        {
            var badge:Shape = new Shape();
            MessengerVisuals.box(badge.graphics, x, y, 24, 17, 9, TownwhisperTheme.GOLD_COLOR);
            owner.addChild(badge);
            var count:String = unreadCount > 99 ? "99+" : String(unreadCount);
            centeredText(owner, count, x, y + 1, 24, 10, 0x181B1A);
        }

        private function nativeAppBar():void
        {
            var apps:Array = [
                ["feed", "Лента", 0x7E4239],
                ["tree", "Связи", 0x2C6456],
                ["memory", "Память", 0x474375],
                ["sim", "Персонаж", 0x7A5A2B],
                ["coop", "Кооп", 0x2B5875],
                ["ui_config", "Таймеры", 0x45585B]
            ];
            for (var i:int = 0; i < apps.length; i++)
            {
                var col:int = i % 3;
                var row:int = int(i / 3);
                var kind:String = apps[i][0];
                var title:String = apps[i][1];
                var tint:uint = uint(apps[i][2]);
                (function(targetKind:String, btnX:Number, btnY:Number, btnTitle:String, badgeTint:uint):void {
                    var tile:Sprite = TownwhisperTheme.button(homeScreen, btnX, btnY, 106, 64, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.phone_home", targetKind);
                    }, false, TownwhisperTheme.SURFACE, 15);
                    var iconBg:Shape = new Shape();
                    MessengerVisuals.box(iconBg.graphics, 37, 7, 32, 32, 11, badgeTint);
                    tile.addChild(iconBg);
                    var glyph:Shape = PhoneBody.appGlyph(targetKind, 0xFBF4E9);
                    glyph.scaleX = glyph.scaleY = .92;
                    glyph.x = 42; glyph.y = 12;
                    tile.addChild(glyph);
                    centeredText(tile, btnTitle, 4, 42, 98, 11, TownwhisperTheme.INK_COLOR);
                })(kind, 12 + col * 115, 104 + row * 71, title, tint);
            }
        }

        private function addApp(category:InteractionCategory, index:int):void
        {
            var slot:int = index % 6;
            var title:String = category ? String(category.displayText) : "Действия";
            var isMessenger:Boolean = category != null && (/^(общение|социальное|social|communication|chat)$/i.test(title) ||
                String(Object(category).CategoryInfo.key) == "105919");
            var messageLabel:TextField;
            var tile:Sprite = TownwhisperTheme.button(
                homeScreen, 12 + (slot % 3) * 115, 272 + int(slot / 3) * 102, 106, 94,
                function():void {
                    if (isMessenger)
                    {
                        messageLabel.text = "…";
                        CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                    }
                    else openSection(category);
                },
                false, TownwhisperTheme.SURFACE, 16
            );
            var well:Shape = new Shape();
            MessengerVisuals.box(well.graphics, 30, 10, 46, 46, 14, TILE_COLORS[index % TILE_COLORS.length], .92);
            tile.addChild(well);
            if (isMessenger)
            {
                var art:Shape = PhoneBody.appGlyph("inbox", 0xFBF4E9);
                art.scaleX = art.scaleY = 1.25;
                art.x = 38; art.y = 18;
                tile.addChild(art);
                messageLabel = centeredText(tile, "Сообщения", 4, 62, 98, 11, TownwhisperTheme.INK_COLOR);
                if (unreadCount) unreadBadge(tile, 76, 5);
                return;
            }
            var icon:Bitmap = PhoneIconAtlas.forCategory(title, category == null);
            icon.width = icon.height = 36;
            icon.x = 35;
            icon.y = 15;
            tile.addChild(icon);
            var lines:Array = SpeechLettering.wrap(title, 13);
            for (var line:int = 0; line < Math.min(2, lines.length); line++)
                centeredText(tile, lines[line], 4, 60 + line * 13, 98, 11, TownwhisperTheme.INK_COLOR);
            if (category && category.ShouldDisplayNotification())
            {
                var dot:Shape = new Shape();
                MessengerVisuals.box(dot.graphics, 88, 10, 8, 8, 8, TownwhisperTheme.GOLD_COLOR);
                tile.addChild(dot);
            }
        }

        private function drawActions(section:InteractionCategory, navTitle:String):void
        {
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
                TownwhisperComponents.drawCard(homeScreen, 12, 66, 336, 62, 14);
                MessengerVisuals.label(homeScreen, "Нет доступных действий", 24, 86, 312, 13, TownwhisperTheme.MUTED_COLOR);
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
                                                     highlighted, highlighted ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.SURFACE, 13);
            if (disabled) row.alpha = .62;
            var titleInk:uint = highlighted ? TownwhisperTheme.INK_ON_ACCENT : (disabled ? TownwhisperTheme.MUTED_COLOR : TownwhisperTheme.INK_COLOR);
            var lines:Array = SpeechLettering.wrap(title, 36);
            var y:int = detail || lines.length > 1 ? 8 : 17;
            MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, y, 286, 13, titleInk, false, !disabled), lines[0]);
            if (detail)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 28, 286, 11, TownwhisperTheme.MUTED_COLOR), detail);
            else if (lines.length > 1)
                MessengerVisuals.fit(MessengerVisuals.label(row, "", 14, 28, 286, 12, titleInk), lines.slice(1).join(" "));
            if (child) MessengerVisuals.label(row, "›", 312, 13, 18, 19, TownwhisperTheme.GOLD_COLOR);
            else if (entry.display_notification)
            {
                var dot:Shape = new Shape();
                MessengerVisuals.box(dot.graphics, 314, 22, 7, 7, 7, TownwhisperTheme.GOLD_COLOR);
                row.addChild(dot);
            }
        }

        private function drawInlinePager(total:int, top:int):void
        {
            var pages:int = Math.max(1, Math.ceil(total / 6));
            if (pages <= 1) return;
            if (page > 0) TownwhisperComponents.iconButton(homeScreen, 256, top - 3, 22, "‹", function():void { page--; draw(true); });
            centeredText(homeScreen, (page + 1) + "/" + pages, 280, top, 40, 11, TownwhisperTheme.MUTED_COLOR);
            if (page + 1 < pages) TownwhisperComponents.iconButton(homeScreen, 322, top - 3, 22, "›", function():void { page++; draw(true); });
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
            while (size > 10 && field.textWidth + 4 > field.width)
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
