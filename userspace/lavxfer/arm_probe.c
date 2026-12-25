#include "lavxfer.h"
#include "file_txn.h"
#include "transfer.h"

#include <stdint.h>
#include <stddef.h>

volatile uint32_t lavxfer_result __attribute__((section(".result")));

void *memcpy(void *destination, const void *source, size_t length)
{
	uint8_t *out = destination;
	const uint8_t *in = source;
	while (length--)
		*out++ = *in++;
	return destination;
}

void *memmove(void *destination, const void *source, size_t length)
{
	uint8_t *out = destination;
	const uint8_t *in = source;
	if (out < in) {
		while (length--)
			*out++ = *in++;
	} else if (out > in) {
		out += length;
		in += length;
		while (length--)
			*--out = *--in;
	}
	return destination;
}

void *memset(void *destination, int value, size_t length)
{
	uint8_t *out = destination;
	while (length--)
		*out++ = (uint8_t)value;
	return destination;
}

int memcmp(const void *left, const void *right, size_t length)
{
	const uint8_t *a = left;
	const uint8_t *b = right;
	while (length--) {
		if (*a != *b)
			return (int)*a - (int)*b;
		++a;
		++b;
	}
	return 0;
}

struct probe_capture {
	unsigned count;
	uint32_t sequence;
	uint16_t length;
	uint8_t bytes[32];
};

static int capture(void *opaque, uint32_t session, uint32_t sequence,
		   const uint8_t *payload, uint16_t length)
{
	struct probe_capture *state = opaque;
	unsigned i;
	if (session != 0x10203040u || length > sizeof(state->bytes))
		return -1;
	state->sequence = sequence;
	state->length = length;
	for (i = 0; i < length; ++i)
		state->bytes[i] = payload[i];
	++state->count;
	return 0;
}

struct probe_file {
	uint8_t bytes[32];
	uint32_t length;
	unsigned committed;
	unsigned aborted;
};

static int file_start(void *opaque, uint32_t length, uint32_t crc32)
{
	struct probe_file *file = opaque;
	(void)crc32;
	if (length > sizeof(file->bytes))
		return -1;
	file->length = 0;
	file->committed = 0;
	file->aborted = 0;
	return 0;
}

static int file_append(void *opaque, const uint8_t *data, uint32_t length)
{
	struct probe_file *file = opaque;
	uint32_t i;
	if (length > sizeof(file->bytes) - file->length)
		return -1;
	for (i = 0; i < length; ++i)
		file->bytes[file->length + i] = data[i];
	file->length += length;
	return 0;
}

static int file_commit(void *opaque)
{
	struct probe_file *file = opaque;
	++file->committed;
	return 0;
}

static void file_abort(void *opaque)
{
	struct probe_file *file = opaque;
	++file->aborted;
	file->length = 0;
}

