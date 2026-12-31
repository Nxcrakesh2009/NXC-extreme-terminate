from functools import wraps
from pyrogram import filters
from pyrogram.types import Message
from pyrogram.errors import (
    UserAlreadyParticipant,
    UserNotParticipant,
    ChatAdminRequired,
    ChannelInvalid,
    PeerIdInvalid,
)
import asyncio
import logging
import time

from clients import bot, assistant
from config import LOGGER_ID, OWNER_ID

from db import (
    add_sudoer,
    del_sudoer,
    get_sudoers,
    is_sudoer,
)

from room_state import (
    get_room,
    get_recent_play_room,
    get_play_rooms,
)
from audio_engine import (
    set_volume,
    set_gain,
    set_bass,
    set_treble,
    get_audio_levels,
    set_voice_mode,
    get_voice_mode,
    set_loudness,
    get_loudness,
    set_drive,
    get_drive,
    set_ultra,
    get_ultra,
    set_beast,
    get_beast,
    set_bed,
    get_bed,
)
import bridge
import vc_guard

logger = logging.getLogger(__name__)


# ================= VC JOIN FAILED MESSAGE =================
VC_JOIN_FAIL_MSG = (
    "❌ **VC join failed.**\n\n"
    "**Vc chalu hai kya ye dekho** 👀\n"
    "Ya tumhari id group me join hai? **Join nhi hai to us id ko join krao** — "
    "VC pr nhi, **group me link se join kro** fir command chlao.\n\n"
    "✅ **Vc join ho jayega.**"
)


async def send_vc_join_error(message: Message, error: Exception = None):
    """Send the standard VC-join-failed message with optional error detail."""
    text = VC_JOIN_FAIL_MSG
    if error:
        logger.exception("VC join failed: %s", error)
        text += f"\n\n`{type(error).__name__}: {error}`"
    try:
        await message.reply(text)
    except Exception:
        logger.exception("Failed to send VC join error message")


# ================= VC JOIN WRAPPER =================
def handle_vc_join(func):
    """
    Wrap a command that joins the assistant to a VC.
    On any join-related failure, reply with the Hinglish hint message.
    """
    @wraps(func)
    async def wrapper(client, message, *args, **kwargs):
        try:
            return await func(client, message, *args, **kwargs)
        except UserAlreadyParticipant:
            await message.reply("ℹ️ Assistant already VC me hai.")
        except (UserNotParticipant, ChatAdminRequired,
                ChannelInvalid, PeerIdInvalid) as e:
            await send_vc_join_error(message, e)
        except Exception as e:
            await send_vc_join_error(message, e)
    return wrapper


# ================= OWNER ONLY DECORATOR =================
def owner_only(func):
    @wraps(func)
    async def wrapper(client, message):
        if not message.from_user:
            return
        uid = message.from_user.id
        if uid != OWNER_ID and not await is_sudoer(uid):
            return await message.reply("⛔ Owner/Sudo only")
        return await func(client, message)
    return wrapper


