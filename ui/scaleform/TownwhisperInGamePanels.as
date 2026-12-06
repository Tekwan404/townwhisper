package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.text.TextFormat;
    import olympus.io.CommunicationManager;

    /**
     * Native In-Game Phone Screens (360x568 viewport matching MessengerVisuals):
     * feed_v1, tree_v1, sim_studio_v1, coop_v1, ui_config_v1.
     */
    public final class TownwhisperInGamePanels extends Sprite
    {
        public static const PHONE_W:int = MessengerVisuals.WIDTH;
        public static const PHONE_H:int = MessengerVisuals.HEIGHT;

        private static var _instance:TownwhisperInGamePanels;
        private var content:Sprite = new Sprite();
        private var activeKind:String = "";
        private var lastRetry:Function = null;
        private var boundInputs:Array = [];

        // View sub-state preserved across intra-panel redraws
        private var simTab:String = "sliders";
        private var simTextFieldKey:String = "background";
        private var uiTab:int = 0;
        private var coopChatMode:String = "ic";
        private var memoryConfirmId:String = "";
        private var activeInput:TextField = null;
        private var activeSecondInput:TextField = null;

        public static function get instance():TownwhisperInGamePanels
        {
            if (_instance == null) _instance = new TownwhisperInGamePanels();
            return _instance;
        }

        public static function clear():void
        {
            if (_instance != null) _instance.resetPanel(true);
        }

        public static function phoneDetached(page:Sprite):void
        {
            if (_instance != null && (page == null || page == _instance))
                _instance.resetPanel(false);
        }

        public function TownwhisperInGamePanels()
        {
            super();
            addChild(content);
        }

        private function clearContainer(container:Sprite):void
        {
            while (container.numChildren > 0) container.removeChildAt(container.numChildren - 1);
        }

        private function releaseInputs():void
        {
            for (var i:int = 0; i < boundInputs.length; i++)
                HudConversation.unlockExternalInput(boundInputs[i]);
            boundInputs = [];
            activeInput = null;
            activeSecondInput = null;
        }

        private function resetPanel(discardScreen:Boolean):void
        {
            releaseInputs();
            activeKind = "";
            memoryConfirmId = "";
            lastRetry = null;
            TownwhisperComponents.clearContainer(content);
            if (discardScreen)
            {
                TownwhisperFrameAssembler.clear();
                TownwhisperPhoneScreen.discard(this);
            }
        }

        public function handleFrame(kind:String, fields:Array):Boolean
        {
            if (kind == "island_v1")
            {
                var ikind:String = fields.length > 0 ? String(fields[0]) : "status";
                var ititle:String = fields.length > 1 ? String(fields[1]) : "";
                var icmd:String = fields.length > 2 ? String(fields[2]) : "";
                var iarg:String = fields.length > 3 ? String(fields[3]) : "";
                TownwhisperPhoneScreen.pushIsland(ikind, ititle, icmd, iarg);
                return true;
            }
            if (kind == "v2" && fields.length >= 6)
            {
                var targetKind:String = String(fields[0]);
                var rev:int = int(fields[1]);
                var reqId:String = String(fields[2]);
                var partIdx:int = int(fields[3]);
                var partCnt:int = int(fields[4]);
                var chunkPayload:String = fields.slice(5).join("|");
                var assembled:String = TownwhisperFrameAssembler.push(targetKind, rev, reqId, partIdx, partCnt, chunkPayload);
                if (assembled == null) return true;
                return handleFrame(targetKind, assembled.split("\t"));
            }
            if (kind == "feed_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, "", "", fields.length > 1 ? int(fields[1]) : 0);
                renderFeed(fields);
                mountInsidePhone();
                return true;
            }
            if (kind == "tree_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, "", fields.length > 0 ? String(fields[0]) : "all", 0);
                renderTree(fields);
                mountInsidePhone();
                return true;
            }
            if (kind == "sim_studio_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, fields.length > 0 ? String(fields[0]) : "", simTab, 0);
                renderSimStudio(fields);
                mountInsidePhone();
                return true;
            }
            if (kind == "memory_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, fields.length > 0 ? String(fields[0]) : "", fields.length > 2 ? String(fields[2]) : "all", 0);
                renderMemory(fields);
                mountInsidePhone();
                return true;
            }
            if (kind == "coop_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, "", coopChatMode, 0);
                renderCoop(fields);
                mountInsidePhone();
                return true;
            }
            if (kind == "ui_config_v1")
            {
                activeKind = kind;
                TownwhisperNavigation.push(kind, "", String(uiTab), 0);
                renderUiConfig(fields);
                mountInsidePhone();
                return true;
            }
            return false;
        }

        private function mountInsidePhone():void
        {
            visible = true;
            TownwhisperPhoneScreen.present(this, function():void {}, true, true);
        }

        private function beginScreen(titleText:String, backAction:Function = null):Object
        {
            releaseInputs();
            TownwhisperComponents.clearContainer(content);
            graphics.clear();
            MessengerVisuals.screen(this);
            var pal:Object = TownwhisperTheme.palette;

            addBtn(12, 10, 74, 28, "‹ Назад", function():void {
                if (backAction != null) backAction();
                else
                {
                    var prev:Object = TownwhisperNavigation.pop();
                    if (prev && prev.screenId == "tree_v1")
                    {
                        CommunicationManager.PostServerCommand("townwhisper.tree", prev.filter || "all");
                        return;
                    }
                    if (prev && prev.screenId == "sim_studio_v1" && prev.simId)
                    {
                        CommunicationManager.PostServerCommand("townwhisper.sim_profile", "open", prev.simId);
                        return;
                    }
                    if (prev && prev.screenId == "feed_v1")
                    {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "open", String(prev.page || 0));
                        return;
                    }
                    resetPanel(true);
                    CommunicationManager.PostServerCommand("townwhisper.phone_home", "home");
                }
            });
            addLabel(94, 14, PHONE_W - 106, 16, true, TownwhisperTheme.INK_COLOR, titleText);
            MessengerVisuals.divider(content, 44, 12, PHONE_W - 12);
            return pal;
        }

        private function renderStatusBanner(y:int, state:String, msg:String, pal:Object):int
        {
            if (state == "loading")
            {
                drawCard(12, y, PHONE_W - 24, 42, pal);
                addLabel(24, y + 11, PHONE_W - 48, 13, false, TownwhisperTheme.GOLD_COLOR, msg || "Загрузка данных…");
                return y + 50;
            }
            if (state == "error")
            {
                drawCard(12, y, PHONE_W - 24, 74, pal, TownwhisperTheme.ERROR_COLOR);
                addLabel(24, y + 8, PHONE_W - 48, 12, false, TownwhisperTheme.ERROR_COLOR, msg || "Ошибка связи с сервером.");
                if (lastRetry != null)
                    addBtn(24, y + 38, 118, 28, "Повторить", lastRetry, true);
                return y + 82;
            }
            if (msg)
            {
                drawCard(12, y, PHONE_W - 24, 34, pal);
                addLabel(24, y + 7, PHONE_W - 48, 12, false, TownwhisperTheme.GOLD_COLOR, msg);
                return y + 40;
            }
            return y;
        }

        // ==================== 1. FEED (feed_v1) ====================
        private function renderFeed(fields:Array):void
        {
            var state:String = fields.length > 0 ? String(fields[0]) : "ready";
            var page:int = fields.length > 1 ? int(fields[1]) : 0;
            var hasNext:Boolean = fields.length > 2 && fields[2] == "1";
            var statusMsg:String = fields.length > 3 ? String(fields[3]) : "";
            var rawPosts:String = fields.length > 4 ? String(fields[4]) : "";
            var commentsPostId:String = fields.length > 5 ? String(fields[5]) : "";
            var rawComments:String = fields.length > 6 ? String(fields[6]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.feed", "refresh", String(page));
            };

            var pal:Object = beginScreen("TownFeed · Лента", commentsPostId ? function():void {
                CommunicationManager.PostServerCommand("townwhisper.feed", "open", String(page));
            } : null);

            if (commentsPostId)
            {
                renderFeedComments(page, commentsPostId, rawComments, state, statusMsg, pal);
                return;
            }

            var y:int = 52;
            var postInput:TextField = addInputBox(12, y, PHONE_W - 116, 30, "Что нового у сима?…", 280);
            addBtn(PHONE_W - 98, y, 86, 30, "Написать", function():void {
                var txt:String = postInput.text.replace(/^\s+|\s+$/g, "");
                if (txt.length < 2) return;
                CommunicationManager.PostServerCommand("townwhisper.feed", "post", MessengerVisuals.hex(txt));
            }, true);
            y += 38;

            addBtn(12, y, 108, 26, "Обновить", function():void {
                CommunicationManager.PostServerCommand("townwhisper.feed", "refresh", String(page));
            });
            addBtn(126, y, 134, 26, "Пост от города", function():void {
                CommunicationManager.PostServerCommand("townwhisper.feed", "generate");
            });
            y += 34;

            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var rows:Array = rawPosts ? rawPosts.split(";") : [];
            if (state == "empty" || rows.length == 0)
            {
                drawCard(12, y, PHONE_W - 24, 68, pal);
                addLabel(24, y + 14, PHONE_W - 48, 13, false, TownwhisperTheme.MUTED,
                         "Лента пока пуста. Напишите первую публикацию или сгенерируйте событие.");
                return;
            }

            for (var i:int = 0; i < Math.min(3, rows.length); i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length < 6) continue;
                var pid:String = p[0];
                drawCard(12, y, PHONE_W - 24, 114, pal);
                addLabel(22, y + 7, 178, 12, true, TownwhisperTheme.GOLD, p[1] + " · " + p[2]);
                (function(targetPid:String, likes:String, commCount:String, cardY:int):void {
                    addBtn(PHONE_W - 144, cardY + 5, 58, 24, "♥ " + likes, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "like", targetPid);
                    });
                    addBtn(PHONE_W - 82, cardY + 5, 62, 24, "Комм " + commCount, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "comments", targetPid);
                    });
                })(pid, p[3], p[4], y);
                addLabel(22, y + 34, PHONE_W - 44, 12, false, TownwhisperTheme.INK, p[5]);
                y += 120;
            }

            if (page > 0)
                addBtn(12, PHONE_H - 38, 100, 28, "‹ Назад", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.feed", "page", String(page - 1));
                });
            if (hasNext)
                addBtn(PHONE_W - 112, PHONE_H - 38, 100, 28, "Дальше ›", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.feed", "page", String(page + 1));
                });
        }

        private function renderFeedComments(page:int, postId:String, rawComments:String, state:String, statusMsg:String, pal:Object):void
        {
            var y:int = 52;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var cInput:TextField = addInputBox(12, y, PHONE_W - 116, 30, "Комментарий…", 240);
            addBtn(PHONE_W - 98, y, 86, 30, "Отправить", function():void {
                var txt:String = cInput.text.replace(/^\s+|\s+$/g, "");
                if (!txt) return;
                CommunicationManager.PostServerCommand("townwhisper.feed", "comment", postId, MessengerVisuals.hex(txt));
            }, true);
            y += 40;

            var items:Array = rawComments ? rawComments.split(";") : [];
            if (items.length == 0)
            {
                drawCard(12, y, PHONE_W - 24, 54, pal);
                addLabel(24, y + 16, PHONE_W - 48, 13, false, TownwhisperTheme.MUTED, "Комментариев пока нет.");
                return;
            }
            for (var i:int = 0; i < Math.min(4, items.length); i++)
            {
                var c:Array = String(items[i]).split("~");
                if (c.length < 2) continue;
                drawCard(12, y, PHONE_W - 24, 72, pal);
                addLabel(22, y + 6, PHONE_W - 44, 12, true, TownwhisperTheme.GOLD, c[0]);
                addLabel(22, y + 25, PHONE_W - 44, 12, false, TownwhisperTheme.INK, c[1]);
                y += 78;
            }
        }

        // ==================== 2. TREE / CONNECTIONS (tree_v1) ====================
        private function renderTree(fields:Array):void
        {
            var filterMode:String = fields.length > 0 ? String(fields[0]) : "all";
            var actorName:String = fields.length > 1 ? String(fields[1]) : "Вы";
            var rawNodes:String = fields.length > 2 ? String(fields[2]) : "";
            var rawGossip:String = fields.length > 3 ? String(fields[3]) : "";
            var state:String = fields.length > 4 ? String(fields[4]) : "ready";
            var statusMsg:String = fields.length > 5 ? String(fields[5]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.tree", filterMode);
            };
            var pal:Object = beginScreen("Связи · " + actorName);

            var filters:Array = [
                ["all", "Все"],
                ["friendship", "Дружба"],
                ["romance", "Роман"],
                ["rivalry", "Вражда"],
                ["gossip", "Слухи"]
            ];
            var fx:int = 12;
            for (var f:int = 0; f < filters.length; f++)
            {
                var fKey:String = filters[f][0];
                var fw:int = f == 0 ? 48 : 69;
                (function(k:String, bx:int, bw:int, lbl:String):void {
                    addBtn(bx, 52, bw, 28, lbl, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.tree", k);
                    }, k == filterMode);
                })(fKey, fx, fw, filters[f][1]);
                fx += fw + 4;
            }

            var y:int = 90;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            if (filterMode == "gossip")
            {
                var gRows:Array = rawGossip ? rawGossip.split(";") : [];
                if (state == "empty" || gRows.length == 0)
                {
                    drawCard(12, y, PHONE_W - 24, 62, pal);
                    addLabel(24, y + 18, PHONE_W - 48, 13, false, TownwhisperTheme.MUTED, "Активных слухов пока нет.");
                    return;
                }
                for (var g:int = 0; g < Math.min(5, gRows.length); g++)
                {
                    var parts:Array = String(gRows[g]).split("~");
                    if (parts.length < 2) continue;
                    drawCard(12, y, PHONE_W - 24, 78, pal);
                    addLabel(22, y + 8, PHONE_W - 44, 11, true, TownwhisperTheme.GOLD,
                             parts[0] == "1" ? "Разнеслось по городу" : "В пути");
                    addLabel(22, y + 26, PHONE_W - 44, 12, false, TownwhisperTheme.INK, parts[1]);
                    y += 84;
                }
                return;
            }

            var nodes:Array = rawNodes ? rawNodes.split(";") : [];
            if (state == "empty" || nodes.length == 0)
            {
                drawCard(12, y, PHONE_W - 24, 64, pal);
                addLabel(24, y + 18, PHONE_W - 48, 13, false, TownwhisperTheme.MUTED,
                         "В этой категории пока нет знакомых симов.");
                return;
            }

            for (var i:int = 0; i < Math.min(7, nodes.length); i++)
            {
                var p:Array = String(nodes[i]).split("~");
                if (p.length < 5) continue;
                var sid:String = p[0];
                drawCard(12, y, PHONE_W - 24, 54, pal);
                addLabel(22, y + 7, 200, 13, true, TownwhisperTheme.INK, p[1]);
                addLabel(22, y + 28, 200, 11, false, TownwhisperTheme.MUTED,
                         "Дружба " + p[2] + " · Роман " + p[3] + " · " + p[4]);
                (function(targetSid:String, rowY:int):void {
                    addBtn(PHONE_W - 108, rowY + 12, 86, 28, "Профиль ›", function():void {
                        CommunicationManager.PostServerCommand("townwhisper.tree", "open_sim", targetSid);
                    });
                })(sid, y);
                y += 60;
            }
        }

        // ==================== 3. CHARACTER STUDIO (sim_studio_v1) ====================
        private function renderSimStudio(fields:Array):void
        {
            var simId:String = fields.length > 0 ? String(fields[0]) : "";
            var preset:String = fields.length > 1 ? String(fields[1]) : "balanced";
            var sliders:Object = {
                warmth: fields.length > 2 ? int(fields[2]) : 55,
                drama: fields.length > 3 ? int(fields[3]) : 40,
                verbosity: fields.length > 4 ? int(fields[4]) : 50,
                flirt_openness: fields.length > 5 ? int(fields[5]) : 40,
                autonomy_drive: fields.length > 6 ? int(fields[6]) : 50
            };
            var textValues:Object = {
                background: fields.length > 7 ? String(fields[7]) : "",
                habits: fields.length > 8 ? String(fields[8]) : "",
                goals: fields.length > 9 ? String(fields[9]) : "",
                behavior_rules: fields.length > 11 ? String(fields[11]) : "",
                clothing: fields.length > 12 ? String(fields[12]) : ""
            };
            var simName:String = fields.length > 10 && fields[10] ? String(fields[10]) : ("Сим " + simId);
            var state:String = fields.length > 13 ? String(fields[13]) : "ready";
            var statusMsg:String = fields.length > 14 ? String(fields[14]) : "";
            var backTo:String = fields.length > 15 ? String(fields[15]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.sim_profile", "open", simId);
            };
            var pal:Object = beginScreen(simName, backTo == "tree" ? function():void {
                CommunicationManager.PostServerCommand("townwhisper.tree", "all");
            } : null);

            addBtn(12, 52, 82, 28, "Сменить", function():void {
                CommunicationManager.PostServerCommand("townwhisper.sim_profile", "pick");
            });
            addBtn(98, 52, 82, 28, "Ползунки", function():void {
                simTab = "sliders";
                renderSimStudio(fields);
            }, simTab == "sliders");
            addBtn(184, 52, 84, 28, "Анкета", function():void {
                simTab = "text";
                renderSimStudio(fields);
            }, simTab == "text");
            addBtn(272, 52, 76, 28, "Память", function():void {
                CommunicationManager.PostServerCommand("townwhisper.memory", "open", simId);
            });

            var y:int = 88;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            if (simTab == "sliders")
            {
                addLabel(14, y, 300, 12, true, TownwhisperTheme.GOLD, "Пресет характера:");
                y += 20;
                var presets:Array = [
                    ["balanced", "Быт"],
                    ["drama", "Драма"],
                    ["romance", "Роман"],
                    ["cynic", "Циник"],
                    ["introvert", "Тихий"]
                ];
                var px:int = 12;
                for (var pr:int = 0; pr < presets.length; pr++)
                {
                    (function(pk:String, bx:int, lbl:String):void {
                        addBtn(bx, y, 64, 28, lbl, function():void {
                            CommunicationManager.PostServerCommand("townwhisper.sim_profile", "preset", simId, pk);
                        }, pk == preset);
                    })(presets[pr][0], px, presets[pr][1]);
                    px += 68;
                }
                y += 38;

                var sliderDefs:Array = [
                    ["warmth", "Теплота"],
                    ["drama", "Драматичность"],
                    ["verbosity", "Разговорчивость"],
                    ["flirt_openness", "Открытость флирту"],
                    ["autonomy_drive", "Инициативность"]
                ];
                for (var s:int = 0; s < sliderDefs.length; s++)
                {
                    var sKey:String = sliderDefs[s][0];
                    var sVal:int = int(sliders[sKey]);
                    drawCard(12, y, PHONE_W - 24, 44, pal);
                    addLabel(22, y + 12, 184, 13, false, TownwhisperTheme.INK, sliderDefs[s][1] + ": " + sVal);
                    (function(k:String, cur:int, rowY:int):void {
                        addBtn(PHONE_W - 118, rowY + 8, 44, 28, "−10", function():void {
                            var nxt:int = Math.max(0, cur - 10);
                            CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set", simId, k, String(nxt));
                        });
                        addBtn(PHONE_W - 68, rowY + 8, 44, 28, "+10", function():void {
                            var nxt:int = Math.min(100, cur + 10);
                            CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set", simId, k, String(nxt));
                        });
                    })(sKey, sVal, y);
                    y += 50;
                }
                return;
            }

            var textFields:Array = [
                ["background", "История"],
                ["habits", "Привычки"],
                ["goals", "Цели"],
                ["behavior_rules", "Правила"],
                ["clothing", "Одежда"]
            ];
            var tx:int = 12;
            for (var tfIdx:int = 0; tfIdx < textFields.length; tfIdx++)
            {
                (function(fk:String, bx:int, lbl:String):void {
                    addBtn(bx, y, 65, 26, lbl, function():void {
                        simTextFieldKey = fk;
                        renderSimStudio(fields);
                    }, fk == simTextFieldKey);
                })(textFields[tfIdx][0], tx, textFields[tfIdx][1]);
                tx += 68;
            }
            y += 34;

            var curText:String = textValues[simTextFieldKey] || "";
            var editorInput:TextField = addInputBox(12, y, PHONE_W - 24, 150, "Введите текст…", 360, true);
            editorInput.text = curText;
            y += 160;
            addBtn(12, y, PHONE_W - 24, 34, "Сохранить поле", function():void {
                var val:String = editorInput.text.replace(/^\s+|\s+$/g, "");
                CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set_hex", simId, simTextFieldKey,
                                                       "h:" + MessengerVisuals.hex(val));
            }, true);
        }

        // ==================== 4. TIMERS & UI CONFIG (ui_config_v1) ====================
        private function renderUiConfig(fields:Array):void
        {
            var themeName:String = fields.length > 0 && fields[0] ? String(fields[0]) : "dusk";
            var size:String = fields.length > 1 ? String(fields[1]) : "standard";
            var durMode:String = fields.length > 2 ? String(fields[2]) : "auto";
            var durSec:int = fields.length > 3 ? int(fields[3]) : 12;
            var fontScale:int = fields.length > 4 ? int(fields[4]) : 100;
            var opacity:int = fields.length > 5 ? int(fields[5]) : 96;
            var hudPos:String = fields.length > 6 ? String(fields[6]) : "mid_left";
            var fxMode:String = fields.length > 7 ? String(fields[7]) : "full";
            var showThoughts:Boolean = fields.length > 8 ? (fields[8] == "1") : true;
            var state:String = fields.length > 9 ? String(fields[9]) : "ready";
            var statusMsg:String = fields.length > 10 ? String(fields[10]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "open");
            };
            var pal:Object = beginScreen("Таймеры и вид");

            addBtn(12, 52, 164, 28, "Таймеры и размеры", function():void {
                uiTab = 0;
                renderUiConfig(fields);
            }, uiTab == 0);
            addBtn(184, 52, 164, 28, "Шрифт, фон и HUD", function():void {
                uiTab = 1;
                renderUiConfig(fields);
            }, uiTab == 1);

            var y:int = 88;
            y = renderStatusBanner(y, state, statusMsg, pal);

            if (uiTab == 0)
            {
                addLabel(14, y, 320, 12, true, TownwhisperTheme.GOLD, "Размер диалогов и облачков:");
                y += 20;
                var sizes:Array = [["compact", "Компакт"], ["standard", "Стандарт"], ["wide", "Широкий"], ["large", "Крупный"]];
                for (var s:int = 0; s < sizes.length; s++)
                {
                    (function(sk:String, idx:int, lbl:String):void {
                        addBtn(12 + (idx % 2) * 170, y + Math.floor(idx / 2) * 34, 164, 28, lbl, function():void {
                            CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "dialogue_size", sk);
                        }, sk == size);
                    })(sizes[s][0], s, sizes[s][1]);
                }
                y += 76;

                addLabel(14, y, 320, 12, true, TownwhisperTheme.GOLD, "Режим длительности облачков:");
                y += 20;
                var modes:Array = [["auto", "Авто"], ["fixed", "Фикс " + durSec + "с"], ["manual", "Вручную"]];
                for (var m:int = 0; m < modes.length; m++)
                {
                    (function(mk:String, idx:int, lbl:String):void {
                        addBtn(12 + idx * 114, y, 108, 28, lbl, function():void {
                            CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_duration_mode", mk);
                        }, mk == durMode);
                    })(modes[m][0], m, modes[m][1]);
                }
                y += 38;

                drawCard(12, y, PHONE_W - 24, 46, pal);
                addLabel(22, y + 13, 180, 13, false, TownwhisperTheme.INK, "Фикс. время: " + durSec + " сек.");
                addBtn(PHONE_W - 118, y + 9, 44, 28, "−2с", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_duration_sec", String(Math.max(3, durSec - 2)));
                });
                addBtn(PHONE_W - 68, y + 9, 44, 28, "+2с", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_duration_sec", String(Math.min(30, durSec + 2)));
                });
                y += 56;

                drawCard(12, y, PHONE_W - 24, 46, pal);
                addLabel(22, y + 13, 210, 13, false, TownwhisperTheme.INK, "Мысли симов: " + (showThoughts ? "Вкл" : "Выкл"));
                addBtn(PHONE_W - 108, y + 9, 86, 28, showThoughts ? "Выкл" : "Вкл", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "show_thoughts", showThoughts ? "0" : "1");
                }, showThoughts);
                return;
            }

            drawCard(12, y, PHONE_W - 24, 44, pal);
            addLabel(22, y + 12, 180, 13, false, TownwhisperTheme.INK, "Шрифт: " + fontScale + "%");
            addBtn(PHONE_W - 118, y + 8, 44, 28, "−5", function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "font_scale", String(Math.max(85, fontScale - 5)));
            });
            addBtn(PHONE_W - 68, y + 8, 44, 28, "+5", function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "font_scale", String(Math.min(130, fontScale + 5)));
            });
            y += 50;

            drawCard(12, y, PHONE_W - 24, 44, pal);
            addLabel(22, y + 12, 180, 13, false, TownwhisperTheme.INK, "Прозрачность: " + opacity + "%");
            addBtn(PHONE_W - 118, y + 8, 44, 28, "−5", function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_opacity", String(Math.max(70, opacity - 5)));
            });
            addBtn(PHONE_W - 68, y + 8, 44, 28, "+5", function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_opacity", String(Math.min(100, opacity + 5)));
            });
            y += 52;

            addLabel(14, y, 320, 12, true, TownwhisperTheme.GOLD, "Эффекты:");
            y += 18;
            var fxList:Array = [["full", "Полные"], ["subtle", "Мягкие"], ["off", "Без эффектов"]];
            for (var fxi:int = 0; fxi < fxList.length; fxi++)
            {
                (function(fk:String, idx:int, lbl:String):void {
                    addBtn(12 + idx * 114, y, 108, 28, lbl, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "effects_mode", fk);
                    }, fk == fxMode);
                })(fxList[fxi][0], fxi, fxList[fxi][1]);
            }
            y += 36;

            addLabel(14, y, 320, 12, true, TownwhisperTheme.GOLD_COLOR, "Тема телефона:");
            y += 18;
            var themes:Array = [
                ["dusk", "Сумерки"],
                ["sunrise", "Рассвет"],
                ["rain", "Дождь"],
                ["paper", "Бумага"],
                ["contrast", "Контраст"]
            ];
            for (var ti:int = 0; ti < themes.length; ti++)
            {
                (function(tk:String, idx:int, lbl:String):void {
                    var trow:int = int(idx / 3);
                    var tcol:int = idx % 3;
                    var tw:int = trow == 0 ? 108 : 164;
                    var tstep:int = trow == 0 ? 114 : 170;
                    addBtn(12 + tcol * tstep, y + trow * 30, tw, 26, lbl, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "phone_theme", tk);
                    }, tk == themeName);
                })(themes[ti][0], ti, themes[ti][1]);
            }
            y += 66;

            addLabel(14, y, 320, 12, true, TownwhisperTheme.GOLD_COLOR, "Положение кнопки HUD:");
            y += 18;
            var positions:Array = [
                ["top_left", "Слева верх"],
                ["mid_left", "Слева центр"],
                ["bottom_left", "Слева низ"],
                ["top_right", "Справа верх"],
                ["hidden", "Скрыть"]
            ];
            for (var p:int = 0; p < positions.length; p++)
            {
                (function(pk:String, idx:int, lbl:String):void {
                    var row:int = int(idx / 2);
                    var col:int = idx % 2;
                    addBtn(12 + col * 170, y + row * 28, 164, 24, lbl, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "hud_position", pk);
                    }, pk == hudPos);
                })(positions[p][0], p, positions[p][1]);
            }
        }

        // ==================== 6. MEMORY V2 (memory_v1) ====================
        private function renderMemory(fields:Array):void
        {
            var simId:String = fields.length > 0 ? String(fields[0]) : "";
            var simName:String = fields.length > 1 && fields[1] ? String(fields[1]) : ("Сим " + simId);
            var filterKind:String = fields.length > 2 && fields[2] ? String(fields[2]) : "all";
            var rawItems:String = fields.length > 3 ? String(fields[3]) : "";
            var state:String = fields.length > 4 ? String(fields[4]) : "ready";
            var statusMsg:String = fields.length > 5 ? String(fields[5]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.memory", "open", simId, filterKind);
            };
            var pal:Object = beginScreen("Память · " + simName);

            var tabs:Array = [["all", "Все"], ["manual", "Ручные"], ["dialogue", "Диалоги"], ["reflection", "Дневник"]];
            var tx:int = 12;
            for (var t:int = 0; t < tabs.length; t++)
            {
                (function(fk:String, bx:int, lbl:String):void {
                    addBtn(bx, 52, 82, 26, lbl, function():void {
                        memoryConfirmId = "";
                        CommunicationManager.PostServerCommand("townwhisper.memory", "open", simId, fk);
                    }, fk == filterKind);
                })(tabs[t][0], tx, tabs[t][1]);
                tx += 86;
            }

            var y:int = 86;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var rows:Array = rawItems ? rawItems.split(";") : [];
            if (state == "empty" || rows.length == 0)
            {
                drawCard(12, y, PHONE_W - 24, 68, pal);
                addLabel(24, y + 16, PHONE_W - 48, 13, false, TownwhisperTheme.MUTED_COLOR,
                         "В выбранном фильтре пока нет воспоминаний V2.");
                return;
            }

            for (var i:int = 0; i < Math.min(4, rows.length); i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length < 4) continue;
                var mid:String = p[0];
                var mkind:String = p[1];
                var pinned:Boolean = p[2] == "1";
                var summary:String = p[3];

                if (memoryConfirmId == mid)
                {
                    (function(targetMid:String):void {
                        TownwhisperComponents.confirmBar(
                            content, 12, y, PHONE_W - 24,
                            "Удалить воспоминание из будущего контекста?",
                            "Удалить",
                            function():void {
                                memoryConfirmId = "";
                                CommunicationManager.PostServerCommand("townwhisper.memory", "delete", simId, targetMid);
                            },
                            function():void {
                                memoryConfirmId = "";
                                renderMemory(fields);
                            }
                        );
                    })(mid);
                    y += 74;
                    continue;
                }

                drawCard(12, y, PHONE_W - 24, 84, pal, pinned ? TownwhisperTheme.GOLD_COLOR : 0);
                addLabel(22, y + 6, 178, 11, true, TownwhisperTheme.GOLD_COLOR,
                         (pinned ? "★ " : "") + mkind);
                (function(targetMid:String, curPin:Boolean, rowY:int):void {
                    addBtn(PHONE_W - 148, rowY + 5, 62, 24, curPin ? "Откр." : "Закр.", function():void {
                        CommunicationManager.PostServerCommand("townwhisper.memory", "pin", simId, targetMid + ":" + (curPin ? "0" : "1"));
                    }, curPin);
                    addBtn(PHONE_W - 80, rowY + 5, 60, 24, "Удал.", function():void {
                        memoryConfirmId = targetMid;
                        renderMemory(fields);
                    });
                })(mid, pinned, y);
                addLabel(22, y + 30, PHONE_W - 44, 12, false, TownwhisperTheme.INK_COLOR, summary);
                y += 90;
            }
        }

        // ==================== 5. CO-OP MULTIPLAYER (coop_v1) ====================
        private function renderCoop(fields:Array):void
        {
            var code:String = fields.length > 0 ? String(fields[0]) : "";
            var roomName:String = fields.length > 1 ? String(fields[1]) : "";
            var playersRaw:String = fields.length > 2 ? String(fields[2]) : "";
            var msgsRaw:String = fields.length > 3 ? String(fields[3]) : "";
            var invitesRaw:String = fields.length > 4 ? String(fields[4]) : "";
            var sharedBranch:Boolean = fields.length > 5 && fields[5] == "1";
            var state:String = fields.length > 6 ? String(fields[6]) : (code ? "active" : "idle");
            var statusMsg:String = fields.length > 7 ? String(fields[7]) : "";
            var selfMemberId:String = fields.length > 8 ? String(fields[8]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.coop", "open");
            };
            var pal:Object = beginScreen(code ? ("Кооп · " + code) : "Кооп · Общий город");

            var y:int = 52;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading") return;

            if (!code)
            {
                drawCard(12, y, PHONE_W - 24, 118, pal);
                addLabel(22, y + 8, PHONE_W - 44, 12, true, TownwhisperTheme.GOLD, "Создать комнату");
                var roomIn:TextField = addInputBox(22, y + 28, PHONE_W - 44, 30, "Название комнаты…", 60);
                addBtn(22, y + 68, PHONE_W - 44, 32, "Создать комнату", function():void {
                    var nm:String = roomIn.text.replace(/^\s+|\s+$/g, "") || "Общий город";
                    CommunicationManager.PostServerCommand("townwhisper.coop", "create", MessengerVisuals.hex(nm));
                }, true);
                y += 128;

                drawCard(12, y, PHONE_W - 24, 112, pal);
                addLabel(22, y + 8, PHONE_W - 44, 12, true, TownwhisperTheme.GOLD, "Войти по коду (TW-XXXX)");
                var codeIn:TextField = addInputBox(22, y + 28, PHONE_W - 146, 30, "TW-XXXX", 12);
                addBtn(PHONE_W - 116, y + 28, 94, 30, "Войти", function():void {
                    var c:String = codeIn.text.replace(/^\s+|\s+$/g, "").toUpperCase();
                    if (c.length < 4) return;
                    CommunicationManager.PostServerCommand("townwhisper.coop", "join", c);
                }, true);
                addLabel(22, y + 66, PHONE_W - 44, 11, false, TownwhisperTheme.MUTED,
                         "Синхронизирует комнату, присутствие, чат и приглашения игроков.");
                return;
            }

            addLabel(14, y, 220, 13, true, TownwhisperTheme.INK, roomName);
            addBtn(PHONE_W - 92, y - 4, 80, 26, "Выйти", function():void {
                CommunicationManager.PostServerCommand("townwhisper.coop", "leave");
            });
            y += 28;

            addBtn(12, y, 224, 26, "Общая ветка: " + (sharedBranch ? "Вкл" : "Выкл"), function():void {
                CommunicationManager.PostServerCommand("townwhisper.coop", "toggle_branch");
            }, sharedBranch);
            addBtn(242, y, 106, 26, "Обновить", function():void {
                CommunicationManager.PostServerCommand("townwhisper.coop", "open");
            });
            y += 32;

            var players:Array = playersRaw ? playersRaw.split(";") : [];
            for (var p:int = 0; p < Math.min(4, players.length); p++)
            {
                var pf:Array = String(players[p]).split("~");
                if (pf.length < 5) continue;
                var pid:String = pf[0];
                var online:Boolean = pf[2] == "1";
                drawCard(12, y, PHONE_W - 24, 32, pal);
                addLabel(22, y + 6, 210, 12, false, online ? TownwhisperTheme.GOLD : TownwhisperTheme.MUTED,
                         (online ? "● " : "○ ") + pf[1] + (pf[3] ? (" · " + pf[3]) : ""));
                if (pid && pid != selfMemberId)
                {
                    (function(targetPid:String, rowY:int):void {
                        addBtn(PHONE_W - 96, rowY + 3, 76, 26, "Позвать", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "invite", targetPid, "visit");
                        });
                    })(pid, y);
                }
                y += 36;
            }

            var invites:Array = invitesRaw ? invitesRaw.split(";") : [];
            for (var invIdx:int = 0; invIdx < Math.min(2, invites.length); invIdx++)
            {
                var inf:Array = String(invites[invIdx]).split("~");
                if (inf.length < 4) continue;
                var iid:String = inf[0];
                if (invIdx == 0)
                {
                    (function(firstIid:String, rowY:int):void {
                        var sheet:InviteSheet = new InviteSheet(
                            PHONE_W - 24,
                            "Приглашение · " + inf[1],
                            String(inf[3] || inf[2]),
                            "Ожидает вашего ответа",
                            function():void {
                                CommunicationManager.PostServerCommand("townwhisper.coop", "respond", firstIid, "accept");
                            },
                            function():void {
                                CommunicationManager.PostServerCommand("townwhisper.coop", "respond", firstIid, "decline");
                            }
                        );
                        sheet.x = 12;
                        sheet.y = rowY;
                        content.addChild(sheet);
                    })(iid, y);
                    y += 134;
                }
                else
                {
                    drawCard(12, y, PHONE_W - 24, 42, pal, TownwhisperTheme.GOLD_COLOR);
                    addLabel(22, y + 6, 178, 11, false, TownwhisperTheme.INK_COLOR, inf[1] + ": " + (inf[3] || inf[2]));
                    (function(targetIid:String, rowY:int):void {
                        addBtn(PHONE_W - 140, rowY + 7, 58, 26, "Да", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "respond", targetIid, "accept");
                        }, true);
                        addBtn(PHONE_W - 78, rowY + 7, 58, 26, "Нет", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "respond", targetIid, "decline");
                        });
                    })(iid, y);
                    y += 46;
                }
            }

            var msgs:Array = msgsRaw ? msgsRaw.split(";") : [];
            for (var m:int = 0; m < Math.min(3, msgs.length); m++)
            {
                var mf:Array = String(msgs[m]).split("~");
                if (mf.length < 3) continue;
                drawCard(12, y, PHONE_W - 24, 34, pal);
                var tag:String = mf[0] == "ooc" ? "[OOC] " : "";
                addLabel(22, y + 7, PHONE_W - 44, 11, false, TownwhisperTheme.INK, tag + mf[1] + ": " + mf[2]);
                y += 38;
            }

            var inputY:int = Math.max(y + 4, PHONE_H - 42);
            var modeLabel:String = coopChatMode == "ooc" ? "OOC" : "IC";
            addBtn(12, inputY, 44, 30, modeLabel, function():void {
                coopChatMode = coopChatMode == "ooc" ? "ic" : "ooc";
                renderCoop(fields);
            });
            var chatIn:TextField = addInputBox(60, inputY, PHONE_W - 160, 30, "Сообщение…", 280);
            addBtn(PHONE_W - 94, inputY, 82, 30, "Отпр.", function():void {
                var txt:String = chatIn.text.replace(/^\s+|\s+$/g, "");
                if (!txt) return;
                CommunicationManager.PostServerCommand("townwhisper.coop", "say", coopChatMode, MessengerVisuals.hex(txt));
            }, true);
        }

        // ==================== HELPERS ====================
        private function drawCard(x:int, y:int, w:int, h:int, pal:Object, borderColor:uint = 0):void
        {
            var c:Sprite = new Sprite();
            c.x = x; c.y = y;
            c.graphics.lineStyle(1, borderColor ? borderColor : pal.edge, borderColor ? 0.8 : 0.35);
            c.graphics.beginFill(pal.surface, 0.94);
            c.graphics.drawRoundRect(0, 0, w, h, 14, 14);
            c.graphics.endFill();
            content.addChild(c);
        }

        private function addLabel(x:int, y:int, w:int, size:int, bold:Boolean, color:uint, text:String):TextField
        {
            var tf:TextField = new TextField();
            tf.x = x; tf.y = y; tf.width = w; tf.height = size + 46;
            tf.wordWrap = true; tf.multiline = true; tf.selectable = false;
            tf.embedFonts = true;
            tf.defaultTextFormat = new TextFormat("$TextFont", size, color, bold);
            tf.text = text;
            content.addChild(tf);
            return tf;
        }

        private function addInputBox(x:int, y:int, w:int, h:int, placeholder:String, maxChars:int, multiline:Boolean = false):TextField
        {
            var pal:Object = TownwhisperTheme.palette;
            var box:Shape = new Shape();
            box.graphics.lineStyle(1, pal.edge, 0.65);
            box.graphics.beginFill(pal.field, 0.96);
            box.graphics.drawRoundRect(x, y, w, h, 10, 10);
            box.graphics.endFill();
            content.addChild(box);

            var tf:TextField = new TextField();
            tf.x = x + 6; tf.y = y + 4; tf.width = w - 12; tf.height = h - 8;
            tf.type = TextFieldType.INPUT;
            tf.multiline = multiline;
            tf.wordWrap = multiline;
            tf.maxChars = maxChars;
            tf.embedFonts = true;
            tf.defaultTextFormat = new TextFormat("$TextFont", 12, TownwhisperTheme.INK_COLOR);
            tf.text = "";
            content.addChild(tf);
            HudConversation.lockExternalInput(tf);
            boundInputs.push(tf);
            if (!activeInput) activeInput = tf;
            else activeSecondInput = tf;
            return tf;
        }

        private function addBtn(x:int, y:int, w:int, h:int, labelText:String, onClick:Function, active:Boolean = false):Sprite
        {
            var pal:Object = TownwhisperTheme.palette;
            var base:uint = active ? pal.accent : pal.surface;
            var b:Sprite = TownwhisperTheme.button(content, x, y, w, h, onClick, active, base);
            var tf:TextField = new TextField();
            tf.x = 4; tf.y = Math.round((h - 17) * 0.5); tf.width = w - 8; tf.height = 20;
            tf.selectable = false;
            tf.embedFonts = true;
            var fmt:TextFormat = new TextFormat("$TextFont", 11, active ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.INK_COLOR, active);
            fmt.align = "center";
            tf.defaultTextFormat = fmt;
            tf.text = labelText;
            b.addChild(tf);
            return b;
        }
    }
}
