/* SPDX-License-Identifier: GPL-2.0-only */
/* PIC uClibc-ng application used only by the disposable NOR guest fixture. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static volatile uint32_t initialized = 0x13579bdfU;
static volatile uint32_t zero_initialized;
static volatile uint32_t calls;

static uint32_t helper(uint32_t value)
{
	calls++;
	return value + 17U;
}

int main(int argc, char **argv)
{
	const char *env = getenv("APP_XIP_PROBE");
	int valid = argc == 3 && argv && argv[1] && argv[2] &&
		strcmp(argv[1], "app-xip-probe") == 0 &&
		strncmp(argv[2], "iteration=", 10) == 0 && env &&
		strcmp(env, "1") == 0 && initialized == 0x13579bdfU &&
		zero_initialized == 0 && helper(25U) == 42U && calls == 1;
	printf("XIP-TINY-OK PIC-LIBC argc=%d arg=%s env=%s init=%u bss=%u calls=%u\n",
	       argc, argv[1], env ? env : "missing", initialized,
	       zero_initialized, calls);
	if (write(STDOUT_FILENO, "PIC-LIBC-SYSCALL\n", 17) != 17)
		valid = 0;
	return valid ? 0 : 41;
}
