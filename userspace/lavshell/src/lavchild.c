/* SPDX-License-Identifier: GPL-2.0-only */
#define _POSIX_C_SOURCE 200809L
#include "lavchild.h"

#include <errno.h>
#include <signal.h>
#include <time.h>
#include <sys/wait.h>

#define REAP_POLL_MS 10

int lav_process_stop_and_reap(pid_t child, unsigned int grace_ms)
{
	struct timespec pause = { 0, REAP_POLL_MS * 1000000L };
	unsigned int attempts = grace_ms / REAP_POLL_MS +
		(grace_ms % REAP_POLL_MS != 0);
	unsigned int i;
	pid_t result;

	if (child <= 0) {
		errno = EINVAL;
		return -1;
	}
	if (kill(child, SIGTERM) != 0 && errno != ESRCH)
		return -1;

	for (i = 0; i <= attempts; i++) {
		result = waitpid(child, NULL, WNOHANG);
		if (result == child || (result < 0 && errno == ECHILD))
			return 0;
		if (result < 0 && errno != EINTR)
			return -1;
		if (i < attempts)
			(void)nanosleep(&pause, NULL);
	}

	if (kill(child, SIGKILL) != 0 && errno != ESRCH)
		return -1;
	do {
		result = waitpid(child, NULL, 0);
	} while (result < 0 && errno == EINTR);
	if (result == child || (result < 0 && errno == ECHILD))
		return 0;
	if (result >= 0)
		errno = ECHILD;
	return -1;
}
