"""Hồi quy ca "ticket cảm ơn" (lượt 09:32 UTC ngày 17/11): tin khách chỉ cảm ơn bị tạo ticket, rồi cùng một tin trả lời của nhân viên
bị hai ticket dùng làm bằng chứng nên cả hai bị hạ về open. Dữ liệu giả hoàn toàn (tên, mã tin, đơn vị đều bịa). Không gọi mạng."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from test_triage_llm import tl  # noqa: F401  (đưa thư mục scripts vào sys.path)

import triage_cover as cv  # noqa: E402

T0 = datetime(2026, 11, 10, 16, 0)


def msg(mid, who, name, text, minute):
    return {"id": mid, "role": who, "name": name, "text": text, "new": True, "when": T0 + timedelta(minutes=minute)}


def tk(anchor, ev=None, customer="Khách Alpha", unit=None, hint="resolved_in_chat"):
    t = {"request_message_id": anchor, "source_message_ids": [anchor], "status_hint": hint, "customer_name": customer, "unit": unit}
    if ev is not None:
        t["resolved_evidence_message_id"] = ev
    return t


# cấu trúc ca thật: tin cảm ơn (A, 16:04) -> yêu cầu có file (B, 16:08/16:09) -> NV trả lời đúng B (16:16)
MSGS = [
    msg("m_cam_on", "KH", "Khách Alpha", "@Nhân Viên Gamma đã nhận được rồi ạ, cảm ơn anh", 4),
    msg("m_yc", "KH", "Khách Beta", "Giúp phường Xanh tạo tài khoản nhé Ad", 8),
    msg("m_file", "KH", "Khách Beta", "[Tập tin: ds.pdf]  📎 ds.pdf (chưa tải)", 9),
    msg("m_nv", "NV", "Nhân Viên Gamma", "@Khách Beta CMC đã tạo tài khoản và gửi mail mật khẩu về email ạ", 16),
]


def run(tasks, msgs=None, ledger=None):
    out, ev = tl.validate_resolved(tasks, msgs or MSGS, ledger or {}, "g1")
    return {t["request_message_id"]: t["status_hint"] for t in out}, ev


class ThanksAckTests(unittest.TestCase):
    def test_tin_cam_on_khong_phai_tin_can_xu_ly(self):
        for text in ("đã nhận được rồi ạ, cảm ơn anh", "Xã đã nhận được tài khoản rồi, em cảm ơn", "ok em cảm ơn", "Cảm ơn anh chị nhiều",
                     "đã vào được rồi ạ"):
            self.assertIsNone(cv.needs_cover(msg("x", "KH", "Khách Alpha", text, 0)), text)

    def test_tin_co_yeu_cau_that_van_phai_phu(self):
        for text, why in (("cảm ơn anh, nhờ tạo thêm tài khoản cho phòng B", "từ khoá"),
                          ("đã nhận được rồi, nhưng không vào được hệ thống", "từ khoá"),
                          ("cảm ơn, gửi thêm danh sách [Tập tin: b.xlsx] 📎 b.xlsx", "tệp"),
                          ("cảm ơn anh, em là 0912345678", "SĐT/email")):
            self.assertEqual(cv.needs_cover(msg("x", "KH", "Khách Alpha", text, 0)), why, text)

    def test_tin_cam_on_dai_hoac_co_tep_khong_duoc_mien(self):
        self.assertFalse(cv.is_ack("cảm ơn " + "rất nhiều " * 40))
        self.assertFalse(cv.is_ack("cảm ơn 📎 a.pdf"))

    def test_kiem_tra_phu_khong_ep_tao_ticket_cho_tin_cam_on(self):
        self.assertEqual([m["id"] for m in cv.uncovered(MSGS, [])], ["m_yc", "m_file"])   # tin cảm ơn không bị coi là sót; yêu cầu thật vẫn bị


class ResolvedSharedEvidenceTests(unittest.TestCase):
    def test_hai_ticket_cung_bang_chung_chi_giu_ticket_duoc_nhac_dung_ten(self):
        st, ev = run([tk("m_cam_on", "m_nv", "Khách Alpha"), tk("m_file", "m_nv", "Khách Beta")])
        self.assertEqual(st, {"m_cam_on": "open", "m_file": "resolved_in_chat"})
        self.assertEqual([(e["anchor"], e["reason"]) for e in ev], [("m_cam_on", "mã dùng chung với ticket khác")])

    def test_ticket_tu_tro_chinh_no_bi_loai_va_khong_keo_ticket_dung(self):
        st, ev = run([tk("m_cam_on", "m_cam_on", "Khách Alpha"), tk("m_file", "m_nv", "Khách Beta")])
        self.assertEqual(st, {"m_cam_on": "open", "m_file": "resolved_in_chat"})
        self.assertEqual(ev[0]["reason"], "mã không nằm sau tin neo")

    def test_chi_mot_ticket_dung(self):
        self.assertEqual(run([tk("m_file", "m_nv", "Khách Beta")])[0], {"m_file": "resolved_in_chat"})

    def test_bang_chung_truoc_tin_neo_bi_loai(self):
        st, ev = run([tk("m_file", "m_cam_on", "Khách Beta")])
        self.assertEqual(st, {"m_file": "open"})
        self.assertEqual(ev[0]["reason"], "mã không nằm sau tin neo")

    def test_bang_chung_cung_thoi_diem_tin_neo_bi_loai(self):
        msgs = [msg("a", "KH", "Khách Beta", "xin tài khoản", 5), msg("n", "NV", "Nhân Viên Gamma", "@Khách Beta đã tạo", 5)]
        msgs[1]["when"] = msgs[0]["when"]
        self.assertEqual(run([tk("n", "n", "Khách Beta")], msgs)[0], {"n": "open"})                  # trỏ chính tin neo
        self.assertEqual(run([tk("a", "n", "Khách Beta")], msgs)[0], {"a": "resolved_in_chat"})      # NV sau KH cùng phút nhưng đứng sau: hợp lệ

    def test_bang_chung_sau_ve_thoi_gian_nhung_dung_truoc_trong_cua_so_bi_loai(self):
        msgs = [msg("n", "NV", "Nhân Viên Gamma", "@Khách Beta đã tạo", 20), msg("a", "KH", "Khách Beta", "xin tài khoản", 10)]
        self.assertEqual(run([tk("a", "n", "Khách Beta")], msgs)[0], {"a": "open"})                  # thời điểm tin NV (16:20) sau neo nhưng vị trí đứng trước

    def test_dung_chung_khong_ai_duoc_nhac_ten_thi_ca_hai_open(self):
        msgs = [*MSGS[:3], msg("m_nv2", "NV", "Nhân Viên Gamma", "CMC đã tạo tài khoản và gửi mail ạ", 17)]
        st, _ = run([tk("m_yc", "m_nv2", "Khách Beta"), tk("m_cam_on", "m_nv2", "Khách Alpha")], msgs)
        self.assertEqual(st, {"m_yc": "open", "m_cam_on": "open"})

    def test_dung_chung_moi_ticket_deu_duoc_tag_rieng_thi_giu_het(self):
        msgs = [*MSGS[:3], msg("m_nv2", "NV", "Nhân Viên Gamma", "@Khách Alpha @Khách Beta CMC đã tạo tài khoản và gửi mail ạ", 17)]
        st, ev = run([tk("m_yc", "m_nv2", "Khách Beta"), tk("m_cam_on", "m_nv2", "Khách Alpha")], msgs)
        self.assertEqual(st, {"m_yc": "resolved_in_chat", "m_cam_on": "resolved_in_chat"})
        self.assertEqual(ev, [])

    def test_hon_ba_ticket_dung_chung_thi_khong_giu_cai_nao(self):
        names = ["Khách A1", "Khách A2", "Khách A3", "Khách A4"]
        msgs = [msg(f"k{i}", "KH", n, "xin tài khoản", i) for i, n in enumerate(names)]
        msgs.append(msg("nv", "NV", "Nhân Viên Gamma", " ".join("@" + n for n in names) + " đã tạo xong", 10))
        st, _ = run([tk(f"k{i}", "nv", n) for i, n in enumerate(names)], msgs)
        self.assertEqual(set(st.values()), {"open"})

    def test_bang_chung_la_khach_hoac_misa_van_bi_loai(self):
        msgs = [*MSGS, msg("m_misa", "KH", "Quản trị - Luatvietnammisa", "đã xong", 18)]
        self.assertEqual(run([tk("m_file", "m_cam_on", "Khách Beta")], msgs)[0], {"m_file": "open"})
        self.assertEqual(run([tk("m_file", "m_misa", "Khách Beta")], msgs)[0], {"m_file": "open"})

    def test_dung_chung_voi_ticket_cu_chi_giu_khi_nhac_dung_ten(self):
        old = {"g1:m_cu": {"seen_ids": ["m_nv"]}}
        self.assertEqual(run([tk("m_file", "m_nv", "Khách Beta")], ledger=old)[0], {"m_file": "resolved_in_chat"})
        self.assertEqual(run([tk("m_file", "m_nv", "Khách Khác")], ledger=old)[0], {"m_file": "open"})

    def test_khong_dung_den_ticket_open_hoac_ticket_cu(self):
        st, ev = run([tk("m_file", None, "Khách Beta", hint="open")])
        self.assertEqual((st, ev), ({"m_file": "open"}, []))


class InternalImageAndUnitTests(unittest.TestCase):
    def test_anh_tran_trong_nhom_noi_bo_khong_can_phu(self):
        anh = msg("a1", "KH", "Nhân Viên Gamma", "[Hình ảnh]  📎 165151_anh.jpg (media/2026-11-25/CSA/165151_anh.jpg)", 1)
        self.assertEqual(cv.needs_cover(anh), "tệp")                               # nhóm khách: ảnh vẫn phải phủ
        anh["internal"] = True
        self.assertIsNone(cv.needs_cover(anh))
        self.assertIsNone(cv.needs_cover({**anh, "text": "[Hình ảnh]  📎 Screen Shot 1.png (chưa tải)"}))

    def test_nhom_noi_bo_van_phu_tep_khac_anh_va_anh_co_chu_hoac_sdt(self):
        for text in ("[Tập tin: ds.xlsx]  📎 ds.xlsx (media/x/ds.xlsx)", "[Hình ảnh] xem giúp em  📎 a.jpg (media/x/a.jpg)",
                     "[Hình ảnh]  📎 a.jpg (media/x/a.jpg) gọi 0912345678"):
            m = msg("x", "KH", "Nhân Viên Gamma", text, 1)
            m["internal"] = True
            self.assertIsNotNone(cv.needs_cover(m), text)

    def test_gop_ticket_coi_tam_binh_va_phuong_tam_binh_la_mot(self):
        msgs = [msg("k1", "KH", "Khách Beta", "[Tập tin: a.xlsx]  📎 a.xlsx (x)", 1), msg("k2", "KH", "Khách Beta", "[Tập tin: b.xlsx]  📎 b.xlsx (x)", 2)]
        tasks = [{"request_message_id": "k1", "category": "account_registration", "unit": "Tam Bình", "title": "A", "status_hint": "open"},
                 {"request_message_id": "k2", "category": "account_registration", "unit": "Phường Tam Bình", "title": "B", "status_hint": "open"}]
        out, n = cv.merge_split(tasks, msgs)
        self.assertEqual((len(out), n), (1, 1))
        tasks[1]["unit"] = "Phường Khác"
        self.assertEqual(len(cv.merge_split(tasks, msgs)[0]), 2)


if __name__ == "__main__":
    unittest.main()
