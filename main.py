"""
TYPE FIGHT  -  a 3D typing fighting game (Panda3D)

Type the words on screen as fast as you can: every word you finish is a punch. Win the rounds
by knocking out your opponent, either the computer or a friend online.

Install:   py -V:3.13 -m pip install panda3d panda3d-gltf
Run:       py -V:3.13 main.py

How it plays
  * VS COMPUTER  - your first fight measures your typing speed (the computer does not punch
                   back). After that the computer types 2 WPM faster than your best speed, so
                   you have to get faster to win. RESET in the menu measures you again.
  * ONLINE       - host a game and a friend joins with your address (port 5555).
  * SUPER PUNCH  - landing punches fills your super meter; when it is full, the next punch is a
                   SUPER punch (more damage, a yell and a camera move), like the knockout punch.
  * MATCH        - first to 3 round wins; "Final Round" at 2 - 2.

The files
  main.py        the game window: starts everything and runs every frame
  rules.py       the match: words, punches, rounds, the computer's speed, saved records
  design.py      every setting (speeds, sizes, colours, file folders, arenas)
  fighters.py    loading the characters and their animations
  arena.py       the arenas, their sky and the lights
  pedestal.py    the round glowing platform on the character-select screen
  menus.py       the menus and the character / arena selection
  camera.py      the camera and the arena viewer
  hud.py         health bars, super meters and the typing panel
  effects.py     hit sparks, flashes and screen effects
  audio.py       music, punches, voices and the announcer
  shapes.py      2D shapes and textures for the HUD and menus
  network.py     the connection for online games
  anim_viewer.py a separate tool to look at every character's animations

Assets (folder "assets")
  characters/<name>/   one folder per fighter: the model and its animations (idle, punch, hit,
                       ko, win, select ...). Add "male" or "female" to the folder name.
  arena/               arena models;  sky/  sky pictures;  ui/  menu pictures
  sounds/              punches, voices, announcer and music (see audio.py)

Controls: type to fight, BACKSPACE fixes a letter, CTRL+BACKSPACE a whole word, ESC pauses.

Credits (also in CREDITS.txt and on the CREDITS screen of the main menu)
  Characters and animations: Mixamo by Adobe (mixamo.com)
  "Ancient Chinese Arena" by zhuoyi0904 and "Hell arena" by 3DMAN, from Sketchfab,
  licensed under CC BY 4.0 (creativecommons.org/licenses/by/4.0)
  Announcer: AI voice "Game Announcer" made with Fish Audio (fish.audio)
  Music: "Gaming Music" by kiravale, from Pixabay (Pixabay Content License)
"""

import math
import random
import sys

from panda3d.core import AntialiasAttrib, ClockObject, loadPrcFileData

loadPrcFileData("", "window-title Type Fight\n"
                    "win-size 1280 720\n"
                    "framebuffer-multisample 1\n"
                    "multisamples 4\n"
                    "sync-video 1\n"
                    "textures-power-2 none\n"     # keep pictures at full size (no blurry 1024x1024)
                    "model-cache-dir\n"             # no model cache: the cache loses the
                    "model-cache-textures 0\n")     # textures embedded in .glb files (=white)

from direct.showbase.ShowBase import ShowBase

try:
    import gltf                                               # panda3d-gltf
except ImportError:
    gltf = None

from design import (CAM_FOV, DISPLAY_FONT_NAMES, GOLD, HURT_CHANCE, HURT_VOLUME, JAB_HIT_STOP,
                    KO_VOICE_DELAY, MAX_HP, MENU_CAMS, RED, UI_FONT_NAMES, VICTORY_PAUSE, WHITE,
                    YELL_VOLUME)
from rules import GAME_STATES, Match, now
from shapes import make_textures
from arena import Stage, discover_arenas
from effects import Effects, ScreenEffectsMixin
from fighters import (FighterChoiceMixin, discover_characters,
                      split_cpu_character)
from audio import AudioMixin
from hud import HudMixin
from menus import MenuMixin, find_font
from camera import CameraMixin


