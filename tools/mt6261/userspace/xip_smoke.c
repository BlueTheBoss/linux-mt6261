/* SPDX-License-Identifier: GPL-2.0-only
 * xip_smoke.c - Deterministic non-FLAT_FLAG_RAM bFLT XIP prototype (OPT-05).
 * Exercises function calls, writable globals, BSS zero-init, stack, argc/argv,
 * and syscall exit status.
 */
#include <stdio.h>

static int g_init = 41;
static int g_bss;

static int add_one(int x)
{
	volatile int stack_var = 1;
	return x + stack_var;
}

int main(int argc, char **argv)
{
	int res = add_one(g_init);
	printf("xip_smoke: init=%d bss=%d res=%d argc=%d arg0=%s\n",
	       g_init, g_bss, res, argc, argc > 0 ? argv[0] : "");
	g_bss = res;
	return (res == 42 && g_bss == 42) ? 0 : 1;
}
