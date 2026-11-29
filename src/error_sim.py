"""
Link-error simulator: randomly drops or corrupts PDUs on their way
"into the network", driven by the LostRate / ErrorRate percentages
from the config file (item #6 of the spec: "实现一个生成器或方法，
允许根据配置文件中给出的百分比（n%）随机产生 PDU 错误和 PDU 丢失").
"""

import random


class LinkSimulator:
    def __init__(self, error_rate_pct: float, lost_rate_pct: float, seed=None):
        self.error_rate = max(0.0, min(100.0, error_rate_pct)) / 100.0
        self.lost_rate = max(0.0, min(100.0, lost_rate_pct)) / 100.0
        self.rng = random.Random(seed)

    def apply(self, raw: bytes):
        """Simulate the PDU's trip across the (lossy/noisy) network.

        Returns a tuple ``(bytes_or_None, lost, corrupted)``.
        ``bytes_or_None`` is ``None`` when the frame should be dropped
        entirely (never reaches the peer's socket). Loss and
        corruption are mutually exclusive for a single frame (a
        dropped frame is simply gone, it cannot *also* be corrupted).
        """
        if self.rng.random() < self.lost_rate:
            return None, True, False

        if self.rng.random() < self.error_rate:
            corrupted = bytearray(raw)
            idx = self.rng.randrange(len(corrupted))
            bit = 1 << self.rng.randrange(8)
            corrupted[idx] ^= bit
            return bytes(corrupted), False, True

        return raw, False, False
