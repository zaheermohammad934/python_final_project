"""
pedestal.py

The round platform the boxer stands on in the character-select screen, with light shining
upward from its bottom edge and small sparks rising.
"""

import math
import random

from panda3d.core import (ColorBlendAttrib, Geom, GeomNode, GeomTriangles, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter, PNMImage, Texture, TextureStage)

from design import PEDESTAL_GLOW, PEDESTAL_HEIGHT, PEDESTAL_RADIUS, PEDESTAL_LIGHT_HEIGHT


def _strip(name, rows, seg):
    """rows: list of (radius, z, (r, g, b, a), v) from bottom to top; a closed ring of quads
    between each pair of rows. u runs once around."""
    vdata = GeomVertexData(name, GeomVertexFormat.getV3c4t2(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    for r, z, col, v in rows:
        for j in range(seg + 1):
            a = 2 * math.pi * j / seg
            vw.addData3(r * math.cos(a), r * math.sin(a), z)
            cw.addData4(*col)
            tw.addData2(j / seg, v)
    tris = GeomTriangles(Geom.UHStatic)
    row = seg + 1
    for i in range(len(rows) - 1):
        for j in range(seg):
            a, b = i * row + j, i * row + j + 1
            tris.addVertices(a, b, b + row)
            tris.addVertices(a, b + row, a + row)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def _disc(name, r, z, center_col, edge_col, seg):
    vdata = GeomVertexData(name, GeomVertexFormat.getV3c4t2(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    vw.addData3(0, 0, z)
    cw.addData4(*center_col)
    tw.addData2(0.5, 0.5)
    for j in range(seg + 1):
        a = 2 * math.pi * j / seg
        vw.addData3(r * math.cos(a), r * math.sin(a), z)
        cw.addData4(*edge_col)
        tw.addData2(0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a))
    tris = GeomTriangles(Geom.UHStatic)
    for j in range(seg):
        tris.addVertices(0, j + 1, j + 2)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def _beam_texture():
    """Light streaks: bright at the bottom (v=0), fading out to the top; uneven around."""
    w, h = 256, 64
    img = PNMImage(w, h, 4)
    rnd = random.Random(5)
    streaks = [(rnd.uniform(0, 1), rnd.uniform(0.004, 0.02), rnd.uniform(0.3, 1.0))
               for _ in range(38)]
    for x in range(w):
        u = x / w
        s = 0.22
        for c, wid, k in streaks:
            du = min(abs(u - c), 1 - abs(u - c))          # wraps around the ring
            s += k * math.exp(-(du / wid) ** 2)
        s = min(1.0, s)
        for y in range(h):
            v = 1.0 - y / (h - 1)                         # image row 0 is the top (v = 1)
            fade = (1.0 - v) ** 1.8
            img.setXelA(x, y, 1, 1, 1, s * fade)
    tex = Texture("pedestal_beams")
    tex.load(img)
    tex.setWrapU(Texture.WMRepeat)
    tex.setWrapV(Texture.WMClamp)
    return tex


def _glowing(np, order):
    np.setTransparency(True)
    np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha,
                                       ColorBlendAttrib.OOne))
    np.setDepthWrite(False)
    np.setTwoSided(True)
    np.setBin("fixed", order)


class Pedestal:
    def __init__(self, render, tex):
        R, H = PEDESTAL_RADIUS, PEDESTAL_HEIGHT
        gr, gg, gb = PEDESTAL_GLOW
        seg = 72
        self.root = render.attachNewNode("pedestal")
        self.root.setLightOff(1)
        self.root.setFogOff(1)
        self.root.setShaderOff(1)

        # the body: dark metal, a slightly wider base, a lit top edge
        dark, mid, edge = (0.035, 0.03, 0.04, 1), (0.09, 0.07, 0.08, 1), (0.22, 0.15, 0.13, 1)
        body = self.root.attachNewNode(_strip("pedestal_side", [
            (R * 1.06, -H, dark, 0), (R * 1.06, -H * 0.72, mid, 0),
            (R, -H * 0.62, dark, 0), (R, -0.02, mid, 0), (R * 0.985, 0.0, edge, 0)], seg))
        body.setTwoSided(True)
        self.root.attachNewNode(_disc("pedestal_step", R * 1.06, -H * 0.72, mid, mid, seg))
        self.root.attachNewNode(_disc("pedestal_top", R * 0.985, 0.0, (0.06, 0.05, 0.06, 1),
                                      (0.13, 0.1, 0.1, 1), seg))

        # glowing lines: one around the middle of the body, one ring on the top
        band = self.root.attachNewNode(_strip("pedestal_band", [
            (R * 1.005, -H * 0.45, (gr, gg, gb, 0.0), 0), (R * 1.005, -H * 0.38, (gr, gg, gb, 1), 0),
            (R * 1.005, -H * 0.31, (gr, gg, gb, 0.0), 0)], seg))
        _glowing(band, 5)
        top_ring = self.root.attachNewNode(_disc("pedestal_ring", R * 0.92, 0.004,
                                                 (1, 1, 1, 1), (1, 1, 1, 1), seg))
        top_ring.setTexture(tex["ring"])
        top_ring.setColor(gr, gg * 1.1, gb, 0.75)
        _glowing(top_ring, 5)
        inner = self.root.attachNewNode(_disc("pedestal_ring2", R * 0.55, 0.005,
                                              (1, 1, 1, 1), (1, 1, 1, 1), seg))
        inner.setTexture(tex["ring"])
        inner.setColor(gr, gg, gb, 0.35)
        _glowing(inner, 5)

        # light shining up from the bottom edge, all the way round
        self.beam_tex = _beam_texture()
        self.beams = []
        for r, hgt, alpha in ((R * 1.08, PEDESTAL_LIGHT_HEIGHT, 0.55),
                              (R * 1.14, PEDESTAL_LIGHT_HEIGHT * 0.6, 0.35)):
            b = self.root.attachNewNode(_strip("pedestal_beams", [
                (r, -H, (1, 1, 1, 1), 0.0), (r * 1.04, -H + hgt, (1, 1, 1, 1), 1.0)], seg))
            b.setTexture(self.beam_tex)
            b.setColor(gr, gg, gb, alpha)
            _glowing(b, 6)
            self.beams.append((b, alpha))

        # a pool of light on the "floor" under the platform
        cm_floor = self.root.attachNewNode(_disc("pedestal_pool", R * 2.3, -H - 0.01,
                                                 (1, 1, 1, 1), (1, 1, 1, 1), seg))
        cm_floor.setTexture(tex["glow"])
        cm_floor.setColor(gr, gg * 0.8, gb, 0.6)
        _glowing(cm_floor, 4)

        # small sparks drifting up from the edge
        self.sparks = []
        from panda3d.core import CardMaker
        cm = CardMaker("pedestal_spark")
        cm.setFrame(-1, 1, -1, 1)
        rnd = random.Random(11)
        for _ in range(36):
            np = self.root.attachNewNode(cm.generate())
            np.setTexture(tex["glow"])
            np.setBillboardPointEye()
            _glowing(np, 7)
            s = dict(np=np, a=rnd.uniform(0, 2 * math.pi), r=R * rnd.uniform(0.95, 1.12),
                     speed=rnd.uniform(0.25, 0.7), t=rnd.uniform(0, 1),
                     size=rnd.uniform(0.012, 0.03), life=rnd.uniform(1.6, 3.2))
            self.sparks.append(s)
        self.rnd = rnd
        self.root.hide()

    def show(self):
        self.root.show()

    def hide(self):
        self.root.hide()

    def update(self, t, dt):
        if self.root.isHidden():
            return
        gr, gg, gb = PEDESTAL_GLOW
        stage = TextureStage.getDefault()
        for i, (b, alpha) in enumerate(self.beams):
            b.setTexOffset(stage, (t * (0.012 if i == 0 else -0.008)) % 1.0, 0)
            pulse = 0.85 + 0.15 * math.sin(t * 1.7 + i * 1.3)
            b.setColor(gr, gg, gb, alpha * pulse)
        for s in self.sparks:
            s["t"] += dt / s["life"]
            if s["t"] >= 1.0:
                s["t"] = 0.0
                s["a"] = self.rnd.uniform(0, 2 * math.pi)
            k = s["t"]
            z = -PEDESTAL_HEIGHT + k * PEDESTAL_LIGHT_HEIGHT * 1.1
            a = s["a"] + 0.4 * k
            s["np"].setPos(s["r"] * math.cos(a), s["r"] * math.sin(a), z)
            s["np"].setScale(s["size"] * (1 - 0.5 * k))
            fade = min(1.0, k / 0.1) * (1 - k) ** 1.5
            s["np"].setColor(1.0, 0.55 + 0.3 * (1 - k), 0.2, fade)
