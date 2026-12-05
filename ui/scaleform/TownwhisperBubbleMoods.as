package
{
    /**
     * TownWhisper v3.5 — Native Scaleform In-Game Speech Bubble Mood & Style Palette.
     * Provides emotion-tinted border colors, background fills, and stroke modes
     * (normal, whisper dashed, shout burst, thought cloud, steamy rose-magenta)
     * for SpeechBubble.as and HudConversation.as.
     */
    public class TownwhisperBubbleMoods
    {
        public static const BORDER_COLORS:Object = {
            neutral:       0x4D6B63,
            joy:           0xE6C16C,
            anger:         0xE85D56,
            flirt:         0xE87AA4,
            playful:       0x5BC7B7,
            sadness:       0x6B8EB8,
            fear:          0x9E86D4,
            embarrassment: 0xE5988B,
            confident:     0xD9B46C,
            energized:     0x78D16E,
            tense:         0xE39A54,
            steamy:        0xD94B8C
        };

        public static const FILL_COLORS:Object = {
            neutral:       0x1C3330,
            joy:           0x2D382B,
            anger:         0x382022,
            flirt:         0x382330,
            playful:       0x1E3836,
            sadness:       0x1E2A38,
            fear:          0x292338,
            embarrassment: 0x382628,
            confident:     0x332E22,
            energized:     0x213624,
            tense:         0x362B20,
            steamy:        0x3D1B30
        };

        public static function borderColor(emotion:String, steamy:Boolean = false):uint
        {
            if (steamy) return BORDER_COLORS.steamy;
            if (emotion != null && BORDER_COLORS.hasOwnProperty(emotion))
            {
                return BORDER_COLORS[emotion];
            }
            return BORDER_COLORS.neutral;
        }

        public static function fillColor(emotion:String, steamy:Boolean = false):uint
        {
            if (steamy) return FILL_COLORS.steamy;
            if (emotion != null && FILL_COLORS.hasOwnProperty(emotion))
            {
                return FILL_COLORS[emotion];
            }
            return FILL_COLORS.neutral;
        }

        public static function borderThickness(speechStyle:String, intensity:int = 1):Number
        {
            if (speechStyle == "shout") return 2.8;
            if (intensity >= 3) return 2.2;
            if (speechStyle == "whisper") return 1.1;
            return 1.5;
        }

        public static function isDashed(speechStyle:String):Boolean
        {
            return speechStyle == "whisper" || speechStyle == "thought";
        }
    }
}
