# Custom24 test results

These checks cover the [Custom24 download](OXI_ONE_MkI_6.0.8-custom.24.syx) for the OXI ONE MkI. See the [README](README.md#choose-a-voice-for-each-note) for the controls.

## On the MkI

| Check | Result |
| --- | --- |
| Install | OXI App installed the update. The MkI reported `6.0.8-custom.24` over USB. |
| Voices page | Poly, Chord and Domino showed the expected voice choices. Clicking a knob restored Auto. Turning it selected a voice and showed its CV and Gate outputs. |
| Save and restart | After a full power cycle, the project reopened with the new voice assignment. The saved project header and four patterns matched the copies read before power-off. |
| CV and Gate | The assigned Domino note played at the expected pitches. A held Poly note stayed steady while other notes changed. A rest separated it from the next higher note. Stop silenced both patterns. |
| Chord strums | Six runs covered changes of direction, downward strums on the first step, switching from Domino and restarting playback. All 172 Chord notes had the expected pitches and releases. |
| Domino Accum | Global kept the running pitch change within the chosen limits, including after Stop and Play. |
| Four sequencers | All 392 expected MIDI events matched at 60 BPM. All 196 notes had releases. The largest timing difference in that run was 1.32 ms. |
| Other playback checks | All 18 clips passed across the seven sequencer modes. They included repeats, glide, held notes, TIE and LEG. |
| OXI App | A downloaded project matched its original file. After restoring it to an empty slot, the header and four populated patterns matched. |

The CV and Gate checks used one physical output pair and a synth. They cover the sound and the note releases. They do not measure voltage accuracy or test every socket. Chord assignments were checked on the screen and over MIDI. Their CV routing was checked in the emulator.

The first four-part attempt produced notes on only two channels. After all four sequencers were enabled, all four channels matched. One other check saw MIDI traffic before playback. That attempt sent nothing. The test ran after the connection went quiet. The timing comparisons use USB MIDI timestamps at the computer and a 5 ms tolerance.

## On a computer

[Build instructions](BUILD.md#run-the-full-tests) explain how to repeat the checks without a connected instrument.

- 55 Custom24 regression tests cover the editor, saved patterns, playback and note releases. Five additional Chord tests cover strums, inversions, ties, repeats and changes in direction.
- 36 import and restore checks cover Poly, Chord and Domino on all four sequencers.
- The [bass example](test_voices_example.py) checks the first knob, pattern recall, CV and Gate assignment, unchanged MIDI notes and a return to Auto. The [live playing examples](test_live_allocation.py) check how held notes behave as other notes change.
- The earlier Custom22 build has its own 133 tests and resource checks. Those results describe the earlier firmware. See [the previous release](https://github.com/klaut/oxi-one-mk1-custom/blob/v6.0.8-custom.22/TESTING.md) for the original measurements.

The [build report](validation/clean-build.json), [device summary](validation/device-checks.json) and [package checks](validation/verification.json) identify the firmware by its checksum.
