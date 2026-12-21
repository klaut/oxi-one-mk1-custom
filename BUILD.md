# Rebuild Custom25

Run [build.py](build.py) from the repository root. The default command produces
`OXI_ONE_MkI_6.0.8-custom.25.syx`. It builds the patches against the original
OXI ONE MkI firmware in a new directory. It runs offline without the
downloadable Custom25 file. It never opens MIDI ports or installs firmware.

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
| `OXI_ONE_MkI_6.0.8-custom.25.syx` | Installable MkI file, 956,940 bytes |
| `SHA256SUMS` | Checksum for the SysEx file |
| `Custom25-manifest.json` | Voices page patch, version, checksums and remaining space |
| `clean-build.json` | Tool versions, inputs, hashes and build stages |
| `build.log` | Complete output from the build and any requested tests |
| `work/` | Isolated sources, generated intermediates and detailed reports |

The expected SysEx SHA-256 matches the [download checksum](SHA256SUMS).

```text
9cccf5eda5fde344390839365f225c3d909d26d45759e4fde5d67fd7c2e43a0f
```

The decoded image is 477,184 bytes. Its label is `6.0.8-custom.25` and the
build date is `Dec 20 2026`. Its SHA-256 is shown below.

```text
887633bea151b5855cef5d770603aec17596e62b2d91546300f345c85ac05e4d
```

See the [installation guide](CONTROLS.md#install-it-on-your-mki) before using
the SysEx file. Only the file at the top of the output directory is intended
for installation. The files in `work/` include historical test cases.

## Verify a checkout or download

Run the build entry checks without any firmware. In a complete checkout you
can also check the supplied package, source hashes and verification reports.

```sh
.venv/bin/python -B -m unittest test_build_entrypoint -v
.venv/bin/python -B -m unittest test_release -v
.venv/bin/python -B -m unittest test_live_allocation test_voices_example -v
```

The last command runs [both live examples](LIVE-VOICE-ALLOCATION-SPEC.md) and the [voice assignment test](test_voices_example.py)
directly against the supplied Custom25 SysEx. It uses the packages above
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

The first command builds Custom25, runs its 66 regression tests and 36 import and restore checks. It also runs 133 tests and resource checks on the earlier Custom22 build and its historical controls. The files `custom22-validation.json` and `custom22-benchmark.json` describe those earlier controls. The second command compares HARMON and SORT on the reference builds.

The build stops before exporting firmware if a required test or checksum fails. See [TESTING.md](TESTING.md) for what was checked on the MkI.

## Make a copy for Custom22

The [pattern tool](tools/voice_pattern_io.py) works on a project file from OXI App. It creates a new file, keeps the notes and Domino settings and removes manual voice choices. It refuses to replace an existing file.

```sh
.venv/bin/python -B tools/voice_pattern_io.py MyProject.oxipro --export-custom22 MyProject-Custom22.oxipro
```

Keep your original project. Use the copy with Custom22. To go back to official 6.0.8, use your backups from official firmware.

## How the build works

The builder verifies the inputs in [SOURCE_SHA256SUMS](SOURCE_SHA256SUMS),
copies them to a fresh directory and runs these twelve stages.

```text
official MkI 6.0.8 → r7 → r11 → Custom12 comparison
official MkI 6.0.8 + Custom12 comparison → Parity8 → Custom18 → Custom19 → Custom20 → Custom21 → Custom22 → Custom23 → Custom24 → Custom25
```

Custom23 is an intermediate build for the Voices page and the Domino fix. Custom24 fixes descending strums. Custom25 updates the Voices pages in Poly and Chord. The output folder contains only the final installable file at the top level.

The test build adds 17 historical stages covering r8–r10, Custom11, Opt1,
Unison1, Parity1–7 and Custom14–17. All custom firmware is generated locally.
The builder expands the historical records in [provenance/](provenance/)
only under `work/analysis/`. They supply previous test inputs and reference
hashes. [TESTING.md](TESTING.md) lists the current checks.

The repository contains the patch sources and build tools. OXI's original
application source is separate. See [NOTICE.md](NOTICE.md) for provenance.