# ================= HELP COMMAND =================
@bot.on_message(filters.command("help"))
async def help_cmd(_, message: Message):
    text = """
🎧 **VC Audio Relay Bot (ULTRA TUNED AUDIO ENGINE)**

━━━━━━━━━━━━━━━━━━
🎙 **Voice Chat Controls**

`/join -100xxxxxxxx` ➜ VC join (chat ID only)
`/joingroup <chat_id | @username | link>` ➜ Join group (no VC)
`/leave` ➜ Leave current VC
`/record` ➜ Start/stop recording
`/listvc` ➜ Show all active VCs

━━━━━━━━━━━━━━━━━━
🎛 **Audio Controls**

`/volume <0-400>`   (default 200)
`/gain <0-150>`     (default 30)
`/bass <0-100>`     (default 10)
`/treble <0-100>`   (default 40)

`/voice female|male|normal`
  • female → sharp, thin (treble 70, bass 5)
  • male   → heavy, bassy (bass 60, treble 15)
  • normal → balanced

🔥 **FIGHT LOUDNESS ENGINE**
`/loudness <0-100>` – RMS loudness maximize (0=off)
`/drive <0-100>` – extra saturation (harmonics = zyada zor)
`/ultra on|off` – 🔥 **PHYSICAL MAX** loudness (RMS 99% — unse ~2x)
`/beast on|off` – 🦁 **DEEP MALE** voice (subharmonic — tagda/heavy)
`/bed on|off` – 🧱 **WALL OF SOUND** (stream kabhi khamosh nahi — unki awaaz COVER)
`/fight on|off` – full fight preset (ek command me sab max)

🥊 **ANTI-GLITCH FIGHT SYSTEM** *(naya)*
`/glitch on|off` – 200% self volume + mute/volume attack guard
`/volboost <1-200>` – apna VC volume set (200 = sabko 2x loud)
`/vols [chat_id]` – sab participants ka volume/mute status dekho
`/attacklog` – ⚔️ **attack history + proof** (kaun kya kiya, kab kiya)
`/rejoin` – sab VCs leave+rejoin (glitch ka manual fix)

⚔️ **ATTACK TOOLS** *(assistant us GC me admin ho to)*
`/setvol <user_id|reply> <1-200>` – kisi ka volume girao/badhao
`/vcmute <user_id|reply>` – admin se mute karwa do
`/vcunmute <user_id|reply>` – unmute

`/mute` / `/unmute`  – master mute/unmute (only command works)

`/automute on|off` – auto‑mute on join

━━━━━━━━━━━━━━━━━━
📊 **Status & Broadcast**

`/status` – show current settings + active VCs
`/broadcast <text>` – send message to all active VCs

━━━━━━━━━━━━━━━━━━
👑 **Sudo Management**

`/sudoadd <user_id>` or reply to user
`/sudodel <user_id>` or reply to user
`/sudolist` – list sudo users

━━━━━━━━━━━━━━━━━━
🚀 **ULTRA HARDWARE-MAXIMIZING SATURATOR IS ACTIVE.**
"""
    await message.reply_text(text)


# ================= VOLUME =================
@bot.on_message(filters.command("volume"))
@owner_only
async def volume_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply("Usage: /volume 0-400")
        level = int(message.command[1])
        if level < 0 or level > 400:
            return await message.reply("❌ Volume Range: 0-400")
        set_volume(level)
        await message.reply(f"🚀 Volume: {level}/400")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /volume 200")


# ================= GAIN =================
@bot.on_message(filters.command("gain"))
@owner_only
async def gain_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply("Usage: /gain 0-150")
        level = int(message.command[1])
        if level < 0 or level > 150:
            return await message.reply("❌ Gain Range: 0-150")
        set_gain(level)
        await message.reply(f"⚡ Gain: {level}/150")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /gain 30")


# ================= BASS =================
@bot.on_message(filters.command("bass"))
@owner_only
async def bass_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply("Usage: /bass 0-100")
        level = int(message.command[1])
        if level < 0 or level > 100:
            return await message.reply("❌ Bass Range: 0-100")
        set_bass(level)
        await message.reply(f"🎚 Bass: {level}/100")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /bass 10")


# ================= TREBLE =================
@bot.on_message(filters.command("treble"))
@owner_only
async def treble_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply("Usage: /treble 0-100")
        level = int(message.command[1])
        if level < 0 or level > 100:
            return await message.reply("❌ Treble Range: 0-100")
        set_treble(level)
        await message.reply(f"✨ Treble: {level}/100")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /treble 40")


# ================= VOICE MODE =================
@bot.on_message(filters.command("voice"))
@owner_only
async def voice_cmd(_, message):
    if len(message.command) < 2:
        current = get_voice_mode()
        return await message.reply(
            f"🎤 Current mode: `{current}`\n"
            "Usage: /voice female | male | normal"
        )
    mode = message.command[1].lower()
    if mode not in ["female", "male", "normal"]:
        return await message.reply("❌ Choose: female, male, normal")
    set_voice_mode(mode)
    settings = get_audio_levels()
    await message.reply(
        f"✅ Voice mode set to `{mode}`\n\n"
        f"• Volume: {settings['volume']}/400\n"
        f"• Gain: {settings['gain']}/150\n"
        f"• Bass: {settings['bass']}/100\n"
        f"• Treble: {settings['treble']}/100"
    )


