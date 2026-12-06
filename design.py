"""
DESIGN FILE for Type Fight.

Every setting you might want to tweak lives here: game balance numbers, the computer's speed,
the word lists, colours, file locations, character and camera settings, arena looks,
sounds and menu camera shots.  main.py holds the logic and reads these values.
"""

import math
import os

# ----------------------------------------------------------------- settings
# THE FIGHT: one word at a time floats above your opponent's head. Every word typed correctly is
# a punch. Knock your opponent out to win the round; the first to win ROUNDS_TO_WIN rounds wins.
MAX_HP = 100
WORD_DAMAGE = 6          # damage of one punch (one word)
SUPER_GAIN = 10          # each punch that lands fills the super meter this much (full = 100)
SUPER_MULT = 2.5         # a SUPER punch (when the meter is full) does this many times the damage
# Fast typing: punches are combined so the animations keep up. At up to 90 WPM every word is a
# punch; 91-180 WPM: one punch per 2 words with 2x damage; 181-270: one per 3 words, 3x damage...
WPM_PER_TIER = 90
SPEED_WORDS = 3          # the typing speed is the average of the last 3 words
WORDS_PER_LEVEL = 8      # the words get longer after every this many words you type
ROUNDS_TO_WIN = 3        # the first fighter to win this many rounds (by knockout) wins the match
ROUND_BREAK = 4.0        # seconds from the knockout punch to the next round's countdown
JAB_SPACING = 0.35       # punches take turns: at least this many seconds between two punches
JAB_QUEUE_MAX = 2        # punches that may wait their turn; more than this land straight away
# Countdown before typing starts: 0-2s "ROUND n" announcement, then 3 - 2 - 1 (one per second),
# then FIGHT! at COUNTDOWN seconds. The announcer sounds follow this.
COUNTDOWN = 5
FIGHT_SHOW = 1.0         # seconds FIGHT! stays on screen before the first word appears
MATCH_START_DELAY = 1.2  # seconds after START FIGHT before "Round one" (lets the screen fade in)
GAME_OVER_DELAY = 12.0   # seconds from the final knockout to the end screen (the game shortens
                         # or lengthens this to fit the victory animation)
PORT = 5555              # network port for online matches

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECORDS_FILE = os.path.join(BASE_DIR, "records.json")

# vs-computer: there are no difficulty levels. Your first fight measures your typing speed (the
# computer does not punch back); after that the computer types a little faster than your best.
BOT_AHEAD_WPM = 2        # the computer types this many words per minute faster than you
BOT_MIN_WPM = 5          # never slower than this
BOT_SPEED_SPREAD = 0.10  # each computer word is up to 10% faster or slower (same average)
WORD_LEVEL_OFFSET = 1    # how quickly the words get longer (added to the word level)

WORDS = (
    "fight punch power jab hook glove ring bell round corner champion strong "
    "quick fast swift speed focus guard dodge block strike boxer knock timer "
    "heavy light storm thunder lightning rocket flame iron steel stone river "
    "mountain forest ocean planet silver golden shadow hunter dragon tiger eagle "
    "wolf falcon ninja pirate knight castle bridge window garden market pocket "
    "button candle camera pencil guitar piano coffee pepper butter orange purple "
    "yellow monkey rabbit turtle python coder laptop screen mouse cable signal "
    "energy courage honor battle victory spirit target arrow engine rhythm"
).split()

LONG_WORDS = (
    "championship determination lightweight heavyweight uppercut counterpunch combination "
    "tournament knockout undefeated challenger relentless unstoppable strategy adrenaline "
    "invincible explosive precision endurance dedication confidence discipline momentum "
    "dangerous brilliant powerful spectacular thunderous aggressive magnificent unbeatable"
).split()

GOLD = (1.0, 0.8, 0.25)
WIN_COLOR = (1.0, 0.86, 0.45)   # winning messages: warm champagne gold
RED = (1.0, 0.3, 0.35)
WHITE = (0.95, 0.95, 1.0)


