package
{
    import flash.display.DisplayObjectContainer;
    import flash.display.Graphics;
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.text.TextFormat;

    internal final class TownwhisperComponents
    {
        public static const HEADER_H:int = 52;

        public static function clearContainer(container:DisplayObjectContainer):void
        {
            while (container && container.numChildren > 0)
                container.removeChildAt(container.numChildren - 1);
        }

        public static function drawCard(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                        radius:Number = 14, borderColor:uint = 0, fillAlpha:Number = 0.94):void
        {
            var pal:Object = TownwhisperTheme.palette;
            var stroke:uint = borderColor ? borderColor : uint(pal.divider);
            owner.graphics.lineStyle(1, stroke, borderColor ? .82 : .32);
            owner.graphics.beginFill(uint(pal.surface), fillAlpha);
            owner.graphics.drawRoundRect(x, y, w, h, radius);
            owner.graphics.endFill();
            owner.graphics.lineStyle();
        }

        public static function screenHeader(owner:Sprite, title:String, onBack:Function,
                                            subtitle:String = "", rightLabel:String = "", onRight:Function = null,
                                            secondRightLabel:String = "", onSecondRight:Function = null):Sprite
        {
            var bar:Sprite = new Sprite();
            owner.addChild(bar);
            var rightEdge:int = MessengerVisuals.WIDTH - 12;

            if (onBack != null)
                iconButton(bar, 12, 10, 32, "‹", onBack, false);

            if (rightLabel && onRight != null)
            {
                var rw:int = rightLabel.length <= 2 ? 32 : Math.min(82, Math.max(54, rightLabel.length * 8 + 18));
                rightEdge -= rw;
                if (rightLabel.length <= 2) iconButton(bar, rightEdge, 10, 32, rightLabel, onRight, false);
                else ghostButton(bar, rightEdge, 11, rw, 30, rightLabel, onRight, false);
                rightEdge -= 6;
            }
            if (secondRightLabel && onSecondRight != null)
            {
                var sw:int = secondRightLabel.length <= 2 ? 32 : Math.min(76, Math.max(50, secondRightLabel.length * 8 + 16));
                rightEdge -= sw;
                if (secondRightLabel.length <= 2) iconButton(bar, rightEdge, 10, 32, secondRightLabel, onSecondRight, false);
                else ghostButton(bar, rightEdge, 11, sw, 30, secondRightLabel, onSecondRight, false);
                rightEdge -= 6;
            }

            var titleX:int = onBack != null ? 52 : 14;
            var titleW:int = Math.max(80, rightEdge - titleX - 4);
            var titleY:int = subtitle ? 8 : 14;
            var tf:TextField = MessengerVisuals.label(bar, "", titleX, titleY, titleW, 16, TownwhisperTheme.INK_COLOR, false, true);
            MessengerVisuals.fit(tf, title);
            if (subtitle)
            {
                var sf:TextField = MessengerVisuals.label(bar, "", titleX, 29, titleW, 11, TownwhisperTheme.MUTED_COLOR);
                MessengerVisuals.fit(sf, subtitle);
            }
            MessengerVisuals.divider(bar, HEADER_H, 12, MessengerVisuals.WIDTH - 12);
            return bar;
        }

        public static function primaryButton(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                             title:String, onClick:Function):Sprite
        {
            var btn:Sprite = TownwhisperTheme.button(owner, x, y, w, h, onClick, true, TownwhisperTheme.ACCENT_COLOR, 12);
            centerLabel(btn, title, w, h, 13, TownwhisperTheme.INK_ON_ACCENT, true);
            return btn;
        }

        public static function ghostButton(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                           title:String, onClick:Function, active:Boolean = false):Sprite
        {
            var base:uint = active ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.SURFACE;
            var ink:uint = active ? TownwhisperTheme.INK_ON_ACCENT : TownwhisperTheme.INK_COLOR;
            var btn:Sprite = TownwhisperTheme.button(owner, x, y, w, h, onClick, active, base, 11);
            centerLabel(btn, title, w, h, 12, ink, active);
            return btn;
        }

        public static function iconButton(owner:Sprite, x:Number, y:Number, size:Number,
                                          glyphText:String, onClick:Function, active:Boolean = false):Sprite
        {
            var base:uint = active ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.SURFACE;
            var ink:uint = active ? TownwhisperTheme.INK_ON_ACCENT : TownwhisperTheme.INK_COLOR;
            var btn:Sprite = TownwhisperTheme.button(owner, x, y, size, size, onClick, active, base, size * .38);
            if (glyphText)
                centerLabel(btn, glyphText, size, size, size >= 32 ? 16 : 14, ink, true);
            return btn;
        }

        public static function actionButton(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                            title:String, onClick:Function, active:Boolean = false):Sprite
        {
            return active ? primaryButton(owner, x, y, w, h, title, onClick) :
                            ghostButton(owner, x, y, w, h, title, onClick, false);
        }

        public static function segmentedBar(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                            items:Array, activeKey:String, onSelect:Function):Sprite
        {
            var bar:Sprite = new Sprite();
            bar.x = x; bar.y = y;
            owner.addChild(bar);
            var pal:Object = TownwhisperTheme.palette;
            bar.graphics.lineStyle(1, uint(pal.divider), .38);
            bar.graphics.beginFill(uint(pal.field), .96);
            bar.graphics.drawRoundRect(0, 0, w, h, 12);
            bar.graphics.endFill();
            bar.graphics.lineStyle();

            var count:int = items.length;
            if (count == 0) return bar;
            var pad:int = 3;
            var segW:Number = (w - pad * 2) / count;
            for (var i:int = 0; i < count; i++)
            {
                var key:String = String(items[i][0]);
                var lbl:String = String(items[i][1]);
                var isAct:Boolean = key == activeKey;
                (function(k:String, txt:String, sx:Number, sw:Number, act:Boolean):void {
                    var seg:Sprite = new Sprite();
                    seg.x = sx; seg.y = pad;
                    seg.buttonMode = true;
                    seg.mouseChildren = false;
                    var sh:Number = h - pad * 2;
                    if (act)
                    {
                        seg.graphics.lineStyle(1, TownwhisperTheme.GOLD_COLOR, .55);
                        seg.graphics.beginFill(uint(pal.surface), 1);
                        seg.graphics.drawRoundRect(0, 0, sw, sh, 9);
                        seg.graphics.endFill();
                        seg.graphics.lineStyle();
                    }
                    else
                    {
                        seg.graphics.beginFill(0xFFFFFF, 0);
                        seg.graphics.drawRoundRect(0, 0, sw, sh, 9);
                        seg.graphics.endFill();
                    }
                    var tf:TextField = centerLabel(seg, txt, sw, sh, count >= 5 ? 10 : 11,
                        act ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.MUTED_COLOR, act);
                    MessengerVisuals.fit(tf, txt);
                    seg.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                        if (onSelect != null) onSelect(k);
                    });
                    bar.addChild(seg);
                })(key, lbl, pad + i * segW, segW, isAct);
            }
            return bar;
        }

        public static function toggleSwitch(owner:Sprite, x:Number, y:Number,
                                            checked:Boolean, onToggle:Function):Sprite
        {
            var sw:Sprite = new Sprite();
            sw.x = x; sw.y = y;
            sw.buttonMode = true;
            sw.mouseChildren = false;
            var w:Number = 44;
            var h:Number = 24;
            var pal:Object = TownwhisperTheme.palette;
            sw.graphics.lineStyle(1, checked ? TownwhisperTheme.GOLD_COLOR : uint(pal.divider), checked ? .7 : .55);
            sw.graphics.beginFill(checked ? uint(pal.accent) : uint(pal.field), 1);
            sw.graphics.drawRoundRect(0, 0, w, h, h);
            sw.graphics.endFill();
            sw.graphics.lineStyle();
            var knobX:Number = checked ? w - 12 : 12;
            sw.graphics.beginFill(checked ? TownwhisperTheme.INK_ON_ACCENT : TownwhisperTheme.MUTED_COLOR, 1);
            sw.graphics.drawCircle(knobX, h * .5, 8.5);
            sw.graphics.endFill();
            if (onToggle != null)
            {
                sw.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                    onToggle(!checked);
                });
            }
            owner.addChild(sw);
            return sw;
        }

        public static function rangeSlider(owner:Sprite, x:Number, y:Number, w:Number,
                                           label:String, value:int, minVal:int, maxVal:int,
                                           step:int, suffix:String, onChange:Function):Sprite
        {
            var row:Sprite = new Sprite();
            row.x = x; row.y = y;
            owner.addChild(row);
            var pal:Object = TownwhisperTheme.palette;

            var lbl:TextField = MessengerVisuals.label(row, label, 0, 0, w - 62, 12, TownwhisperTheme.INK_COLOR, false, false);
            MessengerVisuals.fit(lbl, label);
            statusPill(row, w - 58, 0, 58, 18, String(value) + suffix, uint(pal.field), TownwhisperTheme.GOLD_COLOR);

            var trackX:Number = 26;
            var trackW:Number = Math.max(60, w - 52);
            var trackY:Number = 26;
            var ratio:Number = maxVal > minVal ? Math.max(0, Math.min(1, (value - minVal) / (maxVal - minVal))) : 0;

            var minusBtn:Sprite = iconButton(row, 0, 18, 22, "−", function():void {
                var nxt:int = Math.max(minVal, value - step);
                if (nxt != value && onChange != null) onChange(nxt);
            }, false);
            var plusBtn:Sprite = iconButton(row, w - 22, 18, 22, "+", function():void {
                var nxt:int = Math.min(maxVal, value + step);
                if (nxt != value && onChange != null) onChange(nxt);
            }, false);

            var trackHit:Sprite = new Sprite();
            trackHit.x = trackX; trackHit.y = 18;
            trackHit.buttonMode = true;
            var g:Graphics = trackHit.graphics;
            g.beginFill(0xFFFFFF, 0);
            g.drawRect(0, 0, trackW, 22);
            g.endFill();
            MessengerVisuals.box(g, 0, 8, trackW, 6, 3, uint(pal.field));
            if (ratio > 0)
                MessengerVisuals.box(g, 0, 8, Math.max(6, trackW * ratio), 6, 3, uint(pal.accent));
            var thumbX:Number = Math.max(7, Math.min(trackW - 7, trackW * ratio));
            g.lineStyle(2, uint(pal.panel), 1);
            g.beginFill(TownwhisperTheme.GOLD_COLOR, 1);
            g.drawCircle(thumbX, 11, 7);
            g.endFill();
            g.lineStyle();
            trackHit.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void {
                var r:Number = Math.max(0, Math.min(1, e.localX / trackW));
                var raw:Number = minVal + r * (maxVal - minVal);
                var snapped:int = Math.round(raw / step) * step;
                snapped = Math.max(minVal, Math.min(maxVal, snapped));
                if (snapped != value && onChange != null) onChange(snapped);
            });
            row.addChild(trackHit);
            return row;
        }

        public static function swatchCard(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                          themeId:String, title:String, selected:Boolean, onSelect:Function):Sprite
        {
            var look:Object = TownwhisperTheme.forTheme(themeId);
            var card:Sprite = new Sprite();
            card.x = x; card.y = y;
            card.buttonMode = true;
            card.mouseChildren = false;
            var g:Graphics = card.graphics;
            g.lineStyle(selected ? 2 : 1, selected ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.DIVIDER_COLOR, selected ? .95 : .42);
            g.beginFill(uint(TownwhisperTheme.SURFACE), .95);
            g.drawRoundRect(0, 0, w, h, 12);
            g.endFill();
            g.lineStyle();

            var swW:Number = (w - 14) / 3;
            MessengerVisuals.box(g, 7, 7, swW - 2, 16, 4, uint(look.shell));
            MessengerVisuals.box(g, 7 + swW, 7, swW - 2, 16, 4, uint(look.surface));
            MessengerVisuals.box(g, 7 + swW * 2, 7, swW, 16, 4, uint(look.accent));

            var tf:TextField = MessengerVisuals.label(card, title, 7, 27, w - 14, 12,
                selected ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.INK_COLOR, false, selected);
            MessengerVisuals.fit(tf, title);
            if (onSelect != null)
                card.addEventListener(MouseEvent.CLICK, function(e:MouseEvent):void { onSelect(themeId); });
            owner.addChild(card);
            return card;
        }

        public static function statusPill(owner:Sprite, x:Number, y:Number, w:Number, h:Number,
                                          label:String, tint:uint, inkColor:uint):Sprite
        {
            var pill:Sprite = new Sprite();
            pill.x = x;
            pill.y = y;
            MessengerVisuals.box(pill.graphics, 0, 0, w, h, Math.min(12, h * .5), tint);
            owner.addChild(pill);
            var tf:TextField = centerLabel(pill, label, w, h, 11, inkColor, false);
            MessengerVisuals.fit(tf, label);
            return pill;
        }

        public static function confirmBar(owner:Sprite, x:Number, y:Number, w:Number, promptText:String,
                                          confirmLabel:String, onConfirm:Function, onCancel:Function):void
        {
            drawCard(owner, x, y, w, 66, 12, TownwhisperTheme.ERROR_COLOR);
            MessengerVisuals.fit(MessengerVisuals.label(owner, promptText, x + 10, y + 7, w - 20, 12, TownwhisperTheme.ERROR_COLOR), promptText);
            var bw:int = Math.floor((w - 28) / 2);
            primaryButton(owner, x + 10, y + 32, bw, 26, confirmLabel, onConfirm);
            ghostButton(owner, x + 18 + bw, y + 32, bw, 26, "Отмена", onCancel, false);
        }

        public static function moodRu(raw:String):String
        {
            var k:String = (raw || "fine").toLowerCase();
            var map:Object = {
                fine:"Спокойно", neutral:"Спокойно", happy:"Радость", joy:"Радость",
                flirty:"Флирт", flirt:"Флирт", angry:"Злость", anger:"Злость",
                sad:"Грусть", sadness:"Грусть", playful:"Игривость", tense:"Напряжение",
                inspired:"Вдохновение", embarrassed:"Смущение", embarrassment:"Смущение",
                confident:"Уверенность", focused:"Сосредоточен", energized:"Бодрость",
                bored:"Скука", boredom:"Скука", uncomfortable:"Дискомфорт",
                dazed:"Ошалелость", scared:"Испуг", fear:"Испуг", surprise:"Удивление"
            };
            return map.hasOwnProperty(k) ? String(map[k]) : raw;
        }

        public static function memoryKindRu(raw:String):String
        {
            var k:String = (raw || "").toLowerCase();
            var map:Object = {
                manual:"Заметка", dialogue:"Диалог", reflection:"Дневник",
                event:"Событие", gossip:"Слух", milestone:"Веха"
            };
            return map.hasOwnProperty(k) ? String(map[k]) : (raw || "Запись");
        }

        private static function centerLabel(owner:Sprite, text:String, w:Number, h:Number,
                                            size:int, color:uint, bold:Boolean):TextField
        {
            var tf:TextField = MessengerVisuals.label(owner, "", 3, Math.max(1, Math.round((h - (size + 5)) * .5)), w - 6, size, color, false, bold);
            var fmt:TextFormat = tf.defaultTextFormat;
            fmt.align = "center";
            tf.defaultTextFormat = fmt;
            tf.setTextFormat(fmt);
            tf.text = text;
            return tf;
        }
    }
}