# ================= STATUS =================
@bot.on_message(filters.command("status"))
@owner_only
async def status_cmd(_, message):
    settings = get_audio_levels()
    play_rooms = get_play_rooms()
    glitch_state = "ON ✅" if vc_guard.is_enabled() else "OFF ❌"
    ultra_state = "ON 🔥" if get_ultra() else "OFF"
    beast_state = "ON 🔥" if get_beast() else "OFF"
    bed_state = "ON 🧱" if get_bed() else "OFF"
    text = (
        f"🎛 **Live Status**\n"
        f"• Volume: {settings['volume']}/400\n"
        f"• Gain: {settings['gain']}/150\n"
        f"• Bass: {settings['bass']}/100\n"
        f"• Treble: {settings['treble']}/100\n"
        f"• Voice mode: `{settings.get('voice_mode','normal')}`\n"
        f"• Loudness: {settings.get('loudness', 0)}/100\n"
        f"• Drive: {settings.get('drive', 0)}/100\n"
        f"• 🔥 ULTRA: {ultra_state}\n"
        f"• 🦁 BEAST: {beast_state}\n"
        f"• 🧱 BED (wall): {bed_state}\n"
        f"• 🥊 Glitch Guard: {glitch_state} (self vol {vc_guard.get_self_volume()}%)\n"
        f"• Active VCs: {len(play_rooms)}"
    )
    if play_rooms:
        text += "\n\n📌 **VCs:**\n" + "\n".join(f"• `{cid}`" for cid in play_rooms)
    await message.reply(text)


# ================= LIST VC =================
@bot.on_message(filters.command("listvc"))
@owner_only
async def listvc_cmd(_, message):
    rooms = get_play_rooms()
    if not rooms:
        return await message.reply("❌ No active VCs.")
    text = "📋 **Active VCs:**\n\n" + "\n".join(f"• `{cid}`" for cid in rooms)
    await message.reply(text)


# ================= BROADCAST =================
@bot.on_message(filters.command("broadcast"))
@owner_only
async def broadcast_cmd(_, message: Message):
    if len(message.command) < 2:
        return await message.reply("Usage: /broadcast <message>")
    msg_text = message.text.split(maxsplit=1)[1]
    rooms = get_play_rooms()
    if not rooms:
        return await message.reply("❌ No active VCs to broadcast.")
    sent = 0
    failed = 0
    status_msg = await message.reply("🔄 Broadcasting...")
    for cid in rooms:
        try:
            await bot.send_message(cid, f"📢 **Broadcast:**\n\n{msg_text}")
            sent += 1
        except Exception as e:
            logger.warning(f"Broadcast to {cid} failed: {e}")
            failed += 1
        await asyncio.sleep(1)
    await status_msg.edit(f"✅ Done – Sent: {sent}, Failed: {failed}")


# ================= LOUDNESS =================
@bot.on_message(filters.command("loudness"))
@owner_only
async def loudness_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply(
                f"🔥 Loudness: {get_loudness()}/100\n"
                "Usage: /loudness 0-100 (0 = off)"
            )
        level = int(message.command[1])
        if level < 0 or level > 100:
            return await message.reply("❌ Loudness Range: 0-100")
        set_loudness(level)
        await message.reply(f"🔥 Loudness Maximizer: {level}/100" if level > 0 else "🔥 Loudness Maximizer: OFF")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /loudness 80")


