# Custom25 engineering notes

Start with the [Voices guide](CONTROLS.md#voices) for the controls and the [test results](TESTING.md) for what was verified on a MkI. [Custom22](https://github.com/klaut/oxi-one-mk1-custom/tree/v6.0.8-custom.22) introduced the current automatic allocation behavior.

## What changed in Custom25

Poly and Chord now let you reach both Voices pages, even on a step with four notes or fewer. The [builder](tools/build_custom25.py) changes the page count and calls the [title renderer](patch/voice_pages.c). The [page tests](tests/test_voice_pages.py) check the note ranges, blank slots, editing, recall and playback. The pattern format and MIDI output are unchanged.

## Changes retained from Custom24

| Area | Source |
| --- | --- |
| Step controls, clipboard and Undo | [Editor](patch/voice_editor.c) and [tests](tests/test_voice_editor.py) |
| Pattern storage and export | [Pattern format](patch/voice_pattern.c), [Poly encoding](patch/voice_poly_codec.c) and [project tool](tools/voice_pattern_io.py) |
| Sequenced CV and Gate playback | [Playback](patch/voice_playback.c) and [tests](tests/test_voice_playback.py) |
| Domino Global and Upper at Start | [Start fix](tools/build_voice_qa.py) |
| Downward Chord strums | [Scheduler](patch/chord_strum.S) and [tests](tools/test_custom24_chords.py) |
| Rhythm table storage | [Index](patch/rhythm_index.S) and [layout checks](tools/build_rhythm_space.py) |

Patterns with manual choices store a voice number for each assigned note. The extended Poly, Chord and Domino records use 8,148, 3,224 and 2,908 bytes respectively. Auto-only patterns keep their earlier format. After loading a pattern, the playback code uses the current CV/Gate routing. It leaves MIDI channels alone.

Domino now resets the running pitch shift on Start without clearing the shared limit or the Global switch. The descending strum fix prepares each chord before the scheduler counts its notes. This prevents it from reading pitches left in memory by a previously loaded Domino pattern.

## Earlier changes retained from Custom22

### Source map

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

### How held voices stay in place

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

### How routing edits preserve releases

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

Use the [build entry point](BUILD.md). The Custom22 suite runs against its historical inputs. The Voices tests run in separate Python processes. A separate [test fixture](tools/voices/probe_domino_first_play.py) leaves the Domino memory observer off for ordinary mode tests. With Unicorn 2.1.4, the observer changes Poly note entry during emulation. The [comparison](tools/probe_poly_seventh.py) checks both settings on the same image.

The build logs describe offline execution. See the [device summary](validation/device-checks.json) for the hardware results.
