ARCH ?= arm
CONFIG ?= configs/at91x40_minimal_defconfig
MT6261_BUILD_DIR ?= $(CURDIR)/build/out/mt6261
MT6261_INITRAMFS_LIST ?=
MT6261_GUI_BUILD_DIR ?= $(CURDIR)/build/out/mt6261-lavos-gui-dev
MT6261_GUI_USER_DIR ?= $(MT6261_GUI_BUILD_DIR)/gui-userspace
MT6261_SYSROOT ?= $(CURDIR)/build/toolchain-nommu/sysroot
GUI_DRAW_BUF_ROWS ?= 10
GUI_LV_MEM_SIZE ?= 24576
GUI_STACK_SIZE ?= 16384
CROSS_COMPILE ?= arm-none-eabi-
JOBS ?= 4
KERNEL_SRC ?= $(CURDIR)/build/linux-3.18.140
PREPARED_SRC ?= $(CURDIR)/build/prepared/linux-3.18.140
BUILD_DIR ?= $(CURDIR)/build/out/at91x40-reference

KBUILD_ENV = env LC_ALL=C TZ=UTC KBUILD_BUILD_USER=builder \
	KBUILD_BUILD_HOST=mt6261-build \
	KBUILD_BUILD_TIMESTAMP='2026-12-23 00:00:00 UTC' \
	KBUILD_BUILD_VERSION=1 KCONFIG_NOTIMESTAMP=1
KERNEL_MAKE = $(KBUILD_ENV) HOSTCC=gcc HOSTCXX=g++ $(MAKE) -C "$(PREPARED_SRC)" \
	O="$(abspath $(BUILD_DIR))" ARCH="$(ARCH)" \
	CROSS_COMPILE="$(CROSS_COMPILE)"

.PHONY: help kernel-source check-env prepare-kernel reference-config fetch-lvgl \
	menuconfig build size-report mt6261-image mt6261-audit \
	mt6261-stage-diagnostics gui-runtime gui-userspace gui-userspace-retained-shell \
	gui-image gui-image-retained-shell pic-uclibc-profile gui-pic-xip \
	gui-acceptance-build clean

help:
	@echo "Pinned Linux 3.18.140 AT91X40 NOMMU reference build"
	@echo "  make kernel-source     fetch/check the pinned upstream source"
	@echo "  make check-env         validate source, checksum, tools, config and patches"
	@echo "  make reference-config  reset output config to the tracked AT91X40 reference"
	@echo "  make menuconfig        edit the ignored output config for export"
	@echo "  make build             build the generic ARM7TDMI/NOMMU zImage"
	@echo "  make size-report       build and report reference ELF/Image/zImage sizes"
	@echo "  make mt6261-image      build the native MT6261 raw Image"
	@echo "  make mt6261-audit      audit the raw Image and produce RAM handoff files"
	@echo "  make mt6261-stage-diagnostics build isolated SYSRAM handoff checkpoints"
	@echo "  make gui-image         build unified GUI userspace, initramfs, Image, and ARM audit"
	@echo "  make gui-image-retained-shell test the unified Image with the retained LavShell binary"
	@echo "  make gui-acceptance-build build the unified image, RAM/PIC LavShells, simulator, and headless runner"
	@echo "  make clean             clean only the output directory"
	@echo "Variables: ARCH=$(ARCH) CROSS_COMPILE=$(CROSS_COMPILE) JOBS=$(JOBS)"

kernel-source:
	@KERNEL_SRC="$(KERNEL_SRC)" ./scripts/fetch-kernel.sh

check-env: kernel-source
	@test "$(ARCH)" = arm || { echo "Expected ARCH=arm"; exit 2; }
	@test -r "$(CONFIG)" || { echo "Missing CONFIG=$(CONFIG)"; exit 2; }
	@case "$(JOBS)" in ''|*[!0-9]*) echo "JOBS must be a positive integer"; exit 2 ;; esac
	@test "$(JOBS)" -gt 0 || { echo "JOBS must be a positive integer"; exit 2; }
	@KERNEL_SRC="$(KERNEL_SRC)" CROSS_COMPILE="$(CROSS_COMPILE)" \
		./scripts/check-env.sh

