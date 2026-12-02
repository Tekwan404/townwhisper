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
    import flash.events.TimerEvent;
    import flash.filters.DropShadowFilter;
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
        private static const HEIGHT:int = 462;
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
        private static const PALETTES:Array = [[0x273953, TownwhisperTheme.SURFACE, TownwhisperTheme.PANEL], [0x493C61, 0x544364, 0x242337]];
        private static const TILE_COLORS:Array = [0x3B635E, 0x535481, 0x82584F, 0x43647D, 0x6E554C, 0x69577F];
        private static var theme:int = 0;
        private static var hotkeyStage:Stage;
        private static var launcher:DisplayObject;
        private static var mounted:TownwhisperPhoneScreen;
        private static var pendingPage:Sprite;
        private static var pendingShown:Function;
        private static var pendingMessenger:Boolean;
        private static var unreadCount:int;
        private var activePage:Sprite;
        private var expanded:Boolean;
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

        public static function present(content:Sprite, shown:Function, messenger:Boolean = false):void
        {
            if (isOpen())
            {
                mounted.showPage(content, messenger);
                shown();
            }
            else
            {
                pendingPage = content;
                pendingShown = shown;
                pendingMessenger = messenger;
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
                mounted.expanded = false;
                mounted.fitViewport();
                mounted.draw();
            }
        }

        public static function updateBadge(count:int):void
        {
            unreadCount = Math.max(0, count);
            if (isOpen() && !mounted.activePage) mounted.draw();
        }

        private function showPage(content:Sprite, messenger:Boolean):void
        {
            removeChildren();
            activePage = content;
            expanded = messenger;
            var frameWidth:Number = expanded ? MessengerVisuals.WIDTH : WIDTH;
            var frameHeight:Number = expanded ? MessengerVisuals.HEIGHT : HEIGHT;
            content.scaleX = content.scaleY = Math.min(frameWidth / content.width, frameHeight / content.height);
            content.x = (frameWidth - content.width) / 2;
            content.y = frameHeight - content.height;
            addChild(content);
            fitViewport();
        }

        private var tools:Array;
        private var selectAction:Function;
        private var closePhone:Function;
        private var screens:Array = [];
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
                surface.showPage(pendingPage, pendingMessenger);
                pendingPage = null;
                var shown:Function = pendingShown;
                pendingShown = null;
                shown();
            }
            if (!surface.activePage) CommunicationManager.PostServerCommand("townwhisper.phone_home", "badge");
            return surface;
        }

        private function bindViewport(event:Event = null):void
        {
            if (!stage) return;
            fitViewport();
            if (layoutStage == stage) return;
            layoutStage = stage;
            layoutStage.addEventListener(Event.RESIZE, fitViewport);
            opening = new Timer(230, 1);
            opening.addEventListener(TimerEvent.TIMER_COMPLETE, fitViewport);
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
            var frameWidth:Number = expanded ? MessengerVisuals.WIDTH : WIDTH;
            var frameHeight:Number = expanded ? MessengerVisuals.HEIGHT : HEIGHT;
            var fit:Number = Math.min(1, stage.stageWidth * (expanded ? .30 : .22) / (frameWidth * horizontalScale),
                                     stage.stageHeight * (expanded ? .55 : .30) / (frameHeight * verticalScale),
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
            expanded = false;
            if (content && content.parent == this) removeChild(content);
            if (layoutStage)
            {
                layoutStage.removeEventListener(Event.RESIZE, fitViewport);
                layoutStage = null;
            }
            if (opening)
            {
                opening.stop();
                opening.removeEventListener(TimerEvent.TIMER_COMPLETE, fitViewport);
                opening = null;
            }
        }

        public function SetData(menuCategories:Array, menuTools:Array, index:int,
                                transition:Boolean = false):InteractionCategory
        {
            categories = menuCategories;
            tools = menuTools;
            screens = [];
            page = 0;
            if (index >= 0 && index < categories.length)
            {
                var category:InteractionCategory = categories[index] as InteractionCategory;
                screens.push(category);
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

        private function draw():void
        {
            if (activePage && activePage.parent == this) return;
            if (numChildren) removeChildren();
            var frame:Shape = new Shape();
            addChild(frame);
            var gradient:Matrix = new Matrix();
            gradient.createGradientBox(WIDTH, HEIGHT, 1.15);
            frame.graphics.lineStyle(2, 0x88A2BE);
            frame.graphics.beginGradientFill(GradientType.LINEAR, PALETTES[theme], [1, 1, 1], [0, 130, 255], gradient);
            frame.graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 52);
            frame.graphics.endFill();
            filters = [new DropShadowFilter(10, 90, 0x101626, .65, 20, 20)];
            var details:Shape = new Shape();
            addChild(details);
            capsule(details.graphics, 130, 13, 68, 4, 0x9FB3C5);
            capsule(details.graphics, 119, 448, 90, 3, 0x789BA8);
            label(this, "TOWNWHISPER", 21, 33, 1.4, GOLD);
            pill(274, 27, 33, 29, "X", closePhone);

            var home:Boolean = !screens.length;
            var section:InteractionCategory = home ? null : screens[screens.length - 1] as InteractionCategory;
            var navTitle:String = home ? "Телефон" : section ? String(section.displayText) : "Действия";
            label(this, shortText(navTitle, home ? 18 : 24), 21, 63, home ? 2.8 : 1.9, INK);
            if (home) drawHome();
            else drawActions(section);
        }

        private function drawHome():void
        {
            pill(225, 102, 40, 31, quiet ? "ТИХО" : "ЗВУК", toggleSilence);
            pill(269, 102, 39, 31, "ЦВЕТ", changeTheme);
            pill(106, 407, 143, 27, "Состояние", function():void {
                CommunicationManager.PostServerCommand("townwhisper.status");
            });
            var apps:Array = categories.slice();
            if (tools.length) apps.push(null);
            drawPager(apps.length);
            for (var index:int = page * 6; index < Math.min(apps.length, page * 6 + 6); index++)
                addApp(apps[index] as InteractionCategory, index);
        }

        private function addApp(category:InteractionCategory, index:int):void
        {
            var slot:int = index % 6;
            var title:String = category ? String(category.displayText) : "Действия";
            var isMessenger:Boolean = category != null && (/^(общение|социальное|social|communication|chat)$/i.test(title) ||
                String(Object(category).CategoryInfo.key) == "105919");
            var tile:Sprite = widget(20 + (slot % 3) * 98, 151 + int(slot / 3) * 117, 91, 107,
                                     TILE_COLORS[index % TILE_COLORS.length],
                                     function():void {
                                         if (isMessenger) CommunicationManager.PostServerCommand("townwhisper.phone_home", "inbox");
                                         else openSection(category);
                                     });
            if (isMessenger)
            {
                var art:Shape = new Shape();
                art.y = 5;
                MessengerVisuals.dialogueIcon(art.graphics);
                tile.addChild(art);
                label(tile, "Сообщения", 7, 68, 1.0, INK);
                if (unreadCount)
                {
                    capsule(tile.graphics, 62, 5, 25, 20, MessengerVisuals.ACCENT);
                    var badge:String = unreadCount > 99 ? "99+" : String(unreadCount);
                    label(tile, badge, 66, 12, 1.0, INK);
                }
                return;
            }
            var icon:Bitmap = PhoneIconAtlas.forCategory(title, category == null);
            icon.width = icon.height = 53;
            icon.x = 19;
            icon.y = 5;
            tile.addChild(icon);
            var lines:Array = SpeechLettering.wrap(title, 13);
            for (var line:int = 0; line < Math.min(3, lines.length); line++)
                label(tile, lines[line], 7, 62 + line * 12, 1.0, INK);
            if (category && category.ShouldDisplayNotification()) capsule(tile.graphics, 71, 10, 8, 8, GOLD);
        }

        private function drawActions(section:InteractionCategory):void
        {
            actionChip(20, 100, 89, "Назад", goBack);
            var entries:Array = (section ? section.items : tools).filter(function(entry:Object, index:int, all:Array):Boolean {
                if (entry is InteractionCategory) return true;
                var guid:String = String(entry.affordance_id).toLowerCase();
                return guid != CONTACTS_ID && guid != CONTACTS_HEX && guid != SETTINGS_ID && guid != SETTINGS_HEX;
            });
            drawPager(entries.length);
            for (var index:int = page * 6; index < Math.min(entries.length, page * 6 + 6); index++)
                addAction(entries[index], 139 + index % 6 * 42);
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
            var row:Sprite = widget(20, top, 288, 37, highlighted ? 0x6E554C : 0x294959, callback);
            var lines:Array = SpeechLettering.wrap(title, 38);
            var y:int = detail || lines.length > 1 ? 7 : 14;
            label(row, lines[0], 10, y, 1.1, disabled ? MUTED : INK);
            if (detail) label(row, shortText(detail, 42), 10, 21, 1, MUTED);
            else if (lines.length > 1) label(row, shortText(lines.slice(1).join(" "), 38), 10, 21, 1.1, INK);
            if (child) label(row, ">", 274, 13, 1.2, GOLD);
            else if (entry.display_notification) capsule(row.graphics, 273, 12, 6, 6, GOLD);
        }

        private function drawPager(total:int):void
        {
            var pages:int = Math.max(1, Math.ceil(total / 6));
            if (page > 0) pill(screens.length ? 20 : 253, 407, 24, 27, "<", function():void { page--; draw(); });
            if (page + 1 < pages) pill(281, 407, 27, 27, ">", function():void { page++; draw(); });
            if (pages > 1 && screens.length)
            {
                var count:String = (page + 1) + " / " + pages;
                label(this, count, 164 - 4.2 * count.length, 414, 1.4, MUTED);
            }
        }

        private function openSection(category:InteractionCategory):void { screens.push(category); page = 0; draw(); }
        private function goBack():void { screens.pop(); page = 0; draw(); }
        private function changeTheme():void { theme = (theme + 1) % PALETTES.length; draw(); }

        private function toggleSilence():void
        {
            CommunicationManager.PostServerCommand("ui.toggle_silence_phone");
            quiet = !quiet;
            draw();
        }

        private function actionChip(x:Number, y:Number, width:Number, title:String, click:Function):void
        {
            var item:Sprite = widget(x, y, width, 31, 0x42665C, click);
            label(item, title, 12, 10, 1.4, INK);
        }

        private function pill(x:Number, y:Number, width:Number, height:Number, title:String, click:Function):void
        {
            var item:Sprite = widget(x, y, width, height, 0x314F60, click);
            label(item, title, (width - title.length * 8) / 2, (height - 10) / 2, 1.35, INK);
        }

        private function widget(x:Number, y:Number, width:Number, height:Number, tint:uint, click:Function):Sprite
        {
            if (click) return TownwhisperTheme.button(this, x, y, width, height, click, false, tint);
            var item:Sprite = new Sprite();
            item.x = x; item.y = y;
            capsule(item.graphics, 0, 0, width, height, tint);
            addChild(item);
            return item;
        }

        private function capsule(target:Graphics, x:Number, y:Number, width:Number, height:Number, tint:uint):void
        {
            target.beginFill(tint);
            target.drawRoundRect(x, y, width, height, 13);
            target.endFill();
        }

        private function label(target:Sprite, value:String, x:Number, y:Number, size:Number, color:uint):void
        {
            var glyphs:Shape = new Shape();
            SpeechLettering.draw(glyphs.graphics, value, x, y, size, color);
            target.addChild(glyphs);
        }

        private function shortText(value:String, limit:int):String
        {
            return value.length > limit ? value.substr(0, limit - 3) + "..." : value;
        }
    }
}
