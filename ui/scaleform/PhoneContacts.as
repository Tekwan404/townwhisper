package
{
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Sprite;
    import flash.events.MouseEvent;
    import flash.filters.DropShadowFilter;
    import flash.geom.Matrix;
    import olympus.io.CommunicationManager;

    internal final class PhoneContacts extends Sprite
    {
        public static const WIDTH:int = 360;
        public static const HEIGHT:int = 508;
        private static const INK:uint = 0xFBF0DF;
        private static const MUTED:uint = 0xA9C6CE;
        private static const GOLD:uint = 0xF5C27D;

        public function PhoneContacts(data:Object, close:Function)
        {
            var gradient:Matrix = new Matrix();
            gradient.createGradientBox(WIDTH, HEIGHT, 1.2);
            graphics.lineStyle(2, 0x758FA9);
            graphics.beginGradientFill(GradientType.LINEAR, [0x303856, 0x183A48, 0x101D2D],
                                       [1, 1, 1], [0, 130, 255], gradient);
            graphics.drawRoundRect(0, 0, WIDTH, HEIGHT, 54);
            graphics.endFill();
            filters = [new DropShadowFilter(12, 90, 0x101626, .65, 24, 24)];

            capsule(graphics, 148, 14, 64, 5, 0x9FB3C5);
            SpeechLettering.draw(graphics, "TOWNWHISPER", 25, 38, 1.55, GOLD);
            SpeechLettering.draw(graphics, "Контакты", 24, 63, 2.95, INK);
            var exit:Sprite = button(307, 45, 28, 29, close);
            SpeechLettering.draw(exit.graphics, "X", 10, 9, 1.55, INK);

            if (!data.contacts.length)
                SpeechLettering.draw(graphics, "Здесь появятся знакомые", 25, 130, 1.65, MUTED);
            for (var index:int = 0; index < data.contacts.length; index++)
                addContact(data.contacts[index], 106 + index * 54, data.session, close);

            if (data.page > 0) addPager(24, "<", data.session, -1);
            if (data.page + 1 < data.pages) addPager(302, ">", data.session, 1);
            var pageLabel:String = (data.page + 1) + " / " + data.pages;
            SpeechLettering.draw(graphics, pageLabel, 180 - pageLabel.length * 5, 454, 1.65, MUTED);
            capsule(graphics, 128, 486, 104, 3, 0x789BA8);
        }

        private function addContact(contact:Object, top:Number, session:String, close:Function):void
        {
            var row:Sprite = button(23, top, 314, 47, function():void {
                close();
                CommunicationManager.PostServerCommand("townwhisper.phone_select", session, contact.id);
            });
            capsule(row.graphics, 9, 8, 30, 30, 0x426671);
            SpeechLettering.draw(row.graphics, contact.name.substr(0, 1), 19, 16, 1.8, GOLD);
            var name:String = contact.name;
            if (name.length > 29) name = name.substr(0, 26) + "...";
            SpeechLettering.draw(row.graphics, name, 48, 9, 1.4, INK);
            var details:String = "Дружба " + contact.friendship + "   Романтика " + contact.romance;
            SpeechLettering.draw(row.graphics, details, 48, 28, 1.12, MUTED);
            SpeechLettering.draw(row.graphics, ">", 294, 18, 1.5, GOLD);
        }

        private function addPager(left:Number, label:String, session:String, direction:int):void
        {
            var pager:Sprite = button(left, 442, 34, 30, function():void {
                CommunicationManager.PostServerCommand("townwhisper.phone_page", session, direction);
            });
            SpeechLettering.draw(pager.graphics, label, 13, 9, 1.5, INK);
        }

        private function button(x:Number, y:Number, width:Number, height:Number, click:Function):Sprite
        {
            var item:Sprite = new Sprite();
            item.x = x;
            item.y = y;
            item.buttonMode = true;
            capsule(item.graphics, 0, 0, width, height, 0x29495A);
            item.addEventListener(MouseEvent.ROLL_OVER, function(event:MouseEvent):void { item.alpha = .84; });
            item.addEventListener(MouseEvent.ROLL_OUT, function(event:MouseEvent):void { item.alpha = 1; });
            item.addEventListener(MouseEvent.CLICK, function(event:MouseEvent):void { click(); });
            addChild(item);
            return item;
        }

        private function capsule(target:Graphics, x:Number, y:Number, width:Number, height:Number, color:uint):void
        {
            target.beginFill(color);
            target.drawRoundRect(x, y, width, height, 13);
            target.endFill();
        }
    }
}
