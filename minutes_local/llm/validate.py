# minutes_local/llm/validate.py
from __future__ import annotations

import itertools
import json
import re
import unicodedata
from typing import Any

from pydantic import ValidationError

from ..jobs.retry import BusinessValidationError, SchemaValidationError
from ..merge.normalize import normalize, segment_refs
from .schema import EvidenceSpan, MeetingSummaryDraft, RejectedItem, RejectionReason, SummaryActionItem, SummaryDecision, SummaryTopic

# 期限らしい表現（日本語・英語）。網羅性は基本設計 §28 の持ち越し事項。
# 選択（|）は左の候補から試して最初に当たったものを採る（最長一致ではない）。複合形（「来月末」）は、その一部（「来月」）より前に置く。
# 置かないと「来月末」が「来月」と切り出され、quote の「来月上旬」が deadline の「来月末」を裏付けてしまう（_deadline_supported）。
# 「再来月」「再来週」も、組（「再来月末」「再来週末」）と単独の両方を持つ。無いと「再」の位置で何も当たらず、次の「来」の位置で
# 「来月末」が切り出され、quote の「再来月末」が deadline の「来月末」を裏付けてしまう（「再来週末」は「再来週」に縮む）。
# 月・週と時期（末・初旬・上旬・中旬・下旬、月の「第N週」）の組は 1 つの表現として切り出す。別々に切り出すと、quote の別の日付の部品
# （「今月上旬に確認し、来月下旬に提出」の「来月」と「上旬」）を寄せ集めて deadline の「来月上旬」を裏付けてしまう。
# 組にした表現は、その部品だけの deadline（「上旬」）も裏付けない（どの月の上旬かを quote から言えないため。基本設計 §12.5 段 5）。
# 組の間には「の」を挟んでよい（「来月の末」「来週の末」「今月の上旬」。_hint_key が落とすので「来月末」と同じ表現になる）。
# 挟めないと「来月の末」が「来月」だけに縮み、quote の「来月に提出」が deadline の「来月の末」を裏付けてしまう。
# 年の付いた日付（「2026年11月20日」「26年11月20日」「2026/11/20」「26/11/20」）も年まで 1 つの表現にする。月日だけを切り出すと、quote の 2026 年が deadline の
# 2027 年の同じ月日を裏付けてしまう（「2026/11/20」は「26/11」と切り出され、同じ年月の別の日も通る。2 桁の年の「26/11/20」も
# 年まで切り出さないと「26/11」に縮み、「26/11/21」と同じ表現になる）。年が後ろの「11/20/2026」も年まで切り出す。スラッシュの日付は
# 後ろに数字が続く位置で止めない（止めると「11/20/2026」が「11/20/20」に縮み、「11/20/2027」と同じ表現になる）。元号の付いた年（「令和8年」「令和元年」）は
# 元号まで含める。数字の年だけを切り出すと、令和 8 年と平成 8 年の同じ月日が同じ表現になる（「元年」は数字でないので、月日だけになる）。
# 年と月日の間には「の」を挟んでよい（「2026年の11月20日」「令和8年の11月20日」）。挟めないと月日だけに縮み、年の違う同じ月日を裏付けてしまう。
# 相対の年（「再来年」「来年」「今年」「去年」。「の」は挟んでよい）も月日と 1 つの表現にする。月日だけを切り出すと、quote の
# 「再来年11月20日」が deadline の「来年11月20日」を裏付けてしまう。「再来年」は「来年」より前に置く（「再来月」と同じ理由）。
# 年の無い月日の deadline は、年の付いた quote では裏付けない（どの年かを deadline から言えない。組にした表現と同じ扱い）。
# 年度（「来年度11月20日」「2027年度の11月20日」）も「度」まで含めて 1 つの表現にする。「度」で切れると「来年度」と「11月20日」に分かれ、quote の
# 「来年度に確認し、11月20日に提出」の別の句の年度と月日を寄せ集めて裏付けてしまう。「度」の有無は別の表現として比べる（来年度の 2 月は、来年の
# 2 月ではない）。相対の年・年度の後ろのスラッシュの月日（「来年11/20」「来年度11/20」）も同じ。スラッシュが続くもの（「今年、26/11/20」）は
# 年から始まる日付なので組にしない（組にすると「今年26/11」に縮む）。
# 週と曜日の組（「来週金曜」「来週の金曜」「next week friday」「friday next week」）も 1 つの表現にする。別々に切り出すと、quote の
# 「今週金曜」の「金曜」と別の「来週」を寄せ集めて deadline の「来週金曜」を裏付けてしまう。
# 曜日の後に付く時刻（「来週金曜9時」「月曜日の17時」）も曜日と 1 つの表現にする（日付と時刻と同じ）。別々に切り出すと、quote の
# 「来週金曜9時、月曜17時」の別の句の曜日と時刻を寄せ集めて deadline の「来週金曜17時」を裏付けてしまう。「金曜日」の「日」は
# 挟んでよく、_hint_key が「金曜」にそろえる（「日」で切れると時刻が曜日から離れる）。
# 相対の月と日（「来月20日」「再来月の5日」）も 1 つの表現にする。月だけを切り出すと「20日」はどの候補にも当たらずに落ち、quote の
# 「来月21日」が deadline の「来月20日」を裏付けてしまう。日の付いた quote は日の無い「来月」を裏付けない（年の無い月日と同じ扱い）。
# 英語の「next friday」「this friday」「last friday」も 1 つの表現にする。曜日だけを切り出すと、quote の「this friday」が deadline の「next friday」を、
# quote の「friday」が deadline の「last friday」（前の週の金曜）を裏付けてしまう（週の修飾が落ちる）。「next friday」と「friday next week」は言い方が違うので別の表現として比べる（通さない側に倒す）
# 照合する文字列は normalize 済みで空白が無い（「next week」は「nextweek」）。英語の週と曜日の組は空白を任意にする。空白を必須にすると
# 組が切り出されず、「next week friday」が「friday」だけに縮んで「this week friday」に通る。
# 組でない「next week」「this week」「end of」は空白付きのまま（normalize 済みの文字列には当たらない）にし、文字列そのものが quote に
# 現れることを求める（期限の表現を含まない deadline と同じ扱い）。部品として切り出すと、「end of month」が「end of the week」の
# 「end of」に、「next weekend」が「next week」に通り、別々の句の部品を寄せ集めて「end of next week」も通る。
# 「day after tomorrow」も 1 つの表現にする（「明後日」と同じ）。「tomorrow」だけを切り出すと、quote の「the day after tomorrow」が
# deadline の「tomorrow」を裏付けてしまう。findall は左から切り出すので、「day」の位置で長い方が当たり、中の「tomorrow」は残らない。
# 「today」「yesterday」「day before yesterday」も同じく 1 つの表現にする。切り出さないと「today 5pm」が「5pm」だけに縮み、quote の
# 「yesterday at 5pm」が裏付けてしまう
_WEEKDAYS_JA = "月曜|火曜|水曜|木曜|金曜|土曜|日曜"
# 時刻（「午後5時」「17時30分」「5時半」「17:00」）。日付の後に付けば日付と 1 つの表現にする（「の」は挟んでよい。_hint_key が落とす）。
# 日付だけを切り出すと、quote の「11月20日午前9時」が deadline の「11月20日午後5時」を裏付けてしまう（時刻が落ちる）。
# 前の「午前」「午後」（「の」は挟んでよい）は、「5時」にも「5:30」にも含める。外すと、「午前5:30」が「午後5:30」を裏付けてしまう。
# 時刻だけの表現も切り出す（「午後5時」は「午前9時」と別の表現）。「2時間」の「2時」は時刻ではないので当てない
_TIME = r"(?:(?:(?:午前|午後)の?)?(?:\d{1,2}時(?!間)(?:\d{1,2}分|半)?|\d{1,2}:\d{2}))"
# 英語の時刻（「5pm」「9 am」「5:30pm」）。日付・英語の曜日（「next friday 5pm」「tomorrow at 9am」）の後に付けば 1 つの表現にする
# （「at」は挟んでよい。_hint_key が落とす）。別々に切り出すと、quote の「next Friday 9am」が deadline の「next Friday 5pm」を裏付け、
# 別の句の曜日と時刻（「next Friday 9am and Monday 5pm」）を寄せ集めても通ってしまう。_TIME より前に試す（「5:30pm」を「5:30」と
# 切り出して am / pm を落とさない）。12 時間制と 24 時間制（「5pm」と「17:00」）は換算せず、別の表現として比べる（通さない側に倒す）。
# 時刻が前に来る言い方（「5pm next friday」）は時刻と曜日を別々に切り出すので、「next friday 5pm」とは別の表現になる（通さない側）
_TIME_EN = r"\d{1,2}(?::\d{2})? ?(?:am|pm)"
# 日本語の時間帯（「来週金曜午後」の「午後」）。時刻（_TIME）の付かない「午前」「午後」だけで、日付・曜日などの後ろに付くとき
# （_TIME_SUFFIX）に限って 1 つの表現に含める。落とすと、quote の「来週金曜午前」が deadline の「来週金曜午後」を裏付けてしまう
# （英語の時間帯「friday afternoon」を落とさないのと同じ。_EN_UNPAIRED_QUALIFIER）。「午前中」は「午前」まで取る（「中」は期限を変えない）。
# 時間帯だけの表現（日付の付かない「午後」）は切り出さない（何日の午後かを quote から言えない。deadline の「午後」は句として比べる）。
# 「朝」「昼」「夕方」「夜」は含めない。「朝会」「昼休み」「今夜」のように語の中に現れ、時間帯として切り出すと誤って当たる
_TIME_OF_DAY_JA = r"(?:午前|午後)"
# 日付・曜日の後ろに付く時刻と時間帯（「の」は挟んでよい）。日付（「11月20日」「来月20日」）と曜日（「来週金曜」「月曜日」）で共有する。
# 時間帯は時刻の後に試す（「午後5時」は時刻として取り、数字の続かない「午後」だけが時間帯になる）。
# 数字と数字の間の区切りは、照合する文字列（_hint_text）に空白 1 つで残るので、空白も挟んでよい（「2026/12/1 7pm」）。
# 文の終わり（「。」「！」「？」）は改行で残るので挟めない（「明日？午後5時」「11/20。17:00」は別々の表現になる）
# 数字の時刻の前の「at」も挟んでよい（「11/20 at 5pm」「11/20 at 17:00」。英語の日の _EN_DAY_TIME と同じ）。挟めないと日付と時刻に分かれ、別の句の日付と時刻
# （「reviews it 11/20 and calls at 5pm」）を寄せ集めて deadline の「11/20 at 5pm」を裏付け、quote の「11/20 at 5pm」が時刻だけの「5pm」も裏付けてしまう
# 英語の時刻は後ろに英字が続かないところで終わる（_EN_DEADLINE_HINTS の語の境目と同じ）。続けて当てると「明日5pmish」の「5pm」を切り出し、
# 「5pmish」が deadline の「明日5pm」を裏付けてしまう。後ろの数字は見ない（_hint_text は区切りを落とすので、「5pm、11月…」の数字が続く）
_TIME_SUFFIX = rf"(?: ?の?(?:(?:at ?(?=\d))?(?:{_TIME_EN}(?![a-z])|{_TIME})|{_TIME_OF_DAY_JA}))?"
_WEEKDAYS_EN = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
# 英語の日（曜日・週と曜日の組・tomorrow・today・yesterday）。後ろに時刻を付けてよい
_EN_DAY = (
    rf"(?:next|this) ?week ?(?:{_WEEKDAYS_EN})|(?:{_WEEKDAYS_EN}) ?(?:of ?)?(?:next|this) ?week|(?:next|this|last) ?(?:{_WEEKDAYS_EN})|"
    rf"{_WEEKDAYS_EN}|day ?after ?tomorrow|tomorrow|day ?before ?yesterday|yesterday|today"
)
# 英語の日の後ろの時刻は、12 時間制（_TIME_EN）・24 時間制（「17:00」）・日本語の時刻と時間帯（「friday 午後5時」「fridayの17時」「friday午後」）を
# どれも 1 つの表現にする（_TIME_EN を先に試す）。外すと「friday 17:00」が「friday」と「17:00」に分かれ、quote の
# 「friday 9:00 … monday 17:00」「friday 午前9時に確認し、monday 午後5時に提出」の別の句の曜日と時刻を寄せ集めて裏付けてしまう
_EN_DAY_TIME_JOINER = r" ?(?:の ?)?(?:at ?)?"
_EN_DAY_TIME = rf"(?:{_EN_DAY})(?:{_EN_DAY_TIME_JOINER}(?:{_TIME_EN}|{_TIME}|{_TIME_OF_DAY_JA}))?"
_EN_DEADLINE_ALTS = rf"{_EN_DAY_TIME}|next week|this week|end of|eod|eow"
# 3 つ組のスラッシュの日付の終わり。後ろに数字が続くなら、それが時刻の始まり（区切りを書かずに続けた「26/11/205pm」）の
# ときだけ止まる。数字だけで止めると「11/20/2026」が「11/20/20」に縮んで「11/20/2027」と同じ表現になる。
# 区切りのあった「2026/12/1 7pm」は、照合する文字列（_hint_text）に空白が残るので、日と時刻の数字がつながらない
_SLASH_DATE_END = r"(?:(?!\d)|(?=" + _TIME_EN + "|" + _TIME + "))"
# 後ろに時刻を付けてよい日本語・数字の表現：日付（年・元号・相対の年を含む）、日本語の曜日（週の修飾・「日」を含む）、相対の月と日、相対の月の時期、
# 週末、相対の日、月日の付かない相対の年。
# _DEADLINE_HINTS と _ATTACHED_TIME_EN で共有する
_DATE = (
    r"(?:(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{1,2}|元)年|\d{1,4}年|再来年|来年|今年|去年)度?の?)?\d{1,2}月\d{1,2}日|"
    r"(?:再来年|来年|今年|去年)度?の?\d{1,2}/\d{1,2}(?![/0-9])|"
    r"(?:\d{4}|\d{2})/\d{1,2}/\d{1,2}" + _SLASH_DATE_END + r"|\d{1,2}/\d{1,2}/\d{4}" + _SLASH_DATE_END +
    r"|\d{1,2}/\d{1,2}|\d{4}-\d{2}-\d{2})"
)
# 週の修飾には「翌週」も含める。外すと「翌週金曜」が「金曜」に縮み、quote の「金曜」だけで裏付けてしまう
_DAY_JA = rf"(?:(?:再来週|今週|来週|翌週)の?)?(?:{_WEEKDAYS_JA})日?"
# 日付の後ろの曜日（「11月20日金曜」「11月20日の金曜日」）も日付と 1 つの表現にする（時刻と同じ。後ろの時刻もさらに付けてよい）。
# 別々に切り出すと、quote の「11月20日に確認し、金曜に提出」の別の句の日付と曜日を寄せ集めて deadline の「11月20日金曜」を裏付けてしまう。
# 相対の月と日（「来月20日金曜」）の後ろの曜日も同じ
_DATE_WEEKDAY_JA = rf"(?:の?(?:{_WEEKDAYS_JA})日?)?"
_MONTH_DAY_JA = r"(?:再来月|今月|来月)の?\d{1,2}日"
# 相対の月の時期（「来月上旬」「今月の末」）。後ろの時刻（「来月上旬午後5時」）も 1 つの表現にする（日付と同じ）。別々に切り出すと、quote の
# 「今月上旬午後5時」の時刻と別の句の「来月上旬」を寄せ集めて deadline の「来月上旬午後5時」を裏付けてしまう
# 「初旬」（「上旬」の言い換え）も時期に含める。外すと「来月初旬」が「来月」に縮み、quote の「来月中に」が裏付けてしまう。
# 番号の付いた週（「来月第2週」）も時期に含める。外すと「来月」に縮み、quote の「来月第3週」が裏付けてしまう（数字は normalize が半角にそろえる）
# 番号の付いた週の後ろの曜日（「来月第2週金曜」「来月第2週の金曜日」）も 1 つの表現にする（日付の後ろの曜日と同じ）。別々に切り出すと、quote の
# 「来月第2週に確認し、来月第3週金曜に提出」の別の句の週と曜日を寄せ集めて deadline の「来月第2週金曜」を裏付けてしまう
# 番号の付いた月（「11月末」「2027年11月の上旬」）も同じ。外すと「月末」「上旬」に縮み、quote の「12月末」「12月上旬」が裏付けてしまう。
# 年は _NUM_WEEK_JA と同じ形（外すと「2027年11月末」が「11月末」に縮み、quote の「2026年11月末」が裏付けてしまう）
# 末・旬の後ろの曜日（「11月末金曜」「来月上旬の金曜日」）も週と同じく 1 つの表現にする。別々に切り出すと、quote の
# 「11月末に確認し、金曜に提出」の別の句の時期と曜日を寄せ集めて deadline の「11月末金曜」を裏付けてしまう
_MONTH_PERIOD_JA = (
    r"(?:再来月|今月|来月|(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{1,2}|元)年|\d{1,4}年)度?の?)?\d{1,2}月)"
    rf"の?(?:末|初旬|上旬|中旬|下旬|第\d{{1,2}}週){_DATE_WEEKDAY_JA}"
)
# 週末（「来週末」「来週の末」「週末」）も同じ。後ろの時刻（「来週末午後5時」）と 1 つの表現にする
# 週の修飾には「翌週」も含める（_DAY_JA と同じ）。外すと「翌週末」が「週末」に縮み、quote の「週末」だけで裏付けてしまう
_WEEK_END_JA = r"(?:(?:再来週|今週|来週|翌週)の?末|週末)"
# 相対の日（「明日」「明後日」）も同じ。後ろの時刻（「明日午後5時」）と 1 つの表現にする。別々に切り出すと、quote の「明日確認し、
# 明後日午後5時に提出」の別の句の「明日」と時刻を寄せ集めて deadline の「明日午後5時」を裏付けてしまう
# 「今日」「昨日」も同じ。切り出さないと時刻だけの表現に縮み、quote の「昨日午後5時」が deadline の「今日午後5時」を裏付けてしまう。
# 「一昨日」も持つ（無いと「昨日」に縮む）。「本日」は「今日」と同じ表現とみなす（_hint_key）。
# 区切りを落とした文字列では、「基本、日曜に」が「基本日曜に」、「今、日程を」が「今日程を」になる。後ろの「曜」「程」と前の「日」（「日本日…」）で除く
_REL_DAY_JA = r"(?:明後日|明日|(?:一昨日|昨日|今日|(?<!日)本日)(?![曜程]))"
# 月日の付かない相対の年（「来年」「来年11月」「来年の末」「来年度末」「来年度11月末」「来年春」「来年度上期」）。後ろの年度・月・時期（季節・半期を含む）も
# 1 つの表現にする（相対の月の時期と同じ）。
# 表現として切り出さないと _phrase_in の部分一致になり、deadline の「来年」が quote の「再来年」の中に当たる。年だけを切り出すと、
# deadline の「来年11月」が「来年」に縮み、quote の「来年3月」が裏付けてしまう。月日の付いたもの（「来年11月20日」）は _DATE が先に取る
# 後ろの時刻（「来年度末午後5時」）も 1 つの表現にする（相対の月の時期と同じ）。別々に切り出すと、quote の「今年度末午後5時に確認し、
# 来年度末に提出」の別の年の時刻と「来年度末」を寄せ集めて deadline の「来年度末午後5時」を裏付けてしまう
# 月の後ろの番号の付いた週（「来年11月第2週」「来年11月の第2週金曜」）も 1 つの表現にする（相対の月の時期と同じ）。外すと「来年11月」に縮み、
# quote の「来年11月第3週」が裏付けてしまう。月の無い週（「来年第2週金曜」）も同じ（外すと「来年」と「金曜」に分かれ、quote の「来年」と別の句の「金曜」で通る）
# 時期の後ろの曜日（「来年11月末金曜」「来年度末の金曜日」）も 1 つの表現にする（_MONTH_PERIOD_JA の「11月末金曜」と同じ）。外すと「来年11月末」と
# 「金曜」に分かれ、quote の「来年11月末に確認し、金曜に提出」の別の句の時期と曜日を寄せ集めて deadline の「来年11月末金曜」を裏付けてしまう。
# 時期の無い「来年11月金曜」には付けない（_MONTH_PERIOD_JA も時期の無い「11月金曜」には付けない）
_REL_YEAR_JA = (
    rf"(?:再来年|来年|今年|去年)度?(?:(?:の?\d{{1,2}}月)?の?第\d{{1,2}}週{_DATE_WEEKDAY_JA}|(?:の?\d{{1,2}}月)?"
    rf"(?:の?(?:末|初旬|上旬|中旬|下旬|上半期|下半期|上期|下期|前半|後半|春|夏|秋|冬|初め|早々|明け){_DATE_WEEKDAY_JA})?)"
)
# 時期の付かない相対の週・月と月末（「来週」「来月」「月末」）。後ろの時刻（「来月午後5時」）も 1 つの表現にする（相対の月の時期と同じ）。
# 別々に切り出すと、quote の「今月午後5時に確認し、来月に提出」の別の月の時刻と「来月」を寄せ集めて deadline の「来月午後5時」を裏付けてしまう。
# 時期・末の付いたもの（「来月上旬」「11月末」「来週末」）は _MONTH_PERIOD_JA・_WEEK_END_JA が先に取る
_REL_PERIOD_JA = r"(?:再来週|今週|来週|再来月|今月|来月|月末)"
# 絶対の年・月の番号の付いた週（「2027年11月第2週金曜」「11月第2週の金曜日」「第2週金曜」）。年・月・週と後ろの曜日を 1 つの表現にする。
# 切り出さないと「金曜」だけに縮み、quote の「金曜」や「2026年11月第3週金曜」が裏付けてしまう。相対の年・月の付いたもの（「来年11月第2週」
# 「来月第2週」）は _REL_YEAR_JA・_MONTH_PERIOD_JA が先に取る
_NUM_WEEK_JA = (
    rf"(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{{1,2}}|元)年|\d{{1,4}}年)度?の?)?(?:\d{{1,2}}月の?)?第\d{{1,2}}週{_DATE_WEEKDAY_JA}"
)
_DEADLINE_HINTS = re.compile(
    rf"({_DATE}{_DATE_WEEKDAY_JA}{_TIME_SUFFIX}|{_NUM_WEEK_JA}{_TIME_SUFFIX}|{_TIME_EN}|{_TIME}|"
    rf"{_REL_YEAR_JA}{_TIME_SUFFIX}|"
    rf"{_DAY_JA}{_TIME_SUFFIX}|"
    rf"{_MONTH_DAY_JA}{_DATE_WEEKDAY_JA}{_TIME_SUFFIX}|"
    rf"{_MONTH_PERIOD_JA}{_TIME_SUFFIX}|"
    rf"{_WEEK_END_JA}{_TIME_SUFFIX}|"
    rf"{_REL_DAY_JA}{_TIME_SUFFIX}|"
    rf"{_REL_PERIOD_JA}{_TIME_SUFFIX}|"
    r"年内|初旬|上旬|中旬|下旬|"
    rf"{_EN_DEADLINE_ALTS})",
    re.IGNORECASE,
)
# 英語の候補だけを、正規化前の quote から語の境目つきで切り出す（_deadline_supported）。normalize は空白を落とすので、
# 正規化した文字列では「Simon day」が「simonday」になって「monday」に、「meow」が「eow」に、「deodorant」が「eod」に当たる。
# 「next week」「this week」「end of」はここでは除く（deadline 側の正規化した文字列には当たらず、quote 側だけに出ても使われないが、
# 部品として扱わないことをはっきりさせる）
# 時刻だけの表現（「5pm」）も、時刻の付いた曜日（「next friday 5pm」「friday午後5時」）もここで切り出す。
# 終わりの境目は、英数字どうしが続くときだけ境目でないとみなす（日本語の時刻の後ろの英数字は別の語。「friday午後5時next week」）
_EN_DEADLINE_HINTS = re.compile(
    rf"(?<![a-z0-9])(?:{_EN_DAY_TIME}|{_TIME_EN}|eod|eow)(?:(?<![a-z0-9])|(?![a-z0-9]))",
)
# 切り出した表現の先頭の英語の日と、時刻との間（「monday午後5時」の「monday」）。_quote_hints が、語の途中に当たった日を外すのに使う
_EN_DAY_PREFIX = re.compile(rf"^(?:{_EN_DAY}){_EN_DAY_TIME_JOINER}")
# 日本語の文字の隣の空白。_quote_hints が、英語の表現を切り出す文字列から落とす（日本語の時刻の書き方「午後 5 時」を問わない）。
# 英数字どうしの間の空白は語の境目なので残す
_SPACE_BESIDE_JA = re.compile(r"(?<=[^\x00-\x7f]) | (?=[^\x00-\x7f])")
# 日付の後ろの英語の時刻（「11月20日5pm」の「5pm」）。_quote_hints が、日本語・数字の表現から英字を含むものを捨てるときに、
# これだけは英字として数えない（日付と 1 つの表現なので、捨てると同じ日付・時刻の quote でも通らない）
_TRAILING_TIME_EN = re.compile(rf"{_TIME_EN}$")
# 正規化前の quote（_spaced）で、日付・日本語の曜日・相対の月と日・相対の月の時期・週末・相対の日・相対の年・相対の週と月の後ろに付いた英語の時刻（「11/20 5pm」「金曜日の 5pm」「明日 5pm」「来月 5pm」）。
# 日本語・数字の表現を切り出す文字列（_hint_text）では日付と 1 つの表現（「11/20 5pm」）になるので、_quote_hints は英語の表現を切り出す前にこの時刻を
# 落とす。落とさないと、同じ時刻が時刻だけの表現（「5pm」）としても数えられ、quote の「11/20 5pm」が deadline の「5pm」を裏付けてしまう。
# 区切りは _spaced で空白 1 つになり、「の」と「at」は挟んでよい（_TIME_SUFFIX と同じ。「11/20 at 5pm」の「5pm」も日付に付いた時刻）
_ATTACHED_TIME_EN = re.compile(rf"((?:{_DATE}|{_NUM_WEEK_JA}|{_DAY_JA}|{_MONTH_DAY_JA}|{_MONTH_PERIOD_JA}|{_WEEK_END_JA}|{_REL_DAY_JA}|{_REL_YEAR_JA}|{_REL_PERIOD_JA}) ?(?:の ?)?(?:at ?)?){_TIME_EN}")
# 期限の表現を切り出した残りの、組にならなかった英語の修飾（normalize 済みで空白が無い。_deadline_supported）。
# 週・月・年（「next month 5pm」「this year」）と時間帯（「friday afternoon」の「afternoon」）は表現として切り出さないので、
# 残っていれば deadline 全体を句として求める（時間帯を落とすと、quote の「friday morning」が「friday afternoon」を裏付ける）。
# 日本語の助詞・語（「来週中に11月20日」の「中に」）は対象にしない（表現の間に挟まる語で、期限を変えない）。
# 「last」の週・月・年（「friday last week」）も組として切り出さないので、残れば deadline 全体を句として求める（曜日だけに縮めない）
_EN_UNPAIRED_QUALIFIER = re.compile(r"(?:next|this|last)(?:week|month|year)|morning|afternoon|evening|night|noon")
# 英語の月名（略記を含む）と序数（「20th」）。月名の日付（「November 20」「20 Nov」）は期限の表現として切り出さない。切り出した曜日・時刻だけで比べると、
# quote の「Friday, November 27」が deadline の「Friday, November 20」を裏付ける。残っていれば deadline 全体を句として求める（_has_unmatched_date）
_MONTHS_EN = {name[:3]: name for name in ("january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december")}
_MONTH_EN = re.compile(rf"(?<![a-z])(?:{'|'.join(_MONTHS_EN.values())}|{'|'.join(_MONTHS_EN)}|sept)(?![a-z])")
# 英語の略記の曜日（「Fri. 5pm」の「Fri」）。期限の表現には足さない（切り出すのは空白の無い文字列なので、「month」の「mon」に当たる）。
# 切り出した時刻・日付だけで比べると、quote の「Mon. 5pm」が deadline の「Fri. 5pm」を裏付けるので、月名と同じく deadline 全体を句として求める
_WEEKDAY_ABBREVIATIONS_EN = ("mon", "tue", "tues", "wed", "weds", "thu", "thur", "thurs", "fri", "sat", "sun")
_WEEKDAY_ABBR_EN = re.compile(rf"(?<![a-z])(?:{'|'.join(_WEEKDAY_ABBREVIATIONS_EN)})(?![a-z])")
_ORDINAL_EN = re.compile(r"(?<![a-z0-9])(\d{1,2})(?:st|nd|rd|th)(?![a-z0-9])")
_AT_BEFORE_TIME = re.compile(r"(?<![a-z0-9])at (?=\d)")
# 曜日・相対の日と、月日の日付が並んだ組（「Friday 11/20」「Friday, 11/20」「金曜11/20」「11/20 (Friday)」。間の時刻は飛ばす）。_day_dates が使う。
# 期限の表現としては別々に切り出すので（「Friday 11/20」は「Friday」だけ・「11/20」だけの deadline も裏付ける）、並びはここで別に確かめる。
# 確かめないと、quote の「Friday に確認し、11/20 に提出」の別の句の曜日と日付を寄せ集めて deadline の「Friday 11/20」を裏付けてしまう。
# 左から重ねずに切り出す（「Monday 11/20, Friday 11/27」の「11/20, Friday」を組にしない）。読点（_day_dates が改行で残す）を挟む並びは、後ろの方が
# 読点を挟まずに自分の相手を持つなら組にしない（「11/19, Friday 11/20」の Friday は 11/20 の、「Friday, 11/23 (Monday)」の 11/23 は Monday の相手）。
# 日付が先のときの曜日は、途中まで縮めて当て直さない（(?>…)）
_DAY = rf"(?:(?<![a-z0-9])(?:{_EN_DAY})(?![a-z])|{_DAY_JA}|{_REL_DAY_JA})"
_DAY_DATE_JOINER = r" ?[-–—:の]? ?"
_DAY_TO_DATE = (
    rf"(?:{_EN_DAY_TIME_JOINER}(?:{_TIME_EN}|{_TIME}|{_TIME_OF_DAY_JA}))? ?"
    rf"(?:\n(?!{_DAY_DATE_JOINER}{_DATE}{_TIME_SUFFIX}{_DAY_DATE_JOINER}{_DAY}))?{_DAY_DATE_JOINER}"
)
_DAY_DATE = re.compile(
    rf"({_DAY}){_DAY_TO_DATE}({_DATE})(?![0-9/])|"
    rf"(?<![0-9/])({_DATE}){_TIME_SUFFIX}(?:{_DAY_DATE_JOINER}({_DAY})|\n((?>{_DAY}))(?!{_DAY_TO_DATE}{_DATE}))"
)
# 時刻の隣のタイムゾーン（「5pm JST」「17:00 GMT+9」「17:00+09:00」「5pm Pacific time」「午後5時（日本時間）」「日本時間の午後5時」）。_zoned_times が使う。
# 期限の表現には足さない（英字の有無で日本語・数字の表現と英語の表現を分けている。_is_japanese_hint）ので、組はここで別に確かめる。
# 確かめないと、quote の「5pm PST」が deadline の「5pm JST」を裏付けてしまう。換算はしない（「JST」と「UTC+9」「日本時間」は別の表現）。
# 「-05:00」は時刻の範囲（「10:00-11:00」）と見分けられないので、「UTC」「GMT」の付いたものだけを取る
# カタカナの地名は続きの先頭からだけ当てる（途中からも当てると、長いカタカナの列で照合の時間が延びる）
_ZONES_EN = (
    "utc|gmt|jst|kst|ist|cst|hkt|sgt|pht|ict|wib|pkt|npt|gst|msk|trt|sast|cet|cest|eet|eest|bst|est|edt|cdt|mst|mdt|pst|pdt|"
    "akst|akdt|hst|hdt|nst|ndt|brt|aest|aedt|acst|acdt|awst|nzst|nzdt"
)
_ZONE_JA = (
    r"(?:(?:日本|東京|韓国|中国|北京|上海|香港|台湾|台北|北米|米国?|英国?|欧州|豪州?|[独仏韓印]|現地|当地|東部|中部|西部|山岳部?|太平洋|大西洋|中央|(?<![ァ-ヶー])[ァ-ヶー]{2,12}){1,3}(?:標準|夏)?時間"
    r"|(?:日本|北米|米国?|英国?|欧州|豪州?|中国|中央|東部|中部|山岳部?|太平洋|(?<![ァ-ヶー])[ァ-ヶー]{2,12}){0,3}(?:協定世界|世界標準|標準|世界)時)"
)
_ZONE_AFTER = re.compile(
    rf" ?(?:まで(?:に)?)?の?(?:in )?((?:(?:utc|gmt) ?[+-](?:1[0-4]|0?\d)(?::?\d{{2}})?|\+\d{{2}}:?\d{{2}}|{_ZONES_EN}|[ecmp]t|z|(?:[a-z]+ ){{1,3}}time|"
    rf"(?:pacific|eastern|central|mountain)(?: (?:standard|daylight))?)(?![a-z0-9]|:\d)|{_ZONE_JA})"
)
_ZONE_BEFORE = re.compile(rf"((?<![a-z0-9])(?:{_ZONES_EN})|{_ZONE_JA}) ?[のでは]? ?$")
_ENDS_WITH_TIME = re.compile(rf"(?:{_TIME_EN}|{_TIME})$")
# 時刻の隣に無くて組にできないタイムゾーン（「5pm Friday EST」「Tokyo time 5pm」）と、時刻の直後の、大文字で始まる知らない語（「5pm XYZ」「5pm New York」
# 「17:00 Asia/Tokyo」。小文字にする前の文字列で探す）。どちらかが残っていれば deadline 全体を句として求める（_has_unpaired_zone）。
# 時刻の後ろにふつうに続く、タイムゾーンではない語（「17時MTG」「5pm Friday」）は除く（_NOT_ZONES。除かないと、タイムゾーンの無い期限まで句の一致を求める）
_LONE_ZONE = re.compile(rf"(?<![a-z0-9])(?:{_ZONES_EN}|[a-z]+ time)(?![a-z0-9])|{_ZONE_JA}")
_UNKNOWN_ZONE = re.compile(r"(?::\d{2}\s?(?i:[ap]\.?m\.?)|\d\s?(?i:[ap]\.?m\.?)|:\d{2}|[時分半])[\s(]{0,3}([A-Z][A-Za-z]+(?:[ /_][A-Z][A-Za-z]+)*)")
_NOT_ZONES = frozenset(
    ("am pm eod eow cob asap mtg pr qa meeting call review deadline zoom teams slack meet sharp today tomorrow tonight yesterday next this last "
     "by on at in or and to until till before after from for the end of").split()
) | frozenset(_WEEKDAYS_EN.split("|")) | frozenset(_WEEKDAY_ABBREVIATIONS_EN)
# 英語の「曜日 + 週」（「friday next week」。後ろの時刻はそのまま残す）。比べる形を「週 + 曜日」にそろえる（_hint_key）
_EN_DAY_THEN_WEEK = re.compile(rf"({_WEEKDAYS_EN})(?:of)?(next|this)week(.*)")


