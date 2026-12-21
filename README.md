# OXI ONE MkI — Custom24

With Custom24, you can choose which synth plays each note of a chord. In Domino, you can also copy a note, shift a melody or make it twice as long.

**Unofficial firmware for the OXI ONE MkI only.** Based on OXI 6.0.8. Do not install it on a MkII. Use at your own risk.

[Install](#install-it-on-your-mki) · [Voices](#choose-a-voice-for-each-note) · [Domino](#copy-and-move-notes) · [All changes](CUSTOM24.md)

## Install it on your MkI

**Keep your original backups.** Older firmware may not open patterns saved with the new settings.

1. Save your work. Connect the MkI by USB and back up your projects with [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0).
2. Open [the Custom24 firmware file](OXI_ONE_MkI_6.0.8-custom.24.syx) and click **Download raw file**.
3. Stop playback. Unplug the MIDI and CV/Gate cables. Leave USB connected.
4. In OXI App, open **OXI ONE → Firmware → ⋯ → Update Firmware from File**. Select the downloaded file.
5. Keep power and USB connected until the MkI restarts.

Check **Shift + Back → System → FW & HW Version** on the MkI. It should show **6.0.8-custom.24**. The app only shows **6.0.8**.

## Choose a voice for each note

If you use synths connected by CV/Gate, you can choose which one plays each note in **Poly, Chord and Domino**. MIDI notes and channels stay the same.

### Set up your outputs

1. Stop playback. Open **Shift + Back → Analog → CV & Gate voice allocation** and choose **SORT**.
2. Press **Shift + LFO**. Select the CV and Gate outputs connected to your synth. Assign both to the same sequencer.
3. Set the CV output to **Pitch** and the gate output to **Gate**.
4. Use knob 1 to give both outputs the same voice number. Repeat for each synth, choosing a different number each time.

### Assign a note

Press **Back** to return to your pattern. Then open **Voices**.

- **Poly or Chord** — Hold a step until its controls appear, then tap **16/◀** once.
- **Domino** — Hold a note step and tap **16/◀** until **Voices 6/6** appears.

Keep holding the step and turn the knob under a note to select the synth’s voice number. Release the step and save the pattern.

To let the OXI choose again, click the knob under the note on the **Voices** page. It returns to **Auto**.

## Copy and move notes

In **Domino**, you can change the melody without changing the rhythm.

- **Copy one note.** Hold a note step and open **Voices 6/6**. Hold **Copy** and click the knob under the note. Release everything, then hold **Paste** and tap the new step.
- **Shift the melody.** Hold **Shift** and press the left or right arrow.
- **Duplicate the melody.** Press **Shift + Copy** to add a copy at the end.

## More help

[All controls](CONTROLS.md) · [Troubleshooting](CONTROLS.md#if-a-note-doesnt-play) · [Return to official firmware](CONTROLS.md#go-back-to-official-firmware) · [Build from source](BUILD.md) · [Checksum](SHA256SUMS)
