"""后期特效 + 分镜表排版 + 动态分镜合成（普通 Python，需要 Pillow 和 numpy）。由 run.py 调用。"""
import glob
import json
import math
import os
import random
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import shotlib as L

FONTS = ["/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
         "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
         "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"]


def font(size):
    for f in [os.environ.get("STORYBOARD_FONT", "")] + FONTS:
        if f and os.path.exists(f):
            return ImageFont.truetype(f, size)
    raise SystemExit("找不到中文字体。把字体文件路径填到环境变量 STORYBOARD_FONT 再运行")


# ---------- 特效 ----------
def fisheye(im, k=0.50):
    w, h = im.size
    big = np.asarray(im.resize((w * 3, h * 3), Image.BICUBIC))   # 先放大再取样，边缘不起锯齿
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    nx, ny = (x - w / 2) / (w / 2), (y - h / 2) / (w / 2)
    r2 = nx ** 2 + ny ** 2
    f = (1 - k) + k * (r2 / (1 + (h / w) ** 2)) ** 0.9     # 中间放大，边缘弯曲
    sx, sy = np.clip((nx * f * w / 2 + w / 2) * 3, 0, w * 3 - 1).astype(int), np.clip((ny * f * w / 2 + h / 2) * 3, 0, h * 3 - 1).astype(int)
    return Image.fromarray(big[sy, sx])


