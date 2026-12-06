"""
menus.py

Menus and screens: fonts and text, buttons, the main menu, character and arena
select, pause and end screens.
"""

import math
import os
import random
import time

from panda3d.core import (CardMaker, ColorBlendAttrib, SamplerState, TextNode, TextProperties,
                          TextPropertiesManager, TextureStage, TransparencyAttrib)

from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectGui import DirectButton, DirectEntry, DirectFrame
from direct.gui.OnscreenText import OnscreenText

from design import (ASSET_DIR, CREDITS, GAME_TAGLINE, GAME_TITLE, GOLD, MENU_BG, MUSIC_VOLUME,
                    RED, SELECT_BG, SELECT_POSE_H)
from network import local_ip
from rules import GAME_STATES
from shapes import Plate, panda_path, para_pts, poly2d
from fighters import character_label
from pedestal import Pedestal

SELECT_PAGES = ("cpu", "host", "join", "wait")       # the pages with your boxer on the right


def font_dirs():
    dirs = [os.path.join(ASSET_DIR, "fonts")]
    win = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if win:
        dirs.append(os.path.join(win, "Fonts"))
    dirs += ["C:\\Windows\\Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts",
             "/System/Library/Fonts", "/usr/share/fonts/truetype/dejavu"]
    return dirs


def find_font(names):
    for d in font_dirs():
        for n in names:
            path = os.path.join(d, n)
            if os.path.isfile(path):
                return path
    return None




class MenuMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    def cycle_arena(self, step):
        """Choose where the fight takes place (the arena behind the boxer changes at once)."""
        if len(self.arenas) < 2:
            return
        self.arena_idx = (self.arena_idx + step) % len(self.arenas)
        self.stage.set_arena(self.arena_idx)
        self.update_select_scene()
        if self.inspecting:                                  # step back to see the new arena whole
            self.fit_arena_view()
        self.refresh_menu()

    def cycle_character(self, step):
        if len(self.chars) < 2:
            return
        self.char_idx = (self.char_idx + step) % len(self.chars)
        self.opp_choice = self.pick_opponent()
        self.apply_characters()
        self.refresh_menu()
        self.announce_character(self.chars[self.char_idx])      # "Maria!"

    def submit_bot_wpm(self, text=None):
        """The number typed in the COMPUTER box (1 - 250) becomes the computer's speed."""
        if text is None:
            text = self.speed_entry.get()
        digits = "".join(ch for ch in text if ch.isdigit())
        if digits and int(digits) > 0:
            self.match.set_bot_wpm(int(digits))
        self.speed_entry["focus"] = 0
        self.speed_entry_done_t = time.time()     # this Enter only confirms the number
        self.refresh_menu()

    def press_reset_bot(self):
        """RESET: the first click asks to be sure, the second (within 3 seconds) resets."""
        t = time.time()
        if t - self.reset_armed_t > 3.0:
            self.reset_armed_t = t
            self.reset_item["title"].setText("SURE?")
            self.speed_info.setText("Click RESET again to measure your speed again")
            return
        self.reset_armed_t = -10.0
        self.match.reset_bot()
        self.refresh_menu()

    def load_font(self, path, role):
        if not path:
            print(f"[font] no {role} font found - using Panda's default. Put {role}.ttf in "
                  f"{os.path.join(ASSET_DIR, 'fonts')} to choose one.")
            return None
        try:
            font = self.loader.loadFont(panda_path(path))
            try:
                font.setPixelsPerUnit(96)               # crisper big letters
            except Exception:
                pass
            print(f"[font] {role}: {os.path.basename(path)}")
            return font
        except Exception as exc:
            print(f"[font] could not load {path}: {exc}")
            return None

    # ---------------------------------------------------------- text bits
    def register_text_styles(self):
        mgr = TextPropertiesManager.getGlobalPtr()
        for name, col, underline in (("good", (1.0, 1.0, 1.0, 1), False),         # typed: white
                                     ("bad", (1.0, 0.28, 0.32, 1), False),
                                     ("cur", (1.0, 0.85, 0.25, 1), True),          # next: gold
                                     ("rest", (0.72, 0.66, 0.6, 0.95), False)):    # to do: warm grey
            tp = TextProperties()
            tp.setTextColor(*col)
            if underline:
                tp.setUnderscore(True)
            mgr.setProperties(name, tp)

    def text(self, parent, msg, pos, scale, fg=(1, 1, 1, 1), align=TextNode.ACenter, font=None):
        """Big text uses the display (title) font, small text the UI font, unless told."""
        font = font or (self.font_display if scale >= 0.09 else self.font_ui)
        t = OnscreenText(text=msg, pos=pos, scale=scale, fg=fg, shadow=(0, 0, 0, 1),
                         align=align, parent=parent, mayChange=True, font=font)
        t.setTransparency(TransparencyAttrib.MAlpha)
        return t

    def button(self, parent, label, pos, command):
        extra = {"text_font": self.font_display} if self.font_display else {}
        # colours: normal = dark navy, pressed = deep red, mouse over = red, disabled = grey
        return DirectButton(parent=parent, text=label, text_scale=0.07,
                            text_fg=(1.0, 0.84, 0.4, 1),
                            pos=pos, frameSize=(-0.6, 0.6, -0.045, 0.105), relief=DGG.FLAT,
                            frameColor=((0.05, 0.06, 0.11, 0.92), (0.6, 0.08, 0.12, 1),
                                        (0.82, 0.12, 0.17, 0.97), (0.3, 0.3, 0.3, 1)),
                            command=command, clickSound=None, rolloverSound=None, **extra)


    # ----------------------------------------------------------- screens
    def plate_button(self, parent, label, sub, x, z, w, h, command, scale=0.075,
                     look="normal", index=None, center=False):
        """A clickable slanted plate with a title (and optional small subtitle).
        center=True puts the texts in the middle of the plate instead of on the left."""
        plate = Plate(parent, x, z, w, h)
        plate.set_look(look)
        align = TextNode.ACenter if center else TextNode.ALeft

        def tx(at_h):                     # x of the text at that height (the plate leans right)
            return x + w / 2 + 0.035 * at_h if center else x + 0.09
        title = self.text(parent, label, (tx(0.24), z + h * (0.30 if sub else 0.24)), scale,
                          (1, 1, 1, 1), align, font=self.font_display)
        subtitle = None
        if sub:
            subtitle = self.text(parent, sub, (tx(0.12) + (0 if center else 0.005), z + h * 0.12),
                                 0.03, (0.78, 0.8, 0.9, 1), align, font=self.font_ui)
            title.setPos(tx(0.40), z + h * 0.40)
        btn = DirectButton(parent=parent, frameColor=(0, 0, 0, 0), relief=DGG.FLAT,
                           frameSize=(x, x + w + 0.03, z, z + h), command=command,
                           clickSound=None, rolloverSound=None, pressEffect=0)
        item = dict(plate=plate, title=title, sub=subtitle, btn=btn, base=look, hover=False)

        def enter(_e=None, item=item, index=index):
            item["hover"] = True
            if index is not None:
                self.menu_index = index
            self.refresh_plate(item)

        def leave(_e=None, item=item):
            item["hover"] = False
            self.refresh_plate(item)
        btn.bind(DGG.WITHIN, enter)
        btn.bind(DGG.WITHOUT, leave)
        return item

    def refresh_plate(self, item, selected=None):
        if selected is not None:
            item["base"] = "selected" if selected else item.get("rest", "normal")
        look = item["base"]
        if item["hover"] and look in ("normal",):
            look = "hover"
        item["plate"].set_look(look)

    def toggle_row(self, parent, label, z, key):
        plate = Plate(parent, 0.10, z, 0.88, 0.085, 0.025)
        self.text(parent, label, (0.19, z + 0.024), 0.04, (0.86, 0.9, 1, 1), TextNode.ALeft,
                  font=self.font_ui)
        val = self.text(parent, "", (0.93, z + 0.024), 0.045, GOLD + (1,), TextNode.ARight,
                        font=self.font_display)
        item = dict(plate=plate, val=val, hover=False, base="normal")
        btn = DirectButton(parent=parent, frameColor=(0, 0, 0, 0), relief=DGG.FLAT,
                           frameSize=(0.10, 1.0, z, z + 0.085), clickSound=None,
                           rolloverSound=None, pressEffect=0,
                           command=lambda k=key: self.toggle_opt(k))
        btn.bind(DGG.WITHIN, lambda _e=None, i=item: (i.update(hover=True), self.refresh_plate(i)))
        btn.bind(DGG.WITHOUT, lambda _e=None, i=item: (i.update(hover=False), self.refresh_plate(i)))
        self.opt_rows.setdefault(key, []).append(item)
        return item

    def toggle_opt(self, key):
        self.opts[key] = not self.opts[key]
        self.refresh_menu()
        if key == "music":
            music = self.sounds.get("music")
            if music:
                music.setVolume(MUSIC_VOLUME if self.opts["music"] else 0.0)

    def build_options(self, parent, z0):
        self.text(parent, "OPTIONS", (0.12, z0 + 0.10), 0.034, (0.95, 0.8, 0.4, 1), TextNode.ALeft,
                  font=self.font_ui)
        self.toggle_row(parent, "MUSIC", z0, "music")
        self.toggle_row(parent, "ANNOUNCER VOICE", z0 - 0.115, "announcer")
        self.toggle_row(parent, "SCREEN SHAKE", z0 - 0.23, "shake")

    def page_header(self, parent, title, sub):
        self.text(parent, title, (0.10, 0.80), 0.12, (1, 1, 1, 1), TextNode.ALeft,
                  font=self.font_display)
        poly2d(parent, para_pts(0.10, 0.755, 0.62, 0.012, 0.02, 1, 0.0), (0.85, 0.12, 0.17, 0.99))
        poly2d(parent, para_pts(0.74, 0.755, 0.12, 0.012, 0.02, 1, 0.0), (1.0, 0.82, 0.3, 0.99))
        self.text(parent, sub, (0.11, 0.70), 0.034, (0.78, 0.8, 0.92, 1), TextNode.ALeft,
                  font=self.font_ui)

    def build_menu_background(self):
        """A full-screen picture behind the main menu; it also hides the arena."""
        cm = CardMaker("menu_bg")
        cm.setFrame(-1, 1, -1, 1)
        bg = self.render2d.attachNewNode(cm.generate())
        bg.setBin("background", 5)                     # above the 3D scene, below every menu
        bg.setDepthTest(False)
        bg.setDepthWrite(False)
        self.menu_bg_aspect = None
        tex = None
        if os.path.isfile(MENU_BG):
            try:
                tex = self.loader.loadTexture(panda_path(MENU_BG))
            except Exception as exc:
                print(f"[menu] could not load {MENU_BG}: {exc}")
        if tex:
            tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)   # smooth when shrunk
            tex.setMagfilter(SamplerState.FT_linear)
            tex.setAnisotropicDegree(4)
            bg.setTexture(tex)
            self.menu_bg_aspect = tex.getOrigFileXSize() / max(1, tex.getOrigFileYSize())
        else:
            print(f"[menu] no menu background at {MENU_BG} - using a plain dark colour")
            bg.setColor(0.012, 0.014, 0.035, 1)
        bg.hide()
        self.menu_bg = bg
        self.menu_bg_fit = None
        self.build_embers()

    def build_embers(self, count=110):
        """Glowing sparks drifting up over the menu picture (drawn live, so always sharp)."""
        self.embers_node = self.aspect2d.attachNewNode("menu_embers")
        self.embers_node.setBin("background", 6)          # over the picture, under the menu
        self.embers_node.setDepthTest(False)
        self.embers_node.setDepthWrite(False)
        self.embers_node.setTransparency(TransparencyAttrib.MAlpha)
        self.embers_node.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd,
                                                          ColorBlendAttrib.OIncomingAlpha,
                                                          ColorBlendAttrib.OOne))   # glow adds light
        cm = CardMaker("ember")
        cm.setFrame(-1, 1, -1, 1)
        self.embers = []
        for _ in range(count):
            np = self.embers_node.attachNewNode(cm.generate())
            np.setTexture(self.tex["glow"])
            e = dict(np=np, x=random.uniform(-1, 1), z=random.uniform(-1.1, 1.1),
                     speed=random.uniform(0.04, 0.16), sway=random.uniform(0.01, 0.05),
                     freq=random.uniform(0.4, 1.4), phase=random.uniform(0, 6.3),
                     size=random.uniform(0.004, 0.016) * random.choice((1, 1, 1, 2.2)),
                     bright=random.uniform(0.35, 1.0), flick=random.uniform(2.0, 7.0))
            warm = random.uniform(0, 1)                      # orange ... gold
            e["rgb"] = (1.0, 0.45 + 0.35 * warm, 0.12 + 0.18 * warm)
            np.setScale(e["size"])
            self.embers.append(e)
        self.embers_node.hide()

    def update_embers(self, t, dt):
        aspect = self.getAspectRatio()
        for e in self.embers:
            e["z"] += e["speed"] * dt
            if e["z"] > 1.1:                                 # wrap: start again at the bottom
                e["z"] = -1.1
                e["x"] = random.uniform(-1, 1)
            x = e["x"] * aspect + e["sway"] * math.sin(t * e["freq"] + e["phase"])
            fade = min(1.0, (1.1 - e["z"]) / 0.6) * min(1.0, (e["z"] + 1.1) / 0.3)
            a = e["bright"] * fade * (0.75 + 0.25 * math.sin(t * e["flick"] + e["phase"]))
            e["np"].setPos(x, 0, e["z"])
            e["np"].setColor(e["rgb"][0], e["rgb"][1], e["rgb"][2], max(0.0, a))

    def fit_menu_background(self):
        """Fill the window without stretching the picture (crop the extra edges)."""
        win = self.getAspectRatio()
        if self.menu_bg_aspect is None or win == self.menu_bg_fit:
            return
        self.menu_bg_fit = win
        img = self.menu_bg_aspect
        sx, sy = (1.0, img / win) if win > img else (win / img, 1.0)
        stage = TextureStage.getDefault()
        self.menu_bg.setTexScale(stage, sx, sy)
        self.menu_bg.setTexOffset(stage, (1 - sx) / 2, (1 - sy) / 2)

    # --------------------------------------------- character-select scene
    def build_select_scene(self):
        """Behind the boxer on the set-up pages: a picture (the arena is hidden there) and a
        round glowing platform under his feet."""
        cm = CardMaker("select_bg")
        cm.setFrame(-1, 1, -1, 1)
        bg = self.camera.attachNewNode(cm.generate())     # moves with the camera: always fills it
        bg.setY(90)
        bg.setBin("background", 0)
        bg.setDepthWrite(False)
        bg.setDepthTest(False)
        bg.setLightOff(1)
        bg.setFogOff(1)
        bg.setShaderOff(1)
        self.select_bg_aspect = None
        tex = None
        if os.path.isfile(SELECT_BG):
            try:
                tex = self.loader.loadTexture(panda_path(SELECT_BG))
            except Exception as exc:
                print(f"[menu] could not load {SELECT_BG}: {exc}")
        if tex:
            tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
            tex.setMagfilter(SamplerState.FT_linear)
            bg.setTexture(tex)
            self.select_bg_aspect = tex.getOrigFileXSize() / max(1, tex.getOrigFileYSize())
        else:
            print(f"[menu] no select background at {SELECT_BG} - using a plain dark colour")
            bg.setColor(0.02, 0.018, 0.03, 1)
        bg.hide()
        self.select_bg = bg
        self.select_bg_fit = None
        self.pedestal = Pedestal(self.render, self.tex)
        self.build_select_dots()

    def build_select_dots(self, count=80):
        """Soft glowing specks drifting slowly up over the background picture (behind the
        boxer). They live just in front of the picture, so they move with the camera too."""
        self.select_dots = self.camera.attachNewNode("select_dots")
        self.select_dots.setY(88)
        self.select_dots.setBin("background", 1)
        self.select_dots.setDepthTest(False)
        self.select_dots.setDepthWrite(False)
        self.select_dots.setLightOff(1)
        self.select_dots.setFogOff(1)
        self.select_dots.setShaderOff(1)
        self.select_dots.setTransparency(TransparencyAttrib.MAlpha)
        self.select_dots.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd,
                                                         ColorBlendAttrib.OIncomingAlpha,
                                                         ColorBlendAttrib.OOne))
        cm = CardMaker("select_dot")
        cm.setFrame(-1, 1, -1, 1)
        self.dots = []
        for _ in range(count):
            np = self.select_dots.attachNewNode(cm.generate())
            np.setTexture(self.tex["glow"])
            big = random.random() < 0.18                       # a few large, blurry ones
            d = dict(np=np, x=random.uniform(-0.6, 1.0), z=random.uniform(-1.1, 1.1),
                     speed=random.uniform(0.015, 0.06) * (0.6 if big else 1.0),
                     sway=random.uniform(0.005, 0.03), freq=random.uniform(0.2, 0.7),
                     phase=random.uniform(0, 6.3), flick=random.uniform(0.8, 2.5),
                     size=random.uniform(0.035, 0.06) if big else random.uniform(0.006, 0.016),
                     bright=random.uniform(0.12, 0.25) if big else random.uniform(0.35, 0.9))
            warm = random.uniform(0, 1)
            d["rgb"] = (1.0, 0.5 + 0.3 * warm, 0.15 + 0.15 * warm)
            self.dots.append(d)
        self.select_dots.hide()

    def update_select_dots(self, t, dt):
        try:
            hfov, vfov = self.camLens.getFov()
        except Exception:
            return
        d0 = self.select_dots.getY()
        hw = d0 * math.tan(math.radians(hfov) / 2)              # half the view, in metres
        hh = d0 * math.tan(math.radians(vfov) / 2)
        for d in self.dots:
            d["z"] += d["speed"] * dt
            if d["z"] > 1.15:                                    # gone off the top: again below
                d["z"] = -1.15
                d["x"] = random.uniform(-0.6, 1.0)
            x = d["x"] + d["sway"] * math.sin(t * d["freq"] + d["phase"])
            fade = min(1.0, (1.15 - d["z"]) / 0.4) * min(1.0, (d["z"] + 1.15) / 0.3)
            a = d["bright"] * fade * (0.7 + 0.3 * math.sin(t * d["flick"] + d["phase"]))
            d["np"].setPos(x * hw, 0, d["z"] * hh)
            d["np"].setScale(d["size"] * hh)
            d["np"].setColor(d["rgb"][0], d["rgb"][1], d["rgb"][2], max(0.0, a))

    def update_select_scene(self):
        """Set-up pages show the picture and the platform; the arena only in the arena viewer
        and in fights."""
        select = self.shown_page in SELECT_PAGES and not self.inspecting
        for node in (self.select_bg, self.select_dots, self.pedestal):
            (node.show if select else node.hide)()
        root = getattr(self.stage, "root", None)
        if root is not None:
            (root.hide if select else root.show)()

    def fit_select_background(self):
        """Fill the camera's view exactly, without stretching the picture."""
        try:
            hfov, vfov = self.camLens.getFov()
        except Exception:
            return
        d = self.select_bg.getY()
        self.select_bg.setScale(d * math.tan(math.radians(hfov) / 2) * 1.02, 1,
                                d * math.tan(math.radians(vfov) / 2) * 1.02)
        win = self.getAspectRatio()
        if self.select_bg_aspect is None or win == self.select_bg_fit:
            return
        self.select_bg_fit = win
        img = self.select_bg_aspect
        sx, sy = (1.0, img / win) if win > img else (win / img, 1.0)
        stage = TextureStage.getDefault()
        self.select_bg.setTexScale(stage, sx, sy)
        self.select_bg.setTexOffset(stage, (1 - sx) / 2, (1 - sy) / 2)

    def arena_row(self, parent, z):
        """Left panel: the chosen arena; clicking it opens the arena viewer to pick one."""
        self.text(parent, "ARENA", (0.12, z + 0.155), 0.034, (0.95, 0.8, 0.4, 1), TextNode.ALeft,
                  font=self.font_ui)
        item = self.plate_button(parent, "", "SELECT ARENA  -  LOOK AROUND AND CHOOSE", 0.10, z,
                                 0.88, 0.13, self.enter_inspect, 0.055)
        self.arena_rows.append(item)
        return item

    def build_screens(self):
        a2d = self.aspect2d
        self.screens = {}
        self.opt_rows = {}
        self.reset_armed_t = -10.0
        self.arena_rows = []
        self.build_select_scene()

        # ---------- left-hand menu panel (shared by every menu page)
        left = self.a2dLeftCenter.attachNewNode("menu_left")
        self.menu_panel = left.attachNewNode("panel")
        poly2d(self.menu_panel, [(-0.1, -1.1), (1.20, -1.1), (1.50, 1.1), (-0.1, 1.1)],
               (0.012, 0.014, 0.035, 0.84))
        poly2d(self.menu_panel, [(-0.1, -1.1), (1.20, -1.1), (1.32, -0.35), (-0.1, -0.35)],
               (0.1, 0.02, 0.05, 0.22))
        poly2d(self.menu_panel, [(1.20, -1.1), (1.222, -1.1), (1.522, 1.1), (1.50, 1.1)],
               (0.85, 0.12, 0.17, 0.99))
        poly2d(self.menu_panel, [(1.235, -1.1), (1.243, -1.1), (1.543, 1.1), (1.535, 1.1)],
               (1.0, 0.82, 0.3, 0.99))
        self.menu_slide = left.attachNewNode("slide")
        self.pages = {}

        # ---------- MAIN: title and the three options, centred over the menu background
        self.build_menu_background()
        main = a2d.attachNewNode("page_main")                  # screen centre, not the left panel
        self.pages["main"] = main
        self.text(main, GAME_TITLE[0], (0, 0.66), 0.23, (1, 1, 1, 1), font=self.font_display)
        self.text(main, GAME_TITLE[1], (0, 0.40), 0.30, (1.0, 0.27, 0.24, 1),
                  font=self.font_display)
        poly2d(main, para_pts(-0.40, 0.335, 0.80, 0.012, 0.02, 1, 0.0), (1.0, 0.82, 0.3, 0.99))
        self.text(main, GAME_TAGLINE, (0, 0.28), 0.036, (1.0, 0.82, 0.4, 1), font=self.font_ui)
        self.menu_items = []
        for i, (label, sub, page) in enumerate((
                ("PLAY VS. COMPUTER", "SOLO FIGHT  -  THE COMPUTER KEEPS UP WITH YOU", "cpu"),
                ("HOST ONLINE GAME", "CREATE A MATCH FOR A FRIEND", "host"),
                ("JOIN ONLINE GAME", "ENTER A FRIEND'S ADDRESS", "join"))):
            item = self.plate_button(main, label, sub, -0.475, 0.05 - i * 0.215, 0.92, 0.17,
                                     lambda pg=page: self.go_page(pg), 0.08, index=i, center=True)
            item["rest"] = "normal"
            self.menu_items.append(item)
        self.menu_rec = self.text(main, "", (0, -0.78), 0.032, (0.9, 0.85, 0.55, 1),
                                  font=self.font_ui)
        self.menu_msg = self.text(main, "", (0, -0.70), 0.04, RED + (1,), font=self.font_ui)
        self.credits_btn = self.a2dBottomRight.attachNewNode("credits_btn")   # bottom-right corner
        self.plate_button(self.credits_btn, "CREDITS", None, -0.42, 0.05, 0.34, 0.09,
                          lambda: self.go_page("credits"), 0.045, center=True)

        # ---------- CREDITS (over the main menu picture)
        cred = a2d.attachNewNode("page_credits")
        self.pages["credits"] = cred
        self.text(cred, "CREDITS", (0, 0.74), 0.14, (1, 1, 1, 1), font=self.font_display)
        poly2d(cred, para_pts(-0.30, 0.69, 0.60, 0.012, 0.02, 1, 0.0), (1.0, 0.82, 0.3, 0.99))
        z = 0.52
        for heading, lines in CREDITS:
            self.text(cred, heading, (0, z), 0.04, (0.95, 0.8, 0.4, 1), font=self.font_ui)
            z -= 0.075
            for line in lines:
                self.text(cred, line, (0, z), 0.032, (0.9, 0.92, 1, 1), font=self.font_ui)
                z -= 0.06
            z -= 0.07
        self.plate_button(cred, "BACK", None, -0.22, -0.86, 0.44, 0.1, self.on_back, 0.055,
                          center=True)

        # ---------- PLAY VS. COMPUTER
        cpu = self.menu_slide.attachNewNode("page_cpu")
        self.pages["cpu"] = cpu
        self.page_header(cpu, "PLAY VS. COMPUTER", "SET UP YOUR FIGHT, THEN PICK A BOXER ON THE RIGHT")
        self.text(cpu, "COMPUTER SPEED", (0.12, 0.60), 0.034, (0.95, 0.8, 0.4, 1),
                  TextNode.ALeft, font=self.font_ui)
        Plate(cpu, 0.10, 0.47, 0.57, 0.105)                  # the speed, in the same style
        self.text(cpu, "COMPUTER", (0.19, 0.505), 0.034, (0.86, 0.9, 1, 1), TextNode.ALeft,
                  font=self.font_ui)
        speed_font = {"text_font": self.font_display} if self.font_display else {}
        self.speed_entry = DirectEntry(parent=cpu, initialText="", numLines=1, width=3,
                                       scale=0.05, pos=(0.415, 0, 0.5), focus=0,
                                       frameColor=(0, 0, 0, 0), text_fg=GOLD + (1,),
                                       command=self.submit_bot_wpm,
                                       focusOutCommand=self.submit_bot_wpm,
                                       focusOutExtraArgs=[None], **speed_font)
        self.text(cpu, "WPM", (0.62, 0.5), 0.05, GOLD + (1,), TextNode.ARight,
                  font=self.font_display)
        self.reset_item = self.plate_button(cpu, "RESET", None, 0.70, 0.47, 0.27, 0.105,
                                            self.press_reset_bot, 0.05, center=True)
        self.speed_info = self.text(cpu, "", (0.12, 0.395), 0.032, (0.8, 0.84, 0.95, 1),
                                   TextNode.ALeft, font=self.font_ui)
        self.build_options(cpu, 0.20)
        self.arena_row(cpu, -0.31)
        self.plate_button(cpu, "START FIGHT", None, 0.10, -0.50, 0.90, 0.13, self.match.start_cpu,
                          0.085, look="primary")
        self.plate_button(cpu, "BACK", None, 0.10, -0.68, 0.45, 0.095, self.on_back, 0.05)

        # ---------- HOST ONLINE GAME
        host = self.menu_slide.attachNewNode("page_host")
        self.pages["host"] = host
        self.page_header(host, "HOST ONLINE GAME", "YOUR FRIEND JOINS WITH THE ADDRESS BELOW")
        self.text(host, "YOUR ADDRESS", (0.12, 0.60), 0.034, (0.95, 0.8, 0.4, 1), TextNode.ALeft,
                  font=self.font_ui)
        self.host_ip_txt = self.text(host, "", (0.12, 0.47), 0.1, GOLD + (1,), TextNode.ALeft,
                                     font=self.font_display)
        self.text(host, "Same Wi-Fi works as it is.", (0.12, 0.395), 0.032, (0.8, 0.84, 0.95, 1),
                  TextNode.ALeft, font=self.font_ui)
        self.text(host, "Over the internet, forward port 5555 on your router.", (0.12, 0.35),
                  0.032, (0.8, 0.84, 0.95, 1), TextNode.ALeft, font=self.font_ui)
        self.build_options(host, 0.20)
        self.arena_row(host, -0.31)
        self.plate_button(host, "START HOSTING", None, 0.10, -0.50, 0.90, 0.13,
                          self.match.start_host, 0.085, look="primary")
        self.plate_button(host, "BACK", None, 0.10, -0.68, 0.45, 0.095, self.on_back, 0.05)

        # ---------- JOIN ONLINE GAME
        join = self.menu_slide.attachNewNode("page_join")
        self.pages["join"] = join
        self.page_header(join, "JOIN ONLINE GAME", "TYPE THE HOST'S ADDRESS, THEN CONNECT")
        self.text(join, "HOST ADDRESS", (0.12, 0.60), 0.034, (0.95, 0.8, 0.4, 1), TextNode.ALeft,
                  font=self.font_ui)
        poly2d(join, para_pts(0.10, 0.425, 0.88, 0.12, 0.025, 1, 0.009), (0.42, 0.36, 0.24, 0.99))
        poly2d(join, para_pts(0.10, 0.425, 0.88, 0.12, 0.025, 1, 0.0), (0.02, 0.03, 0.08, 0.99))
        entry_extra = {"text_font": self.font_ui} if self.font_ui else {}
        self.ip_entry = DirectEntry(parent=join, initialText="127.0.0.1", numLines=1, width=12,
                                    scale=0.075, pos=(0.17, 0, 0.455), focus=0,
                                    frameColor=(0, 0, 0, 0), text_fg=(1.0, 0.85, 0.3, 1),
                                    command=self.submit_ip, **entry_extra)
        self.join_msg = self.text(join, "", (0.12, 0.36), 0.036, RED + (1,), TextNode.ALeft,
                                  font=self.font_ui)
        self.build_options(join, 0.20)
        self.arena_row(join, -0.31)
        self.plate_button(join, "CONNECT", None, 0.10, -0.50, 0.90, 0.13,
                          lambda: self.submit_ip(self.ip_entry.get()), 0.085, look="primary")
        self.plate_button(join, "BACK", None, 0.10, -0.68, 0.45, 0.095, self.on_back, 0.05)

        # ---------- WAITING FOR AN OPPONENT (after START HOSTING)
        wait = self.menu_slide.attachNewNode("page_wait")
        self.pages["wait"] = wait
        self.page_header(wait, "WAITING FOR AN OPPONENT", "THE FIGHT STARTS WHEN THEY CONNECT")
        self.text(wait, "TELL YOUR FRIEND TO JOIN WITH", (0.12, 0.55), 0.034, (0.95, 0.8, 0.4, 1),
                  TextNode.ALeft, font=self.font_ui)
        self.wait_ip_txt = self.text(wait, "", (0.12, 0.42), 0.1, GOLD + (1,), TextNode.ALeft,
                                     font=self.font_display)
        self.wait_dots = self.text(wait, "", (0.12, 0.25), 0.07, (1, 1, 1, 1), TextNode.ALeft,
                                   font=self.font_display)
        self.plate_button(wait, "CANCEL", None, 0.10, -0.50, 0.90, 0.13, self.on_back, 0.085,
                          look="primary")
        for node in self.pages.values():
            node.hide()

        # ---------- character selection (right side; the boxer itself is the 3D model)
        self.char_ui = self.a2dRightCenter.attachNewNode("char_ui")
        self.text(self.char_ui, "SELECT YOUR FIGHTER", (0, 0.86), 0.05, (0.95, 0.8, 0.4, 1),
                  font=self.font_ui)
        self.char_txt = self.text(self.char_ui, "", (0, 0.70), 0.12, (1, 1, 1, 1),
                                  font=self.font_display)
        self.char_arrows = []
        for x, label, step in ((-0.62, "<", -1), (0.62, ">", 1)):
            item = self.plate_button(self.char_ui, label, None, x - 0.1, -0.15, 0.2, 0.11,
                                     lambda st=step: self.cycle_character(st), 0.075)
            item["title"].setPos(x - 0.025, -0.15 + 0.025)
            self.char_arrows.append(item)
        # arena viewer (SELECT ARENA on the left panel): look around and pick the arena
        title = self.text(self.aspect2d, "SELECT ARENA", (0, 0.86), 0.09, GOLD + (1,),
                          font=self.font_display)
        self.insp_name = self.text(self.aspect2d, "", (0, -0.755), 0.1, (1, 1, 1, 1),
                                   font=self.font_display)
        hint = self.text(self.aspect2d, "DRAG THE MOUSE TO LOOK AROUND     MOUSE WHEEL  ZOOM     "
                         "LEFT / RIGHT  CHANGE ARENA     ENTER  DONE", (0, -0.93), 0.036,
                         (0.9, 0.93, 1, 1), font=self.font_ui)
        self.inspect_nodes = [title, self.insp_name, hint]
        self.arena_items = []
        for x, label, step in ((-0.75, "<", -1), (0.75, ">", 1)):
            item = self.plate_button(self.aspect2d, label, None, x - 0.1, -0.79, 0.2, 0.11,
                                     lambda st=step: self.cycle_arena(st), 0.075)
            item["title"].setPos(x - 0.025, -0.79 + 0.025)
            self.arena_items.append(item)
            self.inspect_nodes += [item["plate"].node, item["title"], item["btn"]]
        self.inspect_back = self.plate_button(self.a2dBottomLeft, "DONE", None, 0.05, 0.05,
                                              0.5, 0.11, self.exit_inspect, 0.07, look="primary")
        self.inspect_nodes += [self.inspect_back["plate"].node, self.inspect_back["title"],
                               self.inspect_back["btn"]]
        for n in self.inspect_nodes:
            n.hide()
        self.char_ui.hide()
        self.menu_panel.hide()

        # ---------- pause
        pause = a2d.attachNewNode("pause")
        DirectFrame(parent=pause, frameColor=(0, 0, 0.03, 0.62), frameSize=(-2.5, 2.5, -1.2, 1.2))
        self.text(pause, "PAUSED", (0, 0.5), 0.17, GOLD + (1,))
        self.pause_note = self.text(pause, "", (0, 0.36), 0.045, (0.8, 0.8, 0.9, 1))
        self.button(pause, "RESUME", (0, 0, 0.12), self.resume_game)
        self.button(pause, "QUIT TO MENU", (0, 0, -0.06), self.quit_to_menu)
        pause.hide()
        self.pause_node = pause

        # ---------- end of match
        end = a2d.attachNewNode("end")
        DirectFrame(parent=end, frameColor=(0, 0, 0, 0.45), frameSize=(-2.5, 2.5, -0.65, 1.2))
        self.end_title = self.text(end, "", (0, 0.45), 0.13)
        self.end_sub = self.text(end, "", (0, 0.32), 0.065)
        self.end_stats = self.text(end, "", (0, 0.2), 0.05)
        self.end_rec = self.text(end, "", (0, -0.1), 0.042, (0.85, 0.85, 0.5, 1))
        self.end_note = self.text(end, "", (0, -0.2), 0.055, GOLD + (1,))
        self.btn_rematch = self.button(end, "REMATCH", (-0.7, 0, -0.9), self.match.start_cpu)
        self.btn_menu = self.button(end, "MENU", (0.7, 0, -0.9), self.match.go_menu)
        self.screens["end"] = end
        self.refresh_menu()

    def submit_ip(self, text):
        self.match.join(text.strip())

    # ----------------------------------------------------- menu navigation
    def go_page(self, page):
        if self.match.state == "menu":
            self.page = page

    def on_back(self):
        st = self.match.state
        if st in ("join", "host_wait", "end"):
            self.match.go_menu()
        self.page = "main"

    def current_page(self):
        st = self.match.state
        if st == "menu":
            return self.page
        if st == "join":
            return "join"
        if st == "host_wait":
            return "wait"
        return None

    def on_nav(self, key):
        """Keyboard: arrows move / change, Enter selects (the mouse works too)."""
        if self.inspecting:                 # arena viewer: left/right change it, Enter is done
            if key in ("arrow_left", "arrow_right"):
                self.cycle_arena(-1 if key == "arrow_left" else 1)
            elif key == "enter":
                self.exit_inspect()
            return
        if self.match.state != "menu" or self.paused or self.shown_page != self.want_page:
            return
        page = self.page
        if page == "join":                  # the address box needs the arrow keys
            return
        if page == "cpu" and (self.speed_entry["focus"]                  # typing the speed, or
                              or time.time() - getattr(self, "speed_entry_done_t", -9.0) < 0.3):
            return                              # the Enter that confirmed it: no fight yet
        if page == "credits":
            if key == "enter":
                self.on_back()
            return
        if page == "main":
            if key == "arrow_up":
                self.menu_index = (self.menu_index - 1) % 3
            elif key == "arrow_down":
                self.menu_index = (self.menu_index + 1) % 3
            elif key == "enter":
                self.go_page(("cpu", "host", "join")[self.menu_index])
            self.refresh_menu()
            return
        if key in ("arrow_left", "arrow_right"):
            self.cycle_character(-1 if key == "arrow_left" else 1)
        elif key == "enter":
            if page == "cpu":
                self.match.start_cpu()
            elif page == "host":
                self.match.start_host()

    def apply_page(self, page, t):
        """Switch what is on screen (called in the middle of the fade)."""
        self.shown_page = page
        self.slide_t0 = t
        for name, node in self.pages.items():
            if name == page:
                node.show()
            else:
                node.hide()
        in_menu = page is not None
        over_picture = page in ("main", "credits")        # pages over the menu picture
        if in_menu and not over_picture:
            self.menu_panel.show()                        # left panel for the set-up pages
        else:
            self.menu_panel.hide()
        if over_picture:
            self.menu_bg.show()                           # picture instead of the arena
            self.embers_node.show()
        else:
            self.menu_bg.hide()
            self.embers_node.hide()
        (self.credits_btn.show if page == "main" else self.credits_btn.hide)()
        if page in ("cpu", "host", "join", "wait"):
            self.char_ui.show()
        else:
            self.char_ui.hide()
        self.menu_view = "main" if over_picture else "select"
        if page not in ("cpu", "host", "join", "wait"):
            self.select_yaw, self.select_touched = 0.0, False
            if self.inspecting:
                self.exit_inspect()
        me, opp = self.fighters["me"], self.fighters["opp"]
        if over_picture:
            me.root.hide()
            opp.root.hide()                                   # an empty ring
        elif in_menu:
            me.root.show()
            opp.root.hide()                                   # just your boxer
        else:
            me.root.show()
            opp.root.show()
        self.update_select_scene()
        self.ip_entry["focus"] = 1 if page == "join" else 0
        self.speed_entry["focus"] = 0
        if page in ("cpu", "host", "join", "wait"):
            self.start_select_anim()                              # show-off pose if you have one
        if page == "host":
            self.host_ip_txt.setText(local_ip())
        if page == "wait":
            self.wait_ip_txt.setText(self.match.host_ip or local_ip())
        if page == "main":
            self.menu_rec.setText(self.match.menu_record_text())
        self.refresh_menu()

    def update_menu_ui(self, t, dt):
        """Fade between pages, slide the panel in, keep texts and the 3D preview in sync."""
        st = self.match.state
        if st == "menu" and self.prev_state not in ("menu", "join", "host_wait", None):
            self.page = "main"                                # came back from a fight
        self.prev_state = st
        want = self.current_page()
        if want != self.want_page:
            into_fight = want is None and self.want_page is not None
            self.want_page = want
            self.fade_t0, self.fade_switched = t, False
            if into_fight:
                self.start_music_transition(t)                   # music: out ... and back in
        age = t - self.fade_t0
        if not self.fade_switched:
            alpha = min(1.0, age / 0.15)
            if age >= 0.15:
                self.apply_page(want, t)
                self.fade_switched = True
        else:
            alpha = max(0.0, 1.0 - (age - 0.15) / 0.28)
        if alpha > 0.01:
            self.fade_card.setColor(0, 0, 0, alpha)
            self.fade_card.show()
        else:
            self.fade_card.hide()
        if self.shown_page is not None:
            u = max(0.0, min(1.0, (t - self.slide_t0) / 0.45))
            e = 1 - (1 - u) ** 3
            self.menu_slide.setX(-0.45 * (1 - e))
            self.menu_slide.setAlphaScale(e)
            if self.shown_page in ("main", "credits"):
                page = self.pages[self.shown_page]
                page.setAlphaScale(e)
                page.setScale(0.94 + 0.06 * e)
                self.credits_btn.setAlphaScale(e)
                self.fit_menu_background()
                self.update_embers(t, dt)
            self.char_ui.setX(-0.57 * self.getAspectRatio())    # under the 3D boxer
            for key, text in (("menu", self.match.message if st == "menu" else ""),
                              ("join", self.match.message if st == "join" else "")):
                if self.last_msgs.get(key) != text:
                    self.last_msgs[key] = text
                    (self.menu_msg if key == "menu" else self.join_msg).setText(text)
            if self.reset_armed_t > 0 and time.time() - self.reset_armed_t > 3.0:
                self.reset_armed_t = -10.0                     # no second click: never mind
                self.refresh_menu()
            if self.shown_page == "wait":
                self.wait_dots.setText("." * (1 + int(t * 2) % 3))
            if self.shown_page in SELECT_PAGES and not self.inspecting:
                self.fit_select_background()
                self.update_select_dots(t, dt)
                self.pedestal.update(t, dt)
                me = self.fighters["me"]                       # on the platform, facing forward
                me.root.setPos(0, 0, 0)
                me.root.setH(SELECT_POSE_H + self.select_yaw)

    def refresh_menu(self):
        path = self.chars[self.char_idx] if self.chars else None
        self.char_txt.setText(character_label(path))
        arena = self.arenas[self.arena_idx]["name"]
        self.insp_name.setText(arena)
        for item in self.arena_rows:
            item["title"].setText(arena)
        many = len(self.arenas) > 1 and self.inspecting    # arena arrows: only in the arena view
        for item in self.arena_items:
            for key in ("title", "btn"):
                (item[key].show if many else item[key].hide)()
            (item["plate"].node.show if many else item["plate"].node.hide)()
        multi = len(self.chars) > 1
        for item in self.char_arrows:
            if multi:
                item["plate"].node.show()
                item["title"].show()
                item["btn"].show()
            else:
                item["plate"].node.hide()
                item["title"].hide()
                item["btn"].hide()
        bot = self.match.bot_wpm()
        if bot is None:
            if not self.speed_entry["focus"]:
                self.speed_entry.enterText("")
            self.speed_info.setText("Next fight: the computer won't punch back - "
                                   "it measures your typing speed")
        else:
            mine = self.match.records.get("typing_wpm", 0.0)
            if not self.speed_entry["focus"]:
                self.speed_entry.enterText(f"{bot:.0f}")
            self.speed_info.setText(f"Your top speed {mine:.0f} WPM  -  beat it to get faster"
                                    if mine > 0 else "")
        if time.time() - self.reset_armed_t > 3.0:          # the "SURE?" question timed out
            self.reset_item["title"].setText("RESET")
        else:
            self.speed_info.setText("Click RESET again to measure your speed again")
        for key, rows in self.opt_rows.items():
            for item in rows:
                item["val"].setText("ON" if self.opts[key] else "OFF")
                item["val"].setFg((GOLD if self.opts[key] else (0.6, 0.6, 0.7)) + (1,))
        for i, item in enumerate(getattr(self, "menu_items", [])):
            item["rest"] = "normal"
            self.refresh_plate(item, i == self.menu_index)

    def sync_screens(self, st):
        for name, node in self.screens.items():
            if name == st:
                node.show()
            else:
                node.hide()
        in_game = st in GAME_STATES
        for node in (self.hud_top, self.hud_bottom, self.banner_a, self.banner_b, self.words_txt):
            hidden_after_win = self.hud_hidden and node in (self.hud_top, self.hud_bottom)
            if in_game and not hidden_after_win:
                node.show()
            else:
                node.hide()
        if st != self.last_state:
            if st == "end":
                title, rgb = self.match.outcome()
                self.end_title.setText(title)
                self.end_title.setFg(rgb + (1,))
                self.end_sub.setText(f"Rounds won:  YOU {self.match.me.wins}   -   "
                                     f"{self.match.opp.name} {self.match.opp.wins}")
                self.end_stats.setText(self.match.stats_text())
                self.end_rec.setText(self.match.record_text())
                self.end_note.setText(self.match.last_record_note)
                if self.match.mode == "cpu":
                    self.btn_rematch.show()
                    self.btn_menu.setX(0.7)
                else:
                    self.btn_rematch.hide()
                    self.btn_menu.setX(0)
            self.last_state = st