# ---------------------------------------------------------- asset settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(BASE_DIR, "assets")
ANIM_FILES = {"idle": "idle.glb", "punch": "punch.glb", "hit": "hit.glb", "ko": "ko.glb",
              "win": "win.glb",            # win.glb (victory animation) is optional
              "punch2": "punch2.glb", "punch3": "punch3.glb", "punch4": "punch4.glb",  # optional:
                                           # extra punches (picked at random)
              "select": "select.glb",      # optional pose shown on the character-select screen
              "super": "super_punch.glb",  # optional: the SUPER punch (else a normal punch)
              "finisher": "finisher.glb"}  # optional: the knockout punch (else the SUPER punch)
PUNCH_NAMES = ("punch", "punch2", "punch3", "punch4")
FACE_OFFSET = 0            # set to 180 if realistic characters face the wrong way
ANIM_BLEND_TIME = 0.15     # seconds to fade between animations (0 = snap, like before)
PUNCH_ANIM_SPEED = 1.8     # punch animations play this much faster (1 = normal speed)
HIT_ANIM_SPEED = 1.8       # hit-reaction animation speed (1 = normal speed)
KO_ANIM_SPEED = 1.4        # knockout animation speed (1 = normal speed)
JAB_HIT_STOP = 0.02        # seconds the action freezes when a jab lands
VICTORY_PAUSE = 0.5        # seconds between the end of the KO fall and the winner celebrating
CHARACTER_HEIGHT = 1.85    # models are auto-scaled to this many metres
MODEL_BRIGHTNESS = 1.35    # brightness of the boxers: lower (e.g. 1.0) = darker, higher (1.6) = brighter
CHARACTER_BRIGHTNESS = {    # per character (folder name, without "male"/"female"): replaces MODEL_BRIGHTNESS
    # "pc": 0.8,           # example: makes the computer's boxer a bit darker
}
FLAT_MATERIALS = True      # ignore the models' "metal" materials, which look almost black here
AMBIENT_BOOST = 3.0        # extra fill light on the boxers, so they are not dark silhouettes
# Fonts: drop display.ttf (titles, names, banners) and ui.ttf (text, typing) into assets/fonts
# to use your own, e.g. free fighting-game style fonts such as "Teko", "Oswald", "Bebas Neue"
# or "Rajdhani" from Google Fonts. Otherwise the game picks the best font Windows/macOS has.
DISPLAY_FONT_NAMES = ("display.ttf", "display.otf", "impact.ttf", "Impact.ttf", "ariblk.ttf",
                      "Arial Black.ttf", "arialbd.ttf", "Arial Bold.ttf")
UI_FONT_NAMES = ("ui.ttf", "ui.otf", "font.ttf", "bahnschrift.ttf", "seguisb.ttf", "segoeuib.ttf",
                 "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf")

CAM_FOV = 44               # base camera field of view
FIGHT_ZOOM_OUT = 0.6       # fight camera distance: 0 = close, 1 = twice as far (fixed in a match)
VICTORY_ZOOM_OUT = 0.35    # the winner's celebration shot is this much further out again
WORD_HEIGHT = 2.05         # how high above the floor the word floats over your opponent (metres)
WORD_TEXT_SIZE = 0.11      # size of that word on screen
BANNER_SLANT = 0.2         # how far ROUND / 3-2-1 / FIGHT! / K.O. lean forward (0 = upright)
BANNER_NUDGE = 0.5         # moves those texts left to undo the lean (bigger = further left)
USE_BLOOM = True           # bright things glow (skipped automatically if unsupported)
USE_FOG = True             # dark haze that fades the arena into the distance

HOME_X = 0.8      # distance of each boxer from the centre of the ring (metres)
LUNGE = 0.5       # how far the attacker steps in when punching
RECOIL = 0.35     # how far the defender is pushed back


# ------------------------------------------------ colour helpers for the arena skies
def _smooth(a, b, x):
    k = max(0.0, min(1.0, (x - a) / (b - a)))
    return k * k * (3 - 2 * k)


def _hash01(ix, iy):
    return (((ix * 73856093) ^ (iy * 19349663)) % 1009) / 1009.0


