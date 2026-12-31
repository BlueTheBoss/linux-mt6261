/* SPDX-License-Identifier: GPL-2.0-only
 * pal_sdl.c - Desktop SDL2 simulator backend (exact 128x160 integer-scaled).
 *
 * Runs the exact same LVGL + LavShell application code as the MT6261 target.
 * Keyboard mapping:
 *   Arrows      -> D-pad
 *   Enter/Space -> OK
 *   F1 / Q      -> Left soft key (contextual primary / quick settings)
 *   F2 / Esc/BS -> Right soft key (back / cancel)
 *   0-9         -> Numeric keypad
 *   * / -       -> LAV_KEY_STAR (backspace in text input)
 *   # / Tab     -> LAV_KEY_HASH (cycle text mode)
 *   T           -> Toggle Obsidian/Paper theme
 *   S           -> Save PPM screenshot to build/out/lavsim-shot.ppm
 */
#include "lavui_pal.h"
#include "lavui_theme.h"
#include <SDL2/SDL.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

#ifndef LAVSIM_SCALE
#define LAVSIM_SCALE 4
#endif

static SDL_Window *g_win = NULL;
static SDL_Renderer *g_ren = NULL;
static SDL_Texture *g_tex = NULL;
static uint16_t g_fb[LAVUI_LCD_W * LAVUI_LCD_H];
static lav_disp_stats_t g_stats;
static int g_quit = 0;

static lav_key_t map_sdl_key(SDL_Keycode sym)
{
    switch (sym) {
    case SDLK_UP:        return LAV_KEY_UP;
    case SDLK_DOWN:      return LAV_KEY_DOWN;
    case SDLK_LEFT:      return LAV_KEY_LEFT;
    case SDLK_RIGHT:     return LAV_KEY_RIGHT;
    case SDLK_RETURN:
    case SDLK_SPACE:     return LAV_KEY_OK;
    case SDLK_F1:
    case SDLK_q:         return LAV_KEY_SOFT_LEFT;
    case SDLK_F2:
    case SDLK_ESCAPE:
    case SDLK_BACKSPACE: return LAV_KEY_SOFT_RIGHT;
    case SDLK_0:         return LAV_KEY_0;
    case SDLK_1:         return LAV_KEY_1;
    case SDLK_2:         return LAV_KEY_2;
    case SDLK_3:         return LAV_KEY_3;
    case SDLK_4:         return LAV_KEY_4;
    case SDLK_5:         return LAV_KEY_5;
    case SDLK_6:         return LAV_KEY_6;
    case SDLK_7:         return LAV_KEY_7;
    case SDLK_8:         return LAV_KEY_8;
    case SDLK_9:         return LAV_KEY_9;
    case SDLK_ASTERISK:
    case SDLK_MINUS:     return LAV_KEY_STAR;
    case SDLK_HASH:
    case SDLK_TAB:       return LAV_KEY_HASH;
    case SDLK_l:         return LAV_KEY_POWER;
    default:             return LAV_KEY_NONE;
    }
}

uint32_t lavui_pal_tick_ms(void)
{
    return SDL_GetTicks();
}

int lavui_pal_disp_init(const char *fb_path)
{
    (void)fb_path;
    memset(g_fb, 0, sizeof(g_fb));
    memset(&g_stats, 0, sizeof(g_stats));
    g_quit = 0;

    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_TIMER) != 0)
        return -1;
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "0"); /* Crisp nearest-neighbor */
    g_win = SDL_CreateWindow("LavOS Simulator (128x160 RGB565)",
                             SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                             LAVUI_LCD_W * LAVSIM_SCALE,
                             LAVUI_LCD_H * LAVSIM_SCALE,
                             SDL_WINDOW_SHOWN);
    if (!g_win)
        return -1;
    g_ren = SDL_CreateRenderer(g_win, -1, SDL_RENDERER_ACCELERATED);
    if (!g_ren)
        g_ren = SDL_CreateRenderer(g_win, -1, SDL_RENDERER_SOFTWARE);
    if (!g_ren)
        return -1;
    g_tex = SDL_CreateTexture(g_ren, SDL_PIXELFORMAT_RGB565,
                              SDL_TEXTUREACCESS_STREAMING,
                              LAVUI_LCD_W, LAVUI_LCD_H);
    if (!g_tex)
        return -1;
    return 0;
}

