"""
arena.py

The arenas: finding and loading arena models, the sky, and the stage lights.
"""

import math
import os

from panda3d.core import (AmbientLight, CardMaker, DirectionalLight, Filename, Fog,
                          PerspectiveLens, Point2, Point3, PointLight, Spotlight, Texture, Vec3,
                          Vec4)

from design import (AMBIENT_BOOST, ARENA_DIR, ARENA_PRESETS, ASSET_DIR, CHARACTER_LIGHTS_FROM,
                    MODEL_EXT, PLAIN_ARENA, SKY_DIR, USE_FOG)
from shapes import add, make_box, make_texture, panda_path


# --------------------------------------------------------------- the arenas


_TEX_CACHE = {}


def cached_texture(name, w, h, pixel):
    """Sky pictures are painted once and reused when you come back to an arena."""
    if name not in _TEX_CACHE:
        _TEX_CACHE[name] = make_texture(name, w, h, pixel)
    return _TEX_CACHE[name]






def prepare_glb(path):
    """Sketchfab files that use the old 'specular-glossiness' material type lose their colours
    in some loaders. Write a copy with plain colour textures (assets/_cache) and use that."""
    import json
    import struct
    try:
        data = open(path, "rb").read()
        n = struct.unpack("<I", data[12:16])[0]
        j = json.loads(data[20:20 + n].decode("utf-8"))
        ext = "KHR_materials_pbrSpecularGlossiness"
        if ext not in (j.get("extensionsUsed") or []):
            return path
        cache = os.path.join(ASSET_DIR, "_cache")
        os.makedirs(cache, exist_ok=True)
        out = os.path.join(cache, os.path.basename(path))
        if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(path):
            return out
        for m in j.get("materials", []):
            sg = (m.get("extensions") or {}).pop(ext, None)
            if sg is not None:
                pbr = m.setdefault("pbrMetallicRoughness", {})
                if "diffuseTexture" in sg:
                    pbr["baseColorTexture"] = sg["diffuseTexture"]
                if "diffuseFactor" in sg:
                    pbr["baseColorFactor"] = sg["diffuseFactor"]
                pbr["metallicFactor"] = 0.0
                pbr["roughnessFactor"] = 0.9
            if not m.get("extensions"):
                m.pop("extensions", None)
        j["extensionsUsed"] = [e for e in j["extensionsUsed"] if e != ext]
        j["extensionsRequired"] = [e for e in (j.get("extensionsRequired") or []) if e != ext]
        for key in ("extensionsUsed", "extensionsRequired"):
            if not j[key]:
                j.pop(key)
        body = json.dumps(j, separators=(",", ":")).encode("utf-8")
        body += b" " * (-len(body) % 4)
        rest = data[20 + n:]
        with open(out, "wb") as f:
            f.write(b"glTF" + struct.pack("<II", 2, 20 + len(body) + len(rest)))
            f.write(struct.pack("<I", len(body)) + b"JSON" + body + rest)
        return out
    except Exception as exc:
        print("[arena] could not prepare", os.path.basename(path), "-", exc)
        return path


def discover_arenas():
    """Arena models found in assets/arena (ARENA_DIR); the older places assets/arenas and
    assets/ itself still work too. Each needs a preset in design.py."""
    found = []
    for folder in (ARENA_DIR, os.path.join(ASSET_DIR, "arenas"), ASSET_DIR):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for f in names:
            low = f.lower()
            if not low.endswith(MODEL_EXT) or low.startswith("fighter_"):
                continue
            for preset in ARENA_PRESETS:
                if preset["match"] in low and not any(a["match"] == preset["match"] for a in found):
                    found.append(dict(preset, path=os.path.join(folder, f)))
    order = {p["match"]: i for i, p in enumerate(ARENA_PRESETS)}
    found.sort(key=lambda a: order[a["match"]])
    return found or [dict(PLAIN_ARENA, path=None)]


