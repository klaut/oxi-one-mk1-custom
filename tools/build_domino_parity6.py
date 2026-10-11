"""Build the internal-clock Start correction without changing old releases."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_6.syx"
LABEL = b"6.0.8-parity.6\0"


def build_clocked(source, **kwargs):
    return build_parity(source, revision=6, **kwargs)
