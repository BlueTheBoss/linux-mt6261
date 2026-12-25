#include "file_txn.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct memory_writer {
	uint8_t bytes[32];
	uint32_t length;
	unsigned commits;
	unsigned aborts;
	int fail_start;
	int fail_append;
	int fail_commit;
};

static int start_bytes(void *context, uint32_t expected_length,
		       uint32_t expected_crc32)
{
	struct memory_writer *writer = context;
	(void)expected_crc32;
	writer->length = 0;
	return writer->fail_start || expected_length > sizeof(writer->bytes) ? -1 : 0;
}

static int append_bytes(void *context, const uint8_t *data, uint32_t length)
{
	struct memory_writer *writer = context;
	if (writer->fail_append || length > sizeof(writer->bytes) - writer->length)
		return -1;
	memcpy(writer->bytes + writer->length, data, length);
	writer->length += length;
	return 0;
}

static int commit_bytes(void *context)
{
	struct memory_writer *writer = context;
	++writer->commits;
	return writer->fail_commit ? -1 : 0;
}

static void abort_bytes(void *context)
{
	struct memory_writer *writer = context;
	++writer->aborts;
	writer->length = 0;
}

static const struct lavxfer_file_ops ops = {
	.start = start_bytes,
	.append = append_bytes,
	.commit = commit_bytes,
	.abort = abort_bytes,
};

/* Independent test oracle for the protocol's IEEE CRC32. */
static uint32_t crc32_ieee(const uint8_t *data, uint32_t length)
{
	uint32_t crc = 0xffffffffu;
	uint32_t i;
	unsigned int bit;

	for (i = 0; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0; bit < 8; ++bit)
			crc = (crc >> 1) ^
			      (0xedb88320u & (0u - (crc & 1u)));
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

static void test_streamed_binary_commit(void)
{
	static const uint8_t payload[] = { 0, 'A', 0xff, '\r', '\n', 'Z' };
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	uint8_t metadata[8];
	uint32_t crc = crc32_ieee(payload, sizeof(payload));

	write_be32(metadata, sizeof(payload));
	write_be32(metadata + 4, crc);
	assert(lavxfer_file_txn_begin_metadata(&txn, &ops, &writer, 9, 0,
						 sizeof(writer.bytes), metadata,
						 sizeof(metadata)) == 0);
	assert(lavxfer_file_txn_data(&txn, 9, 0, payload, 2) == 0);
	assert(lavxfer_file_txn_data(&txn, 9, 1, payload + 2,
				      sizeof(payload) - 2) == 0);
	assert(lavxfer_file_txn_commit_metadata(&txn, 9, 0, metadata,
						 sizeof(metadata)) == 0);
	assert(txn.state == LAVXFER_TXN_COMMITTED);
	assert(writer.commits == 1 && writer.aborts == 0);
	assert(writer.length == sizeof(payload));
	assert(!memcmp(writer.bytes, payload, sizeof(payload)));
}

static void test_control_metadata_fields_and_sequence(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	uint8_t metadata[8];

	write_be32(metadata, 1);
	write_be32(metadata + 4, 0x12345678u);
	assert(lavxfer_file_txn_begin_metadata(&txn, &ops, &writer, 3, 1, 32,
						 metadata, sizeof(metadata)) == -1);
	assert(lavxfer_file_txn_begin_metadata(&txn, &ops, &writer, 3, 0, 32,
						 metadata, sizeof(metadata) - 1) == -1);
	assert(writer.length == 0 && writer.aborts == 0);
	assert(lavxfer_file_txn_begin_metadata(&txn, &ops, &writer, 3, 0, 32,
						 metadata, sizeof(metadata)) == 0);
	assert(lavxfer_file_txn_commit_metadata(&txn, 4, 0, metadata,
						 sizeof(metadata)) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.aborts == 1 && writer.commits == 0);
	assert(lavxfer_file_txn_begin_metadata(&txn, &ops, &writer, 3, 0, 32,
						 metadata, sizeof(metadata)) == 0);
	assert(lavxfer_file_txn_commit_metadata(&txn, 3, 1, metadata,
						 sizeof(metadata)) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED && writer.aborts == 2);
}

static void test_commit_rejects_truncation_and_cleans_up(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "partial";
	uint32_t crc = crc32_ieee(payload, sizeof(payload) - 1);

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 32,
				       sizeof(payload) - 1, crc) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, 3) == 0);
	assert(lavxfer_file_txn_commit(&txn, sizeof(payload) - 1, crc) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.commits == 0 && writer.aborts == 1 && writer.length == 0);
}

