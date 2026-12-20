# Live CV and Gate voice allocation spec

**Implemented in Custom22 for the OXI ONE MkI.** In Poly and Chord, **SORT**
keeps each held pitch on its own cv port. When you change one note of a
chord, the other notes keep playing without moving or retriggering. 

## Set up SORT

1. Press **Shift + Back**, open **Analog → CV & Gate voice
   allocation** and select **SORT**. Switching into or out of SORT releases
   held notes on all four sequencers.
2. Open the cv routing grid with **Shift + LFO**. Assign matching CV and Gate
   outputs to the same sequencer and voice. For the examples below, use
   Voices 1 through 4 with a separate output pair for each.

## What happens as you play

- **Start with one note.** It gets Voice 1. The next note
  gets Voice 2, and so on.
- **Start with a chord.** SORT orders the opening notes from low to high
  once. In an inversion, the lowest pitch gets Voice 1.
- **Change a note.** Releasing a pitch frees its voice slot. The next new
  pitch takes the **lowest-numbered free voice slot**.
- **Release everything.** All voice slots are freed.

## How does it work - actual example

### Fill the gap before using Voice 4

| Action | Voice 1 | Voice 2 | Voice 3 | Voice 4 |
| --- | --- | --- | --- | --- |
| Play C, then E, then G | C | E | G | — |
| Release E | C | — | G | — |
| Play F | C | F | G | — |
| Add A | C | F | G | A |

### Play a higher note into the same gap

| Action | Voice 1 | Voice 2 | Voice 3 | Voice 4 |
| --- | --- | --- | --- | --- |
| Play C, E and G together | C | E | G | — |
| Release E | C | — | G | — |
| Play A above G | C | A | G | — |

## When every voice is busy

Once the all 4 notes are playing, extra pitches wait for their turn. Releasing a playing note gives its voice to the **lowest waiting
pitch**.

Each sequencer tracks up to eight distinct pitches, including waiting
notes. 
