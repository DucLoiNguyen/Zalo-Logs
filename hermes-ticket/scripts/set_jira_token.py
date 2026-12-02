#!/usr/bin/env python3
"""Thay API token Jira trong .env của profile Hermes mà KHÔNG hiện/ghi token ra màn hình hay log.

  python3 set_jira_token.py main     # site chính: khoá JIRA_API_TOKEN (email JIRA_EMAIL)
  python3 set_jira_token.py csa      # site phụ:   khoá JIRA_CSA_API_TOKEN (email JIRA_CSA_EMAIL)

Chạy tay trong WSL: nhập token ở dấu nhắc ẩn (getpass). Script sao lưu .env (`.env.bak-<thời điểm>`), thay đúng một dòng, giữ nguyên
phần còn lại và quyền tệp, rồi gọi thử /myself và chỉ in mã HTTP (200 = token dùng được). Cron Jira đọc lại .env ở lượt 5 phút kế tiếp.
Biến môi trường HERMES_ENV thay đường dẫn .env (dùng cho test); JIRA_TOKEN_SKIP_CHECK=1 bỏ bước gọi thử.
"""
import base64
import getpass
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PROFILE = Path("/home/posei/.hermes/profiles/ticket")
ENV = Path(os.environ.get("HERMES_ENV") or PROFILE / ".env")
CFG = PROFILE / "zalo-tickets" / "cs_config.json"


def names(site: str) -> tuple[str, str]:
    return ("JIRA_EMAIL", "JIRA_API_TOKEN") if site == "main" else (f"JIRA_{site.upper()}_EMAIL", f"JIRA_{site.upper()}_API_TOKEN")


def replace_line(text: str, key: str, value: str) -> str:
    """Thay dòng KEY=... (giữ kiểu ngoặc kép nếu dòng cũ có); chưa có thì thêm cuối tệp."""
    out, done = [], False
    for ln in text.split("\n"):
        m = re.match(rf"^(\s*{re.escape(key)}\s*=\s*)(['\"]?)", ln)
        if m and not done:
            q = m.group(2)
            out.append(f"{m.group(1)}{q}{value}{q}")
            done = True
        else:
            out.append(ln)
    if not done:
        if out and out[-1] == "":
            out.insert(len(out) - 1, f"{key}={value}")
        else:
            out.append(f"{key}={value}")
    return "\n".join(out)


def read_var(text: str, key: str) -> str | None:
    m = re.search(rf"^\s*{re.escape(key)}\s*=\s*(.*)$", text, re.M)
    return m.group(1).strip().strip("'\"") if m else None


def check(base: str, email: str, token: str) -> object:
    auth = base64.b64encode(f"{email}:{token}".encode()).decode()
    req = urllib.request.Request(base.rstrip("/") + "/rest/api/3/myself", headers={"Accept": "application/json", "Authorization": f"Basic {auth}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001
        return f"không gọi được ({type(e).__name__})"


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]+", argv[0]):
        print(__doc__)
        return 2
    site = argv[0]
    ek, tk = names(site)
    if not ENV.is_file():
        print(f"không thấy {ENV}")
        return 2
    token = getpass.getpass(f"Dán token mới cho site '{site}' (không hiện khi gõ): ").strip()
    if len(token) < 20 or re.search(r"\s", token):
        print("token có vẻ sai (quá ngắn hoặc có khoảng trắng), không ghi gì.")
        return 2
    text = ENV.read_text(encoding="utf-8")
    bak = ENV.with_name(f"{ENV.name}.bak-{int(time.time())}")
    shutil.copy2(ENV, bak)
    ENV.write_text(replace_line(text, tk, token), encoding="utf-8")   # ghi tại chỗ: giữ quyền tệp
    print(f"Đã thay {tk} trong {ENV} (sao lưu: {bak.name}).")
    if os.environ.get("JIRA_TOKEN_SKIP_CHECK") == "1":
        return 0
    email = read_var(text, ek)
    try:
        d = json.loads(CFG.read_text(encoding="utf-8"))
        base = d["jira"]["base_url"] if site == "main" else d["jira_sites"][site]["base_url"]
    except Exception:  # noqa: BLE001
        base = None
    if not email or not base:
        print("không đủ email/base_url để gọi thử; bỏ qua bước kiểm tra.")
        return 0
    code = check(base, email, token)
    print(f"Gọi thử /myself: {code}" + ("  => token dùng được." if code == 200 else "  => CHƯA dùng được, xem lại token/email/quyền."))
    return 0 if code == 200 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
