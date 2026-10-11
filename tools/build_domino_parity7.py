"""Build the explicit TIM5 preload-transfer candidate, without device access."""
from build_domino_parity import build_parity, ROOT

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_7.syx"
LABEL = b"6.0.8-parity.7\0"


def build_updated(original, *, clang="clang"):
    return build_parity(original, clang=clang, revision=7)
