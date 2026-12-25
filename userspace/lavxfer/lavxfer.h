#ifndef LAVXFER_H
#define LAVXFER_H

#include <stddef.h>
#include <stdint.h>

#define LAVXFER_MAX_PAYLOAD 1024u
#define LAVXFER_HEADER_SIZE 18u
#define LAVXFER_TRAILER_SIZE 4u
#define LAVXFER_MAX_FRAME_SIZE \
    (LAVXFER_HEADER_SIZE + LAVXFER_MAX_PAYLOAD + LAVXFER_TRAILER_SIZE)

enum lavxfer_result {
	LAVXFER_ACCEPTED = 1,
	LAVXFER_DUPLICATE = 2,
	LAVXFER_NEED_MORE = 0,
	LAVXFER_INVALID = -1,
	LAVXFER_SEQUENCE_ERROR = -2,
	LAVXFER_CALLBACK_ERROR = -3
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

/* Initialize for a single nonzero session and expected first sequence. */
int lavxfer_receiver_init(struct lavxfer_receiver *receiver, uint32_t session,
			  uint32_t first_sequence);

/*
 * Feed arbitrary stream bytes. At most one DATA frame is processed per call.
 * Any remainder stays in the receiver. ACCEPTED means callback completed;
 * DUPLICATE means the exact last frame was recognized and was not delivered.
 */
int lavxfer_receiver_feed(struct lavxfer_receiver *receiver,
			  const uint8_t *input, size_t input_length,
			  size_t *consumed, lavxfer_data_fn on_data,
			  void *context);

#endif