prepare-kernel: check-env
	@KERNEL_SRC="$(KERNEL_SRC)" PREPARED_SRC="$(PREPARED_SRC)" \
		./scripts/prepare-kernel-source.py

reference-config: prepare-kernel
	@mkdir -p "$(BUILD_DIR)"
	@cp "$(CONFIG)" "$(BUILD_DIR)/.config"
	$(KERNEL_MAKE) olddefconfig

menuconfig: prepare-kernel
	@mkdir -p "$(BUILD_DIR)"
	@if [ ! -f "$(BUILD_DIR)/.config" ]; then cp "$(CONFIG)" "$(BUILD_DIR)/.config"; fi
	$(KERNEL_MAKE) olddefconfig menuconfig

build: reference-config
	@if grep -qx 'CONFIG_ARCH_MT6261=y' "$(BUILD_DIR)/.config"; then \
		set -e; \
		if [ -n "$(MT6261_INITRAMFS_LIST)" ]; then \
			test -r "$(MT6261_INITRAMFS_LIST)" || { echo "Missing custom initramfs list: $(MT6261_INITRAMFS_LIST)"; exit 2; }; \
			initramfs_list="$(abspath $(MT6261_INITRAMFS_LIST))"; \
		else \
			if grep -qx 'CONFIG_USB_G_SERIAL=y' "$(BUILD_DIR)/.config"; then \
				python3 tools/mt6261/userspace/build_serial_init.py "$(MT6261_BUILD_DIR)/userspace" \
					$$(grep -qx 'CONFIG_MT6261_LCD_PATTERN=y' "$(BUILD_DIR)/.config" && echo --lcd-pattern) \
					$$(grep -qx 'CONFIG_MT6261_LCD_FRAMEBUFFER=y' "$(BUILD_DIR)/.config" && echo --lcd-framebuffer); \
			else \
				python3 tools/mt6261/userspace/build_init.py "$(MT6261_BUILD_DIR)/userspace"; \
			fi; \
			initramfs_list="$(abspath $(MT6261_BUILD_DIR)/userspace/initramfs.list)"; \
		fi; \
		"$(PREPARED_SRC)/scripts/config" --file "$(BUILD_DIR)/.config" \
			--enable BLK_DEV_INITRD --set-str INITRAMFS_SOURCE "$$initramfs_list"; \
		$(KERNEL_MAKE) olddefconfig; \
		mkdir -p "$(BUILD_DIR)/arch/arm/include/generated/asm" \
			"$(BUILD_DIR)/arch/arm/include/generated/uapi/asm"; \
		if [ -d "$(PREPARED_SRC)/arch/arm/include/generated/asm" ]; then \
			cp -au "$(PREPARED_SRC)/arch/arm/include/generated/asm/." \
				"$(BUILD_DIR)/arch/arm/include/generated/asm/"; \
		fi; \
		if [ -d "$(PREPARED_SRC)/arch/arm/include/generated/uapi/asm" ]; then \
			cp -au "$(PREPARED_SRC)/arch/arm/include/generated/uapi/asm/." \
				"$(BUILD_DIR)/arch/arm/include/generated/uapi/asm/"; \
		fi; \
		$(KERNEL_MAKE) prepare; \
		$(KERNEL_MAKE) -j$(JOBS) Image; \
	else \
		$(KERNEL_MAKE) -j$(JOBS) zImage; \
	fi

mt6261-image:
	$(MAKE) build CONFIG="$(CURDIR)/configs/mt6261_minimal_defconfig" BUILD_DIR="$(MT6261_BUILD_DIR)"

mt6261-audit: mt6261-image
	@mkdir -p "$(MT6261_BUILD_DIR)/handoff"
	@$(MAKE) mt6261-stage-diagnostics
	@CROSS_COMPILE="$(CROSS_COMPILE)" python3 tools/mt6261/audit.py "$(MT6261_BUILD_DIR)"

