def _enc_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _dec_len(data: bytes, pos: int) -> tuple[int, int]:
    if pos >= len(data):
        raise ValueError("Truncated length")
    first = data[pos]
    pos += 1
    if first < 0x80:
        return first, pos
    if first == 0x80:
        raise ValueError("Indefinite length forbidden in DER")
    nbytes = first & 0x7F
    if pos + nbytes > len(data):
        raise ValueError("Truncated long length")
    if data[pos] == 0:
        raise ValueError("Non-minimal length leading zero")
    val = int.from_bytes(data[pos : pos + nbytes], "big")
    if val < 0x80:
        raise ValueError("Non-minimal long-form length")
    return val, pos + nbytes


def _enc_int(val: int) -> bytes:
    if val == 0:
        return b"\x00"
    if val > 0:
        nbytes = (val.bit_length() + 8) // 8
        return val.to_bytes(nbytes, "big", signed=True)
    # Negative minimal two's complement
    nbytes = (val.bit_length() + 8) // 8
    raw = val.to_bytes(nbytes, "big", signed=True)
    while len(raw) > 1 and raw[0] == 0xFF and (raw[1] & 0x80):
        raw = raw[1:]
    return raw


def _enc_oid(oid: str) -> bytes:
    arcs = [int(x) for x in oid.split(".")]
    if len(arcs) < 2 or arcs[0] not in (0, 1, 2) or (arcs[0] < 2 and arcs[1] >= 40):
        raise ValueError("Invalid OID")
    if arcs[1] < 0:
        raise ValueError("Negative OID arc")
    out = bytearray()
    # The combined first two arcs are one base-128 value, not one octet.
    for arc in [arcs[0] * 40 + arcs[1], *arcs[2:]]:
        if arc < 0:
            raise ValueError("Negative OID arc")
        if arc == 0:
            out.append(0)
            continue
        chunks = []
        v = arc
        while v:
            chunks.append(v & 0x7F)
            v >>= 7
        chunks.reverse()
        for i, c in enumerate(chunks):
            out.append(c | (0x80 if i < len(chunks) - 1 else 0))
    return bytes(out)


def _dec_oid(body: bytes) -> str:
    if not body:
        raise ValueError("Empty OID")
    arcs = []
    i = 0
    while i < len(body):
        if body[i] == 0x80:
            raise ValueError("Non-minimal OID subidentifier")
        val = 0
        while True:
            if i >= len(body):
                raise ValueError("Truncated OID")
            b = body[i]
            i += 1
            val = (val << 7) | (b & 0x7F)
            if not (b & 0x80):
                break
        if not arcs:
            first = min(2, val // 40)
            arcs.extend([first, val - 40 * first])
        else:
            arcs.append(val)
    return ".".join(str(x) for x in arcs)


def der_encode(node: tuple) -> bytes:
    kind, val = node
    if kind == "BOOL":
        return b"\x01\x01" + (b"\xff" if val else b"\x00")
    if kind == "INT":
        body = _enc_int(int(val))
        return b"\x02" + _enc_len(len(body)) + body
    if kind == "OCTET":
        body = bytes(val)
        return b"\x04" + _enc_len(len(body)) + body
    if kind == "NULL":
        return b"\x05\x00"
    if kind == "OID":
        body = _enc_oid(str(val))
        return b"\x06" + _enc_len(len(body)) + body
    if kind == "UTF8":
        body = str(val).encode("utf-8")
        return b"\x0c" + _enc_len(len(body)) + body
    if kind == "SEQ":
        body = b"".join(der_encode(child) for child in val)
        return b"\x30" + _enc_len(len(body)) + body
    if kind == "SET":
        encoded = sorted(der_encode(child) for child in val)
        body = b"".join(encoded)
        return b"\x31" + _enc_len(len(body)) + body
    raise ValueError(f"Unknown ASN.1 kind: {kind}")


def _dec_one(data: bytes, pos: int) -> tuple[tuple, int]:
    if pos >= len(data):
        raise ValueError("Truncated TLV")
    tag = data[pos]
    ln, pos = _dec_len(data, pos + 1)
    if pos + ln > len(data):
        raise ValueError("Truncated value")
    body = data[pos : pos + ln]
    end = pos + ln
    if tag == 0x01:
        if ln != 1 or body[0] not in (0x00, 0xFF):
            raise ValueError("Non-canonical DER BOOL")
        return ("BOOL", body[0] == 0xFF), end
    if tag == 0x02:
        if ln == 0:
            raise ValueError("Empty INT")
        if ln > 1 and ((body[0] == 0x00 and not (body[1] & 0x80)) or (body[0] == 0xFF and (body[1] & 0x80))):
            raise ValueError("Non-minimal DER INT")
        return ("INT", int.from_bytes(body, "big", signed=True)), end
    if tag == 0x04:
        return ("OCTET", body), end
    if tag == 0x05:
        if ln != 0:
            raise ValueError("Non-empty NULL")
        return ("NULL", None), end
    if tag == 0x06:
        return ("OID", _dec_oid(body)), end
    if tag == 0x0C:
        return ("UTF8", body.decode("utf-8")), end
    if tag in (0x30, 0x31):
        items = []
        raw_items = []
        p = 0
        while p < len(body):
            start_p = p
            item, p = _dec_one(body, p)
            items.append(item)
            raw_items.append(body[start_p:p])
        if tag == 0x31 and raw_items != sorted(raw_items):
            raise ValueError("DER SET elements not in canonical sorted order")
        return ("SEQ" if tag == 0x30 else "SET", items), end
    raise ValueError(f"Unsupported tag: 0x{tag:02x}")


def der_decode(data: bytes) -> tuple:
    node, end = _dec_one(data, 0)
    if end != len(data):
        raise ValueError("Trailing bytes after DER object")
    return node
