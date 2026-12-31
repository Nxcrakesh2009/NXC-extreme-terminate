"""
🥊 VC GUARD — ANTI-GLITCH FIGHT ENGINE
======================================

Dushman ke bot ka "glitch" asal me Telegram ka ye API attack hai:

    phone.editGroupCallParticipant(call, participant, volume=X, muted=Y)

1. WO apna volume 200% (raw 20000 = Telegram MAX) set karta hai
   → server (SFU) unki outgoing stream SAB listeners ke liye 2x kar deta hai.
   (Isliye recording me unki awaaz 2x zyada aati hai.)

2. Admin wali id se HAMARE userbot ka volume 1-10% gira dete hain
   → jaise hi wo bolna start karte hain, hamari awaaz achanak kam.

3. Ya seedha muted=true laga dete hain
   → "mic glitch off" — koi awaaz hi nahi jaati.
   (Leave + rejoin se theek hota hai kyunki fresh join = fresh participant state.)

ILAAJ (yehi ye module karta hai):

  boost_vc()    → Apna volume 200% + muted=False — EK HI MTProto call me.
                  (change_volume_call internally: EditGroupCallParticipant(self, muted=False, volume=200*100))
  guard_loop()  → Har second sab play VCs check:
                  • volume gira / muted hua → turant restore (fight back)
                  • bot VC se gayab (kick) → auto rejoin
  auto_rejoin() → Baar-baar attack ho to leave+rejoin (participant state reset)
  fight tools   → /setvol /vcmute /vcunmute se unke participant pe wahin karo
                  (assistant us GC me ADMIN ho to global effect, warna sirf local)

Note: Guard sirf PLAY VCs pe chalta hai (recorder VC tumhare apne logger
group me hai, wahan koi attack nahi kar sakta).
"""

import asyncio
import logging
import time

from clients import assistant, bot, call
from config import (
    GLITCH_ENABLED,
    LOGGER_ID,
    OWNER_ID,
    SELF_VOLUME,
)
from db import get_glitch_settings, set_glitch_settings
from room_state import (
    get_play_rooms,
    get_recent_play_room,
    get_room,
)

logger = logging.getLogger(__name__)

# ==================== SETTINGS ====================
VOL_MULT = 100           # percent → raw (200% → 20000)
DEFAULT_VOL_RAW = 10000  # raw 100% (jab tak volume set na ho)
CHECK_INTERVAL = 1.0     # guard loop interval (seconds)
ATTACK_WINDOW = 60.0    # is window (sec) me
ATTACK_LIMIT = 3        # itne attack detect hue → auto rejoin
REJOIN_COOLDOWN = 30.0   # per-chat auto-rejoin cooldown (sec)
MISSING_LIMIT = 8        # itne consecutive CONFIRMED miss → kick/out detect → rejoin
MAINTAIN_INTERVAL = 20.0 # bina attack ke volume ensure (maintenance boost) ka gap

_settings = {
    "enabled": GLITCH_ENABLED,
    "self_volume": SELF_VOLUME,
}

_attacks = {}        # chat_id -> [attack timestamps]
_miss_count = {}     # chat_id -> consecutive self-participant miss count
_last_rejoin = {}    # chat_id -> last rejoin ts
_last_boost = {}     # chat_id -> last maintenance boost ts
_igc_cache = {}      # chat_id -> InputGroupCall (attack tools ke liye)
_self_uid_cache = None
_attack_log = []     # [(ts, chat_id, type, detail)] — /attacklog command ke liye


def _log_attack_event(chat_id: int, kind: str, detail: str = ""):
    """Attack event record karo (max 50) — baad me /attacklog se dekh sakte ho."""
    _attack_log.append((time.time(), chat_id, kind, detail))
    if len(_attack_log) > 50:
        del _attack_log[:-50]


def get_attack_log() -> list:
    """Attack history (naya pehle) — /attacklog command ke liye."""
    return list(reversed(_attack_log))


def is_enabled() -> bool:
    return _settings["enabled"]


def get_self_volume() -> int:
    return _settings["self_volume"]


async def set_enabled(value: bool) -> None:
    _settings["enabled"] = bool(value)
    await _save()


