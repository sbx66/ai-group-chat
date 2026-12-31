# 镜头图鉴

由 `python3 scripts/shotlib.py --markdown` 生成；改镜头请改 `scripts/shotlib.py`，再重新生成。
每个机位的实际样子见 `assets/catalog.png`（给用户挑镜头时直接发这张图）。

机位名后面可加 `_left` / `_right` 指定拍角色自己的左侧/右侧，例如 `front34_left`。不写就自动选不越轴的一侧。
镜头里明写的参数会盖过机位默认值：`{"view": "low", "lens": 18, "el": -35}`。

## 机位 `view`

### 水平方向

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `front` | 正面 | 正面 / front | 50mm / BU | 直面观众、宣言、坦白；太多会呆板 |
| `front34` | 斜侧前 45° | 斜め前 / 3/4 front | 50mm / BU | 最安全的默认机位，脸有立体感 |
| `side` | 正侧面 | 真横 / profile | 50mm / BU | 犹豫、对峙、各走各路 |
| `back34` | 斜后方 | 斜め後ろ / 3/4 back | 50mm / BU | 不让看清表情，留悬念 |
| `back` | 背面 | 背中 / back | 50mm / BU | 离开、孤独、面对大场景 |

### 垂直方向

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `eye` | 平视 | 目高 / eye level | 50mm / BU | 平等、客观 |
| `high` | 俯视 | フカン / high angle | 35mm / BU | 弱小、被动、被审视 |
| `high_steep` | 大俯视 | 大フカン / steep high | 28mm / FS | 无助、孤立、交代站位 |
| `top` | 正上方俯拍 | 真俯瞰 / bird's eye | 35mm / FS | 命运感、把人变成图案 |
| `low` | 仰视 | アオリ / low angle | 28mm / WS | 气势、决心、压迫 |
| `low_steep` | 大仰视 | 大アオリ / steep low | 18mm / KS | 英雄登场、威压、天空做背景 |
| `worm` | 虫视（贴地仰拍） | 虫瞰 / worm's eye | 14mm / FS | 极端压迫、巨大感 |
| `ground` | 贴地平视 | ローポジ / ground level | 22mm / FS | 脚步、奔跑、街道纵深 |
| `under_floor` | 透明地板（从脚下往上） | 床下アオリ / glass floor | 20mm / FS | 现实里拍不到的角度，MV 炫技 |

### 倾斜与变形

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `dutch` | 荷兰角（画面倾斜） | 斜め構図 / dutch angle | 28mm / BU | 不安、失控、关系歪了 |
| `dutch_heavy` | 大荷兰角 | 大斜め / heavy dutch | 20mm / KS | 崩溃、战斗、LIVE 高潮 |
| `fisheye` | 鱼眼 | 魚眼 / fisheye | 14mm / KS | 精神扭曲、猫眼、搞怪 |
| `wide_perspective` | 广角夸张透视 | 広角・オーバーパース / forced perspective | 15mm / KS | 伸手、出拳、乐器冲向镜头 |
| `tele_flat` | 长焦压缩 | 望遠 / telephoto compression | 135mm / BU | 心事、偷看感、背景虚化贴近 |
| `shaft` | 回头仰脸（シャフ度） | シャフ度 / Shaft head tilt | 70mm / CU | 挑衅、神秘、台词有刺 |

### 人物关系

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `ots` | 过肩 | 肩ナメ / over the shoulder | 50mm / BU | 对话主力，交代两人位置 |
| `two_shot` | 双人侧面对峙 | 2ショット / two shot | 50mm / WS | 距离就是关系 |
| `group` | 群像 | 集合 / group shot | 35mm / FS | 全员同框，交代站位 |
| `foreground_blur` | 前景虚化人物 | ナメ / dirty foreground | 50mm / WS | 被隔开、旁听、偷看 |

### 谁在看

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `pov` | 第一人称主观 | 主観 / POV | 28mm / BU | 让观众变成角色本人 |
| `pov_down` | 低头看自己 | うつむき主観 / looking down POV | 18mm / BU | 不敢看人、内向、自责 |
| `surveillance` | 定点监控 | 定点・隠しカメラ / fixed hidden camera | 16mm / BU | 偷窥一样的客观；整场不换机位更难受 |
| `door_frame` | 框中框（门缝/窗框） | フレーム内フレーム / frame in frame | 40mm / FS | 困住、旁观、秘密 |
| `bars` | 栏杆/障碍物遮挡 | 遮蔽物ナメ / shooting through | 60mm / WS | 隔阂、牢笼、实相寺式构图 |

### 身体局部

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `eyes` | 眼睛大特写 | 目アップ / eyes | 85mm / EYE | 动摇、下决心的瞬间 |
| `hands` | 手部特写 | 手元 / hands | 70mm / hands | 嘴上不说，手在说 |
| `feet` | 脚部特写 | 足元 / feet | 50mm / feet | 停步、犹豫、两人的距离 |
| `mouth` | 嘴部特写 | 口元 / mouth | 85mm / mouth | 关键台词、谎话、喘息 |
| `instrument` | 乐器/手指特写 | 楽器寄り / instrument insert | 40mm / handL | LIVE 卡点插入镜头 |

