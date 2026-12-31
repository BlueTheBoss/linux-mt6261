#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
/* SPDX-License-Identifier: GPL-2.0-only */
/* Native LavOS Hardware Acceptance coordinator. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

extern char **environ;

#define SESSION_MAX 32
#define PROFILE_MAX 24
#define HASH_MAX 65
#define DETAIL_MAX 1024
#define BUDDY_MAX_ORDERS 16
#define MEMORY_PROBE_MAX_ORDER 7
#define MEMORY_FIELD_COUNT 22

static char session_id[SESSION_MAX] = "native";
static char profile_id[PROFILE_MAX] = "HW-A";
static char artifact_id[HASH_MAX] = "unknown";
static int failures;
static int blocked;
static int pending;
static int total_results;
static int passed;
static int skipped;
static const char *time_source = "unavailable";

static uint32_t monotonic_ms(void)
{
	struct timespec ts;
	if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0 && ts.tv_sec >= 0 &&
	    (uint64_t)ts.tv_sec < 0x40000000ULL && ts.tv_nsec >= 0 &&
	    ts.tv_nsec < 1000000000L) {
		uint32_t value = (uint32_t)ts.tv_sec * 1000U +
			(uint32_t)ts.tv_nsec / 1000000U;
		if (value) {
			time_source = "clock_gettime_monotonic";
			return value;
		}
	}
	/* Some supported NOMMU kernels lack a monotonic clocksource while retaining
	 * gettimeofday. Keep result timing useful and make the fallback explicit. */
	{
		struct timeval tv;
		if (gettimeofday(&tv, NULL) == 0 && tv.tv_sec >= 0 &&
		    tv.tv_usec >= 0 && tv.tv_usec < 1000000L) {
			time_source = "gettimeofday_fallback";
			return (uint32_t)((uint64_t)tv.tv_sec * 1000U +
					  (uint32_t)tv.tv_usec / 1000U);
		}
	}
	return 0;
}

static void clean_field(char *s)
{
	for (; *s; s++)
		if (*s == '|' || *s == '\n' || *s == '\r')
			*s = '/';
}

static int write_all(int fd, const void *data, size_t length)
{
	const unsigned char *bytes = data;
	size_t written = 0;
	while (written < length) {
		ssize_t n = write(fd, bytes + written, length - written);
		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			return -1;
		written += (size_t)n;
	}
	return 0;
}

static void emit_record(const char *id, const char *req, const char *phase,
			const char *state, uint32_t started, uint32_t completed,
			const char *result, const char *measurements,
			const char *failure, const char *cleanup,
			const char *validation)
{
 char line[1800];
	int fd, n;
	char result_copy[DETAIL_MAX], measure_copy[DETAIL_MAX];
	char failure_copy[DETAIL_MAX], cleanup_copy[DETAIL_MAX];
	int serial_fd;

	strncpy(result_copy, result ? result : "", sizeof(result_copy) - 1);
	result_copy[sizeof(result_copy) - 1] = '\0';
	strncpy(measure_copy, measurements ? measurements : "", sizeof(measure_copy) - 1);
	measure_copy[sizeof(measure_copy) - 1] = '\0';
	strncpy(failure_copy, failure ? failure : "", sizeof(failure_copy) - 1);
	failure_copy[sizeof(failure_copy) - 1] = '\0';
	strncpy(cleanup_copy, cleanup ? cleanup : "not_required", sizeof(cleanup_copy) - 1);
	cleanup_copy[sizeof(cleanup_copy) - 1] = '\0';
	clean_field(result_copy);
	clean_field(measure_copy);
	clean_field(failure_copy);
	clean_field(cleanup_copy);
	n = snprintf(line, sizeof(line),
		     "LAVTEST|2|%s|%s|%s|%s|%s|%s|%s|%u|%u|%s|%s|%s|%s|%s\n",
		     session_id, id, req, profile_id, artifact_id, phase, state,
		     (unsigned)started, (unsigned)completed,
		     result_copy, measure_copy, failure_copy, cleanup_copy, validation);
	if (n <= 0 || (size_t)n >= sizeof(line))
		return;
	serial_fd = open("/dev/ttyGS0", O_WRONLY | O_NOCTTY);
	if (serial_fd >= 0) {
		(void)write_all(serial_fd, line, (size_t)n);
		close(serial_fd);
	} else if (write_all(STDOUT_FILENO, line, (size_t)n) != 0) {
		return;
	}
	{
		char path[64];
		snprintf(path, sizeof(path), "/tmp/lavtest-%s.log", session_id);
		fd = open(path, O_WRONLY | O_CREAT | O_APPEND, 0600);
		if (fd >= 0) {
			(void)write_all(fd, line, (size_t)n);
			close(fd);
		}
	}
	/* Keep the kernel's framebuffer console bounded. Full structured results
	 * stay on the host serial stream and in /tmp; kmsg gets a compact index. */
	fd = open("/dev/kmsg", O_WRONLY);
	if (fd >= 0) {
		char summary[96];
		int summary_len = snprintf(summary, sizeof(summary),
					   "lavtest %s %s\n", id, state);
		if (summary_len > 0 && (size_t)summary_len < sizeof(summary))
			(void)write_all(fd, summary, (size_t)summary_len);
		close(fd);
	}
}

static void finish(const char *id, const char *req, uint32_t started,
		   const char *state, const char *result, const char *measurements,
		   const char *failure, const char *cleanup)
{
	uint32_t completed = monotonic_ms();
	total_results++;
	if (strcmp(state, "PASS") == 0)
		passed++;
	else if (strcmp(state, "SKIPPED") == 0 || strcmp(state, "NOT_APPLICABLE") == 0)
		skipped++;
	else if (strcmp(state, "FAIL") == 0)
		failures++;
	else if (strcmp(state, "BLOCKED") == 0)
		blocked++;
	else if (strcmp(state, "HARDWARE_PENDING") == 0 ||
		 strcmp(state, "USER_CONFIRMATION_REQUIRED") == 0)
		pending++;
	emit_record(id, req, "complete", state, started, completed, result,
		    measurements, failure, cleanup, "actual_linux_guest");
}

#define TEST_START(id, req, started) \
	emit_record((id), (req), "start", "IN_PROGRESS", (started), 0, \
		    "diagnostic started", "", "", "not_started", \
		    "actual_linux_guest")

static int read_text(const char *path, char *buf, size_t size)
{
	int fd = open(path, O_RDONLY);
	ssize_t n;
	if (fd < 0)
		return -1;
	n = read(fd, buf, size - 1);
	close(fd);
	if (n <= 0)
		return -1;
	buf[n] = '\0';
	return (int)n;
}

struct memory_snapshot {
	long values[MEMORY_FIELD_COUNT];
	unsigned long buddy_blocks[BUDDY_MAX_ORDERS];
	unsigned int buddy_orders;
	long page_bytes;
	int buddy_valid;
};

struct contiguous_probe {
	long page_bytes;
	int highest_success_order;
	unsigned int failed_orders_mask;
	int first_failure_errno;
	int unmap_succeeded;
};

static int read_memory_snapshot(struct memory_snapshot *snapshot);

/* Probe the same anonymous private mapping path used by NOMMU userspace.
 * Descend from order 7 and stop at the first successful mapping, so this
 * diagnostic never reserves more than 512 KiB at once. On Linux NOMMU the
 * kernel backs the whole mapping at mmap time; writing one byte on every page
 * checks that the returned storage is accessible. A success at the cap means
 * only that an order-7 request worked, not that larger orders were measured.
 */
static int probe_largest_contiguous_mapping(struct contiguous_probe *probe,
					    struct memory_snapshot *active)
{
	int i, order;
	long page_bytes = sysconf(_SC_PAGESIZE);