async def set_self_volume(value: int) -> None:
    _settings["self_volume"] = max(1, min(200, int(value)))
    await _save()


async def init() -> None:
    """Startup pe Mongo se persisted settings load karo."""
    try:
        saved = await get_glitch_settings()
        if saved:
            _settings.update(saved)
    except Exception as e:
        logger.warning("Glitch settings load failed: %s", e)
    logger.info(
        "🛡 VC Guard ready — enabled=%s self_volume=%s%%",
        _settings["enabled"],
        _settings["self_volume"],
    )


async def _save() -> None:
    try:
        await set_glitch_settings(_settings["enabled"], _settings["self_volume"])
    except Exception as e:
        logger.warning("Glitch settings save failed: %s", e)


# ==================== PARTICIPANT HELPERS ====================

def _flag(obj, *names, default=False):
    """Kai flags ke naam me version-difference hai (muted_by_admin vs muted_by_you) — sab check karo."""
    for name in names:
        val = getattr(obj, name, None)
        if val is not None:
            return val
    return default


def _volume_raw(p) -> int:
    vol = getattr(p, "volume", None)
    if vol is None:
        return DEFAULT_VOL_RAW
    try:
        return int(vol)
    except (TypeError, ValueError):
        return DEFAULT_VOL_RAW


def _volume_percent(p) -> int:
    return _volume_raw(p) // VOL_MULT


def _admin_muted(p) -> bool:
    return bool(_flag(p, "muted_by_admin", "muted_by_you", default=False))


def _is_muted(p) -> bool:
    return bool(_flag(p, "muted", default=False))


async def _get_self_uid():
    """Assistant ka user ID (cache) — self participant match ke liye fallback."""
    global _self_uid_cache
    if _self_uid_cache is None:
        try:
            _self_uid_cache = await call.get_self_user_id()
        except Exception:
            return None
    return _self_uid_cache


async def _fetch_participants(chat_id: int):
    """
    Participants list lao. Fail/empty hone par None wapas —
    us case me is cycle me KUCH nahi karna hai (pehle yahi galti se
    bina attack ke rejoin hota rehta tha).
    """
    try:
        participants = await call.get_participants(chat_id)
    except Exception as e:
        logger.debug("get_participants(%s) failed: %s", chat_id, e)
        return None
    if not participants:
        return None
    return participants


async def get_self_participant(chat_id: int, participants=None):
    """Us VC me hamara (join-as) participant object lao."""
    if participants is None:
        participants = await _fetch_participants(chat_id)
        if not participants:
            return None
    for p in participants:
        if _flag(p, "is_self", default=False):
            return p
    # Fallback: user_id se match (is_self flag kabhi kabhi set nahi hota)
    uid = await _get_self_uid()
    if uid:
        for p in participants:
            peer = getattr(p, "peer", None)
            if peer is not None and getattr(peer, "user_id", None) == uid:
                return p
    return None


# ==================== CORE ACTIONS ====================

async def boost_vc(chat_id: int) -> bool:
    """
    🥊 APNA VOLUME 200% + muted=False — ek hi call me.

    change_volume_call internally ye bhejta hai:
        EditGroupCallParticipant(
            participant=<khud (join-as peer)>,
            muted=False,          ← admin force-mute bhi hatta deta hai
            volume=200 * 100,    ← 20000 = 200% = Telegram MAX
        )
    Server hamari outgoing stream sab listeners ke liye 2x kar deta hai.
    """
    try:
        await call.change_volume_call(chat_id, _settings["self_volume"])
        return True
    except Exception as e:
        logger.warning("boost_vc(%s) failed: %s", chat_id, e)
        return False


async def boost_all() -> int:
    """Sab play VCs me apna volume MAX kar do."""
    boosted = 0
    for chat_id in list(get_play_rooms()):
        if await boost_vc(chat_id):
            boosted += 1
    return boosted


async def anti_mute(chat_id: int) -> bool:
    """Admin-mute ka turant jawab: muted=False edit + mic resume."""
    ok = await boost_vc(chat_id)  # muted=False isi call me included hai
    try:
        await call.unmute(chat_id)
    except Exception as e:
        logger.debug("unmute(%s) failed: %s", chat_id, e)
    return ok


# ==================== ATTACK LOGIC ====================

