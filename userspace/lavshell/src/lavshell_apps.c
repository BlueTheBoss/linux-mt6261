/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell_apps.c - Built-in Stage 5 LavOS native applications:
 *   Files, Terminal, System, Processes, Settings, Notes.
 *
 * All apps share the single LavShell LVGL runtime (no duplicated code in RAM),
 * follow Modern Monochrome Brutalism, and expose only real OS data.
 */
#include "lavshell.h"
#include "lavsettings.h"
#include "lavstore.h"
#include "lavchild.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

/* =========================================================================
 * 1. FILES (real POSIX directory browser + text viewer + create/rename/del)
 * ========================================================================= */
#define FILES_MAX_ENTRIES 32
typedef enum {
    FILES_MODE_LIST = 0,
    FILES_MODE_VIEW,
    FILES_MODE_MENU,
    FILES_MODE_PROMPT_MKDIR,
    FILES_MODE_PROMPT_NEWFILE,
    FILES_MODE_PROMPT_RENAME,
    FILES_MODE_PROMPT_SEARCH,
    FILES_MODE_CONFIRM_DEL,
} files_mode_t;

static const char *const k_files_menu[] = {
    "New folder",
    "New file",
    "Rename",
    "Copy",
    "Cut / Move",
    "Paste",
    "Search",
    "Sort toggle",
    "Info",
    "Delete",
};
#define FILES_MENU_COUNT 10

typedef struct {
    char cwd[96];
    char names[FILES_MAX_ENTRIES][32];
    uint8_t is_dir[FILES_MAX_ENTRIES];
    uint32_t sizes[FILES_MAX_ENTRIES];
    int count;
    int selected;
    int scroll;
    files_mode_t mode;
    int menu_sel;
    int menu_scroll;
    int sort_by_size;
    char filter[24];
    char clip_path[140];
    char clip_name[32];
    int clip_is_move;
    char prompt_buf[32];
    lav_textin_t ti;
    char view_buf[256];
} files_state_t;

static int files_valid_name(const char *name)
{
    if (!name || !name[0]) return 0;
    if (strcmp(name, ".") == 0 || strcmp(name, "..") == 0) return 0;
    if (strchr(name, '/') != NULL) return 0;
    return 1;
}

static files_state_t *g_files = NULL;
static char g_files_last_cwd[96] = "/";

static void format_file_size(uint32_t bytes, char *buf, size_t cap)
{
    if (bytes >= 1048576U)
        snprintf(buf, cap, "%luM", (unsigned long)(bytes / 1048576U));
    else if (bytes >= 1024U)
        snprintf(buf, cap, "%luK", (unsigned long)(bytes / 1024U));
    else
        snprintf(buf, cap, "%luB", (unsigned long)bytes);
}

static void files_sort(void)
{
    int i, j;
    if (!g_files) return;
    for (i = 0; i < g_files->count - 1; i++) {
        for (j = i + 1; j < g_files->count; j++) {
            int swap = 0;
            int a_up = (strcmp(g_files->names[i], "..") == 0);
            int b_up = (strcmp(g_files->names[j], "..") == 0);
            if (b_up && !a_up) swap = 1;
            else if (!a_up && !b_up) {
                if (g_files->is_dir[j] != g_files->is_dir[i])
                    swap = (g_files->is_dir[j] > g_files->is_dir[i]);
                else if (g_files->sort_by_size && g_files->sizes[j] != g_files->sizes[i])
                    swap = (g_files->sizes[j] > g_files->sizes[i]);
                else if (strcmp(g_files->names[j], g_files->names[i]) < 0)
                    swap = 1;
            }
            if (swap) {
                char tn[32];
                uint8_t td;
                uint32_t ts;
                memcpy(tn, g_files->names[i], sizeof(tn));
                memcpy(g_files->names[i], g_files->names[j], sizeof(tn));
                memcpy(g_files->names[j], tn, sizeof(tn));
                td = g_files->is_dir[i]; g_files->is_dir[i] = g_files->is_dir[j]; g_files->is_dir[j] = td;
                ts = g_files->sizes[i]; g_files->sizes[i] = g_files->sizes[j]; g_files->sizes[j] = ts;
            }
        }
    }
}

static void files_reload(void)
{
    DIR *d;
    struct dirent *de;
    if (!g_files) return;
    g_files->count = 0;
    g_files->selected = 0;
    g_files->scroll = 0;
    d = opendir(g_files->cwd);
    if (!d)
        return;
    while ((de = readdir(d)) != NULL && g_files->count < FILES_MAX_ENTRIES) {
        char full[140];
        struct stat st;
        int flen;
        if (strcmp(de->d_name, ".") == 0)
            continue;
        if (strcmp(de->d_name, "..") == 0 && strcmp(g_files->cwd, "/") == 0)
            continue;
        if (g_files->filter[0] && strcmp(de->d_name, "..") != 0 &&
            strstr(de->d_name, g_files->filter) == NULL)
            continue;
        snprintf(g_files->names[g_files->count], sizeof(g_files->names[0]), "%.31s", de->d_name);
        flen = snprintf(full, sizeof(full), "%s/%s",
                        strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd, de->d_name);
        if (flen >= 0 && (size_t)flen < sizeof(full) && stat(full, &st) == 0) {
            g_files->is_dir[g_files->count] = S_ISDIR(st.st_mode) ? 1 : 0;
            g_files->sizes[g_files->count] = S_ISDIR(st.st_mode) ? 0U : (uint32_t)st.st_size;
        } else {
            g_files->is_dir[g_files->count] = 0;
            g_files->sizes[g_files->count] = 0;
        }
        g_files->count++;
    }
    closedir(d);
    files_sort();
}

static int files_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_files) {
        g_files = (files_state_t *)calloc(1, sizeof(*g_files));
        if (!g_files)
            return -ENOMEM;
    }
    snprintf(g_files->cwd, sizeof(g_files->cwd), "%s", g_files_last_cwd[0] ? g_files_last_cwd : "/");
    g_files->mode = FILES_MODE_LIST;
    g_files->menu_sel = 0;
    files_reload();
    return 0;
}

static void files_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    if (g_files) {
        snprintf(g_files_last_cwd, sizeof(g_files_last_cwd), "%s", g_files->cwd[0] ? g_files->cwd : "/");
        free(g_files);
        g_files = NULL;
    }
}

static void files_show_info(void)
{
    const char *name = g_files->names[g_files->selected];
    char full[140];
    struct stat st;
    int flen = snprintf(full, sizeof(full), "%s/%s",
                        strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd, name);
    if (flen >= 0 && (size_t)flen < sizeof(full) && stat(full, &st) == 0) {
        snprintf(g_files->view_buf, sizeof(g_files->view_buf),
                 "Name: %s\nType: %s\nSize: %lu B\nMode: %04o\nPath: %s",
                 name,
                 S_ISDIR(st.st_mode) ? "dir" : "file",
                 (unsigned long)st.st_size,
                 (unsigned)(st.st_mode & 07777),
                 full);
    } else {
        snprintf(g_files->view_buf, sizeof(g_files->view_buf), "stat err %d", errno);
    }
    g_files->mode = FILES_MODE_VIEW;
}

static void files_start_prompt(files_mode_t mode, const char *initial)
{
    g_files->mode = mode;
    snprintf(g_files->prompt_buf, sizeof(g_files->prompt_buf), "%s", initial ? initial : "");
    lav_textin_init(&g_files->ti, g_files->prompt_buf, sizeof(g_files->prompt_buf), LAV_TEXT_MODE_LOWER);
    g_files->ti.len = (int)strlen(g_files->prompt_buf);
}

