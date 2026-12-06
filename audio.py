"""
audio.py

Sounds: finding your sound files in assets/sounds and playing them.
The game does not create any sounds itself: every sound is a file in that folder.

    punch/                        punch sounds - each hit picks one at random (any file names)
    super.wav                     the impact of a SUPER or knockout punch
    windup.wav                    the arm pulling back before a SUPER or knockout punch
    male hurt/, female hurt/      pain cries when a fighter gets hit
    male yell/, female yell/      fighting yells ("ahhhh!") at SUPER and knockout punches
    background music/             the music (any file name; it loops and starts again from the
                                  beginning at every new match)
    announcer/                    the announcer:
        round_1, round_2 ...      "Round one" ...
        final_round               when both fighters are one win from victory (2 - 2)
        3, 2, 1, fight            the countdown
        ko                        shouted on every knockout
        you_win, you_lose         when the winner starts the victory animation
        <character name>          said when you pick that boxer in the menu: ely, maria,
                                  vanguard ... (the name shown in the menu, any upper/lower case)
"""

import os
import random

from design import (ANNOUNCER_DIR, COUNTDOWN, MUSIC_DIR, MUSIC_FADE_IN,
                    MUSIC_FADE_OUT, MUSIC_VOLUME, ROUNDS_TO_WIN, SOUND_DIR, SOUND_EXTS)
from fighters import character_gender, character_label
from shapes import panda_path


# --------------------------------------------------------------------- app


def find_sound(name, folder=None):
    """Full path of <folder>/<name>.mp3 / .ogg / .wav (folder: assets/sounds), or None."""
    for ext in SOUND_EXTS:
        path = os.path.join(folder or SOUND_DIR, name + ext)
        if os.path.isfile(path):
            return path
    return None


def find_music():
    """The first music file in assets/sounds/background music."""
    if os.path.isdir(MUSIC_DIR):
        files = sorted(f for f in os.listdir(MUSIC_DIR) if f.lower().endswith(SOUND_EXTS))
        if files:
            return os.path.join(MUSIC_DIR, files[0])
    return None


def is_female(char_path):
    """The character's folder name says it: 'Maria female' (no word = male)."""
    return character_gender(char_path) == "female"


def find_voice_folders():
    """Male / female voice folders in assets/sounds:
    "yell" in the name -> fighting yells (yell_male / yell_female), otherwise pain sounds
    (hurt_male / hurt_female)."""
    found = {}
    if os.path.isdir(SOUND_DIR):
        for d in sorted(os.listdir(SOUND_DIR)):
            if not os.path.isdir(os.path.join(SOUND_DIR, d)):
                continue
            low = d.lower()
            kind = "yell" if "yell" in low else "hurt"
            if "female" in low:
                found.setdefault(kind + "_female", os.path.join(SOUND_DIR, d))
            elif "male" in low:
                found.setdefault(kind + "_male", os.path.join(SOUND_DIR, d))
    return found


def find_voice(name):
    """An announcer line: voice_3 is the file assets/sounds/announcer/3.wav."""
    return find_sound(name[len("voice_"):], ANNOUNCER_DIR)


def find_variants(name):
    """Every file for one sound: all files in the folder assets/sounds/<name>/ (any names),
    or the single file assets/sounds/<name>.wav."""
    folder = os.path.join(SOUND_DIR, name)
    if os.path.isdir(folder):
        files = sorted(os.path.join(folder, f) for f in os.listdir(folder)
                       if f.lower().endswith(SOUND_EXTS))
        if files:
            return files
    return [find_sound(name)] if find_sound(name) else []




class AudioMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    # ------------------------------------------------------------- audio
    def setup_audio(self):
        """Load WAV files from assets/sounds. Missing optional files never crash the game."""
        self.sounds = {}
        self.pools = {}
        last_round = 2 * ROUNDS_TO_WIN - 2                 # the round after that is always "Final Round"
        names = (["music", "punch", "super", "windup", "voice_fight", "voice_ko",
                  "voice_final_round", "voice_you_win", "voice_you_lose",
                  "voice_3", "voice_2", "voice_1"]
                 + [f"voice_round_{i}" for i in range(1, last_round + 1)])
        for name in names:
            if name == "music":
                paths = [p for p in [find_music()] if p]
            elif name.startswith("voice_"):
                paths = [p for p in [find_voice(name)] if p]
            else:
                paths = find_variants(name)
            if not paths:
                print(f"[audio] Missing: {name}")
                continue
            pool = []
            for path in paths:
                try:
                    snd = self.loader.loadSfx(panda_path(path))
                    if snd and snd.length() > 0.0:
                        pool.append(snd)
                    else:
                        print(f"[audio] {os.path.basename(path)} could not be played - convert it "
                              "to a .wav or .ogg file")
                except Exception as exc:
                    print(f"[audio] Could not load {os.path.basename(path)}: {exc}")
            if pool:
                self.pools[name] = pool
                self.sounds[name] = pool[0]
                if len(paths) > 1:
                    print(f"[audio] {name}: {len(paths)} variants")
        for key, folder in find_voice_folders().items():          # male / female pain sounds
            files = sorted(os.path.join(folder, f) for f in os.listdir(folder)
                           if f.lower().endswith(SOUND_EXTS))
            pool = []
            for path in files:
                try:
                    snd = self.loader.loadSfx(panda_path(path))
                    if snd and snd.length() > 0.0:
                        pool.append(snd)
                except Exception as exc:
                    print(f"[audio] Could not load {os.path.basename(path)}: {exc}")
            if pool:
                self.pools[key] = pool
                self.sounds[key] = pool[0]
                print(f"[audio] {key}: {len(pool)} sounds from '{os.path.basename(folder)}'")
        print("[audio] loaded:", ", ".join(sorted(self.sounds)) or "nothing")
        self.restart_music()

    def music_target(self):
        return MUSIC_VOLUME if getattr(self, "opts", {}).get("music", True) else 0.0

    def start_music_transition(self, t):
        """Fade the music out, restart it from the top, fade it back in slowly."""
        if t - getattr(self, "music_fade_started", -99.0) < 2.0:
            return                                     # already doing it for this match start
        self.music_fade_started = t
        self.music_fade = dict(t0=t, restart_at=t + MUSIC_FADE_OUT,
                               in_from=t + MUSIC_FADE_OUT, restarted=False)

    def update_music(self, t):
        """Runs every frame while a music transition is going on."""
        fade = getattr(self, "music_fade", None)
        music = self.sounds.get("music") if hasattr(self, "sounds") else None
        if not fade or not music:
            return
        target = self.music_target()
        if t < fade["restart_at"]:                     # fading out
            u = (t - fade["t0"]) / max(0.01, MUSIC_FADE_OUT)
            music.setVolume(target * (1.0 - min(1.0, u)))
            return
        if not fade["restarted"]:                      # back to the beginning, silent
            fade["restarted"] = True
            music.stop()
            music.setLoop(True)
            music.setVolume(0.0)
            music.play()
        u = max(0.0, (t - fade["in_from"]) / max(0.01, MUSIC_FADE_IN))
        if u >= 1.0:
            music.setVolume(target)
            self.music_fade = None
        else:
            music.setVolume(target * u * u)            # starts gently, then rises

    def restart_music(self):
        """Play the music from the beginning (at start-up and when a new match begins)."""
        music = self.sounds.get("music")
        if music:
            music.stop()
            music.setLoop(True)
            music_on = getattr(self, "opts", {}).get("music", True)    # options load after sounds
            music.setVolume(MUSIC_VOLUME if music_on else 0.0)
            music.play()

    def play_sound(self, name, volume=0.8, rate=1.0):
        """rate below 1 plays the sound slower and deeper (used for the SUPER pain cry)."""
        pool = self.pools.get(name)
        if not pool:
            return
        if len(pool) > 2:                          # variants: random, but never the same twice in a row
            snd = random.choice(pool[1:])
            pool.remove(snd)
            pool.insert(0, snd)
        else:
            snd = pool.pop(0)                      # rotate so quick repeats (ting ting) overlap
            pool.append(snd)
        snd.setVolume(volume)
        snd.setPlayRate(rate)
        snd.play()

    def announce_character(self, char_path):
        """The announcer says the boxer's name (assets/sounds/announcer/<name>.wav), if that file
        exists. A new name cuts off the previous one when you click through the boxers quickly."""
        if not char_path or not self.opts.get("announcer", True):
            return
        name = character_label(char_path).lower()
        voices = self.__dict__.setdefault("name_voices", {})
        if name not in voices:                          # load each name the first time it is needed
            snd = None
            path = find_sound(name, ANNOUNCER_DIR)
            if path:
                try:
                    snd = self.loader.loadSfx(panda_path(path))
                    if not snd or snd.length() <= 0.0:
                        snd = None
                except Exception as exc:
                    print(f"[audio] Could not load {os.path.basename(path)}: {exc}")
            else:
                print(f"[audio] No name voice for {name.upper()} (add {name}.wav to {ANNOUNCER_DIR})")
            voices[name] = snd
        playing = getattr(self, "name_voice_playing", None)
        if playing is not None:
            playing.stop()
        snd = voices[name]
        if snd is not None:
            snd.setVolume(1.0)
            snd.play()
        self.name_voice_playing = snd

    def schedule_round_audio(self, n, base):
        """Round n announcement, then 3-2-1 and FIGHT; the times follow COUNTDOWN."""
        self.cues = [(base, "round", n), (base + 2.0, "3", 0), (base + 3.0, "2", 0),
                     (base + 4.0, "1", 0), (base + COUNTDOWN, "fight", 0)]

    def yell_sound(self, who):
        """The fighting yell of this fighter (SUPER and knockout punches): their own voice."""
        return "yell_female" if is_female(self.fighters[who].char_path) else "yell_male"

    def hurt_sound(self, who):
        """The pain sound for this fighter: the female or the male voices."""
        return "hurt_female" if is_female(self.fighters[who].char_path) else "hurt_male"

    def round_voice(self, n):
        """Which announcer line starts round n: "Final Round" when both fighters are one win
        from victory, otherwise "Round <n>"."""
        need = ROUNDS_TO_WIN - 1
        if min(self.match.me.wins, self.match.opp.wins) == need:
            return "voice_final_round"
        return f"voice_round_{n}"

    def fire_cue(self, kind, n):
        if not self.opts["announcer"]:
            return                                     # announcer voice switched off
        if kind == "round":
            self.play_sound(self.round_voice(n), 1.0)
        elif kind in ("3", "2", "1", "fight"):
            self.play_sound("voice_" + kind, 1.0)
        elif kind == "ko":
            self.play_sound("voice_ko", 1.0)               # the announcer: "K.O.!"
