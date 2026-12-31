#!/usr/bin/env python3
"""镜头库 + 相机求解器（纯 Python）。

把“谁、多大、从哪拍、怎么动”换算成相机的位置、朝向、焦距。
  python3 shotlib.py --list          列出全部机位和运镜
  python3 shotlib.py --markdown      输出成表格（references/shots.md 就是它生成的）

世界坐标：Z 向上，单位米。角色 face=0 时面朝 -Y，90 时面朝 +X。
方位角 az：0 = 拍正面，+90 = 拍角色自己的左侧，180 = 拍背后。仰俯 el：正 = 相机在上往下拍。
"""
import copy
import math
import sys
sys.dont_write_bytecode = True

from figure import joints, HEAD_TOP

SENSOR_W = 36.0
MIN_LENS, FLOOR_Z = 14.0, 0.05

# 景别：画面高度 = 身高的几倍，以及取景中心的算法
SIZES = {
    "EYE": (0.085, "眼部特写", "只有眼睛"),
    "ECU": (0.15, "大特写", "半张脸，情绪顶点"),
    "CU": (0.25, "特写", "一张脸"),
    "BU": (0.43, "近景/胸像", "头到胸，对话主力"),
    "WS": (0.62, "中景/腰部", "头到腰，带手势"),
    "KS": (0.86, "中远景/膝部", "头到膝，带动作"),
    "FS": (1.22, "全景", "整个人"),
    "LS": (2.6, "远景", "人和环境"),
    "ELS": (6.0, "大远景", "环境压过人"),
}

SIDE_MIRROR = ("front34", "side", "back34")

