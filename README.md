# OXI ONE MkI — Custom21

Custom21 is community firmware for the **OXI ONE MkI**, based on official version **6.0.8**. It adds more Domino controls, four-voice chords over CV/Gate, more Chord scales, and fixes for note release and playback.

**This is an unofficial release for MkI only. Do not install it on a MkII.. Use at your own risk.**

- [Download the firmware](#download-the-firmware)
- [Install it on your MkI](#install-it-on-your-mki)
- [New features and controls](#new-features-and-controls)
- [Fixes and playback changes](#fixes-and-playback-changes)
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

Reconnect your instruments once the MkI has started normally. If the app cannot find the device, close other apps that use its MIDI ports and check your USB cable.

## New features and controls

### Domino step pages

**Hold a note-step or trigger-step pad until its editor opens. Keep holding it, then tap and release the 16/◀ left-arrow button, without Shift, to cycle through the pages.** The four knobs match the four fields on screen, from left to right. Press a knob to reset its field.

Note steps have **five pages**; trigger steps have **three**. Page 1 keeps the usual step controls. The added pages are:

| Page | Knobs 1–4 | What it does |
| --- | --- | --- |
| **Repeat** — note 2/5, trigger 2/3 | Rept, Durat, C0, C1 | **Rept** sets 1–15 hits; **Durat** sets their time span. **C0** shapes velocity, while **C1** shapes spacing and gate length. Note repeats replay the current note or chord. Trigger repeats move through the note lane. |
| **Motion** — note 3/5 | Offst, CvGld, Rng, Rpt% | **Offst** adjusts when the gate ends. **CvGld** adds CV pitch glide; later note-repeat hits use no glide. **Rng** adds random pitch changes to Voice 1 on later repeats. **Rpt%** sets the chance or condition for extra repeats. |
| **Accum** — note 4/5 | Accum, Mode, Upper, Lower | Adds a pitch shift each time the accumulator advances. **Accum** sets the amount in scale steps; **Upper/Lower** set the range. Modes let the pitch wrap, bounce, reset, stop at a limit or move randomly. Set Accum to **0** to turn it off. |
| **AccOpts** — note 5/5 | Trig, AProb, Untrig, Global | **Trig** chooses when the pitch shift advances. **AProb** sets its chance or condition. **Untrig On** keeps the previous shift when that condition fails. **Global On** shares one pitch shift and range across the note lane. |
| **Motion** — trigger 3/3 | Offst, Tie, —, Rpt% | **Offst** adjusts trigger timing. **Tie** holds the current note or chord across the next trigger, without advancing the note lane. **Rpt%** sets the chance or condition for extra triggers. |

For the accumulator's **Trig** setting, **All** advances on notes and repeats; **Step** advances on note steps; **Repeat** advances within each repeat group and starts fresh with the next group. **Silent** advances the stored shift without changing the pitch you hear.

New step settings are saved with the pattern and support copy, paste, Undo and Redo.

### Other Domino controls

| Feature | Where to find it | How it behaves |
| --- | --- | --- |
| **Mono/Poly note entry** | Hold **Shift** and press the selected **sequencer button** until **Setup 3/3** appears. Turn **knob 1 (Voice)**. | **Mono** replaces the note in a step. **Poly** adds notes to make a chord of up to four voices. Hold a step and tap keyboard notes, or hold a chord and tap a step. Existing chords stay in place when you change this setting. |
| **Four voices over CV/Gate** | Press **Shift + LFO**. In the routing grid, choose your Domino sequencer, then **Pitch** for CV and **Gate** for gates. Use **knob 1** to select Voices **1–4**. | Each voice can use its own output pair. Set each CV and its matching Gate to the same sequencer and voice number. Official 6.0.8 sent the full chord over MIDI but only Voice 1 over CV/Gate. |
| **Note TIE and LEG** | Hold a note step on **Step 1/5**. Turn **knob 3 (Gate)** past normal gate lengths to **TIE**, then **LEG**. | **TIE** holds an unchanged chord and gives a changed chord a new attack. **LEG** keeps shared pitches held while other notes join or leave. Put the setting on the note leading into the next one. |
| **HARMON** | Hold **Shift** and turn **knob 3 (Scale)** left past Chromatic. With HARMON selected, **Shift + knob 4** chooses the source. | Domino follows a different sequencer in **Chord** or **Poly** mode. Keep that source active. If scale confirmation is enabled, hold Shift and press knob 3 to apply the choice. |

### Chord scales and voice allocation

| Feature | Where to find it | How it behaves |
| --- | --- | --- |
| **31 Chord scales** | In Chord mode, hold **Shift** and turn **knob 3 (Scale)**. The list now continues past Melodic. Hold Shift and press knob 3 if confirmation is enabled. | Chord mode now offers all **31 scales**, instead of 12. Default chords fit the chosen scale; some **Type** choices can still add notes outside it. **Shift + knob 4** sets the root. |
| **SORT** | Press **Shift + Back**, then open **Analog → CV & Gate voice allocation** and choose **SORT**. | In Poly and Chord, Voice 1 gets the lowest held pitch and the other voices follow in pitch order. Higher held notes return as lower ones are released, even with one output assigned. |

Choose SORT while stopped: entering or leaving it releases held notes on all four sequencers. It remembers up to **eight different pitches**. If you hold more, it keeps the eight lowest; release and play a dropped higher note again to bring it back. Other modes keep their normal LRU behavior.

**LRU, LOW and Unison** remain in the same allocation menu. Unison sends a single held note to all assigned voices, then spreads further notes across them.

## Fixes and playback changes

These fixes work through the usual controls; there is no separate switch to enable them.

- **Domino chord changes:** upper voices now change correctly during TIE, even when the lowest note stays the same.
- **Domino MIDI transpose:** pitch shifts keep their full octave and direction, including downward shifts.
- **MOD lane shifts:** moving a Domino MOD lane leaves the other note data alone.
- **Unison note release:** outputs return to notes that are still held and close when the last note is released. One sequencer's release leaves another's outputs alone.
- **Output reassignment:** moving a sounding gate to another sequencer closes the old note. CV and Gate can still be assigned separately.
- **Domino pattern loading:** switching from another mode avoids stray MIDI note-off messages.
- **Repeat playback:** repeats keep the correct pitch, velocity and gate length. Tempo changes made while stopped take effect when playback starts.
- **Gate selection:** slow knob turns reach TIE and LEG reliably, with Undo and Redo preserved.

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
