# Third-party software inventory

This inventory covers dependencies currently used by LavEmu. It does not
include the pinned legacy repository's private firmware dumps, which are not
redistributed, or prospective application backends that have not been chosen.
No emulator dependency is vendored in this repository.

| Project | Pinned package | Purpose | License/source | Local modifications |
|---|---|---|---|---|
| Unicorn Engine | Python package `unicorn==2.1.4` | Host-side ARM instruction execution backend | GPL-2.0-only; [upstream README](https://github.com/unicorn-engine/unicorn/blob/master/README.md) and [COPYING](https://github.com/unicorn-engine/unicorn/blob/master/COPYING) | None. LavEmu system/device models are separate project code. |
| Capstone | Python package `capstone==5.0.9`; bundled engine API reports 5.0.7 | ARM disassembly and policy checks | BSD-3-Clause; [upstream project](https://github.com/capstone-engine/capstone) | None. The project's license notice is reproduced below. |

The locally installed Unicorn wheel's package metadata says “BSD License”,
while Unicorn upstream identifies the engine as GPLv2. Treat the upstream
`COPYING` file as controlling and review the exact distribution artifact before
redistributing it. The current project uses the dependency from the host
environment and does not include a wheel or native library in repository
artifacts.

No BusyBox, libc, LVGL, codec, image decoder or application backend has yet
been selected or copied. Add each selected dependency here with its exact
version, upstream source, license, local changes and required notices before
including it in a LavOS or LavEmu artifact.

## Capstone BSD-3-Clause notice

Capstone has been designed and implemented by Nguyen Anh Quynh
`<aquynh@gmail.com>`. See <https://www.capstone-engine.org>.

Copyright (c) 2013, COSEINC. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
3. Neither the name of the developer(s) nor the names of its contributors may
   be used to endorse or promote products derived from this software without
   specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS “AS IS”
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
