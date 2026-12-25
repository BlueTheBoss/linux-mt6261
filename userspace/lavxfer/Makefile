CC ?= cc
CFLAGS ?= -O2 -g
CFLAGS += -std=c99 -Wall -Wextra -Werror -pedantic

.PHONY: all check clean sanitize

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

clean:
	rm -f test_lavxfer test_lavxfer-sanitize test_file_txn test_file_txn-sanitize
