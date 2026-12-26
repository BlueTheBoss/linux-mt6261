#define _POSIX_C_SOURCE 200809L
/* Tiny synthetic G.711 mu-law decode benchmark, host + freestanding ARMv5TE. */
#include <stdint.h>

#define SAMPLE_COUNT 256u
#define GUEST_REPETITIONS 8u
#define GUEST_RESULT_ADDRESS 0x00006000u
#define GUEST_RESULT_MAGIC 0x4d554c57u /* "MULW" */

/* ITU-T G.711 mu-law companding expansion. Input is an encoded octet. */
__attribute__((noinline)) int16_t mulaw_decode(uint8_t code)
{
    uint8_t value = (uint8_t)~code;
    int32_t magnitude = ((int32_t)(value & 0x0fu) << 3) + 0x84;
    magnitude <<= (value & 0x70u) >> 4;
    return (int16_t)((value & 0x80u) ? (0x84 - magnitude)
                                         : (magnitude - 0x84));
}

static uint32_t hash_sample(uint32_t hash, int16_t sample)
{
    uint16_t bits = (uint16_t)sample;
    hash = (hash ^ (uint8_t)bits) * 16777619u;
    hash = (hash ^ (uint8_t)(bits >> 8)) * 16777619u;
    return hash;
}

#ifdef DECODE_BENCH_GUEST
/* The host runner loads this freestanding image into LavEmu PSRAM and reads
 * eight metadata words from GUEST_RESULT_ADDRESS after this function returns. */
void guest_entry(void)
{
    volatile uint32_t *result = (volatile uint32_t *)GUEST_RESULT_ADDRESS;
    uint32_t sum = 0u;
    uint32_t hash = 2166136261u;
    uint32_t i;
    uint32_t repetition;

    for (i = 0u; i < 8u; ++i)
        result[i] = 0u;
    for (repetition = 0u; repetition < GUEST_REPETITIONS; ++repetition) {
        for (i = 0u; i < SAMPLE_COUNT; ++i) {
            int16_t sample = mulaw_decode((uint8_t)i);
            sum += (uint32_t)(int32_t)sample;
            hash = hash_sample(hash, sample);
        }
    }
    result[0] = GUEST_RESULT_MAGIC;
    result[1] = (uint32_t)(int32_t)mulaw_decode(0x00u);
    result[2] = (uint32_t)(int32_t)mulaw_decode(0x80u);
    result[3] = (uint32_t)(int32_t)mulaw_decode(0xffu);
    result[4] = sum;
    result[5] = hash;
    result[6] = GUEST_REPETITIONS;
    result[7] = SAMPLE_COUNT * GUEST_REPETITIONS;
}
#else
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int selftest(void)
{
    static const struct { uint8_t code; int16_t expected; } vectors[] = {
        { 0x00u, -32124 }, { 0x7fu, 0 }, { 0x80u, 32124 }, { 0xffu, 0 },
        { 0xd5u, 716 }, { 0x55u, -716 }, { 0xfdu, 16 }, { 0x7du, -16 }
    };
    size_t i;
    for (i = 0; i < sizeof(vectors) / sizeof(vectors[0]); ++i) {
        if (mulaw_decode(vectors[i].code) != vectors[i].expected)
            return 1;
    }
    puts("selftest=ok vectors=8");
    return 0;
}

static int dump_vectors(void)
{
    unsigned int code;
    for (code = 0u; code < SAMPLE_COUNT; ++code)
        printf("%d\n", (int)mulaw_decode((uint8_t)code));
    return 0;
}

static int benchmark(uint32_t samples)
{
    struct timespec before, after;
    uint32_t i, hash = 2166136261u;
    uint32_t sum = 0u;
    double elapsed;

    if (samples == 0u)
        return 2;
    (void)clock_gettime(CLOCK_MONOTONIC, &before);
    for (i = 0u; i < samples; ++i) {
        int16_t sample = mulaw_decode((uint8_t)i);
        sum += (uint32_t)(int32_t)sample;
        hash = hash_sample(hash, sample);
    }
    (void)clock_gettime(CLOCK_MONOTONIC, &after);
    elapsed = (double)(after.tv_sec - before.tv_sec) +
              (double)(after.tv_nsec - before.tv_nsec) / 1000000000.0;
    printf("host_samples=%" PRIu32 " elapsed_seconds=%.9f samples_per_second=%.3f sum=%" PRIu32 " hash=%" PRIu32 "\n",
           samples, elapsed, elapsed > 0.0 ? (double)samples / elapsed : 0.0,
           sum, hash);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "--selftest") == 0)
        return selftest();
    if (argc == 2 && strcmp(argv[1], "--dump") == 0)
        return dump_vectors();
    if (argc == 3 && strcmp(argv[1], "--bench") == 0) {
        char *end = NULL;
        unsigned long count = strtoul(argv[2], &end, 10);
        if (end == argv[2] || *end != '\0' || count > UINT32_MAX)
            return 2;
        return benchmark((uint32_t)count);
    }
    fputs("usage: decode_bench --selftest | --dump | --bench SAMPLES\n", stderr);
    return 2;
}
#endif