# 机位。side 相关的机位不写左右时，由求解器自动选“不越轴”的一侧。
# 字段：zh 中文名, jp 日文/英文术语, use 什么时候用, 其余是相机参数
VIEWS = {
    # —— 环绕一圈 ——
    "front": dict(g="水平方向", zh="正面", jp="正面 / front", az=0, use="直面观众、宣言、坦白；太多会呆板"),
    "front34": dict(g="水平方向", zh="斜侧前 45°", jp="斜め前 / 3/4 front", az=42, use="最安全的默认机位，脸有立体感"),
    "side": dict(g="水平方向", zh="正侧面", jp="真横 / profile", az=90, use="犹豫、对峙、各走各路"),
    "back34": dict(g="水平方向", zh="斜后方", jp="斜め後ろ / 3/4 back", az=142, use="不让看清表情，留悬念"),
    "back": dict(g="水平方向", zh="背面", jp="背中 / back", az=180, use="离开、孤独、面对大场景"),
    # —— 高低 ——
    "eye": dict(g="垂直方向", zh="平视", jp="目高 / eye level", az=32, el=0, use="平等、客观"),
    "high": dict(g="垂直方向", zh="俯视", jp="フカン / high angle", az=32, el=30, lens=35, use="弱小、被动、被审视"),
    "high_steep": dict(g="垂直方向", zh="大俯视", jp="大フカン / steep high", az=25, el=56, lens=28, size="FS", use="无助、孤立、交代站位"),
    "top": dict(g="垂直方向", zh="正上方俯拍", jp="真俯瞰 / bird's eye", az=0, el=88, lens=35, size="FS", use="命运感、把人变成图案"),
    "low": dict(g="垂直方向", zh="仰视", jp="アオリ / low angle", az=30, el=-20, lens=28, size="WS", use="气势、决心、压迫"),
    "low_steep": dict(g="垂直方向", zh="大仰视", jp="大アオリ / steep low", az=24, el=-42, lens=18, size="KS", use="英雄登场、威压、天空做背景"),
    "worm": dict(g="垂直方向", zh="虫视（贴地仰拍）", jp="虫瞰 / worm's eye", az=14, el=-58, lens=14, size="FS", use="极端压迫、巨大感"),
    "ground": dict(g="垂直方向", zh="贴地平视", jp="ローポジ / ground level", az=30, cam_z=0.10, look_z=0.54, level=True, lens=22, size="FS", use="脚步、奔跑、街道纵深"),
    "under_floor": dict(g="垂直方向", zh="透明地板（从脚下往上）", jp="床下アオリ / glass floor", az=10, el=-78, lens=20, fh=0.62, size="FS", glass=True, use="现实里拍不到的角度，MV 炫技"),
    # —— 倾斜与镜头变形 ——
    "dutch": dict(g="倾斜与变形", zh="荷兰角（画面倾斜）", jp="斜め構図 / dutch angle", az=30, el=-8, roll=16, lens=28, size="BU", use="不安、失控、关系歪了"),
    "dutch_heavy": dict(g="倾斜与变形", zh="大荷兰角", jp="大斜め / heavy dutch", az=24, el=-24, roll=30, lens=20, size="KS", use="崩溃、战斗、LIVE 高潮"),
    "fisheye": dict(g="倾斜与变形", zh="鱼眼", jp="魚眼 / fisheye", az=8, el=20, lens=14, size="KS", look_z=0.80, fx=["fisheye"], use="精神扭曲、猫眼、搞怪"),
    "wide_perspective": dict(g="倾斜与变形", zh="广角夸张透视", jp="広角・オーバーパース / forced perspective", az=6, el=4, lens=15, size="KS", pose="reach", aim="hand", use="伸手、出拳、乐器冲向镜头"),
    "tele_flat": dict(g="倾斜与变形", zh="长焦压缩", jp="望遠 / telephoto compression", az=35, lens=135, size="BU", dof=True, use="心事、偷看感、背景虚化贴近"),
    "shaft": dict(g="倾斜与变形", zh="回头仰脸（シャフ度）", jp="シャフ度 / Shaft head tilt", az=112, el=-4, lens=70, size="CU", pose="head_tilt", use="挑衅、神秘、台词有刺"),
    # —— 关系 ——
    "ots": dict(g="人物关系", zh="过肩", jp="肩ナメ / over the shoulder", mode="ots", size="BU", use="对话主力，交代两人位置"),
    "two_shot": dict(g="人物关系", zh="双人侧面对峙", jp="2ショット / two shot", mode="group", az=0, lens=50, size="WS", use="距离就是关系"),
    "group": dict(g="人物关系", zh="群像", jp="集合 / group shot", mode="group", az=0, el=6, lens=35, size="FS", use="全员同框，交代站位"),
    "foreground_blur": dict(g="人物关系", zh="前景虚化人物", jp="ナメ / dirty foreground", mode="ots", size="WS", behind=0.95, dof=True, lateral=0.44, use="被隔开、旁听、偷看"),
    # —— 谁在看 ——
    "pov": dict(g="谁在看", zh="第一人称主观", jp="主観 / POV", mode="pov", lens=28, use="让观众变成角色本人"),
    "pov_down": dict(g="谁在看", zh="低头看自己", jp="うつむき主観 / looking down POV", mode="pov_down", lens=18, pose="look_hands", use="不敢看人、内向、自责"),
    "surveillance": dict(g="谁在看", zh="定点监控", jp="定点・隠しカメラ / fixed hidden camera", mode="fixed", lens=16, fx=["cctv"], use="偷窥一样的客观；整场不换机位更难受"),
    "door_frame": dict(g="谁在看", zh="框中框（门缝/窗框）", jp="フレーム内フレーム / frame in frame", az=20, lens=40, size="FS", fg="frame", use="困住、旁观、秘密"),
    "bars": dict(g="谁在看", zh="栏杆/障碍物遮挡", jp="遮蔽物ナメ / shooting through", az=20, el=2, lens=60, size="WS", fg="bars", dof=True, use="隔阂、牢笼、实相寺式构图"),
    # —— 局部 ——
    "eyes": dict(g="身体局部", zh="眼睛大特写", jp="目アップ / eyes", az=6, lens=85, size="EYE", use="动摇、下决心的瞬间"),
    "hands": dict(g="身体局部", zh="手部特写", jp="手元 / hands", az=24, el=12, lens=70, part="hands", fh=0.19, pose="hands_chest", dof=True, use="嘴上不说，手在说"),
    "feet": dict(g="身体局部", zh="脚部特写", jp="足元 / feet", az=36, lens=50, part="feet", fh=0.28, cam_z=0.14, use="停步、犹豫、两人的距离"),
    "mouth": dict(g="身体局部", zh="嘴部特写", jp="口元 / mouth", az=28, lens=85, part="mouth", fh=0.075, use="关键台词、谎话、喘息"),
    "instrument": dict(g="身体局部", zh="乐器/手指特写", jp="楽器寄り / instrument insert", az=38, el=14, lens=40, part="handL", fh=0.34, roll=-10, pose="guitar", use="LIVE 卡点插入镜头"),
    # —— 构图 ——
    "negative_space": dict(g="构图与光", zh="大留白", jp="余白 / negative space", az=60, lens=35, size="LS", frame=(0.16, 0.42), use="孤独、话没说完"),
    "back_to_edge": dict(g="构图与光", zh="视线贴边（反常规留白）", jp="逆余白 / short-siding", az=62, lens=70, size="BU", frame=(0.80, 0.5), shortside=True, use="没有退路、钻牛角尖"),
    "symmetry": dict(g="构图与光", zh="中心对称", jp="シンメトリー / symmetry", az=0, el=0, lens=24, size="LS", use="仪式感、压抑、神圣"),
    "silhouette": dict(g="构图与光", zh="逆光剪影", jp="逆光シルエット / silhouette", az=160, el=-10, lens=35, size="FS", light="silhouette", fx=["flare"], use="看不见脸的决意、落幕"),
    "mirror": dict(g="构图与光", zh="镜中人", jp="鏡 / mirror", az=150, el=3, lens=50, size="WS", fg="mirror", use="两个自己；第一人称段落里露脸"),
    "sky": dict(g="构图与光", zh="空镜（天空/电线杆）", jp="空舞台・BGオンリー / pillow shot", mode="empty", lens=24, use="换气、时间流逝、话题转折"),
    # —— 舞台 ——
    "audience": dict(g="舞台 LIVE", zh="观众席仰拍", jp="客席見上げ / from the crowd", mode="group", az=0, el=-9, lens=24, size="FS", use="观众的位置，热量感"),
    "stage_back": dict(g="舞台 LIVE", zh="舞台背后看观众", jp="ステージ奥から / from upstage", mode="group", az=180, el=8, lens=24, size="FS", use="乐手的位置，面对灯海"),
    "crane_top": dict(g="舞台 LIVE", zh="摇臂大俯冲", jp="クレーン / crane shot", mode="group", az=28, el=34, lens=24, size="FS", move="CRANE_DOWN", use="副歌进入、开场"),
}

