#!/usr/bin/env python3
"""检查作品文件夹里的硬伤：集数、角色、伏笔、秘密、钩子、能力、歌曲、人物设定图。只用标准库。

  check_bible.py <作品文件夹>

有错误时退出码为 1。好不好看它管不了，那要靠人审。
"""
import re
import sys
from pathlib import Path

NONE = {"", "无", "-", "—", "/", "没有", "暂无"}
SPLIT = re.compile(r"[、，,；;]")
FLASH = re.compile(r"[（(](?:回忆|幻觉|录音|照片|梦|声音|遗物|画外)[^）)]*[）)]")
errors, notes = [], []


def table(path, heading, cols):
    """取某个二级标题下的第一张表，返回 [{列名: 值}]。"""
    m = re.search(rf"^##\s*{heading}\s*$(.*?)(?=^##\s|\Z)", path.read_text("utf-8-sig"), re.S | re.M)
    if not m:
        errors.append(f"{path.name}：找不到「## {heading}」这一节")
        return []
    rows = []
    for line in m.group(1).splitlines():
        if line.strip().startswith("|"):
            cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
            rows.append([c.strip().replace("**", "") for c in cells])
        elif rows:
            break
    if len(rows) < 3:
        errors.append(f"{path.name}：「{heading}」是空的")
        return []
    head = rows[0]
    missing = [c for c in cols if c not in head]
    if missing:
        errors.append(f"{path.name}：「{heading}」缺少列 {'、'.join(missing)}")
        return []
    out = []
    for r in rows[2:]:
        if len(r) != len(head):
            errors.append(f"{path.name}：「{heading}」里这一行的格数不对：{r[0]}")
            continue
        out.append(dict(zip(head, r)))
    return out


def has(path, heading):
    return path.is_file() and re.search(rf"^##\s*{heading}\s*$", path.read_text("utf-8-sig"), re.M)