	memset(probe, 0, sizeof(*probe));
	memset(active, 0, sizeof(*active));
	for (i = 0; i < MEMORY_FIELD_COUNT; i++)
		active->values[i] = -1;
	probe->highest_success_order = -1;
	probe->first_failure_errno = 0;
	if (page_bytes <= 0 || page_bytes > 65536)
		return -1;
	probe->page_bytes = page_bytes;
	for (order = MEMORY_PROBE_MAX_ORDER; order >= 0; order--) {
		size_t bytes = (size_t)page_bytes << order;
		volatile unsigned char *mapping;
		size_t offset;
		int saved_errno;

		mapping = (volatile unsigned char *)mmap(NULL, bytes,
			PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
		if (mapping == MAP_FAILED) {
			saved_errno = errno;
			probe->failed_orders_mask |= 1U << order;
			if (!probe->first_failure_errno)
				probe->first_failure_errno = saved_errno;
			if (saved_errno != ENOMEM)
				return -1;
			continue;
		}
		probe->highest_success_order = order;

		for (offset = 0; offset < bytes; offset += (size_t)page_bytes)
			mapping[offset] = (unsigned char)(0xa5U ^ (offset / page_bytes));
		for (offset = 0; offset < bytes; offset += (size_t)page_bytes)
			if (mapping[offset] !=
			    (unsigned char)(0xa5U ^ (offset / page_bytes))) {
				probe->unmap_succeeded =
					munmap((void *)mapping, bytes) == 0;
				return -1;
			}
		if (read_memory_snapshot(active) != 0) {
			probe->unmap_succeeded =
				munmap((void *)mapping, bytes) == 0;
			return -1;
		}
		if (munmap((void *)mapping, bytes) != 0)
			return -1;
		probe->unmap_succeeded = 1;
		return 0;
	}
	return -1;
}

static const char *const memory_keys[MEMORY_FIELD_COUNT] = {
	"MemTotal", "MemFree", "MemAvailable", "Slab", "SReclaimable",
	"SUnreclaim", "KernelStack", "Buffers", "Cached", "Unevictable",
	"MmapCopy", "Active(anon)", "Inactive(anon)", "Active(file)",
	"Inactive(file)", "Mlocked", "Active:", "Inactive:", "AnonPages",
	"Mapped", "Shmem", "PageTables"
};

/* /proc/buddyinfo reports one count per order, independently for each node
 * and zone. Aggregate counts by order while preserving the highest observed
 * free order; consumers can derive its nominal block size from page_bytes.
 * This is allocator evidence, not a guarantee that a userspace allocation
 * can use that block (zones, reserved pages, and concurrent allocations also
 * constrain it).
 */
static int read_buddy_snapshot(struct memory_snapshot *snapshot)
{
	char text[2048];
	char *line, *line_context = NULL;
	unsigned int common_orders = 0;
	long page_bytes = sysconf(_SC_PAGESIZE);

	if (page_bytes <= 0 ||
	    read_text("/proc/buddyinfo", text, sizeof(text)) <= 0)
		return -1;

	for (line = strtok_r(text, "\n", &line_context); line;
	     line = strtok_r(NULL, "\n", &line_context)) {
		char *token, *token_context = NULL;
		unsigned int field = 0, order = 0;

		for (token = strtok_r(line, " \t", &token_context); token;
		     token = strtok_r(NULL, " \t", &token_context)) {
			char *end;
			unsigned long count;
			if (field++ < 4)
				continue;
			if (order >= BUDDY_MAX_ORDERS)
				return -1;
			count = strtoul(token, &end, 10);
			if (end == token || *end != '\0')
				return -1;
			snapshot->buddy_blocks[order++] += count;
		}
		if (order == 0 || (common_orders && common_orders != order))
			return -1;
		common_orders = order;
	}
	if (!common_orders)
		return -1;
	snapshot->buddy_orders = common_orders;
	snapshot->page_bytes = page_bytes;
	snapshot->buddy_valid = 1;
	return 0;
}

static int read_memory_snapshot(struct memory_snapshot *snapshot)
{
	char text[2048];
	int i;
	memset(snapshot, 0, sizeof(*snapshot));
	for (i = 0; i < MEMORY_FIELD_COUNT; i++)
		snapshot->values[i] = -1;
	if (read_text("/proc/meminfo", text, sizeof(text)) <= 0)
		return -1;
	for (i = 0; i < MEMORY_FIELD_COUNT; i++) {
		char *line = strstr(text, memory_keys[i]);
		char *value;
		if (!line || (line != text && line[-1] != '\n'))
			continue;
		value = strchr(line, ':');
		if (!value)
			continue;
		value++;
		while (*value == ' ' || *value == '\t')
			value++;
		if (*value >= '0' && *value <= '9')
			snapshot->values[i] = (long)strtoul(value, NULL, 10);
	}
	(void)read_buddy_snapshot(snapshot);
	return 0;
}

static size_t append_memory_snapshot(char *dst, size_t size, size_t used,
				     const char *label,
				     const struct memory_snapshot *snapshot)
{
	int i;
	int n;
	if (used >= size)
		return size;
	n = snprintf(dst + used, size > used ? size - used : 0,
		     "%smi_%s=", used ? ";" : "", label);
	if (n < 0 || (size_t)n >= (size > used ? size - used : 0))
		return size;
	used += (size_t)n;
	for (i = 0; i < MEMORY_FIELD_COUNT; i++) {
		n = snprintf(dst + used, size > used ? size - used : 0,
			     "%s%ld", i ? "," : "",
			     snapshot->values[i]);
		if (n < 0 || (size_t)n >= (size > used ? size - used : 0))
			return size;
		used += (size_t)n;
	}
	n = snprintf(dst + used, size > used ? size - used : 0,
		     ";b_%s=", label);
	if (n < 0 || (size_t)n >= (size > used ? size - used : 0))
		return size;
	used += (size_t)n;
	if (!snapshot->buddy_valid) {
		n = snprintf(dst + used, size > used ? size - used : 0,
			     "NA;lb_%s=NA",
			     label);
		return n < 0 || (size_t)n >= (size > used ? size - used : 0) ?
			size : used + (size_t)n;
	}
	for (i = 0; i < (int)snapshot->buddy_orders; i++) {
		n = snprintf(dst + used, size > used ? size - used : 0,
			     "%s%lu", i ? "," : "",
			     snapshot->buddy_blocks[i]);
		if (n < 0 || (size_t)n >= (size > used ? size - used : 0))
			return size;
		used += (size_t)n;
	}
	{
		int highest = -1;
		unsigned long largest_bytes = 0;
		for (i = (int)snapshot->buddy_orders - 1; i >= 0; i--)
			if (snapshot->buddy_blocks[i]) {
				highest = i;
				break;
			}
		if (highest >= 0)
			largest_bytes = (unsigned long)snapshot->page_bytes << highest;
		n = snprintf(dst + used, size > used ? size - used : 0,
			     ";lb_%s=%lu", label, largest_bytes);
		if (n < 0 || (size_t)n >= (size > used ? size - used : 0))
			return size;
		used += (size_t)n;
	}
	return used;
}

static int wait_child_bounded(pid_t pid, int *status, uint32_t timeout_ms);

static int run_exec(const char *path, char *const argv[])
{
	char *envp[] = { "PATH=/bin:/sbin:/mnt/bin", "HOME=/", "TERM=vt100",
			 "LAVTEST_CHILD=env-token", NULL };
	pid_t pid = vfork();
	int status = 0;
	if (pid == 0) {
		int nullfd = open("/dev/null", O_WRONLY);
		if (nullfd >= 0) {
			(void)dup2(nullfd, STDOUT_FILENO);
			(void)dup2(nullfd, STDERR_FILENO);
			if (nullfd > STDERR_FILENO)
				close(nullfd);
		}
		execve(path, argv, envp);
		_exit(127);
	}
	if (pid < 0)
		return -1;
	if (wait_child_bounded(pid, &status, 30000U) != 0)
		return -1;
	if (WIFEXITED(status))
		return WEXITSTATUS(status);
	return -1;
}

static int run_exec_capture(const char *path, char *const argv[],
			    char *buf, size_t size,
			    uint32_t idle_timeout_ms,
			    uint32_t total_timeout_ms)
{
	char *envp[] = { "PATH=/bin:/sbin:/mnt/bin", "HOME=/", "TERM=vt100",
			 "LAVTEST_CHILD=env-token", NULL };
	char drain[128];
	int pfd[2], status = 0, overflow = 0, timed_out = 0;
	pid_t pid;
	size_t used = 0;
	ssize_t n;
	uint32_t started, last_activity;
	if (size == 0 || pipe(pfd) != 0)
		return -1;
	pid = vfork();
	if (pid == 0) {
		int nullfd;
		close(pfd[0]);
		if (dup2(pfd[1], STDOUT_FILENO) < 0)
			_exit(126);
		close(pfd[1]);
		nullfd = open("/dev/null", O_WRONLY);
		if (nullfd >= 0) {
			(void)dup2(nullfd, STDERR_FILENO);
			if (nullfd > STDERR_FILENO)
				close(nullfd);
		}
		execve(path, argv, envp);
		_exit(127);
	}
	close(pfd[1]);
	if (pid < 0) {
		close(pfd[0]);
		return -1;
	}
	started = last_activity = monotonic_ms();
	for (;;) {
		char *target = used < size - 1 ? buf + used : drain;
		size_t available = used < size - 1 ? size - used - 1 : sizeof(drain);
		struct pollfd pfd_event = { .fd = pfd[0], .events = POLLIN | POLLHUP };
		if ((uint32_t)(monotonic_ms() - started) >= total_timeout_ms) {
			timed_out = 1;
			break;
		}
		int poll_rc = poll(&pfd_event, 1, 100);
		if (poll_rc < 0 && errno == EINTR)
			continue;
		if (poll_rc < 0) {
			overflow = 1;
			break;
		}
		if (poll_rc == 0) {
			uint32_t now = monotonic_ms();
			if ((uint32_t)(now - started) >= total_timeout_ms ||
			    (uint32_t)(now - last_activity) >= idle_timeout_ms) {
				timed_out = 1;
				break;
			}
			continue;
		}
		n = read(pfd[0], target, available);
		if (n == 0)
			break;
		if (n < 0) {
			if (errno == EINTR)
				continue;
			overflow = 1;
			break;
		}
		if (target == buf + used)
			used += (size_t)n;
		else
			overflow = 1;
		last_activity = monotonic_ms();
	}
	close(pfd[0]);
	buf[used] = '\0';
	if (timed_out)
		(void)kill(pid, SIGTERM);
	if (wait_child_bounded(pid, &status, 3000U) != 0)
		return timed_out ? -2 : -1;
	if (timed_out)
		return -2;
	if (overflow || !WIFEXITED(status))
		return -1;
	return WEXITSTATUS(status);
}

static int wait_child_bounded(pid_t pid, int *status, uint32_t timeout_ms)
{
	uint32_t started = monotonic_ms();
	int terminate_sent = 0;
	uint32_t terminated_at = 0;
	for (;;) {
		pid_t result = waitpid(pid, status, WNOHANG);
		uint32_t now;
		if (result == pid)
			return 0;
		if (result < 0 && errno != EINTR)
			return -1;
		now = monotonic_ms();
		if (!terminate_sent && (uint32_t)(now - started) >= timeout_ms) {
			(void)kill(pid, SIGTERM);
			terminate_sent = 1;
			terminated_at = now;
		} else if (terminate_sent &&
			   (uint32_t)(now - terminated_at) >= 1000U) {
			(void)kill(pid, SIGKILL);
			while (waitpid(pid, status, 0) < 0 && errno == EINTR)
				;
			return -1;
		}
		(void)poll(NULL, 0, 50);
	}
}

static int run_concurrent_busybox_children(void)
{
	char *envp[] = { "PATH=/bin:/sbin:/mnt/bin", "HOME=/", NULL };
	char *first[] = { "/bin/busybox", "true", NULL };
	char *second[] = { "/bin/busybox", "true", NULL };
	pid_t a, b;
	int sa = 0, sb = 0;
	a = vfork();
	if (a == 0) {
		execve(first[0], first, envp);
		_exit(127);
	}
	if (a < 0)
		return -1;
	b = vfork();
	if (b == 0) {
		execve(second[0], second, envp);
		_exit(127);
	}
	if (b < 0) {
		(void)waitpid(a, &sa, 0);
		return -1;
	}
	if (wait_child_bounded(a, &sa, 30000U) != 0)
		return -1;
	if (wait_child_bounded(b, &sb, 30000U) != 0)
		return -1;
	return WIFEXITED(sa) && WEXITSTATUS(sa) == 0 &&
		WIFEXITED(sb) && WEXITSTATUS(sb) == 0 ? 0 : -1;
}

static void test_boot(void)
{
	uint32_t t = monotonic_ms();
	char version[160], up[80], cmdline[160], result[DETAIL_MAX];
	char measures[DETAIL_MAX];
	TEST_START("HW-01", "S1-01", t);
	int ok = read_text("/proc/version", version, sizeof(version)) > 0 &&
		 read_text("/proc/uptime", up, sizeof(up)) > 0;
	if (read_text("/proc/cmdline", cmdline, sizeof(cmdline)) < 0)
		strcpy(cmdline, "unavailable");
	if (ok) {
		snprintf(result, sizeof(result), "version=%s cmdline=%s", version, cmdline);
		snprintf(measures, sizeof(measures), "uptime=%s boot_origin=kernel_cmdline", up);
		finish("HW-01", "S1-01", t, "USER_CONFIRMATION_REQUIRED", result,
		       measures, "USB enumeration and board identity need host/guided confirmation", "none");
	} else {
		finish("HW-01", "S1-01", t, "FAIL", "boot identity files unavailable", "",
		       "could not read /proc/version or /proc/uptime", "none");
	}
}

static void test_memory(void)
{
	uint32_t t = monotonic_ms();
	char result[DETAIL_MAX], measures[DETAIL_MAX];
	struct memory_snapshot before, active, map_active, after;
	struct contiguous_probe contiguous;
	volatile unsigned char *p;
	size_t i, used = 0, bytes = 16384;
	int n, contiguous_rc;
	TEST_START("HW-02", "S3-15", t);
	int ok = read_memory_snapshot(&before) == 0;
	if (!ok) {
		finish("HW-02", "S3-15", t, "FAIL", "/proc/meminfo unavailable", "",
		       "memory accounting source unavailable", "none");
		return;
	}
	p = (volatile unsigned char *)malloc(bytes);
	if (!p) {
		finish("HW-02", "S3-15", t, "FAIL", "bounded 16KiB allocation failed", "bytes=16384",
		       "allocation failure", "no_allocations_left");
		return;
	}
	for (i = 0; i < bytes; i += 256)
		p[i] = (unsigned char)i;
	if (read_memory_snapshot(&active) != 0)
		ok = 0;
	for (i = 0; i < bytes; i += 256)
		if (p[i] != (unsigned char)i)
			ok = 0;
	free((void *)p);
	contiguous_rc = probe_largest_contiguous_mapping(&contiguous, &map_active);
	if (contiguous_rc != 0)
		ok = 0;
	if (read_memory_snapshot(&after) != 0)
		ok = 0;
	snprintf(result, sizeof(result), "%s",
		 ok ? "bounded allocation and contiguous mmap probes, touch, reclamation, and memory snapshots verified" :
		 "memory snapshot, allocation, or contiguous mmap probe failed");
	n = snprintf(measures, sizeof(measures),
		     "mi_order=total,free,avail,slab,srec,sunrec,kstack,buf,cached,unevict,mmcopy,"
		     "actanon,inactanon,actfile,inactfile,mlocked,active,inactive,"
		     "anonpages,mapped,shmem,pagetables;"
		     "mi_unit=KiB;buddy_count_order0first;buddy_orders=%u;page_bytes=%ld;"
		     "lb_unit=bytes",
		     before.buddy_valid ? before.buddy_orders : 0,
		     before.buddy_valid ? before.page_bytes : 0L);
	if (n < 0 || (size_t)n >= sizeof(measures))
		measures[0] = '\0';
	else
		used = (size_t)n;
	used = append_memory_snapshot(measures, sizeof(measures), used, "pre", &before);
	used = append_memory_snapshot(measures, sizeof(measures), used, "active", &active);
	used = append_memory_snapshot(measures, sizeof(measures), used, "map", &map_active);
	used = append_memory_snapshot(measures, sizeof(measures), used, "post", &after);
	if (used < sizeof(measures))
		snprintf(measures + used, sizeof(measures) - used,
			 ";probe_alloc_bytes=%u;touch_stride_bytes=256;anon_mmap_max_order=%d;"
			 "anon_mmap_max_bytes=%lu;anon_mmap_failed_orders=0x%02x;"
			 "anon_mmap_cap_order=%u;anon_mmap_errno=%d;anon_mmap_unmapped=%u",
			 (unsigned)bytes, contiguous.highest_success_order,
			 contiguous.highest_success_order >= 0 ?
			 (unsigned long)contiguous.page_bytes <<
				contiguous.highest_success_order : 0UL,
			 contiguous.failed_orders_mask, MEMORY_PROBE_MAX_ORDER,
			 contiguous.first_failure_errno, contiguous.unmap_succeeded);
	finish("HW-02", "S3-15", t, ok ? "PASS" : "FAIL", result, measures,
	       ok ? "" : "bounded memory integrity, snapshot, or anon mmap failure",
	       contiguous.highest_success_order >= 0 && contiguous.unmap_succeeded ?
	       "16KiB allocation freed;anon_mmap unmapped" :
	       contiguous.highest_success_order >= 0 ?
	       "16KiB allocation freed;anon_mmap unmap failed" :
	       "16KiB allocation freed;anon_mmap no successful mapping");
}

static void test_libc(void)
{
	uint32_t t = monotonic_ms();
	char buf[512], format1[160], format2[160];
	char measures[DETAIL_MAX], child_output[2048], repro_output[2048];
	int bad = 0;
	int format1_ok, format2_ok;
	int probe_rc, smoke_rc, repro_rc, busybox_true, busybox_false;
	int hush_builtin_rc, hush_external_true_rc, hush_rc, redirect_rc;
	int pipeline_rc, concurrent_rc;
	int repeated_rc = 0;
	int i;
	int32_t s32 = -123456789;
	uint32_t u32 = 4000000001U;
	int64_t s64 = -5000000001LL;
	uint64_t u64 = 1234567890123456789ULL;
	TEST_START("HW-03", "LIBC-01", t);
	int n = snprintf(buf, sizeof(buf), "%d %u %lld %llu %d:%llu:%u",
			 (int)s32, (unsigned)u32, (long long)s64,
			 (unsigned long long)u64, 7, (unsigned long long)99, 11U);
	strncpy(format1, buf, sizeof(format1) - 1);
	format1[sizeof(format1) - 1] = '\0';
	format1_ok = n >= 0 && strcmp(format1,
		"-123456789 4000000001 -5000000001 1234567890123456789 7:99:11") == 0;
	bad |= !format1_ok;
	n = snprintf(buf, sizeof(buf), "%s|%s|%s|%s|%s|%s|%s|%llu|%lld",
		     "a", "b", "c", "d", "e", "f", "g",
		     (unsigned long long)u64, (long long)s64);
	strncpy(format2, buf, sizeof(format2) - 1);
	format2[sizeof(format2) - 1] = '\0';
	format2_ok = n >= 0 && strcmp(format2,
		"a|b|c|d|e|f|g|1234567890123456789|-5000000001") == 0;
	bad |= !format2_ok;
	{
		char *a[] = { "/bin/lavtest", "--child-probe", "argument-token", NULL };
		char *smoke[] = { "/bin/libc_smoke", "--once", NULL };
		char *repro[] = { "/bin/exec_repro", NULL };
		char *bb_true[] = { "/bin/busybox", "true", NULL };
		char *bb_false[] = { "/bin/busybox", "false", NULL };
		char *hush_builtin[] = { "/bin/busybox", "hush", "-c",
					 "echo HUSH-BUILTIN", NULL };
		char *hush_external_true[] = { "/bin/busybox", "hush", "-c",
					       "/bin/busybox true", NULL };
		char *hush[] = { "/bin/busybox", "hush", "-c",
				 "/bin/busybox echo HUSH-OUTPUT", NULL };
		char *redirect[] = { "/bin/busybox", "hush", "-c",
				     "/bin/busybox echo REDIRECT-OK > /tmp/lavtest-redir; /bin/busybox cat /tmp/lavtest-redir", NULL };
		char *pipeline[] = { "/bin/busybox", "hush", "-c",
				     "/bin/busybox echo PIPELINE-OK | /bin/busybox grep PIPELINE-OK", NULL };
		a[1] = "--child-probe";
		probe_rc = run_exec("/bin/lavtest", a);
		bad |= probe_rc != 0;
		smoke_rc = run_exec("/bin/libc_smoke", smoke);
		repro_rc = run_exec_capture("/bin/exec_repro", repro,
					    repro_output, sizeof(repro_output), 10000U, 60000U);
		bad |= smoke_rc != 0 || repro_rc != 0;
		bad |= strstr(repro_output, "execve-true: exit=0") == NULL ||
			strstr(repro_output, "execve-false: exit=1") == NULL ||
			strstr(repro_output, "execvp-true: exit=0") == NULL ||
			strstr(repro_output, "execvp-false: exit=1") == NULL ||
			strstr(repro_output, "pipe-echo: data='PIPE-CHILD-OK' exit=0 sig=0") == NULL;
		busybox_true = run_exec("/bin/busybox", bb_true);
		busybox_false = run_exec("/bin/busybox", bb_false);
		bad |= busybox_true != 0 || busybox_false != 1;
		hush_builtin_rc = run_exec_capture("/bin/busybox", hush_builtin,
						   child_output, sizeof(child_output),
						   10000U, 60000U);
		bad |= hush_builtin_rc != 0 ||
			strstr(child_output, "HUSH-BUILTIN") == NULL;
		hush_external_true_rc = run_exec_capture("/bin/busybox",
							 hush_external_true, child_output,
							 sizeof(child_output),
							 10000U, 60000U);
		bad |= hush_external_true_rc != 0;
		hush_rc = run_exec_capture("/bin/busybox", hush, child_output,
					   sizeof(child_output), 10000U, 60000U);
		bad |= hush_rc != 0 || strstr(child_output, "HUSH-OUTPUT") == NULL;
		redirect_rc = run_exec_capture("/bin/busybox", redirect, child_output,
					       sizeof(child_output), 10000U, 60000U);
		bad |= redirect_rc != 0 || strcmp(child_output, "REDIRECT-OK\n") != 0;
		pipeline_rc = run_exec_capture("/bin/busybox", pipeline, child_output,
					       sizeof(child_output), 10000U, 60000U);
		bad |= pipeline_rc != 0 || strcmp(child_output, "PIPELINE-OK\n") != 0;
		(void)unlink("/tmp/lavtest-redir");
		concurrent_rc = run_concurrent_busybox_children();
		bad |= concurrent_rc != 0;
		for (i = 0; i < 3; i++)
			if (run_exec("/bin/busybox", bb_true) != 0)
				repeated_rc = -1;
		bad |= repeated_rc != 0;
	}
	for (i = 0; format1[i]; i++)
		if (format1[i] == '|' || format1[i] == '\n' || format1[i] == '\r')
			format1[i] = '/';
	for (i = 0; format2[i]; i++)
		if (format2[i] == '|' || format2[i] == '\n' || format2[i] == '\r')
			format2[i] = '/';
	for (i = 0; repro_output[i]; i++)
		if (repro_output[i] == '|' || repro_output[i] == '\n' || repro_output[i] == '\r')
			repro_output[i] = '/';
	snprintf(buf, sizeof(buf),
		 "format=%s args_env=%d libc_smoke_rc=%d exec_repro_rc=%d busybox_true=%d busybox_false=%d hush_builtin=%d hush_external_true=%d hush=%d redirection=%d pipeline=%d concurrent=%d repeated=%s",
		 format1_ok && format2_ok ? "PASS" : "FAIL",
		 probe_rc, smoke_rc, repro_rc, busybox_true,
		 busybox_false, hush_builtin_rc, hush_external_true_rc, hush_rc,
		 redirect_rc, pipeline_rc, concurrent_rc,
		 repeated_rc ? "FAIL" : "PASS");
	if (bad) {
		size_t used = strlen(buf);
		snprintf(buf + used, sizeof(buf) - used,
			 ";fmt1=%.76s;fmt2=%.76s;repro=%.108s",
			 format1, format2, repro_output);
	}
	snprintf(measures, sizeof(measures),
		 "format_cases=6;format1_ok=%d;format2_ok=%d;args_env_exit=%d;libc_smoke_exit=%d;exec_repro_exit=%d;busybox_true=%d;busybox_false=%d;hush_builtin_exit=%d;hush_external_true_exit=%d;hush_exit=%d;redirection_exit=%d;pipeline_exit=%d;concurrent_busybox_true_children=%d;repeated_true_runs=3",
		 format1_ok, format2_ok,
		 probe_rc, smoke_rc, repro_rc, busybox_true, busybox_false,
		 hush_builtin_rc, hush_external_true_rc, hush_rc,
		 redirect_rc, pipeline_rc, concurrent_rc);
	finish("HW-03", "LIBC-01", t, bad ? "FAIL" : "PASS",
	       buf, measures, bad ? "one or more native userspace checks failed" : "",
	       "children_reaped;temporary_file_unlinked");
}

static int lcd_rect_report_valid(const char *output)
{
	static const char *const windows[] = {
		"black: x=16 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"white: x=16 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"red: x=16 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"green: x=16 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"blue: x=16 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"checkerboard: x=36 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"horizontal_lines: x=56 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"vertical_lines: x=76 y=16 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"orientation_top_left_red: x=0 y=0 w=8 h=8 payload_bytes=128 rc=0 errno=0",
		"orientation_top_right_green: x=120 y=0 w=8 h=8 payload_bytes=128 rc=0 errno=0",
		"orientation_bottom_left_blue: x=0 y=152 w=8 h=8 payload_bytes=128 rc=0 errno=0",
		"orientation_bottom_right_white: x=120 y=152 w=8 h=8 payload_bytes=128 rc=0 errno=0",
		"repeated_interior: x=56 y=72 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"rect_edge: x=112 y=144 w=16 h=16 payload_bytes=512 rc=0 errno=0",
		"rect_oob: x=120 y=0 w=16 h=16 payload_bytes=512 rc=-1 errno=22",
		"rect_zero: x=0 y=0 w=0 h=16 payload_bytes=0 rc=-1 errno=22",
	};
	unsigned repeated = 0;
	unsigned issues = 0;
	unsigned i;
	const char *cursor = output;
	for (i = 0; i < sizeof(windows) / sizeof(windows[0]); i++) {
		if (!strstr(windows[i], "repeated_interior:") &&
		    !strstr(output, windows[i]))
			issues |= 1U << i;
	}
	while ((cursor = strstr(cursor, windows[12])) != NULL) {
		repeated++;
		cursor += strlen(windows[12]);
	}
	if (repeated != 5)
		issues |= 1U << 16;
	if (!strstr(output, "fb_rect_test: PASS ") ||
	    !strstr(output, "payload_bytes=7680 failed=0"))
		issues |= 1U << 17;
	return (int)issues;
}

static void test_lcd(void)
{
	uint32_t t = monotonic_ms();
	struct stat st;
	int rc1 = 127, rc2 = 127;
	char result[DETAIL_MAX], measures[DETAIL_MAX];
	static char bench_output[2048];
	static char rect_output[2048];
	int rect_report_ok = 0;
	int rect_report_issues = -1;
	TEST_START("HW-04", "OPT-07", t);
	TEST_START("HW-05", "OPT-07", t);
	if (stat("/dev/fb0", &st) != 0) {
		finish("HW-04", "S1-07", t, "SKIPPED", "/dev/fb0 absent", "",
		       "framebuffer device not available in this profile", "none");
		finish("HW-05", "OPT-07", t, "SKIPPED", "/dev/fb0 absent", "",
		       "framebuffer device not available in this profile", "none");
		return;
	}
	bench_output[0] = '\0';
	rect_output[0] = '\0';
	measures[0] = '\0';
	if (access("/bin/lavfb_bench", X_OK) == 0) {
		char *a[] = { "/bin/lavfb_bench", "/dev/fb0", "5", NULL };
		rc2 = run_exec_capture(a[0], a, bench_output, sizeof(bench_output),
				       90000U, 120000U);
	}
	if (access("/bin/fb_rect_test", X_OK) == 0) {
		char *a[] = { "/bin/fb_rect_test", NULL };
		rc1 = run_exec_capture(a[0], a, rect_output, sizeof(rect_output),
				       10000U, 60000U);
		rect_report_issues = lcd_rect_report_valid(rect_output);
		rect_report_ok = rc1 == 0 && rect_report_issues == 0;
	}
	{
		char copy[2048], *save = NULL, *line;
		char timer_source[32] = "unavailable";
		int parsed = 0;
		strncpy(copy, bench_output, sizeof(copy) - 1);
		copy[sizeof(copy) - 1] = '\0';
		line = strtok_r(copy, "\n", &save);
		while (line) {
			char name[32], timer[32];
			unsigned bytes, iterations, prep_min, prep_med, prep_max;
			unsigned xfer_min, xfer_med, xfer_max, kbps, fps1000;
			int fields = sscanf(line,
				"%31[^:]: bytes=%u iters=%u prep_us_min=%u prep_us_median=%u prep_us_max=%u "
				"transfer_us_min=%u transfer_us_median=%u transfer_us_max=%u "
				"throughput_kBps=%u full_screen_equivalent_fps_x1000=%u timer=%31s",
				name, &bytes, &iterations, &prep_min, &prep_med, &prep_max,
				&xfer_min, &xfer_med, &xfer_max, &kbps, &fps1000, timer);
			if (fields == 12) {
				int used = (int)strlen(measures);
				strncpy(timer_source, timer, sizeof(timer_source) - 1);
				timer_source[sizeof(timer_source) - 1] = '\0';
				if ((size_t)used < sizeof(measures))
					snprintf(measures + used, sizeof(measures) - (size_t)used,
						 "%s%s:%uB:P%u/%u/%u:X%u/%u/%u:uKBps=%u:F%u",
						 used ? ";" : "", name, bytes,
						 prep_min, prep_med, prep_max,
						 xfer_min, xfer_med, xfer_max, kbps, fps1000);
				parsed++;
			}
			line = strtok_r(NULL, "\n", &save);
		}
		if (parsed != 6)
			rc2 = -1;
		else {
			int used = (int)strlen(measures);
			if ((size_t)used < sizeof(measures))
				snprintf(measures + used, sizeof(measures) - (size_t)used,
					 ";timer=%s;iterations=5", timer_source);
		}
	}
	if (rc2 == 0 && rect_report_ok) {
		snprintf(result, sizeof(result),
			 "rect_test_rc=0 rect_windows=18 rect_payload_bytes=7680 invalid_bounds=2 exact=PASS benchmark_rc=0");
	} else {
		int used = snprintf(result, sizeof(result),
				    "rect_rc=%d rect_report=%d rect_issues=%d benchmark_rc=%d%s;bench_failures=",
				    rc1, rect_report_ok, rect_report_issues, rc2,
				    rc2 == -2 ? ";benchmark_timeout_idle_ms=90000_total_ms=120000" : "");
		char *line = bench_output;
		if (used < 0 || (size_t)used >= sizeof(result))
			used = sizeof(result) - 1;
		while (*line && (size_t)used + 1 < sizeof(result)) {
			char *end = strchr(line, '\n');
			char saved = end ? *end : '\0';
			char *ch;
			if (end)
				*end = '\0';
			if (strstr(line, "FAIL")) {
				for (ch = line; *ch && (size_t)used + 1 < sizeof(result); ch++)
					result[used++] = *ch == '|' || *ch == '\r' ? '/' : *ch;
				if ((size_t)used + 1 < sizeof(result))
					result[used++] = '/';
			}
			if (!end)
				break;
			*end = saved;
			line = end + 1;
		}
		result[used] = '\0';
	}
	finish("HW-04", "OPT-07", t,
	       rect_report_ok ? "USER_CONFIRMATION_REQUIRED" : "FAIL",
	       result, "RGB565_patterns=black,white,red,green,blue,checkerboard,horizontal,vertical,corners,repeated;rect_windows=18;rect_payload_bytes=7680;invalid_bounds=2;visual_confirmation=pending",
	       rect_report_ok ? "" : "rectangular address-window, transfer payload, edge, or bounds validation failed",
	       "fb_device_closed");
	finish("HW-05", "OPT-07", t,
	       (rc2 == 0) ? "USER_CONFIRMATION_REQUIRED" : "FAIL",
	       rc2 == 0 ? "lavfb_bench emitted validated min/median/max latency and throughput" :
			   (rc2 == -2) ? "lavfb_bench exceeded bounded 90-second idle or 120-second total deadline" :
					 "lavfb_bench failed or rejected timer samples",
	       measures,
	       rc2 == 0 ? "visual timing confirmation required" :
			 (rc2 == -2) ? "benchmark process timed out; output preserved in HW-04 failure detail" :
			   "benchmark failed, timer regressed, or resolution was insufficient",
	       "fb_device_closed");
}

static void test_keypad(void)
{
	uint32_t t = monotonic_ms();
	TEST_START("HW-06", "S1-08", t);
	if (access("/dev/input/event0", R_OK) == 0)
		finish("HW-06", "S1-08", t, "USER_CONFIRMATION_REQUIRED",
		       "event0 available; press/release sweep and simultaneous 1+2 require guided event capture",
		       "expected_individual_keys=20 rollover_case=1+2", "no guided key events collected by this invocation", "event_device_not_modified");
	else
		finish("HW-06", "S1-08", t, "BLOCKED", "/dev/input/event0 unavailable",
		       "expected_individual_keys=20", "keypad event interface missing in this profile", "none");
}

static void test_led(void)
{
	uint32_t t = monotonic_ms();
	TEST_START("HW-07", "S1-09", t);
	int fd = open("/sys/class/leds/lavos:keypad/brightness", O_WRONLY);
	if (fd < 0) {
		finish("HW-07", "S1-09", t, "BLOCKED", "LED brightness interface unavailable", "",
		       "read-only interface probe failed", "none");
		return;
	}
	if (write(fd, "1\n", 2) != 2 || write(fd, "0\n", 2) != 2) {
		int e = errno;
		close(fd);
		finish("HW-07", "S1-09", t, "FAIL", "LED on/off write failed", "transitions=2",
		       strerror(e), "LED fd closed");
		return;
	}
	close(fd);
	finish("HW-07", "S1-09", t, "USER_CONFIRMATION_REQUIRED", "on/off transition requests completed",
	       "transitions=2", "confirm visible LED transitions", "LED fd closed");
}

struct rtc_fields {
	int year, month, day, hour, minute, second;
};

static int leap_year(int year)
{
	return year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
}

static int rtc_parse(const char *s, struct rtc_fields *fields)
{
	const char *p = strstr(s, "rtc_date");
	if (!p || sscanf(p, "rtc_date\t: %d-%d-%d", &fields->year,
			 &fields->month, &fields->day) != 3)
		return 0;
	p = strstr(s, "rtc_time");
	if (!p || sscanf(p, "rtc_time\t: %d:%d:%d", &fields->hour,
			 &fields->minute, &fields->second) != 3)
		return 0;
	if (fields->year < 2000 || fields->year > 2199 ||
	    fields->month < 1 || fields->month > 12 || fields->hour < 0 ||
	    fields->hour > 23 || fields->minute < 0 || fields->minute > 59 ||
	    fields->second < 0 || fields->second > 59)
		return 0;
	{
		static const int month_days[] = { 31, 28, 31, 30, 31, 30,
						 31, 31, 30, 31, 30, 31 };
		int max_day = month_days[fields->month - 1];
		if (fields->month == 2 && leap_year(fields->year))
			max_day++;
		if (fields->day < 1 || fields->day > max_day)
			return 0;
	}
	return 1;
}

static long long rtc_seconds_since_2000(const struct rtc_fields *fields)
{
	static const int month_days[] = { 31, 28, 31, 30, 31, 30,
					 31, 31, 30, 31, 30, 31 };
	long long days = 0;
	int year, month;
	for (year = 2000; year < fields->year; year++)
		days += leap_year(year) ? 366 : 365;
	for (month = 1; month < fields->month; month++) {
		days += month_days[month - 1];
		if (month == 2 && leap_year(fields->year))
			days++;
	}
	days += fields->day - 1;
	return days * 86400LL + fields->hour * 3600LL +
		fields->minute * 60LL + fields->second;
}

static void test_rtc(void)
{
	uint32_t t = monotonic_ms();
	char first_text[512], second_text[512], measures[DETAIL_MAX];
	struct rtc_fields first, second;
	long long delta;
	TEST_START("HW-08", "S1-10", t);
	if (read_text("/proc/driver/rtc", first_text, sizeof(first_text)) <= 0) {
		finish("HW-08", "S1-10", t, "BLOCKED", "/proc/driver/rtc unavailable", "",
		       "no established read-only RTC interface", "none");
		return;
	}
	if (!rtc_parse(first_text, &first)) {
		finish("HW-08", "S1-10", t, "FAIL", first_text,
		       "calendar_valid=0;settings_modified=0",
		       "RTC calendar fields or Gregorian date are invalid", "read_only");
		return;
	}
	sleep(1);
	if (read_text("/proc/driver/rtc", second_text, sizeof(second_text)) <= 0 ||
	    !rtc_parse(second_text, &second)) {
		finish("HW-08", "S1-10", t, "FAIL", "second read or calendar validation failed",
		       "calendar_valid_first=1;calendar_valid_second=0;settings_modified=0",
		       "RTC second read failed or returned invalid calendar fields", "read_only");
		return;
	}
	delta = rtc_seconds_since_2000(&second) - rtc_seconds_since_2000(&first);
	snprintf(measures, sizeof(measures),
		 "calendar_valid=1;seconds_progress_delta=%lld;first=%04d-%02d-%02dT%02d:%02d:%02d;"
		 "second=%04d-%02d-%02dT%02d:%02d:%02d;settings_modified=0",
		 delta, first.year, first.month, first.day, first.hour, first.minute,
		 first.second, second.year, second.month, second.day, second.hour,
		 second.minute, second.second);
	finish("HW-08", "S1-10", t, delta >= 1 && delta <= 3 ? "PASS" : "FAIL",
	       second_text, measures,
	       delta >= 1 && delta <= 3 ? "" : "RTC seconds did not progress by 1–3 seconds",
	       "read_only;no_rtc_settings_changed");
}

static void test_battery(void)
{
	uint32_t t = monotonic_ms();
	const char *paths[] = { "/sys/class/power_supply/battery/voltage_now",
		"/sys/class/power_supply/battery/status",
		"/sys/class/power_supply/battery/present" };
	const char *names[] = { "voltage_uV", "status", "present" };
	char data[3][96], result[DETAIL_MAX], measures[DETAIL_MAX];
	int i, found = 0;
	TEST_START("HW-09", "S1-11", t);
	for (i = 0; i < 3; i++) {
		data[i][0] = '\0';
		if (read_text(paths[i], data[i], sizeof(data[i])) > 0) {
			char *end = strpbrk(data[i], "\r\n");
			if (end)
				*end = '\0';
			found++;
		}
	}
	snprintf(result, sizeof(result), "read_only_fields_found=%d/3", found);
	snprintf(measures, sizeof(measures),
		 "%s=%s;%s=%s;%s=%s;interfaces_found=%d",
		 names[0], data[0][0] ? data[0] : "unavailable",
		 names[1], data[1][0] ? data[1] : "unavailable",
		 names[2], data[2][0] ? data[2] : "unavailable", found);
	finish("HW-09", "S1-11", t, found ? "PASS" : "BLOCKED", result,
	       measures, found ? "" : "no established battery power_supply interface",
	       "read_only; no PMU settings changed");
}

static void test_usb(void)
{
	uint32_t t = monotonic_ms();
	struct stat st;
	int tty = stat("/dev/ttyGS0", &st) == 0;
	int udc = access("/sys/class/udc", R_OK) == 0;
	TEST_START("HW-10", "S1-05", t);
	finish("HW-10", "S1-05", t, tty ? "USER_CONFIRMATION_REQUIRED" : "BLOCKED",
	       tty ? "USB gadget TTY exists; exact round trips and LXF1 are host-orchestrated" : "USB gadget TTY unavailable",
	       udc ? "udc_class=present" : "udc_class=unavailable",
	       tty ? "host exact-response/LXF1 workflow required" : "native TTY missing", "no_storage_write");
}

static void test_mmc(void)
{
	uint32_t t = monotonic_ms();
	static const char size_path[] = "/sys/block/mmcblk0/size";
	unsigned char first[512], again[512];
	unsigned long long sectors = 0;
	unsigned long long positions[5];
	unsigned int unique = 0, checked = 0, partitions = 0, i, j, reads = 0;
	char size_text[48], mounts[4096], measures[DETAIL_MAX], failure[128];
	int mounted = 0, metadata_ok = 0, data_ok = 1;
	int bounds_checked = 0, bounds_ok = 0, last_errno = 0;
	long last_read_bytes = -1;
	uint32_t elapsed;
	unsigned long throughput = 0;
	int fd = open("/dev/mmcblk0", O_RDONLY);
	ssize_t n;
	TEST_START("HW-11", "S1-11", t);
	if (fd < 0) {
		finish("HW-11", "S1-11", t, "BLOCKED", "no read-only /dev/mmcblk0", "",
		       "MMC device unavailable", "no_storage_write");
		return;
	}
	if (read_text(size_path, size_text, sizeof(size_text)) > 0) {
		char *end;
		sectors = strtoull(size_text, &end, 10);
		metadata_ok = end != size_text && sectors > 0;
	}
	if (metadata_ok) {
		positions[unique++] = 0;
		if (sectors > 1)
			positions[unique++] = 1;
		if (sectors > 2)
			positions[unique++] = sectors / 2;
		if (sectors > 3)
			positions[unique++] = sectors - 2;
		if (sectors > 1)
			positions[unique++] = sectors - 1;
		for (i = 1; i <= 16; i++) {
			char path[80];
			struct stat st;
			snprintf(path, sizeof(path),
				 "/sys/block/mmcblk0/mmcblk0p%u", i);
			if (stat(path, &st) == 0)
				partitions++;
		}
	}
	if (read_text("/proc/mounts", mounts, sizeof(mounts)) > 0)
		mounted = strstr(mounts, "/dev/mmcblk0") != NULL;
	for (i = 0; i < unique && data_ok; i++) {
		for (j = 0; j < i; j++)
			if (positions[i] == positions[j])
				break;
		if (j != i)
			continue;
		if (lseek(fd, (off_t)(positions[i] * 512ULL), SEEK_SET) < 0) {
			last_errno = errno;
			last_read_bytes = -1;
			data_ok = 0;
			break;
		}
		n = read(fd, first, sizeof(first));
		if (n != (ssize_t)sizeof(first)) {
			last_errno = n < 0 ? errno : 0;
			last_read_bytes = (long)n;
			data_ok = 0;
			break;
		}
		checked++;
		reads++;
		if (lseek(fd, (off_t)(positions[i] * 512ULL), SEEK_SET) < 0) {
			last_errno = errno;
			last_read_bytes = -1;
			data_ok = 0;
			break;
		}
		n = read(fd, again, sizeof(again));
		reads++;
		if (n != (ssize_t)sizeof(again) ||
		    memcmp(first, again, sizeof(first)) != 0) {
			last_errno = n < 0 ? errno : 0;
			last_read_bytes = (long)n;
			data_ok = 0;
		}
	}
	if (metadata_ok && sectors <= (unsigned long long)0x7fffffffffffffffULL / 512ULL &&
	    lseek(fd, (off_t)(sectors * 512ULL), SEEK_SET) >= 0) {
		bounds_checked = 1;
		bounds_ok = read(fd, again, 1) == 0;
	}
	elapsed = monotonic_ms() - t;
	if (elapsed)
		throughput = ((unsigned long)reads * 512UL * 1000UL) / elapsed;
	close(fd);
	snprintf(measures, sizeof(measures),
		 "capacity_sectors=%llu capacity_bytes=%llu partitions=%u sectors_checked=%u reads=%u read_bytes=%u bounds_checked=%s bounds_eof=%s mounted=%s timing_ms=%u throughput_bytes_s=%lu throughput_valid=%s",
		 sectors, sectors * 512ULL, partitions, checked, reads,
		 reads * 512U, bounds_checked ? "yes" : "no",
		 bounds_ok ? "yes" : "no", mounted ? "yes" : "no", elapsed,
		 throughput, elapsed ? "yes" : "no");
	if (data_ok && metadata_ok && checked >= 3 && bounds_checked && bounds_ok)
		failure[0] = '\0';
	else if (!metadata_ok)
		strcpy(failure, "capacity metadata unavailable");
	else if (!data_ok && last_errno)
		snprintf(failure, sizeof(failure), "read/seek error errno=%d bytes=%ld",
			 last_errno, last_read_bytes);
	else if (!data_ok)
		snprintf(failure, sizeof(failure), "short/inconsistent read bytes=%ld",
			 last_read_bytes);
	else if (!bounds_checked)
		strcpy(failure, "capacity-end bounds probe unavailable");
	else if (!bounds_ok)
		strcpy(failure, "capacity-end read was not rejected");
	else
		strcpy(failure, "fewer than three sectors checked");
	finish("HW-11", "S1-11", t,
	       data_ok && metadata_ok && checked >= 3 && bounds_checked && bounds_ok ? "PASS" :
	       (!metadata_ok ? "BLOCKED" : "FAIL"),
	       data_ok ? "read-only card metadata and repeated multi-sector byte comparisons completed" :
	       "bounded read-only multi-sector consistency check failed",
	       measures,
	       failure,
	       "device closed; O_RDONLY; no writes issued");
}

static void test_lavvm(void)
{
	uint32_t t = monotonic_ms();
	int rc;
	TEST_START("HW-12", "S3-14", t);
	if (access("/bin/lavvm_demo", X_OK) != 0) {
		finish("HW-12", "S3-14", t, "BLOCKED", "lavvm_demo not packaged", "",
		       "bounded LavVM fixture executable missing", "none");
		return;
	}
	{
		char *a[] = { "/bin/lavvm_demo", NULL };
		rc = run_exec(a[0], a);
	}
	finish("HW-12", "S3-14", t, rc == 0 ? "PASS" : "FAIL",
	       rc == 0 ? "bounded RAM-backed LavVM reads/writes/eviction/writeback/sync/bounds verified" : "LavVM fixture failed",
	       "backing_bytes=16384 cache_bytes=1024", rc == 0 ? "" : "lavvm_demo returned nonzero", "fixture_unlinked_by_child");
}

static void test_pty(void)
{
	uint32_t t = monotonic_ms();
	uint32_t scheduler_start = monotonic_ms();
	static const char from_master[] = "LavTest PTY input\n";
	static const char from_slave[] = "LavTest PTY response\n";
	static const char shell_command[] = "echo PTY-SHELL-OK\n";
	static const char shell_exit[] = "exit\n";
	char slave_name[96], buffer[256], measures[DETAIL_MAX];
	struct termios settings;
	struct memory_snapshot memory_before, memory_after;
	struct pollfd pfd;
	int master = -1, slave = -1, i, status = 0, shell_ok = 0;
	size_t used = 0;
	pid_t child;
	int memory_before_ok = read_memory_snapshot(&memory_before) == 0;
	TEST_START("HW-13", "S3-15", t);
	master = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
	if (master < 0 || grantpt(master) != 0 || unlockpt(master) != 0) {
		int e = errno;
		if (master >= 0)
			close(master);
		finish("HW-13", "S3-15", t, "BLOCKED", "PTY master allocation failed",
		       "allocation_count=0", strerror(e), "master_closed_if_open");
		return;
	}
	{
		char *name = ptsname(master);
		if (!name || strlen(name) >= sizeof(slave_name)) {
			int e = errno ? errno : ENAMETOOLONG;
			close(master);
			finish("HW-13", "S3-15", t, "FAIL", "PTY slave path unavailable", "",
			       strerror(e), "master_closed");
			return;
		}
		strcpy(slave_name, name);
	}
	slave = open(slave_name, O_RDWR | O_NOCTTY);
	if (slave < 0 || tcgetattr(slave, &settings) != 0) {
		int e = errno;
		if (slave >= 0)
			close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY slave open/configuration failed",
		       slave_name, strerror(e), "PTY descriptors closed");
		return;
	}
	settings.c_iflag = 0;
	settings.c_oflag = 0;
	settings.c_lflag &= ~(ICANON | ECHO | ISIG);
	settings.c_cc[VMIN] = 1;
	settings.c_cc[VTIME] = 0;
	if (tcsetattr(slave, TCSANOW, &settings) != 0) {
		int e = errno;
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY raw mode setup failed", "",
		       strerror(e), "PTY descriptors closed");
		return;
	}
	if (!isatty(master) || !isatty(slave) || tcgetattr(slave, &settings) != 0 ||
	    settings.c_iflag != 0 || settings.c_oflag != 0 ||
	    (settings.c_lflag & (ICANON | ECHO | ISIG)) != 0 ||
	    settings.c_cc[VMIN] != 1 || settings.c_cc[VTIME] != 0) {
		int e = errno;
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY terminal settings did not round-trip",
		       "isatty(master,slave)=required;raw_iflag=0;raw_oflag=0;"
	       "canonical_echo_signals=off;VMIN=1;VTIME=0",
	       e ? strerror(e) : "driver returned different terminal attributes",
	       "PTY descriptors closed");
		return;
	}
	if (write(master, from_master, sizeof(from_master) - 1) !=
	    (ssize_t)(sizeof(from_master) - 1)) {
		int e = errno;
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY master write failed", "",
		       strerror(e), "PTY descriptors closed");
		return;
	}
	pfd.fd = slave;
	pfd.events = POLLIN;
	pfd.revents = 0;
	if (poll(&pfd, 1, 1000) <= 0 ||
	    read(slave, buffer, sizeof(from_master) - 1) !=
	    (ssize_t)(sizeof(from_master) - 1) ||
	    memcmp(buffer, from_master, sizeof(from_master) - 1) != 0) {
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY master-to-slave payload mismatch",
		       "payload_bytes=18 timeout_ms=1000", "bounded read or byte comparison failed",
	       "PTY descriptors closed");
		return;
	}
	if (write(slave, from_slave, sizeof(from_slave) - 1) !=
	    (ssize_t)(sizeof(from_slave) - 1)) {
		int e = errno;
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY slave write failed", "",
		       strerror(e), "PTY descriptors closed");
		return;
	}
	pfd.fd = master;
	pfd.revents = 0;
	if (poll(&pfd, 1, 1000) <= 0 ||
	    read(master, buffer, sizeof(from_slave) - 1) !=
	    (ssize_t)(sizeof(from_slave) - 1) ||
	    memcmp(buffer, from_slave, sizeof(from_slave) - 1) != 0) {
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY slave-to-master payload mismatch",
		       "payload_bytes=21 timeout_ms=1000", "bounded read or byte comparison failed",
	       "PTY descriptors closed");
		return;
	}
	child = vfork();
	if (child == 0) {
		char *argv[] = { "/bin/lavsh", NULL };
		if (dup2(slave, STDIN_FILENO) < 0 ||
		    dup2(slave, STDOUT_FILENO) < 0 ||
		    dup2(slave, STDERR_FILENO) < 0)
			_exit(126);
		execve(argv[0], argv, environ);
		_exit(127);
	}
	if (child < 0) {
		int e = errno;
		close(slave);
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY shell vfork failed", "",
		       strerror(e), "PTY descriptors closed");
		return;
	}
	close(slave);
	slave = -1;
	if (write(master, shell_command, sizeof(shell_command) - 1) !=
	    (ssize_t)(sizeof(shell_command) - 1)) {
		int e = errno;
		kill(child, SIGTERM);
		while (waitpid(child, &status, 0) < 0 && errno == EINTR)
			;
		close(master);
		finish("HW-13", "S3-15", t, "FAIL", "PTY shell input failed", "",
		       strerror(e), "PTY descriptors closed; child reaped");
		return;
	}
	while (used < sizeof(buffer) - 1) {
		int ready;
		pfd.fd = master;
		pfd.events = POLLIN;
		pfd.revents = 0;
		ready = poll(&pfd, 1, 1500);
		if (ready <= 0)
			break;
		{
			ssize_t n = read(master, buffer + used, sizeof(buffer) - used - 1);
			if (n <= 0)
				break;
			used += (size_t)n;
			buffer[used] = '\0';
			if (strstr(buffer, "PTY-SHELL-OK")) {
				shell_ok = 1;
				(void)write(master, shell_exit, sizeof(shell_exit) - 1);
				break;
			}
		}
	}
	{
		uint32_t deadline = monotonic_ms() + 3000U;
		while (monotonic_ms() < deadline) {
			pid_t result = waitpid(child, &status, WNOHANG);
			if (result == child) {
				child = -1;
				break;
			}
			if (result < 0 && errno != EINTR)
				break;
			sleep(1);
		}
		if (child > 0) {
			kill(child, SIGTERM);
			while (waitpid(child, &status, 0) < 0 && errno == EINTR)
				;
			child = -1;
		}
	}
	if (!WIFEXITED(status) || WEXITSTATUS(status) != 0 || !shell_ok) {
		close(master);
		snprintf(measures, sizeof(measures), "shell_marker_seen=%d child_exit=%d",
			 shell_ok, WIFEXITED(status) ? WEXITSTATUS(status) : -1);
		finish("HW-13", "S3-15", t, "FAIL", "shell-through-PTY check failed",
		       measures,
		       shell_ok ? "LavSH shell marker/exit mismatch" : "PTY shell marker timeout",
		       "PTY descriptors closed");
		return;
	}
	close(master);
	for (i = 0; i < 8; i++) {
		int fd = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
		if (fd < 0 || grantpt(fd) != 0 || unlockpt(fd) != 0) {
			int e = errno;
			if (fd >= 0)
				close(fd);
			snprintf(measures, sizeof(measures), "allocation_cycles=8 completed=%d errno=%s",
				 i, strerror(e));
			finish("HW-13", "S3-15", t, "FAIL", "repeated PTY allocation failed",
			       measures,
			       "allocation or grant/unlock failed during repetition", "all descriptors closed");
			return;
		}
		close(fd);
	}
	{
		uint32_t scheduler_elapsed = monotonic_ms() - scheduler_start;
		int memory_after_ok = read_memory_snapshot(&memory_after) == 0;
		size_t used = 0;
		measures[0] = '\0';
		if (memory_before_ok)
			used = append_memory_snapshot(measures, sizeof(measures), used,
						      "pre", &memory_before);
		if (memory_after_ok)
			used = append_memory_snapshot(measures, sizeof(measures), used,
						      "post", &memory_after);
		if (used < sizeof(measures))
			snprintf(measures + used, sizeof(measures) - used,
				 ";master_to_slave_bytes=18;slave_to_master_bytes=21;"
				 "allocation_cycles=9;shell_exit=0;scheduler_elapsed_ms=%u;"
				 "scheduler_progress=child_reaped;memory_snapshots=%s",
				 scheduler_elapsed, memory_before_ok && memory_after_ok ?
				 "pre_post" : "partial");
	}
	finish("HW-13", "S3-15", t, "PASS",
	       "master/slave TTY identity and raw-mode round-trip, byte checks, LavSH shell over PTY, and repeated allocation passed",
	       measures,
	       "", "slave_and_master_closed; child_reaped");
}

