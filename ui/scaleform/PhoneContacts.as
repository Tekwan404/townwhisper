package
{
    import flash.display.Graphics;
    import flash.display.Sprite;
    import olympus.io.CommunicationManager;

    internal final class PhoneContacts extends Sprite
    {
        public static const WIDTH:int = 360;
        public static const HEIGHT:int = 508;
        private static const INK:uint = TownwhisperTheme.INK;
        private static const MUTED:uint = TownwhisperTheme.MUTED;
        private static const GOLD:uint = TownwhisperTheme.GOLD;
        private static const ACTIONS:Array = [["message", "СМС"], ["visit", "В гости"], ["date", "Свидание"]];
        private static var selectedSession:String;
        private static var selectedAction:String = "message";
        private var actionBar:Sprite;
        private var inbox:Boolean;

        public function PhoneContacts(data:Object, close:Function)
        {
            inbox = data.inbox;
            TownwhisperTheme.panel(this, WIDTH, HEIGHT);
            if (selectedSession != data.session)
            {
                selectedSession = data.session;
                selectedAction = "message";
            }

            capsule(graphics, 148, 14, 64, 5, TownwhisperTheme.EDGE);
            SpeechLettering.draw(graphics, "TOWNWHISPER", 25, 38, 1.55, GOLD);
            SpeechLettering.draw(graphics, inbox ? "Сообщения" : "Контакты", 24, 63, 2.95, INK);
            var exit:Sprite = button(307, 45, 28, 29, close);
            SpeechLettering.draw(detail(exit).graphics, "X", 10, 9, 1.55, INK);

            actionBar = new Sprite();
            addChild(actionBar);
            if (!inbox) drawActions();
            if (!data.contacts.length)
                SpeechLettering.draw(graphics, inbox ? "Диалогов пока нет" : "Здесь появятся знакомые", 25, 166, 1.65, MUTED);
            for (var index:int = 0; index < data.contacts.length; index++)
                addContact(data.contacts[index], 146 + index * 47, data.session);

            if (data.page > 0) addPager(24, "<", data.session, -1);
            if (data.page + 1 < data.pages) addPager(302, ">", data.session, 1);
            var pageLabel:String = (data.page + 1) + " / " + data.pages;
            SpeechLettering.draw(graphics, pageLabel, 180 - pageLabel.length * 5, 454, 1.65, MUTED);
            capsule(graphics, 128, 486, 104, 3, TownwhisperTheme.EDGE);
        }

        private function drawActions():void
        {
            if (actionBar.numChildren) actionBar.removeChildren();
            for (var index:int = 0; index < ACTIONS.length; index++)
            {
                var action:Array = ACTIONS[index];
                var item:Sprite = TownwhisperTheme.button(actionBar, 23 + index * 106, 106, 102, 31,
                                                          chooseAction(action[0]), action[0] == selectedAction);
                SpeechLettering.draw(detail(item).graphics, action[1], 10, 11, 1.28, INK);
            }
        }

        private function chooseAction(action:String):Function
        {
            return function():void { selectedAction = action; drawActions(); };
        }

        private function addContact(contact:Object, top:Number, session:String):void
        {
            var row:Sprite = button(23, top, 314, 42, function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_select", session + "x" + (inbox ? "message" : selectedAction) + "x" + contact.id);
            });
            var content:Sprite = detail(row);
            capsule(content.graphics, 9, 8, 30, 30, TownwhisperTheme.SURFACE);
            SpeechLettering.draw(content.graphics, contact.name.substr(0, 1), 19, 16, 1.8, GOLD);
            var name:String = contact.name;
            if (name.length > 29) name = name.substr(0, 26) + "...";
            SpeechLettering.draw(content.graphics, name, 48, 9, 1.4, INK);
            var details:String = inbox ? (contact.friendship == "1" ? "● Новое сообщение" : "Переписка") :
                "Дружба " + contact.friendship + "   Романтика " + contact.romance;
            SpeechLettering.draw(content.graphics, details, 48, 28, 1.12, MUTED);
            SpeechLettering.draw(content.graphics, ">", 294, 18, 1.5, GOLD);
        }

        private function addPager(left:Number, label:String, session:String, direction:int):void
        {
            var pager:Sprite = button(left, 442, 34, 30, function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_page", session + "x" + (direction == 1 ? "next" : "back"));
            });
            SpeechLettering.draw(detail(pager).graphics, label, 13, 9, 1.5, INK);
        }

        private function button(x:Number, y:Number, width:Number, height:Number, click:Function):Sprite
        {
            return TownwhisperTheme.button(this, x, y, width, height, click);
        }

        private function detail(row:Sprite):Sprite
        {
            var content:Sprite = new Sprite();
            row.addChild(content);
            return content;
        }

        private function capsule(target:Graphics, x:Number, y:Number, width:Number, height:Number, color:uint):void
        {
            target.beginFill(color);
            target.drawRoundRect(x, y, width, height, 13);
            target.endFill();
        }
    }
}