# 运镜：declared = 分镜里写的构图落在开头还是结尾
MOVES = {
    "FIX": dict(zh="固定", jp="FIX", use="默认。静才显得动"),
    "TU": dict(zh="推近", jp="T.U / dolly in", amt=0.35, use="走进内心、压力上升"),
    "TB": dict(zh="拉远", jp="T.B / dolly out", amt=0.6, use="抽离、孤立、揭示环境"),
    "ZOOM_IN": dict(zh="变焦推近", jp="ズーム / zoom in", amt=0.4, use="偷窥感、纪录片感（透视不变）"),
    "CRASH": dict(zh="急推", jp="クイックT.U / crash zoom", amt=0.6, use="震惊、搞笑、发现"),
    "PAN": dict(zh="横摇", jp="PAN", amt=28, use="介绍环境、从 A 看到 B"),
    "WHIP": dict(zh="甩镜", jp="クイックPAN / whip pan", amt=75, use="快速切换注意力、遮剪辑点"),
    "TILT_UP": dict(zh="上摇", jp="縦PAN / PAN UP", amt=26, use="从脚看到脸、登场"),
    "TILT_DOWN": dict(zh="下摇", jp="PAN DOWN", amt=26, use="泄气、发现脚边的东西"),
    "TRIPLE": dict(zh="三连摇", jp="三回PAN（出崎統）", amt=12, use="决定性瞬间重复三次，每次更近"),
    "TRACK": dict(zh="平移", jp="横移動・トラック / truck", amt=0.9, use="视差、经过、擦肩"),
    "FOLLOW": dict(zh="跟拍", jp="フォロー / 付けPAN", use="跟着走路或奔跑的人（要配合 walk）"),
    "CRANE_UP": dict(zh="升", jp="クレーンUP / crane up", amt=1.6, use="收尾、放飞、看到全貌"),
    "CRANE_DOWN": dict(zh="降", jp="クレーンDOWN / crane down", amt=1.8, use="开场、从世界落到人"),
    "ORBIT": dict(zh="环绕", jp="回り込み / orbit", amt=70, use="3D 最大的优势；情绪爆发、LIVE 主唱"),
    "DOLLY_ZOOM": dict(zh="滑动变焦", jp="ドリーズーム / dolly zoom", amt=0.55, use="背景变形而人不变：眩晕、真相砸下来"),
    "ROLL": dict(zh="旋转倾斜", jp="ロール / camera roll", amt=24, use="世界在歪掉"),
    "HANDHELD": dict(zh="手持", jp="手ブレ / handheld", amt=1.0, use="吵架、慌乱、纪录片"),
    "SHAKE": dict(zh="画面震动", jp="画面動 / screen shake", amt=1.0, use="撞击、鼓点、大喊"),
    "RACK": dict(zh="移焦", jp="ピン送り / rack focus", use="注意力从前面的人移到后面的人"),
}

FX = {
    "fisheye": "鱼眼变形", "cctv": "监控画面", "flare": "入射光/光斑", "letterbox": "电影黑边",
    "speedlines": "集中线", "impact": "黑白冲击帧", "harmony": "止め絵（定格手绘感）", "vignette": "暗角",
    "memory": "回忆色（泛白褪色）", "split": "由 split 字段自动触发的分屏",
}

TRANSITIONS = {
    "CUT": "直接切", "OL": "叠化", "FI": "淡入", "FO": "淡出", "WO": "白场淡出", "MATCH": "动作/形状匹配剪辑",
    "WIPE": "划像（可用前景人物遮过）", "J": "下一场声音先进来", "L": "上一场声音拖过来", "SMASH": "强反差硬切",
}

DEFAULTS = dict(size="BU", el=0.0, roll=0.0, lens=50.0, move="FIX", mode="single")


# ---------- 向量 ----------
def add(a, b, k=1.0): return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def length(a): return math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
def norm(a):
    n = length(a) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def lerp(a, b, t): return a + (b - a) * t
def rotz(v, deg):
    a = math.radians(deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a), v[2])


# ---------- 工程数据 ----------
class ShotError(ValueError):
    pass


def parse_frames(d, fps=24):
    """'3+12' = 3 秒 12 帧；数字 = 秒。"""
    if isinstance(d, str) and "+" in d:
        s, f = d.split("+")
        n = int(s or 0) * fps + int(f or 0)
    else:
        n = round(float(d) * fps)
    if n < 1:
        raise ShotError("时长必须大于 0：%r" % (d,))
    return n


