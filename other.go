//go:build !windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
)

func prep(c *exec.Cmd) { c.SysProcAttr = &syscall.SysProcAttr{Setpgid: true} }
func kill(c *exec.Cmd) { syscall.Kill(-c.Process.Pid, syscall.SIGKILL) }
func open(url string)  { fmt.Println(url) }

var held *os.File // 一直占着，直到退出

func lock(f string) bool {
	h, err := os.OpenFile(f, os.O_CREATE|os.O_WRONLY, 0600)
	if err != nil {
		return false
	}
	held = h
	return syscall.Flock(int(h.Fd()), syscall.LOCK_EX|syscall.LOCK_NB) == nil
}
