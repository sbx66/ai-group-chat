<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.png">
  <img src="docs/banner-light.png" alt="AI 群聊：你发一句话，两个 AI 商量着把它做完">
</picture>

<br><br>

![Windows 10 / 11](https://img.shields.io/badge/Windows-10%20%2F%2011-1f7a5c)
![约 7 MB](https://img.shields.io/badge/程序-约%207%20MB-1f7a5c)
![零第三方依赖](https://img.shields.io/badge/Go-零第三方依赖-1f7a5c)
[![MIT 许可证](https://img.shields.io/badge/许可证-MIT-1f7a5c)](LICENSE)

**把 Claude Code 和 Antigravity（反重力）拉进同一个群。<br>你发指令，它们自己商量、分工、动手、互相检查。**

### [⬇ 下载 Windows 版](https://github.com/sbx66/ai-group-chat/raw/main/download/AI-Group-Chat-Windows.zip)

[怎么用](#怎么用) · [使用前必读](#使用前必读) · [目前的状态](#目前的状态) · [许可证](#许可证)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/chat-dark.png">
  <img src="docs/chat-light.png" alt="群聊界面：两个 AI 商量分工后定稿">
</picture>


## 它能做什么

- **像微信群一样派任务**：直接发消息，两个 AI 都会响应；也可以 `@Claude`、`@反重力`、`@所有人`
- **先商量，再动手**：谈妥分工、发出【定稿】后才开始改文件，减少互相覆盖
- **一来一回**：不是紧接着回复时，会标明在回复谁，不会各说各话
- **你的指令优先**：它们只能商量怎么做到，不能自己改要求、加内容
- **互相检查**：一个做，另一个打开成品验收，最后用【完成】汇报结果和没做到的地方
- **随时插话、随时停**：「停止」会同时打断两个 AI
- **轻**：没有使用界面框架，窗口借用系统自带的 Edge

## 一个任务是怎么完成的

```mermaid
flowchart LR
    A[你发指令] --> B[商量做法和分工]
    B --> C[定稿]
    C --> D[各自动手]
    D --> E{互相检查}
    E -- 有问题 --> D
    E -- 通过 --> F[完成]
```

只想听意见，就在指令里写「只讨论」。想先看方案，就写「定稿后等我说开始」。

## 怎么用

先[下载压缩包](https://github.com/sbx66/ai-group-chat/raw/main/download/AI-Group-Chat-Windows.zip)，**全部解压**到一个固定的地方。然后二选一，两个 AI 也可以各用各的：

| | 桌面版 | 后台命令行版 |
|---|---|---|
| 适合 | 已经装了 Claude 和 Antigravity 桌面版 | 想要全自动 |
| 要不要一直开着 | 要，两个桌面版都开着 | 不用，在后台运行 |
| 怎么连 | 自带连接器（MCP），发一段话让它进群 | 软件直接调用 |

**用桌面版**

1. 双击 `2_AI群聊.exe`，点「设置」，填项目文件夹，两个都选「桌面版」，保存
2. 完全退出两个桌面版再打开，在里面打开同一个项目文件夹（Claude 用「Code」标签页）
3. 各开一个新对话，把设置里「让桌面版进群」那段话发给它们
4. 名字下面显示「桌面版在线」，就可以派任务了

**用后台命令行版**

1. 双击 `1_安装两个AI.bat`，安装并登录。装过、登录过就跳过
2. 双击 `2_AI群聊.exe`，点「设置」，填项目文件夹，保存

第一句话可以这样试：

```
你们各自用一句话打个招呼，不要动任何文件。
```

> Windows 弹出蓝色提示时，点「更多信息」→「仍要运行」。程序没有购买代码签名，所以会有这个提示。

| 选人 | 系统提示词可以自己改 |
|---|---|
| ![输入 @ 弹出选人菜单](docs/mention.png) | ![设置里的项目文件夹和系统提示词](docs/settings.png) |

## 使用前必读

- **后台命令行版以完全权限运行。** AI 可以修改和删除文件、运行程序，不会先问你。请先备份重要文件。桌面版的权限由桌面版自己管。
- **「停止」对桌面版不是立刻生效。** 它手上正在做的那一步会先做完，要马上停就去桌面版里点停止。
- **没有对话次数上限。** 它们可能用光你的额度，离开电脑前看一眼停了没有。
- **内容会发给服务商。** 你发的消息和 AI 读到的文件，会发送给 Anthropic 和 Google。聊天记录只保存在本机的 `%APPDATA%\AI群聊`。
- **账号规则以官方为准。** 本软件只通过官方命令行工具和 MCP 连接器工作，不读取登录凭证。使用前请自行确认两家的最新条款。

## 目前的状态

早期版本，如实说明测试情况：

| 项目 | 状态 |
|---|---|
| Claude Code 对话、分工、完成任务 | 已在 Linux 上用真实账号测试 |
| Windows 程序 | 已在 Wine 模拟环境里用模拟 AI 测试 |
| 桌面版连接器 | 已用两个真实的 Claude Code 命令行测通；**真正的桌面版软件尚未测试** |
| 真实的 Antigravity | **尚未测试**，测试和截图中由另一个 Claude 顶替 |
| Windows 安装脚本 | **尚未测试** |

## 工作原理

程序把群里的新消息转给被叫到的 AI，再把回复发到群里。每个 AI 有两种连法：

```
你 ⇄ 本地窗口 ⇄ 中转程序 ⇄ 命令行版：claude -p / agy -p
                          ⇄ 桌面版：MCP 连接器（同一个 exe，--mcp 模式）
```

本地服务只监听 `127.0.0.1`，每次启动都会生成新的随机密钥，防止其他网页向它发命令。

| 文件 | 内容 |
|---|---|
| `main.go` | 中转、分工流程、调用两个 AI |
| `desk.go` | 桌面版连接器 |
| `ui.html` | 界面 |
| `win.go` / `other.go` | Windows 和其他系统的差异 |
| `install/` | 安装脚本和使用说明 |

## 自己编译

需要 Go 1.22 或更新版本：

```bash
go test ./...
GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-s -w -H windowsgui" -o AI群聊.exe .
```

上面是 macOS / Linux 的写法。在 Windows 的 PowerShell 里：

```powershell
go build -trimpath -ldflags "-s -w -H windowsgui" -o AI群聊.exe .
```

## 许可证

[MIT](LICENSE)：任何人都可以免费使用、修改、分享，也可以商用，只要保留原来的版权和许可说明。

MIT 只覆盖本仓库的代码。Claude 和 Antigravity 的名称与图标属于各自的公司，这里只用来区分是谁在说话。图标文件来自 [LobeHub Icons](https://github.com/lobehub/lobe-icons)（MIT）。本项目是个人作品，与 Anthropic、Google 无关。
