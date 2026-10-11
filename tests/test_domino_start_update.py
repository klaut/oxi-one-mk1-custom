"""Explicit timer transfer, real tempo-edit lifecycle, and known model limits."""
import hashlib
import json
import random
from types import SimpleNamespace
import unittest

from build_domino_parity import ROOT
from build_domino_parity6 import build_clocked
from build_domino_parity7 import build_updated, LABEL
from test_domino_start_clock import DominoStartClockTests
from domino_start_clock_playback import play_case
from domino_start_clock_ui import EditedClockPlayFixture
from domino_start_clock_reference import NativeClockStart, CR1, ARR, SR, ARPE, UDIS
from probe_domino_start_clock import EXPECTED, PINNED
from thumb_link import place_sections

CUSTOM16_IMAGE_SHA = "7e2d839fdf522dab52984cac1edded97b9509bf28073ab95e2c803802ca927ad"
FAILED_CAPTURE = "analysis/live-midi-custom16-start-tempo-60-to-30-2026-10-07.jsonl"
FAILED_CAPTURE_SHA = "d3cef50ebf9fceef0fc9fd08c5f13f73189e999781d2a6923446eeeed71e29c4"


class DominoStartUpdateTests(DominoStartClockTests):
    builder = staticmethod(build_updated)
    label = LABEL
    clock_bridge_sizes = [14, 16]
    clock_bridge_bytes = 30
    software_updates_per_start = 1
    additional_start_instructions = 10

    def test_previous_clock_candidate_rebuilds_identically(self):
        syx, image, _ = build_clocked(self.source)
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         "a149b9474f99a4384dcef07a1303785604cc5664bb6d352259c59ab201836a75")
        self.assertEqual(hashlib.sha256(syx).hexdigest(),
                         "4c71d32f0f31ffa4d3f92edba8bab04cb1061b513d56060deef72d33f232ddd9")
        self.coverage["previous_clock_build_preserved"] = {
            "parity6_image_sha256": hashlib.sha256(image).hexdigest(),
            "parity6_syx_sha256": hashlib.sha256(syx).hexdigest(),
            "same_bytes_after_linker_search_improvement": True}

    def test_full_scanned_tempo_edit_and_custom16_model_disagreement(self):
        prior = (ROOT / PINNED[1][1]).read_bytes()
        self.assertEqual(hashlib.sha256(prior).hexdigest(), PINNED[1][2])
        failed = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_16.bin").read_bytes()
        self.assertEqual(hashlib.sha256(failed).hexdigest(), CUSTOM16_IMAGE_SHA)
        raw = ROOT / FAILED_CAPTURE
        self.assertEqual(hashlib.sha256(raw.read_bytes()).hexdigest(), FAILED_CAPTURE_SHA)
        captured = json.loads((ROOT / "analysis/live-midi-custom16-start-tempo-60-to-30-clock-2026-10-07.json").read_text())
        self.assertFalse(captured["clock_timing_pass"])
        rows = []
        for label, binary, sequences in (("custom15", prior, (0,)),
                                         ("custom16", failed, (0,)),
                                         ("candidate", self.image, range(4))):
            for sequence in sequences:
                for old, new in ((60, 30), (30, 60), (60, 60)):
                    row = play_case(binary, sequence=sequence, old_bpm=old, new_bpm=new,
                                    fixture_class=EditedClockPlayFixture)
                    attacks, period = row["attacks"], row["sequencer_interval_ticks"]
                    self.assertGreaterEqual(len(attacks), 33)
                    for index, attack in enumerate(attacks):
                        self.assertEqual(attack["notes"], [48, 52, 55])
                        self.assertEqual(attack["velocities"], [EXPECTED[index % 16]]*3)
                    self.assertEqual({p["off"]-p["on"] for p in row["pairs"]
                                      if not p["released_by_stop"]}, {period//8})
                    intervals = [b["when"]-a["when"] for a, b in zip(attacks, attacks[1:])]
                    passing = all(abs(value-period/4) <= 5 for value in intervals)
                    self.assertEqual(passing, label != "custom15" or old == new)
                    ui = row["ui_transition"]
                    self.assertFalse(ui["pending_irq_at_start"])
                    self.assertEqual(ui["manual_first_clock_pending"], 1)
                    self.assertEqual(ui["stopped_state"]["tempo"], new*10)
                    self.assertEqual(ui["stopped_state"]["backup"], new*10)
                    self.assertTrue(all(w["pc"] == "0x805343e" for w in ui["native_tempo_writes"]))
                    self.assertEqual(ui["transport_trace"], ["0x802b64c", "0x802a0c0"])
                    self.assertEqual(len(ui["start_update_events"]), int(label == "candidate"))
                    self.assertEqual(ui["boot_timer_state"]["TIM3_SMCR"], 0)
                    clocks = row["outgoing_clock_ticks"]
                    first_interval = clocks[1]-clocks[0]
                    expected_clock = (25000000//(new*10)+100)//100
                    self.assertEqual(first_interval, expected_clock if passing else
                                     (25000000//(old*10)+100)//100)
                    row.update(image=label, image_sha256=hashlib.sha256(binary).hexdigest(),
                               every_attack_interval_within_five_ticks=passing,
                               first_clock_interval_ticks=first_interval,
                               first_cycle_boundary_ticks=attacks[16]["when"]-attacks[15]["when"])
                    rows.append(row)
        self.coverage["native_ui_tempo_edit_playback"] = {
            "cases": rows, "candidate_cases": 12, "historical_model_controls": 6,
            "hardware_capture": FAILED_CAPTURE, "hardware_capture_sha256": FAILED_CAPTURE_SHA,
            "custom16_hardware_pass": False, "custom16_model_pass": True,
            "model_disagreement_retained": True,
            "limits": "The complete scanned edit path does not explain Custom16's device failure. The timer model is still an assumed register model, not hardware acceptance. TIM3 is not a slave in the executed native setup; this is not a whole-chip trigger-routing proof."}

    def test_update_transfer_requires_urs_and_udis_guard(self):
        address = self.linked.symbols["domino_start_clock_bridge"] & ~1
        offset = address-0x08004000
        # The two logical operations are pinned before mutating their effects.
        self.assertEqual(self.image[offset:offset+2], bytes.fromhex("1168"))
        self.assertEqual(self.image[offset+2:offset+6], bytes.fromhex("21f00200"))
        self.assertEqual(self.image[offset+6:offset+10], bytes.fromhex("40f00400"))
        no_urs = bytearray(self.image)
        no_urs[offset+6:offset+10] = bytes.fromhex("00bf00bf")
        row = NativeClockStart(bytes(no_urs)).transition(60, 30)
        self.assertTrue(row["all_periods_match_new_tempo"])
        self.assertTrue(row["pending_update_irq_at_start"])
        no_udis_clear = bytearray(self.image)
        no_udis_clear[offset+2:offset+6] = bytes.fromhex("084600bf")  # mov r0,r1; nop
        blocked = NativeClockStart(bytes(no_udis_clear))
        blocked.transition(60, 60)
        blocked.stop()
        blocked.timer.registers[CR1] |= UDIS
        previous = blocked.timer.active_arr
        blocked.start(30)
        self.assertEqual(blocked.timer.active_arr, previous)
        good = NativeClockStart(self.image)
        good.transition(60, 60)
        good.stop()
        good.timer.registers[CR1] |= UDIS
        good.timer.writes.clear()
        good.timer.updates.clear()
        good.start(30)
        self.assertEqual(good.timer.active_arr, 83333)
        self.assertFalse(good.timer.irq_pending)
        self.assertEqual(good.timer.registers[CR1], ARPE|UDIS|1)
        cr1_writes = [w["value"] for w in good.timer.writes if w["offset"] == "0x0"]
        self.assertTrue(all(value & ARPE for value in cr1_writes))
        self.assertFalse(any(w["offset"] == hex(SR) for w in good.timer.writes))
        self.coverage["explicit_transfer_controls"] = {
            "removed_URS_guard_queues_unwanted_IRQ": True,
            "removed_UDIS_clear_prevents_transfer": True,
            "candidate_transfers_with_UDIS_initially_set": True,
            "ARPE_never_disabled": True, "SR_not_written": True,
            "restored_CR1": good.timer.registers[CR1], "writes": good.timer.writes,
            "limits": "Synthetic register states and intentional mutations; no claim that UDIS is user-selectable or that these mutations occurred on the device."}

    def test_larger_bounded_packing_matches_small_exhaustive_cases(self):
        def sections(sizes, aligns):
            return [((0, i), SimpleNamespace(name=f"section{i}", header=SimpleNamespace(
                sh_size=size, sh_flags=0, sh_addralign=aligns[i]))) for i, size in enumerate(sizes)]

        fixed = sections([40, 34, 24, 10], [2]*4)
        bins = [(0x1000, 0x102C), (0x2000, 0x2040)]
        with self.assertRaises(ValueError):
            place_sections(fixed, bins, small_section_search=200000)
        placed, free = place_sections(fixed, bins, small_section_search=200000,
                                     small_section_threshold=48)
        self.assertFalse(free)
        self.assertEqual(placed[(0,0)], 0x2000)

        def brute(items, ranges):
            if not items:
                return True
            size, alignment = items[0]
            for index, (start, end) in enumerate(ranges):
                address = (start+alignment-1) & -alignment
                if address+size > end:
                    continue
                rest = ranges[:index]+ranges[index+1:]
                if start < address:
                    rest.append((start,address))
                if address+size < end:
                    rest.append((address+size,end))
                if brute(items[1:],rest):
                    return True
            return False

        rng, cases = random.Random(0x1707), []
        for _ in range(100):
            sizes = [rng.randrange(2, 24) for _ in range(rng.randrange(1,7))]
            aligns = [rng.choice((1,2,4,8)) for _ in sizes]
            ranges = [(0x1000+i*0x100+rng.randrange(4), 0x1000+i*0x100+rng.randrange(12,65))
                      for i in range(3)]
            items = sorted(zip(sizes,aligns), key=lambda row:-row[0])
            expected = brute(items,ranges)
            try:
                selected, free = place_sections(sections(sizes,aligns), ranges,
                    small_section_search=200000, small_section_threshold=48)
            except ValueError as error:
                self.assertNotIn("search exhausted", str(error))
                self.assertFalse(expected)
            else:
                self.assertTrue(expected)
                occupied = list(free)
                for i, size in enumerate(sizes):
                    start = selected[(0,i)]
                    self.assertEqual(start % aligns[i], 0)
                    self.assertTrue(any(a <= start and start+size <= b for a,b in ranges))
                    occupied.append((start,start+size))
                occupied.sort()
                self.assertTrue(all(b <= c for (a,b),(c,d) in zip(occupied,occupied[1:])))
                self.assertEqual(sum(b-a for a,b in occupied), sum(b-a for a,b in ranges))
            cases.append(expected)
        with self.assertRaisesRegex(ValueError, "power of two"):
            place_sections(sections([4],[3]), [(0x1000,0x1010)])
        self.coverage["extended_small_section_packing"] = {
            "threshold": 48, "bounded_visits": 200000, "exhaustive_oracle_cases": len(cases),
            "oracle_satisfiable_cases": sum(cases), "alignment_and_partition_checks": True,
            "former_greedy_prefix_fragmentation_reproduced": True,
            "invalid_alignment_rejected": True,
            "limits": "This profile alone repacks sections below 48 bytes; older profiles keep the 32-byte threshold and pinned image hashes."}


if __name__ == "__main__":
    unittest.main()
