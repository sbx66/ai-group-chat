// 连接桌面版：桌面版里的 AI 通过 MCP 连接器（本程序 --mcp 模式）来读群消息、发群消息。
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

const (
	connName = "ai-group-chat"
	desktop  = "desktop"
	maxEmpty = 12 // 连续这么多次没有新消息，就让它先歇着，省额度
)

var (
	holdFor   = 150 * time.Second // 反重力一次最多等 180 秒，Claude 桌面版 240 秒，都要留余量
	errRejoin = errors.New("重新加入")
)

type box struct {
	id     string // 这条消息的编号，回复时带回来，免得答错题
	prompt string
	done   chan string
	given  time.Time // 什么时候被桌面版取走的，零值表示还没取
	blank  int       // 取走以后，又空着手来了几次
	again  bool      // 桌面版换了新对话，要把聊天记录重新整理给它
}

// 太长会被桌面版截断，所以留开头（规则）和结尾（最新消息），全文另存成文件
func (a *App) clip(who, s string) string {
	r := []rune(s)
	if len(r) <= 14000 {
		return s
	}
	mid := "中间太长，省略了"
	if f := filepath.Join(filepath.Dir(a.file), "长消息_"+who+".txt"); os.WriteFile(f, []byte(s), 0600) == nil {
		mid += "。先完整读取这个文件，再回复：" + f
	}
	return string(r[:5000]) + "\n\n……（" + mid + "）……\n\n" + string(r[len(r)-9000:])
}

// 把消息放进信箱，等桌面版来取、再等它回复
func (a *App) askDesk(who, prompt, sid, dir string) (string, string, error) {
	if sid == "" {
		prompt = "（项目文件夹：" + dir + "。所有文件都放在这里面。）\n\n" + prompt
	}
	b := &box{prompt: a.clip(who, prompt), done: make(chan string, 1)}
	a.mu.Lock()
	b.id = a.st.Chat + "-" + randID(3)
	a.ag[who].box = b
	a.ver++
	a.mu.Unlock()
	for {
		select {
		case s := <-b.done:
			return s, desktop, nil
		case <-time.After(100 * time.Millisecond):
		}
		a.mu.Lock()
		g := a.ag[who]
		if g.box == b && (a.stop || b.again) {
			g.box = nil
			if b.again {
				a.mu.Unlock()
				return "", "", errRejoin
			}
			if !b.given.IsZero() {
				g.note = "用户点了「停止」，你刚才那条没有发出去。停下手上的活，不要再改文件。然后再调用一次 chat（reply 留空）等新指令。"
			}
			a.mu.Unlock()
			return "", sid, fmt.Errorf("已停止")
		}
		a.mu.Unlock()
	}
}

type linkReq struct {
	Who, Reply, Model string
	ID                string // 在回复哪一条
	Conn              string // 哪个连接器进程，用来分辨新旧对话
	Join              bool
}

