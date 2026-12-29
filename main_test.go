package main

import (
	"strings"
	"testing"
)

func TestMentions(t *testing.T) {
	for in, want := range map[string]string{
		"大家好": "", "@Claude 你好": "claude", "请@反重力看一下": "gemini", "@Gemini，@克劳德": "gemini claude",
		"@所有人 开始": "claude gemini", "＠反重力": "gemini", "@all": "claude gemini", "@allen": "",
		"a@claude.ai": "", "npm i @claude/sdk": "", "@claude.ai": "", "@Claude.": "claude", "```\n@Claude\n```": "", "`@Claude`": "",
		"完成了 @用户": "", "@ Claude": "claude", "**@反重力**": "gemini",
	} {
		if got := strings.Join(mentions(in), " "); got != want {
			t.Errorf("%q: %q != %q", in, got, want)
		}
	}
}

func TestContent(t *testing.T) {
	for in, want := range map[string]string{"[略]": "", " 【略】。": "", "略": "", "省略号": "省略号", "做好了。": "做好了。", "做好了\n[略]": "做好了"} {
		if got := content(in); got != want {
			t.Errorf("%q: %q != %q", in, got, want)
		}
	}
}

func TestDigest(t *testing.T) {
	a := &App{st: State{Msgs: []Msg{
		{From: "user", Text: "商量"}, {From: "gemini", Text: "方案G", Seen: 1, Re: 1}, {From: "claude", Text: "方案C", Seen: 1, Re: 1}}}}
	got, re := a.digest("claude", 1, 3)
	if re != 2 || got != "【反重力，写这条时还没看到你的上一条】方案G\n\n【你自己（Claude）】方案C" {
		t.Error(re, got)
	}
	if _, re := a.digest("claude", 2, 3); re != 0 {
		t.Error("只有自己的消息时不该再说话")
	}
}

func TestIsDesktop(t *testing.T) {
	for p, want := range map[string]bool{
		`C:\Users\a\AppData\Local\Microsoft\WindowsApps\Claude.exe`: true, `C:\Users\a\AppData\Local\AnthropicClaude\claude.exe`: true,
		`C:\Users\a\.local\bin\claude.exe`: false, `C:\Users\a\AppData\Roaming\npm\claude.cmd`: false,
	} {
		if isDesktop(p) != want {
			t.Error(p)
		}
	}
}

func TestIsMark(t *testing.T) {
	for s, want := range map[string]bool{
		"【完成】做了什么": true, "**【完成】**\n- 好了": true, "没问题。【完成】做了": true, "好\n\n【完成】": true, "你可以发【完成】了。\n【完成】好": true,
		"没问题，@Claude 可以发【完成】。": false, "【完成】的话由 Claude 发": false, "你直接发 【完成】 吧": false, "还没好": false,
	} {
		if isMark(s, "完成") != want {
			t.Error(s)
		}
	}
}
