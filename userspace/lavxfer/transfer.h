#ifndef LAVXFER_TRANSFER_H
#define LAVXFER_TRANSFER_H

#include "file_txn.h"
#include "lavxfer.h"

/* One LXF1 session carries one file BEGIN, contiguous DATA, and COMMIT. */
struct lavxfer_transfer {
	struct lavxfer_receiver receiver;
	struct lavxfer_file_txn transaction;
	const struct lavxfer_file_ops *ops;
	void *writer_context;
	uint32_t maximum_length;
	int begun;
	int failed;
};

int lavxfer_transfer_init(struct lavxfer_transfer *transfer,
			  const struct lavxfer_file_ops *ops, void *writer_context,
			  uint32_t maximum_length);
int lavxfer_transfer_feed(struct lavxfer_transfer *transfer,
			  const uint8_t *input, size_t input_length,
			  size_t *consumed);
/* Abort an in-progress file on disconnect, timeout, or caller cancellation. */
void lavxfer_transfer_abort(struct lavxfer_transfer *transfer);

#endif