# 数字と数字の間の区切り（空白・「の」・時刻の前の「at」。_hint_text が残した空白）。_hint_key が空白 1 つにそろえる。
# 「at」を区切りとして残さず落とすと、「12/1 at 17:00」が「12/117:00」になり、「12/11 at 7:00」と同じ形になる
# 切り出した表現の中の空白は続かない（_hint_text・_spaced が 1 つにそろえてある）ので、空白は 1 つだけ見る
_DIGIT_JOINER = re.compile(r"(?<=[0-9])(?:\s?(?:の|at)\s?|\s)(?=[0-9])")


def _hint_key(hint: str) -> str:
    """切り出した期限の表現を比べる形にする。大文字小文字・空白・「の」（「来週の金曜」）・時刻の前の「at」を落とし、「曜日」を「曜」に、「本日」を「今日」に、英語の曜日と週の順序をそろえる。
    数字と数字の間の区切り（「2026/12/1 7pm」「2026/12/1の7pm」）だけは空白 1 つにそろえて残す（落とすと「2026/12/17pm」と同じ形になる）"""
    joined = _DIGIT_JOINER.sub(" ", hint.lower())
    key = re.sub(r"at(?=\d|午)", "", re.sub(r"(?<![0-9])\s+|\s+(?![0-9])|の", "", joined)).replace("曜日", "曜").replace("本日", "今日")
    m = _EN_DAY_THEN_WEEK.fullmatch(key)
    return f"{m.group(2)}week{m.group(1)}{m.group(3)}" if m else key


