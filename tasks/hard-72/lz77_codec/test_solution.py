import pytest
from solution import lz77_compress, lz77_decompress


def test_roundtrip_text_and_binary():
    for sample in [b"", b"a", b"abracadabra abracadabra!", bytes(range(256)) * 2]:
        toks = lz77_compress(sample, window_size=256, lookahead=32)
        assert lz77_decompress(toks) == sample


def test_overlapping_rle_copy():
    # Direct decompression of overlapping RLE token: 'A' then copy dist=1, len=9 -> 10 'A's
    out = lz77_decompress([(0, 0, 65), (1, 9, 66)])
    assert out == b"A" * 10 + b"B"
    # Multi-byte overlap: 'AB' then dist=2, len=5 -> 'ABABABA'
    assert lz77_decompress([(0, 0, 65), (0, 0, 66), (2, 5, None)]) == b"ABABABA"


def test_compression_ratio():
    data = b"ABCD" * 200
    toks = lz77_compress(data, window_size=1024, lookahead=64)
    assert lz77_decompress(toks) == data
    assert len(toks) < 25


def test_invalid_tokens_rejected():
    with pytest.raises(ValueError):
        lz77_decompress([(1, 2, None)])  # dist > len(out)
    with pytest.raises(ValueError):
        lz77_decompress([(0, 3, None)])  # length > 0 with dist == 0
    with pytest.raises(ValueError):
        lz77_decompress([(0, 0, 300)])   # invalid byte
    for token in [(-1, 0, 1), (1, -1, 2), (2, 1, None), (0, 0, -1)]:
        with pytest.raises(ValueError):
            lz77_decompress([(0, 0, 65), token])
