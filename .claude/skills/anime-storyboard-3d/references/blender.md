# Blender 实操

在 Blender 5.3.1（Python 包 `bpy`）上实测。脚本按 4.2 以上写了兼容分支，但 4.x 没有实测；通过 `blender -b` 命令行调用这条路也没有实测（当时的机器只能装 `bpy`）。出错先看输出目录的 `blender.log`。

## 装环境

- 用户电脑有 Blender：`run.py` 会自动找常见安装位置；找不到就设 `BLENDER=完整路径`。
- 没有 Blender 的机器：`pip install bpy pillow numpy`。`bpy` 对 Python 版本要求很死（5.3 对应 Python 3.13），建议单独建虚拟环境。
- Linux 服务器没显卡：EEVEE 报 `libEGL.so.1` 或 Vulkan 错误，就装 `libegl1 libgl1-mesa-dri mesa-vulkan-drivers libgles2`。能跑，但 480p 每张约 2–7 秒，视频要在后台渲染。这种软件驱动连续渲几百张会崩，`run.py` 每 60 张自动重开 Blender 接着渲；直接调用 `storyboard_blender.py` 就得自己加 `--budget` 和 `--resume`。
- 视频需要 `ffmpeg`。中文字体找不到时设 `STORYBOARD_FONT`。

## 产物怎么用

`storyboard.blend` 里每个镜头一台相机（在 `SB_Cameras` 集合），时间线上的标记绑定了相机，按空格就会自动切镜头。要手调：选中 `Cut3_low` 这样的相机，直接改位置或焦距。固定、推拉、平移、跟拍只有首尾两个关键帧，好改；环绕、手持这类是逐帧的，改 `amount` 重跑更省事。

## 用自己的模型

```json
{"id": "主角", "object": "Armature", "toon": true}
```

- `object` 是场景里的根物体名字（骨架或空物体）。位置、朝向、身高自动读取；模型必须面朝 -Y（Blender 默认正面），不是就加 `"face_offset": 90`。
- 配合 `--blend 场景.blend` 使用；场景已经搭好就写 `"set": "none"`，不会再生成地板、天空和灯。
- `toon: true` 会把材质换成两段式赛璐璐并加描边，只取原来的基础色或贴图。只改输出的 `storyboard.blend`，原文件不动。
- 自己的模型不会被摆姿势，`pose` / `expr` 只对替身小人有效。特写的取景按“头顶到脚底”的比例估算，头身比特别的角色要手动加 `fh` 或 `look_z`。

## 三渲二配方

1. 漫反射 → `Shader to RGB` → 常量（Constant）色阶 → 亮色/暗色 → 自发光。`Shader to RGB` 只有 EEVEE 支持；Cycles 分支改用“法线 · 光线方向”，没有投影。
2. 暗部不要只压黑，要染色：白天偏蓝紫，黄昏偏紫，夜里偏蓝。
3. 描边：实体化（Solidify）修改器 + 翻转法线 + 背面剔除的黑材质。远景加粗、近景变细，脚本按距离自动调。
4. 世界环境光关掉，只留一盏太阳光，角度（angle）设 0，影子边缘才是硬的。
5. 色彩管理的视图变换用 `Standard`。默认的 AgX 会把纯色洗灰。
6. 脸最容易穿帮：把脸的法线改成接近球面（数据传递修改器），或用手绘的脸部阴影贴图。《罪恶装备 Xrd》给每个角色单独的灯，不让场景光影响脸。[S16]

## 两帧一动

相机保持每帧都动，角色每两帧动一次。在图形编辑器选中角色的曲线，添加“步进插值”（Stepped Interpolation）修改器，步长 2；激烈动作用 1，平静用 3。

```python
from storyboard_blender import fcurves_of
for fc in fcurves_of(armature):
    m = fc.modifiers.new("STEPPED"); m.frame_step = 2
```

## 容易踩的坑

- Blender 5 起没有 `action.fcurves`，要走 `layers → strips → channelbags`。脚本里的 `fcurves_of()` 两种都兼容。
- EEVEE 的内部名字：4.2–4.5 是 `BLENDER_EEVEE_NEXT`，5.0 起是 `BLENDER_EEVEE`。
- 时间线标记绑了相机后，`scene.camera = X` 会在换帧时被覆盖。渲染单张前先解绑。
- 垂直往下拍时“画面上方”没有定义，相机会乱转。脚本用角色朝向来定。
- 仰拍时相机会钻到地下。求解器会自动换广角，再不够就减小仰角，并给出提醒。