def parse_draft(content: str) -> MeetingSummaryDraft:
    """段 1〜2。"""
    try:
        data = json.loads(content)
    except (ValueError, RecursionError) as e:      # JSONDecodeError（ValueError の子）と、読み取りの上限（整数の桁数・入れ子の深さ）を超えた出力
        raise SchemaValidationError(f"not JSON: {e}") from e
    try:
        return MeetingSummaryDraft.model_validate(data)
    except ValidationError as e:
        # 入力（LLM の出力）は載せない。会議の中身が last_error に残り、深い入れ子では文字列にするだけで RecursionError になる
        raise SchemaValidationError(f"schema mismatch: {e.errors(include_input=False)[:3]}") from e


class SegmentIndex:
    """transcript の行に出した短縮 ID（segment_refs。衝突時は長くする。基本設計 §11.5）→ 完全 ID と正規化テキスト。"""

    def __init__(self, segments: dict[str, str]) -> None:
        self.full_by_short = {short: full for full, short in segment_refs(segments).items()}
        self.norm_by_full: dict[str, str] = {}
        # evidenceSpan は「セグメント本文の文字位置」なので、正規化後ではなく
        # 生テキストに対して照合する必要がある（normalize は句読点を落とし長さを変える）
        self.raw_by_full: dict[str, str] = {}
        for full, text in segments.items():
            self.raw_by_full[full] = text
            self.norm_by_full[full] = normalize(text)

    def resolve(self, ref: str) -> str | None:
        """完全 ID か、行に出した短縮 ID とちょうど一致するときだけ解決する。

        長い ID を切り詰めて短縮 ID と比べない。LLM が作った実在しない ID が、先頭の同じ別の行の引用になる。
        """
        if ref in self.norm_by_full:
            return ref
        return self.full_by_short.get(ref)

    def text_of(self, ids: list[str]) -> str:
        return " ".join(self.norm_by_full.get(i, "") for i in ids)

    def raw_of(self, segment_id: str) -> str | None:
        return self.raw_by_full.get(segment_id)