static void files_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16];
    int i, visible = 5;
    if (!g_files) return;
    lavsettings_format_clock(clk, sizeof(clk), s->time_valid, s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Files");

    if (g_files->mode == FILES_MODE_VIEW) {
        lav_create_mono_field(scr, 6, 46, 116, 94, g_files->view_buf, NULL, 1);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
        return;
    }

    if (g_files->mode == FILES_MODE_MENU) {
        int mvis = 5;
        for (i = 0; i < mvis && (g_files->menu_scroll + i) < FILES_MENU_COUNT; i++) {
            int midx = g_files->menu_scroll + i;
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 112,
                                k_files_menu[midx], NULL, midx == g_files->menu_sel);
        }
        lav_create_scrollbar(scr, 120, 46, 90, FILES_MENU_COUNT, mvis, g_files->menu_scroll);
        lav_create_softkeys(scr, "OK", NULL, "BACK");
        return;
    }

    if (g_files->mode == FILES_MODE_PROMPT_MKDIR ||
        g_files->mode == FILES_MODE_PROMPT_NEWFILE ||
        g_files->mode == FILES_MODE_PROMPT_RENAME ||
        g_files->mode == FILES_MODE_PROMPT_SEARCH) {
        const char *title = g_files->mode == FILES_MODE_PROMPT_MKDIR ? "New folder:" :
                            (g_files->mode == FILES_MODE_PROMPT_NEWFILE ? "New file:" :
                            (g_files->mode == FILES_MODE_PROMPT_SEARCH ? "Filter (empty=all):" : "Rename to:"));
        lv_obj_t *lbl = lv_label_create(scr);
        lv_label_set_text(lbl, title);
        lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(lbl, p->fg_secondary, 0);
        lv_obj_set_pos(lbl, 6, 48);
        lav_create_mono_field(scr, 6, 64, 116, 22, g_files->prompt_buf, NULL, 1);
        lav_create_softkeys(scr, "OK", lav_textin_mode_label(g_files->ti.mode), "BACK");
        return;
    }

    lv_obj_t *path = lv_label_create(scr);
    lv_label_set_text(path, g_files->cwd);
    lv_label_set_long_mode(path, LV_LABEL_LONG_CLIP);
    lv_obj_set_width(path, 116);
    lv_obj_set_style_text_font(path, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(path, p->fg_secondary, 0);
    lv_obj_set_pos(path, 6, 42);

    if (g_files->count == 0) {
        lav_create_state_view(scr, 54, 86, "Empty", "No readable entries.");
    } else {
        for (i = 0; i < visible && (g_files->scroll + i) < g_files->count; i++) {
            int idx = g_files->scroll + i;
            const char *disp_name = g_files->names[idx];
            if (strcmp(disp_name, "..") == 0)
                disp_name = ".. (Up)";
            if (g_files->is_dir[idx]) {
                lav_create_list_row_icon(scr, 6, (lv_coord_t)(54 + i * 18), 112,
                                         LAV_ICON_FOLDER_SM, disp_name, NULL,
                                         idx == g_files->selected);
            } else {
                char sz[12];
                format_file_size(g_files->sizes[idx], sz, sizeof(sz));
                lav_create_list_row(scr, 6, (lv_coord_t)(54 + i * 18), 112,
                                    disp_name, sz, idx == g_files->selected);
            }
        }
        lav_create_scrollbar(scr, 120, 54, 90, g_files->count, visible, g_files->scroll);
    }
    if (g_files->mode == FILES_MODE_CONFIRM_DEL && g_files->count > 0) {
        char msg[48];
        snprintf(msg, sizeof(msg), "Delete %.24s?", g_files->names[g_files->selected]);
        lav_create_dialog(scr, "Delete", msg, "CANCEL", "DEL", 0);
    }
    lav_create_softkeys(scr, "OPEN", "MENU", "BACK");
}

