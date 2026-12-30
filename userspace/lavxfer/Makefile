CC ?= cc
ARM_CC ?= arm-none-eabi-gcc
ARM_READELF ?= arm-none-eabi-readelf
CFLAGS ?= -O2 -g
CFLAGS += -std=c99 -Wall -Wextra -Werror -pedantic
ARM_CFLAGS ?= -march=armv4t -marm -msoft-float -std=c99 -ffreestanding \
	-fno-builtin -Wall -Wextra -Werror -pedantic
OUT_DIR ?= ../../build/out/lavxfer-tests
ARM_CHECK_DIR ?= ../../build/out/lavxfer-armcheck

.PHONY: all check clean sanitize arm-check

all: $(OUT_DIR)/test_lavxfer $(OUT_DIR)/test_file_txn $(OUT_DIR)/test_posix_writer $(OUT_DIR)/test_transfer

$(OUT_DIR)/test_lavxfer: lavxfer.c test_lavxfer.c lavxfer.h
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -o $@ lavxfer.c test_lavxfer.c

$(OUT_DIR)/test_file_txn: file_txn.c test_file_txn.c file_txn.h
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -o $@ file_txn.c test_file_txn.c

$(OUT_DIR)/test_posix_writer: file_txn.c posix_writer.c test_posix_writer.c file_txn.h posix_writer.h
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -o $@ file_txn.c posix_writer.c test_posix_writer.c

$(OUT_DIR)/test_transfer: lavxfer.c file_txn.c transfer.c test_transfer.c lavxfer.h file_txn.h transfer.h
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -o $@ lavxfer.c file_txn.c transfer.c test_transfer.c

check: all
	$(OUT_DIR)/test_lavxfer
	$(OUT_DIR)/test_file_txn
	$(OUT_DIR)/test_posix_writer
	$(OUT_DIR)/test_transfer

sanitize:
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o $(OUT_DIR)/test_lavxfer-sanitize lavxfer.c test_lavxfer.c
	ASAN_OPTIONS=detect_leaks=0 $(OUT_DIR)/test_lavxfer-sanitize
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o $(OUT_DIR)/test_file_txn-sanitize file_txn.c test_file_txn.c
	ASAN_OPTIONS=detect_leaks=0 $(OUT_DIR)/test_file_txn-sanitize
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o $(OUT_DIR)/test_posix_writer-sanitize file_txn.c posix_writer.c test_posix_writer.c
	ASAN_OPTIONS=detect_leaks=0 $(OUT_DIR)/test_posix_writer-sanitize
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o $(OUT_DIR)/test_transfer-sanitize lavxfer.c file_txn.c transfer.c test_transfer.c
	ASAN_OPTIONS=detect_leaks=0 $(OUT_DIR)/test_transfer-sanitize

arm-check:
	@mkdir -p "$(ARM_CHECK_DIR)"
	$(ARM_CC) $(ARM_CFLAGS) -c lavxfer.c -o "$(ARM_CHECK_DIR)/lavxfer.o"
	$(ARM_CC) $(ARM_CFLAGS) -c file_txn.c -o "$(ARM_CHECK_DIR)/file_txn.o"
	$(ARM_CC) $(ARM_CFLAGS) -c transfer.c -o "$(ARM_CHECK_DIR)/transfer.o"
	@$(ARM_READELF) -A "$(ARM_CHECK_DIR)/lavxfer.o" | grep -q 'Tag_CPU_arch: v4T'
	@$(ARM_READELF) -A "$(ARM_CHECK_DIR)/file_txn.o" | grep -q 'Tag_CPU_arch: v4T'
	@$(ARM_READELF) -A "$(ARM_CHECK_DIR)/transfer.o" | grep -q 'Tag_CPU_arch: v4T'
	@echo "lavxfer: ARMv4T freestanding object checks passed"

clean:
	rm -rf "$(OUT_DIR)"
