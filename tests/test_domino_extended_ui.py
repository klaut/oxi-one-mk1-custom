"""Step submenus through the original complete UI dispatcher.

Most fixtures substitute scan/aging; ScannedDominoUIFixture executes both with
raw sample input and retained pad records. Electrical I/O, unrelated Shift
gestures, OLED output and undo capture remain explicit substitutes. This suite
checks editor reachability and RAM values; playback has separate tests.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_extended import build_candidate
from build_domino_patch import build
from test_domino_ui import DominoMenuFixture, EXTRA, STEPS, PADS, MENU
from test_domino_voice_mode import storage_machine, record
from test_domino_live_keyboard import LiveKeyboardFixture
from firmware_machine import FirmwareMachine

PAGE_16_EVENT = 0x20006E1E
GRID_EVENT = 0x1000144C
ENCODER_BUTTONS = 0x20006E2C


class ScannedDominoUIFixture(LiveKeyboardFixture):
    """Real eight-bank scan, pad allocation/aging and complete UI dispatcher.

    Supplies raw electrical samples and DMA completion. Encoder electrical
    sampling, unrelated Shift recognition and display/output boundaries remain
    substituted as documented by the parent fixtures.
    """
    def __init__(self, image, sequencer=0, *, real_page_leds=False):
        super().__init__(image, sequencer, real_scan=True)
        self.byte(0x2000706D, sequencer)
        self.word(0x20009470, 0x08068ED0)
        self.word(0x20006F54, GRID_EVENT)
        self.word(0x20006F5C, GRID_EVENT)
        for i in range(4): self.word(0x20006E54 + i * 4, ENCODER_BUTTONS + i * 4)
        self.write(GRID_EVENT, b"\xff" * 128)
        self.call(0x08055CBC)  # Actual boot initialization of pad/button records.
        self.call(0x08044148, self.seq, 0)
        self.write(STEPS, record((0,)) * 64)
        self.stub(0x08022F94, name="scan_io_transfer")
        self.stub(0x08048458)
        if not real_page_leds: self.stub(0x08060280)

    def frame(self, pads=(), panels=()):
        self.events.clear()
        self.entries.clear()
        for _ in range(8):
            bank = self.u8(0x20006E69)
            row = (bank - 1) % 8
            grid, panel = 0xFFFF, 255
            for col, pad_row in pads:
                if pad_row == row: grid &= ~(1 << col)
            for index in panels:
                if index // 4 == row: panel &= ~(1 << (index % 4))
            self.byte(0x20006F85, 0)  # Peripheral transfer has completed.
            self.write(0x200000F4, bytes((grid >> 8, grid & 255, 255, panel)))
            self.call(0x0805A8BC)

    def frames(self, count, pads=(), panels=()):
        for _ in range(count): self.frame(pads, panels)

    def active_slots(self):
        return list(self.read(PADS + 0xF0, self.u8(PADS + 0x100)))


class DominoExtendedUITests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.r7, _ = build(source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(source, include_format=True, include_ui=True)

    def fixture(self, sequence=0):
        m = DominoMenuFixture(self.image, sequence)
        # Exact assignments made by the stock boot code near 0x0801ca00.
        # This also allows the original panel callback table to execute.
        m.word(0x20009470, 0x08068ED0)
        m.word(0x20006F54, GRID_EVENT)
        m.byte(GRID_EVENT, 255)
        for i in range(4):
            m.word(0x20006E54 + i * 4, ENCODER_BUTTONS + i * 4)
        m.call(0x08044148, m.seq, 0)
        return m

    def test_page_button_reaches_and_wraps_pages_for_every_step_and_sequencer(self):
        cases = 0
        for sequence in range(4):
            m = self.fixture(sequence)
            for row in range(2, 8):
                count = 5 if row >= 6 else 3
                for col in range(16):
                    before = m.read(STEPS, 0x840)
                    for page in range(count + 1):
                        m.byte(PAGE_16_EVENT, 128 if page else 255)
                        m.byte(0x20006E68, 1 if page else 0)
                        m.input(row=row, col=col)
                        if page:
                            # Complete the physical tap: a held panel key
                            # suppresses the stock step-editor draw until release.
                            m.byte(PAGE_16_EVENT, 127)
                            m.byte(0x20006E68, 0)
                            m.input(row=row, col=col)
                            m.byte(PAGE_16_EVENT, 255)
                        self.assertEqual(m.u8(EXTRA + 0x20 + (row < 6)), page % count)
                        self.assertEqual(m.u8(PAGE_16_EVENT), 255)
                        step = col + ((7 if row >= 6 else 5) - row) * 16
                        self.assertIn(str(step + 1), m.title())
                        self.assertTrue(m.title().endswith(f" {page % count + 1}/{count}"), m.title())
                        if page % count == 1:
                            self.assertEqual(m.labels(), ["Rept", "Durat", "C0", "C1"])
                        if page % count == 2:
                            self.assertEqual(m.labels(), ["Offst", "CvGld", "Rng", "Rpt%"] if row >= 6
                                             else ["Offst", "Tie", "-", "Rpt%"])
                        if page % count == 3:
                            self.assertEqual(m.labels(), ["Accum", "Mode", "Upper", "Lower"])
                        if page % count == 4:
                            self.assertEqual(m.labels(), ["Trig", "AProb", "Untrig", "Global"])
                        cases += 1
                    self.assertEqual(m.read(STEPS, 0x840), before)
        self.coverage["page_gestures"] = {"gestures": cases, "sequencers": 4,
                                         "note_steps": 32, "trigger_steps": 64,
                                         "page_counters_follow_lane_and_wrap": True,
                                         "physical_control": "Hold a step and tap the 16 button",
                                         "panel_event_address": hex(PAGE_16_EVENT)}

    def test_numbered_buttons_match_stock_page_order_and_shift_arrows(self):
        observed = []
        for page, index in enumerate((2, 6, 10, 14)):
            for shifted in (False, True):
                m = self.fixture()
                event = 0x20006E1C + index
                callback = m.u32(0x08068ED4 + index * 8)
                m.byte(event, 128)
                for address in (0x08048458, 0x08060280): m.stub(address)
                m.stub(0x08049CF4, name="shift_sequence")
                m.call(callback, 0x20006E64, event, 0 if shifted else 255,
                       0x20006E54, stack=(0x2000A150,))
                if shifted:
                    self.assertEqual([e[2] for e in m.events if e[0] == "shift_sequence"], [page])
                else:
                    self.assertEqual(m.u8(m.seq + 0x10E) & 3, page)
            observed.append({"label": (page + 1) * 16, "panel_index": index,
                             "callback": hex(callback & ~1)})
        self.coverage["numbered_button_mapping"] = {
            "stock_handlers_executed": observed,
            "shift_directions": "16 left, 32 up, 48 down, 64 right, matching the MkI manual",
            "limits": "Stock callback execution; physical panel not operated"}

    def test_actual_scan_debounces_16_without_repeating_or_consuming_grid_presses(self):
        m = FirmwareMachine(self.image, peripheral_ram=True)
        seq, pads = 0x10001860, 0x100014CC
        m.word(0x2000A150, seq)
        m.byte(seq + 1, 6)
        m.word(seq + 4, STEPS)
        m.word(seq + 8, EXTRA)
        m.byte(0x200000F8, 6)
        m.byte(0x20006DE2, 255)
        m.write(0x20006E1C, b"\xff" * 33)
        m.write(0x1000144C, b"\xff" * 128)
        m.word(0x20006F54, GRID_EVENT)
        for i in range(4): m.word(0x20006E54 + i * 4, ENCODER_BUTTONS + i * 4)
        m.call(0x08044148, seq, 0)
        m.write(pads, bytes((0, 7, 0, 0)))
        m.half(pads + 4, 100)
        m.byte(pads + 0x100, 1)
        m.stub(0x08022F94, name="scan_io_transfer")
        entry = self.linked.symbols["domino_input_activity"]

        def scan(panel, grid_low=255):
            # Actual row-0 scanner: feed electrical samples rather than an
            # invented panel-event pointer. Only its peripheral transfer is stubbed.
            m.byte(0x20006F85, 0)
            m.byte(0x20006E69, 1)
            m.write(0x2000705C, bytes(16))  # Cleared at the beginning of a full scan frame.
            m.write(0x200000F4, bytes((255, grid_low, 255, panel)))
            m.call(0x080062BC)
            return m.call(entry)

        for sample in range(24):
            scan(251)  # Only physical panel bit 2 (16) is low.
            self.assertEqual(m.u8(EXTRA + 0x20), int(sample >= 6))
        self.assertEqual(m.u8(PAGE_16_EVENT), 0)
        for _ in range(8): scan(255)
        self.assertEqual(m.u8(PAGE_16_EVENT), 255)
        self.assertEqual(m.u8(0x20006E68), 0)
        for _ in range(8): scan(251)
        self.assertEqual(m.u8(EXTRA + 0x20), 2)
        for _ in range(8): scan(255)
        for _ in range(7): activity = scan(255, 239)  # Keyboard grid pad (4, 0).
        grid_event = m.u32(0x20006F54)
        self.assertEqual(activity, 3)
        self.assertEqual(m.read(0x20006F50, 2), bytes((4, 0)))
        self.assertEqual(m.u8(grid_event), 128)
        self.assertEqual(m.u8(EXTRA + 0x20), 2)
        self.coverage["scanner_navigation"] = {
            "actual_scanner": "0x080062bc", "samples": 55,
            "held_16_advances_once": True, "release_rearms_next_press": True,
            "keyboard_grid_event_preserved": True,
            "limits": "Raw scan samples supplied; peripheral transfer stubbed; no physical timing claim"}

    def test_full_scan_aging_and_ring_reuse_advance_and_redraw_each_lane_page(self):
        m = ScannedDominoUIFixture(self.image)
        m.frames(10)
        pages, slots = [0, 0], set()
        titles = (("Note Step", "Repeat", "Motion", "Accum", "AccOpts"),
                  ("Trig Step", "Repeat", "Motion"))
        for attempt in range(30):
            row, col = (7, 5, 6, 4, 3, 2)[attempt % 6], attempt * 7 % 16
            lane = int(row < 6)
            pads = ((col, row),)
            m.frames(100, pads)
            self.assertEqual(len(m.active_slots()), 1)
            slots.update(m.active_slots())
            self.assertIn(titles[lane][pages[lane]], m.title(), (attempt, "initial hold"))
            self.assertTrue(m.title().endswith(f" {pages[lane] + 1}/{len(titles[lane])}"), m.title())
            pages[lane] = (pages[lane] + 1) % len(titles[lane])
            m.frames(24, pads, (2,))
            self.assertEqual(list(m.read(EXTRA + 0x20, 2)), pages)
            m.frames(12, pads)
            self.assertEqual(list(m.read(EXTRA + 0x20, 2)), pages)
            self.assertIn(titles[lane][pages[lane]], m.title(), (attempt, "16 released"))
            self.assertTrue(m.title().endswith(f" {pages[lane] + 1}/{len(titles[lane])}"), m.title())
            self.assertEqual(m.u8(PAGE_16_EVENT), 255)
            m.frames(12)
            self.assertEqual(m.active_slots(), [])
        self.assertEqual(slots, set(range(15)))
        self.coverage["full_scanned_navigation"] = {
            "complete_gestures": 30, "event_slots": sorted(slots), "lane_rows": 6,
            "retains_pad_records_between_frames": True, "redraw_after_16_release": True,
            "real_routines": ["0x080062bc", "0x080060f4", "0x0805a8bc"],
            "limits": "Supplied electrical samples and DMA completion; external I/O substituted"}

    def test_historical_r9_reproduces_stale_display_and_missed_rotating_pad_record(self):
        image = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r9.bin").read_bytes()
        m = ScannedDominoUIFixture(image)
        pads = ((0, 7),)
        m.frames(100, pads)
        self.assertEqual(m.active_slots(), [0])
        self.assertIn("Note Step", m.title())
        m.frames(24, pads, (2,))
        m.frames(12, pads)
        self.assertEqual(m.u8(EXTRA + 0x20), 1)
        self.assertIn("Note Step", m.title())  # Changed internally, not redrawn.
        m.frames(12)
        m.frames(100, pads)
        self.assertEqual(m.active_slots(), [1])
        self.assertIn("Repeat", m.title())
        m.frames(24, pads, (2,))
        m.frames(12, pads)
        self.assertEqual(m.u8(EXTRA + 0x20), 1)  # Missed the active record in slot 1.
        self.assertIn("Repeat", m.title())
        self.coverage["historical_r9_input_failures"] = {
            "page_changes_without_redraw": True, "nonzero_active_slot_ignored": True,
            "image": "oxi_one_6_0_8_domino_cv_r9.bin"}

    def test_trigger_editors_open_and_navigate_on_active_and_empty_steps_with_real_scans(self):
        cases = 0
        for row in range(2, 6):
            for active in (False, True):
                m = ScannedDominoUIFixture(self.image)
                col = 9
                step = col + (5 - row) * 16
                m.byte(STEPS + step * 17, 3 if active else 0)
                pads = ((col, row),)
                m.frames(100, pads)
                self.assertIn(f"Trig Step {step + 1}", m.title())
                self.assertEqual(m.labels(), ["-", "-", "-", "Prob"])
                m.frames(12, pads, (2,))
                m.frames(12, pads)
                self.assertIn(f"Trig {step + 1} Repeat", m.title())
                self.assertEqual(m.labels(), ["Rept", "Durat", "C0", "C1"])
                cases += 1
        self.coverage["real_scanned_trigger_editors"] = {
            "cases": cases, "rows": [2, 3, 4, 5], "active_and_empty_steps": True,
            "limits": "Real scan/aging/dispatch instructions; physical panel and OLED unverified"}

    def test_grid_events_and_modified_page_shortcuts_do_not_advance_editor(self):
        entry = self.linked.symbols["domino_input_activity"]
        cases = 0
        for row in (5, 7):
            for action in ("grid", "shift", "copy", "paste", "init", "end"):
                m = self.fixture()
                m.write(0x100014CC, bytes((0, row, 0, 0)))
                m.half(0x100014D0, 100)
                m.byte(0x100015CC, 1)
                if action == "grid":
                    m.byte(GRID_EVENT, 128)
                    expected = 3
                else:
                    m.byte(PAGE_16_EVENT, 128)
                    m.byte(0x20006E68, 1)
                    expected = 0
                    if action == "shift": m.byte(0x20006DE2, 0)
                    else:
                        m.byte(0x20006E68, 2)
                        m.byte(0x20006E1C + {"copy": 19, "paste": 23, "init": 3, "end": 7}[action], 0)
                self.assertEqual(m.call(entry), expected)
                self.assertEqual(m.read(EXTRA + 0x20, 2), bytes(2))
                self.assertEqual(m.u8(GRID_EVENT if action == "grid" else PAGE_16_EVENT), 128)
                cases += 1
        self.coverage["navigation_does_not_capture_other_inputs"] = {"cases": cases,
            "grid_and_modified_shortcuts_preserved": True}

    def test_keyboard_entry_with_open_submenu_preserves_page_and_mono_poly_behavior(self):
        cases = 0
        for sequence in range(4):
            for mono in (0, 1):
                for step in (0, 31):
                    for page in range(5):
                        m = LiveKeyboardFixture(self.image, sequence)
                        m.word(0x20009470, 0x08068ED0)
                        m.word(0x20006F54, GRID_EVENT + 4)
                        m.write(0x20006F50, bytes((4, 0)))
                        m.write(GRID_EVENT, b"\xff" * 128)
                        for i in range(4):
                            m.word(0x20006E54 + i * 4, ENCODER_BUTTONS + i * 4)
                        m.call(0x08044148, m.seq, 0)
                        m.byte(EXTRA + 1, mono)
                        m.byte(EXTRA + 0x20, page)
                        initial = record((0,)) * 64
                        m.write(STEPS, initial)
                        col, row = step % 16, 7 - step // 16
                        # The held step has already opened its editor. A real
                        # grid press must not be mistaken for page navigation.
                        m.byte(GRID_EVENT + 4, 128)
                        m.scan([(col, row, 100, False), (4, 0, 1, False)])
                        self.assertEqual(m.u8(EXTRA + 0x20), page)
                        m.byte(GRID_EVENT + 4, 127)
                        m.scan([(col, row, 120, False), (4, 0, 20, True)])
                        self.assertEqual(m.u8(EXTRA + 0x20), page)
                        target = STEPS + step * 17
                        self.assertEqual(m.read(target, 17), record((4,) if mono else (0, 4)))
                        self.assertEqual(m.read(STEPS, step * 17), initial[:step * 17])
                        self.assertEqual(m.read(target + 17, (63 - step) * 17), initial[(step + 1) * 17:])
                        cases += 1
        self.coverage["keyboard_entry_with_open_submenu"] = {
            "cases": cases, "sequencers": 4, "pages": 5,
            "mono_replaces_and_poly_adds": True, "page_unchanged": True,
            "limits": "Full post-scan dispatcher; scan timing and external output substituted"}

    def test_original_page_zero_editing_matches_r7(self):
        cases = 0
        for sequence in range(4):
            for row in (5, 7):
                for encoder in range(4):
                    for delta in (-1, 1):
                        results = []
                        for image in (self.r7, self.image):
                            m = DominoMenuFixture(image, sequence)
                            m.call(0x08044148, m.seq, 0)
                            m.write(STEPS, record((0, 4, 7)) * 64)
                            m.input(row=row, encoder=encoder, delta=delta)
                            title = m.title()
                            if image == self.image:
                                self.assertTrue(title.endswith(" 1/5" if row == 7 else " 1/3"), title)
                                title = title[:-4]
                            results.append((m.read(STEPS, 0x440), m.read(m.seq, 0x638),
                                            m.labels(), m.values(), title))
                        self.assertEqual(results[0], results[1], (sequence, row, encoder, delta))
                        cases += 1
        self.coverage["original_editor"] = {"r7_comparisons": cases}

    def test_compact_base_editors_preserve_boundary_values_and_encoder_resets(self):
        cases = 0
        for count in (1, 2, 4):
            for field in range(4):
                for delta in (-127, -5, -1, 0, 1, 5, 127):
                    for reset in (False, True):
                        for lane in (0, 1):
                            results = []
                            for image in (self.r7, self.image):
                                m = DominoMenuFixture(image)
                                m.word(0x20009470, 0x08068ED0)
                                m.word(0x20006F54, GRID_EVENT)
                                m.byte(GRID_EVENT, 255)
                                for button in range(4):
                                    m.word(0x20006E54 + button * 4, ENCODER_BUTTONS + button * 4)
                                m.call(0x08044148, m.seq, 0)
                                m.byte(m.seq + 0x273, 1)
                                m.byte(m.seq + 0x272, 60)
                                m.write(STEPS, record((0, 4, 7, 12)[:count]))
                                m.byte(STEPS + 6, (1, 75, 127, 129, 255)[cases % 5])
                                m.byte(STEPS + 7, (2, 99, 100, 101)[cases % 4])
                                m.byte(STEPS + 8 + lane, (-100, -1, 0, 74, 75, 76, 77, 78)[cases % 8])
                                if reset: m.byte(ENCODER_BUTTONS + field * 4, 128)
                                m.input(row=7 if lane else 5, encoder=field, delta=delta)
                                calls = [(event[0], event[1] if event[0] == "undo_snapshot" else None)
                                         for event in m.events]
                                title = m.title()
                                if image == self.image:
                                    self.assertTrue(title.endswith(" 1/5" if lane else " 1/3"), title)
                                    title = title[:-4]
                                results.append((m.read(STEPS, 0x440), m.read(m.seq, 0x638),
                                                m.labels(), m.values(), title, calls))
                            self.assertEqual(results[0], results[1], (count, field, delta, reset, lane))
                            cases += 1
        self.coverage["base_editor_boundaries"] = {"r7_comparisons": cases, "encoder_buttons": True,
            "includes_velocity_mute_bit": True, "includes_tie_leg_hold_probability": True}

    def test_page_counter_titles_fit_native_buffer_at_lane_and_symbol_boundaries(self):
        cases = longest = 0
        for sequence in range(4):
            for note, count, last in ((True, 5, 31), (False, 3, 63)):
                for step in (0, last):
                    for page in (*range(count), count, 255):
                        for held in (False, True):
                            for muted in (False, True) if note else (False,):
                                m = self.fixture(sequence)
                                m.write(STEPS, record((0, 4, 7)) * 64)
                                m.byte(STEPS + step * 17 + (9 if note else 8), 78 if held else 0)
                                m.byte(STEPS + step * 17 + 6, 75 | (128 if muted else 0))
                                m.byte(EXTRA + 0x20 + (not note), page)
                                title_address = m.u32(MENU)
                                m.write(title_address, b"\xa5" * 24)
                                guard = m.read(title_address + 24, 8)
                                before = m.read(STEPS, 0x840)
                                m.input(row=(7 if note else 5) - step // 16, col=step % 16)
                                actual_page = page if page < count else 0
                                raw = m.read(title_address, 24)
                                self.assertIn(b"\0", raw)
                                title = raw.split(b"\0", 1)[0]
                                longest = max(longest, len(title))
                                self.assertTrue(title.endswith(f" {actual_page + 1}/{count}".encode()), title)
                                self.assertIn(f"{step + 1} ".encode(), title)
                                self.assertEqual(m.u8(EXTRA + 0x20 + (not note)), actual_page)
                                self.assertEqual(m.read(title_address + 24, 8), guard)
                                self.assertEqual(m.read(STEPS, 0x840), before)
                                if actual_page == 0:
                                    original = DominoMenuFixture(self.r7, sequence)
                                    original.call(0x08044148, original.seq, 0)
                                    original.write(STEPS, before[:0x440])
                                    original.input(row=(7 if note else 5) - step // 16, col=step % 16)
                                    old_title = original.read(original.u32(MENU), 24).split(b"\0", 1)[0]
                                    self.assertEqual(title[:-4], old_title)
                                else:
                                    label = ("Repeat", "Motion", "Accum", "AccOpts")[actual_page - 1]
                                    self.assertEqual(title, f"{'Note' if note else 'Trig'} {step + 1} {label} {actual_page + 1}/{count}".encode())
                                cases += 1
        self.coverage["page_counter_titles"] = {
            "cases": cases, "sequencers": 4, "title_buffer_bytes": 24,
            "longest_title_bytes": longest, "note_total": 5, "trigger_total": 3,
            "first_and_last_steps": True, "mute_and_hold_glyphs_preserved": True,
            "invalid_page_resets_to_one": True, "following_memory_unchanged": True,
            "limits": "Native title formatting instructions and RAM buffer; physical OLED unverified"}

    def test_repeat_duration_contour_and_motion_are_independent_for_each_lane(self):
        for note in (False, True):
            m = self.fixture()
            row, col = (7, 5) if note else (3, 5)
            step = col + ((7 if note else 5) - row) * 16
            original = STEPS + step * 17
            extended = STEPS + 0x440 + step * 16
            m.write(original + 13, b"\x12\x34\x56\x78")
            m.byte(EXTRA + 0x20 + (not note), 1)
            for encoder, delta in enumerate((3, 2, -2, 3)):
                m.input(row=row, col=col, encoder=encoder, delta=delta)
            self.assertEqual(m.values(), ["4", "3", "-20", "12"])
            self.assertEqual(m.u8(extended + (not note)), 0x24)
            self.assertEqual(m.u8(extended + 2 + (not note)), 0x3E)
            self.assertEqual(m.u8(extended + note), 1)
            m.byte(EXTRA + 0x20 + (not note), 2)
            for encoder, delta in enumerate((-4, 25, -3, 2)):
                m.input(row=row, col=col, encoder=encoder, delta=delta)
            self.assertEqual(m.values(), ["-4", "25", "-3", "50%"] if note
                             else ["-4", "On", "-", "50%"])
            self.assertEqual(m.u8(extended + 4 + (not note)), 0xD2 if note else 2)
            self.assertEqual(m.u8(extended + 15 if note else original + 11), 252)
            self.assertEqual(m.u8(original + 12), 25 if note else 0)
            self.assertEqual(sum(event[0] == "undo_snapshot" for event in m.events), 1)
            if not note:
                self.assertEqual(m.u8(original) & 4, 4)
                m.byte(ENCODER_BUTTONS + 4, 128)
                m.input(row=row, col=col)
                self.assertEqual(m.u8(original) & 4, 0)
                self.assertEqual(m.values()[1], "Off")
                m.byte(ENCODER_BUTTONS + 4, 255)
            self.assertEqual(m.read(original + 13, 4), b"\x12\x34\x56\x78")
        self.coverage["field_separation"] = {"lanes": 2, "existing_modulation_bytes_preserved": True}

    def test_accumulator_bounds_modes_global_selection_and_encoder_defaults(self):
        m = self.fixture()
        m.byte(EXTRA + 0x20, 3)
        for encoder, delta in enumerate((127, 127, 127, -128)):
            m.input(row=7, encoder=encoder, delta=delta)
        self.assertEqual(m.values(), ["24", "Clamp", "28", "-28"])
        self.assertEqual(m.read(STEPS + 0x440 + 6, 9), bytes((24, 0, 6, 28, 228, 0, 0, 128, 0)))
        m.byte(EXTRA + 0x20, 4)
        for encoder, delta in enumerate((127, 127, 127, 127)):
            m.input(row=7, encoder=encoder, delta=delta)
        self.assertEqual(m.values(), ["Silent", "!FLOW", "On", "On"])
        m.byte(EXTRA + 0x20, 3)
        m.input(row=7, encoder=2, delta=1)
        m.input(row=7, encoder=3, delta=-1)
        self.assertEqual(m.values()[2:], ["8", "-1"])
        self.assertEqual(m.read(STEPS + 0x440 + 9, 2), bytes((28, 228)))
        self.assertEqual(m.read(EXTRA + 0x10, 5), bytes((1, 8, 255, 128, 0)))
        for encoder in range(4):
            m.byte(ENCODER_BUTTONS + encoder * 4, 128)
            m.input(row=7)
            m.byte(ENCODER_BUTTONS + encoder * 4, 255)
        self.assertEqual(m.values(), ["0", "Wrap", "7", "0"])
        self.coverage["accumulator_controls"] = {"clamps_and_defaults": True,
                                                  "global_and_local_limits_independent": True}

    def test_page_event_is_not_consumed_without_an_eligible_held_domino_step(self):
        entry = self.linked.symbols["domino_input_activity"]
        cases = 0
        for mode, page, row, held, released in (
            (6, 0, 7, 71, False), (6, 0, 7, 100, True), (6, 0, 0, 100, False),
            (6, 0x15, 7, 100, False), (0, 0, 7, 100, False), (5, 0, 7, 100, False),
        ):
            m = self.fixture()
            m.byte(m.seq + 1, mode)
            m.byte(0x200092C4, page)
            m.write(0x100014CC, bytes((0, row, 127 if released else 0, 0)))
            m.half(0x100014D0, held)
            m.byte(0x100015CC, 1)
            m.byte(PAGE_16_EVENT, 128)
            m.byte(0x20006E68, 1)
            self.assertEqual(m.call(entry), 0)
            self.assertEqual(m.u8(PAGE_16_EVENT), 128)
            self.assertEqual(m.read(EXTRA + 0x20, 2), bytes(2))
            cases += 1
        self.coverage["page_scope"] = {"unchanged_non_step_cases": cases,
                                       "limits": "Activity routine; unrelated panel handlers not executed"}

    def test_compact_initializer_preserves_all_old_fields(self):
        for sequence in range(4):
            for policy in (0, 1, 2):
                observations = []
                for image in (self.r7, self.image):
                    m, s, p, e = storage_machine(image, sequence)
                    m.write(p, b"\x5a" * 0x1F00)
                    m.write(e, b"\x5a" * 0x4B0)
                    m.call(0x08044148, s, policy)
                    observations.append((m.read(s, 0x638), m.read(p, 0x440), m.read(e, 9), m.u8(0x20009340)))
                self.assertEqual(observations[0], observations[1])
        self.coverage["initializer_equivalence"] = {"cases": 12}


if __name__ == "__main__":
    unittest.main()
