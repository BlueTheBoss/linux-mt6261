/* SPDX-License-Identifier: GPL-2.0-only
 * test_closure.c - Stage 4-5 closure unit tests:
 *   - Decoupled WAV/PCM audio pipeline (valid, streaming, pause/resume, EOF, errors)
 *   - Extended manifest validation (invalid ID, missing fields, bad format, traversal)
 *   - Text input cursor & buffer bounds
 */
#include "lavsdk.h"
#include "lavui_audio.h"
#include "lavui_textin.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void build_synthetic_wav(uint8_t *buf, size_t nsamples)
{
    uint32_t data_bytes = (uint32_t)(nsamples * 2U);
    uint32_t riff_size = 36U + data_bytes;
    size_t i;

    memcpy(buf + 0, "RIFF", 4);
    buf[4] = (uint8_t)(riff_size & 0xFF);
    buf[5] = (uint8_t)((riff_size >> 8) & 0xFF);
    buf[6] = (uint8_t)((riff_size >> 16) & 0xFF);
    buf[7] = (uint8_t)((riff_size >> 24) & 0xFF);
    memcpy(buf + 8, "WAVE", 4);
    memcpy(buf + 12, "fmt ", 4);
    buf[16] = 16; buf[17] = 0; buf[18] = 0; buf[19] = 0;
    buf[20] = 1; buf[21] = 0; /* PCM */
    buf[22] = 1; buf[23] = 0; /* mono */
    /* 8000 Hz */
    buf[24] = 0x40; buf[25] = 0x1F; buf[26] = 0; buf[27] = 0;
    /* byte rate = 16000 */
    buf[28] = 0x80; buf[29] = 0x3E; buf[30] = 0; buf[31] = 0;
    buf[32] = 2; buf[33] = 0; /* block align */
    buf[34] = 16; buf[35] = 0; /* bits */
    memcpy(buf + 36, "data", 4);
    buf[40] = (uint8_t)(data_bytes & 0xFF);
    buf[41] = (uint8_t)((data_bytes >> 8) & 0xFF);
    buf[42] = (uint8_t)((data_bytes >> 16) & 0xFF);
    buf[43] = (uint8_t)((data_bytes >> 24) & 0xFF);
    for (i = 0; i < nsamples; i++) {
        int16_t s = (int16_t)((i % 2 == 0) ? 1000 : -1000);
        buf[44 + i * 2] = (uint8_t)(s & 0xFF);
        buf[44 + i * 2 + 1] = (uint8_t)((s >> 8) & 0xFF);
    }
}

static void test_audio_pipeline(void)
{
    uint8_t wav[44 + 600 * 2];
    lav_audio_pipeline_t p;
    size_t got = 0;
    int steps = 0;

    build_synthetic_wav(wav, 600);
    lav_audio_init(&p);
    p.volume_pct = 50;
    assert(lav_audio_add_track(&p, "Tone 1", "mem://tone1", 1, 1) == 0);
    assert(lav_audio_add_track(&p, "Tone 2", "mem://tone2", 2, 1) == 0);
    assert(lav_audio_next(&p) == 1);
    assert(lav_audio_prev(&p) == 0);

    assert(lav_audio_play_mem(&p, wav, sizeof(wav)) == 0);
    assert(p.state == LAV_AUDIO_PLAYING);
    assert(p.wav.sample_rate == 8000);
    assert(p.wav.channels == 1);
    assert(p.wav.bits_per_sample == 16);

    assert(lav_audio_step_mem(&p, wav, sizeof(wav), &got) == 1);
    assert(got == 256);
    assert(p.pcm_buf[0] == 500);
    assert(p.pcm_buf[1] == -500);

    /* Pause/resume stops decoding cleanly */
    lav_audio_pause(&p);
    assert(p.state == LAV_AUDIO_PAUSED);
    assert(lav_audio_step_mem(&p, wav, sizeof(wav), &got) == 0);
    assert(got == 0);
    lav_audio_resume(&p);

    while (lav_audio_step_mem(&p, wav, sizeof(wav), &got) == 1) {
        steps++;
        assert(steps < 10);
    }
    assert(p.state == LAV_AUDIO_EOF);
    assert(p.samples_decoded == 600);
    assert(lav_audio_progress_pct(&p) == 100);

    /* Reject malformed header */
    wav[0] = 'X';
    assert(lav_audio_play_mem(&p, wav, sizeof(wav)) < 0);
    assert(p.state == LAV_AUDIO_ERROR);

    /* Reject wrapped/truncated RIFF lengths and inconsistent PCM layout. */
    build_synthetic_wav(wav, 600);
    memset(wav + 4, 0xFF, 4);
    assert(lav_wav_parse_header(wav, sizeof(wav), &p.wav) == -3);
    build_synthetic_wav(wav, 600);
    memset(wav + 40, 0xFF, 4);
    assert(lav_wav_parse_header(wav, sizeof(wav), &p.wav) == -3);
    build_synthetic_wav(wav, 600);
    wav[4] = 0x03; wav[5] = 0; wav[6] = 0; wav[7] = 0;
    assert(lav_wav_parse_header(wav, sizeof(wav), &p.wav) == -3);
    build_synthetic_wav(wav, 600);
    wav[28] = 0x00; wav[29] = 0x00;
    assert(lav_wav_parse_header(wav, sizeof(wav), &p.wav) == -5);
    build_synthetic_wav(wav, 600);
    wav[40] = 3; wav[41] = 0; wav[42] = 0; wav[43] = 0;
    assert(lav_wav_parse_header(wav, sizeof(wav), &p.wav) == -7);
    printf("PASS: test_audio_pipeline\n");
}

