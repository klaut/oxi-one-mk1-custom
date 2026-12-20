# Custom21 engineering handoff

Custom21 is the tested MkI 6.0.8 patch release. Start with
[BUILD.md](BUILD.md) to reproduce the package and [TESTING.md](TESTING.md) for the
verification scope. The firmware payload has not changed during this handoff.

The included source is the project’s C/Thumb patches, guarded binary builders,
small ELF relocator and native-code test harness. OXI’s original application
source is not included. The official MkI image is an explicit external input;
the optional MkII reference is only for comparative tests.

The [Custom22 candidate](CUSTOM22.md) has a separate review and hardware checklist. The release evidence below covers Custom21.

## Review map

| Area | Entry points |
| --- | --- |
| Clean build and release pins | [build.py](build.py), [build-lock.json](build-lock.json) |
| Custom21 assignment/load repairs | [build_custom21.py](tools/build_custom21.py), [custom21_transitions.S](patch/custom21_transitions.S), [test_custom21_transitions.py](tests/test_custom21_transitions.py) |
| Allocation compaction and reset | [custom21_capacity.S](patch/custom21_capacity.S), [custom21_reset.S](patch/custom21_reset.S), [voice_slots.c](patch/voice_slots.c) |
| SORT and Unison | [voice_sorted.c](patch/voice_sorted.c), [unison_release.S](patch/unison_release.S), [test_voice_sorted.py](tests/test_voice_sorted.py), [unison_acceptance.py](tools/unison_acceptance.py) |
| Domino, repeats, editing and storage | [domino_extended.h](patch/domino_extended.h), `patch/domino_extended*.c`, [build_domino_extended.py](tools/build_domino_extended.py) |
| LEG and Gate selection | [domino_legato.c](patch/domino_legato.c), [domino_gate_selection.S](patch/domino_gate_selection.S), [test_domino_legato.py](tests/test_domino_legato.py), [test_domino_gate_selection.py](tests/test_domino_gate_selection.py) |
| Container and linker guards | [oxi_syx.py](tools/oxi_syx.py), [thumb_link.py](tools/thumb_link.py) |
| Integrated tests and resources | [audit_custom21.py](tools/audit_custom21.py), [benchmark_custom21.py](tools/benchmark_custom21.py) |

## Custom21 changes to review first

**Live output reassignment:** the native assignment handler changes the owner
map before subsequent note release can find the old owner. The wrapper snapshots
the sixteen CV/Gate owners and gate type/polarity, runs the native handler, then
releases each changed physical output directly. Independent CV and Gate ownership
and unchanged outputs retain their behavior. Velocity-gate disconnection restores
the appropriate idle polarity.

**Cross-mode Domino loading:** shared buffer bytes left by Stochastic/Matriceal
could be interpreted as two owned Domino repeat notes. The patch clears stale
repeat ownership at the validated load boundary when the previous mode differs.
Same-mode Domino loading still releases genuinely owned notes; rejected imports
retain their prior behavior.

The builder only repacks previously recovered allocation regions and adds the
declared hooks. Existing linked Domino sections keep their bytes and addresses.
There is no extra persistent RAM or heap allocation and no change to the MkI
firmware/container size. Exact addresses, original-byte guards and permitted
ranges are in the builder and generated `Custom21-manifest.json`.

## Evidence and boundaries

The fresh handoff run is independent of the earlier 739-method research-repository
audit. That broader historical suite is not this package’s advertised test command.
The focused source set includes the original source files needed by the current
build, its protected historical dependencies, and the complete 122-method
Custom21 acceptance runner.

The device passed seven USB MIDI mode-load/playback checks and the essential
owner-observed rack/persistence checks on 11 October. Physical inverted-gate and
live disconnect/reconnect variants remain covered only offline. Read
[TESTING.md](TESTING.md) before interpreting emulator instruction counts as
physical timing or listening observations as calibrated CV measurements.

The package excludes personal project backups, general research dumps, downloaded
vendor inputs, development environments and old installable releases. Generated
old images are retained only inside a local test build as regression controls.
