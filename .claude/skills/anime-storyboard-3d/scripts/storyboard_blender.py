"""在 Blender 里搭小人和场景、架相机、渲染分镜。由 run.py 调用，也可以直接：
  blender -b [你的场景.blend] -P storyboard_blender.py -- shots.json 输出目录 [--animatic] [--step 2] [--res 960]
支持 Blender 4.2 以上（在 5.3 上实测）。
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shotlib as L                                  # noqa: E402
from figure import POSES, joints                     # noqa: E402

MOODS = {   # 天空上/下, 阳光方向(指向太阳), 暗部染色, 亮部染色, 轮廓光
    "day": ((0.36, 0.62, 0.92), (0.86, 0.94, 1.0), (-0.45, -0.75, 0.8), (0.70, 0.72, 0.90), (1, 1, 1), None),
    "dusk": ((0.33, 0.30, 0.56), (1.0, 0.62, 0.38), (-0.9, -0.35, 0.42), (0.55, 0.44, 0.66), (1.0, 0.86, 0.74), (1.0, 0.72, 0.42)),
    "night": ((0.03, 0.05, 0.14), (0.14, 0.19, 0.36), (0.6, -0.5, 0.8), (0.32, 0.36, 0.62), (0.68, 0.76, 0.98), (0.55, 0.72, 1.0)),
    "rain": ((0.42, 0.47, 0.54), (0.66, 0.70, 0.74), (0.2, -0.5, 1.0), (0.62, 0.66, 0.78), (0.88, 0.91, 0.95), None),
    "stage": ((0.02, 0.02, 0.06), (0.10, 0.05, 0.20), (0.35, -0.7, 0.9), (0.40, 0.32, 0.62), (1.0, 0.95, 0.98), (0.45, 0.85, 1.0)),
}
OUTLINE = (0.035, 0.03, 0.06)


def srgb(c):
    """十六进制或 0–1 显示色 → Blender 内部的线性色。"""
    if isinstance(c, str):
        c = c.lstrip("#")
        c = tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c[:3])


def pick_engine(scene, want=None):
    ids = {}
    for e in ([want] if want else []) + ["BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"]:
        try:
            scene.render.engine = e
            return e
        except TypeError:
            ids[e] = 1
    raise SystemExit("这个 Blender 没有可用的 EEVEE 引擎：%s" % list(ids))


# ---------- 材质 ----------
class Mats:
    def __init__(self, mood, engine):
        self.sky_top, self.sky_bot, sun, self.shade, self.light, self.rim = MOODS[mood]
        self.sun, self.cycles, self.cache = Vector(sun).normalized(), engine == "CYCLES", {}

    def _new(self, name):
        m = bpy.data.materials.new("SB_" + name)
        m.use_nodes = True
        m.node_tree.nodes.clear()
        return m, m.node_tree.nodes, m.node_tree.links

    def flat(self, color, tag="flat", alpha=1.0):
        key = (tag, tuple(color) if not isinstance(color, str) else color, alpha)
        if key not in self.cache:
            m, n, l = self._new(tag)
            e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
            e.inputs[0].default_value = (*srgb(color), 1)
            if alpha < 1:
                t, mx = n.new("ShaderNodeBsdfTransparent"), n.new("ShaderNodeMixShader")
                mx.inputs[0].default_value = alpha
                l.new(t.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], o.inputs[0])
                if hasattr(m, "surface_render_method"):
                    m.surface_render_method = "BLENDED"
            else:
                l.new(e.outputs[0], o.inputs[0])
            self.cache[key] = m
        return self.cache[key]

    def glow(self):
        """灯管：发光，但从天花板背面看是透明的。"""
        if "glow" not in self.cache:
            m = self.flat((1, 1, 0.96), "glow_src").copy()
            m.use_backface_culling = True
            self.cache["glow"] = m
        return self.cache["glow"]

    def halo(self):
        """剪影背后的光晕（夜景/舞台太暗时才需要）。"""
        if "halo" not in self.cache:
            m, n, l = self._new("halo")
            tc, g, r = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexGradient"), n.new("ShaderNodeValToRGB")
            t, e, mx, o = n.new("ShaderNodeBsdfTransparent"), n.new("ShaderNodeEmission"), n.new("ShaderNodeMixShader"), n.new("ShaderNodeOutputMaterial")
            g.gradient_type = "SPHERICAL"
            r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (0, 0, 0, 1), (1, 1, 1, 1)
            r.color_ramp.elements[1].position = 0.62
            e.inputs[0].default_value = (*srgb(self.rim or self.sky_bot), 1)
            e.inputs[1].default_value = 1.25
            l.new(tc.outputs["Object"], g.inputs[0]); l.new(g.outputs[0], r.inputs[0]); l.new(r.outputs[0], mx.inputs[0])
            l.new(t.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], o.inputs[0])
            if hasattr(m, "surface_render_method"):
                m.surface_render_method = "BLENDED"
            self.cache["halo"] = m
        return self.cache["halo"]

    def outline(self):
        if "outline" not in self.cache:
            m = self.flat(OUTLINE, "outline_src").copy()
            m.name = "SB_outline"
            m.use_backface_culling = True             # 只露出外翻壳的背面 = 描边
            if hasattr(m, "use_backface_culling_shadow"):
                m.use_backface_culling_shadow = True
            if self.cycles:                           # Cycles 不认背面剔除，用节点做
                n, l = m.node_tree.nodes, m.node_tree.links
                o = next(x for x in n if x.type == "OUTPUT_MATERIAL")
                e = next(x for x in n if x.type == "EMISSION")
                g, t, mx = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeBsdfTransparent"), n.new("ShaderNodeMixShader")
                l.new(g.outputs["Backfacing"], mx.inputs[0]); l.new(e.outputs[0], mx.inputs[1]); l.new(t.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], o.inputs[0])
            self.cache["outline"] = m
        return self.cache["outline"]

    def toon(self, color, rim=True, cull=False):
        """两段式赛璐璐：漫反射 → Shader to RGB → 硬边色阶 → 亮/暗两色。"""
        key = ("toon", tuple(color) if not isinstance(color, str) else color, rim, cull)
        if key in self.cache:
            return self.cache[key]
        base = srgb(color)
        lit = [b * k for b, k in zip(base, srgb(self.light))]
        dark = [b * k for b, k in zip(base, srgb(self.shade))]
        m, n, l = self._new("toon")
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = (*dark, 1)
        ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.30, (*lit, 1)
        if self.cycles:
            g, d = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeVectorMath")
            d.operation, d.inputs[1].default_value = "DOT_PRODUCT", self.sun
            l.new(g.outputs["Normal"], d.inputs[0]); l.new(d.outputs["Value"], ramp.inputs[0])
        else:
            d, s = n.new("ShaderNodeBsdfDiffuse"), n.new("ShaderNodeShaderToRGB")
            d.inputs[0].default_value = (1, 1, 1, 1)
            l.new(d.outputs[0], s.inputs[0]); l.new(s.outputs[0], ramp.inputs[0])
        out, e, last = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission"), ramp.outputs[0]
        if rim and self.rim:
            w, r, mix = n.new("ShaderNodeLayerWeight"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeMixRGB")
            w.inputs[0].default_value = 0.5
            r.color_ramp.interpolation, r.color_ramp.elements[1].position = "CONSTANT", 0.80
            r.color_ramp.elements[1].color = (0.55, 0.55, 0.55, 1)
            mix.inputs[2].default_value = (*srgb(self.rim), 1)
            l.new(w.outputs["Facing"], r.inputs[0]); l.new(r.outputs[0], mix.inputs[0]); l.new(last, mix.inputs[1])
            last = mix.outputs[0]
        l.new(last, e.inputs[0]); l.new(e.outputs[0], out.inputs[0])
        m.use_backface_culling = cull
        self.cache[key] = m
        return m

    def gradient_sky(self):
        m, n, l = self._new("sky")
        g, s, r = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeMapRange")
        c, e, o = n.new("ShaderNodeValToRGB"), n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
        r.inputs[1].default_value, r.inputs[2].default_value = -3, 38
        c.color_ramp.elements[0].color, c.color_ramp.elements[1].color = (*srgb(self.sky_bot), 1), (*srgb(self.sky_top), 1)
        l.new(g.outputs["Position"], s.inputs[0]); l.new(s.outputs[2], r.inputs[0]); l.new(r.outputs[0], c.inputs[0])
        l.new(c.outputs[0], e.inputs[0]); l.new(e.outputs[0], o.inputs[0])
        return m


# ---------- 造型工具 ----------
class Mesh:
    def __init__(self):
        self.v, self.f, self.m, self.mats = [], [], [], []

    def mat(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def grid(self, rings, mat, cap=True, closed=True):
        """rings: 若干圈点，圈与圈之间连成面。"""
        i, b, k = self.mat(mat), len(self.v), len(rings[0])
        for r in rings:
            self.v += [tuple(p) for p in r]
        for a in range(len(rings) - 1):
            for j in range(k if closed else k - 1):
                q = (j + 1) % k
                self.f.append((b + a * k + j, b + a * k + q, b + (a + 1) * k + q, b + (a + 1) * k + j)); self.m.append(i)
        if cap and closed:
            self.f.append(tuple(b + j for j in reversed(range(k)))); self.m.append(i)
            self.f.append(tuple(b + (len(rings) - 1) * k + j for j in range(k))); self.m.append(i)

    def tube(self, pts, radii, mat, seg=12, flat=1.0, side=None, smooth=0):
        """沿一串点放样；flat<1 压扁（头发束）。"""
        pts, radii = [Vector(p) for p in pts], list(radii)
        if smooth and len(pts) > 2:                   # Catmull-Rom 细分，头发不再有折角
            P, R2, Q = [pts[0]] + pts + [pts[-1]], [], []
            for a in range(1, len(P) - 2):
                for k in range(smooth):
                    t = k / smooth
                    Q.append(0.5 * (2 * P[a] + (P[a + 1] - P[a - 1]) * t + (2 * P[a - 1] - 5 * P[a] + 4 * P[a + 1] - P[a + 2]) * t * t + (3 * P[a] - P[a - 1] - 3 * P[a + 1] + P[a + 2]) * t ** 3))
                    R2.append(L.lerp(radii[a - 1], radii[a], t))
            pts, radii = Q + [pts[-1]], R2 + [radii[-1]]
        rings = []
        ref = None
        for a, p in enumerate(pts):
            d = (pts[min(a + 1, len(pts) - 1)] - pts[max(a - 1, 0)]).normalized()
            x = Vector(side) if side else (ref or (Vector((1, 0, 0)) if abs(d.x) < 0.9 else Vector((0, 1, 0))))
            x = (x - d * x.dot(d)).normalized()
            ref = x
            y = d.cross(x)
            r = radii[a]
            rings.append([p + x * math.cos(t) * r + y * math.sin(t) * r * flat for t in (2 * math.pi * j / seg for j in range(seg))])
        self.grid(rings, mat)

    def limb(self, a, b, r1, r2, mat, seg=12):
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        self.tube([a - d * r1 * 0.95, a - d * r1 * 0.6, a, b, b + d * r2 * 0.6, b + d * r2 * 0.95], [r1 * 0.3, r1 * 0.8, r1, r2, r2 * 0.8, r2 * 0.3], mat, seg)

    def ball(self, c, r, mat, seg=14):
        rx, ry, rz = r if isinstance(r, tuple) else (r, r, r)
        rings = [[(c[0] + rx * math.sin(p) * math.cos(t), c[1] + ry * math.sin(p) * math.sin(t), c[2] - rz * math.cos(p))
                  for t in (2 * math.pi * j / seg for j in range(seg))] for p in (math.pi * (0.04 + 0.92 * i / 8) for i in range(9))]
        self.grid(rings, mat)

    def box(self, lo, hi, mat):
        x0, y0, z0 = lo
        x1, y1, z1 = hi
        self.grid([[(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]], mat)

    def poly(self, pts, mat):
        b = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(b, b + len(pts)))); self.m.append(self.mat(mat))

    def build(self, name, smooth=True):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.m)
        me.polygons.foreach_set("use_smooth", [smooth] * len(self.f))
        me.update()
        return me


def head_wd(z):
    """头部在高度 z 处的半宽、半深（局部单位=身高）。"""
    if z >= 0:
        k = math.sqrt(max(0, 1 - (z / 0.078) ** 2))
        return 0.063 * k, 0.066 * k
    t = min(1, -z / 0.078)
    e = math.sqrt(max(0, 1 - t ** 5))
    return 0.063 * (1 - 0.50 * t ** 1.7) * e, 0.066 * (1 - 0.18 * t) * e


def face_y(x, z, off=0.0015):
    w, d = head_wd(z)
    return -d * math.sqrt(max(0.0, 1 - (x / max(w, 1e-4)) ** 2)) - off


EXPR = {   # 眼睛开合, 眉内侧高低, 眉整体高, 嘴型, 眼泪, 脸红
    "neutral": (1.0, 0, 0, "line", 0, 0), "smile": (0.92, 0, 0.002, "smile", 0, 1), "sad": (0.78, 0.006, 0, "frown", 0, 0),
    "cry": (0.62, 0.008, 0.001, "open_small", 1, 1), "shout": (1.06, -0.006, -0.001, "open", 0, 0), "sing": (0.85, 0.003, 0.002, "open", 0, 0),
    "angry": (0.84, -0.008, -0.003, "frown", 0, 0), "shock": (1.18, 0.003, 0.006, "open_small", 0, 0), "closed": (0.0, 0.002, 0, "line", 0, 0),
    "smirk": (0.74, -0.003, 0.001, "smile", 0, 0),
}


def make_face(M, c, expr):
    """五官贴片：眼白、虹膜、瞳孔、高光、睫毛、眉、嘴。单独成一个物体，不描边。"""
    op, inner, bup, mouth, tear, blush = EXPR.get(expr, EXPR["neutral"])
    fm = Mesh()

    def decal(pts, color, off):
        fm.poly([(x, face_y(x, z, off), z) for x, z in pts], M.flat(color, "face"))

    def oval(cx, cz, rx, rz, n=18, top=None):
        out = []
        for i in range(n):
            t = 2 * math.pi * i / n
            z = cz + rz * math.sin(t)
            out.append((cx + rx * math.cos(t), min(z, top) if top is not None else z))
        return out

    eye = c.get("eyes", "#5a7fa8")
    er = [int(eye.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    for s in (1, -1):
        cx, cz = 0.0275 * s, -0.014
        if op > 0.05:
            lid = cz + 0.0175 * op * (0.92 if op < 1 else 1)
            decal(oval(cx, cz, 0.0150, 0.0165 * op), (0.98, 0.98, 1.0), 0.0012)
            decal(oval(cx - 0.001 * s, cz - 0.0008, 0.0108, 0.0158 * min(op, 1.05), top=lid), [x * 0.42 for x in er], 0.0020)
            decal(oval(cx - 0.001 * s, cz - 0.0062 * op, 0.0086, 0.0088 * op), er, 0.0026)
            decal(oval(cx - 0.001 * s, cz + 0.001, 0.0042, 0.0072 * op), [x * 0.2 for x in er], 0.0031)
            decal(oval(cx + 0.0042, cz + 0.0072 * op, 0.0034, 0.0042 * op), (1, 1, 1), 0.0040)
            decal(oval(cx - 0.0050, cz - 0.0078 * op, 0.0018, 0.0022 * op), (1, 1, 1), 0.0040)
            h = cz + 0.0150 * op
            up = [(cx + s * u, h + v - inner * u / 0.016 * 0.55) for u, v in ((-0.0150, -0.0050), (-0.0085, 0.0012), (0.0, 0.0030), (0.0095, 0.0010), (0.0180, -0.0065), (0.0145, -0.0072), (0.0085, -0.0020), (0.0, -0.0005), (-0.0085, -0.0022), (-0.0140, -0.0066))]
            decal(up if s > 0 else up[::-1], OUTLINE, 0.0036)
        else:
            up = [(cx + s * u, cz + v) for u, v in ((-0.014, 0.0), (-0.006, -0.0052), (0.004, -0.0060), (0.016, 0.0005), (0.004, -0.0090), (-0.006, -0.0080))]
            decal(up if s > 0 else up[::-1], OUTLINE, 0.0036)
        bz = 0.0145 + bup
        br = [(cx - s * 0.0125, bz + inner), (cx, bz + 0.0030 + inner * 0.3), (cx + s * 0.0150, bz - 0.0010 - inner * 0.4), (cx, bz + 0.0052 + inner * 0.3)]
        hair = c.get("hair", "#6b6f86")
        decal(br, [x * 0.6 for x in _hex(hair)], 0.0022)
        if blush:
            decal(oval(cx + 0.006 * s, -0.036, 0.0095, 0.0036), (0.99, 0.72, 0.68), 0.0010)
        if tear:
            for dx, dz, r in ((0.004, -0.036, 0.0034), (0.0065, -0.050, 0.0042)):
                decal([(cx + s * dx, dz + r * 2.1), (cx + s * dx + r, dz), (cx + s * dx, dz - r), (cx + s * dx - r, dz)], (0.72, 0.90, 1.0), 0.0030)
    z = -0.0500
    if mouth == "line":
        decal([(-0.0075, z), (0.0, z + 0.0010), (0.0075, z), (0.0, z - 0.0010)], (0.55, 0.25, 0.28), 0.0016)
    elif mouth in ("smile", "frown"):
        k = 1 if mouth == "smile" else -1
        decal([(-0.011, z + 0.0035 * k), (0, z - 0.0026 * k), (0.011, z + 0.0035 * k), (0, z - 0.0052 * k)], (0.55, 0.25, 0.28), 0.0016)
    else:
        rx, rz = (0.0125, 0.0115) if mouth == "open" else (0.0068, 0.0058)
        decal(oval(0, z - 0.002, rx, rz), (0.48, 0.16, 0.20), 0.0016)
        decal(oval(0, z - 0.002 - rz * 0.45, rx * 0.65, rz * 0.45), (0.93, 0.50, 0.50), 0.0022)
    decal([(-0.0012, -0.029), (0.0014, -0.0305), (-0.0004, -0.0318)], (0.80, 0.55, 0.50), 0.0030)
    return fm


def _hex(c):
    if not isinstance(c, str):
        return c
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def make_head(M, c):
    hm, skin, hair = Mesh(), M.toon(c.get("skin", "#ffe3d3")), M.toon(c.get("hair", "#6b6f86"))
    seg = 28
    rings = []
    for i in range(17):
        z = -0.0776 + 0.1552 * i / 16
        w, d = head_wd(z)
        rings.append([(w * math.cos(t), d * math.sin(t), z) for t in (2 * math.pi * j / seg for j in range(seg))])
    hm.grid(rings, skin)
    for s in (1, -1):
        hm.ball((0.0635 * s, 0.004, -0.020), (0.007, 0.011, 0.015), skin, 8)
    # 头发：后脑壳 + 刘海束 + 鬓发 + 发型
    b, k = len(hm.v), hm.mat(hair)
    cols, rows = 32, 12
    for i in range(rows + 1):
        p = math.pi * 0.72 * i / rows
        for j in range(cols):
            t = 2 * math.pi * j / cols
            hm.v.append((0.0725 * math.sin(p) * math.cos(t), 0.0765 * math.sin(p) * math.sin(t) + 0.004, 0.086 * math.cos(p)))
    for i in range(rows):
        for j in range(cols):
            q = (j + 1) % cols
            t = 2 * math.pi * (j + 0.5) / cols
            if math.sin(t) < -0.30 and i >= 5:        # 露出脸
                continue
            hm.f.append((b + (i + 1) * cols + j, b + (i + 1) * cols + q, b + i * cols + q, b + i * cols + j)); hm.m.append(k)
    rnd = random.Random(c["id"] + c.get("hair", ""))
    for x in (-0.050, -0.034, -0.017, 0.001, 0.019, 0.036, 0.051):
        tip, tx = -0.004 + abs(x) * -0.25 + rnd.uniform(-0.008, 0.005), x + rnd.uniform(-0.007, 0.007)
        pts = []
        for z, u in ((0.070, 0.35), (0.050, 0.8), (0.026, 1.0), (tip, 1.0)):
            px = x * u if z > 0.03 else L.lerp(x, tx, 1 if z == tip else 0.4)
            pts.append((px, min(face_y(px, z, 0.007), -0.012), z))
        hm.tube(pts, [0.012, 0.0135, 0.0115, 0.0012], hair, 10, 0.36, side=(1, 0, 0), smooth=4)
    for s in (1, -1):
        hm.tube([(0.060 * s, -0.030, 0.030), (0.068 * s, -0.030, -0.010), (0.066 * s, -0.032, -0.050), (0.060 * s, -0.036, -0.094)], [0.010, 0.012, 0.010, 0.001], hair, 10, 0.6, smooth=4)
    style = c.get("hairstyle", "bob")
    if style == "ahoge" or c.get("ahoge"):
        hm.tube([(0, 0, 0.082), (0.012, -0.012, 0.108), (0.034, -0.016, 0.112), (0.046, -0.016, 0.096)], [0.005, 0.005, 0.004, 0.0008], hair, 8, smooth=4)
    drop = {"short": 0.060, "bob": 0.100, "ahoge": 0.100, "long": 0.300, "twin": 0.080, "pony": 0.070}.get(style, 0.10)
    k, b, cols, rows = hm.mat(hair), len(hm.v), 54, 10  # 后发：一整片带凹槽的壳，下沿剪成尖尖的发束
    teeth = 9
    for i in range(rows + 1):
        u = i / rows
        for j in range(cols + 1):
            t = math.radians(-24 + 228 * j / cols)
            ph = (j / cols * teeth) % 1.0
            wave = 1 - abs(ph * 2 - 1)                    # 0=束与束之间, 1=束尖
            z = 0.034 - (0.034 + drop * (0.80 + 0.20 * wave) + 0.012 * math.sin(int(j / cols * teeth) * 2.4)) * u
            puff = 1 + 0.10 * math.sin(math.pi * min(1, u * 1.25)) - (0.16 if style != "long" else 0.05) * u ** 2
            r = puff * (1 + 0.035 * wave * u)
            hm.v.append((0.0715 * math.cos(t) * r, 0.0755 * math.sin(t) * r + 0.004, z))
    for i in range(rows):
        for j in range(cols):
            q = b + i * (cols + 1) + j
            hm.f.append((q + cols + 1, q + cols + 2, q + 1, q)); hm.m.append(k)
    if style == "twin":
        for s in (1, -1):
            hm.tube([(0.066 * s, 0.020, 0.040), (0.105 * s, 0.026, 0.030), (0.122 * s, 0.030, -0.080), (0.108 * s, 0.026, -0.240)], [0.010, 0.026, 0.026, 0.002], hair, 12, smooth=5)
            hm.ball((0.074 * s, 0.021, 0.040), 0.013, M.toon(c.get("accent", "#d64f6a")), 8)
    if style == "pony":
        hm.tube([(0, 0.070, 0.050), (0, 0.112, 0.056), (0, 0.128, -0.050), (0, 0.108, -0.220)], [0.010, 0.026, 0.026, 0.002], hair, 12, smooth=5)
        hm.ball((0, 0.080, 0.052), 0.014, M.toon(c.get("accent", "#d64f6a")), 8)
    return hm


def make_body(M, c, pose):
    j = {k: (Vector(v) if isinstance(v, tuple) and k != "head_rot" else v) for k, v in joints(pose).items()}
    bm = Mesh()
    skin, coat, shirt = M.toon(c.get("skin", "#ffe3d3")), M.toon(c.get("outfit_color", "#3d4668")), M.toon("#f4f4f8")
    skirt, sock, shoe = M.toon(c.get("skirt_color", "#59617f")), M.toon(c.get("sock_color", "#2b2f42")), M.toon("#3a2a28")
    R = Matrix.Rotation(math.radians(j["lean"]), 3, "X")
    hip = j["hip"]
    ring = lambda z, w, d, y=0.0: [hip + R @ Vector((w * math.cos(t), d * math.sin(t) + y, z)) for t in (2 * math.pi * k / 20 for k in range(20))]
    bm.limb(j["neck"] - R @ Vector((0, 0, 0.035)), j["head"] - R @ Vector((0, 0, 0.05)), 0.021, 0.021, skin)
    bm.grid([ring(-0.02, 0.066, 0.052), ring(0.05, 0.057, 0.044), ring(0.11, 0.054, 0.042), ring(0.19, 0.066, 0.053, -0.005), ring(0.25, 0.074, 0.048, -0.002),
             ring(0.295, 0.082, 0.038), ring(0.318, 0.050, 0.030), ring(0.326, 0.026, 0.024)], coat)
    P = lambda x, y, z: hip + R @ Vector((x, y, z))
    bm.poly([P(-0.026, -0.036, 0.318), P(0, -0.064, 0.200), P(0.026, -0.036, 0.318)], shirt)
    acc = M.toon(c.get("accent", "#d64f6a"))
    for s in (1, -1):                                 # 领结
        bm.poly([P(0, -0.064, 0.262), P(0.026 * s, -0.066, 0.276), P(0.026 * s, -0.066, 0.248)][::s], acc)
        bm.poly([P(0, -0.064, 0.262), P(0.004 * s, -0.070, 0.205), P(0.016 * s, -0.069, 0.210)][::-s], acc)
    # 下装
    pants = c.get("outfit", "pants") != "skirt"
    legs = {s: (j["hip" + s], j["knee" + s], j["ankle" + s]) for s in "LR"}
    if not pants:
        d = sum(((legs[s][1] - legs[s][0]) for s in "LR"), Vector()).normalized()
        bend = max(0, d.dot(Vector((0, -1, 0))))
        x = Vector((1, 0, 0))
        y = d.cross(x).normalized()
        rings = []
        for u, r, q in ((0.0, 0.060, 0.050), (0.06, 0.078, 0.066), (0.14, 0.098, 0.083), (0.215, 0.116, 0.098)):
            p = hip + Vector((0, 0, 0.022)) * (1 - u / 0.215) + d * u + Vector((0, 0, -0.012 * bend))
            rings.append([p + x * math.cos(t) * r * (1 + 0.055 * (k % 2) * u / 0.215) + y * math.sin(t) * q * (1 - 0.35 * bend) * (1 + 0.055 * (k % 2) * u / 0.215)
                          for k, t in enumerate(2 * math.pi * k / 32 for k in range(32))])
        bm.grid(rings, skirt)
    for s, (a, b, e) in legs.items():
        bm.limb(a, b, 0.041, 0.031, skirt if pants else sock)
        if pants:
            bm.limb(b, e, 0.031, 0.027, skirt)
        else:
            bm.limb(b, e, 0.0285, 0.018, sock)
        sh = (e - b).normalized()
        f = Vector((0, -1, 0)) if abs(sh.y) < 0.75 else Vector((0, 0, -1))
        bm.limb(e + f * -0.012 - Vector((0, 0, 0.010 if abs(sh.y) < 0.75 else 0)), e + f * 0.058 - Vector((0, 0, 0.014 if abs(sh.y) < 0.75 else 0)), 0.020, 0.017, shoe)
    for s in "LR":
        a, b, w, h = j["shoulder" + s], j["elbow" + s], j["wrist" + s], j["hand" + s]
        bm.limb(a, b, 0.027, 0.021, coat)
        bm.limb(b, w, 0.021, 0.019, coat)
        d = (h - w).normalized()
        bm.limb(w + d * 0.004, w + d * 0.022, 0.0125, 0.0165, skin, 10)
        x = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
        spread = 1.7 if pose in ("reach", "arms_open") else 1.0
        curl = 0.4 if pose in ("sing", "guitar", "drums") else 1.0
        for k in range(4):                            # 手指
            o = (k - 1.5) * 0.0078
            r = w + d * 0.034 + x * o
            bm.tube([r, r + d * 0.018 * curl + x * o * 0.25 * spread, r + d * 0.036 * curl + x * o * 0.7 * spread], [0.0050, 0.0048, 0.0026], skin, 7)
        th = 1 if s == "L" else -1
        bm.tube([w + d * 0.014 + x * 0.012 * th, w + d * 0.026 + x * 0.024 * th, w + d * 0.040 + x * 0.027 * th], [0.0056, 0.0052, 0.0028], skin, 7)
    _props(bm, M, c, pose, j)
    return bm, j


def _props(bm, M, c, pose, j):
    metal, black, acc = M.toon("#c9ced8"), M.toon("#23232d"), M.toon(c.get("accent", "#d64f6a"))
    if pose == "sing":
        h = j["handR"]
        to = (j["head"] + Vector((0, -0.055, -0.05)) - h).normalized()
        bm.limb(h - to * 0.045, h + to * 0.05, 0.009, 0.011, black, 10)
        bm.ball(h + to * 0.066, 0.019, metal, 12)
    elif pose == "guitar":
        a = j["handR"] + Vector((0.01, -0.012, -0.005))
        n = (j["handL"] + Vector((0, -0.004, 0)) - a).normalized()
        y = Vector((0, -1, 0)); y = (y - n * y.dot(n)).normalized()
        x = n.cross(y)
        prof = ((-0.105, 0.030), (-0.085, 0.062), (-0.045, 0.074), (0.0, 0.052), (0.035, 0.056), (0.070, 0.050), (0.088, 0.024))
        out = [a + n * u + x * w for u, w in prof] + [a + n * u - x * w for u, w in reversed(prof)]
        bm.grid([[p + y * -0.014 for p in out], [p + y * 0.014 for p in out]][::-1], acc)
        bm.tube([a + n * 0.05 + y * 0.018, a + n * 0.34 + y * 0.018], [0.013, 0.010], black, 8, 0.6)
        bm.limb(a + n * 0.345 + y * 0.018, a + n * 0.385 + y * 0.018, 0.016, 0.013, black, 8)
        for u in (-0.045, -0.01, 0.02):
            bm.tube([a + n * u + y * 0.017 - x * 0.026, a + n * u + y * 0.017 + x * 0.026], [0.006, 0.006], metal, 6)
    elif pose == "drums":
        for x, y, z, r, h in ((-0.10, -0.30, 0.36, 0.09, 0.07), (0.12, -0.30, 0.38, 0.085, 0.07), (0.0, -0.42, 0.20, 0.17, 0.0), (0.27, -0.16, 0.30, 0.10, 0.10)):
            if h:
                bm.tube([(x, y, z - h), (x, y, z)], [r, r], acc, 20); bm.tube([(x, y, z), (x, y, z + 0.006)], [r * 0.97, r * 0.97], M.toon("#f6f6f6"), 20)
            else:
                bm.tube([(x, y - 0.09, z - 0.02), (x, y + 0.06, z - 0.02)], [r, r], acc, 24)
        for x, y, z in ((-0.30, -0.34, 0.56), (0.32, -0.36, 0.60)):
            bm.tube([(x, y, z), (x, y, z + 0.008)], [0.12, 0.03], M.toon("#e8c25a"), 20); bm.tube([(x, y, 0), (x, y, z)], [0.006, 0.006], metal, 6)
        for s in "LR":
            d = (j["hand" + s] - j["wrist" + s]).normalized()
            bm.limb(j["hand" + s] - d * 0.03, j["hand" + s] + d * 0.17, 0.005, 0.004, M.toon("#d9b382"), 6)
        bm.tube([(0, 0.0, 0.0), (0, 0.0, 0.24)], [0.03, 0.10], black, 14)
    elif pose == "keys":
        z = j["handL"].z - 0.045
        y = j["handL"].y
        bm.box((-0.28, y - 0.07, z - 0.03), (0.28, y + 0.06, z), black)
        bm.box((-0.26, y - 0.04, z), (0.26, y + 0.045, z + 0.006), M.toon("#f8f8f8"))
        for s in (1, -1):
            bm.tube([(0.22 * s, y, 0), (-0.22 * s, y, z - 0.03)], [0.009, 0.009], metal, 6)
    elif pose in ("sit",):
        w = M.toon("#c79a68")
        bm.box((-0.115, -0.13, 0.215), (0.115, 0.10, 0.235), w); bm.box((-0.115, 0.085, 0.235), (0.115, 0.10, 0.47), w)
        for x in (-0.10, 0.10):
            for yy in (-0.12, 0.09):
                bm.tube([(x, yy, 0), (x, yy, 0.215)], [0.007, 0.007], metal, 6)


class Cast:
    """按（角色, 姿势, 表情）缓存网格；每个镜头放一份实例，时间线上只在本镜头显示。"""
    def __init__(self, M, coll):
        self.M, self.coll, self.cache = M, coll, {}

    def outline(self, ob, th):
        md = ob.modifiers.new("Outline", "SOLIDIFY")
        md.thickness, md.offset, md.use_flip_normals, md.use_rim = th, 1.0, True, False
        md.material_offset = 100                      # 取材质槽最后一个 = 描边

    def spawn(self, c, name, silhouette=False, skip_head=False, thickness=1.0):
        k = (c["id"], c["pose"], c["expr"])
        if k not in self.cache:
            body, j = make_body(self.M, c, c["pose"])
            hm, fc = make_head(self.M, c), make_face(self.M, c, c["expr"])
            meshes = []
            for m, tag in ((body, "body"), (hm, "head"), (fc, "face")):
                if tag != "face":
                    m.mats.append(self.M.outline())
                meshes.append(m.build("%s_%s_%s" % (c["id"], c["pose"], tag), tag != "face"))
            self.cache[k] = (meshes, j)
        meshes, j = self.cache[k]
        down, yaw, roll = j["head_rot"]
        Rl = Matrix.Rotation(math.radians(j["lean"] * 0.4), 4, "X")
        Rh = Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Rotation(math.radians(down), 4, "X") @ Matrix.Rotation(math.radians(-roll), 4, "Y")
        root = bpy.data.objects.new(name, None)
        root.empty_display_size = 0.2
        self.coll.objects.link(root)
        obs = [root]
        for me, tag in zip(meshes, ("body", "head", "face")):
            if skip_head and tag != "body":
                continue
            ob = bpy.data.objects.new(name + "_" + tag, me)
            self.coll.objects.link(ob)
            ob.parent = root
            if tag != "body":
                ob.matrix_local = Matrix.Translation(j["head"]) @ Rl @ Rh @ Matrix.Scale(1.12, 4)
            if tag != "face":
                self.outline(ob, (0.0030 if tag == "body" else 0.0024) * thickness)
            if silhouette:
                dark = self.M.flat((0.07, 0.06, 0.12), "silhouette")
                for i in range(len(ob.material_slots)):
                    ob.material_slots[i].link = "OBJECT"
                    ob.material_slots[i].material = dark if i < len(ob.material_slots) - 1 or tag == "face" else self.M.outline()
                if tag == "face":
                    ob.hide_render = ob.hide_viewport = True
                    continue
            obs.append(ob)
        return root, obs


# ---------- 场景 ----------
def add_mesh(coll, mesh, name, smooth=False, shadow=True):
    ob = bpy.data.objects.new(name, mesh.build(name, smooth))
    coll.objects.link(ob)
    ob.visible_shadow = shadow
    return ob


def build_set(kind, mood, M, coll):
    """返回地板物体（透明地板镜头要藏它）。"""
    T = lambda c, **k: M.toon(c, rim=False, **k)
    sky = Mesh()
    sky.ball((0, 0, 0), 70.0, M.gradient_sky(), 32)
    add_mesh(coll, sky, "Sky", True, shadow=False)
    floor = Mesh()
    colors = {"classroom": "#d9b98c", "street": "#8d93a0", "stage": "#4a4560", "room": "#c9a27a", "rooftop": "#a9b0ba", "studio": "#cfd6e2"}
    floor.box((-30, -30, -0.05), (30, 30, 0.0), T(colors.get(kind, "#cfd6e2")))
    line = M.toon({"studio": "#aab6cc", "stage": "#5e5880"}.get(kind, "#b9966a" if kind in ("classroom", "room") else "#7d838f"), rim=False)
    if kind in ("studio", "classroom", "room", "stage", "rooftop"):
        step = {"studio": 1.0, "rooftop": 1.6}.get(kind, 0.6)
        n = int(9 / step)
        for i in range(-n, n + 1):
            floor.box((i * step - 0.008, -9, 0.0), (i * step + 0.008, 9, 0.002), line)
            if kind in ("studio", "rooftop"):
                floor.box((-9, i * step - 0.008, 0.0), (9, i * step + 0.008, 0.002), line)
    if kind == "street":
        for i in range(-10, 11):
            floor.box((-0.06, i * 3.0 - 0.9, 0.0), (0.06, i * 3.0 + 0.9, 0.004), T("#f3f3f3"))
    fl = add_mesh(coll, floor, "Floor")
    s = Mesh()                                        # 会投影的道具
    w = Mesh()                                        # 单面墙：相机在墙外时自动看穿
    rnd = random.Random(7)

    def wall(p0, p1, z0, z1, color):                  # 从室内看去左→右
        w.poly([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], M.toon(color, rim=False, cull=True))

    if kind == "classroom":
        wall((-4.5, 4.0), (4.5, 4.0), 0, 3.2, "#eef0e6"); wall((4.5, 4.0), (4.5, -5.0), 0, 3.2, "#e9ebe0"); wall((4.5, -5.0), (-4.5, -5.0), 0, 3.2, "#eef0e6")
        wall((-4.5, -5.0), (-4.5, 4.0), 0, 0.95, "#e9ebe0"); wall((-4.5, -5.0), (-4.5, 4.0), 2.6, 3.2, "#e9ebe0")
        w.poly([(-4.5, -5, 3.2), (4.5, -5, 3.2), (4.5, 4, 3.2), (-4.5, 4, 3.2)][::-1], M.toon("#f2f2ec", rim=False, cull=True))
        for x in (-2.2, 2.2):
            for y in (-2.6, 1.2):
                w.poly([(x - 0.12, y - 0.9, 3.17), (x + 0.12, y - 0.9, 3.17), (x + 0.12, y + 0.9, 3.17), (x - 0.12, y + 0.9, 3.17)][::-1], M.glow())
        s.box((-2.4, 3.90, 0.95), (2.4, 3.97, 2.25), T("#3f6b57")); s.box((-2.5, 3.86, 0.88), (2.5, 3.96, 0.95), T("#a87b50"))
        for i in range(7):
            y = -5.0 + i * 1.5
            s.box((-4.55, y - 0.05, 0.95), (-4.47, y + 0.05, 2.6), T("#f8f8f4"))
        for x in (-3.3, -1.9, 1.9, 3.3):
            for y in (-3.2, -1.7, 0.4, 1.8, 2.9):
                s.box((x - 0.33, y - 0.23, 0.68), (x + 0.33, y + 0.23, 0.72), T("#c99b63"))
                for a in (-0.3, 0.3):
                    for b in (-0.2, 0.2):
                        s.tube([(x + a, y + b, 0), (x + a, y + b, 0.68)], [0.014, 0.014], T("#8e98a6"), 6)
    elif kind == "room":
        wall((-3, 2.6), (3, 2.6), 0, 2.7, "#dfe3ee"); wall((3, 2.6), (3, -3.4), 0, 2.7, "#d6dbe8"); wall((-3, -3.4), (-3, 2.6), 0, 2.7, "#d6dbe8")
        wall((3, -3.4), (-3, -3.4), 0, 2.7, "#dfe3ee")
        s.box((-0.9, 2.50, 0.95), (0.9, 2.58, 2.15), M.flat(M.sky_bot)); s.box((-0.03, 2.47, 0.95), (0.03, 2.52, 2.15), T("#ffffff"))
        for a in ((-0.98, 0.9, -0.9, 2.2), (0.9, 0.9, 0.98, 2.2)):
            s.box((a[0], 2.46, a[1]), (a[2], 2.56, a[3]), T("#ffffff"))
        s.box((-0.98, 2.46, 0.88), (0.98, 2.56, 0.95), T("#ffffff")); s.box((-0.98, 2.46, 2.15), (0.98, 2.56, 2.22), T("#ffffff"))
        s.box((-2.95, 0.6, 0), (-1.75, 2.5, 0.42), T("#8fa3cc")); s.box((-2.9, 1.95, 0.42), (-1.8, 2.45, 0.54), T("#ffffff"))
        s.box((1.9, 1.7, 0.70), (2.95, 2.5, 0.75), T("#b98d5e")); s.box((1.95, 1.75, 0), (2.0, 2.45, 0.7), T("#8d6a45")); s.box((2.85, 1.75, 0), (2.9, 2.45, 0.7), T("#8d6a45"))
    elif kind == "street":
        for x in (-7, 7):
            for i in range(8):
                y, h, d = -14 + i * 6.0, rnd.uniform(4, 9), rnd.uniform(3.5, 5.4)
                sg = 1 if x > 0 else -1
                col = rnd.choice(["#c8cdd8", "#d9cfc4", "#b7c0cf", "#cbbfc4"])
                x0, x1 = sorted((x, x + sg * 5))
                s.box((x0, y - d / 2, 0), (x1, y + d / 2, h), T(col))
                for zz in range(1, int(h / 1.5)):
                    for yy in (-0.28, 0.12):
                        a, b = sorted((x - sg * 0.03, x + sg * 0.02))
                        s.box((a, y + yy * d, zz * 1.5), (b, y + (yy + 0.18) * d, zz * 1.5 + 0.8), M.flat("#ffe9a8") if mood in ("night", "dusk") and rnd.random() < 0.6 else T("#7f93b0"))
        for x in (-4.6, 4.6):
            s.box((x - 0.1, -30, 0), (x + 0.1, 30, 0.14), T("#b9bec8"))
        for i, y in enumerate((-9, 0.8, 9, 17)):       # 电线杆 + 电线：最省事的“日常感”
            x = 4.2
            s.tube([(x, y, 0), (x, y, 7.4)], [0.13, 0.10], T("#9aa0a8"), 10)
            for z in (6.4, 6.9):
                s.box((x - 0.9, y - 0.05, z), (x + 0.9, y + 0.05, z + 0.09), T("#7c828c"))
            s.box((x - 0.24, y - 0.24, 5.2), (x + 0.02, y + 0.02, 5.9), T("#a7adb5"))
            nxt = (-9, 0.8, 9, 17, 25)[i + 1]
            for dx, z in ((-0.8, 6.5), (0.8, 6.5), (-0.5, 7.0), (0.5, 7.0)):
                s.tube([(x + dx, L.lerp(y, nxt, t), z - 0.5 * math.sin(math.pi * t)) for t in (0, .25, .5, .75, 1)], [0.014] * 5, M.flat((0.16, 0.17, 0.22)), 5)
    elif kind == "rooftop":
        for x in [i * 0.16 for i in range(-50, 51)]:
            s.tube([(x, 3.2, 0.2), (x, 3.2, 2.2)], [0.011, 0.011], T("#7ea08f"), 5)
        for z in (0.2, 1.2, 2.2):
            s.box((-8, 3.17, z - 0.02), (8, 3.23, z + 0.02), T("#6c8f7e"))
        s.box((-8, 3.05, 0), (8, 3.35, 0.2), T("#c3c8cf"))
        for i in range(16):
            x, h = -28 + i * 3.8, rnd.uniform(1.5, 7.0)
            s.box((x, 24, -6), (x + rnd.uniform(2.2, 3.6), 27, h - 2.5), T(rnd.choice(["#8fa4c4", "#9db0cc", "#a9b8d0"])))
    elif kind == "stage":
        s.box((-6, -2.6, -1.0), (6, 5, -0.05), T("#3a3550"))
        for x in (-4.2, -3.0, 3.0, 4.2):              # 音箱墙
            for z in (0, 0.75):
                s.box((x - 0.5, 2.6, z), (x + 0.5, 3.2, z + 0.7), T("#2c2a3c")); s.tube([(x, 2.59, z + 0.35), (x, 2.56, z + 0.35)], [0.26, 0.24], T("#55506e"), 16)
        for y, z in ((3.6, 4.4), (-1.4, 4.8)):
            s.box((-5.5, y - 0.08, z), (5.5, y + 0.08, z + 0.16), T("#55516b"))
        beams = Mesh()
        for i, (x, col) in enumerate(((-4, (0.35, 0.75, 1.0)), (-2, (0.95, 0.45, 0.85)), (0, (1.0, 0.95, 0.75)), (2, (0.45, 0.9, 0.95)), (4, (0.75, 0.5, 1.0)))):
            s.tube([(x, 3.5, 4.4), (x * 0.95, 3.35, 4.1)], [0.13, 0.17], T("#26243a"), 12)
            beams.tube([(x * 0.95, 3.35, 4.1), (x * 0.25 + (i - 2) * 0.3, 1.2, -0.05)], [0.13, 0.85], M.flat(col, "beam", 0.055), 20)
        add_mesh(coll, beams, "Beams", True, shadow=False)
        fl.scale = (0.1833, 0.0867, 1)
        fl.location.y = 0.0
        crowd, stick = Mesh(), M.flat((0.55, 0.95, 1.0))
        dark = M.flat((0.05, 0.05, 0.11))
        for r in range(7):
            for i in range(17):
                x, y = -7 + i * 0.88 + rnd.uniform(-0.2, 0.2), -3.7 - r * 0.95 + rnd.uniform(-0.15, 0.15)
                z = 0.35 + rnd.uniform(-0.08, 0.08)
                crowd.ball((x, y, z), 0.13, dark, 10); crowd.limb((x, y, z - 0.35), (x, y, z - 0.9), 0.21, 0.23, dark, 8)
                if rnd.random() < 0.6:
                    sx = x + 0.17
                    crowd.limb((sx, y, z - 0.2), (sx + 0.02, y + 0.03, z + 0.22), 0.04, 0.035, dark, 6)
                    crowd.limb((sx + 0.02, y + 0.03, z + 0.26), (sx + rnd.uniform(-0.08, 0.12), y + 0.05, z + 0.55), 0.030, 0.030, stick if rnd.random() < 0.7 else M.flat((1.0, 0.55, 0.8)), 6)
        ground = Mesh()
        ground.box((-14, -16, -1.35), (14, -2.6, -1.3), M.flat((0.04, 0.03, 0.09)))
        add_mesh(coll, crowd, "Crowd", False, shadow=False); add_mesh(coll, ground, "Pit", shadow=False)
    if s.f:
        add_mesh(coll, s, "Props")
    if w.f:
        add_mesh(coll, w, "Walls", shadow=False)
    if kind in ("street", "studio", "rooftop") and mood in ("day", "dusk"):
        cl = Mesh()
        for i in range(9):
            a = rnd.uniform(0, 2 * math.pi)
            c = (55 * math.cos(a), 55 * math.sin(a), rnd.uniform(14, 34))
            for k in range(5):
                cl.ball((c[0] + rnd.uniform(-6, 6), c[1] + rnd.uniform(-6, 6), c[2] + rnd.uniform(-0.8, 1.2)), (rnd.uniform(3, 6), rnd.uniform(3, 6), rnd.uniform(1.0, 2.2)),
                        M.flat((1, 1, 1) if mood == "day" else (1.0, 0.78, 0.66), "cloud"), 12)
        add_mesh(coll, cl, "Clouds", True, shadow=False)
    if mood == "rain":
        rn = Mesh()
        mt = M.flat((0.86, 0.92, 1.0), "rain", 0.55)
        for i in range(900):
            x, y, z = rnd.uniform(-6, 6), rnd.uniform(-7, 7), rnd.uniform(0, 5)
            rn.tube([(x, y, z), (x + 0.03, y, z + 0.32)], [0.003, 0.003], mt, 3)
        add_mesh(coll, rn, "Rain", shadow=False)
    return fl


def setup_light(M, scene, coll):
    w = bpy.data.worlds.new("SB_World")
    w.use_nodes = True
    bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg:
        bg.inputs[0].default_value, bg.inputs[1].default_value = (0, 0, 0, 1), 0
    scene.world = w                                   # 环境光关掉：明暗只由一盏“太阳”决定，色块才干净
    li = bpy.data.lights.new("SB_Sun", "SUN")
    li.energy, li.angle = math.pi, 0.0
    ob = bpy.data.objects.new("SB_Sun", li)
    ob.rotation_euler = (-M.sun).to_track_quat("-Z", "Y").to_euler()
    coll.objects.link(ob)


# ---------- 相机 ----------
def cam_matrix(c):
    d = Vector(c["dir"]).normalized()
    if abs(d.z) > 0.98:                               # 垂直俯/仰拍：用角色朝向当“画面上方”，否则会乱转
        up = Vector(c["hint"]) * (1 if d.z < 0 else -1)
    else:
        up = Vector((0, 0, 1))
    r = d.cross(up).normalized()
    u = r.cross(d)
    m = Matrix((r, u, -d)).transposed().to_4x4() @ Matrix.Rotation(math.radians(c["roll"]), 4, "Z")
    m.translation = Vector(c["pos"])
    return m


SPARSE = {"FIX", "TU", "TB", "TRACK", "FOLLOW"}       # 只需要首尾关键帧，方便手动改


def fcurves_of(idblock):
    """Blender 5 起动作改成分层结构，action.fcurves 没了，这里两种都兼容。"""
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    for lay in act.layers:
        for st in lay.strips:
            for bag in st.channelbags:
                if bag.slot == ad.action_slot:
                    out += list(bag.fcurves)
    return out


def make_camera(project, shot, key, f0, n, fps, coll):
    s = key["s"]
    cd = bpy.data.cameras.new("Cut%s" % shot["cut"])
    ob = bpy.data.objects.new("Cut%s_%s" % (shot["cut"], s["view"]), cd)
    coll.objects.link(ob)
    ob.rotation_mode = "QUATERNION"
    cd.sensor_width, cd.sensor_fit, cd.clip_start, cd.clip_end = L.SENSOR_W, "HORIZONTAL", 0.02, 300
    if s.get("dof") or s["move"] == "RACK":
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = float(s.get("fstop", 1.2 if s["move"] == "RACK" else 1.8))
    prev = None
    ts = [0.0, 1.0] if s["move"] in SPARSE and n > 1 else [i / max(1, n - 1) for i in range(n)]
    if s["move"] == "FIX":
        ts = [0.0]
    for t in ts:
        c = L.camera_at(project, shot, key, t, n, fps)
        m = cam_matrix(c)
        ob.location = m.translation
        q = m.to_quaternion()
        if prev and q.dot(prev) < 0:
            q.negate()
        ob.rotation_quaternion = prev = q
        cd.lens, cd.shift_x, cd.shift_y = c["lens"], c["shift"][0], c["shift"][1]
        cd.dof.focus_distance = max(0.05, c["focus"])
        f = f0 + round(t * (n - 1))
        ob.keyframe_insert("location", frame=f); ob.keyframe_insert("rotation_quaternion", frame=f)
        cd.keyframe_insert("lens", frame=f); cd.keyframe_insert("dof.focus_distance", frame=f)
    lin = s["move"] in ("FOLLOW",) or len(ts) > 2
    for fc in fcurves_of(ob) + fcurves_of(cd):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR" if lin else "BEZIER"
    return ob


def show_only(obs, f0, f1, total):
    """物体只在 [f0, f1] 帧显示。"""
    for ob in obs:
        for f, hid in ((f0 - 1, True), (f0, False), (f1 + 1, True)):
            if f < 0 or f > total + 1:
                continue
            ob.hide_render = ob.hide_viewport = hid
            ob.keyframe_insert("hide_render", frame=f); ob.keyframe_insert("hide_viewport", frame=f)


def cam_rect(m, lens, asp, depth, x0, y0, x1, y1):
    """画面坐标（0–1）矩形 → 相机前 depth 米处的四个点。"""
    w = L.SENSOR_W / lens * depth
    return [m @ Vector(((x - 0.5) * w, (y - 0.5) * w / asp, -depth)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def foreground(kind, project, shot, key, M, cast, coll, chars):
    s, asp = key["s"], L.aspect_of(project)
    m, lens = cam_matrix(key), key["lens"]
    g = Mesh()
    if kind == "frame":                               # 门缝：左右两块门板 + 门楣
        dep = key["focus"] * 0.45
        dark, edge = M.flat((0.10, 0.09, 0.14)), M.toon("#7d6a58", rim=False)
        for a in ((-0.3, -0.3, 0.27, 1.3), (0.70, -0.3, 1.3, 1.3), (0.2, 0.93, 0.8, 1.3)):
            g.poly(cam_rect(m, lens, asp, dep, *a), dark)
        g.poly(cam_rect(m, lens, asp, dep * 1.02, 0.25, -0.3, 0.295, 1.3), edge); g.poly(cam_rect(m, lens, asp, dep * 1.02, 0.675, -0.3, 0.72, 1.3), edge)
    elif kind == "bars":
        dep = key["focus"] * 0.40
        for x in (0.05, 0.24, 0.43, 0.70, 0.89):
            g.poly(cam_rect(m, lens, asp, dep, x, -0.3, x + 0.045, 1.3), M.toon("#4c5570", rim=False))
        g.poly(cam_rect(m, lens, asp, dep * 0.99, -0.3, 0.12, 1.3, 0.19), M.toon("#59627e", rim=False))
    elif kind == "mirror":
        T = L.world_joints(project, shot, s["target"])
        n = Vector(T["fwd"])
        o = Vector(T["base"]) + n * 0.62
        x = Vector((0, 0, 1)).cross(n)
        P = lambda a, z, d=0.0: o + x * a + Vector((0, 0, z)) + n * d
        wall, fr = M.toon("#b9c3d6", rim=False), M.toon("#e9edf5", rim=False)
        W, z0, z1, F = 0.62, 0.62, 1.95, 0.045
        quad = lambda a0, b0, a1, b1, mt, d: g.poly([P(a0, b0, d), P(a1, b0, d), P(a1, b1, d), P(a0, b1, d)], mt)
        for a in ((-6, 0, -W, 4), (W, 0, 6, 4), (-W, z1, W, 4), (-W, 0, W, z0)):
            quad(*a, wall, 0.0)
        for a in ((-W - F, z0 - F, -W, z1 + F), (W, z0 - F, W + F, z1 + F), (-W, z1, W, z1 + F), (-W, z0 - F, W, z0)):
            quad(*a, fr, -0.015)
        quad(-9, -1, 9, 7, M.flat([a * 0.55 + 0.3 for a in M.sky_bot]), 3.2)
        R = Matrix.Translation(o) @ (Matrix.Identity(4) - 2 * Matrix([[n[i] * n[k] if i < 3 and k < 3 else 0 for k in range(4)] for i in range(4)])) @ Matrix.Translation(-o)
        obs = []
        for cid, c, mw in chars:
            root, o2 = cast.spawn(c, "Cut%s_%s_mirror" % (shot["cut"], cid))
            root.matrix_world = R @ mw
            obs += o2
        return obs + [add_mesh(coll, g, "Cut%s_mirror" % shot["cut"], shadow=False)]
    return [add_mesh(coll, g, "Cut%s_fg" % shot["cut"], shadow=False)] if g.f else []


def place_char(project, shot, cid):
    c = L.char_state(project, shot, cid)
    h = c["height"]
    return c, Matrix.Translation((c["pos"][0], c["pos"][1], c.get("z", 0.0))) @ Matrix.Rotation(math.radians(L.face_deg(project, shot, c)), 4, "Z") @ Matrix.Scale(h, 4)


def toonify(ob, M, outline=0.004):
    """把用户自己的模型临时改成两段式赛璐璐 + 描边（取原材质的基础色/贴图）。"""
    for i, sl in enumerate(ob.material_slots):
        src = sl.material
        col, tex = (0.8, 0.8, 0.8), None
        if src and src.use_nodes:
            b = next((n for n in src.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if b:
                inp = b.inputs["Base Color"]
                col = tuple(inp.default_value)[:3]
                if inp.is_linked and inp.links[0].from_node.type == "TEX_IMAGE":
                    tex = inp.links[0].from_node.image
        m = M.toon((0.9, 0.9, 0.9)).copy()
        n, l = m.node_tree.nodes, m.node_tree.links
        rp = next(x for x in n if x.type == "VALTORGB")
        lit, sh = srgb(M.light), srgb(M.shade)
        if tex:
            rp.color_ramp.elements[1].color, rp.color_ramp.elements[0].color = (*lit, 1), (*sh, 1)
            t, mul, e = n.new("ShaderNodeTexImage"), n.new("ShaderNodeMixRGB"), next(x for x in n if x.type == "EMISSION")
            t.image, mul.blend_type, mul.inputs[0].default_value = tex, "MULTIPLY", 1.0
            l.new(rp.outputs[0], mul.inputs[1]); l.new(t.outputs[0], mul.inputs[2]); l.new(mul.outputs[0], e.inputs[0])
        else:
            rp.color_ramp.elements[1].color = (*[a * b for a, b in zip(col, lit)], 1)
            rp.color_ramp.elements[0].color = (*[a * b for a, b in zip(col, sh)], 1)
        sl.material = m
    ob.data.materials.append(M.outline())
    md = ob.modifiers.new("SB_Outline", "SOLIDIFY")
    md.thickness, md.offset, md.use_flip_normals, md.use_rim, md.material_offset = outline, 1.0, True, False, 100


def bind_user_objects(project, M):
    """characters[].object 指向场景里已有的模型：位置、朝向、身高都从模型读。"""
    out = {}
    for c in project["characters"]:
        if not c.get("object"):
            continue
        ob = bpy.data.objects.get(c["object"])
        if ob is None:
            raise SystemExit("场景里没有叫 %r 的物体。现有：%s" % (c["object"], "、".join(o.name for o in bpy.data.objects)[:600]))
        tree = [ob] + list(ob.children_recursive)
        bpy.context.view_layer.update()
        zs = [(o.matrix_world @ Vector(b)).z for o in tree if o.type == "MESH" for b in o.bound_box]
        c.setdefault("pos", [ob.matrix_world.translation.x, ob.matrix_world.translation.y])
        c.setdefault("face", math.degrees(ob.matrix_world.to_euler().z) + c.get("face_offset", 0))
        if zs:
            c.setdefault("z", min(zs)); c.setdefault("height", max(0.1, max(zs) - min(zs)))
        if c.get("toon"):
            for o in tree:
                if o.type == "MESH":
                    toonify(o, M)
        out[c["id"]] = ob
    return out


def main(argv):
    src, out = argv[0], os.path.abspath(argv[1])
    opt = lambda k, d: type(d)(argv[argv.index(k) + 1]) if k in argv else d
    animatic, step, res = "--animatic" in argv, opt("--step", 2), opt("--res", 960)
    project = json.load(open(src, encoding="utf-8"))
    fps, asp, mood, kind = project.get("fps", 24), L.aspect_of(project), project.get("mood", "day"), project.get("set", "studio")
    if mood not in MOODS:
        raise SystemExit("没有光线 %r。可用：%s" % (mood, "、".join(MOODS)))
    user_scene = bool(bpy.data.filepath)
    L.prepare(project)
    if not user_scene:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
    scene = bpy.context.scene
    engine = pick_engine(scene, project.get("engine"))
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = res, int(round(res / asp / 2) * 2), 100, fps
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
    scene.view_settings.view_transform = "Standard"   # AgX/Filmic 会把赛璐璐的纯色洗灰
    if engine != "CYCLES" and hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = opt("--samples", 16)
    elif engine == "CYCLES":
        scene.cycles.samples = opt("--samples", 16)
    coll = bpy.data.collections.new("Storyboard")
    scene.collection.children.link(coll)
    sub = {}
    for n in ("Set", "Cast", "Cameras"):
        sub[n] = bpy.data.collections.new("SB_" + n)
        coll.children.link(sub[n])
    M = Mats(mood, engine)
    floor = None
    if kind != "none":
        floor = build_set(kind, mood, M, sub["Set"])
        setup_light(M, scene, sub["Set"])
    mine = bind_user_objects(project, M)
    cast = Cast(M, sub["Cast"])
    shots = project["shots"]
    total = sum(L.parse_frames(s.get("dur", 3), fps) for s in shots)
    f, manifest, glass = 1, [], []
    scene.timeline_markers.clear()
    for i, shot in enumerate(shots):
        shot.setdefault("cut", i + 1)
        n = L.parse_frames(shot.get("dur", 3), fps)
        subs = shot.get("split") or [None]
        cams = []
        for part in subs:                             # 分屏：每一格是一个独立镜头
            sh = dict(shot, **part) if part else shot
            sh.pop("split", None) if part else None
            key = L.solve(project, sh)
            s = key["s"]
            cam = make_camera(project, sh, key, f, n, fps, sub["Cameras"])
            cams.append((cam, key, sh))
        key, s = cams[0][1], cams[0][1]["s"]
        groups = []
        for cam, key, sh in cams:
            s, obs, chars = key["s"], [], []
            hid = set(key["hide"])
            for cid in ([] if s["mode"] == "empty" and "cast" not in sh else L.present_ids(project, sh)):
                c, mw = place_char(project, sh, cid)
                if cid in mine:
                    if cid in hid or (cid + ":head") in hid:
                        for o in [mine[cid]] + list(mine[cid].children_recursive):
                            for ff, h in ((f - 1, False), (f, True), (f + n, False)):
                                o.hide_render = h; o.keyframe_insert("hide_render", frame=max(0, ff))
                    continue
                if c["pose"] not in POSES:
                    raise SystemExit("没有姿势 %r。可用：%s" % (c["pose"], "、".join(POSES)))
                if cid in hid:
                    if s["mode"] == "pov" or s.get("fg") != "mirror":
                        continue
                th = min(2.2, max(0.7, key["focus"] / 2.6))      # 远景描边加粗，近景变细
                root, o2 = cast.spawn(c, "Cut%s_%s" % (sh["cut"], cid), s.get("light") == "silhouette", (cid + ":head") in hid, th)
                root.matrix_world = mw
                if any(c["walk"]):
                    root.keyframe_insert("location", frame=f)
                    root.location = root.location + Vector((c["walk"][0], c["walk"][1], 0))
                    root.keyframe_insert("location", frame=f + n - 1)
                    for fc in fcurves_of(root):
                        for kp in fc.keyframe_points:
                            kp.interpolation = "LINEAR"
                obs += o2; chars.append((cid, c, mw))
            if s.get("light") == "silhouette" and mood in ("night", "stage"):
                g = Mesh()
                g.poly([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], M.halo())
                ho = add_mesh(sub["Cast"], g, "Cut%s_halo" % sh["cut"], shadow=False)
                cm = cam_matrix(key)
                cm.translation = Vector(key["look"]) + Vector(key["dir"]) * 0.9 + Vector((0, 0, 0.25))
                ho.matrix_world = cm @ Matrix.Scale(1.9, 4)
                obs.append(ho)
            if s.get("fg"):
                obs += foreground(s["fg"], project, sh, key, M, cast, sub["Cast"], chars)
            show_only(obs, f, f + n - 1, total)
            groups.append(obs)
            if s.get("glass"):
                glass.append((f, f + n - 1))
        mk = scene.timeline_markers.new("C%s" % shot["cut"], frame=f)
        mk.camera = cams[0][0]
        manifest.append(dict(cut=shot["cut"], start=f, frames=n, cams=[c[0].name for c in cams], view=s["view"], move=cams[0][1]["s"]["move"],
                             fx=cams[0][1]["s"]["fx"], lens=[round(c[1]["lens"], 1) for c in cams], notes=sum((c[1]["notes"] for c in cams), []), files=[]))
        f += n
        if len(cams) > 1:
            manifest[-1]["_groups"] = [[o.name for o in g] for g in groups]
    if floor:
        for a, b in glass:
            for ff, h in ((a - 1, False), (a, True), (b + 1, False)):
                floor.hide_render = h; floor.keyframe_insert("hide_render", frame=max(0, ff))
    scene.frame_start, scene.frame_end = 1, max(1, total)
    scene.camera = bpy.data.objects[manifest[0]["cams"][0]]
    os.makedirs(os.path.join(out, "raw"), exist_ok=True)

    resume, budget, done = "--resume" in argv, opt("--budget", 60), [0]

    def shoot(path, frame, cam):
        """渲一张。先写临时文件再改名，半张图不会被当成渲好了。
        无显卡的软件驱动每渲一张会漏一批内存映射，几百张后必崩，所以渲够 budget 张就退出，由 run.py 重开接着渲。"""
        if resume and os.path.exists(path):
            return
        if done[0] >= budget:
            print("STORYBOARD: MORE", flush=True)
            sys.stdout.flush()
            os._exit(0)
        scene.frame_set(frame)
        scene.camera = bpy.data.objects[cam]
        r.filepath = path[:-4] + ".part.png"
        bpy.ops.render.render(write_still=True)
        os.replace(r.filepath, path)
        done[0] += 1

    binds = [(m, m.camera) for m in scene.timeline_markers]
    for m, _ in binds:                                # 渲染单格时先解绑，否则标记会抢相机
        m.camera = None
    only = opt("--only", "")

    def blocked(e, sh):
        """从相机朝主角的脸打一条线，看有没有被道具挡住。"""
        s = L.expand(sh)
        if s["mode"] in ("empty", "fixed", "pov_down", "group") or s.get("part") or s.get("fg") or sh.get("split"):
            return
        key = L.solve(project, sh)
        o, t = Vector(key["pos"]), Vector(L.world_joints(project, sh, key["s"]["target"])["head"])
        dist = (t - o).length
        way, left = (t - o).normalized(), dist - 0.22 * L.char_state(project, sh, key["s"]["target"])["height"]
        skip = {o.name for i in key["hide"] + [key["s"]["target"]] if i in mine for o in [mine[i]] + list(mine[i].children_recursive)}
        dg, hit, ob = bpy.context.view_layer.depsgraph, False, None
        for _ in range(12):                           # 半透明和单面的东西不算遮挡，穿过去接着找
            if left <= 0.01:
                return
            hit, p, _n, _i, ob, _m = scene.ray_cast(dg, o, way, distance=left)
            if not hit:
                return
            if ob.name.split(".")[0] not in ("Beams", "Rain", "Walls", "Clouds", "Sky") and "_halo" not in ob.name and ob.name not in skip and key["s"].get("over", "?") not in ob.name:
                break
            left -= (p - o).length + 0.002
            o = p + way * 0.002
        if hit:
            msg = "主角的脸被 %s 挡住（多半是相机钻进了道具）。换个角度、换焦距，或挪一下站位" % ob.name
            e["notes"].append(msg)
            print("STORYBOARD: [提醒] C%s %s" % (e["cut"], msg), flush=True)
    def look_check(e, sh):
        """审片：开头和结尾各查一次。see = 主角的脸（或手脚）有几成看得见；junk = 画面被近处杂物糊住几成。"""
        key = L.solve(project, sh)
        s, dg = key["s"], None
        if s["mode"] in ("empty", "fixed", "pov_down") or sh.get("split"):
            return None
        n, own = e["frames"], "Cut%s_" % sh["cut"]
        ids = s["target"] if isinstance(s["target"], list) else [s["target"]]
        names = {o.name: i for i in ids if i in mine for o in [mine[i]] + list(mine[i].children_recursive)}
        see, junk = 1.0, 0.0
        def cast_ray(o, way, left):
            for _ in range(12):
                if left <= 0.01:
                    return None, 0
                hit, p, _n, _i, ob, _m = scene.ray_cast(dg, o, way, distance=left)
                if not hit:
                    return None, 0
                nm = ob.name
                if nm.split(".")[0] not in ("Beams", "Rain", "Walls", "Clouds", "Sky") and "_halo" not in nm and "_fg" not in nm and "_mirror" not in nm:
                    return nm, (p - o0).length
                left -= (p - o).length + 0.002
                o = p + way * 0.002
            return None, 0
        for t in (0.0, 1.0):
            if t == 0 and s["move"] in ("PAN", "WHIP", "TILT_UP", "TILT_DOWN", "TRIPLE"):
                continue
            scene.frame_set(e["start"] + round(t * (n - 1)))
            dg = bpy.context.view_layer.depsgraph
            c = L.camera_at(project, sh, key, t, n, fps)
            m = cam_matrix(c)
            o0 = m.translation.copy()
            right, up = m.to_3x3() @ Vector((1, 0, 0)), m.to_3x3() @ Vector((0, 1, 0))
            faces = []
            for i in ids:
                J, st = L.world_joints(project, sh, i), L.char_state(project, sh, i)
                h, w = st["height"], Vector((*st["walk"], 0)) * t
                mid = Vector(key["look"] if s.get("part") else J["head"]) + (w if not s.get("part") else Vector())
                r = (0.02 if s.get("part") else 0.035) * h
                ok = 0
                for a, b in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
                    q = mid + right * a * r + up * b * r
                    nm, _d = cast_ray(o0, (q - o0).normalized(), (q - o0).length - 0.02)
                    ok += nm is None or own + str(i) in nm or names.get(nm) == i
                faces.append(ok / 5.0)
            # 群像看“几个人露了脸”，单人看“这张脸露了几成”
            see = min(see, sum(x >= 0.4 for x in faces) / len(faces) if len(faces) > 2 else min(faces))
            if s["mode"] not in ("ots",) and not s.get("fg"):
                bad = 0
                for a in range(6):
                    for b in range(4):
                        q = cam_rect(m, c["lens"], asp, 1.0, (a + .5) / 6, (b + .5) / 4, 1, 1)[0]
                        nm, d = cast_ray(o0, (q - o0).normalized(), key["focus"] * 0.5)
                        bad += nm is not None and nm != "Floor" and not any(own + str(i) in nm for i in ids) and nm not in names
                junk = max(junk, bad / 24.0)
        return dict(see=round(see, 2), junk=round(junk, 2))

    for e in manifest:
        e["look"] = look_check(e, shots[manifest.index(e)])
    if "--probe" in argv:
        json.dump(dict(fps=fps, total=total, step=step, shots=[{k: v for k, v in e.items() if k != "_groups"} for e in manifest]), open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("STORYBOARD: OK")
        return
    for e in manifest:
        gs = e.pop("_groups", None)
        if only and str(e["cut"]) not in only.split(","):
            continue
        moving = e["move"] != "FIX" or any(any(L.char_state(project, sh, i)["walk"]) for sh in [shots[manifest.index(e)]] for i in L.present_ids(project, sh))
        scene.frame_set(e["start"])
        blocked(e, shots[manifest.index(e)])
        for k, cam in enumerate(e["cams"]):
            frames = [("a", e["start"]), ("b", e["start"] + e["frames"] - 1)] if moving and len(e["cams"]) == 1 else [("a", e["start"] + e["frames"] - 1)]
            if gs:                                    # 分屏：只显示这一格自己的演员
                mute = [bpy.data.objects[x] for q, g in enumerate(gs) if q != k for x in g]
                saved = [(o, o.scale.copy()) for o in mute if o.parent is None]
                for o, _s in saved:
                    o.scale = (0, 0, 0)
            for tag, fr in frames:
                p = os.path.join(out, "raw", "cut%03d_%d%s.png" % (manifest.index(e) + 1, k, tag))
                shoot(p, fr, cam)
                e["files"].append(os.path.relpath(p, out).replace("\\", "/"))
            if gs:
                for o, sc in saved:
                    o.scale = sc
        print("STORYBOARD: 镜头 %s 静帧完成" % e["cut"], flush=True)
    if animatic:
        os.makedirs(os.path.join(out, "frames"), exist_ok=True)
        for e in manifest:
            if len(e["cams"]) > 1 or (only and str(e["cut"]) not in only.split(",")):
                continue
            still = e["move"] == "FIX" and "b.png" not in "".join(e["files"])
            for q in range(0, 1 if still else e["frames"], step):
                shoot(os.path.join(out, "frames", "f%05d.png" % (e["start"] + q)), e["start"] + q, e["cams"][0])
            print("STORYBOARD: 镜头 %s 视频帧完成" % e["cut"], flush=True)
    for m, c in binds:
        m.camera = c
    scene.frame_set(1)
    json.dump(dict(fps=fps, total=total, step=step, shots=manifest), open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "storyboard.blend"), copy=user_scene)
    print("STORYBOARD: OK")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
