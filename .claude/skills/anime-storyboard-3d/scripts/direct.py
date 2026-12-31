#!/usr/bin/env python3
"""自动导演：把“剧本拆解”（beats.json）变成分镜（shots.json）。
  python3 direct.py beats.json shots.json     只出分镜和导演说明，不渲染（一键全流程用 auto.py）
  python3 direct.py --kinds                   列出全部节拍类型

做法：每个节拍拆成几个“镜头槽位”→ 每个槽位把 43 个机位 × 景别 × 运镜全试一遍，用真实相机算构图并打分
→ 整段一起搜索最好的组合（管越轴、跳切、花样别用滥、动静搭配），不是一格一格各挑各的。"""
import copy
import json
import math
import re
import sys
sys.dont_write_bytecode = True

import shotlib as L
from figure import POSES

# 镜头和剧情都用同一套“味道”来描述，两边对得上就得分
FEEL = {
    "strong": "气势强", "weak": "弱小无助", "inner": "走进内心", "gap": "有隔阂", "unstable": "失控不安",
    "clear": "交代清楚", "show": "华丽冲击", "quiet": "安静留白", "warm": "亲近", "eerie": "诡异",
}
EXPRS = ("neutral", "smile", "sad", "cry", "shout", "sing", "angry", "shock", "closed", "smirk")


def F(s):
    return {k: float(v) for k, v in (x.split("=") for x in s.split())}


# 节拍类型：中文别名、味道、默认表情（说的人 / 听的人）
KINDS = {
    "arrive": ("登场/开场", F("clear=1 quiet=.4"), "neutral", "neutral"),
    "talk": ("平常说话", F("clear=.8 warm=.3"), "neutral", "neutral"),
    "probe": ("试探", F("gap=.6 inner=.3 clear=.4"), "neutral", "neutral"),
    "confront": ("质问", F("strong=.9 clear=.3"), "angry", "shock"),
    "argue": ("争吵", F("strong=.6 unstable=.6"), "shout", "angry"),
    "hide": ("掩饰/说谎", F("inner=.8 gap=.5"), "smile", "neutral"),
    "silent": ("沉默", F("quiet=.8 gap=.6 inner=.3"), "closed", "sad"),
    "hurt": ("受伤", F("weak=.8 inner=.6"), "sad", "shock"),
    "breakdown": ("崩溃", F("unstable=1 weak=.6 inner=.4"), "cry", "shock"),
    "shock": ("震惊/发现", F("unstable=.6 inner=.6 show=.4"), "shock", "shock"),
    "decide": ("下决心", F("strong=.7 inner=.6"), "angry", "neutral"),
    "confess": ("坦白", F("inner=.6 warm=.6 clear=.2"), "sad", "sad"),
    "comfort": ("安慰/和解", F("warm=1 clear=.2"), "smile", "cry"),
    "leave": ("离开", F("gap=.8 quiet=.4 weak=.3"), "sad", "sad"),
    "alone": ("独处", F("weak=.5 gap=.5 quiet=.7"), "sad", "neutral"),
    "reveal": ("揭示真相", F("eerie=.5 show=.6 unstable=.3"), "smirk", "shock"),
    "threat": ("威胁/压迫", F("strong=1 eerie=.4"), "smirk", "shock"),
    "eerie": ("诡异", F("eerie=1 quiet=.3"), "neutral", "shock"),
    "action": ("动作/战斗", F("show=.9 strong=.4 unstable=.3"), "angry", "shock"),
    "joy": ("开心/搞笑", F("warm=.6 show=.3 clear=.4"), "smile", "smile"),
    "sing": ("演唱", F("show=.6 strong=.4 clear=.2"), "sing", "smile"),
    "climax": ("高潮/燃点", F("show=1 strong=.6 unstable=.2"), "sing", "smile"),
    "memory": ("回忆", F("quiet=.5 inner=.7 warm=.3"), "neutral", "neutral"),
    "breath": ("换气/时间过去", F("quiet=1"), "neutral", "neutral"),
}

V = {k: F(v) for k, v in {
    "front": "clear=.5 inner=.4 strong=.3 warm=.3", "front34": "clear=.8 warm=.4", "side": "gap=.5 quiet=.4 clear=.3",
    "back34": "gap=.6 inner=.4 quiet=.3", "back": "gap=.7 quiet=.6 weak=.4", "eye": "clear=.8 warm=.5",
    "high": "weak=.8 clear=.2", "high_steep": "weak=1 gap=.4 clear=.3", "top": "eerie=.5 weak=.6 show=.4 quiet=.2",
    "low": "strong=1", "low_steep": "strong=1 show=.6", "worm": "strong=.8 show=.7 eerie=.4", "ground": "clear=.3 show=.5 gap=.2",
    "under_floor": "show=.9 eerie=.5", "dutch": "unstable=1", "dutch_heavy": "unstable=.8 show=.9 strong=.3",
    "fisheye": "eerie=.7 unstable=.5 show=.5", "wide_perspective": "show=1 strong=.5", "tele_flat": "inner=.6 warm=.6 quiet=.3",
    "shaft": "eerie=.5 strong=.5 show=.3", "ots": "clear=.7 strong=.2 warm=.3 gap=.1", "two_shot": "clear=.6 gap=.6 quiet=.3",
    "group": "clear=1 warm=.5", "foreground_blur": "gap=1 inner=.3", "pov": "inner=.8 strong=.4 warm=.3", "pov_down": "inner=1 weak=.7",
    "surveillance": "eerie=.6 quiet=.8 gap=.5", "door_frame": "gap=.8 eerie=.5 quiet=.3", "bars": "gap=1 eerie=.3",
    "eyes": "inner=.9 unstable=.3 show=.2", "hands": "inner=.8 warm=.4 quiet=.3", "feet": "inner=.4 gap=.6 quiet=.5",
    "mouth": "inner=.6 eerie=.4", "instrument": "show=.8 clear=.2", "negative_space": "gap=.7 weak=.6 quiet=.8",
    "back_to_edge": "weak=.6 gap=.7 inner=.5", "symmetry": "eerie=.6 quiet=.5 show=.2", "silhouette": "show=.7 strong=.5 quiet=.3",
    "mirror": "inner=.8 eerie=.5", "sky": "quiet=1", "audience": "show=.7 clear=.5 warm=.2", "stage_back": "show=.8 clear=.4 warm=.3",
    "crane_top": "show=.9 clear=.7"}.items()}

