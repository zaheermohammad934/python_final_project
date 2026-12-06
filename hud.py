"""
hud.py

The fight HUD: health bars, super meters, timer, typing panel, banners and
damage numbers.
"""

import math

from panda3d.core import TextNode

from design import (BANNER_NUDGE, BANNER_SLANT, COUNTDOWN, FIGHT_SHOW, GOLD, MAX_HP, RED,
                    ROUNDS_TO_WIN, WHITE, WORD_HEIGHT, WORD_TEXT_SIZE)
from shapes import SlantBar, diamond_pts, hex_pts, para_pts, poly2d, shade


class HudMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    def build_hud(self):
        top = self.a2dTopCenter.attachNewNode("hud_top")
        bottom = self.a2dBottomCenter.attachNewNode("hud_bottom")
        # draw children in the order they were created (keeps the layers stacked correctly)
        top.setBin("unsorted", 0)
        bottom.setBin("unsorted", 0)
        self.hud_top, self.hud_bottom = top, bottom

        L, H, SL = 1.05, 0.07, 0.045          # bar length, height, slant
        OX, Z0 = 0.19, -0.17                  # distance of the bar start from the centre, bottom z
        ZS, HS = -0.205, 0.022                # super meter bottom z and height
        EDGE = (0.95, 0.82, 0.45, 1)
        DARK = (0.05, 0.04, 0.09, 1)

        self.bars, self.sup, self.bar_groups = {}, {}, {}
        for key, d in (("me", -1), ("opp", 1)):
            grp = top.attachNewNode("hp_" + key)
            self.bar_groups[key] = grp
            ox = d * OX
            poly2d(grp, para_pts(ox, Z0, L, H, SL, d, 0.012), EDGE)
            poly2d(grp, para_pts(ox, Z0, L, H, SL, d, 0.0), DARK)
            chip = SlantBar(grp, L, H, SL, d, (1.0, 0.97, 0.9, 1), (0.85, 0.45, 0.4, 1))
            chip.np.setPos(ox, 0, Z0)
            front = SlantBar(grp, L, H, SL, d, shade((1.0, 0.85, 0.15), 1.1),
                             shade((1.0, 0.85, 0.15), 0.7))
            front.np.setPos(ox, 0, Z0)

            SL2 = 0.7
            poly2d(grp, para_pts(ox, ZS, SL2, HS, 0.016, d, 0.006), EDGE)
            poly2d(grp, para_pts(ox, ZS, SL2, HS, 0.016, d, 0.0), DARK)
            fill = SlantBar(grp, SL2, HS, 0.016, d, (1.0, 0.75, 0.2, 1), (0.8, 0.35, 0.05, 1))
            fill.np.setPos(ox, 0, ZS)
            fill.set_fill(0.0)
            label = self.text(top, "SUPER", (ox + d * SL2 / 2 + d * 0.01, ZS + 0.004), 0.026)

            left = d < 0
            name = self.text(top, "", (ox + d * L, Z0 - 0.095), 0.055,
                             (0.6, 0.8, 1, 1) if left else (1, 0.55, 0.55, 1),
                             TextNode.ALeft if left else TextNode.ARight, font=self.font_display)
            num = self.text(top, "", (ox + d * 0.03, Z0 - 0.095), 0.055, (1, 1, 1, 1),
                            TextNode.ARight if left else TextNode.ALeft, font=self.font_display)
            self.bars[key] = dict(chip=chip, front=front, name=name, num=num)
            self.sup[key] = dict(fill=fill, label=label)

        # centre: hexagon timer frame, round number, round-win diamonds
        poly2d(top, hex_pts(0, -0.17, 0.158), EDGE)
        poly2d(top, hex_pts(0, -0.17, 0.145), DARK)
        self.timer_txt = self.text(top, "-:--", (0, -0.2), 0.1)
        self.round_txt = self.text(top, "", (0, -0.36), 0.05, (0.95, 0.82, 0.45, 1),
                                   font=self.font_display)
        self.stars = {"me": [], "opp": []}
        for key, sign in (("me", -1), ("opp", 1)):
            for i in range(ROUNDS_TO_WIN):    # one diamond per round you need
                cx, cz = sign * (0.34 + 0.07 * i), -0.30
                poly2d(top, diamond_pts(cx, cz, 0.026), (0.25, 0.22, 0.3, 1))
                gold = poly2d(top, diamond_pts(cx, cz, 0.021), (1.0, 0.8, 0.25, 1))
                gold.hide()
                self.stars[key].append(gold)

        # the word to type floats above the opponent's head (moved there every frame)
        self.words_txt = self.text(self.aspect2d, "", (0, 0.5), WORD_TEXT_SIZE, font=self.font_ui)
        # small texts at the bottom: messages, your typing speed, your combo
        self.status_txt = self.text(bottom, "", (0, 0.13), 0.075, font=self.font_display)
        self.live_txt = self.text(bottom, "", (-1.45, 0.08), 0.05, (0.75, 0.85, 1, 1),
                                  TextNode.ALeft, font=self.font_display)
        self.combo_txt = self.text(bottom, "", (1.45, 0.08), 0.05, GOLD + (1,), TextNode.ARight,
                                   font=self.font_display)
        self.last_combo = None

        self.victory_txt = self.text(self.aspect2d, "", (0, 0.62), 0.2)
        self.victory_txt.hide()
        # ROUND / 3-2-1 / FIGHT! / K.O. in the middle of the screen, fighting-game style:
        # big text with a thick black outline, leaning forward.
        self.banner_font = None                                    # thick black outline
        if self.font_display is not None:
            try:
                self.banner_font = self.font_display.makeCopy()
                self.banner_font.setOutline((0, 0, 0, 1), 0.2, 0.2)
            except Exception:
                self.banner_font = None                            # keep the normal shadow
        self.banner_a = self.text(self.aspect2d, "", (0, 0), 0.15, font=self.banner_font)
        self.banner_b = self.text(self.aspect2d, "", (0, 0), 0.08, font=self.banner_font)
        for node in (self.banner_a, self.banner_b):
            node.textNode.setSlant(BANNER_SLANT)                   # letters lean forward


    # ---------------------------------------------------------------- HUD
    def update_hud(self, t, dt):
        m = self.match
        k_front = 1 - math.exp(-dt * 14)
        k_back = 1 - math.exp(-dt * 3)
        for key in ("me", "opp"):
            b = self.bar[key]
            b["front"] += (b["target"] - b["front"]) * k_front
            b["back"] += (b["target"] - b["back"]) * k_back
            parts = self.bars[key]
            parts["front"].set_fill(b["front"] / MAX_HP)
            parts["chip"].set_fill(b["back"] / MAX_HP)
            if b["front"] > 50:
                base = (1.0, 0.85, 0.15)
            elif b["front"] > 25:
                base = (1.0, 0.55, 0.1)
            else:
                base = (0.95, 0.15, 0.15)
            blink = b["front"] <= 25 and int(t * 5) % 2 == 0
            col_key = (base, blink)
            if col_key != b["color"]:
                k = 1.5 if blink else 1.1
                parts["front"].set_color(shade(base, k), shade(base, 0.7))
                b["color"] = col_key
            age = t - self.bar_shake[key]                        # bar shakes when damaged
            shake = math.sin(age * 90) * 0.012 * (1 - age / 0.25) if 0 <= age < 0.25 else 0.0
            self.bar_groups[key].setX(shake)

            side = m.side(key)
            parts["name"].setText(side.name)
            parts["num"].setText(str(max(0, side.hp)))
            sp = self.sup[key]
            sp["fill"].set_fill(side.sup / 100.0)
            full = side.sup >= 100
            sp["label"].setText("SUPER READY!" if full else "SUPER")
            sc = ("full", int(t * 6) % 2) if full else ("normal", 0)
            if sc != self.sup_color[key]:
                if full and sc[1]:
                    sp["fill"].set_color((1.0, 0.95, 0.5, 1), (1.0, 0.8, 0.25, 1))
                else:
                    sp["fill"].set_color((1.0, 0.75, 0.2, 1), (0.8, 0.35, 0.05, 1))
                self.sup_color[key] = sc
            for i, star in enumerate(self.stars[key]):
                if i < side.wins:
                    star.show()
                else:
                    star.hide()

        if m.state == "typing":                              # time since FIGHT! (counts up)
            self.timer_txt.setText(f"{min(99, int(t - m.start_time)):02d}")
        elif m.state == "countdown":
            self.timer_txt.setText("00")
        else:
            self.timer_txt.setText("--")
        self.round_txt.setText(self.round_name())

        self.update_panel(t)
        self.update_banner(t)
        self.update_popups(t)

    def words_markup(self):
        """The current word in colours: typed letters green, the next one gold, the rest pale."""
        m = self.match
        done, rest = m.typed, m.target[len(m.typed):]
        out = ""
        if done:
            out += f"\x01good\x01{done}\x02"
        if rest:
            out += f"\x01cur\x01{rest[0]}\x02"
        if len(rest) > 1:
            out += f"\x01rest\x01{rest[1:]}\x02"
        return out

    def round_name(self):
        """'ROUND 3', or 'FINAL ROUND' for the deciding round at 2 - 2 (what the announcer says)."""
        m = self.match
        if m.round_no >= 2 * ROUNDS_TO_WIN - 1:
            return "FINAL ROUND"
        return f"ROUND {max(1, m.round_no)}"

    def update_panel(self, t):
        m = self.match
        combo = (f"COMBO x{m.me.combo}"                     # words in a row, no typos
                 if m.me.combo >= 2 and m.state == "typing" else "")
        if combo != self.last_combo:
            self.combo_txt.setText(combo)
            self.last_combo = combo
        if m.state == "typing":
            markup = self.words_markup()
            if markup != self.last_words:
                self.words_txt.setText(markup)
                self.last_words = markup
            opp = self.fighters["opp"].root                  # keep the word above their head
            spot = self.world_to_a2d(opp.getX(), opp.getY(), WORD_HEIGHT)
            if spot is None:
                self.words_txt.hide()
            else:
                self.words_txt.setPos(spot[0], spot[1])
                self.words_txt.show()
            self.status_txt.setText("")
            recent = m.stats["wpms"][-5:]                    # speed of your last few words
            self.live_txt.setText(f"{sum(recent) / len(recent):.0f} WPM" if recent else "")
            return
        self.words_txt.setText("")
        self.last_words = None
        self.live_txt.setText("")
        self.status_txt.setText({"countdown": "GET READY...",
                                 "result": "K.O.!" if m.round_over else "",
                                 "intro": "Waiting for the fight to start...",
                                 "end": ""}.get(m.state, ""))

    def update_banner(self, t):
        m = self.match
        lines, alpha, age = [], 1.0, 0.0
        if m.state == "countdown":
            el = t - m.state_t0
            if el < 0:                                     # short pause before the first round
                pass
            elif el < 2.0:                                 # "ROUND n" announcement
                lines = [(self.round_name(), 0, GOLD)]
                alpha, age = (1.0 if el < 1.6 else (2.0 - el) / 0.4), el
            elif el < COUNTDOWN:                           # 3 - 2 - 1
                frac = (el - 2.0) % 1.0
                lines = [(str(max(1, 3 - int(el - 2.0))), 3, WHITE)]
                alpha, age = 1 - 0.5 * frac, frac
            else:                                          # FIGHT! (the first word comes after it)
                age = el - COUNTDOWN
                lines = [("FIGHT!", 0, RED)]
                alpha = max(0.0, min(1.0, (FIGHT_SHOW - age) / 0.25))
        elif m.banner and t - m.banner["t0"] < m.banner["dur"]:
            lines = m.banner["lines"]
            age = t - m.banner["t0"]
            alpha = min(1.0, (m.banner["dur"] - age) / 0.4)
        pop = 1.0 + 1.6 * math.exp(-age * 10.0)                   # slam in big, settle down
        scales = {0: 0.26, 1: 0.12, 2: 0.07, 3: 0.4}
        for i, node in enumerate((self.banner_a, self.banner_b)):
            if i < len(lines):
                text, level, rgb = lines[i]
                node.setText(text)
                node.setFg(rgb + (1,))
                size = scales[level] * pop
                node.setScale(size)
                x = -BANNER_SLANT * BANNER_NUDGE * size     # the lean pushes text right: undo it
                if len(lines) == 1:
                    node.setPos(x, -0.35 * size)            # centred on the middle of the screen
                else:
                    node.setPos(x, 0.03 if i == 0 else -0.16)
                node.setAlphaScale(alpha)
                node.show()
            else:
                node.hide()

    def update_popups(self, t):
        alive = []
        for p in self.popups:
            age = t - p["t0"]
            if age > 1.2:
                p["node"].destroy()
                continue
            p["node"].setPos(p["x"], p["z"] + age * 0.25)
            p["node"].setScale(p.get("scale", 0.16) * (1.0 + 1.2 * math.exp(-age * 14.0)))
            p["node"].setAlphaScale(max(0.0, 1 - age / 1.2))
            alive.append(p)
        self.popups = alive
