"""
shapes.py

Drawing tools: small helpers, simple 3D shapes, textures painted in code,
flat 2D shapes for the HUD and menus, slanted bars and button plates.
"""

import math

from panda3d.core import (ColorBlendAttrib, Filename, Geom, GeomNode, GeomTriangles,
                          GeomVertexData, GeomVertexFormat, GeomVertexWriter, Material, NodePath,
                          PNMImage, Texture, TransparencyAttrib, Vec4)

from design import _smooth


def lerp(a, b, k):
    return a + (b - a) * k


def panda_path(path):
    return Filename.fromOsSpecific(path).getFullpath()


# ------------------------------------------------------ procedural meshes
def _mesh(name, tris):
    """tris: list of triangles, each ((pos, normal), (pos, normal), (pos, normal))."""
    vdata = GeomVertexData(name, GeomVertexFormat.getV3n3(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    prim = GeomTriangles(Geom.UHStatic)
    i = 0
    for tri in tris:
        for pos, nor in tri:
            vw.addData3(*pos)
            nw.addData3(*nor)
        prim.addVertices(i, i + 1, i + 2)
        i += 3
    geom = Geom(vdata)
    geom.addPrimitive(prim)
    node = GeomNode(name)
    node.addGeom(geom)
    np = NodePath(node)
    np.setTwoSided(True)
    return np


def make_box(sx, sy, sz):
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [
        ((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
        ((-1, 0, 0), [(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)]),
        ((0, 1, 0), [(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz), (-hx, -hy, -hz)]),
    ]
    tris = []
    for n, c in faces:
        tris.append(((c[0], n), (c[1], n), (c[2], n)))
        tris.append(((c[0], n), (c[2], n), (c[3], n)))
    return _mesh("box", tris)


_MATERIALS = {}


def colorize(np, rgb, shine=20.0, spec=0.2):
    key = (tuple(rgb), shine, spec)
    if key not in _MATERIALS:
        m = Material()
        m.setDiffuse(Vec4(rgb[0], rgb[1], rgb[2], 1))
        m.setAmbient(Vec4(rgb[0], rgb[1], rgb[2], 1))
        m.setSpecular(Vec4(spec, spec, spec, 1))
        m.setShininess(shine)
        _MATERIALS[key] = m
    np.setMaterial(_MATERIALS[key], 1)
    return np


def add(parent, np, rgb, pos=(0, 0, 0), scale=(1, 1, 1), hpr=(0, 0, 0), shine=20.0, spec=0.2):
    np.reparentTo(parent)
    np.setPos(*pos)
    np.setScale(*scale)
    np.setHpr(*hpr)
    colorize(np, rgb, shine, spec)
    return np



# ------------------------------------------------ procedural textures (no files!)
def make_texture(name, w, h, pixel):
    """pixel(u, v) -> (r, g, b, a). u runs -1..1 left to right, v runs 1..-1 top to bottom."""
    img = PNMImage(w, h, 4)
    for y in range(h):
        v = 1.0 - 2.0 * y / (h - 1)
        for x in range(w):
            u = 2.0 * x / (w - 1) - 1.0
            r, g, b, a = pixel(u, v)
            img.setXelA(x, y, r, g, b, a)
    tex = Texture(name)
    tex.load(img)
    tex.setWrapU(Texture.WMClamp)
    tex.setWrapV(Texture.WMClamp)
    return tex




def _glow_px(u, v):
    d = math.hypot(u, v)
    return (1, 1, 1, 0.0 if d >= 1 else (1 - d) ** 2)


def _star_px(u, v):
    d = math.hypot(u, v)
    if d >= 1:
        return (1, 1, 1, 0)
    spikes = abs(math.cos(math.atan2(v, u) * 3.0)) ** 14          # six sharp spikes
    core = math.exp(-d * d * 22.0)
    a = min(1.0, core + spikes * (1 - d) ** 2 * 1.2 + 0.25 * (1 - d) ** 3)
    return (1.0, 0.85 + 0.15 * (1 - d), 0.55 + 0.45 * (1 - d), a)


def _ring_px(u, v):
    d = math.hypot(u, v)
    return (1, 0.92, 0.65, 0.0 if d >= 1 else math.exp(-((d - 0.82) / 0.07) ** 2))


def _vignette_px(u, v):
    d = math.hypot(u, v)
    return (1, 1, 1, _smooth(0.5, 1.4, d) ** 1.3)


def _speed_px(u, v):
    d = math.hypot(u, v)
    wedge = (math.atan2(v, u) + math.pi) / (2 * math.pi) * 120.0
    n, f = int(wedge), wedge % 1.0
    strength = ((n * 7919 + 13) % 97) / 96.0                      # random length per line
    taper = max(0.0, 1.0 - abs(f - 0.5) * 2.0)
    return (1, 1, 1, min(1.0, taper ** 2 * strength ** 2 * 1.6 * _smooth(0.35, 1.0, d)))


def make_textures():
    return dict(glow=make_texture("glow", 64, 64, _glow_px),
                star=make_texture("star", 128, 128, _star_px),
                ring=make_texture("ring", 128, 128, _ring_px),
                vig=make_texture("vig", 128, 128, _vignette_px),
                speed=make_texture("speed", 256, 256, _speed_px))


# ------------------------------------------------------- extra mesh helpers
def additive(np, order=10):
    """Glowing see-through look: adds its colour to what is behind it."""
    np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha,
                                       ColorBlendAttrib.OOne))
    np.setDepthWrite(False)
    np.setLightOff()
    np.setBin("fixed", order)
    return np


# ---------------------------------------------------------- 2D HUD shapes
def poly2d(parent, pts, color):
    """Flat-coloured polygon (convex) in 2D screen space. pts: [(x, z), ...]."""
    vdata = GeomVertexData("poly2d", GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    for x, z in pts:
        vw.addData3(x, 0, z)
        cw.addData4(*color)
    prim = GeomTriangles(Geom.UHStatic)
    for i in range(1, len(pts) - 1):
        prim.addVertices(0, i, i + 1)
    geom = Geom(vdata)
    geom.addPrimitive(prim)
    node = GeomNode("poly2d")
    node.addGeom(geom)
    np = parent.attachNewNode(node)
    np.setTwoSided(True)
    if color[3] < 1:
        np.setTransparency(TransparencyAttrib.MAlpha)
    return np


def para_pts(ox, z0, length, h, slant, d, pad=0.0):
    """Corners of a slanted bar that starts at x=ox and grows in direction d (+1/-1)."""
    xi, xo = ox - d * pad, ox + d * (length + pad)
    return [(xi, z0 - pad), (xo, z0 - pad),
            (xo + d * slant, z0 + h + pad), (xi + d * slant, z0 + h + pad)]


def hex_pts(cx, cz, r):
    return [(cx + r * math.cos(math.radians(a)), cz + r * math.sin(math.radians(a)))
            for a in range(0, 360, 60)]


def diamond_pts(cx, cz, r):
    return [(cx - r, cz), (cx, cz - r), (cx + r, cz), (cx, cz + r)]


class SlantBar:
    """A glossy slanted bar whose fill can change every frame (health, super meter).
    Local origin = the inner end of the bar; it grows in direction d (+1 right, -1 left)."""

    def __init__(self, parent, length, height, slant, d, top, bot):
        self.length, self.height, self.slant, self.d = length, height, slant, d
        self.frac = None
        vdata = GeomVertexData("bar", GeomVertexFormat.getV3c4(), Geom.UHDynamic)
        vw = GeomVertexWriter(vdata, "vertex")
        cw = GeomVertexWriter(vdata, "color")
        for _ in range(4):
            vw.addData3(0, 0, 0)
            cw.addData4(1, 1, 1, 1)
        prim = GeomTriangles(Geom.UHStatic)
        prim.addVertices(0, 1, 2)
        prim.addVertices(0, 2, 3)
        self.geom = Geom(vdata)
        self.geom.addPrimitive(prim)
        node = GeomNode("bar")
        node.addGeom(self.geom)
        self.np = parent.attachNewNode(node)
        self.np.setTwoSided(True)
        self.set_color(top, bot)
        self.set_fill(1.0)

    def set_color(self, top, bot):
        cw = GeomVertexWriter(self.geom.modifyVertexData(), "color")
        cw.setRow(0)
        for c in (bot, bot, top, top):
            cw.addData4(*c)

    def set_fill(self, frac):
        frac = max(0.0, min(1.0, frac))
        if self.frac is not None and abs(frac - self.frac) < 1e-4:
            return
        self.frac = frac
        d, sl, h = self.d, self.slant * self.d, self.height
        outer = d * self.length * frac
        vw = GeomVertexWriter(self.geom.modifyVertexData(), "vertex")
        vw.setRow(0)
        vw.addData3(0, 0, 0)
        vw.addData3(outer, 0, 0)
        vw.addData3(outer + sl, 0, h)
        vw.addData3(sl, 0, h)


def shade(rgb, k):
    return (max(0.0, min(1.0, rgb[0] * k)), max(0.0, min(1.0, rgb[1] * k)),
            max(0.0, min(1.0, rgb[2] * k)), 1.0)




class Plate:
    """A slanted fighting-game button plate with normal / hover / selected looks."""
    LOOKS = {"normal": ((0.05, 0.06, 0.11, 0.80), (0.42, 0.36, 0.24, 0.95), 0.06),
             "hover": ((0.18, 0.10, 0.13, 0.90), (1.0, 0.80, 0.30, 1.0), 0.10),
             "selected": ((0.82, 0.12, 0.17, 0.97), (1.0, 0.84, 0.32, 1.0), 0.16),
             "primary": ((0.60, 0.08, 0.12, 0.95), (1.0, 0.84, 0.32, 1.0), 0.12)}

    def __init__(self, parent, x, z, w, h, slant=0.035):
        self.node = parent.attachNewNode("plate")
        self.edge = poly2d(self.node, para_pts(x, z, w, h, slant, 1, 0.009), (1, 1, 1, 0.99))
        self.fill = poly2d(self.node, para_pts(x, z, w, h, slant, 1, 0.0), (1, 1, 1, 0.99))
        self.shine = poly2d(self.node, para_pts(x + slant * 0.5, z + h * 0.5, w, h * 0.5,
                                                slant * 0.5, 1, 0.0), (1, 1, 1, 0.99))
        self.look = None
        self.set_look("normal")

    def set_look(self, name):
        if name == self.look:
            return
        self.look = name
        fill, edge, shine = self.LOOKS[name]
        self.fill.setColor(*fill)
        self.edge.setColor(*edge)
        self.shine.setColor(1, 1, 1, shine)
