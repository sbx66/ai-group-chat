#!/usr/bin/env python3
"""一条命令出分镜：体检 → Blender 渲染 → 特效 → 分镜表 →（可选）动态分镜视频。
  python3 run.py shots.json 输出目录 [--blend 我的场景.blend] [--animatic] [--only 3,5] [--res 960] [--step 2]
需要：Blender 4.2+（或 pip install bpy）、Pillow、numpy；视频另需 ffmpeg。"""
import argparse
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def find_blender():
    c = [os.environ.get("BLENDER", ""), shutil.which("blender") or "", "/Applications/Blender.app/Contents/MacOS/Blender"]
    c += sorted(glob.glob("C:/Program Files/Blender Foundation/Blender*/blender.exe"), reverse=True)
    return next((x for x in c if x and os.path.exists(x)), None)


def render(shots, out, blend=None, animatic=False, only="", res=960, step=2, samples=16, probe=False, quiet=False):
    """叫 Blender 干活。probe=True 只搭景和检查遮挡，不出图，几秒钟就完。"""
    os.makedirs(out, exist_ok=True)
    args = [os.path.abspath(shots), os.path.abspath(out), "--res", str(res), "--step", str(step), "--samples", str(samples)]
    args += (["--animatic"] if animatic else []) + (["--only", only] if only else []) + (["--probe"] if probe else [])
    b, script = find_blender(), os.path.join(HERE, "storyboard_blender.py")
    if b:
        cmd = [b, "-b"] + ([os.path.abspath(blend)] if blend else ["--factory-startup"]) + ["--python-exit-code", "1", "-P", script, "--"] + args
    elif importlib.util.find_spec("bpy"):
        boot = "import sys,runpy,bpy;sys.argv=sys.argv[1:];" + ("bpy.ops.wm.open_mainfile(filepath=%r);" % os.path.abspath(blend) if blend else "") + "runpy.run_path(sys.argv[0],run_name='__main__')"
        cmd = [sys.executable, "-c", boot, script] + args
    else:
        sys.exit("找不到 Blender。装好 Blender 后把它的路径填进环境变量 BLENDER；或者 pip install bpy（bpy 只支持特定的 Python 版本，见 references/blender.md）")
    log = os.path.join(out, "blender.log")
    for d in ("raw", "frames"):                       # 清掉上次的图，免得混进旧画面
        shutil.rmtree(os.path.join(out, d), ignore_errors=True)
    count = lambda: sum(len(glob.glob(os.path.join(out, d, "*[0-9ab].png"))) for d in ("raw", "frames"))
    seen, said, state = 0, set(), ""
    with open(log, "w", encoding="utf-8") as lf:
        while state != "OK":
            state = ""
            p = subprocess.Popen(cmd + (["--resume"] if seen else []), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            for line in p.stdout:
                lf.write(line); lf.flush()
                if line.startswith("STORYBOARD: "):
                    m = line[12:].strip()
                    if m in ("OK", "MORE"):
                        state = m
                    elif m not in said:
                        said.add(m)
                        if not quiet:
                            print(m, flush=True)
            p.wait()
            if state != "OK" and count() <= seen:      # 没出错误标记但也没进展，才算真失败
                break
            seen = count()
    if state != "OK":
        print("".join(open(log, encoding="utf-8").readlines()[-15:]))
        sys.exit("Blender 出错了，完整日志：" + log)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots"); ap.add_argument("out")
    ap.add_argument("--blend"); ap.add_argument("--animatic", action="store_true")
    ap.add_argument("--only", default=""); ap.add_argument("--res", type=int, default=960)
    ap.add_argument("--step", type=int, default=2); ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--force", action="store_true", help="体检有错误也继续")
    a = ap.parse_args()
    from check_shots import check
    errs, warns, total, fps = check(json.load(open(a.shots, encoding="utf-8")))
    for x in errs:
        print("[错误]", x)
    for x in warns:
        print("[提醒]", x)
    if errs and not a.force:
        sys.exit("有错误，先改分镜（或加 --force 强行渲染）")
    render(a.shots, a.out, a.blend, a.animatic, a.only, a.res, a.step, a.samples)
    from finish import finish
    names = finish(json.load(open(a.shots, encoding="utf-8")), a.out, a.animatic)
    print("完成：", os.path.abspath(a.out))
    print("  分镜表：", "、".join(names), "+ storyboard.pdf\n  总览：overview.png\n  可编辑工程：storyboard.blend" + ("\n  动态分镜：animatic.mp4" if os.path.exists(os.path.join(a.out, "animatic.mp4")) else ""))


if __name__ == "__main__":
    main()
