"""
camera.py

The camera: the fight camera, the knockout slow motion, the victory shot, turning the
boxer on the select screen and the arena viewer (where you pick the arena).
"""

import math
import random

from panda3d.core import Point2, Point3

from design import CAM_FOV, FIGHT_ZOOM_OUT, GOLD, MENU_CAMS, RED, VICTORY_ZOOM_OUT, WIN_COLOR
from rules import GAME_STATES
from shapes import lerp


class CameraMixin:
    """Part of the game window (BoxingApp borrows these methods)."""

    def world_to_a2d(self, x, y, z):
        """3D point -> aspect2d coordinates (or None if it is off screen)."""
        try:
            p3 = self.cam.getRelativePoint(self.render, Point3(x, y, z))
            p2 = Point2()
            if self.camLens.project(p3, p2):
                return p2.x * self.getAspectRatio(), p2.y
        except Exception:
            pass
        return None

    def clear_cinematics(self):
        self.cine = None
        self.victory = None
        self.win_txt_t0 = None
        self.hitstop_until = self.slow_until = 0.0
        self.hud_hidden = False
        self.speed_until = 0.0
        self.fx.clear()


    # ------------------------------------------------ mouse look, zoom, arena viewer
    def on_mouse_down(self):
        """Start dragging: turns the boxer on the select screen, or the camera in the arena
        viewer. In a match the camera is fixed. (Clicks on buttons never reach here.)"""
        if not self.mouseWatcherNode.hasMouse():
            return
        st = self.match.state
        if self.inspecting:
            mode = "inspect"
        elif st == "menu" and self.shown_page in ("cpu", "host", "join", "wait") \
                and self.shown_page == self.want_page:
            mode = "select"
        else:
            return                                  # no moving the camera in a match
        self.drag = dict(mode=mode, x=self.mouseWatcherNode.getMouseX(),
                         y=self.mouseWatcherNode.getMouseY())

    def on_mouse_up(self):
        self.drag = None

    def update_drag(self):
        d = self.drag
        if not d:
            return
        st = self.match.state
        if d["mode"] == "select" and self.shown_page not in ("cpu", "host", "join", "wait"):
            self.drag = None
            return
        if not self.mouseWatcherNode.hasMouse():
            return
        x, y = self.mouseWatcherNode.getMouseX(), self.mouseWatcherNode.getMouseY()
        dx, dy = x - d["x"], y - d["y"]
        d["x"], d["y"] = x, y
        k = 150.0                                   # degrees per screen-width unit
        if d["mode"] == "inspect":
            self.insp["yaw"] -= dx * k
            self.insp["pitch"] = max(3.0, min(80.0, self.insp["pitch"] - dy * 80.0))
        elif d["mode"] == "select":
            self.select_yaw += dx * k
            self.select_touched = True

    def on_zoom(self, direction):
        """Mouse wheel forward = zoom in (+1), backward = zoom out (-1). Only in the arena
        viewer: in a match the camera is fixed."""
        if self.inspecting:
            f = 0.88 if direction > 0 else 1 / 0.88
            far = self.insp.get("max", 60.0)
            self.insp["goal"] = max(1.5, min(far, self.insp["goal"] * f))

    def fit_arena_view(self):
        """Start the arena viewer far enough back to see the whole arena (measured from the
        model itself), and allow zooming out a bit further than that."""
        d = self.arenas[self.arena_idx].get("inspect_dist", 10.0)
        try:
            holder = self.stage.root.find("**/arena_model")      # the arena without the sky
            mn, mx = holder.getTightBounds(self.render)
            radius = 0.5 * max(mx.x - mn.x, mx.y - mn.y)
            hfov, vfov = self.camLens.getFov()
            half = math.radians(min(hfov, vfov)) / 2
            if radius > 0.1:
                d = radius / math.sin(half) * 0.9
        except Exception as exc:
            print("[arena view] could not measure the arena:", exc)
        d = max(4.0, min(80.0, d))           # the sky is 110 m away: stay inside it
        self.insp.update(yaw=25.0, pitch=24.0, dist=d, goal=d, max=min(95.0, d * 2.0))

    def enter_inspect(self):
        if self.inspecting or self.shown_page not in ("cpu", "host", "join", "wait"):
            return
        self.inspecting = True
        self.drag = None
        self.menu_panel.hide()
        self.menu_slide.hide()                               # the pages with all their buttons
        self.char_ui.hide()
        for f in self.fighters.values():
            f.root.hide()                                    # the arena on its own
        for n in self.inspect_nodes:
            n.show()
        self.update_select_scene()                           # the arena instead of the picture
        self.camLens.setFov(CAM_FOV)
        self.fit_arena_view()
        self.refresh_menu()

    def exit_inspect(self):
        if not self.inspecting:
            return
        self.inspecting = False
        self.drag = None
        for n in self.inspect_nodes:
            n.hide()
        self.menu_slide.show()
        if self.shown_page is not None:
            self.menu_panel.show()
            self.char_ui.show()
            self.fighters["me"].root.show()
        else:
            for f in self.fighters.values():
                f.root.show()
        self.update_select_scene()
        self.refresh_menu()                                  # hides the arena arrows again


    def start_victory(self, who, t):
        """The winner turns to the camera and celebrates while the camera orbits."""
        winner = self.fighters[who]
        loser = self.fighters["opp" if who == "me" else "me"]
        winner.do_win(self.vt)
        self.hud_hidden = True                               # no health bars after the match
        self.cine = dict(kind="victory", t0=t, who=who, ko_side=loser.side)
        self.flash(t, GOLD, 0.16, 0.25)
        if self.opts["announcer"]:                           # the announcer: YOU WIN / YOU LOSE
            self.play_sound("voice_you_win" if who == "me" else "voice_you_lose", 1.0)
        self.victory_txt.setText("YOU WIN!" if who == "me" else "YOU LOSE!")   # matches the announcer
        self.victory_txt.setFg((WIN_COLOR if who == "me" else RED) + (1,))
        self.win_txt_t0 = t

    def flash(self, t, rgb, amount, dur):
        self.flash_t0, self.flash_rgb, self.flash_amt, self.flash_dur = t, rgb, amount, dur


    def current_scale(self, t):
        """Game-speed for visuals: 0 = frozen (hit stop), <1 = slow motion."""
        if t < self.hitstop_until:
            return 0.0
        if t < self.slow_until:
            k = (self.slow_until - t) / 0.4                      # ease back to normal speed
            return self.slow_scale if k >= 1.0 else lerp(1.0, self.slow_scale, k)
        return 1.0


    # ------------------------------------------------------------- camera
    def inspect_camera(self, dt):
        c = self.insp
        c["dist"] = lerp(c["dist"], c["goal"], 1 - math.exp(-dt * 8))
        yaw, pit, d = math.radians(c["yaw"]), math.radians(c["pitch"]), c["dist"]
        self.camLens.setFov(CAM_FOV)
        self.camera.setPos(d * math.cos(pit) * math.sin(yaw), -d * math.cos(pit) * math.cos(yaw),
                           1.2 + d * math.sin(pit))
        self.camera.lookAt(0, 0, 1.2)
        self.camera.setR(0)

    def update_camera(self, t, dt):
        if self.inspecting:
            self.inspect_camera(dt)
            return
        k = 1 - math.exp(-dt * 6)
        yaw = roll = 0.0
        fov = CAM_FOV
        sway_x = 0.06 * math.sin(t * 0.45)
        sway_z = 0.03 * math.sin(t * 0.7)
        if self.match.state in GAME_STATES:
            me, op = self.fighters["me"], self.fighters["opp"]
            xa, xb = me.root.getX(), op.root.getX()
            mid, sep = (xa + xb) / 2, abs(xa - xb)
            self.cam_x = lerp(self.cam_x, mid * 0.7, k)
            self.cam_dist = lerp(self.cam_dist, 5.9 + sep * 0.45, k)   # zoom with distance
            px, dist, height = self.cam_x, self.cam_dist, 1.5
            look_x, look_z = mid * 0.5, 1.0
            c = self.cine
            if c:
                prog = t - c["t0"]
                if c["kind"] == "super":
                    u = max(0.0, min(1.0, prog / c["dur"]))
                    bump = math.sin(math.pi * u) ** 0.7
                    dist -= 1.4 * bump
                    height -= 0.35 * bump
                    fov -= 5.0 * bump
                    roll = -c["side"] * 5.0 * bump
                    px += c["side"] * 0.3 * bump
                elif c["kind"] == "ko":
                    u = max(0.0, min(1.0, prog / 2.6))
                    e = 1 - (1 - u) ** 3
                    dist -= 1.6 * e
                    height -= 0.45 * e
                    yaw = math.radians(c["side"] * 28) * e
                    ko_x = self.fighters[c["who"]].root.getX()
                    look_x = lerp(look_x, ko_x, 0.8 * e)
                    look_z = lerp(1.0, 0.7, e)
                    zoom = math.exp(-prog * 2.0)                 # final-hit close-up on the face
                    dist -= 1.1 * zoom
                    fov -= 8.0 * zoom
                    look_z += 0.4 * zoom
                    look_x = lerp(look_x, ko_x, 0.6 * zoom)
                elif c["kind"] == "victory":                    # one fixed shot of the winner
                    if "shot" not in c:
                        win_x = self.fighters[c["who"]].root.getX()
                        c["shot"] = (win_x, self.cam_dist - 1.9, 1.2, 0.0, CAM_FOV - 3.0,
                                     win_x, 1.05)
                    px, dist, height, yaw, fov, look_x, look_z = c["shot"]
                    sway_x = sway_z = 0.0                       # nothing moves in the background
            dist *= 1.0 + FIGHT_ZOOM_OUT                        # fixed zoomed-out fight view
            if c and c["kind"] == "victory":
                dist *= 1.0 + VICTORY_ZOOM_OUT                  # the winner's shot: a bit further
        else:                                                    # menus: glide between two shots
            goal = MENU_CAMS[self.menu_view]
            kk = 1 - math.exp(-dt * 3.2)
            for j in range(2):
                for i in range(3):
                    self.mcam[j][i] = lerp(self.mcam[j][i], goal[j][i], kk)
            cx, cy, cz = self.mcam[0]
            self.camLens.setFov(CAM_FOV)
            self.camera.setPos(cx, cy, cz)                       # still: no drifting
            self.camera.lookAt(self.mcam[1][0], self.mcam[1][1], self.mcam[1][2])
            self.camera.setR(0)
            return

        sx = sy = sr = 0.0
        age = t - self.shake_t0
        if 0 <= age < 0.32:                                      # shake (also during hit stop)
            mag = self.shake_mag * (1 - age / 0.32) ** 2 * (1.0 if self.opts["shake"] else 0.0)
            sx, sy = random.uniform(-mag, mag), random.uniform(-mag, mag)
            sr = random.uniform(-mag, mag) * 20.0
        fov -= self.fov_kick * math.exp(-(t - self.fov_t0) * 9.0)

        self.camLens.setFov(fov)
        self.camera.setPos(px + dist * math.sin(yaw) + sx + sway_x,
                           -dist * math.cos(yaw),
                           height + sy + sway_z)
        self.camera.lookAt(look_x, 0, look_z)
        self.camera.setR(roll + sr)