static int files_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    if (!g_files) return 0;
    if (g_files->mode == FILES_MODE_CONFIRM_DEL) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_SOFT_LEFT && g_files->count > 0) {
            const char *name = g_files->names[g_files->selected];
            char full[140];
            int flen = snprintf(full, sizeof(full), "%s/%s",
                                strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd, name);
            if (strcmp(name, "..") == 0 || flen < 0 || (size_t)flen >= sizeof(full)) {
                lavsdk_notify(ctx, "FILES", "Cannot delete");
            } else {
                int rc = g_files->is_dir[g_files->selected] ? rmdir(full) : unlink(full);
                if (rc == 0) {
                    lavsdk_notify(ctx, "FILES", "Deleted");
                    files_reload();
                } else {
                    lavsdk_notify(ctx, "FILES", "Delete failed");
                }
            }
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_files->mode == FILES_MODE_VIEW) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_files->mode == FILES_MODE_MENU) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_LEFT) {
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_DOWN && g_files->menu_sel + 1 < FILES_MENU_COUNT) {
            g_files->menu_sel++;
            if (g_files->menu_sel >= g_files->menu_scroll + 5) g_files->menu_scroll++;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_UP && g_files->menu_sel > 0) {
            g_files->menu_sel--;
            if (g_files->menu_sel < g_files->menu_scroll) g_files->menu_scroll--;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            if (g_files->menu_sel == 0) {
                files_start_prompt(FILES_MODE_PROMPT_MKDIR, "");
            } else if (g_files->menu_sel == 1) {
                files_start_prompt(FILES_MODE_PROMPT_NEWFILE, "");
            } else if (g_files->menu_sel == 2) {
                if (g_files->count > 0 && strcmp(g_files->names[g_files->selected], "..") != 0)
                    files_start_prompt(FILES_MODE_PROMPT_RENAME, g_files->names[g_files->selected]);
                else {
                    lavsdk_notify(ctx, "FILES", "Select an entry");
                    g_files->mode = FILES_MODE_LIST;
                }
            } else if (g_files->menu_sel == 3 || g_files->menu_sel == 4) {
                /* Copy (3) or Cut/Move (4) */
                if (g_files->count > 0 && !g_files->is_dir[g_files->selected] &&
                    strcmp(g_files->names[g_files->selected], "..") != 0) {
                    int clen = snprintf(g_files->clip_path, sizeof(g_files->clip_path), "%s/%s",
                                        strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd,
                                        g_files->names[g_files->selected]);
                    if (clen >= 0 && (size_t)clen < sizeof(g_files->clip_path)) {
                        snprintf(g_files->clip_name, sizeof(g_files->clip_name), "%.31s",
                                 g_files->names[g_files->selected]);
                        g_files->clip_is_move = (g_files->menu_sel == 4) ? 1 : 0;
                        lavsdk_notify(ctx, "FILES", g_files->clip_is_move ? "Cut ready" : "Copied");
                    } else {
                        lavsdk_notify(ctx, "FILES", "Path too long");
                    }
                } else {
                    lavsdk_notify(ctx, "FILES", "Select a file");
                }
                g_files->mode = FILES_MODE_LIST;
            } else if (g_files->menu_sel == 5) {
                /* Paste via streaming copy or rename/fallback */
                if (!g_files->clip_path[0] || !g_files->clip_name[0]) {
                    lavsdk_notify(ctx, "FILES", "Clipboard empty");
                } else {
                    char dst[140];
                    int dlen = snprintf(dst, sizeof(dst), "%s/%s",
                                        strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd,
                                        g_files->clip_name);
                    if (dlen < 0 || (size_t)dlen >= sizeof(dst)) {
                        lavsdk_notify(ctx, "FILES", "Path too long");
                    } else if (strcmp(g_files->clip_path, dst) == 0) {
                        lavsdk_notify(ctx, "FILES", "Same path");
                    } else if (g_files->clip_is_move) {
                        int ok = (rename(g_files->clip_path, dst) == 0);
                        if (!ok && errno == EXDEV) {
                            uint32_t nb = 0;
                            if (lavstore_copy_stream(g_files->clip_path, dst, &nb) == 0) {
                                (void)unlink(g_files->clip_path);
                                ok = 1;
                            }
                        }
                        if (ok) {
                            g_files->clip_path[0] = '\0';
                            g_files->clip_name[0] = '\0';
                            lavsdk_notify(ctx, "FILES", "Moved");
                            files_reload();
                        } else {
                            lavsdk_notify(ctx, "FILES", "Move failed");
                        }
                    } else {
                        uint32_t nb = 0;
                        if (lavstore_copy_stream(g_files->clip_path, dst, &nb) == 0) {
                            lavsdk_notify(ctx, "FILES", "Pasted");
                            files_reload();
                        } else {
                            lavsdk_notify(ctx, "FILES", "Copy failed");
                        }
                    }
                }
                g_files->mode = FILES_MODE_LIST;
            } else if (g_files->menu_sel == 6) {
                files_start_prompt(FILES_MODE_PROMPT_SEARCH, g_files->filter);
            } else if (g_files->menu_sel == 7) {
                g_files->sort_by_size = g_files->sort_by_size ? 0 : 1;
                lavsdk_notify(ctx, "FILES", g_files->sort_by_size ? "Sort: size" : "Sort: name");
                files_reload();
                g_files->mode = FILES_MODE_LIST;
            } else if (g_files->menu_sel == 8) {
                if (g_files->count > 0) files_show_info();
                else g_files->mode = FILES_MODE_LIST;
            } else if (g_files->menu_sel == 9) {
                if (g_files->count > 0 && strcmp(g_files->names[g_files->selected], "..") != 0)
                    g_files->mode = FILES_MODE_CONFIRM_DEL;
                else {
                    lavsdk_notify(ctx, "FILES", "Cannot delete");
                    g_files->mode = FILES_MODE_LIST;
                }
            }
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_files->mode == FILES_MODE_PROMPT_MKDIR ||
        g_files->mode == FILES_MODE_PROMPT_NEWFILE ||
        g_files->mode == FILES_MODE_PROMPT_RENAME ||
        g_files->mode == FILES_MODE_PROMPT_SEARCH) {
        if (key == LAV_KEY_SOFT_RIGHT) {
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            if (g_files->mode == FILES_MODE_PROMPT_SEARCH) {
                snprintf(g_files->filter, sizeof(g_files->filter), "%.23s", g_files->prompt_buf);
                files_reload();
                g_files->mode = FILES_MODE_LIST;
                lavsdk_request_redraw(ctx);
                return 1;
            }
            char target[140];
            int tlen;
            if (!files_valid_name(g_files->prompt_buf)) {
                lavsdk_notify(ctx, "FILES", "Invalid name");
                return 1;
            }
            tlen = snprintf(target, sizeof(target), "%s/%s",
                            strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd,
                            g_files->prompt_buf);
            if (tlen < 0 || (size_t)tlen >= sizeof(target)) {
                lavsdk_notify(ctx, "FILES", "Path too long");
                return 1;
            }
            if (g_files->mode == FILES_MODE_PROMPT_MKDIR) {
                if (mkdir(target, 0755) == 0) {
                    lavsdk_notify(ctx, "FILES", "Folder created");
                    files_reload();
                } else {
                    lavsdk_notify(ctx, "FILES", "mkdir failed");
                }
            } else if (g_files->mode == FILES_MODE_PROMPT_NEWFILE) {
                int fd = open(target, O_WRONLY | O_CREAT | O_EXCL, 0644);
                if (fd >= 0) {
                    close(fd);
                    lavsdk_notify(ctx, "FILES", "File created");
                    files_reload();
                } else {
                    lavsdk_notify(ctx, "FILES", "Create failed");
                }
            } else {
                char oldp[140];
                int olen = snprintf(oldp, sizeof(oldp), "%s/%s",
                                    strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd,
                                    g_files->names[g_files->selected]);
                if (olen >= 0 && (size_t)olen < sizeof(oldp) && rename(oldp, target) == 0) {
                    lavsdk_notify(ctx, "FILES", "Renamed");
                    files_reload();
                } else {
                    lavsdk_notify(ctx, "FILES", "Rename failed");
                }
            }
            g_files->mode = FILES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (lav_textin_handle_key(&g_files->ti, key, ev, now_ms)) {
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (key == LAV_KEY_HASH) {
        g_files->menu_sel = 0;
        g_files->menu_scroll = 0;
        g_files->mode = FILES_MODE_MENU;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_RIGHT && g_files->count > 0) {
        files_show_info();
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_STAR && g_files->count > 0 &&
        strcmp(g_files->names[g_files->selected], "..") != 0) {
        g_files->mode = FILES_MODE_CONFIRM_DEL;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_files->selected + 1 < g_files->count) {
        g_files->selected++;
        if (g_files->selected >= g_files->scroll + 5) g_files->scroll++;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_UP && g_files->selected > 0) {
        g_files->selected--;
        if (g_files->selected < g_files->scroll) g_files->scroll--;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if ((key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) && g_files->count > 0) {
        const char *name = g_files->names[g_files->selected];
        char next[140];
        if (strcmp(name, "..") == 0) {
            char *slash = strrchr(g_files->cwd, '/');
            if (slash && slash != g_files->cwd) *slash = '\0';
            else snprintf(g_files->cwd, sizeof(g_files->cwd), "/");
            files_reload();
        } else if (g_files->is_dir[g_files->selected]) {
            int nlen = snprintf(next, sizeof(next), "%s/%s",
                                strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd, name);
            if (nlen >= 0 && (size_t)nlen < sizeof(g_files->cwd)) {
                memcpy(g_files->cwd, next, (size_t)nlen + 1);
                files_reload();
            } else {
                snprintf(g_files->view_buf, sizeof(g_files->view_buf), "path too long");
                g_files->mode = FILES_MODE_VIEW;
            }
        } else {
            FILE *f;
            size_t n;
            int nlen = snprintf(next, sizeof(next), "%s/%s",
                                strcmp(g_files->cwd, "/") == 0 ? "" : g_files->cwd, name);
            if (nlen < 0 || (size_t)nlen >= sizeof(next)) {
                snprintf(g_files->view_buf, sizeof(g_files->view_buf), "path too long");
            } else {
                f = fopen(next, "r");
                if (!f) {
                    snprintf(g_files->view_buf, sizeof(g_files->view_buf), "open err %d", errno);
                } else {
                    n = fread(g_files->view_buf, 1, sizeof(g_files->view_buf) - 1, f);
                    g_files->view_buf[n] = '\0';
                    fclose(f);
                }
            }
            g_files->mode = FILES_MODE_VIEW;
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

static void files_tick(lav_app_ctx_t *ctx, uint32_t now_ms)
{
    if (!g_files) return;
    if (g_files->mode == FILES_MODE_PROMPT_MKDIR ||
        g_files->mode == FILES_MODE_PROMPT_NEWFILE ||
        g_files->mode == FILES_MODE_PROMPT_RENAME ||
        g_files->mode == FILES_MODE_PROMPT_SEARCH) {
        if (lav_textin_tick(&g_files->ti, now_ms))
            lavsdk_request_redraw(ctx);
    }
}

const lav_app_desc_t g_app_files = {
    .app_id = "lavos.files", .name = "Files", .version = "1.0",
    .icon = LAV_ICON_FILES, .capabilities = LAV_CAP_STORAGE,
    .on_enter = files_enter, .on_exit = files_leave,
    .on_render = files_render, .on_key = files_key, .on_tick = files_tick,
};

/* =========================================================================
 * 2. SYSTEM (real /proc/meminfo, /proc/uptime, kernel release, storage)
 * ========================================================================= */
static void format_mem_kb(uint32_t kb, char *buf, size_t cap, const char **unit_out)
{
    if (kb >= 10240U) {
        snprintf(buf, cap, "%lu.%lu",
                 (unsigned long)(kb / 1024U),
                 (unsigned long)(((kb % 1024U) * 10U) / 1024U));
        if (unit_out) *unit_out = "MiB";
    } else {
        snprintf(buf, cap, "%lu", (unsigned long)kb);
        if (unit_out) *unit_out = "KiB";
    }
}

static void format_uptime(uint32_t secs, char *buf, size_t cap)
{
    if (secs >= 3600U) {
        snprintf(buf, cap, "%luh %02lum",
                 (unsigned long)(secs / 3600U),
                 (unsigned long)((secs % 3600U) / 60U));
    } else if (secs >= 60U) {
        snprintf(buf, cap, "%lum %02lus",
                 (unsigned long)(secs / 60U),
                 (unsigned long)(secs % 60U));
    } else {
        snprintf(buf, cap, "%lus", (unsigned long)secs);
    }
}

static void system_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    char clk[16], mval[16], uval[20], fval[20];
    const char *munit = "KiB";
    const char *mlabel = "MEM AVAIL";
    uint8_t mem_pct = 0;

    lavsettings_format_clock(clk, sizeof(clk), s->time_valid, s->hour, s->minute);
    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "System");

    if (s->mem_valid && s->mem_total_kb > 0) {
        uint32_t primary_kb = s->mem_avail_kb ? s->mem_avail_kb : s->mem_free_kb;
        uint32_t used = (s->mem_total_kb > primary_kb) ? (s->mem_total_kb - primary_kb) : 0;
        mlabel = s->mem_avail_kb ? "MEM AVAIL" : "MEM FREE";
        mem_pct = (uint8_t)((used * 100U) / s->mem_total_kb);
        format_mem_kb(primary_kb, mval, sizeof(mval), &munit);
        snprintf(fval, sizeof(fval), "%luK", (unsigned long)s->mem_free_kb);
    } else {
        snprintf(mval, sizeof(mval), "--");
        snprintf(fval, sizeof(fval), "--");
    }
    lav_create_metric(scr, 6, 42, 116, mlabel, mval, munit);
    lav_create_progress(scr, 6, 76, 116, 5, mem_pct, s->mem_valid);

    if (s->uptime_valid)
        format_uptime(s->uptime_s, uval, sizeof(uval));
    else
        snprintf(uval, sizeof(uval), "--");

    lav_create_list_row(scr, 6, 84,  116, "MemFree", fval, 0);
    lav_create_list_row(scr, 6, 102, 116, "Kernel", s->kernel_release, 0);
    lav_create_list_row(scr, 6, 120, 116, "Uptime", uval, 0);

    lav_create_softkeys(scr, s->env_mode == LAV_ENV_TARGET_SIM ? "SIM" : NULL, NULL, "BACK");
}

const lav_app_desc_t g_app_system = {
    .app_id = "lavos.system", .name = "System", .version = "1.0",
    .icon = LAV_ICON_SYSTEM, .capabilities = LAV_CAP_SYSTEM_INFO,
    .on_render = system_render,
};

/* =========================================================================
 * 3. TERMINAL (interactive /dev/ptmx PTY + ANSI filter + bounded scrollback
 *    with automatic pipe() fallback when /dev/ptmx is unavailable)
 * ========================================================================= */
#define TERM_HISTORY_MAX 8
#define TERM_OUT_CAP 384
typedef struct {
    char cmd[64];
    char out[TERM_OUT_CAP];
    size_t out_len;
    uint8_t esc_state; /* 0=normal, 1=ESC, 2=CSI */
    char hist[TERM_HISTORY_MAX][64];
    int hist_count;
    int hist_idx;
    lav_textin_t ti;
    int pty_fd;
    pid_t child_pid;
    int last_rc;
    int has_rc;
    uint8_t pty_active;
} term_state_t;

static term_state_t *g_term = NULL;

static void term_append_sanitized(const char *src, size_t n)
{
    size_t i;
    if (!g_term) return;
    for (i = 0; i < n; i++) {
        unsigned char c = (unsigned char)src[i];
        if (g_term->esc_state == 1) {
            if (c == '[') g_term->esc_state = 2;
            else g_term->esc_state = 0;
            continue;
        }
        if (g_term->esc_state == 2) {
            if (c >= 0x40 && c <= 0x7E)
                g_term->esc_state = 0;
            continue;
        }
        if (c == 0x1B) { g_term->esc_state = 1; continue; }
        if (c == '\r') continue;
        if (c == '\b' || c == 0x7F) {
            if (g_term->out_len > 0) g_term->out[--g_term->out_len] = '\0';
            continue;
        }
        if (c != '\n' && c != '\t' && (c < 0x20 || c > 0x7E))
            continue;
        if (g_term->out_len >= TERM_OUT_CAP - 1) {
            size_t drop = TERM_OUT_CAP / 3;
            memmove(g_term->out, g_term->out + drop, g_term->out_len - drop);
            g_term->out_len -= drop;
        }
        g_term->out[g_term->out_len++] = (char)c;
    }
    g_term->out[g_term->out_len] = '\0';
}

static void term_pty_close(void)
{
    if (!g_term) return;
    if (g_term->child_pid > 0) {
        if (lav_process_stop_and_reap(g_term->child_pid, 100) != 0)
            g_term->last_rc = -1;
        g_term->child_pid = 0;
    }
    if (g_term->pty_fd >= 0) {
        close(g_term->pty_fd);
        g_term->pty_fd = -1;
    }
    g_term->pty_active = 0;
}

static int term_pty_open(void)
{
    int mfd, unlock = 0, pty_num = 0;
    char slave_path[32];
    pid_t pid;

    mfd = open("/dev/ptmx", O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (mfd < 0)
        return -1;
    if (ioctl(mfd, TIOCSPTLCK, &unlock) != 0 || ioctl(mfd, TIOCGPTN, &pty_num) != 0) {
        close(mfd);
        return -1;
    }
    snprintf(slave_path, sizeof(slave_path), "/dev/pts/%d", pty_num);

    pid = vfork();
    if (pid == 0) {
        int sfd;
        (void)setsid();
        sfd = open(slave_path, O_RDWR);
        if (sfd < 0) _exit(126);
        (void)ioctl(sfd, TIOCSCTTY, 0);
        dup2(sfd, STDIN_FILENO);
        dup2(sfd, STDOUT_FILENO);
        dup2(sfd, STDERR_FILENO);
        if (sfd > STDERR_FILENO) close(sfd);
        close(mfd);
        char *argv[] = { "/bin/sh", NULL };
        execve("/bin/sh", argv, NULL);
        _exit(127);
    }
    if (pid < 0) {
        close(mfd);
        return -1;
    }
    g_term->pty_fd = mfd;
    g_term->child_pid = pid;
    g_term->pty_active = 1;
    return 0;
}

static void term_hist_push(const char *cmd)
{
    if (!g_term || !cmd || !cmd[0]) return;
    if (g_term->hist_count > 0 && strcmp(g_term->hist[g_term->hist_count - 1], cmd) == 0)
        return;
    if (g_term->hist_count < TERM_HISTORY_MAX) {
        size_t len = strlen(cmd);
        if (len >= sizeof(g_term->hist[0])) len = sizeof(g_term->hist[0]) - 1;
        memcpy(g_term->hist[g_term->hist_count], cmd, len);
        g_term->hist[g_term->hist_count][len] = '\0';
        g_term->hist_count++;
    } else {
        int i;
        size_t len = strlen(cmd);
        if (len >= sizeof(g_term->hist[0])) len = sizeof(g_term->hist[0]) - 1;
        for (i = 1; i < TERM_HISTORY_MAX; i++)
            memcpy(g_term->hist[i - 1], g_term->hist[i], sizeof(g_term->hist[0]));
        memcpy(g_term->hist[TERM_HISTORY_MAX - 1], cmd, len);
        g_term->hist[TERM_HISTORY_MAX - 1][len] = '\0';
    }
    g_term->hist_idx = g_term->hist_count;
}

static int term_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_term) {
        g_term = (term_state_t *)calloc(1, sizeof(*g_term));
        if (!g_term)
            return -ENOMEM;
        g_term->pty_fd = -1;
        lav_textin_init(&g_term->ti, g_term->cmd, sizeof(g_term->cmd), LAV_TEXT_MODE_LOWER);
        g_term->hist_idx = 0;
        if (term_pty_open() == 0)
            term_append_sanitized("PTY sh ready. RIGHT=^C\n", 23);
        else
            term_append_sanitized("Ready. OK=run #=mode *=del\n", 27);
    }
    return 0;
}

static void term_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    term_pty_close();
    free(g_term);
    g_term = NULL;
}

static void term_exec_cmd(const char *cmd)
{
    int pfd[2];
    pid_t pid;
    if (!g_term || !cmd || !cmd[0]) return;
    term_hist_push(cmd);

    if (g_term->pty_active && g_term->pty_fd >= 0) {
        size_t len = strlen(cmd);
        (void)write(g_term->pty_fd, cmd, len);
        (void)write(g_term->pty_fd, "\n", 1);
        g_term->cmd[0] = '\0';
        g_term->ti.len = 0;
        return;
    }

    if (pipe(pfd) != 0) {
        snprintf(g_term->out, sizeof(g_term->out), "pipe err %d", errno);
        g_term->out_len = strlen(g_term->out);
        return;
    }
    pid = vfork();
    if (pid == 0) {
        dup2(pfd[1], STDOUT_FILENO);
        dup2(pfd[1], STDERR_FILENO);
        close(pfd[0]);
        close(pfd[1]);
        char *argv[] = { "/bin/sh", "-c", (char *)cmd, NULL };
        execve("/bin/sh", argv, NULL);
        _exit(127);
    } else if (pid > 0) {
        char buf[128];
        int status = 0;
        close(pfd[1]);
        g_term->out_len = 0;
        g_term->out[0] = '\0';
        for (;;) {
            ssize_t n = read(pfd[0], buf, sizeof(buf));
            if (n > 0)
                term_append_sanitized(buf, (size_t)n);
            else if (n < 0 && errno == EINTR)
                continue;
            else
                break;
        }
        close(pfd[0]);
        (void)waitpid(pid, &status, 0);
        g_term->last_rc = WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        g_term->has_rc = 1;
        if (g_term->out_len == 0) {
            snprintf(g_term->out, sizeof(g_term->out), "[rc=%d]", g_term->last_rc);
            g_term->out_len = strlen(g_term->out);
        }
    } else {
        close(pfd[0]);
        close(pfd[1]);
        snprintf(g_term->out, sizeof(g_term->out), "vfork err %d", errno);
        g_term->out_len = strlen(g_term->out);
    }
}

static void term_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char hdr[16];
    if (!g_term) return;
    if (g_term->pty_active)
        snprintf(hdr, sizeof(hdr), "PTY");
    else if (g_term->has_rc)
        snprintf(hdr, sizeof(hdr), "TERM:%d", g_term->last_rc);
    else
        snprintf(hdr, sizeof(hdr), "TERM");

    lav_create_status_bar(scr, 0, hdr, s->bat_valid, s->bat_pct);
    lav_create_divider(scr, 6, 17, 116, 1, p->border);

    lv_obj_t *out = lv_label_create(scr);
    lv_label_set_text(out, g_term->out);
    lv_label_set_long_mode(out, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(out, 116);
    lv_obj_set_height(out, 98);
    lv_obj_set_style_text_font(out, &lv_font_unscii_8, 0);
    lv_obj_set_style_text_color(out, p->fg, 0);
    lv_obj_set_pos(out, 6, 21);

    lav_create_mono_field(scr, 6, 122, 116, 20, g_term->cmd, NULL, 1);
    lav_create_softkeys(scr, "RUN", lav_textin_mode_label(g_term->ti.mode), "BACK");
}

static int term_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    if (!g_term) return 0;
    if (key == LAV_KEY_RIGHT && g_term->pty_active && g_term->pty_fd >= 0) {
        char ctrl_c = 0x03;
        (void)write(g_term->pty_fd, &ctrl_c, 1);
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
        term_exec_cmd(g_term->cmd);
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_UP && g_term->hist_count > 0 && g_term->hist_idx > 0) {
        g_term->hist_idx--;
        memcpy(g_term->cmd, g_term->hist[g_term->hist_idx], sizeof(g_term->cmd));
        g_term->cmd[sizeof(g_term->cmd) - 1] = '\0';
        g_term->ti.len = (int)strlen(g_term->cmd);
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_term->hist_idx < g_term->hist_count) {
        g_term->hist_idx++;
        if (g_term->hist_idx < g_term->hist_count) {
            memcpy(g_term->cmd, g_term->hist[g_term->hist_idx], sizeof(g_term->cmd));
            g_term->cmd[sizeof(g_term->cmd) - 1] = '\0';
        } else {
            g_term->cmd[0] = '\0';
        }
        g_term->ti.len = (int)strlen(g_term->cmd);
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (lav_textin_handle_key(&g_term->ti, key, ev, now_ms)) {
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

static void term_tick(lav_app_ctx_t *ctx, uint32_t now_ms)
{
    int dirty = 0;
    if (!g_term) return;
    if (g_term->pty_active && g_term->pty_fd >= 0) {
        char buf[128];
        ssize_t n;
        while ((n = read(g_term->pty_fd, buf, sizeof(buf))) > 0) {
            term_append_sanitized(buf, (size_t)n);
            dirty = 1;
        }
        if (g_term->child_pid > 0) {
            int status = 0;
            pid_t r = waitpid(g_term->child_pid, &status, WNOHANG);
            if (r == g_term->child_pid) {
                g_term->last_rc = WIFEXITED(status) ? WEXITSTATUS(status) : -1;
                g_term->has_rc = 1;
                g_term->child_pid = 0;
                close(g_term->pty_fd);
                g_term->pty_fd = -1;
                g_term->pty_active = 0;
                term_append_sanitized("[exited]\n", 9);
                dirty = 1;
            }
        }
    }
    if (lav_textin_tick(&g_term->ti, now_ms))
        dirty = 1;
    if (dirty)
        lavsdk_request_redraw(ctx);
}

const lav_app_desc_t g_app_terminal = {
    .app_id = "lavos.terminal", .name = "Terminal", .version = "1.0",
    .icon = LAV_ICON_TERMINAL, .capabilities = LAV_CAP_EXEC,
    .on_enter = term_enter, .on_exit = term_leave,
    .on_render = term_render, .on_key = term_key, .on_tick = term_tick,
};

/* =========================================================================
 * 4. PROCESSES (real /proc/<pid>/comm listing + safe kill confirm dialog)
 * ========================================================================= */
#define PROC_MAX 16
typedef struct {
    int pids[PROC_MAX];
    char names[PROC_MAX][20];
    int count;
    int selected;
    int scroll;
    int confirming;
    int focus_confirm;
} proc_state_t;

static proc_state_t *g_proc = NULL;

static void proc_reload(void)
{
    DIR *d = opendir("/proc");
    struct dirent *de;
    if (!g_proc) {
        if (d) closedir(d);
        return;
    }
    g_proc->count = 0;
    if (!d) return;
    while ((de = readdir(d)) != NULL && g_proc->count < PROC_MAX) {
        int pid = atoi(de->d_name);
        if (pid <= 0) continue;
        char path[48];
        FILE *f;
        snprintf(path, sizeof(path), "/proc/%d/comm", pid);
        f = fopen(path, "r");
        if (!f) continue;
        g_proc->pids[g_proc->count] = pid;
        if (!fgets(g_proc->names[g_proc->count], sizeof(g_proc->names[0]), f))
            snprintf(g_proc->names[g_proc->count], sizeof(g_proc->names[0]), "?");
        else {
            size_t n = strlen(g_proc->names[g_proc->count]);
            if (n > 0 && g_proc->names[g_proc->count][n - 1] == '\n')
                g_proc->names[g_proc->count][n - 1] = '\0';
        }
        fclose(f);
        g_proc->count++;
    }
    closedir(d);
    if (g_proc->selected >= g_proc->count)
        g_proc->selected = g_proc->count > 0 ? g_proc->count - 1 : 0;
    if (g_proc->scroll > g_proc->selected)
        g_proc->scroll = g_proc->selected;
}

static int proc_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_proc) {
        g_proc = (proc_state_t *)calloc(1, sizeof(*g_proc));
        if (!g_proc)
            return -ENOMEM;
    }
    g_proc->confirming = 0;
    proc_reload();
    return 0;
}

static void proc_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    free(g_proc);
    g_proc = NULL;
}

static void proc_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    char clk[16], pidbuf[12];
    int i;
    if (!g_proc) return;
    lavsettings_format_clock(clk, sizeof(clk), s->time_valid, s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Procs");

    if (g_proc->count == 0) {
        lav_create_state_view(scr, 46, 94, "None", "/proc unavailable");
    } else {
        int visible = 5;
        for (i = 0; i < visible && (g_proc->scroll + i) < g_proc->count; i++) {
            int idx = g_proc->scroll + i;
            snprintf(pidbuf, sizeof(pidbuf), "%d", g_proc->pids[idx]);
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 112,
                                g_proc->names[idx], pidbuf, idx == g_proc->selected);
        }
        lav_create_scrollbar(scr, 120, 46, 90, g_proc->count, visible, g_proc->scroll);
    }
    if (g_proc->confirming && g_proc->count > 0) {
        char msg[48];
        snprintf(msg, sizeof(msg), "SIGTERM PID %d?", g_proc->pids[g_proc->selected]);
        lav_create_dialog(scr, "Stop task", msg, "CANCEL", "STOP", g_proc->focus_confirm);
    }
    lav_create_softkeys(scr, "KILL", NULL, "BACK");
}

