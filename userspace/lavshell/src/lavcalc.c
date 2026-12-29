/* SPDX-License-Identifier: GPL-2.0-only */
#include "lavcalc.h"

#include <limits.h>
#include <stdio.h>
#include <string.h>

typedef struct {
	const char *cursor;
	lavcalc_status_t status;
} lavcalc_parser_t;

static void skip_space(lavcalc_parser_t *parser)
{
	while (*parser->cursor == ' ' || *parser->cursor == '\t')
		parser->cursor++;
}

static uint64_t magnitude(int64_t value)
{
	if (value >= 0)
		return (uint64_t)value;
	return (uint64_t)(-(value + 1)) + 1;
}

static int signed_value(uint64_t value, int negative, int64_t *result)
{
	uint64_t limit = negative ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX;

	if (value > limit)
		return -1;
	if (negative) {
		if (value == (uint64_t)INT64_MAX + 1)
			*result = INT64_MIN;
		else
			*result = -(int64_t)value;
	} else {
		*result = (int64_t)value;
	}
	return 0;
}

static int parse_expression(lavcalc_parser_t *parser, int64_t *result);

static int parse_number(lavcalc_parser_t *parser, int negative, int64_t *result)
{
	const uint64_t scale = (uint64_t)LAVCALC_SCALE;
	uint64_t limit = negative ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX;
	uint64_t whole = 0;
	uint64_t fraction = 0;
	unsigned int fraction_digits = 0;
	int integer_digits = 0;

	while (*parser->cursor >= '0' && *parser->cursor <= '9') {
		unsigned int digit = (unsigned int)(*parser->cursor - '0');
		if (whole > (limit / scale - digit) / 10) {
			parser->status = LAVCALC_RANGE;
			return -1;
		}
		whole = whole * 10 + digit;
		integer_digits++;
		parser->cursor++;
	}
	if (*parser->cursor == '.') {
		parser->cursor++;
		while (*parser->cursor >= '0' && *parser->cursor <= '9') {
			if (fraction_digits == 4) {
				parser->status = LAVCALC_SYNTAX;
				return -1;
			}
			fraction = fraction * 10 +
				(unsigned int)(*parser->cursor - '0');
			fraction_digits++;
			parser->cursor++;
		}
	}
	if (!integer_digits && !fraction_digits) {
		parser->status = LAVCALC_SYNTAX;
		return -1;
	}
	while (fraction_digits++ < 4)
		fraction *= 10;
	if (whole > limit / scale || whole * scale > limit - fraction) {
		parser->status = LAVCALC_RANGE;
		return -1;
	}
	return signed_value(whole * scale + fraction, negative, result);
}

static int parse_primary(lavcalc_parser_t *parser, int negative,
			 int64_t *result)
{
	skip_space(parser);
	if (*parser->cursor == '(') {
		if (negative) {
			parser->status = LAVCALC_SYNTAX;
			return -1;
		}
		parser->cursor++;
		if (parse_expression(parser, result) != 0)
			return -1;
		skip_space(parser);
		if (*parser->cursor != ')') {
			parser->status = LAVCALC_SYNTAX;
			return -1;
		}
		parser->cursor++;
		return 0;
	}
	return parse_number(parser, negative, result);
}

static int parse_unary(lavcalc_parser_t *parser, int64_t *result)
{
	int negative = 0;

	skip_space(parser);
	while (*parser->cursor == '+' || *parser->cursor == '-') {
		if (*parser->cursor == '-')
			negative = !negative;
		parser->cursor++;
		skip_space(parser);
	}
	if (*parser->cursor == '(') {
		if (parse_primary(parser, 0, result) != 0)
			return -1;
		if (negative) {
			if (*result == INT64_MIN) {
				parser->status = LAVCALC_RANGE;
				return -1;
			}
			*result = -*result;
		}
	} else if (parse_primary(parser, negative, result) != 0) {
		return -1;
	}
	skip_space(parser);
	while (*parser->cursor == '%') {
		*result /= 100;
		parser->cursor++;
		skip_space(parser);
	}
	return 0;
}

static int checked_add(int64_t left, int64_t right, int64_t *result)
{
	if ((right > 0 && left > INT64_MAX - right) ||
	    (right < 0 && left < INT64_MIN - right))
		return -1;
	*result = left + right;
	return 0;
}

