/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LAVCALC_H
#define LAVCALC_H

#include <stddef.h>
#include <stdint.h>

#define LAVCALC_SCALE 10000LL
#define LAVCALC_MAX_EXPRESSION 128
#define LAVCALC_HISTORY_CAPACITY 8

typedef enum {
	LAVCALC_OK = 0,
	LAVCALC_SYNTAX,
	LAVCALC_DIV_ZERO,
	LAVCALC_RANGE,
	LAVCALC_EMPTY,
} lavcalc_status_t;

typedef struct {
	int64_t values[LAVCALC_HISTORY_CAPACITY];
	unsigned int next;
	unsigned int count;
} lavcalc_history_t;

typedef struct {
	int64_t value;
	int valid;
} lavcalc_memory_t;

lavcalc_status_t lavcalc_eval(const char *expression, int64_t *result);
int lavcalc_format(int64_t value, char *buffer, size_t capacity);
void lavcalc_history_init(lavcalc_history_t *history);
void lavcalc_history_push(lavcalc_history_t *history, int64_t value);
unsigned int lavcalc_history_count(const lavcalc_history_t *history);
lavcalc_status_t lavcalc_history_get(const lavcalc_history_t *history,
				     unsigned int newest_index, int64_t *value);
void lavcalc_memory_init(lavcalc_memory_t *memory);
void lavcalc_memory_clear(lavcalc_memory_t *memory);
lavcalc_status_t lavcalc_memory_store(lavcalc_memory_t *memory, int64_t value);
lavcalc_status_t lavcalc_memory_add(lavcalc_memory_t *memory, int64_t value);
lavcalc_status_t lavcalc_memory_subtract(lavcalc_memory_t *memory, int64_t value);
lavcalc_status_t lavcalc_memory_recall(const lavcalc_memory_t *memory,
				       int64_t *value);

#endif
