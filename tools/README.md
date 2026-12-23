# Host tools

`make size-report` runs `kernel_size_report.py` against the ARM NOMMU
reference output. The report uses GNU Binutils to show ELF headers,
attributes, segments and sections, plus binary sizes and SHA-256 digests.
It needs Python 3 and the pinned ARM cross tools. It uses only host files.

The Phase 1 transport audit references the legacy tools in
[Legacy integration](../docs/LEGACY_INTEGRATION.md). The Linux RAM loader
requires a verified boot contract before implementation. The current host
tools offer no device or flash operations.
