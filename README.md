🎙️ Patel VC Fight Bot — ANTI-GLITCH EDITION
=============================================

⚙️ Environment Variables

Railway पर Deploy करने के लिए नीचे दी गई सभी Variables को सेट करें।

```
API_ID=
API_HASH=

BOT_TOKEN=

LOGGER_ID=

MONGO_URI=

OWNER_ID=

STRING_SESSION=

# Optional (anti-glitch defaults)
GLITCH_ENABLED=1        # 0 = guard default OFF
SELF_VOLUME=200        # 1-200 (200 = Telegram MAX)
```

🚀 Deployment Instructions

1. GitHub Repository को Railway से Connect करें।
2. Railway में अपना Project Deploy करें।
3. Railway Dashboard में Variables सेक्शन खोलें।
4. ऊपर दी गई सभी Environment Variables की Values भरें।
5. Deploy / Redeploy करें।

> ⚠️ **IMPORTANT:** `py-tgcalls` version **3.0.1** चाहिए (requirements.txt में pinned है)।
> पुराने 2.0.6 में `record / mute / unmute / send_frame / change_volume_call` exist
> ही नहीं करते — bot deploy होकर crash हो जाएगा।

✅ Bot Started

सभी Variables सही होने पर आपका Patel VC Fight Bot चालू हो जाएगा।

---

🔥 Fight Loudness Commands

```
/loudness <0-100>  – RMS loudness maximize (0=off)
/drive <0-100>     – extra saturation
/ultra on|off      – 🔥 PHYSICAL MAX loudness (RMS 99% — unse ~2x) [default ON]
/beast on|off      – 🦁 DEEP MALE voice (subharmonic — tagda/heavy) [default ON]
/bed on|off        – 🧱 WALL OF SOUND (stream kabhi khamosh nahi — unki awaaz COVER)
/fight on|off      – full fight preset (ek command me sab max: ULTRA + BEAST + glitch guard)
```

---

🧱 BED MODE — WALL OF SOUND (NAYA — "unka awaaz dabane" ka legit tarika)

Tum bolna band karo — stream phir bhi **99% RMS ki deep wall (55Hz rumble)**
bajta rehta hai. Opponent ki awaaz word-gaps me bhi COVER hoti rehti hai.
Psychoacoustic masking — kisi pe attack nahi, tumhara apna stream max pe.

- `/bed on` → constant deep wall + tumhara voice upar se
- Tested: 100% RMS, centroid 161 Hz (bilkul DEEP)
- Silence watchdog BED ke saath apne aap disable ho jaata hai

⚔️ **/attacklog (NAYA — proof system):** Har attack time ke saath record hota hai
(admin-mute / admin volume-set / kick). **`volume_by_admin` / `muted_by_admin`
flag dikhe to pakka wahi ADMIN hai** — bina admin Telegram me kisi ka volume
down karna server-side rule ke wajah se possible NAHI hai. `/vols` bhi attack
active ho to ⚠️ warning dikhata hai.

---

🔥🔥 ULTRA MODE — SABSE ZYADA LOUD (NAYA)

**Problem kya thi:** Purana loudness engine frames ka RMS ~50% pe cap karta tha
(doosri normalize awaaz ko wapas neeche khinch leta tha — pull-down bug).
Dushman ke bot ~100% RMS pe chalte hain → wo **hamesha 2x loud** sunai dete the.

**ULTRA MODE ka jawab:**
- Frames ka RMS **99%** tak push (PCM ka *physical maximum* — isse upar koi bot nahi ja sakta)
- **Kabhi pull-down nahi** — awaaz neeche jaati hi nahi, chahe input kuch bhi ho
- Whisper (1% input) bhi full blast output
- 500000x pre-gain + max drive harmonics (square-wave saturation)

**Full MAX stack (sab kuch ek saath):**

| Layer | Value | Limit |
|---|---|---|
| Frames RMS | **99%** | PCM physical max |
| VC self volume | **200%** | Telegram API max (20000 raw) |
| Glitch guard | ON | volume/mute attack se protection |

= **Tumhara output = Telegram ka absolute ceiling.** Jo bot neeche hai (50% RMS
jaise normal fight bots), tum usse **~2x louder** ho. Aur agar wo bhi max karein,
to barabar — kyunki ceiling se upar koi nahi ja sakta. 🥊

---

🦁 BEAST MODE — DEEP MALE VOICE (NAYA)

