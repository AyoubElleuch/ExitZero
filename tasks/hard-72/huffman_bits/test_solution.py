import pytest
from solution import huffman_encode, huffman_decode


def test_empty_and_single_symbol():
    assert huffman_decode(huffman_encode(b"")) == b""
    single = b"Z" * 120
    enc = huffman_encode(single)
    assert huffman_decode(enc) == single
    assert len(enc) < 40


def test_skewed_compression_ratio():
    data = b"A" * 500 + b"B" * 200 + b"C" * 50 + b"D" * 10
    enc = huffman_encode(data)
    assert huffman_decode(enc) == data
    assert len(enc) < len(data) * 0.4


def test_all_256_bytes_roundtrip():
    data = bytes(range(256)) * 3 + b"\x00" * 50
    enc = huffman_encode(data)
    assert huffman_decode(enc) == data


def test_corrupted_blob_rejected():
    with pytest.raises(ValueError):
        huffman_decode(b"BAD")
    enc = huffman_encode(b"hello world" * 10)
    with pytest.raises(ValueError):
        huffman_decode(enc[:12])
    with pytest.raises(ValueError):
        huffman_decode(enc[:-1])