static int proc_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (!g_proc) return 0;
    if (g_proc->confirming) {
        if (key == LAV_KEY_LEFT) { g_proc->focus_confirm = 0; lavsdk_request_redraw(ctx); return 1; }
        if (key == LAV_KEY_RIGHT) { g_proc->focus_confirm = 1; lavsdk_request_redraw(ctx); return 1; }
        if (key == LAV_KEY_SOFT_RIGHT) { g_proc->confirming = 0; lavsdk_request_redraw(ctx); return 1; }
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            if (g_proc->focus_confirm && g_proc->count > 0) {
                int pid = g_proc->pids[g_proc->selected];
                if (pid <= 1) {
                    lavsdk_notify(ctx, "PROC", "Refused PID 1");
                } else if (pid == (int)getpid()) {
                    lavsdk_notify(ctx, "PROC", "Refused self");
                } else if (kill((pid_t)pid, SIGTERM) == 0) {
                    lavsdk_notify(ctx, "PROC", "SIGTERM sent");
                } else {
                    lavsdk_notify(ctx, "PROC", "kill failed");
                }
                proc_reload();
            }
            g_proc->confirming = 0;
            g_proc->focus_confirm = 0;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_proc->selected + 1 < g_proc->count) {
        g_proc->selected++;
        if (g_proc->selected >= g_proc->scroll + 5) g_proc->scroll++;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_UP && g_proc->selected > 0) {
        g_proc->selected--;
        if (g_proc->selected < g_proc->scroll) g_proc->scroll--;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_SOFT_LEFT && g_proc->count > 0) {
        g_proc->confirming = 1;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_processes = {
    .app_id = "lavos.processes", .name = "Procs", .version = "1.0",
    .icon = LAV_ICON_PROCESSES, .capabilities = LAV_CAP_PROCESSES,
    .on_enter = proc_enter, .on_exit = proc_leave,
    .on_render = proc_render, .on_key = proc_key,
};

/* =========================================================================
 * 5. SETTINGS (User-facing hierarchy with Developer & About sub-pages)
 * ========================================================================= */
typedef enum {
    SET_PAGE_MAIN = 0,
    SET_PAGE_APPEARANCE,
    SET_PAGE_DISPLAY,
    SET_PAGE_STORAGE,
    SET_PAGE_DEV,
    SET_PAGE_ABOUT
} settings_page_t;

static settings_page_t g_settings_page = SET_PAGE_MAIN;
static int g_settings_focus = 0;
static int g_settings_scroll = 0;

static const char *const k_settings_main[] = {
    "Appearance",
    "Display",
    "Storage",
    "System",
    "Developer",
    "About LavOS"
};
#define SETTINGS_MAIN_COUNT 6

static int g_settings_app_focus = 0;

static void settings_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    char clk[16], bufinfo[20];
    lavsettings_format_clock(clk, sizeof(clk), s->time_valid, s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);

    if (g_settings_page == SET_PAGE_MAIN) {
        int i, visible = 5;
        lav_create_header(scr, "Settings");
        for (i = 0; i < visible && (g_settings_scroll + i) < SETTINGS_MAIN_COUNT; i++) {
            int idx = g_settings_scroll + i;
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 112,
                                k_settings_main[idx], ">", idx == g_settings_focus);
        }
        lav_create_scrollbar(scr, 120, 46, 90, SETTINGS_MAIN_COUNT, visible, g_settings_scroll);
        lav_create_softkeys(scr, "OPEN", NULL, "BACK");
    } else if (g_settings_page == SET_PAGE_APPEARANCE) {
        lav_settings_t st;
        char repeat_text[16];
        (void)lavsettings_load(NULL, &st);
        snprintf(repeat_text, sizeof(repeat_text), "%ums",
                 (unsigned)st.key_repeat_ms);
        lav_create_header(scr, "Prefs");
        lav_create_toggle_row(scr, 6, 46, 116, "Paper theme",
                              lavui_theme_current() == LAV_THEME_PAPER, g_settings_app_focus == 0);
        lav_create_toggle_row(scr, 6, 66, 116, "24h clock",
                              st.clock_24h != 0, g_settings_app_focus == 1);
        lav_create_list_row(scr, 6, 86, 116, "Key repeat", repeat_text,
                            g_settings_app_focus == 2);
        lav_create_list_row(scr, 6, 106, 116, "Reset defaults", "!",
                            g_settings_app_focus == 3);
        lav_create_softkeys(scr, g_settings_app_focus == 2 ? "- / +" : "SET",
                            NULL, "BACK");
    } else if (g_settings_page == SET_PAGE_DISPLAY) {
        lav_create_header(scr, "Display");
        lav_create_list_row(scr, 6, 46, 116, "Resolution", "128x160", 0);
        lav_create_list_row(scr, 6, 64, 116, "Format", "RGB565", 0);
        lav_create_list_row(scr, 6, 82, 116, "Backlight", "HW N/A", 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
    } else if (g_settings_page == SET_PAGE_STORAGE) {
        lavstore_info_t store;
        char stotal[20], sfree[20];
        lavstore_probe(&store);
        lav_create_header(scr, "Storage");
        if (s->storage_valid && s->storage_total_kb > 0) {
            snprintf(stotal, sizeof(stotal), "%lu KiB", (unsigned long)s->storage_total_kb);
            snprintf(sfree, sizeof(sfree), "%lu KiB", (unsigned long)s->storage_free_kb);
        } else {
            snprintf(stotal, sizeof(stotal), "RAM");
            snprintf(sfree, sizeof(sfree), "--");
        }
        lav_create_list_row(scr, 6, 46, 116, "Data tier", lavstore_tier_label(&store), 0);
        lav_create_list_row(scr, 6, 64, 116, "NOR /apps",
                            s->nor_apps_present ? (s->nor_apps_ro ? "RO" : "RW") : "none", 0);
        lav_create_list_row(scr, 6, 82, 116, "SD card",
                            s->sd_present ? (s->sd_rw ? "RW" : "RO") : "none", 0);
        lav_create_list_row(scr, 6, 100, 116, "Root cap", stotal, 0);
        lav_create_list_row(scr, 6, 118, 116, "Persist", store.persistent ? "Yes" : "No (RAM)", 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
    } else if (g_settings_page == SET_PAGE_DEV) {
        char heapinfo[20];
        const char *env_str = s->env_mode == LAV_ENV_TARGET_SIM ? "SIM" :
                              (s->env_mode == LAV_ENV_HOST ? "HOST" : "NATIVE");
        snprintf(bufinfo, sizeof(bufinfo), "%d rows", LAVUI_DRAW_BUF_ROWS);
        snprintf(heapinfo, sizeof(heapinfo), "%u KiB", (unsigned)(LV_MEM_SIZE / 1024U));
        lav_create_header(scr, "Developer");
        lav_create_list_row(scr, 6, 46, 116, "Env mode", env_str, 0);
        lav_create_list_row(scr, 6, 64, 116, "Draw buf", bufinfo, 0);
        lav_create_list_row(scr, 6, 82, 116, "LVGL heap", heapinfo, 0);
        lav_create_list_row(scr, 6, 100, 116, "Apps", "10 built-in", 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
    } else {
        lav_create_header(scr, "About");
        lav_create_list_row(scr, 6, 46, 116, "OS", "LavOS", 0);
        lav_create_list_row(scr, 6, 64, 116, "Kernel", s->kernel_release, 0);
        lav_create_list_row(scr, 6, 82, 116, "LVGL", "8.3.11", 0);
        lav_create_list_row(scr, 6, 100, 116, "SDK", LAVSDK_VERSION_STR, 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
    }
}

static int settings_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (g_settings_page != SET_PAGE_MAIN) {
        if (key == LAV_KEY_SOFT_RIGHT) {
            g_settings_page = SET_PAGE_MAIN;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (g_settings_page == SET_PAGE_APPEARANCE) {
            if (key == LAV_KEY_DOWN && g_settings_app_focus < 3) {
                g_settings_app_focus++;
                lavsdk_request_redraw(ctx);
                return 1;
            }
            if (key == LAV_KEY_UP && g_settings_app_focus > 0) {
                g_settings_app_focus--;
                lavsdk_request_redraw(ctx);
                return 1;
            }
            if (g_settings_app_focus == 2 &&
                (key == LAV_KEY_LEFT || key == LAV_KEY_RIGHT ||
                 key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT)) {
                lav_settings_t st;
                int repeat_ms;
                (void)lavsettings_load(NULL, &st);
                repeat_ms = (int)st.key_repeat_ms;
                if (key == LAV_KEY_LEFT)
                    repeat_ms -= 50;
                else
                    repeat_ms += 50;
                if (repeat_ms < 150) repeat_ms = 150;
                if (repeat_ms > 1000) repeat_ms = 1000;
                st.key_repeat_ms = (uint16_t)repeat_ms;
                if (lavsettings_save(NULL, &st) == 0)
                    lavshell_set_key_repeat_ms(st.key_repeat_ms);
                else
                    lavsdk_notify(ctx, "SET", "Repeat save failed");
                lavsdk_request_redraw(ctx);
                return 1;
            }
            if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
                lav_settings_t st;
                if (g_settings_app_focus == 0) {
                    int paper = (lavui_theme_current() != LAV_THEME_PAPER);
                    (void)lavsettings_load(NULL, &st);
                    st.paper_theme = paper;
                    if (lavsettings_save(NULL, &st) == 0)
                        lavui_theme_set(paper ? LAV_THEME_PAPER : LAV_THEME_OBSIDIAN);
                    else
                        lavsdk_notify(ctx, "SET", "Theme save failed");
                } else if (g_settings_app_focus == 1) {
                    (void)lavsettings_load(NULL, &st);
                    st.clock_24h = st.clock_24h ? 0 : 1;
                    if (lavsettings_save(NULL, &st) != 0)
                        lavsdk_notify(ctx, "SET", "Clock save failed");
                } else {
                    if (lavsettings_reset(NULL, &st) == 0) {
                        lavui_theme_set(LAV_THEME_OBSIDIAN);
                        lavshell_set_key_repeat_ms(st.key_repeat_ms);
                        lavsdk_notify(ctx, "SET", "Defaults restored");
                    } else {
                        lavsdk_notify(ctx, "SET", "Reset failed (RO?)");
                    }
                }
                lavsdk_request_redraw(ctx);
                return 1;
            }
        }
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_settings_focus + 1 < SETTINGS_MAIN_COUNT) {
        g_settings_focus++;
        if (g_settings_focus >= g_settings_scroll + 5) g_settings_scroll++;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_UP && g_settings_focus > 0) {
        g_settings_focus--;
        if (g_settings_focus < g_settings_scroll) g_settings_scroll--;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
        switch (g_settings_focus) {
        case 0: g_settings_page = SET_PAGE_APPEARANCE; break;
        case 1: g_settings_page = SET_PAGE_DISPLAY; break;
        case 2: g_settings_page = SET_PAGE_STORAGE; break;
        case 3: lavshell_launch_app_by_id("lavos.system"); return 1;
        case 4: g_settings_page = SET_PAGE_DEV; break;
        case 5: g_settings_page = SET_PAGE_ABOUT; break;
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_settings = {
    .app_id = "lavos.settings", .name = "Settings", .version = "1.1",
    .icon = LAV_ICON_SETTINGS, .capabilities = LAV_CAP_SETTINGS,
    .on_render = settings_render, .on_key = settings_key,
};

/* =========================================================================
 * 6. NOTES (multi-document browser + editor, atomic save, lazy BSS)
 * ========================================================================= */
#define NOTES_MAX_DOCS 12
typedef enum {
    NOTES_MODE_LIST = 0,
    NOTES_MODE_EDIT,
    NOTES_MODE_NEW_PROMPT,
    NOTES_MODE_CONFIRM_DEL,
    NOTES_MODE_CONFIRM_DISCARD,
} notes_mode_t;

typedef struct {
    char names[NOTES_MAX_DOCS][28];
    int count;
    int selected;
    int scroll;
    char active_name[28];
    char text[192];
    char prompt_buf[24];
    lav_textin_t ti;
    int dirty;
    notes_mode_t mode;
} notes_state_t;

static notes_state_t *g_notes = NULL;

static const char *notes_dir_path(void)
{
    static char s_dir[128];
    const char *p = getenv("LAVOS_NOTES_DIR");
    if (p && p[0])
        return p;
    if (lavstore_dir("notes", s_dir, sizeof(s_dir)) == 0)
        return s_dir;
    return "/tmp/lavos_notes";
}

static int notes_valid_name(const char *name)
{
    if (!name || !name[0]) return 0;
    if (strcmp(name, ".") == 0 || strcmp(name, "..") == 0) return 0;
    if (strchr(name, '/') != NULL) return 0;
    return 1;
}

static void notes_reload(void)
{
    DIR *d;
    struct dirent *de;
    const char *dir = notes_dir_path();
    if (!g_notes) return;
    (void)mkdir(dir, 0755);
    g_notes->count = 0;
    d = opendir(dir);
    if (!d) return;
    while ((de = readdir(d)) != NULL && g_notes->count < NOTES_MAX_DOCS) {
        if (de->d_name[0] == '.') continue;
        snprintf(g_notes->names[g_notes->count], sizeof(g_notes->names[0]), "%.27s", de->d_name);
        g_notes->count++;
    }
    closedir(d);
    if (g_notes->selected >= g_notes->count)
        g_notes->selected = g_notes->count > 0 ? g_notes->count - 1 : 0;
}

static int notes_load_doc(const char *name)
{
    char full[140];
    FILE *f;
    int flen = snprintf(full, sizeof(full), "%s/%s", notes_dir_path(), name);
    if (flen < 0 || (size_t)flen >= sizeof(full)) return -1;
    snprintf(g_notes->active_name, sizeof(g_notes->active_name), "%.27s", name);
    lav_textin_init(&g_notes->ti, g_notes->text, sizeof(g_notes->text), LAV_TEXT_MODE_LOWER);
    f = fopen(full, "r");
    if (f) {
        char tmp[192];
        size_t n = fread(tmp, 1, sizeof(tmp) - 1, f);
        tmp[n] = '\0';
        fclose(f);
        lav_textin_set_text(&g_notes->ti, tmp);
    } else {
        lav_textin_set_text(&g_notes->ti, "");
    }
    g_notes->dirty = 0;
    g_notes->mode = NOTES_MODE_EDIT;
    return 0;
}

static int notes_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_notes) {
        g_notes = (notes_state_t *)calloc(1, sizeof(*g_notes));
        if (!g_notes)
            return -ENOMEM;
    }
    g_notes->mode = NOTES_MODE_LIST;
    g_notes->dirty = 0;
    notes_reload();
    return 0;
}

static void notes_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    free(g_notes);
    g_notes = NULL;
}

static void notes_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    int i, visible = 5;
    if (!g_notes) return;

    if (g_notes->mode == NOTES_MODE_LIST || g_notes->mode == NOTES_MODE_CONFIRM_DEL) {
        char clk[16];
        lavsettings_format_clock(clk, sizeof(clk), s->time_valid, s->hour, s->minute);
        lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
        lav_create_header(scr, "Notes");
        if (g_notes->count == 0) {
            lav_create_state_view(scr, 48, 86, "No notes", "Press # to create.");
        } else {
            for (i = 0; i < visible && (g_notes->scroll + i) < g_notes->count; i++) {
                int idx = g_notes->scroll + i;
                lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 112,
                                    g_notes->names[idx], ">", idx == g_notes->selected);
            }
            lav_create_scrollbar(scr, 120, 46, 90, g_notes->count, visible, g_notes->scroll);
        }
        if (g_notes->mode == NOTES_MODE_CONFIRM_DEL && g_notes->count > 0) {
            char msg[48];
            snprintf(msg, sizeof(msg), "Delete %.24s?", g_notes->names[g_notes->selected]);
            lav_create_dialog(scr, "Delete", msg, "CANCEL", "DEL", 0);
        }
        lav_create_softkeys(scr, g_notes->count ? "OPEN" : "NEW", "NEW", "BACK");
        return;
    }

    if (g_notes->mode == NOTES_MODE_NEW_PROMPT) {
        lav_create_status_bar(scr, 0, "NEW", s->bat_valid, s->bat_pct);
        lav_create_header(scr, "New Note");
        lv_obj_t *lbl = lv_label_create(scr);
        lv_label_set_text(lbl, "Note name:");
        lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(lbl, p->fg_secondary, 0);
        lv_obj_set_pos(lbl, 6, 48);
        lav_create_mono_field(scr, 6, 64, 116, 22, g_notes->prompt_buf, NULL, 1);
        lav_create_softkeys(scr, "OK", lav_textin_mode_label(g_notes->ti.mode), "BACK");
        return;
    }

    {
        char disp[196];
        snprintf(disp, sizeof(disp), "%s_", g_notes->text);
        lav_create_status_bar(scr, 0, g_notes->dirty ? "NOTE*" : "NOTE", s->bat_valid, s->bat_pct);
        lav_create_header(scr, g_notes->active_name[0] ? g_notes->active_name : "Notes");
        lav_create_text_field(scr, 6, 46, 116, 94, disp, NULL, 1);
        if (g_notes->mode == NOTES_MODE_CONFIRM_DISCARD) {
            lav_create_dialog(scr, "Unsaved", "Discard note changes?", "KEEP", "DROP", 0);
        }
        lav_create_softkeys(scr, "SAVE", lav_textin_mode_label(g_notes->ti.mode), "BACK");
    }
}