static void test_commit_rejects_wrong_digest(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "data";
	uint32_t crc = crc32_ieee(payload, sizeof(payload) - 1);

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 32,
				       sizeof(payload) - 1, crc ^ 1u) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, sizeof(payload) - 1) == 0);
	assert(lavxfer_file_txn_commit(&txn, sizeof(payload) - 1, crc ^ 1u) == -1);
	assert(writer.aborts == 1 && writer.commits == 0);
}

static void test_append_overflow_aborts_before_write(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "too long";

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 4, 4, 0) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, sizeof(payload) - 1) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.aborts == 1 && writer.length == 0);
}

static void test_storage_error_aborts_transaction(void)
{
	struct memory_writer writer = { .fail_append = 1 };
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "x";

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8, 1, 0) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, 1) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.aborts == 1 && writer.length == 0);
}

static void test_commit_error_aborts_temporary_object(void)
{
	struct memory_writer writer = { .fail_commit = 1 };
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "ok";
	uint32_t crc = crc32_ieee(payload, sizeof(payload) - 1);

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8,
				       sizeof(payload) - 1, crc) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, sizeof(payload) - 1) == 0);
	assert(lavxfer_file_txn_commit(&txn, sizeof(payload) - 1, crc) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.commits == 1 && writer.aborts == 1 && writer.length == 0);
}

static void test_begin_limits_and_explicit_abort(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8, 9, 0) == -1);
	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 0, 0, 8, 4, 0) == -1);
	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8, 4, 0) == 0);
	lavxfer_file_txn_abort(&txn);
	assert(txn.state == LAVXFER_TXN_ABORTED && writer.aborts == 1);
	assert(lavxfer_file_txn_append(&txn, (const uint8_t *)"x", 1) == -1);
}

static void test_empty_file_commit(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8, 0, 0) == 0);
	assert(lavxfer_file_txn_commit(&txn, 0, 0) == 0);
	assert(txn.state == LAVXFER_TXN_COMMITTED && writer.commits == 1);
}

static void test_start_error_cleans_partial_temporary_object(void)
{
	struct memory_writer writer = { .fail_start = 1 };
	struct lavxfer_file_txn txn;

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 1, 0, 8, 4, 0) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED && writer.aborts == 1);
}

static void test_data_callback_rejects_gap_and_wrong_session(void)
{
	struct memory_writer writer = {0};
	struct lavxfer_file_txn txn;
	static const uint8_t payload[] = "x";

	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 7, 3, 8, 2, 0) == 0);
	assert(lavxfer_file_txn_data(&txn, 7, 3, payload, 1) == 0);
	assert(lavxfer_file_txn_data(&txn, 7, 5, payload, 1) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED && writer.aborts == 1);
	memset(&writer, 0, sizeof(writer));
	assert(lavxfer_file_txn_begin(&txn, &ops, &writer, 7, 3, 8, 2, 0) == 0);
	assert(lavxfer_file_txn_data(&txn, 8, 3, payload, 1) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED && writer.aborts == 1);
}

int main(void)
{
	test_streamed_binary_commit();
	test_control_metadata_fields_and_sequence();
	test_commit_rejects_truncation_and_cleans_up();
	test_commit_rejects_wrong_digest();
	test_append_overflow_aborts_before_write();
	test_storage_error_aborts_transaction();
	test_commit_error_aborts_temporary_object();
	test_begin_limits_and_explicit_abort();
	test_empty_file_commit();
	test_start_error_cleans_partial_temporary_object();
	test_data_callback_rejects_gap_and_wrong_session();
	puts("lavxfer transaction: 11 tests passed");
	return 0;
}
