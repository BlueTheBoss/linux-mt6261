#include "lavxfer.h"

/* Keep this parser freestanding-buildable; libc supplies these in userspace. */
extern void *memcpy(void *destination, const void *source, size_t length);
extern void *memmove(void *destination, const void *source, size_t length);
extern void *memset(void *destination, int value, size_t length);
extern int memcmp(const void *left, const void *right, size_t length);

#define LAVXFER_DATA 1u

static uint32_t read_be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
	       ((uint32_t)p[2] << 8) | p[3];
}

static uint16_t read_be16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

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

int lavxfer_receiver_init(struct lavxfer_receiver *receiver, uint32_t session,
			  uint32_t first_sequence)
{
	if (!receiver || !session)
		return LAVXFER_INVALID;
	memset(receiver, 0, sizeof(*receiver));
	receiver->session = session;
	receiver->expected_sequence = first_sequence;
	return 0;
}

static size_t magic_prefix_suffix(const uint8_t *p, size_t length)
{
	static const uint8_t magic[] = { 'L', 'X', 'F', '1' };
	size_t keep;

	for (keep = length < 3 ? length : 3; keep; --keep)
		if (!memcmp(p + length - keep, magic, keep))
			return keep;
	return 0;
}

static int discard_to_magic(struct lavxfer_receiver *r)
{
	static const uint8_t magic[] = { 'L', 'X', 'F', '1' };
	size_t i;
	size_t keep;

	for (i = 0; i + sizeof(magic) <= r->buffered; ++i)
		if (!memcmp(r->buffer + i, magic, sizeof(magic)))
			break;
	if (i + sizeof(magic) <= r->buffered) {
		if (i) {
			memmove(r->buffer, r->buffer + i, r->buffered - i);
			r->buffered -= i;
			r->discarded += (uint32_t)i;
		}
		return 0;
	}
	keep = magic_prefix_suffix(r->buffer, r->buffered);
	if (r->buffered > keep) {
		r->discarded += (uint32_t)(r->buffered - keep);
		if (keep)
			memmove(r->buffer, r->buffer + r->buffered - keep, keep);
		r->buffered = keep;
	}
	return 0;
}

static int process_frame(struct lavxfer_receiver *r, lavxfer_data_fn callback,
			 void *context)
{
	uint8_t *p = r->buffer;
	uint16_t length;
	size_t frame_size;
	uint32_t session, sequence, claimed_crc;
	int duplicate = 0;

	if (r->buffered < LAVXFER_HEADER_SIZE)
		return LAVXFER_NEED_MORE;
	length = read_be16(p + 16);
	if (length > LAVXFER_MAX_PAYLOAD || p[4] != 1 || p[5] != LAVXFER_DATA ||
	    p[6] != 0 || p[7] != 0) {
		memmove(p, p + 1, --r->buffered);
		++r->discarded;
		return LAVXFER_NEED_MORE;
	}
	frame_size = LAVXFER_HEADER_SIZE + length + LAVXFER_TRAILER_SIZE;
	if (r->buffered < frame_size)
		return LAVXFER_NEED_MORE;
	claimed_crc = read_be32(p + LAVXFER_HEADER_SIZE + length);
	if (crc32_ieee(p, LAVXFER_HEADER_SIZE + length) != claimed_crc) {
		memmove(p, p + 1, --r->buffered);
		++r->discarded;
		return LAVXFER_NEED_MORE;
	}
	session = read_be32(p + 8);
	sequence = read_be32(p + 12);
	if (!session || session != r->session)
		return LAVXFER_SEQUENCE_ERROR;
	if (sequence == r->expected_sequence) {
		if (!callback || callback(context, session, sequence,
					  p + LAVXFER_HEADER_SIZE, length))
			return LAVXFER_CALLBACK_ERROR;
		memcpy(r->last_payload, p + LAVXFER_HEADER_SIZE, length);
		r->last_length = length;
		r->last_sequence = sequence;
		r->have_last = 1;
		++r->expected_sequence;
	} else if (r->have_last && sequence == r->last_sequence &&
		   length == r->last_length &&
		   !memcmp(r->last_payload, p + LAVXFER_HEADER_SIZE, length)) {
		duplicate = 1;
	} else {
		return LAVXFER_SEQUENCE_ERROR;
	}
	r->buffered -= frame_size;
	if (r->buffered)
		memmove(r->buffer, r->buffer + frame_size, r->buffered);
	return duplicate ? LAVXFER_DUPLICATE : LAVXFER_ACCEPTED;
}

int lavxfer_receiver_feed(struct lavxfer_receiver *r, const uint8_t *input,
			  size_t input_length, size_t *consumed,
			  lavxfer_data_fn callback, void *context)
{
	int result;
	size_t copied;

	if (!r || (!input && input_length) || !consumed || !callback)
		return LAVXFER_INVALID;
	*consumed = 0;
	for (;;) {
		if (r->buffered >= 4 && memcmp(r->buffer, "LXF1", 4))
			discard_to_magic(r);
		if (r->buffered >= 4 && !memcmp(r->buffer, "LXF1", 4)) {
			size_t old_buffered = r->buffered;
			result = process_frame(r, callback, context);
			if (result != LAVXFER_NEED_MORE)
				return result;
			/* A bad complete candidate consumed a byte; drain again even
			 * when this call has no input left, since a later frame may
			 * already be buffered behind it. */
			if (r->buffered != old_buffered)
				continue;
		}
		if (*consumed == input_length)
			return LAVXFER_NEED_MORE;
		if (r->buffered == sizeof(r->buffer))
			return LAVXFER_INVALID;
		copied = sizeof(r->buffer) - r->buffered;
		if (copied > input_length - *consumed)
			copied = input_length - *consumed;
		memcpy(r->buffer + r->buffered, input + *consumed, copied);
		r->buffered += copied;
		*consumed += copied;
	}
}
