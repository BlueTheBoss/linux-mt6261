/* SPDX-License-Identifier: GPL-2.0-only */
#define _POSIX_C_SOURCE 200809L
#include "lavchild.h"

#include <assert.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

static pid_t start_waiting_child(int ignore_term)
{
	pid_t child = fork();
	assert(child >= 0);
	if (child == 0) {
		if (ignore_term)
			(void)signal(SIGTERM, SIG_IGN);
		for (;;)
			pause();
	}
	return child;
}

static void assert_reaped(pid_t child)
{
	int status;
	errno = 0;
	assert(waitpid(child, &status, WNOHANG) == -1 && errno == ECHILD);
}

int main(void)
{
	pid_t child = start_waiting_child(0);
	assert(lav_process_stop_and_reap(child, 100) == 0);
	assert_reaped(child);

	child = start_waiting_child(1);
	assert(lav_process_stop_and_reap(child, 30) == 0);
	assert_reaped(child);

	errno = 0;
	assert(lav_process_stop_and_reap(-1, 1) == -1 && errno == EINVAL);
	puts("LavChild TERM/KILL/reap cases passed");
	return 0;
}