static void test_pcm_ring(void)
{
    lav_pcm_ring_t ring;
    int16_t in[LAV_AUDIO_BUF_SAMPLES];
    int16_t out[LAV_AUDIO_BUF_SAMPLES];
    size_t accepted = 0, read_count = 0, i;

    lav_pcm_ring_init(&ring);
    in[0] = 123; in[1] = -321; in[2] = 77;
    assert(lav_pcm_ring_write(&ring, in, 3, &accepted) == 0);
    assert(accepted == 3 && ring.count == 3);
    assert(lav_pcm_ring_read(&ring, out, 2, &read_count) == 0);
    assert(read_count == 2 && out[0] == 123 && out[1] == -321);
    assert(lav_pcm_ring_read(&ring, out, 2, &read_count) == 0);
    assert(read_count == 1 && out[0] == 77 && out[1] == 0);
    assert(ring.underrun_samples == 1 && ring.count == 0);

    for (i = 0; i < LAV_AUDIO_BUF_SAMPLES; i++)
        in[i] = (int16_t)i;
    assert(lav_pcm_ring_write(&ring, in, LAV_AUDIO_BUF_SAMPLES, &accepted) == 0);
    assert(accepted == LAV_AUDIO_BUF_SAMPLES && ring.count == LAV_AUDIO_BUF_SAMPLES);
    assert(lav_pcm_ring_write(&ring, in, 2, &accepted) == 0);
    assert(accepted == 0 && ring.overrun_samples == 2);
    assert(lav_pcm_ring_read(&ring, out, LAV_AUDIO_BUF_SAMPLES + 1,
                             &read_count) < 0);
    assert(ring.count == LAV_AUDIO_BUF_SAMPLES);
    assert(lav_pcm_ring_read(&ring, out, 200, &read_count) == 0);
    assert(read_count == 200);
    assert(lav_pcm_ring_write(&ring, in, 200, &accepted) == 0);
    assert(accepted == 200 && ring.count == LAV_AUDIO_BUF_SAMPLES);
    assert(lav_pcm_ring_read(&ring, out, LAV_AUDIO_BUF_SAMPLES, &read_count) == 0);
    assert(read_count == LAV_AUDIO_BUF_SAMPLES);
    for (i = 0; i < 56; i++)
        assert(out[i] == (int16_t)(200 + i));
    for (i = 0; i < 200; i++)
        assert(out[56 + i] == (int16_t)i);
    printf("PASS: test_pcm_ring\n");
}

static void test_manifest_edge_cases(void)
{
    lav_manifest_t m;
    char err[64];
    const char *bad_abs =
        "format=lavos-app-v1\napp_id=lavos.abs\nname=Abs\nversion=1.0\nentry=/bin/sh\nlicense=MIT\n";
    const char *bad_fmt =
        "format=unknown-v9\napp_id=lavos.old\nname=Old\nversion=1.0\nentry=bin/a.bflt\nlicense=MIT\n";
    const char *bad_id =
        "format=lavos-app-v1\napp_id=BAD ID!\nname=Bad\nversion=1.0\nentry=bin/a.bflt\nlicense=MIT\n";

    assert(lavsdk_manifest_parse_kv(bad_abs, strlen(bad_abs), &m, err, sizeof(err)) != 0);
    assert(lavsdk_manifest_parse_kv(bad_fmt, strlen(bad_fmt), &m, err, sizeof(err)) != 0);
    assert(lavsdk_manifest_parse_kv(bad_id, strlen(bad_id), &m, err, sizeof(err)) != 0);
    printf("PASS: test_manifest_edge_cases\n");
}

static void test_textin_bounds(void)
{
    char buf[5];
    lav_textin_t ti;
    int i;
    lav_textin_init(&ti, buf, sizeof(buf), LAV_TEXT_MODE_DIGIT);
    for (i = 0; i < 10; i++)
        lav_textin_handle_key(&ti, LAV_KEY_1, LAV_KEY_EV_PRESS, (uint32_t)(i * 100));
    assert(strlen(buf) == 4);
    assert(strcmp(buf, "1111") == 0);
    printf("PASS: test_textin_bounds\n");
}

int main(void)
{
    test_audio_pipeline();
    test_pcm_ring();
    test_manifest_edge_cases();
    test_textin_bounds();
    printf("test_closure: ALL PASS\n");
    return 0;
}
