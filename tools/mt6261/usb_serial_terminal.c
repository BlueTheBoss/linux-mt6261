/* SPDX-License-Identifier: MIT */
/* Userspace terminal for the MT6261 generic Linux gadget serial function. */
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <libusb-1.0/libusb.h>
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>

#define VID 0x0525
#define PID 0xa4a6
#define CONFIGURATION 1
#define TIMEOUT_MS 250

struct reader_args {
	libusb_device_handle *handle;
	uint8_t endpoint;
	atomic_int stop;
	int trace;
};

static void trace_bytes(const char *direction, unsigned int sequence,
			const unsigned char *data, size_t length)
{
	size_t i;

	fprintf(stderr, "USB %s #%u: %zu byte(s):", direction, sequence, length);
	for (i = 0; i < length; i++)
		fprintf(stderr, " %02x", data[i]);
	fputc('\n', stderr);
}

static int write_all(int fd, const unsigned char *data, size_t length)
{
	size_t done = 0;
	while (done < length) {
		ssize_t n = write(fd, data + done, length - done);
		if (n < 0) {
			if (errno == EINTR)
				continue;
			return -1;
		}
		if (n == 0) {
			errno = EIO;
			return -1;
		}
		done += (size_t)n;
	}
	return 0;
}

static void *read_device(void *opaque)
{
	struct reader_args *a = opaque;
	unsigned char data[64];
	unsigned int sequence = 0;

	while (!atomic_load(&a->stop)) {
		int n = 0;
		int rc = libusb_bulk_transfer(a->handle, a->endpoint, data,
					      sizeof(data), &n, TIMEOUT_MS);
		if (rc && rc != LIBUSB_ERROR_TIMEOUT) {
			fprintf(stderr, "USB IN: %s\n", libusb_error_name(rc));
			atomic_store(&a->stop, 1);
			break;
		}
		if (a->trace && n > 0)
			trace_bytes("IN", ++sequence, data, (size_t)n);
		if (n > 0 && write_all(STDOUT_FILENO, data, (size_t)n) < 0) {
			perror("write stdout");
			atomic_store(&a->stop, 1);
		}
	}
	return NULL;
}

static int find_bulk_pair(libusb_device_handle *handle,
			  int *interface_number, uint8_t *bulk_in, uint8_t *bulk_out)
{
	libusb_device *device = libusb_get_device(handle);
	struct libusb_device_descriptor dd;
	struct libusb_config_descriptor *cfg = NULL;
	int rc, i, j, k;

	rc = libusb_get_device_descriptor(device, &dd);
	if (rc)
		return rc;
	for (i = 0; i < dd.bNumConfigurations; i++) {
		rc = libusb_get_config_descriptor(device, i, &cfg);
		if (rc)
			return rc;
		if (cfg->bConfigurationValue == CONFIGURATION)
			break;
		libusb_free_config_descriptor(cfg);
		cfg = NULL;
	}
	if (!cfg)
		return LIBUSB_ERROR_NOT_FOUND;

	rc = LIBUSB_ERROR_NOT_FOUND;
	for (i = 0; i < cfg->bNumInterfaces; i++) {
		const struct libusb_interface *it = &cfg->interface[i];
		for (j = 0; j < it->num_altsetting; j++) {
			const struct libusb_interface_descriptor *id = &it->altsetting[j];
			uint8_t in = 0, out = 0;
			for (k = 0; k < id->bNumEndpoints; k++) {
				const struct libusb_endpoint_descriptor *ep = &id->endpoint[k];
				if ((ep->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK) !=
				    LIBUSB_TRANSFER_TYPE_BULK)
					continue;
				if (ep->bEndpointAddress & LIBUSB_ENDPOINT_IN)
					in = ep->bEndpointAddress;
				else
					out = ep->bEndpointAddress;
			}
			if (in && out && (in & 0x0f) == (out & 0x0f)) {
				*interface_number = id->bInterfaceNumber;
				*bulk_in = in;
				*bulk_out = out;
				rc = 0;
				goto done;
			}
		}
	}
done:
	libusb_free_config_descriptor(cfg);
	return rc;
}

