"""Build Parity2 with explicit corrections to reproduced reference defects."""
import json
from pathlib import Path

from build_domino_parity import build_parity, ROOT, DATE

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_2.syx"
LABEL = b"6.0.8-parity.2\0"


def build_reviewed(source, **kwargs):
    return build_parity(source, revision=2, **kwargs)


if __name__ == "__main__":
    syx, image, report = build_reviewed((ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes())
    OUTPUT.write_bytes(syx)
    OUTPUT.with_suffix(".bin").write_bytes(image)
    OUTPUT.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("status", "device_version_label", "image_sha256",
        "output_syx_sha256", "total_new_code_and_data_bytes", "free_bytes")}, indent=2))
