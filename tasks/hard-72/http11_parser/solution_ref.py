class HttpRequestParser:
    def __init__(self) -> None:
        self._buf = bytearray()
        self._state = "HEAD"
        self._method = ""
        self._target = ""
        self._version = ""
        self._headers: dict[str, str] = {}
        self._content_len = 0
        self._chunked = False
        self._body = bytearray()

    def _reset(self) -> None:
        self._state = "HEAD"
        self._method = ""
        self._target = ""
        self._version = ""
        self._headers = {}
        self._content_len = 0
        self._chunked = False
        self._body = bytearray()

    def feed(self, data: bytes) -> list[dict]:
        self._buf.extend(data)
        out: list[dict] = []
        while True:
            if self._state == "HEAD":
                idx = self._buf.find(b"\r\n\r\n")
                if idx == -1:
                    break
                head_bytes = bytes(self._buf[:idx])
                del self._buf[: idx + 4]
                lines = head_bytes.decode("latin-1").split("\r\n")
                if not lines:
                    raise ValueError("Empty request")
                req_parts = lines[0].split(" ")
                if len(req_parts) != 3 or not req_parts[2].startswith("HTTP/"):
                    raise ValueError("Malformed request line")
                self._method, self._target, self._version = req_parts
                self._headers = {}
                for hline in lines[1:]:
                    if ":" not in hline:
                        raise ValueError("Malformed header")
                    k, v = hline.split(":", 1)
                    kl = k.strip().lower()
                    vs = v.strip()
                    if kl in self._headers:
                        self._headers[kl] = self._headers[kl] + ", " + vs
                    else:
                        self._headers[kl] = vs
                has_te = "transfer-encoding" in self._headers
                has_cl = "content-length" in self._headers
                if has_te and has_cl:
                    raise ValueError("Both Transfer-Encoding and Content-Length present")
                if has_te:
                    if "chunked" not in self._headers["transfer-encoding"].lower():
                        raise ValueError("Unsupported Transfer-Encoding")
                    self._chunked = True
                    self._state = "CHUNK_SIZE"
                elif has_cl:
                    try:
                        cl = int(self._headers["content-length"])
                    except ValueError:
                        raise ValueError("Invalid Content-Length")
                    if cl < 0:
                        raise ValueError("Negative Content-Length")
                    self._content_len = cl
                    self._state = "BODY_CL"
                else:
                    out.append(self._finish())
            elif self._state == "BODY_CL":
                if len(self._buf) < self._content_len:
                    break
                self._body.extend(self._buf[: self._content_len])
                del self._buf[: self._content_len]
                out.append(self._finish())
            elif self._state == "CHUNK_SIZE":
                idx = self._buf.find(b"\r\n")
                if idx == -1:
                    break
                size_line = bytes(self._buf[:idx]).decode("latin-1").split(";", 1)[0].strip()
                del self._buf[: idx + 2]
                try:
                    csize = int(size_line, 16)
                except ValueError:
                    raise ValueError("Invalid chunk size")
                if csize < 0:
                    raise ValueError("Negative chunk size")
                if csize == 0:
                    self._state = "TRAILERS"
                else:
                    self._content_len = csize
                    self._state = "CHUNK_DATA"
            elif self._state == "CHUNK_DATA":
                if len(self._buf) < self._content_len + 2:
                    break
                if self._buf[self._content_len : self._content_len + 2] != b"\r\n":
                    raise ValueError("Missing CRLF after chunk data")
                self._body.extend(self._buf[: self._content_len])
                del self._buf[: self._content_len + 2]
                self._state = "CHUNK_SIZE"
            elif self._state == "TRAILERS":
                if self._buf.startswith(b"\r\n"):
                    del self._buf[:2]
                    out.append(self._finish())
                else:
                    idx = self._buf.find(b"\r\n\r\n")
                    if idx == -1:
                        break
                    del self._buf[: idx + 4]
                    out.append(self._finish())
        return out

    def _finish(self) -> dict:
        res = {
            "method": self._method,
            "target": self._target,
            "version": self._version,
            "headers": dict(self._headers),
            "body": bytes(self._body),
        }
        self._reset()
        return res