# ================= BEAST MODE (DEEP MALE VOICE) =================
@bot.on_message(filters.command("beast"))
@owner_only
async def beast_cmd(_, message):
    if len(message.command) < 2:
        state = "ON 🔥" if get_beast() else "OFF"
        return await message.reply(
            f"🦁 **BEAST MODE (Deep Male Voice): {state}**\n\n"
            "Usage: `/beast on` ya `/beast off`\n\n"
            "💡 Subharmonic + bass stack — awaaz DEEP aur TAGDA"
        )
    arg = message.command[1].lower()
    if arg == "on":
        set_beast(True)
        await message.reply(
            "🦁🦁🦁 **BEAST MODE: ON** 🦁🦁🦁\n\n"
            "🔥 Subharmonic engine — awaaz 1 octave **DEEP** (male growl)\n"
            "🎚 Heavy bass stack — tagda/heavy feel\n"
            "🔇 De-fizz — kharsh hash kaata, energy low-mids me\n\n"
            "**Dusre bots ki awaaz ab FIKI lagegi tumhare saamne** 😈\n\n"
            f"💡 Full power ke liye: ULTRA {'ON ✅' if get_ultra() else 'OFF — /ultra on karo'}"
            f" + Glitch Guard {'ON ✅' if vc_guard.is_enabled() else 'OFF — /glitch on karo'}"
        )
    elif arg == "off":
        set_beast(False)
        await message.reply("🦁 BEAST Mode: OFF (normal awaaz)")
    else:
        await message.reply("❌ Use `/beast on` ya `/beast off`")


# ================= BED MODE (WALL OF SOUND) =================
@bot.on_message(filters.command("bed"))
@owner_only
async def bed_cmd(_, message):
    if len(message.command) < 2:
        state = "ON 🧱" if get_bed() else "OFF"
        return await message.reply(
            f"🧱 **BED MODE (Wall of Sound): {state}**\n\n"
            "Usage: `/bed on` ya `/bed off`\n\n"
            "💡 Tumhara stream KABHI khamosh nahi hota — opponent ki awaaz "
            "hamesha cover hoti rehti hai"
        )
    arg = message.command[1].lower()
    if arg == "on":
        set_bed(True)
        await message.reply(
            "🧱🧱🧱 **BED MODE: ON — WALL OF SOUND** 🧱🧱🧱\n\n"
            "🔇 Tum bolna band karo — **stream phir bhi 99% RMS deep wall bajta rahega**\n"
            "🎭 Opponent ki awaaz ke word-gaps bhi COVER ho jaate hain\n"
            "📢 Listener ke kaan me HAMESHA tumhari heavy presence\n\n"
            "**Unka awaaz dabaane ka legit tarika — masking!**\n"
            "⚠️ Constant deep sound chalega (55Hz rumble) — /bed off se band"
        )
    elif arg == "off":
        set_bed(False)
        await message.reply("🧱 BED Mode: OFF (sirf tumhara voice broadcast hoga)")
    else:
        await message.reply("❌ Use `/bed on` ya `/bed off`")


# ================= ATTACK LOG (PROOF SYSTEM) =================
@bot.on_message(filters.command("attacklog"))
@owner_only
async def attacklog_cmd(_, message):
    log = vc_guard.get_attack_log()
    if not log:
        return await message.reply(
            "✅ **Koi attack detect nahi hua (abhi tak).**\n\n"
            "💡 Jab dushman attack karega (admin mute/volume-set/kick), "
            "yahan time ke saath record hoga."
        )
    lines = ["⚔️ **Attack Log (naye pehle, max 50):**", ""]
    for ts, cid, kind, detail in log[:20]:
        t = time.strftime("%H:%M:%S", time.localtime(ts))
        extra = f" — {detail}" if detail else ""
        lines.append(f"• `{t}` — {kind} — `{cid}`{extra}")
    lines += [
        "",
        "⚠️ **ADMIN-MUTE / ADMIN VOLUME-SET dikhe = attacker ke paas us GC me ADMIN hai**",
        "💡 Bina admin volume-down Telegram me possible NAHI hai — agar log me",
        "   admin flag ke bina tumhara volume gir raha hai to perception/masking",
        "   hai (unka stream constant/loud hai), attack nahi.",
    ]
    await message.reply("\n".join(lines))