def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else ({s} if s else set())


def _supported_by(claim: str, quote_norm: str, threshold: float = 0.5) -> bool:
    """claim が quote に裏付けられているかの決定的な近似（v4.0 §66.2 段階2）。

    完全一致を求めると言い換え・要約表現がすべて落ち、含意判定をLLMに任せると
    検証がLLMの出力に依存して意味を失う。claim の文字バイグラムのうち quote に
    現れる割合を見る。全く別の内容を書いた場合は 0 になり、要約的な言い換えは通る。
    落ちた項目は破棄ではなく「要確認送り」（v4.0 §66.2）なので、閾値は控えめにする。

    測るのは語彙の重なりであって含意ではない。quote を否定・反転した claim（「据え置きで決定」に対する
    「据え置きを見送り」、「予定です」に対する「予定ではない」）も、文字の多くが重なれば通る。否定・極性の検査は
    入れない（日本語の否定は語尾・助詞・語彙の言い換えで表れ、決定的な規則では誤検出と見逃しが多い）。
    逐語の quote と根拠位置は段階2 の前段で保証され、UI は採用した項目ごとに根拠リンク（sourceSegmentIds から
    Transcript の該当行へスクロール。基本設計 §18）を出すので、矛盾は利用者が元発言と照らして気づく前提とする
    （基本設計 §12.5 段 3a の既知の制限）
    """
    grams = _bigrams(normalize(claim))
    if not grams:
        return False
    return len(grams & _bigrams(quote_norm)) / len(grams) >= threshold