### 构图与光

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `negative_space` | 大留白 | 余白 / negative space | 35mm / LS | 孤独、话没说完 |
| `back_to_edge` | 视线贴边（反常规留白） | 逆余白 / short-siding | 70mm / BU | 没有退路、钻牛角尖 |
| `symmetry` | 中心对称 | シンメトリー / symmetry | 24mm / LS | 仪式感、压抑、神圣 |
| `silhouette` | 逆光剪影 | 逆光シルエット / silhouette | 35mm / FS | 看不见脸的决意、落幕 |
| `mirror` | 镜中人 | 鏡 / mirror | 50mm / WS | 两个自己；第一人称段落里露脸 |
| `sky` | 空镜（天空/电线杆） | 空舞台・BGオンリー / pillow shot | 24mm / BU | 换气、时间流逝、话题转折 |

### 舞台 LIVE

| view | 中文 | 行业叫法 | 默认焦距/景别 | 什么时候用 |
|---|---|---|---|---|
| `audience` | 观众席仰拍 | 客席見上げ / from the crowd | 24mm / FS | 观众的位置，热量感 |
| `stage_back` | 舞台背后看观众 | ステージ奥から / from upstage | 24mm / FS | 乐手的位置，面对灯海 |
| `crane_top` | 摇臂大俯冲 | クレーン / crane shot | 24mm / FS | 副歌进入、开场 |

## 运镜 `move`

| move | 中文 | 行业叫法 | 默认幅度 | 什么时候用 |
|---|---|---|---|---|
| `FIX` | 固定 | FIX | — | 默认。静才显得动 |
| `TU` | 推近 | T.U / dolly in | 0.35 | 走进内心、压力上升 |
| `TB` | 拉远 | T.B / dolly out | 0.6 | 抽离、孤立、揭示环境 |
| `ZOOM_IN` | 变焦推近 | ズーム / zoom in | 0.4 | 偷窥感、纪录片感（透视不变） |
| `CRASH` | 急推 | クイックT.U / crash zoom | 0.6 | 震惊、搞笑、发现 |
| `PAN` | 横摇 | PAN | 28 | 介绍环境、从 A 看到 B |
| `WHIP` | 甩镜 | クイックPAN / whip pan | 75 | 快速切换注意力、遮剪辑点 |
| `TILT_UP` | 上摇 | 縦PAN / PAN UP | 26 | 从脚看到脸、登场 |
| `TILT_DOWN` | 下摇 | PAN DOWN | 26 | 泄气、发现脚边的东西 |
| `TRIPLE` | 三连摇 | 三回PAN（出崎統） | 12 | 决定性瞬间重复三次，每次更近 |
| `TRACK` | 平移 | 横移動・トラック / truck | 0.9 | 视差、经过、擦肩 |
| `FOLLOW` | 跟拍 | フォロー / 付けPAN | — | 跟着走路或奔跑的人（要配合 walk） |
| `CRANE_UP` | 升 | クレーンUP / crane up | 1.6 | 收尾、放飞、看到全貌 |
| `CRANE_DOWN` | 降 | クレーンDOWN / crane down | 1.8 | 开场、从世界落到人 |
| `ORBIT` | 环绕 | 回り込み / orbit | 70 | 3D 最大的优势；情绪爆发、LIVE 主唱 |
| `DOLLY_ZOOM` | 滑动变焦 | ドリーズーム / dolly zoom | 0.55 | 背景变形而人不变：眩晕、真相砸下来 |
| `ROLL` | 旋转倾斜 | ロール / camera roll | 24 | 世界在歪掉 |
| `HANDHELD` | 手持 | 手ブレ / handheld | 1.0 | 吵架、慌乱、纪录片 |
| `SHAKE` | 画面震动 | 画面動 / screen shake | 1.0 | 撞击、鼓点、大喊 |
| `RACK` | 移焦 | ピン送り / rack focus | — | 注意力从前面的人移到后面的人 |

## 景别 `size`

| size | 中文 | 画面高 ÷ 身高 | 说明 |
|---|---|---|---|
| `EYE` | 眼部特写 | 0.085 | 只有眼睛 |
| `ECU` | 大特写 | 0.15 | 半张脸，情绪顶点 |
| `CU` | 特写 | 0.25 | 一张脸 |
| `BU` | 近景/胸像 | 0.43 | 头到胸，对话主力 |
| `WS` | 中景/腰部 | 0.62 | 头到腰，带手势 |
| `KS` | 中远景/膝部 | 0.86 | 头到膝，带动作 |
| `FS` | 全景 | 1.22 | 整个人 |
| `LS` | 远景 | 2.6 | 人和环境 |
| `ELS` | 大远景 | 6.0 | 环境压过人 |

## 特效 `fx`

`fisheye` 鱼眼变形、`cctv` 监控画面、`flare` 入射光/光斑、`letterbox` 电影黑边、`speedlines` 集中线、`impact` 黑白冲击帧、`harmony` 止め絵（定格手绘感）、`vignette` 暗角、`memory` 回忆色（泛白褪色）

## 转场 `transition`

`CUT` 直接切、`OL` 叠化、`FI` 淡入、`FO` 淡出、`WO` 白场淡出、`MATCH` 动作/形状匹配剪辑、`WIPE` 划像（可用前景人物遮过）、`J` 下一场声音先进来、`L` 上一场声音拖过来、`SMASH` 强反差硬切
