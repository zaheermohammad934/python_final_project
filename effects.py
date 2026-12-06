"""
effects.py

Hit effects in the 3D world (sparks, flash stars, shockwave rings) and
full-screen effects (white flash, red damage edge, speed lines, cinema bars).
"""

import math
import random

from panda3d.core import CardMaker, TransparencyAttrib

from design import USE_BLOOM
from shapes import additive


# --------------------------------------------------------- impact effects
class Effects:
    """Flash star, shockwave ring and sparks: additive camera-facing cards."""

    def __init__(self, render, tex):
        self.root = render.attachNewNode("fx")
        self.tex = tex
        self.items = []

    def _card(self, tex, rgba, pos):
        cm = CardMaker("fx")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        np = self.root.attachNewNode(cm.generate())
        np.setTexture(tex)
        np.setColor(*rgba)
        np.setPos(*pos)
        additive(np, 20)
        np.setBillboardPointEye()
        return np

    def impact(self, pos, power=1.0, gold=False):
        pos = (pos[0], pos[1] - 0.3, pos[2])            # in front of the boxers
        col = (1.0, 0.8, 0.28, 1) if gold else (1.0, 0.95, 0.8, 1)
        self.items.append(dict(kind="star", np=self._card(self.tex["star"], col, pos),
                               t=0.0, life=0.22, size=1.5 * power))
        self.items.append(dict(kind="ring", np=self._card(self.tex["ring"], col, pos),
                               t=0.0, life=0.38, size=2.6 * power))
        for _ in range(int(16 + 14 * power)):
            ang = random.uniform(0, 2 * math.pi)
            sp = random.uniform(2.0, 6.5) * math.sqrt(power)
            vel = [math.cos(ang) * sp, random.uniform(-1.5, 0.5),
                   math.sin(ang) * sp + random.uniform(0.5, 2.5)]
            spark_col = (1.0, random.uniform(0.6, 0.9), random.uniform(0.2, 0.5), 1)
            self.items.append(dict(kind="spark", np=self._card(self.tex["glow"], spark_col, pos),
                                   t=0.0, life=random.uniform(0.35, 0.75), pos=list(pos),
                                   vel=vel, size=random.uniform(0.07, 0.14)))

    def update(self, dt):
        keep = []
        for it in self.items:
            it["t"] += dt
            k = it["t"] / it["life"]
            np = it["np"]
            if k >= 1.0:
                np.removeNode()
                continue
            if it["kind"] == "star":
                np.setScale(it["size"] * (0.5 + 0.9 * k))
                np.setAlphaScale(1 - k)
            elif it["kind"] == "ring":
                np.setScale(it["size"] * (0.25 + 0.75 * math.sqrt(k)))
                np.setAlphaScale((1 - k) ** 1.5)
            else:
                it["vel"][2] -= 7.0 * dt
                for i in range(3):
                    it["pos"][i] += it["vel"][i] * dt
                np.setPos(*it["pos"])
                np.setScale(it["size"] * (1 - k * 0.6))
                np.setAlphaScale(1 - k)
            keep.append(it)
        self.items = keep

    def clear(self):
        for it in self.items:
            it["np"].removeNode()
        self.items = []




class ScreenEffectsMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    def setup_post(self):
        self.filters = None
        if not USE_BLOOM:
            return
        try:
            from direct.filter.CommonFilters import CommonFilters
            self.filters = CommonFilters(self.win, self.cam)
            self.filters.setBloom(blend=(0.3, 0.4, 0.3, 0.0), mintrigger=0.72, maxtrigger=1.0,
                                  desat=0.5, intensity=0.55, size="medium")
        except Exception as exc:
            self.filters = None
            print("[fx] bloom unavailable, continuing without it:", exc)

    def build_overlays(self):
        """Full-screen 2D layers drawn above the 3D scene but below the HUD."""
        r2d = self.render2d

        def card(name, tex, rgba, order, frame=(-1, 1, -1, 1)):
            cm = CardMaker(name)
            cm.setFrame(*frame)
            np = r2d.attachNewNode(cm.generate())
            if tex is not None:
                np.setTexture(tex)
            np.setColor(*rgba)
            np.setTransparency(TransparencyAttrib.MAlpha)
            np.setBin("background", order)
            np.setDepthTest(False)
            np.setDepthWrite(False)
            return np

        card("vignette", self.tex["vig"], (0, 0, 0, 0.8), 1)        # dark screen edges
        self.ov_red = card("redvig", self.tex["vig"], (1, 0.1, 0.1, 0), 2)
        self.ov_red.hide()
        self.ov_speed = card("speed", self.tex["speed"], (1, 0.95, 0.7, 0), 3)
        self.ov_speed.setScale(1.45)
        self.ov_speed.hide()
        self.ov_flash = card("flash", None, (1, 1, 1, 0), 4)
        self.ov_flash.hide()
        self.fade_card = card("fade", None, (0, 0, 0, 1), 100)
        self.fade_card.setBin("gui-popup", 100)


    # ----------------------------------------------------- screen overlays
    def update_overlays(self, t):
        a = max(0.0, 1.0 - (t - self.flash_t0) / self.flash_dur) * self.flash_amt
        if a > 0.01:
            self.ov_flash.setColor(self.flash_rgb[0], self.flash_rgb[1], self.flash_rgb[2], a)
            self.ov_flash.show()
        else:
            self.ov_flash.hide()

        a = max(0.0, 1.0 - (t - self.red_t0) / 0.5) * 0.8
        if a > 0.01:
            self.ov_red.setColor(1, 0.1, 0.1, a)
            self.ov_red.show()
        else:
            self.ov_red.hide()

        left = self.speed_until - t
        if left > 0:
            self.ov_speed.setColor(1, 0.95, 0.7, min(1.0, left / 0.5) * 0.9)
            self.ov_speed.setR(random.uniform(-2.0, 2.0))
            self.ov_speed.show()
        else:
            self.ov_speed.hide()