def _deadline_supported(deadline: str, quote: str) -> bool:
    """deadline が quote に裏付けられているか（段 5）。quote に期限らしい表現があるだけでは通さない。

    deadline に期限の表現（_DEADLINE_HINTS）があれば、そのすべてが quote にも現れることを求める
    （「来週中に11月20日」は「来週」と「11月20日」の両方。quote の「来週」は deadline の「月末」「11月20日」を裏付けない）。
    「来週金曜」のような週と曜日の組は 1 つの表現で、比べるのは _hint_key でそろえた形（「来週の金曜」も同じ）。
    日付と時刻（「11月20日午後5時」）も 1 つの表現で、quote の「11月20日午前9時」は通らない。日付・曜日などの後ろの日本語の時間帯
    （「来週金曜午後」。_TIME_OF_DAY_JA）も同じで、quote の「来週金曜午前」や「来週金曜に確認し、午後に提出」の寄せ集めでは通らない。日付と曜日（「11月20日金曜」）も同じで、
    quote の「11月20日に確認し、金曜に提出」の寄せ集めでは通らず、曜日の付いた quote は曜日の無い deadline「11月20日」も裏付けない。曜日と時刻（「来週金曜9時」）・
    相対の月と日（「来月20日」。後ろの曜日「来月20日金曜」も含む）・番号の付いた週と曜日（「来月第2週金曜」。絶対の年・月の「2027年11月第2週金曜」「11月第2週金曜」、月の無い「来年第2週金曜」も含む）・月の時期と曜日（「11月末金曜」）・「翌週金曜」「翌週末」も同じで、quote の別の句の曜日と時刻や、「来月21日」の「来月」では通らない。
    英語の「last friday」も 1 つの表現で、quote の「friday」では通らない。英語の時刻も同じで、
    曜日・日付と時刻（「next friday 5pm」「friday 17:00」「11/20 5pm」。「at」の有無は問わない）を 1 つの表現として比べ、quote の「next Friday 9am」や
    「friday 9:00 … monday 17:00」の寄せ集めは通らない。英語の曜日・日と日本語の時刻・時間帯（「friday 午後5時」「friday午後」）も同じ。
    表現を部分文字列で比べないのは、「来週」が「再来週」の中に現れるため（findall で切り出すと、「再」の位置で当たるのは
    「再」で始まる候補（「再来週」「再来週末」「再来月」「再来月末」「再来年」「再来年11月20日」）だけなので、それぞれ 1 つの表現になる）。
    月日の付かない相対の年（「来年」「来年末」「来年11月」「来年春」「来年11月第2週」。時期の後ろの曜日「来年11月末金曜」も含む）も 1 つの表現で、quote の「再来年」「来年3月」「来年秋」「来年11月第3週」や、別の句の曜日（「来年11月末に確認し、金曜に提出」）では通らない。
    年度（「来年度11月20日」「来年度11月」「2027年度11月末」）も 1 つの表現で、quote の別の句の年度と月日（「来年度に確認し、11月20日に提出」）や、「度」の無い「来年11月20日」では通らない。
    日付・日本語の表現に付いた英語の時刻は語の境目で終わり、quote の「明日5pmish」は「明日5pm」を裏付けない。
    どの表現も文の終わり（「。」「！」「？」「.」。_sentences）をまたがない。quote の「Friday. 5pm is the call」は「Friday 5pm」を裏付けない
    （「Fri.」「Nov.」「p.m.」の略記の「.」は文の終わりではない）。quote の「来年11月末。金曜に提出」「明日？午後5時」「11/20。17:00」は
    別の文の時期と曜日・日と時刻・日付と時刻なので、deadline の「来年11月末金曜」「明日午後5時」「11/20 17:00」を裏付けない（読点「来年11月末、金曜」は同じ文として問わない）。
    quote の英語の表現は、正規化前の quote で語として現れるものだけを数える（_quote_hints。正規化すると語の境目が消え、
    「Simon day」が「monday」に当たる）。
    曜日・相対の日と月日の日付を並べた deadline（「Friday 11/20」「金曜11/20」）は、表現のすべてに加えて、その 2 つが quote でも並んでいることを求める
    （_day_dates。語順・区切りは問わない）。quote の「Friday に確認し、11/20 に提出」や「Monday 11/20, Friday 11/27」の寄せ集めは通らない。
    時刻にタイムゾーンの付いた deadline（「5pm JST」「11月20日午後5時（日本時間）」）は、quote の同じ時刻にも同じタイムゾーンが付いていることを求める（_zoned_times）。
    quote の「5pm PST」「5pm」や、「5pm JST, 6pm PST」の寄せ集め（「6pm JST」）では通らない。換算はしない（「5pm UTC+9」は「5pm JST」を裏付けない）。
    タイムゾーンの無い deadline は、quote に付いていても通す（_plain_dates の年と同じ。落とすと「日本時間の午後5時」を「午後5時」と書いた項目まで消える）。既知の制限とする。
    列挙に無い漢字の地名（「広州時間」）は「終了時間」などと見分けられないので、タイムゾーンとして確かめない（これも既知の制限）
    相対表現を日付に換算した deadline（quote は「来週」、deadline は「11月20日」）は通さない。換算の基準
    （会議の日付・タイムゾーン）をこの検証は持たず、換算の正しさを確かめられない。
    期限の表現を含まない deadline（「次回の定例まで」）は、正規化した文字列がそのまま quote に現れることを求める。
    英数字で始まる・終わる deadline は、quote の中でも英数字に挟まれない句全体として現れることを求める（_phrase_in）。
    期限の表現と、組にならない週・月・年・時間帯の修飾（「next week 5pm」「5pm next week」「next month 5pm」「friday afternoon」）を併せ持つ deadline は、表現のすべてに加えて
    deadline 全体が句として quote に現れることを求める（時刻だけで比べると修飾が落ち、quote の「this week 5pm」「this month 5pm」が通る）。
    相対の月の時期・週末・相対の日・相対の年・相対の週と月と時刻（「来月上旬午後5時」「来週末午後5時」「明日午後5時」「今日午後5時」「来年度末午後5時」「来月午後5時」）も 1 つの表現で、quote の「今月上旬午後5時」の時刻と別の句の「来月上旬」、
    「明日確認し、明後日午後5時に提出」の「明日」と時刻、「今年度末午後5時に確認し、来年度末に提出」の別の年の時刻、
    「今月午後5時に確認し、来月に提出」の別の月の時刻では通らない。
    部分文字列で比べると、「next week」が「next weekend」の、「end of month」が「end of monthly」の先頭に当たる。
    期限の表現として切り出せない日付（英語の月名の日付「Friday, November 20」、序数「Friday the 20th」、略記の曜日「Fri. 5pm」、曜日に添えた日「来週金曜(20日)」）が残る
    deadline も、表現のすべてに加えて deadline 全体が句として現れることを求める（_has_unmatched_date。曜日だけで比べると、quote の
    「Friday, November 27」が通る）。月名の略記・序数・時刻の前の「at」の違いは問わない（_plain_dates）。
    quote は正規化前のもの（正規化は空白を落とし、語の境目が分からなくなる）。

    確かめるのは期限の表現が quote にあることで、その期限がこの項目のタスクに掛かることではない。1 つの quote に
    複数のタスクと期限がある（「今月上旬に確認し、来月下旬に提出」）と、別のタスクの期限も通る。担当者（段 4）も同じ。
    どの期限・人がどのタスクに掛かるかは係り受けの解析が要り、決定的な規則では誤検出と見逃しが多いので、既知の制限とする
    （基本設計 §12.5 段 4・5。段 3a (4) の否定と同じ扱い。UI の根拠リンクで利用者が元発言と照らす）
    期限表現の前後の向き・範囲の語（「まで」「以降」「から」「以前」「by」「after」）も比べない。deadline の「11月20日まで」は
    quote の「11月20日以降」でも通る（同じ「11月20日」を裏付けとみなす）。向きは期限表現の外の助詞・語で表れ、言い換え（「以後」「より後」
    「を過ぎてから」）も多いので、決定的な規則では誤検出と見逃しが多い。段 3a (4) の否定・極性と同じ理由で既知の制限とする
    """
    d = normalize(deadline)
    wanted = {_hint_key(m) for m in _DEADLINE_HINTS.findall(_hint_text(deadline))}
    if not wanted:
        return _phrase_in(_spaced_sentences(deadline), _spaced_sentences(quote))
    # 時刻に付いたタイムゾーンは表現として切り出されない。落とすと、quote の「5pm PST」が deadline の「5pm JST」を裏付ける
    if not _zoned_times(deadline) <= _zoned_times(quote):
        return False
    # 組にならない週・月・年・時間帯の修飾（「next week 5pm」の「next week」、「friday afternoon」の「afternoon」）は表現として切り出されないので、
    # 時刻だけで比べると修飾が落ち、quote の「this week 5pm」「this month 5pm」が通る。残っていれば deadline 全体が句として quote に
    # 現れることも求める（期限の表現を含まない deadline と同じ扱い）
    if _EN_UNPAIRED_QUALIFIER.search(_DEADLINE_HINTS.sub("", d)):
        return wanted <= _quote_hints(quote) and _phrase_in(_spaced_sentences(deadline), _spaced_sentences(quote))
    # 期限の表現として切り出せない日付（「Friday, November 20」の「November 20」、「来週金曜(20日)」の「20日」）や、組にできないタイムゾーンが残るときも同じ
    if _has_unmatched_date(deadline) or _has_unpaired_zone(deadline):
        return wanted <= _quote_hints(quote) and _phrase_in(_plain_dates(deadline), _plain_dates(quote))
    return wanted <= _quote_hints(quote) and _day_dates(deadline) <= _day_dates(quote)


