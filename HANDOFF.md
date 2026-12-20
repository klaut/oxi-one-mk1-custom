# Custom22 engineering notes

Custom22 builds on [Custom21](https://github.com/klaut/oxi-one-mk1-custom/tree/v6.0.8-custom.21).
The two changes concern sustained CV/Gate voices in Poly and Chord, and
the records used to release notes after editing output assignments.
The [Live CV and Gate voice allocation spec](LIVE-VOICE-ALLOCATION-SPEC.md)
describes the automatic SORT behavior. [Both examples](test_live_allocation.py)
run directly against the downloadable SysEx. See [all changes](CUSTOM22.md)
for the separate output reassignment fix.

## Source map

| Area | Files |
| --- | --- |
| Release entry point, pins and package checks | [build.py](build.py), [build-lock.json](build-lock.json), [test_release.py](test_release.py) |
| Custom22 allocation and native hook guards | [build_custom22.py](tools/build_custom22.py), [build_custom21.py](tools/build_custom21.py) |
| SORT playback, CV/Gate updates and Stop | [custom22_sort.S](patch/custom22_sort.S) |
| Capacity, slot selection and reset | [custom21_capacity.S](patch/custom21_capacity.S), [custom22_slots.c](patch/custom22_slots.c), [custom21_reset.S](patch/custom21_reset.S) |
| Assignment changes and Domino mode loads | [custom21_transitions.S](patch/custom21_transitions.S), [test_custom21_transitions.py](tests/test_custom21_transitions.py) |
| Live and sequenced voice tests | [test_custom22.py](tests/test_custom22.py), [unison_acceptance.py](tools/unison_acceptance.py) |
| Domino, gate selection and LEG | [domino_extended.h](patch/domino_extended.h), [build_domino_extended.py](tools/build_domino_extended.py), [domino_gate_selection.S](patch/domino_gate_selection.S), [domino_legato.c](patch/domino_legato.c) |
| Container and linker checks | [oxi_syx.py](tools/oxi_syx.py), [thumb_link.py](tools/thumb_link.py) |
| Acceptance, measurements and comparisons | [audit_custom21.py](tools/audit_custom21.py), [benchmark_custom21.py](tools/benchmark_custom21.py), [compare.py](validation/custom22/compare.py) |

## How held voices stay in place

SORT reuses the two 18-byte allocation records per sequencer. The high bit
of the gate count marks the opening group. The output worker clears it
before sampling the outputs. A release also closes the group. After that
point, an attack fills the first free slot and only changed voices receive
indexed CV calls. The gate pass updates the affected assignments and ALL
gates once, keeping the ALL gate open while notes remain held. ALL velocity
follows the lowest held pitch even with Voice 1 empty.

A waiting pitch occupies a slot beyond both CV and Gate capacity. Releasing
a routed voice promotes the lowest waiting pitch, preserving its velocity,
gate length and glide. The allocator retains up to eight distinct pitches.
An attack on an existing pitch updates that slot. The first matching release
frees it. See the [voice tests](tests/test_custom22.py) for the duplicate,
overflow and independent CV/Gate cases.

## How routing edits preserve releases

Custom21 already released each changed physical output using its previous
owner and gate polarity. A separate capacity update could erase the records
of other notes that were still sounding. Custom22 preserves the paired SORT
records across those updates. For LRU, LOW and Unison, it retains active
slots below the new limit, retires removed slots and resets idle records.
The slot chooser finds the least recent free and occupied slots in one scan.

The Custom21 fix for stale Domino repeat ownership after changing modes is
retained. The builder verifies the exact Custom21 package, decoded image and
allocation manifest before reuse. It checks the three new native branch sites,
repacks existing allocation space and compares all retained Domino sections
byte for byte. No new persistent RAM, heap allocation or project fields are
needed. The [manifest](validation/Custom22-manifest.json) records the new
regions, symbols and free space. Historical fields describe parent stages.

## Reproduce and review

Run the [root build and tests](BUILD.md). Custom22 is the default. The
shared audit runner still uses its internal `--candidate` switch to select
Custom22. The root build selects it automatically for `--test`. Five tests
that expect voices to move with pitch are run on Custom21 as historical
controls. Custom20 reproduces the earlier assignment and mode-load faults.

[TESTING.md](TESTING.md) separates the offline reports from the installed
MkI observations. Installer and hardware flags in generated build reports
describe only what that build process did. The [device summary](validation/device-checks.json)
records the separate hardware session. Project backups, personal patterns,
raw device logs and vendor inputs stay outside the release.
