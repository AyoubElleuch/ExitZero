from collections import Counter
import heapq


def _build_lengths(counts: Counter) -> dict[int, int]:
    if len(counts) == 1:
        sym = next(iter(counts))
        return {sym: 1}
    heap: list[tuple[int, int, object]] = []
    uid = 0
    for sym, freq in sorted(counts.items()):
        heapq.heappush(heap, (freq, uid, sym))
        uid += 1
    while len(heap) > 1:
        f1, _, n1 = heapq.heappop(heap)
        f2, _, n2 = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, uid, (n1, n2)))
        uid += 1
    lengths: dict[int, int] = {}

    def walk(node: object, depth: int) -> None:
        if isinstance(node, int):
            lengths[node] = depth
        else:
            left, right = node  # type: ignore[misc]
            walk(left, depth + 1)
            walk(right, depth + 1)

    walk(heap[0][2], 0)
    return lengths


def _canonical_codes(lengths: dict[int, int]) -> dict[int, tuple[int, int]]:
    ordered = sorted(lengths.items(), key=lambda x: (x[1], x[0]))
    codes: dict[int, tuple[int, int]] = {}
    code = 0
    prev_len = 0
    for sym, ln in ordered:
        code <<= ln - prev_len
        codes[sym] = (code, ln)
        code += 1
        prev_len = ln
    return codes


def huffman_encode(data: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return b"HF01" + (0).to_bytes(4, "big")
    counts = Counter(data)
    lengths = _build_lengths(counts)
    codes = _canonical_codes(lengths)

    out = bytearray(b"HF01")
    out.extend(n.to_bytes(4, "big"))
    out.extend(len(lengths).to_bytes(2, "big"))
    for sym in sorted(lengths):
        out.append(sym)
        out.append(lengths[sym])

    acc = 0
    nbits = 0
    for b in data:
        c, ln = codes[b]
        acc = (acc << ln) | c
        nbits += ln
        while nbits >= 8:
            nbits -= 8
            out.append((acc >> nbits) & 0xFF)
    if nbits > 0:
        out.append((acc << (8 - nbits)) & 0xFF)
    return bytes(out)


def huffman_decode(blob: bytes) -> bytes:
    if len(blob) < 8 or blob[:4] != b"HF01":
        raise ValueError("Invalid header")
    n = int.from_bytes(blob[4:8], "big")
    if n == 0:
        if len(blob) != 8:
            raise ValueError("Trailing bytes on empty stream")
        return b""
    if len(blob) < 10:
        raise ValueError("Truncated table header")
    num_syms = int.from_bytes(blob[8:10], "big")
    pos = 10
    if num_syms == 0 or pos + num_syms * 2 > len(blob):
        raise ValueError("Truncated symbol table")
    lengths: dict[int, int] = {}
    for _ in range(num_syms):
        sym = blob[pos]
        ln = blob[pos + 1]
        if ln == 0 or ln > 64:
            raise ValueError("Invalid code length")
        lengths[sym] = ln
        pos += 2

    codes = _canonical_codes(lengths)
    # Build decode trie
    root: dict[int, object] = {}
    for sym, (c, ln) in codes.items():
        cur = root
        for shift in range(ln - 1, -1, -1):
            bit = (c >> shift) & 1
            if shift == 0:
                if bit in cur:
                    raise ValueError("Prefix collision")
                cur[bit] = sym
            else:
                nxt = cur.get(bit)
                if nxt is None:
                    nxt = {}
                    cur[bit] = nxt
                elif not isinstance(nxt, dict):
                    raise ValueError("Prefix collision")
                cur = nxt

    out = bytearray()
    cur = root
    for byte in blob[pos:]:
        for shift in range(7, -1, -1):
            bit = (byte >> shift) & 1
            nxt = cur.get(bit)
            if nxt is None:
                raise ValueError("Invalid bitstream")
            if isinstance(nxt, int):
                out.append(nxt)
                cur = root
                if len(out) == n:
                    return bytes(out)
            else:
                cur = nxt  # type: ignore[assignment]
    if len(out) != n:
        raise ValueError("Truncated bitstream")
    return bytes(out)