def _record_attack(chat_id: int) -> int:
    """Attack log karo; window ke andar kitne hue wapas batao."""
    now = time.time()
    attacks = [t for t in _attacks.get(chat_id, []) if now - t <= ATTACK_WINDOW]
    attacks.append(now)
    _attacks[chat_id] = attacks
    return len(attacks)


async def force_rejoin(chat_id: int, reason: str = "Manual rejoin", notify: bool = True) -> bool:
    """
    VC leave + fresh join. Participant state reset ho jaata hai
    (admin-set volume/mute sab clear) — isliye ye "glitch" ka pakka ilaaj hai.
    """
    import bridge

    logger.warning("♻️ REJOIN %s (%s)", chat_id, reason)
    if notify:
        try:
            await bot.send_message(
                OWNER_ID,
                f"♻️ **VC Auto-Rejoin:** `{chat_id}`\n"
                f"🛡 Reason: _{reason}_\n"
                f"🔥 Volume 200% restore kar diya.",
            )
        except Exception:
            pass
    try:
        if chat_id == LOGGER_ID:
            await bridge.leave_record_vc()
            await asyncio.sleep(1.5)
            await bridge.join_record_vc()
        else:
            await bridge.leave_play_vc(chat_id)
            await asyncio.sleep(1.5)
            await bridge.join_play_vc(chat_id)
    except Exception as e:
        logger.error("rejoin(%s) failed: %s", chat_id, e)
        return False
    if chat_id != LOGGER_ID:
        await boost_vc(chat_id)
    return True


async def auto_rejoin(chat_id: int, reason: str) -> bool:
    """Cooldown ke saath auto-rejoin (baar-baar attack pe)."""
    now = time.time()
    if now - _last_rejoin.get(chat_id, 0.0) < REJOIN_COOLDOWN:
        return False
    _last_rejoin[chat_id] = now
    _attacks[chat_id] = []
    _miss_count[chat_id] = 0
    return await force_rejoin(chat_id, reason, notify=True)


