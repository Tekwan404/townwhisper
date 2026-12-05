package
{
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.text.TextFormat;
    import olympus.io.CommunicationManager;

    /**
     * TownWhisper 1.3.1 — Native In-Game Phone Apps Renderer (328x538 Phone Screen).
     * Automatically mounts directly inside `TownwhisperPhoneScreen.present(...)` so TownFeed,
     * Relationship Tree, Sim Customizer, Co-op Room, and UI/Timer Settings run natively
     * inside The Sims 4 in-game phone — ZERO external browser required!
     */
    public final class TownwhisperInGamePanels extends Sprite
    {
        public static const PHONE_W:int = 328;
        public static const PHONE_H:int = 538;

        private static var _instance:TownwhisperInGamePanels;
        private var themeName:String = "dusk";
        private var content:Sprite = new Sprite();

        public static function get instance():TownwhisperInGamePanels
        {
            if (_instance == null) _instance = new TownwhisperInGamePanels();
            return _instance;
        }

        public function TownwhisperInGamePanels()
        {
            super();
            addChild(content);
        }

        public function handleFrame(kind:String, fields:Array):Boolean
        {
            if (kind == "feed_v1") { renderFeed(fields); mountInsidePhone(); return true; }
            if (kind == "tree_v1") { renderTree(fields); mountInsidePhone(); return true; }
            if (kind == "sim_studio_v1") { renderSimStudio(fields); mountInsidePhone(); return true; }
            if (kind == "coop_v1") { renderCoop(fields); mountInsidePhone(); return true; }
            if (kind == "ui_config_v1") { renderUiConfig(fields); mountInsidePhone(); return true; }
            return false;
        }

        private function mountInsidePhone():void
        {
            visible = true;
            try
            {
                TownwhisperPhoneScreen.present(this, null, false, true);
            }
            catch (err:Error)
            {
                // Standalone fallback if phone screen isn't currently mounted
            }
        }

        private function beginScreen(titleText:String):Object
        {
            var pal:Object = TownwhisperTheme.palette(themeName);
            while (content.numChildren > 0) content.removeChildAt(0);
            graphics.clear();
            graphics.beginFill(pal.shell, 0.98);
            graphics.drawRoundRect(0, 0, PHONE_W, PHONE_H, 18, 18);
            graphics.endFill();

            addBtn(10, 10, 62, 28, "< Назад", function(e:MouseEvent):void {
                TownwhisperPhoneScreen.discard(instance);
            });
            addLabel(80, 14, PHONE_W - 92, 15, true, pal.ink, titleText);
            return pal;
        }

        private function renderFeed(fields:Array):void
        {
            var pal:Object = beginScreen("TownFeed · Лента");
            var raw:String = fields.length > 0 ? String(fields[0]) : "";
            var rows:Array = raw ? raw.split(";") : [];
            var y:int = 52;
            if (rows.length == 0)
            {
                addLabel(14, y, PHONE_W - 28, 13, false, pal.muted, "Лента пока пуста. Общайтесь с симами — важные события появятся здесь.");
            }
            for (var i:int = 0; i < Math.min(4, rows.length); i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length < 5) continue;
                var postId:String = p[0];
                drawCard(12, y, PHONE_W - 24, 104, pal);
                addLabel(22, y + 8, 210, 12, true, pal.accent, p[1] + " · " + p[2]);
                addBtn(PHONE_W - 76, y + 6, 56, 24, "♥ " + p[3], (function(id:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "like " + id);
                    };
                })(postId));
                addLabel(22, y + 32, PHONE_W - 44, 12, false, pal.ink, p[4]);
                y += 112;
            }
        }

        private function renderTree(fields:Array):void
        {
            var pal:Object = beginScreen("Дерево связей");
            var filterMode:String = fields.length > 0 ? String(fields[0]) : "all";
            var actorName:String = fields.length > 1 ? String(fields[1]) : "Вы";
            var raw:String = fields.length > 2 ? String(fields[2]) : "";

            var filters:Array = [["all", "Все"], ["friendship", "Дружба"], ["romance", "Роман"], ["rivalry", "Вражда"]];
            for (var f:int = 0; f < filters.length; f++)
            {
                var fKey:String = filters[f][0];
                addBtn(12 + f * 77, 48, 72, 26, filters[f][1], (function(k:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.tree", k);
                    };
                })(fKey), fKey == filterMode);
            }

            var cx:Number = PHONE_W * 0.5;
            var cy:Number = 265;
            var radius:Number = 104;
            var nodes:Array = raw ? raw.split(";") : [];
            var gLayer:Sprite = new Sprite();
            content.addChild(gLayer);

            for (var i:int = 0; i < Math.min(8, nodes.length); i++)
            {
                var parts:Array = String(nodes[i]).split(":");
                if (parts.length < 5) continue;
                var simId:String = parts[0];
                var sName:String = parts[1].split(" ")[0];
                var fr:int = parseInt(parts[2], 10);
                var ro:int = parseInt(parts[3], 10);
                var angle:Number = (Math.PI * 2 * i) / Math.max(1, Math.min(8, nodes.length)) - Math.PI * 0.5;
                var nx:Number = cx + Math.cos(angle) * radius;
                var ny:Number = cy + Math.sin(angle) * radius;
                var edgeCol:uint = ro >= 15 ? 0xEB7DA7 : (fr <= -20 ? 0xFF9C91 : 0x8FE0AE);

                gLayer.graphics.lineStyle(2, edgeCol, 0.88);
                gLayer.graphics.moveTo(cx, cy);
                gLayer.graphics.lineTo(nx, ny);

                addBtn(Math.round(nx - 42), Math.round(ny - 13), 84, 26, sName + " " + fr, (function(id:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.sim_profile", "open " + id);
                    };
                })(simId));
            }
            addBtn(Math.round(cx - 46), Math.round(cy - 15), 92, 30, actorName.split(" ")[0], function(e:MouseEvent):void {}, true);
            addLabel(14, 446, PHONE_W - 28, 11, false, pal.muted, "Зелёный — дружба · Розовый — романтика · Красный — вражда. Нажмите на сима для профиля.");
        }

        private function renderSimStudio(fields:Array):void
        {
            var pal:Object = beginScreen("Редактор сима");
            var simId:String = fields.length > 0 ? String(fields[0]) : "";
            var preset:String = fields.length > 1 ? String(fields[1]) : "balanced";
            var warmth:String = fields.length > 2 ? String(fields[2]) : "55";
            var drama:String = fields.length > 3 ? String(fields[3]) : "40";
            var bg:String = fields.length > 7 ? String(fields[7]) : "";
            var habits:String = fields.length > 8 ? String(fields[8]) : "";
            var goals:String = fields.length > 9 ? String(fields[9]) : "";

            addLabel(14, 48, 290, 12, true, pal.accent, "Пресет характера:");
            var presets:Array = [["balanced", "Быт"], ["drama", "Драма"], ["romance", "Роман"], ["cynic", "Циник"], ["introvert", "Тихий"]];
            for (var i:int = 0; i < presets.length; i++)
            {
                var pKey:String = presets[i][0];
                var px:int = 12 + (i % 3) * 102;
                var py:int = 70 + Math.floor(i / 3) * 34;
                addBtn(px, py, 96, 28, presets[i][1], (function(k:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set " + simId + " preset " + k);
                    };
                })(pKey), pKey == preset);
            }

            drawCard(12, 146, PHONE_W - 24, 330, pal);
            addLabel(22, 156, PHONE_W - 44, 12, true, pal.ok, "Теплота: " + warmth + "  ·  Драматизм: " + drama);
            addLabel(22, 186, PHONE_W - 44, 12, false, pal.ink, "Предыстория: " + (bg || "не задана"));
            addLabel(22, 264, PHONE_W - 44, 12, false, pal.ink, "Привычки: " + (habits || "не заданы"));
            addLabel(22, 342, PHONE_W - 44, 12, false, pal.ink, "Цели: " + (goals || "не заданы"));
        }

        private function renderCoop(fields:Array):void
        {
            var pal:Object = beginScreen("Кооп · Общий город");
            var code:String = fields.length > 0 ? String(fields[0]) : "";
            var roomName:String = fields.length > 1 ? String(fields[1]) : "";
            var playersRaw:String = fields.length > 2 ? String(fields[2]) : "";
            var msgsRaw:String = fields.length > 3 ? String(fields[3]) : "";

            if (!code)
            {
                drawCard(12, 56, PHONE_W - 24, 150, pal);
                addLabel(22, 68, PHONE_W - 44, 12, false, pal.muted, "Создайте общую комнату, чтобы синхронизировать TownFeed, слухи и чат со вторым игроком прямо в игре.");
                addBtn(22, 142, PHONE_W - 44, 38, "Создать комнату", function(e:MouseEvent):void {
                    CommunicationManager.PostServerCommand("townwhisper.coop", "create");
                }, true);
                return;
            }
            drawCard(12, 52, PHONE_W - 24, 92, pal);
            addLabel(22, 60, PHONE_W - 44, 14, true, pal.accent, roomName + " · " + code);
            addLabel(22, 86, PHONE_W - 44, 12, false, pal.ok, "Игроки: " + playersRaw.split(";").join(", "));

            var msgs:Array = msgsRaw ? msgsRaw.split(";") : [];
            var y:int = 156;
            for (var i:int = 0; i < msgs.length; i++)
            {
                drawCard(12, y, PHONE_W - 24, 58, pal);
                addLabel(22, y + 10, PHONE_W - 44, 12, false, pal.ink, msgs[i]);
                y += 66;
            }
        }

        private function renderUiConfig(fields:Array):void
        {
            if (fields.length > 0 && fields[0]) themeName = String(fields[0]);
            var pal:Object = beginScreen("Таймеры и размеры");
            var size:String = fields.length > 1 ? String(fields[1]) : "standard";
            var durMode:String = fields.length > 2 ? String(fields[2]) : "auto";
            var durSec:String = fields.length > 3 ? String(fields[3]) : "12";
            var hudPos:String = fields.length > 6 ? String(fields[6]) : "mid_left";

            addLabel(14, 50, 290, 12, true, pal.accent, "Размер окон диалогов:");
            var sizes:Array = [["compact", "Компакт"], ["standard", "Стандарт"], ["wide", "Широкий"], ["large", "Крупный"]];
            for (var s:int = 0; s < sizes.length; s++)
            {
                var sk:String = sizes[s][0];
                addBtn(12 + (s % 2) * 154, 72 + Math.floor(s / 2) * 34, 148, 28, sizes[s][1], (function(v:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set dialogue_size " + v);
                    };
                })(sk), sk == size);
            }

            addLabel(14, 150, 290, 12, true, pal.accent, "Таймер облачков (" + durSec + "с):");
            var modes:Array = [["auto", "Авто 6-26с"], ["fixed", "Фикс " + durSec + "с"], ["manual", "Вручную"]];
            for (var m:int = 0; m < modes.length; m++)
            {
                var mk:String = modes[m][0];
                addBtn(12 + m * 102, 172, 96, 28, modes[m][1], (function(v:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set bubble_duration_mode " + v);
                    };
                })(mk), mk == durMode);
            }

            addLabel(14, 218, 290, 12, true, pal.accent, "Позиция кнопки HUD:");
            var positions:Array = [["top_left", "Слева верх"], ["mid_left", "Слева центр"], ["top_right", "Справа верх"], ["hidden", "Скрыть"]];
            for (var p:int = 0; p < positions.length; p++)
            {
                var pk:String = positions[p][0];
                addBtn(12 + (p % 2) * 154, 240 + Math.floor(p / 2) * 34, 148, 28, positions[p][1], (function(v:String):Function {
                    return function(e:MouseEvent):void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set hud_position " + v);
                    };
                })(pk), pk == hudPos);
            }
        }

        private function drawCard(x:int, y:int, w:int, h:int, pal:Object):void
        {
            var c:Sprite = new Sprite();
            c.x = x; c.y = y;
            c.graphics.lineStyle(1, pal.muted, 0.22);
            c.graphics.beginFill(pal.card, 0.94);
            c.graphics.drawRoundRect(0, 0, w, h, 14, 14);
            c.graphics.endFill();
            content.addChild(c);
        }

        private function addLabel(x:int, y:int, w:int, size:int, bold:Boolean, color:uint, text:String):void
        {
            var tf:TextField = new TextField();
            tf.x = x; tf.y = y; tf.width = w; tf.height = size + 42;
            tf.wordWrap = true; tf.multiline = true; tf.selectable = false;
            tf.defaultTextFormat = new TextFormat("$TextFont", size, color, bold);
            tf.text = text;
            content.addChild(tf);
        }

        private function addBtn(x:int, y:int, w:int, h:int, label:String, onClick:Function, active:Boolean = false):void
        {
            var pal:Object = TownwhisperTheme.palette(themeName);
            var b:Sprite = new Sprite();
            b.x = x; b.y = y; b.buttonMode = true; b.mouseChildren = false;
            b.graphics.lineStyle(1, active ? pal.accent : pal.muted, active ? 0.9 : 0.28);
            b.graphics.beginFill(active ? pal.button : pal.card, 0.96);
            b.graphics.drawRoundRect(0, 0, w, h, 10, 10);
            b.graphics.endFill();
            var tf:TextField = new TextField();
            tf.x = 5; tf.y = Math.round((h - 17) * 0.5); tf.width = w - 10; tf.height = 20;
            tf.selectable = false;
            tf.defaultTextFormat = new TextFormat("$TextFont", 11, active ? pal.accent : pal.ink, active);
            tf.text = label;
            b.addChild(tf);
            b.addEventListener(MouseEvent.CLICK, onClick);
            content.addChild(b);
        }
    }
}
