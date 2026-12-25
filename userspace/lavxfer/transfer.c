#include "transfer.h"

extern void *memset(void *destination, int value, size_t length);

static uint32_t read_be32(const uint8_t *data)
{
	return ((uint32_t)data[0] << 24) | ((uint32_t)data[1] << 16) |
	       ((uint32_t)data[2] << 8) | data[3];
}

static int same_control_metadata(const struct lavxfer_transfer *transfer,
				 uint32_t session, uint32_t sequence,
				 const uint8_t *payload, uint16_t length)
{
	return transfer->begun && session == transfer->receiver.session &&
	       sequence == 0 && payload && length == 8 &&
	       read_be32(payload) == transfer->transaction.expected_length &&
	       read_be32(payload + 4) == transfer->transaction.expected_crc32;
}

static int dispatch_frame(void *context, uint8_t type, uint32_t session,
			  uint32_t sequence, const uint8_t *payload,
			  uint16_t length)
{
	struct lavxfer_transfer *transfer = context;
	int result;

	if (transfer->failed)
		return 1;
	if (type == LAVXFER_FRAME_BEGIN) {
		if (transfer->begun &&
		    same_control_metadata(transfer, session, sequence, payload, length))
			return 0; /* Exact BEGIN retransmission is idempotent. */
		if (transfer->begun || sequence != 0) {
			if (transfer->transaction.state == LAVXFER_TXN_ACTIVE)
				lavxfer_file_txn_abort(&transfer->transaction);
			transfer->failed = 1;
			return 1;
		}
		result = lavxfer_file_txn_begin_metadata(
			&transfer->transaction, transfer->ops,
			transfer->writer_context, session, sequence,
			transfer->maximum_length, payload, length);
		if (result) {
			transfer->failed = 1;
			return 1;
		}
		transfer->receiver.session = session;
		transfer->receiver.expected_sequence = 0;
		transfer->begun = 1;
		return 0;
	}
	if (type == LAVXFER_FRAME_DATA) {
		result = lavxfer_file_txn_data(&transfer->transaction, session,
					       sequence, payload, length);
		if (result)
			transfer->failed = 1;
		return result ? 1 : 0;
	}
	if (type == LAVXFER_FRAME_COMMIT) {
		if (transfer->transaction.state == LAVXFER_TXN_COMMITTED &&
		    same_control_metadata(transfer, session, sequence, payload, length))
			return 0; /* ACK loss must not turn a committed file into failure. */
		result = lavxfer_file_txn_commit_metadata(
			&transfer->transaction, session, sequence, payload, length);
		if (result)
			transfer->failed = 1;
		return result ? 1 : 0;
	}

	/* Host-to-device ACK/ERROR frames have no receiver-side meaning in v1. */
	if (transfer->transaction.state == LAVXFER_TXN_ACTIVE)
		lavxfer_file_txn_abort(&transfer->transaction);
	transfer->failed = 1;
	return 1;
}

int lavxfer_transfer_init(struct lavxfer_transfer *transfer,
			  const struct lavxfer_file_ops *ops, void *writer_context,
			  uint32_t maximum_length)
{
	if (!transfer || !ops || !ops->start || !ops->append || !ops->commit ||
	    !ops->abort || !maximum_length)
		return LAVXFER_INVALID;
	memset(transfer, 0, sizeof(*transfer));
	if (lavxfer_receiver_init_unbound(&transfer->receiver))
		return LAVXFER_INVALID;
	transfer->ops = ops;
	transfer->writer_context = writer_context;
	transfer->maximum_length = maximum_length;
	transfer->transaction.state = LAVXFER_TXN_IDLE;
	return 0;
}

int lavxfer_transfer_feed(struct lavxfer_transfer *transfer,
			  const uint8_t *input, size_t input_length,
			  size_t *consumed)
{
	int result;

	if (!transfer || !consumed)
		return LAVXFER_INVALID;
	*consumed = 0;
	if (transfer->failed)
		return LAVXFER_INVALID;
	result = lavxfer_receiver_feed_frames(&transfer->receiver, input,
					      input_length, consumed,
					      dispatch_frame, transfer);
	if (result == LAVXFER_SEQUENCE_ERROR || result == LAVXFER_INVALID) {
		if (transfer->transaction.state == LAVXFER_TXN_ACTIVE)
			lavxfer_file_txn_abort(&transfer->transaction);
		transfer->failed = 1;
	}
	return result;
}

void lavxfer_transfer_abort(struct lavxfer_transfer *transfer)
{
	if (!transfer)
		return;
	if (transfer->transaction.state == LAVXFER_TXN_ACTIVE)
		lavxfer_file_txn_abort(&transfer->transaction);
	transfer->failed = 1;
}