static const struct lavxfer_file_ops file_ops = {
	.start = file_start,
	.append = file_append,
	.commit = file_commit,
	.abort = file_abort,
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

static void write_be32(uint8_t *data, uint32_t value)
{
	data[0] = (uint8_t)(value >> 24);
	data[1] = (uint8_t)(value >> 16);
	data[2] = (uint8_t)(value >> 8);
	data[3] = (uint8_t)value;
}

static size_t make_frame(uint8_t *out, uint8_t type, uint32_t session,
			 uint32_t sequence, const uint8_t *payload,
			 uint16_t length)
{
	uint32_t crc;
	size_t i;
	memcpy(out, "LXF1", 4);
	out[4] = 1;
	out[5] = type;
	out[6] = 0;
	out[7] = 0;
	write_be32(out + 8, session);
	write_be32(out + 12, sequence);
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

static int exercise_file_transaction(void)
{
	static const uint8_t expected[] = "cross-language";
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
	struct lavxfer_transfer transfer;
	struct probe_file file = {0};
	uint8_t metadata[8];
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE];
	uint8_t response[LAVXFER_MAX_FRAME_SIZE];
	size_t consumed;
	size_t wire_length;
	int result;
	uint32_t crc = crc32_ieee(expected, sizeof(expected) - 1);

	write_be32(metadata, sizeof(expected) - 1);
	write_be32(metadata + 4, crc);
	if (lavxfer_transfer_init(&transfer, &file_ops, &file,
				  sizeof(file.bytes)))
		return 10;
	wire_length = make_frame(wire, LAVXFER_FRAME_BEGIN, 0x10203040u,
				 0, metadata, sizeof(metadata));
	result = lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed);
	if (result != LAVXFER_ACCEPTED || consumed != wire_length)
		return 11;
	wire_length = make_frame(wire, LAVXFER_FRAME_DATA, 0x10203040u,
				 0, expected, sizeof(expected) - 1);
	result = lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed);
	if (result != LAVXFER_ACCEPTED || consumed != wire_length ||
	    file.length != sizeof(expected) - 1)
		return 12;
	result = lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed);
	if (result != LAVXFER_DUPLICATE || consumed != wire_length ||
	    file.length != sizeof(expected) - 1)
		return 13;
	if (memcmp(file.bytes, expected, sizeof(expected) - 1))
		return 14;
	wire_length = make_frame(wire, LAVXFER_FRAME_COMMIT, 0x10203040u,
				 0, metadata, sizeof(metadata));
	result = lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed);
	if (result != LAVXFER_ACCEPTED || consumed != wire_length ||
	    transfer.transaction.state != LAVXFER_TXN_COMMITTED ||
	    file.committed != 1 ||
	    file.aborted)
		return 15;
	result = lavxfer_encode_ack(response, sizeof(response), 0x12345678u, 7,
				    LAVXFER_FRAME_DATA, 3);
	if (result != (int)sizeof(ack_expected) ||
	    memcmp(response, ack_expected, sizeof(ack_expected)))
		return 20;
	result = lavxfer_encode_error(response, sizeof(response), 0x12345678u, 7,
				      LAVXFER_FRAME_DATA,
				      LAVXFER_ERROR_SEQUENCE);
	if (result != (int)sizeof(error_expected) ||
	    memcmp(response, error_expected, sizeof(error_expected)))
		return 21;

	/* A bad final checksum must discard the temporary object. */
	if (lavxfer_transfer_init(&transfer, &file_ops, &file,
				  sizeof(file.bytes)))
		return 16;
	wire_length = make_frame(wire, LAVXFER_FRAME_BEGIN, 0x10203040u,
				 0, metadata, sizeof(metadata));
	if (lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed) !=
	    LAVXFER_ACCEPTED)
		return 17;
	wire_length = make_frame(wire, LAVXFER_FRAME_DATA, 0x10203040u,
				 0, expected, sizeof(expected) - 1);
	if (lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed) !=
	    LAVXFER_ACCEPTED)
		return 18;
	metadata[7] ^= 1;
	wire_length = make_frame(wire, LAVXFER_FRAME_COMMIT, 0x10203040u,
				 0, metadata, sizeof(metadata));
	if (lavxfer_transfer_feed(&transfer, wire, wire_length, &consumed) !=
	    LAVXFER_REJECTED ||
	    transfer.transaction.state != LAVXFER_TXN_FAILED || file.committed ||
	    file.aborted != 1 || file.length)
		return 19;
	return 0;
}

static uint32_t exercise(void)
{
	/* Exact wire vector generated by tools/mt6261/lavos_xfer_protocol.py. */
	static const uint8_t wire[] = {
		0x4c, 0x58, 0x46, 0x31, 0x01, 0x01, 0x00, 0x00,
		0x10, 0x20, 0x30, 0x40, 0x00, 0x00, 0x00, 0x05,
		0x00, 0x0e, 'c', 'r', 'o', 's', 's', '-', 'l', 'a',
		'n', 'g', 'u', 'a', 'g', 'e', 0xdc, 0xcc, 0x62, 0x48
	};
	static const uint8_t expected[] = "cross-language";
	struct lavxfer_receiver receiver;
	struct probe_capture state = {0};
	size_t consumed, i;
	int result;

	if (lavxfer_receiver_init(&receiver, 0x10203040u, 5))
		return 1;
	for (i = 0; i < sizeof(wire); ++i) {
		result = lavxfer_receiver_feed(&receiver, wire + i, 1, &consumed,
					       capture, &state);
		if (consumed != 1 || result != (i + 1 == sizeof(wire) ?
						LAVXFER_ACCEPTED : LAVXFER_NEED_MORE))
			return 2;
	}
	if (state.count != 1 || state.sequence != 5 || state.length != 14 ||
	    memcmp(state.bytes, expected, 14))
		return 3;
	result = lavxfer_receiver_feed(&receiver, wire, sizeof(wire), &consumed,
					capture, &state);
	if (result != LAVXFER_DUPLICATE || consumed != sizeof(wire) ||
	    state.count != 1)
		return 4;
	return exercise_file_transaction();
}

uint32_t lavxfer_probe_main(void)
{
	return exercise();
}
