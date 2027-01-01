import pytest
from solution import HttpRequestParser


def test_byte_by_byte_content_length():
    raw = b"POST /api/v1 HTTP/1.1\r\nHost: example.com\r\nContent-Length: 11\r\nX-Tag: a\r\nX-Tag: b\r\n\r\nhello world"
    p = HttpRequestParser()
    got = []
    for i in range(len(raw)):
        got.extend(p.feed(raw[i : i + 1]))
    assert len(got) == 1
    assert got[0]["method"] == "POST"
    assert got[0]["headers"]["x-tag"] == "a, b"
    assert got[0]["body"] == b"hello world"


def test_chunked_with_extensions_and_trailers():
    raw = (
        b"PUT /upload HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n"
        b"5;ext=1\r\nHello\r\n"
        b"6\r\n World\r\n"
        b"0\r\nX-Checksum: abc\r\n\r\n"
    )
    p = HttpRequestParser()
    res = p.feed(raw)
    assert len(res) == 1
    assert res[0]["body"] == b"Hello World"
    # Split across every boundary, including chunk delimiters and trailers.
    pipeline = raw + b"GET /next HTTP/1.1\r\nHost: h\r\n\r\n"
    for cut in range(1, len(pipeline)):
        parser = HttpRequestParser()
        requests = parser.feed(pipeline[:cut]) + parser.feed(pipeline[cut:])
        assert [(r["target"], r["body"]) for r in requests] == [
            ("/upload", b"Hello World"), ("/next", b"")
        ]


def test_pipelined_requests():
    raw = b"GET /a HTTP/1.1\r\nHost: h\r\n\r\nGET /b HTTP/1.1\r\nHost: h\r\n\r\n"
    res = HttpRequestParser().feed(raw)
    assert [r["target"] for r in res] == ["/a", "/b"]


def test_smuggling_and_malformed_rejected():
    smug = b"POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\nContent-Length: 5\r\n\r\n0\r\n\r\n"
    with pytest.raises(ValueError):
        HttpRequestParser().feed(smug)
    with pytest.raises(ValueError):
        HttpRequestParser().feed(b"BADLINE\r\n\r\n")
