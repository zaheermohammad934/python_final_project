"""
fighters.py

The boxers: loading characters and animations, and making them move.
"""

import math
import os
import random
import re

from panda3d.core import ClockObject, ColorAttrib, MaterialAttrib

from direct.actor.Actor import Actor
from direct.task.TaskManagerGlobal import taskMgr

from design import (ANIM_BLEND_TIME, ANIM_FILES, CHARACTER_BRIGHTNESS, CHARACTER_HEIGHT,
                    CHAR_DIR, CPU_FIGHTER, FACE_OFFSET, FLAT_MATERIALS, HIT_ANIM_SPEED, HOME_X,
                    KO_ANIM_SPEED, LUNGE, MODEL_BRIGHTNESS, MODEL_EXT, PUNCH_ANIM_SPEED,
                    PUNCH_NAMES, RECOIL)
from shapes import panda_path


# ------------------------------------------------------------ fighter models
class ActorModel:
    """Realistic animated character loaded from .glb files."""

    def __init__(self, parent, char_path, anim_paths, tint=None):
        # allowAsyncBind=False: by default Panda3D loads the animations in the background, and
        # until they arrive the boxer stands in a T shape. Load them all now instead.
        self.actor = Actor(panda_path(char_path),
                           {k: panda_path(v) for k, v in anim_paths.items()},
                           allowAsyncBind=False)
        try:
            self.actor.bindAllAnims(allowAsyncBind=False)
        except Exception as exc:
            print("[model] could not load the animations up front:", exc)
        self.pivot = parent.attachNewNode("pivot")
        self.pivot.setH(FACE_OFFSET)
        self.actor.reparentTo(self.pivot)
        bounds = self.actor.getTightBounds()
        if bounds and bounds[0] is not None:
            mn, mx = bounds
            height = mx.z - mn.z
            if height > 0.001:
                s = CHARACTER_HEIGHT / height
                self.actor.setScale(s)
                self.actor.setZ(-mn.z * s)
        # The arena lights are strong, so a lit white/textured model gets blown out (and then
        # glows from the bloom filter). Dim it; change MODEL_BRIGHTNESS if it is too dark/bright.
        b = MODEL_BRIGHTNESS
        own = {k.lower(): v for k, v in CHARACTER_BRIGHTNESS.items()}
        name = split_gender(character_name(char_path))[0].lower()
        b = own.get(name, b)                    # this character's own brightness, if set
        t = tint or (1, 1, 1, 1)
        self.actor.setColorScale(t[0] * b, t[1] * b, t[2] * b, 1)
        if FLAT_MATERIALS:
            keep_material_colors(self.actor)    # models without textures keep their colours
            self.actor.setMaterialOff(1)        # plain textures + normal lighting
        self.anims = set(anim_paths)
        self.has_win = "win" in self.anims
        try:                                    # diagnostics, shown in the terminal
            tex = self.actor.findAllTextures()
            print(f"[model] {os.path.basename(char_path)}: {tex.getNumTextures()} textures, "
                  f"animations bound: {self.actor.getAnimNames()}, "
                  f"joints: {len(self.actor.getJoints())}")
            if not self.actor.getAnimNames():
                print("[model] WARNING: no animations attached - re-download the animations "
                      "from Mixamo as FBX *With Skin* and convert them again.")
        except Exception as exc:
            print("[model] could not inspect model:", exc)

        # smooth transitions: several animations can play at once, each with a weight
        # (0 = invisible, 1 = full). start() picks a new animation and _blend() fades it in.
        self.actor.enableBlend()
        self.weights = {}                       # animation name -> weight right now
        self.current = None                     # the animation we are fading towards
        self.rate = 1.0                         # game speed (0 during hit stop)
        self.clock = ClockObject.getGlobalClock()
        self.blend_task = f"anim_blend_{id(self)}"
        taskMgr.add(self._blend, self.blend_task)
        self.start("idle", loop=True)

    def speed(self, name):
        """How fast an animation plays (punches and hit reactions are sped up)."""
        if name in PUNCH_NAMES or name in ("super", "finisher"):
            return PUNCH_ANIM_SPEED
        if name == "hit":
            return HIT_ANIM_SPEED
        if name == "ko":
            return KO_ANIM_SPEED
        return 1.0

    def duration(self, name):
        if name not in self.anims:
            return None
        try:
            return float(self.actor.getDuration(name)) / self.speed(name)
        except Exception:
            return None

    def set_rate(self, rate):
        self.rate = rate
        for n in self.anims:
            try:
                self.actor.setPlayRate(rate * self.speed(n), n)
            except Exception:
                pass

    def start(self, name, loop=False, snap=False):
        """snap=True switches at once instead of fading (used for a freshly loaded boxer)."""
        if name not in self.anims:
            return
        self.actor.setPlayRate(self.rate * self.speed(name), name)
        if loop:
            same = name == self.current
            self.actor.loop(name, restart=not same)    # already looping it: just keep going
        else:
            self.actor.play(name)
        self.weights.setdefault(name, 0.0)
        if self.current is None or snap or ANIM_BLEND_TIME <= 0:  # first animation: no fade
            for n in self.weights:
                self.weights[n] = 1.0 if n == name else 0.0
            self._apply_weights()
        self.current = name

    def _blend(self, task):
        """Runs every frame: fades the current animation in and all the others out."""
        if self.current is None or self.weights.get(self.current, 1.0) >= 1.0:
            return task.cont
        step = self.clock.getDt() * self.rate / ANIM_BLEND_TIME
        cur = min(1.0, self.weights[self.current] + step)
        rest = sum(w for n, w in self.weights.items() if n != self.current)
        scale = (1.0 - cur) / rest if rest > 0 else 0.0      # others share what is left
        for n in self.weights:
            self.weights[n] = self.weights[n] * scale
        self.weights[self.current] = cur if rest > 0 else 1.0
        self._apply_weights()
        return task.cont

    def _apply_weights(self):
        for n, w in self.weights.items():
            self.actor.setControlEffect(n, w)

    def destroy(self):
        taskMgr.remove(self.blend_task)
        for call in (self.actor.cleanup, self.actor.removeNode):
            try:
                call()
            except Exception:
                pass
        self.pivot.removeNode()


