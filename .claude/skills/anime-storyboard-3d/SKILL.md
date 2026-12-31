---
name: anime-storyboard-3d
description: 3D 动漫分镜（三渲二 / 赛璐璐，MyGO!!!!!、Ave Mujica 那种味道）：全自动导演。丢一段剧情、台词或小说片段进来，自动分析情绪和人物强弱、决定每个镜头放哪里怎么拍，在 Blender 里搭小人、摆相机、渲染、自己审片重拍，交出分镜图、分镜表 PDF、动态分镜视频和可编辑的 .blend 工程。内置 40 多种机位（俯视、仰视、左右侧、背面、过肩、第一人称、荷兰角、鱼眼、监控、剪影、分屏等）和 20 种运镜。只要用户提到分镜、镜头、机位、视角、运镜、絵コンテ、storyboard、previz、Blender 摄像机、演唱会/LIVE 镜头、动漫构图，或者说“这段怎么拍”“把这段做成动画分镜”“自动分析一下怎么拍”“镜头太平了”“要花里胡哨一点”，就用这个技能，即使没说“分镜”两个字。
---

# 3D 动漫分镜

用户多半不懂行话，说的是感觉。你当导演：把感觉翻成镜头，渲染出来给他看，再用大白话解释。看得见的图比术语有用，所以尽快出图。

## 流程（默认：全自动）

用户丢来剧情，就一路做到出片，中途不停下来问。

1. **翻译需求**：用一两句话写出专业版任务（情绪、场景、时长、参考风格），术语后面跟大白话，然后直接做。没给剧情就自己编一段原创小戏。
2. **读剧情，拆节拍**：读 `references/auto-director.md`，写 `beats.json`。这一步是你的活，也最影响成片：谁在瞒什么、哪里是最高点、谁先绷不住。从 `examples/auto_rooftop.json`（剧情）、`auto_live.json`（演唱会）、`auto_two_scenes.json`（多场戏）改起最快。
3. **开拍**：`python3 scripts/auto.py beats.json 输出目录`。选镜头、审片、重拍、出分镜表和视频都在里面。没有显卡时视频很慢，放后台跑：先加 `--no-video --res 480 --samples 4` 出图，满意了再出视频。
4. **亲自看图**：打开 `overview.png` 逐格看，再对照 `director_notes.md`：情绪对不对、主角清不清楚、故事只看图能不能懂。脚本查得出遮挡，查不出难看。不行就改节拍重跑，或 `--swap 5` 只换第 5 格。
5. **交付**：给 `overview.png`、`storyboard.pdf`、`storyboard.blend`（多场戏每场一个）、`animatic.mp4`，用大白话讲两三个关键镜头为什么这么拍。告诉他“第几格不喜欢直接说，我只换那一格”。

## 手动模式

用户要逐镜指定，或想精修时，自己写 `shots.json`：

1. 选镜头：`references/directing.md`（按感觉找镜头、底线、节奏），全部名字在 `references/shots.md`。要 MyGO 味读 `references/mygo-style.md`。
2. 从 `examples/drama_classroom.json` 或 `examples/live_chorus.json` 改起，格式见下。
3. 体检：`python3 scripts/check_shots.py shots.json`。错误必须改；提醒要判断，故意的就在该镜头写 `"ok": "理由"`。
4. 渲染：`python3 scripts/run.py shots.json 输出目录`，加 `--animatic` 出视频，`--only 3,5` 只渲那几格（换个输出目录，免得总表只剩这几格）。

用户只想挑镜头或学镜头时，直接发 `assets/catalog.png`，不用渲染。

环境问题、用他自己的模型、调材质：读 `references/blender.md`。

## shots.json

```json
{
  "title": "放学后", "aspect": "16:9", "fps": 24,
  "set": "classroom", "mood": "dusk",
  "characters": [
    {"id": "小澄", "hair": "#8f93a8", "eyes": "#c47a4a", "hairstyle": "bob", "height": 1.54, "pos": [-0.75, 0], "face": "阿凛"},
    {"id": "阿凛", "hair": "#2f3350", "hairstyle": "long", "height": 1.64, "pos": [0.75, 0], "face": "小澄"}
  ],
  "shots": [
    {"view": "ots", "target": "阿凛", "dur": "3+00", "dialogue": "阿凛：“你到底想不想继续？”", "why": "观众站在小澄这边挨问"},
    {"view": "low", "target": "阿凛", "size": "BU", "move": "TU", "dur": 2, "chars": {"阿凛": {"expr": "shout"}}}
  ]
}
```

**整体**：`set` = studio / classroom / street / room / rooftop / stage / none。`mood` = day / dusk / night / rain / stage。

**角色**：
- `pos` 单位是米。`face` 写角度（0 = 朝向默认镜头，90 = 朝画面右边）或另一个角色的 id。对话站位相距 1.2–1.6 米比较好拍。
- `pose` = stand look_down look_up look_back head_tilt look_hands hands_chest cry walk run jump sit crouch kneel bow reach point arms_open sing guitar drums keys。
- `expr` = neutral smile sad cry shout sing angry shock closed smirk。`hairstyle` = short bob long twin pony ahoge。
- 还可以写 `accent`（领结和乐器颜色）、`outfit_color`、`outfit`（pants 默认 / skirt）。

**镜头**：

| 字段 | 说明 |
|---|---|
| `view` | 机位名，只有它是必需的 |
| `target` | 拍谁。过肩镜头可加 `over`（从谁肩后），主观镜头加 `eye`（谁的眼睛） |
| `size` | 景别：EYE ECU CU BU WS KS FS LS ELS，从眼睛到大远景 |
| `move` / `amount` / `from` | 运镜、幅度、从 left 还是 right 开始。写的构图是运镜的终点；`TB`、`CRANE_UP`、`ROLL` 则是起点 |
| `lens` `el` `az` `roll` | 焦距、仰俯（正数 = 从上往下拍）、方位、倾斜，用来微调 |
| `dur` | `"3+12"` 或秒数 |
| `chars` | 只在这一镜改某人的 `pose` `expr` `pos` `face` `walk`（`[x, y]` 米，镜头内走多远） |
| `cast` | 这一镜出现谁，默认所有人 |
| `fx` | fisheye cctv flare letterbox speedlines impact harmony vignette memory |
| `split` | 分屏，写成几个小镜头的列表 |
| `dof` | true = 背景虚化 |
| `action` `dialogue` `se` `why` `transition` | 印在分镜表上的文字 |

`transition` 目前只印在分镜表上，视频里都是直接切；需要叠化、淡出时在剪辑软件里做。

## 分寸

- 角色用原创设计。可以学某部作品的镜头方法，不照抄整段分镜，不做成官方角色。
- 低机位不从裙底取景，见 `directing.md` 末尾。
- 说到“MyGO 就是这么拍的”，要分清制作方说的还是观众分析，来源在 `references/sources.md`。
