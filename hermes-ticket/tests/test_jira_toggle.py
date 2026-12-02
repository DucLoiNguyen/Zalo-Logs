"""Test jira_toggle.py: bật/tắt mọi site hoặc một site, status từng site, --from-now riêng từng site. Chỉ dùng tệp tạm."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import jira_toggle as jt  # noqa: E402

CFG = """{
  "staff": {"a": {"name": "A", "jira": "acc-1"}},
  "jira": {
    "enabled": true,
    "base_url": "https://main.example",
    "start": "2026-11-16T11:01+07:00",
    "labels": {"enabled": "nhan"},
    "backup_grace_minutes": 5
  },
  "jira_sites": {
    "csa": {"enabled": true, "base_url": "https://csa.example", "start": "2026-11-16T14:52+07:00", "mode": "task"},
    "khac": {"enabled": false, "base_url": "https://khac.example"}
  },
  "groups": {}
}
"""


class JiraToggleTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.f = Path(self.d.name) / "cs_config.json"
        self.f.write_text(CFG, encoding="utf-8")
        self._old = os.environ.get("JIRA_TOGGLE_FILES")
        os.environ["JIRA_TOGGLE_FILES"] = str(self.f) + os.pathsep + str(Path(self.d.name) / "khong-co.json")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("JIRA_TOGGLE_FILES", None)
        else:
            os.environ["JIRA_TOGGLE_FILES"] = self._old
        self.d.cleanup()

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = jt.main(list(argv))
        return rc, out.getvalue()

    def cfg(self):
        return json.loads(self.f.read_text(encoding="utf-8"))

    def test_off_tat_moi_site(self):
        rc, out = self.run_cli("off")
        self.assertEqual(rc, 0)
        c = self.cfg()
        self.assertFalse(c["jira"]["enabled"])
        self.assertFalse(c["jira_sites"]["csa"]["enabled"])
        self.assertFalse(c["jira_sites"]["khac"]["enabled"])
        for s in ("main:", "csa:", "khac:"):
            self.assertIn(s, out)

    def test_on_bat_moi_site_va_giu_nguyen_phan_con_lai(self):
        self.run_cli("off")
        self.run_cli("on")
        c = self.cfg()
        self.assertTrue(c["jira"]["enabled"] and c["jira_sites"]["csa"]["enabled"] and c["jira_sites"]["khac"]["enabled"])
        self.assertEqual(c["jira"]["labels"], {"enabled": "nhan"})            # khoá lồng nhau trùng tên không bị đụng
        self.assertEqual(c["jira"]["start"], "2026-11-16T11:01+07:00")        # không --from-now: giữ mốc
        self.assertEqual(c["jira_sites"]["csa"]["start"], "2026-11-16T14:52+07:00")
        self.assertEqual(c["staff"]["a"]["jira"], "acc-1")
        self.f.write_text(self.f.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.f.read_text(encoding="utf-8").count("\n"), CFG.count("\n"))   # định dạng giữ nguyên

    def test_status_in_tung_site_va_khong_ghi(self):
        rc, out = self.run_cli("status")
        self.assertEqual(rc, 0)
        self.assertIn("main: BẬT", out)
        self.assertIn("csa: BẬT", out)
        self.assertIn("khac: TẮT", out)
        self.assertIn("2026-11-16T14:52+07:00", out)
        self.assertEqual(self.f.read_text(encoding="utf-8"), CFG)
        self.assertEqual(self.run_cli()[0], 0)                                # không đối số = status

    def test_site_chi_doi_mot_site(self):
        self.run_cli("off", "--site", "csa")
        c = self.cfg()
        self.assertFalse(c["jira_sites"]["csa"]["enabled"])
        self.assertTrue(c["jira"]["enabled"])
        self.assertFalse(c["jira_sites"]["khac"]["enabled"])                  # vốn đã tắt, không đổi
        self.run_cli("off", "--site", "main")
        self.assertFalse(self.cfg()["jira"]["enabled"])
        self.run_cli("on", "--site", "khac")
        self.assertTrue(self.cfg()["jira_sites"]["khac"]["enabled"])
        self.assertFalse(self.cfg()["jira"]["enabled"])

    def test_site_la_bao_loi_va_khong_ghi(self):
        rc, out = self.run_cli("off", "--site", "khong-ton-tai")
        self.assertEqual(rc, 2)
        self.assertIn("khong-ton-tai", out)
        self.assertEqual(self.f.read_text(encoding="utf-8"), CFG)

    def test_from_now_dat_moc_rieng_tung_site(self):
        self.run_cli("on", "--from-now")
        c = self.cfg()
        new = c["jira"]["start"]
        self.assertNotEqual(new, "2026-11-16T11:01+07:00")
        self.assertTrue(new.endswith("+07:00"))
        self.assertEqual(c["jira_sites"]["csa"]["start"], new)                # site có "start" nhận mốc mới
        self.assertNotIn("start", c["jira_sites"]["khac"])                    # site không có "start": không tự thêm
        self.assertEqual(c["jira"]["labels"], {"enabled": "nhan"})

    def test_from_now_chi_mot_site(self):
        self.run_cli("on", "--from-now", "--site", "csa")
        c = self.cfg()
        self.assertEqual(c["jira"]["start"], "2026-11-16T11:01+07:00")        # site chính giữ mốc cũ
        self.assertNotEqual(c["jira_sites"]["csa"]["start"], "2026-11-16T14:52+07:00")

    def test_attach_tat_chi_site_csa_va_status_hien_thi(self):
        rc, _ = self.run_cli("attach", "off", "--site", "csa")
        self.assertEqual(rc, 0)
        c = self.cfg()
        self.assertIs(c["jira_sites"]["csa"]["attach_files"], False)
        self.assertNotIn("attach_files", c["jira"])                           # site chính không đổi (mặc định bật)
        self.assertTrue(c["jira"]["enabled"] and c["jira_sites"]["csa"]["enabled"])   # không đụng enabled
        out = self.run_cli("status")[1]
        self.assertIn("main: BẬT | đính kèm tệp: BẬT", out)
        self.assertIn("csa: BẬT | đính kèm tệp: TẮT", out)
        self.run_cli("attach", "on", "--site", "csa")                         # sửa tại chỗ khi khoá đã có
        self.assertIs(self.cfg()["jira_sites"]["csa"]["attach_files"], True)
        self.assertEqual(self.cfg()["jira_sites"]["csa"]["start"], "2026-11-16T14:52+07:00")

    def test_attach_khong_site_ap_moi_site_va_lenh_sai(self):
        self.run_cli("attach", "off")
        c = self.cfg()
        self.assertTrue(all(b["attach_files"] is False for b in (c["jira"], c["jira_sites"]["csa"], c["jira_sites"]["khac"])))
        self.assertEqual(self.run_cli("attach")[0], 2)
        self.assertEqual(self.run_cli("attach", "status")[0], 2)

    def test_off_khong_dung_from_now_va_lenh_sai(self):
        self.assertEqual(self.run_cli("off", "--from-now")[0], 0)
        self.assertEqual(self.cfg()["jira"]["start"], "2026-11-16T11:01+07:00")
        self.assertEqual(self.run_cli("bat-lung-tung")[0], 2)
        self.assertEqual(self.run_cli("off", "--site")[0], 2)


if __name__ == "__main__":
    unittest.main()