# Builds only small SYSRAM stage variants; this target never invokes Kbuild.
mt6261-stage-diagnostics:
	@mkdir -p "$(MT6261_BUILD_DIR)/handoff/diagnostic"
	@for checkpoint in 0 1 2 3 4 5 6 7 8 9; do \
		"$(CROSS_COMPILE)gcc" -march=armv5te -marm -msoft-float -Os -ffreestanding \
			-fno-pic -fno-pie -fno-stack-protector -nostdlib -Wl,--build-id=none,-z,noexecstack \
			-DLAVOS_DIAG_STOP=$$checkpoint -I"$(PREPARED_SRC)/arch/arm/include" \
			-T tools/mt6261/stage.lds -o "$(MT6261_BUILD_DIR)/handoff/diagnostic/stage-$$checkpoint.elf" \
			 tools/mt6261/stage.S tools/mt6261/stage.c || exit $$?; \
		"$(CROSS_COMPILE)objcopy" -O binary \
			"$(MT6261_BUILD_DIR)/handoff/diagnostic/stage-$$checkpoint.elf" \
			"$(MT6261_BUILD_DIR)/handoff/diagnostic/stage-$$checkpoint.bin" || exit $$?; \
	done
	@cp "$(MT6261_BUILD_DIR)/handoff/diagnostic/stage-0.elf" "$(MT6261_BUILD_DIR)/handoff/stage.elf"
	@cp "$(MT6261_BUILD_DIR)/handoff/diagnostic/stage-0.bin" "$(MT6261_BUILD_DIR)/handoff/stage.bin"
	@CROSS_COMPILE="$(CROSS_COMPILE)" python3 tools/mt6261/manifest_stages.py \
		"$(MT6261_BUILD_DIR)/handoff/diagnostic"

fetch-lvgl:
	@LVGL_DIR="$(CURDIR)/build/deps/lvgl-8.3.11" sh ./scripts/fetch-lvgl.sh

gui-runtime:
	@mkdir -p "$(MT6261_GUI_USER_DIR)"
	CROSS_COMPILE="$(CROSS_COMPILE)" LAVOS_SYSROOT="$(MT6261_SYSROOT)" \
		tools/mt6261/toolchain/lavos-cc -s 16384 \
		-o "$(MT6261_GUI_USER_DIR)/gui_run_init.bflt" tools/mt6261/userspace/gui_run_init.c
	CROSS_COMPILE="$(CROSS_COMPILE)" LAVOS_SYSROOT="$(MT6261_SYSROOT)" \
		tools/mt6261/toolchain/lavos-cc -s 8192 \
		-o "$(MT6261_GUI_USER_DIR)/lavsh.bflt" tools/mt6261/userspace/lavsh.c
	CROSS_COMPILE="$(CROSS_COMPILE)" LAVOS_SYSROOT="$(MT6261_SYSROOT)" \
		tools/mt6261/toolchain/lavos-cc -s 8192 \
		-o "$(MT6261_GUI_USER_DIR)/lavtime.bflt" tools/mt6261/userspace/lavtime.c
	tools/mt6261/toolchain/build_busybox_nommu.sh "$(MT6261_GUI_USER_DIR)/busybox.bflt"

gui-userspace: fetch-lvgl gui-runtime
	$(MAKE) -C userspace/lavshell bflt \
		OUT_DIR="$(MT6261_GUI_USER_DIR)" OBJ_ARM="$(MT6261_GUI_USER_DIR)/obj-arm" \
		SYSROOT="$(MT6261_SYSROOT)" DRAW_BUF_ROWS="$(GUI_DRAW_BUF_ROWS)" \
		LV_MEM_SIZE="$(GUI_LV_MEM_SIZE)" STACK_SIZE="$(GUI_STACK_SIZE)" \
		LAVOS_COMPACT_FONTS=1 CROSS="$(CROSS_COMPILE)"
	python3 tools/mt6261/userspace/build_gui_initramfs.py \
		--output "$(MT6261_GUI_USER_DIR)" \
		--init "$(MT6261_GUI_USER_DIR)/gui_run_init.bflt" \
		--lavshell "$(MT6261_GUI_USER_DIR)/lavshell.bflt" \
		--lavsh "$(MT6261_GUI_USER_DIR)/lavsh.bflt" \
		--busybox "$(MT6261_GUI_USER_DIR)/busybox.bflt" \
		--timing "$(MT6261_GUI_USER_DIR)/lavtime.bflt"

