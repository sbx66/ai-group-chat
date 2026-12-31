#!/usr/bin/env python3
"""渲染前的分镜体检：越轴、跳切、出画、遮挡、节奏。用法：check_shots.py shots.json
[错误] 必须改；[提醒] 是导演判断题，故意的就在镜头里写 "ok": "理由"。"""
import json
import math
import sys
sys.dont_write_bytecode = True

import shotlib as L


def check(project):
    try:
        L.prepare(project)
    except L.ShotError as e:
        return [str(e)], [], 0, project.get("fps", 24)
    errs, warns, fps, asp = [], [], project.get("fps", 24), L.aspect_of(project)
    prev, side0, total, seq, views = None, {}, 0, [], []
    order = list(L.SIZES)
    late = [c["id"] for c in project["characters"] if c.get("object") and "pos" not in c]
    if late:                                           # 位置要等 Blender 打开场景才知道，这里只查时长和名字
        for sh in project["shots"]:
            try:
                total += L.parse_frames(sh.get("dur", 3), fps); L.expand(sh)
            except (L.ShotError, ValueError) as e:
                errs.append("C%s %s" % (sh["cut"], e))
        return errs, ["%s 的位置要从 Blender 场景里读，越轴和出画检查跳过；想检查就给它写 pos/face/height" % "、".join(late)], total, fps
    for sh in project["shots"]:
        tag = "C%s" % sh["cut"]
        try:
            n = L.parse_frames(sh.get("dur", 3), fps)
            parts = [dict(sh, **p) for p in sh["split"]] if sh.get("split") else [sh]
            keys = [L.solve(project, p) for p in parts]
        except (L.ShotError, ValueError, KeyError) as e:
            errs.append("%s %s" % (tag, e)); prev = None
            continue
        total += n
        k, s = keys[0], keys[0]["s"]
        ok = bool(sh.get("ok"))
        views.append(s["view"]); seq.append(n / fps)
        for x in keys:
            warns += ["%s %s" % (tag, m) for m in x["notes"]]
        # 主角有没有真的在画面里（首、尾两帧）
        if s["mode"] not in ("empty", "pov_down", "fixed") and not s.get("part"):
            ids = s["target"] if isinstance(s["target"], list) else [s["target"]]
            for t in (0, 1):
                if s["move"] in ("PAN", "WHIP", "TILT_UP", "TILT_DOWN", "TRIPLE") and t == 0:
                    continue
                cam = L.camera_at(project, sh, k, t, n, fps)
                for i in ids:
                    p = L.world_joints(project, sh, i)["head"]
                    if t and s["move"] != "FIX":
                        w = L.char_state(project, sh, i)["walk"]
                        p = L.add(p, (w[0], w[1], 0))
                    x, y, z = L.project_point(cam, p, asp)
                    if z <= 0 or not (-0.02 < x < 1.02 and -0.02 < y < 1.06):
                        errs.append("%s %s的头在%s帧跑出画面（x=%.2f y=%.2f）" % (tag, i, "末" if t else "首", x, y))
        if s["move"] == "FOLLOW" and not any(any(L.char_state(project, sh, i)["walk"]) for i in L.present_ids(project, sh)):
            errs.append("%s 用了跟拍 FOLLOW，但没有人在走。给角色加 walk: [x, y]" % tag)
        # 轴线
        pr = L.pair_of(project, sh, s) if s["mode"] not in ("empty", "fixed", "pov", "pov_down") and not sh.get("split") else None
        if pr:
            a, b = L.canonical(project, *pr)
            sd = L.axis_side(L.world_joints(project, sh, a)["base"], L.world_joints(project, sh, b)["base"], k["pos"])
            if sd:
                old = side0.get((a, b))
                if old and old != sd and not ok:
                    warns.append("%s 越轴：%s 和 %s 的左右位置会突然对调。换另一侧，或先插一个正面/环绕镜头过渡" % (tag, a, b))
                side0[(a, b)] = sd
        else:
            if s["mode"] == "empty":
                side0.clear()                          # 空镜重置空间感
        # 同主体、同景别、角度差不到 30° = 跳切
        if prev and prev["s"].get("target") == s.get("target") and s["mode"] == prev["s"]["mode"] == "single" and not ok:
            ang = math.degrees(math.acos(max(-1, min(1, L.dot(k["dir"], prev["dir"])))))
            if ang < 30 and abs(order.index(s["size"]) - order.index(prev["s"]["size"])) < 2 and s.get("part") == prev["s"].get("part"):
                warns.append("%s 跟上一镜太像（角度差 %d°，景别几乎没变），会像卡了一下。角度差拉到 30° 以上，或景别跳两档" % (tag, ang))
        if n < fps * 0.5 and s["move"] not in ("FIX", "WHIP", "SHAKE", "CRASH"):
            warns.append("%s 只有 %d 帧，运镜看不清" % (tag, n))
        chars = len(str(sh.get("dialogue", "")).split("：", 1)[-1].replace(" ", ""))
        if chars and chars / 5.0 > n / fps + 0.3:
            warns.append("%s 台词 %d 字，%.1f 秒念不完（按每秒约 5 字估）" % (tag, chars, n / fps))
        prev = k
    m = len(project["shots"])
    if m >= 5 and not errs:
        dutch = sum(1 for v in views if v.startswith("dutch"))
        if dutch > max(2, m * 0.25):
            warns.append("倾斜镜头有 %d 个，太多就不显得“歪”了" % dutch)
        if max(views.count(v) for v in views) > m * 0.5:
            warns.append("一半以上是同一个机位（%s），除非是故意的定点拍摄" % max(set(views), key=views.count))
        mv = sum(1 for x in project["shots"] if L.expand(x)["move"] != "FIX")
        if mv > m * 0.7:
            warns.append("%d/%d 个镜头都在动，没有静就显不出动" % (mv, m))
        if len(seq) > 5 and max(seq) - min(seq) < 0.8:
            warns.append("每个镜头都差不多长，节奏会平。让重点镜头停久一点、铺垫镜头更短")
    return errs, warns, total, fps


if __name__ == "__main__":
    e, w, t, fps = check(json.load(open(sys.argv[1], encoding="utf-8")))
    for x in e:
        print("[错误]", x)
    for x in w:
        print("[提醒]", x)
    print("总时长 %s（%.1f 秒）" % (L.fmt_frames(t, fps), t / fps))
    sys.exit(1 if e else 0)
