# Custom24 for the OXI ONE MkI

Custom24 is an unofficial update for the **OXI ONE MkI**, based on official firmware **6.0.8**.

**For MkI only. Do not install it on a MkII. Use at your own risk.**

Download [OXI_ONE_MkI_6.0.8-custom.24.syx](https://github.com/klaut/oxi-one-mk1-custom/releases/download/v6.0.8-custom.24/OXI_ONE_MkI_6.0.8-custom.24.syx) and install it with OXI App 2.1.0. See the [install guide](CONTROLS.md#install-it-on-your-mki) and [full feature list](README.md).

Back up your projects first. Keep your original backups. Older firmware may not load patterns saved with manual voice assignments. Official 6.0.8 cannot read Domino patterns saved with the custom settings.

Changes since Custom22

**New features**

#### Choose which synth plays each note

With two synths connected by **CV/Gate**, you can have one play the low note of a chord and the other play the high note. On the next step, you can swap their parts.

The new **Voices** page lets you make that choice for each step in **Poly, Chord and Domino**. Your MIDI notes and channels stay the same.

[How to use the new Voices page](CONTROLS.md#voices)

#### Edit a melody in Domino

- **Copy one note** from a chord and add it to another step without replacing the notes already there.
- **Shift the melody** one step left or right. The rhythm stays the same.
- **Duplicate the melody** by adding a copy at the end. For example, you can turn four steps into eight and then change the ending.

[How to copy, shift and duplicate notes in Domino](CONTROLS.md#copy-and-move-notes)

**Fixes**

- **Domino Accum.** Pressing Play used to switch off **Global** and reset the **Upper** limit. The OXI now keeps both settings when you restart the pattern.
- **Descending Chord strums.** Switching from Domino to Chord could make a downward strum play unrelated notes. A pattern starting with a downward strum could also play the wrong last note. Both now play the correct notes from high to low.

SHA-256 of the firmware file

```text
c7894abfa5dd61d17fa841f098210e11eebf8f822765e79413957bd5301e7a9f
```
