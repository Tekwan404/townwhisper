package
{
    import flash.display.GradientType;
    import flash.display.Graphics;
    import flash.display.Sprite;
    import flash.filters.DropShadowFilter;
    import flash.geom.Matrix;
    import flash.text.TextField;
    import flash.text.TextFieldAutoSize;
    import flash.text.TextFormat;

    public final class SpeechBubble extends Sprite
    {
        private static const WIDTH:Number = 305;
        private static const PADDING:Number = 18;

        private const card:Sprite = new Sprite();
        private const speakerField:TextField = createField(13, true);
        private const lineField:TextField = createField(19, false);

        public function SpeechBubble()
        {
            mouseEnabled = false;
            mouseChildren = false;
            card.filters = [new DropShadowFilter(6, 90, 0x221831, 0.32, 18, 18)];
            addChild(card);
            speakerField.x = PADDING + 13;
            speakerField.y = 10;
            addChild(speakerField);
            lineField.x = PADDING;
            lineField.y = 34;
            addChild(lineField);
        }

        public function display(speaker:String, line:String, cool:Boolean):void
        {
            var accent:uint = cool ? 0x63359F : 0x914424;
            var edge:uint = cool ? 0xAD88E2 : 0xE2A487;
            var paper:uint = cool ? 0xEEE4FF : 0xFFE9D4;
            speakerField.textColor = accent;
            speakerField.text = speaker;
            lineField.text = line;

            var height:Number = lineField.y + lineField.height + 13;
            drawCard(height, accent, edge, paper, cool);
        }

        private function drawCard(height:Number, accent:uint, edge:uint, paper:uint, cool:Boolean):void
        {
            var pen:Graphics = card.graphics;
            var tailX:Number = cool ? WIDTH - 43 : 43;
            var gradient:Matrix = new Matrix();
            gradient.createGradientBox(WIDTH, height, Math.PI / 2);
            pen.clear();
            pen.lineStyle(1, edge);
            pen.beginGradientFill(GradientType.LINEAR, [0xFFF9F6, paper], [1, 1], [0, 255], gradient);
            pen.moveTo(20, 0);
            pen.lineTo(WIDTH - 20, 0);
            pen.curveTo(WIDTH, 0, WIDTH, 20);
            pen.lineTo(WIDTH, height - 19);
            pen.curveTo(WIDTH, height, WIDTH - 20, height);
            pen.lineTo(tailX + 11, height);
            pen.lineTo(tailX, height + 12);
            pen.lineTo(tailX - 11, height);
            pen.lineTo(20, height);
            pen.curveTo(0, height, 0, height - 19);
            pen.lineTo(0, 20);
            pen.curveTo(0, 0, 20, 0);
            pen.endFill();
            pen.lineStyle();
            pen.beginFill(accent);
            pen.moveTo(21, 15);
            pen.lineTo(25, 19);
            pen.lineTo(21, 23);
            pen.lineTo(17, 19);
            pen.lineTo(21, 15);
            pen.endFill();
        }

        private static function createField(size:int, bold:Boolean):TextField
        {
            var field:TextField = new TextField();
            field.defaultTextFormat = new TextFormat("_sans", size, 0x291E32, bold, null, null, null, null, null, null, null, null, 2);
            field.width = WIDTH - 2 * PADDING;
            field.selectable = false;
            field.multiline = true;
            field.wordWrap = true;
            field.autoSize = TextFieldAutoSize.LEFT;
            return field;
        }
    }
}