M = {k: F(v) for k, v in {
    "FIX": "quiet=.6 clear=.35 gap=.2", "TU": "inner=.6 strong=.5", "TB": "gap=.7 weak=.6 quiet=.3", "ZOOM_IN": "eerie=.5 inner=.3",
    "CRASH": "show=.8 unstable=.5", "PAN": "clear=.6 quiet=.2", "WHIP": "show=.6 unstable=.4", "TILT_UP": "strong=.5 clear=.4",
    "TILT_DOWN": "weak=.6 quiet=.2", "TRIPLE": "show=.9 strong=.3", "TRACK": "clear=.4 gap=.3 show=.2", "FOLLOW": "clear=.5 warm=.2",
    "CRANE_UP": "weak=.6 show=.5 quiet=.4", "CRANE_DOWN": "clear=.7 show=.5", "ORBIT": "show=.9 warm=.5 unstable=.2",
    "DOLLY_ZOOM": "unstable=.9 show=.4 eerie=.4", "ROLL": "unstable=.8 show=.4", "HANDHELD": "unstable=.8 inner=.2",
    "SHAKE": "show=.7 unstable=.4 strong=.3", "RACK": "warm=.3 gap=.5 inner=.3"}.items()}

# 花哨机位：一段戏里默认只许用一次，用多了就不值钱
FANCY = {"top", "low_steep", "worm", "ground", "under_floor", "dutch", "dutch_heavy", "fisheye", "wide_perspective", "shaft", "surveillance",
         "door_frame", "bars", "silhouette", "mirror", "symmetry", "crane_top", "back_to_edge", "pov_down", "mouth", "foreground_blur", "stage_back"}
BIG_MOVES = {"CRASH", "WHIP", "TRIPLE", "ORBIT", "DOLLY_ZOOM", "ROLL", "SHAKE", "CRANE_UP", "CRANE_DOWN"}
STAGE_ONLY = {"instrument", "audience", "stage_back", "crane_top", "under_floor"}
FORCES_POSE = {k for k in L.VIEW_POSE if k in ("wide_perspective", "shaft")}

FACE = "front front34 side eye high low dutch tele_flat ots pov"
ROLE = {   # 槽位用途：中文说明、可选机位、理想景别（0=眼睛 … 8=大远景）
    "establish": ("交代地点和站位", "two_shot group high_steep top crane_top symmetry negative_space audience stage_back door_frame ground", 6.0),
    "speak": ("说话的人", FACE + " low_steep dutch_heavy two_shot shaft foreground_blur back_to_edge back34 back mouth door_frame bars mirror negative_space silhouette worm fisheye surveillance", 3.0),
    "react": ("听的人的反应", FACE + " eyes back_to_edge foreground_blur high_steep mirror", 2.7),
    "insert": ("局部插入：嘴上不说，身体在说", "hands feet pov_down mouth", 2.0),
    "eyes": ("极短的眼睛插入", "eyes", 0.0),
    "hold": ("停住，让沉默说话", "surveillance two_shot negative_space back_to_edge door_frame bars high_steep side back mirror symmetry foreground_blur", 5.0),
    "act": ("动作和表演", FACE + " low_steep worm ground under_floor dutch_heavy fisheye wide_perspective silhouette back34 back high_steep negative_space group two_shot top door_frame", 4.5),
    "peak": ("全场最高点", "low_steep worm under_floor dutch dutch_heavy fisheye wide_perspective silhouette shaft crane_top top front front34 low pov stage_back tele_flat", 3.0),
    "live": ("乐器和舞台插入", "instrument audience stage_back crane_top low_steep dutch_heavy", 4.5),
    "end": ("收尾，留余味", "high_steep negative_space back silhouette top group two_shot door_frame crane_top stage_back tele_flat", 6.2),
    "breath": ("换气", "sky", 7.0),
}
ORDER = list(L.SIZES)
FLEX = {"front", "front34", "side", "back34", "back", "eye", "high", "low", "low_steep", "dutch", "dutch_heavy", "tele_flat", "ots", "pov",
        "two_shot", "group", "high_steep", "silhouette", "negative_space", "door_frame", "bars", "mirror"}
STYLES = {   # 风格 = 对味道的偏心 + 花哨程度
    "mygo": (dict(inner=1.3, gap=1.25, quiet=1.15, eerie=.7), 1),
    "mujica": (dict(eerie=1.5, show=1.25, strong=1.2, warm=.7), 2),
    "wild": (dict(show=1.4, unstable=1.3, quiet=.7), 3),
    "calm": (dict(quiet=1.4, warm=1.3, show=.4, unstable=.6), 0),
}
SKY = {"classroom": ([0, 0, 1.3], [-9, 1.5, 3.2]), "room": ([0.4, -0.4, 1.3], [0, 2.6, 1.6]), "rooftop": ([0, -1.5, 1.1], [3, 20, 5.5]),
       "street": ([-1.0, -4.0, 0.6], [3.2, 6.0, 5.6]), "stage": ([0, 3.0, 1.7], [0, -6, 0.6])}
# 角色之间说话时，这一机位拍不到脸
NOFACE = {"back", "back34", "silhouette", "feet", "hands", "pov_down", "sky", "surveillance", "top", "under_floor"}


class PlanError(ValueError):
    pass


def kind_of(name):
    if name in KINDS:
        return name
    for k, v in KINDS.items():
        if name and (name == v[0] or name in v[0].split("/")):
            return k
    raise PlanError("没有节拍类型 %r。可用：%s" % (name, "、".join("%s(%s)" % (k, v[0]) for k, v in KINDS.items())))


