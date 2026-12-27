# tests/test_summary.py
from __future__ import annotations

import json
import re

import pytest

from minutes_local.jobs.retry import BusinessValidationError, SchemaValidationError
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.map_reduce import estimate_tokens, split_windows, synthesize
from minutes_local.llm.prompts import reduce_prompt
from minutes_local.llm.provider import LLMRequest
from minutes_local.llm.schema import MeetingSummaryDraft
from minutes_local.llm.validate import SegmentIndex, _deadline_supported, parse_draft, validate
from minutes_local.merge.merger import TranscriptLine, format_for_llm
from tests.conftest import valid_summary_response

SEGS = {
    "aaaaaaaa-1111-4000-8000-000000000001": "田中さんが来週までに仕様書を更新します",
    "bbbbbbbb-2222-4000-8000-000000000002": "予算は据え置きで決定しました",
}
A, B = list(SEGS)


def _draft(**over: object) -> MeetingSummaryDraft:
    base = {"summary": "要約", "topics": [], "decisions": [], "actionItems": []}
    base.update(over)
    return MeetingSummaryDraft.model_validate(base)


def test_parse_draft_stage1_and_2() -> None:
    with pytest.raises(SchemaValidationError):
        parse_draft("not json")
    with pytest.raises(SchemaValidationError):
        parse_draft(json.dumps({"topics": []}))            # summary 欠落
    d = parse_draft(json.dumps({"summary": "s", "topics": [{"title": "t", "description": "d", "sourceSegmentIds": ["x"]}], "extra": 1}))
    assert d.topics[0].title == "t"


# JSON の読み取りの上限（整数の桁数・入れ子の深さ）を超える出力。最後の 1 つは、版によっては読み取りを通り、スキーマの検査で落ちる
OVER_DECODER_LIMITS = {
    "digits": '{"summary": "s", "extra": ' + "1" * 5_000 + "}",
    "nesting": '{"summary": "s", "extra": ' + "[" * 200_000 + "]" * 200_000 + "}",
    "nested-summary": '{"summary": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("content", OVER_DECODER_LIMITS.values(), ids=OVER_DECODER_LIMITS.keys())
async def test_output_beyond_the_decoder_limits_is_regenerated(content: str) -> None:
    """読み取りの上限を超える出力も、壊れた JSON と同じく 1 回だけ作り直す。ほかの例外のまま上げると、作り直さずにジョブの想定外の失敗になる。"""
    # Arrange
    fake = FakeSummaryProvider([content, valid_summary_response])
    # Act
    r = await synthesize(fake, "fake", "ja", "[00:00] [mic] [seg:aaaaaaaa] こんにちは", model_ctx_tokens=8192, fill_ratio=0.6)
    # Assert
    assert r.schema_retries == 1 and [q.temperature for q in fake.requests] == [0.2, 0.0]
    with pytest.raises(SchemaValidationError):
        parse_draft(content)


def test_schema_mismatch_does_not_carry_the_output() -> None:
    """失敗の文言はジョブの last_error に残る。生成した中身（会議の内容）は載せず、場所と理由だけにする。"""
    with pytest.raises(SchemaValidationError) as e:
        parse_draft(json.dumps({"summary": ["会議の中身"]}, ensure_ascii=False))
    assert "summary" in e.value.message and "会議の中身" not in e.value.message


# SEGS の本文をそのまま引用する根拠（段階2 を通る形）
QA = SEGS[A]                                            # 田中さんが来週までに仕様書を更新します
QB = SEGS[B]                                            # 予算は据え置きで決定しました
EV_A = {"quote": QA, "evidenceSpan": {"segmentId": A[:8], "start": 0, "end": len(QA)}}
EV_B = {"quote": QB, "evidenceSpan": {"segmentId": B[:8], "start": 0, "end": len(QB)}}


def test_validate_stage3_to_7() -> None:
    index = SegmentIndex(SEGS)
    draft = _draft(
        topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": [A[:8]]},
                {"title": "幻覚", "description": "d", "sourceSegmentIds": ["deadbeef"]},
                {"title": "空", "description": "d", "sourceSegmentIds": []},
                {"title": "仕様", "description": "dup", "sourceSegmentIds": [A[:8]]}],
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **EV_B}],
        actionItems=[{"task": "仕様書を更新", "assignee": "田中", "deadline": "来週", "sourceSegmentIds": [A[:8]], **EV_A},
                     {"task": "仕様書を更新", "assignee": "佐藤", "deadline": None, "sourceSegmentIds": [A[:8]], **EV_A},
                     {"task": "予算を確定", "assignee": None, "deadline": "月末", "sourceSegmentIds": [B[:8]], **EV_B}],
    )
    accepted, rejected, unresolved = validate(draft, index)
    assert [t.title for t in accepted.topics] == ["仕様"]
    assert accepted.topics[0].sourceSegmentIds == [A]                     # 短縮 ID → 完全 ID
    assert len(accepted.decisions) == 1
    assert [a.task for a in accepted.actionItems] == ["仕様書を更新"]
    reasons = {(r.kind, r.item.get("title") or r.item.get("assignee") or r.item.get("task")): r.reasons for r in rejected}
    assert reasons[("topic", "幻覚")] == ["SEGMENT_ID_NOT_FOUND"]
    assert reasons[("topic", "空")] == ["SEGMENT_ID_EMPTY"]
    assert reasons[("topic", "仕様")] == ["DUPLICATE"]
    assert reasons[("actionItem", "佐藤")] == ["ASSIGNEE_NOT_IN_TRANSCRIPT", "DUPLICATE"]
    assert reasons[("actionItem", "予算を確定")] == ["DEADLINE_NOT_IN_TRANSCRIPT", "CLAIM_NOT_SUPPORTED"]
    assert unresolved == ["deadbeef"]
    with pytest.raises(BusinessValidationError):
        validate(_draft(summary="   "), index)


def test_rejected_item_does_not_suppress_a_later_valid_duplicate() -> None:
    """重複の基準は採用した項目だけ（段 6）。根拠の無い項目が先に来ても、同じ内容の正しい項目を落とさない。採用した後の重複は落とす。"""
    # Arrange: どの種類も「根拠の無い項目 → 正しい項目 → その重複」の順
    draft = _draft(
        topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": ids} for ids in (["deadbeef"], [A[:8]], [A[:8]])],
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": ids, **EV_B} for ids in (["deadbeef"], [B[:8]], [B[:8]])],
        actionItems=[{"task": "仕様書を更新", "sourceSegmentIds": ids, **EV_A} for ids in (["deadbeef"], [A[:8]], [A[:8]])],
    )
    # Act
    accepted, rejected, _ = validate(draft, SegmentIndex(SEGS))
    # Assert
    assert [t.sourceSegmentIds for t in accepted.topics] == [[A]]
    assert [d.sourceSegmentIds for d in accepted.decisions] == [[B]]
    assert [a.sourceSegmentIds for a in accepted.actionItems] == [[A]]
    for kind in ("topic", "decision", "actionItem"):
        first, second = [r.reasons for r in rejected if r.kind == kind]
        assert "SEGMENT_ID_NOT_FOUND" in first and "DUPLICATE" not in first and second == ["DUPLICATE"]


def test_colliding_segment_refs_resolve_to_their_own_line() -> None:
    """transcript の行に出した短縮 ID は、先頭が何件衝突しても、それぞれ元の行に解決する。衝突した長さの ID はどれにも解決しない（§11.5）。"""
    # Arrange: 8 桁で 3 件、12 桁でも 2 件が衝突する。最後の 1 件は衝突しない
    ids = ["aaaaaaaa-1111-4000-8000-000000000001", "aaaaaaaa-2222-4000-8000-000000000001", "aaaaaaaa-3333-4000-8000-000000000001",
           "bbbbbbbb-1111-4000-8000-000000000001", "bbbbbbbb-1111-4000-8000-000000000002", "cccccccc-1111-4000-8000-000000000001"]
    text = format_for_llm([TranscriptLine(i, "mic", n, n + 1, "発言") for n, i in enumerate(ids)], [])
    index = SegmentIndex({i: "発言" for i in ids})
    # Act
    refs = re.findall(r"\[seg:([^\]]+)\]", text)
    # Assert
    assert [index.resolve(ref) for ref in refs] == ids
    assert [len(ref) for ref in refs] == [12, 12, 12, 36, 36, 8]
    assert [index.resolve(ref) for ref in ("aaaaaaaa", "bbbbbbbb", "bbbbbbbb-111")] == [None, None, None]


def test_nonexistent_full_id_is_not_resolved_by_its_prefix() -> None:
    """実在しない完全 ID は、先頭が実在の行と同じでも解決しない。切り詰めて解決すると、AI が作った ID が別の行の引用になる（段 3）。"""
    # Arrange
    made_up = A[:8] + "-ffff-4fff-8fff-ffffffffffff"
    draft = _draft(topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": [made_up]}])
    # Act
    accepted, rejected, unresolved = validate(draft, SegmentIndex(SEGS))
    # Assert
    assert accepted.topics == [] and unresolved == [made_up]
    assert [r.reasons for r in rejected] == [["SEGMENT_ID_NOT_FOUND"]]


def test_validate_rejects_unquoted_and_misplaced_claims() -> None:
    """sourceSegmentIds が実在するだけでは段階2 を通らない（v4.0 §66）。"""
    index = SegmentIndex(SEGS)
    off_by_one = {"quote": "予算は据え置き", "evidenceSpan": {"segmentId": B[:8], "start": 2, "end": 9}}
    other_segment = {"quote": QB, "evidenceSpan": {"segmentId": A[:8], "start": 0, "end": len(QB)}}
    draft = _draft(
        decisions=[
            # 実在するIDを引きながら、そのセグメントにない文を引用する
            {"text": "全員リモート勤務へ移行", "sourceSegmentIds": [B[:8]],
             "quote": "全員リモート勤務へ移行すると決定しました",
             "evidenceSpan": {"segmentId": B[:8], "start": 0, "end": len(QB)}},
            # 引用は本文にあるが、位置がずれている
            {"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **off_by_one},
            # 引用元として挙げていないセグメントを根拠位置に指定する
            {"text": "予算は据え置きとする", "sourceSegmentIds": [B[:8]], **other_segment},
            # 引用は正しいが、主張が引用に裏付けられていない
            {"text": "来期の採用計画を承認", "sourceSegmentIds": [B[:8]], **EV_B},
        ],
    )
    accepted, rejected, _ = validate(draft, index)
    assert accepted.decisions == []
    assert [r.reasons for r in rejected] == [
        ["QUOTE_NOT_VERBATIM"],
        ["EVIDENCE_SPAN_MISMATCH"],
        ["EVIDENCE_SPAN_MISMATCH"],
        ["CLAIM_NOT_SUPPORTED"],
    ]


def test_deadline_needs_the_same_expression_in_quote() -> None:
    """quote に期限らしい表現があるだけでは、別の期限を通さない（段 5）。"""
    # Arrange: QA は「田中さんが来週までに仕様書を更新します」
    index = SegmentIndex(SEGS)
    deadlines = ["来週", "来週中", "月末", "11月20日", "再来週", "次回の定例まで"]

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "仕様書を更新", "assignee": "田中", "deadline": deadline, "sourceSegmentIds": [A[:8]], **EV_A}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons]
    # Act
    results = {d: reasons_for(d) for d in deadlines}
    # Assert: 「来週」と、「来週」を言い換えた期限は通る。別の相対表現・日付に換算した期限・quote に無い文言は落ちる
    assert results == {
        "来週": [], "来週中": [],
        "月末": ["DEADLINE_NOT_IN_TRANSCRIPT"], "11月20日": ["DEADLINE_NOT_IN_TRANSCRIPT"],
        "再来週": ["DEADLINE_NOT_IN_TRANSCRIPT"], "次回の定例まで": ["DEADLINE_NOT_IN_TRANSCRIPT"],
    }