def _day_dates(text: str) -> set[tuple[str, str]]:
    """並んで現れる（曜日・相対の日, 月日の日付）の組（_DAY_DATE）。どちらも _hint_key でそろえ、語順は問わない。文の終わりはまたがない。"""
    pairs: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        joined = "\n".join(_spaced(part).strip() for part in re.split("[,、]", sentence))
        for day, date, date_first, day_last, day_after_comma in _DAY_DATE.findall(_SPACE_BESIDE_JA.sub("", joined)):
            pairs.add((_hint_key(day or day_last or day_after_comma), _hint_key(date or date_first)))
    return pairs


def _zoned_times(text: str) -> set[tuple[str, str]]:
    """時刻で終わる期限の表現と、その隣（後ろを優先）のタイムゾーンの組。日付・曜日の付いた時刻は、付いたままの表現（_hint_key）で組にする。
    前の時刻の後ろに付いたタイムゾーン（「5pm JST, 6pm PST」の「JST」）は、次の時刻の前に付いたものとはみなさない。文の終わりはまたがない。"""
    pairs: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        s = _SPACE_BESIDE_JA.sub("", _spaced(sentence))
        used = 0
        for hint in _DEADLINE_HINTS.finditer(s):
            if _ENDS_WITH_TIME.search(hint.group(0)) is None:
                continue
            after = _ZONE_AFTER.match(s, hint.end())
            zone = after or _ZONE_BEFORE.search(s, used, hint.start())
            if zone is not None:
                pairs.add((_hint_key(hint.group(0)), zone.group(1).removesuffix(" time").replace(" ", "")))
            used = after.end() if after is not None else hint.end()
    return pairs


def _has_unpaired_zone(deadline: str) -> bool:
    """時刻のある deadline に、時刻との組（_zoned_times）にできないタイムゾーンがあるか。あれば、切り出した表現だけではタイムゾーンを確かめていない。"""
    if not any(_ENDS_WITH_TIME.search(m) for m in _DEADLINE_HINTS.findall(_hint_text(deadline))):
        return False
    paired = {zone for _, zone in _zoned_times(deadline)}
    found = [m.group(0).removesuffix(" time") for m in _LONE_ZONE.finditer(_spaced(deadline))]
    for m in _UNKNOWN_ZONE.finditer(unicodedata.normalize("NFKC", deadline)):
        found.append("".join(itertools.takewhile(lambda word: word not in _NOT_ZONES, re.split("[ _]", m.group(1).lower()))))
    return any(z != "" and not any(z in p or p in z for p in paired) for z in found)


def _has_unmatched_date(deadline: str) -> bool:
    """期限の表現を切り出した残りに、数字か、英語の月名・略記の曜日（「Fri.」）があるか。あれば、切り出した表現（曜日・時刻）だけでは日付を確かめていない。"""
    rest = _DEADLINE_HINTS.sub(" ", _hint_text(deadline))
    return re.search(r"[0-9]", rest) is not None or any(p.search(_spaced(deadline)) for p in (_MONTH_EN, _WEEKDAY_ABBR_EN))


