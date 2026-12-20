# Custom22 verification

The file under test is [OXI_ONE_MkI_6.0.8-custom.22.syx](OXI_ONE_MkI_6.0.8-custom.22.syx).
Its [SHA-256](SHA256SUMS) is
`3c417e549c5f9df45b3b396d8b0701742ac314761f6f49fb2ab69d564adaa32e`.
The [build instructions](BUILD.md) cover reproducing the file and checking
the reports. [Custom21 results](https://github.com/klaut/oxi-one-mk1-custom/blob/v6.0.8-custom.21/TESTING.md)
are separate.

## Hardware status

OXI App 2.1.0 installed Custom22 on a MkI on 20 December 2026. The device
reported `6.0.8-custom.22` over USB. The [device summary](validation/device-checks.json)
covers the USB session and identifies the checks still awaiting observation.

| Check | Result |
| --- | --- |
| USB firmware identity and responsiveness | Passed |
| All seven sequencer modes on USB MIDI | Passed |
| Saved HARMON playback after loading the project | Passed before and after the test clips |
| Stop at the exact repeat boundary | One additional attack and immediate release, described below |
| Front-panel version and date | Pending |
| Physical CV/Gate sustain, reassignment and Stop | Pending |
| Save, power off, restart and reload | Pending |

### USB MIDI playback

The host sent 24 clocks per quarter note at 60 BPM on USB MIDI Port 1.
Sequencer 2 played a Poly source on channel 2 while sequencer 3 played
temporary patterns on channel 3. The seven modes ran in order on the same
device, followed by targeted clips.

| Scope | Observed result |
| --- | --- |
| Mono, Poly, Chord, Multitrack, Stochastic, Matriceal and Domino | 171 attacks and 171 releases on sequencer 3 |
| Poly held notes, Domino voice count, glide settings, repeats, TIE and LEG | 225 attacks and 225 releases on sequencer 3 in 11 passing runs |
| Both sequencers across those 18 runs | 1,044 attacks and 1,044 releases |
| Temporary transfers including restoration | 21 acknowledged, with no Note On or Note Off during transfer |
| Saved Poly source and Domino HARMON with TIE | 112 of 112 events matched in each of two separate runs |
| Saved data | The reference header and two tested patterns matched the pre-installation reads. A later readback matched both project headers and all eight populated patterns against their local copies. |

The largest matching timing error in the 18 runs was 3.416 ms against a
5 ms tolerance. Stochastic was checked for pitch range, cadence, velocity
and matching releases. MIDI results cannot establish which oscillator
sounded or whether a physical gate stayed open. Personal projects and raw
recordings are excluded from this repository.

### Two observations outside the passing totals

**Startup project.** The first playback after installation produced 34
notes on channel 1, all released. That failed the expected two-part HARMON
check. The active project at startup was unconfirmed. Explicitly loading
the saved project restored the expected playback. The restart test below
checks what is retained after saving.

**Stop during a repeat.** In one run, the host received all 138 expected
events plus a Note On and Note Off for MIDI note 50. The repeat was due at
8.250 s. The host submitted Stop at 8.250437 s and received the two messages
at 8.250931 s and 8.251072 s. The host timestamps do not establish audible
duration or the order in which the device processed events. No note remained
held. Both note and trigger repeats passed with Stop 125 ms before and
125 ms after the attack.

An [offline comparison](validation/custom22/stop-comparison.json) exercised
the two possible orders. When Stop ran first, there was no final attack.
When the attack ran first, Stop released it immediately. This happened
with Custom22 note repeats and with official MkI 6.0.8 using its own Domino
trigger repeats or ordinary steps at the same spacing. The stock firmware
lacks the added per-note Domino repeat control. The comparison used a
simulated USB input queue. The firmware and timing tolerance were unchanged.

## Physical checks to complete

Use a spare project and keep the original backup. One oscillator can be
used to listen to each output in turn. Stop playback before repatching.

1. Check **Shift + Back → System → FW & HW Version** for
   **6.0.8-custom.22** and **Dec 20 2026**.
2. With SORT and four assigned voices, hold C, E and G. Release E and add
   A. Check that G continues on Voice 3 without a gap or a fresh attack.
   Try a lower replacement, then free Voice 1. Compare live and sequenced
   overlapping notes in Poly and Chord, including a rolled opening chord.
3. Test one assigned voice, then four, with more held pitches than voices.
   Release a sounding key. Check that the lowest waiting pitch takes the
   free voice. After all releases the next note should start on Voice 1.
4. While three voices sound, move the unused fourth CV to another
   sequencer. Check the remaining voices and Stop. Restore the routing
   and repeat for Gate 4. Record which policies and gate polarities were
   actually heard. The offline tests include LRU, LOW, Unison, inverted
   gates and disconnected outputs.
5. Restore the intended assignments, save the test project, power off
   completely and restart. Check the active project. Reload the saved
   copy and confirm SORT, routing, playback and a clean Stop.

## Offline verification

The clean build started from the official MkI 6.0.8 SysEx in a fresh Python
environment. The source copy contained no prebuilt firmware. The default
build and the full test build both reproduced the file used for the device
session byte for byte.

| Check | Result |
| --- | --- |
| Build stages | Nine firmware stages and 17 historical test controls matched their hashes |
| Build entry point and release files | Five rejection checks and five package checks passed |
| Integrated acceptance | 133 tests passed, including five historical pitch-order controls on Custom21 |
| Assignment change followed by Stop | 24 failures in 56 Custom21 cases, zero in 56 Custom22 cases |
| HARMON across official MkI, Custom21 and Custom22 | 1,080 degree and octave checks per image and 30 matching first-clock cases |
| Resource checks | 40 workloads per image in two identical passes, six SORT workloads and seven transition workloads per image |

The [voice tests](tests/test_custom22.py) cover the opening group, per-voice
continuity, waiting pitches, duplicates, overflow, route edits and Stop.
The [separate comparison](validation/custom22/comparison.json) supplies
stationary Poly and Chord leaders to Mono, Poly, Multitrack, Stochastic and
Matriceal followers. The integrated suite covers Domino HARMON separately.

### SORT measurements

Across six workloads, each run played eight descending notes and released
them in ascending order. The tests used one, four and eight voices in Poly
and Chord. Counts include the original output and gate routines up to
their hardware boundaries.

| Measurement | Custom21 | Custom22 |
| --- | ---: | ---: |
| Instructions for all 96 note events | 165,508 | 72,054 |
| Largest single event | 3,475 | 2,394 |
| Peak stack in the SORT workloads | 264 bytes | 248 bytes |
| Idle output update with SORT | 1,264 | 1,296 |
| Idle output update with LRU | 1,264 | 1,270 |
| Free bytes in audited flash regions | 70 | 82 |

The note events used 56% fewer instructions in this comparison. The periodic
output update does slightly more work. Instruction counts do not measure
device CPU percentage or interrupt timing. Stack depth applies to the tested
paths. Physical voltage, glide curves and jitter remain unmeasured.

### Evidence

The [verification summary](validation/verification.json) records the build
environment and report hashes. The [clean build](validation/clean-build.json),
[manifest](validation/Custom22-manifest.json), [entry checks](validation/entrypoint-checks.json)
and [complete build log](validation/build.log) describe the release inputs
and results. The [acceptance](validation/custom22-validation.json.gz) and
[resource](validation/custom22-benchmark.json.gz) reports are gzip-compressed JSON.

The offline runner uses bounded ARM Thumb execution with simulated peripherals,
clock, scan and storage inputs. Its packaging and hardware flags apply only to
that run. The build exports the file after the tests and resource checks pass.