static int notes_save_active(void)
{
    char path[140];
    int plen = snprintf(path, sizeof(path), "%s/%s", notes_dir_path(), g_notes->active_name);
    if (plen < 0 || (size_t)plen >= sizeof(path))
        return 0;
    return lavstore_write_atomic(path, g_notes->text, strlen(g_notes->text)) == 0;
}

static int notes_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    if (!g_notes) return 0;
    if (g_notes->mode == NOTES_MODE_CONFIRM_DEL) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_notes->mode = NOTES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_SOFT_LEFT && g_notes->count > 0) {
            char full[140];
            int flen = snprintf(full, sizeof(full), "%s/%s",
                                notes_dir_path(), g_notes->names[g_notes->selected]);
            if (flen >= 0 && (size_t)flen < sizeof(full) && unlink(full) == 0) {
                lavsdk_notify(ctx, "NOTES", "Deleted");
                notes_reload();
            } else {
                lavsdk_notify(ctx, "NOTES", "Delete failed");
            }
            g_notes->mode = NOTES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_notes->mode == NOTES_MODE_CONFIRM_DISCARD) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_notes->mode = NOTES_MODE_EDIT;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_SOFT_LEFT) {
            g_notes->dirty = 0;
            g_notes->mode = NOTES_MODE_LIST;
            notes_reload();
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_notes->mode == NOTES_MODE_NEW_PROMPT) {
        if (key == LAV_KEY_SOFT_RIGHT) {
            g_notes->mode = NOTES_MODE_LIST;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            char fname[28];
            if (!notes_valid_name(g_notes->prompt_buf)) {
                lavsdk_notify(ctx, "NOTES", "Invalid name");
                return 1;
            }
            if (strstr(g_notes->prompt_buf, ".txt") == NULL)
                snprintf(fname, sizeof(fname), "%.23s.txt", g_notes->prompt_buf);
            else
                snprintf(fname, sizeof(fname), "%.27s", g_notes->prompt_buf);
            if (notes_load_doc(fname) == 0) {
                g_notes->dirty = 1;
            } else {
                lavsdk_notify(ctx, "NOTES", "Open failed");
                g_notes->mode = NOTES_MODE_LIST;
            }
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (lav_textin_handle_key(&g_notes->ti, key, ev, now_ms)) {
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 1;
    }
    if (g_notes->mode == NOTES_MODE_LIST) {
        if (key == LAV_KEY_DOWN && g_notes->selected + 1 < g_notes->count) {
            g_notes->selected++;
            if (g_notes->selected >= g_notes->scroll + 5) g_notes->scroll++;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_UP && g_notes->selected > 0) {
            g_notes->selected--;
            if (g_notes->selected < g_notes->scroll) g_notes->scroll--;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_HASH || (g_notes->count == 0 && (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT))) {
            g_notes->prompt_buf[0] = '\0';
            lav_textin_init(&g_notes->ti, g_notes->prompt_buf, sizeof(g_notes->prompt_buf), LAV_TEXT_MODE_LOWER);
            g_notes->mode = NOTES_MODE_NEW_PROMPT;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_STAR && g_notes->count > 0) {
            g_notes->mode = NOTES_MODE_CONFIRM_DEL;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if ((key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) && g_notes->count > 0) {
            notes_load_doc(g_notes->names[g_notes->selected]);
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 0;
    }
    /* NOTES_MODE_EDIT */
    if (key == LAV_KEY_SOFT_LEFT) {
        if (notes_save_active()) {
            g_notes->dirty = 0;
            lavsdk_notify(ctx, "NOTES", "Note saved");
        } else {
            lavsdk_notify(ctx, "NOTES", "Save failed (RO?)");
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_SOFT_RIGHT) {
        if (g_notes->dirty) {
            g_notes->mode = NOTES_MODE_CONFIRM_DISCARD;
        } else {
            g_notes->mode = NOTES_MODE_LIST;
            notes_reload();
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (lav_textin_handle_key(&g_notes->ti, key, ev, now_ms)) {
        g_notes->dirty = 1;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

static void notes_tick(lav_app_ctx_t *ctx, uint32_t now_ms)
{
    if (!g_notes) return;
    if (g_notes->mode == NOTES_MODE_EDIT || g_notes->mode == NOTES_MODE_NEW_PROMPT) {
        if (lav_textin_tick(&g_notes->ti, now_ms))
            lavsdk_request_redraw(ctx);
    }
}

const lav_app_desc_t g_app_notes = {
    .app_id = "lavos.notes", .name = "Notes", .version = "1.1",
    .icon = LAV_ICON_NOTES, .capabilities = LAV_CAP_STORAGE,
    .on_enter = notes_enter, .on_exit = notes_leave,
    .on_render = notes_render, .on_key = notes_key, .on_tick = notes_tick,
};