# ================= ULTRA MODE (PHYSICAL MAX LOUDNESS) =================
@bot.on_message(filters.command("ultra"))
@owner_only
async def ultra_cmd(_, message):
    if len(message.command) < 2:
        state = "ON 🔥" if get_ultra() else "OFF"
        return await message.reply(
            f"🔥 **ULTRA MAX LOUDNESS: {state}**\n\n"
            "Usage: `/ultra on` ya `/ultra off`\n\n"
            "💡 99% RMS = PCM ka physical maximum — koi bot isse upar nahi ja sakta"
        )
    arg = message.command[1].lower()
    if arg == "on":
        set_ultra(True)
        await message.reply(
            "🔥🔥🔥 **ULTRA MODE: ON** 🔥🔥🔥\n\n"
            "⚡ Pre-gain: 500000x (square-wave saturation)\n"
            "💥 RMS: 99% — **PCM ka PHYSICAL MAXIMUM**\n"
            "🎚 Drive: 100 (max harmonics)\n"
            "🚫 Pull-down BUG fix — ab awaaz kabhi neeche nahi jaaygi\n\n"
            "**Normal fight bots 50% RMS pe chalte hain — ab tum unse ~2x louder ho!**\n"
            "⚠️ Audio heavy distorted hoga — fight ka dhandha hai 😈\n\n"
            f"💡 Iske sath Glitch Guard: {'ON ✅' if vc_guard.is_enabled() else 'OFF — /glitch on karo'}"
            f" (200% VC volume — full stack!)"
        )
    elif arg == "off":
        set_ultra(False)
        await message.reply("🔥 ULTRA Mode: OFF (normal loudness engine)")
    else:
        await message.reply("❌ Use `/ultra on` ya `/ultra off`")


# ================= DRIVE =================
@bot.on_message(filters.command("drive"))
@owner_only
async def drive_cmd(_, message):
    try:
        if len(message.command) < 2:
            return await message.reply(
                f"⚡ Drive: {get_drive()}/100\n"
                "Usage: /drive 0-100 (extra saturation)"
            )
        level = int(message.command[1])
        if level < 0 or level > 100:
            return await message.reply("❌ Drive Range: 0-100")
        set_drive(level)
        await message.reply(f"⚡ Drive Saturation: {level}/100")
    except ValueError:
        await message.reply("❌ Only numbers! Example: /drive 60")


# ================= FIGHT MODE (ONE-COMMAND MAX PRESET) =================
@bot.on_message(filters.command("fight"))
@owner_only
async def fight_cmd(_, message):
    if len(message.command) < 2:
        state = "ON" if get_loudness() > 0 else "OFF"
        return await message.reply(f"🥊 Fight Mode: {state}\nUsage: /fight on/off")
    arg = message.command[1].lower()
    if arg == "on":
        set_volume(400)        # volume max
        set_bass(100)          # bass max
        set_treble(100)        # treble max
        set_loudness(100)      # loudness max
        set_drive(70)          # saturation
        set_ultra(True)        # 🔥 RMS 99% — physical max loudness
        set_beast(True)        # 🦁 deep male subharmonic voice
        # 🥊 Anti-glitch guard bhi ON (200% self volume + attack protection)
        await vc_guard.set_enabled(True)
        boosted = await vc_guard.boost_all()
        await message.reply(
            "🥊 **FIGHT MODE: ON (FULL POWER)**\n\n"
            "🔥 Loudness: 100/100 + ULTRA (RMS 99% — physical max)\n"
            "🦁 BEAST: ON (deep male subharmonic voice)\n"
            "⚡ Drive: 70/100\n"
            "🎚 Bass: 100/100\n"
            "✨ Treble: 100/100\n"
            "🚀 Volume: 400/400\n"
            f"🛡 Glitch Guard: ON (self vol {vc_guard.get_self_volume()}%, {boosted} VC boosted)\n"
            "🧱 BED: OFF — chahiye to `/bed on` (wall of sound)\n\n"
            "**MAX LOUD + DEEP + 200% volume — full power ON!** 💪"
        )
    elif arg == "off":
        set_loudness(0)
        set_drive(0)
        set_ultra(False)
        set_beast(False)
        await message.reply("🥊 Fight Mode: OFF (Loudness + ULTRA + BEAST band)")
    else:
        await message.reply("❌ Use on/off.")


