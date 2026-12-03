package
{
    import flash.display.Bitmap;

    internal final class PhoneIconAtlas
    {
        [Embed(source="phone-icons/social.png")] private static const Social:Class;
        [Embed(source="phone-icons/home.png")] private static const Home:Class;
        [Embed(source="phone-icons/travel.png")] private static const Travel:Class;
        [Embed(source="phone-icons/work.png")] private static const Work:Class;
        [Embed(source="phone-icons/fun.png")] private static const Fun:Class;
        [Embed(source="phone-icons/camera.png")] private static const Camera:Class;
        [Embed(source="phone-icons/shopping.png")] private static const Shopping:Class;
        [Embed(source="phone-icons/settings.png")] private static const Settings:Class;
        [Embed(source="phone-icons/other.png")] private static const Other:Class;
        [Embed(source="phone-icons/wallpaper.png")] private static const Dusk:Class;
        [Embed(source="phone-icons/sunrise.png")] private static const Sunrise:Class;
        [Embed(source="phone-icons/rain.png")] private static const Rain:Class;
        [Embed(source="phone-icons/journal.png")] private static const Journal:Class;

        public static function journalArt():Bitmap
        {
            var art:Bitmap = new Journal() as Bitmap;
            art.smoothing = true;
            return art;
        }

        public static function wallpaper(theme:String):Bitmap
        {
            var asset:Class = theme == "sunrise" ? Sunrise : theme == "rain" ? Rain : Dusk;
            var art:Bitmap = new asset() as Bitmap;
            art.smoothing = true;
            return art;
        }

        private static const ICONS:Array = [
            [/сообщ|общен|социал|social|chat|contact/i, Social],
            [/дом|семь|house|home/i, Home],
            [/отправ|путеш|поезд|travel/i, Travel],
            [/работ|карьер|бизнес|business|career|work/i, Work],
            [/камер|фото|camera|photo/i, Camera],
            [/магаз|покуп|заказ|shopping|shop|order/i, Shopping],
            [/развлеч|игр|fun|entertain|game/i, Fun]
        ];

        public static function forCategory(title:String, tools:Boolean):Bitmap
        {
            var asset:Class = tools ? Settings : Other;
            if (!tools)
                for each (var entry:Array in ICONS)
                    if (entry[0].test(title))
                    {
                        asset = entry[1];
                        break;
                    }
            var icon:Bitmap = new asset() as Bitmap;
            icon.smoothing = true;
            return icon;
        }
    }
}