def test_compound_deadline_is_not_matched_by_its_part() -> None:
    """「来月末」は 1 つの表現。quote の「来月上旬」は「来月」を含んでも「来月末」を裏付けない（段 5）。"""
    # Arrange
    sid = "cccccccc-3333-4000-8000-000000000003"
    quote = "鈴木さんが来月上旬に見積もりを出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons]
    # Act / Assert
    assert reasons_for("来月上旬") == []
    assert reasons_for("来月末") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_qualifier_after_no_is_one_expression() -> None:
    """「来月の末」は「来月末」と同じ 1 つの表現。quote の「来月の末」は裏付け、「来月に提出」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000044"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来月の末", "鈴木さんが来月の末までに見積もりを出します") == []
    assert reasons_for("来月末", "鈴木さんが来月の末までに見積もりを出します") == []
    assert reasons_for("来月の末", "鈴木さんが来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週の末", "鈴木さんが来週に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("今月の上旬", "鈴木さんが今月上旬に見積もりを出します") == []


def test_numbered_month_period_is_one_expression() -> None:
    """「11月末」「11月上旬」は月の番号と時期で 1 つの表現。quote の「12月末」「12月上旬」は裏付けない（「月末」「上旬」に縮めない。段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000045"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("11月末", "鈴木さんが11月末までに見積もりを出します") == []
    assert reasons_for("11月末", "鈴木さんが11月の末までに見積もりを出します") == []
    assert reasons_for("11月末", "鈴木さんが12月末までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月上旬", "鈴木さんが12月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2027年11月末", "鈴木さんが2026年11月末までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月末", "鈴木さんが来年11月末までに見積もりを出します") == []
    assert reasons_for("月末", "鈴木さんが月末までに見積もりを出します") == []
    # 時期の後ろの曜日（「11月末金曜」）も 1 つの表現。別の句の曜日を寄せ集めて裏付けない
    assert reasons_for("11月末金曜", "鈴木さんが11月末の金曜日に見積もりを出します") == []
    assert reasons_for("11月末金曜", "鈴木さんが11月末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月末金曜", "鈴木さんが11月末木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月上旬金曜", "鈴木さんが来月上旬に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 相対の年の月・年度の時期の後ろの曜日（「来年11月末金曜」「来年度末の金曜日」）も 1 つの表現。別の句の曜日を寄せ集めて裏付けない
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末の金曜日に見積もりを出します") == []
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年度末金曜", "鈴木さんが来年度末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote"), [("来年11月末金曜", "鈴木さんが来年11月末。金曜に提出します"),
                                                 ("11月末金曜", "鈴木さんが11月末！金曜に提出します"),
                                                 ("明日午後5時", "鈴木さんが明日？午後5時に提出します"),
                                                 ("11/20 17:00", "鈴木さんが11/20。17:00に提出します")])
def test_deadline_expression_does_not_cross_sentence_end(deadline: str, quote: str) -> None:
    """期限の表現は文の終わり（「。」「！」「？」）をまたがない。別の文の時期と曜日・日と時刻・日付と時刻を寄せ集めて
    1 つの表現にし、deadline を裏付けない（段 5。数字と数字の間の「。」も同じ）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000053"
    index = SegmentIndex({sid: quote})
    item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
            "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), index)
    # Assert
    assert [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"] == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の文の曜日・週・日付と時刻を寄せ集めない（英語の表現・月名の日付・組にならない修飾・数字の日付）
    ("Friday 5pm", "Suzuki reviews it Friday. 5pm is the call.", False),
    ("Friday 5pm", "鈴木さんはFriday。5pmは別の会議です", False),
    ("Friday 17:00", "Suzuki submits it Friday! 17:00 is the review", False),
    ("tomorrow 5pm", "Will Suzuki submit it tomorrow? 5pm is the call", False),
    ("next week Friday", "Suzuki submits it next week. Friday is a holiday", False),
    ("November 20 5pm", "Suzuki submits it on November 20. 5pm is the call", False),
    ("next week 5pm", "Suzuki submits it next week. 5pm is the call", False),
    ("11/20 5pm", "鈴木さんの提出は11/20. 5pmは別の会議です", False),
    ("Friday 5pm", 'Suzuki said "I submit it Friday." 5pm is the call', False),
    ("Friday 5pm", "Suzuki submits it Friday.5pm is the call", False),
    # 同じ文の中なら従来どおり通る。略記の「.」は文の終わりではない
    ("Friday at 5pm", "Suzuki will submit it Friday at 5pm.", True),
    ("Friday 5pm", "It is late. Suzuki will submit it Friday at 5pm. Thanks.", True),
    ("November 20 5pm", "Suzuki will submit it on Nov. 20 at 5pm", True),
    ("Friday, Nov. 20", "Suzuki will submit it by Friday, Nov. 20.", True),
    ("the Acme Inc. meeting", "Suzuki will submit it by the Acme Inc. meeting", True),
    # 別の文の時刻だけの表現は、時刻だけの期限を裏付ける
    ("5pm", "Suzuki reviews it 11/20. Submit it by 5pm", True),
    ("5pm", "鈴木さんが11/20。5pmに提出", True),
])
def test_english_deadline_does_not_cross_sentence_end(deadline: str, quote: str, supported: bool) -> None:
    """英語の期限も文の終わり（「.」「!」「?」「。」）をまたがない。1 つの文に書いた期限は通る（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 日が違えば、時刻・時間帯が同じでも通さない
    ("今日午後5時", "鈴木さんが昨日午後5時に提出", False),
    ("昨日17時", "鈴木さんが今日17時に提出", False),
    ("本日17:00", "鈴木さんが昨日の17:00に提出", False),
    ("今日 5pm", "鈴木さんが昨日 5pmに提出", False),
    ("今日午後", "鈴木さんが昨日午後に提出", False),
    ("昨日午後5時", "鈴木さんが一昨日午後5時に提出", False),
    ("今日午後5時", "今日確認し、明日午後5時に提出", False),
    ("今日午後5時", "鈴木さんが午後5時に提出", False),
    # 日と時刻がそろえば通す（「の」・「本日」と「今日」の違いは問わない）
    ("今日午後5時", "鈴木さんが今日の午後5時に提出", True),
    ("今日17時", "鈴木さんが本日17時に提出", True),
    ("昨日 5pm", "鈴木さんが昨日 5pmに提出", True),
    ("一昨日午後5時", "鈴木さんが一昨日の午後5時に提出", True),
    ("今日中", "鈴木さんが今日中に提出", True),
    # 区切りを落としてつながった語の中の「今日」「本日」は数えず、曜日を切り落とさない
    ("日曜", "基本、日曜に提出", True),
    ("今日", "今、日程を調整中", False),
])
def test_japanese_today_and_yesterday_are_part_of_the_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「今日」「昨日」も「明日」と同じく、後ろの時刻と 1 つの表現として比べる。時刻だけで比べると、別の日の同じ時刻が裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 日が違えば、時刻が同じでも通さない（12 時間制・24 時間制）
    ("today 5pm", "Suzuki will submit it yesterday at 5pm", False),
    ("today at 5pm", "Suzuki will submit it by 5pm", False),
    ("yesterday 17:00", "Suzuki submitted it today at 17:00", False),
    ("today 5pm", "Suzuki reviews it today at 9am and submits it tomorrow at 5pm", False),
    ("yesterday 5pm", "Suzuki submitted it the day before yesterday at 5pm", False),
    ("yesterday", "Suzuki submitted it the day before yesterday", False),
    ("today 5pm", "Suzuki reviews it today. 5pm is the call", False),
    # 日と時刻がそろえば通す
    ("today", "Suzuki will submit it today.", True),
    ("today at 5pm", "Suzuki will submit it today, 5 p.m.", True),
    ("today 17:00", "Suzuki will submit it Today at 17:00", True),
    ("yesterday 5pm", "Suzuki submitted it yesterday at 5pm", True),
    ("the day before yesterday", "Suzuki submitted it the day before yesterday", True),
])
def test_today_and_yesterday_are_part_of_the_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「today」「yesterday」も、後ろの時刻と 1 つの表現として比べる。日を切り出さないと時刻だけが残り、別の日の同じ時刻が裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    ("5 p.m.", "Suzuki will submit it by 5 p.m.", True),
    ("5pm", "Suzuki will submit it by 5 p.m.", True),                          # 書き方の違いは問わない
    ("5 p.m.", "Suzuki will submit it by 5 PM", True),
    ("Friday 5 p.m.", "Suzuki will submit it Friday at 5:00 p.m.", False),     # 5:00 と 5 は従来どおり別の書き方
    ("Friday 5:30pm", "Suzuki will submit it Friday at 5:30 P.M. sharp", True),
    ("tomorrow 9 a.m.", "Suzuki will submit it tomorrow at 9 a.m., then call", True),
    ("next week 5 p.m.", "Suzuki will submit it next week 5pm", True),
    ("November 20, 5pm", "Suzuki will submit it on Nov. 20 at 5 p.m.", True),
    ("11/20 5pm", "鈴木さんが11/20 5 p.m.に提出", True),
    # 午前と午後、別の時刻は区別する
    ("5 p.m.", "Suzuki will submit it by 5 a.m.", False),
    ("Friday 5 p.m.", "Suzuki submits Friday 9 a.m. and reviews Monday 5 p.m.", False),
    # 日付に付いた時刻は、時刻だけの期限を裏付けない（従来の規則のまま）
    ("5pm", "鈴木さんが11/20 5 p.m.に提出", False),
    # 文の終わりはまたがない
    ("Friday 5pm", "Suzuki reviews it Friday. 5 p.m. is the call", False),
    # 数字の後ろの「a. m…」「p. m…」は時刻ではない
    ("5am", "Suzuki will finish section 5 a. moreover it is late", False),
])
def test_dotted_am_pm_is_the_same_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「5 p.m.」「5 P.M.」は「5pm」と同じ時刻。quote の側だけ「.」が空白に変わり、時刻として読めずに、そのまま引用した期限まで落ちていた（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の曜日と時刻を寄せ集めない
    ("Friday 午後5時", "鈴木さんがFriday 午前9時に確認し、Monday 午後5時に提出します", False),
    ("Friday 17時", "鈴木さんがFriday 9時に確認し、Monday 17時に提出します", False),
    ("Friday 午後5:30", "鈴木さんがFriday 午前5:30に確認し、Monday 午後5:30に提出します", False),
    ("Friday午後", "鈴木さんがFriday午前に確認し、Monday午後に提出します", False),
    ("tomorrow 午後5時", "鈴木さんがtomorrow 午前9時に確認し、Monday 午後5時に提出します", False),
    ("Friday 午後5時", "鈴木さんはFriday。午後5時は別の会議です", False),
    ("Friday 5時", "鈴木さんがFriday 5時半に提出します", False),
    # 時刻の付いた曜日は、曜日だけ・時刻だけの deadline を裏付けない（「金曜17時」「Friday 5pm」と同じ）
    ("17時", "鈴木さんがFriday 17時に提出します", False),
    ("Friday", "鈴木さんがFriday 17時に提出します", False),
    # 一緒に現れれば、書き方の違い（空白・「の」・読点・「at」・週の位置）を問わない
    ("Friday 午後5時", "鈴木さんがFriday 午後5時に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday 午後 5 時に提出します", True),
    ("Friday午後5時", "鈴木さんがFridayの午後5時に提出します", True),
    ("Fridayの17時", "鈴木さんがFriday、17時に提出します", True),
    ("Friday 17時まで", "鈴木さんがFriday at 17時に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday at 午後5時に提出します", True),
    ("next Friday 17時半", "鈴木さんがnext Friday 17時半に提出します", True),
    ("Friday next week 17時", "鈴木さんがnext week Friday 17時に提出します", True),
    ("Friday午後", "鈴木さんがFriday の午後に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday 午後5時 next to the lobby で渡します", True),      # 後ろに英語の語が続く
    ("Friday", "鈴木さんがFridayに確認し、17時に提出します", True),
    ("Friday", "鈴木さんがFridayに2時間で終えます", True),
    # 語の途中に当たった曜日（「Simon day」の「monday」）は曜日とみなさず、後ろの時刻は時刻として数える
    ("Monday 午後5時", "Simon day 午後5時に提出します", False),
    ("午後5時", "Simon day 午後5時に提出します", True),
])
def test_english_day_and_japanese_time_are_one_expression(deadline: str, quote: str, supported: bool) -> None:
    """英語の曜日・日の後ろの日本語の時刻・時間帯も、英語の時刻（「Friday 5pm」）と同じく 1 つの期限の表現にする（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_expression_within_a_sentence_ignores_commas() -> None:
    """同じ文の中なら、読点・「の」を挟んでも 1 つの表現のまま通る（区切りの違いを問わない。文の終わりだけを境目にする）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000054"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末の金曜日に見積もりを出します") == []
    assert reasons_for("来週金曜", "鈴木さんが来週、金曜に見積もりを出します") == []
    assert reasons_for("11/20 17:00", "鈴木さんが11/20、17:00に提出します") == []