# ================= GLITCH SYSTEM (MASTER SWITCH) =================
@bot.on_message(filters.command("glitch"))
@owner_only
async def glitch_cmd(_, message):
    if len(message.command) < 2:
        state = "ON ✅" if vc_guard.is_enabled() else "OFF ❌"
        return await message.reply(
            f"🥊 **Anti-Glitch Fight System: {state}**\n"
            f"🔥 Self Volume: **{vc_guard.get_self_volume()}%** (sab listeners ke liye)\n\n"
            "Usage: `/glitch on` ya `/glitch off`"
        )
    arg = message.command[1].lower()
    if arg == "on":
        await vc_guard.set_enabled(True)
        boosted = await vc_guard.boost_all()
        await message.reply(
            "🥊 **ANTI-GLITCH FIGHT SYSTEM: ON**\n\n"
            f"🔥 Self Volume {vc_guard.get_self_volume()}% — awaaz sabko 2x sunai degi\n"
            "🛡 Admin-mute guard — koi mute kare to turant unmute\n"
            "🔊 Volume guard — awaaz kam kare to turant restore\n"
            "♻️ Attack detect + auto-rejoin (glitch auto-fix)\n"
            f"✅ Boosted VCs: {boosted}\n\n"
            "**Ab dushman ke glitch ka jawab ready hai!** 💪"
        )
    elif arg == "off":
        await vc_guard.set_enabled(False)
        await message.reply("🥊 Anti-Glitch System: OFF")
    else:
        await message.reply("❌ Use `/glitch on` ya `/glitch off`")


# ================= VOLBOOST (SELF VOLUME) =================
@bot.on_message(filters.command("volboost"))
@owner_only
async def volboost_cmd(_, message):
    if len(message.command) < 2:
        return await message.reply(
            f"🔥 Self Volume: **{vc_guard.get_self_volume()}%**\n\n"
            "Usage: `/volboost 1-200`\n"
            "💡 200 = Telegram MAX — sab listeners ko 2x loud"
        )
    try:
        level = int(message.command[1])
    except ValueError:
        return await message.reply("❌ Number chahiye! Example: `/volboost 200`")
    if level < 1 or level > 200:
        return await message.reply("❌ Volume Range: 1-200")
    await vc_guard.set_self_volume(level)
    boosted = await vc_guard.boost_all()
    await message.reply(f"🔥 Self Volume: **{level}%** set!\n✅ Boosted VCs: {boosted}")


# ================= VOLS (RECON — SAB KA VOLUME STATUS) =================
@bot.on_message(filters.command("vols"))
@owner_only
async def vols_cmd(_, message):
    chat_id = None
    if len(message.command) >= 2:
        try:
            chat_id = int(message.command[1])
        except ValueError:
            chat_id = None
    status_msg = await message.reply("🔄 Participants la raha hoon...")
    try:
        text = await vc_guard.describe_participants(chat_id)
    except Exception as e:
        text = f"❌ Error: `{e}`"
    await status_msg.edit(text)


# ================= SETVOL (VOLUME ATTACK TOOL) =================
@bot.on_message(filters.command("setvol"))
@owner_only
async def setvol_cmd(_, message):
    """
    /setvol <user_id> <1-200>   (ya reply karke /setvol <1-200>)
    Assistant us GC me ADMIN ho to sabko wahi volume sunai dega (global),
    warna sirf local change hoga (koi fayda nahi).
    """
    args = message.command[1:]
    target_uid = None
    vol = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target_uid = message.reply_to_message.from_user.id
        if args:
            try:
                vol = int(args[0])
            except ValueError:
                return await message.reply("❌ Volume number me do! Reply + `/setvol 50`")
    elif len(args) >= 2:
        try:
            target_uid = int(args[0])
            vol = int(args[1])
        except ValueError:
            return await message.reply("❌ Usage: `/setvol <user_id> <1-200>`")
    else:
        return await message.reply(
            "Usage:\n"
            "• `/setvol <user_id> <1-200>`\n"
            "• Reply karke `/setvol <1-200>`"
        )

    if vol is None or vol < 1 or vol > 200:
        return await message.reply("❌ Volume Range: 1-200")

    chat_id = get_recent_play_room()
    if chat_id is None:
        rooms = get_play_rooms()
        if not rooms:
            return await message.reply("❌ Koi active VC nahi hai.")
        chat_id = rooms[0]

    ok, err = await vc_guard.set_user_volume(chat_id, target_uid, vol)
    if ok:
        await message.reply(
            f"⚔️ Volume attack: `{target_uid}` → **{vol}%** (`{chat_id}`)\n\n"
            "✅ Ho gaya!\n"
            "⚠️ Note: GLOBAL effect ke liye assistant us GC me **admin** hona chahiye."
        )
    else:
        await message.reply(f"❌ Failed: `{err}`\n\n💡 Assistant us GC me admin hai? /vols se check karo.")


