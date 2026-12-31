# SPDX-License-Identifier: GPL-2.0-only
# LavShell unified build: headless CI, desktop SDL2 simulator, and ARMv5TEJ bFLT.

ROOT     := $(abspath ../..)
LVGL_DIR := $(ROOT)/build/deps/lvgl-8.3.11
OUT_DIR  := $(ROOT)/build/out
OBJ_HOST := $(ROOT)/build/obj-lavshell-host
OBJ_SIM  := $(ROOT)/build/obj-lavshell-sim
OBJ_ARM  := $(ROOT)/build/obj-lavshell-arm

DRAW_BUF_ROWS ?= 40
STACK_SIZE    ?= 16384
LV_MEM_SIZE   ?= 32768
LAVOS_COMPACT_FONTS ?= 0

SYSROOT  ?= $(ROOT)/build/toolchain-nommu/sysroot
CROSS    ?= arm-none-eabi-

INCLUDES := \
	-I$(ROOT)/userspace/lavui \
	-I$(ROOT)/userspace/lavui/include \
	-I$(ROOT)/userspace/lavsdk/include \
	-I$(ROOT)/userspace/lavshell/include \
	-I$(LVGL_DIR)

COMMON_DEFS := \
	-DLV_CONF_INCLUDE_SIMPLE \
	-DLAVUI_DRAW_BUF_ROWS=$(DRAW_BUF_ROWS) \
	-DLV_MEM_SIZE=$(LV_MEM_SIZE)
ifeq ($(LAVOS_COMPACT_FONTS),1)
COMMON_DEFS += -DLAVOS_COMPACT_FONTS
endif

