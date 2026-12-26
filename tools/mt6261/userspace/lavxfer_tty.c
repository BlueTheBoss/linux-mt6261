/* SPDX-License-Identifier: GPL-2.0-only */
/* Raw-TTY LXF1 file receiver for LavOS Linux 3.18.140 NOMMU.
 *
 * Uses the audited lavxfer wire parser, file transaction state machine and
 * POSIX atomic temp-file writer to receive one file over a raw TTY (default
 * /dev/ttyGS0) or stdin/stdout, sending ACK/ERROR response frames back.
 *
 * Never writes to physical SD or NOR directly; target directory must already
 * be explicitly authorized (default /tmp capped tmpfs).
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

#include "../../../userspace/lavxfer/lavxfer.h"
#include "../../../userspace/lavxfer/file_txn.h"
#include "../../../userspace/lavxfer/posix_writer.h"
#include "../../../userspace/lavxfer/transfer.h"

#define LAVXFER_TTY_MAX_FILE_BYTES (128u * 1024u)

static int write_all(int fd, const uint8_t *buf, size_t len)
{
	while (len > 0) {
		ssize_t n = write(fd, buf, len);
		if (n <= 0)
			return -1;
		buf += n;
		len -= (size_t)n;
	}
	return 0;
}

static int set_raw_tty(int fd, struct termios *saved)
{
	struct termios t;

	if (!isatty(fd))
		return 0;
	if (tcgetattr(fd, saved) != 0)
		return -1;
	t = *saved;
	t.c_iflag &= (tcflag_t)~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR |
				 IGNCR | ICRNL | IXON | IXOFF);
	t.c_oflag &= (tcflag_t)~OPOST;
	t.c_lflag &= (tcflag_t)~(ECHO | ECHONL | ICANON | ISIG | IEXTEN);
	t.c_cflag &= (tcflag_t)~(CSIZE | PARENB);
	t.c_cflag |= CS8 | CREAD | CLOCAL;
	t.c_cc[VMIN] = 1;
	t.c_cc[VTIME] = 0;
	return tcsetattr(fd, TCSANOW, &t);
}

static int send_ack(int fd, uint32_t session, uint32_t seq, uint8_t frame_type,
		    uint16_t accepted_len)
{
	uint8_t frame[LAVXFER_HEADER_SIZE + LAVXFER_ACK_PAYLOAD_SIZE +
		      LAVXFER_TRAILER_SIZE];
	int n = lavxfer_encode_ack(frame, sizeof(frame), session, seq,
				   frame_type, accepted_len);
	if (n <= 0)
		return -1;
	return write_all(fd, frame, (size_t)n);
}

static int send_error(int fd, uint32_t session, uint32_t seq,
		      uint8_t frame_type, uint8_t code)
{
	uint8_t frame[LAVXFER_HEADER_SIZE + LAVXFER_ERROR_PAYLOAD_SIZE +
		      LAVXFER_TRAILER_SIZE];
	int n = lavxfer_encode_error(frame, sizeof(frame), session, seq,
				     frame_type, code);
	if (n <= 0)
		return -1;
	return write_all(fd, frame, (size_t)n);
}

static int is_safe_basename(const char *name)
{
	if (!name || !name[0])
		return 0;
	if (strcmp(name, ".") == 0 || strcmp(name, "..") == 0)
		return 0;
	if (strchr(name, '/') != NULL)
		return 0;
	return strlen(name) <= 64;
}

int main(int argc, char **argv)
{
	const char *dest_dir = "/tmp";
	const char *dest_name = NULL;
	const char *tty_path = NULL;
	struct termios saved_tty;
	int in_fd = STDIN_FILENO;
	int out_fd = STDOUT_FILENO;
	int dir_fd = -1;
	int opened_tty = 0;
	int saved_ok = 0;
	struct lavxfer_posix_writer writer;
	struct lavxfer_transfer xfer;
	uint8_t rx_buf[256];
	int exit_code = 1;
	int i;

	for (i = 1; i < argc; i++) {
		if (strcmp(argv[i], "--validate-exec") == 0)
			return 0;
		if (strcmp(argv[i], "--dir") == 0 && i + 1 < argc) {
			dest_dir = argv[++i];
		} else if (strcmp(argv[i], "--name") == 0 && i + 1 < argc) {
			dest_name = argv[++i];
		} else if (strcmp(argv[i], "--tty") == 0 && i + 1 < argc) {
			tty_path = argv[++i];
		} else {
			return 2;
		}
	}

	if (!is_safe_basename(dest_name))
		return 2;

	dir_fd = open(dest_dir, O_RDONLY | O_DIRECTORY);
	if (dir_fd < 0)
		return 3;

	if (tty_path) {
		in_fd = open(tty_path, O_RDWR);
		if (in_fd < 0) {
			close(dir_fd);
			return 4;
		}
		out_fd = in_fd;
		opened_tty = 1;
	}

	if (isatty(in_fd) && set_raw_tty(in_fd, &saved_tty) == 0)
		saved_ok = 1;

	if (lavxfer_posix_writer_init(&writer, dir_fd, dest_name) != 0 ||
	    lavxfer_transfer_init(&xfer, lavxfer_posix_writer_ops(), &writer,
				  LAVXFER_TTY_MAX_FILE_BYTES) != 0) {
		if (saved_ok)
			(void)tcsetattr(in_fd, TCSANOW, &saved_tty);
		if (opened_tty)
			close(in_fd);
		close(dir_fd);
		return 5;
	}

	for (;;) {
		ssize_t got = read(in_fd, rx_buf, sizeof(rx_buf));
		size_t off = 0;

		if (got <= 0) {
			lavxfer_transfer_abort(&xfer);
			break;
		}
		while (off < (size_t)got) {
			size_t consumed = 0;
			uint8_t last_type = 0;
			uint32_t last_seq = xfer.receiver.last_sequence;
			uint16_t last_len = xfer.receiver.last_length;
			int rc = lavxfer_transfer_feed(&xfer, rx_buf + off,
						       (size_t)got - off,
						       &consumed);
			if (consumed == 0 && rc == LAVXFER_NEED_MORE)
				break;
			off += consumed;
			if (rc == LAVXFER_NEED_MORE)
				continue;
			if (rc == LAVXFER_ACCEPTED || rc == LAVXFER_DUPLICATE) {
				if (xfer.transaction.state == LAVXFER_TXN_COMMITTED)
					last_type = LAVXFER_FRAME_COMMIT;
				else if (xfer.receiver.last_sequence == 0)
					last_type = LAVXFER_FRAME_BEGIN;
				else
					last_type = LAVXFER_FRAME_DATA;
				(void)send_ack(out_fd, xfer.receiver.session,
					       xfer.receiver.last_sequence,
					       last_type,
					       xfer.receiver.last_length);
				if (xfer.transaction.state == LAVXFER_TXN_COMMITTED) {
					exit_code = 0;
					goto done;
				}
			} else {
				uint8_t err_type = xfer.begun
					? ((rc == LAVXFER_REJECTED)
						? LAVXFER_FRAME_COMMIT
						: LAVXFER_FRAME_DATA)
					: LAVXFER_FRAME_BEGIN;
				uint8_t code = (rc == LAVXFER_SEQUENCE_ERROR)
					? LAVXFER_ERROR_SEQUENCE
					: (rc == LAVXFER_REJECTED)
						? LAVXFER_ERROR_CHECKSUM
						: LAVXFER_ERROR_MALFORMED;
				(void)send_error(out_fd, xfer.receiver.session,
						 last_seq, err_type, code);
				(void)last_len;
				lavxfer_transfer_abort(&xfer);
				goto done;
			}
		}
	}

done:
	if (saved_ok)
		(void)tcsetattr(in_fd, TCSANOW, &saved_tty);
	if (opened_tty)
		close(in_fd);
	close(dir_fd);
	return exit_code;
}
