# OXI ONE MkI Community Firmware

This custom firmware adds more Domino controls to your **OXI ONE MkI**. It brings over some MkII features, adds more Chord scales and fixes note handling.

It is based on official firmware **6.0.8**. This is a community project, not an official OXI update. **Use it on your MkI at your own risk.**

## Download

- [Download the custom firmware](OXI_ONE_MkI_6.0.8-custom.12.syx)
- [Download the file checksum](SHA256SUMS)

If GitHub opens a file page, click **Download raw file** to save the `.syx` file.

- [How to install it](#install-the-custom-firmware)
- [How to go back to official firmware](#go-back-to-official-firmware)
- [What to do if the OXI will not start](#if-the-oxi-will-not-start)

## Features brought over from MkII

The following features have been adapted to work with MkI's four knobs:

- **Mono/Poly note entry.** In Mono, a new note replaces the old note in a step. In Poly, you can build a chord with up to four notes. You can also hold a chord on the keyboard and add it to a step.
- **More step pages.** Note steps now have five pages. Trigger steps have three. These give you access to repeats, pitch changes and more.
- **Note and trigger repeats.** Repeat a note or chord, or use extra trigger hits to move through the note lane. Set up to 15 hits and shape their spacing. Note repeats also have a velocity curve.
- **Pitch accumulator.** Move the pitch up or down within a range. Choose how it wraps, bounces, resets or stops at the limit. There are seven modes, including random ones.
- **Motion controls.** Add random pitch changes, adjust timing or use CV glide.
- **Trigger Tie.** Hold the current chord through the next trigger step. The note lane stays on the same note during the hold.
- **HARMON for Domino.** Make Domino follow a source in Chord or Poly mode.

The chord-Tie fix below also follows MkII's behavior.

## Other additions

- **All 31 scales in Chord mode.** Chord now offers 31 scales instead of 12. Default chords fit the new scales. Some Type choices can still add notes outside the scale. The other modes already had all 31 scales.
- **Page numbers.** The note pages show **1/5 to 5/5**. The trigger pages show **1/3 to 3/3**.

The new settings are saved with your patterns. They also work with copy, paste, Undo and Redo. Read the backup note below before you save over an old project.

## Fixes to official 6.0.8

- **Domino chords over CV/Gate.** Official 6.0.8 sent the full chord over MIDI, but only the first note reached CV/Gate. This update lets you assign Voices 1–4 to separate outputs. CV/Gate tests for this update are still pending.
- **Chord changes during Tie.** Official 6.0.8 could keep the old upper notes when the first note stayed the same. The whole chord now updates when it changes. If the chord stays the same, it keeps playing without a new attack.
- **MIDI transpose.** Official 6.0.8 lost the octave when shifting a Domino pattern. An octave up or down could do nothing. A step down could jump higher instead. This update keeps the full shift, up or down.
- **Domino MOD lane shifts.** Shifting a MOD lane in official 6.0.8 could change other note data. This update shifts just the chosen MOD values and leaves the notes in place.

## How to use the new controls

### Mono/Poly

Hold **Shift** and press the chosen sequencer button until **Setup 3/3** appears.

Turn **knob 1** left for **Mono** or right for **Poly**. Press the knob to return to Poly.

This changes how you add notes. It does not erase chords already in the pattern. Each sequencer has its own setting. You can still play chords on the keyboard in either mode.

### Step pages

Hold a note or rhythm pad until its edit page opens. Keep the pad held. **Tap and release 16/◀** to move to the next page.

| Lane | Pages, in order |
| --- | --- |
| Notes | Step → Repeat → Motion → Accum → AccOpts |
| Triggers | Step → Repeat → Motion |

On the Repeat page, **Rept** sets the number of hits. **Durat** sets the span of the repeats. **C0** shapes note velocity, and **C1** shapes hit spacing and gate length.

**Rpt%** sets the chance of extra repeats. **Rng** sets the range of random pitch changes. Note **Offst** changes when a gate ends; it does not delay every note's start.

### HARMON

1. Set another sequencer to **Chord or Poly**.
2. On Domino, hold **Shift** and turn **knob 3** below Chromatic to **HARMON**.
3. Press knob 3 if your scale setting needs a press to confirm it.
4. Use **Shift + knob 4** to choose the source sequencer.

## Install the custom firmware

You need your MkI, a USB data cable and [OXI App](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0). These steps were checked with **OXI App 2.1.0 on a Mac**.

**Back up your projects first.** This update can load old Domino patterns. But official 6.0.8 cannot read Domino patterns saved with the new custom settings. Keep your old backups untouched. You will need them if you go back to official firmware.

1. **Save and back up.** Save your current project on the OXI. Connect it by USB. Use OXI App to back up the projects you want to keep. Check that the files are on your computer.
2. **Get both firmware files.** Download the custom file at the top of this page. Also save **`oxi_one_6_0_8.syx`** from the [official 6.0.8 release](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8). Keep that file in case you want to go back.
3. **Prepare the OXI.** Stop playback. Unplug CV/Gate and MIDI cables, but leave USB connected. Keep power on. If the app cannot find the OXI, close other apps that use its MIDI ports.
4. **Open the file update menu.** In OXI App, choose **OXI ONE**, then **Firmware**. Click **⋯ beside the installed version**. Choose **Update Firmware from File**.
5. **Choose the custom file.** Select **`OXI_ONE_MkI_6.0.8-custom.12.syx`**. Follow the app's prompts. Leave power and USB connected until the update and restart are done.
6. **Try the new controls.** Open a fresh Domino project. Check for **Voice: Mono/Poly** on Setup 3/3. Try the new step pages. Once the OXI starts and works as expected, reconnect your instruments.

To check the installed version, press **Shift + Back**. Use knob 1 to open **System → FW & HW Version**. The OXI should show **SW: 6.0.8-custom.12** and the date **Oct 04 2026**. **OXI App 2.1.0 shows only 6.0.8** in its Installed field. It drops the custom name, so use the OXI's own screen to check this build.

### Optional: check the download on a Mac

The checksum lets you check that the file is complete. Save it beside the firmware file. In Terminal, open that folder and run:

```sh
shasum -a 256 -c SHA256SUMS
```

The result should say **OK**.

## Go back to official firmware

Use the original **`oxi_one_6_0_8.syx`** from [OXI's official release page](https://gitlab.com/manuwind5/oxi-beta/-/releases/6.0.8).

1. **Keep your backups.** Save any new custom projects in a separate place. Keep the backups you made before the custom update.
2. **Connect by USB.** Stop playback and unplug CV/Gate and MIDI cables. Leave USB and power connected. Close other apps that use the OXI's MIDI ports if needed.
3. **Open the file update menu.** In OXI App, choose **OXI ONE**, then **Firmware**. Click **⋯ beside the installed version**, then **Update Firmware from File**.
4. **Choose the official file.** Select **`oxi_one_6_0_8.syx`**. Follow the prompts. Leave power and USB connected until the update and restart are done.
5. **Check the result.** The OXI should start as usual. Under **System → FW & HW Version**, it should show **SW: 6.0.8**, with no Custom label. The added Domino Voice option and extra step pages will be gone.
6. **Restore your old projects.** Use OXI App to restore the backups from before the custom update. Check the target slot before you replace a project. The official firmware cannot read the new custom Domino patterns.

You do not need a factory reset. The custom features will be gone, and Domino CV/Gate will be back to Voice 1.

### If the OXI will not start

Use this route if the OXI cannot start or the app cannot find it in normal mode.

1. Make sure no update is in progress. Turn the OXI off and connect it by USB.
2. **Hold Mute, then press Power.** Let go of Mute once **FW Update** mode appears. This is [OXI's manual update method](https://legacy.oxiinstruments.com/forum/d/1936-oxi-one-frozen-after-power-on).
3. Open or restart **OXI App 2.1.0**. Wait for the device to appear. This app version [supports firmware updates in manual update mode](https://github.com/OXI-Instruments/OXI-Desktop-APP/releases/tag/2.1.0).
4. Use **Update Firmware from File** to choose the official **`oxi_one_6_0_8.syx`**. Wait for the update and restart to finish. Then check startup and restore your old backups as described above.
5. If this fails, note the exact error and ask [OXI support](https://oxiinstruments.com/support) for help.

This is OXI's official recovery method. It has not  been tested with a failed custom update.
