package main

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

type desk struct {
	a         *App
	who, conn string
}

func (d desk) say(in linkReq) string {
	in.Who, in.Conn = d.who, d.conn
	return d.a.link(context.Background(), in)
}

func idOf(s string) string {
	i := strings.LastIndex(s, "id 填 ")
	if i < 0 {
		return ""
	}
	return strings.SplitN(s[i+len("id 填 "):], "。", 2)[0]
}

func no(t *testing.T, s, bad string) {
	t.Helper()
	if strings.Contains(s, bad) {
		t.Fatalf("不该有 %q，实际：%s", bad, s)
	}
}

func TestGo(t *testing.T) {
	for s, want := range map[string]bool{"开始": true, "开始吧！": true, "@所有人 开始": true, "好，开始做": true, "可以开始了": true,
		"先不要开始": false, "定稿后等我说开始": false, "从头开始讨论": false, "开始之前先讨论": false, "别开始": false} {
		if goRE.MatchString(s) != want {
			t.Error(s)
		}
	}
}

func TestSkipAndMark(t *testing.T) {
	for s, want := range map[string]string{"[略]（没有要补充的）": "", "**[略]**": "", "`[略]`": "", "[ 略 ]": "", "略。": "", "做好了\n【略】": "做好了",
		"没话说就回复 [略] 就行": "没话说就回复 [略] 就行", "[略] 这个标记我改好了": "[略] 这个标记我改好了"} {
		if got := content(s); got != want {
			t.Errorf("%q → %q", s, got)
		}
	}
	for _, s := range []string{"@反重力 【定稿】分工", "- 【定稿】好", "> 【定稿】", "同意，【定稿】做法", "1. 【定稿】"} {
		if !isMark(s, "定稿") {
			t.Error(s)
		}
	}
}

// 动手时插话：分工不乱，另一个还会检查
func TestInterject(t *testing.T) {
	a := newApp(t)
	c, g := desk{a, "claude", "c"}, desk{a, "gemini", "g"}
	a.send("做个网页")
	c.say(linkReq{Join: true})
	g.say(linkReq{Join: true})
	c.say(linkReq{Reply: "我写，你查"})
	g.say(linkReq{Reply: "[略]"})
	p := c.say(linkReq{Reply: "【定稿】我写你查"})
	for i := 0; i < 3 && !strings.Contains(p, "已经定稿"); i++ {
		p = c.say(linkReq{Reply: "【定稿】我写你查"})
	}
	has(t, p, "已经定稿")
	a.send("颜色用蓝色")
	p = c.say(linkReq{Reply: "写好了，请检查", ID: idOf(p)})
	has(t, p, "动手阶段")
	no(t, p, "商量阶段")
	a.send("@Claude 按钮大一点")
	p = c.say(linkReq{Reply: "蓝色改好了", ID: idOf(p)})
	c.say(linkReq{Reply: "按钮改好了", ID: idOf(p)})
	p = g.say(linkReq{})
	for i := 0; i < 6 && !strings.Contains(p, "按钮改好了"); i++ {
		p = g.say(linkReq{Reply: silent, ID: idOf(p)})
	}
	has(t, p, "按钮改好了")
}

// 新旧对话、停止、新群聊、断线重发
func TestStale(t *testing.T) {
	a := newApp(t)
	old, cur := desk{a, "claude", "旧"}, desk{a, "claude", "新"}
	a.send("@Claude 问题一")
	p1 := old.say(linkReq{Join: true})
	p2 := cur.say(linkReq{Join: true})
	has(t, p2, "问题一")
	has(t, old.say(linkReq{Reply: "旧的回答", ID: idOf(p1)}), "接替")
	has(t, old.say(linkReq{}), "接替")
	a.send("@Claude 问题二")
	p := cur.say(linkReq{Reply: "答一", ID: idOf(p2)})
	has(t, p, "问题二")
	p = cur.say(linkReq{Reply: "答一", ID: idOf(p2)}) // 断线重发
	has(t, p, "问题二")
	cur.say(linkReq{Reply: "答二", ID: idOf(p)})
	var got []string
	for _, m := range a.st.Msgs {
		if m.From == "claude" {
			got = append(got, m.Text)
		}
	}
	if strings.Join(got, "|") != "答一|答二" {
		t.Fatal(got)
	}
	// 上一个群聊的回复不能进新群聊
	a.send("@Claude 问题三")
	p = cur.say(linkReq{})
	a.halt()
	time.Sleep(300 * time.Millisecond)
	cur.say(linkReq{})
	if err := a.reset(); err != nil {
		t.Fatal(err)
	}
	cur.say(linkReq{Reply: "迟到的", ID: idOf(p)})
	if len(a.st.Msgs) != 0 {
		t.Fatal(a.st.Msgs)
	}
}

