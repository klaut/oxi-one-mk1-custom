# Rebuild Custom21

Use the root `build.py`. It creates an isolated source copy, starts with an empty
intermediate-firmware directory, and rebuilds every dependency. It does not read
the downloadable Custom21 file or any previously built custom firmware.

For the optional Custom22 build and its separate checks, see the [candidate guide](CUSTOM22.md). The commands below build the published Custom21 release.

## Requirements

The verified environment is macOS on Apple silicon, Python **3.13.14**, and
**Apple clang 21.0.0 (clang-2100.1.1.101)** from Xcode. Clang must support
`--target=arm-none-eabi` and Cortex-M4 Thumb assembly. Python packages are pinned
in [requirements.txt](requirements.txt): Capstone 5.0.9, Unicorn 2.1.4 and
pyelftools 0.33.

Other Python/compiler/platform combinations have not been verified. The build
rejects changed stage hashes, including compiler output that differs from this
release. Do not remove those guards to obtain an installable file.

Obtain the unmodified **MkI 6.0.8** `oxi_one_6_0_8.syx` from the
[official release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8).
Its SHA-256 must be:

```text
d02247daecdb1f81f7459f57bac6508da104afc367bc61aa3851d1fb187ea9ef
```

The official input is supplied separately. The build never downloads firmware,
opens MIDI ports, or flashes a device.

## Build

From a checkout of this repository, create a fresh environment. These commands
use `uv`, the environment tool used for the clean verification:

```sh
uv venv --python 3.13.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -B build.py \
  --official /path/to/oxi_one_6_0_8.syx \
  --out build
```

Alternatively, create a Python virtual environment with `python3 -m venv .venv`
and install the same requirements with `.venv/bin/python -m pip install -r
requirements.txt`. That alternative setup was not used in the recorded run.
Keep assertions enabled: do not use Python `-O` or `PYTHONOPTIMIZE`.

The output directory must be new or empty. For another run, choose another name
such as `--out build-second`; the command does not delete previous evidence.

Successful output includes:

| File | Purpose |
| --- | --- |
| `build/OXI_ONE_MkI_6.0.8-custom.21.syx` | Verified installable MkI package |
| `build/SHA256SUMS` | Checksum of that package |
| `build/Custom21-manifest.json` | Patch regions, symbols, hashes and resource accounting |
| `build/clean-build.json` | Input/source hashes, tool versions and completed build stages |
| `build/build.log` | Complete build output |
| `build/work/` | Isolated sources, generated intermediates and detailed reports |

Expected Custom21 SysEx SHA-256:

```text
88e0d41ed04d930e16d5c630a8c8e97ea64b0531b031955eb541b922ce1c3905
```

Expected decoded image SHA-256:

```text
d929aeb4e7c46b5863539d498d4c1ed6f8924052cb7905ccc9222e47a1488a90
```

The SysEx is 956,940 bytes; the image is 477,184 bytes. Its device label is
`6.0.8-custom.21`, with build date `Oct 10 2026`.

## Run the tests

Five entry-point checks need no vendor firmware:

```sh
.venv/bin/python -B -m unittest test_build_entrypoint -v
```

The full acceptance run needs the exact official **MkII 2.2.10** release as a
behavioral reference. Obtain it from
[OXI’s MkII release](https://github.com/OXI-Instruments/OXI-One-MkII-Releases/releases/tag/2.2.10).
Supply the `.syx` file or its decoded `.bin`. The decoded reference hash is:

```text
ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413
```

This reference is used only by the tests. **Never install MkII firmware on MkI.**

```sh
.venv/bin/python -B build.py \
  --official /path/to/oxi_one_6_0_8.syx \
  --test \
  --reference-mkii /path/to/OXI_ONE_MKII_2_2_10.syx \
  --out build-tested
```

This rebuilds Custom21 and its historical test controls, runs **122 integrated
acceptance methods** (including nested cases), and runs the resource checks.
It requires all 122 methods; a missing reference never silently reduces the suite.
The acceptance and resource JSON reports are exported beside `clean-build.json`.
If building or testing fails, no release file is exported to the output root.

Run this entry point instead of generic test discovery. The retained historical
test files contain fixtures for several different release contexts; the integrated
runner explicitly binds the appropriate behavior checks to Custom21. It keeps
known-failing historical images as negative controls.

## Dependency chain and provenance

The release chain is:

```text
official MkI 6.0.8 → r7 → r11 → Custom12 comparison
official MkI 6.0.8 + Custom12 comparison → Parity8 → Custom18 → Custom19 → Custom20 → Custom21
```

Every stage is generated during this invocation and checked against
[build-lock.json](build-lock.json). The full test run additionally generates
r8–r10, Custom11, Opt1, Unison1, Parity1–7 and Custom14–17 controls from the same MkI input.

The audited builders are copied unchanged. Some historical `build_from_official`
helpers assume a cached Custom18 file, so they are not clean build entry points.
The root script explicitly regenerates that dependency before those helpers can
be reached by regression tests.

[SOURCE_SHA256SUMS](SOURCE_SHA256SUMS) pins all supplied original source and
provenance inputs. The compressed JSON files in [provenance/](provenance/) are
unchanged historical audit records required by the builders’ source guards.
They are expanded only inside `build/work/analysis`. They are not newly run tests.
One small historical MIDI capture preserves a known model/device disagreement
used by a regression test. New results are written separately under the chosen
output directory.

This is a reproducible patch build on a pinned vendor image. It is not a complete
vendor firmware source tree or a build of the original application from source.