# ---------- 第一步：检查剧本拆解，自动站位 ----------
def validate(p):
    bad = []
    if not p.get("characters"):
        bad.append("缺少 characters")
    if not p.get("beats"):
        bad.append("缺少 beats")
    if bad:
        raise PlanError("；".join(bad))
    ids = [c.get("id") for c in p["characters"]]
    if len(set(ids)) != len(ids) or not all(ids):
        bad.append("每个角色都要有不重复的 id")
    for c in p["characters"]:
        if c.get("object") and not ("pos" in c and "face" in c and "height" in c):
            bad.append("用自己模型的角色 %s 要写 pos、face、height，自动导演才能算构图" % c.get("id"))
        if c.get("pose") and c["pose"] not in POSES:
            bad.append("角色 %s 没有姿势 %r。可用：%s" % (c.get("id"), c["pose"], "、".join(POSES)))
    if p.get("set", "studio") not in ("studio", "classroom", "street", "room", "rooftop", "stage", "none"):
        bad.append("没有场景 %r。可用：studio classroom street room rooftop stage none" % p["set"])
    if p.get("mood", "day") not in ("day", "dusk", "night", "rain", "stage"):
        bad.append("没有光线 %r。可用：day dusk night rain stage" % p["mood"])
    if p.get("style", "mygo") not in STYLES:
        bad.append("没有风格 %r。可用：%s" % (p["style"], "、".join(STYLES)))
    for i, b in enumerate(p["beats"], 1):
        t = "第 %d 个节拍：" % i
        try:
            b["kind"] = kind_of(b.get("kind", "talk"))
        except PlanError as e:
            bad.append(t + str(e))
        b["react"] = [b["react"]] if isinstance(b.get("react"), str) else list(b.get("react") or [])
        b.setdefault("who", ids[0])
        for x in [b["who"], b.get("to")] + b["react"] + list(b.get("cast") or []) + list(b.get("chars") or {}):
            if x and x not in ids:
                bad.append(t + "没有角色 %r（现有：%s）" % (x, "、".join(map(str, ids))))
        for st in [b] + list((b.get("chars") or {}).values()):
            if st.get("expr") and st["expr"] not in EXPRS:
                bad.append(t + "没有表情 %r。可用：%s" % (st["expr"], "、".join(EXPRS)))
            if st.get("pose") and st["pose"] not in POSES:
                bad.append(t + "没有姿势 %r。可用：%s" % (st["pose"], "、".join(POSES)))
        for k in b.get("feel") or {}:
            if k not in FEEL:
                bad.append(t + "没有味道 %r。可用：%s" % (k, "、".join("%s(%s)" % x for x in FEEL.items())))
        for k, lo, hi in (("heat", 0, 10), ("power", -1, 1)):
            if k in b and not (isinstance(b[k], (int, float)) and lo <= b[k] <= hi):
                bad.append(t + "%s 要在 %s 到 %s 之间" % (k, lo, hi))
    if bad:
        raise PlanError("\n".join(bad))