def keep_material_colors(model):
    """Turning the materials off (FLAT_MATERIALS) would also remove the colour of models that
    have no texture images (their colour lives only in the material) - they would look white.
    So each part first gets its material's colour as a plain colour."""
    try:
        for gnp in model.findAllMatches("**/+GeomNode"):
            node = gnp.node()
            for i in range(node.getNumGeoms()):
                state = node.getGeomState(i)
                if not state.hasAttrib(MaterialAttrib):
                    continue
                mat = state.getAttrib(MaterialAttrib).getMaterial()
                if mat is None:
                    continue
                if mat.hasBaseColor():
                    c = mat.getBaseColor()
                elif mat.hasDiffuse():
                    c = mat.getDiffuse()
                else:
                    continue
                # glTF colours are "linear"; convert so they look like they do in other viewers
                rgb = [max(0.0, min(1.0, float(v))) ** (1 / 2.2) for v in (c[0], c[1], c[2])]
                node.setGeomState(i, state.setAttrib(ColorAttrib.makeFlat((*rgb, float(c[3])))))
    except Exception as exc:
        print("[model] could not keep the material colours:", exc)


def find_file_ci(folder, name):
    """Path of <folder>/<name> ignoring upper/lower case in the file name, or None. (Panda3D
    refuses 'Idle.glb' when asked for 'idle.glb', even on Windows.)"""
    try:
        want = name.lower()
        for f in os.listdir(folder):
            if f.lower() == want:
                return os.path.join(folder, f)
    except OSError:
        pass
    return None




