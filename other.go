//go:build !windows

package main

import (
	"fmt"
	"os/exec"
	"syscall"
)

func prep(c *exec.Cmd) { c.SysProcAttr = &syscall.SysProcAttr{Setpgid: true} }
func kill(c *exec.Cmd) { syscall.Kill(-c.Process.Pid, syscall.SIGKILL) }
func open(url string)  { fmt.Println(url) }