def test_month_period_shojun_is_one_expression() -> None:
    """「初旬」も月の時期。「来月初旬」は 1 つの表現で、quote の「来月中に」「来月上旬」「今月初旬」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000046"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ「初旬」なら（「の」・時刻付きも）通る
    assert reasons_for("来月初旬", "鈴木さんが来月初旬に見積もりを出します") == []
    assert reasons_for("来月の初旬", "鈴木さんが来月初旬に見積もりを出します") == []
    assert reasons_for("来年11月初旬", "鈴木さんが来年11月初旬に見積もりを出します") == []
    # 月だけ・別の時期・別の月の「初旬」では通さない
    assert reasons_for("来月初旬", "鈴木さんが来月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月初旬", "鈴木さんが来月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月初旬", "鈴木さんが今月初旬に確認し、来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月初旬", "鈴木さんが来年11月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_numbered_week_is_one_expression() -> None:
    """「第N週」も月の時期。「来月第2週」は 1 つの表現で、quote の「来月第3週」「来月中に」「今月第2週」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ月の同じ週なら（「の」・全角数字・時刻付きも）通る
    assert reasons_for("来月第2週", "鈴木さんが来月第2週に見積もりを出します") == []
    assert reasons_for("来月の第2週", "鈴木さんが来月第２週に見積もりを出します") == []
    assert reasons_for("来月第2週午後5時", "鈴木さんが来月第2週の午後5時までに見積もりを出します") == []
    # 同じ月の別の週・月だけ・別の月の同じ週では通さない
    assert reasons_for("来月第2週", "鈴木さんが来月第3週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週", "鈴木さんが来月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週", "鈴木さんが今月第2週に確認し、来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_numbered_week_with_weekday_is_one_expression() -> None:
    """「来月第2週金曜」は月・週・曜日を 1 つの表現として比べ、quote の別の句の週と曜日の寄せ集めでは裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000048"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ月・週・曜日なら（「の」・「曜日」・全角数字・時刻付きも）通る
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週金曜に見積もりを出します") == []
    assert reasons_for("来月第2週の金曜日", "鈴木さんが来月第２週の金曜に見積もりを出します") == []
    assert reasons_for("来月第2週金曜午後5時", "鈴木さんが来月第2週金曜の午後5時までに見積もりを出します") == []
    # 別の句の週と曜日の寄せ集め・別の曜日・別の週・別の月・曜日の無い quote では通さない
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週に確認し、来月第3週金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが今月第2週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週に見積もりを出し、金曜に報告します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_year_month_numbered_week_is_one_expression() -> None:
    """「来年11月第2週」は相対の年・月・週を 1 つの表現として比べ、quote の別の週では裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000049"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年・月・週なら（「の」・全角数字・曜日・時刻付きも）通る
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月第2週に見積もりを出します") == []
    assert reasons_for("来年11月の第2週", "鈴木さんが来年11月第２週に見積もりを出します") == []
    assert reasons_for("来年11月第2週金曜", "鈴木さんが来年11月第2週の金曜日に見積もりを出します") == []
    assert reasons_for("来年11月第2週午後5時", "鈴木さんが来年11月第2週の午後5時までに見積もりを出します") == []
    # 別の週・週の無い月・別の年・別の曜日では通さない
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月第3週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週", "鈴木さんが再来年11月第2週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週金曜", "鈴木さんが来年11月第2週木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 週の付いた quote は、週の無い deadline「来年11月」を裏付けない（相対の月と日と同じ扱い）
    assert reasons_for("来年11月", "鈴木さんが来年11月第2週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_numbered_week_keeps_year_and_month_with_weekday() -> None:
    """月の無い相対の年の週（「来年第2週金曜」）、絶対の年・月の週（「2027年11月第2週金曜」「11月第2週金曜」）も年・月・週・曜日を 1 つの表現として比べ、
    quote の「金曜」や別の年・週では裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000050"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年・月・週・曜日なら（「の」・「日」付きも）通る
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが2027年11月第2週の金曜日に見積もりを出します") == []
    assert reasons_for("11月第2週金曜", "鈴木さんが11月第2週金曜に見積もりを出します") == []
    assert reasons_for("来年第2週金曜", "鈴木さんが来年の第2週金曜に見積もりを出します") == []
    # 曜日だけ・別の年・別の週では通さない
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが2026年11月第2週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月第2週金曜", "鈴木さんが11月第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年第2週金曜", "鈴木さんが来年第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_following_week_weekday_is_one_expression() -> None:
    """「翌週金曜」は週と曜日を 1 つの表現として比べ、quote の「金曜」だけでは裏付けない。修飾の無い「金曜」は従来どおり通る（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000051"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("翌週金曜", "鈴木さんが金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("翌週金曜", "鈴木さんが翌週金曜に見積もりを出します") == []
    assert reasons_for("金曜", "鈴木さんが金曜に見積もりを出します") == []


def test_following_weekend_is_one_expression() -> None:
    """「翌週末」は週と末を 1 つの表現として比べ、quote の「週末」「来週末」では裏付けない。同じ「翌週末」なら通る（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000052"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 別の週末は通さない
    assert reasons_for("翌週末", "鈴木さんが週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("翌週末", "鈴木さんが来週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("週末", "鈴木さんが翌週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 同じ週末は通る（「翌週の末」も「翌週末」と同じ。時刻も 1 つの表現）
    assert reasons_for("翌週末", "鈴木さんが翌週末に見積もりを出します") == []
    assert reasons_for("翌週末", "鈴木さんが翌週の末に見積もりを出します") == []
    assert reasons_for("翌週末午後5時", "鈴木さんが翌週末午後5時に見積もりを出します") == []
    assert reasons_for("翌週末午後5時", "鈴木さんが週末午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("週末", "鈴木さんが週末に見積もりを出します") == []


def test_attached_english_time_ends_at_word_boundary() -> None:
    """日付・相対の日に付いた英語の時刻は語の境目で終わる。quote の「明日5pmish」は deadline の「明日5pm」を裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000050"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 付いた時刻は（区切りの有無・後ろの日本語・別の日付が続いても）これまでどおり 1 つの表現で通る
    assert reasons_for("明日5pm", "鈴木さんが明日5pmに見積もりを出します") == []
    assert reasons_for("明日5pm", "鈴木さんが明日 5pm、11月20日に確認します") == []
    assert reasons_for("11月20日5pm", "鈴木さんが11月20日 5pm までに見積もりを出します") == []
    assert reasons_for("明日午後5時", "鈴木さんが明日午後5時に見積もりを出します") == []
    # 英字が続く長い語の中の時刻は切り出さない
    assert reasons_for("明日5pm", "鈴木さんが明日5pmishに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日5pm", "鈴木さんが11月20日 5pmish までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_deadline_is_not_assembled_from_parts_of_other_dates() -> None:
    """quote の別々の日付の部品（「今月上旬」の「上旬」と「来月下旬」の「来月」）を寄せ集めても「来月上旬」を裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000004"
    quote = "鈴木さんが今月上旬に確認し、来月下旬に提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "確認して提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある組だけが通る
    assert reasons_for("来月下旬") == []
    assert reasons_for("今月上旬") == []
    assert reasons_for("来月上旬") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_period_and_time_are_one_expression() -> None:
    """「来月上旬午後5時」は月の時期と時刻で 1 つの表現。quote の別の月の時期に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dededede-4545-4000-8000-000000000045"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来月上旬午後5時", "鈴木さんが来月上旬の午後5時までに見積もりを出します") == []
    # 別の月の時期に付いた時刻と、時刻の無い「来月上旬」を寄せ集めても通さない
    assert reasons_for("来月上旬午後5時", "鈴木さんが今月上旬午後5時に確認し、来月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 月の時期に付いた英語の時刻は、時刻だけの deadline を裏付けない（日付に付いた時刻と同じ。_ATTACHED_TIME_EN）
    assert reasons_for("5pm", "鈴木さんが来月上旬 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月上旬5pm", "鈴木さんが来月上旬 5pm に見積もりを出します") == []


def test_relative_week_or_month_and_time_are_one_expression() -> None:
    """「来月午後5時」は相対の月と時刻で 1 つの表現。quote の別の月・週に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "d9d9d9d9-4747-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来月午後5時", "鈴木さんが来月の午後5時までに見積もりを出します") == []
    assert reasons_for("来週17時", "鈴木さんが来週17時に見積もりを出します") == []
    # 別の月・週に付いた時刻と、時刻の無い「来月」「来週」を寄せ集めても通さない
    assert reasons_for("来月午後5時", "鈴木さんが今月午後5時に確認し、来月に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週午後5時", "鈴木さんが今週午後5時に確認し、来週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付いた quote は、時刻の付かない deadline を裏付けない（年・月の時期と同じ）
    assert reasons_for("来月", "鈴木さんが来月午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月", "鈴木さんが来月に見積もりを出します") == []
    # 相対の月に付いた英語の時刻は、時刻だけの deadline を裏付けない（_ATTACHED_TIME_EN）
    assert reasons_for("5pm", "鈴木さんが来月 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月5pm", "鈴木さんが来月 5pm に見積もりを出します") == []


def test_week_end_and_time_are_one_expression() -> None:
    """「来週末午後5時」は週末と時刻で 1 つの表現。quote の別の週末に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dfdfdfdf-4646-4000-8000-000000000046"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来週末午後5時", "鈴木さんが来週末の午後5時までに見積もりを出します") == []
    assert reasons_for("週末17時", "鈴木さんが週末17時に見積もりを出します") == []
    # 時刻の違う週末、別の週末に付いた時刻と時刻の無い「来週末」の寄せ集めは通さない
    assert reasons_for("来週末午後5時", "鈴木さんが来週末午前9時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週末午後5時", "鈴木さんが今週末午後5時に確認し、来週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付かない週末は従来どおり（「来週の末」も「来週末」と同じ）
    assert reasons_for("来週末", "鈴木さんが来週の末に見積もりを出します") == []
    # 日本語の助詞・語（「中に」）は修飾として扱わない（「来週中に11月20日」は「来週」と「11月20日」の両方で比べる）
    assert reasons_for("来週中に11月20日", "鈴木さんが来週、11月20日までに見積もりを出します") == []


def test_relative_day_and_time_are_one_expression() -> None:
    """「明日午後5時」は相対の日と時刻で 1 つの表現。quote の別の句の「明日」と「午後5時」を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dfdfdfdf-4747-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無・英語の時刻を問わない）なら通る
    assert reasons_for("明日午後5時", "鈴木さんが明日の午後5時までに見積もりを出します") == []
    assert reasons_for("明後日17時", "鈴木さんが明後日17時に見積もりを出します") == []
    assert reasons_for("明日5pm", "鈴木さんが明日 5pm に見積もりを出します") == []
    # 別の句の「明日」と時刻、時刻の違う「明日」、別の相対の日に付いた時刻は通さない
    assert reasons_for("明日午後5時", "鈴木さんが明日確認し、明後日午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("明日午後5時", "午後5時に会議があり、鈴木さんが明日見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("明日午後5時", "鈴木さんが明日午前9時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 「明日」に付いた英語の時刻は、時刻だけの deadline を裏付けない（日付に付いた時刻と同じ）
    assert reasons_for("5pm", "鈴木さんが明日 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付かない相対の日は従来どおり
    assert reasons_for("明日", "鈴木さんが明日までに見積もりを出します") == []


def test_japanese_time_of_day_is_part_of_the_deadline_expression() -> None:
    """日付・曜日などの後ろの「午前」「午後」は時刻と同じく 1 つの表現（「来週金曜午後」）。quote の「来週金曜午前」や、別の句の
    「午後」を寄せ集めても裏付けない（段 5。英語の「friday afternoon」と同じく時間帯を落とさない）。"""
    # Arrange
    sid = "dfdfdfdf-4848-4000-8000-000000000048"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無・「午前中」の「中」は問わない）なら通る
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜の午後に見積もりを出します") == []
    assert reasons_for("11月20日午後", "鈴木さんが11月20日午後に見積もりを出します") == []
    assert reasons_for("明日午前中", "鈴木さんが明日の午前中に見積もりを出します") == []
    # 時間帯の違う同じ日、別の句の時間帯との寄せ集めは通さない
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜午前に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日午後", "鈴木さんが11月20日午前に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜に確認し、午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時間帯の付いた quote は、時間帯の無い deadline を裏付けない（時刻の付いた quote と同じ）
    assert reasons_for("来週金曜", "鈴木さんが来週金曜午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻は従来どおり時刻として比べる（「午後5時」は「午後」と別の表現）
    assert reasons_for("来週金曜午後5時", "鈴木さんが来週金曜の午後5時に見積もりを出します") == []
    assert reasons_for("来週金曜午後5時", "鈴木さんが来週金曜午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_deadline_year_must_match_the_quote() -> None:
    """年の付いた日付は年まで 1 つの表現。quote の 2026 年は deadline の 2027 年の同じ月日を裏付けない（段 5）。"""
    # Arrange
    sid = "eeeeeeee-5555-4000-8000-000000000005"
    quote = "鈴木さんが2026年11月20日と2026/12/1と26年3月5日までに提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年なら通り、年が違えば月日が同じでも落ちる。年の無い月日も、どの年かを quote から言えないので通さない
    assert reasons_for("2026年11月20日") == []
    assert reasons_for("2027年11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1") == []
    assert reasons_for("2026/12/2") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 2 桁の年（「26年」）も年まで比べる。元号の付いた年は元号まで比べる（test_deadline_era_must_match_the_quote）
    assert reasons_for("26年3月5日") == []
    assert reasons_for("27年3月5日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    ("2027年の11月20日", "2026年の11月20日に提出します", False),
    ("2027年の11月20日", "2027年の11月20日に提出します", True),
    ("2027年11月20日", "2027年の11月20日に提出します", True),           # 「の」の有無は問わない
    ("2027年の11月20日", "2027年11月20日に提出します", True),
    ("27年の11月20日", "26年の11月20日に提出します", False),
    ("令和9年の11月20日", "平成9年の11月20日に提出します", False),
    ("令和9年の11月20日", "令和9年の11月20日に提出します", True),
    ("令和元年の5月1日", "平成元年の5月1日に提出します", False),
    ("11月20日", "2027年の11月20日に提出します", False),               # 年の無い期限は、年の付いた quote では裏付けない
])
def test_deadline_absolute_year_joined_with_no_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """数字・元号の年と月日の間に「の」が入っても、年まで 1 つの表現。落とすと、quote の 2026 年が deadline の 2027 年を裏付ける（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_relative_year_must_match_the_quote() -> None:
    """相対の年（再来年・来年・今年・去年）の付いた日付は年まで 1 つの表現。quote の「再来年11月20日」は deadline の「来年11月20日」を裏付けない（段 5）。"""
    # Arrange
    farther, same = "再来年11月20日までに提出", "来年11月20日までに提出"
    # Act / Assert: 年が違えば月日が同じでも落ちる。同じ相対の年なら通る（「の」を挟んでもよい）
    assert not _deadline_supported("来年11月20日", farther)
    assert _deadline_supported("来年11月20日", same)
    assert _deadline_supported("来年11月20日", "来年の11月20日までに提出")
    assert _deadline_supported("再来年11月20日", "再来年11月20日までに提出")
    assert not _deadline_supported("今年11月20日", "去年11月20日までに提出")
    assert not _deadline_supported("11月20日", "来年11月20日までに提出")


def test_deadline_standalone_relative_year_must_match_the_quote() -> None:
    """相対の年だけの期限（「来年」「来年末」「来年11月」「来年度」）も 1 つの表現。quote の「再来年」は deadline の「来年」を裏付けない（段 5）。

    期限の表現として切り出さないと _phrase_in の部分一致になり、「来年」が「再来年」の中に当たる。
    """
    # Act / Assert: 同じ相対の年なら通る（「の」を挟んでもよい）
    assert _deadline_supported("来年", "来年までに提出")
    assert _deadline_supported("再来年", "再来年に提出")
    assert _deadline_supported("来年末", "来年の末までに提出")
    assert _deadline_supported("来年11月", "来年の11月に提出")
    assert _deadline_supported("来年度末", "来年度末までに提出")
    assert _deadline_supported("来年春", "来年の春に提出")
    # 年が違えば落ちる（「来年」は「再来年」の中にも現れる）
    assert not _deadline_supported("来年", "再来年までに提出")
    assert not _deadline_supported("今年", "去年までに提出")
    # 後ろの月・時期・年度も年と 1 つの表現。違えば落ち、付いた quote は付いていない deadline を裏付けない
    assert not _deadline_supported("来年11月", "来年3月に提出")
    assert not _deadline_supported("来年末", "来年に提出")
    assert not _deadline_supported("来年度末", "来年度に提出")
    assert not _deadline_supported("来年春", "来年秋に提出")
    assert not _deadline_supported("来年度上期", "来年度下期に提出")
    assert not _deadline_supported("来年", "来年11月20日までに提出")
    # 後ろの時刻も年と 1 つの表現。同じ年の時刻なら通り、別の年に付いた時刻と寄せ集めて裏付けない
    assert _deadline_supported("来年度末午後5時", "来年度末の午後5時までに提出")
    assert not _deadline_supported("来年度末午後5時", "今年度末午後5時に確認し、来年度末に提出")
    # 相対の年に付いた英語の時刻は、時刻だけの deadline を裏付けない（_ATTACHED_TIME_EN）
    assert not _deadline_supported("5pm", "来年度末 5pm までに提出")
    assert _deadline_supported("来年度末5pm", "来年度末 5pm までに提出")


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 年度と月日が並んでいれば通る（「の」の有無は問わない。後ろの曜日・時刻も同じ）
    ("来年度11月20日", "来年度11月20日までに提出", True),
    ("来年度11月20日", "来年度の11月20日までに提出", True),
    ("来年度の11月20日金曜午後5時", "来年度11月20日の金曜日の午後5時に提出", True),
    # 別の句の年度と月日を寄せ集めて裏付けない
    ("来年度11月20日", "来年度に確認し、11月20日に提出", False),
    ("来年度11月20日", "今年度11月20日に確認し、来年度に提出", False),
    ("来年度11月20日", "再来年度11月20日に提出", False),
    # 「度」の有無は別の表現（来年度の 2 月は、来年の 2 月ではない）
    ("来年度11月20日", "来年11月20日に提出", False),
    ("来年11月20日", "来年度11月20日に提出", False),
    # 年の無い期限は、年度の付いた quote では裏付けない
    ("11月20日", "来年度11月20日に提出", False),
    # 年度の後ろの月・月の時期・番号の付いた週も 1 つの表現
    ("来年度11月", "来年度の11月に提出", True),
    ("来年度11月", "来年度3月に提出", False),
    ("来年度", "来年度11月に提出", False),
    ("来年度11月末", "来年度の11月末に提出", True),
    ("来年度11月末", "来年度に確認し、11月末に提出", False),
    ("来年度11月第2週金曜", "来年度11月の第2週の金曜日に提出", True),
    ("来年度11月第2週", "来年度に確認し、11月第2週に提出", False),
    ("来年度第2週金曜", "来年度に確認し、第2週金曜に提出", False),
    # スラッシュの月日も同じ（相対の年は「度」が無くても）
    ("来年度11/20", "来年度の11/20に提出", True),
    ("来年度11/20", "来年度に確認し、11/20に提出", False),
    ("来年11/20", "来年に確認し、11/20に提出", False),
    ("11/20", "来年度11/20に提出", False),
    # 数字・元号の年度も同じ
    ("2027年度11月20日", "2027年度の11月20日に提出", True),
    ("2027年度11月20日", "2027年度に確認し、11月20日に提出", False),
    ("2027年度11月20日", "2027年11月20日に提出", False),
    ("令和9年度11月20日", "令和8年度11月20日に提出", False),
    ("11月20日", "2027年度11月20日に提出", False),
    ("11月末", "2027年度11月末に提出", False),
    ("11月第2週", "2027年度11月第2週に提出", False),
])
def test_deadline_fiscal_year_must_be_attached_to_the_date_in_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """年度（「来年度」「2027年度」）も後ろの月日・月と 1 つの表現。分けると、quote の別の句の年度と月日を寄せ集めて裏付ける（段 5）。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    text = f"鈴木さんが{quote}します"
    evidence = {"quote": text, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(text)}}
    item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: text}))
    # Assert
    assert [reason for r in rejected for reason in r.reasons] == ([] if supported else ["DEADLINE_NOT_IN_TRANSCRIPT"])


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 時刻とタイムゾーンが同じなら通る（括弧・空白・「の」「at」「まで」・前後の語・日本語の語順は問わない）
    ("5pm JST", "5 p.m. (JST) に提出", True),
    ("Friday 5pm EST", "by Friday at 5pm EST", True),
    ("by 5pm JST", "at 5pm JST に提出", True),
    ("11/20 5pm JST", "11/20 の 5pm JST に提出", True),
    ("11月20日の午後5時（日本時間）", "日本時間の11月20日午後5時に提出", True),
    ("明日17時JSTまで", "明日の17時（JST）に提出", True),
    ("5pm Pacific", "5pm Pacific time に提出", True),
    ("17:00 GMT+9", "17:00（GMT+9）に提出", True),
    ("2026-11-20T17:00+09:00", "2026-11-20T17:00+09:00 に提出", True),
    # タイムゾーンが違う（時刻だけ・日付や曜日の付いた時刻）
    ("5pm JST", "5pm PST に提出", False),
    ("17:00 UTC", "17:00 JST に提出", False),
    ("5pm ET", "5pm PT に提出", False),
    ("5pm Pacific time", "5pm Eastern time に提出", False),
    ("5pm Tokyo time", "5pm London time に提出", False),
    ("Friday 5pm EST", "by Friday 5pm PST", False),
    ("11/20 5pm JST", "11/20 5pm PST に提出", False),
    ("明日17時JST", "明日17時PSTに提出", False),
    ("11月20日午後5時（日本時間）", "11月20日午後5時（米国東部時間）に提出", False),
    ("日本時間の11月20日午後5時", "太平洋時間の11月20日午後5時に提出", False),
    ("17:00 UTC", "17:00 UTC+9 に提出", False),
    ("17:00 GMT+9", "17:00 GMT+9:30 に提出", False),
    ("2026-11-20T17:00+09:00", "2026-11-20T17:00-09:00 に提出", False),
    # 別の時刻に付いたタイムゾーンを寄せ集めない
    ("11/20 5pm JST", "11/20 5pm PST に確認し、11/21 5pm JST に提出", False),
    ("6pm JST", "5pm JST, 6pm PST に提出", False),
    # quote に無いタイムゾーンを足した期限は裏付けない。知らない略記も同じ
    ("5pm JST", "5pm に提出", False),
    ("2026-11-20 17:00Z", "2026-11-20 17:00 に提出", False),
    ("5pm XYZ", "5pm JST に提出", False),
    ("5pm XYZ", "5pm XYZ に提出", True),
    ("5pm JST, 8am XYZ", "5pm JST に確認し、8am PST に提出", False),
    ("5pm JST, 8am XYZ", "5pm JST, 8am XYZ に提出", True),
    # 地名だけのタイムゾーンも、quote に無ければ・違えば落とす
    ("5pm Tokyo", "5pm London に提出", False),
    ("5pm Tokyo", "5pm Tokyo time に提出", True),
    ("5pm New York", "5pm に提出", False),
    ("17:00 Asia/Tokyo", "17:00 に提出", False),
    ("17:00 Asia/Tokyo", "17:00 (Asia/Tokyo) に提出", True),
    ("5:30 PM AoE", "5:30 PM に提出", False),
    ("午後5時（米時間）", "午後5時に提出", False),
    ("米東部時間の午後5時", "豪東部時間の午後5時に提出", False),
    ("午後5時（米東部時間）", "米東部時間の午後5時に提出", True),
    ("5pm JST Friday", "5pm JST on Friday に提出", True),
    # 時刻の後ろに続く、タイムゾーンではない語は従来どおり
    ("17時MTGまで", "17時のMTGまでに提出", True),
    ("11/20 17:00 MTG", "11/20 17:00 の定例MTGに提出", True),
    ("5pm EOD", "EOD, 5pm に提出", True),
    ("5pm Friday", "5pm on Friday に提出", True),
    # 換算はしない（同じ時差でも、書き方が違えば別の表現）
    ("5pm JST", "5pm UTC+9 に提出", False),
    # タイムゾーンの無い期限は、quote に付いていても従来どおり通す。時刻の範囲・時間の長さはタイムゾーンではない
    ("午後5時", "日本時間の午後5時に提出", True),
    ("10:00-11:00", "10:00から11:00に提出", True),
    ("11/20 at 5pm sharp", "11/20 5pm に提出", True),
    ("終了時間17時", "終了時間を17時にして提出", True),
])
def test_deadline_time_zone_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """期限の時刻にタイムゾーンが付いていれば、quote の同じ時刻にも同じものが付いていることを求める（段 5）。落とすと、「5pm PST」が「5pm JST」を裏付ける。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    text = f"鈴木さんが {quote}します"
    evidence = {"quote": text, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(text)}}
    item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: text}))
    # Assert
    assert ("DEADLINE_NOT_IN_TRANSCRIPT" not in [reason for r in rejected for reason in r.reasons]) is supported


