def lz77_compress(
    data: bytes, window_size: int = 4096, lookahead: int = 64
) -> list[tuple[int, int, int | None]]:
    if window_size <= 0 or lookahead <= 0:
        raise ValueError("window_size and lookahead must be > 0")
    n = len(data)
    i = 0
    tokens: list[tuple[int, int, int | None]] = []
    while i < n:
        win_start = max(0, i - window_size)
        best_dist = 0
        best_len = 0
        max_len = min(lookahead, n - i)
        # Search window for longest match (including overlapping RLE)
        for j in range(win_start, i):
            if data[j] != data[i]:
                continue
            dist = i - j
            cur_len = 1
            while cur_len < max_len and data[j + (cur_len % dist)] == data[i + cur_len]:
                cur_len += 1
            if cur_len > best_len:
                best_len = cur_len
                best_dist = dist
                if best_len == max_len:
                    break
        next_pos = i + best_len
        next_byte = data[next_pos] if next_pos < n else None
        tokens.append((best_dist, best_len, next_byte))
        i = next_pos + (1 if next_byte is not None else 0)
    return tokens


def lz77_decompress(tokens: list[tuple[int, int, int | None]]) -> bytes:
    out = bytearray()
    for dist, length, next_byte in tokens:
        if dist < 0 or length < 0:
            raise ValueError("Negative distance or length")
        if length > 0:
            if dist == 0 or dist > len(out):
                raise ValueError("Invalid backreference distance")
            for _ in range(length):
                out.append(out[-dist])
        if next_byte is not None:
            if not (0 <= next_byte <= 255):
                raise ValueError("Invalid byte")
            out.append(next_byte)
    return bytes(out)
