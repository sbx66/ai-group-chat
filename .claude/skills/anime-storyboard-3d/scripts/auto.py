#!/usr/bin/env python3
"""一键全自动：剧本拆解 → 自动选镜头 → 审片 → 不合格自动换机位重拍 → 分镜表 + 动态分镜视频。
  python3 auto.py beats.json 输出目录 [--blend 我的场景.blend] [--no-video] [--res 960] [--step 2] [--samples 16]
  python3 auto.py beats.json 输出目录 --swap 5,8     第 5、8 镜不喜欢：只换这几个，其余不动
多场戏：beats.json 写成 {"title":…, "characters":…, "scenes":[{"set":…, "mood":…, "beats":[…]}, …]}，会自动接成一条片。"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import direct
import shotlib as L
from check_shots import check
from run import render


def load(f):
    return json.load(open(f, encoding="utf-8"))


def save(o, f):
    json.dump(o, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def judge(man, out, images):
    """审片：返回 {第几个镜头: 毛病}。先看遮挡，有图时再看画面本身。"""
    bad = {}
    for i, e in enumerate(man["shots"]):
        k = e.get("look")
        if k and k["see"] < 0.6:
            bad[i] = "主角被挡住，只看得见 %d%%" % round(k["see"] * 100)
        elif k and k["junk"] > 0.3:
            bad[i] = "近处的东西糊住了 %d%% 的画面" % round(k["junk"] * 100)
    if not images:
        return bad
    import numpy as np
    from PIL import Image
    prev = None
    for i, e in enumerate(man["shots"]):
        if not e["files"]:
            prev = None
            continue
        g = np.asarray(Image.open(os.path.join(out, e["files"][-1])).convert("RGB").resize((32, 18), Image.BOX), float)
        if g.std(axis=(0, 1)).max() < 7 and e["view"] != "sky":
            bad.setdefault(i, "画面几乎是一片纯色")
        elif prev is not None and np.abs(g - prev).mean() < 7:
            bad.setdefault(i, "和上一镜几乎一样")
        prev = g
    return bad


def scene(beats, out, a, tag="", swap=()):
    os.makedirs(out, exist_ok=True)
    sj, st_file, draft = os.path.join(out, "shots.json"), os.path.join(out, "director.json"), os.path.join(out, "_draft")
    bans, locks, log, best = {}, {}, [], None
    if os.path.exists(st_file) and swap:
        old = load(st_file)
        bans, first = old["bans"], int(beats.get("first_cut", 1))
        locks = {str(i): x for i, x in enumerate(old["ids"])}
        for c in swap:
            i = str(c - first)
            if i in locks:
                bans.setdefault(i, []).append([locks.pop(i)[0], "*"])
                log.append("镜 %d：按要求换了拍法" % c)

    def go():
        proj, note, st = direct.plan(beats, bans, locks)
        st["bans"] = bans
        save(proj, sj); save(st, st_file)
        errs = check(load(sj))[0]
        return proj, note, st, errs

    proj, note, st, errs = go()
    base = proj["shots"][0]["cut"]
    print("%s导演：%d 个镜头，比较了 %d 种拍法" % (tag, len(proj["shots"]), st["tried"]), flush=True)
    for turn in range(7):                              # 前几轮只查遮挡（快），过关后出小样看画面
        if errs:
            sys.exit("自动分镜没通过体检，请检查剧本拆解：\n" + "\n".join(errs))
        render(sj, draft, a.blend, res=320, samples=2, probe=True, quiet=True)
        bad = judge(load(os.path.join(draft, "manifest.json")), draft, False)
        if not bad:
            render(sj, draft, a.blend, res=320, samples=2, quiet=True)
            bad = judge(load(os.path.join(draft, "manifest.json")), draft, True)
        if best is None or len(bad) < len(best[0]):
            best = (bad, json.dumps([bans, locks]))
        if not bad or turn == 6:
            break
        for i, why in bad.items():
            v = st["ids"][i]
            m = "镜 %d：%s（%s）→ 换个拍法重拍" % (base + i, why, L.VIEWS[v[0]]["zh"])
            log.append(m); print(tag + m, flush=True)
        locks = {str(i): x for i, x in enumerate(st["ids"]) if i not in bad}      # 合格的锁住，只动不合格的
        forced = [i for i in bad if beats["beats"] and (st["roles"][i] == "breath")]
        for i in bad:
            v = st["ids"][i]
            tried = [x for x in bans.get(str(i), []) if x[0] == v[0]]
            bans.setdefault(str(i), []).append([v[0], "*"] if tried else [v[0], v[1]])
        if len(forced) == len(bad):
            break
        try:
            proj, note, st, errs = go()
        except direct.PlanError as e:                  # 能换的都换光了，用目前最好的一版
            log.append("没有更好的拍法了：%s" % e)
            break
    if best[0]:                                        # 没能全部过关：退回毛病最少的一版，并老实说出来
        bans, locks = json.loads(best[1])
        proj, note, st, errs = go()
        for i, why in best[0].items():
            log.append("⚠ 镜 %d 仍有问题：%s。请看图决定，或挪一下站位" % (base + i, why)); print(tag + log[-1], flush=True)
    warns = check(load(sj))[1]
    note += "\n## 审片记录\n\n" + ("\n".join("- " + x for x in log) or "- 一次通过，没有返工。") + "\n"
    note += "".join("- 体检提醒：%s\n" % w for w in warns)
    open(os.path.join(out, "director_notes.md"), "w", encoding="utf-8").write(note)
    print("%s审片结束，返工 %d 处，开始正式渲染" % (tag, sum("→" in x for x in log)), flush=True)
    render(sj, out, a.blend, animatic=not a.no_video, res=a.res, step=a.step, samples=a.samples, quiet=True)
    from finish import finish
    finish(load(sj), out, not a.no_video)
    shutil.rmtree(draft, ignore_errors=True)
    return len(proj["shots"])


def merge(out, dirs):
    """多场戏接成一套：一份 PDF、一张总览、一条视频。"""
    from PIL import Image
    pages = [Image.open(p).convert("RGB") for d in dirs for p in sorted(glob.glob(os.path.join(d, "storyboard_p*.png")), key=lambda q: int(q.rsplit("_p", 1)[1][:-4]))]
    pages[0].save(os.path.join(out, "storyboard.pdf"), save_all=True, append_images=pages[1:], resolution=200)
    ims = [Image.open(os.path.join(d, "overview.png")) for d in dirs]
    im = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims)), (24, 25, 34)); y = 0
    for i in ims:
        im.paste(i, (0, y)); y += i.height
    im.save(os.path.join(out, "overview.png"))
    open(os.path.join(out, "director_notes.md"), "w", encoding="utf-8").write("\n\n---\n\n".join(open(os.path.join(d, "director_notes.md"), encoding="utf-8").read() for d in dirs))
    vids = [os.path.join(d, "animatic.mp4") for d in dirs if os.path.exists(os.path.join(d, "animatic.mp4"))]
    if vids and shutil.which("ffmpeg"):
        lst = os.path.join(out, "_list.txt")
        open(lst, "w", encoding="utf-8").write("".join("file '%s'\n" % os.path.abspath(v).replace("\\", "/") for v in vids))
        q = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", os.path.join(out, "animatic.mp4")], capture_output=True, text=True)
        os.remove(lst)
        if q.returncode:
            print("视频拼接失败：", q.stderr[-400:])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("beats"); ap.add_argument("out")
    ap.add_argument("--blend"); ap.add_argument("--no-video", action="store_true"); ap.add_argument("--swap", default="")
    ap.add_argument("--res", type=int, default=960); ap.add_argument("--step", type=int, default=2); ap.add_argument("--samples", type=int, default=16)
    a = ap.parse_args()
    p = load(a.beats)
    swap = {int(x) for x in a.swap.split(",") if x.strip()}
    try:
        if not p.get("scenes"):
            scene(p, a.out, a, "", swap)
        else:
            common = {k: v for k, v in p.items() if k != "scenes"}
            todo, cut, dirs = [], 1, []
            for n, s in enumerate(p["scenes"], 1):     # 先把每一场都排一遍：有错一次报全，镜号也能连着排
                b = json.loads(json.dumps(dict(common, **s)))
                b["title"] = "%s · 第 %d 场%s" % (p.get("title", "分镜"), n, " " + s["title"] if s.get("title") else "")
                b.setdefault("ending", n == len(p["scenes"]))
                if s.get("cast"):
                    b["characters"] = [c for c in b["characters"] if c["id"] in s["cast"]]
                b["first_cut"] = cut
                try:
                    m = len(direct.plan(b)[0]["shots"])
                except direct.PlanError as e:
                    raise direct.PlanError("第 %d 场：%s" % (n, e))
                d = os.path.join(a.out, "scene%02d" % n); dirs.append(d)
                hit = swap & set(range(cut, cut + m))
                if not swap or hit:
                    todo.append((b, d, "[第 %d 场] " % n, hit))
                cut += m
            # 两场一起渲，省一半时间；再多会抢内存和显存
            with ThreadPoolExecutor(1 if a.blend else min(2, max(1, (os.cpu_count() or 2) // 2))) as pool:
                for f in [pool.submit(scene, b, d, a, t, hit) for b, d, t, hit in todo]:
                    f.result()
            merge(a.out, dirs)
    except (direct.PlanError, L.ShotError) as e:
        sys.exit("[错误] " + str(e))
    print("完成：%s\n  总览 overview.png、分镜表 storyboard.pdf、导演说明 director_notes.md%s，可编辑工程 storyboard.blend" % (
        os.path.abspath(a.out), "、视频 animatic.mp4" if os.path.exists(os.path.join(a.out, "animatic.mp4")) else ""))


if __name__ == "__main__":
    main()