def test_deadline_era_must_match_the_quote() -> None:
    """元号の付いた日付は元号まで 1 つの表現。quote の令和 8 年は deadline の平成 8 年の同じ月日を裏付けない（段 5）。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    quote = "鈴木さんが令和8年11月20日と令和元年5月1日までに提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ元号・同じ年なら通り、元号が違えば年の数字と月日が同じでも落ちる（元年も同じ）
    assert reasons_for("令和8年11月20日") == []
    assert reasons_for("平成8年11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("令和元年5月1日") == []
    assert reasons_for("平成元年5月1日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 午前と午後が違う・片方にしか無い
    ("午後5:30", "鈴木さんが午前5:30に提出", False),
    ("午後5:30", "鈴木さんが5:30に提出", False),
    ("5:30", "鈴木さんが午後5:30に提出", False),
    ("午後の5:30", "鈴木さんが午前の5:30に提出", False),
    ("午後の5時", "鈴木さんが午前の5時に提出", False),
    ("Friday 午後5:30", "鈴木さんがFriday 午前5:30に提出", False),
    # 日付・曜日などと 1 つの表現。別の句の時間帯と時刻を寄せ集めない
    ("11月20日午後5:30", "鈴木さんが11月20日午前5:30に提出", False),
    ("11月20日午後5:30", "11月20日午後に確認し、5:30に提出", False),
    ("明日午後5:30", "明日午後に確認し、明後日5:30に提出", False),
    # 時刻が違う
    ("午後5:30", "鈴木さんが午後5:00に提出", False),
    # 午前・午後と時刻がそろえば通す（「の」・空白は問わない）
    ("午後5:30", "鈴木さんが午後5:30に提出", True),
    ("午後5:30", "鈴木さんが午後の 5:30に提出", True),
    ("午後5時", "鈴木さんが午後の5時に提出", True),
    ("11月20日午後5:30", "鈴木さんが11月20日の午後5:30に提出", True),
    ("来週金曜午後5:30", "鈴木さんが来週の金曜、午後5:30に提出", True),
    ("11/20 午後5:30", "鈴木さんが11/20 午後5:30に提出", True),
    ("5:30", "鈴木さんが5:30に提出", True),
])
def test_colon_time_keeps_the_japanese_meridiem(deadline: str, quote: str, supported: bool) -> None:
    """「午後5:30」も「午後5時」と同じく、午前・午後まで 1 つの時刻として比べる。落とすと、「午前5:30」が「午後5:30」を裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_time_must_match_the_quote() -> None:
    """日付と時刻は 1 つの表現。quote の「11月20日午前9時」は deadline の「11月20日午後5時」を裏付けない（段 5）。"""
    # Arrange
    sid = "cdcdcdcd-8888-4000-8000-000000000008"
    quote = "鈴木さんが11月20日午前9時までに提出し、11/21 17:00に共有します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ日付・同じ時刻なら通り（「の」の有無は問わない）、日付が同じでも時刻が違えば落ちる
    assert reasons_for("11月20日午前9時") == []
    assert reasons_for("11月20日の午前9時") == []
    assert reasons_for("11月20日午後5時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/21 17:00") == []
    assert reasons_for("11/21 9:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付いた quote は、時刻の無い同じ日付の deadline を裏付けない（年の無い月日と同じ扱い）。時刻だけの deadline も同じ
    assert reasons_for("11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("午前9時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_month_and_day_are_matched_as_a_pair() -> None:
    """相対の月と日（「来月20日」）は 1 つの表現。quote の「来月21日」の「来月」は deadline の「来月20日」を裏付けない（段 5）。"""
    # Arrange
    sid = "efefefef-9999-4000-8000-000000000009"
    quote = "鈴木さんが来月21日に提出します"
    other_sid = "fefefefe-9999-4000-8000-00000000000a"
    other_quote = "佐藤さんが来月に共有します"
    index = SegmentIndex({sid: quote, other_sid: other_quote})

    def reasons_for(deadline: str, segment: str = sid, text: str = quote) -> list[str]:
        evidence = {"quote": text, "evidenceSpan": {"segmentId": segment[:8], "start": 0, "end": len(text)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [segment[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 日が違えば別の表現（「来月」だけに縮まない）
    assert not _deadline_supported("来月20日", quote)
    assert _deadline_supported("来月21日", quote)
    # 同じ月と日なら通り（「の」の有無は問わない）、日が違えば落ちる。日の付いた quote は日の無い「来月」を裏付けない
    assert reasons_for("来月21日") == []
    assert reasons_for("来月の21日") == []
    assert reasons_for("来月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月21日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日の無い相対の月は、これまでどおり同じ表現の quote で通る
    assert reasons_for("来月", other_sid, other_quote) == []
    assert reasons_for("来月20日", other_sid, other_quote) == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_weekday_and_time_are_matched_as_a_pair() -> None:
    """曜日と時刻（「来週金曜9時」「月曜17時」）は 1 つの表現。quote の別の句の曜日と時刻を寄せ集めて裏付けない（段 5）。"""
    # Arrange
    sid = "f0f0f0f0-aaaa-4000-8000-00000000000b"
    quote = "鈴木さんが来週金曜9時に確認し、月曜日の17時に提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある曜日と時刻の組は、書き方（「の」・「曜日」と「曜」）が違っても通る
    assert reasons_for("来週金曜9時") == []
    assert reasons_for("来週の金曜の9時") == []
    assert reasons_for("月曜17時") == []
    assert reasons_for("月曜日17時") == []
    # 別の句の曜日と時刻は寄せ集めない。時刻の付いた quote は時刻の無い曜日を裏付けない（日付と時刻と同じ扱い）
    assert reasons_for("来週金曜17時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("月曜9時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_week_and_weekday_are_matched_as_a_pair() -> None:
    """週と曜日の組は 1 つの表現。quote の「今週金曜」と別の「来週」を寄せ集めて deadline の「来週金曜」を裏付けない（段 5）。

    英語も同じ。normalize は空白を落とすので、「next week friday」が「friday」だけに縮んで「this week friday」に通ることもない。
    """
    # Arrange
    sid = "abababab-7777-4000-8000-000000000007"
    quote = "鈴木さんが今週金曜に確認し、来週提出します。佐藤さんはthis week fridayにレビューし、next weekに送ります"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "確認して提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある組は、書き方（「の」・語順）が違っても通る
    assert reasons_for("今週金曜") == []
    assert reasons_for("今週の金曜") == []
    assert reasons_for("this week friday") == []
    assert reasons_for("Friday this week") == []
    assert reasons_for("来週") == []
    assert reasons_for("next week") == []
    # 別の週の曜日は通さない。組の部品だけ（どの週の金曜かを言えない）も通さない
    assert reasons_for("来週金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next week friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_english_week_phrases_are_not_matched_as_fragments() -> None:
    """英語の「next week」「end of」は部品として切り出さない（文字列そのものが quote に現れることを求める）。

    部品にすると「end of month」が「end of the week」の「end of」に、「next weekend」が「next week」に通り、
    別々の句の部品（「end of the month」と「next week」）を寄せ集めて「end of next week」も通る（段 5）。
    """
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "cdcdcdcd-8888-4000-8000-000000000008"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ句なら通る
    assert reasons_for("next week", "Suzuki will submit it next week") == []
    assert reasons_for("end of month", "Suzuki will submit it by the end of month") == []
    # 別の句の部品では通さない
    assert reasons_for("end of month", "Suzuki will submit it by the end of the week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next weekend", "Suzuki will submit it next week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("end of next week", "Suzuki checks at the end of the month, then submits next week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻と組にならない週の修飾も落とさない（時刻が合っても週が違えば通さない）
    assert reasons_for("next week 5pm", "Suzuki will submit it next week 5pm") == []
    assert reasons_for("next week 5pm", "Suzuki will submit it this week 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next week 5pm", "Suzuki will submit it at 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm next week", "Suzuki will submit it 5pm this week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 月・年の修飾も同じ（表現として切り出されないので、時刻だけで比べると修飾が落ちる）
    assert reasons_for("next month 5pm", "Suzuki will submit it next month 5pm") == []
    assert reasons_for("next month 5pm", "Suzuki will submit it this month 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("this year 5pm", "Suzuki will submit it next year 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時間帯の修飾（「afternoon」）も表現として切り出さないので、残っていれば deadline 全体を句として求める
    assert reasons_for("friday afternoon", "Suzuki will submit it friday afternoon") == []
    assert reasons_for("friday afternoon", "Suzuki will submit it friday morning") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow evening", "Suzuki will submit it tomorrow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 句全体で比べるので、間に語の入る言い方（「next week at 5pm」）は通さない側に倒す（組の形の「at」の省略はここでは効かない）
    assert reasons_for("next week 5pm", "Suzuki will submit it next week at 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_day_after_tomorrow_is_one_expression() -> None:
    """「day after tomorrow」は 1 つの表現。quote のその中の「tomorrow」は deadline の「tomorrow」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "abababab-7777-4000-8000-000000000007"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("tomorrow", "Suzuki will submit the day after tomorrow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow", "Suzuki will submit it tomorrow") == []
    assert reasons_for("day after tomorrow", "Suzuki will submit the day after tomorrow") == []
    assert reasons_for("the day after tomorrow", "Suzuki will submit it the day after tomorrow") == []


def test_month_after_next_is_not_next_month() -> None:
    """「再来月末」「再来週末」は 1 つの表現。quote のその中の「来月末」「再来週」は deadline の「来月末」「再来週末」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "a1a1a1a1-1010-4000-8000-000000000010"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来月末", "鈴木さんが再来月末までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月末", "鈴木さんが再来月末までに提出します") == []
    assert reasons_for("来月", "鈴木さんが再来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月", "鈴木さんが再来月に提出します") == []
    assert reasons_for("再来週末", "鈴木さんが再来週に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来週末", "鈴木さんが再来週末に提出します") == []


def test_two_digit_year_slash_date_is_matched_as_a_full_date() -> None:
    """2 桁の年の「26/11/20」も年まで 1 つの表現。quote の「26/11/21」は deadline の「26/11/20」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000012"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 日が違えば通さない。同じ日付なら通る。年の無い月日は年の付いた quote では裏付けない
    assert reasons_for("26/11/20", "鈴木さんが26/11/21までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("26/11/20", "鈴木さんが26/11/20までに提出します") == []
    assert reasons_for("11/20", "鈴木さんが26/11/20までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_slash_date_with_trailing_year_is_matched_as_a_full_date() -> None:
    """年が後ろの「11/20/2026」も年まで 1 つの表現。「11/20/20」で切れて quote の「11/20/2027」が裏付けることはない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000013"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 年が違えば通さない。同じ日付なら通る。年の無い月日も従来どおり通る
    assert reasons_for("11/20/2026", "鈴木さんが11/20/2027までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/20/2026", "鈴木さんが11/20/2026までに提出します") == []
    assert reasons_for("2026/11/20", "鈴木さんが2027/11/20までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/11/20", "鈴木さんが2026/11/20までに提出します") == []
    assert reasons_for("11/20", "鈴木さんが11/20までに提出します") == []
    # 時刻が付いても年で止まる（年と時刻の間の空白は _hint_text が残す）
    assert reasons_for("11/20/2026 5pm", "鈴木さんが11/20/2027 5pmまでに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/20/2026 17時", "鈴木さんが11/20/2026 17時までに提出します") == []
    assert reasons_for("26/11/20 5pm", "鈴木さんが26/11/20 5pmまでに提出します") == []
    assert reasons_for("26/11/20 17:00", "鈴木さんが26/11/20 17:30までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_slash_date_keeps_the_separator_before_a_time() -> None:
    """日付と時刻の区切りを落とさない。「2026/12/1 7pm」の日と時刻の数字がつながって 17 日にならず、quote の「2026/12/17」は裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000015"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 別の日（17 日）・同じ日の別の時刻は通さない。同じ日付と時刻なら通る
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/17までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1 8pmまでに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1 7pmまでに提出します") == []
    # 年の無い日付と 24 時間制も同じ（「12/1 17:00」が「12/11」と「7:00」にならない）
    assert reasons_for("12/1 17:00", "鈴木さんが12/11 7:00までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("12/1 17:00", "鈴木さんが12/1 17:00までに提出します") == []
    assert reasons_for("1/2 19:00", "鈴木さんが1/21 9:00までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 区切りの書き方（空白・読点・「の」）は問わない
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1、7pmまでに提出します") == []
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1の7pmまでに提出します") == []


def test_date_followed_by_weekday_is_one_hint() -> None:
    """日付と曜日（「11月20日金曜」）は 1 つの表現。quote の別の句の日付と曜日を寄せ集めても裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000014"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ日付と曜日なら通る（「の」「曜日」の違いは問わない）。曜日が違う・別の句の寄せ集めは通さない
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日金曜日までに提出します") == []
    assert reasons_for("11月20日の金曜", "鈴木さんが11月20日金曜までに提出します") == []
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日木曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 曜日の付いた quote は曜日の無い deadline を裏付けない（時刻・年の付いた quote と同じ扱い）
    assert reasons_for("11月20日", "鈴木さんが11月20日金曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_month_day_followed_by_weekday_is_one_hint() -> None:
    """相対の月と日と曜日（「来月20日金曜」）も 1 つの表現。曜日が同じなら通り、違う曜日・別の句の寄せ集めは通さない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000016"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ曜日なら「の」「曜日」・時刻の有無を問わず通る
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日金曜日までに提出します") == []
    assert reasons_for("来月の20日の金曜", "鈴木さんが来月20日金曜までに提出します") == []
    assert reasons_for("来月20日金曜午後5時", "鈴木さんが来月20日金曜の午後5時までに提出します") == []
    # 曜日が違う・別の句の日と曜日の寄せ集めは通さない
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日木曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 曜日の付いた quote は曜日の無い deadline を裏付けない
    assert reasons_for("来月20日", "鈴木さんが来月20日金曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_next_or_this_weekday_keeps_the_week_qualifier() -> None:
    """「next friday」「this friday」は 1 つの表現。quote の「this friday」は deadline の「next friday」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "d4d4d4d4-1313-4000-8000-000000000013"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 週の修飾が違えば通さない。同じなら区切り・大文字小文字が違っても通る
    assert reasons_for("next friday", "Suzuki will submit it this Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("this friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Next Friday", "Suzuki will submit it next friday.") == []
    # 修飾の無い曜日も、修飾付きの quote では裏付けない（どの週の金曜かを deadline から言えない）
    assert reasons_for("friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_last_weekday_keeps_the_prior_week_qualifier() -> None:
    """「last friday」（前の週の金曜）も 1 つの表現。quote の「friday」「next friday」は裏付けず、同じ「last friday」なら通る（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "d4d4d4d4-1313-4000-8000-000000000015"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 修飾の無い・別の修飾の曜日では通さない。同じ「last friday」（時刻付きも）なら通る
    assert reasons_for("last friday", "Suzuki will submit it on Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("last friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Last Friday", "Suzuki submitted it last friday.") == []
    assert reasons_for("last friday 5pm", "Suzuki submitted it last Friday at 5pm") == []
    # 修飾の無い曜日も、「last」の付いた quote では裏付けない
    assert reasons_for("friday", "Suzuki submitted it last Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 組にならない「friday last week」は、曜日だけに縮めず句として求める
    assert reasons_for("friday last week", "Suzuki will submit it on Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("friday last week", "Suzuki submitted it friday last week") == []


def test_english_time_must_match_the_quote() -> None:
    """英語の時刻（「5pm」「9 am」「5:30pm」）も日付・曜日と 1 つの表現。quote の「next Friday 9am」は deadline の「next Friday 5pm」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "e5e5e5e5-1414-4000-8000-000000000014"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 曜日が同じでも時刻が違えば通さない
    assert reasons_for("next Friday 5pm", "Suzuki will submit next Friday 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow 5pm", "Suzuki will submit tomorrow 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 別の句の曜日と時刻を寄せ集めて通さない
    assert reasons_for("next Friday 5pm", "Suzuki submits next Friday 9am and reviews Monday 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日付に付いた英語の時刻も同じ。「5:30」を日本語の時刻として切り出して am / pm を落とさない
    assert reasons_for("11/20 5pm", "鈴木さんが11/20 9amまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日 5:30pm", "鈴木さんが11月20日5:30amまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm", "Suzuki will submit it at 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日付・曜日に付いた時刻は、時刻だけの deadline を裏付けない（時刻の無い日付と同じ扱い）
    assert reasons_for("5pm", "鈴木さんが11/20 5pmまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm", "鈴木さんが金曜日の 5pm までに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 別の句の時刻だけの表現は、日付に付いた時刻があっても数える
    assert reasons_for("5pm", "鈴木さんが11/20 9am、確認は5pmまで") == []
    # 同じなら、空白・大文字小文字・「at」の有無が違っても通る
    assert reasons_for("next Friday 5pm", "Suzuki will submit it next friday at 5 PM.") == []
    assert reasons_for("11/20 5pm", "鈴木さんが11/20 5pmまでに提出") == []
    assert reasons_for("11月20日 5:30pm", "鈴木さんが11月20日5:30pmまでに提出") == []
    assert reasons_for("5pm", "Suzuki will submit it by 5 pm") == []
    # 24 時間制の時刻も英語の曜日と 1 つの表現。同じ曜日と時刻なら通り、時刻が違えば通らず、別の句の曜日と時刻を寄せ集めても通らない
    assert reasons_for("Friday 17:00", "Suzuki will submit it Friday 17:00") == []
    assert reasons_for("next Friday 17:00", "Suzuki will submit it next friday at 17:00.") == []
    assert reasons_for("Friday 17:00", "Suzuki will submit it Friday 9:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Friday 17:00", "Suzuki submits Friday 9:00 and reviews Monday 17:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 曜日・時刻が同じでも、月名の日付・序数の日・月が違えば通さない
    ("Friday, November 20", "Suzuki will submit it by Friday, November 27", False),
    ("Monday, Nov 2", "Suzuki will submit it by Monday, Nov 20", False),
    ("November 20 5pm", "Suzuki will submit it on November 21 at 5pm", False),
    ("Friday, 20 November", "Suzuki will submit it by Friday, 27 November", False),
    ("Friday the 20th", "Suzuki will submit it on Friday the 27th", False),
    ("Friday in November", "Suzuki will submit it on a Friday in December", False),
    ("Friday, November 20, 2026", "Suzuki will submit it by Friday, November 20, 2027", False),
    ("来週金曜(20日)", "鈴木さんが来週金曜（27日）までに提出", False),
    # 別の句の曜日と日付を寄せ集めない
    ("Friday, November 20", "Suzuki reviews it Friday, November 27 and submits it Monday, November 20", False),
    # 同じ日付なら、区切り・月名の略記・序数・「at」の違いを問わない
    ("Friday, November 20", "Suzuki will submit it by Friday, November 20.", True),
    ("Friday, November 20", "Suzuki will submit it by Friday, November 20th", True),
    ("Friday, Nov. 20", "Suzuki will submit it by friday november 20, 2026", True),
    ("November 20, 5pm", "Suzuki will submit it on November 20 at 5pm", True),
    ("Friday, 20 November 2026", "Suzuki will submit it by Friday, 20 November 2026", True),
    ("Friday the 20th", "Suzuki will submit it on Friday the 20th", True),
    ("来週金曜(20日)", "鈴木さんが来週金曜（20日）までに提出", True),
])
def test_shared_weekday_does_not_hide_a_different_calendar_date(deadline: str, quote: str, supported: bool) -> None:
    """期限の表現として切り出せない日付（月名・序数・曜日の後の日）が残る deadline は、その日付も quote に求める（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の曜日と日付を寄せ集めない
    ("Friday 11/20", "Suzuki reviews it on Friday, and the draft is due 11/20", False),
    ("Friday, 11/20", "Suzuki reviews it Friday and ships by 11/20", False),
    ("Friday 11/20", "Suzuki ships it Monday 11/20 and reviews it Friday 11/27", False),
    ("Friday 11/20", "Monday 11/20, Friday 11/27", False),
    ("Friday 11/20 5pm", "Suzuki submits it 11/20 5pm and reviews it Friday", False),
    ("Friday 5pm 11/20", "Suzuki reviews it Friday 5pm and ships it 11/20", False),
    ("next Friday 2026-11-20", "Suzuki reviews it next Friday; 2026-11-20 is the deadline", False),
    ("Friday - 11/20", "Suzuki reviews it Friday and ships it 11/20", False),
    ("Friday 11/20", "Suzuki reviews it Friday. 11/20 is the ship date", False),
    ("tomorrow 11/20", "Suzuki reviews it tomorrow and ships it 11/20", False),
    ("11/20 Friday", "11/20に確認し、Fridayに提出", False),
    ("Friday 11月20日", "Fridayに確認し、11月20日に提出", False),
    ("金曜11/20", "金曜に確認し、11/20に提出", False),
    ("明日(11/20)", "明日確認し、11/20に提出", False),
    # 同じ組なら、区切り・括弧・語順・前置詞の違いを問わない
    ("Friday 11/20", "Suzuki will submit it by Friday 11/20", True),
    ("Friday 11/20", "Suzuki will submit it by Friday, 11/20.", True),
    ("by Friday, 11/20", "Suzuki will submit it on Friday (11/20)", True),
    ("Friday 11/20", "Suzuki will submit it by 11/20 Friday", True),
    ("11/20 (Friday)", "Suzuki will submit it by Friday 11/20", True),
    ("Friday 11/20 5pm", "Suzuki will submit it Friday 11/20 at 5pm", True),
    ("next Friday 2026-11-20", "Suzuki will submit it next Friday, 2026-11-20", True),
    ("Friday 11/27", "Monday 11/20, Friday 11/27", True),
    ("Friday 11/20", "The review is 11/19, Friday 11/20 is the deadline", True),
    ("Friday 11/27", "11/20 (Monday), 11/27 (Friday)", True),
    ("Friday 11/20", "Suzuki will submit it by 11/20, Friday", True),
    ("11/19 Friday", "The review is 11/19, Friday 11/20 is the deadline", False),
    ("11/19 (金曜)", "11/19、金曜日11/20に提出", False),
    ("11/20金曜", "鈴木さんが11/20、金曜までに提出", True),
    # 読点の後ろの日付に自分の曜日が付いていれば、前の曜日とは組にしない
    ("11/23 (Monday)", "Suzuki reviews it Friday, 11/23 (Monday) is the deadline", True),
    ("Friday 11/23", "Suzuki reviews it Friday, 11/23 (Monday) is the deadline", False),
    ("11/23月曜", "確認は金曜、11/23月曜が期限", True),
    ("金曜11/23", "確認は金曜、11/23(月曜)が期限", False),
    ("金曜(11/20)", "鈴木さんが金曜日、11/20までに提出", True),
    ("金曜11/20", "鈴木さんが金曜の11/20までに提出", True),
    # 組の片方だけの期限は、組の付いた quote で裏付けられる
    ("Friday", "Suzuki will submit it by Friday 11/20", True),
    ("11/20", "Suzuki will submit it by Friday 11/20", True),
])
def test_weekday_and_numeric_date_must_be_paired_in_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """曜日・相対の日と月日の日付を並べた deadline は、quote でもその 2 つが並んでいることを求める（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 時刻・日付が同じでも、略記の曜日が違う・quote に無いなら通さない
    ("Fri. 5pm", "Suzuki will submit it Mon. 5pm", False),
    ("Fri 5pm", "Suzuki will submit it by 5pm", False),
    ("Thurs. 17:00", "Suzuki will submit it Tues. 17:00", False),
    ("Fri. 11/20", "Suzuki will submit it by Mon. 11/20", False),
    ("Weds. 5pm", "Suzuki will submit it Mon. 5pm", False),
    ("next Fri 5pm", "Suzuki will submit it this Fri 5pm", False),
    # 別の句の曜日と時刻を寄せ集めない
    ("Fri. 5pm", "Suzuki reviews it Fri. 9am and submits it Mon. 5pm", False),
    # 同じ書き方なら、「.」の有無・大文字小文字・「at」を問わない
    ("Fri. 5pm", "Suzuki will submit it by Fri. 5pm", True),
    ("Fri. 5pm", "Suzuki will submit it fri at 5 p.m.", True),
    ("Fri. 11/20", "Suzuki will submit it by Fri, 11/20.", True),
    ("Weds. 5pm", "Suzuki will submit it by Weds. 5pm", True),
    # 語の一部の並び（「monthly」の「mon」）は曜日ではない
    ("5pm monthly sync", "Suzuki will submit it at the monthly sync, 5pm", True),
])
def test_abbreviated_weekday_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """期限の表現として切り出せない略記の曜日（「Fri.」）が残る deadline は、曜日も quote に求める（段 5）。時刻だけで比べると別の曜日が通る。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の日付と時刻を寄せ集めない
    ("11/20 at 5pm", "Suzuki reviews it 11/20 and calls at 5pm", False),
    ("11/20 at 17:00", "鈴木さんが11/20に確認し、17:00に提出", False),
    ("11/20 at 5pm", "Suzuki submits it 11/20 at 9am, then calls at 5pm", False),
    ("2026-12-01 at 5pm", "Suzuki submits it 2026-12-01 at 9am, reviews it 5pm", False),
    # 日付に付いた時刻は、時刻だけの期限を裏付けない（「at」の無い形と同じ）
    ("5pm", "Suzuki will submit it by 11/20 at 5pm", False),
    ("17:00", "Suzuki will submit it by 11/20 at 17:00", False),
    # 「at」を落とすとき、日と時刻の数字をつなげない
    ("12/1 at 17:00", "Suzuki will submit it by 12/11 at 7:00", False),
    ("2026/12/1 at 7pm", "Suzuki will submit it by 2026/12/17", False),
    # 長い語の中の時刻は切り出さない
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pmish", False),
    # 日付と時刻の組が揃っていれば、「at」の有無を問わない
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pm.", True),
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 5pm", True),
    ("11/20 5pm", "Suzuki will submit it by 11/20 at 5 p.m.", True),
    ("11/20 at 17:00", "Suzuki will submit it by 11/20 at 17:00", True),
    ("2026-12-01 at 5pm", "Suzuki will submit it by 2026-12-01 at 5pm", True),
    ("11月20日 at 5pm", "鈴木さんが11月20日 5pmに提出", True),
    ("金曜 at 17:00", "鈴木さんが金曜 at 17:00に提出", True),
    ("11/20 at 午後5時", "鈴木さんが11/20 at 午後5時に提出", True),
    # 時刻の後ろに英語の語が続いても、時刻は語の境目で終わる
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pm sharp", True),
    ("11/20 5pm", "Suzuki will submit it by 11/20 5 p.m. and call", True),
])
def test_numeric_date_and_time_joined_by_at_are_one_expression(deadline: str, quote: str, supported: bool) -> None:
    """「11/20 at 5pm」も「11/20 5pm」と同じ 1 つの表現（段 5）。別々に切り出すと、別の句の日付と時刻で通り、時刻だけの期限も裏付ける。"""
    assert _deadline_supported(deadline, quote) is supported


def test_english_deadline_hints_need_word_boundaries_in_the_quote() -> None:
    """英語の期限の表現は、quote の中で語として現れるときだけ数える。正規化で空白が落ちて別の語にまたがった並びは数えない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "b2b2b2b2-1111-4000-8000-000000000011"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 語をまたいだ・語の一部の並びは通さない
    assert reasons_for("Monday", "Suzuki will ask Simon day by day") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("EOW", "Suzuki heard the cat meow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("EOD", "Suzuki will bring the deodorant") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Friday", "Suzuki works on Fridays") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 語として現れれば、区切り・大文字小文字・日本語に挟まれていても通る
    assert reasons_for("Monday", "Suzuki will submit it on Monday.") == []
    assert reasons_for("EOD", "Suzuki submits by EOD, then reviews") == []
    assert reasons_for("friday next week", "Suzuki submits it Friday, next week") == []
    assert reasons_for("tomorrow", "鈴木さんはtomorrowに提出") == []


@pytest.mark.parametrize(("assignee", "quote", "supported"), [
    # ラテン文字の名前は、別の語の途中・語をまたいだ並びでは通さない
    ("Ken", "We need a new token by Friday", False),
    ("Al", "Submit the final report", False),
    ("Ina", "Put it in a box", False),
    ("Mary Ann", "Rosemary announced the plan", False),
    ("Jos", "José will submit it", False),
    ("Lena", "Élena will submit it", False),
    # 句読点・所有格・大文字・日本語との境目では通る
    ("Ken", "Token rotation: Ken will do it", True),
    ("ken", "Ken's team will submit it", True),
    ("Mary Ann", "Mary Ann, please submit it", True),
    ("Dr. Smith", "Dr. Smith will submit it", True),
    ("Dr. Smith", "Dr Smith will submit it", True),
    ("José", "José will submit it", True),
    ("Suzuki", "Suzukiさんが提出します", True),
    ("鈴木Ken", "鈴木 Kenさんが提出します", True),
    # 日本語は語の境目を決められないので、部分文字列で比べる。姓と名の間の空白・中黒は問わない
    ("田中", "田中さんが提出します", True),
    ("田中 太郎", "担当は田中太郎です", True),
    ("田中太郎", "担当は田中 太郎です", True),
    ("ジョン・スミス", "ジョンスミスさんが提出します", True),
    ("佐藤", "田中さんが提出します", False),
    # 記号だけの担当者は名前ではない
    ("…", "田中さんが提出します", False),
])
def test_assignee_must_appear_as_a_name_in_the_quote(assignee: str, quote: str, supported: bool) -> None:
    """担当者は quote に名前として現れることを求める（段 4）。normalize は空白を落とすので、その形で比べると「Ken」が「token」に当たる。"""
    # Arrange
    sid = "edededed-9999-4000-8000-000000000008"
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
    item = {"task": quote, "assignee": assignee, "deadline": None, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    accepted, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: quote}))
    # Assert
    assert [a.assignee for a in accepted.actionItems] == ([assignee] if supported else [])
    assert [r.reasons for r in rejected] == ([] if supported else [["ASSIGNEE_NOT_IN_TRANSCRIPT"]])


def test_deadline_without_hints_matches_only_a_whole_phrase() -> None:
    """期限の表現を含まない deadline は句全体で比べる。「next week」は「next weekend」の先頭に当たっても通さない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "efefefef-9999-4000-8000-000000000009"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": None, "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 長い句の先頭・途中では通さない
    assert reasons_for("next week", "Suzuki will submit it next weekend") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("end of month", "Suzuki will submit it by the end of monthly review") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 句読点・文頭・大文字・日本語との境目では通る
    assert reasons_for("next week", "Suzuki will submit it by next week.") == []
    assert reasons_for("next week", "Next week, Suzuki will submit it") == []
    assert reasons_for("next week", "鈴木さんがnext weekにsubmitします") == []
    # 日本語は語の境目を決められないので、これまでどおり部分文字列で比べる
    assert reasons_for("次回の定例まで", "鈴木さんが次回の定例までにsubmitします") == []


def test_accepted_evidence_span_stores_the_full_segment_id() -> None:
    """採用した項目の evidenceSpan.segmentId は、sourceSegmentIds と同じ完全 ID で保存する（位置はそのまま。§11.5）。"""
    # Arrange: LLM は短縮 ID で根拠位置を返す
    index = SegmentIndex(SEGS)
    draft = _draft(
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **EV_B}],
        actionItems=[{"task": "仕様書を更新", "assignee": "田中", "deadline": "来週", "sourceSegmentIds": [A[:8]], **EV_A}],
    )
    # Act
    accepted, rejected, _ = validate(draft, index)
    # Assert
    assert rejected == []
    assert [(d.sourceSegmentIds, d.evidenceSpan.segmentId, d.evidenceSpan.start, d.evidenceSpan.end)
            for d in accepted.decisions] == [([B], B, 0, len(QB))]
    assert [(a.sourceSegmentIds, a.evidenceSpan.segmentId, a.evidenceSpan.start, a.evidenceSpan.end)
            for a in accepted.actionItems] == [([A], A, 0, len(QA))]


def test_claim_contradicting_its_quote_passes_as_known_limitation() -> None:
    """段 3a (4) は語彙の重なりで、含意は見ない。quote を否定した claim も通る（既知の制限。基本設計 §12.5）。"""
    # Arrange: QB は「予算は据え置きで決定しました」
    index = SegmentIndex(SEGS)
    draft = _draft(decisions=[{"text": "予算は据え置きで決定しなかった", "sourceSegmentIds": [B[:8]], **EV_B}])
    # Act
    accepted, rejected, _ = validate(draft, index)
    # Assert
    assert [d.text for d in accepted.decisions] == ["予算は据え置きで決定しなかった"] and rejected == []


def test_split_windows_respects_line_boundaries() -> None:
    lines = [f"[00:{i:02d}] [mic] [seg:{i:08x}] 発言{i}" for i in range(20)]
    w = split_windows(lines, max_tokens=120)
    assert len(w) > 1 and sum(len(x) for x in w) == 20
    assert all(estimate_tokens("\n".join(x)) <= 120 or len(x) == 1 for x in w)


@pytest.mark.parametrize(("text", "measured"), [
    ("[12:34] [mic] [seg:3fa9c01b] 予算については前年度比で一割削減という方針が経営会議で承認されました。", 48),
    ("[12:34] [system] [seg:a17be2d4] あ、はい。", 26),
    ("[12:34] [mic] [seg:09bc77fe] The migration is mostly done, but we still need to test the rollback path before Friday.", 38),
], ids=["ja", "ja-short", "en"])
def test_token_estimate_is_not_below_real_tokenizers(text: str, measured: int) -> None:
    """見積もりは、実際のトークン数（Qwen2.5・Qwen3・Llama 3.1・Gemma 2 で数えた最大）を下回らない。下回ると、窓が num_ctx を超える。
    大きく外れてもいけない（窓が増え、要約が遅くなる）。"""
    assert measured <= estimate_tokens(text) <= measured * 2


async def test_japanese_windows_leave_room_for_the_output() -> None:
    """日本語の長い会議でも、どの要求も num_ctx から出力の分を除いた残りに収まる。日本語は 1 文字がおよそ 0.6〜1 トークンなので、
    「3 文字で 1 トークン」と数えると超え、Ollama が入力を黙って切る（切られた発言の決定事項が、エラーにならずに消える）。"""
    # Arrange
    text, _ = _long_transcript(150)
    fake = FakeSummaryProvider([valid_summary_response] * 100)
    # Act
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    # Assert: 日本語 1 文字を 1 トークンと数えても収まる
    assert r.map_windows > 1
    assert max(sum(not c.isascii() for c in q.system + q.user) for q in fake.requests) <= 8192 - 2048


async def test_synthesize_single_window_retries_schema_once() -> None:
    fake = FakeSummaryProvider(["{broken", valid_summary_response])
    text = "[00:00] [mic] [seg:aaaaaaaa] こんにちは"
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    assert r.map_windows == 1 and r.schema_retries == 1
    assert fake.requests[0].temperature == 0.2 and fake.requests[1].temperature == 0.0


async def test_synthesize_schema_failure_twice_raises() -> None:
    fake = FakeSummaryProvider(["{broken", "{still broken"])
    with pytest.raises(SchemaValidationError):
        await synthesize(fake, "fake", "ja", "[00:00] [mic] [seg:aaaaaaaa] x", 8192, 0.6)


async def test_synthesize_map_reduce_for_long_transcript() -> None:
    fake = FakeSummaryProvider([valid_summary_response] * 40)
    lines = [f"[00:{i:02d}] [mic] [seg:{i:08x}] " + "長い発言" * 40 for i in range(30)]
    # 予算 = (8192 − 2048) × 0.6 ≈ 3,686 トークン → 1 行約 180 トークンなので 2 窓以上に分かれる
    r = await synthesize(fake, "fake", "ja", "\n".join(lines), model_ctx_tokens=8192, fill_ratio=0.6)
    assert 1 < r.map_windows < 10
    assert len(fake.requests) == r.map_windows + 1                        # Map × n + Reduce
    assert "区間 1" in fake.requests[-1].user


def _long_transcript(n: int) -> tuple[str, dict[str, str]]:
    segs = {f"{i:08x}-1111-4000-8000-000000000001": f"議題{i}は" + "長い発言" * 40 for i in range(n)}
    return format_for_llm([TranscriptLine(sid, "mic", i * 1000, i * 1000 + 500, body) for i, (sid, body) in enumerate(segs.items())], []), segs


@pytest.mark.parametrize(("summary_chars", "reduces"), [(200, True), (3000, False)], ids=["staged", "pair-does-not-fit"])
async def test_reduce_requests_stay_within_the_context_budget(summary_chars: int, reduces: bool) -> None:
    """区間の要約をまとめる要求も、指示文を含めて予算に収める。超えると Ollama が入力を黙って切り、前の区間の決定事項が消える。
    収まる組ごとに段階を分けてまとめ、どの 2 つも 1 回に入らなければ LLM を通さずにつなぐ。どちらでも根拠は元のまま残る。"""
    # Arrange: 1 回の Reduce に全区間が入らない長さ。2 つ目の組は、区間の要約が 1 つで予算の半分を超える
    text, segs = _long_transcript(150)
    budget = int((8192 - 2048) * 0.6)

    def respond(req: LLMRequest) -> str:
        body = json.loads(valid_summary_response(req))
        return json.dumps({**body, "summary": "要" * summary_chars}, ensure_ascii=False)
    fake = FakeSummaryProvider([respond] * 100)
    # Act
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    accepted, rejected, unresolved = validate(r.draft, SegmentIndex(segs))
    # Assert
    reduce_requests = fake.requests[r.map_windows:]
    assert (len(reduce_requests) > 1) is reduces
    assert all(estimate_tokens(q.system + q.user) <= budget for q in reduce_requests)
    assert len(accepted.decisions) == len(accepted.actionItems) == r.map_windows and unresolved == []
    assert {x.kind for x in rejected} <= {"topic"}                          # 同じ題の話題の重複だけ（根拠で落ちたものは無い）


def test_reduce_prompt_asks_to_keep_every_piece_of_evidence() -> None:
    prompt = reduce_prompt(["{}"])
    assert all(field in prompt for field in ("sourceSegmentIds", "quote", "evidenceSpan"))


async def test_reduce_response_of_the_helper_keeps_evidence_and_passes_validation() -> None:
    """長い会議のテストが使う Reduce の応答は、区間の要約の根拠を引き継いで検証を通る。空の根拠だと全項目が落ち、長い会議の検証が素通りする。"""
    # Arrange: 本番と同じ行形式で、複数の窓に分かれる長さにする
    segs = {f"{i:08x}-1111-4000-8000-000000000001": f"議題{i}は" + "長い発言" * 40 for i in range(30)}
    text = format_for_llm([TranscriptLine(sid, "mic", i * 1000, i * 1000 + 500, body) for i, (sid, body) in enumerate(segs.items())], [])
    # Act
    r = await synthesize(FakeSummaryProvider([valid_summary_response] * 40), "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    accepted, rejected, unresolved = validate(r.draft, SegmentIndex(segs))
    # Assert: 決定事項と ActionItem は区間ごとに 1 件。同じ題の話題は 1 件に統合する
    assert r.map_windows > 1 and rejected == [] and unresolved == []
    assert len(accepted.decisions) == len(accepted.actionItems) == r.map_windows and len(accepted.topics) == 1
