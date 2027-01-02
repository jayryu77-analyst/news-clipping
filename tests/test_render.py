"""화면 만들기 시험 (인터넷·전송 없음).  실행: python -m unittest discover tests"""
import html
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import issues, render  # noqa: E402
from src.util import load_config  # noqa: E402

CFG = load_config()


def day(date, title="국제유가 하락", **more):
    pick = dict(title=title, title_ko=title, url="https://a.kr/1", source="가", lang="ko", published=f"{date}T07:00:00+09:00",
                score=8, summary=["하나", "둘"], tag="유가", basis="snippet", snippet="넣지 말 글", **more)
    cats = [dict(id=c["id"], icon="", label=c["label"], brief="", picks=[pick] if c["id"] == "energy" else []) for c in CFG["categories"]]
    return dict(date=date, date_label=date, generated_at=f"{date}T07:00:00+09:00", lookback_hours=24, collected=1,
                mode="claude", source_note="", categories=cats)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data, self.out = Path(self.tmp.name, "data"), Path(self.tmp.name, "output")
        self.data.mkdir(); self.out.mkdir()
        for m, k, v in ((render, "DATA_DIR", self.data), (render, "OUT_DIR", self.out), (issues, "DATA_DIR", self.data), (issues, "OUT_DIR", self.out)):
            p = mock.patch.object(m, k, v); p.start(); self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def save(self, r):
        (self.data / f"{r['date']}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")

    def test_match(self):
        sk = {"words": ["SK"], "except": ["SK하이닉스"]}
        self.assertTrue(issues.matches("SK, SK하이닉스 지분 논의", sk))
        self.assertFalse(issues.matches("SK하이닉스 신고가", sk))
        self.assertTrue(issues.matches("lng 가격 상승", {"words": ["LNG"]}))

    def test_script_safe(self):
        page = render.render(day("2026-12-31", "</script><b>__DATA__"), CFG, ["2026-12-31"])
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("넣지 말 글", page)

    def test_write_and_redraw_once(self):
        old, new = day("2026-12-30"), day("2026-12-31")
        self.save(old); self.save(new)
        (self.out / "2026-12-30.html").write_text("예전 화면", encoding="utf-8")
        render.write_dashboard(new, CFG)
        p = self.out / "2026-12-30.html"
        self.assertIn(render.MARK, p.read_text(encoding="utf-8"))
        self.assertTrue((self.out / "issues.html").exists())
        t = p.stat().st_mtime_ns
        render.write_dashboard(new, CFG)
        self.assertEqual(p.stat().st_mtime_ns, t)

    def test_front(self):
        from src import front
        with mock.patch.object(front, "DATA_DIR", self.data):
            r = day("2026-12-31"); base = r["categories"][1]["picks"][0]
            mk = lambda t, s=8, p="01": dict(base, title=t, title_ko=t, url=t, score=s, published=f"2026-12-31T{p}:00:00")
            top = lambda *x: (r["categories"][1].update(picks=list(x)), front.pick(r, CFG))[1]
            self.assertIsNone(top(mk("가", 7)))                                            # 8점이 없으면 1면 없음
            self.assertEqual(top(mk("가", 9), mk("대한항공 실적"))["url"], "가")             # 점수가 먼저
            self.assertEqual(top(mk("LG전자 신제품", p="09"), mk("대한항공, 증편"))["url"], "대한항공, 증편")
            (self.data / "2026-12-31_dropped.json").write_text('{"dropped":[{"대표":"나"}]}', encoding="utf-8")
            self.assertEqual(top(mk("가", p="09"), mk("나"))["url"], "나")                  # 여러 기사가 다룬 이슈
            self.assertEqual(top(mk("다", p="03"), mk("가", p="09"))["url"], "가")          # 그다음은 최신
            r["mode"] = "keyword"
            self.assertIsNone(front.pick(r, CFG))

    def test_every_public_page_has_notice(self):
        render.write_dashboard(day("2026-12-31"), CFG)
        notice = html.escape(CFG["disclaimer"])
        self.assertTrue(CFG["disclaimer"].strip())
        pages = list(self.out.glob("*.html")) + list((Path(__file__).resolve().parent.parent / "output").glob("*.html"))
        self.assertEqual([p.name for p in pages if notice not in p.read_text(encoding="utf-8")], [])

    def test_issue_failure_keeps_today(self):
        with mock.patch.object(issues, "build", side_effect=ValueError("x")):
            self.assertTrue(render.write_dashboard(day("2026-12-31"), CFG).exists())
        self.assertTrue((self.out / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
