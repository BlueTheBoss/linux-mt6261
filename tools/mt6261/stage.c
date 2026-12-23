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
#ifndef LAVOS_DIAG_STOP
#define LAVOS_DIAG_STOP 0
#endif
#define PMU_KPLED_CON0	(*(volatile uint16_t *)0xa0700c80u)

enum stage_status {
	STAGE_C_ENTRY = 3,
	STAGE_REMAP_CACHE_VALID = 4,
	STAGE_HEADER_VALID = 5,
	STAGE_SOURCE_CRC_VALID = 6,
	STAGE_COPY_COMPLETE = 7,
	STAGE_DEST_CRC_VALID = 8,
	STAGE_FINAL_HANDOFF = 9,
	STAGE_BAD_REMAP = 0x101,
	STAGE_CACHE_ACTIVE = 0x102,
	STAGE_BAD_HEADER = 0x103,
	STAGE_BAD_SOURCE_CRC = 0x104,
	STAGE_BAD_DEST_CRC = 0x105,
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

static void checkpoint(uint32_t value)
{
	__stage_status = value;
#if LAVOS_DIAG_STOP
	if (LAVOS_DIAG_STOP == value) {
		PMU_KPLED_CON0 = 3;
		for (;;)
			__asm__ volatile ("" ::: "memory");
	}
#endif
}

void mt6261_load_image(void)
{
	const volatile uint32_t *header = (const volatile uint32_t *)STAGING;
	const volatile uint8_t *source = (const volatile uint8_t *)(header + 4);
	volatile uint8_t *dest = (volatile uint8_t *)MT6261_IMAGE_BASE;
	volatile uint32_t *tags = (volatile uint32_t *)MT6261_ATAGS;
	volatile uint32_t *trace = (volatile uint32_t *)MT6261_TRACE;
	uint32_t size, end, crc, i;

	checkpoint(STAGE_C_ENTRY);
	if ((EMI_REMAP & 3u) != 3u) {
		__stage_status = STAGE_BAD_REMAP;
		return;
	}
	if (CACHE_CON & 3u) {
		__stage_status = STAGE_CACHE_ACTIVE;
		return;
	}
	checkpoint(STAGE_REMAP_CACHE_VALID);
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
	checkpoint(STAGE_HEADER_VALID);
	if (crc32(source, size) != crc) {
		__stage_status = STAGE_BAD_SOURCE_CRC;
		return;
	}
	checkpoint(STAGE_SOURCE_CRC_VALID);
	for (i = 0; i < size; i++)
		dest[i] = source[i];
	checkpoint(STAGE_COPY_COMPLETE);
	if (crc32(dest, size) != crc) {
		__stage_status = STAGE_BAD_DEST_CRC;
		return;
	}
	checkpoint(STAGE_DEST_CRC_VALID);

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
	checkpoint(STAGE_FINAL_HANDOFF);
	mt6261_enter_image();
}