gui-userspace-retained-shell: gui-runtime
	python3 tools/mt6261/userspace/build_gui_initramfs.py \
		--output "$(MT6261_GUI_USER_DIR)" \
		--init "$(MT6261_GUI_USER_DIR)/gui_run_init.bflt" \
		--lavshell "$(CURDIR)/build/out/gui-retained/lavshell.bflt" \
		--shell-provenance "retained GUI v6 artifact; not rebuilt from current source" \
		--lavsh "$(MT6261_GUI_USER_DIR)/lavsh.bflt" \
		--busybox "$(MT6261_GUI_USER_DIR)/busybox.bflt" \
		--timing "$(MT6261_GUI_USER_DIR)/lavtime.bflt"

gui-image: gui-userspace
	$(MAKE) build CONFIG="$(CURDIR)/configs/mt6261_lavos_gui_dev_defconfig" \
		BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" MT6261_BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" \
		MT6261_INITRAMFS_LIST="$(MT6261_GUI_USER_DIR)/initramfs.list" JOBS="$(JOBS)"
	$(MAKE) mt6261-stage-diagnostics MT6261_BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" \
		PREPARED_SRC="$(PREPARED_SRC)" CROSS_COMPILE="$(CROSS_COMPILE)"
	CROSS_COMPILE="$(CROSS_COMPILE)" python3 tools/mt6261/audit.py "$(MT6261_GUI_BUILD_DIR)"

gui-image-retained-shell: gui-userspace-retained-shell
	$(MAKE) build CONFIG="$(CURDIR)/configs/mt6261_lavos_gui_dev_defconfig" \
		BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" MT6261_BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" \
		MT6261_INITRAMFS_LIST="$(MT6261_GUI_USER_DIR)/initramfs.list" JOBS="$(JOBS)"
	$(MAKE) mt6261-stage-diagnostics MT6261_BUILD_DIR="$(MT6261_GUI_BUILD_DIR)" \
		PREPARED_SRC="$(PREPARED_SRC)" CROSS_COMPILE="$(CROSS_COMPILE)"
	CROSS_COMPILE="$(CROSS_COMPILE)" python3 tools/mt6261/audit.py "$(MT6261_GUI_BUILD_DIR)"

pic-uclibc-profile:
	python3 tools/mt6261/toolchain/build_pic_uclibc_profile.py --jobs "$(JOBS)"

gui-pic-xip: pic-uclibc-profile
	$(MAKE) -C userspace/lavshell bflt-pic-xip \
		OUT_DIR="$(CURDIR)/build/out" \
		SYSROOT="$(MT6261_SYSROOT)" \
		PIC_SYSROOT="$(CURDIR)/build/toolchain-nommu/pic-profile/sysroot" \
		CROSS="$(CROSS_COMPILE)" \
		DRAW_BUF_ROWS="$(GUI_DRAW_BUF_ROWS)" \
		LV_MEM_SIZE="$(GUI_LV_MEM_SIZE)" \
		LAVOS_COMPACT_FONTS=1

gui-acceptance-build:
	$(MAKE) gui-image JOBS="$(JOBS)"
	$(MAKE) gui-pic-xip JOBS="$(JOBS)"
	$(MAKE) -C userspace/lavshell headless sim bflt \
		CROSS="$(CROSS_COMPILE)" DRAW_BUF_ROWS="$(GUI_DRAW_BUF_ROWS)" \
		LV_MEM_SIZE="$(GUI_LV_MEM_SIZE)" LAVOS_COMPACT_FONTS=1

size-report: build
	@CROSS_COMPILE="$(CROSS_COMPILE)" ./tools/kernel_size_report.py "$(BUILD_DIR)"

clean:
	@if [ -d "$(PREPARED_SRC)" ]; then $(KERNEL_MAKE) clean; else echo "No prepared source to clean"; fi
