/* SPDX-License-Identifier: GPL-2.0-only */
/* Bounded MT6261 clocksource, clockevent and sleep diagnostic. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define PROC_TIMING "/proc/mt6261-timing"
#define PROC_UPTIME "/proc/uptime"
#define PROC_INTERRUPTS "/proc/interrupts"
#define SAMPLE_NS 1000000000ULL
#define MAX_SAMPLES 3600

typedef char lavos_linux318_time_abi_check[
	(sizeof(time_t) == 4 && sizeof(struct timespec) == 8) ? 1 : -1];

struct snapshot {
	uint32_t gpt4_raw;
	uint32_t gpt1_irq;
	uint32_t gpt1_irq_proc;
	uint32_t gpt1_control;
	uint32_t gpt1_match;
	uint32_t gpt1_prescaler;
	uint32_t gpt4_control;
	uint32_t gpt4_nominal_hz;
	uint32_t gpt1_nominal_hz;
	uint32_t kernel_hz;
	uint64_t uptime_ns;
	int64_t monotonic_ns;
	int64_t realtime_ns;
};

static int fail(const char *stage)
{
	fprintf(stderr, "LAVTIME-ERROR stage=%s errno=%d\n", stage, errno);
	return -1;
}

static int read_text(const char *path, char *buffer, size_t capacity)
{
	int fd;
	ssize_t count;

	if (capacity < 2)
		return -1;
	fd = open(path, O_RDONLY);
	if (fd < 0)
		return -1;
	count = read(fd, buffer, capacity - 1);
	close(fd);
	if (count < 0)
		return -1;
	buffer[count] = '\0';
	return 0;
}

static int parse_u32(const char *text, const char *key, uint32_t *value)
{
	char prefix[64];
	const char *line;
	char *end;
	unsigned long parsed;
	size_t prefix_len;

	if (snprintf(prefix, sizeof(prefix), "%s=", key) >= (int)sizeof(prefix))
		return -1;
	prefix_len = strlen(prefix);
	line = text;
	while (*line) {
		const char *line_end = strchr(line, '\n');
		size_t line_len = line_end ? (size_t)(line_end - line) : strlen(line);

		if (line_len > prefix_len && !strncmp(line, prefix, prefix_len)) {
			parsed = strtoul(line + prefix_len, &end, 0);
			if (end == line + prefix_len || parsed > 0xffffffffUL)
				return -1;
			*value = (uint32_t)parsed;
			return 0;
		}
		if (!line_end)
			break;
		line = line_end + 1;
	}
	return -1;
}

static int64_t timespec_ns(const struct timespec *ts)
{
	return (int64_t)ts->tv_sec * 1000000000LL + (int64_t)ts->tv_nsec;
}

static int clock_ns(clockid_t id, int64_t *value)
{
	struct timespec ts;
	if (clock_gettime(id, &ts) != 0)
		return -1;
	*value = timespec_ns(&ts);
	return 0;
}

static int parse_uptime_ns(const char *text, uint64_t *value)
{
	const char *p = text;
	uint64_t seconds = 0;
	uint64_t fraction = 0;
	unsigned int digits = 0;

	if (*p < '0' || *p > '9')
		return -1;
	while (*p >= '0' && *p <= '9') {
		seconds = seconds * 10 + (unsigned int)(*p - '0');
		p++;
	}
	if (*p == '.') {
		p++;
		while (*p >= '0' && *p <= '9' && digits < 9) {
			fraction = fraction * 10 + (unsigned int)(*p - '0');
			digits++;
			p++;
		}
		while (*p >= '0' && *p <= '9')
			p++;
	}
	while (digits++ < 9)
		fraction *= 10;
	*value = seconds * 1000000000ULL + fraction;
	return 0;
}

static int read_gpt1_irq_count(uint32_t *value)
{
	char text[2048];
	char *line;
	char *colon;
	char *end;
	unsigned long parsed;

	if (read_text(PROC_INTERRUPTS, text, sizeof(text)) != 0)
		return -1;
	line = strstr(text, "mt6261-gpt1");
	if (!line)
		return -1;
	while (line > text && line[-1] != '\n')
		line--;
	colon = strchr(line, ':');
	if (!colon)
		return -1;
	parsed = strtoul(colon + 1, &end, 10);
	if (end == colon + 1 || parsed > 0xffffffffUL)
		return -1;
	*value = (uint32_t)parsed;
	return 0;
}

static int take_snapshot(struct snapshot *s)
{
	char text[512];

	if (read_text(PROC_TIMING, text, sizeof(text)) != 0)
		return fail("timing_proc_open");
	if (parse_u32(text, "gpt4_raw", &s->gpt4_raw) != 0 ||
	    parse_u32(text, "gpt4_control", &s->gpt4_control) != 0 ||
	    parse_u32(text, "gpt4_nominal_rate_hz", &s->gpt4_nominal_hz) != 0 ||
	    parse_u32(text, "gpt1_nominal_rate_hz", &s->gpt1_nominal_hz) != 0 ||
	    parse_u32(text, "gpt1_interrupt_count", &s->gpt1_irq) != 0 ||
	    parse_u32(text, "gpt1_control", &s->gpt1_control) != 0 ||
	    parse_u32(text, "gpt1_match_register", &s->gpt1_match) != 0 ||
	    parse_u32(text, "gpt1_prescaler_register", &s->gpt1_prescaler) != 0 ||
	    parse_u32(text, "kernel_hz", &s->kernel_hz) != 0)
		return fail("timing_proc_fields");
	if (read_gpt1_irq_count(&s->gpt1_irq_proc) != 0)
		return fail("interrupts_proc");
	if (read_text(PROC_UPTIME, text, sizeof(text)) != 0 ||
	    parse_uptime_ns(text, &s->uptime_ns) != 0)
		return fail("uptime_proc");
	if (clock_ns(CLOCK_MONOTONIC, &s->monotonic_ns) != 0 ||
	    clock_ns(CLOCK_REALTIME, &s->realtime_ns) != 0)
		return fail("clock_gettime");
	return 0;
}

static int sleep_one_second(void)
{
	struct timespec request;
	struct timespec remaining;

	request.tv_sec = 1;
	request.tv_nsec = 0;
	while (nanosleep(&request, &remaining) != 0) {
		if (errno != EINTR)
			return -1;
		request = remaining;
	}
	return 0;
}

int main(int argc, char **argv)
{
	struct snapshot start;
	struct snapshot before;
	struct snapshot after;
	unsigned long samples = 180;
	unsigned long index;
	unsigned long wraps = 0;
	char source[64] = "unavailable";
	char *end;
	int fd;

	if (argc > 2) {
		fprintf(stderr, "usage: lavtime [samples: 1..%u]\n", MAX_SAMPLES);
		return 2;
	}
	if (argc == 2) {
		samples = strtoul(argv[1], &end, 10);
		if (*argv[1] == '\0' || *end != '\0' || samples == 0 ||
		    samples > MAX_SAMPLES) {
			fprintf(stderr, "lavtime: sample count must be 1..%u\n", MAX_SAMPLES);
			return 2;
		}
	}
	if (take_snapshot(&start) != 0) {
		return 1;
	}
	fd = open("/sys/devices/system/clocksource/clocksource0/current_clocksource",
		  O_RDONLY);
	if (fd >= 0) {
		ssize_t n = read(fd, source, sizeof(source) - 1);
		close(fd);
		if (n > 0) {
			source[n] = '\0';
			source[strcspn(source, "\r\n")] = '\0';
		}
	}
	printf("LAVTIME-START samples=%lu sample_interval_ns=%llu time_t_bytes=%lu timespec_bytes=%lu clocksource=%s kernel_hz=%u gpt4_rate_assumed_hz=%u gpt1_rate_assumed_hz=%u gpt4_wrap_nominal_ms=164930 monotonic_start_ns=%lld realtime_start_ns=%lld uptime_start_ns=%llu\n",
	       samples, (unsigned long long)SAMPLE_NS,
	       (unsigned long)sizeof(time_t), (unsigned long)sizeof(struct timespec),
	       source, start.kernel_hz,
	       start.gpt4_nominal_hz, start.gpt1_nominal_hz,
	       (long long)start.monotonic_ns, (long long)start.realtime_ns,
	       (unsigned long long)start.uptime_ns);
	printf("LAVTIME-REGS gpt4_raw=0x%08x gpt4_control=0x%08x gpt1_control=0x%08x gpt1_match_register=0x%08x gpt1_prescaler_register=0x%08x gpt1_interrupt_count=%u proc_interrupt_count=%u\n",
	       start.gpt4_raw, start.gpt4_control, start.gpt1_control,
	       start.gpt1_match, start.gpt1_prescaler, start.gpt1_irq,
	       start.gpt1_irq_proc);
	fflush(stdout);

	for (index = 1; index <= samples; index++) {
		uint32_t tick_delta;
		uint32_t irq_delta;
		int wrapped;

		if (take_snapshot(&before) != 0 || sleep_one_second() != 0 ||
		    take_snapshot(&after) != 0) {
			fprintf(stderr, "lavtime: snapshot or sleep failed at sample %lu\n", index);
			return 1;
		}
		tick_delta = after.gpt4_raw - before.gpt4_raw;
		irq_delta = after.gpt1_irq_proc - before.gpt1_irq_proc;
		wrapped = after.gpt4_raw < before.gpt4_raw;
		wraps += wrapped;
		printf("LAVTIME-SAMPLE index=%lu sleep_requested_ns=%llu monotonic_start_ns=%lld monotonic_end_ns=%lld monotonic_elapsed_ns=%lld realtime_start_ns=%lld realtime_end_ns=%lld realtime_elapsed_ns=%lld uptime_start_ns=%llu uptime_end_ns=%llu uptime_elapsed_ns=%lld gpt4_start=0x%08x gpt4_end=0x%08x gpt4_delta_ticks=%u gpt4_wrapped=%d gpt1_irq_start=%u gpt1_irq_end=%u gpt1_irq_delta=%u\n",
		       index, (unsigned long long)SAMPLE_NS,
		       (long long)before.monotonic_ns, (long long)after.monotonic_ns,
		       (long long)(after.monotonic_ns - before.monotonic_ns),
		       (long long)before.realtime_ns, (long long)after.realtime_ns,
		       (long long)(after.realtime_ns - before.realtime_ns),
		       (unsigned long long)before.uptime_ns,
		       (unsigned long long)after.uptime_ns,
		       (long long)(after.uptime_ns - before.uptime_ns),
		       before.gpt4_raw, after.gpt4_raw, tick_delta, wrapped,
		       before.gpt1_irq_proc, after.gpt1_irq_proc, irq_delta);
		fflush(stdout);
	}
	if (take_snapshot(&after) != 0) {
		fprintf(stderr, "lavtime: final snapshot failed\n");
		return 1;
	}
	printf("LAVTIME-DONE samples=%lu gpt4_wraps_observed=%lu total_monotonic_ns=%lld total_realtime_ns=%lld total_uptime_ns=%lld\n",
	       samples, wraps,
	       (long long)(after.monotonic_ns - start.monotonic_ns),
	       (long long)(after.realtime_ns - start.realtime_ns),
	       (long long)(after.uptime_ns - start.uptime_ns));
	fflush(stdout);
	return 0;
}
