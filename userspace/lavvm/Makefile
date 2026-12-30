CC ?= cc
CFLAGS ?= -O2 -g
CFLAGS += -std=c11 -Wall -Wextra -Werror
OUT_DIR ?= ../../build/out/lavvm-tests

.PHONY: all check clean
all: $(OUT_DIR)/test_lavvm

$(OUT_DIR)/test_lavvm: lavvm.c lavvm.h test_lavvm.c
	@mkdir -p "$(OUT_DIR)"
	$(CC) $(CFLAGS) -o $@ lavvm.c test_lavvm.c

check: $(OUT_DIR)/test_lavvm
	./$(OUT_DIR)/test_lavvm

clean:
	rm -rf "$(OUT_DIR)"
