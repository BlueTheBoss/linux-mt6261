/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LAVCHILD_H
#define LAVCHILD_H

#include <sys/types.h>

/* Stop a direct child, wait briefly, then force and reap it if still alive. */
int lav_process_stop_and_reap(pid_t child, unsigned int grace_ms);

#endif