static int checked_subtract(int64_t left, int64_t right, int64_t *result)
{
	if ((right < 0 && left > INT64_MAX + right) ||
	    (right > 0 && left < INT64_MIN + right))
		return -1;
	*result = left - right;
	return 0;
}

void lavcalc_history_init(lavcalc_history_t *history)
{
	if (history)
		memset(history, 0, sizeof(*history));
}

void lavcalc_history_push(lavcalc_history_t *history, int64_t value)
{
	if (!history)
		return;
	history->values[history->next] = value;
	history->next = (history->next + 1) % LAVCALC_HISTORY_CAPACITY;
	if (history->count < LAVCALC_HISTORY_CAPACITY)
		history->count++;
}

unsigned int lavcalc_history_count(const lavcalc_history_t *history)
{
	return history ? history->count : 0;
}

lavcalc_status_t lavcalc_history_get(const lavcalc_history_t *history,
				     unsigned int newest_index, int64_t *value)
{
	unsigned int index;

	if (!history || !value)
		return LAVCALC_SYNTAX;
	if (newest_index >= history->count)
		return LAVCALC_EMPTY;
	index = (history->next + LAVCALC_HISTORY_CAPACITY - 1 - newest_index) %
		LAVCALC_HISTORY_CAPACITY;
	*value = history->values[index];
	return LAVCALC_OK;
}

void lavcalc_memory_init(lavcalc_memory_t *memory)
{
	if (memory)
		memset(memory, 0, sizeof(*memory));
}

void lavcalc_memory_clear(lavcalc_memory_t *memory)
{
	if (memory)
		memset(memory, 0, sizeof(*memory));
}

lavcalc_status_t lavcalc_memory_store(lavcalc_memory_t *memory, int64_t value)
{
	if (!memory)
		return LAVCALC_SYNTAX;
	memory->value = value;
	memory->valid = 1;
	return LAVCALC_OK;
}

static lavcalc_status_t memory_combine(lavcalc_memory_t *memory, int64_t value,
				       int subtract)
{
	int64_t combined;
	int overflow;

	if (!memory)
		return LAVCALC_SYNTAX;
	overflow = subtract ? checked_subtract(memory->valid ? memory->value : 0,
						       value, &combined) :
					checked_add(memory->valid ? memory->value : 0,
					    value, &combined);
	if (overflow)
		return LAVCALC_RANGE;
	memory->value = combined;
	memory->valid = 1;
	return LAVCALC_OK;
}

lavcalc_status_t lavcalc_memory_add(lavcalc_memory_t *memory, int64_t value)
{
	return memory_combine(memory, value, 0);
}

lavcalc_status_t lavcalc_memory_subtract(lavcalc_memory_t *memory, int64_t value)
{
	return memory_combine(memory, value, 1);
}

lavcalc_status_t lavcalc_memory_recall(const lavcalc_memory_t *memory,
				       int64_t *value)
{
	if (!memory || !value)
		return LAVCALC_SYNTAX;
	if (!memory->valid)
		return LAVCALC_EMPTY;
	*value = memory->value;
	return LAVCALC_OK;
}

static int add_magnitude(uint64_t *total, uint64_t value, uint64_t limit)
{
	if (value > limit - *total)
		return -1;
	*total += value;
	return 0;
}

static int multiply_fixed(int64_t left, int64_t right, int64_t *result)
{
	const uint64_t scale = (uint64_t)LAVCALC_SCALE;
	uint64_t a = magnitude(left);
	uint64_t b = magnitude(right);
	uint64_t aq = a / scale, ar = a % scale;
	uint64_t bq = b / scale, br = b % scale;
	int negative = (left < 0) != (right < 0);
	uint64_t limit = negative ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX;
	uint64_t total = 0;
	uint64_t unit = bq * scale;

	if (unit && aq > limit / unit)
		return -1;
	if (add_magnitude(&total, aq * unit, limit) != 0 ||
	    add_magnitude(&total, aq * br, limit) != 0 ||
	    add_magnitude(&total, bq * ar, limit) != 0 ||
	    add_magnitude(&total, (ar * br) / scale, limit) != 0)
		return -1;
	return signed_value(total, negative, result);
}

