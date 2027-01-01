import pytest
from solution import der_encode, der_decode


def test_integers_and_booleans_canonical():
    for v in [0, 1, 127, 128, -1, -128, -129, 2**100 - 1, -(2**100)]:
        b = der_encode(("INT", v))
        assert der_decode(b) == ("INT", v)
    assert der_encode(("INT", 128)) == b"\x02\x02\x00\x80"
    assert der_encode(("INT", -128)) == b"\x02\x01\x80"
    assert der_encode(("BOOL", True)) == b"\x01\x01\xff"


def test_oid_and_nested_seq_set_sorting():
    for oid, encoded in [
        ("2.47", b"\x06\x01\x7f"),
        ("2.48", b"\x06\x02\x81\x00"),
        ("2.999.3", b"\x06\x03\x88\x37\x03"),
    ]:
        assert der_encode(("OID", oid)) == encoded
        assert der_decode(encoded) == ("OID", oid)
    tree = (
        "SEQ",
        [
            ("OID", "1.2.840.113549.1.1.1"),
            ("NULL", None),
            ("SET", [("UTF8", "zeta"), ("INT", 5), ("UTF8", "alpha")]),
        ],
    )
    blob = der_encode(tree)
    dec = der_decode(blob)
    assert dec[0] == "SEQ"
    assert dec[1][0] == ("OID", "1.2.840.113549.1.1.1")
    # SET must be sorted by encoded bytes: INT(0x02) < UTF8 len 4 "zeta" (0x0c 0x04) < UTF8 len 5 "alpha" (0x0c 0x05)
    assert dec[1][2] == ("SET", [("INT", 5), ("UTF8", "zeta"), ("UTF8", "alpha")])


def test_long_length_encoding():
    payload = b"X" * 300
    blob = der_encode(("OCTET", payload))
    assert blob[:4] == b"\x04\x82\x01\x2c"
    assert der_decode(blob) == ("OCTET", payload)


def test_rejects_non_canonical_ber():
    for bad in [
        b"\x06\x01\x81",        # truncated first subidentifier
        b"\x06\x02\x80\x01",  # non-minimal first subidentifier
        b"\x01\x01\x01",        # non-0xFF True
        b"\x02\x02\x00\x05",  # non-minimal positive int
        b"\x02\x02\xff\x80",  # non-minimal negative int
        b"\x04\x81\x02ab",     # non-minimal long length
        b"\x30\x80\x00\x00",  # indefinite length
        b"\x05\x00\x00",       # trailing byte
    ]:
        with pytest.raises(ValueError):
            der_decode(bad)