Real fight recording ka analysis (dono bot ki awaaz measure ki):
- Dost ka bot: **-3.3 dBFS** RMS (67% — heavy square clipping) + zyada bass → "tagda" lagta hai
- Purana engine: **-5.9 dBFS** RMS (51%) → hamesha kamzor lagta tha

**BEAST + ULTRA ka jawab:**
- Subharmonic (octave-down) layer — awaaz **1 octave DEEP** (male growl)
- Heavy bass stack — tagda/heavy feel
- De-fizz — square clipping ka kharsh high-hash kaata, energy low-mids me
- Bitrate 256k — square/beast waveform better preserve
- **Measured: -0.0 dBFS (99% RMS) = dost ke bot se bhi ~1.5x louder + aur deep**

> 🔊 Perception ka sach: same level pe **bass-heavy awaaz zyada loud/tagda** lagti
> hai. BEAST energy low-mids me daal ke tumhari awaaz HEAVY banata hai — dusre bots
> FIKI lagenge.

♻️ **Rejoin policy (owner ke hisaab se):** Guard ab **REJOIN SIRF KICK/SERVER-CHHEDKHANI
pe** karta hai (bot VC se bahar ho jaye). **Admin mute / admin volume-set pe rejoin
NAHI hota** — bot VC pe hi har second LADTA hai (unmute + volume restore fight-back).
Volume read-back alag hona ya network error = rejoin NAHI (kabhi nahi hota).
Attack nahi = bot seedha VC pe baita rahega. ✅

---

🥊 ANTI-GLITCH FIGHT SYSTEM (NAYA)

**Dushman ke "glitch" ka sach** — wo actually Telegram API attack karte hain:

| Attack | Kya karte hain | Symptom |
|---|---|---|
| Self Volume 200% | Apna volume raw `20000` (MAX) set karte hain | Unki awaaz sabko 2x sunai deti hai |
| Volume-Down | Admin id se tumhare userbot ka volume 1-10% gir dete hain | "Wo bolna start kare to meri awaaz kam ho jaati hai" |
| Force-Mute | `muted=true` laga dete hain | "Mic glitch off — leave/rejoin se theek hota hai" |

**Is bot ka jawab (automatic):**

1. **Self Volume 200%** — har VC join pe + guard loop me. Server sabko tumhari awaaz 2x sunata hai (wahi technique jo wo use karte hain).
2. **Volume Guard** — har second check; koi tumhara volume giraye to turant 200% restore.
3. **Anti Admin-Mute** — admin mute kare to turant `muted=False` + unmute. (Pehle bot khud ko permanently mute kar leta tha — wo suicide bug fix ho gaya.)
4. **Auto-Rejoin** — 60 sec me 3+ attack ho to khud leave+rejoin (participant state reset = full fix). Kick/out detect karne pe bhi auto-rejoin.

**Commands:**

```
/glitch on|off          – anti-glitch system master switch
/volboost <1-200>       – apna VC volume set (200 = MAX = sabko 2x)
/vols [chat_id]         – sab participants ka volume/mute status (recon)
/rejoin                 – sab VCs leave+rejoin (manual glitch fix)
```

⚔️ ATTACK TOOLS (assistant us GC me ADMIN ho to global effect):

```
/setvol <user_id|reply> <1-200>  – kisi participant ka volume girao/badhao
/vcmute <user_id|reply>          – usse VC me mute karwa do
/vcunmute <user_id|reply>        – unmute
```

> Note: /setvol /vcmute GLOBAL tabhi chalenge jab assistant (session wali id)
> us group me admin ho. Warna Telegram sirf local playback change karta hai.

---

📖 Kaise Kaam Karta Hai (Technical)

- `change_volume_call(chat_id, 200)` internally bhejta hai:
  `phone.editGroupCallParticipant(participant=self, muted=False, volume=20000)`
  — ek hi call me self volume 200% + force-mute removal.
  Telegram volume scale: 1–20000 raw, 10000 = 100%, 20000 = 200% (MAX).
- Guard har second `get_participants` se apna state check karta hai:
  volume != target → restore; muted_by_admin → unmute; participant gayab → rejoin.
- Attack counter 60s window me 3+ hua → auto-rejoin (30s cooldown, owner ko notify).
- `/fight on` ab loudness engine + glitch guard dono ON karta hai.

---

Made with ❤️ by PatelGyts — Anti-Glitch Edition