async def check_chat(chat_id: int) -> None:
    """
    Ek VC ka security check (guard loop har second chalata hai).

    ♻️ REJOIN POLICY (owner ki demand ke hisaab se):
      - Admin mute / admin volume-set = **REJOIN NAHI** — bot VC pe hi
        LADTA rahega (har second unmute/volume-restore). Fight chalu rehta hai.
      - Rejoin SIRF tab jab opponent **hamare connection/server pe
        chedkhani kare** = bot VC se bahar ho jaye (kick/out confirm).

    ⚠️ Volume read-back alag dikhe = attack NAHI (local view ho sakta hai)
      — us case me sirf maintenance boost hota hai (rejoin NAHI).
    """
    room = get_room(chat_id)
    if room is None:
        return

    # ---- Fetch: fail/empty = is cycle me kuch nahi (NO miss count) ----
    participants = await _fetch_participants(chat_id)
    if not participants:
        return

    # ---- Self participant dhoondo ----
    p = await get_self_participant(chat_id, participants)

    if p is None:
        # List aayi hai par hum nahi hai = pakka kick/out (server chedkhani)
        misses = _miss_count.get(chat_id, 0) + 1
        _miss_count[chat_id] = misses
        if misses >= MISSING_LIMIT:
            _log_attack_event(chat_id, "👢 KICKED (VC se bahar) — auto-rejoin", "")
            await auto_rejoin(chat_id, "Bot VC se bahar kiya gaya (kick) — rejoin")
        return
    _miss_count[chat_id] = 0

    # Owner ne khud /mute kiya hai to kuch nahi karenge (uski marzi)
    if getattr(room, "owner_muted", False):
        return

    # 🩹 STALE-STATE HEAL: guard ON hai aur owner ne mute nahi kiya,
    # to force_muted sirf admin-attack ka residue ho sakta hai (purana
    # suicide path). Ise clear karo warna audio send hamesha ke liye ruk jaata hai.
    if getattr(room, "force_muted", False):
        room.force_muted = False
        room.muted = False
        room.silence_muted = False
        logger.info("🛡 Stale force_muted clear %s (admin-attack residue)", chat_id)

    target_raw = _settings["self_volume"] * VOL_MULT
    cur_raw = _volume_raw(p)
    muted = _is_muted(p)
    admin_mute_flag = _admin_muted(p)
    can_self_unmute = _flag(p, "can_self_unmute", default=True)
    admin_vol_flag = _flag(p, "volume_by_admin", default=False)

    # ---- ATTACK 1: admin ne force-mute kiya → SIRF FIGHT-BACK (rejoin NAHI) ----
    if admin_mute_flag or (muted and not can_self_unmute):
        logger.info("🛡 ADMIN-MUTE attack %s — unmute fight-back (no rejoin)", chat_id)
        _log_attack_event(chat_id, "🔇 ADMIN-MUTE (muted_by_admin flag)", "")
        await anti_mute(chat_id)
        return

    # ---- ATTACK 2: admin ne volume set kiya → SIRF RESTORE (rejoin NAHI) ----
    if admin_vol_flag and cur_raw != target_raw:
        logger.info(
            "🛡 VOLUME ATTACK %s: admin ne %s%% set kiya — restore (no rejoin)",
            chat_id, cur_raw // VOL_MULT,
        )
        _log_attack_event(
            chat_id, "🔊 ADMIN VOLUME-SET (volume_by_admin)", f"{cur_raw // VOL_MULT}%"
        )
        await boost_vc(chat_id)
        return

    # ---- MAINTENANCE (attack NAHI): sirf volume ensure karo — rejoin NAHI ----
    if cur_raw != target_raw:
        now = time.time()
        if now - _last_boost.get(chat_id, 0.0) >= MAINTAIN_INTERVAL:
            _last_boost[chat_id] = now
            logger.debug("guard: volume ensure %s (%s%%)", chat_id, cur_raw // VOL_MULT)
            await boost_vc(chat_id)


async def handle_admin_mute(chat_id: int) -> bool:
    """
    bridge ke event handlers (ChatUpdate / participant update) se instant call hota hai.
    True wapas kare to bridge old force_muted (suicide) logic skip kar deta hai.
    NOTE: Yahan bhi REJOIN NAHI hota — sirf instant unmute fight-back.
    Rejoin sirf kick/server-chedkhani pe hota hai (check_chat ka miss path).
    """
    if not _settings["enabled"]:
        return False
    room = get_room(chat_id)
    if room is not None and getattr(room, "owner_muted", False):
        return False  # owner ka apna /mute hai — respect karo
    await anti_mute(chat_id)
    return True


# ==================== GUARD LOOP ====================

async def guard_loop():
    from pyrogram.errors import FloodWait

    logger.info("🛡 VC Guard loop START (interval %.1fs)", CHECK_INTERVAL)
    while True:
        try:
            if _settings["enabled"]:
                for chat_id in list(get_play_rooms()):
                    try:
                        await check_chat(chat_id)
                    except FloodWait as fw:
                        wait = getattr(fw, "value", None) or getattr(fw, "x", None) or 5
                        wait = min(int(wait), 60)
                        logger.warning("Guard flood-wait: %ss ruka", wait)
                        await asyncio.sleep(wait)
                    except Exception as e:
                        logger.debug("guard check %s error: %s", chat_id, e)
        except Exception as e:
            logger.debug("guard loop error: %s", e)
        await asyncio.sleep(CHECK_INTERVAL)


# ==================== RECON (/vols) ====================

async def describe_participants(chat_id: int | None = None) -> str:
    """VC ke sab participants ka volume/mute status — /vols command ke liye."""
    if chat_id is None:
        chat_id = get_recent_play_room()
    if chat_id is None:
        rooms = get_play_rooms()
        if not rooms:
            return "❌ Koi active VC nahi hai. Pehle `/join <chat_id>` karo."
        chat_id = rooms[0]

    try:
        participants = await call.get_participants(chat_id) or []
    except Exception as e:
        return f"❌ Participants nahi la paya: `{e}`"

    if not participants:
        return f"❌ `{chat_id}` me koi participant nahi mila."

    lines = [f"🎧 **VC `{chat_id}` — Participants:**", ""]
    self_under_attack = False
    for p in participants:
        peer = getattr(p, "peer", None)
        uid = (
            getattr(peer, "user_id", None)
            or getattr(peer, "channel_id", None)
            or "?"
        )
        vol = _volume_percent(p)
        vol_flag = " ⚡(admin-set)" if _flag(p, "volume_by_admin") else ""
        if _flag(p, "is_self", default=False):
            who = "🥊 **SELF — tumhara userbot**"
            if _admin_muted(p) or _flag(p, "volume_by_admin") or vol < _settings["self_volume"]:
                self_under_attack = True
        else:
            who = f"`{uid}`"
        status = ""
        if _admin_muted(p):
            status = " 🔇ADMIN-MUTED"
        elif _is_muted(p):
            status = " 🔇"
        lines.append(f"• {who} — 🔊 **{vol}%**{vol_flag}{status}")

    if self_under_attack:
        lines += [
            "",
            "⚠️ **ATTACK ACTIVE! Tumhare self pe admin flags dik rahe hai.**",
            "👉 `volume_by_admin` / `ADMIN-MUTED` = **attacker ke paas us GC me ADMIN hai**",
            "👉 Proof chahiye to `/attacklog` dekho (time ke saath record hota hai)",
        ]

    lines += [
        "",
        "💡 Attack: `/setvol <user_id> <1-200>` • `/vcmute <user_id>`",
        "💡 200% = Telegram MAX (wahi dushman use karta hai)",
    ]
    return "\n".join(lines)


# ==================== FIGHT TOOLS (/setvol, /vcmute) ====================
# NOTE: Dusre participant pe effect GLOBAL tabhi hota hai jab assistant
# us GC me ADMIN ho. Warna Telegram sirf local playback change karta hai.

async def _get_input_call(chat_id: int):
    """Us chat ka current group call resolve + cache."""
    if chat_id in _igc_cache:
        return _igc_cache[chat_id]

    from pyrogram.raw import functions
    from pyrogram.raw.types import InputGroupCall

    peer = await assistant.resolve_peer(chat_id)
    gc = None
    try:
        full = await assistant.invoke(functions.channels.GetFullChannel(channel=peer))
        gc = full.full_chat.call
    except Exception:
        try:
            res = await assistant.invoke(functions.messages.GetFullChat(chat_id=peer))
            gc = res.full_chat.call
        except Exception:
            gc = None
    if gc is None:
        raise RuntimeError("Is chat me active voice chat nahi mila")

    igc = InputGroupCall(id=gc.id, access_hash=gc.access_hash)
    _igc_cache[chat_id] = igc
    return igc


def _drop_input_call(chat_id: int) -> None:
    _igc_cache.pop(chat_id, None)


async def set_user_volume(chat_id: int, user_id: int, percent: int, _retry: bool = True):
    """
    Dusre participant ka volume set karo (percent 1-200).
    Assistant us GC me ADMIN ho to SABKO wahi volume sunai dega (global attack),
    warna sirf assistant ke liye local change hoga.
    """
    from pyrogram.raw import functions

    percent = max(1, min(200, int(percent)))
    try:
        igc = await _get_input_call(chat_id)
        peer = await assistant.resolve_peer(int(user_id))
        await assistant.invoke(
            functions.phone.EditGroupCallParticipant(
                call=igc,
                participant=peer,
                volume=percent * VOL_MULT,
            )
        )
        return True, "OK"
    except Exception as e:
        _drop_input_call(chat_id)
        if _retry:
            return await set_user_volume(chat_id, user_id, percent, _retry=False)
        return False, str(e)


async def set_user_muted(chat_id: int, user_id: int, muted: bool, _retry: bool = True):
    """
    Dusre participant ko VC me mute/unmute (ADMIN rights chahiye).
    Yehi "mic glitch" attack hai jo dushman hamare userbot pe karta hai.
    """
    from pyrogram.raw import functions

    try:
        igc = await _get_input_call(chat_id)
        peer = await assistant.resolve_peer(int(user_id))
        await assistant.invoke(
            functions.phone.EditGroupCallParticipant(
                call=igc,
                participant=peer,
                muted=bool(muted),
            )
        )
        return True, "OK"
    except Exception as e:
        _drop_input_call(chat_id)
        if _retry:
            return await set_user_muted(chat_id, user_id, muted, _retry=False)
        return False, str(e)