def _mix(a, b, k):
    k = max(0.0, min(1.0, k))
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def _dusk_px(u, v):
    """Warm evening sky with a low sun and a few streaks of cloud."""
    g = (v + 1) / 2
    col = _mix((1.0, 0.60, 0.30), (0.10, 0.09, 0.28), (g - 0.28) / 0.65)
    col = _mix(col, (1.0, 0.85, 0.55), math.exp(-((g - 0.32) / 0.07) ** 2) * 0.7)
    sd = math.hypot((u + 0.25) * 1.6, g - 0.38)
    if sd < 0.085:
        col = (1.0, 0.93, 0.70)
    elif sd < 0.40:
        col = _mix(col, (1.0, 0.75, 0.40), 0.5 * (1 - (sd - 0.085) / 0.315))
    cloud = 0.5 + 0.5 * math.sin(u * 11.0 + math.sin(g * 25.0) * 1.5)
    col = _mix(col, (1.0, 0.7, 0.55), 0.18 * cloud * math.exp(-((g - 0.45) / 0.12) ** 2))
    return (col[0], col[1], col[2], 1.0)


def _hell_sky_px(u, v):
    """Black-red sky with a glowing horizon and drifting embers."""
    g = (v + 1) / 2
    col = _mix((0.85, 0.20, 0.04), (0.05, 0.0, 0.02), (g - 0.18) / 0.55)
    col = _mix(col, (1.0, 0.55, 0.12), math.exp(-((g - 0.20) / 0.06) ** 2) * 0.8)
    n = _hash01(int((u + 1) * 220), int(g * 90))
    if n > 0.985 and g > 0.25:
        col = _mix(col, (1.0, 0.7, 0.2), 0.9)
    smoke = 0.5 + 0.5 * math.sin(u * 7.0 + math.sin(g * 18.0) * 2.0)
    col = _mix(col, (0.25, 0.05, 0.04), 0.25 * smoke * _smooth(0.25, 0.6, g))
    return (col[0], col[1], col[2], 1.0)


ARENA_DIR = os.path.join(ASSET_DIR, "arena")     # the arena .glb files go in this folder
SKY_DIR = os.path.join(ASSET_DIR, "sky")         # sky pictures: dusk.jpg, hell.jpg (any picture)

# Your own arenas: put the .glb files in  assets/arena  (see ARENA_DIR).  The part of the file name
# that is matched, and how each model is placed:
#   floor   = height of the surface the boxers stand on, in the model's own units
#   center  = (x, y) of the middle of the fighting area, in the model's own units
#   scale   = how much to enlarge it; heading = turn it (degrees) so nothing blocks the camera
#   sky     = sky picture behind it, fog = (colour, thickness), lights = scene light colours
ARENA_PRESETS = (
    dict(match="chinese", name="ANCIENT ARENA", floor=1.09, center=(-0.2, 1.6), scale=1.3,
         heading=0, inspect_dist=11, sky=_dusk_px, sky_name="dusk", brightness=1.0,
         fog=((0.45, 0.28, 0.20), 0.004),
         lights=dict(amb=(0.22, 0.18, 0.16), key=(0.85, 0.70, 0.50), rimA=(0.95, 0.50, 0.20),
                     rimB=(0.30, 0.40, 0.65), spotA=(0.90, 0.78, 0.60), spotB=(0.80, 0.72, 0.62))),
    dict(match="hell", name="HELL ARENA", floor=0.826, center=(0.0, 0.0), scale=2.6,
         heading=45, inspect_dist=17, sky=_hell_sky_px, sky_name="hell", brightness=1.0,
         fog=((0.30, 0.05, 0.03), 0.004),
         lights=dict(amb=(0.22, 0.12, 0.10), key=(0.85, 0.50, 0.35), rimA=(1.0, 0.35, 0.10),
                     rimB=(0.55, 0.15, 0.20), spotA=(1.0, 0.65, 0.45), spotB=(0.90, 0.50, 0.40))),
)
PLAIN_ARENA = dict(match="", name="PLAIN ARENA", floor=0.0, center=(0.0, 0.0), scale=1.0,
                   heading=0, inspect_dist=9, sky=_dusk_px, sky_name="dusk",
                   brightness=1.0, fog=((0.45, 0.28, 0.20), 0.008), lights=ARENA_PRESETS[0]["lights"])


# ------------------------------------------------ character folders
CHAR_DIR = os.path.join(ASSET_DIR, "characters")
CPU_FIGHTER = "pc"         # folder in assets/characters used by the computer ("pc" or e.g. "pc male")
MODEL_EXT = (".glb", ".gltf")


