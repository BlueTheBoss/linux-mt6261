#include "lavxfer.h"

/* Keep this parser freestanding-buildable; libc supplies these in userspace. */
extern void *memcpy(void *destination, const void *source, size_t length);
extern void *memmove(void *destination, const void *source, size_t length);
extern void *memset(void *destination, int value, size_t length);
extern int memcmp(const void *left, const void *right, size_t length);

static uint32_t read_be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
	       ((uint32_t)p[2] << 8) | p[3];
}

static uint16_t read_be16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static void write_be16(uint8_t *p, uint16_t value)
{
	p[0] = (uint8_t)(value >> 8);
	p[1] = (uint8_t)value;
}

static void write_be32(uint8_t *p, uint32_t value)
{
	p[0] = (uint8_t)(value >> 24);
	p[1] = (uint8_t)(value >> 16);
	p[2] = (uint8_t)(value >> 8);
	p[3] = (uint8_t)value;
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

static int encode_response(uint8_t *out, size_t capacity, uint32_t session,
			   uint32_t sequence, uint8_t type,
			   const uint8_t *payload, uint16_t length)
{
	uint32_t crc;
	size_t frame_size = LAVXFER_HEADER_SIZE + length + LAVXFER_TRAILER_SIZE;

	if (!out || !session || !payload || length > LAVXFER_MAX_PAYLOAD ||
	    capacity < frame_size)
		return LAVXFER_INVALID;
	memcpy(out, "LXF1", 4);
	out[4] = 1;
	out[5] = type;
	out[6] = 0;
	out[7] = 0;
	write_be32(out + 8, session);
	write_be32(out + 12, sequence);
	write_be16(out + 16, length);
	memcpy(out + LAVXFER_HEADER_SIZE, payload, length);
	crc = crc32_ieee(out, LAVXFER_HEADER_SIZE + length);
	write_be32(out + LAVXFER_HEADER_SIZE + length, crc);
	return (int)frame_size;
}

int lavxfer_encode_ack(uint8_t *output, size_t capacity, uint32_t session,
		       uint32_t sequence, uint8_t frame_type,
		       uint16_t accepted_length)
{
	uint8_t payload[LAVXFER_ACK_PAYLOAD_SIZE];

	if ((frame_type != LAVXFER_FRAME_BEGIN && frame_type != LAVXFER_FRAME_DATA &&
	     frame_type != LAVXFER_FRAME_COMMIT) ||
	    accepted_length > LAVXFER_MAX_PAYLOAD)
		return LAVXFER_INVALID;
	payload[0] = frame_type;
	write_be16(payload + 1, accepted_length);
	return encode_response(output, capacity, session, sequence,
			       LAVXFER_FRAME_ACK, payload, sizeof(payload));
}

int lavxfer_encode_error(uint8_t *output, size_t capacity, uint32_t session,
			 uint32_t sequence, uint8_t frame_type,
			 uint8_t error_code)
{
	uint8_t payload[LAVXFER_ERROR_PAYLOAD_SIZE];

	if (frame_type < LAVXFER_FRAME_DATA || frame_type > LAVXFER_FRAME_ERROR ||
	    error_code < LAVXFER_ERROR_MALFORMED ||
	    error_code > LAVXFER_ERROR_TIMEOUT)
		return LAVXFER_INVALID;
	payload[0] = frame_type;
	payload[1] = error_code;
	return encode_response(output, capacity, session, sequence,
			       LAVXFER_FRAME_ERROR, payload, sizeof(payload));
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

int lavxfer_receiver_init_unbound(struct lavxfer_receiver *receiver)
{
	if (!receiver)
		return LAVXFER_INVALID;
	memset(receiver, 0, sizeof(*receiver));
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

static int process_frame(struct lavxfer_receiver *r, lavxfer_frame_fn callback,
			 void *context)
{
	uint8_t *p = r->buffer;
	uint8_t type;
	uint16_t length;
	size_t frame_size;
	uint32_t session, sequence, claimed_crc;
	int duplicate = 0;

	if (r->buffered < LAVXFER_HEADER_SIZE)
		return LAVXFER_NEED_MORE;
	length = read_be16(p + 16);
	type = p[5];
	if (length > LAVXFER_MAX_PAYLOAD || p[4] != 1 ||
	    type < LAVXFER_FRAME_DATA || type > LAVXFER_FRAME_ERROR ||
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
	if (!session)
		return LAVXFER_SEQUENCE_ERROR;
	if (type == LAVXFER_FRAME_DATA) {
		int callback_result;

		if (!r->session || session != r->session)
			return LAVXFER_SEQUENCE_ERROR;
		if (sequence == r->expected_sequence) {
			callback_result = callback ? callback(context, type, session,
				sequence, p + LAVXFER_HEADER_SIZE, length) : -1;
			if (callback_result < 0)
				return LAVXFER_CALLBACK_ERROR;
			if (callback_result > 0) {
				r->buffered -= frame_size;
				if (r->buffered)
					memmove(r->buffer, r->buffer + frame_size,
						r->buffered);
				return LAVXFER_REJECTED;
			}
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
	} else {
		int callback_result = callback ? callback(context, type, session,
			sequence, p + LAVXFER_HEADER_SIZE, length) : -1;

		if (callback_result < 0)
			return LAVXFER_CALLBACK_ERROR;
		if (callback_result > 0) {
			r->buffered -= frame_size;
			if (r->buffered)
				memmove(r->buffer, r->buffer + frame_size, r->buffered);
			return LAVXFER_REJECTED;
		}
	}
	r->buffered -= frame_size;
	if (r->buffered)
		memmove(r->buffer, r->buffer + frame_size, r->buffered);
	return duplicate ? LAVXFER_DUPLICATE : LAVXFER_ACCEPTED;
}

int lavxfer_receiver_feed_frames(struct lavxfer_receiver *r,
				 const uint8_t *input, size_t input_length,
				 size_t *consumed, lavxfer_frame_fn callback,
				 void *context)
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

struct data_callback_context {
	lavxfer_data_fn callback;
	void *context;
};

static int dispatch_data_only(void *context, uint8_t type, uint32_t session,
			      uint32_t sequence, const uint8_t *payload,
			      uint16_t length)
{
	struct data_callback_context *data = context;

	if (type != LAVXFER_FRAME_DATA)
		return 1;
	return data->callback(data->context, session, sequence, payload, length) ?
		-1 : 0;
}

int lavxfer_receiver_feed(struct lavxfer_receiver *r, const uint8_t *input,
			  size_t input_length, size_t *consumed,
			  lavxfer_data_fn callback, void *context)
{
	struct data_callback_context data;

	if (!callback)
		return LAVXFER_INVALID;
	data.callback = callback;
	data.context = context;
	return lavxfer_receiver_feed_frames(r, input, input_length, consumed,
					    dispatch_data_only, &data);
}