def apply_fx(im, fx, frame=0, fps=24, seed=0):
    w, h = im.size
    rnd = random.Random(seed * 997 + frame // 2)          # 特效两帧一变，跟动画节奏一致
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    for f in fx:
        if f == "fisheye":
            im = fisheye(im)
        elif f == "flare":
            g = np.clip(1 - np.hypot(x - w * 0.86, y - h * 0.06) / (w * 0.72), 0, 1) ** 1.7
            add = np.stack([g * 235, g * 190, g * 130], -1)
            im = Image.fromarray(np.clip(255 - (255 - np.asarray(im, np.float32)) * (255 - add) / 255, 0, 255).astype(np.uint8))
            ov = Image.new("RGB", (w, h)); d = ImageDraw.Draw(ov)
            for t, r, c in ((0.30, 0.050, (60, 44, 30)), (0.48, 0.028, (44, 60, 66)), (0.66, 0.075, (50, 34, 44)), (0.85, 0.036, (36, 52, 40))):
                cx, cy = w * (0.86 - 0.72 * t), h * (0.06 + 0.86 * t)
                d.regular_polygon((cx, cy, w * r), 6, fill=c)
            im = ImageChops.screen(im, ov.filter(ImageFilter.GaussianBlur(w / 480)))
        elif f == "vignette":
            g = 1 - 0.55 * np.clip(np.hypot((x - w / 2) / w, (y - h / 2) / h) * 1.35, 0, 1) ** 2.4
            im = Image.fromarray((np.asarray(im) * g[..., None]).astype(np.uint8))
        elif f == "letterbox":
            d, b = ImageDraw.Draw(im), int((h - w / 2.39) / 2)
            if b > 0:
                d.rectangle((0, 0, w, b), fill=0); d.rectangle((0, h - b, w, h), fill=0)
        elif f == "memory":
            im = ImageEnhance.Color(im).enhance(0.42)
            im = Image.blend(im, Image.new("RGB", (w, h), (255, 244, 226)), 0.24)
            im = ImageChops.screen(im, im.filter(ImageFilter.GaussianBlur(w / 60)).point(lambda v: v * 0.25))
        elif f == "cctv":
            im = ImageEnhance.Color(im).enhance(0.35)
            a = np.asarray(im).copy()
            a[::3] = (a[::3] * 0.80).astype(np.uint8)
            im = Image.fromarray(a); d = ImageDraw.Draw(im); t = frame / fps
            d.text((w * 0.03, h * 0.04), "CAM 02   %02d:%02d:%02d" % (t // 3600, t // 60 % 60, t % 60), font=font(max(12, h // 26)), fill=(235, 240, 235))
            d.ellipse((w * 0.945, h * 0.045, w * 0.945 + h * 0.03, h * 0.075), fill=(230, 50, 50))
        elif f in ("speedlines", "impact"):
            if f == "impact":
                g = np.asarray(im.convert("L").filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(w / 400)))
                ln = np.asarray(im.filter(ImageFilter.FIND_EDGES).convert("L").filter(ImageFilter.MaxFilter(3))) > 40
                hi = g > (np.percentile(g, 6) + np.percentile(g, 94)) / 2
                im = Image.fromarray(np.where(hi ^ ln, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7)).convert("RGB")
            d, cx, cy = ImageDraw.Draw(im), w / 2, h * 0.45
            for _ in range(110):
                a, r = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.30, 0.52) * w
                da, R = rnd.uniform(0.003, 0.016), w
                d.polygon([(cx + r * math.cos(a), cy + r * 0.72 * math.sin(a)), (cx + R * math.cos(a - da), cy + R * math.sin(a - da)), (cx + R * math.cos(a + da), cy + R * math.sin(a + da))],
                          fill=(255, 255, 255) if f == "speedlines" else (0, 0, 0) if rnd.random() < 0.5 else (255, 255, 255))
        elif f == "harmony":                              # 出崎式定格：色块合并 + 粗笔触 + 纸纹
            q = im.filter(ImageFilter.ModeFilter(max(3, w // 200 * 2 + 1))).filter(ImageFilter.SMOOTH_MORE)
            q = ImageEnhance.Contrast(ImageEnhance.Color(q).enhance(1.35)).enhance(1.15)
            e = im.convert("L").filter(ImageFilter.GaussianBlur(0.8)).filter(ImageFilter.FIND_EDGES).point(lambda v: min(255, max(0, v - 14) * 7)).filter(ImageFilter.GaussianBlur(0.9))
            ImageDraw.Draw(e).rectangle((0, 0, w - 1, h - 1), outline=0, width=3)
            rs = np.random.default_rng(seed)
            n = Image.fromarray(rs.integers(0, 256, (h // 3 + 1, w // 14 + 1), dtype=np.uint8)).resize((w, h), Image.BICUBIC).rotate(24, Image.BICUBIC, expand=False, fillcolor=128)
            q = Image.fromarray(np.clip(np.asarray(q, np.float32) + (np.asarray(n, np.float32)[..., None] - 128) * 0.13, 0, 255).astype(np.uint8))
            q.paste((40, 26, 30), mask=ImageChops.multiply(e, n.point(lambda v: min(255, 90 + int(v * 1.3)))))
            im = q
    return im


def split_panels(ims, size):
    """斜线分屏。"""
    w, h = size
    n, out, sl = len(ims), Image.new("RGB", size, "white"), 0.09 * w
    for i, im in enumerate(ims):
        x0, x1 = w * i / n, w * (i + 1) / n
        lo, hi = (x0 + sl / 2 if i else -sl), (x1 + sl / 2 if i < n - 1 else w + sl)
        m = Image.new("L", size, 0)
        gap = w / 160
        ImageDraw.Draw(m).polygon([(lo + gap * bool(i), 0), (hi - gap, 0), (hi - sl * (i < n - 1) - gap, h), (lo - sl * bool(i) + gap * bool(i), h)], fill=255)
        out.paste(ImageChops.offset(im, int((x0 + x1) / 2 - w / 2), 0), mask=m)
    return out


# ---------- 分镜表 ----------
def arrow(d, p, q, col, w=5):
    d.line((p, q), fill=col, width=w)
    a = math.atan2(q[1] - p[1], q[0] - p[0])
    for s in (2.6, -2.6):
        d.line((q, (q[0] + w * 3.6 * math.cos(a + s), q[1] + w * 3.6 * math.sin(a + s))), fill=col, width=w)


def annotate(im, s, last=False):
    """在画面上标运镜：推拉画取景框，摇移画箭头。"""
    w, h = im.size
    d, col, mv = ImageDraw.Draw(im), (228, 40, 60), s["move"]
    amt = s.get("amount", L.MOVES[mv].get("amt", 0))
    lab = L.MOVES[mv]["zh"]
    if mv in ("TU", "TB", "ZOOM_IN", "CRASH") and last == (mv == "TB"):
        k = 1 / (1 + amt * (1.6 if mv == "CRASH" else 1))
        x, y = w * (1 - k) / 2, h * (1 - k) / 2
        d.rectangle((x, y, w - x, h - y), outline=col, width=4)
        for a, b in (((0, 0), (x, y)), ((w, 0), (w - x, y)), ((0, h), (x, h - y)), ((w, h), (w - x, h - y))):
            arrow(d, *((a, b) if mv != "TB" else (b, a)), col, 4)
    elif not last and mv in ("PAN", "WHIP", "TRACK", "ORBIT", "TRIPLE", "FOLLOW"):
        r = s.get("from", "left") == "left"
        for i in range(3 if mv == "TRIPLE" else 1):
            y = h * (0.86 - i * 0.07)
            arrow(d, (w * (0.25 if r else 0.75), y), (w * (0.75 if r else 0.25), y), col, 6)
    elif not last and mv in ("TILT_UP", "CRANE_UP", "TILT_DOWN", "CRANE_DOWN"):
        up = mv.endswith("UP")
        arrow(d, (w * 0.92, h * (0.75 if up else 0.25)), (w * 0.92, h * (0.25 if up else 0.75)), col, 6)
    if mv != "FIX" and not last:
        f = font(max(13, h // 15))
        t = "%s %s" % (mv.replace("_", " "), lab)
        tw = d.textlength(t, font=f)
        d.rectangle((0, 0, tw + 14, h // 15 + 12), fill=col); d.text((7, 4), t, font=f, fill="white")
    return im


def wrap(d, text, f, width):
    out = []
    for para in str(text).split("\n"):
        cur = ""
        for ch in para:
            if d.textlength(cur + ch, font=f) > width:
                out.append(cur); cur = ch
            else:
                cur += ch
        out.append(cur)
    return out


def sheets(project, man, out):
    """日式分镜表：镜号 | 画面 | 内容 | 台词/音效 | 秒数。"""
    W, PW, asp = 1654, 640, L.aspect_of(project)
    PH, fps = int(PW / asp), man["fps"]
    cols = [84, PW + 24, 414, 302, 0]
    x = [40]
    for c in cols[:-1]:
        x.append(x[-1] + c)
    H, pages, page, d, yy = 2339, [], None, None, 0
    f1, f2, f3, f4 = font(38), font(23), font(20), font(30)

    def new():
        nonlocal page, d, yy
        page = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(page); pages.append(page)
        d.text((40, 34), project.get("title", "分镜"), font=f1, fill="black")
        info = "第 %d 页    总长 %s" % (len(pages), L.fmt_frames(man["total"], fps))
        d.text((W - 40 - d.textlength(info, font=f2), 48), info, font=f2, fill=(90, 90, 90))
        yy = 104
        d.rectangle((40, yy, W - 40, yy + 38), fill=(38, 40, 54))
        for i, t in enumerate(("镜号", "画面", "内容 / 机位", "台词 / 音效", "秒+帧")):
            d.text((x[i] + 10, yy + 7), t, font=f2, fill="white")
        yy += 38

    new()
    for sh, e in zip(project["shots"], man["shots"]):
        if not e["panels"]:
            continue
        s = L.expand(dict(sh, **(sh["split"][0] if sh.get("split") else {})))
        v = L.VIEWS[s["view"]]
        side = {1: "（角色左侧）", -1: "（角色右侧）"}.get(s["flip"], "")
        cam = "%s%s%s · %smm" % (v["zh"], side, "" if s["mode"] in ("empty", "fixed", "pov_down") else " · 局部" if "part" in s else " · " + L.SIZES[s["size"]][1], "/".join("%g" % round(q) for q in e["lens"]))
        if sh.get("split"):
            cam = "分屏 %d 格：" % len(sh["split"]) + " | ".join(L.VIEWS[L.expand(dict(sh, **p))["view"]]["zh"] for p in sh["split"])
        body = [(t, f2, "black") for t in wrap(d, sh.get("action", ""), f2, cols[2] - 20)] + [("", f3, 0)]
        body += [(t, f3, (30, 80, 150)) for t in wrap(d, cam, f3, cols[2] - 20)]
        if s["move"] != "FIX":
            body.append(("运镜：%s（%s）" % (L.MOVES[s["move"]]["zh"], L.MOVES[s["move"]]["jp"]), f3, (228, 40, 60)))
        if s["fx"]:
            body.append(("特效：" + "、".join(L.FX[q] for q in s["fx"]), f3, (130, 70, 160)))
        if sh.get("why"):
            body += [("", f3, 0)] + [(t, f3, (110, 110, 110)) for t in wrap(d, "为什么：" + sh["why"], f3, cols[2] - 20)]
        talk = [(t, f2, "black") for t in wrap(d, sh.get("dialogue", ""), f2, cols[3] - 20)]
        if sh.get("se"):
            talk += [("", f3, 0)] + [(t, f3, (0, 120, 110)) for t in wrap(d, "SE/BGM：" + sh["se"], f3, cols[3] - 20)]
        ht = lambda b: sum(q[1].size + 9 for q in b)
        need = max(len(e["panels"]) * (PH + 12) + 12, ht(body) + 24, ht(talk) + 24)
        if yy + need > H - 40:
            new()
        d.text((x[0] + 10, yy + 14), str(sh["cut"]), font=f4, fill="black")
        for i, p in enumerate(e["panels"]):
            im = annotate(Image.open(os.path.join(out, p)).convert("RGB").resize((PW, PH), Image.LANCZOS), s, last=i == 1)
            page.paste(im, (x[1] + 12, yy + 12 + i * (PH + 12)))
            d.rectangle((x[1] + 12, yy + 12 + i * (PH + 12), x[1] + 12 + PW, yy + 12 + i * (PH + 12) + PH), outline=(30, 30, 30), width=2)
        for b, cx in ((body, x[2]), (talk, x[3])):
            y = yy + 14
            for t, f, c in b:
                if t:
                    d.text((cx + 12, y), t, font=f, fill=c)
                y += f.size + 9
        d.text((x[4] + 10, yy + 14), L.fmt_frames(e["frames"], fps), font=f2, fill="black")
        tr = sh.get("transition", "CUT")
        if tr != "CUT":
            d.text((x[4] + 10, yy + 48), "转场", font=f3, fill=(90, 90, 90)); d.text((x[4] + 10, yy + 74), tr, font=f3, fill=(228, 40, 60))
        yy += need
        d.line((40, yy, W - 40, yy), fill=(160, 160, 170), width=2)
    names = []
    for i, p in enumerate(pages):
        dd, last = ImageDraw.Draw(p), i == len(pages) - 1
        bot = yy if last else H - 40
        for q in x[1:]:
            dd.line((q, 104, q, bot), fill=(190, 190, 200), width=1)
        if last:
            p = pages[i] = p.crop((0, 0, W, min(H, yy + 40)))
        n = "storyboard_p%d.png" % (i + 1)
        p.save(os.path.join(out, n)); names.append(n)
    pages[0].save(os.path.join(out, "storyboard.pdf"), save_all=True, append_images=pages[1:], resolution=200)
    return names


def contact(project, man, out, cols=4):
    """一眼看全的缩略总览。"""
    pw, asp = 440, L.aspect_of(project)
    ph, f = int(pw / asp), font(20)
    es = [(sh, e) for sh, e in zip(project["shots"], man["shots"]) if e["panels"]]
    im = Image.new("RGB", (cols * (pw + 12) + 12, math.ceil(len(es) / cols) * (ph + 44) + 12), (24, 25, 34))
    d = ImageDraw.Draw(im)
    for i, (sh, e) in enumerate(es):
        x, y = 12 + i % cols * (pw + 12), 12 + i // cols * (ph + 44)
        im.paste(Image.open(os.path.join(out, e["panels"][-1])).convert("RGB").resize((pw, ph), Image.LANCZOS), (x, y))
        t = sh.get("label") or "%s  %s%s" % (sh["cut"], "分屏" if sh.get("split") else L.VIEWS[e["view"]]["zh"], "" if e["move"] == "FIX" else " + " + L.MOVES[e["move"]]["zh"])
        d.text((x + 2, y + ph + 6), t, font=f, fill="white")
    im.save(os.path.join(out, "overview.png"))


def finish(project, out, animatic=False):
    L.prepare(project)
    man = json.load(open(os.path.join(out, "manifest.json"), encoding="utf-8"))
    fps = man["fps"]
    os.makedirs(os.path.join(out, "panels"), exist_ok=True)
    for i, (sh, e) in enumerate(zip(project["shots"], man["shots"])):
        e["panels"] = []
        ims = [Image.open(os.path.join(out, f)).convert("RGB") for f in e["files"]]
        if len(e["cams"]) > 1 and ims:
            ims = [split_panels(ims, ims[0].size)]
        for k, im in enumerate(ims):
            p = "panels/cut%03d%s.png" % (i + 1, "ab"[k] if len(ims) > 1 else "")
            apply_fx(im, e["fx"], e["start"] + k * (e["frames"] - 1), fps, i).save(os.path.join(out, p))
            e["panels"].append(p)
    names = sheets(project, man, out)
    contact(project, man, out)
    if animatic:
        ff = shutil.which("ffmpeg")
        if not ff:
            print("没装 ffmpeg，跳过视频合成；在 Blender 里打开 storyboard.blend 按空格也能播放"); return names
        tmp = os.path.join(out, "video"); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
        lst, step, clock = [], man["step"], font(18)
        for i, (sh, e) in enumerate(zip(project["shots"], man["shots"])):
            raws = sorted(q for q in glob.glob(os.path.join(out, "frames", "f*.png")) if e["start"] <= int(os.path.basename(q)[1:6]) < e["start"] + e["frames"])
            src = [(int(os.path.basename(q)[1:6]), Image.open(q).convert("RGB")) for q in raws]
            if not src and e["panels"]:
                src = [(e["start"], None)]
            for k, (fr, im) in enumerate(src):
                end = src[k + 1][0] if k + 1 < len(src) else e["start"] + e["frames"]
                im = Image.open(os.path.join(out, e["panels"][0])).convert("RGB") if im is None else apply_fx(im, e["fx"], fr, fps, i)
                d = ImageDraw.Draw(im)
                d.text((8, im.height - 26), "C%s" % sh["cut"], font=clock, fill="white", stroke_width=2, stroke_fill="black")
                if sh.get("dialogue"):
                    t = str(sh["dialogue"]).replace("\n", " "); ff2 = font(max(16, im.height // 20)); tw = d.textlength(t, font=ff2)
                    d.text(((im.width - tw) / 2, im.height * 0.88), t, font=ff2, fill="white", stroke_width=3, stroke_fill="black")
                p = os.path.join(tmp, "v%05d.png" % fr); im.save(p, compress_level=1)
                lst.append("file '%s'\nduration %.5f" % (os.path.abspath(p).replace("\\", "/"), (end - fr) / fps))
        if not lst:
            return names
        lst.append(lst[-1].split("\n")[0])
        txt = os.path.join(tmp, "list.txt"); open(txt, "w", encoding="utf-8").write("\n".join(lst))
        q = subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", txt, "-vf", "fps=%d,format=yuv420p" % fps, "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart",
                            "-frames:v", str(sum(e["frames"] for e in man["shots"] if e["panels"])), os.path.join(out, "animatic.mp4")], capture_output=True, text=True)
        if q.returncode:
            print("视频合成失败：", q.stderr[-600:])
        else:
            shutil.rmtree(tmp); shutil.rmtree(os.path.join(out, "frames"), ignore_errors=True)
    return names
