/* SPDX-License-Identifier: GPL-2.0-only */
#include <stdint.h>
#include <asm/mt6261-boot.h>

/* See pinned legacy firmware/hal/mt6261.h:22–27,245–250 and
 * firmware/boot/start.S:63–70. Read-only checks for the expected handoff.
 */
#define EMI_REMAP	(*(volatile const uint16_t *)0xa0510000u)
#define CACHE_CON	(*(volatile const uint16_t *)0xa0530000u)

#define STAGING		0x00200000u
#define PACKAGE_MAGIC	0x4c415649u
#define TAG_CORE	0x54410001u
#define TAG_MEM		0x54410002u

enum stage_status {
	STAGE_ENTERED = 1,
	STAGE_BAD_REMAP,
	STAGE_CACHE_ACTIVE,
	STAGE_BAD_HEADER,
	STAGE_BAD_SOURCE_CRC,
	STAGE_BAD_DEST_CRC,
	STAGE_JUMP,
};

extern volatile uint32_t __stage_status;
extern void mt6261_enter_image(void) __attribute__((noreturn));

static uint32_t crc32(const volatile uint8_t *bytes, uint32_t size)
{
	uint32_t crc = ~0u;
	while (size--) {
		unsigned int bit;

		crc ^= *bytes++;
		for (bit = 0; bit < 8; bit++)
			crc = (crc >> 1) ^ ((0u - (crc & 1u)) & 0xedb88320u);
	}
	return ~crc;
}

void mt6261_load_image(void)
{
	const volatile uint32_t *header = (const volatile uint32_t *)STAGING;
	const volatile uint8_t *source = (const volatile uint8_t *)(header + 4);
	volatile uint8_t *dest = (volatile uint8_t *)MT6261_IMAGE_BASE;
	volatile uint32_t *tags = (volatile uint32_t *)MT6261_ATAGS;
	volatile uint32_t *trace = (volatile uint32_t *)MT6261_TRACE;
	uint32_t size, end, crc, i;

	__stage_status = STAGE_ENTERED;
	if ((EMI_REMAP & 3u) != 3u) {
		__stage_status = STAGE_BAD_REMAP;
		return;
	}
	if (CACHE_CON & 3u) {
		__stage_status = STAGE_CACHE_ACTIVE;
		return;
	}
	size = header[1];
	end = header[2];
	crc = header[3];
	if (header[0] != PACKAGE_MAGIC ||
	    end <= MT6261_IMAGE_BASE || end > STAGING ||
	    size < 4 || size > end - MT6261_IMAGE_BASE ||
	    size > MT6261_RAM_END - STAGING - 16u) {
		__stage_status = STAGE_BAD_HEADER;
		return;
	}
	if (crc32(source, size) != crc) {
		__stage_status = STAGE_BAD_SOURCE_CRC;
		return;
	}
	for (i = 0; i < size; i++)
		dest[i] = source[i];
	if (crc32(dest, size) != crc) {
		__stage_status = STAGE_BAD_DEST_CRC;
		return;
	}

	/* Invalidate the previous trace identifier before publishing the jump. */
	trace[MT6261_TRACE_MAGIC_OFF / 4] = 0;
	tags[0] = 5;
	tags[1] = TAG_CORE;
	tags[2] = 1;
	tags[3] = 4096;
	tags[4] = 0;
	tags[5] = 4;
	tags[6] = TAG_MEM;
	tags[7] = MT6261_RAM_END;
	tags[8] = 0;
	tags[9] = 0;
	tags[10] = 0;
	__stage_status = STAGE_JUMP;
	mt6261_enter_image();
}