def fmt_frames(n, fps=24):
    return "%d+%02d" % (n // fps, n % fps)


def char_state(project, shot, cid):
    """某个镜头里某个角色的状态（全局设定 + 本镜头覆盖）。"""
    base = next((c for c in project["characters"] if c["id"] == cid), None)
    if base is None:
        raise ShotError("镜头 %s 提到了不存在的角色 %r" % (shot.get("cut"), cid))
    c = dict(pos=[0, 0], face=0, pose="stand", height=1.58, expr="neutral", walk=[0, 0])
    c.update(base)
    c.update((shot.get("chars") or {}).get(cid) or {})
    return c


def present_ids(project, shot):
    ids = shot.get("cast")
    return list(ids) if ids is not None else [c["id"] for c in project["characters"]]


def face_deg(project, shot, c):
    """face 可以是角度，也可以是另一个角色的 id（面向他）。"""
    if isinstance(c["face"], str):
        o = char_state(project, shot, c["face"])
        dx, dy = o["pos"][0] - c["pos"][0], o["pos"][1] - c["pos"][1]
        return math.degrees(math.atan2(dx, -dy))
    return float(c["face"])


def world_joints(project, shot, cid):
    c = char_state(project, shot, cid)
    f, h = face_deg(project, shot, c), c["height"]
    base = (c["pos"][0], c["pos"][1], c.get("z", 0.0))
    out = {}
    for k, v in joints(c["pose"]).items():
        if k in ("lean", "head_rot"):
            continue
        out[k] = rotz(v, f) if k == "look" else add(base, rotz(v, f), h)
    out["fwd"] = (math.sin(math.radians(f)), -math.cos(math.radians(f)), 0.0)
    out["base"], out["h"] = base, h
    return out


def expand(shot):
    """把机位预设展开，镜头里明写的字段优先。"""
    name = shot.get("view", "front34")
    flip = 0
    if name not in VIEWS:
        for suf, s in (("_left", 1), ("_right", -1)):
            if name.endswith(suf) and name[: -len(suf)] in VIEWS:
                name, flip = name[: -len(suf)], s
                break
        else:
            raise ShotError("镜头 %s：没有机位 %r。用 shotlib.py --list 看全部名字" % (shot.get("cut"), name))
    s = dict(DEFAULTS)
    s.update(copy.deepcopy({k: v for k, v in VIEWS[name].items() if k not in ("g", "zh", "jp", "use", "pose")}))
    s.update(shot)
    s["view"], s["flip"] = name, flip or {"left": 1, "right": -1}.get(shot.get("side"), 0)
    s["fx"] = list(VIEWS[name].get("fx", [])) + [f for f in shot.get("fx", []) if f not in VIEWS[name].get("fx", [])]
    if s["size"] not in SIZES:
        raise ShotError("镜头 %s：没有景别 %r。可用：%s" % (shot.get("cut"), s["size"], "、".join(SIZES)))
    if s["move"] not in MOVES:
        raise ShotError("镜头 %s：没有运镜 %r。可用：%s" % (shot.get("cut"), s["move"], "、".join(MOVES)))
    for f in s["fx"]:
        if f not in FX:
            raise ShotError("镜头 %s：没有特效 %r。可用：%s" % (shot.get("cut"), f, "、".join(FX)))
    return s


def aspect_of(project):
    a, b = str(project.get("aspect", "16:9")).split(":")
    return float(a) / float(b)


def dist_for(fh, lens, asp):
    return fh * lens / (SENSOR_W / asp)


def lens_for(fh, dist, asp):
    return dist * (SENSOR_W / asp) / fh


def axis_side(a, b, cam):
    """相机在 A→B 连线的哪一侧（+1 / -1 / 0=几乎在线上）。"""
    v = (b[0] - a[0]) * (cam[1] - a[1]) - (b[1] - a[1]) * (cam[0] - a[0])
    d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return 0 if abs(v) / d < 0.15 else (1 if v > 0 else -1)


def pair_of(project, shot, s):
    """这个镜头涉及的两个人（用来判断轴线）。"""
    t = s.get("target")
    ids = present_ids(project, shot)
    if isinstance(t, list):
        return (t[0], t[-1]) if len(t) > 1 else None
    other = s.get("over") or s.get("eye")
    if not other:
        face = char_state(project, shot, t)["face"] if t else None
        other = face if isinstance(face, str) else None
    if not other and len(ids) == 2:
        other = next((i for i in ids if i != t), None)
    return (t, other) if other and other != t else None


def canonical(project, a, b):
    order = [c["id"] for c in project["characters"]]
    return (a, b) if order.index(a) < order.index(b) else (b, a)


def solve(project, shot):
    """求解关键构图，并把挡在镜头和主角之间的其他人请出画面（真人剧组也这么干）。"""
    key = _solve(project, shot)
    s = key["s"]
    if s["mode"] == "single" and not s.get("keep_all"):
        d, look = key["dir"], key["look"]
        reach = length(sub(look, key["pos"]))
        for i in present_ids(project, shot):
            if i == s["target"] or i in (s.get("over"), s.get("rack_from")):
                continue
            j = world_joints(project, shot, i)
            for part in ("head", "chest", "hip"):
                v = sub(j[part], key["pos"])
                z = dot(v, d)
                off = length(sub(v, tuple(x * z for x in d)))
                if -0.35 < z < reach - 0.25 and off < 0.24 + max(z, 0) * 0.12:
                    key["hide"].append(i)
                    key["notes"].append("%s 挡住镜头，这一镜里已隐藏（想保留就写 keep_all: true）" % i)
                    break
    return key


def _solve(project, shot):
    """返回关键构图：dict(pos, dir, lens, shift, focus, fh, notes, ...)"""
    s = expand(shot)
    asp, notes = aspect_of(project), []
    ids = present_ids(project, shot)
    if "target" not in s and s["mode"] != "empty":
        s["target"] = ids if s["mode"] == "group" else ids[0]
    if s["mode"] == "group" and not isinstance(s["target"], list):
        s["target"] = ids
    if s["mode"] != "group" and isinstance(s.get("target"), list):
        s["target"] = s["target"][0]
    lens, roll = float(s["lens"]), float(s["roll"])
    want_side = project.get("axis_side", -1)      # A 在左、B 在右
    hide = []

    if s["mode"] == "empty":
        pos = tuple(s.get("cam", (0.0, -3.0, 0.7)))
        look = tuple(s.get("look", (1.5, 6.0, 4.6)))
        d = norm(sub(look, pos))
        return _pack(s, pos, d, lens, roll, 8.0, 3.0, look, notes, hide)

    if s["mode"] == "fixed":
        pos = tuple(s.get("cam") or project.get("fixed_cam", (2.6, -2.4, 2.35)))
        look = s.get("look")
        if look is None:
            js = [world_joints(project, shot, i) for i in ids]
            look = tuple(sum(j["chest"][k] for j in js) / len(js) for k in range(3))
        return _pack(s, pos, norm(sub(look, pos)), lens, roll, length(sub(look, pos)), 2.0, look, notes, hide)

    if s["mode"] == "group":
        js = [world_joints(project, shot, i) for i in s["target"]]
        c = tuple(sum(j["base"][k] for j in js) / len(js) for k in range(2))
        h = max(j["h"] for j in js)
        top = max(j["head"][2] + HEAD_TOP * j["h"] for j in js)
        if len(js) == 2:                           # 双人：垂直于连线拍
            ca, cb = canonical(project, s["target"][0], s["target"][1])
            a, b = world_joints(project, shot, ca)["base"], world_joints(project, shot, cb)["base"]
            line = norm((b[0] - a[0], b[1] - a[1], 0))
            facing = rotz(line, 90 * want_side * (s["flip"] or 1))
        else:                                      # 多人：从大家的平均朝向那一面拍
            facing = norm((sum(j["fwd"][0] for j in js), sum(j["fwd"][1] for j in js), 0))
        fwd = rotz(facing, s.get("az", 0) * (s["flip"] or 1))
        right = rotz(fwd, 90)
        spread = max(abs(dot(sub(j["base"], (c[0], c[1], 0)), right)) for j in js)
        depth = max(dot(sub(j["base"], (c[0], c[1], 0)), fwd) for j in js)
        fh = max(SIZES[s["size"]][0] * h, (2 * spread + 0.75) / asp)
        fh_body = SIZES[s["size"]][0] * h
        cz = top + 0.08 * fh_body - fh_body / 2 if s["size"] not in ("FS", "LS", "ELS") else top / 2 + 0.05
        look = (c[0], c[1], cz)
        dist = dist_for(fh, lens, asp) + max(0, depth)
        return _place(s, look, fwd, dist, fh, lens, roll, notes, hide, asp)

    tid = s["target"]
    T = world_joints(project, shot, tid)
    h = T["h"]

    if s["mode"] == "ots":
        oid = s.get("over") or next((i for i in ids if i != tid), None)
        if oid is None:
            raise ShotError("镜头 %s：过肩镜头需要两个人（用 over 指定从谁的肩后拍）" % s.get("cut"))
        s["over"] = oid
        O = world_joints(project, shot, oid)
        ab = norm((T["head"][0] - O["head"][0], T["head"][1] - O["head"][1], 0))
        ca, cb = canonical(project, tid, oid)
        a, b = world_joints(project, shot, ca)["base"], world_joints(project, shot, cb)["base"]
        side = want_side * (s["flip"] or 1)
        n = rotz(norm((b[0] - a[0], b[1] - a[1], 0)), 90 * side)      # 指向轴线这一侧
        pos = add(add(O["head"], ab, -s.get("behind", 0.78)), n, s.get("lateral", 0.40))
        pos = (pos[0], pos[1], max(0.3, O["head"][2] + 0.03 + s["el"] / 100.0))
        fh = SIZES[s["size"]][0] * h
        look = (T["head"][0], T["head"][1], T["head"][2] + HEAD_TOP * h + 0.08 * fh - fh / 2)
        dist = length(sub(look, pos))
        lens = lens_for(fh, dist, asp)
        if lens > 110 or lens < 18:
            notes.append("过肩焦距算出来是 %dmm，已夹到 18–110；两人距离可能太%s" % (lens, "远" if lens > 110 else "近"))
            lens = min(110, max(18, lens))
        # 把前景肩膀留在画面一侧，主角略偏另一侧
        s.setdefault("frame", (0.60 if _screen_side(pos, look, O["head"]) < 0 else 0.40, 0.5))
        return _pack(s, pos, norm(sub(look, pos)), lens, roll, dist, fh, look, notes, hide, asp)

    if s["mode"] in ("pov", "pov_down"):
        eid = s.get("eye")
        if s["mode"] == "pov_down":
            eid = eid or tid
            E = world_joints(project, shot, eid)
            pos = add(E["head"], E["fwd"], 0.10)
            look = add(add(E["base"], E["fwd"], 0.46), (0, 0, 0.45 * E["h"]))
            fh = 1.4
        else:
            eid = eid or next((i for i in ids if i != tid), None)
            if eid is None:
                raise ShotError("镜头 %s：主观镜头要用 eye 指定“谁的眼睛”，target 指定“看谁”" % s.get("cut"))
            pos = world_joints(project, shot, eid)["eye"]
            fh = SIZES[s["size"]][0] * h
            look = (T["head"][0], T["head"][1], T["head"][2] + HEAD_TOP * h + 0.08 * fh - fh / 2)
            if "lens" not in shot:                 # 没指定焦距就按景别算，但别离人眼太远
                lens = min(70, max(20, lens_for(fh, length(sub(look, pos)), asp)))
        hide = [eid + ":head"] if s["mode"] == "pov_down" else [eid]
        s["eye"] = eid
        dist = length(sub(look, pos))
        return _pack(s, pos, norm(sub(look, pos)), lens, roll, dist, fh, look, notes, hide, asp)

    # ---- 单人 ----
    part = s.get("part")
    fh = (s["fh"] if "fh" in s else SIZES[s["size"]][0]) * h
    top = T["head"][2] + HEAD_TOP * h
    if part:
        p = {"hands": tuple((T["handL"][k] + T["handR"][k]) / 2 for k in range(3)),
             "feet": tuple((T["ankleL"][k] + T["ankleR"][k]) / 2 for k in range(3)),
             "mouth": add(add(T["head"], T["look"], 0.05 * h), (0, 0, -0.052 * h)),
             "handL": T["handL"], "handR": T["handR"]}.get(part)
        if p is None:
            raise ShotError("镜头 %s：part 只能是 hands/feet/mouth/handL/handR" % s.get("cut"))
        if part == "hands" and length(sub(T["handL"], T["handR"])) > 0.45 * h:
            p = T["handR"]
        look = p
    elif s["size"] in ("EYE", "ECU"):
        look = add(T["head"], (0, 0, -0.006 * h))
    elif s["size"] == "CU":
        look = add(T["head"], (0, 0, -0.004 * h))
    elif s["size"] in ("BU", "WS", "KS"):
        body = T["chest"]
        k = {"BU": 0.0, "WS": 0.4, "KS": 0.6}[s["size"]]
        look = (lerp(T["head"][0], body[0], k), lerp(T["head"][1], body[1], k), max(top + 0.08 * fh - fh / 2, T["base"][2] + 0.1))
    else:
        look = ((T["head"][0] + T["hip"][0]) / 2, (T["head"][1] + T["hip"][1]) / 2,
                (T["base"][2] + top) / 2 + (0.12 * fh if s["size"] in ("LS", "ELS") else 0))
    if s.get("aim") == "hand":                     # 伸手冲镜头：相机贴在手前面，手大脸小
        hand = T["handR"]
        out = norm(sub(hand, T["shoulderR"]))
        pos = add(add(hand, out, s.get("gap", 0.17)), (0, 0, 0.05))
        look = tuple(lerp(T["head"][k], hand[k], 0.30) for k in range(3))
        return _pack(s, pos, norm(sub(look, pos)), lens, roll, length(sub(T["head"], pos)), fh, look, notes, hide, asp)
    if "look_z" in s:
        look = (look[0], look[1], T["base"][2] + s["look_z"] * h)

    az = float(s.get("az", 42))
    facedir = T["look"] if s["size"] in ("EYE", "ECU", "CU") and s["view"] != "shaft" else T["fwd"]
    fwd = norm((facedir[0], facedir[1], 0))
    sign = s["flip"]
    if not sign:
        sign = _auto_side(project, shot, s, tid, T, fwd, az, want_side)
    fwd = rotz(fwd, az * sign)
    s["_sign"] = sign
    if "frame" in s and s["view"] in ("negative_space", "back_to_edge", "side"):
        s["frame"] = _look_room(s, T, fwd)
    dist = dist_for(fh, lens, asp)
    if "cam_z" in s:
        cz = T["base"][2] + s["cam_z"]
        dz = cz - look[2]
        r = math.sqrt(max(dist ** 2 - dz ** 2, 0.09))
        pos = (look[0] + fwd[0] * r, look[1] + fwd[1] * r, cz)
        if s.get("level"):                         # 相机保持水平，用移轴把人抬进画面，竖线不歪
            w = r * SENSOR_W / lens
            k = _pack(s, pos, (-fwd[0], -fwd[1], 0.0), lens, roll, r, fh, look, notes, hide, asp)
            k["shift"] = (k["shift"][0], k["shift"][1] + (look[2] - cz) / w)
            return k
        if part == "feet":
            look = (look[0], look[1], look[2] + 0.06)
        return _pack(s, pos, norm(sub(look, pos)), lens, roll, length(sub(look, pos)), fh, look, notes, hide, asp)
    return _place(s, look, fwd, dist, fh, lens, roll, notes, hide, asp)


def _screen_side(pos, look, p):
    """p 在画面左(-)还是右(+)。"""
    d = sub(look, pos)
    v = sub(p, pos)
    return 1 if (d[0] * v[1] - d[1] * v[0]) < 0 else -1


def _look_room(s, T, camdir):
    """按角色视线方向决定人放左边还是右边：正常留白给视线前方，short-siding 相反。"""
    fx, fy = s["frame"]
    right = rotz(camdir, 90)                      # 画面右方向
    looks_right = dot(T["look"], right) > 0
    edge = min(fx, 1 - fx)
    x = edge if looks_right else 1 - edge
    return (1 - x if s.get("shortside") else x, fy)


def _auto_side(project, shot, s, tid, T, fwd, az, want):
    """自动选左右：有对手时站在轴线同一侧；没有就用左侧。"""
    if az % 180 == 0:
        return 1
    pr = pair_of(project, shot, s)
    if not pr:
        return 1
    ca, cb = canonical(project, *pr)
    a, b = world_joints(project, shot, ca)["base"], world_joints(project, shot, cb)["base"]
    if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.05:
        return 1
    for sign in (1, -1):
        if axis_side(a, b, add(T["base"], rotz(fwd, az * sign), 2.0)) == want:
            return sign
    return 1


def _place(s, look, fwd, dist, fh, lens, roll, notes, hide, asp):
    """按仰俯角放相机；仰拍会钻到地下时，先换更广的镜头，再减小仰角。"""
    el = math.radians(s["el"])
    if s["el"] < 0 and not s.get("glass"):
        room = look[2] - FLOOR_Z
        if room > 0 and dist * math.sin(-el) > room:
            new = lens_for(fh, room / math.sin(-el), asp)
            if new < MIN_LENS:
                new = MIN_LENS
                el = -math.asin(min(1.0, room / dist_for(fh, new, asp)))
                notes.append("相机会钻到地下：焦距改 %dmm，仰角改 %d°（想要更狠用 under_floor）" % (new, -math.degrees(el)))
            else:
                notes.append("相机会钻到地下：焦距从 %dmm 自动改成 %dmm" % (lens, new))
            lens, dist = new, dist_for(fh, new, asp)
    dist = max(dist, 0.22)
    pos = add(look, (fwd[0] * math.cos(el), fwd[1] * math.cos(el), math.sin(el)), dist)
    s["_glass"] = bool(s.get("glass"))
    return _pack(s, pos, norm(sub(look, pos)), lens, roll, dist, fh, look, notes, hide, asp, hint=(-fwd[0], -fwd[1], 0))


def _pack(s, pos, d, lens, roll, focus, fh, look, notes, hide, asp=16 / 9, hint=None):
    fx, fy = s.get("frame", (0.5, 0.5))          # 目标在画面里的位置，左下角为原点
    return dict(s=s, pos=pos, dir=d, hint=hint or norm((d[0], d[1], 1e-6)), lens=lens, roll=roll,
                shift=(0.5 - fx, (0.5 - fy) / asp), focus=focus, fh=fh, look=look, notes=notes, hide=hide)


def ease(t):
    return t * t * (3 - 2 * t)


def _wob(t, seed):
    return (math.sin(t * 5.1 + seed) * 0.5 + math.sin(t * 11.7 + seed * 2.3) * 0.3 + math.sin(t * 23.0 + seed * 4.1) * 0.12)


def camera_at(project, shot, key, t, frames, fps=24):
    """t∈[0,1] 时刻的相机状态。运镜都落到（或从）分镜写的那个构图。"""
    s, mv = key["s"], key["s"]["move"]
    c = dict(pos=key["pos"], dir=key["dir"], hint=key["hint"], lens=key["lens"], roll=key["roll"], shift=key["shift"], focus=key["focus"])
    amt = s.get("amount", MOVES[mv].get("amt", 0))
    e, sec = ease(t), t * frames / fps
    if mv == "FIX":
        return c
    if mv in ("TU", "TB"):
        k = 1 + amt * ((1 - e) if mv == "TU" else e)
        c["pos"] = add(key["look"], sub(key["pos"], key["look"]), k)
        c["focus"] = key["focus"] * k
    elif mv == "ZOOM_IN":
        c["lens"] = key["lens"] / (1 + amt * (1 - e))
    elif mv == "CRASH":
        hold = min(0.5, 8 / frames)                # 停一下，8 帧内冲进去，再停住
        k = min(1, max(0, (t - 0.3) / hold))
        c["lens"] = key["lens"] / (1 + 1.6 * amt * (1 - ease(k)))
    elif mv in ("PAN", "WHIP"):
        if mv == "WHIP":
            span = min(1.0, 9 / frames)
            e = 1 - (1 - min(1, t / span)) ** 3
        sg = -1 if s.get("from", "left") == "left" else 1
        c["dir"] = rotz(key["dir"], -sg * amt * (1 - e))
        c["hint"] = rotz(key["hint"], -sg * amt * (1 - e))
    elif mv in ("TILT_UP", "TILT_DOWN"):
        c["dir"] = _tilt(key["dir"], (-1 if mv == "TILT_UP" else 1) * amt * (1 - e))
    elif mv == "TRIPLE":
        n = min(2, int(t * 3))
        u = ease(min(1, (t * 3 - n) * 1.25))
        c["dir"], c["hint"] = rotz(key["dir"], amt * (1 - u)), rotz(key["hint"], amt * (1 - u))
        c["lens"] = key["lens"] * (0.68, 0.84, 1.0)[n]
    elif mv == "TRACK":
        right = norm(cross(key["dir"], (0, 0, 1)))
        c["pos"] = add(key["pos"], right, (-1 if s.get("from", "left") == "left" else 1) * amt * (1 - e))
    elif mv == "FOLLOW":
        w = char_state(project, shot, s["target"] if isinstance(s.get("target"), str) else present_ids(project, shot)[0])["walk"]
        c["pos"] = add(key["pos"], (w[0], w[1], 0), t)
    elif mv in ("CRANE_UP", "CRANE_DOWN"):
        k = (e if mv == "CRANE_UP" else 1 - e) * amt
        c["pos"] = add(key["pos"], (0, 0, 1), k)
        c["dir"] = norm(sub(key["look"], c["pos"]))
        c["focus"] = length(sub(key["look"], c["pos"]))
    elif mv == "ORBIT":
        sg = -1 if s.get("from", "left") == "left" else 1
        a = sg * amt * (1 - e)
        c["pos"] = add(key["look"], rotz(sub(key["pos"], key["look"]), a))
        c["dir"], c["hint"] = rotz(key["dir"], a), rotz(key["hint"], a)
    elif mv == "DOLLY_ZOOM":
        k = 1 + amt * 2.2 * (1 - e)                # 从远+长焦 → 近+广角，人大小不变
        c["pos"] = add(key["look"], sub(key["pos"], key["look"]), k)
        c["lens"], c["focus"] = key["lens"] * k, key["focus"] * k
    elif mv == "ROLL":
        c["roll"] = key["roll"] + amt * e
    elif mv in ("HANDHELD", "SHAKE"):
        if mv == "SHAKE":
            q, k = math.exp(-sec * 3.0) * amt, 9.0
        else:
            q, k = 0.55 * amt, 1.0
        c["dir"] = _tilt(rotz(key["dir"], q * 1.1 * _wob(sec * k, 1.3)), q * 0.9 * _wob(sec * k, 4.2))
        c["roll"] = key["roll"] + q * 0.8 * _wob(sec * k, 7.7)
        c["pos"] = add(key["pos"], (_wob(sec * k, 2.2), _wob(sec * k, 5.9), _wob(sec * k, 9.1)), 0.008 * q)
    elif mv == "RACK":
        near = s.get("over") or s.get("rack_from")
        if near:
            n = length(sub(world_joints(project, shot, near)["head"], key["pos"]))
            c["focus"] = lerp(n, key["focus"], ease(min(1, max(0, (t - 0.25) / 0.4))))
    return c


def _tilt(d, deg):
    """绕相机左右轴转：正 = 抬头。"""
    a = math.radians(deg)
    right = norm(cross(d, (0, 0, 1)))
    up = cross(right, d)
    return norm(add(tuple(x * math.cos(a) for x in d), up, math.sin(a)))


def project_point(cam, p, asp):
    """世界坐标 → 画面坐标（0–1，左下原点）和深度。depth<=0 表示在相机背后。"""
    d = cam["dir"]
    base = cam["hint"] if abs(d[2]) > 0.98 else (0, 0, 1)
    if abs(d[2]) > 0.98:
        up = cam["hint"] if d[2] < 0 else tuple(-x for x in cam["hint"])
        right = norm(cross(d, up))
    else:
        right = norm(cross(d, base))
    up = cross(right, d)
    r = math.radians(cam["roll"])
    right, up = add(tuple(x * math.cos(r) for x in right), up, math.sin(r)), add(tuple(x * math.cos(r) for x in up), right, -math.sin(r))
    v = sub(p, cam["pos"])
    z = dot(v, d)
    if z <= 1e-4:
        return 0.5, 0.5, z
    w = SENSOR_W / cam["lens"]
    return (dot(v, right) / z / w + 0.5 - cam["shift"][0], dot(v, up) / z / (w / asp) + 0.5 - cam["shift"][1] * asp, z)


# 机位自带的示范姿势（只在图鉴和未指定姿势时用）
VIEW_POSE = {k: v["pose"] for k, v in VIEWS.items() if v.get("pose")}


def prepare(project):
    """补默认值：镜号、机位自带的示范姿势（用户没写姿势时才用）。所有脚本都先调它。"""
    for k in ("characters", "shots"):
        if not project.get(k):
            raise ShotError("分镜文件里缺少 %s" % k)
    for i, sh in enumerate(project["shots"]):
        sh.setdefault("cut", i + 1)
        try:
            s = expand(sh)
        except ShotError:                              # 留给体检一次性报全
            continue
        pose = VIEW_POSE.get(s["view"])
        if not pose:
            continue
        tid = sh.get("eye") if s["mode"] == "pov_down" and sh.get("eye") else sh.get("target", present_ids(project, sh)[0])
        tid = tid[0] if isinstance(tid, list) else tid
        ch = sh.setdefault("chars", {}).setdefault(tid, {})
        base = next((c for c in project["characters"] if c["id"] == tid), {})
        if "pose" not in ch and base.get("pose", "stand") == "stand":
            ch["pose"] = pose
    return project


def _list(md=False):
    if not md:
        for k, v in VIEWS.items():
            print("%-18s %s（%s）—— %s" % (k, v["zh"], v["jp"], v["use"]))
        print()
        for k, v in MOVES.items():
            print("%-12s %s（%s）—— %s" % (k, v["zh"], v["jp"], v["use"]))
        return
    g = None
    for k, v in VIEWS.items():
        if v["g"] != g:
            g = v["g"]
            print("\n### %s\n\n| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |\n|---|---|---|---|---|" % g)
        print("| `%s` | %s | %s | %smm / %s | %s |" % (k, v["zh"], v["jp"], v.get("lens", "50"), v.get("size", v.get("part", "BU")), v["use"]))
    print("\n## 运镜 `move`\n\n| move | 中文 | 行业叫法 | 默认幅度 | 什么时候用 |\n|---|---|---|---|---|")
    for k, v in MOVES.items():
        print("| `%s` | %s | %s | %s | %s |" % (k, v["zh"], v["jp"], v.get("amt", "—"), v["use"]))
    print("\n## 景别 `size`\n\n| size | 中文 | 画面高 ÷ 身高 | 说明 |\n|---|---|---|---|")
    for k, v in SIZES.items():
        print("| `%s` | %s | %s | %s |" % (k, v[1], v[0], v[2]))
    print("\n## 特效 `fx`\n\n" + "、".join("`%s` %s" % (k, v) for k, v in FX.items() if k != "split"))
    print("\n## 转场 `transition`\n\n" + "、".join("`%s` %s" % (k, v) for k, v in TRANSITIONS.items()))


if __name__ == "__main__":
    _list("--markdown" in sys.argv)
