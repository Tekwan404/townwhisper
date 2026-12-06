package
{
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.events.TimerEvent;
    import flash.text.TextField;
    import flash.text.TextFormat;
    import flash.utils.Timer;
    import olympus.io.CommunicationManager;

    internal final class PhoneIsland extends Sprite
    {
        private static const PRIORITIES:Object = {
            status: 0,
            feed: 1,
            message: 2,
            error: 3,
            invite: 4
        };

        private var labelField:TextField;
        private var currentKind:String = "status";
        private var currentPriority:int = -1;
        private var pendingCmd:String = "";
        private var pendingArg:String = "";
        private var shrinkTimer:Timer;

        public function PhoneIsland()
        {
            super();
            buttonMode = true;
            mouseChildren = false;
            labelField = MessengerVisuals.label(this, "", 18, 1, 158, 11, TownwhisperTheme.INK);
            var fmt:TextFormat = labelField.defaultTextFormat;
            fmt.align = "center";
            labelField.defaultTextFormat = fmt;
            labelField.setTextFormat(fmt);
            addEventListener(MouseEvent.CLICK, onTap);
            paint("status", "TownWhisper");
        }

        public function notify(kind:String, title:String, cmd:String = "", arg:String = ""):void
        {
            var prio:int = PRIORITIES.hasOwnProperty(kind) ? int(PRIORITIES[kind]) : 1;
            if (prio < currentPriority && currentPriority >= 2) return;
            currentKind = kind;
            currentPriority = prio;
            pendingCmd = cmd;
            pendingArg = arg;
            paint(kind, title);
            if (shrinkTimer) { shrinkTimer.stop(); shrinkTimer.removeEventListener(TimerEvent.TIMER_COMPLETE, onShrink); }
            shrinkTimer = new Timer(6500, 1);
            shrinkTimer.addEventListener(TimerEvent.TIMER_COMPLETE, onShrink);
            shrinkTimer.start();
        }

        private function paint(kind:String, text:String):void
        {
            var pal:Object = TownwhisperTheme.palette;
            var border:uint = kind == "error" ? TownwhisperTheme.ERROR_COLOR :
                (kind == "invite" || kind == "message") ? TownwhisperTheme.GOLD_COLOR : uint(pal.divider);
            var dotColor:uint = kind == "error" ? 0xFF7B7B :
                kind == "invite" ? 0xF3CE92 :
                kind == "message" ? 0x8FE0AE : 0x6AA898;
            graphics.clear();
            graphics.lineStyle(1, border, kind == "status" ? .45 : .82);
            graphics.beginFill(0x0B1113, .96);
            graphics.drawRoundRect(0, 0, 186, 19, 10);
            graphics.endFill();
            graphics.lineStyle();
            graphics.beginFill(dotColor, 1);
            graphics.drawCircle(10, 9.5, 3);
            graphics.endFill();
            labelField.textColor = kind == "error" ? 0xFFA398 :
                (kind == "invite" ? 0xF3CE92 : 0xFBF4E9);
            MessengerVisuals.fit(labelField, text || "TownWhisper");
        }

        private function onShrink(e:TimerEvent):void
        {
            currentPriority = -1;
            pendingCmd = "";
            pendingArg = "";
            paint("status", "TownWhisper");
        }

        private function onTap(e:MouseEvent):void
        {
            if (pendingCmd)
            {
                if (pendingArg) CommunicationManager.PostServerCommand(pendingCmd, pendingArg);
                else CommunicationManager.PostServerCommand(pendingCmd);
            }
            else
            {
                CommunicationManager.PostServerCommand("townwhisper.status");
            }
        }

        public function dispose():void
        {
            if (shrinkTimer)
            {
                shrinkTimer.stop();
                shrinkTimer.removeEventListener(TimerEvent.TIMER_COMPLETE, onShrink);
                shrinkTimer = null;
            }
            removeEventListener(MouseEvent.CLICK, onTap);
        }
    }
}
