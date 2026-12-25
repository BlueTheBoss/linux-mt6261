#ifndef LAVXFER_FILE_TXN_H
#define LAVXFER_FILE_TXN_H

#include <stdint.h>

/* Caller selects a filesystem-backed maximum; this core never buffers a file. */
enum lavxfer_txn_state {
	LAVXFER_TXN_IDLE = 0,
	LAVXFER_TXN_ACTIVE,
	LAVXFER_TXN_COMMITTED,
	LAVXFER_TXN_ABORTED,
	LAVXFER_TXN_FAILED
};

struct lavxfer_file_ops {
	/* Create/open a temporary object; it must not be visible as final output. */
	int (*start)(void *context, uint32_t expected_length,
		     uint32_t expected_crc32);
	/* Append all bytes or return an error; caller aborts partial writes. */
	int (*append)(void *context, const uint8_t *data, uint32_t length);
	/* Make the temporary object visible under its final name atomically. */
	int (*commit)(void *context);
	/* Remove the temporary object and release writer state. */
	void (*abort)(void *context);
};

struct lavxfer_file_txn {
	const struct lavxfer_file_ops *ops;
	void *context;
	uint32_t maximum_length;
	uint32_t session;
	uint64_t expected_sequence;
	uint32_t expected_length;
	uint32_t expected_crc32;
	uint32_t received_length;
	uint32_t crc32_state;
	enum lavxfer_txn_state state;
};

/* BEGIN/COMMIT v1 metadata is {be32 total_length, be32 whole_file_crc32}. */
int lavxfer_file_txn_begin_metadata(struct lavxfer_file_txn *txn,
				    const struct lavxfer_file_ops *ops,
				    void *context, uint32_t session,
				    uint32_t control_sequence,
				    uint32_t maximum_length,
				    const uint8_t *metadata, uint16_t metadata_length);
int lavxfer_file_txn_commit_metadata(struct lavxfer_file_txn *txn,
				     uint32_t session,
				     uint32_t control_sequence,
				     const uint8_t *metadata,
				     uint16_t metadata_length);

int lavxfer_file_txn_begin(struct lavxfer_file_txn *txn,
			   const struct lavxfer_file_ops *ops, void *context,
			   uint32_t session, uint32_t first_sequence,
			   uint32_t maximum_length, uint32_t expected_length,
			   uint32_t expected_crc32);
/* Signature-compatible with lavxfer_data_fn; parser already checked frame CRC. */
int lavxfer_file_txn_data(void *context, uint32_t session, uint32_t sequence,
			  const uint8_t *payload, uint16_t length);
int lavxfer_file_txn_append(struct lavxfer_file_txn *txn,
			    const uint8_t *data, uint32_t length);
int lavxfer_file_txn_commit(struct lavxfer_file_txn *txn,
			    uint32_t committed_length, uint32_t committed_crc32);
void lavxfer_file_txn_abort(struct lavxfer_file_txn *txn);

#endif
