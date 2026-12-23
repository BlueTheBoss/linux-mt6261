ARCH ?= arm
CONFIG ?= configs/at91x40_minimal_defconfig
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

.PHONY: help kernel-source check-env prepare-kernel reference-config \
	menuconfig build size-report clean

help:
	@echo "Pinned Linux 3.18.140 AT91X40 NOMMU reference build"
	@echo "  make kernel-source     fetch/check the pinned upstream source"
	@echo "  make check-env         validate source, checksum, tools, config and patches"
	@echo "  make reference-config  reset output config to the tracked AT91X40 reference"
	@echo "  make menuconfig        edit the ignored output config for export"
	@echo "  make build             build the generic ARM7TDMI/NOMMU zImage"
	@echo "  make size-report       build and report ELF/Image/zImage sizes"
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
	$(KERNEL_MAKE) -j$(JOBS) zImage

size-report: build
	@CROSS_COMPILE="$(CROSS_COMPILE)" ./tools/kernel_size_report.py "$(BUILD_DIR)"

clean:
	@if [ -d "$(PREPARED_SRC)" ]; then $(KERNEL_MAKE) clean; else echo "No prepared source to clean"; fi