# ------------------------------------------------ sounds
SOUND_DIR = os.path.join(ASSET_DIR, "sounds")
ANNOUNCER_DIR = os.path.join(SOUND_DIR, "announcer")   # announcer voices: round_1, 3, 2, 1, fight, ko ...
MUSIC_DIR = os.path.join(SOUND_DIR, "background music")   # the music track (any file name)
MUSIC_VOLUME = 0.12
# Going into a fight (same soft fade as between the menus): the music fades out, starts again
# from the top and comes back in slowly.
MUSIC_FADE_OUT = 0.35           # seconds for the music to fade out
MUSIC_FADE_IN = 3.0             # seconds for the music to come back from silent to full


# ------------------------------------------------ credits (CREDITS button on the main menu)
# (heading, lines). The arenas are CC BY 4.0: the title, author, source and licence must be shown.
CREDITS = (
    ("GAME", ("Made by Mohammad Kohistani",)),
    ("CHARACTERS AND ANIMATIONS", (
        "Mixamo by Adobe  -  mixamo.com",
        "All characters and all of their animations",)),
    ("ARENAS", (
        '"Ancient Chinese Arena" by zhuoyi0904  -  '
        'sketchfab.com/3d-models/ancient-chinese-arena-1bb1d60f152f4c9795ec8a411404efdf',
        '"Hell arena" by 3DMAN  -  '
        'sketchfab.com/3d-models/hell-arena-14b8a6e3cba342f5a952ca5488180489',
        "Both licensed under CC BY 4.0  (creativecommons.org/licenses/by/4.0)  -  "
        "resized and placed for this game",)),
    ("ANNOUNCER", (
        'AI voice "Game Announcer" made with Fish Audio  -  '
        'fish.audio/m/aaa871a99a6747e5bb86052525f82ba3',)),
    ("MUSIC", (
        '"Gaming Music" by kiravale  -  pixabay.com/music/video-games-gaming-music-593659  '
        '(Pixabay Content License)',)),
)


# ------------------------------------------------ main menu
GAME_TITLE = ("TYPE", "FIGHT")      # the two lines of the big title (white, then red)
GAME_TAGLINE = "TYPE FAST  //  PUNCH HARD"
MENU_BG = os.path.join(ASSET_DIR, "ui", "menu_background.jpg")   # any picture works (.jpg / .png)
SOUND_EXTS = (".mp3", ".ogg", ".wav")      # checked in this order: your own downloads first
HURT_CHANCE = 1.0          # chance a hit makes the fighter cry out (1.0 = every hit) - keep at 1.0
HURT_VOLUME = 0.7
# Pain sounds by voice: any folder in assets/sounds with "female" in its name is used for female
# fighters, one with "male" in its name for everyone else.
# Folders with "yell" in the name hold fighting yells instead (see YELL_VOLUME below).
# Male / female fighters: put the word in the character's folder name, e.g. "Sarah female" or
# "John male" in assets/characters (the word is not shown in the menu; no word = male).
# Fighting yells ("ahhhh!") for SUPER punches and the knockout punch: any folder in assets/sounds
# with "yell" in its name plus "male" / "female" (e.g. "male yell", "female yell").
YELL_VOLUME = 1.0
# The knockout punch has its own animation (finisher.glb) and a yell, at normal speed.
KO_VOICE_DELAY = 0.7            # seconds after the knockout hit before the announcer says "K.O.!"


# ------------------------------------------------ menu camera
MENU_CAMS = {            # (camera position, look-at point): the ring sits on the right of the screen
    "main": ((0.0, -15.0, 3.6), (-1.7, 0.0, 1.2)),
    "select": ((0.0, -7.6, 1.42), (-1.3, 0.0, 1.03)),
}
# The boxers are lit the same in every arena: with the lights of this arena (its "match" name).
# Set it to None to let every arena light the boxers with its own colours again.
CHARACTER_LIGHTS_FROM = "chinese"
# character-select screen: a picture behind the boxer (instead of the arena) and a round
# platform with light shining up from its bottom edge
SELECT_BG = os.path.join(ASSET_DIR, "ui", "select_background.jpg")
PEDESTAL_RADIUS = 0.85          # metres
PEDESTAL_HEIGHT = 0.24
PEDESTAL_LIGHT_HEIGHT = 1.4     # how high the light from the bottom edge reaches
PEDESTAL_GLOW = (1.0, 0.42, 0.12)   # colour of the lights (orange)
SELECT_POSE_H = 0        # the boxer on the character screen faces straight forward