class BoxingApp(AudioMixin, FighterChoiceMixin, MenuMixin, HudMixin, CameraMixin, ScreenEffectsMixin,
                ShowBase):
    """The game window. The Mixin classes add their methods to it, so each part of
    the game lives in its own file."""
    def __init__(self):
        ShowBase.__init__(self)
        self.disableMouse()
        self.setBackgroundColor(0.01, 0.01, 0.03)
        self.camLens.setFov(CAM_FOV)
        self.render.setAntialias(AntialiasAttrib.MAuto)
        if gltf is not None:
            try:
                gltf.patch_loader(self.loader)
            except Exception:
                pass                                     # newer versions need no patch
        self.clock = ClockObject.getGlobalClock()

        self.font_display = self.load_font(find_font(DISPLAY_FONT_NAMES), "display")
        self.font_ui = self.load_font(find_font(UI_FONT_NAMES), "ui")

        self.match = Match()
        self.setup_audio()

        # visual time (slows down / freezes for hit stop and the KO), camera + effect state
        self.vt = 0.0
        self.hitstop_until = 0.0
        self.slow_until = 0.0
        self.slow_scale = 1.0
        self.shake_t0, self.shake_mag = -10.0, 0.0
        self.fov_t0, self.fov_kick = -10.0, 0.0
        self.cam_x, self.cam_dist = 0.0, 6.6
        self.cine = None
        self.victory = None          # scheduled victory celebration
        self.win_txt_t0 = None
        self.cues = []               # scheduled round-start sounds
        self.flash_t0, self.flash_dur, self.flash_amt, self.flash_rgb = -10.0, 0.2, 0.0, WHITE
        self.red_t0 = -10.0
        self.speed_until = 0.0
        self.hud_hidden = False      # True after the match is won (the HUD steps aside)
        self.paused = False
        self.stage_hold = None
        self.inspecting = False                 # looking around the empty arena (select screen)
        self.insp = dict(yaw=25.0, pitch=18.0, dist=10.0, goal=10.0)
        self.select_yaw, self.select_touched = 0.0, False      # turning the boxer with the mouse
        self.drag = None
        self.opts = dict(music=True, announcer=True, shake=True)
        self.page = "main"           # which menu page is wanted: main / cpu / host / join
        self.shown_page = None       # which one is on screen right now (None = in a fight)
        self.want_page = "main"
        self.fade_t0, self.fade_switched = -10.0, True
        self.slide_t0 = 0.0
        self.menu_index = 0
        self.menu_view = "main"
        self.mcam = [list(MENU_CAMS["main"][0]), list(MENU_CAMS["main"][1])]
        self.prev_state = None
        self.last_msgs = {}
        self.last_stumble = -10.0
        self.skip_reroll = True
        self.chars, self.cpu_char = split_cpu_character(discover_characters())   # CPU_FIGHTER
        self.char_idx = 0
        self.opp_choice = self.pick_opponent()

        self.tex = make_textures()
        self.arenas = discover_arenas()
        self.arena_idx = 0
        self.stage = Stage(self.render, self.loader, self.arenas, self.arena_idx)
        try:
            self.render.setShaderAuto()
        except Exception:
            pass
        self.fx = Effects(self.render, self.tex)

        self.fighters = {"me": self.make_fighter(1, "me"),
                         "opp": self.make_fighter(-1, "opp")}
        self.update_hit_delays()

        self.build_overlays()
        self.register_text_styles()
        self.build_hud()
        self.build_screens()
        self.setup_post()
        t0 = now()
        self.apply_page("main", t0)                 # start on the main menu, fading in
        self.fade_t0, self.fade_switched = t0 - 0.15, True

        self.bar = {k: dict(front=float(MAX_HP), back=float(MAX_HP), target=float(MAX_HP),
                            color=None) for k in ("me", "opp")}
        self.bar_shake = {"me": -10.0, "opp": -10.0}
        self.sup_color = {"me": None, "opp": None}
        self.popups = []
        self.last_state = None
        self.last_words = None

        try:
            self.buttonThrowers[0].node().setKeystrokeEvent("keystroke")
        except Exception:
            pass
        self.accept("keystroke", self.on_keystroke)
        self.accept("backspace", self.on_backspace)
        self.accept("backspace-repeat", self.on_backspace)
        self.accept("control-backspace", self.on_delete_word)          # Ctrl+Backspace
        self.accept("control-backspace-repeat", self.on_delete_word)
        for key in ("arrow_up", "arrow_down", "arrow_left", "arrow_right", "enter"):
            self.accept(key, self.on_nav, [key])
        self.accept("escape", self.on_escape)
        self.accept("mouse1", self.on_mouse_down)
        self.accept("mouse1-up", self.on_mouse_up)
        for key, direction in (("wheel_up", 1), ("wheel_down", -1)):   # wheel forward = zoom in
            self.accept(key, self.on_zoom, [direction])

        self.taskMgr.add(self.tick, "tick")

    # ------------------------------------------------------------- input
    def on_keystroke(self, key):
        if self.paused:
            return
        self.match.key_char(key)

    def on_backspace(self):
        if not self.paused:
            self.match.backspace()

    def on_delete_word(self):
        if not self.paused:
            self.match.delete_word()

    def on_escape(self):
        if self.inspecting:
            self.exit_inspect()
            return
        st = self.match.state
        if st == "menu":
            if self.page == "main":
                self.match.leave()
                self.userExit()
            else:
                self.on_back()
        elif st in ("join", "host_wait", "end"):
            self.on_back()
        else:
            self.resume_game() if self.paused else self.pause_game()

    def pause_game(self):
        if self.paused or self.match.state not in GAME_STATES:
            return
        self.paused = True
        cpu = self.match.pause()
        self.pause_note.setText("The round clock is frozen." if cpu else
                                "Online match: the fight keeps going while this is open.")
        self.pause_node.show()

    def resume_game(self):
        if not self.paused:
            return
        self.paused = False
        self.pause_node.hide()
        d = self.match.resume()
        if d:
            self.shift_times(d)

    def quit_to_menu(self):
        self.paused = False
        self.pause_node.hide()
        self.match.paused_at = None
        self.match.go_menu()

    def shift_times(self, d):
        """After a pause, push every real-time timestamp of the visuals forward by d seconds."""
        for name in ("hitstop_until", "slow_until", "shake_t0", "fov_t0", "flash_t0", "red_t0",
                     "speed_until", "last_stumble"):
            setattr(self, name, getattr(self, name) + d)
        if self.win_txt_t0 is not None:
            self.win_txt_t0 += d
        for k in self.bar_shake:
            self.bar_shake[k] += d
        if self.cine:
            self.cine["t0"] += d
        if self.victory:
            self.victory["t"] += d
        self.cues = [(c[0] + d,) + tuple(c[1:]) for c in self.cues]
        for pop in self.popups:
            pop["t0"] += d
        self.stage.pulse_t0 += d
        self.stage.imp_t0 += d

    # ------------------------------------------------------------- events
    def handle_events(self, t):
        for ev in self.match.drain():
            kind = ev["type"]
            if kind == "reset":
                for f in self.fighters.values():
                    f.reset()
                for b in self.bar.values():
                    b["front"] = b["back"] = b["target"] = float(MAX_HP)
                self.clear_cinematics()
                self.cues = []
                if self.match.state == "menu":                   # new random opponent each time
                    if self.skip_reroll:
                        self.skip_reroll = False
                    else:
                        self.opp_choice = self.pick_opponent()
                        self.apply_characters()
            elif kind == "stumble":
                if t - self.last_stumble > 0.3:                  # typing mistake: you stagger
                    self.last_stumble = t
                    self.fighters["me"].do_stagger(self.vt)
                    self.shake_t0, self.shake_mag = t, 0.025
            elif kind == "round_start":
                if ev["n"] == 1:                                 # a new match: music from the top
                    self.start_music_transition(t)               # (smoothly; once per match start)
                self.schedule_round_audio(ev["n"], self.match.state_t0)
                for f in self.fighters.values():
                    f.reset()
                for b in self.bar.values():                      # full health again
                    b["front"] = b["back"] = b["target"] = float(MAX_HP)
                self.clear_cinematics()
            elif kind == "jab":                                  # a word typed: a punch
                f = self.fighters[ev["attacker"]]
                final = ev.get("final", False)
                f.do_punch(self.vt, "finisher" if final else ("super" if ev["sup"] else "normal"))
                if final or ev["sup"]:                           # the arm pulls back for a big one
                    self.play_sound("windup", 0.9)
                    # the fighter yells as the punch goes out: "HAAH!"
                    self.play_sound(self.yell_sound(ev["attacker"]), YELL_VOLUME)
                if final or ev["sup"]:                           # SUPER / knockout: dolly-in, speed lines
                    self.cine = dict(kind="super", t0=t, dur=1.2, side=f.side)
                    self.speed_until = t + 0.9
                    self.stage.pulse(GOLD, t)
                    self.flash(t, GOLD, 0.24, 0.22)
            elif kind == "jab_hit":                              # the punch lands
                who, sup, final = ev["defender"], ev["sup"], ev.get("final", False)
                fighter = self.fighters[who]
                fighter.do_hit(self.vt)
                big = sup or final
                self.play_sound("super" if big else "punch", 1.0 if big else 0.6)
                if big or random.random() < HURT_CHANCE:         # the fighter cries out in pain
                    self.play_sound(self.hurt_sound(who), HURT_VOLUME)
                self.bar[who]["target"] = float(self.match.side(who).hp)
                self.bar_shake[who] = t
                self.hitstop_until = t + (0.13 if big else JAB_HIT_STOP)
                self.shake_t0, self.shake_mag = t, (0.16 if big else 0.03)
                pos = (fighter.root.getX() + fighter.side * 0.22, 0.0, 1.38)
                self.fx.impact(pos, 1.8 if big else 0.6, gold=big)
                if big:                                          # big hit: FOV kick, light, flash
                    self.fov_t0, self.fov_kick = t, 5.0
                    self.stage.impact(pos, 1.8, (1.0, 0.8, 0.4), t)
                    self.flash(t, GOLD, 0.38, 0.16)
                if who == "me":
                    self.red_t0 = t
                if ev["dmg"]:
                    pos2 = self.world_to_a2d(fighter.root.getX(), 0.0, 2.05)
                    if pos2 is None:
                        pos2 = (-0.55 if who == "me" else 0.55, 0.3)
                    x = max(-1.2, min(1.2, pos2[0]))
                    size = 0.16 if sup else 0.1
                    pop = self.text(self.aspect2d, f"-{ev['dmg']}", (x, pos2[1]), size,
                                    (GOLD if sup else RED) + (1,))
                    self.popups.append(dict(node=pop, t0=t, x=x, z=pos2[1], scale=size))
            elif kind == "ko":                                   # knockout: the round is over
                who = ev["defender"]
                fighter = self.fighters[who]
                fighter.do_ko(self.vt)
                self.bar[who]["target"] = 0.0
                self.cues.append((t + KO_VOICE_DELAY, "ko", 0))  # "K.O.!" just after the hit
                self.hitstop_until = t + 0.1                     # slow motion + KO camera
                self.slow_until = t + 0.1 + 1.0
                self.slow_scale = 0.45
                self.cine = dict(kind="ko", t0=t, who=who, side=fighter.side)
                self.flash(t, WHITE, 0.55, 0.3)
                if ev["final"]:                                  # the match is won: celebrate
                    winner_id = "opp" if who == "me" else "me"
                    # once the KO fall is over, the winner celebrates right away
                    # (+0.7 s because the hit stop and the slow motion make the fall take longer)
                    ko_len = fighter.model.duration("ko") or 1.5
                    wait = ko_len + 0.7 + VICTORY_PAUSE
                    self.victory = dict(t=t + wait, who=winner_id)
                    # the results screen waits until the winner has finished celebrating
                    win_len = self.fighters[winner_id].model.duration("win") or 3.0
                    self.match.over_delay = max(4.0, (t - self.match.result_t0) + wait
                                                + win_len + 1.5)

    # --------------------------------------------------------------- tick
    def tick(self, task):
        t = now()
        dt = min(self.clock.getDt(), 0.1)
        if self.paused:
            if self.match.state not in GAME_STATES or self.match.state == "end":
                self.paused = False                              # the match ended meanwhile
                self.pause_node.hide()
            elif self.match.mode == "cpu":
                return task.cont                                 # frozen while paused
        self.match.update()
        self.update_drag()
        self.update_menu_ui(t, dt)
        self.update_music(t)
        scale = self.current_scale(t)
        self.vt += dt * scale
        self.handle_events(t)
        self.sync_screens(self.match.state)
        if self.cues:
            if self.match.state in ("menu", "join", "host_wait", "end"):
                self.cues = []
            else:
                due = [c for c in self.cues if t >= c[0]]
                if due:
                    self.cues = [c for c in self.cues if t < c[0]]
                    for _, kind, n in due:
                        self.fire_cue(kind, n)
        if self.victory and t >= self.victory["t"]:
            v, self.victory = self.victory, None
            self.start_victory(v["who"], t)
        if self.match.state in GAME_STATES:
            for f in self.fighters.values():
                f.update(self.vt, scale)
        self.fx.update(dt * scale)
        if self.cine and self.cine.get("kind") == "victory":
            if self.stage_hold is None:
                self.stage_hold = t
            self.stage.update(self.stage_hold)           # lights and backdrop stand still
        else:
            self.stage_hold = None
            self.stage.update(t)
        self.update_camera(t, dt)
        self.update_overlays(t)
        if self.win_txt_t0 is not None and self.match.state != "end":
            age = t - self.win_txt_t0
            self.victory_txt.setScale(0.2 * (1.0 + 1.6 * math.exp(-age * 8.0)))
            self.victory_txt.setAlphaScale(min(1.0, age * 4.0))
            self.victory_txt.show()
        else:
            self.victory_txt.hide()
        if self.match.state in GAME_STATES:
            self.update_hud(t, dt)
        return task.cont



def main():
    try:
        app = BoxingApp()
    except RuntimeError as e:                    # no / broken character files
        print()
        print("CANNOT START:", e)
        print("Put at least one character in assets/characters/<name>/ (a fighter_*.glb plus "
              "idle, punch, hit and ko .glb animations), or fighter_*.glb in assets/.")
        sys.exit(1)
    app.run()


if __name__ == "__main__":
    main()
