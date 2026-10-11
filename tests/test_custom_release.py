"""Bounded execution of the actual release-label menu and version-reply code.

UID and BLE data are synthetic. No device I/O, bootloader or OLED claim.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_custom_release import (BASE, CURRENT_RELEASE, RELEASES, ORIGINAL_DATE,
                                  LABEL_ADDRESS, LABEL_CAPACITY, allowed_regions,
                                  build_output, build_release)
from build_domino_extended import build_candidate
from firmware_machine import FirmwareMachine, SP
from oxi_syx import Firmware
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                              UC_ARM_REG_R3, UC_ARM_REG_SP)

MENU = 0x200000DC
ROW = 0x20006E48


class CustomReleaseTests(unittest.TestCase):
    release = CURRENT_RELEASE
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.coverage = {}
        cls.original = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.syx").read_bytes()
        cls.source = Firmware.parse(cls.original, "mki").image
        cls.syx, cls.image, cls.report = build_release(cls.original, release=cls.release)
        cls.spec = RELEASES[cls.release]

    def test_label_slot_is_free_in_rebuilt_r11_and_only_display_data_changes(self):
        rebuilt, linked, _ = build_candidate(
            (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes(),
            include_format=True, include_ui=True, include_playback=True, include_emitter=True,
            revision="r11")
        self.assertEqual(rebuilt, self.source)
        self.assertIn((LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY), linked.free_ranges)
        changed = [BASE + i for i, (a, b) in enumerate(zip(self.source, self.image)) if a != b]
        self.assertTrue(changed)
        self.assertTrue(all(any(lo <= a < hi for lo, hi in allowed_regions(self.release)) for a in changed))
        self.assertEqual(len(self.source), len(self.image))
        self.coverage["isolation"] = {"changed_image_bytes": len(changed),
            "label_slot_confirmed_by_r11_linker": True,
            "all_other_bytes_identical_to_tested_r11": True}

    def test_release_container_saved_files_and_preserved_custom_11(self):
        decoded = Firmware.parse(self.syx, "mki")
        self.assertEqual(decoded.encode(), self.syx)
        self.assertEqual(decoded.image, self.image)
        self.assertEqual(len(self.syx), len(self.original))
        self.assertEqual(build_output(self.release).read_bytes(), self.syx)
        self.assertEqual(build_output(self.release).with_suffix(".bin").read_bytes(), self.image)
        self.assertEqual(hashlib.sha256(build_output(11).read_bytes()).hexdigest(),
                         "316582529d1c91cb3202f1ca661b62544927f5a7a62bb203889eca2ff8a6ac05")
        self.coverage["container"] = {"model": decoded.model,
            "syx_sha256": hashlib.sha256(self.syx).hexdigest(),
            "image_sha256": hashlib.sha256(self.image).hexdigest(),
            "round_trip_identical": True, "historical_r11_preserved": True}

    def test_rejects_official_another_model_modified_and_already_labeled_inputs(self):
        modified = bytearray(self.source)
        modified[0x210] ^= 1
        for candidate in (
                (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes(),
                Firmware("mkii", self.source).encode(),
                Firmware("mki", bytes(modified)).encode(), self.syx):
            with self.subTest(digest=hashlib.sha256(candidate).hexdigest()):
                with self.assertRaisesRegex(ValueError, "exact tested MkI r11"):
                    build_release(candidate, release=self.release)

    def menu(self, image, row, delta):
        m = FirmwareMachine(image)
        m.uc.mem_map(0x1FFF7000, 0x1000)
        m.write(0x1FFF7A10, bytes(range(12)))
        m.write(0x20009928, b"1.0\0")
        m.byte(ROW, row)
        buffers = [m.u32(MENU + off) for off in (8, 12, 16)]
        for address in buffers:
            m.write(address, b"\xa5" * 28)
        adjacent, formatted = [], []

        def before(uc, pc, size, user):
            sp = uc.reg_read(UC_ARM_REG_SP)
            adjacent.append(m.read(sp + 0x3C, 20))  # BLE buffer follows the 20-byte SW buffer.

        def after(uc, pc, size, user):
            sp = uc.reg_read(UC_ARM_REG_SP)
            self.assertEqual(m.read(sp + 0x3C, 20), adjacent[0])
            formatted.append(m.read(sp + 0x28, 20))

        m.hooks.append(m.uc.hook_add(UC_HOOK_CODE, before, begin=0x0801682C, end=0x0801682C))
        m.hooks.append(m.uc.hook_add(UC_HOOK_CODE, after, begin=0x08016830, end=0x08016830))
        m.call(0x080167E0, delta)
        for address in buffers:
            self.assertEqual(m.read(address + 24, 4), b"\xa5" * 4)
        return m.u8(ROW), [m.cstring(address) for address in buffers], formatted[0]

    def test_real_menu_formatting_scroll_bounds_and_adjacent_buffers(self):
        cases = 0
        for row in range(5):
            for delta in (-9, -1, 0, 1, 9):
                with self.subTest(row=row, delta=delta):
                    old_row, old_fields, _ = self.menu(self.source, row, delta)
                    new_row, fields, formatted = self.menu(self.image, row, delta)
                    self.assertEqual(new_row, old_row)
                    self.assertEqual(new_row, max(0, min(4, row + delta)))
                    label = self.spec["label"].rstrip(b"\0").decode()
                    date = self.spec["date"].rstrip(b"\0").decode()
                    self.assertEqual(fields, [s.replace("SW: 6.0.8", "SW: " + label)
                                             .replace(ORIGINAL_DATE.rstrip(b"\0").decode(), date)
                                             for s in old_fields])
                    self.assertEqual(formatted, (b"SW: " + self.spec["label"]).ljust(20, b"\0"))
                    cases += 1
        self.coverage["version_menu"] = {"cases": cases,
            "real_version_menu_and_snprintf_instructions": True,
            "complete_label": "SW: " + self.spec["label"].rstrip(b"\0").decode(),
            "build_date": self.spec["date"].rstrip(b"\0").decode(), "buffer_capacity": 20,
            "adjacent_ble_and_menu_buffer_guards_intact": True,
            "limits": "Synthetic UID and BLE data; physical OLED still needs owner confirmation"}

    def test_actual_version_reply_branch_selects_matching_payload_and_length(self):
        replies = []
        for image in (self.source, self.image):
            m = FirmwareMachine(image)
            m.call(0x08054A4A, 0, 0, 2, stop_at=0x08054418, check_abi=False)
            self.assertEqual(m.uc.reg_read(UC_ARM_REG_R0), 3)
            self.assertEqual(m.uc.reg_read(UC_ARM_REG_R1), 2)
            count = m.u32(SP)
            payload = m.read(m.uc.reg_read(UC_ARM_REG_R3), count)
            replies.append((count, payload))
        expected = self.spec["label"] if self.spec["app_label"] else b"6.0.8\0"
        self.assertEqual(replies, [(6, b"6.0.8\0"), (len(expected), expected)])
        self.coverage["app_reply"] = {"payload": expected.rstrip(b"\0").decode(),
            "bytes_including_nul": len(expected), "limits": "Bounded firmware reply; no live USB claim"}

    def test_real_response_encoder_sends_full_label_with_correct_framing(self):
        m = FirmwareMachine(self.image)
        m.call(0x08054A4A, 0, 0, 0, stop_at=0x08054418, check_abi=False)
        args = tuple(m.uc.reg_read(r) for r in
                     (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        size = m.u32(SP)
        chunks = []
        output_buffer = 0x20009354
        m.write(output_buffer, b"\xa5" * 80)

        def send_chunk(machine, arguments):
            address, count, _, _ = arguments
            chunks.append(machine.read(address, count))

        def send_tail(machine, arguments):
            chunks.append(machine.read(output_buffer, arguments[0]))

        m.stub(0x08026200, send_chunk)  # Final physical transport only.
        m.stub(0x080145A0, send_tail)
        m.stub(0x08020544)  # Transport pacing.
        m.call(0x08054418, *args, stack=(size,))
        wire = b"".join(chunks)
        self.assertEqual(wire[:8], bytes.fromhex("f0 00 21 5b 00 01 03 00"))
        self.assertEqual(wire[-1], 0xF7)
        self.assertTrue(all(value < 128 for value in wire[1:-1]))
        encoded, decoded = wire[8:-1], bytearray()
        for start in range(0, len(encoded), 8):
            high_bits = encoded[start]
            for bit, low in enumerate(encoded[start + 1:start + 8]):
                decoded.append(low | (((high_bits >> bit) & 1) << 7))
        expected = self.spec["label"] if self.spec["app_label"] else b"6.0.8\0"
        self.assertEqual(bytes(decoded), expected)
        self.assertEqual(m.read(output_buffer + 64, 16), b"\xa5" * 16)
        # The public older OXI app parser stops at a space or NUL. A compact
        # release identifier therefore survives that parser in full too.
        visible = bytes(decoded).split(b"\0", 1)[0].split(b" ", 1)[0]
        self.assertEqual(visible, expected.rstrip(b"\0"))
        self.coverage["complete_wire_reply"] = {
            "packet_hex": wire.hex(), "bytes": len(wire),
            "decoded_text": visible.decode(), "buffer_guard_intact": True,
            "real_reply_selection_and_encoding": True,
            "stubs": ["physical send", "transport pacing"],
            "limits": "Does not execute the installed OXI App UI or a physical USB transfer",
        }


class HistoricalCustom11Tests(CustomReleaseTests):
    release = 11


if __name__ == "__main__":
    classes = (CustomReleaseTests, HistoricalCustom11Tests)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in classes))
    import json
    report_path = ROOT / f"analysis/custom-{CURRENT_RELEASE}-label-validation.json"
    previous = json.loads(report_path.read_text()) if report_path.exists() else {}
    report = {
        "release": f"6.0.8-custom.{CURRENT_RELEASE}",
        "successful": result.wasSuccessful(), "tests": result.testsRun,
        "failures": [{"test": str(t), "traceback": e} for t, e in result.failures],
        "errors": [{"test": str(t), "traceback": e} for t, e in result.errors],
        "coverage": {c.__name__: c.coverage for c in classes},
        "limits": "Offline, bounded instructions; these tests do not establish physical device, app display or CV/Gate behavior",
    }
    # Keep separately recorded live evidence only for this exact firmware.
    observations = previous.get("runtime_observations", {})
    artifact_hash = CustomReleaseTests.coverage.get("container", {}).get("syx_sha256")
    if artifact_hash and observations.get("firmware_syx_sha256") == artifact_hash:
        report["runtime_observations"] = observations
        report["limits"] += "; see runtime_observations for the separate live checks and owner decision"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if result.wasSuccessful() else 1)