def build_arena(root, loader, spec):
    """Load the arena model, put its floor at height 0 and its centre under the boxers."""
    holder = root.attachNewNode("arena_model")
    if spec.get("path"):
        try:
            model = loader.loadModel(panda_path(prepare_glb(spec["path"])))
            model.reparentTo(holder)
            holder.setScale(spec["scale"])
            holder.setH(spec["heading"])
            cx, cy = spec["center"]
            c = root.getRelativePoint(model, Point3(cx, cy, spec["floor"]))   # where that point ends up
            holder.setPos(-c[0], -c[1], -c[2])
            model.setLightOff()                     # show the model's own colours
            model.setTwoSided(True)
            b = spec.get("brightness", 1.0)
            holder.setColorScale(b, b, b, 1)
            print(f"[arena] {spec['name']}: {os.path.basename(spec['path'])} loaded")
        except Exception as exc:
            print(f"[arena] could not load {spec['path']}: {exc} - using a plain floor")
            spec = dict(PLAIN_ARENA)
    if not spec.get("path"):
        add(root, make_box(90, 90, 0.2), (0.12, 0.10, 0.09), pos=(0, 25, -0.1), shine=10, spec=0.1)
    return holder


def sky_picture(loader, sky_name):
    """assets/sky/<name>.jpg / .png (e.g. dusk.jpg), or None to paint the sky in code."""
    for ext in (".jpg", ".jpeg", ".png"):
        path = os.path.join(SKY_DIR, sky_name + ext)
        if os.path.isfile(path):
            key = "file_" + path
            if key not in _TEX_CACHE:
                try:
                    tex = loader.loadTexture(Filename.fromOsSpecific(path))
                    tex.setWrapU(Texture.WMClamp)    # no repeating: the bottom edge must not
                    tex.setWrapV(Texture.WMClamp)    # blend with the (dark) top of the picture
                    _TEX_CACHE[key] = tex
                    print(f"[arena] sky picture: {os.path.basename(path)}")
                except Exception as exc:
                    print(f"[arena] could not load {path}: {exc}")
                    return None
            return _TEX_CACHE[key]
    return None


def sky_card(parent, spec, loader=None):
    """The sky picture on four sides, so it is there whichever way the camera turns."""
    ring = parent.attachNewNode("sky")
    tex = sky_picture(loader, spec["sky_name"]) if loader else None
    if tex is None:
        tex = cached_texture("sky_" + spec["sky_name"], 640, 200, spec["sky"])
    for k in range(4):
        cm = CardMaker("sky")
        cm.setFrame(-150, 150, -21, 90)          # reaches just below the floor: no gap
        side = ring.attachNewNode("side")
        side.setH(90 * k)
        np = side.attachNewNode(cm.generate())
        np.setPos(0, 110, 0)
        np.setTexture(tex)
        np.setLightOff()
        np.setFogOff()
    # close the bottom of the sky box (otherwise the window's black background shows under the
    # arena when the camera looks down): a floor coloured by the bottom edge of the sky picture
    cm = CardMaker("sky_floor")
    cm.setFrame(-160, 160, -160, 160)
    cm.setUvRange(Point2(0.0, 0.002), Point2(1.0, 0.012))
    floor = ring.attachNewNode(cm.generate())
    floor.setP(-90)                          # lie flat, facing up
    floor.setZ(-20)                          # the bottom edge of the four sky walls
    floor.setTexture(tex)
    floor.setLightOff()
    floor.setFogOff()
    floor.setTwoSided(True)
    return ring