// 软件重开后，桌面版主动说的话也要能叫到对方、能定稿
func TestUnasked(t *testing.T) {
	a := newApp(t)
	a.add("user", "做张图")
	a.resume()
	c, g := desk{a, "claude", "c"}, desk{a, "gemini", "g"}
	go g.say(linkReq{Join: true})
	time.Sleep(50 * time.Millisecond)
	has(t, c.say(linkReq{Reply: "【定稿】@反重力 你做图", ID: a.st.Chat + "-abc"}), "已经定稿")
	has(t, g.say(linkReq{}), "你做图")
	if a.work == 0 {
		t.Fatal("没有进入动手阶段")
	}
}

// 催的时候先催真正在干活的那个
func TestNudge(t *testing.T) {
	a := newApp(t)
	a.add("user", "x")
	a.add("claude", "【定稿】")
	a.work = 2
	a.add("claude", "写好了一半")
	a.mu.Lock()
	a.nudge("gemini")
	c, g := a.ag["claude"].busy, a.ag["gemini"].busy
	a.mu.Unlock()
	if !c || g {
		t.Fatal(c, g)
	}
	a.halt()
}

// 命令行留下后台程序，也不能卡住
func TestLeftover(t *testing.T) {
	if os.Getenv("WINEPREFIX") != "" || filepath.Separator != '/' {
		t.Skip()
	}
	a := newApp(t)
	a.st.Via = map[string]string{}
	bin := t.TempDir()
	os.WriteFile(filepath.Join(bin, "claude"), []byte("#!/bin/sh\nsetsid sleep 30 &\necho '{\"type\":\"result\",\"result\":\"好了\",\"session_id\":\"1\"}'\n"), 0755)
	t.Setenv("PATH", bin+":/usr/bin:/bin")
	t0 := time.Now()
	s, _, err := a.ask("claude", "x", "", a.st.Dir)
	if s != "好了" || err != nil || time.Since(t0) > 9*time.Second {
		t.Fatal(s, err, time.Since(t0))
	}
}

func TestClip(t *testing.T) {
	a := newApp(t)
	s := strings.Repeat("字", 8000) + "关键句" + strings.Repeat("字", 9000)
	has(t, a.clip("claude", s), "长消息_claude.txt")
	b, _ := os.ReadFile(filepath.Join(filepath.Dir(a.file), "长消息_claude.txt"))
	has(t, string(b), "关键句")
}

// 用户说要等他点头：定稿了也不能动手，说了“开始”才动
func TestWait(t *testing.T) {
	a := newApp(t)
	c := desk{a, "claude", "c"}
	a.send("做个网页，定稿后等我说开始")
	c.say(linkReq{Join: true})
	no(t, c.say(linkReq{Reply: "【定稿】我写你查"}), "已经定稿")
	if a.work != 0 {
		t.Fatal("没等用户就动手了")
	}
	a.halt()
	time.Sleep(300 * time.Millisecond)
	a.send("开始")
	if a.work == 0 {
		t.Fatal("说了开始却没动")
	}
	a.halt()
}

// 没发定稿就都停了：问一次，只问一次
func TestNudgeOnce(t *testing.T) {
	a := newApp(t)
	a.add("user", "做张图")
	a.open = true
	a.add("claude", "我画")
	a.add("gemini", "我查")
	a.mu.Lock()
	a.nudge("claude")
	c, g := a.ag["claude"].busy, a.ag["gemini"].busy
	a.mu.Unlock()
	if c || !g {
		t.Fatal(c, g)
	}
	desk{a, "gemini", "g"}.say(linkReq{Join: true})
	desk{a, "gemini", "g"}.say(linkReq{Reply: silent})
	time.Sleep(200 * time.Millisecond)
	if a.running() {
		t.Fatal("又催了一次")
	}
}
