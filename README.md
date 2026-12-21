# OXI ONE MkI — Custom24

Custom24 is an unofficial update for the **OXI ONE MkI**, based on OXI firmware **6.0.8**. It adds Domino step controls, four Domino voices over CV/Gate, more Chord scales, and a new way to assign CV/Gate voices. It also fixes several note and gate issues.

**For MkI only. Do not install it on a MkII. Use at your own risk.**

**New in Custom24** — Choose which synth plays each note of a step in Poly, Chord or Domino. The [Voices page](#choose-a-voice-for-each-note) lets you change the sound of a chord without changing its notes. Custom24 also fixes descending Chord strums and two Domino settings that reset when you pressed Play. [See all changes since Custom22](CUSTOM24.md).

- [Download the firmware](#download-the-firmware)
- [Install it on your MkI](#install-it-on-your-mki)
- [Choose a voice for each note](#choose-a-voice-for-each-note)
- [New features and controls](#new-features-and-controls)
- [Fixes and playback changes](#fixes-and-playback-changes)
- [Build from source](#build-from-source-mac)
- [Go back to official firmware](#go-back-to-official-firmware)

## Download the firmware

Download **[OXI_ONE_MkI_6.0.8-custom.24.syx](OXI_ONE_MkI_6.0.8-custom.24.syx)**. This is the file you install on the MkI. It sits beside this README in the main folder.

Open the link, then click **Download raw file** on GitHub. Keep the `.syx` file ending. The [SHA-256 checksum](SHA256SUMS) lets you verify your download.

Have these ready before starting.

- A USB data cable.
- [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0). Open **Assets** on that page to find the app download.
- The original **`oxi_one_6_0_8.syx`** from [OXI's 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8). Keep it in case you want to go back to official firmware.

You can install the ready-made file above or [build your own copy](#build-from-source-mac).

## Install it on your MkI

### Back up your projects

Save your current project on the OXI. Connect it by USB and use OXI App to back up your projects. Check that the backup files are on your computer.

**Keep your original backups.** Custom24 opens Custom22 patterns. Once you save a pattern with a manual voice choice, older firmware may no longer load it. If you want to go back to Custom22, [make a separate copy](#using-a-pattern-with-custom22). To go back to official 6.0.8, use your original backups. Official firmware cannot read Domino patterns saved with custom settings.

### Load the update

These steps use **OXI App 2.1.0**.

1. Stop playback. Unplug the CV/Gate and MIDI cables. Leave USB connected.
2. In OXI App, choose **OXI ONE → Firmware**.
3. Click **⋯** beside the installed version, then **Update Firmware from File**.
4. Open **`OXI_ONE_MkI_6.0.8-custom.24.syx`**.
5. Follow the app's prompts. Keep power and USB connected until the MkI has finished the update and restarted.
6. On the MkI, press **Shift + Back**. Use knob 1 to open **System → FW & HW Version**.
7. Check for **SW: 6.0.8-custom.24** and **Dec 20 2026** on the screen.

OXI App shows only **6.0.8**, so check the full version on the MkI itself. Load the project you want to play, check its output assignments, then reconnect your instruments.

If OXI App cannot find the MkI, close other apps that use its MIDI ports and check the USB cable.

## New features and controls

### Choose a voice for each note

The **Voices** page lets you choose which synth plays each note of a step in Poly, Chord or Domino. **CV** sets the pitch. **Gate** tells the synth when to play and how long to hold the note.

- **Shift + LFO** opens the CV/Gate grid. This is where you assign a voice to the outputs connected to your synth. The project remembers these connections.
- **Voices** lets you send a note to that voice. The pattern remembers your choice for each step.

**Voice choices only affect CV/Gate.** If your sequencer sends MIDI on channel 5, choosing V2 still sends the same notes on channel 5.

#### Play the lowest note on a bass synth

Connect **CV 2** to the bass synth's pitch input and **Gate 2** to its gate input.

1. Stop playback. Open **Shift + Back → Analog → CV & Gate voice allocation** and choose **SORT**.
2. Press **Shift + LFO**. Choose your Chord sequencer for both **CV 2** and **Gate 2**.
3. Set CV 2 to **Pitch** and Gate 2 to **Gate**. Use knob 1 to select **Voice 2** for each output.
4. Press **Back**. Hold a chord step until its controls appear. Keep holding the step and tap **16/◀** once to open **Voices**.
5. Turn the first knob to **V2**. Leave the other notes on **Auto**. Release the step and press Play.

The bass synth now plays the lowest note on that step. The other notes use the remaining voices. To let the OXI choose again, click the first knob on the Voices page to return to **Auto**.

The voice and output numbers can be different. If you move the cables to **CV 4** and **Gate 4**, assign those outputs to **Voice 2** in the grid. You can leave the pattern as it is. See the [MkI manual](https://drive.google.com/file/d/18S9YaR88RzGbJc3eaflH6dNYpyFURrpj/view?usp=drive_link) for the grid layout.

#### Where to find Voices

| Mode | While holding the step | What each knob selects |
| --- | --- | --- |
| Poly | Tap **16/◀** once | A note, from lowest to highest |
| Chord | Tap **16/◀** once | A position in the chord, from lowest to highest |
| Domino | Hold a note step and tap **16/◀** until **Voices 6/6** appears | A note, in the order you entered it |

In Poly and Chord, tap **16/◀** again if there are more than four notes. In Chord mode, changing the inversion can change which note is lowest. The first knob still controls the lowest note.

Turn a knob to choose a voice. The screen shows its outputs. For example, **CV4 G4** means CV 4 and Gate 4. Click the knob to return to **Auto**. To swap two voices, set one to Auto first. The knobs skip voices already assigned on that step.

If a voice is still playing a held note, the display says **busy**. The new note can start if the voice becomes free before the note ends. If you see **Use SORT**, select SORT to hear your saved choices.

**Save and recall.** Tap **Save** and double-tap the pattern slot in your sequencer's row. This replaces the pattern in that slot. To load it again, tap **Load** and tap the same slot once.

#### Copy and move notes

Copying a step keeps its voice choices. In Poly, hold **Copy** and tap a note. Then hold **Paste** and tap its new step and pitch. In Chord you copy the whole chord. If you convert a sequence to another mode, the new sequence starts on Auto.

**Copy one Domino note.** Hold a note step and open **Voices 6/6**. Hold **Copy** and click the knob under the note. Release everything. Hold **Paste** and tap the destination step. The other notes and triggers stay in place. If the voice is already taken, the pasted note uses Auto.

**Shift or duplicate a Domino melody.** Hold **Shift** and press the left or right arrow to move the notes while the triggers stay in place. **Shift + Copy** adds a copy of the notes and their voice choices to the end of the melody, up to 64 note steps.

#### Using a pattern with Custom22

Set every note in the pattern to **Auto** and save it to a new slot. That copy uses the Custom22 pattern format. You can also [make a Custom22 copy on your computer](BUILD.md#make-a-copy-for-custom22).

### Domino note steps

Hold a **note pad** to open its controls. Keep the pad held and press **16/◀** to move to the next page. There are six pages. The four knobs match the fields from left to right. Press a knob to reset its field.

| Page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| **Step 1/6** | Vel | Note | Gate | Prob |
| **Repeat 2/6** | Rept | Durat | C0 | C1 |
| **Motion 3/6** | Offst | CvGld | Rng | Rpt% |
| **Accum 4/6** | Accum | Mode | Upper | Lower |
| **AccOpts 5/6** | Trig | AProb | Untrig | Global |
| **[Voices 6/6](#choose-a-voice-for-each-note)** | Note 1 | Note 2 | Note 3 | Note 4 |

**Step** has the usual velocity, pitch, gate and chance controls. Use Gate to choose TIE or the new LEG mode:

- **TIE:** turn **knob 3 (Gate)** past the normal gate lengths. It holds the chord into the next note step. If the chord changes, all its notes get a new attack.
- **LEG:** turn Gate one choice past TIE. Pitches shared by both chords stay held while the other notes join or leave.

Set TIE or LEG on the note that leads into the next one.

**Repeat** plays the same note or chord more than once. **Rept** sets the total number of hits, from 1 to 15. **Durat** sets the time span of the group. **C0** shapes the velocity of the hits. **C1** shapes their spacing and gate length.

**Motion** adds these controls:

- **Offst:** move the end of the gate earlier or later.
- **CvGld:** add CV pitch glide to the first hit. Later repeats have no glide.
- **Rng:** add random pitch changes to Voice 1 on later repeats. Positive values move up; negative values move up or down. Set it to **0** to turn it off.
- **Rpt%:** set a chance or condition for the extra repeats. It does not affect the first hit.

**Accum** adds a pitch shift as the pattern plays. The Accum knob sets the shift in scale steps; **0** turns it off. **Upper** and **Lower** set the limits. **Mode** sets what happens at a limit: **Wrap** loops, **Bounce** turns back, **Reset** jumps to the other end, and **Clamp** stays at the limit. **RWrap**, **RBounc** and **RReset** add random movement.

**AccOpts** controls how that pitch shift is used:

- **Trig:** **All** shifts on notes and repeats. **Step** shifts on note steps only. **Repeat** shifts on later repeat hits. **Silent** tracks the shift but does not apply it to the notes you hear.
- **AProb:** set the chance or condition for a new shift.
- **Untrig:** **On** keeps the last shift when the AProb rule skips a change. **Off** plays that note with no added shift.
- **Global:** **On** shares one shift and its limits across the note lane. **Off** gives each step its own shift and limits.

### Domino trigger steps

Hold a **trigger pad** to open its controls. Keep the pad held and press **16/◀** to move to the next page. There are three pages. The knobs match the fields from left to right. Press a knob to reset its field.

| Page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| **Step 1/3** | — | — | — | Prob |
| **Repeat 2/3** | Rept | Durat | C0 | C1 |
| **Motion 3/3** | Offst | Tie | — | Rpt% |

**Step** keeps the usual trigger chance control on **knob 4 (Prob)**.

**Repeat** adds triggers that move through the note lane. **Rept** sets the total number of hits, from 1 to 15. **Durat** sets their time span. **C0** shapes velocity. **C1** shapes spacing and gate length.

**Motion** adds these controls:

- **Offst:** move the trigger earlier or later.
- **Tie:** hold the current note or chord across the next trigger. That next trigger keeps the same note-lane position. Set Tie on the trigger that leads into it.
- **Rpt%:** set a chance or condition for the extra triggers.

All new step settings are saved with the pattern. They support copy, paste, Undo and Redo.

### Domino Mono/Poly note entry

Hold **Shift** and press the selected **sequencer button** until **Setup 3/3** appears. Turn **knob 1 (Voice)** to choose Mono or Poly.

This **Voice** setting controls how you enter notes. To choose which synth plays them, use the [Voices page](#choose-a-voice-for-each-note).

**Mono** replaces the note in a step. **Poly** adds notes to form a chord of up to four voices. To enter notes, hold a step and tap keyboard notes, or hold a chord and tap a step. Changing Mono/Poly leaves existing chords in place.

### Four Domino voices over CV/Gate

Press **Shift + LFO** to open the routing grid. Choose your Domino sequencer, then **Pitch** for a CV output and **Gate** for a gate output. Use **knob 1** to choose a voice from **1–4**.

Give each voice its own output pair. Set each CV and its matching Gate to the same sequencer and voice number. In official 6.0.8, Domino sent the full chord over MIDI but only Voice 1 over CV/Gate.

### Domino HARMON

Hold **Shift** and turn **knob 3 (Scale)** left past Chromatic to **HARMON**. Then use **Shift + knob 4** to choose a source sequencer in **Chord** or **Poly** mode.

Domino follows the harmony of that sequencer. Keep the source active. If scale confirmation is enabled, hold Shift and press knob 3 to apply your choice.

### 31 scales in Chord mode

In Chord mode, hold **Shift** and turn **knob 3 (Scale)**. The list now has **31 scales**, up from 12, and continues past Melodic. Use **Shift + knob 4** to set the root. If scale confirmation is enabled, hold Shift and press knob 3 to apply the scale.

The default chords fit the chosen scale. Some **Type** choices can still add notes outside it.

### SORT

In **Poly** and **Chord**, with all notes on **Auto**, SORT assigns the notes of an opening chord to CV/Gate voices from low to high. Voice 1 gets the lowest note. Once a note is sounding, it stays on its own oscillator as you add or release other notes. This works for live playing and overlapping sequenced notes.

Stop playback. Press **Shift + Back**, open **Analog → CV & Gate voice allocation** and choose **SORT**. Switching into or out of SORT releases held notes on all four sequencers.

Play **C, E and G** together. They go to Voices 1, 2 and 3. Release E and play A above G. A takes the free Voice 2. C and G keep playing on Voices 1 and 3 without retriggering.

**Playing one note at a time.** SORT groups notes that arrive before the first CV/Gate update or key release. Later notes take the lowest-numbered free voice, even if you play a lower note. Release everything and the next note starts on Voice 1.

**When all voices are busy.** With one output, the first note keeps playing while you hold it. When you free a voice, the lowest waiting pitch takes it. SORT remembers up to eight different pitches. If you play a ninth, free a slot and play that note again. Repeating the same pitch uses one voice and the first release frees it.

If you use the [Voices page](#choose-a-voice-for-each-note), SORT gives each assigned note its chosen voice first. It then assigns the Auto notes in pitch order in Poly and Chord, or in the order you entered them in Domino. See the [live playing examples](LIVE-VOICE-ALLOCATION-SPEC.md).

**LRU, LOW and Unison** are still in the same menu. With Unison, one held note plays on all assigned voices. More notes spread across those voices.

## Fixes and playback changes

**Fixed in Custom24**

- **Domino Accum.** Pressing Play used to turn Global off and clear the shared Upper limit. Both now keep their settings. If you set a melody to climb two semitones and start over, it still does that after you stop and restart playback.
- **Descending Chord strums.** After loading a Chord pattern over Domino, a downward strum could play unrelated pitches. A pattern that started with a downward strum could also end its first chord on the wrong note. Both cases now play the correct notes from high to low.

**Earlier fixes included in this version**

- **Domino chords:** upper voices change during TIE even when the lowest note stays the same.
- **Domino MIDI pitch:** transpose keeps the full pitch shift, including downward shifts and whole octaves.
- **Domino MOD lanes:** shifting a MOD lane leaves the other note data in place.
- **Unison note release:** outputs return to notes that are still held. Each sequencer closes its gates when its last note is released. Releasing a note on one sequencer leaves the others alone.
- **Changing outputs.** Moving a sounding gate to another sequencer stops the old note. Moving an unused output now leaves the other voices able to release normally, including on Stop. This works with SORT, LRU, LOW and Unison. CV and Gate can still be assigned separately.
- **Loading Domino patterns:** changing from another mode no longer sends stray MIDI note-off messages.
- **Repeats:** pitch, velocity and gate length follow the repeat settings.
- **Gate knob:** slow turns go past 99% and select TIE and LEG in that order.

## Build from source (Mac)

The source in this folder is the code for the changes. The build adds it to the original MkI 6.0.8 firmware file, which you download from OXI. OXI's full firmware source is not included.

The default build makes the same Custom24 file as the download. See [BUILD.md](BUILD.md) for exact input checksums and [TESTING.md](TESTING.md) for the test results.

### 1. Get the tools and files

We tested the build on an **Apple silicon Mac** with these tools.

- **Xcode 27.0** from [Apple's Xcode downloads](https://developer.apple.com/xcode/resources/). Open it once to finish setup. In Terminal, run `clang --version`. The verified version is **Apple clang 21.0.0 (`clang-2100.3.34.2`)**.
- **uv**, which sets up Python and its packages. Follow the [uv install guide](https://docs.astral.sh/uv/getting-started/installation/), then open a new Terminal window.

On this GitHub page, choose **Code → Download ZIP** and unzip it. Download the original **`oxi_one_6_0_8.syx`** from [OXI's 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8) into your **Downloads** folder.

### 2. Open the source folder

In Terminal, type `cd` followed by a space. Drag in the unzipped folder that contains **`build.py`** and **`requirements.txt`**, then press Return.

### 3. Run the build

Copy these commands into Terminal. The first one downloads Python **3.13.14** if needed.

```sh
uv venv --python 3.13.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -B build.py \
  --official "$HOME/Downloads/oxi_one_6_0_8.syx" \
  --out build
```

If you put the official file elsewhere, change the path after `--official`. Keep the quotes around the path.

Each build needs a new or empty output folder. If `build` is already in use, change `--out build` to `--out build-second`.

### 4. Install the result

A successful build places the firmware here.

```text
build/OXI_ONE_MkI_6.0.8-custom.24.syx
```

Install it with OXI App using the [steps above](#install-it-on-your-mki).

If you see **SHA-256 mismatch**, the build found a file it did not expect. Check the official firmware file and the tool versions listed above. Using a different compiler can also cause this error.

## Go back to official firmware

1. On the MkI, choose **LRU, LOW or Unison** in **Analog → CV & Gate voice allocation** and save the setting.
2. Stop playback. Unplug CV/Gate and MIDI cables, leaving USB connected.
3. In OXI App, use **Update Firmware from File** to load the original **`oxi_one_6_0_8.syx`**.
4. Keep power and USB connected until the update and restart finish.
5. Check the MkI's version screen. It should show **6.0.8** with no Custom name.
6. Restore the project backups you made while running official firmware.

Use your original backups for Poly and Chord patterns with manual voices and for Domino patterns with custom settings.

### If the MkI will not start

If no update is in progress, turn the MkI off. Hold **Mute** while you turn it on to enter **FW Update** mode. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).

Connect USB and open OXI App 2.1.0. Use **Update Firmware from File** to load the original MkI 6.0.8 file. Keep power and USB connected until it finishes.