def nums(text):
    """'3、5-7' -> [3, 5, 6, 7]"""
    out = []
    for a, b in re.findall(r"(\d+)(?:\s*[-–—~～至到]\s*(\d+))?", text):
        out += range(int(a), int(b or a) + 1)
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = Path(sys.argv[1])
    fc, fe, fp = root / "03-角色.md", root / "04-分集构成.md", root / "02-力量体系.md"
    for f in (fc, fe):
        if not f.is_file():
            sys.exit(f"找不到 {f}。检查工具需要 03-角色.md 和 04-分集构成.md。")

    for f in sorted(root.rglob("*.md")):
        text = f.read_text("utf-8-sig")
        # 设定文件里的【…】都是模板提示；剧本里【音效：…】【A段】是正常标注，只查空的
        left = re.findall(r"【[^】]*】" if f.parent == root and re.match(r"0\d-", f.name) else r"【】", text)
        if left:
            errors.append(f"{f.name}：还有 {len(left)} 处模板没填，例如 {left[0][:20]}")

    # 集数
    eps = {}
    for r in table(fe, "分集表", ["集", "本集事件", "主角的选择", "出场角色", "落点"]):
        n = nums(r["集"])
        if len(n) != 1:
            errors.append(f"分集表：集号「{r['集']}」应当是一个数字")
            continue
        if n[0] in eps:
            errors.append(f"第{n[0]}集出现了两次")
        eps[n[0]] = r
        for c in ("本集事件", "主角的选择", "落点"):
            if r[c] in NONE:
                (errors if c == "本集事件" else notes).append(f"第{n[0]}集没写「{c}」")
    m = re.search(r"总集数\**\s*[：:]\s*\**\s*(\d+)", fe.read_text("utf-8-sig"))
    total = int(m.group(1)) if m else max(eps, default=0)
    if not m:
        errors.append("04-分集构成.md：没写总集数")
    gap = [n for n in range(1, total + 1) if n not in eps]
    if eps and gap:
        errors.append(f"分集表缺第 {'、'.join(map(str, gap))} 集")
    for n in sorted(eps):
        if n > total or n < 1:
            errors.append(f"第{n}集超出总集数 {total}")

    def in_range(ns, what):
        for n in ns:
            if n < 1 or n > total:
                errors.append(f"{what}：第{n}集不存在（共 {total} 集）")

    # 角色
    cast = {}
    for r in table(fc, "角色表", ["角色", "定位", "首次登场集", "退场集"]):
        if r["角色"] in cast:
            errors.append(f"角色表里「{r['角色']}」出现了两次")
        cast[r["角色"]] = r
    seen = {c: {} for c in cast}  # 角色 -> {集: 是否只在回忆里}
    for n, r in sorted(eps.items()):
        for raw in SPLIT.split(r["出场角色"]):
            raw = raw.strip()
            if raw in NONE:
                continue
            flash = bool(FLASH.search(raw))
            name = FLASH.sub("", raw).strip()
            if name not in cast:
                errors.append(f"第{n}集的「{raw}」不在角色表里（龙套请写进本集事件，不写进出场角色）")
                continue
            seen[name][n] = flash
    if cast and not any("主角" in r["定位"] for r in cast.values()):
        errors.append("角色表里没有人的定位写着「主角」")
    for c, r in cast.items():
        live = sorted(n for n, f in seen[c].items() if not f)
        first, last = nums(r["首次登场集"]), nums(r["退场集"])
        in_range(first + last, f"角色「{c}」")
        if not seen[c]:
            errors.append(f"角色「{c}」一集都没出场")
            continue
        if not first:
            errors.append(f"角色「{c}」没写首次登场集")
        elif live and live[0] != first[0]:
            errors.append(f"角色「{c}」写着第{first[0]}集登场，分集表里却是第{live[0]}集")
        if last:
            late = [n for n in live if n > last[0]]
            if late:
                errors.append(f"角色「{c}」第{last[0]}集退场，却又在第 {'、'.join(map(str, late))} 集出场；是回忆就写「{c}（回忆）」")
        if "主角" in r["定位"]:
            away = [n for n in eps if n not in seen[c]]
            if away:
                notes.append(f"主角「{c}」第 {'、'.join(map(str, sorted(away)))} 集没出场，确认是有意的")
        elif first and live:
            end = last[0] if last else total
            marks = sorted(seen[c]) + [end + 1]
            for a, b in zip(marks, marks[1:]):
                if b - a > 4:
                    notes.append(f"角色「{c}」第{a + 1}到{b - 1}集连续消失，观众可能忘了")

    # 伏笔
    final = 0
    plants = table(fe, "伏笔台账", ["编号", "伏笔", "埋设集", "提醒集", "回收集", "回收后改变了什么"])
    ids = set()
    for r in plants:
        tag = f"伏笔 {r['编号']}「{r['伏笔'][:12]}」"
        if r["编号"] in ids:
            errors.append(f"伏笔编号 {r['编号']} 重复")
        ids.add(r["编号"])
        a, mid, b = nums(r["埋设集"]), nums(r["提醒集"]), nums(r["回收集"])
        in_range(a + mid + b, tag)
        if not a:
            errors.append(f"{tag} 没写埋设集")
        if "续作" in r["回收集"]:
            continue
        if not b:
            errors.append(f"{tag} 没有回收；留给下一季就写「续作」")
            continue
        if a and b[0] < a[0]:
            errors.append(f"{tag} 第{b[0]}集回收，早于第{a[0]}集埋设")
        elif a and b[0] - a[0] < 2:
            notes.append(f"{tag} 埋下后太快就收，更像本集铺垫")
        if a and any(x <= a[0] or x >= b[-1] for x in mid):
            notes.append(f"{tag} 的提醒集不在埋设和回收之间")
        if r["回收后改变了什么"] in NONE:
            errors.append(f"{tag} 没写回收后改变了什么")
        final += b[-1] == total
    kept = sum("续作" in r["回收集"] for r in plants)
    if kept > 2:
        notes.append(f"有 {kept} 条伏笔留给续作，本季会显得没讲完")
    if len(plants) >= 4 and final > len(plants) / 2:
        notes.append(f"{len(plants)} 条伏笔有 {final} 条堆在最后一集收，考虑提前几条")

    # 秘密
    if has(fe, "秘密表"):
        for r in table(fe, "秘密表", ["编号", "秘密", "为什么瞒着", "观众知道集", "揭开集", "谁受伤"]):
            tag = f"秘密 {r['编号']}「{r['秘密'][:12]}」"
            a, b = nums(r["观众知道集"]), nums(r["揭开集"])
            in_range(a + b, tag)
            if not b and "续作" not in r["揭开集"]:
                errors.append(f"{tag} 没写哪一集揭开")
            if a and b and a[0] > b[0]:
                errors.append(f"{tag} 角色第{b[0]}集就揭开了，观众第{a[0]}集才知道")
            for c in ("为什么瞒着", "谁受伤"):
                if r[c] in NONE:
                    errors.append(f"{tag} 没写「{c}」")
    else:
        notes.append("没有秘密表。靠人物关系吸引人的作品，建议用信息差（见 hooks.md）")

    # 钩子
    if has(fe, "钩子表"):
        hooks = {}
        for r in table(fe, "钩子表", ["集", "集尾钩", "类型", "观众会问", "回答集"]):
            n = nums(r["集"])
            if len(n) != 1:
                errors.append(f"钩子表：集号「{r['集']}」应当是一个数字")
                continue
            n = n[0]
            in_range([n], "钩子表")
            hooks[n] = r["类型"]
            if r["集尾钩"] in NONE:
                errors.append(f"第{n}集没有集尾钩；安静收尾就写余味型")
            ans = nums(r["回答集"])
            in_range(ans, f"第{n}集的集尾钩")
            if ans and ans[0] < n:
                errors.append(f"第{n}集的集尾钩写着第{ans[0]}集回答，时间倒了")
            elif not ans and "续作" not in r["回答集"] and "余味" not in r["类型"] and n != total:
                errors.append(f"第{n}集的集尾钩没写哪一集回答")
        gap = [n for n in range(1, total + 1) if n not in hooks]
        if hooks and gap:
            errors.append(f"钩子表缺第 {'、'.join(map(str, gap))} 集")
        for n in sorted(hooks):
            if hooks[n] and hooks[n] == hooks.get(n + 1) == hooks.get(n + 2):
                notes.append(f"第{n}到{n + 2}集的集尾钩都是「{hooks[n]}」，会腻")
        if total >= 8 and hooks and not any("余味" in t for t in hooks.values()):
            notes.append("整季没有一集用余味收尾，观众没有喘气的地方")
    else:
        notes.append("没有钩子表（见 hooks.md）")

    # 歌曲
    fs = root / "07-乐队与歌曲.md"
    if fs.is_file():
        songs = table(fs, "歌曲表", ["歌", "首次出现集", "再次出现集", "意思怎么变"])
        for r in songs:
            a, b = nums(r["首次出现集"]), nums(r["再次出现集"])
            in_range(a + b, f"歌曲「{r['歌']}」")
            if a and any(x < a[0] for x in b):
                errors.append(f"歌曲「{r['歌']}」再次出现早于首次出现")
        if songs and not any(len(nums(r["首次出现集"]) + nums(r["再次出现集"])) >= 3 for r in songs):
            notes.append("没有一首歌出现过三次，主打歌的分量可能不够")

    # 人物设定图
    fd = root / "06-人物设定图.md"
    if fd.is_file():
        design = fd.read_text("utf-8-sig")
        for c in cast:
            if not has(fd, re.escape(c)):
                notes.append(f"人物设定图里没有「{c}」")
        colors = re.findall(r"代表色\**\s*[：:].*?(#[0-9A-Fa-f]{6})", design)
        for c in sorted({c.upper() for c in colors if [x.upper() for x in colors].count(c.upper()) > 1}):
            notes.append(f"有两个角色的代表色都是 {c}")

    # 能力
    if fp.is_file():
        for r in table(fp, "能力表", ["能力", "使用者", "不能做什么", "代价", "首次展示集", "关键使用集"]):
            tag = f"能力「{r['能力']}」"
            for c in ("不能做什么", "代价"):
                if r[c] in NONE:
                    errors.append(f"{tag} 没写「{c}」")
            a, b = nums(r["首次展示集"]), nums(r["关键使用集"])
            in_range(a + b, tag)
            if not a:
                errors.append(f"{tag} 没写首次展示集")
            elif b and b[0] < a[0]:
                errors.append(f"{tag} 第{b[0]}集关键使用，第{a[0]}集才展示")
            elif b and b[0] == a[0]:
                notes.append(f"{tag} 第一次展示就拿来解决关键问题，像临时编的")

    # 登场图
    if cast and eps:
        print("登场图（●出场 ○仅回忆等 ·没出现）")
        print("  集  " + " ".join(f"{n:>2}" for n in range(1, total + 1)))
        for c in cast:
            row = " ".join({None: " ·", False: " ●", True: " ○"}[seen[c].get(n)] for n in range(1, total + 1))
            print(f"      {row}  {c}")
    print(f"\n错误 {len(errors)} 个")
    for e in errors:
        print("  ✗", e)
    print(f"提醒 {len(notes)} 个")
    for n in notes:
        print("  !", n)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