# ------------------------------------------------------------ the stage
class Stage:
    """The current arena, its lights and sky. update() animates the lights."""

    def __init__(self, render, loader, arenas, arena=0):
        self.render, self.loader, self.arenas = render, loader, arenas
        self.root = None
        self.pulse_t0, self.pulse_rgb = -10.0, (1.0, 1.0, 1.0)
        self.imp_t0, self.imp_power, self.imp_rgb = -10.0, 0.0, (1.0, 0.8, 0.5)
        self.fog = None
        self._lights(render)
        if USE_FOG:
            try:
                self.fog = Fog("haze")
                render.setFog(self.fog)
            except Exception as exc:
                print("[stage] fog unavailable:", exc)
        self.set_arena(arena)

    def set_arena(self, idx):
        """Swap in another arena (model, sky, light colours and haze)."""
        idx %= len(self.arenas)
        spec = self.arenas[idx]
        if self.root is not None:
            self.root.removeNode()
        self.root = self.render.attachNewNode("arena")
        build_arena(self.root, self.loader, spec)
        sky_card(self.root, spec, self.loader)
        lights = spec["lights"]
        for p in ARENA_PRESETS:                 # the boxers look the same in every arena
            if CHARACTER_LIGHTS_FROM and p.get("match") == CHARACTER_LIGHTS_FROM:
                lights = p["lights"]
        for name, base in lights.items():
            if name == "amb":                   # brighter fill light (see AMBIENT_BOOST)
                base = tuple(min(1.0, c * AMBIENT_BOOST) for c in base)
            light = self.lc[name][0]
            light.setColor(Vec4(base[0], base[1], base[2], 1))
            self.lc[name] = (light, base)
        if self.fog is not None:
            col, density = spec["fog"]
            self.fog.setColor(col[0], col[1], col[2])
            self.fog.setExpDensity(density)

    def _lights(self, render):
        self.lc = {}

        def put(name, light, base, hpr=None, pos=None, look=None):
            light.setColor(Vec4(base[0], base[1], base[2], 1))
            np = render.attachNewNode(light)
            if hpr:
                np.setHpr(*hpr)
            if pos:
                np.setPos(*pos)
            if look:
                np.lookAt(*look)
            render.setLight(np)
            self.lc[name] = (light, base)
            return np

        put("amb", AmbientLight("amb"), (0.13, 0.14, 0.21))
        put("key", DirectionalLight("key"), (0.62, 0.59, 0.55), hpr=(20, -38, 0))
        put("rimA", DirectionalLight("rimA"), (0.60, 0.32, 0.13), hpr=(150, -20, 0))
        put("rimB", DirectionalLight("rimB"), (0.13, 0.36, 0.62), hpr=(210, -20, 0))
        for name, x, col in (("spotA", -2.4, (0.78, 0.69, 0.56)), ("spotB", 2.4, (0.60, 0.69, 0.78))):
            spot = Spotlight(name)
            lens = PerspectiveLens()
            lens.setFov(42)
            spot.setLens(lens)
            put(name, spot, col, pos=(x, -1.2, 8.5), look=(x / 3, 0, 0.8))
        self.impact_light = PointLight("impact")
        self.impact_light.setAttenuation(Vec3(1.0, 0.0, 1.2))
        self.impact_light.setColor(Vec4(0, 0, 0, 1))
        self.impact_np = render.attachNewNode(self.impact_light)
        self.impact_np.setPos(0, -0.4, 1.3)
        render.setLight(self.impact_np)

    # ------------------------------------------------------------- events
    def pulse(self, rgb, t):
        """Briefly tint the main lights (used for SUPER punches)."""
        self.pulse_t0, self.pulse_rgb = t, rgb

    def impact(self, pos, power, rgb, t):
        self.impact_np.setPos(pos[0], pos[1] - 0.2, pos[2])
        self.imp_t0, self.imp_power, self.imp_rgb = t, power, rgb

    # ------------------------------------------------------------- update
    def update(self, t):
        f = math.exp(-(t - self.pulse_t0) * 4.0) if t >= self.pulse_t0 else 0.0
        for name in ("key", "spotA", "spotB"):
            light, base = self.lc[name]
            c = [min(2.0, base[i] + self.pulse_rgb[i] * f * 0.65) for i in range(3)]
            light.setColor(Vec4(c[0], c[1], c[2], 1))

        k = math.exp(-(t - self.imp_t0) * 9.0) * self.imp_power if t >= self.imp_t0 else 0.0
        r, g, b = self.imp_rgb
        self.impact_light.setColor(Vec4(r * k * 1.6, g * k * 1.6, b * k * 1.6, 1))
