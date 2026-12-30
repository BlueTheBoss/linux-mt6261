/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_audio.c - Bounded PCM WAV decoder & synthetic sink software pipeline.
 */
#include "lavui_audio.h"
#include <stdio.h>
#include <string.h>

static uint16_t rd_le16(const uint8_t *p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t rd_le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

int lav_wav_parse_header(const uint8_t *buf, size_t len, lav_wav_info_t *out)
{
    size_t off = 12;
    size_t riff_end;
    uint32_t riff_bytes;
    int got_fmt = 0;

    if (!buf || !out || len < 44)
        return -1;
    if (memcmp(buf, "RIFF", 4) != 0 || memcmp(buf + 8, "WAVE", 4) != 0)
        return -2;
    riff_bytes = rd_le32(buf + 4);
    if (riff_bytes < 4 || (size_t)riff_bytes > len - 8)
        return -3;
    riff_end = (size_t)riff_bytes + 8;
    memset(out, 0, sizeof(*out));

    while (off <= riff_end && riff_end - off >= 8) {
        uint32_t csize = rd_le32(buf + off + 4);
        size_t payload = off + 8;
        size_t chunk_end;
        size_t pad = csize & 1U;

        /* Subtraction-based bounds avoid 32-bit wrap in offset + size. */
        if ((size_t)csize > riff_end - payload)
            return -3;
        chunk_end = payload + (size_t)csize;
        if (pad > riff_end - chunk_end)
            return -3;
        if (memcmp(buf + off, "fmt ", 4) == 0 && csize >= 16) {
            uint16_t fmt = rd_le16(buf + off + 8);
            uint16_t block_align = rd_le16(buf + off + 20);
            uint32_t byte_rate = rd_le32(buf + off + 16);
            uint32_t expected_rate;
            uint32_t frame_bytes;
            uint64_t rate_check;
            if (fmt != 1) /* PCM only */
                return -4;
            out->channels = rd_le16(buf + off + 10);
            out->sample_rate = rd_le32(buf + off + 12);
            out->bits_per_sample = rd_le16(buf + off + 22);
            if (out->channels == 0 || out->channels > 2 ||
                out->sample_rate == 0 ||
                (out->bits_per_sample != 8 && out->bits_per_sample != 16))
                return -5;
            frame_bytes = (uint32_t)out->channels *
                          (uint32_t)(out->bits_per_sample / 8U);
            rate_check = (uint64_t)out->sample_rate * frame_bytes;
            if (rate_check > UINT32_MAX)
                return -5;
            expected_rate = (uint32_t)rate_check;
            if (block_align != frame_bytes || byte_rate != expected_rate)
                return -5;
            got_fmt = 1;
        } else if (memcmp(buf + off, "data", 4) == 0 && got_fmt) {
            uint32_t frame_bytes = (uint32_t)out->channels *
                                   (uint32_t)(out->bits_per_sample / 8U);
            if (payload > UINT32_MAX || frame_bytes == 0 ||
                csize % frame_bytes != 0)
                return -7;
            out->data_offset = (uint32_t)(off + 8);
            out->data_bytes = csize;
            return 0;
        }
        off = chunk_end + pad;
    }
    return -6;
}

void lav_audio_init(lav_audio_pipeline_t *p)
{
    memset(p, 0, sizeof(*p));
    p->state = LAV_AUDIO_STOPPED;
    p->volume_pct = 80;
}

int lav_audio_add_track(lav_audio_pipeline_t *p, const char *title,
                        const char *path, uint32_t duration_s, uint8_t synthetic)
{
    lav_track_t *t;
    if (!p || p->track_count >= LAV_AUDIO_MAX_TRACKS)
        return -1;
    t = &p->tracks[p->track_count++];
    snprintf(t->title, sizeof(t->title), "%.31s", title ? title : "Untitled");
    snprintf(t->path, sizeof(t->path), "%.95s", path ? path : "");
    t->duration_s = duration_s;
    t->is_synthetic = synthetic;
    return 0;
}

int lav_audio_play_mem(lav_audio_pipeline_t *p, const uint8_t *wav_data, size_t wav_len)
{
    int rc;
    if (!p) return -1;
    rc = lav_wav_parse_header(wav_data, wav_len, &p->wav);
    if (rc != 0) {
        p->state = LAV_AUDIO_ERROR;
        snprintf(p->last_error, sizeof(p->last_error), "WAV err %d", rc);
        return rc;
    }
    p->pos_bytes = 0;
    p->samples_decoded = 0;
    p->sink_writes = 0;
    p->last_error[0] = '\0';
    p->state = LAV_AUDIO_PLAYING;
    return 0;
}

int lav_audio_step_mem(lav_audio_pipeline_t *p, const uint8_t *wav_data, size_t wav_len,
                       size_t *samples_out)
{
    size_t bytes_per_sample, remain, nbytes, nsamples, i;
    const uint8_t *src;

    if (samples_out) *samples_out = 0;
    if (!p || !wav_data || p->state != LAV_AUDIO_PLAYING)
        return 0;
    if (p->pos_bytes >= p->wav.data_bytes) {
        p->state = LAV_AUDIO_EOF;
        return 0;
    }
    bytes_per_sample = (size_t)(p->wav.bits_per_sample / 8U);
    remain = (size_t)(p->wav.data_bytes - p->pos_bytes);
    if ((size_t)p->wav.data_offset + p->pos_bytes + remain > wav_len) {
        p->state = LAV_AUDIO_ERROR;
        snprintf(p->last_error, sizeof(p->last_error), "truncated PCM");
        return -1;
    }
    nsamples = remain / bytes_per_sample;
    if (nsamples > LAV_AUDIO_BUF_SAMPLES)
        nsamples = LAV_AUDIO_BUF_SAMPLES;
    nbytes = nsamples * bytes_per_sample;
    src = wav_data + p->wav.data_offset + p->pos_bytes;

    for (i = 0; i < nsamples; i++) {
        int32_t s = (bytes_per_sample == 2)
                        ? (int16_t)rd_le16(src + i * 2)
                        : (int16_t)(((int)src[i] - 128) << 8);
        /* Software volume scaling (integer, zero FPU) */
        p->pcm_buf[i] = (int16_t)((s * (int32_t)p->volume_pct) / 100);
    }
    p->pos_bytes += (uint32_t)nbytes;
    p->samples_decoded += (uint32_t)nsamples;
    p->sink_writes++;
    if (samples_out) *samples_out = nsamples;
    if (p->pos_bytes >= p->wav.data_bytes)
        p->state = LAV_AUDIO_EOF;
    return 1;
}

void lav_audio_pause(lav_audio_pipeline_t *p)
{
    if (p && p->state == LAV_AUDIO_PLAYING)
        p->state = LAV_AUDIO_PAUSED;
}

void lav_audio_resume(lav_audio_pipeline_t *p)
{
    if (p && p->state == LAV_AUDIO_PAUSED)
        p->state = LAV_AUDIO_PLAYING;
}

void lav_audio_stop(lav_audio_pipeline_t *p)
{
    if (p) {
        p->state = LAV_AUDIO_STOPPED;
        p->pos_bytes = 0;
    }
}

int lav_audio_next(lav_audio_pipeline_t *p)
{
    if (!p || p->track_count == 0) return -1;
    p->track_idx = (p->track_idx + 1) % p->track_count;
    p->pos_bytes = 0;
    return p->track_idx;
}

int lav_audio_prev(lav_audio_pipeline_t *p)
{
    if (!p || p->track_count == 0) return -1;
    p->track_idx = (p->track_idx + p->track_count - 1) % p->track_count;
    p->pos_bytes = 0;
    return p->track_idx;
}

uint8_t lav_audio_progress_pct(const lav_audio_pipeline_t *p)
{
    if (!p || p->wav.data_bytes == 0) return 0;
    return (uint8_t)(((uint64_t)p->pos_bytes * 100ULL) / p->wav.data_bytes);
}

static uint32_t add_saturating_u32(uint32_t value, size_t amount)
{
    if (amount > (size_t)(UINT32_MAX - value))
        return UINT32_MAX;
    return value + (uint32_t)amount;
}

void lav_pcm_ring_init(lav_pcm_ring_t *ring)
{
    if (ring)
        memset(ring, 0, sizeof(*ring));
}

int lav_pcm_ring_write(lav_pcm_ring_t *ring, const int16_t *samples,
                       size_t sample_count, size_t *accepted)
{
    size_t free_samples, count, i;
    if (accepted) *accepted = 0;
    if (!ring || (sample_count != 0 && !samples) ||
        sample_count > LAV_AUDIO_BUF_SAMPLES)
        return -1;
    free_samples = LAV_AUDIO_BUF_SAMPLES - ring->count;
    count = sample_count < free_samples ? sample_count : free_samples;
    for (i = 0; i < count; i++) {
        size_t slot = ((size_t)ring->head + ring->count + i) %
                      LAV_AUDIO_BUF_SAMPLES;
        ring->samples[slot] = samples[i];
    }
    ring->count = (uint16_t)(ring->count + count);
    ring->overrun_samples = add_saturating_u32(
        ring->overrun_samples, sample_count - count);
    if (accepted) *accepted = count;
    return 0;
}

int lav_pcm_ring_read(lav_pcm_ring_t *ring, int16_t *samples,
                      size_t requested, size_t *read_count)
{
    size_t count, i;
    if (read_count) *read_count = 0;
    if (!ring || (requested != 0 && !samples) ||
        requested > LAV_AUDIO_BUF_SAMPLES)
        return -1;
    count = requested < ring->count ? requested : ring->count;
    for (i = 0; i < count; i++)
        samples[i] = ring->samples[((size_t)ring->head + i) %
                                   LAV_AUDIO_BUF_SAMPLES];
    for (i = count; i < requested; i++)
        samples[i] = 0;
    ring->head = (uint16_t)(((size_t)ring->head + count) %
                            LAV_AUDIO_BUF_SAMPLES);
    ring->count = (uint16_t)(ring->count - count);
    ring->underrun_samples = add_saturating_u32(
        ring->underrun_samples, requested - count);
    if (read_count) *read_count = count;
    return 0;
}
