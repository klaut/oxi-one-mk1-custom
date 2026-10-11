"""Build the Domino first-start tempo correction without changing old releases."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_5.syx"
LABEL = b"6.0.8-parity.5\0"


def build_started(source, **kwargs):
    return build_parity(source, revision=5, **kwargs)
