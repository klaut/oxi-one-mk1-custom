# OXI ONE MkI controls

[Install](#install-it-on-your-mki) · [Voices](#voices) · [Domino](#domino-monopoly-note-entry) · [Chord scales](#31-scales-in-chord-mode) · [SORT](#sort) · [Official firmware](#go-back-to-official-firmware)

## Voices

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

CV sets the pitch. Gate tells the synth when to play and how long to hold the note. The voice number links the note to those outputs.

### Where to find Voices

With [SORT](#sort) selected, hold a step until its controls appear. Keep holding it while you edit.

| Mode | Open Voices | Knobs from left to right |
| --- | --- | --- |
| Poly or Chord | Tap **16/◀** once | Lowest note to highest |
| Domino | On a note step, tap **16/◀** until **Voices 6/6** appears | The order you entered the notes |

Turn the knob under a note to choose a voice. Click it to return to **Auto**.

In Poly and Chord, keep holding the step and tap **16/◀** to cycle through both pages.

| Tap | Poly | Chord |
| --- | --- | --- |
| 1 | Notes 1–4 | Notes 1–4 |
| 2 | Notes 5–7 | Notes 5–8 |
| 3 | Back to the step editor | Back to the step editor |

Unused slots stay blank. If the step has four notes or fewer, the whole second page is blank. Turning or clicking a knob under a blank slot does nothing.

- In Chord mode, knob 1 on the first page controls the lowest note even if you change the inversion.
- To swap two voices, set one note to **Auto** first. This frees its voice for the other note.

### Save and recall

- Tap **Save** and double-tap a slot in your sequencer’s row. This replaces the pattern in that slot.
- To recall the pattern, tap **Load** and tap that slot once.
- The pattern stores voice choices. The project stores output settings.

### If a note doesn't play

| Screen | What it means |
| --- | --- |
| **Use SORT** | Choose **SORT** in [the output settings](#set-up-your-outputs) to hear your choices. |
| **No CV**, **No Gate** or **Unrouted** | Check that both outputs use the same sequencer and voice in **Shift + LFO**. |
| **busy** | Another note is using the voice. The new note can still start if the voice becomes free in time. |

A voice can use any pair of outputs. If you move the cables, assign the new outputs to the same voice in **Shift + LFO**. You can keep the same pattern.

See the [MkI manual](https://drive.google.com/file/d/18S9YaR88RzGbJc3eaflH6dNYpyFURrpj/view?usp=drive_link), pages 98–100, for the CV/Gate grid.

### Copy and move notes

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

### Using a pattern with Custom22

Set every note to **Auto** and save the pattern to a new slot. Custom22 can open that copy. You can also [make a Custom22 copy on your computer](BUILD.md#make-a-copy-for-custom22).

## Domino

### Domino Mono/Poly note entry

Choose **Mono** to replace a note when you enter a new one. Choose **Poly** to build a chord of up to four notes. Switching between them leaves existing chords in place.

1. Hold **Shift** and press the selected sequencer button until **Setup 3/3** appears.
2. Turn **knob 1 (Voice)** to **Mono** or **Poly**.
3. Hold a step and tap keys, or hold a chord and tap a step.

The **Voice** setting here controls note entry. The [Voices page](#set-up-your-outputs) controls which synth plays each note.

### Four Domino voices over CV/Gate

You can play up to four notes at once over CV/Gate in Domino. Official 6.0.8 sends the whole chord over MIDI but only the first note over CV/Gate.

Give each synth its own pair of outputs and a voice number from 1 to 4.

1. Press **Shift + LFO**. Choose your Domino sequencer for both outputs.
2. Set the CV output to **Pitch** and the gate output to **Gate**.
3. Use knob 1 to select the same voice number for both.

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
| **[Voices 6/6](#set-up-your-outputs)** | Note 1 | Note 2 | Note 3 | Note 4 |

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

### Domino HARMON

**HARMON** lets Domino follow another sequencer’s chords.

1. Hold **Shift** and turn **knob 3 (Scale)** left past Chromatic to **HARMON**.
2. Hold **Shift** and turn **knob 4** to choose a **Chord** or **Poly** sequencer.
3. If scale confirmation is on, hold **Shift** and click **knob 3**. Keep the other sequencer active.

## 31 scales in Chord mode

Chord mode now has 31 scales, up from 12. The default chords fit the scale. Some **Type** choices can add notes outside it.

Hold **Shift** and turn **knob 3 (Scale)** past Melodic to see the extra scales. Use **Shift + knob 4** to set the root. If scale confirmation is on, hold **Shift** and click **knob 3**.

## SORT

In Poly and Chord, **SORT** keeps held notes on the same synth as you add or release other notes. It also lets you [choose a voice for each note](#set-up-your-outputs).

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
<summary>Earlier fixes</summary>

- **Domino chords.** Tied chords update their upper notes even when the lowest note stays the same.
- **Domino MIDI.** Transposing now works in both directions, including whole octaves.
- **Domino modulation.** Shifting a MOD lane leaves the other notes in place.
- **Unison.** When you release a note, the outputs return to notes you’re still holding. Releasing the last note closes the gates on that sequencer only.
- **Changing outputs.** Moving an active gate to another sequencer stops its old note. Moving an unused output no longer leaves notes stuck. This works in SORT, LRU, LOW and Unison. You can still assign CV and Gate separately.
- **Loading Domino patterns.** Switching from another mode no longer sends stray MIDI note-off messages.
- **Repeats.** Pitch, velocity and gate length follow the repeat settings.
- **Gate knob.** Turning slowly past 99% now selects TIE, then LEG.

</details>

## Install it on your MkI

**Keep your original backups.** Older firmware may not open patterns saved with the new settings.

1. Save your work. Connect the MkI by USB and back up your projects with [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0).
2. Open [the Custom25 firmware file](OXI_ONE_MkI_6.0.8-custom.25.syx) and click **Download raw file**.
3. Stop playback. Unplug the MIDI and CV/Gate cables. Leave USB connected.
4. In OXI App, open **OXI ONE → Firmware → ⋯ → Update Firmware from File**. Select the downloaded file.
5. Keep power and USB connected until the MkI restarts.

Check **Shift + Back → System → FW & HW Version** on the MkI. It should show **6.0.8-custom.25**. The app only shows **6.0.8**.

## Installation help

If OXI App cannot find the MkI, close other apps that use its MIDI ports and check the USB cable. See [how to install Custom25](#install-it-on-your-mki).

Custom25 opens patterns from Custom22 and Custom24. A pattern saved with manual voice choices may need a [separate copy for Custom22](#using-a-pattern-with-custom22). Official 6.0.8 cannot read Domino patterns saved with custom settings.

## Go back to official firmware

Download the original **`oxi_one_6_0_8.syx`** from [OXI’s 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8). Have your original project backups ready.

1. Stop playback. Press **Shift + Back** and open **Analog → CV & Gate voice allocation**. Choose **LRU**, **LOW** or **Unison** and save the setting.
2. Unplug the CV/Gate and MIDI cables. Leave USB connected.
3. In OXI App, use **Update Firmware from File** to load the original **`oxi_one_6_0_8.syx`**.
4. Keep power and USB connected until the update and restart finish.
5. Check the MkI's version screen. It should show **6.0.8** with no Custom name.
6. Restore the project backups you made while running official firmware.

### If the MkI will not start

If no update is in progress, turn the MkI off. Hold **Mute** while you turn it on to enter **FW Update** mode. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).

Connect USB and open OXI App 2.1.0. Use **Update Firmware from File** to load the original MkI 6.0.8 file. Keep power and USB connected until it finishes.
