#!/usr/bin/env python3
"""Bật/tắt đẩy ticket lên Jira (khoá enabled của khối "jira" và của từng site trong "jira_sites" ở cs_config.json).

  jira_toggle.py status [--site <tên>]
  jira_toggle.py off [--site <tên>]
  jira_toggle.py on [--from-now] [--site <tên>]
  jira_toggle.py attach on|off [--site <tên>]   # bật/tắt đính kèm tệp vào task (khoá attach_files, mặc định bật)

Mặc định áp lên MỌI site: site chính (khối "jira", gọi là `main`) và mọi khoá trong "jira_sites". `--site <tên>` chỉ đổi một site
(`main` = site chính). `--from-now`: đặt lại `start` = bây giờ ở từng site được bật (mỗi site có mốc riêng), để KHÔNG đẩy dồn ticket
tạo trong lúc tắt.

Sửa cả bản chạy thật (profile) lẫn bản trong repo; chỉ đổi đúng 2 khoá `enabled`/`start` của khối được chọn, giữ nguyên phần còn lại.
Job cron zalo-ticket-jira đọc cấu hình mỗi 5 phút nên có hiệu lực ở lượt kế tiếp, không cần khởi động lại.
Biến môi trường JIRA_TOGGLE_FILES (các đường dẫn cách nhau bằng dấu `os.pathsep`) thay danh sách tệp, dùng cho test.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAIN = "main"
FILES = [
    Path("/home/posei/.hermes/profiles/ticket/zalo-tickets/cs_config.json"),
    Path("/mnt/d/zalo-logger/hermes-ticket/config/cs_config.json"),
]


def _files() -> list[Path]:
    env = os.environ.get("JIRA_TOGGLE_FILES")
    return [Path(p) for p in env.split(os.pathsep) if p] if env else FILES


def _skip_string(t: str, i: int) -> int:
    """i trỏ vào dấu " mở chuỗi; trả về vị trí ngay sau dấu " đóng."""
    i += 1
    while t[i] != '"':
        i += 2 if t[i] == "\\" else 1
    return i + 1


def _find_key(t: str, key: str, lo: int, hi: int) -> int | None:
    """Vị trí của khoá `key` ở độ sâu 1 (con trực tiếp của đối tượng t[lo:hi]); None nếu không có."""
    depth, i = 0, lo
    while i < hi:
        c = t[i]
        if c == '"':
            j = _skip_string(t, i)
            if depth == 1 and t[i + 1:j - 1] == key and t[j:hi].lstrip().startswith(":"):
                return i
            i = j
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
        i += 1
    return None


def _span(t: str, open_at: int) -> int:
    """open_at trỏ vào `{`; trả về vị trí ngay sau `}` khớp."""
    depth, i = 0, open_at
    while True:
        c = t[i]
        if c == '"':
            i = _skip_string(t, i)
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1


def _obj(t: str, key: str, lo: int, hi: int) -> tuple[int, int] | None:
    """Đoạn [đầu `{`, sau `}`) của đối tượng nằm dưới khoá `key` (độ sâu 1 của t[lo:hi])."""
    k = _find_key(t, key, lo, hi)
    if k is None:
        return None
    j = t.index(":", _skip_string(t, k)) + 1
    while t[j].isspace():
        j += 1
    return (j, _span(t, j)) if t[j] == "{" else None


def block(text: str, site: str) -> tuple[int, int] | None:
    """Đoạn của khối cấu hình site: `main` = "jira", còn lại = "jira_sites"."<site>"."""
    top = (text.index("{"), len(text))
    if site == MAIN:
        return _obj(text, "jira", *top)
    sites = _obj(text, "jira_sites", *top)
    return _obj(text, site, *sites) if sites else None


def site_names(text: str) -> list[str]:
    """Tên các site: `main` (nếu có khối "jira") + các khoá trong "jira_sites"."""
    names = [MAIN] if block(text, MAIN) else []
    d = json.loads(text).get("jira_sites")
    return names + (list(d) if isinstance(d, dict) else [])


def set_keys(text: str, site: str, enabled: bool, start: str | None) -> str:
    """Sửa tại chỗ trong khối của `site` để giữ nguyên định dạng tệp. Chỉ đụng khoá ở độ sâu 1 của khối."""
    b = block(text, site)
    if not b:
        raise SystemExit(f'không thấy khối của site "{site}" trong cấu hình')
    for key, val in (("enabled", str(enabled).lower()), ("start", json.dumps(start) if start else None)):
        if val is None:
            continue
        b = block(text, site)  # vị trí đổi sau mỗi lần thay
        k = _find_key(text, key, *b)
        if k is None:
            if key == "enabled":
                raise SystemExit(f'site "{site}": khối không có khoá "enabled"')
            print(f'  (site "{site}" không có khoá "start": bỏ qua --from-now)')
            continue
        v0 = text.index(":", _skip_string(text, k)) + 1
        while text[v0].isspace():
            v0 += 1
        v1 = _skip_string(text, v0) if text[v0] == '"' else v0 + re.match(r"[^,}\s]+", text[v0:]).end()
        text = text[:v0] + val + text[v1:]
    return text


def set_attach(text: str, site: str, on: bool) -> str:
    """Đặt khoá `attach_files` của khối site (thêm vào đầu khối nếu chưa có), giữ nguyên định dạng."""
    b = block(text, site)
    if not b:
        raise SystemExit(f'không thấy khối của site "{site}" trong cấu hình')
    val = str(on).lower()
    k = _find_key(text, "attach_files", *b)
    if k is None:
        m = re.match(r"\{(\s*)", text[b[0]:])
        gap = m.group(1) if "\n" in m.group(1) else " "
        return text[:b[0] + 1] + f'{gap}"attach_files": {val},' + text[b[0] + 1:]
    v0 = text.index(":", _skip_string(text, k)) + 1
    while text[v0].isspace():
        v0 += 1
    return text[:v0] + val + text[v0 + re.match(r"[^,}\s]+", text[v0:]).end():]


def conf(text: str, site: str) -> dict:
    d = json.loads(text)
    return d.get("jira", {}) if site == MAIN else d.get("jira_sites", {}).get(site, {})


def line(site: str, jc: dict, p: Path) -> str:
    return (f"{site}: {'BẬT' if jc.get('enabled') else 'TẮT'} | đính kèm tệp: {'BẬT' if jc.get('attach_files', True) else 'TẮT'}"
            f" | mốc start={jc.get('start')} | {p}")


def main(argv: list[str] | None = None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    only = None
    if "--site" in a:
        i = a.index("--site")
        if i + 1 >= len(a):
            print(__doc__)
            return 2
        only = a[i + 1]
        del a[i:i + 2]
    attach = bool(a) and a[0] == "attach"
    if attach:
        if len(a) != 2 or a[1] not in ("on", "off"):
            print(__doc__)
            return 2
        a = a[1:]
    cmd = a[0] if a else "status"
    if cmd not in ("on", "off", "status") or any(x not in ("--from-now", cmd) for x in a):
        print(__doc__)
        return 2
    from_now = "--from-now" in a
    start = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="minutes") if cmd == "on" and from_now else None
    for p in _files():
        if not p.exists():
            print(f"bỏ qua (không có): {p}")
            continue
        text = p.read_text(encoding="utf-8")
        names = site_names(text)
        if only and only not in names:
            print(f'không có site "{only}" trong {p} (có: {", ".join(names) or "không"})')
            return 2
        for s in [only] if only else names:
            if attach:
                text = set_attach(text, s, cmd == "on")
                json.loads(text)
            elif cmd != "status":
                text = set_keys(text, s, cmd == "on", start)
                json.loads(text)  # còn là JSON hợp lệ trước khi ghi
            print(line(s, conf(text, s), p))
        if cmd != "status" or attach:
            p.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