def stage_positions(p):
    """没写站位就自动排：两人面对面；三人以上围成弧；舞台上主唱在前、鼓手在后。"""
    cs = p["characters"]
    if any("pos" in c or c.get("object") for c in cs):
        return
    n, gap = len(cs), float(p.get("gap", 1.4))
    if p.get("set") == "stage" and n > 1:
        back = [c for c in cs if c.get("pose") in ("drums", "keys")]
        front = [c for c in cs if c not in back]
        lead = next((c for c in front if c.get("pose") == "sing"), front[0] if front else back[0])
        side = [c for c in front if c is not lead]
        lead["pos"], lead["face"] = [0, -0.6], 0
        for i, c in enumerate(side):
            sg, r = (-1 if i % 2 == 0 else 1), 1.5 + (i // 2) * 1.3
            c["pos"], c["face"] = [sg * r, 0.0 + (i // 2) * 0.3], -sg * 12
        for i, c in enumerate(b for b in back if b is not lead):
            c["pos"], c["face"] = [0.55 + (i - (len(back) - 1) / 2) * 2.2, 1.7], 0     # 稍微错开，别躲在主唱正后方
    elif n == 1:
        cs[0]["pos"] = [0, 0]; cs[0].setdefault("face", 0)
    elif n == 2:
        for c, x, o in ((cs[0], -gap / 2, cs[1]), (cs[1], gap / 2, cs[0])):
            c["pos"] = [x, 0]; c.setdefault("face", o["id"])
    else:
        r = max(gap * 0.75, 0.32 * n)
        for i, c in enumerate(cs):
            a = math.radians(180 - 180 * i / (n - 1))
            c["pos"] = [round(r * math.cos(a), 2), round(r * 0.75 * math.sin(a), 2)]
            # 大家朝圈子中间偏观众一点，脸都露得出来
            c.setdefault("face", round(math.degrees(math.atan2(-c["pos"][0], c["pos"][1] + 0.5)) * 0.8))


# ---------- 第二步：节拍 → 镜头槽位 ----------
def heard(feel):
    """同一句话，听的人感受是反的：对方越强势，自己越弱。"""
    f = dict(inner=.6)
    for k, v in feel.items():
        k2 = {"strong": "weak", "weak": "inner", "show": "unstable"}.get(k, k)
        f[k2] = max(f.get(k2, 0), v * (.8 if k2 != k else .6))
    return f


def split_line(t):
    """长台词拆两半：前半拍说的人，后半声音压在听的人脸上。"""
    m = [x.end() for x in re.finditer(r"[。！？!?…]+|——|，|、", t)][:-1]
    m = [x for x in m if 6 <= x <= len(t) - 5]
    if len(t) <= 20 or not m:
        return [t]
    k = min(m, key=lambda x: abs(x - len(t) * 0.55))
    return [t[:k], t[k:]]


def speech(t):
    return max(1.4, len(t.replace(" ", "")) / 5.0 + 0.3)


def slots_of(p):
    """返回槽位列表。每个槽位：role, who, dur, 文案, 味道, 情绪强度, 强弱, 当时所有人的状态。"""
    out, mult = [], STYLES[p.get("style", "mygo")][0]
    ids = [c["id"] for c in p["characters"]]
    flash = p["_flash"]
    state = {c["id"]: {} for c in p["characters"]}
    base = {c["id"]: c for c in p["characters"]}
    beats = p["beats"]
    top_heat = max(b.get("heat", 5) for b in beats)
    peak_at = max((i for i, b in enumerate(beats) if b.get("heat", 5) == top_heat), default=0)
    pace = {"slow": 1.25, "normal": 1.0, "fast": 0.8}.get(p.get("pace", "normal"), 1.0)
    for bi, b in enumerate(beats):
        kd, who, heat = KINDS[b["kind"]], b["who"], float(b.get("heat", 5))
        feel = dict(kd[1]); feel.update(b.get("feel") or {})
        feel = {k: v * mult.get(k, 1) for k, v in feel.items() if v}
        cast = b.get("cast") or ids
        solo = b["kind"] == "alone" or len(cast) == 1
        cast = [who] if b["kind"] == "alone" and not b.get("cast") else cast
        others = [i for i in cast if i != who]
        to = b.get("to") or (others[0] if len(others) == 1 else None)
        react = [r for r in b["react"] if r in cast]
        # 状态会一直延续到下次改变：上一拍蹲下了，这一拍还蹲着
        st = state[who]
        st["expr"] = b.get("expr") or ("cry" if b["kind"] == "hurt" and heat >= 8 else kd[2])
        if base[who].get("pose") == "sing" and b.get("line") and p.get("set") == "stage":
            st["expr"] = b.get("expr", "sing")
        for k in ("pose", "pos"):
            if k in b:
                st[k] = b[k]
        if b["kind"] == "breakdown" and "pose" not in b and not st.get("pose") and base[who].get("pose", "stand") == "stand":
            st["pose"] = "hands_chest"
        if "face" in b:
            st["face"] = b["face"]
        for r in react:
            state[r]["expr"] = kd[3]
        for cid, v in (b.get("chars") or {}).items():
            state[cid].update(v)
        for cid, v in state.items():                   # “背过身去”
            if v.get("face") == "away":
                o = to if cid == who else who
                pr = {"characters": p["characters"]}
                sh = {"chars": {k: {q: w for q, w in x.items() if not (q == "face" and w == "away")} for k, x in state.items()}}
                a, z = L.char_state(pr, sh, cid)["pos"], L.char_state(pr, sh, o)["pos"] if o and o != cid else [0, -9]
                v["face"] = round(math.degrees(math.atan2(z[0] - a[0], -(z[1] - a[1]))) + 180 - 25) % 360

        def put(role, target, dur, **kw):
            s = dict(beat=bi, role=role, who=target, dur=dur * (1 if kw.get("dialogue") else pace), feel=kw.pop("feel", feel), heat=kw.pop("heat", heat),
                     power=kw.pop("power", float(b.get("power", feel.get("strong", 0) * .7 - feel.get("weak", 0) * .7))),
                     to=to if target == who else who, cast=list(cast), kind=b["kind"],
                     chars=copy.deepcopy({k: v for k, v in state.items() if v and k in cast}), beat_shot=b.get("shot") if kw.pop("main", False) else None)
            if role == "react":
                s["feel"] = heard(feel)
                s["power"] = -0.6 * float(b.get("power", feel.get("strong", 0) * .7))
            s.update(kw)
            s.setdefault("face", role in ("speak", "act", "peak", "hold", "end") and target == who and bool(b.get("expr")) and b.get("face") != "away")
            out.append(s)

        what, line, said = b.get("what", ""), b.get("line"), b.get("line") and "%s：“%s”" % (who, str(b["line"]).strip("“”\""))
        first = bi == 0
        if b["kind"] == "breath":
            put("breath", who, float(b.get("dur", 2.4)), action=what or "空镜。", se=b.get("se"), main=True)
            continue
        if (first or b.get("establish")) and not (b["kind"] == "arrive" and not line):
            put("establish", who, 3.0, action=b.get("place") or p.get("place") or "交代地点和每个人的位置。", se=b.get("se") if not line else None,
                feel=dict(clear=1, quiet=.5, **({"show": .6 * flash / 2} if p.get("set") == "stage" else {"gap": feel.get("gap", 0)})), heat=0, power=0)
        if b["kind"] == "arrive" and not line:
            put("establish", who, float(b.get("dur", 3.2)), action=what, se=b.get("se"), heat=min(heat, 3), power=0, main=True)
            if b.get("walk"):
                out[-1]["walk"] = b["walk"]
            continue
        peak = bi == peak_at and heat >= 7
        live = p.get("set") == "stage" and b["kind"] in ("sing", "climax", "action")
        if b["kind"] in ("hide", "confess") and not live:
            put("insert", who, 1.5, action=b.get("body") or "嘴上没说，手脚先露了底。", heat=heat, power=0)
        if b["kind"] in ("shock", "decide", "breakdown", "reveal") and heat >= 7:
            put("eyes", react[0] if b["kind"] == "reveal" and react else who, 0.75, action="瞳孔一缩。" if b["kind"] != "decide" else "眼神定住了。")
        if live:
            band = [c for c in cast if base[c].get("pose") in ("guitar", "drums", "keys") and c != who]
            if band:                                   # 乐手轮流给特写
                cue = band[sum(x["role"] == "live" for x in out) % len(band)]
                put("live", cue, 1.0, action="%s的手，卡在重音上。" % cue, se="重音", power=0)
        role = "peak" if peak else "hold" if b["kind"] == "silent" else "act" if not line else "speak"
        if line:
            parts = split_line(str(b["line"]).strip("“”\"")) if (react or to) and not live else [str(b["line"]).strip("“”\"")]
            put(role, who, float(b.get("dur", 0)) or speech(parts[0]), dialogue="%s：“%s”" % (who, parts[0]), action=what, se=b.get("se"), main=True)
            if b.get("walk"):
                out[-1]["walk"] = b["walk"]
            if len(parts) > 1:
                r = (react or [to])[0]
                put("react", r, speech(parts[1]), dialogue="%s（画外）：“%s”" % (who, parts[1]), action="声音继续，画面换成%s的脸。" % r, heat=heat - 1)
                react = [x for x in react if x != r]
        else:
            long = {"silent": 4.5, "alone": 4.0, "leave": 3.5}.get(b["kind"], 2.6 if heat < 8 else 2.0)
            put(role, who, float(b.get("dur", long)), action=what, se=b.get("se"), main=True)
            if b.get("walk"):
                out[-1]["walk"] = b["walk"]
        if b.get("walk"):                              # 走完就停在新位置
            a = L.char_state({"characters": p["characters"]}, {"chars": state}, who)["pos"]
            state[who]["pos"] = [round(a[0] + b["walk"][0], 3), round(a[1] + b["walk"][1], 3)]
        for i, r in enumerate(react):                  # 反应有先后：谁先绷不住，谁先给镜头
            put("react", r, max(1.0, (1.9 if heat < 7 else 1.5) - 0.2 * i), action=(b.get("react_what") or {}).get(r) or "%s的反应。" % r, heat=heat - 0.5)
        if bi == len(beats) - 1 and b["kind"] not in ("silent", "alone", "leave") and p.get("ending", True):
            put("end", who, 3.6, action=p.get("ending_what") or "停在这里，让情绪落地。", heat=2, face=False,
                feel=dict(quiet=.9, **{k: v for k, v in feel.items() if k in ("weak", "gap", "warm", "show")}), power=0)
    if out and out[-1]["role"] in ("hold", "act") and beats[-1]["kind"] in ("silent", "alone", "leave"):
        out[-1]["role"], out[-1]["dur"] = "end", max(out[-1]["dur"], 3.6)
    want = p.get("seconds")                            # 要求了总长：只伸缩没台词的镜头
    if want:
        talk = sum(s["dur"] for s in out if s.get("dialogue"))
        free = sum(s["dur"] for s in out if not s.get("dialogue"))
        if free:
            k = min(2.0, max(0.55, (float(want) - talk) / free))
            for s in out:
                if not s.get("dialogue"):
                    s["dur"] = max(0.6, s["dur"] * k)
    fps, bpm, t, done = p.get("fps", 24), p.get("bpm"), 0.0, 0
    for s in out:                                      # 换成整数帧；有 BPM 就把切点对到拍子上（按累计时间取整，不会越切越偏）
        if bpm:
            beat = 60.0 / bpm
            t += max(1, round(s["dur"] / beat)) * beat
        else:
            t += s["dur"]
        s["frames"] = max(6, round(t * fps) - done)
        done += s["frames"]
    return out


# ---------- 第三步：每个槽位的候选镜头 ----------
def moves_for(view, sec, role, walk):
    mode = L.VIEWS[view].get("mode", "single")
    if view in ("wide_perspective",):
        m = ["FIX", "CRASH", "SHAKE"]
    elif view in ("sky",):
        m = ["FIX"]
    elif view in ("surveillance", "door_frame", "bars", "mirror", "ground", "shaft"):
        m = ["FIX"]
    elif view == "under_floor":
        m = ["FIX", "ROLL"]
    elif view == "pov_down":
        m = ["FIX", "HANDHELD"]
    elif view in ("eyes", "mouth", "hands", "feet", "instrument"):
        m = ["FIX", "TU", "HANDHELD"] + (["SHAKE"] if view == "instrument" else [])
    elif mode == "ots":
        m = ["FIX", "TU", "HANDHELD", "RACK"]
    elif mode == "pov":
        m = ["FIX", "HANDHELD", "ZOOM_IN", "TU"]
    elif mode == "group":
        m = ["FIX", "TU", "TB", "CRANE_DOWN", "CRANE_UP", "TRACK"]
    elif view in ("high_steep", "top"):
        m = ["FIX", "CRANE_UP", "TB", "ROLL"]
    elif view in ("worm", "low_steep"):
        m = ["FIX", "TU", "ROLL", "SHAKE"]
    elif view == "negative_space":
        m = ["FIX", "TB", "TU", "TRACK"]
    else:
        m = ["FIX", "TU", "TB", "ZOOM_IN", "CRASH", "ORBIT", "DOLLY_ZOOM", "HANDHELD", "SHAKE", "TRIPLE", "TILT_UP"]
        if view == "tele_flat":
            m = ["FIX", "TU", "TB", "HANDHELD"]
    if walk:
        return ["FOLLOW"] if mode == "single" and view not in ("negative_space", "high_steep", "top", "door_frame") else ["FIX"]
    need = {"HANDHELD": .8, "SHAKE": .5, "CRASH": 1.0, "TRIPLE": 1.8, "TU": 1.2, "ORBIT": 2.0, "DOLLY_ZOOM": 1.6}
    return [x for x in m if x == "FIX" or sec >= need.get(x, 1.8)]


def make_shot(p, slot, view, size, move):
    sh = dict(view=view, dur="%d+%02d" % (slot["frames"] // p.get("fps", 24), slot["frames"] % p.get("fps", 24)))
    mode = L.VIEWS[view].get("mode", "single")
    if mode == "empty":
        cam, look = SKY.get(p.get("set"), (None, None))
        if cam:
            sh.update(cam=cam, look=look)
        if p.get("set") == "stage":
            sh["cast"] = []
    else:
        if set(slot["cast"]) != {c["id"] for c in p["characters"]}:
            sh["cast"] = slot["cast"]
        if view == "mirror":
            sh["cast"] = [slot["who"]]                 # 镜子前只留他自己，别人会挡住镜面
        sh["target"] = slot["cast"] if mode == "group" else slot["who"]
        if mode == "ots":
            sh["over"] = slot["to"]
        elif mode == "pov":
            sh["eye"] = slot["to"]
        elif mode == "pov_down":
            sh["eye"] = slot["who"]
        if size and view in FLEX:
            sh["size"] = size
    if move != "FIX":
        sh["move"] = move
        if move == "ORBIT":
            sh["amount"] = 45 if p.get("set") != "stage" else 90
        if move == "TU" and L.VIEWS[view].get("size") in ("EYE",):
            sh["amount"] = 0.15
    if slot["chars"]:
        sh["chars"] = copy.deepcopy(slot["chars"])
    if view in FORCES_POSE and slot["who"] in sh.get("chars", {}):
        sh["chars"][slot["who"]].pop("pose", None)
    if slot.get("walk"):
        sh.setdefault("chars", {}).setdefault(slot["who"], {})["walk"] = slot["walk"]
    if slot["kind"] == "memory":
        sh["fx"] = ["memory"]
    return sh


def fit(a, b):
    """两份“味道”有多合（余弦相似度）。"""
    n = math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values())) or 1.0
    return sum(a.get(k, 0) * v for k, v in b.items()) / n


def visible(p, sh, key):
    """不用渲染就能算的：主角的头在不在画面里、有没有背对、有没有被别人挡。返回 None = 不能用。"""
    s, asp, fps = key["s"], L.aspect_of(p), p.get("fps", 24)
    if s["mode"] in ("empty", "fixed", "pov_down") or s.get("part"):
        return 0.0
    n, score = L.parse_frames(sh["dur"], fps), 0.0
    ids = s["target"] if isinstance(s["target"], list) else [s["target"]]
    for t in (0, 1):
        cam = L.camera_at(p, sh, key, t, n, fps)
        for i in ids:
            h = L.world_joints(p, sh, i)["head"]
            w = L.char_state(p, sh, i)["walk"]
            if t:
                h = L.add(h, (w[0], w[1], 0))
            x, y, z = L.project_point(cam, h, asp)
            if t == 0 and s["move"] in ("TILT_UP", "TRIPLE"):
                continue
            if z <= 0 or not (0.03 < x < 0.97 and 0.04 < y < 1.0):
                return None
    if s["mode"] == "single":                          # 旁边的人只露半个头在画面边上，很难看
        cam = L.camera_at(p, sh, key, 1, n, fps)
        for i in L.present_ids(p, sh):
            if i not in ids and i not in key["hide"]:
                x, y, z = L.project_point(cam, L.world_joints(p, sh, i)["head"], asp)
                if z > 0 and 0 < y < 1 and (-0.06 < x < 0.06 or 0.94 < x < 1.06):
                    score -= .7
    if any("地下" in q for q in key["notes"]):
        score -= .25
    if key["hide"] and s["mode"] == "single":
        score -= .5                                    # 得把别人请出画面才拍得到，能不用就不用
    if any("过肩焦距" in q for q in key["notes"]):
        score -= .6
    return score


def candidates(p, slot, banned):
    role, sec, flash = ROLE[slot["role"]], slot["frames"] / p.get("fps", 24), p["_flash"]
    people, out = len(slot["cast"]), []
    top = max(slot["feel"].values()) or 1
    feel = {k: v / top for k, v in slot["feel"].items()}
    want = role[2] - (slot["heat"] - 5) * (0.28 if slot["role"] in ("speak", "react", "act", "peak") else 0)
    if slot["power"] and slot["role"] == "peak" and flash >= 2:
        want += 1.0                                    # 花哨的高潮要露出身体，光怼脸使不上劲
    el_want = -22 * slot["power"]
    fixed = slot.get("beat_shot") or {}
    pose = slot["chars"].get(slot["who"], {}).get("pose") or next(c for c in p["characters"] if c["id"] == slot["who"]).get("pose", "stand")
    names = role[1].split()
    if fixed.get("view"):
        names = [fixed["view"]]
    for v in names:
        mode = L.VIEWS[re.sub("_(left|right)$", "", v)].get("mode", "single") if v not in L.VIEWS else L.VIEWS[v].get("mode", "single")
        if fixed.get("view"):
            pass
        elif v in STAGE_ONLY and p.get("set") != "stage" and not (v == "under_floor" and flash >= 3):
            continue
        elif mode in ("ots", "pov") and (people < 2 or not slot["to"] or slot["to"] == slot["who"] or slot["to"] not in slot["cast"]):
            continue
        elif v == "two_shot" and people != 2 or v in ("group", "audience", "stage_back", "crane_top") and people < 2:
            continue
        elif v in FORCES_POSE and pose != "stand" or v == "wide_perspective" and slot["kind"] not in ("action", "climax", "sing", "decide", "threat"):
            continue
        elif v == "instrument" and pose not in ("guitar", "drums", "keys") or v in ("mirror",) and pose in ("guitar", "drums", "keys", "sit"):
            continue
        elif v == "sky" and slot["role"] != "breath" or v in ("feet", "ground") and pose in ("sit", "crouch", "kneel", "drums") or v == "hands" and slot.get("walk"):
            continue
        elif v == "mirror" and p.get("set") not in ("room", "studio", "none", None):
            continue                                   # 天台和街上哪来的镜子
        elif v == "door_frame" and p.get("set") in ("stage", "street"):
            continue
        elif v == "silhouette" and p.get("mood") == "rain" or v == "negative_space" and p.get("set") == "stage":
            continue                                   # 雨天没有逆光；舞台边上留白只会拍到一片黑
        elif flash == 0 and v in ("worm", "under_floor", "fisheye", "dutch_heavy", "wide_perspective", "top"):
            continue
        bv = v if v in V else re.sub("_(left|right)$", "", v)
        base = L.VIEWS[bv].get("size", "BU")
        sizes = [fixed["size"]] if fixed.get("size") else [base]
        if not fixed.get("size") and bv in FLEX:
            i = ORDER.index(base)
            lo, hi = (2, 7) if mode in ("single", "group") else (2, 4)
            if bv in ("back34", "back", "side"):
                hi = 7
            sizes = [ORDER[k] for k in range(max(lo, i - 2), min(hi, i + 2) + 1)]
        for z in sizes:
            for mv in ([fixed["move"]] if fixed.get("move") else moves_for(bv, sec, slot["role"], slot.get("walk"))):
                if mv == "TILT_UP" and (z not in ("KS", "FS") or slot["role"] not in ("act", "peak")):
                    continue
                if (bv, z) in banned or (bv, z, mv) in banned or (bv, "*") in banned:
                    continue
                sh = make_shot(p, slot, bv, z, mv)
                sh.update({k: w for k, w in fixed.items()})
                try:
                    key = L.solve(p, dict(sh, cut=0))
                except L.ShotError:
                    if fixed:
                        raise
                    continue
                vis = visible(p, sh, key)
                if vis is None and not fixed:
                    continue
                s = key["s"]
                part = {"view": 2.6 * fit(feel, V[bv]), "move": 0.9 * fit(feel, M[mv])}
                zi = ORDER.index(s["size"]) if not s.get("part") else want
                part["size"] = -0.42 * abs(zi - want)
                if mode not in ("empty", "fixed", "pov_down") and not s.get("part"):
                    el = -math.degrees(math.asin(max(-1, min(1, key["dir"][2]))))
                    part["angle"] = -abs(el - el_want) / 45.0
                part["seen"] = vis or 0
                if bv in NOFACE and slot["role"] in ("speak", "react"):
                    part["face"] = -0.9 if slot["heat"] >= 4 else -0.6
                if bv in NOFACE | {"two_shot", "group"} and slot["face"]:
                    part["face"] = -1.6                # 剧本点名要表情，就得看得见脸
                if bv in FANCY or mv in BIG_MOVES:     # 花哨程度：情绪越高越敢用
                    part["fancy"] = (flash - 1.4) * 0.35 + (slot["heat"] - 6) * 0.10 + (0.5 if slot["role"] == "peak" else 0)
                if mv != "FIX":
                    part["still"] = -0.35 if slot["role"] in ("speak", "react", "insert", "eyes") else -0.1
                if slot["role"] == "speak" and bv == "ots":
                    part["idiom"] = 0.6
                if slot["role"] == "react" and bv in ("ots", "front34", "tele_flat", "eye"):
                    part["idiom"] = 0.2
                if slot["role"] == "end" and mv in ("CRANE_UP", "TB"):
                    part["idiom"] = 0.45
                if slot["role"] in ("end", "establish") and p.get("set") == "stage" and mode == "group":
                    part["idiom"] = part.get("idiom", 0) + (1.8 if slot["role"] == "end" else 0.8)     # LIVE 的头尾要全员同框
                sh["_k"] = (bv, z, mv)
                out.append(dict(shot=sh, key=key, part=part, score=sum(part.values()), id=(bv, z, mv)))
    out.sort(key=lambda c: -c["score"])
    keep, seen = [], {}
    for c in out:                                      # 同一机位最多留几个变体，保证候选有差异
        if seen.get(c["id"][0], 0) < 5:
            seen[c["id"][0]] = seen.get(c["id"][0], 0) + 1; keep.append(c)
    return keep[:70], len(out)


# ---------- 第四步：整段一起选 ----------
def pair_score(p, a, b, sa, sb):
    """相邻两镜接在一起顺不顺。"""
    ka, kb, r = a["key"], b["key"], 0.0
    s, q = ka["s"], kb["s"]
    if sa["who"] == sb["who"] and s["mode"] == q["mode"] == "single" and s.get("part") == q.get("part"):
        ang = math.degrees(math.acos(max(-1, min(1, L.dot(ka["dir"], kb["dir"])))))
        jump = abs(ORDER.index(s["size"]) - ORDER.index(q["size"]))
        if ang < 30 and jump < 2:
            r -= 4                                     # 30 度规则
        elif jump >= 2:
            r += .2
    if s["view"] == q["view"]:
        r += 0.35 if s["mode"] == "ots" and sa["who"] != sb["who"] else -1.0     # 正反打可以重复，别的不行
    if s["move"] != "FIX" and q["move"] != "FIX":
        r -= .55 if s["move"] != q["move"] else 1.1
    if b["id"][0] in FANCY and a["id"][0] in FANCY:
        r -= .35                                       # 花哨的后面垫一个平稳的
    if not (s.get("part") or q.get("part") or "empty" in (s["mode"], q["mode"])) and s["size"] == q["size"] and s["mode"] != "ots":
        r -= .25
    return r


def side_of(p, c, slot):
    s = c["key"]["s"]
    if s["mode"] in ("empty", "fixed", "pov", "pov_down"):
        return None
    pr = L.pair_of(p, c["shot"], s)
    if not pr:
        return None
    a, b = L.canonical(p, *pr)
    sd = L.axis_side(L.world_joints(p, c["shot"], a)["base"], L.world_joints(p, c["shot"], b)["base"], c["key"]["pos"])
    return ((a, b), sd) if sd else None


def choose(p, slots, cands, width=60):
    flash, live = p["_flash"], p.get("set") == "stage"
    fancy_cap = max(1, round(len(slots) * (0.0, .22, .36, .5)[flash]))
    move_cap = max(1, round(len(slots) * (.3, .42, .5, .6)[flash]))
    beams = [(0.0, [], {}, {}, 0, 0)]                  # 分数, 选择, 机位用了几次, 轴线在哪侧, 花哨数, 运动数
    for i, sl in enumerate(slots):
        nxt = []
        for sc, path, used, axis, nf, nm in beams:
            for j, c in enumerate(cands[i]):
                v, z, mv = c["id"]
                g = sc + c["score"]
                k = used.get(v, 0)
                g -= k * (2.2 if v in FANCY else 0.35 if v in ("ots", "front34") else 0.7 if v != "sky" else 0)
                k = used.get("+" + mv, 0) if mv in BIG_MOVES else 0
                g -= k * (1.5 if not live else 0.6)
                f2, m2 = nf + (v in FANCY), nm + (mv != "FIX")
                k = used.get((v, sl["who"]), 0) if v not in ("ots", "front34", "sky") else 0
                g -= 1.5 * k                           # 同一个人同一个机位，别拍第二遍
                g -= 1.2 * (f2 > fancy_cap and v in FANCY) + 0.9 * (m2 > move_cap and mv != "FIX")
                if path:
                    g += pair_score(p, cands[i - 1][path[-1]], c, slots[i - 1], sl)
                ax = {} if v == "sky" else axis
                sd = c.get("_side", 0) or None
                if sd:
                    old = ax.get(sd[0])
                    if old and old != sd[1]:
                        g -= 1.0 if live else 4.0      # 越轴
                    if old != sd[1]:
                        ax = dict(ax); ax[sd[0]] = sd[1]
                nxt.append((g, path, j, used, ax, f2, m2, v, mv))
        if not nxt:
            raise PlanError("第 %d 个镜头（%s）没有可用的拍法，多半是站位太挤或限制太死" % (i + 1, ROLE[sl["role"]][0]))
        nxt.sort(key=lambda q: -q[0])
        beams = []
        for g, path, j, used, ax, f2, m2, v, mv in nxt[:width]:
            u = dict(used); u[v] = u.get(v, 0) + 1
            u[(v, sl["who"])] = u.get((v, sl["who"]), 0) + 1
            if mv in BIG_MOVES:
                u["+" + mv] = u.get("+" + mv, 0) + 1
            beams.append((g, path + [j], u, ax, f2, m2))
    return beams[0][1], beams[0][0]


def reason(slot, c):
    v, z, mv = c["id"]
    hit = sorted(((slot["feel"].get(k, 0) * w, k) for k, w in V[v].items()), reverse=True)
    words = "、".join(FEEL[k] for x, k in hit[:2] if x > 0.1) or "接得顺"
    t = "%s。这一拍要的是“%s”，用%s" % (ROLE[slot["role"]][0], words, L.VIEWS[v]["zh"])
    if mv != "FIX":
        t += "＋" + L.MOVES[mv]["zh"]
    if slot["role"] in ("speak", "react", "act", "peak") and "part" not in c["key"]["s"]:
        t += "；情绪 %g/10，拍到%s" % (max(0, round(slot["heat"], 1)), L.SIZES[c["key"]["s"]["size"]][1])
    return t


def plan(beats, bans=None, locks=None):
    """bans: {槽位号: [[机位, 景别(, 运镜)], …]}；locks: {槽位号: [机位, 景别, 运镜]}。返回 (分镜, 导演说明, 状态)。"""
    p = copy.deepcopy(beats)
    validate(p)
    p["_flash"] = int(max(0, min(3, p.get("flash", STYLES[p.get("style", "mygo")][1]))))
    stage_positions(p)
    slots = slots_of(p)
    bans, locks = {int(k): {tuple(x) for x in v} for k, v in (bans or {}).items()}, {int(k): tuple(v) for k, v in (locks or {}).items()}
    cands, tried = [], 0
    for i, sl in enumerate(slots):
        c, n = candidates(p, sl, bans.get(i, set()))
        tried += n
        full = c
        if i in locks:
            c = [x for x in c if x["id"] == locks[i]] or c
        for x in full:
            x["_side"] = side_of(p, x, sl)
        cands.append(c); sl["_all"] = full
    pick, total = choose(p, slots, cands)
    shots, notes, ids = [], ["# 导演说明：%s\n" % p.get("title", "分镜"),
                             "一共 %d 个镜头，比较了 %d 种拍法。风格 %s，花哨程度 %d/3。\n" % (len(slots), tried, p.get("style", "mygo"), p["_flash"])], []
    base = int(p.get("first_cut", 1))
    used_fx, last = set(), None
    for i, (sl, j) in enumerate(zip(slots, pick)):
        c = cands[i][j]
        sh = {k: v for k, v in c["shot"].items() if not k.startswith("_")}
        b = p["beats"][sl["beat"]]
        sh["cut"], sh["why"] = base + i, (sl.get("beat_shot") or {}).get("why") or reason(sl, c)
        for k in ("action", "dialogue", "se"):
            if sl.get(k):
                sh[k] = sl[k]
        if b.get("transition") and (i == 0 or slots[i - 1]["beat"] != sl["beat"]):
            sh["transition"] = b["transition"]
        fx = sh.setdefault("fx", [])
        for cond, name in ((sl["role"] == "peak" and sl["kind"] in ("action", "climax", "decide") and p["_flash"] >= 2, "speedlines"),
                           (sl["role"] == "eyes" and sl["kind"] in ("shock", "reveal") and p["_flash"] >= 2, "impact")):
            if cond and name not in used_fx and name not in fx:
                fx.append(name); used_fx.add(name)
        if not fx:
            sh.pop("fx")
        if c["_side"] and p.get("set") == "stage":
            sh["ok"] = "LIVE 可以放宽轴线"
        shots.append(sh); ids.append(c["id"])
        if sl["beat"] != last:
            last = sl["beat"]
            notes.append("\n## 节拍 %d · %s（情绪 %g/10）\n\n%s\n" % (last + 1, KINDS[b["kind"]][0], b.get("heat", 5), b.get("what") or b.get("line") or ""))
        alt, seen = [], {c["id"][0]}
        for x in sl["_all"]:
            if x["id"][0] not in seen:
                seen.add(x["id"][0]); alt.append("%s（%.1f 分）" % (L.VIEWS[x["id"][0]]["zh"], x["score"]))
            if len(alt) == 2:
                break
        notes.append("- **镜 %s**：%s。得 %.1f 分%s" % (sh["cut"], sh["why"], c["score"], "，没选的备选：" + "、".join(alt) if alt else ""))
    out = {k: v for k, v in p.items() if k in ("title", "aspect", "fps", "set", "mood", "characters", "axis_side", "fixed_cam", "engine")}
    out.setdefault("fps", 24); out.setdefault("aspect", "16:9")
    out["shots"] = shots
    return out, "\n".join(notes) + "\n", dict(ids=[list(x) for x in ids], roles=[s["role"] for s in slots], tried=tried, score=round(total, 2))


if __name__ == "__main__":
    if "--kinds" in sys.argv:
        for k, v in KINDS.items():
            print("%-10s %s —— %s" % (k, v[0], "、".join("%s %g" % (FEEL[a], b) for a, b in v[1].items())))
        sys.exit(0)
    try:
        proj, note, st = plan(json.load(open(sys.argv[1], encoding="utf-8")))
    except (PlanError, L.ShotError) as e:
        sys.exit("[错误] " + str(e))
    json.dump(proj, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(note)
