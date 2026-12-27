/* SPDX-License-Identifier: GPL-2.0-only */
/* Minimal NOMMU process execution reproduction suite for Gate A (rc=139).
 * Tests direct execve, vfork+execve, vfork+execvp, pipe+dup2, and repeated
 * applet execution with exact waitpid status/signal reporting.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

static int failures;

static void report_status(const char *label, int st, int err, int expected)
{
	if (err) {
		printf("%s: FAIL errno=%d\n", label, err);
		failures++;
	} else if (WIFEXITED(st)) {
		int code = WEXITSTATUS(st);
		printf("%s: exit=%d%s\n", label, code,
		       code == expected ? "" : " expected-mismatch");
		if (code != expected)
			failures++;
	} else if (WIFSIGNALED(st)) {
		printf("%s: signal=%d\n", label, WTERMSIG(st));
		failures++;
	} else {
		printf("%s: other=0x%x\n", label, st);
		failures++;
	}
	fflush(stdout);
}

static void run_execve(const char *label, const char *path, char *const argv[],
		      int expected)
{
	char *envp[] = { "PATH=/bin:/sbin", "HOME=/", NULL };
	int st = 0;
	pid_t pid = vfork();
	if (pid == 0) {
		execve(path, argv, envp);
		_exit(127);
	}
	if (pid < 0) {
		report_status(label, 0, errno, expected);
		return;
	}
	if (waitpid(pid, &st, 0) < 0)
		report_status(label, 0, errno, expected);
	else
		report_status(label, st, 0, expected);
}

static void run_execvp(const char *label, const char *cmd, char *const argv[],
		      int expected)
{
	int st = 0;
	pid_t pid = vfork();
	if (pid == 0) {
		execvp(cmd, argv);
		_exit(127);
	}
	if (pid < 0) {
		report_status(label, 0, errno, expected);
		return;
	}
	if (waitpid(pid, &st, 0) < 0)
		report_status(label, 0, errno, expected);
	else
		report_status(label, st, 0, expected);
}

static void run_pipe_echo(void)
{
	int pfd[2];
	char buf[64];
	ssize_t n;
	int st = 0;
	char *argv[] = { "/bin/echo", "PIPE-CHILD-OK", NULL };
	char *envp[] = { "PATH=/bin:/sbin", "HOME=/", NULL };
	pid_t pid;

	if (pipe(pfd) != 0) {
		report_status("pipe", 0, errno, 0);
		return;
	}
	pid = vfork();
	if (pid == 0) {
		close(pfd[0]);
		if (dup2(pfd[1], STDOUT_FILENO) < 0)
			_exit(126);
		close(pfd[1]);
		execve("/bin/echo", argv, envp);
		_exit(127);
	}
	close(pfd[1]);
	n = read(pfd[0], buf, sizeof(buf) - 1);
	close(pfd[0]);
	if (waitpid(pid, &st, 0) < 0) {
		report_status("pipe-echo", 0, errno, 0);
		return;
	}
	if (n > 0) {
		buf[n] = '\0';
		while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r'))
			buf[--n] = '\0';
		printf("pipe-echo: data='%s' exit=%d sig=%d\n",
		       buf, WIFEXITED(st) ? WEXITSTATUS(st) : -1,
		       WIFSIGNALED(st) ? WTERMSIG(st) : 0);
		if (strcmp(buf, "PIPE-CHILD-OK") != 0 || !WIFEXITED(st) ||
		    WEXITSTATUS(st) != 0)
			failures++;
	} else {
		printf("pipe-echo: empty n=%d exit=%d sig=%d\n",
		       (int)n, WIFEXITED(st) ? WEXITSTATUS(st) : -1,
		       WIFSIGNALED(st) ? WTERMSIG(st) : 0);
		failures++;
	}
	fflush(stdout);
}

int main(void)
{
	char *a_true[] = { "/bin/true", NULL };
	char *a_false[] = { "/bin/false", NULL };
	char *a_true_p[] = { "true", NULL };
	char *a_false_p[] = { "false", NULL };
	char *a_echo[] = { "/bin/echo", "ARG-OK", NULL };
	char *a_env[] = { "/bin/env", NULL };

	if (!getenv("PATH"))
		setenv("PATH", "/bin:/sbin", 1);
	printf("EXEC-REPRO: start\n");
	fflush(stdout);
	run_execve("execve-true", "/bin/true", a_true, 0);
	run_execve("execve-false", "/bin/false", a_false, 1);
	run_execvp("execvp-true", "true", a_true_p, 0);
	run_execvp("execvp-false", "false", a_false_p, 1);
	run_execve("execve-echo", "/bin/echo", a_echo, 0);
	run_execve("execve-env", "/bin/env", a_env, 0);
	run_pipe_echo();
	printf("EXEC-REPRO: %s\n", failures ? "FAIL" : "PASS");
	fflush(stdout);
	return failures ? 1 : 0;
}