static unsigned long long interrupt_total(const char *text, int *found)
{
	const char *line = text;
	unsigned long long total = 0;
	*found = 0;
	while (*line) {
		const char *end = strchr(line, '\n');
		const char *colon = strchr(line, ':');
		if (!end)
			end = line + strlen(line);
		if (colon && colon < end) {
			const char *p = colon + 1;
			while (p < end && (*p == ' ' || *p == '\t'))
				p++;
			if (p < end && *p >= '0' && *p <= '9') {
				char *next;
				unsigned long value = strtoul(p, &next, 10);
				if (next != p) {
					total += value;
					*found = 1;
				}
			}
		}
		line = *end ? end + 1 : end;
	}
	return total;
}

static void test_timer(void)
{
	uint32_t t = monotonic_ms();
	uint32_t a, b, integer_start, integer_end, copy_start, copy_end;
	volatile unsigned int accumulator = 1;
	/* Keep the 8 KiB copy fixture out of the fixed 8 KiB bFLT stack. */
	static unsigned char source[4096], destination[4096];
	unsigned int i, repeat;
	unsigned long long irq_a, irq_b;
	int irq_a_ok, irq_b_ok;
	char up[80], irq_before[1024], irq_after[1024];
	char measures[DETAIL_MAX];
	TEST_START("HW-14", "S1-03", t);
	if (read_text("/proc/uptime", up, sizeof(up)) <= 0 ||
	    read_text("/proc/interrupts", irq_before, sizeof(irq_before)) <= 0) {
		finish("HW-14", "S1-03", t, "FAIL", "uptime or interrupt counters unavailable", "",
		       "timer observability missing", "none");
		return;
	}
	a = monotonic_ms();
	sleep(1);
	b = monotonic_ms();
	(void)read_text("/proc/interrupts", irq_after, sizeof(irq_after));
	irq_a = interrupt_total(irq_before, &irq_a_ok);
	irq_b = interrupt_total(irq_after, &irq_b_ok);
	integer_start = monotonic_ms();
	for (i = 0; i < 100000; i++)
		accumulator = accumulator * 1664525U + 1013904223U;
	integer_end = monotonic_ms();
	for (i = 0; i < sizeof(source); i++)
		source[i] = (unsigned char)(i * 31U + 7U);
	copy_start = monotonic_ms();
	for (repeat = 0; repeat < 32; repeat++)
		memcpy(destination, source, sizeof(source));
	copy_end = monotonic_ms();
	{
		unsigned int checksum = 0;
		for (i = 0; i < sizeof(destination); i += 257)
			checksum += destination[i];
		snprintf(measures, sizeof(measures),
			 "sleep_elapsed_ms=%u;time_source=%s;interrupts_before=%llu;"
			 "interrupts_after=%llu;interrupt_delta=%lld;integer_ops=100000;"
			 "integer_elapsed_ms=%u;integer_checksum=%u;memory_copy_bytes=131072;"
			 "memory_copy_elapsed_ms=%u;copy_checksum=%u;startup_clock_ms=%u",
			 (unsigned)(b - a), time_source, irq_a, irq_b,
			 irq_a_ok && irq_b_ok ? (long long)irq_b - (long long)irq_a : -1LL,
			 (unsigned)(integer_end - integer_start), (unsigned)accumulator,
			 (unsigned)(copy_end - copy_start), checksum,
			 (unsigned)(a - t));
	}
	finish("HW-14", "S1-03", t,
	       b > a && irq_a_ok && irq_b_ok && irq_b >= irq_a ? "PASS" : "FAIL",
	       b > a && irq_a_ok && irq_b_ok && irq_b >= irq_a ?
	       "timer advanced; interrupt counters parsed; bounded integer and copy workloads completed" :
	       "timer or interrupt counter validation failed",
	       measures, b > a && irq_a_ok && irq_b_ok && irq_b >= irq_a ? "" :
	       "timer did not advance or /proc/interrupts counters were unavailable/inconsistent",
	       "no_clock_or_voltage_settings_changed");
}

