#include "transfer.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct sink {
	uint8_t bytes[32];
	uint32_t length;
	unsigned starts;
	unsigned commits;
	unsigned aborts;
};

static int sink_start(void *context, uint32_t length, uint32_t crc)
{
	struct sink *sink = context;
	(void)crc;
	if (length > sizeof(sink->bytes))
		return -1;
	sink->length = 0;
	++sink->starts;
	return 0;
}

static int sink_append(void *context, const uint8_t *data, uint32_t length)
{
	struct sink *sink = context;
	if (length > sizeof(sink->bytes) - sink->length)
		return -1;
	memcpy(sink->bytes + sink->length, data, length);
	sink->length += length;
	return 0;
}

static int sink_commit(void *context)
{
	++((struct sink *)context)->commits;
	return 0;
}

static void sink_abort(void *context)
{
	struct sink *sink = context;
	++sink->aborts;
	sink->length = 0;
}

static const struct lavxfer_file_ops sink_ops = {
	.start = sink_start,
	.append = sink_append,
	.commit = sink_commit,
	.abort = sink_abort,
};

static uint32_t crc32_ieee(const uint8_t *data, size_t length)
{
	uint32_t crc = 0xffffffffu;
	size_t i;
	unsigned int bit;
	for (i = 0; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0; bit < 8; ++bit)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return crc ^ 0xffffffffu;
}

static void be32(uint8_t *out, uint32_t value)
{
	out[0] = (uint8_t)(value >> 24);
	out[1] = (uint8_t)(value >> 16);
	out[2] = (uint8_t)(value >> 8);
	out[3] = (uint8_t)value;
}

static size_t frame(uint8_t *out, uint8_t type, uint32_t session,
		    uint32_t sequence, const uint8_t *payload, uint16_t length)
{
	uint32_t crc;
	size_t i;
	memcpy(out, "LXF1", 4);
	out[4] = 1;
	out[5] = type;
	out[6] = 0;
	out[7] = 0;
	be32(out + 8, session);
	be32(out + 12, sequence);
	out[16] = (uint8_t)(length >> 8);
	out[17] = (uint8_t)length;
	if (length)
		memcpy(out + LAVXFER_HEADER_SIZE, payload, length);
	crc = crc32_ieee(out, LAVXFER_HEADER_SIZE + length);
	for (i = 0; i < 4; ++i)
		out[LAVXFER_HEADER_SIZE + length + i] =
			(uint8_t)(crc >> (24 - i * 8));
	return LAVXFER_HEADER_SIZE + length + LAVXFER_TRAILER_SIZE;
}

static int feed(struct lavxfer_transfer *transfer, const uint8_t *wire,
		size_t length)
{
	size_t consumed = 0;
	int result = lavxfer_transfer_feed(transfer, wire, length, &consumed);
	assert(consumed == length || result != LAVXFER_NEED_MORE);
	return result;
}

static void test_fragmented_full_transaction_and_duplicate(void)
{
	static const uint8_t payload[] = { 0, 0xff, 'L', '\r', '\n', 'X' };
	struct lavxfer_transfer transfer;
	struct sink sink = {0};
	uint8_t metadata[8], wire[LAVXFER_MAX_FRAME_SIZE];
	uint32_t crc = crc32_ieee(payload, sizeof(payload));
	size_t length, i;

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink,
				     sizeof(sink.bytes)) == 0);
	be32(metadata, sizeof(payload));
	be32(metadata + 4, crc);
	length = frame(wire, LAVXFER_FRAME_BEGIN, 0x12345678, 0,
		       metadata, sizeof(metadata));
	for (i = 0; i < length; ++i)
		assert(feed(&transfer, wire + i, 1) ==
		       (i + 1 == length ? LAVXFER_ACCEPTED : LAVXFER_NEED_MORE));
	assert(sink.starts == 1 && transfer.receiver.session == 0x12345678);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	assert(sink.starts == 1); /* Exact BEGIN retry must not restart the writer. */

	length = frame(wire, LAVXFER_FRAME_DATA, 0x12345678, 0,
		       payload, sizeof(payload));
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	assert(feed(&transfer, wire, length) == LAVXFER_DUPLICATE);
	assert(sink.length == sizeof(payload));
	assert(!memcmp(sink.bytes, payload, sizeof(payload)));

	length = frame(wire, LAVXFER_FRAME_COMMIT, 0x12345678, 0,
		       metadata, sizeof(metadata));
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	assert(transfer.transaction.state == LAVXFER_TXN_COMMITTED);
	assert(sink.commits == 1 && sink.aborts == 0);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	assert(sink.commits == 1 && sink.aborts == 0);
}

