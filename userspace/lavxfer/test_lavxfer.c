#include "lavxfer.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct capture {
	unsigned calls;
	uint32_t session[8];
	uint32_t sequence[8];
	uint16_t length[8];
	uint8_t payload[8][LAVXFER_MAX_PAYLOAD];
};

static int capture_data(void *context, uint32_t session, uint32_t sequence,
			const uint8_t *payload, uint16_t length)
{
	struct capture *capture = context;
	unsigned slot = capture->calls;

	assert(slot < 8);
	capture->session[slot] = session;
	capture->sequence[slot] = sequence;
	capture->length[slot] = length;
	memcpy(capture->payload[slot], payload, length);
	++capture->calls;
	return 0;
}

struct retry_capture {
	unsigned calls;
	struct capture capture;
};

static int fail_once_then_capture(void *context, uint32_t session,
				  uint32_t sequence, const uint8_t *payload,
				  uint16_t length)
{
	struct retry_capture *retry = context;
	if (!retry->calls++)
		return -1;
	return capture_data(&retry->capture, session, sequence, payload, length);
}

static uint32_t crc32_ieee(const uint8_t *data, size_t length)
{
	uint32_t crc = 0xffffffffu;
	size_t i;
	unsigned bit;
	for (i = 0; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0; bit < 8; ++bit)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return crc ^ 0xffffffffu;
}

static size_t make_data(uint8_t *out, uint32_t session, uint32_t sequence,
			const uint8_t *payload, uint16_t length)
{
	uint32_t crc;
	size_t i;
	memcpy(out, "LXF1", 4);
	out[4] = 1;
	out[5] = 1;
	out[6] = 0;
	out[7] = 0;
	for (i = 0; i < 4; ++i) {
		out[8 + i] = (uint8_t)(session >> (24 - i * 8));
		out[12 + i] = (uint8_t)(sequence >> (24 - i * 8));
	}
	out[16] = (uint8_t)(length >> 8);
	out[17] = (uint8_t)length;
	memcpy(out + LAVXFER_HEADER_SIZE, payload, length);
	crc = crc32_ieee(out, LAVXFER_HEADER_SIZE + length);
	for (i = 0; i < 4; ++i)
		out[LAVXFER_HEADER_SIZE + length + i] =
			(uint8_t)(crc >> (24 - i * 8));
	return LAVXFER_HEADER_SIZE + length + LAVXFER_TRAILER_SIZE;
}

static int feed(struct lavxfer_receiver *receiver, const uint8_t *bytes,
		size_t length, struct capture *capture)
{
	size_t consumed = 0;
	int result = lavxfer_receiver_feed(receiver, bytes, length, &consumed,
					   capture_data, capture);
	assert(consumed == length || result != LAVXFER_NEED_MORE);
	return result;
}

static void test_fragmented_payload_and_duplicate(void)
{
	struct lavxfer_receiver receiver;
	struct capture capture = {0};
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE];
	const uint8_t payload[] = { 0, 'A', '\r', '\n', 0xff, 'Z' };
	size_t length = make_data(wire, 17, 0, payload, sizeof(payload));
	size_t i;

	assert(lavxfer_receiver_init(&receiver, 17, 0) == 0);
	for (i = 0; i < length; ++i) {
		int result = feed(&receiver, wire + i, 1, &capture);
		assert(result == (i + 1 == length ? LAVXFER_ACCEPTED :
							 LAVXFER_NEED_MORE));
	}
	assert(capture.calls == 1);
	assert(capture.session[0] == 17 && capture.sequence[0] == 0);
	assert(capture.length[0] == sizeof(payload));
	assert(!memcmp(capture.payload[0], payload, sizeof(payload)));
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_DUPLICATE);
	assert(capture.calls == 1);
}

static void test_python_codec_golden_vector(void)
{
	static const uint8_t wire[] = {
		0x4c, 0x58, 0x46, 0x31, 0x01, 0x01, 0x00, 0x00,
		0x10, 0x20, 0x30, 0x40, 0x00, 0x00, 0x00, 0x05,
		0x00, 0x0e, 'c', 'r', 'o', 's', 's', '-', 'l', 'a',
		'n', 'g', 'u', 'a', 'g', 'e', 0xdc, 0xcc, 0x62, 0x48
	};
	struct lavxfer_receiver receiver;
	struct capture capture = {0};

	assert(lavxfer_receiver_init(&receiver, 0x10203040u, 5) == 0);
	assert(feed(&receiver, wire, sizeof(wire), &capture) == LAVXFER_ACCEPTED);
	assert(capture.calls == 1 && capture.sequence[0] == 5);
	assert(capture.length[0] == 14);
	assert(!memcmp(capture.payload[0], "cross-language", 14));
}

