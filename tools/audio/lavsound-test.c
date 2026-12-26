#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <unistd.h>

#define PCM_DEVICE "/dev/lavemu-pcm"
#define PERIOD_BYTES 160u
#define PERIOD_SAMPLES 80u
#define FORMAT _IOR('L', 1, unsigned int[4])
#define COMPLETE _IO('L', 2)

static void report(const char *message)
{
    int fd = open("/dev/console", O_WRONLY | O_NOCTTY);
    if (fd >= 0) {
        size_t left = strlen(message);
        const char *p = message;
        while (left != 0u) {
            ssize_t n = write(fd, p, left);
            if (n <= 0)
                break;
            p += n;
            left -= (size_t)n;
        }
        (void)close(fd);
    }
}

static void stay_alive(void)
{
    for (;;)
        (void)pause();
}

static int expect_bad_lengths(int fd)
{
    unsigned char bytes[PERIOD_BYTES + 1u] = { 0u };
    errno = 0;
    if (write(fd, bytes, PERIOD_BYTES - 1u) != -1 || errno != EINVAL)
        return -1;
    errno = 0;
    if (read(fd, bytes, PERIOD_BYTES - 1u) != -1 || errno != EINVAL)
        return -1;
    errno = 0;
    if (write(fd, bytes, PERIOD_BYTES + 1u) != -1 || errno != EINVAL)
        return -1;
    errno = 0;
    if (read(fd, bytes, PERIOD_BYTES + 1u) != -1 || errno != EINVAL)
        return -1;
    return 0;
}

static int check_format(int fd)
{
    unsigned int format[4] = { 0u, 0u, 0u, 0u };
    if (ioctl(fd, FORMAT, format) < 0)
        return -1;
    if (format[0] != 8000u || format[1] != 1u ||
        format[2] != 16u || format[3] != PERIOD_BYTES)
        return -1;
    return 0;
}

static int check_exclusive_open(void)
{
    int fd = open(PCM_DEVICE, O_RDWR);
    if (fd >= 0) {
        (void)close(fd);
        errno = 0;
        return -1;
    }
    return errno == EBUSY ? 0 : -1;
}

static int write_three_periods(int fd)
{
    int16_t samples[PERIOD_SAMPLES];
    unsigned int period;
    unsigned int i;

    for (period = 0u; period < 3u; ++period) {
        for (i = 0u; i < PERIOD_SAMPLES; ++i) {
            int value = (int)((period * PERIOD_SAMPLES + i) * 257u) - 30000;
            samples[i] = (int16_t)value;
        }
        ssize_t sent = write(fd, samples, PERIOD_BYTES);
        if (sent < 0 && errno == EPIPE)
            sent = write(fd, samples, PERIOD_BYTES);
        if (sent != (ssize_t)PERIOD_BYTES)
            return -1;
    }
    return 0;
}

static int read_synthetic_period(int fd)
{
    int16_t samples[PERIOD_SAMPLES];
    unsigned int i;

    ssize_t received = read(fd, samples, PERIOD_BYTES);
    if (received < 0 && errno == EPIPE)
        received = read(fd, samples, PERIOD_BYTES);
    if (received != (ssize_t)PERIOD_BYTES)
        return -1;
    for (i = 0u; i < PERIOD_SAMPLES; ++i) {
        int expected = (int)(i * 101u) - 4000;
        if (samples[i] != (int16_t)expected)
            return -1;
    }
    return 0;
}

static int test_run(unsigned int run, int complete)
{
    int fd = open(PCM_DEVICE, O_RDWR);
    int failed = 0;

    if (fd < 0) {
        report("lavsound-test: device open failed\n");
        return -1;
    }
    if (check_format(fd) < 0) {
        report("lavsound-test: FORMAT mismatch or ioctl failed\n");
        failed = 1;
        goto out;
    }
    if (check_exclusive_open() < 0) {
        report("lavsound-test: concurrent open did not return EBUSY\n");
        failed = 1;
        goto out;
    }
    if (expect_bad_lengths(fd) < 0) {
        report("lavsound-test: invalid read/write length was not EINVAL\n");
        failed = 1;
        goto out;
    }
    if (write_three_periods(fd) < 0) {
        report("lavsound-test: one of three period writes failed\n");
        failed = 1;
        goto out;
    }
    if (read_synthetic_period(fd) < 0) {
        report("lavsound-test: synthetic capture period mismatch\n");
        failed = 1;
        goto out;
    }
    if (complete && ioctl(fd, COMPLETE, 0) < 0) {
        report("lavsound-test: COMPLETE ioctl failed\n");
        failed = 1;
        goto out;
    }

out:
    if (close(fd) < 0) {
        report("lavsound-test: close failed\n");
        failed = 1;
    }
    if (!failed) {
        if (run == 1u)
            report("lavsound-test: run 1 passed; close issued STOP\n");
        else
            report("lavsound-test: run 2 passed; COMPLETE issued before close\n");
    }
    return failed ? -1 : 0;
}

int main(void)
{
    report("lavsound-test: synthetic LavEmu PCM test starting\n");
    if (mount("devtmpfs", "/dev", "devtmpfs", MS_NOSUID | MS_NOEXEC,
              "mode=0755") < 0) {
        report("lavsound-test: devtmpfs mount failed\n");
        goto failed;
    }
    if (test_run(1u, 0) < 0)
        goto failed;
    if (test_run(2u, 1) < 0)
        goto failed;
    report("lavsound-test: all checks passed; PID 1 remains alive\n");
    stay_alive();

failed:
    report("lavsound-test: failure; PID 1 remains alive for inspection\n");
    stay_alive();
    return 0;
}
