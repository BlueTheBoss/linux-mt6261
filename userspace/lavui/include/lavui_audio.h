/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_audio.h - Decoupled LavOS Stage 5 audio software pipeline.
 *
 * Separates decoder, bounded PCM buffer, playlist state, and audio sink.
 * Physical MT6261 audio hardware remains owned by the independent DSP campaign.
 */
#ifndef LAVUI_AUDIO_H
#define LAVUI_AUDIO_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LAV_AUDIO_MAX_TRACKS 8
#define LAV_AUDIO_BUF_SAMPLES 256

typedef enum {
    LAV_AUDIO_STOPPED = 0,
    LAV_AUDIO_PLAYING,
    LAV_AUDIO_PAUSED,
    LAV_AUDIO_EOF,
    LAV_AUDIO_ERROR
} lav_audio_state_t;

typedef struct {
    uint32_t sample_rate;
    uint16_t channels;
    uint16_t bits_per_sample;
    uint32_t data_offset;
    uint32_t data_bytes;
} lav_wav_info_t;

typedef struct {
    char title[32];
    char path[96];
    uint32_t duration_s;
    uint8_t is_synthetic;
} lav_track_t;

typedef struct {
    lav_audio_state_t state;
    lav_wav_info_t wav;
    uint32_t pos_bytes;
    uint8_t volume_pct;
    int track_idx;
    int track_count;
    lav_track_t tracks[LAV_AUDIO_MAX_TRACKS];
    int16_t pcm_buf[LAV_AUDIO_BUF_SAMPLES];
    uint32_t samples_decoded;
    uint32_t sink_writes;
    char last_error[32];
} lav_audio_pipeline_t;

/* Bounded single-owner PCM handoff buffer. This is software plumbing only;
 * a driver must provide its own synchronization before concurrent use. */
typedef struct {
    int16_t samples[LAV_AUDIO_BUF_SAMPLES];
    uint16_t head;
    uint16_t count;
    uint32_t underrun_samples;
    uint32_t overrun_samples;
} lav_pcm_ring_t;

/* Parse a 44-byte RIFF/WAVE PCM header (returns 0 on valid header, <0 on error). */
int lav_wav_parse_header(const uint8_t *buf, size_t len, lav_wav_info_t *out);

void lav_audio_init(lav_audio_pipeline_t *p);
int lav_audio_add_track(lav_audio_pipeline_t *p, const char *title,
                        const char *path, uint32_t duration_s, uint8_t synthetic);
int lav_audio_play_mem(lav_audio_pipeline_t *p, const uint8_t *wav_data, size_t wav_len);
int lav_audio_step_mem(lav_audio_pipeline_t *p, const uint8_t *wav_data, size_t wav_len,
                       size_t *samples_out);
void lav_audio_pause(lav_audio_pipeline_t *p);
void lav_audio_resume(lav_audio_pipeline_t *p);
void lav_audio_stop(lav_audio_pipeline_t *p);
int lav_audio_next(lav_audio_pipeline_t *p);
int lav_audio_prev(lav_audio_pipeline_t *p);
uint8_t lav_audio_progress_pct(const lav_audio_pipeline_t *p);

void lav_pcm_ring_init(lav_pcm_ring_t *ring);
/* Accept up to available capacity and count rejected tail samples as overrun. */
int lav_pcm_ring_write(lav_pcm_ring_t *ring, const int16_t *samples,
                       size_t sample_count, size_t *accepted);
/* Read up to requested samples, zero-fill shortages, and count underruns. */
int lav_pcm_ring_read(lav_pcm_ring_t *ring, int16_t *samples,
                      size_t requested, size_t *read_count);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_AUDIO_H */
