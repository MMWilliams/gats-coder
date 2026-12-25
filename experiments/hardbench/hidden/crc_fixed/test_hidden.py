import random

import pytest

from crc import crc32

# zlib.crc32(bytes(n)) for n = 1..8
ZEROS = [0xD202EF8D, 0x41D912FF, 0xFF41D912, 0x2144DF1C,
         0xC622F71D, 0xB1C2A1A3, 0x9D6CDF7E, 0x6522DF69]


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def test_more_published_check_values():
    assert crc32(b"a") == 0xE8B7BE43
    assert crc32(b"abc") == 0x352441C2
    assert crc32(b"123456789") == 0xCBF43926
    assert crc32(b"\x00" * 4) == 0x2144DF1C


@pytest.mark.parametrize("seed", range(100, 110))
def test_affine_over_xor_unseen_seeds(seed):
    r = random.Random(seed)
    n = r.randrange(4, 65)
    a, b = r.randbytes(n), r.randbytes(n)
    assert crc32(xor(a, b)) == crc32(a) ^ crc32(b) ^ crc32(bytes(n))


@pytest.mark.parametrize("n", range(1, 9))
def test_zeros(n):
    assert crc32(bytes(n)) == ZEROS[n - 1]
