package
{
    import flash.display.Graphics;

    public final class SpeechLettering
    {
        private static const GLYPHS:Object = {
            "A":"0E11111F111111", "B":"1E11111E11111E", "C":"0F10101010100F",
            "D":"1E11111111111E", "E":"1F10101E10101F", "F":"1F10101E101010",
            "G":"0F10101711110F", "H":"1111111F111111", "I":"0E04040404040E",
            "J":"0702020202120C", "K":"11121418141211", "L":"1010101010101F",
            "M":"111B1515111111", "N":"11191513111111", "O":"0E11111111110E",
            "P":"1E11111E101010", "Q":"0E11111115120D", "R":"1E11111E141211",
            "S":"0F10100E01011E", "T":"1F040404040404", "U":"1111111111110E",
            "V":"11111111110A04", "W":"11111115151B11", "X":"11110A040A1111",
            "Y":"11110A04040404", "Z":"1F01020408101F",
            "Б":"1F10101E11111E", "Г":"1F101010101010", "Д":"060A0A0A0A1F11",
            "Ё":"0A001F101E101F", "Ж":"15150E040E1515", "З":"1E01010E01011E",
            "И":"11111315191111", "Й":"0A040011131519", "Л":"07090911111111",
            "П":"1F111111111111", "У":"11110A06040810", "Ф":"040E1515150E04",
            "Ц":"11111111111F01", "Ч":"1111110F010101", "Ш":"1515151515151F",
            "Щ":"15151515151F01", "Ъ":"1808080E09090E", "Ы":"1111111D13131D",
            "Ь":"1010101E11111E", "Э":"1E01010701011E", "Ю":"1215151D151512",
            "Я":"0F11110F050911",
            "0":"0E11131519110E", "1":"040C040404041F", "2":"0E11010204081F",
            "3":"1E01010601011E", "4":"02060A121F0202", "5":"1F10101E01011E",
            "6":"0E10101E11110E", "7":"1F010204080808", "8":"0E11110E11110E",
            "9":"0E11110F01010E",
            ".":"00000000000004", ",":"00000000000408", "!":"04040404040004",
            "?":"0E110102040004", ":":"00040000040000", "-":"0000000E000000",
            "—":"0000001F000000", "…":"00000000000015", "'":"04040800000000",
            "\"":"0A0A1400000000", "(":"02040808080402", ")":"08040202020408",
            "+":"0004041F040400", "/":"01010204081010", " ":"00000000000000",
            "<":"01020408040201", ">":"10080402040810"
        };
        private static const ALIASES:Object = {
            "А":"A", "В":"B", "Е":"E", "К":"K", "М":"M", "Н":"H", "О":"O",
            "Р":"P", "С":"C", "Т":"T", "Х":"X", "«":"\"", "»":"\"", "’":"'"
        };

        public static function wrap(text:String, columns:int):Array
        {
            var result:Array = [];
            var paragraphs:Array = text.replace(/\r/g, "").split("\n");
            for each (var paragraph:String in paragraphs)
            {
                var line:String = "";
                for each (var word:String in paragraph.split(/\s+/))
                {
                    if (!word) continue;
                    if (line && line.length + word.length + 1 > columns)
                    {
                        result.push(line);
                        line = "";
                    }
                    while (word.length > columns)
                    {
                        result.push(word.substr(0, columns));
                        word = word.substr(columns);
                    }
                    line += (line ? " " : "") + word;
                }
                result.push(line);
            }
            return result;
        }

        public static function draw(glyphLayer:Graphics, value:String, x:Number, y:Number, size:Number, color:uint):void
        {
            value = value.toUpperCase();
            glyphLayer.beginFill(color);
            for (var index:int = 0; index < value.length; index++)
            {
                var letter:String = value.charAt(index);
                var rows:String = GLYPHS[ALIASES[letter] || letter] || GLYPHS["?"];
                for (var row:int = 0; row < 7; row++)
                {
                    var mask:int = parseInt(rows.substr(row * 2, 2), 16);
                    for (var col:int = 0; col < 5; col++)
                        if (mask & (16 >> col))
                            glyphLayer.drawRect(x + (index * 6 + col) * size, y + row * size, size, size);
                }
            }
            glyphLayer.endFill();
        }
    }
}
