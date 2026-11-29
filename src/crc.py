"""
CRC-CCITT (CRC-16/CCITT-FALSE) checksum implementation.

Polynomial : x^16 + x^12 + x^5 + 1   (0x1021)
Initial value: 0xFFFF
No input/output reflection, no final XOR.

This is the checksum algorithm required by the project specification
("checksum field... CRC-CCITT standard").
"""

_POLY = 0x1021
_INIT = 0xFFFF

# Pre-computed lookup table for speed (256 entries).
_TABLE = []
for _byte in range(256):
    _crc = _byte << 8
    for _ in range(8):
        if _crc & 0x8000:
            _crc = ((_crc << 1) ^ _POLY) & 0xFFFF
        else:
            _crc = (_crc << 1) & 0xFFFF
    _TABLE.append(_crc)


def crc_ccitt(data: bytes, crc: int = _INIT) -> int:
    """Compute the CRC-CCITT (False) checksum of ``data``.

    Args:
        data: bytes to checksum.
        crc: initial CRC register value (defaults to 0xFFFF).

    Returns:
        16-bit integer checksum.
    """
    for b in data:
        crc = ((crc << 8) & 0xFFFF) ^ _TABLE[((crc >> 8) ^ b) & 0xFF]
    return crc & 0xFFFF


if __name__ == "__main__":
    # Known test vector: CRC-16/CCITT-FALSE of ASCII "123456789" is 0x29B1
    test = b"123456789"
    result = crc_ccitt(test)
    print(f"CRC-CCITT('123456789') = 0x{result:04X} (expected 0x29B1)")
    assert result == 0x29B1, "CRC-CCITT implementation is incorrect"
    print("Self-test passed.")