static void test_stability(void)
{
	uint32_t t = monotonic_ms();
	volatile unsigned char *p = malloc(8192);
	char up[80];
	int ok = p && read_text("/proc/uptime", up, sizeof(up)) > 0;
	TEST_START("HW-15", "S1-04", t);
	if (p) {
		memset((void *)p, 0xa5, 8192);
		ok = ok && p[0] == 0xa5 && p[8191] == 0xa5;
		free((void *)p);
	}
	finish("HW-15", "S1-04", t, ok ? "USER_CONFIRMATION_REQUIRED" : "FAIL",
	       ok ? "bounded allocation/touch/reclaim passed; USB/LCD/MMC/keypad must be combined by host-guided workflow" : "bounded workload or uptime failed",
	       "allocation_bytes=8192", ok ? "integrated peripheral phase not run in this invocation" : "data or uptime check failed",
	       "allocation_freed");
}

static void list_tests(void)
{
	puts("HW-01 boot"); puts("HW-02 memory"); puts("HW-03 libc");
	puts("HW-04 lcd"); puts("HW-05 display_performance"); puts("HW-06 keypad");
	puts("HW-07 led"); puts("HW-08 rtc"); puts("HW-09 battery");
	puts("HW-10 usb"); puts("HW-11 mmc"); puts("HW-12 lavvm");
	puts("HW-13 pty"); puts("HW-14 timer"); puts("HW-15 stability");
}

