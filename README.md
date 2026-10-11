# OXI ONE MkI — Custom21

Custom21 is community firmware for the **OXI ONE MkI**, based on official version **6.0.8**. It adds more Domino controls, four-voice chords over CV/Gate, more Chord scales, and fixes for note release and playback.

**This is an unofficial release for MkI only. Do not install it on a MkII.**

- [Download the firmware](#download-the-firmware)
- [Install it on your MkI](#install-it-on-your-mki)
- [See what has changed](#what-has-changed)
- [Find and use the new features](#use-the-new-features)
- [Build from source](#build-from-source-mac)
- [Go back to official firmware](#go-back-to-official-firmware)

## Download the firmware

The file to install is **[OXI_ONE_MkI_6.0.8-custom.21.syx](OXI_ONE_MkI_6.0.8-custom.21.syx)**. It is in the main folder of this repository, beside this README.

Click the link, then click **Download raw file** on GitHub. Save the file on your computer. Keep the `.syx` ending; this is the file you will open in OXI App.

You will also need:

- An OXI ONE **MkI** and a USB data cable.
- [OXI App 2.1.0](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0). Open **Assets** on that page to find the app download.
- The original **`oxi_one_6_0_8.syx`** from [OXI's official 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8). Keep it in case you want to return to official firmware.

The ready-made `.syx` file is all you need from this repository to install Custom21.

## Install it on your MkI

### Back up your projects first

Save your current project on the OXI. Connect it by USB, then use OXI App to back up your projects. Check that the backup files are saved on your computer.

**Keep those backups unchanged.** Custom21 can load old Domino patterns, but official 6.0.8 cannot read Domino patterns saved with the new custom settings. Save backups of new custom projects in a separate place.

### Load the update

These steps use the menu names in **OXI App 2.1.0**.

1. Stop playback. Unplug the CV/Gate and MIDI cables from your MkI. Leave USB connected.
2. Open OXI App and choose **OXI ONE**, then **Firmware**.
3. Click **⋯** beside the installed version. Choose **Update Firmware from File**.
4. Select **`OXI_ONE_MkI_6.0.8-custom.21.syx`**, which you downloaded above.
5. Follow the app's prompts. Keep power and USB connected until the update and restart have finished.
6. On your MkI, press **Shift + Back**. Use knob 1 to open **System → FW & HW Version**.
7. Check that the screen shows **SW: 6.0.8-custom.21** and **Oct 10 2026**.

OXI App 2.1.0 shows only **6.0.8** in its Installed field. Use the MkI's own screen to check the full version name.

Open a fresh Domino pattern and try the new controls below. Reconnect your instruments once the MkI has started normally. If the app cannot find the device, close other apps that use its MIDI ports and check your USB cable.

## What has changed

The changes below are included in Custom21, on top of official MkI 6.0.8.

### Added features

- **[Mono or Poly note entry in Domino](#choose-mono-or-poly-note-entry).** Mono replaces the note in a step. Poly lets you build a chord of up to four notes. You can also hold a chord on the keyboard and add it to a step.
- **[More Domino step pages](#open-the-domino-step-pages).** Notes have five pages; triggers have three. Page numbers help you see where you are.
- **[Note and trigger repeats](#add-note-or-trigger-repeats).** Add up to 15 hits. Shape their spacing, gate length and velocity, and set the chance of extra repeats.
- **[Pitch and motion controls](#add-glide-random-pitch-or-gate-offset).** Shift pitch within a set range, add random changes, adjust timing or use CV glide. The [pitch accumulator](#make-pitch-move-with-the-accumulator) has seven modes for moving through its range.
- **[TIE and LEG for chords](#use-tie-leg-or-trigger-tie).** TIE holds notes through the next step. LEG keeps shared pitches held when a chord changes, while other notes join or leave. Both work with complete Domino chords.
- **[HARMON in Domino](#make-domino-follow-another-sequencer-with-harmon).** Make a Domino track follow a source track in Chord or Poly mode.
- **[All 31 scales in Chord mode](#choose-the-added-chord-scales).** Official 6.0.8 offers 12 scales here. The default chords now fit all 31 scales. Some chord Type choices can still add notes outside the scale.
- **[SORT for Poly and Chord](#choose-sort-or-unison).** Voice 1 follows the lowest held note. The other voices follow in pitch order. Release a lower note and the higher held notes return, even with just one output assigned.

The new Domino step settings are saved with your patterns. They also support copy, paste, Undo and Redo.

### Fixes and playback changes

- **[Full Domino chords over CV/Gate](#send-four-domino-voices-to-cvgate).** Official 6.0.8 sent the full chord over MIDI, but only Voice 1 reached CV/Gate. You can now assign Voices 1–4 to separate output pairs.
- **Correct chord changes during TIE.** Upper notes change even when the lowest note stays the same. A chord that stays the same keeps playing without a new attack.
- **Correct Domino MIDI transpose.** Shifting a pattern keeps the full pitch change, including octaves and downward shifts.
- **Safe MOD lane shifts.** Shifting a Domino MOD lane leaves the other note data alone.
- **[Reliable Unison release](#choose-sort-or-unison).** Outputs follow notes that are still held and close when you release the last note. Releasing notes on one sequencer leaves another sequencer's outputs alone.
- **Clean output reassignment.** Reassigning a sounding gate closes it before the new sequencer uses it. CV and Gate can be assigned separately.
- **Clean Domino pattern loads.** Loading Domino after another mode avoids stray MIDI note-off messages. Notes that should end on a pattern change still end.
- **Consistent repeat playback.** Repeats keep the correct pitch, velocity and gate length. A tempo change made while stopped takes effect when you press Play.
- **Easy TIE and LEG selection.** Slow turns of the Gate knob reach both choices. Undo and Redo still work.

## Use the new features

Start with a fresh pattern and select the sequencer you want to use. To make it a Domino sequencer, hold **Shift** and press its **sequencer button (1–4)** to open **Setup 1/3**. Turn **knob 4 (Mode)** to **DOMI**.

The fixes take effect through the normal controls once Custom21 is installed. Use the guide below to find the added features.

### Choose Mono or Poly note entry

Hold **Shift** and press the selected **sequencer button** until **Setup 3/3** appears. Turn **knob 1 (Voice)** to choose **Mono** or **Poly**, then return to the pattern.

- **Mono:** hold a note-step pad and tap a note on the bottom keyboard. Each new note replaces the one in that step.
- **Poly:** hold a note-step pad and tap several keyboard notes to build a chord, up to four notes.

You can also hold a chord on the keyboard and tap an empty note step to store it. Try **C–E–G** with Poly selected, then use the trigger lane to play that chord. Changing the Voice setting leaves existing chords in place.

### Send four Domino voices to CV/Gate

1. Stop playback and press **Shift + LFO** to open the CV/Gate routing grid.
2. Choose your Domino sequencer as the source for **CV 1** and **Gate 1**. The top four grid rows select sequencers 1–4.
3. Choose **Pitch** for the CV output and **Gate** for the gate output. These are on the fifth grid row.
4. Use **knob 1** to select **Voice 1** for both outputs.
5. Repeat for the other output pairs, using the voice numbers below.

| Output pair | Source | Voice |
| --- | --- | --- |
| CV 1 / Gate 1 | Your Domino sequencer | 1 |
| CV 2 / Gate 2 | Same sequencer | 2 |
| CV 3 / Gate 3 | Same sequencer | 3 |
| CV 4 / Gate 4 | Same sequencer | 4 |

For each pair, connect CV to a synth voice's pitch input and Gate to its gate or envelope input. Use the pitch format your synth needs, usually **V/Oct**, with zero pitch offset.

Play a four-note Domino chord such as **C–E–G–upper C**. Each pair carries one note; four synth voices let you hear the whole chord at once. Press **Stop** to release the gates.

### Open the Domino step pages

Hold a note-step or trigger-step pad until its editor opens. Keep holding the pad and **tap and release 16/◀**, the left-arrow button. Do this **without Shift** to move through the pages.

The four knobs change the four fields shown on screen, from left to right. Press a knob to reset its field.

| Note page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| Step **1/5** | Vel | Note | Gate | Prob |
| Repeat **2/5** | Rept | Durat | C0 | C1 |
| Motion **3/5** | Offst | CvGld | Rng | Rpt% |
| Accum **4/5** | Accum | Mode | Upper | Lower |
| AccOpts **5/5** | Trig | AProb | Untrig | Global |

| Trigger page | Knob 1 | Knob 2 | Knob 3 | Knob 4 |
| --- | --- | --- | --- | --- |
| Step **1/3** | — | — | — | Prob |
| Repeat **2/3** | Rept | Durat | C0 | C1 |
| Motion **3/3** | Offst | Tie | — | Rpt% |

### Add note or trigger repeats

Open the step's **Repeat** page and use these controls:

- **Rept:** total hits, from 1 to 15. Set it to 1 for a single hit.
- **Durat:** the time span used by the repeat group. Start at 1.
- **C0:** the velocity shape across the hits. Positive values make later hits stronger; negative values make them softer. Your sound must respond to velocity for this to be audible.
- **C1:** changes hit spacing and gate length. Start at 0 for even repeats, then turn it to hear the timing change.

On the **Motion** page, **knob 4 (Rpt%)** sets the chance of extra repeats. Start at **100%**. Try **50%** for variation, or **1 | 2** to add repeats on every other pass.

**Try note repeats:** use one C note, with note-lane length 1 and trigger-lane length 4. Turn on only the first trigger. On the note's Repeat page, set **Rept 4, Durat 1, C0 0 and C1 0**. Each trigger produces four Cs.

**Try trigger repeats:** put **C, E and G** on three separate note steps and set the note-lane length to 3. Keep each note at **Rept 1** and **Accum 0**. On the first trigger's Repeat page, set **Rept 3, Durat 1, C0 0 and C1 0**. The extra triggers move through the note lane, giving a quick **C–E–G** run.

### Add glide, random pitch or gate offset

Hold a **note step** and open **Motion 3/5**:

- **Knob 1 — Offst:** changes when the note's gate ends. It does not move the start of each note.
- **Knob 2 — CvGld:** sets CV glide. Try alternating C and G notes with **CvGld 50** to hear the pitch slide between them. Glide affects CV pitch; later note-repeat hits use no glide.
- **Knob 3 — Rng:** adds random pitch changes to later note repeats. Try **Rept 4** and **Rng 2**. Zero turns it off, positive values move upward, and negative values allow movement in both directions. In a chord, this changes Voice 1 on later repeats.
- **Knob 4 — Rpt%:** controls the chance or pattern of extra repeats, as described above.

### Make pitch move with the accumulator

The accumulator adds a pitch shift each time it advances, so one stored note can produce a moving melody. It moves in steps of the selected scale.

On a note's **Accum 4/5** page:

- **Knob 1 — Accum:** how far the pitch moves on each advance. Use a positive number to rise, a negative number to fall, or 0 to turn it off.
- **Knob 2 — Mode:** **Wrap** loops through the range; **Bounce** reverses direction; **Reset** jumps to the opposite limit; **Clamp** stops at the limit. **RWrap**, **RBounc** and **RReset** add random movement to those choices.
- **Knobs 3 and 4 — Upper and Lower:** set the highest and lowest pitch shifts.

The **AccOpts 5/5** page controls how it advances:

| Control | What it does |
| --- | --- |
| **Trig** | **All** advances on notes and repeats. **Step** advances on new note steps. **Repeat** starts a new count for each repeat group. **Silent** advances the count without applying the pitch shift. |
| **AProb** | Sets the chance or condition for the accumulator to advance. |
| **Untrig** | When AProb does not fire, **On** keeps the previous pitch shift; **Off** leaves it out. |
| **Global** | **Off** gives each note step its own count and range. **On** shares them across the note lane. |

**Try a rising line:** use one C note in **C Chromatic**, note-lane length 1, and **Rept 1**. Let the trigger lane play it repeatedly. Set **Accum 1, Mode Wrap, Upper 7 and Lower 0**. On AccOpts, choose **Trig Step, AProb 100%, Untrig Off and Global Off**. You will hear **C–C♯–D–D♯–E–F–F♯–G**, then C again. Set **Accum 0** to return to the original pitch.

### Use TIE, LEG or trigger Tie

For **note TIE or LEG**, hold a note step and return to **Step 1/5**. Turn **knob 3 (Gate)** past the normal gate lengths to **TIE**, then **LEG**. Put the setting on the note that leads into the next one.

- **TIE:** an unchanged chord stays held. When the chord changes, all of its notes update and receive a new attack.
- **LEG:** pitches shared by both chords stay held, while changed notes join or leave. Try **C–E–G** followed by **C–F–A**, with LEG on the first step: C stays held as the upper notes change.

For **trigger Tie**, hold a trigger pad and open **Motion 3/3**. Turn **knob 2 (Tie)** to **On**. That trigger holds the current note or chord across the next trigger, without moving to the next note step. Turn it **Off** for normal note-lane advance.

Press **Stop** to release held notes.

### Make Domino follow another sequencer with HARMON

1. Give another sequencer a repeating chord in **Chord** or **Poly** mode.
2. Select Domino, hold **Shift**, and turn **knob 3 (Scale)** left past Chromatic to **HARMON**.
3. If scale confirmation is enabled, keep Shift held and press knob 3.
4. Hold **Shift** and turn **knob 4** to choose the source sequencer.
5. Play both sequencers. Change the source chord from **C–E–G** to **D–F–A** and listen to Domino follow the new harmony.

Keep the source sequencer active. If HARMON returns to Chromatic, check that another sequencer is set to Chord or Poly.

### Choose the added Chord scales

Select a **Chord** sequencer, hold **Shift**, and turn **knob 3 (Scale)**. The list now continues past Melodic to **Blues** and the other added scales. If confirmation is enabled, keep Shift held and press knob 3 to apply the choice.

Use **Shift + knob 4** to choose the root, such as C. Try a fresh chord in **C Blues**, then switch to another scale. The usual **Type** and **Voic** controls still change the chord shape; some Type choices add notes outside the scale.

### Choose SORT or Unison

Stop playback, then press **Shift + Back** to open the main settings. Open **Analog → CV & Gate voice allocation** and choose **SORT** or **Unison**. Entering or leaving SORT releases held notes on all four sequencers.

For the examples below, use **Poly** mode and assign its CV/Gate voices as described in the routing section above. SORT also works in Chord mode.

**Try SORT:** hold G, then add a lower C. Voice 1 moves to C. Release C while holding G, and Voice 1 returns to G. With several outputs assigned, the voices follow pitch order from low to high.

SORT holds up to eight different pitches. If you add more, it keeps the eight lowest; play a dropped higher note again to bring it back. Other modes keep their normal LRU behavior when SORT is selected.

**Try Unison:** hold one keyboard note to send it to all assigned voices. Add more notes to spread them across the voices, then release them. The final release closes the gates.

## Build from source (Mac)

The source contains the code for these changes. The build adds them to the original MkI 6.0.8 firmware, which you must download separately. OXI's full firmware source is not included.

### 1. Get the tools and files

Use an **Apple silicon Mac** with these tools:

- **Xcode 26.6**, available through [Apple's Xcode downloads](https://developer.apple.com/xcode/resources/). Open it once to finish setup. Its compiler must report **Apple clang 21.0.0 (`clang-2100.1.1.101`)** when you run `clang --version` in Terminal.
- **uv**, a tool that sets up Python and its packages. Follow the [uv install guide](https://docs.astral.sh/uv/getting-started/installation/), then open a new Terminal window.

On this repository's GitHub page, choose **Code → Download ZIP** and unzip it. Download the original **`oxi_one_6_0_8.syx`** from [OXI's 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8) into your **Downloads** folder.

### 2. Open the source folder in Terminal

Type `cd` followed by a space. Drag the unzipped source folder into Terminal, then press Return. Choose the folder that contains **`build.py`** and **`requirements.txt`**.

### 3. Set up Python and build the file

Run these commands from that folder. The first command uses Python **3.13.14** and downloads it if needed.

```sh
uv venv --python 3.13.14 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -B build.py \
  --official "$HOME/Downloads/oxi_one_6_0_8.syx" \
  --out build
```

If you saved the official file elsewhere, replace the path after `--official` with its full path. Keep the quotes around it.

### 4. Find the finished firmware

When the build succeeds, the file to install is:

```text
build/OXI_ONE_MkI_6.0.8-custom.21.syx
```

Open that file in OXI App using the [install steps above](#install-it-on-your-mki). The build itself does not send anything to your MkI.

Each build needs a new or empty output folder. If `build` already exists, use `--out build-second` for the next run.

If the build reports **SHA-256 mismatch**, a file does not match the expected release. Check that you have the original MkI 6.0.8 file and the tool versions listed above. A different compiler may produce a different file and stop the build.

## Go back to official firmware

Before you go back, choose **LRU, LOW or Unison** in the voice allocation setting and save it. Keep your custom projects separate from your original backups.

Stop playback and unplug CV/Gate and MIDI cables. In OXI App, use **Update Firmware from File** to install the original **`oxi_one_6_0_8.syx`**. Wait for the update and restart, then check the version on the MkI's screen. It should show **6.0.8** with no Custom name.

Restore the project backups you made before installing Custom21. Official firmware cannot read Domino patterns saved with the new custom settings.

### If the MkI will not start

If no update is in progress, turn the MkI off. Hold **Mute** while you turn it on to enter **FW Update** mode. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).

Connect USB, open OXI App 2.1.0, and install the original MkI 6.0.8 file using **Update Firmware from File**. Keep power and USB connected until it finishes. If the device still will not start, contact [OXI support](https://oxiinstruments.com/support).