int main(int argc, char **argv)
{
	libusb_context *ctx = NULL;
	libusb_device_handle *handle = NULL;
	struct reader_args reader;
	pthread_t thread;
	struct termios saved;
	struct pollfd input = { .fd = STDIN_FILENO, .events = POLLIN };
	uint8_t bulk_in = 0, bulk_out = 0;
	int iface = -1, cfg, rc, claimed = 0, raw = 0, thread_started = 0;
	int trace = 0;
	unsigned int out_sequence = 0;
	int i;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--trace"))
			trace = 1;
		else {
			fprintf(stderr, "usage: %s [--trace]\n", argv[0]);
			return 2;
		}
	}

	if (!isatty(STDIN_FILENO)) {
		fprintf(stderr, "run from an interactive terminal\n");
		return 2;
	}
	rc = libusb_init(&ctx);
	if (rc) {
		fprintf(stderr, "libusb_init: %s\n", libusb_error_name(rc));
		return 1;
	}
	handle = libusb_open_device_with_vid_pid(ctx, VID, PID);
	if (!handle) {
		fprintf(stderr, "cannot open %04x:%04x (check device presence and USB permissions)\n",
			VID, PID);
		rc = 1;
		goto done;
	}
	rc = find_bulk_pair(handle, &iface, &bulk_in, &bulk_out);
	if (rc) {
		fprintf(stderr, "configuration %u bulk pair: %s\n",
			CONFIGURATION, libusb_error_name(rc));
		goto done;
	}
	rc = libusb_set_auto_detach_kernel_driver(handle, 1);
	if (rc && rc != LIBUSB_ERROR_NOT_SUPPORTED) {
		fprintf(stderr, "auto-detach: %s\n", libusb_error_name(rc));
		goto done;
	}
	rc = libusb_get_configuration(handle, &cfg);
	if (rc) {
		fprintf(stderr, "get configuration: %s\n", libusb_error_name(rc));
		goto done;
	}
	if (cfg != CONFIGURATION) {
		rc = libusb_set_configuration(handle, CONFIGURATION);
		if (rc) {
			fprintf(stderr, "set configuration: %s\n", libusb_error_name(rc));
			goto done;
		}
	}
	rc = libusb_claim_interface(handle, iface);
	if (rc) {
		fprintf(stderr, "claim interface %d: %s\n", iface, libusb_error_name(rc));
		goto done;
	}
	claimed = 1;
	if (tcgetattr(STDIN_FILENO, &saved)) {
		perror("tcgetattr");
		rc = 1;
		goto done;
	}
	{
		struct termios raw_mode = saved;
		cfmakeraw(&raw_mode);
		if (tcsetattr(STDIN_FILENO, TCSANOW, &raw_mode)) {
			perror("tcsetattr");
			rc = 1;
			goto done;
		}
		raw = 1;
	}
	reader.handle = handle;
	reader.endpoint = bulk_in;
	reader.trace = trace;
	atomic_init(&reader.stop, 0);
	rc = pthread_create(&thread, NULL, read_device, &reader);
	if (rc) {
		fprintf(stderr, "pthread_create: %s\n", strerror(rc));
		rc = 1;
		goto done;
	}
	thread_started = 1;
	fprintf(stderr, "LavOS generic USB serial %04x:%04x, interface %d, OUT=0x%02x IN=0x%02x; Ctrl-C exits.\n",
		VID, PID, iface, bulk_out, bulk_in);
	rc = 0;
	while (!atomic_load(&reader.stop)) {
		int ready = poll(&input, 1, 100);
		if (ready < 0) {
			if (errno == EINTR)
				continue;
			perror("poll stdin");
			rc = 1;
			break;
		}
		if (ready && (input.revents & POLLIN)) {
			unsigned char data[128];
			ssize_t n = read(STDIN_FILENO, data, sizeof(data));
			int sent = 0, transfer_rc;
			if (n <= 0 || memchr(data, 3, (size_t)n))
				break;
			transfer_rc = libusb_bulk_transfer(handle, bulk_out, data,
							    (int)n, &sent, 5000);
			if (transfer_rc || sent != n) {
				fprintf(stderr, "USB OUT: sent %d/%zd: %s\n",
					sent, n, libusb_error_name(transfer_rc));
				rc = 1;
				break;
			}
			if (trace)
				trace_bytes("OUT", ++out_sequence, data, (size_t)sent);
		}
	}

done:
	if (thread_started) {
		atomic_store(&reader.stop, 1);
		pthread_join(thread, NULL);
	}
	if (raw)
		tcsetattr(STDIN_FILENO, TCSANOW, &saved);
	if (claimed)
		libusb_release_interface(handle, iface);
	if (handle)
		libusb_close(handle);
	if (ctx)
		libusb_exit(ctx);
	return rc ? 1 : 0;
}
