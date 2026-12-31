"""替身小人的姿势（纯 Python，不依赖 Blender）。

局部坐标：角色面朝 -Y，角色自己的左手边是 +X，向上 +Z，身高 = 1。
四肢方向写成 (向外, 向前, 向上)，左右自动镜像，所以加新姿势只要填几个方向。
"""
import math

HIP_Z, SHOULDER_UP, NECK_UP, HEAD_UP = 0.500, 0.300, 0.335, 0.420
SHOULDER_W, HIP_W = 0.088, 0.045
UPPER_ARM, FOREARM, HAND = 0.145, 0.130, 0.040
THIGH, SHIN = 0.235, 0.235
HEAD_TOP = 0.096            # 头中心到头顶

D = (0.12, 0.0, -1.0)       # 自然下垂
_STAND = dict(hip=HIP_Z, lean=0, head=(0, 0, 0),
              armL=(D, (0.05, 0.15, -1)), armR=(D, (0.05, 0.15, -1)),
              legL=((0.03, 0, -1), (0, 0, -1)), legR=((0.03, 0, -1), (0, 0, -1)))


def _p(**kw):
    d = dict(_STAND)
    d.update(kw)
    return d


# head = (低头度数, 向自己左侧转头度数, 歪头度数)
POSES = {
    "stand": _p(),
    "look_down": _p(head=(28, 0, 0), lean=5),
    "look_up": _p(head=(-28, 0, 0), lean=-4),
    "look_back": _p(head=(4, 105, 0)),
    "head_tilt": _p(head=(-22, 62, 14)),
    "hands_chest": _p(head=(14, 0, 0), armL=((0.25, 0.15, -1), (-0.75, 0.75, 0.75)),
                      armR=((0.25, 0.15, -1), (-0.75, 0.75, 0.65))),
    "look_hands": _p(head=(34, 0, 0), lean=4, armL=((0.12, 0.45, -1), (-0.22, 1, 0.42)), armR=((0.12, 0.45, -1), (-0.22, 1, 0.42))),
    "cry": _p(head=(24, 0, 0), lean=10, armL=((0.2, 0.55, -0.7), (-0.42, 0.25, 1)),
              armR=((0.2, 0.55, -0.7), (-0.42, 0.25, 1))),
    "walk": _p(hip=0.492, lean=4, armL=((0.1, 0.4, -1), (0, 0.7, -1)), armR=((0.1, -0.4, -1), (0, -0.1, -1)),
               legL=((0, -0.35, -1), (0, -0.6, -1)), legR=((0, 0.4, -1), (0, 0.15, -1))),
    "run": _p(hip=0.47, lean=18, armL=((0.15, 0.7, -0.7), (-0.1, 0.8, 0.8)), armR=((0.2, -0.9, -0.5), (0, 0.4, -0.9)),
              legL=((0, -0.6, -1), (0, -1.2, -0.25)), legR=((0, 0.95, -0.6), (0, -0.1, -1))),
    "jump": _p(hip=0.72, lean=6, head=(-10, 0, 0), armL=((0.7, 0.1, 0.9), (0.2, 0.1, 1)), armR=((0.7, 0.1, 0.9), (0.2, 0.1, 1)),
               legL=((0.1, 0.5, -0.8), (0, -0.9, -0.5)), legR=((0.1, -0.2, -1), (0, -0.9, -0.4))),
    "sit": _p(hip=0.29, head=(6, 0, 0), armL=((0.1, 0.35, -1), (-0.2, 1, -0.35)), armR=((0.1, 0.35, -1), (-0.2, 1, -0.35)),
              legL=((0.02, 1, -0.02), (0, 0, -1)), legR=((0.02, 1, -0.02), (0, 0, -1))),
    "crouch": _p(hip=0.15, lean=28, head=(24, 0, 0), armL=((0.1, 0.9, -0.5), (-1, 0.5, 0.1)), armR=((0.1, 0.9, -0.5), (-1, 0.5, 0.05)),
                 legL=((0.05, 0.85, 0.55), (0, -0.35, -1)), legR=((0.05, 0.85, 0.55), (0, -0.35, -1))),
    "kneel": _p(hip=0.255, lean=8, head=(20, 0, 0), legL=((0.04, 0.15, -1), (0, -1, -0.05)), legR=((0.04, 0.15, -1), (0, -1, -0.05))),
    "bow": _p(lean=50, head=(16, 0, 0), armL=((0.05, 0.35, -1), (0, 0.2, -1)), armR=((0.05, 0.35, -1), (0, 0.2, -1))),
    "reach": _p(lean=10, head=(-4, 0, 0), armR=((0.0, 1, 0.16), (-0.05, 1, 0.12))),
    "point": _p(armR=((0.05, 1, 0.0), (0, 1, 0.05)), armL=((0.45, -0.2, -0.8), (-0.8, 0.4, -0.2))),
    "arms_open": _p(head=(-14, 0, 0), lean=-5, armL=((1, 0.1, 0.35), (1, 0.15, 0.6)), armR=((1, 0.1, 0.35), (1, 0.15, 0.6))),
    "sing": _p(head=(-8, 0, 0), lean=3, armR=((0.25, 0.45, -0.8), (-0.68, 0.45, 0.95)), armL=((0.35, 0.3, -0.7), (0.2, 0.9, 0.2))),
    "guitar": _p(head=(12, 0, 0), lean=4, armR=((0.45, -0.05, -1), (-0.75, 0.75, -0.1)), armL=((0.45, 0.25, -0.8), (0.45, 0.75, 0.45))),
    "drums": _p(hip=0.29, lean=6, armL=((0.3, 0.4, -0.8), (-0.2, 1, 0.5)), armR=((0.3, 0.4, -0.8), (-0.2, 1, 0.1)),
                legL=((0.25, 1, -0.05), (0, 0, -1)), legR=((0.25, 1, -0.05), (0, 0, -1))),
    "keys": _p(head=(16, 0, 0), lean=6, armL=((0.2, 0.35, -0.9), (-0.05, 1, -0.05)), armR=((0.2, 0.35, -0.9), (-0.05, 1, -0.05))),
}


