"""Claude 답이 이상하게 왔을 때의 시험 (인터넷·키 필요 없음). python -m unittest discover tests"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import ranker

CANDS = [{"title": f"기사 {i}", "snippet": "", "url": f"http://a/{i}", "source": "a", "lang": "ko",
          "published": "", "title_src": "google"} for i in range(4)]
CAT = {"id": "logistics", "label": "물류", "priority_keywords": ["기사"]}
GOOD = [{"id": i, "score": 8, "title_ko": f"기사 {i}", "summary": [], "tg_line": "", "tag": ""} for i in range(4)]


def run(answers):
    """answers를 차례로 돌려주는 가짜 Claude로 한 분야를 선정. (mode, 건수, 호출 수)"""
    calls = []

    def fake(*a, **k):
        r = answers[min(len(calls), len(answers) - 1)]
        calls.append(1)
        if isinstance(r, Exception):
            raise r
        return r
    with mock.patch.object(ranker, "_call_claude", fake), mock.patch.object(ranker.time, "sleep"), \
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
        _, picks, mode, _ = ranker.rank_category(CAT, [dict(c) for c in CANDS], {"naver_ai_safe": False}, 24)
    return mode, len(picks), len(calls)


class BadAnswers(unittest.TestCase):
    def test_good(self):
        self.assertEqual(run([{"brief": "", "picks": GOOD}]), ("claude", 4, 1))

    def test_picks_as_text_is_parsed(self):
        self.assertEqual(run([{"brief": "", "picks": json.dumps(GOOD)}]), ("claude", 4, 1))
        self.assertEqual(run([{"brief": "", "picks": [json.dumps(p) for p in GOOD]}]), ("claude", 4, 1))

    def test_broken_answer_is_asked_again(self):          # 2027-01-02에 난 오류
        self.assertEqual(run([{"brief": "", "picks": "깨진 글자"}, {"brief": "", "picks": GOOD}]), ("claude", 4, 2))
        self.assertEqual(run([{"brief": "", "picks": ["x", "y"]}, {"brief": "", "picks": GOOD}]), ("claude", 4, 2))

    def test_one_bad_item_is_skipped(self):
        self.assertEqual(run([{"brief": "", "picks": GOOD[:3] + ["x"]}]), ("claude", 3, 1))

    def test_server_error_is_retried_but_key_error_is_not(self):
        self.assertEqual(run([RuntimeError("Claude API 529: overloaded"), {"brief": "", "picks": GOOD}]), ("claude", 4, 2))
        self.assertEqual(run([RuntimeError("Claude API 401: bad key")]), ("keyword", 4, 1))

    def test_gives_up_after_three(self):
        self.assertEqual(run([{"brief": "", "picks": "깨짐"}]), ("keyword", 4, 3))


if __name__ == "__main__":
    unittest.main()