def _plain_dates(text: str) -> str:
    """英語の日付の書き方の違いをそろえる：月名は先頭 3 文字、序数は数字だけ（「November 20th」→「nov 20」）、時刻の前の「at」は落とす
    （_hint_key と同じ）。日と月の順序（「20 November」と「November 20」）はそろえず、別の書き方として比べる（通さない側に倒す）。
    年は、deadline にあれば quote にも求める。deadline に無ければ問わない（句の一致なので、quote の「November 20, 2026」は「November 20」を含む）。"""
    s = _MONTH_EN.sub(lambda m: m.group(0)[:3], _spaced_sentences(text))
    return _AT_BEFORE_TIME.sub("", _ORDINAL_EN.sub(r"\1", s))


def _quote_hints(quote: str) -> set[str]:
    """quote の期限の表現（_hint_key でそろえた形）。どの表現も文の終わりをまたがない（_sentences）。

    日本語・数字の表現は正規化した文字列（_hint_text。文の終わりは改行で、数字と数字の間の区切りは空白で残す）から切り出す（区切りの違い「来週、金曜」を問わず、文の終わりはまたがない）。英語の表現（英字を含むもの）は
    そこから捨て、正規化前の quote（_spaced。区切りを空白に置き換える）から語の境目つきで切り出す（_EN_DEADLINE_HINTS）。
    正規化した文字列では語の境目が分からず、「Simon day」が「monday」に、「meow」が「eow」に当たる。
    日付・日本語の曜日に付いた英語の時刻（「11/20 5pm」の「5pm」）は日本語の表現（「11/20 5pm」）が使ったので、英語の表現からは除く
    （_ATTACHED_TIME_EN。除かないと時刻だけの deadline「5pm」を裏付ける）。別の句の時刻だけの表現（「11/20 9am、確認は5pm」の「5pm」）と、
    別の文の時刻（「11/20。5pm」の「5pm」）は残す
    """
    english = {_hint_key(m) for sentence in _sentences(quote)
               for m in _EN_DEADLINE_HINTS.findall(_SPACE_BESIDE_JA.sub("", _ATTACHED_TIME_EN.sub(r"\1", _spaced(sentence))))}
    # 語の途中に当たった英語の日（「Simon day 午後5時」の「monday午後5時」）は外し、後ろの時刻を時刻だけの表現として数える
    hints = (m if _hint_key(m) in english else _EN_DAY_PREFIX.sub("", m) for m in _DEADLINE_HINTS.findall(_hint_text(quote)))
    return english | {_hint_key(m) for m in hints if _is_japanese_hint(m)}


def _is_japanese_hint(hint: str) -> bool:
    """日本語・数字の表現か。英字を含むものは英語の表現（_EN_DEADLINE_HINTS が語の境目つきで切り出す）。
    日付の後ろの英語の時刻（「11月20日5pm」）と時刻の前の「at」（「11/20at17:00」）だけは日付と 1 つの表現なので、英字として数えない
    （時刻だけの「5pm」は英語の表現）。"""
    rest = _TRAILING_TIME_EN.sub("", re.sub(r"at ?(?=\d)", " ", hint))
    return rest != "" and not re.search(r"[a-z]", rest)


# normalize（merge/normalize.py の _PUNCT）が落とす文字。_phrase_in は落とさずに空白へ置き換え、語の境目として残す
_SEPARATORS = re.compile(r"[。、，．,.!?！？「」()（）\[\]【】…・\s　]+")


# 数字と数字の間と、「am」「pm」と英字の間にある区切り（_SEPARATORS と同じ文字の並び）。_hint_text が空白 1 つで残す。
# 後者を落とすと、「11/20 at 5pm sharp」が「5pmsharp」になり、時刻が語の境目で終わらない（_TIME_SUFFIX の「5pmish」と見分けられない）
_DIGIT_GAP = re.compile(rf"(?<=[0-9]){_SEPARATORS.pattern}(?=[0-9])|(?<=[ap]m){_SEPARATORS.pattern}(?=[a-z])")


# 文の終わり（NFKC 後。「！」「？」は半角に、半角の「｡」は「。」になる）。
_SENTENCE_END = re.compile(r"[。!?]+")
# 「.」（「．」も NFKC で「.」になる）は、後ろが空白・文末（閉じる引用符・括弧は挟んでよい）か、英字の後ろの数字（「Friday.5pm」）のときだけ
# 文の終わりの候補にする。数字の間（「2026.12.1」）と語の中（「p.m」）は含めない。前の語（1 つ目の組）が略記なら文の終わりではない（_sentences）。
# 前の語は末尾の 6 文字まで取る。略記は長くて 5 文字（「thurs」）なので、6 文字取れた語は略記ではない。長さを限らないと、長い英字の列で照合の時間が延びる
_PERIOD = re.compile(r"([a-z]{0,6})\.(?=[\"'”’)\]」』]{0,8}(?:\s|$)|(?<=[a-z]\.)[0-9])")
# 数字の後ろの「a.m.」「p.m.」（「5 p.m.」「5:30 P.M.」。NFKC・小文字の後）。「.」を取って「am」「pm」にそろえる（_sentences）
_DOTTED_AM_PM = re.compile(r"(?<=\d)(\s{0,3})([ap])\.\s{0,3}m(?:\.|(?![a-z0-9]))")
# 「.」を付けて書く略記：月名と曜日。1 文字の語（「p.m.」の「m」）も略記として扱う。「may」は略記ではなく月名そのものなので除く
_ABBREVIATIONS_EN = (frozenset(_MONTHS_EN) - frozenset(_MONTHS_EN.values())) | frozenset(
    ("sept", *_WEEKDAY_ABBREVIATIONS_EN))


def _sentences(text: str) -> list[str]:
    """NFKC・小文字にして文に分ける。別の文の曜日と時刻（「Friday. 5pm is the call」）を寄せ集めて 1 つの期限にしないために使う。

    時刻の「5 p.m.」は、ここで「5 pm」にそろえる。期限の表現を切り出す文字列（_hint_text・_spaced）はどちらもここを通る。そろえないと、
    区切りを空白に置き換える _spaced では「5 p m」になって時刻と読めず、quote をそのまま写した期限まで落とす
    """
    def end(m: re.Match[str]) -> str:
        word = m.group(1)
        return m.group(0) if len(word) == 1 or word in _ABBREVIATIONS_EN else word + "。"
    lowered = _DOTTED_AM_PM.sub(r"\1\2m", unicodedata.normalize("NFKC", text).lower())
    return _SENTENCE_END.split(_PERIOD.sub(end, lowered))


def _hint_text(text: str) -> str:
    """期限の表現を切り出す文字列。normalize と同じ形にし、文の終わりを改行 1 つで、数字と数字の間・英語の時刻と英字の間の区切りを空白 1 つで残す。

    normalize は区切りを落とすので、「2026/12/1 7pm」が「2026/12/17pm」になり、日と時刻の数字がつながって 17 日と読める
    （quote の「2026/12/17」が裏付けてしまう）。「12/1 17:00」も「12/117:00」になり「12/11」と「7:00」に切れる。
    文の終わり（「。」「！」「？」「.」。_sentences）も落とすと、quote の「来年11月末。金曜に提出」が「来年11月末金曜」になり、別の文の時期と曜日を
    寄せ集めて deadline の「来年11月末金曜」を裏付けてしまう。空白で残すと、時刻の前の空白を許す表現（_TIME_SUFFIX の「明日 午後5時」、
    数字の間の「11/20 17:00」）が文をまたいでつながるので、どの表現も当てない改行で残す。読点・「の」は従来どおり落とす（「来週、金曜」を問わない）。
    deadline と quote の両方をこれで切り出し、_hint_key が数字の間の区切りの書き方（空白・読点・「の」）を空白 1 つにそろえる
    """
    return "\n".join(" ".join(_SEPARATORS.sub("", part) for part in _DIGIT_GAP.split(sentence)) for sentence in _sentences(text))


def _spaced(quote: str) -> str:
    """normalize と同じ NFKC・小文字にし、normalize が落とす区切りを空白に置き換える（語の境目を残す）。"""
    return _SEPARATORS.sub(" ", unicodedata.normalize("NFKC", quote).lower())


def _spaced_sentences(text: str) -> str:
    """_spaced を文ごとに行い、文の終わりを改行 1 つで残す（_phrase_in が比べる形）。"""
    return "\n".join(s for s in (_spaced(sentence).strip() for sentence in _sentences(text)) if s)


def _is_ascii_alnum(c: str) -> bool:
    return c.isascii() and c.isalnum()


def _phrase_in(phrase: str, quote: str) -> bool:
    """phrase が、quote に句全体として現れるか。どちらも _spaced_sentences でそろえた形で渡す。

    比べるのは normalize と同じ形（NFKC・小文字・区切りの無視）なので、区切りの位置の違い（「next week」と「nextweek」）は問わない。
    文の終わりは、phrase にもあるときだけまたぐ（「November 20. 5pm is the call」は「november 20 5pm」に当たらない）。
    phrase の先頭・末尾が英数字なら、quote の中でその外側が英数字でないことを求める（「next week」は「next weekend」に当たらない）。
    日本語は語の境目を文字から決められないので、先頭・末尾が英数字でなければ外側を見ない（「次回の定例まで」は「次回の定例までに」に当たる）
    """
    if phrase == "":
        return False
    body = " *\n *".join(" *".join(re.escape(c) for c in sentence if c != " ") for sentence in phrase.split("\n"))
    before = r"(?<![a-z0-9])" if _is_ascii_alnum(phrase[0]) else ""
    after = r"(?![a-z0-9])" if _is_ascii_alnum(phrase[-1]) else ""
    return re.search(before + body + after, quote) is not None


