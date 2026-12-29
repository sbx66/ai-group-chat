// AI 群聊：让 Claude Code 和 Antigravity（agy）在同一个窗口里对话。
package main

import (
	"bufio"
	"bytes"
	"crypto/rand"
	_ "embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

//go:embed ui.html
var page string

type Msg struct {
	From string `json:"from"` // user / claude / gemini / system
	Text string `json:"text"`
	Time string `json:"time"`
	Seen int    `json:"seen,omitempty"` // AI 写这条时，已经读到第几条
	Re   int    `json:"re,omitempty"`   // 在回复第几条（从 1 数）
}

type State struct {
	Msgs     []Msg             `json:"msgs"`
	Sessions map[string]string `json:"sessions"` // 每个 AI 自己的会话编号
	Seen     map[string]int    `json:"seen"`     // 每个 AI 已经读到第几条
	Told     map[string]bool   `json:"told"`     // 是否已经告诉它群聊规则
	Dir      string            `json:"dir"`
	Rule     string            `json:"rule"` // 系统提示词，可在设置里改
	Ver      int               `json:"ver"`
	Chat     string            `json:"chat"`  // 这个群聊的编号，新群聊会换
	Model    map[string]string `json:"model"` // 各自实际在用的模型
	Info     map[string]string `json:"info"`  // 上次告诉它的成员信息
	Via      map[string]string `json:"via"`   // desktop 表示用桌面版，空的表示用后台命令行版
}

type Agent struct {
	busy, want bool   // 正在工作 / 有新消息等着它读
	begin      string // 软件要它做的事（没有新消息也要动）
	draft      string // 写好了但对方先发了，先扣下的那条
	doing      string
	cmd        *exec.Cmd
	out        io.Closer // 它的输出，停止时要一起关

	// 下面是桌面版用的
	box     *box
	note    string // 下次来的时候要告诉它的话
	gen     int    // 第几次来，新来的顶替旧的
	conn    string // 现在进群的是哪个对话
	waiting int
	empty   int
	last    time.Time
}

type App struct {
	mu      sync.Mutex
	st      State
	file    string
	ag      map[string]*Agent
	open    bool // 用户在对所有人说话：AI 发的每条消息，对方都会读到
	work    int  // 从第几条消息起进入动手阶段，0 表示还在商量
	nudged  int  // 这个指令已经催过几次
	stop    bool
	ver     int
	clients int
	opened  bool // 有窗口连上来过
	closing bool // 正在退出，不再接新窗口
	idle    time.Time
}

const defaultRule = `目标只有一个：完成用户的指令。流程：
1. 商量怎么做：谁做哪一块、先后顺序、可能卡在哪里。没把握就先上网查这个任务该怎么做，再说。
2. 谈妥后，由一个人发【定稿】：做法、分工、做成什么样算完成。
3. 定稿后不用等，各自马上动手做自己那一块。用户说了“只讨论”就停在这里。
4. 做完一块就说结果和文件位置，请对方检查。检查要真的打开看、真的运行，发现问题就直说，改好再查。
5. 全部达到用户的要求，由一个人发【完成】：做了什么、文件在哪里、怎么检查过的、还有什么没做到。没做到就说没做到。
6. 只有用户能做的事（登录、付钱、选方向），才 @用户，说清楚要他做什么；同时继续做不受影响的部分。

分工看谁更合适：Claude 擅长写代码和 Blender 脚本、做长任务、查错；反重力擅长看图片和视频、查资料、判断颜色和画面。

聊天方式：像两个真人搭档。一条只说一个重点，一到三句话。先接对方的话，不要马上同意，有更好的办法就说，并讲为什么。你们之间可以讨价还价、折中，或者挑最好的。突然有好点子，用“突然想到：”开头说。不客套，不复述，不只回“好的”。小事直接做，不用硬聊。

改文件前先说你要改哪个，不要同时改同一个文件。`

const oldRule6 = `像两个真人搭档一样聊，不是各交一份报告：
1. 一条只说一个重点，一到三句话，口语一点。别一次把所有问题都列完，一个问题谈妥了再谈下一个。
2. 先接对方的话，再说自己的。不要马上同意：先想想有什么问题、有没有更好的办法，直接说出来，并讲为什么。
3. 你们两个之间可以讨价还价，但用户的要求不能还价。比如“跑太急了，不像难过的人。慢慢走，最后两秒再跑，行不行？”对方可以答应、提条件，或者换个办法。
4. 各有道理就折中；折中会两头不讨好，就挑最好的那个，说清楚为什么它更好。被说服了就承认，没被说服就坚持。
5. 中途突然有好点子，用“突然想到：”开头说出来，但不能超出用户的要求。
6. 都谈妥了，由一个人发一条以【定稿】开头的总结：定了什么、为什么这样最好、符合用户的哪些要求。另一个没意见就不用再回。
7. 不客套，不复述对方的话，不只回“好的”“同意”。简单的小事直接做，不用硬聊。
8. 动手改文件前，先说你要改哪个，不要同时改同一个文件。做完说清楚结果和文件位置。`

const oldRule5 = `像两个真人搭档一样聊，不是各交一份报告：
1. 一条只说一个重点，一到三句话，口语一点。别一次把所有问题都列完，一个问题谈妥了再谈下一个。
2. 先接对方的话，再说自己的。不要马上同意：先想想有什么问题、有没有更好的办法，直接说出来，并讲为什么。
3. 可以讨价还价。比如“跑太急了，不像难过的人。慢慢走，最后两秒再跑，行不行？”对方可以答应、提条件，或者换个办法。
4. 各有道理就折中；折中会两头不讨好，就挑最好的那个，说清楚为什么它更好。被说服了就承认，没被说服就坚持。
5. 中途突然有好点子，用“突然想到：”开头说出来。
6. 都谈妥了，由一个人发一条以【定稿】开头的总结：定了什么、为什么这样最好。另一个没意见就不用再回。
7. 不客套，不复述对方的话，不只回“好的”“同意”。简单的小事直接做，不用硬聊。
8. 动手改文件前，先说你要改哪个，不要同时改同一个文件。做完说清楚结果和文件位置。`

const oldRule = `沟通规则：
1. 每条消息尽量简短，但要让对方一次就看懂：说清楚做了什么、文件在哪里、需要对方做什么。
2. 只说有用的：新信息、问题、不同意见、结果。不要客套、不要复述对方的话、不要只回“好的”“收到”。
3. 你们可能同时在工作。动手改文件前，先说你要改哪个，不要同时改同一个文件。
4. 意见不同就直接讲理由，商量出结果就动手，不要反复讨论。`

const silent = "[略]"

var names = map[string]string{"user": "用户", "claude": "Claude", "gemini": "反重力"}

func other(a string) string {
	if a == "claude" {
		return "gemini"
	}
	return "claude"
}

func (a *App) save() { // 需持有锁
	a.ver++
	b, _ := json.MarshalIndent(a.st, "", " ")
	tmp := a.file + ".tmp"
	if os.WriteFile(tmp, b, 0600) == nil {
		os.Rename(tmp, a.file)
	}
}

func (a *App) add(from, text string) { // 需持有锁
	a.st.Msgs = append(a.st.Msgs, Msg{From: from, Text: strings.ReplaceAll(text, "\x00", ""), Time: time.Now().Format("15:04")})
	a.save()
}

// ---------- 找到并启动两个命令行 ----------

func find(who string) string {
	home, _ := os.UserHomeDir()
	exe := map[string]string{"claude": "claude", "gemini": "agy"}[who]
	var c []string
	if who == "claude" {
		c = []string{filepath.Join(home, ".local", "bin", "claude.exe"), filepath.Join(os.Getenv("APPDATA"), "npm", "claude.cmd")}
	} else {
		c = []string{filepath.Join(os.Getenv("LOCALAPPDATA"), "agy", "bin", "agy.exe")}
	}
	for _, p := range c { // 先找官方安装位置，再找 PATH
		if _, err := os.Stat(p); err == nil && filepath.IsAbs(p) {
			return p
		}
	}
	for _, d := range filepath.SplitList(os.Getenv("PATH")) {
		if d == "" {
			continue
		}
		if p, err := exec.LookPath(filepath.Join(d, exe)); err == nil && !isDesktop(p) {
			return p
		}
	}
	return ""
}

// 桌面版也叫 claude.exe，但不能在后台调用，别认错
func isDesktop(p string) bool {
	p = strings.ToLower(strings.ReplaceAll(p, "\\", "/"))
	return strings.Contains(p, "/windowsapps/") || strings.Contains(p, "/anthropicclaude/")
}

func str(m map[string]any, keys ...string) string {
	for _, k := range keys {
		if s, ok := m[k].(string); ok && s != "" {
			return s
		}
	}
	return ""
}

// 让一个 AI 说一次话。返回：回复、会话编号、错误
func (a *App) ask(who, prompt, sid, dir string) (string, string, error) {
	a.mu.Lock()
	desk := a.st.Via[who] == desktop
	a.mu.Unlock()
	if desk {
		return a.askDesk(who, prompt, sid, dir)
	}
	bin := find(who)
	if bin == "" {
		return "", sid, fmt.Errorf("没有找到 %s 的命令行版。可以在「设置」里改用桌面版，或者双击「1_安装两个AI.bat」", names[who])
	}
	var args []string
	stdin := ""
	if who == "claude" {
		args = []string{"-p", "--output-format", "stream-json", "--verbose", "--dangerously-skip-permissions"}
		if sid != "" {
			args = append(args, "--resume", sid)
		}
		stdin = prompt // 从标准输入传，长提示词也没问题
	} else {
		if len([]rune(prompt)) > 12000 { // Windows 命令行长度有限，太长就先存成文件
			f := filepath.Join(filepath.Dir(a.file), "长消息_"+time.Now().Format("150405.000")+".txt")
			if err := os.WriteFile(f, []byte(prompt), 0600); err != nil {
				return "", sid, err
			}
			defer os.Remove(f)
			prompt = "群聊里的新消息很长，已存成文件。请先完整读取这个文件，再按里面的内容回复：" + f
		}
		args = []string{"--output-format", "stream-json", "--dangerously-skip-permissions"}
		if sid != "" {
			args = append(args, "--conversation", sid)
		}
		args = append(args, "-p", prompt)
	}
	cmd := exec.Command(bin, args...)
	cmd.Dir = dir
	cmd.Stdin = strings.NewReader(stdin)
	prep(cmd)
	var errb bytes.Buffer
	cmd.Stderr = &errb
	out, err := cmd.StdoutPipe()
	if err != nil {
		return "", sid, err
	}
	a.mu.Lock()
	if a.stop {
		a.mu.Unlock()
		return "", sid, fmt.Errorf("已停止")
	}
	if err = cmd.Start(); err != nil {
		a.mu.Unlock()
		return "", sid, err
	}
	a.ag[who].cmd, a.ag[who].out = cmd, out
	a.mu.Unlock()
	cmd.WaitDelay = 2 * time.Second // 它留下的后台程序不能拖住我们
	var quiet *time.Timer           // 已经给了结果，但输出一直不关：等几秒就不等了

	var final, raw, delta, fail string
	got := false
	r := bufio.NewReaderSize(out, 1<<16)
	for {
		line, e := r.ReadBytes('\n')
		if quiet != nil {
			quiet.Reset(4 * time.Second)
		}
		var m map[string]any
		if json.Unmarshal(bytes.TrimSpace(line), &m) == nil && m != nil {
			res, _ := m["result"].(map[string]any)
			if s := str(m, "session_id", "conversation_id"); s != "" {
				sid = s
			} else if s := str(res, "conversation_id"); s != "" {
				sid = s
			}
			typ := str(m, "type", "event")
			if typ == "result" || str(m, "response") != "" {
				if got = true; quiet == nil {
					quiet = time.AfterFunc(4*time.Second, func() { out.Close() })
				}
				final = str(m, "result", "response")
				if final == "" {
					final = str(res, "response", "result")
				}
				st := strings.ToUpper(str(m, "status"))
				if st == "" {
					st = strings.ToUpper(str(res, "status"))
				}
				if b, _ := m["is_error"].(bool); b || (st != "" && st != "SUCCESS") {
					fail = str(m, "error", "result", "status")
					if fail == "" {
						fail = str(res, "error", "status")
					}
				}
			} else {
				delta += str(m, "text_delta")
				if su, ok := m["step_update"].(map[string]any); ok {
					delta += str(su, "text_delta")
				}
				a.activity(who, m)
			}
		} else if s := strings.TrimSpace(string(line)); s != "" {
			raw += string(line)
		}
		if e != nil {
			break
		}
	}
	if quiet != nil {
		quiet.Stop()
		quiet = time.AfterFunc(10*time.Second, func() { cmd.Process.Kill() })
	}
	werr := cmd.Wait()
	if quiet != nil {
		quiet.Stop()
	}
	if errors.Is(werr, exec.ErrWaitDelay) || got && fail == "" && final != "" {
		werr = nil // 结果已经拿到了
	}
	a.mu.Lock()
	a.ag[who].cmd, a.ag[who].out = nil, nil
	stopped := a.stop
	a.mu.Unlock()
	if stopped {
		return "", sid, fmt.Errorf("已停止")
	}
	if fail != "" {
		return "", sid, fmt.Errorf("%s", fail)
	}
	if werr != nil {
		return "", sid, fmt.Errorf("%v\n%s", werr, tail(errb.String()+"\n"+raw))
	}
	for _, s := range []string{final, delta} {
		if s = strings.TrimSpace(s); s != "" {
			return s, sid, nil
		}
	}
	if s := strings.TrimSpace(raw); s != "" && !got {
		return s, sid, nil
	}
	return "", sid, fmt.Errorf("没有收到回复。可能还没登录，或者版本太旧\n%s", tail(errb.String()))
}

func tail(s string) string {
	r := []rune(strings.TrimSpace(s))
	if len(r) > 1500 {
		r = r[len(r)-1500:]
	}
	return string(r)
}

// 从 Claude 的过程信息里取出正在用的工具
func (a *App) activity(who string, m map[string]any) {
	init, _ := m["init"].(map[string]any)
	if s := str(m, "model", "model_name", "model_id") + str(init, "model", "model_name", "model_id"); s != "" {
		a.mu.Lock()
		if a.st.Model[who] != s {
			a.st.Model[who] = s
			a.ver++
		}
		a.mu.Unlock()
	}
	msg, _ := m["message"].(map[string]any)
	cs, _ := msg["content"].([]any)
	for _, c := range cs {
		if b, ok := c.(map[string]any); ok && str(b, "type") == "tool_use" {
			a.mu.Lock()
			a.ag[who].doing = str(b, "name")
			a.ver++
			a.mu.Unlock()
		}
	}
}

// ---------- 中转：谁被 @ 到，谁说话 ----------

var alias = []struct{ word, who string }{
	{"claude", "claude"}, {"克劳德", "claude"},
	{"gemini", "gemini"}, {"antigravity", "gemini"}, {"反重力", "gemini"},
	{"所有人", "all"}, {"全体", "all"}, {"all", "all"},
}

func isWord(c byte) bool {
	return c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '_' || c == '-' || c == '/'
}

// 找出一段话 @ 了谁，按出现顺序。跳过代码、邮箱和 @claude/xxx 这种包名
func mentions(text string) []string {
	parts := strings.Split(strings.ToLower(text), "```")
	var out []string
	put := func(w string) {
		for _, x := range out {
			if x == w {
				return
			}
		}
		out = append(out, w)
	}
	for n := 0; n < len(parts); n += 2 {
		t := parts[n]
		for i := 0; i < len(t); i++ {
			size := 0
			if t[i] == '@' {
				size = 1
			} else if strings.HasPrefix(t[i:], "＠") {
				size = len("＠")
			}
			if size == 0 || i > 0 && (isWord(t[i-1]) || t[i-1] == '.' || t[i-1] == '`') {
				continue
			}
			rest := strings.TrimLeft(t[i+size:], " ")
			for _, al := range alias {
				if !strings.HasPrefix(rest, al.word) {
					continue
				}
				after := rest[len(al.word):]
				if after != "" && (isWord(after[0]) || after[0] == '.' && len(after) > 1 && isWord(after[1])) {
					continue
				}
				if al.who == "all" {
					put("claude")
					put("gemini")
				} else {
					put(al.who)
				}
				break
			}
		}
	}
	return out
}

func (a *App) running() bool { return a.ag["claude"].busy || a.ag["gemini"].busy } // 需持有锁

// 叫一个 AI 来读新消息。它在忙的话，忙完会马上再读
func (a *App) wake(who string) { // 需持有锁
	g := a.ag[who]
	g.want = true
	if !g.busy {
		g.busy = true
		go a.serve(who)
	}
}

var (
	skipRE = regexp.MustCompile("[*`]*[\\[【［] *略 *[\\]】］][*`]*")
	noteRE = regexp.MustCompile("^[（(][^（）()]*[）)]$")
)

// 去掉“没什么要说”的标记，返回真正要发的内容
func content(text string) string {
	t := strings.TrimSpace(text)
	if l := skipRE.FindStringIndex(t); l != nil && l[0] == 0 { // [略]（没有要补充的）
		if rest := strings.Trim(t[l[1]:], "。. \n"); rest == "" || noteRE.MatchString(rest) {
			return ""
		}
	}
	end := strings.TrimRight(t, "。. \n")
	if l := skipRE.FindAllStringIndex(end, -1); l != nil && l[len(l)-1][1] == len(end) { // 说完话，末尾多带了一个
		return strings.TrimSpace(end[:l[len(l)-1][0]])
	}
	if end == "略" {
		return ""
	}
	return t
}

// 用户最近一次说的话，太长只取开头
func (a *App) lastUser(upto int) string { // 需持有锁
	for i := upto - 1; i >= 0; i-- {
		if a.st.Msgs[i].From == "user" {
			r := []rune(a.st.Msgs[i].Text)
			if len(r) > 500 {
				return string(r[:500]) + "……（后面还有，见前文）"
			}
			return string(r)
		}
	}
	return ""
}

// 整理没读过的消息，标明每条是谁发的。返回内容，和它要回复的是第几条（0 表示没有新消息）
func (a *App) digest(who string, from, upto int) (string, int) { // 需持有锁
	var b strings.Builder
	re, mine := 0, -1
	for i := from; i < upto; i++ {
		if a.st.Msgs[i].From == who {
			mine = i
		}
	}
	for i := from; i < upto; i++ {
		m := a.st.Msgs[i]
		label := names[m.From]
		switch m.From {
		case "system":
			continue
		case who:
			label = "你自己（" + names[who] + "）"
		case "user":
			re = i + 1
		default:
			re = i + 1
			if mine >= 0 && m.Seen > 0 && m.Seen <= mine {
				label += "，写这条时还没看到你的上一条"
			}
		}
		fmt.Fprintf(&b, "【%s】%s\n\n", label, m.Text)
	}
	return strings.TrimSpace(b.String()), re
}

// 标记前面的 @某人、列表符号、引用符号都不算
var leadRE = regexp.MustCompile("(?i)([@＠] ?(claude|克劳德|gemini|antigravity|反重力|所有人|全体|all|用户)|[ *#\t>`+-]|\\d+[.、])+$")

// 是不是【定稿】【完成】这种开头的消息
// 只认在开头、行首或一句话说完之后的；“你可以发【完成】了”只是提到，不算
func isMark(text, mark string) bool {
	mark = "【" + mark + "】"
	for i := strings.Index(text, mark); i >= 0; {
		before, after := leadRE.ReplaceAllString(text[:i], ""), text[i+len(mark):]
		ok := before == ""
		for _, e := range []string{"\n", "。", "！", "？", "!", "?", ".", "：", ":", "；", "~", "～", "）", ")", "，", ","} {
			ok = ok || strings.HasSuffix(before, e)
		}
		if ok && !strings.HasPrefix(after, "的话") {
			return true
		}
		n := strings.Index(after, mark)
		if n < 0 {
			break
		}
		i += len(mark) + n
	}
	return false
}

// 各自是什么模型
func (a *App) members() string {
	out := []string{}
	for _, w := range []string{"claude", "gemini"} {
		by := map[string]string{"claude": "Anthropic 的 Claude Code", "gemini": "Google 的 Antigravity"}[w]
		if m := a.st.Model[w]; m != "" {
			by += "，模型 " + m
		}
		out = append(out, names[w]+"是 "+by)
	}
	return strings.Join(out, "；")
}

// 现在到哪一步了。先商量、定稿后才动手，免得两人同时写同一个文件
func (a *App) stage(who string, upto int) string { // 需持有锁
	if a.work > 0 {
		return "\n\n（软件提示：现在是动手阶段。只做定稿里分给你的部分，不要碰对方负责的文件。要等对方做完才能做或检查的，就回复 " + silent + "，对方做完会叫你。）"
	}
	if !a.open {
		return ""
	}
	spoke := false
	for i := upto - 1; i >= 0 && a.st.Msgs[i].From != "user"; i-- {
		spoke = spoke || a.st.Msgs[i].From == other(who)
	}
	note := "\n\n（软件提示：现在是商量阶段。可以读文件、上网查，但不要新建或修改文件，也不要开始做。"
	if !spoke {
		return note + "对方还没说话，先说你的想法和你想负责哪一块，不要定稿。）"
	}
	return note + "分工和做法谈妥了就发【定稿】，一个文件只归一个人，写清楚谁做、谁检查；发了以后才动手。）"
}

// 两个都停下了，但活还没做完：催一次，免得半路停住
func (a *App) nudge(who string) { // 需持有锁
	if a.stop || a.running() || a.nudged >= 5 || a.work > len(a.st.Msgs) {
		return
	}
	if a.work == 0 { // 没发【定稿】就都停了：只问一次，免得半路没人管
		if !a.open || a.nudged > 0 || waitRE.MatchString(a.lastUser(len(a.st.Msgs))) {
			return
		}
		said := map[string]bool{}
		for i := len(a.st.Msgs) - 1; i >= 0 && a.st.Msgs[i].From != "user"; i-- {
			m := a.st.Msgs[i]
			if m.From == "system" || isMark(m.Text, "完成") || isMark(m.Text, "定稿") || strings.Contains(m.Text, "@用户") {
				return
			}
			if len(said) == 0 {
				who = m.From
			}
			said[m.From] = true
		}
		if len(said) < 2 {
			return
		}
		a.nudged++
		a.ag[who].begin = "你们都停下了。如果用户的指令要动手做东西：还没开始做，就发【定稿】；已经做了一部分，就接着做完；全都做完并检查过，就发【完成】。如果用户只是聊天、提问，已经回答完了，就只回复 " + silent
		a.wake(who)
		return
	}
	talked, to := false, who
	for _, m := range a.st.Msgs[a.work:] {
		if m.From == "system" || isMark(m.Text, "完成") || strings.Contains(m.Text, "@用户") {
			return // 出错了、做完了，或者在等用户
		}
		if m.From != "user" {
			talked, to = true, m.From
		}
	}
	if !talked { // 定稿后谁都没动，说明用户只要讨论
		return
	}
	if a.nudged++; a.nudged%2 == 0 { // 先催最后干活的那个，再催另一个
		to = other(to)
	}
	a.ag[to].begin = "你们都停下了，但还没有人发【完成】。对照用户的指令看还差什么，继续做；真的都做完并检查过，就发【完成】；只有用户能解决的，就 @用户"
	a.wake(to)
}

// 把一个 AI 的话发到群里，并叫该叫的人
func (a *App) publish(who, text string, seen, re int) { // 需持有锁
	a.add(who, text)
	n := len(a.st.Msgs) - 1
	a.st.Msgs[n].Seen, a.st.Msgs[n].Re = seen, re
	a.save()
	if a.stop {
		return
	}
	called := a.open
	for _, w := range mentions(text) {
		called = called || w != who
	}
	if called {
		a.wake(other(who))
	}
	if a.work == 0 && isMark(text, "定稿") && !waitRE.MatchString(a.lastUser(len(a.st.Msgs))) { // 定稿了，发的人自己也要开工
		a.work = len(a.st.Msgs)
		a.ag[who].begin = "已经定稿。现在直接动手做你负责的部分，真的把它做出来，做完汇报。如果用户只要讨论，或者没有你的部分，只回复 " + silent
		a.wake(who)
	}
}

// 重新打开软件后，接着上次的进度
func (a *App) resume() {
	for i := len(a.st.Msgs) - 1; i >= 0; i-- {
		m := a.st.Msgs[i]
		if m.From == "user" {
			a.open = len(mentions(m.Text)) != 1
			return
		}
		if m.From != "system" && isMark(m.Text, "定稿") {
			a.work = i + 1
		}
	}
}

// 每个 AI 各自独立工作，互不等待
func (a *App) serve(who string) {
	a.mu.Lock()
	g := a.ag[who]
	for g.want && !a.stop {
		g.want = false
		from, upto := a.st.Seen[who], len(a.st.Msgs)
		if a.st.Sessions[who] == "" {
			from = 0
			a.st.Told[who] = false
		}
		prompt, re := a.digest(who, from, upto)
		if re == 0 && g.begin == "" {
			continue
		}
		begin := g.begin
		if g.begin != "" {
			prompt = strings.TrimSpace(prompt + "\n\n（软件提示：" + g.begin + "）")
			g.begin = ""
		}
		if !a.st.Told[who] {
			prompt = fmt.Sprintf("（系统提示）这是一个群聊，成员有：用户、Claude、反重力。你是%s。你的回复会直接发到群里，另外两位都能看到。写 @%s 一定会叫到对方。\n"+
				"标着【你自己（%s）】的是你之前发的，不要回应它，也不要同意它。说同意或反对时，写清楚是对方的哪一点，例如“低机位可以，但是……”。\n"+
				"最重要：用户的指令是硬性要求，必须照做。你们只能讨论“怎么做到”，不能讨论“要不要照做”，不能改掉、放宽，或者自己加剧情、加任务。觉得要求有问题，或者想到范围以外的点子，就 @用户 问一句，用户答应之前不算数。定稿前，逐条对照用户的要求检查一遍。\n"+
				"如果读完新消息没有值得说的，只回复 %s，这条不会发出去，对话就自然结束。\n%s\n（系统提示结束）\n\n", names[who], names[other(who)], names[who], silent, a.st.Rule) + prompt
		}
		info := a.members()
		if info != a.st.Info[who] {
			prompt += "\n\n（群成员：" + info + "）"
		}
		prompt += a.stage(who, upto)
		if g.draft != "" {
			prompt += "\n\n（软件提示：你刚才写的那条还没有发出去，因为" + names[other(who)] + "先发了，就是上面这条。请接着对方的话重新写一条：先回应对方，再把你自己想法里最重要的一点说出来。群里的人没看过你的原稿，不要提到它。）"
		}
		if re == 0 || a.st.Msgs[re-1].From != "user" { // 聊远了也别忘了用户要什么
			if u := a.lastUser(upto); u != "" && a.st.Sessions[who] != "" {
				prompt += "\n\n（用户的指令，必须照做：" + u + "）"
			}
		}
		g.doing = ""
		a.ver++
		sid, dir := a.st.Sessions[who], a.st.Dir
		a.mu.Unlock()
		text, nsid, err := a.ask(who, prompt, sid, dir)
		a.mu.Lock()
		if err == errRejoin { // 桌面版换了新对话：重新整理一份给它
			g.begin, g.want = begin, true
			a.forget(who)
			continue
		}
		if err != nil {
			if !a.stop {
				if low := strings.ToLower(err.Error()); sid != "" && (strings.Contains(low, "not found") || strings.Contains(low, "no conversation found")) {
					a.forget(who) // 旧会话丢了：马上重新开始，并把聊天记录重新发给它
					g.begin, g.want = begin, true
					continue
				}
				a.add("system", names[who]+" 出错了："+err.Error())
			}
			if g.draft != "" { // 重写失败，就发原稿，不丢内容
				a.add(who, g.draft)
				g.draft = ""
			}
			continue
		}
		a.st.Sessions[who], a.st.Seen[who], a.st.Told[who], a.st.Info[who] = nsid, upto, true, info
		text = content(text)
		if g.draft != "" {
			if text == "" {
				text = g.draft
			}
			g.draft = ""
		} else if text != "" && a.work == 0 { // 动手阶段是汇报结果，不用扣
			crossed := false
			for _, m := range a.st.Msgs[upto:] {
				crossed = crossed || m.From == other(who)
			}
			if crossed && !a.stop { // 对方先发了：先别发，看完对方的话再说，保证一来一回
				g.draft, g.want = text, true
				a.save()
				continue
			}
		}
		if text == "" {
			a.save()
			continue
		}
		a.publish(who, text, upto, re)
	}
	if g.draft != "" { // 被停止了：把扣下的那条发出来，不丢内容
		a.add(who, g.draft)
	}
	g.busy, g.want, g.draft, g.begin, g.doing = false, false, "", "", ""
	a.nudge(who)
	if a.stop && !a.running() {
		a.stop = false
		a.add("system", "已停止")
	}
	a.save()
	a.mu.Unlock()
}

func (a *App) halt() {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.running() {
		a.stop = true
		for _, g := range a.ag {
			if g.cmd != nil {
				kill(g.cmd)
				g.out.Close()
			}
		}
	}
}

// 用户说了只讨论，或者要等他点头：定稿了也不动手
var waitRE = regexp.MustCompile("只讨论|先讨论|等我|先不要|先别|不要动手|别动手|不要开始|别开始")

// 整句话就是“开始”才算；“先不要开始”不算
var goRE = regexp.MustCompile("(?i)^([@＠] ?(claude|克劳德|gemini|antigravity|反重力|所有人|全体|all)[ ，,]*)*(好的?|可以|行|那就|现在)?[ ，,]*开始(吧|做|做吧|干活|动手)?了?[ 。.！!~～]*$")

func (a *App) send(text string) error {
	text = strings.TrimSpace(text)
	if text == "" {
		return nil
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if fi, err := os.Stat(a.st.Dir); err != nil || !fi.IsDir() {
		return fmt.Errorf("项目文件夹不存在：%s", a.st.Dir)
	}
	if a.stop {
		return fmt.Errorf("正在停止，请过一秒再发")
	}
	to := mentions(text)
	if len(to) == 0 { // 没有 @ 谁，就是对所有人说
		to = []string{"claude", "gemini"}
	}
	a.nudged = 0
	if a.work == 0 || !a.running() { // 正在动手时插话，不打乱原来的分工
		a.open, a.work = len(to) == 2, 0
	}
	if goRE.MatchString(text) { // “开始”：照定稿直接做
		a.work = len(a.st.Msgs) + 1
	}
	a.add("user", text)
	for _, w := range to {
		a.wake(w)
	}
	return nil
}

func randID(n int) string {
	b := make([]byte, n)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func (a *App) reset() error {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.running() {
		return fmt.Errorf("请先点停止")
	}
	if len(a.st.Msgs) > 0 {
		b, _ := json.MarshalIndent(a.st, "", " ")
		if err := os.WriteFile(strings.TrimSuffix(a.file, ".json")+"_"+time.Now().Format("20060102_150405.000")+".json", b, 0600); err != nil {
			return err
		}
	}
	a.st.Chat, a.open, a.work = randID(4), false, 0
	a.st.Msgs, a.st.Sessions, a.st.Seen = nil, map[string]string{}, map[string]int{}
	a.st.Told, a.st.Info = map[string]bool{}, map[string]string{}
	a.save()
	return nil
}

// ---------- 窗口 ----------

// 已经开着的那个的网址；没开或正在退出就返回空
func alive(data string) string {
	b, err := os.ReadFile(linkFile(data))
	if err != nil {
		return ""
	}
	u := strings.TrimSpace(string(b))
	c := &http.Client{Transport: &http.Transport{DisableKeepAlives: true}, Timeout: 2 * time.Second}
	r, err := c.Get(strings.Replace(u, "/link?", "/alive?", 1))
	if err != nil {
		return ""
	}
	r.Body.Close()
	if r.StatusCode != 200 {
		return ""
	}
	return strings.Replace(u, "/link?", "/?", 1)
}

func main() {
	if len(os.Args) > 3 && os.Args[1] == "--mcp" {
		mcp(os.Args[2], os.Args[3], os.Stdin, os.Stdout)
		return
	}
	home, _ := os.UserHomeDir()
	base, err := os.UserConfigDir()
	if err != nil {
		base = home
	}
	if d := os.Getenv("AICHAT_DATA"); d != "" {
		base = d
	}
	data := filepath.Join(base, "AI群聊")
	os.MkdirAll(data, 0700)
	// 只允许开一个，否则两个会互相覆盖聊天记录。已经开着，就把那个窗口叫出来
	for i := 0; !lock(filepath.Join(data, "正在运行.lock")); i++ {
		if u := alive(data); u != "" {
			open(u)
			return
		}
		if i > 60 {
			return
		}
		time.Sleep(200 * time.Millisecond)
	}
	a := &App{ag: map[string]*Agent{"claude": {}, "gemini": {}}, file: filepath.Join(data, "聊天记录.json"), idle: time.Now()}
	if b, err := os.ReadFile(a.file); err == nil {
		if json.Unmarshal(b, &a.st) != nil { // 文件坏了就留一份，不覆盖
			os.Rename(a.file, a.file+".坏了")
			a.st = State{}
		}
	}
	if a.st.Sessions == nil {
		a.st.Sessions = map[string]string{}
	}
	if a.st.Seen == nil {
		a.st.Seen = map[string]int{}
	}
	if a.st.Told == nil {
		a.st.Told, a.st.Info = map[string]bool{}, map[string]string{}
	}
	if a.st.Model == nil {
		a.st.Model = map[string]string{}
	}
	if a.st.Info == nil {
		a.st.Info = map[string]string{}
	}
	if a.st.Via == nil {
		a.st.Via = map[string]string{}
	}
	if a.st.Chat == "" {
		a.st.Chat = randID(4)
	}
	for w, n := range a.st.Seen { // 文件被改坏了也不能崩
		if n < 0 || n > len(a.st.Msgs) {
			a.st.Seen[w] = 0
		}
	}
	a.resume()
	if a.st.Ver < 7 { // 升级后，把新的群聊规则重新告诉它们
		a.st.Ver, a.st.Told = 7, map[string]bool{}
		if a.st.Rule == oldRule || a.st.Rule == oldRule5 || a.st.Rule == oldRule6 { // 用户自己改过的不动
			a.st.Rule = defaultRule
		}
	}
	if a.st.Rule == "" {
		a.st.Rule = defaultRule
		a.st.Told = map[string]bool{} // 让旧聊天也收到新规则
	}
	if a.st.Dir == "" {
		a.st.Dir = filepath.Join(home, "AI群聊项目")
		os.MkdirAll(a.st.Dir, 0755)
	}

	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return
	}
	host := ln.Addr().String()
	key := randID(24)

	mux := http.NewServeMux()
	// 只接受本机、带钥匙的请求，防止别的网页偷偷发命令
	guard := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if r.Host != host || r.URL.Query().Get("k") != key {
				http.Error(w, "no", 403)
				return
			}
			w.Header().Set("Cache-Control", "no-store")
			w.Header().Set("Referrer-Policy", "no-referrer")
			h(w, r)
		}
	}
	post := func(f func(string) error) http.HandlerFunc {
		return guard(func(w http.ResponseWriter, r *http.Request) {
			if r.Method != "POST" {
				http.Error(w, "no", 405)
				return
			}
			b, err := io.ReadAll(io.LimitReader(r.Body, 8<<20+1))
			if err == nil && len(b) > 8<<20 {
				err = fmt.Errorf("太长了，请存成文件，再告诉他们文件在哪里")
			}
			if err == nil {
				err = f(string(b))
			}
			if err != nil {
				http.Error(w, err.Error(), 400)
			}
		})
	}
	mux.HandleFunc("/", guard(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		io.WriteString(w, page)
	}))
	mux.HandleFunc("/alive", guard(func(w http.ResponseWriter, r *http.Request) {
		a.mu.Lock()
		defer a.mu.Unlock()
		if a.closing {
			http.Error(w, "closing", 503)
			return
		}
		a.idle = time.Now() // 马上有新窗口要连上来，先别退出
		io.WriteString(w, "ok")
	}))
	mux.HandleFunc("/send", post(a.send))
	mux.HandleFunc("/stop", post(func(string) error { a.halt(); return nil }))
	mux.HandleFunc("/new", post(func(string) error { return a.reset() }))
	mux.HandleFunc("/link", guard(func(w http.ResponseWriter, r *http.Request) {
		var in linkReq
		if r.Method != "POST" || json.NewDecoder(io.LimitReader(r.Body, 8<<20)).Decode(&in) != nil {
			http.Error(w, "no", 400)
			return
		}
		io.WriteString(w, a.link(r.Context(), in))
	}))
	mux.HandleFunc("/set", post(func(s string) error {
		var v struct {
			Dir  string
			Rule string
			Via  map[string]string
		}
		if err := json.Unmarshal([]byte(s), &v); err != nil {
			return err
		}
		v.Dir = strings.Trim(strings.TrimSpace(v.Dir), `"`)
		if fi, err := os.Stat(v.Dir); err != nil || !fi.IsDir() || !filepath.IsAbs(v.Dir) {
			return fmt.Errorf("找不到这个文件夹：%s", v.Dir)
		}
		a.mu.Lock()
		defer a.mu.Unlock()
		if a.running() {
			return fmt.Errorf("请先点停止")
		}
		for _, w := range []string{"claude", "gemini"} { // 都写成功了，才真的改设置
			if v.Via[w] == desktop {
				if err := connect(w, v.Dir, data); err != nil {
					return err
				}
			}
		}
		for _, w := range []string{"claude", "gemini"} {
			if v.Via != nil && v.Via[w] != a.st.Via[w] {
				a.st.Via[w] = v.Via[w]
				delete(a.st.Model, w)
				a.forget(w)
			}
		}
		if v.Dir != a.st.Dir { // 会话跟着文件夹走，换了就重新开始会话，聊天记录会重新发给它们
			a.st.Sessions, a.st.Seen = map[string]string{}, map[string]int{}
			a.st.Told, a.st.Info = map[string]bool{}, map[string]string{}
		}
		if v.Rule = strings.TrimSpace(v.Rule); v.Rule == "" {
			v.Rule = defaultRule
		}
		if v.Rule != a.st.Rule { // 规则改了，下次重新告诉它们
			a.st.Told, a.st.Info = map[string]bool{}, map[string]string{}
		}
		a.st.Dir, a.st.Rule = v.Dir, v.Rule
		a.save()
		return nil
	}))
	mux.HandleFunc("/events", guard(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		a.mu.Lock()
		a.clients++
		a.mu.Unlock()
		defer func() { a.mu.Lock(); a.clients--; a.idle = time.Now(); a.mu.Unlock() }()
		last, sent, beat, desk, chat := -1, 0, 0, "", ""
		for r.Context().Err() == nil {
			a.mu.Lock()
			var b []byte
			dc, dg := a.deskState("claude"), a.deskState("gemini")
			if a.ver != last || desk != dc+"|"+dg {
				desk = dc + "|" + dg
				if chat != a.st.Chat || last < 0 {
					sent, chat = 0, a.st.Chat
				}
				b, _ = json.Marshal(map[string]any{"start": sent, "msgs": a.st.Msgs[sent:], "running": a.running(), "agents": map[string]any{
					"claude": map[string]any{"busy": a.ag["claude"].busy, "doing": a.ag["claude"].doing, "model": a.st.Model["claude"], "via": a.st.Via["claude"], "desk": dc},
					"gemini": map[string]any{"busy": a.ag["gemini"].busy, "doing": a.ag["gemini"].doing, "model": a.st.Model["gemini"], "via": a.st.Via["gemini"], "desk": dg}},
					"dir": a.st.Dir, "rule": a.st.Rule, "claude": dc != "" || find("claude") != "", "gemini": dg != "" || find("gemini") != ""})
				last, sent = a.ver, len(a.st.Msgs)
			}
			a.mu.Unlock()
			if beat++; b != nil {
				fmt.Fprintf(w, "data: %s\n\n", b)
			} else if beat%50 == 0 {
				io.WriteString(w, ": .\n\n")
			}
			w.(http.Flusher).Flush()
			time.Sleep(200 * time.Millisecond)
		}
	}))
	go http.Serve(ln, mux)
	me := "http://" + host + "/link?k=" + key
	os.WriteFile(linkFile(data), []byte(me), 0600) // 连接器靠它找到这个窗口
	defer func() {
		if b, _ := os.ReadFile(linkFile(data)); string(b) == me {
			os.Remove(linkFile(data))
		}
	}()
	open("http://" + host + "/?k=" + key)

	for { // 窗口关掉约 10 秒后，停下 AI 并退出
		time.Sleep(time.Second)
		a.mu.Lock()
		a.opened = a.opened || a.clients > 0
		gone := a.clients == 0 && time.Since(a.idle) > 10*time.Second && (a.opened || time.Since(a.idle) > 60*time.Second)
		a.closing = gone
		a.mu.Unlock()
		if gone {
			a.halt()
			time.Sleep(time.Second)
			return
		}
	}
}