static uint64_t fractional_quotient(uint64_t numerator, uint64_t denominator)
{
	uint64_t quotient = 0;
	unsigned int digit_index;

	if (!numerator)
		return 0;
	for (digit_index = 0; digit_index < 4; digit_index++) {
		uint64_t remainder = 0;
		uint64_t threshold = denominator - numerator;
		uint64_t digit = 0;
		unsigned int place;

		for (place = 0; place < 10; place++) {
			if (remainder >= threshold) {
				remainder -= threshold;
				digit++;
			} else {
				remainder += numerator;
			}
		}
		quotient = quotient * 10 + digit;
		numerator = remainder;
	}
	return quotient;
}

static int divide_fixed(int64_t left, int64_t right, int64_t *result)
{
	const uint64_t scale = (uint64_t)LAVCALC_SCALE;
	uint64_t a = magnitude(left);
	uint64_t b = magnitude(right);
	uint64_t q, rem, total, limit;
	int negative = (left < 0) != (right < 0);

	if (!b)
		return -2;
	limit = negative ? (uint64_t)INT64_MAX + 1 : (uint64_t)INT64_MAX;
	q = a / b;
	rem = a % b;
	if (q > limit / scale)
		return -1;
	total = q * scale;
	if (add_magnitude(&total, fractional_quotient(rem, b), limit) != 0)
		return -1;
	return signed_value(total, negative, result);
}

static int parse_term(lavcalc_parser_t *parser, int64_t *result)
{
	if (parse_unary(parser, result) != 0)
		return -1;
	for (;;) {
		char operation;
		int64_t right, combined;

		skip_space(parser);
		operation = *parser->cursor;
		if (operation != '*' && operation != '/')
			return 0;
		parser->cursor++;
		if (parse_unary(parser, &right) != 0)
			return -1;
		if (operation == '*') {
			if (multiply_fixed(*result, right, &combined) != 0) {
				parser->status = LAVCALC_RANGE;
				return -1;
			}
		} else {
			int error = divide_fixed(*result, right, &combined);
			if (error == -2) {
				parser->status = LAVCALC_DIV_ZERO;
				return -1;
			}
			if (error != 0) {
				parser->status = LAVCALC_RANGE;
				return -1;
			}
		}
		*result = combined;
	}
}

static int parse_expression(lavcalc_parser_t *parser, int64_t *result)
{
	if (parse_term(parser, result) != 0)
		return -1;
	for (;;) {
		char operation;
		int64_t right, combined;

		skip_space(parser);
		operation = *parser->cursor;
		if (operation != '+' && operation != '-')
			return 0;
		parser->cursor++;
		if (parse_term(parser, &right) != 0)
			return -1;
		if ((operation == '+' ? checked_add(*result, right, &combined) :
		     checked_subtract(*result, right, &combined)) != 0) {
			parser->status = LAVCALC_RANGE;
			return -1;
		}
		*result = combined;
	}
}

lavcalc_status_t lavcalc_eval(const char *expression, int64_t *result)
{
	lavcalc_parser_t parser;
	size_t length = 0;

	if (!expression || !result)
		return LAVCALC_SYNTAX;
	while (expression[length] && length <= LAVCALC_MAX_EXPRESSION)
		length++;
	if (!length)
		return LAVCALC_SYNTAX;
	if (length > LAVCALC_MAX_EXPRESSION)
		return LAVCALC_RANGE;
	parser.cursor = expression;
	parser.status = LAVCALC_OK;
	if (parse_expression(&parser, result) != 0)
		return parser.status;
	skip_space(&parser);
	return *parser.cursor ? LAVCALC_SYNTAX : LAVCALC_OK;
}

int lavcalc_format(int64_t value, char *buffer, size_t capacity)
{
	uint64_t absolute;
	uint64_t whole, fraction;
	char fractional[5];
	int end, written;

	if (!buffer || !capacity)
		return -1;
	absolute = magnitude(value);
	whole = absolute / (uint64_t)LAVCALC_SCALE;
	fraction = absolute % (uint64_t)LAVCALC_SCALE;
	if (!fraction) {
		written = snprintf(buffer, capacity, "%s%llu", value < 0 ? "-" : "",
				   (unsigned long long)whole);
	} else {
		snprintf(fractional, sizeof(fractional), "%04llu",
			 (unsigned long long)fraction);
		end = (int)strlen(fractional);
		while (end > 0 && fractional[end - 1] == '0')
			fractional[--end] = '\0';
		written = snprintf(buffer, capacity, "%s%llu.%s",
				   value < 0 ? "-" : "",
				   (unsigned long long)whole, fractional);
	}
	return written < 0 || (size_t)written >= capacity ? -1 : written;
}
