"""Build the trigger-repeat gate repair without changing historical images."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_4.syx"
LABEL = b"6.0.8-parity.4\0"


def build_gated(source, **kwargs):
    return build_parity(source, revision=4, **kwargs)
