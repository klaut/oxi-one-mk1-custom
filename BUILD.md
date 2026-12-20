# Rebuild Custom22

Run [build.py](build.py) from the repository root. The default command produces
`OXI_ONE_MkI_6.0.8-custom.22.syx`. It builds the patches against the original
OXI ONE MkI firmware in a new directory. It runs offline without the
downloadable Custom22 file. It never opens MIDI ports or installs firmware.

## Requirements

The verified build used an Apple silicon Mac, macOS 27.2.1, Xcode 27.0,
Apple clang 21.0.0 (`clang-2100.3.34.2`) and Python 3.13.14. Check your
compiler with `clang --version`. It must support `--target=arm-none-eabi`
and Cortex-M4 Thumb assembly. [requirements.txt](requirements.txt) pins
Capstone 5.0.9, Unicorn 2.1.4 and pyelftools 0.33.

Download the original **MkI 6.0.8** file `oxi_one_6_0_8.syx` from
[OXI's release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8).
The builder checks its SHA-256 against this value.

```text
d02247daecdb1f81f7459f57bac6508da104afc367bc61aa3851d1fb187ea9ef
```

Other toolchains may give different results. The builder checks every stage
against [build-lock.json](build-lock.json). If a checksum differs, check the
input file, compiler and Python packages before trying again. Keep assertions
enabled and leave the checksum checks in place.

## Build the firmware

Use a new or empty output directory each time. From the repository root,
run the following commands with [uv](https://docs.astral.sh/uv/getting-started/installation/).
Replace the path to the official file with your own.

```sh
uv venv --python 3.13.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -B build.py \
  --official /path/to/oxi_one_6_0_8.syx \
  --out build
(cd build && shasum -a 256 -c SHA256SUMS)
```

| Output in `build/` | Contents |
| --- | --- |
| `OXI_ONE_MkI_6.0.8-custom.22.syx` | Installable MkI file, 956,940 bytes |
| `SHA256SUMS` | Checksum for the SysEx file |
| `Custom22-manifest.json` | Patch regions, symbols, version and space usage |
| `clean-build.json` | Tool versions, inputs, hashes and build stages |
| `build.log` | Complete output from the build and any requested tests |
| `work/` | Isolated sources, generated intermediates and detailed reports |

The expected SysEx SHA-256 matches the [download checksum](SHA256SUMS).

```text
3c417e549c5f9df45b3b396d8b0701742ac314761f6f49fb2ab69d564adaa32e
```

The decoded image is 477,184 bytes. Its label is `6.0.8-custom.22` and the
build date is `Dec 20 2026`. Its SHA-256 is shown below.

```text
d133d7b36fa09470f516612e2604309134410b4fdb5e7a7f4234b84946c86240
```

See the [installation guide](README.md#install-it-on-your-mki) before using
the SysEx file. Only the file at the top of the output directory is intended
for installation. The files in `work/` include historical test cases.

## Verify a checkout or download

Run the build entry checks without any firmware. In a complete checkout you
can also check the supplied package, source hashes and verification reports.

```sh
.venv/bin/python -B -m unittest test_build_entrypoint -v
.venv/bin/python -B -m unittest test_release -v
.venv/bin/python -B -m unittest test_live_allocation -v
```

The last command runs [both voice allocation examples](LIVE-VOICE-ALLOCATION-SPEC.md#two-ways-to-change-c-e-and-g)
directly against the supplied Custom22 SysEx. It uses the packages above
and needs neither a device nor a separate copy of the official firmware.

## Run the full tests

The integrated suite uses official **MkII 2.2.10** only as a comparison.
Download the file from [OXI's MkII release](https://github.com/OXI-Instruments/OXI-One-MkII-Releases/releases/tag/2.2.10).
**Never install MkII firmware on the MkI.**

Supply the `.syx` file or the decoded `.bin`. The expected SHA-256 of the
decoded reference is `ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413`.

```sh
.venv/bin/python -B build.py \
  --official /path/to/oxi_one_6_0_8.syx \
  --test \
  --reference-mkii /path/to/OXI_ONE_MKII_2_2_10.syx \
  --out build-tested
.venv/bin/python -B validation/custom22/compare.py build-tested
```

The first command rebuilds Custom22 and its historical test controls, runs
the 133 integrated tests and checks resource use. A missing reference or a
failed check stops the test build before it exports a release file. It writes
`custom22-validation.json` and `custom22-benchmark.json` beside the firmware
on success. The second command independently compares HARMON and SORT across
builds and prints the result as JSON. It also works with the ordinary
`build/` directory from the first example.

Use this entry point for the firmware tests. The historical fixtures exercise
different firmware versions, including versions with known faults. The
integrated runner assigns each check to the appropriate image.

## How the build works

The builder verifies the inputs in [SOURCE_SHA256SUMS](SOURCE_SHA256SUMS),
copies them to a fresh directory and runs these nine stages.

```text
official MkI 6.0.8 → r7 → r11 → Custom12 comparison
official MkI 6.0.8 + Custom12 comparison → Parity8 → Custom18 → Custom19 → Custom20 → Custom21 → Custom22
```

The test build adds 17 historical stages covering r8–r10, Custom11, Opt1,
Unison1, Parity1–7 and Custom14–17. All custom firmware is generated locally.
The builder expands the historical records in [provenance/](provenance/)
only under `work/analysis/`. They supply previous test inputs and reference
hashes. [TESTING.md](TESTING.md) lists the current checks.

The repository contains the patch sources and build tools. OXI's original
application source is separate. See [NOTICE.md](NOTICE.md) for provenance.
