/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3C lightweight native C interactive shell for LavOS NOMMU.
 *
 * Designed for 4 MiB PSRAM: single static bFLT binary (~25-35 KiB), zero
 * dynamic allocation during prompt loop, supports built-in coreutils,
 * filesystem inspection, device diagnostics, and vfork()+execve() of
 * external bFLT binaries on SD ROMFS (/mnt/bin/...).
 */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <unistd.h>

static int tty_fd = -1;
static int kmsg_fd = -1;

static void write_all(int fd, const char *s, size_t len)
{
	while (len > 0) {
		ssize_t n = write(fd, s, len);
		if (n <= 0)
			break;
		s += n;
		len -= (size_t)n;
	}
}

static void out(const char *s)
{
	if (tty_fd >= 0)
		write_all(tty_fd, s, strlen(s));
	if (kmsg_fd >= 0)
		write_all(kmsg_fd, s, strlen(s));
}

static void cat_file(const char *path, int max_bytes)
{
	char buf[256];
	int fd = open(path, O_RDONLY);
	int total = 0;

	if (fd < 0) {
		out("open failed\n");
		return;
	}
	while (max_bytes <= 0 || total < max_bytes) {
		size_t want = sizeof(buf);
		if (max_bytes > 0 && (size_t)(max_bytes - total) < want)
			want = (size_t)(max_bytes - total);
		ssize_t n = read(fd, buf, want);
		if (n <= 0)
			break;
		if (tty_fd >= 0)
			write_all(tty_fd, buf, (size_t)n);
		total += (int)n;
	}
	close(fd);
}

static void cmd_ls(const char *path)
{
	DIR *d = opendir(path && path[0] ? path : ".");
	struct dirent *ent;

	if (!d) {
		out("ls: cannot open directory\n");
		return;
	}
	while ((ent = readdir(d)) != NULL) {
		out(ent->d_name);
		out("\n");
	}
	closedir(d);
}

static void cmd_rootfs(void)
{
	struct statfs fs;
	char mounts[4096];
	char msg[160];
	ssize_t n;
	int fd;
	int sd_root = 0;

	if (statfs("/", &fs) != 0) {
		out("rootfs: statfs(/) failed\n");
		return;
	}
	fd = open("/proc/mounts", O_RDONLY);
	if (fd >= 0) {
		n = read(fd, mounts, sizeof(mounts) - 1);
		close(fd);
		if (n > 0) {
			mounts[n] = '\0';
			sd_root = strstr(mounts, "/dev/mmcblk0p1 / romfs ro") != NULL;
		}
	}
	if (sd_root && (unsigned long)fs.f_type == 0x7275UL) {
		snprintf(msg, sizeof(msg),
			 "root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x%lx\n",
			 (unsigned long)fs.f_type);
	} else {
		snprintf(msg, sizeof(msg),
			 "root=/ source=unconfirmed f_type=0x%lx\n",
			 (unsigned long)fs.f_type);
	}
	out(msg);
}

static void cmd_exec(char *cmd, char *args)
{
	char *argv[16];
	char *envp[] = { "PATH=/bin:/sbin:/mnt/bin", "HOME=/", "TERM=vt100", NULL };
	int argc = 0;
	pid_t pid;
	int status = 0;
	char result[64];

	argv[argc++] = cmd;
	while (args && *args && argc < 15) {
		while (*args == ' ')
			args++;
		if (!*args)
			break;
		argv[argc++] = args;
		while (*args && *args != ' ')
			args++;
		if (*args == ' ')
			*args++ = '\0';
	}
	argv[argc] = NULL;

	pid = vfork();
	if (pid == 0) {
		if (dup2(tty_fd, STDIN_FILENO) < 0 ||
		    dup2(tty_fd, STDOUT_FILENO) < 0 ||
		    dup2(tty_fd, STDERR_FILENO) < 0)
			_exit(126);
		execve(cmd, argv, envp);
		_exit(127);
	}
	if (pid < 0) {
		out("vfork failed\n");
		return;
	}
	if (waitpid(pid, &status, 0) < 0) {
		out("waitpid failed\n");
		return;
	}
	if (WIFEXITED(status)) {
		snprintf(result, sizeof(result), "exec exit=%d\n",
			 WEXITSTATUS(status));
		out(result);
	} else if (WIFSIGNALED(status)) {
		snprintf(result, sizeof(result), "exec signal=%d\n",
			 WTERMSIG(status));
		out(result);
	} else {
		out("exec child stopped\n");
	}
}

