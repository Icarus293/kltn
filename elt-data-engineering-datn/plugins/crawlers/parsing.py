"""Hàm trích xuất dữ liệu nhúng trong HTML, dùng chung cho các adapter."""

import json
import re

_FLIGHT_RE = re.compile(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', re.S)
_LD_RE = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S)
_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
DECODER = json.JSONDecoder()


def extract_flight(html: str) -> str:
    """Ghép các khối `self.__next_f.push([1, "..."])` của Next.js App Router thành một chuỗi."""
    parts = []
    for m in _FLIGHT_RE.finditer(html):
        try:
            parts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def extract_next_data(html: str) -> dict | None:
    """Đọc khối `<script id="__NEXT_DATA__">` của Next.js Pages Router."""
    m = _NEXT_DATA_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def extract_ld_json(html: str) -> list[dict]:
    """Đọc mọi khối JSON-LD (schema.org) trong trang."""
    out = []
    for blob in _LD_RE.findall(html):
        try:
            data = json.loads(blob)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        out.extend(x for x in items if isinstance(x, dict))
    return out


def json_arrays_after(text: str, key: str) -> list[list]:
    """Mọi mảng JSON đứng sau `"key":[` trong chuỗi (dùng cho dữ liệu nhúng của Next.js)."""
    arrays = []
    for m in re.finditer(rf'"{re.escape(key)}":\[', text):
        try:
            arr, _ = DECODER.raw_decode(text, m.end() - 1)
        except json.JSONDecodeError:
            continue
        if isinstance(arr, list):
            arrays.append(arr)
    return arrays
