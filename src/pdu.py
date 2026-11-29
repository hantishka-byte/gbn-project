"""
PDU (Protocol Data Unit) definition for the Go-Back-N reliable file
transfer protocol.

Frame layout (network byte order, big-endian):

    +--------+--------+--------+--------+--------+-----------------+--------+
    |  Type  |   Seq (2B)      |   Ack (2B)      | DataLen (2B)    |        |
    | (1B)   |                 |                 |                 |  Data  | Checksum (2B)
    +--------+-----------------+-----------------+-----------------+--------+

Header = 7 bytes (Type 1B, Seq 2B, Ack 2B, DataLen 2B)
Data   = 0..DataSize bytes (DataSize configurable, <= 4096 bytes per spec)
Trailer = Checksum 2B, CRC-CCITT computed over (Header + Data)

No start/end-of-frame delimiters are used (not required by the spec);
each UDP datagram carries exactly one PDU, so datagram boundaries are
the frame boundaries.
"""

import struct
from dataclasses import dataclass

from crc import crc_ccitt

# ---- PDU types -------------------------------------------------------
TYPE_DATA = 0      # carries a chunk of file data, must be ACKed
TYPE_ACK = 1       # cumulative acknowledgement
TYPE_FIN = 2       # "this was the last data chunk of the file"
TYPE_FIN_ACK = 3   # acknowledgement of FIN

TYPE_NAMES = {TYPE_DATA: "DATA", TYPE_ACK: "ACK", TYPE_FIN: "FIN", TYPE_FIN_ACK: "FIN_ACK"}

_HEADER_FMT = "!BHHH"           # type, seq, ack, datalen
_HEADER_LEN = struct.calcsize(_HEADER_FMT)   # 7 bytes
_CHECKSUM_FMT = "!H"
_CHECKSUM_LEN = struct.calcsize(_CHECKSUM_FMT)  # 2 bytes

MAX_SEQ = 0x10000   # 16-bit sequence space -> sequence numbers are 0..65535 (mod 65536)
MAX_DATA_SIZE = 4096  # spec: PDU data field must not exceed 4KB


@dataclass
class PDU:
    type: int
    seq: int
    ack: int
    data: bytes = b""

    def encode(self) -> bytes:
        """Serialize this PDU to bytes, appending the CRC-CCITT checksum."""
        header = struct.pack(_HEADER_FMT, self.type, self.seq % MAX_SEQ,
                              self.ack % MAX_SEQ, len(self.data))
        body = header + self.data
        checksum = crc_ccitt(body)
        return body + struct.pack(_CHECKSUM_FMT, checksum)

    @staticmethod
    def decode(raw: bytes):
        """Parse raw bytes into a (pdu, ok) tuple.

        ``ok`` is False if the datagram is too short to contain a valid
        header+checksum, or if the checksum does not match (simulating
        a corrupted / bit-error frame detected by the receiver).
        """
        if len(raw) < _HEADER_LEN + _CHECKSUM_LEN:
            return None, False
        body, checksum_bytes = raw[:-_CHECKSUM_LEN], raw[-_CHECKSUM_LEN:]
        (recv_checksum,) = struct.unpack(_CHECKSUM_FMT, checksum_bytes)
        calc_checksum = crc_ccitt(body)
        ptype, seq, ack, datalen = struct.unpack(_HEADER_FMT, body[:_HEADER_LEN])
        data = body[_HEADER_LEN:_HEADER_LEN + datalen]
        ok = (recv_checksum == calc_checksum) and (len(data) == datalen)
        pdu = PDU(type=ptype, seq=seq, ack=ack, data=data)
        return pdu, ok

    def type_name(self) -> str:
        return TYPE_NAMES.get(self.type, f"UNKNOWN({self.type})")


def seq_distance(a: int, b: int) -> int:
    """Forward distance from b to a in the circular sequence space (a - b mod MAX_SEQ)."""
    return (a - b) % MAX_SEQ


if __name__ == "__main__":
    # Simple self-test
    p = PDU(type=TYPE_DATA, seq=5, ack=0, data=b"hello world")
    raw = p.encode()
    decoded, ok = PDU.decode(raw)
    assert ok and decoded.seq == 5 and decoded.data == b"hello world"
    # Corrupt one bit and make sure checksum catches it
    corrupted = bytearray(raw)
    corrupted[3] ^= 0x01
    _, ok2 = PDU.decode(bytes(corrupted))
    assert not ok2, "corruption was not detected"
    print("pdu.py self-test passed. Header length =", _HEADER_LEN, "bytes; "
          "total overhead =", _HEADER_LEN + _CHECKSUM_LEN, "bytes per PDU.")
