# OXI ONE MkI — Custom24

Custom24 is an unofficial update for the **OXI ONE MkI**, based on OXI firmware **6.0.8**. It adds more ways to edit Domino patterns, lets Domino play up to four notes over CV/Gate and expands Chord mode to 31 scales.

**For MkI only. Do not install it on a MkII. Use at your own risk.**

**New in Custom24** — [Choose which synth plays each note](#choose-a-voice-for-each-note) in Poly, Chord and Domino. You can also copy a single note, shift a melody or double its length in Domino. [See all changes and fixes](CUSTOM24.md).

- [Download](#download-the-firmware) and [install the update](#install-it-on-your-mki)
- [Choose a voice for each note](#choose-a-voice-for-each-note)
- [Copy and move notes](#copy-and-move-notes)
- [Domino notes](#domino-note-steps), [triggers](#domino-trigger-steps) and [chords](#domino-monopoly-note-entry)
- [HARMON](#domino-harmon), [Chord scales](#31-scales-in-chord-mode) and [SORT](#sort)
- [Fixes and playback changes](#fixes-and-playback-changes)
- [Build from source](#build-from-source-mac)
- [Go back to official firmware](#go-back-to-official-firmware)

## Download the firmware

Open **[OXI_ONE_MkI_6.0.8-custom.24.syx](OXI_ONE_MkI_6.0.8-custom.24.syx)** and click **Download raw file**. Keep the `.syx` file extension. You can check the download against the [SHA-256 checksum](SHA256SUMS).

You’ll also need a USB data cable and [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0). Look under **Assets** for the app.

Keep a copy of the original **`oxi_one_6_0_8.syx`** from [OXI’s 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8) in case you want to go back.

## Install it on your MkI

### Back up your projects

1. Save your current project on the OXI.
2. Connect the OXI to your computer by USB. Use OXI App to back up your projects.
3. Check that the backup files are on your computer. **Keep these original backups.**

Custom24 opens patterns from Custom22. If you save a pattern after choosing a voice for a note, older firmware may no longer open it. You can [make a separate copy for Custom22](#using-a-pattern-with-custom22).

Official 6.0.8 cannot read Domino patterns saved with custom settings. Use your original backups if you return to official firmware.

### Load the update

1. Stop playback. Unplug the CV/Gate and MIDI cables. Leave USB connected.
2. In OXI App, choose **OXI ONE → Firmware**.
3. Click **⋯** beside the installed version, then **Update Firmware from File**.
4. Open **`OXI_ONE_MkI_6.0.8-custom.24.syx`** and follow the prompts.
5. Keep power and USB connected until the MkI finishes updating and restarts.

### Check the version

On the MkI, press **Shift + Back**. Use knob 1 to open **System → FW & HW Version**. Look for **SW: 6.0.8-custom.24** and **Dec 20 2026**. OXI App only shows **6.0.8**.

Load your project, check which outputs it uses and reconnect your instruments.

If OXI App cannot find the MkI, close other apps that use its MIDI ports and check the USB cable.

## New features and controls

### Choose a voice for each note

The **Voices** page lets you choose which synth plays each note in **Poly, Chord and Domino**.

This works over **CV/Gate**. CV sets the pitch. Gate tells the synth when to play and how long to hold the note. MIDI notes and channels stay the same.

Give the two outputs connected to your synth the same **voice number**. Then pick that number for a note. For example, if your bass synth uses **Voice 2**, choose **V2** to send it a note. **Auto** lets the OXI choose.

#### Play the lowest note on a bass synth

Choose a **Chord** pattern with at least one chord.

**Set up the bass synth**

1. Stop playback. Connect **CV 2** to the synth’s pitch input and **Gate 2** to its gate input.
2. Press **Shift + Back**. Go to **Analog → CV & Gate voice allocation** and choose **SORT**.
3. Press **Shift + LFO**. Set both outputs to your Chord sequencer. Use knob 1 to choose the voice for each output.

| Output | Setting | Voice |
| --- | --- | --- |
| CV 2 | Pitch | Voice 2 |
| Gate 2 | Gate | Voice 2 |

**Choose the note**

1. Press **Back**. Hold a chord step until its controls appear.
2. Keep holding the step and tap **16/◀** once to open **Voices**.
3. Turn the first knob to **V2**. Look for **CV2 G2** on the screen. Leave the other notes on **Auto**.
4. Release the step and press **Play**. Your bass synth now plays the lowest note on that step.

**CV2 G2** means the note goes to CV 2 and Gate 2. To let the OXI choose again, open **Voices** and click the first knob.

**Save your choices**

- **Save the pattern** to keep your note choices. Tap **Save** and double-tap a slot in your sequencer’s row. This replaces the pattern in that slot.
- **Load it again** by tapping **Load**, then tapping the same slot once.
- **Save the project** to keep your CV/Gate settings.

#### Where to find Voices

With [SORT](#sort) selected, hold a step until its controls appear. Keep holding it while you edit.

| Mode | Open Voices | Knobs from left to right |
| --- | --- | --- |
| Poly or Chord | Tap **16/◀** once | Lowest note to highest |
| Domino | On a note step, tap **16/◀** until **Voices 6/6** appears | The order you entered the notes |

Turn the knob under a note to choose a voice. Click it to return to **Auto**.

- In Poly and Chord, tap **16/◀** again to see notes beyond the first four.
- In Chord mode, knob 1 controls the lowest note even if you change the inversion.
- To swap two voices, set one note to **Auto** first. This frees its voice for the other note.

<details>
<summary>If a note doesn’t play</summary>

| Screen | What it means |
| --- | --- |
| **Use SORT** | Choose **SORT** as shown [above](#play-the-lowest-note-on-a-bass-synth) to hear your choices. |
| **No CV**, **No Gate** or **Unrouted** | Check that both outputs use the same sequencer and voice in **Shift + LFO**. |
| **V2 busy** | Another note is using Voice 2. The new note can still start if the voice becomes free before the note ends. |

The voice number and output numbers can differ. If you move the cables to CV 4 and Gate 4, assign those outputs to Voice 2 in **Shift + LFO**. Your pattern can stay the same.

See the [MkI manual](https://drive.google.com/file/d/18S9YaR88RzGbJc3eaflH6dNYpyFURrpj/view?usp=drive_link), pages 98–100, for the CV/Gate grid.

</details>

#### Copy and move notes

Copying a step keeps its voice choices. Converting a sequence to another mode sets the new sequence to **Auto**.

- **Poly** — Hold **Copy** and tap a note. Hold **Paste** and tap the pad for its new step and pitch.
- **Chord** — Copy the whole chord.

**Copy one note in Domino**

1. Hold a note step and tap **16/◀** until **Voices 6/6** appears.
2. Keep holding the step. Hold **Copy** and click the knob under the note you want.
3. Release everything. Hold **Paste** and tap the step where you want to add the note.

The other notes stay in place. If the voice is taken, the new note uses **Auto**.

**Change a Domino melody without changing the rhythm**

- **Shift + ←** or **Shift + →** moves the notes one step left or right. Notes wrap around at the ends.
- **Shift + Copy** adds a copy of the melody and its voice choices at the end, up to 64 note steps.

#### Using a pattern with Custom22

Set every note to **Auto** and save the pattern to a new slot. Custom22 can open that copy. You can also [make a Custom22 copy on your computer](BUILD.md#make-a-copy-for-custom22).

### Domino note steps

In Domino, **notes** tell the OXI what to play. **Triggers** tell it when to play.

Hold a note pad to see its controls. Keep holding it and tap **16/◀** to change pages. Turn a knob to change the value above it. Click to reset it.

| Page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| **Step 1/6** | Vel | Note | Gate | Prob |
| **Repeat 2/6** | Rept | Durat | C0 | C1 |
| **Motion 3/6** | Offst | CvGld | Rng | Rpt% |
| **Accum 4/6** | Accum | Mode | Upper | Lower |
| **AccOpts 5/6** | Trig | AProb | Untrig | Global |
| **[Voices 6/6](#choose-a-voice-for-each-note)** | Note 1 | Note 2 | Note 3 | Note 4 |

**Step** sets velocity, pitch, note length and the chance that the step plays. To join two steps, turn **Gate** past 99% on the first step.

- **TIE** holds the chord into the next step. If the chord changes, all the notes play again.
- **LEG** holds any notes the two chords share. Only new notes start. Turn **Gate** one step past **TIE** to select it.

**Repeat** plays the same note or chord several times. Set **Rept** to 3 to hear three hits in total.

| Control | What it changes |
| --- | --- |
| Rept | Total hits, from 1 to 15 |
| Durat | How long the group of hits lasts |
| C0 | How the velocity changes from hit to hit |
| C1 | The spacing and gate length of the hits |

**Motion** changes how a note plays.

- **Offst** ends the gate earlier or later.
- **CvGld** adds a pitch glide over CV to the first hit only.
- **Rng** randomly changes the pitch of the first note on later hits. Positive values shift it up. Negative values can shift it either way. Set it to 0 to turn this off.
- **Rpt%** sets the chance or condition for extra hits. The first hit is unaffected.

**Accum** shifts the pitch as the pattern plays. Set **Accum** to +1 to climb one scale step at a time, or 0 to turn it off. **Upper** and **Lower** set the limits.

**Mode** chooses what happens at a limit. **Wrap** loops around, **Bounce** reverses direction, **Reset** jumps to the opposite limit and **Clamp** stays at the limit. **RWrap**, **RBounc** and **RReset** add randomness.

**AccOpts** controls when the pitch changes.

- **Trig** applies the shift to every hit (**All**), the first hit of each step (**Step**) or later hits (**Repeat**). **Silent** keeps track of the shift without changing the pitch you hear.
- **AProb** sets the chance or condition for a new shift.
- **Untrig** decides what happens when a shift is skipped. **On** keeps the last shift. **Off** plays the original pitch.
- **Global** lets all note steps share one running pitch shift and the same limits. Turn it off to give each step its own.

### Domino trigger steps

Hold a trigger pad and tap **16/◀** to change pages. Turn a knob to edit a value. Click to reset it.

| Page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| **Step 1/3** | — | — | — | Prob |
| **Repeat 2/3** | Rept | Durat | C0 | C1 |
| **Motion 3/3** | Offst | Tie | — | Rpt% |

**Prob** sets the chance that the trigger plays.

**Repeat** adds extra triggers. Each one advances to the next note step. The four knobs work like the [note repeat controls](#domino-note-steps).

For example, start with three notes in a row, C, E and G.

- Set **Rept** to 3 on the first **note** to hear **C, C, C**.
- Set **Rept** to 3 on the first **trigger** instead to hear **C, E, G**.

**Motion** controls timing, ties and repeats.

- **Offst** moves the trigger earlier or later.
- **Tie** holds the current note or chord through the next trigger without advancing to another note. Set it on the first trigger.
- **Rpt%** sets the chance or condition for extra triggers.

Save the pattern to keep your edits. You can also copy, paste, undo and redo them.

### Domino Mono/Poly note entry

Choose **Mono** to replace a note when you enter a new one. Choose **Poly** to build a chord of up to four notes. Switching between them leaves existing chords in place.

1. Hold **Shift** and press the selected sequencer button until **Setup 3/3** appears.
2. Turn **knob 1 (Voice)** to **Mono** or **Poly**.
3. Hold a step and tap keys, or hold a chord and tap a step.

The **Voice** setting here controls note entry. The [Voices page](#choose-a-voice-for-each-note) controls which synth plays each note.

### Four Domino voices over CV/Gate

You can play up to four notes at once over CV/Gate in Domino. Official 6.0.8 sends the whole chord over MIDI but only the first note over CV/Gate.

Give each synth its own pair of outputs and a voice number from 1 to 4.

1. Press **Shift + LFO**. Choose your Domino sequencer for both outputs.
2. Set the CV output to **Pitch** and the gate output to **Gate**.
3. Use knob 1 to select the same voice number for both.

### Domino HARMON

**HARMON** lets Domino follow another sequencer’s chords.

1. Hold **Shift** and turn **knob 3 (Scale)** left past Chromatic to **HARMON**.
2. Hold **Shift** and turn **knob 4** to choose a **Chord** or **Poly** sequencer.
3. If scale confirmation is on, hold **Shift** and click **knob 3**. Keep the other sequencer active.

### 31 scales in Chord mode

Chord mode now has 31 scales, up from 12. The default chords fit the scale. Some **Type** choices can add notes outside it.

Hold **Shift** and turn **knob 3 (Scale)** past Melodic to see the extra scales. Use **Shift + knob 4** to set the root. If scale confirmation is on, hold **Shift** and click **knob 3**.

### SORT

In Poly and Chord, **SORT** keeps held notes on the same synth as you add or release other notes. It also lets you [choose a voice for each note](#choose-a-voice-for-each-note).

Stop playback. Press **Shift + Back**, open **Analog → CV & Gate voice allocation** and choose **SORT**. Switching into or out of SORT releases held notes on all four sequencers.

Try this in **Poly** or **Chord** with all notes on **Auto**.

| What you play | Voice 1 | Voice 2 | Voice 3 |
| --- | --- | --- | --- |
| C, E and G | C | E | G |
| Release E | C | — | G |
| Play A above G | C | A | G |

The OXI assigns the first chord from low to high. A takes the voice that E just freed. C and G keep playing without restarting. This works when you play live or when notes overlap in a pattern.

- **One note at a time.** New notes take the lowest-numbered free voice, even if the new pitch is lower. Release everything and the next note starts on Voice 1.
- **All voices busy.** Held notes keep playing. The lowest waiting note plays when a voice becomes free.
- **Manual choices.** SORT gives those notes their chosen voices first. The remaining notes get free voices from low to high in Poly and Chord, or in the order you entered them in Domino.

<details>
<summary>Playing several notes at once</summary>

- SORT groups notes played together until the first CV/Gate update or key release.
- It tracks up to eight different pitches, including waiting notes. If you play a ninth, release one and play the ninth again.
- Playing the same pitch twice uses one voice. The first release frees it.

[More examples](LIVE-VOICE-ALLOCATION-SPEC.md)

</details>

You can also choose **LRU**, **LOW** or **Unison** in the same menu. These settings ignore your voice choices until you switch back to SORT. In Unison, one note plays on all assigned voices. More notes spread across them.

## Fixes and playback changes

**Fixed in Custom24**

- **Domino Accum.** Pressing Play used to turn **Global** off and reset the **Upper** limit. Both settings now stay as you left them.
- **Descending strums in Chord mode.** Downward strums now play the correct notes from high to low, including on the first step and after switching from Domino.

<details>
<summary>Earlier fixes included in Custom24</summary>

- **Domino chords.** Tied chords update their upper notes even when the lowest note stays the same.
- **Domino MIDI.** Transposing now works in both directions, including whole octaves.
- **Domino modulation.** Shifting a MOD lane leaves the other notes in place.
- **Unison.** When you release a note, the outputs return to notes you’re still holding. Releasing the last note closes the gates on that sequencer only.
- **Changing outputs.** Moving an active gate to another sequencer stops its old note. Moving an unused output no longer leaves notes stuck. This works in SORT, LRU, LOW and Unison. You can still assign CV and Gate separately.
- **Loading Domino patterns.** Switching from another mode no longer sends stray MIDI note-off messages.
- **Repeats.** Pitch, velocity and gate length follow the repeat settings.
- **Gate knob.** Turning slowly past 99% now selects TIE, then LEG.

</details>

## Build from source (Mac)

If you just want to install Custom24, [download the firmware](#download-the-firmware).

The build applies the changes in this repository to OXI’s original 6.0.8 firmware. It produces the same file as the download. OXI’s full firmware source is not included.

See [build instructions and checksums](BUILD.md) or [test results](TESTING.md).

### 1. Get the tools and files

These instructions use an **Apple silicon Mac**.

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

Look for this file in your build folder.

```text
build/OXI_ONE_MkI_6.0.8-custom.24.syx
```

Install it with OXI App using the [steps above](#install-it-on-your-mki).

If you see **SHA-256 mismatch**, the build found a file it did not expect. Check the official firmware file and the tool versions listed above. Using a different compiler can also cause this error.

## Go back to official firmware

1. Stop playback. Press **Shift + Back** and open **Analog → CV & Gate voice allocation**. Choose **LRU**, **LOW** or **Unison** and save the setting.
2. Unplug the CV/Gate and MIDI cables. Leave USB connected.
3. In OXI App, use **Update Firmware from File** to load the original **`oxi_one_6_0_8.syx`**.
4. Keep power and USB connected until the update and restart finish.
5. Check the MkI's version screen. It should show **6.0.8** with no Custom name.
6. Restore the project backups you made while running official firmware.

### If the MkI will not start

If no update is in progress, turn the MkI off. Hold **Mute** while you turn it on to enter **FW Update** mode. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).

Connect USB and open OXI App 2.1.0. Use **Update Firmware from File** to load the original MkI 6.0.8 file. Keep power and USB connected until it finishes.