static void test_sequence_gap_aborts_active_transaction(void)
{
	struct lavxfer_transfer transfer;
	struct sink sink = {0};
	uint8_t metadata[8] = {0}, wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink,
				     sizeof(sink.bytes)) == 0);
	be32(metadata, 1);
	be32(metadata + 4, crc32_ieee((const uint8_t *)"x", 1));
	length = frame(wire, LAVXFER_FRAME_BEGIN, 7, 0, metadata, 8);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	length = frame(wire, LAVXFER_FRAME_DATA, 7, 1,
		       (const uint8_t *)"x", 1);
	assert(feed(&transfer, wire, length) == LAVXFER_SEQUENCE_ERROR);
	assert(transfer.failed && transfer.transaction.state == LAVXFER_TXN_ABORTED);
	assert(sink.aborts == 1 && sink.length == 0);
}

static void test_invalid_control_frame_is_consumed_and_aborts(void)
{
	struct lavxfer_transfer transfer;
	struct sink sink = {0};
	uint8_t metadata[8] = {0}, wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink, 32) == 0);
	be32(metadata, 33);
	length = frame(wire, LAVXFER_FRAME_BEGIN, 8, 0, metadata, 8);
	assert(feed(&transfer, wire, length) == LAVXFER_REJECTED);
	assert(transfer.failed && sink.starts == 0 && sink.aborts == 0);
	assert(transfer.receiver.buffered == 0);
}

static void test_empty_file_and_unexpected_ack(void)
{
	struct lavxfer_transfer transfer;
	struct sink sink = {0};
	uint8_t metadata[8] = {0}, wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink, 32) == 0);
	length = frame(wire, LAVXFER_FRAME_BEGIN, 9, 0, metadata, 8);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	length = frame(wire, LAVXFER_FRAME_COMMIT, 9, 0, metadata, 8);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	assert(transfer.transaction.state == LAVXFER_TXN_COMMITTED);
	assert(sink.commits == 1 && sink.length == 0);

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink, 32) == 0);
	length = frame(wire, LAVXFER_FRAME_ACK, 9, 0, NULL, 0);
	assert(feed(&transfer, wire, length) == LAVXFER_REJECTED);
	assert(transfer.failed && transfer.receiver.buffered == 0);
}

static void test_caller_abort_cleans_active_transaction(void)
{
	struct lavxfer_transfer transfer;
	struct sink sink = {0};
	uint8_t metadata[8] = {0}, wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;

	assert(lavxfer_transfer_init(&transfer, &sink_ops, &sink, 32) == 0);
	be32(metadata, 1);
	length = frame(wire, LAVXFER_FRAME_BEGIN, 10, 0, metadata, 8);
	assert(feed(&transfer, wire, length) == LAVXFER_ACCEPTED);
	lavxfer_transfer_abort(&transfer);
	assert(transfer.failed && transfer.transaction.state == LAVXFER_TXN_ABORTED);
	assert(sink.aborts == 1 && sink.length == 0);
}

static void test_ack_and_error_response_golden_vectors(void)
{
	static const uint8_t ack_expected[] = {
		0x4c, 0x58, 0x46, 0x31, 0x01, 0x03, 0x00, 0x00,
		0x12, 0x34, 0x56, 0x78, 0x00, 0x00, 0x00, 0x07,
		0x00, 0x03, 0x01, 0x00, 0x03, 0x09, 0x9c, 0xfa, 0x4f
	};
	static const uint8_t error_expected[] = {
		0x4c, 0x58, 0x46, 0x31, 0x01, 0x05, 0x00, 0x00,
		0x12, 0x34, 0x56, 0x78, 0x00, 0x00, 0x00, 0x07,
		0x00, 0x02, 0x01, 0x06, 0xef, 0x87, 0x0f, 0xd9
	};
	uint8_t output[LAVXFER_MAX_FRAME_SIZE];

	assert(lavxfer_encode_ack(output, sizeof(output), 0x12345678, 7,
				  LAVXFER_FRAME_DATA, 3) ==
	       (int)sizeof(ack_expected));
	assert(!memcmp(output, ack_expected, sizeof(ack_expected)));
	assert(lavxfer_encode_error(output, sizeof(output), 0x12345678, 7,
				    LAVXFER_FRAME_DATA,
				    LAVXFER_ERROR_SEQUENCE) ==
	       (int)sizeof(error_expected));
	assert(!memcmp(output, error_expected, sizeof(error_expected)));
	assert(lavxfer_encode_ack(output, sizeof(output), 0, 0,
				  LAVXFER_FRAME_DATA, 1) == LAVXFER_INVALID);
	assert(lavxfer_encode_ack(output, sizeof(output), 1, 0,
				  LAVXFER_FRAME_ACK, 1) == LAVXFER_INVALID);
	assert(lavxfer_encode_error(output, sizeof(output), 1, 0,
				    LAVXFER_FRAME_DATA, 8) == LAVXFER_INVALID);
}

int main(void)
{
	test_fragmented_full_transaction_and_duplicate();
	test_sequence_gap_aborts_active_transaction();
	test_invalid_control_frame_is_consumed_and_aborts();
	test_empty_file_and_unexpected_ack();
	test_caller_abort_cleans_active_transaction();
	test_ack_and_error_response_golden_vectors();
	puts("lavxfer wire dispatcher: 6 tests passed");
	return 0;
}
