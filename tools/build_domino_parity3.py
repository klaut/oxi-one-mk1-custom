"""Build Parity3 with the owner's approved trigger C0 velocity contour."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_3.syx"
LABEL = b"6.0.8-parity.3\0"


def build_contoured(source, **kwargs):
    return build_parity(source, revision=3, **kwargs)
