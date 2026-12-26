"""Host checks of prepared MT6261 request code. No USB or device access."""

import subprocess
from pathlib import Path


def test_read_only_host():
    root = Path(__file__).resolve().parents[2]
    kernel = root / "build/prepared/linux-3.18.140"
    mach = kernel / "arch/arm/mach-mt6261"
    host = (mach / "msdc_host.c").read_text()
    common = (mach / "msdc.h").read_text()
    transport = (mach / "msdc_r2_diag.c").read_text()
    send = transport[transport.index("#define CMDSTA_READY"):transport.index("void __init mt6261_msdc_setup")]
    out = root / "build/msdc-host-check"
    out.mkdir(exist_ok=True)
    code = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#include <linux/mmc/mmc.h>
#define __iomem
#define __init
#define BIT(n) (1U << (n))
#define MMC_DATA_READ BIT(9)
#define MMC_DATA_WRITE BIT(8)
#define pr_err printf
struct mmc_card {u32 rca; bool block;};
struct mmc_host {struct mmc_card *card;};
struct mmc_data {unsigned int blocks,blksz,flags,sg_len,bytes_xfered; void *sg; int error;};
struct mmc_command {u32 opcode,arg,resp[4]; int error;};
struct mmc_request {struct mmc_command *cmd; struct mmc_data *data; void *sbc,*stop;};
#define mmc_card_sd(c) true
#define mmc_card_readonly(c) true
#define mmc_card_blockaddr(c) ((c)->block)
static int sent,done,remaining,blocklen;
static u32 next_event, event, command_event, arg, word, busy;
static int issued, delay, armed, early, next_early;
#define IS_ENABLED(x) (x)
static u64 now;
static u64 ktime_get_ns(void) { return now += 10000000; }
static void mmc_request_done(struct mmc_host *h,struct mmc_request *m) {done++;}
static unsigned int sg_copy_from_buffer(void *sg,int n,void *b,unsigned int len) {
    memcpy(sg,b,len);return len;
}
""" + common + r"""
static void writel(u32 value, void *p) {
    switch ((uintptr_t)p) {
    case SDC_CFG: blocklen=value&4095; break;
    case SDC_ARG: assert(!armed); armed=1; arg=value; break;
    case SDC_CMD:
        assert(armed && !issued && !(value&BIT(13)));
        armed=0; issued=1; word=value; sent++;
        if (word==0x891) {
            remaining=blocklen/4;
            event=next_event;
            early=next_early;
        }
        if (word==0x90) assert(arg==512);
        if (word==0x8d) assert(arg==0x10000);
        break;
    default: assert(0);
    }
}
static u32 readl(void *p) {
    switch ((uintptr_t)p) {
    case MSDC_BASE+4: return early || !remaining ? 2 : 0;
    case MSDC_BASE+16: assert(remaining); return remaining--;
    case SDC_CMDSTA:
        if (!issued) return 2; /* stale timeout must be ignored */
        if (delay>0) { delay--; return 0; }
        issued=0;
        return command_event;
    case SDC_DATSTA: {
        /* Simulate read-clear, including BLKDONE before the FIFO drains. */
        u32 result=event;
        event=0;
        early=0;
        return result;
    }
    case SDC_RESP0: return 0x900;
    case SDC_CFG: return 0;
    case SDC_STA: return busy;
    default: assert(0);
    }
}
""" + send + r"""
static void poll(int b,int wait,u32 status,int expected) {
    u32 result=0;
    busy=b; delay=wait; command_event=status; now=0;
    assert(mt6261_msdc_send(0,0,&result)==expected);
    assert(sent==!b);
    assert(!armed && !word && !arg && result==status && now<400000000);
    if (CONFIG_MT6261_MSDC_CMD0_TRACE && !busy)
        assert(trace.first==(wait ? 0 : status));
    busy=issued=sent=0;
}
static struct mt6261_slot mock;
#define mmc_priv(h) (&mock)
""" + host[host.index("#define MSDC_STA"):host.index("static int sd_read_only")] + r"""
int main(void) {
    struct mmc_card card={1,true};
    struct mmc_host h={&card};
    struct mmc_command c={0};
    u32 buf[128]={0};
    struct mmc_data d={1,512,MMC_DATA_WRITE,1,0,buf,0};
    struct mmc_request m={&c,&d,NULL,NULL};
    poll(1,0,0,-EBUSY);
    poll(0,0,1,0);
    poll(0,3,1,0);
    poll(0,50,0,-ETIMEDOUT);
    poll(0,0,2,-ETIMEDOUT);
    poll(0,0,4,-EILSEQ);
    poll(0,0,5,-EILSEQ);
    poll(0,0,7,-ETIMEDOUT);
    command_event=1;
    for (c.opcode=0;c.opcode<64;c.opcode++) {
        sd_request(&h,&m);
        assert(c.error && sent==0);
        m.data=NULL;
        if (c.opcode==24 || c.opcode==25 || (c.opcode>=32 && c.opcode<=38)
             || c.opcode==42 || c.opcode==52 || c.opcode==56) {
            sd_request(&h,&m); assert(c.error && !sent);
        }
        m.data=&d;
    }
    d.flags=MMC_DATA_READ;c.opcode=6;c.arg=0x80fffff0;d.blksz=64;
    sd_request(&h,&m);assert(c.error && !sent);
    c.opcode=17;c.arg=0;d.blksz=512;d.blocks=2;
    sd_request(&h,&m);assert(c.error && !sent);
    d.blocks=1;next_event=1;done=0;
    sd_request(&h,&m);
    assert(done==1 && sent==2 && !c.error && !d.error && d.bytes_xfered==512);
    for(int i=0;i<128;i++)assert(buf[i]==128-i);
    card.block=false;mock.ready=false;next_event=1;next_early=1;
    sd_request(&h,&m);assert(done==2 && sent==5 && !c.error && !d.error && !event);
    next_early=0;
    for(int i=0;i<3;i++) {
        next_event=i==0?4:i==1?2:0;mock.failed=false;d.bytes_xfered=0;buf[0]=42;
        sd_request(&h,&m);
        assert(mock.failed && d.error==(i?-ETIMEDOUT:-EILSEQ));
        assert(!d.bytes_xfered && buf[0]==42 && !remaining);
        int last=sent;
        sd_request(&h,&m);assert(sent==last && c.error);
    }
    assert(done==8);
    puts("PASS CMD0 polling, write rejection, command filtering, single-block PIO, SDSC length, CRC, timeout, quarantine");
}
"""
    for trace in (0, 1):
        subprocess.run(
            ["gcc", "-std=c11", "-Wall", "-Werror", "-I", kernel / "include",
             f"-DCONFIG_MT6261_MSDC_CMD0_TRACE={trace}",
             "-x", "c", "-", "-o", out / "test"],
            input=code, text=True, check=True,
        )
        subprocess.run([out / "test"], check=True, timeout=5)


if __name__ == "__main__":
    test_read_only_host()
