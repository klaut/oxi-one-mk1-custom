# Custom25 test results

These checks cover the [Custom25 download](OXI_ONE_MkI_6.0.8-custom.25.syx) for the OXI ONE MkI. See the [guide](CONTROLS.md#voices) for the controls.

## On the MkI

| Check | Result |
| --- | --- |
| Install | OXI App installed the update. The MkI reported `6.0.8-custom.25` over USB. |
| Voices | Both pages opened in Poly and Chord. With three notes, the second page was blank. A third tap returned to the step editor. |
| Save and restart | After power-off, the saved Chord assignment, pattern and project header matched the copies read just before shutdown. |
| Backup and restore | OXI App restored a test project with assignments on both pages. The project header and four patterns matched. |
| USB MIDI | All 48 playback runs passed across seven modes. All 2,931 notes had matching releases. The largest timing difference was 3.827 ms with a 5 ms limit. |
| CV and Gate | Listening on one output pair confirmed the expected notes and silence after Stop in Poly, Chord and Domino. This included the sixth note of a Chord step. |

The first panel save also changed one byte in the project header and one in the Chord pattern, apart from the assignment and checksums. Their purpose is unknown. Both stayed the same across restart and after restoring the original assignment. Offline playback matched all 108 original MIDI events.

The listening checks covered one CV/Gate pair. Voltage accuracy and the other sockets were outside the test.

## On a computer

The [full build](BUILD.md#run-the-full-tests) runs 66 Custom25 tests, 36 import and restore checks and the 133 tests and resource checks for the earlier Custom22 build. The [page tests](tests/test_voice_pages.py) cover page changes, the last note in each mode, empty slots, undo, recall and playback.

The [build report](validation/clean-build.json), [device summary](validation/device-checks.json) and [package checks](validation/verification.json) identify the firmware by its checksum.
