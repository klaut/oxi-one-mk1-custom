"""Build the Domino LEG repair, entirely offline."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_8.syx"
LABEL = b"6.0.8-parity.8\0"


def build_legato(original, *, clang="clang"):
    return build_parity(original, clang=clang, revision=8)
