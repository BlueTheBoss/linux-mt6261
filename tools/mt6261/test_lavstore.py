"""Host unit tests for userspace/lavshell/src/lavstore.c."""

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LAVSTORE_C = ROOT / "userspace/lavshell/src/lavstore.c"
LAVSTORE_INC = ROOT / "userspace/lavshell/include"


class LavStoreTests(unittest.TestCase):
    def test_probe_path_atomic_write_and_stream_copy(self):
        harness = r"""
#include "lavstore.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    lavstore_info_t info;
    char p1[160], p2[160];
    uint32_t copied = 0;
    char payload[1200];
    char readback[1200];
    FILE *f;
    size_t n, i;

    assert(argc == 2);
    assert(setenv("LAVOS_DATA_DIR", argv[1], 1) == 0);
    lavstore_probe(&info);
    assert(strcmp(info.root, argv[1]) == 0);
    assert(info.writable == 1 && info.persistent == 1);
    assert(strcmp(lavstore_tier_label(&info), "DATA RW") == 0);

    /* Reject traversal */
    assert(lavstore_path("..", "a.txt", p1, sizeof(p1)) < 0);
    assert(lavstore_path("notes", "../x", p1, sizeof(p1)) < 0);
    assert(lavstore_path("notes", "a/b", p1, sizeof(p1)) < 0);
    assert(lavstore_path("notes", ".", p1, sizeof(p1)) < 0);

    /* Build valid paths and auto-create subdir */
    assert(lavstore_path("notes", "doc1.txt", p1, sizeof(p1)) == 0);
    assert(lavstore_path("notes", "doc2.txt", p2, sizeof(p2)) == 0);

    for (i = 0; i < sizeof(payload); i++) payload[i] = (char)('A' + (i % 26));
    assert(lavstore_write_atomic(p1, payload, sizeof(payload)) == 0);

    /* Streaming copy across multiple 512 B chunks */
    assert(lavstore_copy_stream(p1, p2, &copied) == 0);
    assert(copied == sizeof(payload));

    f = fopen(p2, "rb");
    assert(f != NULL);
    n = fread(readback, 1, sizeof(readback), f);
    fclose(f);
    assert(n == sizeof(payload));
    assert(memcmp(payload, readback, sizeof(payload)) == 0);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "harness.c"
            exe = tdir / "harness"
            data = tdir / "data"
            src.write_text(harness)
            subprocess.run(
                ["cc", "-O2", "-Wall", "-Wextra", f"-I{LAVSTORE_INC}",
                 str(LAVSTORE_C), str(src), "-o", str(exe)],
                check=True,
            )
            subprocess.run([str(exe), str(data)], check=True)


if __name__ == "__main__":
    unittest.main()
