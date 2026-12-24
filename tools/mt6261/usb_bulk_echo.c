/* SPDX-License-Identifier: MIT */
#define _POSIX_C_SOURCE 200809L
/* Host-side Gadget Zero source/sink bulk probe. Requires libusb-1.0. */
#include <libusb-1.0/libusb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define VID 0x0525
#define PID 0xa4a0
#define TEST_CONFIG 3
#define TIMEOUT_MS 5000

static double seconds(const struct timespec *a, const struct timespec *b)
{
	return (b->tv_sec - a->tv_sec) + (b->tv_nsec - a->tv_nsec) / 1e9;
}

int main(void)
{
	static const int sizes[] = { 1, 63, 65, 127, 257, 1025, 4095 };
	static const int source_size = 4096;
	libusb_context *ctx = NULL;
	libusb_device_handle *handle = NULL;
	libusb_device *dev;
	struct libusb_config_descriptor *cfg = NULL;
	uint8_t in_ep = 0, out_ep = 0;
	int iface = -1, rc, i, rep;
	struct timespec begin, end;
	unsigned char *out = NULL, *in = NULL;

	rc = libusb_init(&ctx);
	if (rc) { fprintf(stderr, "libusb_init: %s\n", libusb_error_name(rc)); return 1; }
	handle = libusb_open_device_with_vid_pid(ctx, VID, PID);
	if (!handle) { fprintf(stderr, "device %04x:%04x not openable\n", VID, PID); rc = 1; goto done; }
	dev = libusb_get_device(handle);
	{
		struct libusb_device_descriptor desc;
		int index;
		rc = libusb_get_device_descriptor(dev, &desc);
		if (rc) { fprintf(stderr, "read device descriptor: %s\n", libusb_error_name(rc)); goto done; }
		for (index = 0; index < desc.bNumConfigurations; index++) {
			rc = libusb_get_config_descriptor(dev, index, &cfg);
			if (rc) { fprintf(stderr, "read config: %s\n", libusb_error_name(rc)); goto done; }
			if (cfg->bConfigurationValue == TEST_CONFIG) break;
			libusb_free_config_descriptor(cfg); cfg = NULL;
		}
		if (!cfg) { fprintf(stderr, "configuration %u missing\n", TEST_CONFIG); rc = 1; goto done; }
	}
	for (i = 0; i < cfg->bNumInterfaces && iface < 0; i++) {
		const struct libusb_interface *it = &cfg->interface[i];
		int a;
		for (a = 0; a < it->num_altsetting; a++) {
			const struct libusb_interface_descriptor *id = &it->altsetting[a];
			int e;
			for (e = 0; e < id->bNumEndpoints; e++) {
				const struct libusb_endpoint_descriptor *ep = &id->endpoint[e];
				if ((ep->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK) != LIBUSB_TRANSFER_TYPE_BULK)
					continue;
				if (ep->bEndpointAddress & LIBUSB_ENDPOINT_IN) in_ep = ep->bEndpointAddress;
				else out_ep = ep->bEndpointAddress;
			}
			if (in_ep && out_ep) { iface = id->bInterfaceNumber; break; }
		}
	}
	if (iface < 0 || (in_ep & 0x0f) != (out_ep & 0x0f)) {
		fprintf(stderr, "source/sink config lacks a same-number bulk IN/OUT pair\n"); rc = 1; goto done;
	}
	rc = libusb_set_auto_detach_kernel_driver(handle, 1);
	if (rc && rc != LIBUSB_ERROR_NOT_SUPPORTED) {
		fprintf(stderr, "auto-detach: %s\n", libusb_error_name(rc)); goto done;
	}
	rc = libusb_set_configuration(handle, TEST_CONFIG);
	if (rc && rc != LIBUSB_ERROR_BUSY) {
		fprintf(stderr, "set source/sink configuration: %s\n", libusb_error_name(rc)); goto done;
	}
	rc = libusb_claim_interface(handle, iface);
	if (rc) { fprintf(stderr, "claim interface %d: %s\n", iface, libusb_error_name(rc)); goto done; }
	printf("device=%04x:%04x config=%u (Gadget Zero source/sink, zero pattern) interface=%d bulk-out=0x%02x bulk-in=0x%02x\n",
		VID, PID, TEST_CONFIG, iface, out_ep, in_ep);
	for (rep = 0; rep < 3; rep++) for (i = 0; i < (int)(sizeof(sizes)/sizeof(sizes[0])); i++) {
		int n = sizes[i], out_n = 0, in_n = 0, j, bad = 0;
		out = malloc(n); in = malloc(source_size);
		if (!out || !in) { fprintf(stderr, "allocation failed\n"); rc = 1; goto release; }
		memset(out, 0, n);
		memset(in, 0xff, source_size);
		clock_gettime(CLOCK_MONOTONIC, &begin);
		rc = libusb_bulk_transfer(handle, out_ep, out, n, &out_n, TIMEOUT_MS);
		if (rc || out_n != n) {
			clock_gettime(CLOCK_MONOTONIC, &end);
			fprintf(stderr, "rep=%d OUT=%d/%d error=%s elapsed=%.3fs\n",
				rep, out_n, n, libusb_error_name(rc), seconds(&begin, &end));
			goto release;
		}
		rc = libusb_bulk_transfer(handle, in_ep, in, source_size, &in_n, TIMEOUT_MS);
		clock_gettime(CLOCK_MONOTONIC, &end);
		for (j = 0; j < in_n; j++) if (in[j]) { bad = 1; break; }
		if (rc || in_n != source_size || bad) {
			fprintf(stderr, "rep=%d OUT=%d IN=%d/%d error=%s source-payload=FAIL elapsed=%.3fs\n",
				rep, out_n, in_n, source_size, libusb_error_name(rc), seconds(&begin, &end));
			goto release;
		}
		printf("rep=%d OUT=%d zero-validated-by-gadget IN=%d zero-source-verified elapsed=%.3fs\n",
			rep, out_n, in_n, seconds(&begin, &end));
		free(out); free(in); out = in = NULL;
	}
	rc = 0;
release:
	free(out); free(in);
	libusb_release_interface(handle, iface);
done:
	if (cfg) libusb_free_config_descriptor(cfg);
	if (handle) libusb_close(handle);
	libusb_exit(ctx);
	return rc ? 1 : 0;
}
