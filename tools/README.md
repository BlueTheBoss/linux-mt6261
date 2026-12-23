# Host tools

`make size-report` runs `kernel_size_report.py` against the ARM NOMMU
reference output. The report uses GNU Binutils to show ELF headers,
attributes, segments and sections, plus binary sizes and SHA-256 digests.
It needs Python 3 and the pinned ARM cross tools. It uses only host files.

The Phase 1 transport audit references the legacy tools in
[Legacy integration](../docs/LEGACY_INTEGRATION.md). The Linux RAM loader
requires a verified boot contract before implementation. The current host
tools offer no device or flash operations.

`make mt6261-audit` audits the native raw Image and SYSRAM stage and writes
a staging package for an independently verified RAM transport. These tools
read host files and invoke the pinned cross tools. The separate device-side
stage reads the documented remap/cache state and copies only within the
provisional RAM ranges. See [MT6261 bring-up](../docs/MT6261_BRINGUP.md).