def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _add(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b))


def rot_x(v, deg):
    """绕左右轴转：正数 = 上半身/头向前倾。"""
    a = math.radians(deg)
    x, y, z = v
    return (x, y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a))


def rot_z(v, deg):
    """正数 = 向角色自己的左侧转。"""
    a = math.radians(deg)
    x, y, z = v
    return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)


def joints(pose="stand"):
    """返回身高为 1 时各关节的局部坐标。"""
    if pose not in POSES:
        raise ValueError("没有这个姿势：%s。可用：%s" % (pose, "、".join(POSES)))
    p = POSES[pose]
    hip = (0.0, 0.0, p["hip"])
    lean = p["lean"]
    up = lambda x, z: _add(hip, rot_x((x, 0.0, z), lean))
    j = {"hip": hip, "chest": up(0, 0.22), "neck": up(0, NECK_UP), "head": up(0, HEAD_UP), "lean": lean, "head_rot": p["head"]}
    down, yaw, _roll = p["head"]
    # 脸的朝向：先低头，再转头，再叠加身体前倾
    j["look"] = _norm(rot_x(rot_z(rot_x((0, -1, 0), down), yaw), lean * 0.4))
    j["eye"] = _add(j["head"], j["look"], 0.062)
    for side, s in (("L", 1), ("R", -1)):
        to = lambda d: _norm((d[0] * s, -d[1], d[2]))
        a, b = p["arm" + side]
        j["shoulder" + side] = up(SHOULDER_W * s, SHOULDER_UP)
        j["elbow" + side] = _add(j["shoulder" + side], to(a), UPPER_ARM)
        j["wrist" + side] = _add(j["elbow" + side], to(b), FOREARM)
        j["hand" + side] = _add(j["wrist" + side], to(b), HAND)
        a, b = p["leg" + side]
        j["hip" + side] = _add(hip, (HIP_W * s, 0, -0.01))
        j["knee" + side] = _add(j["hip" + side], to(a), THIGH)
        j["ankle" + side] = _add(j["knee" + side], to(b), SHIN)
    return j