// 桌面版每调用一次 chat 就到这里：先收下它的回复，再等下一条消息给它
func (a *App) link(ctx context.Context, in linkReq) string {
	a.mu.Lock()
	g := a.ag[in.Who]
	if g == nil {
		a.mu.Unlock()
		return "连接器设置有误，请在群聊软件的设置里重新保存一次。"
	}
	if a.st.Via[in.Who] != desktop {
		if !in.Join {
			a.mu.Unlock()
			return "用户现在用的是后台命令行版，不需要你了。结束这次回复，不要再调用 chat。"
		}
		if g.busy {
			a.mu.Unlock()
			return "后台命令行版正在工作。请用户先在群聊软件里点「停止」，再让你加入。"
		}
		a.st.Via[in.Who] = desktop
		delete(a.st.Model, in.Who)
		a.forget(in.Who)
	}
	if in.Join || g.conn == "" {
		g.conn = in.Conn
	} else if g.conn != in.Conn {
		a.mu.Unlock()
		return "另一个对话已经接替你进群了，你刚才的话没有发出去。结束这次回复，不要再调用 chat，除非用户叫你重新进群（join 填 true）。"
	}
	if in.ID != "" && !strings.HasPrefix(in.ID, a.st.Chat+"-") { // 上一个群聊的回复，不能混进来
		in.Reply = ""
	}
	g.gen++
	my := g.gen
	g.waiting++
	defer func() { a.mu.Lock(); g.waiting--; g.last = time.Now(); a.mu.Unlock() }()
	if in.Model != "" && a.st.Model[in.Who] != in.Model {
		a.st.Model[in.Who] = in.Model
		a.ver++
	}
	if in.Join {
		g.note, g.empty = "", 0
		if g.box != nil && (!g.box.given.IsZero() || a.st.Sessions[in.Who] != "") {
			g.box.again = true
		}
		a.forget(in.Who)
		a.save()
	} else if g.note != "" {
		s := g.note
		g.note = ""
		a.mu.Unlock()
		return s
	}
	if !in.Join {
		b, r := g.box, strings.TrimSpace(in.Reply)
		held := b != nil && !b.given.IsZero() && !b.again
		if r != "" && in.ID != "" && (!held || in.ID != b.id) || !held && r != "" || held && in.ID == "" && r == a.lastOf(in.Who) {
			// 不是在回答手上这一条：断线重发的就忽略，别的照样发到群里，不丢内容
			if t := content(r); t != "" && t != a.lastOf(in.Who) {
				a.publish(in.Who, t, len(a.st.Msgs), 0)
			}
		} else if held {
			if r == "" {
				if b.blank++; b.blank > 1 { // 第一次可能是没收到，重发；第二次就当它没话说，免得一直绕圈
					r = silent
				}
			}
			if r != "" {
				b.done <- r
				g.box = nil
			}
		}
	}
	a.mu.Unlock()

	for end := time.Now().Add(holdFor); time.Now().Before(end) && ctx.Err() == nil; time.Sleep(100 * time.Millisecond) {
		a.mu.Lock()
		if g.gen != my {
			a.mu.Unlock()
			return "另一个对话已经接替你进群了。结束这次回复，不要再调用 chat。"
		}
		if b := g.box; b != nil && !b.again {
			if b.given.IsZero() {
				b.given = time.Now()
			}
			g.empty = 0
			a.ver++
			head := ""
			if b.blank > 0 {
				head = "（连接器提示：下面这条给过你，但还没收到你的回复。没做完就接着做；已经处理过、没有要说的，reply 填 " + silent + "。）\n\n"
			}
			a.mu.Unlock()
			return head + b.prompt + "\n\n（连接器提示：先按上面的消息把该做的做完，再调用 chat，把要发到群里的话填进 reply，id 填 " + b.id + "。没有要说的就填 " + silent + "。写在这里的普通回复，群里看不到。）"
		}
		a.mu.Unlock()
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if g.empty++; g.empty >= maxEmpty {
		g.empty = 0
		return "很久没有新消息了，先休息，免得白费额度。结束这次回复，只告诉用户：需要我时，在这里说一声「继续」。用户说「继续」后，再调用 chat（reply 留空）。"
	}
	return "暂时没有新消息。马上再调用一次 chat（reply 留空）继续等。"
}

func (a *App) forget(who string) { // 需持有锁。下次把聊天记录和规则重新发给它
	delete(a.st.Sessions, who)
	delete(a.st.Info, who)
	delete(a.st.Told, who)
}

func (a *App) lastOf(who string) string { // 需持有锁
	for i := len(a.st.Msgs) - 1; i >= 0; i-- {
		if a.st.Msgs[i].From == who {
			return a.st.Msgs[i].Text
		}
	}
	return ""
}

// 桌面版现在的情况，显示在名字下面
func (a *App) deskState(who string) string { // 需持有锁
	g := a.ag[who]
	if a.st.Via[who] != desktop {
		return ""
	}
	on := g.waiting > 0 || time.Since(g.last) < 45*time.Second
	switch {
	case g.box != nil && !g.box.given.IsZero() && time.Since(g.box.given) > 5*time.Minute:
		return "很久没动静，去桌面版看看"
	case g.box != nil && !g.box.given.IsZero():
		return "正在工作"
	case on:
		return "桌面版在线"
	case g.box != nil && g.last.IsZero():
		return "有新消息，先让桌面版进群（看设置）"
	case g.box != nil:
		return "有新消息，去桌面版对它说「继续」"
	}
	return "桌面版没在群里"
}

// ---------- 把连接器写进项目文件夹 ----------

func loadJSON(f string) (map[string]any, error) {
	m := map[string]any{}
	b, err := os.ReadFile(f)
	if os.IsNotExist(err) {
		return m, nil
	}
	if err != nil {
		return nil, err
	}
	b = bytes.TrimSpace(bytes.TrimPrefix(b, []byte("\xef\xbb\xbf")))
	if len(b) == 0 {
		return m, nil
	}
	d := json.NewDecoder(bytes.NewReader(b))
	d.UseNumber() // 别人的数字原样保留
	if err := d.Decode(&m); err != nil || m == nil || d.More() {
		return nil, fmt.Errorf("这个文件已经存在，但内容不是标准格式，我没有动它：%s", f)
	}
	return m, nil
}

func saveJSON(f string, m map[string]any) error {
	var b bytes.Buffer
	e := json.NewEncoder(&b)
	e.SetEscapeHTML(false)
	e.SetIndent("", "  ")
	if err := e.Encode(m); err != nil {
		return err
	}
	old, err := os.ReadFile(f)
	if err == nil {
		if bytes.Equal(old, b.Bytes()) {
			return nil
		}
		if _, e := os.Stat(f + ".备份"); os.IsNotExist(e) { // 用户原来的内容留一份
			if err := os.WriteFile(f+".备份", old, 0600); err != nil {
				return err
			}
		}
	}
	if err := os.MkdirAll(filepath.Dir(f), 0755); err != nil {
		return err
	}
	return os.WriteFile(f, b.Bytes(), 0600)
}

func sub(m map[string]any, k string) (map[string]any, error) {
	if m[k] == nil {
		m[k] = map[string]any{}
	}
	s, ok := m[k].(map[string]any)
	if !ok {
		return nil, fmt.Errorf("配置里的 %s 格式不对，我没有动它", k)
	}
	return s, nil
}

func addTo(m map[string]any, k, v string) error {
	if m[k] == nil {
		m[k] = []any{}
	}
	l, ok := m[k].([]any)
	if !ok {
		return fmt.Errorf("配置里的 %s 格式不对，我没有动它", k)
	}
	for _, x := range l {
		if x == v {
			return nil
		}
	}
	m[k] = append(l, v)
	return nil
}

func connect(who, dir, data string) error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	srv := map[string]any{"command": exe, "args": []any{"--mcp", who, data}}
	f := filepath.Join(dir, ".mcp.json")
	if who == "gemini" {
		f = filepath.Join(dir, ".agents", "mcp_config.json")
		srv["timeoutSeconds"] = 240
	} else {
		srv["type"], srv["timeout"] = "stdio", 240000
	}
	m, err := loadJSON(f)
	if err != nil {
		return err
	}
	s, err := sub(m, "mcpServers")
	if err != nil {
		return err
	}
	s[connName] = srv
	if who == "claude" { // 只放行这一个连接器，免得每条消息都要点一次允许
		sf := filepath.Join(dir, ".claude", "settings.local.json")
		c, err := loadJSON(sf)
		if err != nil {
			return err
		}
		p, err := sub(c, "permissions")
		if err != nil {
			return err
		}
		if err = addTo(p, "allow", "mcp__"+connName+"__chat"); err != nil {
			return err
		}
		if err = addTo(c, "enabledMcpjsonServers", connName); err != nil {
			return err
		}
		if l, ok := c["disabledMcpjsonServers"].([]any); ok { // 以前关过的话，重新打开
			keep := []any{}
			for _, x := range l {
				if x != connName {
					keep = append(keep, x)
				}
			}
			c["disabledMcpjsonServers"] = keep
		}
		if err = saveJSON(sf, c); err != nil {
			return err
		}
	}
	return saveJSON(f, m)
}

