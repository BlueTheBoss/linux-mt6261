#ifndef LAVXFER_H
#define LAVXFER_H

#include <stddef.h>
#include <stdint.h>

#define LAVXFER_MAX_PAYLOAD 1024u
#define LAVXFER_HEADER_SIZE 18u
#define LAVXFER_TRAILER_SIZE 4u
#define LAVXFER_MAX_FRAME_SIZE \
    (LAVXFER_HEADER_SIZE + LAVXFER_MAX_PAYLOAD + LAVXFER_TRAILER_SIZE)
#define LAVXFER_ACK_PAYLOAD_SIZE 3u
#define LAVXFER_ERROR_PAYLOAD_SIZE 2u

#define LAVXFER_FRAME_DATA 1u
#define LAVXFER_FRAME_BEGIN 2u
#define LAVXFER_FRAME_ACK 3u
#define LAVXFER_FRAME_COMMIT 4u
#define LAVXFER_FRAME_ERROR 5u

#define LAVXFER_ERROR_MALFORMED 1u
#define LAVXFER_ERROR_UNSUPPORTED 2u
#define LAVXFER_ERROR_LIMIT 3u
#define LAVXFER_ERROR_STORAGE 4u
#define LAVXFER_ERROR_CHECKSUM 5u
#define LAVXFER_ERROR_SEQUENCE 6u
#define LAVXFER_ERROR_TIMEOUT 7u

enum lavxfer_result {
	LAVXFER_ACCEPTED = 1,
	LAVXFER_DUPLICATE = 2,
	LAVXFER_NEED_MORE = 0,
	LAVXFER_INVALID = -1,
	LAVXFER_SEQUENCE_ERROR = -2,
	LAVXFER_CALLBACK_ERROR = -3,
	/* A valid wire frame was permanently rejected by the application. */
	LAVXFER_REJECTED = -4
};

struct lavxfer_receiver {
	uint8_t buffer[LAVXFER_MAX_FRAME_SIZE];
	size_t buffered;
	uint32_t session;
	uint64_t expected_sequence;
	uint32_t last_sequence;
	uint16_t last_length;
	uint8_t last_payload[LAVXFER_MAX_PAYLOAD];
	int have_last;
	uint32_t discarded;
};

typedef int (*lavxfer_data_fn)(void *context, uint32_t session,
			       uint32_t sequence, const uint8_t *payload,
			       uint16_t length);
/* Return 0 to accept, a positive value to reject-and-consume, or negative to
 * report a temporary callback failure and retain the complete frame. */
typedef int (*lavxfer_frame_fn)(void *context, uint8_t type, uint32_t session,
				uint32_t sequence, const uint8_t *payload,
				uint16_t length);

/* Initialize for a single nonzero session and expected first sequence. */
int lavxfer_receiver_init(struct lavxfer_receiver *receiver, uint32_t session,
			  uint32_t first_sequence);
/* Begin with no session; a control callback may bind it after a valid BEGIN. */
int lavxfer_receiver_init_unbound(struct lavxfer_receiver *receiver);

/*
 * Feed arbitrary stream bytes. At most one DATA frame is processed per call.
 * Any remainder stays in the receiver. ACCEPTED means callback completed;
 * DUPLICATE means the exact last frame was recognized and was not delivered.
 */
int lavxfer_receiver_feed(struct lavxfer_receiver *receiver,
			  const uint8_t *input, size_t input_length,
			  size_t *consumed, lavxfer_data_fn on_data,
			  void *context);

/* Like feed(), but dispatches at most one CRC-checked control or DATA frame. */
int lavxfer_receiver_feed_frames(struct lavxfer_receiver *receiver,
				 const uint8_t *input, size_t input_length,
				 size_t *consumed, lavxfer_frame_fn on_frame,
				 void *context);

/*
 * Encode fixed ACK/ERROR response frames into caller storage. ACK payload is
 * {accepted frame type, accepted payload length (BE16)}; ERROR payload is
 * {rejected frame type, stable error code}. Return encoded size or INVALID.
 */
int lavxfer_encode_ack(uint8_t *output, size_t capacity, uint32_t session,
		       uint32_t sequence, uint8_t frame_type,
		       uint16_t accepted_length);
int lavxfer_encode_error(uint8_t *output, size_t capacity, uint32_t session,
			 uint32_t sequence, uint8_t frame_type,
			 uint8_t error_code);

#endif