void lavui_pal_disp_shutdown(void)
{
    if (g_tex) { SDL_DestroyTexture(g_tex); g_tex = NULL; }
    if (g_ren) { SDL_DestroyRenderer(g_ren); g_ren = NULL; }
    if (g_win) { SDL_DestroyWindow(g_win); g_win = NULL; }
    SDL_Quit();
}

int lavui_pal_disp_flush_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                              const uint16_t *pixels)
{
    uint16_t row;
    if (!pixels || w == 0 || h == 0 ||
        x >= LAVUI_LCD_W || y >= LAVUI_LCD_H ||
        w > LAVUI_LCD_W - x || h > LAVUI_LCD_H - y) {
        g_stats.errors++;
        return -EINVAL;
    }
    for (row = 0; row < h; row++) {
        memcpy(&g_fb[(y + row) * LAVUI_LCD_W + x],
               pixels + (uint32_t)row * w,
               (size_t)w * 2U);
    }
    if (g_tex && g_ren) {
        SDL_UpdateTexture(g_tex, NULL, g_fb, LAVUI_LCD_W * 2);
        SDL_RenderClear(g_ren);
        SDL_RenderCopy(g_ren, g_tex, NULL, NULL);
        SDL_RenderPresent(g_ren);
    }
    g_stats.flush_count++;
    g_stats.pixels_transferred += (uint32_t)w * h;
    g_stats.bytes_transferred += (uint32_t)w * h * 2U;
    return 0;
}

void lavui_pal_disp_get_stats(lav_disp_stats_t *out)
{
    if (out)
        *out = g_stats;
}

void lavui_pal_disp_reset_stats(void)
{
    memset(&g_stats, 0, sizeof(g_stats));
}

int lavui_pal_input_init(const char *evdev_path)
{
    (void)evdev_path;
    return 0;
}

void lavui_pal_input_set_repeat(uint16_t period_ms, uint32_t now_ms)
{
    (void)period_ms;
    (void)now_ms;
}

void lavui_pal_input_shutdown(void)
{
}

int lavui_pal_input_poll(lav_key_event_t *out, uint32_t now_ms)
{
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type == SDL_QUIT) {
            g_quit = 1;
            return 0;
        }
        if (e.type == SDL_KEYDOWN || e.type == SDL_KEYUP) {
            if (e.type == SDL_KEYDOWN && e.key.keysym.sym == SDLK_s) {
                lavui_pal_export_ppm("build/out/lavsim-shot.ppm");
                continue;
            }
            if (e.type == SDL_KEYDOWN && e.key.keysym.sym == SDLK_t) {
                lavui_theme_toggle();
                continue;
            }
            lav_key_t k = map_sdl_key(e.key.keysym.sym);
            if (k == LAV_KEY_NONE)
                continue;
            out->key = k;
            out->ev = (e.type == SDL_KEYUP) ? LAV_KEY_EV_RELEASE :
                      (e.key.repeat ? LAV_KEY_EV_REPEAT : LAV_KEY_EV_PRESS);
            out->timestamp_ms = now_ms;
            return 1;
        }
    }
    return 0;
}

void lavui_pal_wait_ms(uint32_t timeout_ms)
{
    uint32_t ms = (timeout_ms > 30) ? 30 : timeout_ms;
    if (ms < 1) ms = 1;
    SDL_Delay(ms);
}

int lavui_pal_should_quit(void)
{
    return g_quit;
}

int lavui_pal_export_ppm(const char *path)
{
    FILE *f;
    int i;
    if (!path || !path[0])
        return -EINVAL;
    f = fopen(path, "wb");
    if (!f)
        return -errno;
    fprintf(f, "P6\n%d %d\n255\n", LAVUI_LCD_W, LAVUI_LCD_H);
    for (i = 0; i < LAVUI_LCD_W * LAVUI_LCD_H; i++) {
        uint16_t px = g_fb[i];
        uint8_t r = (uint8_t)(((px >> 11) & 0x1F) * 255 / 31);
        uint8_t g = (uint8_t)(((px >> 5) & 0x3F) * 255 / 63);
        uint8_t b = (uint8_t)((px & 0x1F) * 255 / 31);
        fputc(r, f);
        fputc(g, f);
        fputc(b, f);
    }
    fclose(f);
    return 0;
}
