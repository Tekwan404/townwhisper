package
{
    import flash.display.Shape;
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.text.TextField;
    import flash.text.TextFieldType;
    import flash.text.TextFormat;
    import olympus.io.CommunicationManager;

    /**
     * Native In-Game Phone Screens (360x568 viewport matching MessengerVisuals):
     * feed_v1, tree_v1, sim_studio_v1, memory_v1, coop_v1, ui_config_v1, island_v1.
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
        private var simFieldDirty:Boolean = false;
        private var uiTabKey:String = "bubbles";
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
            simFieldDirty = false;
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
                simFieldDirty = false;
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
                TownwhisperNavigation.push(kind, "", uiTabKey, 0);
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

        private function defaultBack():void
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

        private function beginScreen(titleText:String, subtitle:String = "", backAction:Function = null,
                                     rightLabel:String = "", onRight:Function = null,
                                     secondRightLabel:String = "", onSecondRight:Function = null):Object
        {
            releaseInputs();
            TownwhisperComponents.clearContainer(content);
            graphics.clear();
            MessengerVisuals.screen(this);
            var pal:Object = TownwhisperTheme.palette;
            TownwhisperComponents.screenHeader(
                content, titleText, backAction != null ? backAction : defaultBack,
                subtitle, rightLabel, onRight, secondRightLabel, onSecondRight
            );
            return pal;
        }

        private function renderStatusBanner(y:int, state:String, msg:String, pal:Object):int
        {
            if (state == "loading")
            {
                TownwhisperComponents.drawLightCard(content, 12, y, PHONE_W - 24, 40, 12, TownwhisperTheme.ACCENT_COLOR);
                MessengerVisuals.fit(MessengerVisuals.label(content, "", 24, y + 11, PHONE_W - 48, 12, TownwhisperTheme.SHELL, false, true),
                                     msg || "Загрузка данных…");
                return y + 48;
            }
            if (state == "error")
            {
                content.graphics.lineStyle(1, TownwhisperTheme.ERROR_ON_LIGHT, .85);
                MessengerVisuals.box(content.graphics, 12, y, PHONE_W - 24, 78, 14, TownwhisperTheme.ERROR_LIGHT_BG);
                content.graphics.lineStyle();
                MessengerVisuals.label(content, msg || "Ошибка связи с сервером.", 24, y + 10, PHONE_W - 48, 12, TownwhisperTheme.ERROR_ON_LIGHT, true, true);
                if (lastRetry != null)
                    TownwhisperComponents.primaryButton(content, 24, y + 42, 118, 28, "Повторить", lastRetry);
                return y + 86;
            }
            if (msg)
            {
                TownwhisperComponents.drawLightCard(content, 12, y, PHONE_W - 24, 32, 11, TownwhisperTheme.ACCENT_COLOR);
                MessengerVisuals.fit(MessengerVisuals.label(content, "", 24, y + 7, PHONE_W - 48, 11, TownwhisperTheme.SHELL, false, true), msg);
                return y + 38;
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

            if (commentsPostId)
            {
                var cPal:Object = beginScreen("Комментарии", "TownFeed", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.feed", "open", String(page));
                });
                renderFeedComments(page, commentsPostId, rawComments, state, statusMsg, cPal);
                return;
            }

            var pal:Object = beginScreen(
                "TownFeed", "Лента города", null,
                "↻", function():void { CommunicationManager.PostServerCommand("townwhisper.feed", "refresh", String(page)); },
                "✦", function():void { CommunicationManager.PostServerCommand("townwhisper.feed", "generate"); }
            );

            var y:int = 60;
            // Inline composer card
            TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 44, 14);
            var postInput:TextField = addInputBox(18, y + 7, PHONE_W - 116, 30, "Что нового у сима?…", 280);
            TownwhisperComponents.primaryButton(content, PHONE_W - 92, y + 7, 74, 30, "Пост", function():void {
                var txt:String = postInput.text.replace(/^\s+|\s+$/g, "");
                if (txt.length < 2) return;
                CommunicationManager.PostServerCommand("townwhisper.feed", "post", MessengerVisuals.hex(txt));
            });
            y += 52;

            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var rows:Array = rawPosts ? rawPosts.split(";") : [];
            if (state == "empty" || rows.length == 0)
            {
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 78, 14);
                MessengerVisuals.label(content, "Лента пока пуста", 24, y + 12, PHONE_W - 48, 14, TownwhisperTheme.INK_COLOR, false, true);
                MessengerVisuals.label(content, "Напишите публикацию выше или нажмите ✦ в шапке для поста от города.",
                                       24, y + 34, PHONE_W - 48, 12, TownwhisperTheme.MUTED_COLOR, true);
                return;
            }

            for (var i:int = 0; i < Math.min(3, rows.length); i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length < 6) continue;
                var pid:String = p[0];
                var author:String = p[1];
                var moodLabel:String = TownwhisperComponents.moodRu(p[2]);
                var likes:String = p[3];
                var commCount:String = p[4];
                var bodyTxt:String = p[5];

                var card:Sprite = new Sprite();
                card.x = 12; card.y = y;
                content.addChild(card);

                var initial:String = author ? author.substr(0, 1).toUpperCase() : "S";
                var initTf:TextField = MessengerVisuals.label(card, initial, 12, 14, 28, 13, 0xFFFFFF, false, true);
                initTf.defaultTextFormat.align = "center";
                initTf.setTextFormat(initTf.defaultTextFormat);

                MessengerVisuals.fit(MessengerVisuals.label(card, "", 48, 9, 174, 13, TownwhisperTheme.CARD_LIGHT_INK, false, true), author);
                TownwhisperComponents.statusPill(card, 232, 10, 92, 20, moodLabel, 0xEAE4D8, TownwhisperTheme.SHELL);

                var bodyField:TextField = MessengerVisuals.label(card, bodyTxt, 12, 44, PHONE_W - 48, 12, TownwhisperTheme.CARD_LIGHT_INK, true);
                var bodyH:Number = Math.min(64, Math.max(22, bodyField.height));
                bodyField.autoSize = "none";
                bodyField.height = bodyH;

                var footerY:Number = 48 + bodyH;
                var cardH:Number = footerY + 36;
                TownwhisperComponents.drawLightCard(card, 0, 0, PHONE_W - 24, cardH, 14);
                MessengerVisuals.box(card.graphics, 12, 10, 28, 28, 14, TownwhisperTheme.SHELL);
                card.graphics.lineStyle(1, 0xDCD5C7, .85);
                card.graphics.moveTo(12, footerY);
                card.graphics.lineTo(PHONE_W - 36, footerY);
                card.graphics.lineStyle();

                (function(targetPid:String, lk:String, cc:String, fy:Number, ownerCard:Sprite):void {
                    TownwhisperComponents.lightGhostButton(ownerCard, 12, fy + 5, 76, 26, "♥  " + lk, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "like", targetPid);
                    });
                    TownwhisperComponents.lightGhostButton(ownerCard, 94, fy + 5, 118, 26, "Комм · " + cc, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.feed", "comments", targetPid);
                    });
                })(pid, likes, commCount, footerY, card);

                y += cardH + 8;
                if (y > 490) break;
            }

            if (page > 0)
                TownwhisperComponents.ghostButton(content, 12, PHONE_H - 38, 90, 28, "‹ Назад", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.feed", "page", String(page - 1));
                });
            if (hasNext)
                TownwhisperComponents.ghostButton(content, PHONE_W - 102, PHONE_H - 38, 90, 28, "Дальше ›", function():void {
                    CommunicationManager.PostServerCommand("townwhisper.feed", "page", String(page + 1));
                });
        }

        private function renderFeedComments(page:int, postId:String, rawComments:String, state:String, statusMsg:String, pal:Object):void
        {
            var y:int = 60;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var items:Array = rawComments ? rawComments.split(";") : [];
            if (items.length == 0)
            {
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 58, 14);
                MessengerVisuals.label(content, "Комментариев пока нет. Напишите первым.", 24, y + 18, PHONE_W - 48, 12, TownwhisperTheme.MUTED_COLOR);
            }
            else
            {
                for (var i:int = 0; i < Math.min(5, items.length); i++)
                {
                    var c:Array = String(items[i]).split("~");
                    if (c.length < 2) continue;
                    TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 68, 13);
                    MessengerVisuals.fit(MessengerVisuals.label(content, "", 24, y + 8, PHONE_W - 48, 12, TownwhisperTheme.GOLD_COLOR, false, true), c[0]);
                    MessengerVisuals.label(content, c[1], 24, y + 26, PHONE_W - 48, 12, TownwhisperTheme.INK_COLOR, true);
                    y += 74;
                }
            }

            // Bottom pinned comment composer
            MessengerVisuals.divider(content, PHONE_H - 54, 12, PHONE_W - 12);
            var cInput:TextField = addInputBox(12, PHONE_H - 44, PHONE_W - 114, 34, "Комментарий…", 240);
            TownwhisperComponents.primaryButton(content, PHONE_W - 96, PHONE_H - 44, 84, 34, "Отпр.", function():void {
                var txt:String = cInput.text.replace(/^\s+|\s+$/g, "");
                if (!txt) return;
                CommunicationManager.PostServerCommand("townwhisper.feed", "comment", postId, MessengerVisuals.hex(txt));
            });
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
            var pal:Object = beginScreen("Связи", actorName);

            TownwhisperComponents.segmentedBar(content, 12, 60, PHONE_W - 24, 32, [
                ["all", "Все"],
                ["friendship", "Дружба"],
                ["romance", "Роман"],
                ["rivalry", "Вражда"],
                ["gossip", "Слухи"]
            ], filterMode, function(k:String):void {
                CommunicationManager.PostServerCommand("townwhisper.tree", k);
            });

            var y:int = 100;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            if (filterMode == "gossip")
            {
                var gRows:Array = rawGossip ? rawGossip.split(";") : [];
                if (state == "empty" || gRows.length == 0)
                {
                    TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 68, 14);
                    MessengerVisuals.label(content, "Активных слухов пока нет.", 24, y + 22, PHONE_W - 48, 13, TownwhisperTheme.MUTED_COLOR);
                    return;
                }
                for (var g:int = 0; g < Math.min(5, gRows.length); g++)
                {
                    var parts:Array = String(gRows[g]).split("~");
                    if (parts.length < 2) continue;
                    var delivered:Boolean = parts[0] == "1";
                    var gc:Sprite = new Sprite();
                    gc.x = 12; gc.y = y;
                    content.addChild(gc);
                    TownwhisperComponents.drawCard(gc, 0, 0, PHONE_W - 24, 78, 14, delivered ? TownwhisperTheme.ACCENT_COLOR : TownwhisperTheme.GOLD_COLOR);
                    MessengerVisuals.box(gc.graphics, 0, 10, 4, 58, 2, delivered ? 0x8FE0AE : TownwhisperTheme.GOLD_COLOR);
                    TownwhisperComponents.statusPill(gc, 14, 8, 124, 20,
                        delivered ? "Разнеслось" : "В пути", uint(pal.field), delivered ? 0x8FE0AE : TownwhisperTheme.GOLD_COLOR);
                    MessengerVisuals.label(gc, parts[1], 14, 32, PHONE_W - 52, 12, TownwhisperTheme.INK_COLOR, true);
                    y += 84;
                }
                return;
            }

            var nodes:Array = rawNodes ? rawNodes.split(";") : [];
            if (state == "empty" || nodes.length == 0)
            {
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 68, 14);
                MessengerVisuals.label(content, "В этой категории пока нет знакомых симов.", 24, y + 22, PHONE_W - 48, 13, TownwhisperTheme.MUTED_COLOR);
                return;
            }

            for (var i:int = 0; i < Math.min(7, nodes.length); i++)
            {
                var p:Array = String(nodes[i]).split("~");
                if (p.length < 5) continue;
                var sid:String = p[0];
                var sname:String = p[1];
                var fr:Number = Number(p[2]);
                var ro:Number = Number(p[3]);
                var moodRuTxt:String = TownwhisperComponents.moodRu(p[4]);
                (function(targetSid:String, nm:String, frVal:Number, roVal:Number, mTxt:String, rowY:int):void {
                    var row:Sprite = TownwhisperTheme.button(content, 12, rowY, PHONE_W - 24, 58, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.tree", "open_sim", targetSid);
                    }, false, TownwhisperTheme.CARD_LIGHT, 14);
                    MessengerVisuals.portrait(row, targetSid, 9, 9, 40);
                    MessengerVisuals.fit(MessengerVisuals.label(row, "", 58, 7, 178, 14, TownwhisperTheme.CARD_LIGHT_INK, false, true), nm);
                    TownwhisperComponents.statusPill(row, 236, 7, 74, 18, mTxt, 0xEAE4D8, TownwhisperTheme.SHELL);
                    MessengerVisuals.label(row, "›", 314, 18, 16, 18, TownwhisperTheme.SHELL);
                    drawMiniMeter(row, 58, 34, "Др", frVal, 0x2D9E78);
                    drawMiniMeter(row, 186, 34, "Рм", roVal, 0xD15685);
                })(sid, sname, fr, ro, moodRuTxt, y);
                y += 64;
            }
        }

        private function drawMiniMeter(owner:Sprite, x:Number, y:Number, tag:String, value:Number, tint:uint):void
        {
            MessengerVisuals.label(owner, tag, x, y - 3, 24, 10, TownwhisperTheme.CARD_LIGHT_MUTED);
            var track:Shape = new Shape();
            MessengerVisuals.box(track.graphics, x + 22, y + 2, 64, 5, 3, 0xDDD6C8);
            var pct:Number = Math.min(1, Math.abs(value) / 100);
            if (pct > 0)
                MessengerVisuals.box(track.graphics, x + 22, y + 2, Math.max(4, pct * 64), 5, 3, value < 0 ? TownwhisperTheme.ERROR_ON_LIGHT : tint);
            owner.addChild(track);
            MessengerVisuals.label(owner, (value > 0 ? "+" : "") + String(Math.round(value)), x + 90, y - 3, 30, 10, TownwhisperTheme.CARD_LIGHT_INK);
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
            var pal:Object = beginScreen(
                simName, "Профиль сима",
                backTo == "tree" ? function():void { CommunicationManager.PostServerCommand("townwhisper.tree", "all"); } : null,
                "Сменить", function():void { CommunicationManager.PostServerCommand("townwhisper.sim_profile", "pick"); }
            );

            // Compact Dossier Hero Strip
            TownwhisperComponents.drawCard(content, 12, 58, PHONE_W - 24, 50, 14);
            MessengerVisuals.portrait(content, simId, 20, 64, 38);
            var presetNames:Object = {balanced:"Быт", drama:"Драма", romance:"Роман", cynic:"Циник", introvert:"Тихий"};
            var pLabel:String = presetNames.hasOwnProperty(preset) ? String(presetNames[preset]) : preset;
            MessengerVisuals.fit(MessengerVisuals.label(content, "", 66, 65, 170, 13, TownwhisperTheme.INK_COLOR, false, true), simName);
            MessengerVisuals.label(content, "Стиль: " + pLabel, 66, 84, 170, 11, TownwhisperTheme.GOLD_COLOR);
            TownwhisperComponents.ghostButton(content, PHONE_W - 106, 69, 86, 28, "Память ›", function():void {
                CommunicationManager.PostServerCommand("townwhisper.memory", "open", simId);
            });

            TownwhisperComponents.segmentedBar(content, 12, 114, PHONE_W - 24, 30, [
                ["sliders", "Характер"],
                ["text", "Анкета"]
            ], simTab, function(k:String):void {
                simTab = k;
                renderSimStudio(fields);
            });

            var y:int = 152;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            if (simTab == "sliders")
            {
                TownwhisperComponents.segmentedBar(content, 12, y, PHONE_W - 24, 30, [
                    ["balanced", "Быт"],
                    ["drama", "Драма"],
                    ["romance", "Роман"],
                    ["cynic", "Циник"],
                    ["introvert", "Тихий"]
                ], preset, function(pk:String):void {
                    CommunicationManager.PostServerCommand("townwhisper.sim_profile", "preset", simId, pk);
                });
                y += 40;

                var sliderDefs:Array = [
                    ["warmth", "Теплота"],
                    ["drama", "Драматизм"],
                    ["verbosity", "Многословность"],
                    ["flirt_openness", "Открытость флирту"],
                    ["autonomy_drive", "Инициативность"]
                ];
                TownwhisperComponents.drawLightCard(content, 12, y, PHONE_W - 24, sliderDefs.length * 52 + 12, 14);
                var sy:int = y + 8;
                for (var s:int = 0; s < sliderDefs.length; s++)
                {
                    var sKey:String = sliderDefs[s][0];
                    var sVal:int = int(sliders[sKey]);
                    (function(k:String, lbl:String, cur:int, rowY:int):void {
                        TownwhisperComponents.rangeSlider(content, 24, rowY, PHONE_W - 48, lbl, cur, 0, 100, 5, "", function(nxt:int):void {
                            CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set", simId, k, String(nxt));
                        }, true);
                    })(sKey, sliderDefs[s][1], sVal, sy);
                    sy += 52;
                }
                return;
            }

            // Text Dossier tab
            TownwhisperComponents.segmentedBar(content, 12, y, PHONE_W - 24, 30, [
                ["background", "История"],
                ["habits", "Привычки"],
                ["goals", "Цели"],
                ["behavior_rules", "Правила"],
                ["clothing", "Одежда"]
            ], simTextFieldKey, function(fk:String):void {
                simTextFieldKey = fk;
                simFieldDirty = false;
                renderSimStudio(fields);
            });
            y += 38;

            var curText:String = textValues[simTextFieldKey] || "";
            var dirtyLabel:TextField = MessengerVisuals.label(content, simFieldDirty ? "Есть несохранённые изменения" : "Поле сохранено",
                14, y, PHONE_W - 28, 11, simFieldDirty ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.MUTED_COLOR);
            y += 18;

            var editorInput:TextField = addInputBox(12, y, PHONE_W - 24, 176, "Введите описание…", 360, true);
            editorInput.text = curText;
            editorInput.addEventListener(Event.CHANGE, function(e:Event):void {
                simFieldDirty = (editorInput.text != curText);
                dirtyLabel.text = simFieldDirty ? "Есть несохранённые изменения" : "Поле сохранено";
                dirtyLabel.textColor = simFieldDirty ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.MUTED_COLOR;
            });
            y += 186;

            TownwhisperComponents.primaryButton(content, 12, y, 226, 34, "Сохранить поле", function():void {
                var val:String = editorInput.text.replace(/^\s+|\s+$/g, "");
                simFieldDirty = false;
                CommunicationManager.PostServerCommand("townwhisper.sim_profile", "set_hex", simId, simTextFieldKey,
                                                       "h:" + MessengerVisuals.hex(val));
            });
            TownwhisperComponents.ghostButton(content, 246, y, 102, 34, "Сбросить", function():void {
                editorInput.text = curText;
                simFieldDirty = false;
                dirtyLabel.text = "Поле сохранено";
                dirtyLabel.textColor = TownwhisperTheme.MUTED_COLOR;
            });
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
            var hudPos:String = fields.length > 6 ? String(fields[6]) : "bottom_right";
            var fxMode:String = fields.length > 7 ? String(fields[7]) : "full";
            var showThoughts:Boolean = fields.length > 8 ? (fields[8] == "1") : true;
            var state:String = fields.length > 9 ? String(fields[9]) : "ready";
            var statusMsg:String = fields.length > 10 ? String(fields[10]) : "";

            lastRetry = function():void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "open");
            };
            var pal:Object = beginScreen("Таймеры и вид", statusMsg || "Применяется сразу");

            TownwhisperComponents.segmentedBar(content, 12, 60, PHONE_W - 24, 30, [
                ["bubbles", "Облачка"],
                ["theme", "Тема"],
                ["hud", "HUD"]
            ], uiTabKey, function(k:String):void {
                uiTabKey = k;
                renderUiConfig(fields);
            });

            var y:int = 98;
            if (state == "loading" || state == "error")
                y = renderStatusBanner(y, state, statusMsg, pal);

            if (uiTabKey == "bubbles")
            {
                MessengerVisuals.label(content, "Размер диалогов", 14, y, 200, 11, TownwhisperTheme.MUTED_COLOR);
                y += 18;
                TownwhisperComponents.segmentedBar(content, 12, y, PHONE_W - 24, 30, [
                    ["compact", "Комп."],
                    ["standard", "Станд."],
                    ["wide", "Широк."],
                    ["large", "Крупн."]
                ], size, function(sk:String):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "dialogue_size", sk);
                });
                y += 40;

                MessengerVisuals.label(content, "Таймер облачков", 14, y, 200, 11, TownwhisperTheme.MUTED_COLOR);
                y += 18;
                TownwhisperComponents.segmentedBar(content, 12, y, PHONE_W - 24, 30, [
                    ["auto", "Авто"],
                    ["fixed", "Фикс · " + durSec + "с"],
                    ["manual", "Вручную"]
                ], durMode, function(mk:String):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_duration_mode", mk);
                });
                y += 42;

                TownwhisperComponents.drawLightCard(content, 12, y, PHONE_W - 24, 168, 14);
                TownwhisperComponents.rangeSlider(content, 24, y + 10, PHONE_W - 48, "Длительность (фикс)", durSec, 3, 30, 1, "с", function(v:int):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_duration_sec", String(v));
                }, true);
                TownwhisperComponents.rangeSlider(content, 24, y + 62, PHONE_W - 48, "Масштаб шрифта", fontScale, 85, 130, 5, "%", function(v:int):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "font_scale", String(v));
                }, true);
                TownwhisperComponents.rangeSlider(content, 24, y + 114, PHONE_W - 48, "Непрозрачность", opacity, 70, 100, 2, "%", function(v:int):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "bubble_opacity", String(v));
                }, true);
                y += 178;

                TownwhisperComponents.drawLightCard(content, 12, y, PHONE_W - 24, 48, 14);
                MessengerVisuals.label(content, "Внутренние мысли симов", 24, y + 14, 240, 13, TownwhisperTheme.CARD_LIGHT_INK, false, true);
                TownwhisperComponents.toggleSwitch(content, PHONE_W - 68, y + 12, showThoughts, function(on:Boolean):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "show_thoughts", on ? "1" : "0");
                });
                return;
            }

            if (uiTabKey == "theme")
            {
                MessengerVisuals.label(content, "Оформление телефона (5 тем)", 14, y, 280, 12, TownwhisperTheme.MUTED_COLOR);
                y += 22;
                var themes:Array = [
                    ["dusk", "Сумерки"],
                    ["sunrise", "Рассвет"],
                    ["rain", "Дождь"],
                    ["paper", "Бумага"],
                    ["contrast", "Контраст"]
                ];
                for (var ti:int = 0; ti < themes.length; ti++)
                {
                    var rowIdx:int = int(ti / 2);
                    var colIdx:int = ti % 2;
                    var swW:int = ti == 4 ? PHONE_W - 24 : 164;
                    TownwhisperComponents.swatchCard(
                        content, 12 + colIdx * 172, y + rowIdx * 58, swW, 50,
                        themes[ti][0], themes[ti][1], themes[ti][0] == themeName,
                        function(tk:String):void {
                            CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "phone_theme", tk);
                        }
                    );
                }
                y += 184;

                MessengerVisuals.label(content, "Эффекты эмоций", 14, y, 240, 12, TownwhisperTheme.MUTED_COLOR);
                y += 20;
                TownwhisperComponents.segmentedBar(content, 12, y, PHONE_W - 24, 32, [
                    ["full", "Полные"],
                    ["subtle", "Мягкие"],
                    ["off", "Выкл"]
                ], fxMode, function(fk:String):void {
                    CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "effects_mode", fk);
                });
                y += 44;

                // Mini live bubble preview
                var sampleColors:Array = TownwhisperTheme.speechPalette(TownwhisperTheme.bubbleStyle, "joy", false);
                var prev:Sprite = new Sprite();
                prev.x = 12; prev.y = y;
                prev.alpha = opacity / 100;
                content.addChild(prev);
                prev.graphics.lineStyle(1.5, sampleColors[3], .85);
                MessengerVisuals.box(prev.graphics, 0, 0, PHONE_W - 24, 54, 16, sampleColors[1]);
                prev.graphics.lineStyle();
                MessengerVisuals.box(prev.graphics, 12, 8, 92, 16, 8, sampleColors[0]);
                MessengerVisuals.label(prev, "Предпросмотр", 18, 9, 82, 10, 0xFFFFFF, false, true);
                MessengerVisuals.label(prev, "Встретимся вечером у парка?", 14, 29, PHONE_W - 52, 13, sampleColors[2]);
                return;
            }

            // HUD tab: visual 16:9 viewport position diagram
            MessengerVisuals.label(content, "Положение кнопки TownWhisper на экране", 14, y, 320, 12, TownwhisperTheme.MUTED_COLOR);
            y += 22;
            TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 176, 16);
            var screenFrame:Shape = new Shape();
            screenFrame.graphics.lineStyle(1, TownwhisperTheme.DIVIDER_COLOR, .5);
            MessengerVisuals.box(screenFrame.graphics, 24, y + 12, PHONE_W - 48, 152, 10, TownwhisperTheme.FIELD);
            content.addChild(screenFrame);
            MessengerVisuals.label(content, "Экран игры", 136, y + 78, 96, 11, TownwhisperTheme.MUTED_COLOR);

            var anchors:Array = [
                ["top_left", "Слева верх", 32, y + 20],
                ["mid_left", "Слева центр", 32, y + 74],
                ["bottom_left", "Слева низ", 32, y + 128],
                ["top_right", "Справа верх", PHONE_W - 144, y + 20],
                ["bottom_right", "Справа низ", PHONE_W - 144, y + 128]
            ];
            for (var a:int = 0; a < anchors.length; a++)
            {
                (function(ak:String, albl:String, ax:int, ay:int):void {
                    TownwhisperComponents.ghostButton(content, ax, ay, 112, 26, albl, function():void {
                        CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "hud_position", ak);
                    }, ak == hudPos);
                })(anchors[a][0], anchors[a][1], anchors[a][2], anchors[a][3]);
            }
            y += 188;

            TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 54, 14);
            MessengerVisuals.label(content, "Скрыть кнопку HUD", 24, y + 10, 224, 13, TownwhisperTheme.INK_COLOR, false, true);
            MessengerVisuals.label(content, "Меню доступно по Ctrl+Shift+T", 24, y + 29, 232, 11, TownwhisperTheme.MUTED_COLOR);
            TownwhisperComponents.toggleSwitch(content, PHONE_W - 68, y + 15, hudPos == "hidden", function(hideNow:Boolean):void {
                CommunicationManager.PostServerCommand("townwhisper.ui_config", "set", "hud_position", hideNow ? "hidden" : "bottom_right");
            });
        }

        // ==================== 5. MEMORY V2 (memory_v1) ====================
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
            var pal:Object = beginScreen("Память", simName);

            TownwhisperComponents.segmentedBar(content, 12, 60, PHONE_W - 24, 30, [
                ["all", "Все"],
                ["manual", "Заметки"],
                ["dialogue", "Диалоги"],
                ["reflection", "Дневник"]
            ], filterKind, function(fk:String):void {
                memoryConfirmId = "";
                CommunicationManager.PostServerCommand("townwhisper.memory", "open", simId, fk);
            });

            var y:int = 98;
            // Inline add-memory bar (100% in-game without browser)
            TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 42, 13);
            var memIn:TextField = addInputBox(18, y + 6, PHONE_W - 82, 30, "Добавить заметку…", 220);
            TownwhisperComponents.primaryButton(content, PHONE_W - 58, y + 6, 40, 30, "+", function():void {
                var txt:String = memIn.text.replace(/^\s+|\s+$/g, "");
                if (txt.length < 2) return;
                CommunicationManager.PostServerCommand("townwhisper.memory", "add", simId, MessengerVisuals.hex(txt));
            });
            y += 50;

            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading" || state == "error") return;

            var rows:Array = rawItems ? rawItems.split(";") : [];
            if (state == "empty" || rows.length == 0)
            {
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 72, 14);
                MessengerVisuals.label(content, "Записей пока нет", 24, y + 14, PHONE_W - 48, 14, TownwhisperTheme.INK_COLOR, false, true);
                MessengerVisuals.label(content, "Добавьте заметку выше или пообщайтесь с симом.", 24, y + 36, PHONE_W - 48, 12, TownwhisperTheme.MUTED_COLOR);
                return;
            }

            var shownCount:int = Math.min(3, rows.length);
            if (shownCount > 1)
                MessengerVisuals.box(content.graphics, 21, y + 18, 2, (shownCount - 1) * 96, 1, TownwhisperTheme.DIVIDER_COLOR, .65);

            for (var i:int = 0; i < shownCount; i++)
            {
                var p:Array = String(rows[i]).split("~");
                if (p.length < 4) continue;
                var mid:String = p[0];
                var mkind:String = TownwhisperComponents.memoryKindRu(p[1]);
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
                    y += 76;
                    continue;
                }

                // Timeline node dot
                MessengerVisuals.box(content.graphics, 17, y + 14, 10, 10, 10, pinned ? TownwhisperTheme.GOLD_COLOR : TownwhisperTheme.ACCENT_COLOR);

                TownwhisperComponents.drawLightCard(content, 36, y, PHONE_W - 48, 88, 14, pinned ? TownwhisperTheme.GOLD_COLOR : 0);
                TownwhisperComponents.statusPill(content, 46, y + 8, 92, 20,
                    (pinned ? "★ " : "") + mkind, 0xEAE4D8, pinned ? 0x9A661A : TownwhisperTheme.SHELL);

                (function(targetMid:String, curPin:Boolean, rowY:int):void {
                    TownwhisperComponents.lightGhostButton(content, PHONE_W - 82, rowY + 6, 26, 26, curPin ? "★" : "☆", function():void {
                        CommunicationManager.PostServerCommand("townwhisper.memory", "pin", simId, targetMid + ":" + (curPin ? "0" : "1"));
                    }, curPin);
                    TownwhisperComponents.lightGhostButton(content, PHONE_W - 50, rowY + 6, 26, 26, "×", function():void {
                        memoryConfirmId = targetMid;
                        renderMemory(fields);
                    }, false);
                })(mid, pinned, y);

                var sumField:TextField = MessengerVisuals.label(content, summary, 46, y + 34, PHONE_W - 68, 12, TownwhisperTheme.CARD_LIGHT_INK, true);
                sumField.autoSize = "none";
                sumField.height = 46;
                y += 96;
            }
        }

        // ==================== 6. CO-OP MULTIPLAYER (coop_v1) ====================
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
            var pal:Object = beginScreen(
                code ? ("Комната " + code) : "Совместная игра",
                code ? roomName : "Общий город",
                null,
                code ? "Выйти" : "",
                code ? function():void { CommunicationManager.PostServerCommand("townwhisper.coop", "leave"); } : null,
                code ? "↻" : "",
                code ? function():void { CommunicationManager.PostServerCommand("townwhisper.coop", "open"); } : null
            );

            var y:int = 60;
            y = renderStatusBanner(y, state, statusMsg, pal);
            if (state == "loading") return;

            if (!code)
            {
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 124, 16, TownwhisperTheme.GOLD_COLOR);
                MessengerVisuals.label(content, "Создать комнату", 24, y + 12, PHONE_W - 48, 14, TownwhisperTheme.INK_COLOR, false, true);
                var roomIn:TextField = addInputBox(24, y + 36, PHONE_W - 48, 32, "Название комнаты…", 60);
                TownwhisperComponents.primaryButton(content, 24, y + 78, PHONE_W - 48, 34, "Создать комнату", function():void {
                    var nm:String = roomIn.text.replace(/^\s+|\s+$/g, "") || "Общий город";
                    CommunicationManager.PostServerCommand("townwhisper.coop", "create", MessengerVisuals.hex(nm));
                });
                y += 136;

                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 118, 16);
                MessengerVisuals.label(content, "Войти по коду", 24, y + 12, PHONE_W - 48, 14, TownwhisperTheme.INK_COLOR, false, true);
                var codeIn:TextField = addInputBox(24, y + 36, PHONE_W - 142, 32, "TW-XXXX", 12);
                TownwhisperComponents.primaryButton(content, PHONE_W - 110, y + 36, 86, 32, "Войти", function():void {
                    var c:String = codeIn.text.replace(/^\s+|\s+$/g, "").toUpperCase();
                    if (c.length < 4) return;
                    CommunicationManager.PostServerCommand("townwhisper.coop", "join", c);
                });
                MessengerVisuals.label(content, "Синхронизирует участников, присутствие, чат и приглашения.",
                                       24, y + 78, PHONE_W - 48, 11, TownwhisperTheme.MUTED_COLOR, true);
                return;
            }

            // Shared branch toggle row
            TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 42, 13);
            MessengerVisuals.label(content, "Общая ветка сохранения", 24, y + 12, 232, 12, TownwhisperTheme.INK_COLOR);
            TownwhisperComponents.toggleSwitch(content, PHONE_W - 68, y + 9, sharedBranch, function(on:Boolean):void {
                CommunicationManager.PostServerCommand("townwhisper.coop", "toggle_branch");
            });
            y += 50;

            var players:Array = playersRaw ? playersRaw.split(";") : [];
            for (var p:int = 0; p < Math.min(4, players.length); p++)
            {
                var pf:Array = String(players[p]).split("~");
                if (pf.length < 5) continue;
                var pid:String = pf[0];
                var online:Boolean = pf[2] == "1";
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 36, 12);
                MessengerVisuals.box(content.graphics, 22, y + 14, 8, 8, 8, online ? 0x8FE0AE : TownwhisperTheme.MUTED_COLOR);
                MessengerVisuals.fit(MessengerVisuals.label(content, "", 36, y + 9, 206, 12,
                    online ? TownwhisperTheme.INK_COLOR : TownwhisperTheme.MUTED_COLOR),
                    pf[1] + (pf[3] ? (" · " + pf[3]) : ""));
                if (pid && pid != selfMemberId)
                {
                    (function(targetPid:String, rowY:int):void {
                        TownwhisperComponents.ghostButton(content, PHONE_W - 92, rowY + 5, 72, 26, "Позвать", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "invite", targetPid, "visit");
                        });
                    })(pid, y);
                }
                y += 42;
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
                    TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 42, 12, TownwhisperTheme.GOLD_COLOR);
                    MessengerVisuals.fit(MessengerVisuals.label(content, "", 22, y + 11, 178, 11, TownwhisperTheme.INK_COLOR),
                        inf[1] + ": " + (inf[3] || inf[2]));
                    (function(targetIid:String, rowY:int):void {
                        TownwhisperComponents.primaryButton(content, PHONE_W - 134, rowY + 7, 54, 26, "Да", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "respond", targetIid, "accept");
                        });
                        TownwhisperComponents.ghostButton(content, PHONE_W - 74, rowY + 7, 54, 26, "Нет", function():void {
                            CommunicationManager.PostServerCommand("townwhisper.coop", "respond", targetIid, "decline");
                        });
                    })(iid, y);
                    y += 46;
                }
            }

            var msgs:Array = msgsRaw ? msgsRaw.split(";") : [];
            for (var m:int = 0; m < Math.min(3, msgs.length); m++)
            {
                if (y > PHONE_H - 94) break;
                var mf:Array = String(msgs[m]).split("~");
                if (mf.length < 3) continue;
                var isOoc:Boolean = mf[0] == "ooc";
                TownwhisperComponents.drawCard(content, 12, y, PHONE_W - 24, 34, 11, 0, isOoc ? .62 : .92);
                MessengerVisuals.fit(MessengerVisuals.label(content, "", 22, y + 8, PHONE_W - 44, 11,
                    isOoc ? TownwhisperTheme.MUTED_COLOR : TownwhisperTheme.INK_COLOR),
                    (isOoc ? "[OOC] " : "") + mf[1] + ": " + mf[2]);
                y += 38;
            }

            var inputY:int = PHONE_H - 44;
            MessengerVisuals.divider(content, inputY - 8, 12, PHONE_W - 12);
            TownwhisperComponents.ghostButton(content, 12, inputY, 44, 32, coopChatMode == "ooc" ? "OOC" : "IC", function():void {
                coopChatMode = coopChatMode == "ooc" ? "ic" : "ooc";
                renderCoop(fields);
            }, coopChatMode == "ooc");
            var chatIn:TextField = addInputBox(62, inputY, PHONE_W - 154, 32, "Сообщение…", 280);
            TownwhisperComponents.primaryButton(content, PHONE_W - 86, inputY, 74, 32, "Отпр.", function():void {
                var txt:String = chatIn.text.replace(/^\s+|\s+$/g, "");
                if (!txt) return;
                CommunicationManager.PostServerCommand("townwhisper.coop", "say", coopChatMode, MessengerVisuals.hex(txt));
            });
        }

        // ==================== INPUT HELPER ====================
        private function addInputBox(x:int, y:int, w:int, h:int, placeholder:String, maxChars:int, multiline:Boolean = false):TextField
        {
            var box:Shape = new Shape();
            box.graphics.lineStyle(1, 0xDCD5C7, .9);
            box.graphics.beginFill(TownwhisperTheme.CARD_LIGHT, 1);
            box.graphics.drawRoundRect(x, y, w, h, 10, 10);
            box.graphics.endFill();
            content.addChild(box);

            var tf:TextField = new TextField();
            tf.x = x + 8; tf.y = y + 5; tf.width = w - 16; tf.height = h - 10;
            tf.type = TextFieldType.INPUT;
            tf.multiline = multiline;
            tf.wordWrap = multiline;
            tf.maxChars = maxChars;
            tf.embedFonts = true;
            tf.defaultTextFormat = new TextFormat("$TextFont", 12, TownwhisperTheme.CARD_LIGHT_INK);
            tf.text = "";
            content.addChild(tf);

            if (placeholder && !multiline)
            {
                var ph:TextField = MessengerVisuals.label(content, placeholder, x + 8, y + 6, w - 16, 12, TownwhisperTheme.CARD_LIGHT_MUTED);
                tf.addEventListener(Event.CHANGE, function(e:Event):void { ph.visible = !tf.text; });
            }

            HudConversation.lockExternalInput(tf);
            boundInputs.push(tf);
            if (!activeInput) activeInput = tf;
            else activeSecondInput = tf;
            return tf;
        }
    }
}
