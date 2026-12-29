//go:build windows

package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"syscall"
)

func prep(c *exec.Cmd) {
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}

func kill(c *exec.Cmd) {
	k := exec.Command("taskkill", "/T", "/F", "/PID", strconv.Itoa(c.Process.Pid))
	prep(k)
	if k.Run() != nil {
		c.Process.Kill()
	}
}

func open(url string) {
	for _, v := range []string{"ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"} {
		for _, p := range []string{`Microsoft\Edge\Application\msedge.exe`, `Google\Chrome\Application\chrome.exe`} {
			f := filepath.Join(os.Getenv(v), p)
			if _, err := os.Stat(f); err == nil && exec.Command(f, "--app="+url, "--window-size=1000,760").Start() == nil {
				return
			}
		}
	}
	exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
}

// 占住一个文件，程序退出时系统会自动放开
func lock(f string) bool {
	p, err := syscall.UTF16PtrFromString(f)
	if err != nil {
		return false
	}
	_, err = syscall.CreateFile(p, syscall.GENERIC_WRITE, 0, nil, syscall.OPEN_ALWAYS, syscall.FILE_ATTRIBUTE_NORMAL, 0)
	return err == nil
}
