# Helpers for building an external Linux kernel source tree for this project.
# The kernel sources are not vendored here.

ARCH ?= arm
CROSS_COMPILE ?= arm-linux-gnueabi-
BUILD_DIR ?= $(CURDIR)/build
KERNEL_SRC ?= $(CURDIR)/build/linux-3.18.140
KERNEL_BASELINE ?= 3.18.140
JOBS ?= 1

ifeq ($(strip $(KERNEL_SRC)),)
KERNEL_MAKE = @echo "Set KERNEL_SRC to a Linux source tree (for example, make KERNEL_SRC=../linux menuconfig)"; exit 2
else
KERNEL_MAKE = $(MAKE) -C "$(KERNEL_SRC)" O="$(abspath $(BUILD_DIR))" ARCH="$(ARCH)" CROSS_COMPILE="$(CROSS_COMPILE)"
endif

.PHONY: help check-env menuconfig build clean

help:
	@echo "Linux MT6261 NOMMU build helpers"
	@echo "  make check-env KERNEL_SRC=/path/to/linux"
	@echo "  make menuconfig KERNEL_SRC=/path/to/linux"
	@echo "  make build KERNEL_SRC=/path/to/linux [JOBS=4]"
	@echo "  make clean KERNEL_SRC=/path/to/linux"
	@echo "Variables: ARCH=$(ARCH) CROSS_COMPILE=$(CROSS_COMPILE) BUILD_DIR=$(BUILD_DIR)"

check-env:
	@test -n "$(KERNEL_SRC)" || { echo "KERNEL_SRC must point to a Linux source tree"; exit 2; }
	@test -f "$(KERNEL_SRC)/Makefile" || { echo "No kernel Makefile found under $(KERNEL_SRC)"; exit 2; }
	@version=$$($(MAKE) -s -C "$(KERNEL_SRC)" kernelversion); \
	 test "$$version" = "$(KERNEL_BASELINE)" || { echo "Expected Linux $(KERNEL_BASELINE), found $$version"; exit 2; }
	@command -v "$(CROSS_COMPILE)gcc" >/dev/null || { echo "Compiler not found: $(CROSS_COMPILE)gcc"; exit 2; }
	@echo "Kernel version: $(KERNEL_BASELINE)"
	@echo "Kernel source: $(KERNEL_SRC)"
	@echo "Compiler: $$(command -v $(CROSS_COMPILE)gcc)"
	@echo "Build output: $(abspath $(BUILD_DIR))"

menuconfig:
	$(KERNEL_MAKE) menuconfig

build:
	$(KERNEL_MAKE) -j$(JOBS)

clean:
	$(KERNEL_MAKE) clean
