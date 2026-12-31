import numpy as np
from audio_engine import get_audio_levels, VOLUME_LEVELS, BASS_LEVELS, TREBLE_LEVELS
from room_state import get_room, get_recent_play_room

def make_silent_frame(size=3840):
    return np.zeros(size // 2, dtype=np.int16).tobytes()


# ==================== 🦁 BEAST MODE (DEEP MALE VOICE) ====================

def _iir_lowpass(x, alpha):
    """Ek-pole IIR lowpass — vectorized nahi ho sakta, par fast hai."""
    out = np.empty_like(x)
    prev = 0.0
    for i in range(len(x)):
        prev = alpha * prev + (1.0 - alpha) * x[i]
        out[i] = prev
    return out


def _beastify(mixed):
    """
    🔥🔥🔥 BEAST MODE — DEEP MALE VOICE ENGINE 🔥🔥🔥

    Dushman ka bot kyu "tagda" lagta hai? Uski awaaz me low-frequency
    energy zyada hoti hai (analysis me unka bass 7.2% vs hamara 4.6%).
    Bass-heavy awaaz same level pe bhi HEAVIER/LOUDER lagti hai.

    Ye engine:
      1) Subharmonic (octave-down) layer add karta hai — awaaz 1 octave DEEP,
         male "growl" type feel (bade DJ/voice-changer jaisa tagda effect)
      2) Voice fundamental (80-1000Hz) ka bass stack
      3) RMS same rehta hai (ULTRA push kar deta hai) — par sound HEAVIER
    """
    x = mixed.astype(np.float64)

    # 1) Voice fundamental region lowpass (subharmonic ke liye source)
    lp = _iir_lowpass(x, 0.88)

    # 2) Zero-crossing octave-down subharmonic (vectorized flip trick)
    sign = np.sign(lp)
    crossed = np.zeros(len(x), dtype=np.int64)
    crossed[1:] = (np.diff(sign) != 0)
    flip = 1.0 - 2.0 * (np.cumsum(crossed) & 1)
    sub = flip * np.abs(lp)

    # 3) Sub ke steps smooth karo (warna machine-gun jaisa lagta)
    sub = _iir_lowpass(sub, 0.85)

    # 4) Deep stack: original + subharmonic (deep growl) + bass
    return (x + 0.85 * sub + 0.45 * lp).astype(np.float32)


def _defizz(x):
    """
    Square-wave clipping ke baad high-frequency "hash/fizz" aata hai
    jisse awaaz THIN/kharsh lagti hai. Ise halka kaato — energy
    low-mids me shift hoti hai → awaaz HEAVY/DEEP lagti hai.
    """
    return _iir_lowpass(x, 0.5)

def _soft_compress(x, threshold_db=-18.0, ratio=8.0):
    """
    Soft-knee compressor (vectorized, fast).
    Loud parts ko squeeze karta hai taaki average loudness upar aaye.
    """
    thr = 32767.0 * (10.0 ** (threshold_db / 20.0))
    ax = np.abs(x)
    above = ax > thr
    if not np.any(above):
        return x
    out = x.copy()
    out[above] = np.sign(x[above]) * (thr + (ax[above] - thr) / ratio)
    return out

def _loudness_maximize(x, loudness, drive, ultra=False):
    """
    FIGHT LOUDNESS MAXIMIZER:
      1) Drive saturation (harmonics add karta hai -> perceived loudness up)
      2) Compression (dynamic range squash)
      3) RMS loudness normalization (average loudness ko ~40% full-scale tak push)
      4) Brickwall limiter (0.98 full scale — VC me sabse zyada possible)
    Isse audio hamesha MAX loud play hota hai chahe input kitna bhi soft ho.

    🔥🔥 ULTRA MODE (physical maximum):
      Normal engine frames ka RMS max 50% tak le jaata hai (aur doosri
      normalize se WAPAS neeche khinch deta hai — pull-down bug).
      Dushman ke bot ~100% RMS pe chalte hain isliye wo 2x loud lagte hain.
      ULTRA: RMS ko 99% tak PUSH karta hai — kabhi pull-down NAHI karta.
      Square-wave territory — PCM ka absolute maximum. Isse upar koi nahi ja sakta.
    """
    # 1) Drive saturation — extra harmonics = zor se sunai deta hai
    if drive > 0:
        drive_amount = 1.0 + (drive / 100.0) * 10.0
        x = np.tanh(x / 32768.0 * drive_amount) * 32767.0

    # 🔥🔥🔥 ULTRA MODE — PHYSICAL MAXIMUM 🔥🔥🔥
    if ultra:
        target_rms = 32767.0 * 0.99
        rms = np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-6
        if rms < target_rms:
            # Sirf UPAR push karo — kabhi neeche nahi
            # (normal mode ka doosra normalize loud audio ko ghata deta hai)
            x = np.clip(x * (target_rms / rms), -32767.0, 32767.0)
        return x

    # 2) Compression — dynamic range squash
    x = _soft_compress(x, threshold_db=-20.0, ratio=10.0)

    # 3) RMS loudness normalization — yehi asli "glitch" hai
    rms = np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-6
    target_rms = 32767.0 * (0.20 + 0.30 * (loudness / 100.0))  # up to 50% RMS = max loud
    x = x * (target_rms / rms)

    # 4) Final push — hard brickwall at 98% full scale (VC ka absolute max)
    x = np.clip(x, -32767.0 * 0.98, 32767.0 * 0.98)
    # Doosri baar normalize taaki limiter ke baad bhi RMS zyada se zyada ho
    rms2 = np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-6
    x = np.clip(x * (target_rms / rms2), -32767.0 * 0.98, 32767.0 * 0.98)
    return x

def process_audio(raw_frames, force=False):
    if not raw_frames:
        return b""

    # force=True → mute-check skip (BED mode ke frames ke liye)
    if not force:
        active_chat = get_recent_play_room()
        room = get_room(active_chat) if active_chat else None
        if room and room.muted:
            return make_silent_frame(len(raw_frames[0]))

    frame_len = len(raw_frames[0]) // 2
    mixed = np.zeros(frame_len, dtype=np.float32)

    for frame in raw_frames:
        samples = np.frombuffer(frame, dtype=np.int16).astype(np.float32)
        min_len = min(frame_len, len(samples))
        mixed[:min_len] += samples[:min_len]

    # Get levels
    levels = get_audio_levels()
    volume_mult = levels["volume_multiplier"]
    bass_blend = levels["bass_blend"]
    treble_blend = levels["treble_blend"]
    loudness = levels.get("loudness", 0)
    drive = levels.get("drive", 0)
    ultra = levels.get("ultra", False)
    beast = levels.get("beast", False)

    # 🔥🔥🔥 BEAST MODE — DEEP MALE VOICE 🔥🔥🔥
    # (bass/treble se PEHLE — subharmonic layer + deep stack)
    if beast:
        mixed = _beastify(mixed)

    # Bass boost (IIR low-pass)
    if bass_blend > 0:
        lp_alpha = 0.85
        lp_filtered = np.zeros_like(mixed)
        prev_lp = 0.0
        for i in range(len(mixed)):
            lp_filtered[i] = lp_alpha * prev_lp + (1.0 - lp_alpha) * mixed[i]
            prev_lp = lp_filtered[i]
        mixed = mixed + bass_blend * lp_filtered

    # Treble boost (IIR high-pass)
    if treble_blend > 0:
        hp_alpha = 0.9
        hp_filtered = np.zeros_like(mixed)
        prev_in = 0.0
        prev_out = 0.0
        for i in range(len(mixed)):
            curr = mixed[i]
            hp_filtered[i] = hp_alpha * (prev_out + curr - prev_in)
            prev_in = curr
            prev_out = hp_filtered[i]
        mixed = mixed + treble_blend * hp_filtered

    # Volume scaling and saturation
    mixed = np.tanh(mixed / 32768.0 * volume_mult) * 32767.0

    # 🔥 BEAST de-fizz: square clipping ka high hash kaato → HEAVY feel
    if beast:
        mixed = _defizz(mixed)

    # ============ FIGHT LOUDNESS MAXIMIZER ============
    if loudness > 0:
        mixed = _loudness_maximize(mixed.astype(np.float32), loudness, drive, ultra=ultra)
    # ===================================================

    mixed = np.clip(mixed, -32767, 32767)
    return mixed.astype(np.int16).tobytes()
