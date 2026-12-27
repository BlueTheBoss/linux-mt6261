/* SPDX-License-Identifier: GPL-2.0-only
 * hello_native.c - Independent native ARMv5TEJ bFLT SDK example application.
 *
 * Demonstrates a standalone LavOS executable built against uClibc-ng static
 * with zero dependency on LavShell's internal widget tree.
 */
#include <stdio.h>
#include <unistd.h>
#include <sys/utsname.h>

int main(void)
{
    struct utsname uts;
    if (uname(&uts) == 0) {
        printf("lavos-hello: kernel=%s machine=%s pid=%d\n",
               uts.release, uts.machine, (int)getpid());
    } else {
        printf("lavos-hello: pid=%d\n", (int)getpid());
    }
    return 0;
}
