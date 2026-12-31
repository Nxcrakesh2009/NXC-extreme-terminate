import os

from dotenv import load_dotenv

load_dotenv()

def _required_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        raise SystemExit(f"FATAL: Missing required environment variable `{name}`.")
    return value


def _required_int_env(name: str) -> int:
    value = _required_env(name)
    try:
        return int(value)
    except ValueError as exc:
        raise SystemExit(f"FATAL: Environment variable `{name}` must be an integer.") from exc


def _optional_env(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


API_ID = _required_int_env("API_ID")
API_HASH = _required_env("API_HASH")

BOT_TOKEN = _required_env("BOT_TOKEN")
STRING_SESSION = _required_env("STRING_SESSION")
MONGO_URI = _required_env("MONGO_URI")
MONGO_DB_NAME = _optional_env("MONGO_DB_NAME", "tg_bridge_calls")

OWNER_ID = _required_int_env("OWNER_ID")
LOGGER_ID = _required_int_env("LOGGER_ID")

SUPPORT_CHANNEL = _optional_env("SUPPORT_CHANNEL", "https://t.me/TwsAssociation")
SUPPORT_GROUP = _optional_env("SUPPORT_GROUP", "https://t.me/TwsSupportGroup")
START_IMAGE = os.getenv("START_IMAGE", "").strip() or None

# Agar lag ho toh ye lagao, quality me jyada farq nahi dikhega aur stream makkhan chalegi
AUDIO_BITRATE = 256000   # 256k — square/beast waveform better preserve hota hai (zyada perceived loud)
AUDIO_CHANNELS = 2

# ================= ANTI-GLITCH FIGHT GUARD =================
# GLITCH_ENABLED=0 se default off kar sakte ho (warna ON rahega)
GLITCH_ENABLED = _optional_env("GLITCH_ENABLED", "1").lower() not in ("0", "false", "no", "off")

# SELF_VOLUME: 200 = Telegram MAX (sab listeners ko 2x loud sunai dega)
try:
    SELF_VOLUME = max(1, min(200, int(_optional_env("SELF_VOLUME", "200"))))
except ValueError:
    SELF_VOLUME = 200

# 🔥 ULTRA MODE: frames ka RMS 99% tak push (PCM physical maximum — koi bot isse
# upar nahi ja sakta). Normal bots 50% pe chalte hain → tum unse ~2x louder.
ULTRA_MODE = _optional_env("ULTRA_MODE", "1").lower() not in ("0", "false", "no", "off")

# 🦁 BEAST MODE: deep male voice (subharmonic + bass stack) — tagda heavy awaz.
BEAST_MODE = _optional_env("BEAST_MODE", "1").lower() not in ("0", "false", "no", "off")
