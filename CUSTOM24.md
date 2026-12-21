# Custom24 for the OXI ONE MkI

Custom24 is an unofficial update for the **OXI ONE MkI**, based on official firmware **6.0.8**.

**For MkI only. Do not install it on a MkII. Use at your own risk.**

Download [OXI_ONE_MkI_6.0.8-custom.24.syx](OXI_ONE_MkI_6.0.8-custom.24.syx) and install it with OXI App 2.1.0. See the [install guide and full feature list](README.md).

Back up your projects first. Keep your original backups. Older firmware may not load patterns saved with manual voice assignments. Official 6.0.8 cannot read Domino patterns saved with the custom settings.

Changes since Custom22

**New features**

- **Choose which synth plays each note.** In Poly, Chord and Domino, the new [Voices page](README.md#choose-a-voice-for-each-note) lets you assign a CV/Gate voice to each note of a step. For example, you can send the lowest note of a chord to your bass synth. The MIDI notes and channel stay the same.
- **Set up the outputs.** Choose **SORT** under **Shift + Back → Analog → CV & Gate voice allocation**. Press **Shift + LFO**. Assign the CV and Gate going to a synth to the same sequencer and voice. CV sets the pitch. Gate tells the synth when to play.
- **Choose a voice on a step.** Hold the step and tap **16/◀** once in Poly or Chord. In Domino, hold a note step and tap **16/◀** until **Voices 6/6** appears. Turn the knob under a note to choose a voice. Click it to return to **Auto**. Save the pattern to keep your choices.
- **Copy one Domino note.** While holding a note step on the Voices page, hold **Copy** and click the knob under the note. Release everything, then hold **Paste** and tap the destination step. The other notes stay in place.
- **Shift or duplicate a Domino melody.** Hold **Shift** and press the left or right arrow to move the notes without moving the triggers. **Shift + Copy** adds a copy of the melody, including its voice assignments.

**Fixes**

- **Domino Accum.** Pressing Play used to switch off **Global** and reset the **Upper** limit. The OXI now keeps both settings when you restart the pattern.
- **Descending Chord strums.** Switching from Domino to Chord could make a downward strum play unrelated notes. A pattern starting with a downward strum could also play the wrong last note. Both now play the correct notes from high to low.

SHA-256 of the firmware file

```text
c7894abfa5dd61d17fa841f098210e11eebf8f822765e79413957bd5301e7a9f
```
