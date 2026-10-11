# OXI ONE MkI — Custom21

Custom21 is an unofficial update for the **OXI ONE MkI**, based on OXI firmware **6.0.8**. It adds Domino step controls, four Domino voices over CV/Gate, more Chord scales, and a new way to assign CV/Gate voices. It also fixes several note and gate issues.

**For MkI only. Do not install it on a MkII. Use at your own risk.**

**Known SORT issue:** held notes can move to other CV/Gate outputs when you add or release another note. In a Eurorack patch, this can move a sustained note to a different oscillator. [See the example below](#sort-assign-cvgate-voices-by-pitch).

- [Download the firmware](#download-the-firmware)
- [Install it on your MkI](#install-it-on-your-mki)
- [New features and controls](#new-features-and-controls)
- [Fixes and playback changes](#fixes-and-playback-changes)
- [Build from source](#build-from-source-mac)
- [Go back to official firmware](#go-back-to-official-firmware)

## Download the firmware

Download **[OXI_ONE_MkI_6.0.8-custom.21.syx](OXI_ONE_MkI_6.0.8-custom.21.syx)**. This is the file you install on the MkI. It sits beside this README in the main folder.

Open the link, then click **Download raw file** on GitHub. Keep the `.syx` file ending.

You also need:

- A USB data cable.
- [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0). Open **Assets** on that page to find the app download.
- The original **`oxi_one_6_0_8.syx`** from [OXI's 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8). Keep it in case you want to go back to official firmware.

You can install the ready-made file above or [build your own copy](#build-from-source-mac).

## Install it on your MkI

### Back up your projects

Save your current project on the OXI. Connect it by USB and use OXI App to back up your projects. Check that the backup files are on your computer.

**Keep those backups.** Custom21 can load old Domino patterns, but official 6.0.8 cannot read Domino patterns saved with the new settings. Keep backups of your custom projects in a separate folder.

### Load the update

These steps use **OXI App 2.1.0**.

1. Stop playback. Unplug the CV/Gate and MIDI cables. Leave USB connected.
2. In OXI App, choose **OXI ONE → Firmware**.
3. Click **⋯** beside the installed version, then **Update Firmware from File**.
4. Open **`OXI_ONE_MkI_6.0.8-custom.21.syx`**.
5. Follow the app's prompts. Keep power and USB connected until the MkI has finished the update and restarted.
6. On the MkI, press **Shift + Back**. Use knob 1 to open **System → FW & HW Version**.
7. Check for **SW: 6.0.8-custom.21** and **Oct 10 2026** on the screen.

OXI App shows only **6.0.8**, so check the full version on the MkI itself. You can now reconnect your instruments.

If OXI App cannot find the MkI, close other apps that use its MIDI ports and check the USB cable.

## New features and controls

### Domino note steps

Hold a **note pad** to open its controls. Keep the pad held and press **16/◀** to move to the next page. There are five pages. The four knobs match the fields from left to right. Press a knob to reset its field.

| Page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| **Step 1/5** | Vel | Note | Gate | Prob |
| **Repeat 2/5** | Rept | Durat | C0 | C1 |
| **Motion 3/5** | Offst | CvGld | Rng | Rpt% |
| **Accum 4/5** | Accum | Mode | Upper | Lower |
| **AccOpts 5/5** | Trig | AProb | Untrig | Global |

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

### SORT: assign CV/Gate voices by pitch

Press **Shift + Back**, then open **Analog → CV & Gate voice allocation** and choose **SORT**.

In Poly and Chord modes, Voice 1 plays the lowest held note. The other voices follow in pitch order. SORT updates this order each time a note starts or stops. With just one output assigned, it follows the lowest held note.

**Known issue: a held note can move to a different oscillator.** For example, with each voice sent to its own CV/Gate pair:

| Action | Voice 1 | Voice 2 | Voice 3 |
| --- | --- | --- | --- |
| Hold C–E–G | C | E | G |
| Release E, keep C and G held | C | G | — |
| Play A above G, keep C and G held | C | G | A |

G moves from Voice 3 to Voice 2 as soon as E is released. Voice 3's gate closes. If those voices use different oscillators, G changes oscillator even though it is still held. Adding A does not put G back on Voice 3. In the table, **—** means no active note.

This can affect both live playing and sequenced notes that overlap. **Avoid SORT if each held note must stay on the same oscillator.** This issue is still present in Custom21; it has not been fixed.

Choose SORT while stopped. Turning it on or off releases held notes on all four sequencers.

SORT can remember eight different pitches. If you hold more, it keeps the eight lowest. To bring back a higher note that was dropped, release it and play it again. In other modes, SORT uses the usual LRU behavior.

**LRU, LOW and Unison** are still in the same menu. With Unison, one held note plays on all assigned voices. More notes spread across those voices.

## Fixes and playback changes

These fixes apply as soon as you install Custom21:

- **Domino chords:** upper voices change during TIE even when the lowest note stays the same.
- **Domino MIDI pitch:** transpose keeps the full pitch shift, including downward shifts and whole octaves.
- **Domino MOD lanes:** shifting a MOD lane leaves the other note data in place.
- **Unison note release:** outputs return to notes that are still held. Each sequencer closes its gates when its last note is released. Releasing a note on one sequencer leaves the others alone.
- **Changing outputs:** when you move a sounding gate to another sequencer, the old note stops. You can still assign CV and Gate on their own.
- **Loading Domino patterns:** changing from another mode no longer sends stray MIDI note-off messages.
- **Repeats:** pitch, velocity and gate length follow the repeat settings. Tempo changes made while stopped take effect when you press Start.
- **Gate knob:** slow turns select TIE and LEG reliably. Undo and Redo work with both choices.

## Build from source (Mac)

The source in this folder is the code for the changes. The build adds it to the original MkI 6.0.8 firmware file, which you download from OXI. OXI's full firmware source is not included.

### 1. Get the tools and files

Use an **Apple silicon Mac** with:

- **Xcode 26.6** from [Apple's Xcode downloads](https://developer.apple.com/xcode/resources/). Open it once to finish setup. In Terminal, run `clang --version`. It must show **Apple clang 21.0.0 (`clang-2100.1.1.101`)**.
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

A successful build creates this file:

```text
build/OXI_ONE_MkI_6.0.8-custom.21.syx
```

Install it with OXI App using the [steps above](#install-it-on-your-mki).

If you see **SHA-256 mismatch**, the build found a file it did not expect. Check the official firmware file and the tool versions listed above. Using a different compiler can also cause this error.

## Go back to official firmware

1. On the MkI, choose **LRU, LOW or Unison** in **Analog → CV & Gate voice allocation** and save the setting.
2. Stop playback. Unplug CV/Gate and MIDI cables, leaving USB connected.
3. In OXI App, use **Update Firmware from File** to load the original **`oxi_one_6_0_8.syx`**.
4. Keep power and USB connected until the update and restart finish.
5. Check the MkI's version screen. It should show **6.0.8** with no Custom name.
6. Restore the project backups you made before installing Custom21.

Official firmware cannot read Domino patterns saved with the new custom settings.

### If the MkI will not start

If no update is in progress, turn the MkI off. Hold **Mute** while you turn it on to enter **FW Update** mode. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).

Connect USB and open OXI App 2.1.0. Use **Update Firmware from File** to load the original MkI 6.0.8 file. Keep power and USB connected until it finishes. If the MkI still will not start, contact [OXI support](https://oxiinstruments.com/support).
