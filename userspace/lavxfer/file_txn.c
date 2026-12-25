#include "file_txn.h"

#define CRC32_IEEE_POLY 0xedb88320u
#define CRC32_IEEE_INIT 0xffffffffu

static uint32_t crc32_update(uint32_t crc, const uint8_t *data,
			     uint32_t length)
{
	uint32_t i;
	unsigned int bit;

	for (i = 0; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0; bit < 8; ++bit)
			crc = (crc >> 1) ^
			      (CRC32_IEEE_POLY & (0u - (crc & 1u)));
	}
	return crc;
}

static void fail_and_abort(struct lavxfer_file_txn *txn)
{
	if (txn->state == LAVXFER_TXN_ACTIVE && txn->ops->abort)
		txn->ops->abort(txn->context);
	txn->state = LAVXFER_TXN_FAILED;
}

static uint32_t read_be32(const uint8_t *data)
{
	return ((uint32_t)data[0] << 24) | ((uint32_t)data[1] << 16) |
	       ((uint32_t)data[2] << 8) | data[3];
}

static int decode_metadata(const uint8_t *metadata, uint16_t length,
			   uint32_t *file_length, uint32_t *crc32)
{
	if (!metadata || length != 8 || !file_length || !crc32)
		return -1;
	*file_length = read_be32(metadata);
	*crc32 = read_be32(metadata + 4);
	return 0;
}

int lavxfer_file_txn_begin(struct lavxfer_file_txn *txn,
			   const struct lavxfer_file_ops *ops, void *context,
			   uint32_t session, uint32_t first_sequence,
			   uint32_t maximum_length, uint32_t expected_length,
			   uint32_t expected_crc32)
{
	if (!txn || !session || !ops || !ops->start || !ops->append || !ops->commit ||
	    !ops->abort || !maximum_length ||
	    expected_length > maximum_length)
		return -1;
	txn->ops = ops;
	txn->context = context;
	txn->maximum_length = maximum_length;
	txn->session = session;
	txn->expected_sequence = first_sequence;
	txn->expected_length = expected_length;
	txn->expected_crc32 = expected_crc32;
	txn->received_length = 0;
	txn->crc32_state = CRC32_IEEE_INIT;
	txn->state = LAVXFER_TXN_ACTIVE;
	if (txn->ops->start(txn->context, expected_length, expected_crc32)) {
		fail_and_abort(txn);
		return -1;
	}
	return 0;
}

int lavxfer_file_txn_begin_metadata(struct lavxfer_file_txn *txn,
				    const struct lavxfer_file_ops *ops,
				    void *context, uint32_t session,
				    uint32_t control_sequence,
				    uint32_t maximum_length,
				    const uint8_t *metadata,
				    uint16_t metadata_length)
{
	uint32_t file_length, crc32;

	if (control_sequence ||
	    decode_metadata(metadata, metadata_length, &file_length, &crc32))
		return -1;
	return lavxfer_file_txn_begin(txn, ops, context, session,
				       0, maximum_length, file_length, crc32);
}

int lavxfer_file_txn_data(void *context, uint32_t session, uint32_t sequence,
			  const uint8_t *payload, uint16_t length)
{
	struct lavxfer_file_txn *txn = context;

	if (!txn || txn->state != LAVXFER_TXN_ACTIVE)
		return -1;
	if (session != txn->session || txn->expected_sequence > UINT32_MAX ||
	    sequence != txn->expected_sequence) {
		fail_and_abort(txn);
		return -1;
	}
	if (lavxfer_file_txn_append(txn, payload, length))
		return -1;
	++txn->expected_sequence;
	return 0;
}

int lavxfer_file_txn_append(struct lavxfer_file_txn *txn,
			    const uint8_t *data, uint32_t length)
{
	if (!txn || txn->state != LAVXFER_TXN_ACTIVE || (!data && length))
		return -1;
	if (!length)
		return 0;
	if (length > txn->expected_length - txn->received_length) {
		fail_and_abort(txn);
		return -1;
	}
	if (txn->ops->append(txn->context, data, length)) {
		fail_and_abort(txn);
		return -1;
	}
	txn->crc32_state = crc32_update(txn->crc32_state, data, length);
	txn->received_length += length;
	return 0;
}

int lavxfer_file_txn_commit(struct lavxfer_file_txn *txn,
			    uint32_t committed_length, uint32_t committed_crc32)
{
	uint32_t actual_crc;

	if (!txn || txn->state != LAVXFER_TXN_ACTIVE)
		return -1;
	actual_crc = txn->crc32_state ^ 0xffffffffu;
	if (committed_length != txn->expected_length ||
	    committed_crc32 != txn->expected_crc32 ||
	    txn->received_length != txn->expected_length ||
	    actual_crc != txn->expected_crc32) {
		fail_and_abort(txn);
		return -1;
	}
	if (txn->ops->commit(txn->context)) {
		fail_and_abort(txn);
		return -1;
	}
	txn->state = LAVXFER_TXN_COMMITTED;
	return 0;
}

int lavxfer_file_txn_commit_metadata(struct lavxfer_file_txn *txn,
				     uint32_t session,
				     uint32_t control_sequence,
				     const uint8_t *metadata,
				     uint16_t metadata_length)
{
	uint32_t file_length, crc32;

	if (!txn || txn->state != LAVXFER_TXN_ACTIVE)
		return -1;
	if (session != txn->session || control_sequence ||
	    decode_metadata(metadata, metadata_length, &file_length, &crc32)) {
		fail_and_abort(txn);
		return -1;
	}
	return lavxfer_file_txn_commit(txn, file_length, crc32);
}

void lavxfer_file_txn_abort(struct lavxfer_file_txn *txn)
{
	if (!txn || txn->state != LAVXFER_TXN_ACTIVE)
		return;
	txn->ops->abort(txn->context);
	txn->state = LAVXFER_TXN_ABORTED;
}
