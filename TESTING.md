# Custom21 verification — 11 October 2026

All results here refer to the exact Custom21 SysEx SHA-256
`88e0d41ed04d930e16d5c630a8c8e97ea64b0531b031955eb541b922ce1c3905`.
The decoded image SHA-256 is
`d929aeb4e7c46b5863539d498d4c1ed6f8924052cb7905ccc9222e47a1488a90`.

## Fresh handoff verification

| Check | Result |
| --- | --- |
| Clean release build from official MkI 6.0.8 | PASS; all eight required stages match their pinned hashes |
| Separate source copy and fresh Python environment | PASS; generated Custom21 matches the tested package byte for byte |
| Build entry-point rejection checks | PASS; 5 tests |
| Complete Custom21 acceptance run | PASS; all 122 methods, zero failures |
| Resource checks | PASS; 40 workloads per image repeated twice, 6 SORT workloads, and 7 transition workloads per image repeated twice |
| Release and historical test-control builds | PASS; all 25 stages match their pinned hashes |

The [verification summary](validation/verification.json) records the fresh run,
environment and report checksums. The [clean-build record](validation/clean-build.json)
lists every source input and build stage; the [complete log](validation/build.log)
includes all 122 test results. Detailed [acceptance](validation/custom21-validation.json.gz)
and [resource](validation/custom21-benchmark.json.gz) reports are gzip-compressed
JSON. The [build-entry checks](validation/entrypoint-checks.json) and
[patch manifest](validation/Custom21-manifest.json) are included separately.

The separate copy contained only supplied source/provenance inputs and the new
entry point. It had no downloadable Custom21 file, old custom binaries or decoded
MkI firmware. The MkI vendor input and, for tests only, the MkII reference were
supplied explicitly. All intermediate firmware was generated from source in a
new output directory. The path contained spaces to exercise ordinary path handling.

The unchanged acceptance runner retains its original report date and its own
`candidate_packaged: false` field. The wrapper exported the verified package only
after tests and resource checks passed. The fresh run time is recorded separately
in `clean-build.json` and the verification summary.

The verified environment is Python 3.13.14, Apple clang 21.0.0
`clang-2100.1.1.101` from Xcode 26.6, macOS 26.7.1 on Apple silicon, and the exact
three versions in [requirements.txt](requirements.txt).

The packaging trials exposed omitted r8–r10 and Parity1–3 historical test
fixtures. The build orchestration was corrected to generate them from source,
and the complete clean run was restarted. No firmware source or acceptance assertion changed.

## What the offline tests exercise

The integrated suite runs original and patched ARM Thumb instructions in bounded
Unicorn fixtures. It covers Domino playback/repeats, probability and contours,
TIE/LEG and HARMON, live keys, editors and Undo/Redo, pattern storage, seven modes
and four sequencer slots, SORT/Unison, assignment changes, output cleanup, release
identity, container checks and permitted patch regions.

The Custom21 transition tests retain explicit Custom20 negative controls for
live owner reassignment and cross-mode Domino loading. They include independent
CV/Gate changes, normal/inverted gates, disconnected outputs, unchanged owners,
valid and rejected imports, real output workers and Stop.

The resource checks use 40 workloads per image with two identical fresh passes,
six SORT workloads, and seven additional assignment/load workloads repeated twice
per image. They record reached instructions and bounded stack depth. They do not
measure CPU percentage, wall-clock execution time, interrupt jitter or whole-device
stack margin.

The earlier research repository’s 739-method audit is historical background.
It is not counted as a fresh run of this focused handoff. Compressed audit inputs
under [provenance/](provenance/) are also historical records, not new test passes.

## Completed device MIDI session

The installed device identified itself as `6.0.8-custom.21` before and after the
checks. One persistent mode history ran **Mono → Poly → Chord → Multitrack →
Stochastic → Matriceal → Domino**. All seven loads emitted zero Note On or Note
Off messages; expected All Notes Off controller messages were checked separately.
Playback produced **171 attacks and 171 releases**, with the expected routing,
timing and clean Stop.

The original saved-pattern playback subsequently passed **132 attack/release
pairs**, and its saved data remained byte-identical during that MIDI session.
The later rack/power-cycle session has a separate scope below.

## Completed essential rack checks

These are owner listening and gate observations through Braids/Quad VCA, with
individual outputs auditioned in turn. They are not inferred from MIDI traffic.

| Check | Observed result |
| --- | --- |
| Domino chord CV/Gate and reduced voice count | All four output pairs pass; removed voices close |
| Glide comparison, note repeats and trigger repeats | Expected audible behavior and clean Stop |
| TIE and LEG | Changed/reduced chords and shared-note behavior pass on all four pairs |
| Domino live keys | Release, retrigger and Stop pass on all four pairs |
| SORT in Poly | Ascending order and restoration pass with four assigned voices and one assigned voice |
| Unison | Final release passes on all four pairs; separate sequencer ownership passes |
| Live assignment | Normal-polarity pair 1 passes independent CV/Gate reassignment and Stop |
| HARMON | One changing upper voice passes on pair 2 |
| Save, power off/on and reload | SORT, four output assignments, HARMON playback and Stop retained |

The initial silent rack clip was a host-preparation error: omitted native defaults
left lane probabilities at zero. Corrected clips and explicit negative controls
passed; firmware bytes were unchanged. Early cabling/assignment mistakes were
corrected before the corresponding listening checks were accepted.

Physical live disconnection/reconnection, inverted-gate reassignment and a
separate unchanged-output observation during live reassignment were not run.
Those variants have offline coverage only. Calibrated pitch voltage, glide curves
and electrical timing/jitter were not measured. Some receive-only recordings
cover only part of the owner-controlled playback. There was no before-restart
saved-byte snapshot, so the power-cycle result does not claim whole-project byte
identity.

The [device summary](validation/device-checks.json) records these limits and
hashes of the supporting session records. Full raw captures and personal project
backups remain in the development workspace and are not part of this handoff.
