/* SPDX-License-Identifier: GPL-2.0-only */
#include "lavcalc.h"

#include <stdio.h>
#include <string.h>

struct test_case {
	const char *expression;
	lavcalc_status_t status;
	const char *result;
};

int main(void)
{
	static const struct test_case cases[] = {
		{"2+3*4", LAVCALC_OK, "14"},
		{"(2+3)*4", LAVCALC_OK, "20"},
		{"-2.5*4", LAVCALC_OK, "-10"},
		{"--1", LAVCALC_OK, "1"},
		{"-(1+2)", LAVCALC_OK, "-3"},
		{".125+0.0001", LAVCALC_OK, "0.1251"},
		{"1/3", LAVCALC_OK, "0.3333"},
		{"2/3", LAVCALC_OK, "0.6666"},
		{"-1/3", LAVCALC_OK, "-0.3333"},
		{"1/0.0001", LAVCALC_OK, "10000"},
		{"1000000*1000000", LAVCALC_OK, "1000000000000"},
		{"-922337203685477.5808*1", LAVCALC_OK,
		 "-922337203685477.5808"},
		{"-922337203685477.5808/-1", LAVCALC_RANGE, NULL},
		{"50%*10", LAVCALC_OK, "5"},
		{"-922337203685477.5808", LAVCALC_OK,
		 "-922337203685477.5808"},
		{"1+", LAVCALC_SYNTAX, NULL},
		{"(1+2", LAVCALC_SYNTAX, NULL},
		{"1/0", LAVCALC_DIV_ZERO, NULL},
		{"922337203685477.5808", LAVCALC_RANGE, NULL},
		{"922337203685477.5807+0.0001", LAVCALC_RANGE, NULL},
		{"999999999999999*999999999999999", LAVCALC_RANGE, NULL},
		{"1.00001", LAVCALC_SYNTAX, NULL},
		{"12//4", LAVCALC_SYNTAX, NULL},
	};
	unsigned int i;

	for (i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
		int64_t value = 0;
		char formatted[64];
		lavcalc_status_t status = lavcalc_eval(cases[i].expression, &value);

		if (status != cases[i].status) {
			fprintf(stderr, "%s: status %d, expected %d\n",
				cases[i].expression, status, cases[i].status);
			return 1;
		}
		if (cases[i].result &&
		    (lavcalc_format(value, formatted, sizeof(formatted)) < 0 ||
		     strcmp(formatted, cases[i].result))) {
			fprintf(stderr, "%s: result %s, expected %s\n",
				cases[i].expression, formatted, cases[i].result);
			return 1;
		}
	}
	{
		lavcalc_history_t history;
		lavcalc_memory_t memory;
		int64_t value;

		lavcalc_history_init(&history);
		if (lavcalc_history_count(&history) != 0 ||
		    lavcalc_history_get(&history, 0, &value) != LAVCALC_EMPTY)
			return 1;
		for (i = 0; i < LAVCALC_HISTORY_CAPACITY + 2; i++)
			lavcalc_history_push(&history, (int64_t)i * LAVCALC_SCALE);
		if (lavcalc_history_count(&history) != LAVCALC_HISTORY_CAPACITY ||
		    lavcalc_history_get(&history, 0, &value) != LAVCALC_OK ||
		    value != 9 * LAVCALC_SCALE ||
		    lavcalc_history_get(&history, LAVCALC_HISTORY_CAPACITY - 1,
				       &value) != LAVCALC_OK ||
		    value != 2 * LAVCALC_SCALE ||
		    lavcalc_history_get(&history, LAVCALC_HISTORY_CAPACITY,
				       &value) != LAVCALC_EMPTY)
			return 1;

		lavcalc_memory_init(&memory);
		if (lavcalc_memory_recall(&memory, &value) != LAVCALC_EMPTY ||
		    lavcalc_memory_add(&memory, 25 * LAVCALC_SCALE) != LAVCALC_OK ||
		    lavcalc_memory_subtract(&memory, 7 * LAVCALC_SCALE) != LAVCALC_OK ||
		    lavcalc_memory_recall(&memory, &value) != LAVCALC_OK ||
		    value != 18 * LAVCALC_SCALE ||
		    lavcalc_memory_store(&memory, INT64_MAX) != LAVCALC_OK ||
		    lavcalc_memory_add(&memory, 1) != LAVCALC_RANGE ||
		    lavcalc_memory_recall(&memory, &value) != LAVCALC_OK ||
		    value != INT64_MAX)
			return 1;
		lavcalc_memory_clear(&memory);
		if (lavcalc_memory_recall(&memory, &value) != LAVCALC_EMPTY)
			return 1;
	}
	puts("lavcalc cases passed");
	return 0;
}