# Minimal LVGL source set (core, draw + sw only, font, hal, misc, widgets, flex)
LVGL_SRCS := $(shell find $(LVGL_DIR)/src/core \
	$(LVGL_DIR)/src/draw/sw \
	$(LVGL_DIR)/src/font \
	$(LVGL_DIR)/src/hal \
	$(LVGL_DIR)/src/misc \
	$(LVGL_DIR)/src/widgets \
	$(LVGL_DIR)/src/extra/layouts/flex \
	$(LVGL_DIR)/src/extra/lv_extra.c \
	-name '*.c' | sort) $(wildcard $(LVGL_DIR)/src/draw/*.c)

APP_SRCS := \
	$(ROOT)/userspace/lavui/src/lavui_theme.c \
	$(ROOT)/userspace/lavui/src/lavui_icons.c \
	$(ROOT)/userspace/lavui/src/lavui_widgets.c \
	$(ROOT)/userspace/lavui/src/lavui_textin.c \
	$(ROOT)/userspace/lavsdk/src/lavsdk_manifest.c \
	$(ROOT)/userspace/lavshell/src/lavchild.c \
	$(ROOT)/userspace/lavshell/src/lavshell_shell.c \
	$(ROOT)/userspace/lavshell/src/lavshell_apps.c \
	$(ROOT)/userspace/lavshell/src/lavcalc.c \
	$(ROOT)/userspace/lavshell/src/lavstore.c \
	$(ROOT)/userspace/lavshell/src/lavsettings.c \
	$(ROOT)/userspace/lavshell/src/lavshell_apps_ext.c \
	$(ROOT)/userspace/lavshell/src/lavshell_main.c

HEADLESS_PAL_SRCS := \
	$(ROOT)/userspace/lavui/src/pal_headless.c \
	$(ROOT)/userspace/lavui/src/pal_linux_sys.c

SIM_PAL_SRCS := \
	$(ROOT)/userspace/lavui/src/pal_sdl.c \
	$(ROOT)/userspace/lavui/src/pal_linux_sys.c

TARGET_PAL_SRCS := \
	$(ROOT)/userspace/lavui/src/pal_linux_fb.c \
	$(ROOT)/userspace/lavui/src/pal_linux_kpd.c \
	$(ROOT)/userspace/lavui/src/pal_linux_time.c \
	$(ROOT)/userspace/lavui/src/pal_linux_sys.c

.PHONY: all headless sim bflt bflt-pic-xip check-child clean FORCE

CHILD_TEST := $(ROOT)/build/out/lavshell-tests/lavchild-test

# These artifacts depend on make-variable compiler profiles. Re-enter each
# recipe so its internal CFLAGS signature can detect changes to those profiles.
FORCE:

check-child: $(CHILD_TEST)
	$(CHILD_TEST)

$(CHILD_TEST): $(ROOT)/userspace/lavshell/src/lavchild.c \
		$(ROOT)/userspace/lavshell/include/lavchild.h \
		$(ROOT)/userspace/lavshell/tests/lavchild_test.c
	@mkdir -p $(dir $@)
	$(CC) -O2 -std=c11 -Wall -Wextra -Werror \
		-I$(ROOT)/userspace/lavshell/include \
		$(ROOT)/userspace/lavshell/src/lavchild.c \
		$(ROOT)/userspace/lavshell/tests/lavchild_test.c -o $@

all: headless sim

# Target simulation mode by default for host/headless so host RAM is never mistaken for MT6261.
SIM_ENV_DEF ?= -DLAVOS_ENV_TARGET_SIM

headless: $(OUT_DIR)/lavshell-headless

$(OUT_DIR)/lavshell-headless: $(APP_SRCS) $(HEADLESS_PAL_SRCS) FORCE
	@mkdir -p $(OUT_DIR) $(OBJ_HOST)
	$(CC) -O2 -Wall -Wno-unused-function -DLAVOS_HEADLESS_MODE $(SIM_ENV_DEF) $(COMMON_DEFS) $(INCLUDES) \
		$(APP_SRCS) $(HEADLESS_PAL_SRCS) $(LVGL_SRCS) -lm -o $@
	@echo "Built $@"

sim: $(OUT_DIR)/lavshell-sim

$(OUT_DIR)/lavshell-sim: $(APP_SRCS) $(SIM_PAL_SRCS) FORCE
	@mkdir -p $(OUT_DIR) $(OBJ_SIM)
	$(CC) -O2 -Wall -Wno-unused-function $(SIM_ENV_DEF) $(COMMON_DEFS) $(INCLUDES) \
		$(shell sdl2-config --cflags) \
		$(APP_SRCS) $(SIM_PAL_SRCS) $(LVGL_SRCS) \
		$(shell sdl2-config --libs) -lm -o $@
	@echo "Built $@"

bflt: $(OUT_DIR)/lavshell.bflt

$(OUT_DIR)/lavshell.bflt: $(APP_SRCS) $(TARGET_PAL_SRCS) $(LVGL_SRCS) $(ROOT)/tools/mt6261/userspace/lavos_ehabi_stubs.S $(wildcard $(LVGL_DIR)/lvgl.h $(LVGL_DIR)/lv_conf.h $(LVGL_DIR)/src/*.h $(ROOT)/userspace/lavui/include/*.h $(ROOT)/userspace/lavshell/include/*.h $(ROOT)/userspace/lavsdk/include/*.h) FORCE
	@mkdir -p $(OUT_DIR) $(OBJ_ARM)
	@set -e; \
	LIBGCC="$$($(CROSS)gcc -march=armv5te -marm -msoft-float -print-libgcc-file-name)"; \
	INC_GCC="$$($(CROSS)gcc -print-file-name=include)"; \
	CFLAGS="-march=armv5te -marm -msoft-float -Os -ffreestanding -nostdinc -isystem $(SYSROOT)/usr/include -isystem $$INC_GCC -fno-stack-protector -fno-pic -fno-pie -mno-thumb-interwork -ffunction-sections -fdata-sections $(COMMON_DEFS) $(INCLUDES)"; \
	STAMP="$(OBJ_ARM)/.cflags.stamp"; \
	FLAGS_SIG="$$(printf '%s' "$$CFLAGS" | md5sum | cut -d' ' -f1)"; \
	REBUILD_ALL=0; \
	if [ ! -f "$$STAMP" ] || [ "$$(cat "$$STAMP")" != "$$FLAGS_SIG" ]; then \
		REBUILD_ALL=1; \
	fi; \
	OBJS=""; \
	for src in $(APP_SRCS) $(TARGET_PAL_SRCS) $(LVGL_SRCS); do \
		obj="$(OBJ_ARM)/$$(echo $$src | md5sum | cut -d' ' -f1).o"; \
		if [ "$$REBUILD_ALL" = "1" ] || [ ! -f "$$obj" ] || [ "$$src" -nt "$$obj" ]; then \
			$(CROSS)gcc $$CFLAGS -c "$$src" -o "$$obj"; \
		fi; \
		OBJS="$$OBJS $$obj"; \
	done; \
	printf '%s' "$$FLAGS_SIG" > "$$STAMP"; \
	$(CROSS)as -march=armv5te -o $(OBJ_ARM)/lavos_crt0.o $(ROOT)/tools/mt6261/userspace/lavos_crt0.S; \
	$(CROSS)as -march=armv5te -o $(OBJ_ARM)/lavos_ehabi_stubs.o $(ROOT)/tools/mt6261/userspace/lavos_ehabi_stubs.S; \
	$(CROSS)ld -q --gc-sections -T $(ROOT)/tools/mt6261/bflt.ld \
		-o $(OBJ_ARM)/lavshell.elf $(OBJ_ARM)/lavos_crt0.o $(OBJ_ARM)/lavos_ehabi_stubs.o $$OBJS \
		--start-group $(SYSROOT)/usr/lib/libc.a "$$LIBGCC" --end-group; \
	$(CROSS)size $(OBJ_ARM)/lavshell.elf; \
	python3 $(ROOT)/tools/mt6261/elf2bflt.py $(OBJ_ARM)/lavshell.elf $@ --stack-size $(STACK_SIZE); \
	python3 $(ROOT)/tools/mt6261/audit_bflt.py $@ --max-ram-bytes 1048576 --min-stack-bytes $(STACK_SIZE); \
	python3 $(ROOT)/tools/mt6261/audit_armv5te_bflt.py $(OBJ_ARM)/lavshell.elf --bflt $@

PIC_SYSROOT ?= $(ROOT)/build/toolchain-nommu/pic-profile/sysroot
OBJ_ARM_PIC ?= $(ROOT)/build/obj-lavshell-arm-pic

bflt-pic-xip: $(OUT_DIR)/lavshell-pic-xip.bflt

$(OUT_DIR)/lavshell-pic-xip.bflt: $(APP_SRCS) $(TARGET_PAL_SRCS) $(LVGL_SRCS) $(ROOT)/tools/mt6261/userspace/lavos_ehabi_stubs.S $(wildcard $(LVGL_DIR)/lvgl.h $(LVGL_DIR)/lv_conf.h $(LVGL_DIR)/src/*.h $(ROOT)/userspace/lavui/include/*.h $(ROOT)/userspace/lavshell/include/*.h $(ROOT)/userspace/lavsdk/include/*.h) FORCE
	@mkdir -p $(OUT_DIR) $(OBJ_ARM_PIC)
	@set -e; \
	LIBGCC="$$($(CROSS)gcc -march=armv5te -marm -msoft-float -print-libgcc-file-name)"; \
	INC_GCC="$$($(CROSS)gcc -print-file-name=include)"; \
	CFLAGS="-march=armv5te -marm -msoft-float -Os -ffreestanding -nostdinc -isystem $(PIC_SYSROOT)/usr/include -isystem $(SYSROOT)/usr/include -isystem $$INC_GCC -fno-stack-protector -fPIC -fno-unwind-tables -fno-asynchronous-unwind-tables -mno-pic-data-is-text-relative -msingle-pic-base -mpic-register=r10 -mno-thumb-interwork -ffunction-sections -fdata-sections $(COMMON_DEFS) $(INCLUDES)"; \
	STAMP="$(OBJ_ARM_PIC)/.cflags.stamp"; \
	FLAGS_SIG="$$(printf '%s' "$$CFLAGS" | md5sum | cut -d' ' -f1)"; \
	REBUILD_ALL=0; \
	if [ ! -f "$$STAMP" ] || [ "$$(cat "$$STAMP")" != "$$FLAGS_SIG" ]; then \
		REBUILD_ALL=1; \
	fi; \
	OBJS=""; \
	for src in $(APP_SRCS) $(TARGET_PAL_SRCS) $(LVGL_SRCS); do \
		obj="$(OBJ_ARM_PIC)/$$(echo $$src | md5sum | cut -d' ' -f1).o"; \
		if [ "$$REBUILD_ALL" = "1" ] || [ ! -f "$$obj" ] || [ "$$src" -nt "$$obj" ]; then \
			$(CROSS)gcc $$CFLAGS -c "$$src" -o "$$obj"; \
		fi; \
		OBJS="$$OBJS $$obj"; \
	done; \
	printf '%s' "$$FLAGS_SIG" > "$$STAMP"; \
	$(CROSS)as -march=armv5te -o $(OBJ_ARM_PIC)/lavos_crt0_pic.o $(ROOT)/tools/mt6261/userspace/lavos_crt0_pic.S; \
	$(CROSS)as -march=armv5te -o $(OBJ_ARM_PIC)/lavos_ehabi_stubs.o $(ROOT)/tools/mt6261/userspace/lavos_ehabi_stubs.S; \
	$(CROSS)ld -q --gc-sections -T $(ROOT)/tools/mt6261/bflt_pic.ld \
		-o $(OBJ_ARM_PIC)/lavshell_pic.elf $(OBJ_ARM_PIC)/lavos_crt0_pic.o $(OBJ_ARM_PIC)/lavos_ehabi_stubs.o $$OBJS \
		--start-group $(PIC_SYSROOT)/usr/lib/libc.a "$$LIBGCC" --end-group; \
	$(CROSS)size $(OBJ_ARM_PIC)/lavshell_pic.elf; \
	python3 $(ROOT)/tools/mt6261/elf2bflt.py $(OBJ_ARM_PIC)/lavshell_pic.elf $@ --stack-size $(STACK_SIZE) --xip --gotpic; \
	python3 $(ROOT)/tools/mt6261/audit_bflt.py $@ --max-ram-bytes 1048576 --min-stack-bytes $(STACK_SIZE); \
	python3 $(ROOT)/tools/mt6261/audit_armv5te_bflt.py $(OBJ_ARM_PIC)/lavshell_pic.elf --bflt $@

clean:
	rm -rf $(OBJ_HOST) $(OBJ_SIM) $(OBJ_ARM) $(OUT_DIR)/lavshell-headless $(OUT_DIR)/lavshell-sim $(OUT_DIR)/lavshell.bflt