# ================= VCMUTE / VCUNMUTE (MUTE ATTACK TOOL) =================
@bot.on_message(filters.command(["vcmute", "vcunmute"]))
@owner_only
async def vcmute_cmd(_, message):
    """Admin se dusre participant ko VC me mute/unmute (assistant ko admin chahiye)."""
    cmd = message.command[0].lower()
    mute = cmd == "vcmute"
    args = message.command[1:]
    target_uid = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target_uid = message.reply_to_message.from_user.id
    elif args:
        try:
            target_uid = int(args[0])
        except ValueError:
            target_uid = None

    if target_uid is None:
        return await message.reply(
            f"Usage: `/{cmd} <user_id>` (ya reply karke `/{cmd}`)"
        )

    chat_id = get_recent_play_room()
    if chat_id is None:
        rooms = get_play_rooms()
        if not rooms:
            return await message.reply("❌ Koi active VC nahi hai.")
        chat_id = rooms[0]

    ok, err = await vc_guard.set_user_muted(chat_id, target_uid, mute)
    if ok:
        action = "🔇 Muted" if mute else "🔊 Unmuted"
        await message.reply(
            f"⚔️ {action}: `{target_uid}` (`{chat_id}`)\n\n"
            "⚠️ Note: Iske liye assistant us GC me **admin** hona chahiye."
        )
    else:
        await message.reply(f"❌ Failed: `{err}`")


# ================= REJOIN (MANUAL GLITCH FIX) =================
@bot.on_message(filters.command("rejoin"))
@owner_only
async def rejoin_cmd(_, message):
    rooms = get_play_rooms()
    if not rooms:
        return await message.reply("❌ Koi active VC nahi hai. Pehle `/join <chat_id>` karo.")
    status_msg = await message.reply("♻️ Sab VCs rejoin kar raha hoon...")
    done = 0

    # Recorder VC bhi (voice source) — agar chalu hai
    try:
        if get_room(LOGGER_ID):
            if await vc_guard.force_rejoin(LOGGER_ID, "Manual /rejoin", notify=False):
                done += 1
    except Exception:
        pass

    # Sab play VCs
    for cid in rooms:
        if cid == LOGGER_ID:
            continue
        if await vc_guard.force_rejoin(cid, "Manual /rejoin", notify=False):
            done += 1

    await status_msg.edit(f"♻️ Rejoin complete: **{done}** VC(s) — fresh state, 200% volume ✅")


# ================= MUTE =================
@bot.on_message(filters.command("mute"))
@owner_only
async def mute_cmd(_, message):
    chat_id = get_recent_play_room()
    if not chat_id:
        rooms = get_play_rooms()
        if rooms:
            chat_id = rooms[0]
            logger.info(f"No recent play room, using first: {chat_id}")
        else:
            return await message.reply("❌ No active VC to mute.")
    room = get_room(chat_id)
    if room:
        room.force_muted = True
        room.muted = True
    ok = await bridge.mute_vc(chat_id)
    await message.reply("🔇 Muted." if ok else "❌ Mute failed.")


# ================= UNMUTE =================
@bot.on_message(filters.command("unmute"))
@owner_only
async def unmute_cmd(_, message):
    chat_id = get_recent_play_room()
    if not chat_id:
        rooms = get_play_rooms()
        if rooms:
            chat_id = rooms[0]
        else:
            return await message.reply("❌ No active VC to unmute.")
    room = get_room(chat_id)
    if room:
        room.force_muted = False
        room.muted = False
    ok = await bridge.unmute_vc(chat_id, clear_force=True)
    await message.reply("🔊 Unmuted." if ok else "❌ Unmute failed.")


