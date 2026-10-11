"""Audit the complete-chord LEG repair and all retained Domino checks."""
from audit_domino_parity2 import main, ROOT
from build_domino_parity8 import build_legato, OUTPUT, LABEL
from test_domino_legato import (DominoLegatoTests, DominoLegatoReferenceTests,
                               DominoLegatoRegressionTests)


if __name__ == "__main__":
    main(builder=build_legato, candidate_output=OUTPUT, label=LABEL, revision=8,
         report_date="2026-10-10", repair_class=DominoLegatoTests,
         playback_class=DominoLegatoReferenceTests,
         regression_class=DominoLegatoRegressionTests,
         comparison_overrides={
             "test_tie_leg_changes_and_accumulated_tie_follow_reference":
                 "All 12 ordinary/TIE comparisons retained. The six legacy LEG cases are replaced by explicit complete-chord, shared-note, MIDI ordering, CV continuity, finite fallback and Stop contracts.",
             "test_mkii_confirms_tie_replacement_and_shared_leg_limitation":
                 "All four TIE comparisons retained. The shared MkI/MkII same-root LEG defect is intentionally repaired and checked independently.",
             "test_full_clock_trigger_repeat_contours_probability_tie_and_note_interaction":
                 "Reference trigger/note advancement retained; corrected releases use independent attack/ownership contracts. Explicit timer transfer and native tempo-edit playback remain checked.",
             "test_unaffected_complete_clock_cases_match_unmodified_reference":
                 "All 49 configurations retain every CV pitch/gate/glide attack, trigger deadline and note-lane advancement. Fresh LEG MIDI attacks transfer shared pitch occurrences, checked explicitly at each transition; ordinary/TIE MIDI comparisons and complete ownership/Stop checks remain.",
             "test_trigger_c0_has_explicit_crescendo_and_decrescendo_examples":
                 "Explicit signed-velocity, pitch and attack-time contracts, with balanced releases."},
         extra_sources=[ROOT / name for name in (
             "tools/audit_domino_parity8.py", "tools/build_domino_parity8.py",
             "tools/build_domino_parity7.py", "tools/build_domino_parity6.py",
             "tools/build_domino_parity5.py", "tools/domino_legato_space.py",
             "tools/domino_start_tempo_reference.py", "tools/domino_start_clock_reference.py",
             "tools/domino_start_clock_playback.py", "tools/domino_start_clock_ui.py",
             "tools/probe_domino_start_clock.py", "tools/probe_domino_start_tempo_burst.py",
             "tools/probe_domino_first_play.py", "tools/probe_domino_ui_retention.py",
             "tools/probe_playback_transitions.py", "tools/firmware_machine.py",
             "tools/investigate_domino_batch_b.py", "tools/probe_domino_selection_timing_batch.py",
             "tools/analyze_domino_selection_timing_capture_v2.py",
             "patch/domino_legato.c", "patch/domino_firmware_calls.h",
             "tests/test_domino_legato.py", "tests/test_domino_ui.py",
             "tests/test_domino_ties.py",
             "tests/test_domino_extended_ui.py", "tests/test_domino_live_keyboard.py",
             "tests/test_domino_start_update.py", "tests/test_domino_start_clock.py",
             "tests/test_domino_start_tempo.py", "tests/test_domino_trigger_gate.py",
             "tests/test_domino_trigger_contour.py")])
