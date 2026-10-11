"""Domino live keyboard regression and r4's separate live CV allocation.

Runs real post-scan pad dispatch, held-note insertion/removal, live note on/off,
CV allocation and gate routing. MIDI/GPIO and OLED/LED boundaries are observed
or stubbed. No device is opened; physical scans, timing and voltage are untested.
The stock comparison injects identical four-voice assignments into RAM because
stock MkI's Domino selector itself only exposes Voice 1.
"""
from itertools import permutations
from pathlib import Path
import hashlib
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import build, BASE, CAVE, END
from oxi_syx import Firmware
from test_domino_ui import DominoMenuFixture, PADS, ENCODERS, STEPS, STEP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

MAP = 0x20010000


class LiveKeyboardFixture(DominoMenuFixture):
    def __init__(self, image, sequencer=0, *, voices=(0, 1, 2, 3), allocation=0, real_scan=False):
        super().__init__(image, sequencer, real_scan=real_scan)
        self.write(STEPS, STEP * 64)
        self.write(self.seq + 12, b"\xff" * 8)
        self.byte(self.seq + 0x272, 60)
        self.byte(self.seq + 0x273, 1)
        self.byte(self.seq + 0x574, 15)  # Immediate keyboard monitoring, arp off.
        self.byte(self.seq + 0x56C, 50)
        self.byte(self.seq + 0x2E4, 1)
        self.byte(self.seq + 0x2E6, 2)
        self.byte(0x20000018 + 0x37, 50)
        self.byte(0x20000030, allocation)
        self.call(0x08028998, self.seq + 0x4F0)  # Real held-note initializer.
        self.gates = [0] * 8
        self.held = []
        self.word(0x20006C78, MAP)
        self.write(MAP, b"\xff" * 96)
        for port, voice in enumerate(voices):
            for offset, value in ((0, sequencer), (8, 0), (16, voice), (24, 0),
                                  (32, 0), (40, 0), (48, sequencer), (56, 0),
                                  (64, voice), (72, 0)):
                self.byte(MAP + offset + port, value)
            self.byte(0x10000000 + port * 0x6C + 0x30, 50)
        for allocator in (0x2000983C, 0x20009884):
            self.write(allocator + sequencer * 18,
                       bytes(8) + bytes(range(7, -1, -1)) + bytes((0, 0)))
        self.call(0x08019E2C)  # Derive CV/gate allocator capacity from assignments.
        for address in (0x08043904, 0x08029200, 0x080159B0):
            self.stub(address)  # LED refresh and independent CV modulation.
        self.stub(0x0802907C, name="midi_on")
        self.stub(0x08028FF8, name="midi_off")
        self.stub(0x08016A44, self._gate, name="gate")
        self.stub(0x080169B8, lambda m, args: m.byte(args[0] + 0x16, 0),
                  name="envelope_release")
        for address in (0x08019528, 0x08018FB8):
            self.hooks.append(self.uc.hook_add(UC_HOOK_CODE, self._cv,
                                               begin=address, end=address))

    @staticmethod
    def _gate(machine, args):
        machine.gates[args[1]] = args[0]

    def _cv(self, uc, address, size, user):
        args = tuple(uc.reg_read(reg) for reg in
                     (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if address == 0x08019528:
            self.events.append(("cv_on", *args, self.u32(uc.reg_read(UC_ARM_REG_SP) + 4)))
        else:
            self.events.append(("cv_off", *args))

    def scan(self, pads):
        """Inject (column,row,age,released) events and the real sorted-index map."""
        self.events.clear()
        self.write(PADS, bytes(0x101))
        self.write(ENCODERS, bytes(4))
        self.byte(0x200092C4, 0)
        self.byte(0x2000991D, 0)
        for i, (col, row, age, released) in enumerate(pads):
            self.write(PADS + i * 16, bytes((col, row, 127 if released else 0, 0)))
            self.half(PADS + i * 16 + 4, age)
            self.byte(PADS + 0xF0 + i, i)
        self.byte(PADS + 0x100, len(pads))
        self.call(0x0805A8BC)

    def press(self, notes):
        notes = list(notes)
        pads = [(n % 12, (n - 60) // 12, 5, False) for n in self.held]
        pads += [(n % 12, (n - 60) // 12, 1, False) for n in notes]
        self.scan(pads)
        self.held += notes

    def release(self, notes):
        notes = set(notes)
        self.scan([(n % 12, (n - 60) // 12, 20, n in notes) for n in self.held])
        self.held = [n for n in self.held if n not in notes]

    def pitches(self):
        return [struct.unpack("<h", self.read(0x10000000 + i * 0x6C + 0x18, 2))[0]
                for i in range(8)]

    def midi(self, kind):
        return [event[2] for event in self.events if event[0] == kind]

    def step(self, notes):
        # Real pitch normalization and playback, with the same independent
        # modulation/probability/clock boundaries as the existing patch tests.
        for address in (0x080433EC, 0x08037500, 0x0803F744, 0x0803F700):
            self.stub(address)
        self.stub(0x08036B98, 1)
        self.stub(0x08036708, 1000)
        record = bytes((2,)) + bytes(n - 60 for n in notes) + b"\xff" * (4 - len(notes))
        record += bytes((len(notes), 100, 50, 0, 100)) + bytes(7)
        self.write(STEPS, record + bytes(17))
        for offset, value in ((0x107, 0), (0xE6, 1), (0xF6, 15), (0x258, 1)):
            self.byte(self.seq + offset, value)
        self.call(0x0803B5E0, 100, self.seq)


class DominoLiveKeyboardTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.stock = Firmware.parse(cls.source, "mki").image
        cls.r3_syx, cls.r3, _ = build(cls.source, revision="r3")
        cls.syx, cls.image, cls.manifest = build(cls.source, revision="r4")
        cls.coverage["revision"] = cls.manifest
        cls.coverage["scope"] = {
            "executed": ["post-scan pad dispatcher and gesture helpers", "held-note initializer/list",
                         "live note on/off", "allocator capacity and note allocation",
                         "CV pitch and gate routing", "held-note cleanup and Stop"],
            "stubs": ["hardware pad scan/aging", "unpressed panel Shift gestures",
                      "OLED/LED presentation", "independent CV modulation", "undo snapshot",
                      "MIDI/GPIO output and envelope release"],
            "limits": "No physical pad timing, transport ingress, DAC voltage or complete scheduler",
            "stock_comparison": "Identical four-voice RAM assignments, unavailable through stock Domino's selector",
        }

    def test_reproduce_r3_keyboard_collision_and_early_release(self):
        observations = {}
        for label, image in (("stock", self.stock), ("r3", self.r3), ("r4", self.image)):
            m = LiveKeyboardFixture(image)
            m.press((60, 64, 67))
            self.assertEqual(m.midi("midi_on"), [60, 64, 67])
            self.assertEqual(m.u8(m.seq + 0x4F0), 3)
            self.assertEqual(m.pitches()[:3], [67, 0, 0] if label == "r3" else [60, 64, 67])
            self.assertEqual(m.gates[:4], [1, 0, 0, 0] if label == "r3" else [1, 1, 1, 0])
            observations[label] = {"chord_pitches": m.pitches()[:4], "chord_gates": m.gates[:4]}
            m.release((60,))
            self.assertEqual(m.midi("midi_off"), [60])
            self.assertEqual(m.gates[:4], [0, 0, 0, 0] if label == "r3" else [0, 1, 1, 0])
            observations[label]["gates_after_releasing_C"] = m.gates[:4]
            m.release((64, 67))
            self.assertEqual(m.gates, [0] * 8)
            self.assertEqual(m.u8(m.seq + 0x4F0), 0)
        self.coverage["regression_reproduction"] = observations

    def test_one_to_four_keys_arrival_and_every_release_order(self):
        cases = 0
        for sequence in range(4):
            for count in range(1, 5):
                notes = (60, 64, 67, 72)[:count]
                for staggered in (False, True):
                    for order in permutations(notes):
                        m = LiveKeyboardFixture(self.image, sequence)
                        before = m.read(STEPS, 64 * 17)
                        if staggered:
                            for note in notes:
                                m.press((note,))
                        else:
                            m.press(notes)
                        self.assertEqual(m.pitches()[:count], list(notes))
                        self.assertEqual(m.gates[:4], [1] * count + [0] * (4 - count))
                        held = set(notes)
                        for note in order:
                            m.release((note,))
                            held.remove(note)
                            self.assertEqual(m.gates[:4], [int(n in held) for n in notes] + [0] * (4 - count))
                            self.assertEqual(m.midi("midi_off"), [note])
                        self.assertEqual(m.read(STEPS, 64 * 17), before)
                        self.assertEqual(m.u8(m.seq + 0x4F0), 0)
                        cases += 1
        self.coverage["key_chords_and_releases"] = {"cases": cases, "sequencers": 4,
            "notes": [60, 64, 67, 72], "voices": [1, 2, 3, 4],
            "arrivals": ["same scan", "successive scans"], "release_orders": "all permutations",
            "stored_pattern": "unchanged by live playing"}

    def test_stop_and_all_live_cleanup_paths_release_the_whole_chord(self):
        cases = 0
        for sequence in range(4):
            for routine, args in ((0x08047BC8, (1,)), (0x08029910, ()),
                                  (0x080296E8, (1,)), (0x08029798, (1,))):
                m = LiveKeyboardFixture(self.image, sequence)
                m.press((60, 64, 67, 72))
                if routine == 0x08029798:
                    # This cleanup is called after the deferred key-release
                    # state clears each note's held bit.
                    for i in range(1, 9):
                        address = m.seq + 0x4FC + i * 12
                        m.byte(address, m.u8(address) & ~1)
                m.events.clear()
                m.call(routine, m.seq, *args)
                self.assertEqual(m.gates, [0] * 8)
                self.assertEqual(m.u8(m.seq + 0x4F0), 0)
                self.assertEqual(sorted(m.midi("midi_off")), [60, 64, 67, 72])
                for allocator in (0x2000983C, 0x20009884):
                    self.assertEqual(m.u8(allocator + sequence * 18 + 17), 0)
                cases += 1
        self.coverage["stop_and_cleanup"] = {"cases": cases, "held_notes_and_allocators_empty": True,
            "limits": "Real cleanup routines with supplied deferred-release flags; no full scheduler"}

    def test_latch_toggle_and_replacement_release_allocated_voices(self):
        cases = 0
        for sequence in range(4):
            for hold_previous in (0, 1):
                m = LiveKeyboardFixture(self.image, sequence)
                m.byte(m.seq + 0x56E, 1)
                m.byte(0x20000018 + 0x27, hold_previous)
                m.press((60, 64, 67))
                m.release((60, 64, 67))
                self.assertEqual(m.gates[:4], [1, 1, 1, 0])
                self.assertEqual(m.u8(m.seq + 0x4F0), 3)
                if hold_previous:
                    m.press((64,))
                    self.assertEqual(m.gates[:4], [1, 0, 1, 0])
                    self.assertEqual(m.u8(m.seq + 0x4F0), 2)
                    self.assertEqual(m.midi("midi_off"), [64])
                else:
                    m.press((62, 65, 69))
                    self.assertEqual(m.gates[:4], [1, 1, 1, 0])
                    self.assertEqual(m.pitches()[:3], [62, 65, 69])
                    self.assertEqual(m.u8(m.seq + 0x4F0), 3)
                m.call(0x08047BC8, m.seq, 1)
                self.assertEqual(m.gates, [0] * 8)
                cases += 1
        self.coverage["latch"] = {"cases": cases, "policies": ["replace previous latch", "toggle held key"],
                                  "stop_releases_all": True}

    def test_live_voice_stealing_mapping_and_allocation_match_stock(self):
        cases = 0
        for allocation in range(3):
            for voices in ((0,), (0, 1), (0, 1, 2, 3), (3, 1, 0, 2), (0, 0, 2, 2)):
                for order in ((60, 64, 67, 71), (71, 67, 64, 60), (64, 60, 71, 67)):
                    snapshots = []
                    for image in (self.stock, self.image):
                        m = LiveKeyboardFixture(image, voices=voices, allocation=allocation)
                        result = []
                        for note in order:
                            m.press((note,))
                            result.append((m.pitches(), m.gates[:], m.midi("midi_on")))
                        for note in order:
                            m.release((note,))
                            result.append((m.pitches(), m.gates[:], m.midi("midi_off")))
                        snapshots.append(result)
                    self.assertEqual(*snapshots, (allocation, voices, order))
                    cases += 1
        self.coverage["existing_allocator_policy"] = {"cases": cases,
            "settings": ["LRU", "LOW", "Unison"], "maps": "single, two, four, reordered, duplicated",
            "limits": "Preserves stock policies; does not repair the separate documented Unison anomaly"}

    def test_releases_do_not_cut_newer_notes_on_shared_outputs(self):
        cases = 0
        for sequence in range(4):
            for count in range(1, 5):
                keys = (60, 64, 67, 72)[:count]
                pattern = (62, 65, 69, 74)[:count]
                for offset in (-12, 0, 12):
                    for keys_first in (False, True):
                        m = LiveKeyboardFixture(self.image, sequence)
                        for port in range(4):
                            m.byte(MAP + 24 + port, offset)
                        if keys_first:
                            m.press(keys)
                            m.step(pattern)
                            m.release(keys)
                            self.assertEqual(m.pitches()[:count], [n + offset for n in pattern])
                        else:
                            m.step(pattern)
                            m.press(keys)
                            # Release the earlier sequencer notes by fixed voice.
                            for voice, note in enumerate(pattern):
                                m.call(0x08018FB8, m.seq, note, voice, 50)
                            self.assertEqual(m.pitches()[:count], [n + offset for n in keys])
                        self.assertEqual(m.gates[:4], [1] * count + [0] * (4 - count))
                        self.assertEqual([m.u8(0x10000000 + i * 0x6C + 0x16) for i in range(count)],
                                         [1] * count)
                        m.call(0x08047BC8, m.seq, 1)
                        self.assertEqual(m.gates, [0] * 8)
                        self.assertEqual(m.u8(m.seq + 0x4F0), 0)
                        cases += 1
        self.coverage["shared_outputs"] = {"cases": cases,
            "directions": ["sequence replaces live chord", "live chord replaces sequence"],
            "cv_transpositions": [-12, 0, 12], "stop_releases_all": True,
            "limits": "Paired voice gates, LRU; simultaneous full-scheduler timing and ALL gates excluded"}

    def test_storing_held_chords_still_writes_four_scale_degrees(self):
        cases = 0
        for sequence in range(4):
            for count in range(1, 5):
                notes = (60, 64, 67, 72)[:count]
                results = []
                for image in (self.r3, self.image):
                    m = LiveKeyboardFixture(image, sequence)
                    m.press(notes)
                    # Completed short release of a note-step pad plus held keys,
                    # in the scan-index ordering consumed by the chord collector.
                    m.scan([(0, 7, 20, True)] +
                           [(n % 12, (n - 60) // 12, 30, False) for n in notes])
                    record = m.read(STEPS, 17)
                    self.assertEqual(record[1:5], bytes(n - 60 for n in notes) + b"\xff" * (4 - count))
                    self.assertEqual(record[5], count)
                    results.append(record)
                self.assertEqual(*results)
                cases += 1
        self.coverage["chord_storage"] = {"cases": cases, "scale": "Chromatic",
            "four_note_example": [0, 4, 7, 12], "r3_records_unchanged": True,
            "limits": "Post-scan gesture ordering; physical button timing not verified"}

    def test_existing_playback_harmonizer_and_other_modes_regressions(self):
        # Reuse established musical assertions against THIS candidate, rather
        # than merely running old tests that still build earlier revisions.
        import test_domino_patch
        import test_domino_harmonizer
        patch = test_domino_patch.DominoPatchTests()
        patch.original, patch.patched = self.stock, self.image
        patch.manifest = self.manifest
        patch_methods = (
            "test_chords_one_to_four_voices_and_all_sequencers",
            "test_single_assigned_output_stays_first_voice",
            "test_voice_order_unison_and_sparse_routing",
            "test_release_extra_stop_and_reset_clear_all_voices",
            "test_velocity_gate_and_glide_reach_every_voice",
            "test_other_modes_keep_identical_output_behavior",
            "test_assignment_cleanup_preserves_four_domino_voices",
        )
        for name in patch_methods:
            with self.subTest(existing_check=name):
                getattr(patch, name)()
        harmon = test_domino_harmonizer.DominoHarmonizerTests()
        harmon.original, harmon.image = self.stock, self.image
        _, harmon.r2, _ = build(self.source, revision="r2")
        harmon.coverage = {}
        harmon_methods = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(harmon))
                          if name != "test_guarded_image_changes_and_previous_build_reproducibility"]
        for name in harmon_methods:
            with self.subTest(existing_check=name):
                if name == "test_other_mode_scale_selectors_match_r2":
                    getattr(harmon, name)(modes=getattr(self, "selector_modes", (0, 1, 2, 3, 4, 5)))
                else:
                    getattr(harmon, name)()
        self.coverage["candidate_regressions"] = {"reused_patch_checks": list(patch_methods),
            "reused_harmonizer_checks": harmon_methods, "harmonizer_results": harmon.coverage}

    def test_guarded_container_and_r3_reproducibility(self):
        self.assertEqual(hashlib.sha256(self.r3_syx).hexdigest(),
                         "8d69ac87e879d6bf25c3c3e5eb741fa1f28b1099d20bb087a85ebbd864811fb7")
        self.assertEqual(len(self.syx), len(self.source))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        payload_end = CAVE + self.manifest["payload_bytes"]
        self.assertLessEqual(payload_end, END)
        self.assertEqual(self.image[payload_end - BASE:], bytes(END - payload_end))
        allowed = set(range(CAVE, END))
        for edit in self.manifest["edits"]:
            start = int(edit["address"], 16)
            allowed.update(range(start, start + len(bytes.fromhex(edit["after"]))))
        changed = {BASE + i for i, (a, b) in enumerate(zip(self.stock, self.image)) if a != b}
        self.assertLessEqual(changed, allowed)
        self.assertEqual(self.image[:0x200], self.stock[:0x200])
        self.assertEqual(self.image[0x08077FD0 - BASE:CAVE - BASE],
                         self.stock[0x08077FD0 - BASE:CAVE - BASE])


if __name__ == "__main__":
    unittest.main(verbosity=2)
