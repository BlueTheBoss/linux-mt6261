#ifndef LAVXFER_POSIX_WRITER_H
#define LAVXFER_POSIX_WRITER_H

#include "file_txn.h"

#include <limits.h>

/* POSIX adapter for one transaction. The directory is supplied by the caller. */
struct lavxfer_posix_writer {
	int directory_fd;
	int file_fd;
	int active;
	char final_name[NAME_MAX + 1];
	char temporary_name[64];
};

int lavxfer_posix_writer_init(struct lavxfer_posix_writer *writer,
			      int directory_fd, const char *final_name);
const struct lavxfer_file_ops *lavxfer_posix_writer_ops(void);

#endif
