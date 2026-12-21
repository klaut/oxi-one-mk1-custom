# OXI ONE MkI — Custom Firmware

This is an unofficial custom firmware for OXI One MK1 based on OXI 6.0.8. **MkI only. Do not install on a MkII.** Use at your own risk and back up your projects first.

[Download Custom24](OXI_ONE_MkI_6.0.8-custom.24.syx) · [Installation](CONTROLS.md#install-it-on-your-mki) · [Controls](CONTROLS.md)

## What’s added

- **Voices in Poly, Chord and Domino.** Choose which synth plays each note of a step over CV/Gate. Your MIDI notes and channels stay the same.
- **SORT in Poly and Chord.** Play a chord and the OXI assigns voices from low to high. Add or release notes and the held notes stay on the same outputs.
- **31 scales in Chord mode.** Choose from the same scales as the other modes, up from 12.
- **Four CV/Gate voices in Domino.** Send up to four notes of a chord to separate synths.
- **Mono and Poly note entry in Domino.** Replace a note or add notes to build a chord.
- **HARMON in Domino.** Follow the harmony of a Poly or Chord sequencer.
- **Domino step controls.** Edit notes and triggers separately. Page numbers show where you are.
- **Note and trigger repeats.** Repeat the same note or advance through the melody. Set the number of hits, timing, velocity, gate length and chance of repeats.
- **Pitch changes in Domino.** Make a melody climb, fall, loop or reverse within a range. Add random pitch changes to repeats.
- **Glide and timing in Domino.** Slide between pitches over CV, move triggers earlier or later and adjust when gates close.
- **Trigger Tie and legato.** Hold a chord across a trigger or keep shared notes ringing as chords change.
- **Domino melody editing.** Copy one note from a chord, shift the melody or duplicate it without changing the rhythm.
- **Pattern editing and recall.** Save the new settings with your patterns. Copy, paste, undo and redo keep your voice choices.

## What’s fixed

- **Chord strums.** Downward strums play the right notes, including on the first step and after switching from Domino.
- **Domino pitch settings.** Pressing Play keeps the Global setting and Upper limit.
- **Tied Domino chords.** Upper notes change correctly even when the lowest note stays the same.
- **Domino transposition.** MIDI transpose works in both directions, including whole octaves.
- **Domino modulation.** Shifting a MOD lane leaves the notes in place.
- **Domino repeats.** Pitch, velocity, gate length and timing follow the repeat settings, including after a tempo change.
- **Domino note releases.** Changing chords, stopping playback or loading a pattern no longer leaves extra notes playing or sends stray MIDI note-offs.
- **Domino controls.** Step pages open reliably. Turning Gate slowly past 99% selects TIE and then LEG.
- **Unison.** Releasing a key returns to notes still held. Releasing the last key closes only that sequencer’s gates.
- **CV/Gate routing.** Reassigning an output no longer leaves notes stuck or prevents other voices from releasing.
