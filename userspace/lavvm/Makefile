CC ?= cc
CFLAGS ?= -O2 -g
CFLAGS += -std=c11 -Wall -Wextra -Werror

.PHONY: all check clean
all: test_lavvm

test_lavvm: lavvm.c lavvm.h test_lavvm.c
	$(CC) $(CFLAGS) -o $@ lavvm.c test_lavvm.c

check: test_lavvm
	./test_lavvm

clean:
	rm -f test_lavvm
