import re


_WAKE_PREFIX = re.compile(r"^\s*(?:hey\s+)?(?:gorkhe|गोर्खे)[\s,:-]*", re.IGNORECASE)
_ROTATION = re.compile(r"\b(?:spin|rotate|turn around|turn\s+\d+\s*(?:degrees?|°))\b", re.I)
_MULTI_STEP = re.compile(r"\b(?:then|and then|after that|followed by)\b|,", re.I)


def parse_intent(text: str) -> dict:
    raw_command = _WAKE_PREFIX.sub("", text).strip()
    command = raw_command.lower()
    if not command:
        return {"intent": "clarify", "requires_validation": True,
                "message": "What would you like me to do?"}

    if re.search(
        r"\b(?:weather|rain|raining|forecast|sunny|temperature outside)\b|"
        r"(?:मौसम|पानी पर्छ|वर्षा)",
        command,
        re.I,
    ):
        horizon = "tomorrow" if re.search(r"\b(?:tomorrow|भोलि)\b", command) else "today"
        return {
            "intent": "weather_query",
            "horizon": horizon,
            "requires_validation": True,
        }

    if re.search(
        r"\b(?:what time|current time|time is it|today.?s date|what date|"
        r"what day|day is it|date today|tomorrow.?s day)\b|"
        r"(?:कति बजे|समय कति|आजको मिति|आज कुन बार|भोलि कुन बार)",
        command,
        re.I,
    ):
        horizon = "tomorrow" if re.search(r"\b(?:tomorrow|भोलि)\b", command) else "today"
        return {
            "intent": "time_query",
            "horizon": horizon,
            "requires_validation": True,
        }

    if _MULTI_STEP.search(command):
        return {"intent": "mission", "requires_validation": True, "supported": False,
                "message": "Multi-step missions need controller completion acknowledgements; that firmware path is not available yet."}

    explicit_speed = re.search(
        r"\b(?:set\s+)?speed(?:\s+to)?\s+(\d{1,3})\s*(?:percent|%)?\b",
        command,
        re.I,
    )
    if explicit_speed:
        requested = int(explicit_speed.group(1))
        if not 1 <= requested <= 100:
            return {
                "intent": "speed_set",
                "supported": False,
                "requires_validation": True,
                "message": "Requested speed must be from 1 to 100 percent.",
            }
        return {
            "intent": "speed_set",
            "speed": requested,
            "requires_validation": True,
        }

    if re.search(r"\b(?:increase|raise|faster|speed up)\b", command) and "speed" in command:
        return {"intent": "speed_adjust", "change": 10, "requires_validation": True}
    if re.search(r"\b(?:reduce|lower|slower|slow down)\b", command) and "speed" in command:
        return {"intent": "speed_adjust", "change": -10, "requires_validation": True}
    if re.search(r"\b(?:set\s+)?speed(?:\s+to)?\s+(?:slow|normal|fast)\b", command):
        preset = "slow" if "slow" in command else "fast" if "fast" in command else "normal"
        return {"intent": "speed_preset", "preset": preset, "requires_validation": True}

    # --- Music Control Commands (Nepali & English) ---
    # "यो गीत रोक" / "गीत बन्द गर" / "Stop the music" / "Stop song"
    if re.search(r"\b(?:यो\s+गीत\s+रोक|गीत\s+रोक|संगीत\s+रोक|stop\s+(?:the\s+)?(?:music|song))\b", raw_command, re.I):
        return {"intent": "music", "action": "stop", "requires_validation": True}

    # "फेरि बजाऊ" / "बजाऊ" (resume) / "Resume music" / "Play again"
    if re.search(r"\b(?:फेरि\s+बजाऊ|resume\s+(?:music|song)|play\s+again)\b", raw_command, re.I):
        return {"intent": "music", "action": "resume", "requires_validation": True}

    # "अर्को गीत बजाऊ" / "अर्को गीत" / "Next song" / "Next track"
    if re.search(r"\b(?:अर्को\s+गीत(?:\s+बजाऊ)?|next\s+(?:song|track))\b", raw_command, re.I):
        return {"intent": "music", "action": "next", "requires_validation": True}

    # "अघिल्लो गीत बजाऊ" / "अघिल्लो गीत" / "Previous song"
    if re.search(r"\b(?:अघिल्लो\s+गीत(?:\s+बजाऊ)?|previous\s+(?:song|track))\b", raw_command, re.I):
        return {"intent": "music", "action": "previous", "requires_validation": True}

    # "यो गीत repeat गर" / "repeat गर" / "Repeat song"
    if re.search(r"\b(?:(?:यो\s+गीत\s+)?repeat\s+गर|repeat\s+(?:this\s+)?(?:song|track))\b", raw_command, re.I):
        return {"intent": "music", "action": "repeat", "requires_validation": True}

    # --- Screen Switching & Robot Face Intents (Nepali & English) ---
    # "गोर्खे, आफ्नो अनुहार देखाऊ" / "Show face" / "Face screen"
    if re.search(r"\b(?:आफ्नो\s+अनुहार\s+देखाऊ|अनुहार\s+देखाऊ|show\s+(?:your\s+)?face|face\s+screen)\b", raw_command, re.I):
        return {"intent": "display", "action": "switch_screen", "screen": "face", "requires_validation": True}

    # "Music player खोल" / "गीतको जानकारी देखाऊ" / "Show music player"
    if re.search(r"\b(?:music\s+player\s+खोल|गीतको\s+जानकारी\s+देखाऊ|show\s+music\s+player|open\s+music\s+player)\b", raw_command, re.I):
        return {"intent": "display", "action": "switch_screen", "screen": "music_player", "requires_validation": True}

    # "मुख्य स्क्रीनमा फर्क" / "Go home" / "Main screen"
    if re.search(r"\b(?:मुख्य\s+स्क्रीनमा\s+फर्क|होम\s+स्क्रीन|main\s+screen|go\s+home)\b", raw_command, re.I):
        return {"intent": "display", "action": "switch_screen", "screen": "face", "requires_validation": True}

    # "खुसी होऊ" / "Be happy" (Expression test)
    if re.search(r"\b(?:खुसी\s+होऊ|be\s+happy|smile)\b", raw_command, re.I):
        return {"intent": "display", "action": "set_expression", "expression": "happy", "requires_validation": True}

    # "आवाज बढाऊ" / "Volume up" / "Increase volume"
    if re.search(r"\b(?:आवाज\s+बढाऊ|volume\s+up|increase\s+volume)\b", raw_command, re.I):
        return {"intent": "music", "action": "volume_up", "requires_validation": True}

    # "आवाज घटाऊ" / "Volume down" / "Decrease volume"
    if re.search(r"\b(?:आवाज\s+घटाऊ|volume\s+down|decrease\s+volume)\b", raw_command, re.I):
        return {"intent": "music", "action": "volume_down", "requires_validation": True}

    # "गोर्खे, [गीतको नाम] बजाऊ" (Nepali song search & play)
    nepali_play_match = re.search(r"^(.+?)\s+बजाऊ\b", raw_command)
    if nepali_play_match:
        query = nepali_play_match.group(1).strip()
        # Clean up any residual 'गीत' words if user said "[गीतको नाम] गीत बजाऊ"
        query = re.sub(r"\s+गीत$", "", query).strip()
        return {"intent": "music", "action": "search_play", "query": query, "requires_validation": True}

    # "Play [song name] by [artist]" or "Play [song name]" (English song search & play)
    english_play_match = re.search(r"^play\s+(.+)$", command, re.I)
    if english_play_match:
        content = english_play_match.group(1).strip()
        # Check for "by [artist]"
        artist_match = re.search(r"^(.+?)\s+by\s+(.+)$", content, re.I)
        if artist_match:
            song = artist_match.group(1).strip()
            artist = artist_match.group(2).strip()
            return {"intent": "music", "action": "search_play", "song": song, "artist": artist,
                    "query": f"{song} {artist}", "requires_validation": True}
        else:
            return {"intent": "music", "action": "search_play", "query": content, "requires_validation": True}

    if re.search(r"\b(?:scan|look)\s+around\b", command):
        return {"intent": "mission", "requires_validation": True, "supported": False,
                "message": "A multi-direction scan needs servo completion feedback, which the current firmware does not report."}

    if re.search(
        r"\b(?:follow|track)\s+(?:the\s+)?(?:line|path)\b|"
        r"\bline[- ]following\b|(?:लाइन पछ्याऊ|रेखा पछ्याऊ)",
        command,
        re.I,
    ):
        return {
            "intent": "line_follow",
            "requires_validation": True,
            "supported": False,
            "message": (
                "Line following is disabled: the IR module type and mounting "
                "are unverified, and motor GPIO/driver configuration is unassigned."
            ),
        }

    if _ROTATION.search(command):
        return {"intent": "rotate", "target": "rover", "requires_validation": True,
                "supported": False,
                "message": "Accurate chassis rotation is unavailable: no IMU or wheel encoders are configured, and timed rotation is not calibrated."}

    if re.search(r"\bemergency stop\b", command):
        return {"intent": "move", "target": "rover", "action": "EMERGENCY_STOP",
                "requires_validation": True}
    if re.search(r"\b(?:stop|halt|freeze)\b", command):
        return {"intent": "move", "target": "rover", "action": "STOP",
                "requires_validation": True}

    if re.search(r"\b(?:look|scan|point)\s+(?:to\s+)?left\b", command):
        return {"intent": "scan", "target": "servo", "action": "SERVO_LEFT",
                "requires_validation": True}
    if re.search(r"\b(?:look|scan|point)\s+(?:to\s+)?right\b", command):
        return {"intent": "scan", "target": "servo", "action": "SERVO_RIGHT",
                "requires_validation": True}
    if re.search(r"\b(?:look|point)\s+(?:straight|forward|ahead|center|centre)\b", command):
        return {"intent": "scan", "target": "servo", "action": "SERVO_CENTER",
                "requires_validation": True}

    speed = int(explicit_speed.group(1)) if explicit_speed else None
    speed = 25 if speed is None and re.search(r"\bslow(?:ly)?\b", command) else speed
    speed = 60 if speed is None and re.search(r"\bfast(?:er)?\b", command) else speed
    movements = (
        (r"\b(?:move|go|drive)\s+(?:the\s+rover\s+)?forward\b|\bforward\b", "FORWARD"),
        (r"\b(?:move|go|drive)\s+(?:the\s+rover\s+)?back(?:ward)?\b|\bbackward\b", "BACKWARD"),
        (r"\b(?:move|go|turn|drive)\s+(?:the\s+rover\s+)?left\b|\bleft\b", "LEFT"),
        (r"\b(?:move|go|turn|drive)\s+(?:the\s+rover\s+)?right\b|\bright\b", "RIGHT"),
    )
    for pattern, action in movements:
        if re.search(pattern, command):
            return {"intent": "move", "target": "rover", "action": action,
                    "speed": speed, "requires_validation": True}

    if re.search(r"\b(?:picture|photo|camera|what do you see|what is in front)\b", command):
        return {"intent": "vision", "target": "camera", "requires_validation": True,
                "supported": False,
                "message": "Camera intelligence is unavailable because the ESP32-CAM feed is disabled."}

    if re.search(r"\b(?:previous|last)\s+mission\b", command):
        return {"intent": "mission_history", "requires_validation": True,
                "supported": False,
                "message": "Mission execution is unavailable; command history is available in the dashboard."}

    sensor_names = {
        "hardware": ("hardware", "diagnostic", "diagnostics", "all devices"),
        "microphone": ("microphone", "mic"),
        "speaker": ("speaker", "amplifier"),
        "display": ("display", "screen"),
        "ir": ("ir sensor", "infrared sensor", "ir sensors"),
        "left_ir": ("left ir", "left infrared"),
        "right_ir": ("right ir", "right infrared"),
        "distance": ("distance", "obstacle", "how far", "ultrasonic"),
        "temperature": ("temperature", "hot", "cold"),
        "humidity": ("humidity",),
        "status": ("status", "ready", "doing", "sensor", "sensors", "camera connected"),
    }
    for name, phrases in sensor_names.items():
        if any(phrase in command for phrase in phrases):
            return {"intent": "sensor_query", "target": name, "requires_validation": True}

    return {"intent": "clarify", "requires_validation": True,
            "message": "I couldn't identify a single supported action. Please rephrase or choose a direction."}