# ラテン文字（アクセント付きを含む。NFKC・小文字の後）と数字。名前がこの文字で始まる・終わるときだけ、外側にこの文字が続かないことを求める（_name_in）
_LATIN_ALNUM = r"[a-z0-9\u00df-\u00f6\u00f8-\u024f\u1e00-\u1eff]"


def _name_in(name: str, quote: str) -> bool:
    """担当者の name が、quote に名前として現れるか（段 4）。

    normalize は空白を落とすので、その形の部分文字列で比べると、「Ken」が「token」に、「Ina」が「in a」に当たる。区切りを空白で残した形（_spaced）で比べ、
    ラテン文字の名前は、語の途中・語をまたいだ並びでは通さない（「Suzukiさん」「Ken's」は通る。日本語の文字と記号は語の境目）。
    期限の _phrase_in は使わない（文字の間のどこにでも空白を許すので、「in a」が「Ina」に当たる）。
    日本語は語の境目を文字から決められないので部分文字列で比べ（「田中」は「田中さん」に当たる）、日本語の文字の隣の空白・中黒の有無は問わない
    （「田中 太郎」と「田中太郎」）。文の終わりでは分けない（分けると「Dr. Smith」が「Dr Smith」に当たらない）
    """
    s = _spaced(name).strip()
    if s == "":
        return False
    latin = re.compile(_LATIN_ALNUM)
    parts = [re.escape(s[0])]
    for i in range(1, len(s)):
        if s[i] == " ":
            continue
        gap = s[i - 1] == " "
        before = s[i - 2] if gap else s[i - 1]      # _spaced は区切りの並びを空白 1 つにする
        joiner = (" " if gap else "") if latin.match(before) and latin.match(s[i]) else " ?"
        parts.append(joiner + re.escape(s[i]))
    head = f"(?<!{_LATIN_ALNUM})" if latin.match(s[0]) else ""
    tail = f"(?!{_LATIN_ALNUM})" if latin.match(s[-1]) else ""
    return re.search(head + "".join(parts) + tail, _spaced(quote)) is not None


def _resolved_span(span: EvidenceSpan, index: SegmentIndex) -> EvidenceSpan:
    """保存する根拠位置の segmentId を完全 ID にする（sourceSegmentIds と同じ形。位置はそのまま。§11.5）。

    LLM は短縮 ID で返す。短縮 ID のまま保存すると、「evidenceSpan.segmentId は sourceSegmentIds のどれか」が成り立たない。
    採用する項目は _check_evidence で解決できることを確かめ済み
    """
    full = index.resolve(span.segmentId)
    return span if full is None else span.model_copy(update={"segmentId": full})


def _check_evidence(ids: list[str], quote: str, span: EvidenceSpan, index: SegmentIndex) -> tuple[str, list[RejectionReason]]:
    """戻り値は (正規化済み quote, 却下理由)。ids は解決済みの完全IDであること。"""
    reasons: list[RejectionReason] = []
    # LLM には短縮IDを渡しているので、span 側も同じ解決を通す（§11.5）
    target = index.resolve(span.segmentId)
    if target is None or target not in ids:
        # 引用していないセグメントを根拠位置に指定させない
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    raw = index.raw_of(target)
    if raw is None:
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    if not (0 <= span.start < span.end <= len(raw)):
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    if quote == "":
        return "", ["QUOTE_NOT_VERBATIM"]
    if quote not in raw:
        reasons.append("QUOTE_NOT_VERBATIM")          # 逐語一致しない＝本文にない文を引用した
    elif raw[span.start:span.end] != quote:
        reasons.append("EVIDENCE_SPAN_MISMATCH")      # 本文にはあるが位置指定が別の場所
    return normalize(quote), reasons


def _check_ids(ids: list[str], index: SegmentIndex, unresolved: list[str]) -> tuple[list[str], list[RejectionReason]]:
    if not ids:
        return [], ["SEGMENT_ID_EMPTY"]
    resolved: list[str] = []
    reasons: list[RejectionReason] = []
    for ref in ids:
        full = index.resolve(ref)
        if full is None:
            unresolved.append(ref)
            if "SEGMENT_ID_NOT_FOUND" not in reasons:
                reasons.append("SEGMENT_ID_NOT_FOUND")
        else:
            resolved.append(full)
    return resolved, reasons


def validate(draft: MeetingSummaryDraft, index: SegmentIndex) -> tuple[MeetingSummaryDraft, list[RejectedItem], list[str]]:
    """段 3〜7。戻り値は (採用分, rejected, unresolved ids)。

    決定事項・ActionItem は段階2（v4.0 §66.2）を通ったものだけを採用分に載せる。
    落ちた項目は rejected に入り、呼び出し側が「要確認」として利用者に提示する。
    MeetingSummary として確定するのはこの採用分だけである。
    """
    unresolved: list[str] = []
    rejected: list[RejectedItem] = []
    seen: set[tuple[str, str]] = set()      # 採用した項目だけを入れる。落ちた項目を入れると、同じ内容の後の正しい項目まで重複として落ちる

    topics: list[SummaryTopic] = []
    for t in draft.topics:
        ids, reasons = _check_ids(t.sourceSegmentIds, index, unresolved)
        key = ("topic", normalize(t.title))
        if key in seen:
            reasons.append("DUPLICATE")
        if reasons:
            rejected.append(RejectedItem(kind="topic", item=t.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            topics.append(SummaryTopic(title=t.title, description=t.description, sourceSegmentIds=ids))

    decisions: list[SummaryDecision] = []
    for d in draft.decisions:
        ids, reasons = _check_ids(d.sourceSegmentIds, index, unresolved)
        quote_norm, quote_reasons = _check_evidence(ids, d.quote, d.evidenceSpan, index)
        reasons.extend(quote_reasons)                               # 段階2（v4.0 §66.2）
        if not quote_reasons and not _supported_by(d.text, quote_norm):
            reasons.append("CLAIM_NOT_SUPPORTED")
        key = ("decision", normalize(d.text))
        if key in seen:
            reasons.append("DUPLICATE")
        if reasons:
            rejected.append(RejectedItem(kind="decision", item=d.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            decisions.append(SummaryDecision(text=d.text, sourceSegmentIds=ids, quote=d.quote,
                                             evidenceSpan=_resolved_span(d.evidenceSpan, index)))

    actions: list[SummaryActionItem] = []
    for a in draft.actionItems:
        ids, reasons = _check_ids(a.sourceSegmentIds, index, unresolved)
        quote_norm, quote_reasons = _check_evidence(ids, a.quote, a.evidenceSpan, index)
        reasons.extend(quote_reasons)
        # 担当者・期限は引用元セグメント全体ではなく quote に現れることを求める。
        # セグメント全体を根拠にすると、同じセグメントに出てくる別人の名前を
        # 担当者として書いた項目が通ってしまう（v4.0 §66.1 の典型的な失敗）
        # どちらも正規化前の quote で比べる（語・句の境目を見る。_name_in・_deadline_supported）。根拠位置で落ちた（quote_norm が空）なら quote を根拠にしない
        evidence = a.quote if quote_norm else ""
        if a.assignee and not _name_in(a.assignee, evidence):
            reasons.append("ASSIGNEE_NOT_IN_TRANSCRIPT")            # 段 4（v4.0 §63）
        if a.deadline and not _deadline_supported(a.deadline, evidence):
            reasons.append("DEADLINE_NOT_IN_TRANSCRIPT")            # 段 5
        if not quote_reasons and not _supported_by(a.task, quote_norm):
            reasons.append("CLAIM_NOT_SUPPORTED")
        key = ("action", normalize(a.task))
        if key in seen:
            reasons.append("DUPLICATE")                             # 段 6
        if reasons:
            rejected.append(RejectedItem(kind="actionItem", item=a.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            actions.append(SummaryActionItem(task=a.task, assignee=a.assignee, deadline=a.deadline, sourceSegmentIds=ids,
                                             quote=a.quote, evidenceSpan=_resolved_span(a.evidenceSpan, index)))

    if not draft.summary.strip():                                   # 段 7
        raise BusinessValidationError("summary is empty")
    accepted = MeetingSummaryDraft(summary=draft.summary, topics=topics, decisions=decisions, actionItems=actions)
    return accepted, rejected, unresolved


def to_dict(obj: Any) -> dict[str, Any]:
    return obj.model_dump() if hasattr(obj, "model_dump") else dict(obj)
