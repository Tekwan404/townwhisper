package
{
    import flash.display.Shape;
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
     * Radial Sim Action Ring around the selected Sim (entry point from stock Sims 4 Sim menu).
     * Center hub shows Sim portrait + name + close button; quick actions bloom in two balanced arcs.
     */
    internal final class TownwhisperPieRing extends Sprite
    {
        private static var active:TownwhisperPieRing;
        private var stageRef:Stage;
        private var sessionKey:String;
        private var ringLayer:Sprite;

        public static function open(stage:Stage, key:String, simId:String, simName:String, rawActions:String):void
        {
            close();
            if (!stage) return;
            active = new TownwhisperPieRing(stage, key, simId, simName, rawActions);
            stage.addChild(active);
        }

        public static function close():void
        {
            if (!active) return;
            active.dispose();
            if (active.parent) active.parent.removeChild(active);
            active = null;
        }

        public function TownwhisperPieRing(stage:Stage, key:String, simId:String, simName:String, rawActions:String)
        {
            super();
            stageRef = stage;
            sessionKey = key;

            // Subtle scrim to dismiss on outside click
            var scrim:Sprite = new Sprite();
            scrim.graphics.beginFill(0x060A14, .28);
            scrim.graphics.drawRect(0, 0, Math.max(100, stage.stageWidth), Math.max(100, stage.stageHeight));
            scrim.graphics.endFill();
            scrim.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { close(); });
            addChild(scrim);

            ringLayer = new Sprite();
            ringLayer.x = Math.round(stage.stageWidth * .5);
            ringLayer.y = Math.round(stage.stageHeight * .46);
            addChild(ringLayer);

            // Outer translucent halo ring
            var halo:Shape = new Shape();
            halo.graphics.lineStyle(1.5, TownwhisperTheme.ACCENT_COLOR, .28);
            halo.graphics.beginFill(TownwhisperTheme.SHELL, .14);
            halo.graphics.drawCircle(0, 0, 128);
            halo.graphics.endFill();
            ringLayer.addChild(halo);

            // Center Hub (portrait + name + close)
            var hub:Sprite = new Sprite();
            hub.graphics.lineStyle(2, TownwhisperTheme.ACCENT_COLOR, .9);
            hub.graphics.beginFill(TownwhisperTheme.SHELL, .97);
            hub.graphics.drawCircle(0, 0, 44);
            hub.graphics.endFill();
            hub.graphics.lineStyle();
            hub.filters = [new DropShadowFilter(6, 90, 0x050914, .58, 14, 14)];
            ringLayer.addChild(hub);

            MessengerVisuals.portrait(hub, simId, -26, -26, 52);

            // Name pill right beneath the center portrait
            var namePill:Sprite = new Sprite();
            namePill.x = -72; namePill.y = 32;
            namePill.graphics.lineStyle(1, TownwhisperTheme.EDGE, .65);
            MessengerVisuals.box(namePill.graphics, 0, 0, 144, 24, 12, TownwhisperTheme.SHELL, .96);
            namePill.graphics.lineStyle();
            var nf:TextField = TownwhisperComponents.centerLabel(namePill, simName, 144, 24, 12, 0xF5F7FA, true);
            MessengerVisuals.fit(nf, simName);
            ringLayer.addChild(namePill);

            // Close button tucked cleanly at top of center hub
            var closeHub:Sprite = TownwhisperComponents.iconButton(ringLayer, -13, -64, 26, "×", function():void { close(); });
            closeHub.filters = [new DropShadowFilter(3, 90, 0x050914, .45, 6, 6)];

            // Parse actions: "id~label;id~label;..."
            var rows:Array = rawActions ? rawActions.split(";") : [];
            var items:Array = [];
            for (var i:int = 0; i < Math.min(8, rows.length); i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length >= 2) items.push([p[0], p[1]]);
            }

            // Place items in two balanced radial arcs (left & right of the Sim)
            var leftCount:int = Math.ceil(items.length / 2);
            var rightCount:int = items.length - leftCount;
            var pillW:int = 150;
            var pillH:int = 36;

            for (var idx:int = 0; idx < items.length; idx++)
            {
                var isLeft:Boolean = idx < leftCount;
                var sideIdx:int = isLeft ? idx : (idx - leftCount);
                var sideTotal:int = isLeft ? leftCount : rightCount;
                var frac:Number = sideTotal > 1 ? (sideIdx / (sideTotal - 1) - 0.5) : 0;
                var angle:Number = frac * Math.PI * 0.72;
                var radiusX:Number = 148;
                var radiusY:Number = 128;
                var px:Number = isLeft ? (-Math.cos(angle) * radiusX - pillW + 24) : (Math.cos(angle) * radiusX - 24);
                var py:Number = Math.sin(angle) * radiusY - pillH * .5;
                var isPrimary:Boolean = idx == 0;

                (function(actionId:String, labelTxt:String, bx:Number, by:Number, primary:Boolean):void {
                    var btn:Sprite = TownwhisperTheme.button(
                        ringLayer, Math.round(bx), Math.round(by), pillW, pillH,
                        function():void {
                            var k:String = sessionKey;
                            close();
                            CommunicationManager.PostServerCommand("townwhisper.pie_select", k + "x" + actionId);
                        },
                        primary,
                        primary ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.CARD_LIGHT,
                        18
                    );
                    var ink:uint = primary ? TownwhisperTheme.INK_ON_ACCENT : TownwhisperTheme.CARD_LIGHT_INK;
                    var tf:TextField = TownwhisperComponents.centerLabel(btn, labelTxt, pillW, pillH, 13, ink, true);
                    MessengerVisuals.fit(tf, labelTxt);
                    btn.filters = [new DropShadowFilter(4, 90, 0x050914, .42, 8, 8)];
                })(String(items[idx][0]), String(items[idx][1]), px, py, isPrimary);
            }

            stageRef.addEventListener(KeyboardEvent.KEY_DOWN, onKey, true);
            stageRef.addEventListener(Event.RESIZE, onResize);
            MessengerVisuals.animate(ringLayer, 10);
        }

        private function onKey(e:KeyboardEvent):void
        {
            if (e.keyCode == Keyboard.ESCAPE)
            {
                e.stopImmediatePropagation();
                close();
            }
        }

        private function onResize(e:Event):void
        {
            if (!stageRef || !ringLayer) return;
            ringLayer.x = Math.round(stageRef.stageWidth * .5);
            ringLayer.y = Math.round(stageRef.stageHeight * .46);
        }

        private function dispose():void
        {
            if (stageRef)
            {
                stageRef.removeEventListener(KeyboardEvent.KEY_DOWN, onKey, true);
                stageRef.removeEventListener(Event.RESIZE, onResize);
                stageRef = null;
            }
        }
    }
}