static void handle_line(char *line)
{
	char *arg;
	size_t n = strlen(line);

	while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r' || line[n - 1] == ' '))
		line[--n] = '\0';
	if (n == 0)
		return;

	arg = strchr(line, ' ');
	if (arg) {
		*arg++ = '\0';
		while (*arg == ' ')
			arg++;
	}

	if (strcmp(line, "help") == 0) {
		out("LavOS lavsh: help echo pwd cd ls cat uname rootfs meminfo uptime interrupts dmesg ledon ledoff exec exit\n");
	} else if (strcmp(line, "echo") == 0) {
		if (arg)
			out(arg);
		out("\n");
	} else if (strcmp(line, "pwd") == 0) {
		char cwd[128];
		if (getcwd(cwd, sizeof(cwd))) {
			out(cwd);
			out("\n");
		}
	} else if (strcmp(line, "cd") == 0) {
		if (chdir(arg && arg[0] ? arg : "/") != 0)
			out("cd failed\n");
	} else if (strcmp(line, "ls") == 0) {
		cmd_ls(arg);
	} else if (strcmp(line, "cat") == 0) {
		if (arg && arg[0])
			cat_file(arg, 0);
		else
			out("usage: cat <path>\n");
	} else if (strcmp(line, "uname") == 0) {
		cat_file("/proc/version", 0);
	} else if (strcmp(line, "rootfs") == 0) {
		cmd_rootfs();
	} else if (strcmp(line, "meminfo") == 0) {
		cat_file("/proc/meminfo", 0);
	} else if (strcmp(line, "uptime") == 0) {
		cat_file("/proc/uptime", 0);
	} else if (strcmp(line, "interrupts") == 0) {
		cat_file("/proc/interrupts", 0);
	} else if (strcmp(line, "dmesg") == 0) {
		cat_file("/dev/kmsg", 512);
	} else if (strcmp(line, "ledon") == 0) {
		int fd = open("/sys/class/leds/lavos:keypad/brightness", O_WRONLY);
		if (fd >= 0) {
			(void)write(fd, "1\n", 2);
			close(fd);
			out("LED ON\n");
		} else {
			out("LED open failed\n");
		}
	} else if (strcmp(line, "ledoff") == 0) {
		int fd = open("/sys/class/leds/lavos:keypad/brightness", O_WRONLY);
		if (fd >= 0) {
			(void)write(fd, "0\n", 2);
			close(fd);
			out("LED OFF\n");
		} else {
			out("LED open failed\n");
		}
	} else if (strcmp(line, "exec") == 0) {
		if (arg && arg[0]) {
			char *sub = strchr(arg, ' ');
			if (sub) {
				*sub++ = '\0';
				while (*sub == ' ')
					sub++;
			}
			cmd_exec(arg, sub);
		}
	} else if (strcmp(line, "exit") == 0) {
		_exit(0);
	} else {
		out("unknown command\n");
	}
}

int main(int argc, char **argv)
{
	char line[128];
	int tries;
	if (argc > 1 && strcmp(argv[1], "--validate-exec") == 0)
		return 0;

	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	out("<6>LAVSH-3C: ready (started from execve)\n");
	/* Honor an inherited terminal so LavSH can also run over a PTY. */
	if (isatty(STDIN_FILENO)) {
		tty_fd = STDIN_FILENO;
		write_all(tty_fd, "LavOS shell ready. Type help.\n", 30);
	}
	for (;;) {
		if (tty_fd < 0) {
			for (tries = 0; tries < 30; tries++) {
				tty_fd = open("/dev/ttyGS0", O_RDWR);
				if (tty_fd >= 0)
					break;
				sleep(1);
			}
			if (tty_fd < 0)
				return 0;
			write_all(tty_fd, "LavOS shell ready. Type help.\n", 30);
		}
		ssize_t n;
		write_all(tty_fd, "lavos# ", 7);
		n = read(tty_fd, line, sizeof(line) - 1);
		if (n <= 0) {
			close(tty_fd);
			tty_fd = -1;
			sleep(1);
			continue;
		}
		line[n] = '\0';
		handle_line(line);
	}
	return 0;
}
