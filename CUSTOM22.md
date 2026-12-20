# Custom22 review candidate for OXI ONE MkI

Custom21 is the [published release](https://github.com/klaut/oxi-one-mk1-custom/releases/tag/v6.0.8-custom.21)
and the default build. Custom22 is a local test candidate. Its device label is
`6.0.8-custom.22` and its menu date is `Dec 20 2026`. Hardware testing is pending.

## What changes when you play

In Poly and Chord, **SORT keeps each sounding note on its own oscillator**.
If you start a chord together, the lowest note goes to Voice 1 and the others
follow in pitch order. Release one note and the next note takes the lowest
free voice. Hold C, E and G, release E and add A. You hear C, A and G on
Voices 1, 2 and 3. C and G continue without a gate change.

The first group includes notes received before the next CV/Gate output update.
The first release also ends that group. Notes that arrive later take free
voices in playing order, even if the new note is lower. Releasing every note
frees Voice 1 for the next attack.

With fewer outputs than notes, a sounding voice keeps its note. When that
voice becomes free, the lowest waiting note can take it. For example, with
one voice, a later lower key waits while the first key sounds. The candidate
remembers eight different pitches. Play a ninth pitch again after freeing a
slot. Repeating a pitch updates that voice and its first release frees it.
Live and sequenced attacks of the same pitch still share this rule.

**Changing output assignments** now keeps track of notes on the remaining
outputs. Previously, moving even an unused fourth output could leave the first
three sounding after Stop. This fix covers LRU, LOW and Unison too.

The manual voice assignment page remains a separate design proposal. No new
settings, menu choices or project fields are introduced.

## Reproduce the candidate

Use the pinned environment and official inputs in [BUILD.md](BUILD.md).
The optional `--candidate` switch adds Custom22 after a verified Custom21 rebuild.
Omit that switch to build Custom21. Use a fresh output directory each time.

```sh
.venv/bin/python -B -m unittest test_build_entrypoint -v
.venv/bin/python -B build.py \
  --candidate --test \
  --official /path/to/oxi_one_6_0_8.syx \
  --reference-mkii /path/to/OXI_ONE_MKII_2_2_10.syx \
  --out build-custom22
.venv/bin/python -B validation/custom22/compare.py build-custom22
```

The candidate package is `build-custom22/OXI_ONE_MkI_6.0.8-custom.22.syx`.
Its expected SHA-256 is
`3c417e549c5f9df45b3b396d8b0701742ac314761f6f49fb2ab69d564adaa32e`.
The decoded image SHA-256 is
`d133d7b36fa09470f516612e2604309134410b4fdb5e7a7f4234b84946c86240`.
The build also produces a checksum file, patch manifest, build log, acceptance
report and benchmark report. The checked-in SysEx and checksum remain Custom21.

## Code review

- [Stable SORT](patch/custom22_sort.S) uses the existing two allocator records
  per sequencer. The high bit of the gate count identifies the unsampled group.
  The output worker clears it before sampling. After that, only the changed
  voice receives indexed CV calls. The gate pass updates affected assignments
  and ALL gates once, avoiding an intermediate ALL gate close. ALL velocity
  follows the lowest held pitch, even with Voice 1 empty.
- [Capacity changes](patch/custom21_capacity.S) preserve the paired SORT
  records. The other policies keep live slots below the new limit, retire
  removed slots and reset idle records. [Slot selection](patch/custom22_slots.c)
  finds the least recent free and occupied choices in one recency scan.
- [The builder](tools/build_custom22.py) verifies the rebuilt parent package,
  image and allocation manifest. It repacks only existing allocation space,
  guards the three new native branch sites, and checks every retained Domino
  section. The container and decoded image sizes stay fixed. No new persistent
  RAM or heap is allocated.
- [New tests](tests/test_custom22.py) check native live input and per-voice
  sequencer playback, retriggers, held output bytes, worker boundaries,
  capacity changes, overflow, gate polarity, velocity, Stop and ownership.
  Five older pitch-order tests still run on Custom21 as historical controls.
  Custom20 remains the negative control for earlier assignment and load bugs.

## Offline measurements

Both clean builds and their resource checks passed. The [verification summary](validation/custom22/verification.json)
records 122 passing tests for Custom21, 133 for Custom22 including the five
historical SORT controls, and five build entry checks. A separate checkout of
the staged inputs without the release SysEx reproduced Custom22 byte for byte.

The same six Poly and Chord workloads exercise eight descending attacks and
eight ascending releases with one, four and eight routed voices. Each run
includes the original output and gate routines up to their hardware boundaries.

| Measure | Custom21 | Custom22 |
| --- | ---: | ---: |
| Instructions across the 96 SORT note events | 165,508 | 72,054 |
| Largest single note event | 3,475 | 2,394 |
| Peak stack in the SORT fixtures | 264 bytes | 248 bytes |
| Idle output update with SORT enabled | 1,264 | 1,296 |
| Idle output update with LRU enabled | 1,264 | 1,270 |
| Free bytes across audited flash regions | 70 | 82 |

The note events took 56% fewer instructions in this workload. The periodic
output update does extra work to close the initial chord group. Overall CPU
use depends on note density and output rate. The free bytes are fragmented.

The assignment check changed an unused fourth CV or Gate while notes sounded,
then used the scanned Stop button and ran the output worker. Custom21 left
outputs active in 24 of 56 cases. Custom22 cleared them in all 56.

The [additional comparison](validation/custom22/compare.py) exercised official
MkI 6.0.8, Custom21 and Custom22. All three agreed on 1,080 HARMON degree and
octave checks per image and 30 first-clock playback cases across Mono, Poly,
Multitrack, Stochastic and Matriceal. The fixture supplied three stationary
chords through Poly and Chord leaders. Domino HARMON has separate coverage
in the main acceptance tests.

## Before a device release

Keep the current project backups and the tested Custom21 package available.
These are the outstanding checks on a real MkI.

1. With four CV/Gate pairs assigned to separate oscillators, play C, E and G
   together. Release E, then play A. Listen for an uninterrupted G on Voice 3.
   Repeat with a lower replacement and with Voice 1 released.
2. Play rolled and simultaneous chords, then repeat with a Poly sequence and
   a Chord sequence with overlapping notes. Check the first attack, glide and
   timing at the boundary between output updates.
3. Try a single output and four outputs with more held keys than voices. Check
   the waiting-note choice, release all keys and play a fresh first note.
4. With the fourth pair idle, move CV 4 and Gate 4 separately to another
   sequencer. Check the other notes until release, then Stop. Repeat with
   LRU, LOW, Unison, inverted gates and a disconnected output.
5. Confirm the menu and USB version, the seven-mode MIDI playback checks,
   Domino repeats and HARMON. Save, restart and reload to confirm routing
   and the SORT setting persist.

Existing Custom21 hardware results apply only to Custom21. The emulator
supplies scan, clock and hardware boundaries. It cannot verify analog voltage,
playing feel, interrupt timing or whole-device stack margin.