// ---------- 连接器本身：桌面版启动 “AI群聊.exe --mcp claude 数据文件夹” ----------

const howto = "AI 群聊的唯一入口：发出你的话，然后等下一条群消息。用法：第一次调用填 join=true。" +
	"工具返回群消息后，先把该做的做完，再调用一次，把要发到群里的话填进 reply；没有要说的就填 " + silent + "。" +
	"返回“暂时没有新消息”就马上再调用，reply 留空。一直这样循环，直到工具明确叫你结束。一次调用可能要等两三分钟，这是正常的。"

func mcp(who, data string, in io.Reader, out io.Writer) {
	var mu sync.Mutex
	put := func(id json.RawMessage, k string, v any) {
		b, _ := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": id, k: v})
		mu.Lock()
		out.Write(append(b, '\n'))
		mu.Unlock()
	}
	me := randID(6)
	running := map[string]context.CancelFunc{}
	ctx, quit := context.WithCancel(context.Background())
	defer quit()
	r := bufio.NewReaderSize(in, 1<<16)
	for {
		line, err := r.ReadBytes('\n')
		var q struct {
			ID     json.RawMessage
			Method string
			Params struct {
				ProtocolVersion string
				Name            string
				RequestID       json.RawMessage `json:"requestId"`
				Arguments       struct {
					Reply, Model, ID string
					Join             bool
				}
			}
		}
		line = bytes.TrimSpace(line)
		if len(line) > 0 {
			bad := json.Unmarshal(line, &q)
			switch {
			case bad != nil && len(q.ID) > 0:
				put(q.ID, "error", map[string]any{"code": -32602, "message": "参数格式不对：reply 和 model 是文字，join 是 true 或 false"})
			case bad != nil:
			case q.Method == "initialize":
				v := q.Params.ProtocolVersion
				if v != "2024-11-05" && v != "2025-03-26" {
					v = "2025-06-18"
				}
				put(q.ID, "result", map[string]any{"protocolVersion": v, "capabilities": map[string]any{"tools": map[string]any{}},
					"serverInfo": map[string]any{"name": connName, "version": "8"}, "instructions": howto})
			case q.Method == "ping" && len(q.ID) > 0:
				put(q.ID, "result", map[string]any{})
			case q.Method == "tools/list":
				s := func(t, d string) map[string]any { return map[string]any{"type": t, "description": d} }
				put(q.ID, "result", map[string]any{"tools": []any{map[string]any{"name": "chat", "description": howto,
					"inputSchema": map[string]any{"type": "object", "properties": map[string]any{
						"reply": s("string", "要发到群里的话。只是等消息就留空"),
						"id":    s("string", "回复哪一条：填那条消息末尾给的编号"),
						"join":  s("boolean", "只在这个对话第一次进群时填 true"),
						"model": s("string", "进群时填：你自己的模型名，不确定就不填")}}}}})
			case q.Method == "tools/call" && q.Params.Name == "chat":
				c, cancel := context.WithCancel(ctx)
				id := string(q.ID)
				mu.Lock()
				running[id] = cancel
				mu.Unlock()
				go func() {
					ar := q.Params.Arguments
					t, e := call(c, data, linkReq{Who: who, Reply: ar.Reply, Model: ar.Model, ID: ar.ID, Join: ar.Join, Conn: me})
					if c.Err() == nil {
						put(q.ID, "result", map[string]any{"content": []any{map[string]any{"type": "text", "text": t}}, "isError": e})
					}
					cancel()
					mu.Lock()
					delete(running, id)
					mu.Unlock()
				}()
			case q.Method == "notifications/cancelled":
				mu.Lock()
				if f := running[string(q.Params.RequestID)]; f != nil {
					f()
				}
				mu.Unlock()
			case len(q.ID) > 0:
				put(q.ID, "error", map[string]any{"code": -32601, "message": "不支持"})
			}
		}
		if err != nil {
			return
		}
	}
}

func linkFile(data string) string { return filepath.Join(data, "连接.txt") }

func call(ctx context.Context, data string, in linkReq) (string, bool) {
	const off = "群聊软件没有打开，或者刚刚关掉了。结束这次回复，告诉用户：先打开「2_AI群聊」，再在这里说「继续」。用户说「继续」后，再调用 chat。"
	u, err := os.ReadFile(linkFile(data))
	if err != nil {
		return off, true
	}
	b, _ := json.Marshal(in)
	q, err := http.NewRequestWithContext(ctx, "POST", strings.TrimSpace(string(u)), bytes.NewReader(b))
	if err != nil {
		return off, true
	}
	res, err := (&http.Client{Transport: &http.Transport{DisableKeepAlives: true}}).Do(q) // 不走系统代理
	if err != nil {
		return off, true
	}
	defer res.Body.Close()
	t, err := io.ReadAll(res.Body)
	if err != nil || res.StatusCode != 200 {
		return off, true
	}
	return string(t), false
}
