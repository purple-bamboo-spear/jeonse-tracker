import io, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from jeonse_tracker import api, db

FX = os.path.join(os.path.dirname(__file__), "fixtures")
read = lambda n: open(os.path.join(FX, n), "rb").read()


class FakeResp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass


class T(unittest.TestCase):
    def test_parse(self):
        items, total = api.parse_response(read("rent_page.xml"))
        self.assertEqual((len(items), total), (3, 3))
        self.assertEqual(items[0]["deposit"], "50,000")

    def test_error(self):
        with self.assertRaises(api.ApiError) as cm:
            api.parse_response(read("error.xml"))
        self.assertEqual(cm.exception.code, "30")

    def test_fetch_and_upsert(self):
        urls = []
        def opener(url, timeout):
            urls.append(url); return FakeResp(read("rent_page.xml"))
        items = api.fetch_month("rent", "abc+/=", "11110", "202611", opener=opener)
        self.assertIn("serviceKey=abc%2B%2F%3D", urls[0])
        con = db.connect(":memory:")
        self.assertEqual(db.upsert_slice(con, "rent", "11110", "202611", items, "2026-11-30"), (3, 0))
        # 다음날 같은 응답 → 신규 0
        self.assertEqual(db.upsert_slice(con, "rent", "11110", "202611", items, "2026-12-01"), (0, 0))
        # 한 건 사라짐 → removed 처리
        self.assertEqual(db.upsert_slice(con, "rent", "11110", "202611", items[:2], "2026-12-02"), (0, 1))
        r = con.execute("SELECT deposit, contract_type, pre_deposit FROM rent WHERE contract_type='갱신'").fetchone()
        self.assertEqual(tuple(r), (40000, "갱신", 38100))

    def test_doc_example(self):
        items, _ = api.parse_response(read("rent_doc_example.xml"))
        r = db.normalize_rent(items[0])
        self.assertEqual((r["deposit"], r["monthly_rent"], r["apt_seq"], r["contract_type"], r["pre_deposit"]),
                         (50000, 0, "11110-34", "", None))
        self.assertEqual(r["contract_date"], "2024-07-20")


if __name__ == "__main__":
    unittest.main()
