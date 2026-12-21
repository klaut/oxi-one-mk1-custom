# Custom22 changes for the OXI ONE MkI

Custom22 changes how CV/Gate voices respond when you release part of a chord
or move an output to another sequencer. It uses the same menus, projects and
pattern format as [Custom21](https://github.com/klaut/oxi-one-mk1-custom/releases/tag/v6.0.8-custom.21).

## Hold a note on its own oscillator

Custom22 implements the [Live CV and Gate voice allocation spec](LIVE-VOICE-ALLOCATION-SPEC.md)
in the existing **SORT** setting for live playing and overlapping sequences.

In Poly or Chord, **SORT** assigns an opening chord from the lowest pitch to
the highest. After that, each sounding note stays on its voice. This matters
when you have a different sound patched to each output.

For example, play C, E and G together. Release E and play A above G.

| What you play | Voice 1 | Voice 2 | Voice 3 |
| --- | --- | --- | --- |
| C, E and G | C | E | G |
| Release E | C | Silent | G |
| Add A | C | A | G |

G stays on Voice 3 through both changes. In Custom21 it moved to Voice 2
when you released E. That could make a sustained note change sound halfway
through a chord. The new behavior applies to live playing and sequenced
notes that overlap.

To try it, stop playback and open **Shift + Back → Analog → CV & Gate
voice allocation → SORT**. Switching into or out of SORT releases held
notes across all four sequencers.

### Chords and individual notes

Notes arriving before the first CV/Gate output update are sorted together.
The first release also ends that group. When you roll a chord, a note that
arrives later takes the lowest-numbered free voice, even if it is lower in
pitch. Release all notes to start a new group.

When all assigned voices are busy, new pitches wait. Release a sounding
note and the lowest waiting pitch takes that voice. With a single voice,
you can hold a high note and add a low one without cutting the high note short.

SORT remembers eight distinct pitches. If you play a ninth pitch, free a
slot and play it again. Repeating the same pitch updates the existing
voice. Its first release frees that voice, including when a live note
and a sequenced note share the same pitch.

## Change routing without leaving gates open

Moving an output changes which sequencer controls it. In Custom21, moving
even an unused fourth CV or Gate could leave the first three voices sounding
after Stop. Custom22 keeps track of the voices on the remaining outputs
so key releases and Stop can close them. This fix covers SORT, LRU, LOW
and Unison. CV and Gate can still be assigned independently.

## Installation and verification

Use the [MkI installation guide](CONTROLS.md#install-it-on-your-mki). The
expected version is **6.0.8-custom.22** and the date is **Dec 20 2026**.
Keep your original backups for returning to official firmware.

See [the test results](TESTING.md) for the scope of the hardware checks,
[the build instructions](BUILD.md) to reproduce the SysEx, and the
[engineering notes](HANDOFF.md) for source code and measurements.