# ================= AUTOMUTE =================
@bot.on_message(filters.command("automute"))
@owner_only
async def automute_cmd(_, message):
    if len(message.command) < 2:
        state = "ON" if bridge.get_automute() else "OFF"
        return await message.reply(f"⚙️ AutoMute: {state}\nUsage: /automute on/off")
    arg = message.command[1].lower()
    if arg == "on":
        bridge.set_automute(True)
        await message.reply("✅ AutoMute enabled.")
    elif arg == "off":
        bridge.set_automute(False)
        await message.reply("✅ AutoMute disabled.")
    else:
        await message.reply("❌ Use on/off.")


# ================= JOIN / RECORD =================
@bot.on_message(filters.command(["record", "join"]))
@owner_only
@handle_vc_join
async def vc_cmd(_, message):
    args = message.text.split(maxsplit=1)
    cmd = message.command[0].lower()
    try:
        if cmd == "record":
            ok = await bridge.join_record_vc()
            if ok:
                return await message.reply("✅ Recorder joined.")
            # If bridge returns False instead of raising, show the hint
            return await send_vc_join_error(message)
        if cmd == "join":
            if len(args) < 2:
                return await message.reply("Usage: /join -100xxxxxxxx")
            chat_id = int(args[1])
            ok = await bridge.join_play_vc(chat_id)
            if ok:
                await message.reply(f"✅ Joined VC: `{chat_id}`")
            else:
                # bridge returned False — likely VC not active / assistant not in group
                await send_vc_join_error(message)
    except Exception as e:
        await send_vc_join_error(message, e)


# ================= HELPER: EXTRACT CHAT ID =================
def _extract_chat_id(result):
    if hasattr(result, "id"):
        return result.id
    if hasattr(result, "chat") and hasattr(result.chat, "id"):
        return result.chat.id
    if hasattr(result, "chats") and result.chats:
        return result.chats[0].id
    raise ValueError("Cannot extract chat ID")


# ================= JOIN GROUP (ONLY JOIN, NO VC) =================
@bot.on_message(filters.command("joingroup"))
@owner_only
async def joingroup_cmd(_, message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        return await message.reply(
            "Usage:\n/joingroup <chat_id> | @username | t.me/joinchat/... | t.me/+..."
        )
    target = args[1].strip()
    chat_id = None
    try:
        if target.lstrip('-').isdigit():
            chat_id = int(target)
            await assistant.join_chat(chat_id)
        elif target.startswith(("https://t.me/joinchat/", "https://t.me/+", "t.me/joinchat/", "t.me/+")):
            result = await assistant.join_chat(target)
            chat_id = _extract_chat_id(result)
        else:
            username = target.lstrip('@')
            result = await assistant.join_chat(username)
            chat_id = _extract_chat_id(result)
    except Exception as e:
        return await message.reply(f"❌ Failed: {e}")
    if chat_id is None:
        return await message.reply("❌ Could not resolve.")
    await message.reply(f"✅ Joined: `{chat_id}`")


# ================= LEAVE =================
@bot.on_message(filters.command("leave"))
@owner_only
async def leave_cmd(_, message):
    await bridge.leave_record_vc()
    await bridge.leave_recent_play_vc()
    await message.reply("✅ Left VC.")


# ================= SUDO HANDLER =================
@bot.on_message(filters.command(["sudoadd", "sudodel", "sudolist"]))
async def sudo_handler(_, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return await message.reply("⛔ Owner only.")
    cmd = message.command[0].lower()
    if cmd == "sudolist":
        sudoers = await get_sudoers()
        if not sudoers:
            return await message.reply("❌ Empty list.")
        text = "📋 Sudo list:\n" + "\n".join(f"• `{uid}`" for uid in sudoers)
        return await message.reply(text)
    uid = None
    if message.reply_to_message and message.reply_to_message.from_user:
        uid = message.reply_to_message.from_user.id
    else:
        if len(message.command) < 2:
            return await message.reply("❌ Missing user ID.")
        uid = int(message.command[1])
    if cmd == "sudoadd":
        await add_sudoer(uid)
        await message.reply(f"✅ Added sudo: `{uid}`")
    elif cmd == "sudodel":
        await del_sudoer(uid)
        await message.reply(f"❌ Removed sudo: `{uid}`")
