package main

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func newApp(t *testing.T) *App {
	holdFor = 300 * time.Millisecond
	d := t.TempDir()
	a := &App{file: filepath.Join(d, "a.json"), ag: map[string]*Agent{"claude": {}, "gemini": {}},
		st: State{Dir: d, Rule: "规则", Via: map[string]string{"claude": desktop, "gemini": desktop}, Sessions: map[string]string{}, Seen: map[string]int{},
			Told: map[string]bool{}, Info: map[string]string{}, Model: map[string]string{}}}
	t.Cleanup(func() { // 等它真的停下，再清理文件夹
		a.halt()
		for i := 0; i < 100; i++ {
			a.mu.Lock()
			r := a.running()
			a.mu.Unlock()
			if !r {
				return
			}
			time.Sleep(50 * time.Millisecond)
		}
		t.Error("停不下来")
	})
	return a
}

func has(t *testing.T, s, want string) {
	t.Helper()
	if !strings.Contains(s, want) {
		t.Fatalf("应该有 %q，实际：%s", want, s)
	}
}

func TestDesk(t *testing.T) {
	a, c := newApp(t), context.Background()
	say := func(in linkReq) string { in.Who = "claude"; return a.link(c, in) }
	has(t, say(linkReq{Join: true, Model: "m1"}), "暂时没有新消息")
	a.send("@Claude 你好")
	p := say(linkReq{})
	has(t, p, "你好")
	has(t, p, "系统提示")
	has(t, p, "模型 m1")
	has(t, say(linkReq{}), "你好") // 没回复就再来：重新给同一条，不会丢
	has(t, say(linkReq{Join: true}), "你好")
	has(t, say(linkReq{Reply: "嗨"}), "暂时没有")
	if a.lastOf("claude") != "嗨" || len(a.st.Msgs) != 2 {
		t.Fatal(a.st.Msgs)
	}
	say(linkReq{Reply: "嗨"}) // 断线重发，不重复
	if len(a.st.Msgs) != 2 {
		t.Fatal("重复了", a.st.Msgs)
	}
	// 换新对话：旧聊天记录和规则都要重新给
	a.send("@Claude 第二条")
	has(t, say(linkReq{}), "第二条")
	p = say(linkReq{Join: true})
	has(t, p, "你好")
	has(t, p, "第二条")
	has(t, p, "系统提示")
	// 停止：晚到的回复不发，并且告诉它停
	a.halt()
	time.Sleep(300 * time.Millisecond)
	has(t, say(linkReq{Reply: "晚了"}), "停止")
	if a.lastOf("claude") != "嗨" {
		t.Fatal("停止后还发了")
	}
	// 一直空着来：重发一次，再来就当没话说，不能绕圈
	n := len(a.st.Msgs)
	a.send("@Claude 第三条")
	has(t, say(linkReq{}), "第三条")
	has(t, say(linkReq{}), "还没收到你的回复")
	has(t, say(linkReq{}), "暂时没有新消息")
	if len(a.st.Msgs) != n+1 || a.running() {
		t.Fatal("空回复没有处理好", a.st.Msgs)
	}
	// 新对话顶替旧的
	ch := make(chan string)
	go func() { ch <- say(linkReq{}) }()
	time.Sleep(50 * time.Millisecond)
	go say(linkReq{})
	has(t, <-ch, "接替")
	a.mu.Lock()
	a.st.Via["claude"] = ""
	a.mu.Unlock()
	has(t, say(linkReq{}), "后台命令行版")
}

func TestConnect(t *testing.T) {
	d := t.TempDir()
	f := filepath.Join(d, ".mcp.json")
	os.WriteFile(f, []byte(`{"mcpServers":{"mine":{"command":"x"}},"z":1}`), 0600)
	for i := 0; i < 2; i++ {
		for _, w := range []string{"claude", "gemini"} {
			if err := connect(w, d, "数据"); err != nil {
				t.Fatal(err)
			}
		}
	}
	m, _ := loadJSON(f)
	if s := m["mcpServers"].(map[string]any); s["mine"] == nil || s[connName] == nil || m["z"] == nil {
		t.Fatal(m)
	}
	b, _ := os.ReadFile(f + ".备份")
	has(t, string(b), `"mine"`)
	c, _ := loadJSON(filepath.Join(d, ".claude", "settings.local.json"))
	if len(c["enabledMcpjsonServers"].([]any)) != 1 {
		t.Fatal(c)
	}
	os.WriteFile(f, []byte(`{ // 注释`), 0600)
	if connect("claude", d, "数据") == nil {
		t.Fatal("坏文件应该报错")
	}
	b, _ = os.ReadFile(f)
	has(t, string(b), "注释")
}

func TestMCP(t *testing.T) {
	var out strings.Builder
	in := `{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":"a","method":"tools/list"}
{"jsonrpc":"2.0","id":2,"method":"resources/list"}
`
	mcp("claude", t.TempDir(), strings.NewReader(in), &out)
	l := strings.Split(strings.TrimSpace(out.String()), "\n")
	if len(l) != 3 {
		t.Fatal(l)
	}
	for _, x := range l {
		if !json.Valid([]byte(x)) {
			t.Fatal(x)
		}
	}
	has(t, l[1], `"id":"a"`)
	s, bad := call(context.Background(), t.TempDir(), linkReq{})
	if !bad {
		t.Fatal(s)
	}
}