static void run_one(const char *target)
{
	if (!strcmp(target, "boot")) test_boot();
	else if (!strcmp(target, "memory")) test_memory();
	else if (!strcmp(target, "libc")) test_libc();
	else if (!strcmp(target, "lcd")) test_lcd();
	else if (!strcmp(target, "keypad")) test_keypad();
	else if (!strcmp(target, "led")) test_led();
	else if (!strcmp(target, "rtc")) test_rtc();
	else if (!strcmp(target, "battery")) test_battery();
	else if (!strcmp(target, "usb")) test_usb();
	else if (!strcmp(target, "mmc")) test_mmc();
	else if (!strcmp(target, "lavvm")) test_lavvm();
	else if (!strcmp(target, "pty")) test_pty();
	else if (!strcmp(target, "timer")) test_timer();
	else if (!strcmp(target, "stability")) test_stability();
	else if (!strcmp(target, "all")) {
		test_boot(); test_memory(); test_libc(); test_lcd(); test_keypad();
		test_led(); test_rtc(); test_battery(); test_usb(); test_mmc();
		test_lavvm(); test_pty(); test_timer(); test_stability();
	} else {
		printf("lavtest: unknown test '%s'\n", target);
		exit(2);
	}
}

int main(int argc, char **argv)
{
	const char *cmd = argc > 1 ? argv[1] : "status";
	const char *target = argc > 2 ? argv[2] : "all";
	int i;
	if (argc == 3 && !strcmp(argv[1], "--child-probe")) {
		int ok = !strcmp(argv[2], "argument-token") &&
			getenv("LAVTEST_CHILD") &&
			!strcmp(getenv("LAVTEST_CHILD"), "env-token");
		puts(ok ? "LAVTEST-CHILD-ARGS-ENV-PASS" : "LAVTEST-CHILD-ARGS-ENV-FAIL");
		return ok ? 0 : 41;
	}
	for (i = 3; i + 1 < argc; i += 2) {
		if (!strcmp(argv[i], "--session") || !strcmp(argv[i], "-s")) {
			strncpy(session_id, argv[i + 1], sizeof(session_id) - 1);
			session_id[sizeof(session_id) - 1] = '\0';
		} else if (!strcmp(argv[i], "--profile") || !strcmp(argv[i], "-p")) {
			strncpy(profile_id, argv[i + 1], sizeof(profile_id) - 1);
			profile_id[sizeof(profile_id) - 1] = '\0';
		} else if (!strcmp(argv[i], "--artifact") || !strcmp(argv[i], "-a")) {
			strncpy(artifact_id, argv[i + 1], sizeof(artifact_id) - 1);
			artifact_id[sizeof(artifact_id) - 1] = '\0';
		}
	}
	if (!strcmp(cmd, "list")) {
		list_tests();
		return 0;
	}
	if (!strcmp(cmd, "status")) {
		char version[160], mem[512];
		printf("session=%s profile=%s artifact=%s\n", session_id, profile_id, artifact_id);
		printf("kernel=%s", read_text("/proc/version", version, sizeof(version)) > 0 ? version : "unavailable\n");
		printf("memory=%s", read_text("/proc/meminfo", mem, sizeof(mem)) > 0 ? mem : "unavailable\n");
		return 0;
	}
	if (!strcmp(cmd, "report")) {
		char path[64], data[256];
		int fd, rc = 0;
		snprintf(path, sizeof(path), "/tmp/lavtest-%s.log", session_id);
		fd = open(path, O_RDONLY);
		if (fd < 0) {
			fprintf(stderr, "lavtest: session report unavailable: %s\n", strerror(errno));
			return 1;
		}
		while (1) {
			ssize_t n = read(fd, data, sizeof(data));
			if (n < 0) { rc = 1; break; }
			if (n == 0) break;
			(void)write(STDOUT_FILENO, data, (size_t)n);
		}
		close(fd);
		return rc;
	}
	if (!strcmp(cmd, "abort")) {
		uint32_t now = monotonic_ms();
		emit_record("SESSION", "LAVTEST", "complete", "ABORTED", now, now,
			    "abort requested", "", "operator requested abort", "children not running", "actual_linux_guest");
		return 130;
	}
	if (!strcmp(cmd, "resume")) {
		if (argc < 3) {
			fprintf(stderr, "lavtest resume requires a test name or all\n");
			return 2;
		}
		run_one(target);
	} else if (!strcmp(cmd, "run")) {
		run_one(target);
	} else {
		fprintf(stderr, "lavtest: list | status | run <all|boot|memory|libc|lcd|keypad|led|rtc|battery|usb|mmc|lavvm|pty|timer|stability> | report | resume <test> | abort\n");
		return 2;
	}
	{
		uint32_t now = monotonic_ms();
		const char *state = failures ? "FAIL" : blocked ? "BLOCKED" :
			pending ? "USER_CONFIRMATION_REQUIRED" :
			(total_results == 0 || passed + skipped == 0) ? "ABORTED" :
			(passed == 0 && skipped > 0) ? "SKIPPED" : "PASS";
		emit_record("SESSION", "LAVTEST", "complete", state, now, now,
			    target, "", failures ? "one or more diagnostics failed" : "",
			    "bounded child processes completed", "actual_linux_guest");
		return failures || blocked ? 1 : 0;
	}
}