def _folder_model(folder):
    """The character model inside a character folder: a file named like the folder (pc/pc.glb,
    "Sarah female"/Sarah.glb), else fighter_*.glb, else the first .glb that is not an animation."""
    try:
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(MODEL_EXT))
    except OSError:
        return None
    anim_names = set(ANIM_FILES.values())
    base = os.path.basename(folder)
    wanted = {base.lower(), split_gender(base)[0].lower()}
    for f in files:
        if os.path.splitext(f)[0].lower() in wanted:
            return os.path.join(folder, f)
    for f in files:
        if f.lower().startswith("fighter_"):
            return os.path.join(folder, f)
    rest = [f for f in files if f.lower() not in anim_names]
    return os.path.join(folder, rest[0]) if rest else None


def discover_characters():
    """Boxers you can pick in the menu: assets/characters/<name>/, one folder per boxer with the
    model and its own animations."""
    out = []
    try:
        for d in sorted(os.listdir(CHAR_DIR)):
            m = _folder_model(os.path.join(CHAR_DIR, d))
            if m:
                out.append(m)
                print(f"[characters] {d}: {os.path.basename(m)}")
    except OSError:
        pass
    return out


GENDER_WORDS = ("female", "male")


def split_gender(name):
    """'Sarah female' -> ('Sarah', 'female');  'John_male' -> ('John', 'male');  'Red' -> ('Red', None).
    The word "female" or "male" can be anywhere in the name, separated by spaces, _ - or ()."""
    words = re.findall(r"[^\W_]+", name)
    gender = next((w.lower() for w in words if w.lower() in GENDER_WORDS), None)
    clean = " ".join(w for w in words if w.lower() not in GENDER_WORDS)
    return clean, gender


def character_name(path):
    """The character's folder name, as it is on disk (characters/<name>/model.glb)."""
    return os.path.basename(os.path.dirname(path))


def character_gender(path):
    """'female' / 'male' from the folder name (e.g. 'Sarah female'), or None if it does not say."""
    return split_gender(character_name(path))[1] if path else None


def split_cpu_character(chars):
    """Separate the computer's boxer (the CPU_FIGHTER folder) from the ones players can pick.
    Returns (player characters, computer character or None)."""
    cpu = None
    players = []
    for path in chars:
        folder = os.path.basename(os.path.dirname(path))
        names = (folder.lower(), split_gender(folder)[0].lower())     # "pc" or "pc male"
        if cpu is None and CPU_FIGHTER.lower() in names:
            cpu = path
        else:
            players.append(path)
    if cpu is None and chars:
        names = ", ".join(os.path.basename(os.path.dirname(p)) for p in chars)
        print(f"[characters] The computer's fighter '{CPU_FIGHTER}' was not found (CPU_FIGHTER in "
              f"design.py). Your character folders: {names}")
    if not players:                       # only the computer's boxer exists: let players use it too
        players = list(chars)
    return players, cpu


def character_label(path):
    """The name shown in the menu: 'Sarah female' shows as SARAH (the gender word is hidden)."""
    if not path:
        return "BUILT-IN BOXER"
    name = split_gender(character_name(path))[0]
    return name.replace("_", " ").upper() or "FIGHTER"


