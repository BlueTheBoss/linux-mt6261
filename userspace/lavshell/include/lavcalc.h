/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LAVCALC_H
#define LAVCALC_H

#include <stddef.h>
#include <stdint.h>

#define LAVCALC_SCALE 10000LL
#define LAVCALC_MAX_EXPRESSION 128

typedef enum {
	LAVCALC_OK = 0,
	LAVCALC_SYNTAX,
	LAVCALC_DIV_ZERO,
	LAVCALC_RANGE,
} lavcalc_status_t;

lavcalc_status_t lavcalc_eval(const char *expression, int64_t *result);
int lavcalc_format(int64_t value, char *buffer, size_t capacity);

#endif
