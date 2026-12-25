CC ?= cc
ARM_CC ?= arm-none-eabi-gcc
ARM_READELF ?= arm-none-eabi-readelf
CFLAGS ?= -O2 -g
CFLAGS += -std=c99 -Wall -Wextra -Werror -pedantic
ARM_CFLAGS ?= -march=armv4t -marm -msoft-float -std=c99 -ffreestanding \
	-fno-builtin -Wall -Wextra -Werror -pedantic
ARM_CHECK_DIR ?= ../../build/out/lavxfer-armcheck

.PHONY: all check clean sanitize arm-check

all: test_lavxfer test_file_txn

test_lavxfer: lavxfer.c test_lavxfer.c lavxfer.h
	$(CC) $(CFLAGS) -o $@ lavxfer.c test_lavxfer.c

test_file_txn: file_txn.c test_file_txn.c file_txn.h
	$(CC) $(CFLAGS) -o $@ file_txn.c test_file_txn.c

check: test_lavxfer test_file_txn
	./test_lavxfer
	./test_file_txn

sanitize:
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o test_lavxfer-sanitize lavxfer.c test_lavxfer.c
	ASAN_OPTIONS=detect_leaks=0 ./test_lavxfer-sanitize
	$(CC) $(CFLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
		-o test_file_txn-sanitize file_txn.c test_file_txn.c
	ASAN_OPTIONS=detect_leaks=0 ./test_file_txn-sanitize

arm-check:
	@mkdir -p "$(ARM_CHECK_DIR)"
	$(ARM_CC) $(ARM_CFLAGS) -c lavxfer.c -o "$(ARM_CHECK_DIR)/lavxfer.o"
	$(ARM_CC) $(ARM_CFLAGS) -c file_txn.c -o "$(ARM_CHECK_DIR)/file_txn.o"
	@$(ARM_READELF) -A "$(ARM_CHECK_DIR)/lavxfer.o" | grep -q 'Tag_CPU_arch: v4T'
	@$(ARM_READELF) -A "$(ARM_CHECK_DIR)/file_txn.o" | grep -q 'Tag_CPU_arch: v4T'
	@echo "lavxfer: ARMv4T freestanding object checks passed"

clean:
	rm -f test_lavxfer test_lavxfer-sanitize test_file_txn test_file_txn-sanitize
