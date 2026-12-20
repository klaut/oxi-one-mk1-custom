# Live CV and Gate voice allocation spec

**Implemented in Custom22 for the OXI ONE MkI.** In Poly and Chord, **SORT**
keeps each held pitch on its own oscillator. When you change one note of a
chord, the other notes keep sounding without moving or retriggering. The
same rule applies to live notes and overlapping sequenced notes.

## Set up SORT

1. Stop playback. Press **Shift + Back**, open **Analog → CV & Gate voice
   allocation** and select **SORT**. Switching into or out of SORT releases
   held notes on all four sequencers.
2. Open the routing grid with **Shift + LFO**. Assign matching CV and Gate
   outputs to the same sequencer and voice. For the examples below, use
   Voices 1 through 4 with a separate output pair for each.

Voice numbers refer to this routing. Voice 1 can play through any pair
you assign to it. SORT chooses the voice automatically. Custom22 has no
manual page for assigning a particular note, root, third or fifth to a voice.

## What happens as you play

- **Start with one note.** It gets Voice 1. Once it sounds, the next note
  gets Voice 2, even if the new note is lower. To put the root on Voice 1,
  play it first and let it sound. SORT does not identify the harmonic root.
- **Start with a chord.** SORT orders the opening notes from low to high
  once. In an inversion, the lowest sounding pitch gets Voice 1. The group
  closes at the first CV/Gate update or the first release, whichever comes
  first. There is no added timer. A rolled chord can span that boundary.
- **Change a note.** Releasing a pitch frees only its voice. The next new
  pitch takes the **lowest-numbered free voice**. Releasing Voice 1 makes
  it available just like the others. The voices can now be out of pitch order.
- **Release everything.** All gates close. The next individual note starts
  on Voice 1. A pitch never reserves a voice across chords. No reset is needed.

## Two ways to change C, E and G

In both examples, C and G stay on Voices 1 and 3 throughout. A dash marks a
free voice.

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

Custom21 moved G to Voice 2 as soon as E ended. Custom22 keeps G on
Voice 3. This fixes the same change of oscillator when a sequenced note
ends while the surrounding notes continue.

## When every voice is busy

Once the opening notes are sounding, extra pitches wait while you hold
them. Releasing a sounding note gives its voice to the **lowest waiting
pitch**, regardless of arrival order. Releasing a waiting note removes it.
With just Voice 1, hold G, then add E and C. G keeps sounding. Release G
to hear C, release C to hear E, then release E for silence.

Each sequencer tracks up to eight distinct pitches, including waiting
notes. A ninth distinct pitch is ignored. Free a slot and play it again.
Repeating a pitch updates the same voice. If live and sequenced notes
share a pitch on the same sequencer, the first matching release frees it.
Distinct pitches on that sequencer share the same available voices.

## Routing and verification

The examples use consecutive voice numbers. If you leave a voice unrouted,
it can still receive a note. Moving an unused output to another sequencer
leaves the remaining voices able to release on key-up or Stop. Save the
project to retain the routing. Other sequencer modes use LRU when SORT
is selected.

See [the test results](TESTING.md#live-cv-and-gate-voice-allocation) for
the hardware and offline checks, [the implementation](patch/custom22_sort.S)
for the allocation rules and [the installation guide](README.md#install-it-on-your-mki)
for the MkI update.