static void test_concatenated_frames_are_retained_one_at_a_time(void)
{
	struct lavxfer_receiver receiver;
	struct capture capture = {0};
	uint8_t wire[128];
	size_t a = make_data(wire, 3, 4, (const uint8_t *)"first", 5);
	size_t b = make_data(wire + a, 3, 5, (const uint8_t *)"second", 6);
	size_t consumed = 0;
	int result;

	assert(lavxfer_receiver_init(&receiver, 3, 4) == 0);
	result = lavxfer_receiver_feed(&receiver, wire, a + b, &consumed,
					       capture_data, &capture);
	assert(result == LAVXFER_ACCEPTED && consumed == a + b);
	assert(capture.calls == 1 && receiver.buffered == b);
	result = lavxfer_receiver_feed(&receiver, NULL, 0, &consumed,
					       capture_data, &capture);
	assert(result == LAVXFER_ACCEPTED && consumed == 0);
	assert(capture.calls == 2 && receiver.buffered == 0);
	assert(capture.sequence[1] == 5 && capture.length[1] == 6);
	assert(!memcmp(capture.payload[1], "second", 6));
}

static void test_corruption_resynchronizes_without_delivery(void)
{
	struct lavxfer_receiver receiver;
	struct capture capture = {0};
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE * 2];
	size_t bad = make_data(wire, 7, 0, (const uint8_t *)"bad", 3);
	size_t good;
	size_t consumed = 0;
	int result;

	wire[bad - 1] ^= 0x40;
	good = make_data(wire + bad, 7, 0, (const uint8_t *)"good", 4);
	assert(lavxfer_receiver_init(&receiver, 7, 0) == 0);
	result = lavxfer_receiver_feed(&receiver, wire, bad + good, &consumed,
					       capture_data, &capture);
	assert(result == LAVXFER_ACCEPTED && consumed == bad + good);
	assert(capture.calls == 1 && capture.length[0] == 4);
	assert(!memcmp(capture.payload[0], "good", 4));
	assert(receiver.discarded > 0);
}

static void test_wrong_session_and_sequence_gap_fail_closed(void)
{
	struct lavxfer_receiver receiver;
	struct capture capture = {0};
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;

	assert(lavxfer_receiver_init(&receiver, 9, 0) == 0);
	length = make_data(wire, 10, 0, (const uint8_t *)"x", 1);
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_SEQUENCE_ERROR);
	assert(capture.calls == 0);
	assert(lavxfer_receiver_init(&receiver, 9, 0) == 0);
	length = make_data(wire, 9, 1, (const uint8_t *)"x", 1);
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_SEQUENCE_ERROR);
	assert(capture.calls == 0);
}

static void test_callback_failure_retains_frame_for_retry(void)
{
	struct lavxfer_receiver receiver;
	struct retry_capture retry = {0};
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length = make_data(wire, 21, 0, (const uint8_t *)"retry", 5);
	size_t consumed = 0;

	assert(lavxfer_receiver_init(&receiver, 21, 0) == 0);
	assert(lavxfer_receiver_feed(&receiver, wire, length, &consumed,
					     fail_once_then_capture, &retry) ==
	       LAVXFER_CALLBACK_ERROR);
	assert(consumed == length && receiver.buffered == length);
	assert(receiver.expected_sequence == 0 && retry.capture.calls == 0);
	assert(lavxfer_receiver_feed(&receiver, NULL, 0, &consumed,
					     fail_once_then_capture, &retry) ==
	       LAVXFER_ACCEPTED);
	assert(consumed == 0 && receiver.buffered == 0);
	assert(receiver.expected_sequence == 1 && retry.capture.calls == 1);
	assert(!memcmp(retry.capture.payload[0], "retry", 5));
}

static void test_maximum_payload_and_sequence_exhaustion(void)
{
	struct lavxfer_receiver receiver;
	struct capture capture = {0};
	uint8_t payload[LAVXFER_MAX_PAYLOAD];
	uint8_t wire[LAVXFER_MAX_FRAME_SIZE];
	size_t length;
	size_t i;

	for (i = 0; i < sizeof(payload); ++i)
		payload[i] = (uint8_t)(i * 37u);
	assert(lavxfer_receiver_init(&receiver, 12, UINT32_MAX) == 0);
	length = make_data(wire, 12, UINT32_MAX, payload, sizeof(payload));
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_ACCEPTED);
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_DUPLICATE);
	assert(capture.calls == 1 && capture.length[0] == sizeof(payload));
	assert(!memcmp(capture.payload[0], payload, sizeof(payload)));
	length = make_data(wire, 12, 0, (const uint8_t *)"wrap", 4);
	assert(feed(&receiver, wire, length, &capture) == LAVXFER_SEQUENCE_ERROR);
	assert(capture.calls == 1);
}

int main(void)
{
	test_fragmented_payload_and_duplicate();
	test_python_codec_golden_vector();
	test_concatenated_frames_are_retained_one_at_a_time();
	test_corruption_resynchronizes_without_delivery();
	test_wrong_session_and_sequence_gap_fail_closed();
	test_callback_failure_retains_frame_for_retry();
	test_maximum_payload_and_sequence_exhaustion();
	puts("lavxfer: 7 tests passed");
	return 0;
}