class Fighter3D:
    def __init__(self, app, side, who, char_path=None, tint=None):
        self.side = side                  # +1 = left fighter, -1 = right fighter
        self.home_x = -HOME_X * side
        self.who = who
        self.char_path, self.tint = char_path, tint
        self.root = app.render.attachNewNode("fighter_" + who)
        self.root.setPos(self.home_x, 0, 0)
        self.root.setH(90 * side)         # models face -Y; turn them toward each other

        self.stagger_t0 = -10.0
        self.last_punch = None
        self.model = self._load_model()
        self.shown = self.model                 # the boxer on screen (a new one waits hidden)
        self.reveal_task = f"reveal_{who}_{id(self)}"
        self.punch_dur = self.model.duration("punch") or 0.55
        self.hit_dur = self.model.duration("hit") or 0.5
        self.reset()

    def _load_model(self):
        who = self.who
        char, tint = self.char_path, self.tint
        if char is None:
            raise RuntimeError(f"No characters found in {CHAR_DIR}")
        own = os.path.dirname(char)                    # the animations are in the character's folder
        anims = {}
        for k, v in ANIM_FILES.items():
            found = find_file_ci(own, v)               # "Idle.glb" counts as idle.glb
            if found:
                anims[k] = found
        missing = [n for n in ("idle", "punch", "hit", "ko") if n not in anims]
        if not os.path.exists(char):
            raise RuntimeError(f"Character file not found: {char}")
        if missing:
            raise RuntimeError(f"Missing animations for {os.path.basename(char)}: "
                               f"{', '.join(missing)} (put them in the character's folder)")
        return ActorModel(self.root, char, anims, tint)

    def set_character(self, char_path, tint=None):
        """Swap in another boxer (does nothing if it is already the one on screen)."""
        if (char_path, tint) == (self.char_path, self.tint):
            return
        old = (self.char_path, self.tint)
        self.char_path, self.tint = char_path, tint
        try:
            new_model = self._load_model()
        except Exception as e:                   # a broken file must not crash the menu
            print(f"[{self.who}] could not load {os.path.basename(str(char_path))}: {e}")
            self.char_path, self.tint = old
            return
        if self.model is not self.shown:         # switching fast: drop the one still waiting
            taskMgr.remove(self.reveal_task)
            try:
                self.model.destroy()
            except Exception:
                pass
        # The new boxer stays hidden (the old one stays on screen) for a couple of frames, until
        # its animation has really posed it - so it never pops up in a T shape.
        new_model.pivot.hide()
        self.model = new_model
        self.punch_dur = self.model.duration("punch") or 0.55
        self.hit_dur = self.model.duration("hit") or 0.5
        self.reset()
        taskMgr.add(self._reveal, self.reveal_task)

    def _reveal(self, task):
        """Pose the hidden new boxer every frame; after 2 frames show it and remove the old one."""
        try:
            self.model.actor.update(force=True)
        except Exception:
            pass
        if task.frame < 2:
            return task.cont
        self.model.pivot.show()
        if self.shown is not self.model:
            try:
                self.shown.destroy()
            except Exception:
                pass
            self.shown = self.model
        return task.done

    def reset(self):
        self.punch_t0 = None
        self.hit_t0 = None
        self.ko_t0 = None
        self.win_t0 = None
        self.idle_at = None
        self.root.setX(self.home_x)
        self.root.setH(90 * self.side)
        self.root.setZ(0)
        self.model.start("idle", loop=True)

    def do_punch(self, t, kind="normal"):
        """kind: "normal", "super" (SUPER punch) or "finisher" (the knockout punch)."""
        have = getattr(self.model, "anims", ())
        names = [n for n in PUNCH_NAMES if n in have] or ["punch"]
        if len(names) > 1 and self.last_punch in names:
            names = [n for n in names if n != self.last_punch]       # never the same punch twice
        name = random.choice(names)
        if kind == "finisher" and "finisher" in have:
            name = "finisher"
        elif kind in ("super", "finisher") and "super" in have:
            name = "super"
        self.last_punch = name
        self.punch_t0 = t
        self.punch_dur = self.model.duration(name) or self.punch_dur
        self.model.start(name)
        self.idle_at = t + self.punch_dur

    def do_stagger(self, t):
        """Small stumble when the typist makes a mistake."""
        self.stagger_t0 = t

    def do_hit(self, t):
        self.hit_t0 = t
        self.model.start("hit")
        self.idle_at = t + self.hit_dur

    def do_ko(self, t):
        self.ko_t0 = t
        self.idle_at = None
        self.model.start("ko")

    def do_win(self, t):
        """Victory celebration: turn to the camera and celebrate (Tekken style)."""
        self.win_t0 = t
        self.idle_at = None
        self.model.start("win", loop=False)          # plays once, then holds the final pose

    def update(self, t, rate=1.0):
        self.model.set_rate(rate)
        ext = 0.0
        if self.punch_t0 is not None:
            p = (t - self.punch_t0) / self.punch_dur
            if 0 <= p <= 1:
                ext = math.sin(math.pi * p)
        hit = 0.0
        if self.hit_t0 is not None:
            h = (t - self.hit_t0) / 0.5
            if 0 <= h <= 1:
                hit = math.sin(math.pi * h)
        ko_k = 0.0
        if self.ko_t0 is not None:
            ko_k = max(0.0, min(1.0, (t - self.ko_t0) / 0.7))
        stag = 0.0
        sa = t - self.stagger_t0
        if 0 <= sa < 0.35:
            stag = math.sin(math.pi * sa / 0.35)
        self.root.setX(self.home_x + self.side * (LUNGE * ext - RECOIL * hit - 0.5 * ko_k
                                                  - 0.16 * stag))
        if self.idle_at is not None and t >= self.idle_at and self.ko_t0 is None:
            self.idle_at = None
            self.model.start("idle", loop=True)
        wk, wt = 0.0, 0.0
        if self.win_t0 is not None:
            wt = max(0.0, t - self.win_t0)
            u = min(1.0, wt / 0.6)
            wk = u * u * (3 - 2 * u)
        self.root.setH(90 * self.side * (1 - wk))             # turn to face the camera
        bounce = 0.0
        if wk > 0 and not getattr(self.model, "has_win", False):
            bounce = 0.12 * abs(math.sin(wt * 5.0)) * wk       # no victory animation: hop
        self.root.setZ(bounce)





class FighterChoiceMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    # ------------------------------------------------------- boxer choice
    def make_fighter(self, side, who):
        """Create a boxer; a character file that cannot be loaded is reported and dropped from
        the menu, and the next one is tried."""
        while True:
            if who == "me":
                path, tint = (self.chars[self.char_idx] if self.chars else None), None
            else:
                path, tint = self.opp_choice
            try:
                return Fighter3D(self, side, who, path, tint)
            except Exception as e:
                if who == "opp" and path is not None and path == self.cpu_char:
                    print(f"[characters] the computer's boxer could not be loaded: {e}")
                    self.cpu_char = None                      # use a normal boxer instead
                    self.opp_choice = self.pick_opponent()
                    continue
                if path is None or path not in self.chars:
                    raise RuntimeError(str(e))
                print(f"[characters] skipping {os.path.basename(path)}: {e}")
                print("             (this file is broken - re-export it, or delete it from assets)")
                self.chars.remove(path)
                self.char_idx = 0
                self.opp_choice = self.pick_opponent()

    def pick_opponent(self):
        """(model file, tint) for the computer: its own boxer (CPU_FIGHTER) if there is one,
        otherwise a different boxer than yours when possible."""
        if self.cpu_char:
            return self.cpu_char, None
        if not self.chars:
            return None, None
        others = [p for i, p in enumerate(self.chars) if i != self.char_idx]
        if others:
            return random.choice(others), None
        return self.chars[self.char_idx], (0.65, 0.85, 1.1, 1)       # same model, blue tint

    def apply_characters(self):
        me_path = self.chars[self.char_idx] if self.chars else None
        self.fighters["me"].set_character(me_path, None)
        self.fighters["opp"].set_character(*self.opp_choice)
        self.update_hit_delays()
        if self.shown_page in ("cpu", "host", "join", "wait"):
            self.start_select_anim(snap=True)       # the new boxer starts in the pose

    def update_hit_delays(self):
        """When each kind of punch lands (the fist hits about 42% into the animation)."""
        d = self.fighters["me"].model.duration
        punch = d("punch") or 0.55
        sup = d("super") or punch
        fin = d("finisher") or sup
        self.match.hit_delay = 0.42 * punch
        self.match.super_delay = 0.42 * sup
        self.match.finisher_delay = 0.42 * fin

    def start_select_anim(self, snap=False):
        me = self.fighters["me"]
        have = getattr(me.model, "anims", ())
        me.model.start("select" if "select" in have else "idle", loop=True, snap=snap)
