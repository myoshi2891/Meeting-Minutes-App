# 進捗と次の作業

最終更新: 2027-01-02（9 回目。レビュー指摘 1 件（インライン 1）：Phase 3 server の設計書。圧縮ファイルから作り直した Chunk の行に `codec` と `sha256_flac` を残す。対応・未コミット。その前は同日の（8 回目。レビュー指摘 1 件（インライン 1）：Phase 2 サーバーの実装・テスト、Phase 2 server。最初の要求を渡せなかった STT のプールのプロセスを残さない。対応・コミット済み（0b98a1d・0f8be79・06df190・cf99a5b）。その前は同日の（7 回目。レビュー指摘 1 件（インライン 1）：Phase 2 サーバーの実装・テスト、Phase 2 server。資源の不足で新しいプールを作れなくても、落ちた・固まった STT のワーカーを塞がったままにしない。対応・コミット済み（e9eeac6・92e60af・aa980b1・7259db1）。その前は同日の（6 回目。レビュー指摘 4 件：Phase 2 サーバーの実装・テスト、Phase 2 server。空きを待つ要求があっても落ちたワーカーの要求を OOM にする、ワーカーに届く前に取り消された要求のモデルを数えない、Windows で失敗するテスト。3 件を対応（うち 1 件は一部有効）、録音の読み取りの上限の 1 件は対応済みと確かめてスキップ・コミット済み（b4fb7ee・155c802・cbbd3cb・b7c46fc）。その前は同日の（5 回目。レビュー指摘 1 件（インライン 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・確認項目書。退けた録音を戻すとき、移した先を必ず同期してから退けた側を消す。対応・コミット済み（5c8b4c3・33d18ce・465be02・4fad723・86ed996）。その前は同日の（4 回目。レビュー指摘 2 件（インライン 2）：Phase 2 サーバーの実装・テスト、Phase 2 server・Phase 3 server・確認項目書。壊れた控えを退けた控えで置き換える、録り直した録音を取り戻す手順で必ず先にディレクトリを移させる。2 件とも対応・コミット済み（2723f75・841b875・e945fe6・0832517・715b650・d5a9aa8）。その前は同日の（3 回目。レビュー指摘 5 件（インライン 2・Minor 3）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・Phase 3 client・確認項目書。照合で読む録音の 1 件ごとの上限、内容の違う退けた録音を残す、補完の一覧を渡せなかったときの保留、並べ方の規則 (a) に `job` も含める、取り消しのテストの確定。5 件とも対応・コミット済み（fe2ba79・76740dc・dd20fe2・628a8a9・e14f94a・c915575）。その前は同日の（2 回目。レビュー指摘 2 件（インライン 1・Minor 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・Phase 3 server・確認項目書。退けた録音を消す前の同期、会議の削除の前の照合をイベントループの外へ。2 件とも対応・コミット済み（b3c67bc・41cad64・8dd3488・aa3d381・ac024b7・99ff19b）。その前は同日の（1 回目。Dependabot #16：vite を 7.3.8 へ更新。同時に渡されたレビュー指摘 4 件は 2027-01-01（3 回目）と同じもので、対応済みと確かめてスキップ。コミット済み（83d6959・1e63b86・3b6917e・1acced6・b45186e・eb74e29・1b12870。2027-01-01（3 回目）の分を含む）。その前は 2027-01-01（3 回目。レビュー指摘 4 件（インライン 3・Minor 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server・確認項目書。容量が同じ GPU の予算、読めない録音の一覧、期限と同時に終わった STT のワーカー、取り消された書き込みの待ち方。4 件とも対応・未コミット。その前は同日の（2 回目。レビュー指摘 3 件（インライン 2・Minor 1）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・Phase 3 client / server・確認項目書。別の世代の録音がある場所に会議の控えを書かない（作成・再送・確定を 1 か所で判定）、録音の照合を連番の数で行う、一覧の要求と重なった `jobs` の並べ方の規則（設計だけ）。3 件とも対応・コミット済み（33968dd・144a182・e9236c1・25fcd1a・36aee83・7c2cc36）。その前は同日の（1 回目。レビュー指摘 2 件（アーキテクチャ）：2026-12-28（2 回目）に対応したものと同じ指摘。STT の予算は対応済みと確かめてスキップ。録音の世代は、会議の登録の再送が失われた控えを今の行の世代で書き直す経路が残っていたので対応。Phase 2 サーバーの実装・テスト、Phase 2 / 3 server・コミット済み（39e80ef・71b01af・799f093・63432bf・52d43b8）。その前は 2026-12-28（2 回目。レビュー指摘 2 件（アーキテクチャ）と SonarQube Cloud（PR #18）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server・確認項目書。DB を古いバックアップに戻したときに、同じ ID で録り直した別の世代の録音を混ぜない・消さない、STT のワーカーがモデルを替える間は前のモデルも予算に数える、Reliability（High）1 件ほか保守性 33 件。すべて対応・コミット済み（32db382・b2aa2f6・95bfec8・96d4fc5・199d672・21985f7）。その前は同日の（1 回目。過去のものを含むレビュー指摘のまとめ：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 client / server・確認項目書。まだ有効だった指摘を対応し、対応済みのものは確かめてスキップ、利用者判断のもの（会議 ID の再利用・Cookie・起動順）はコードを変えていない・コミット済み（b75c5f9・91b6041・f52e750・e7411f6・c58db76・33f6133）。その前は 2026-12-27（6 回目。レビュー指摘 6 件（インライン 2・アーキテクチャ 4）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server。時計が戻ったときのジョブの順序、期限のタイムゾーン、行が消えた要約・STT の推論との排他の 3 件を対応し、会議 ID の再利用の 3 件は T-recreate に記録済み（利用者判断）・コミット済み（23f34fe・d235f1d・fcaae64・e66a85e・5bf559d）。その前は同日の（5 回目。レビュー指摘 2 件（インライン 1・アーキテクチャ 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計。期限の年度と月日の組を対応し、アーキテクチャの 1 件（作り直した会議への処理の要求）は再現して T-recreate に足した（利用者判断。コードは変えていない）・コミット済み（b44459f・8221807・9ace197・b7292d0）。その前は同日の（4 回目。レビュー指摘 7 件（インライン 4・アーキテクチャ 3）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・確認項目書。LLM の出力が JSON の読み取りの上限を超えたときの再生成、テスト 2 件の見逃し、Phase 1 の原因のログ（LG-01）は未達。インライン 4 件を対応し、アーキテクチャの 3 件はコードを変えていない（起動順は確認済み、Cookie と会議 ID の再利用は利用者判断）・コミット済み（84bef0a・55aca76・69daa4b・d7d976e・026711a）。その前は同日の（3 回目。レビュー指摘 5 件（インライン 3・Minor 1・アーキテクチャ 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server。書き込みロックの中の有無の確かめ直しと同期の上限、期限の曜日と日付の組、控えを読むテストの UTF-8、ハンドラのイベントの確定、`settle_deletions` の起動順の確認。4 件を対応し、アーキテクチャの 1 件は設計どおりと確かめた（変更なし）・コミット済み（32558f8・c167946・ae503dc・ac9183f・57fc263）。その前は同日の（2 回目。レビュー指摘 5 件（インライン 5）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server。書き込みロックの中の録音の照合の上限、merge の結果とジョブの完了を 1 トランザクションに、担当者の名前の語の境目、置き換わった重複の見直し、モデルのロックのテスト。すべて有効として対応・コミット済み（5ad33a0・cb1d63d・9d853b2・89add72・4e18b92）。その前は同日の（レビュー指摘 7 件（インライン 5・アーキテクチャ 2）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 server・確認項目書。消えたジョブの見分け方（`jobsGeneration` を廃止）、要約の実行中の再生成、期限の英語の曜日と日本語の時刻、リンクを作るテスト、起動時の録音の削除の前の同期。6 件を対応し、Cookie 認証（AU-10）の 1 件は利用者判断のまま・コミット済み（6ffca81・2f31b21・dafbaa1・028934f・4add46f・c0ef044）。その前は 2026-12-26（6 回目。レビュー指摘 5 件（インライン 2・Nitpick 2・アーキテクチャ 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server・確認項目書。中断した会議の削除で録音を欠けさせない、「午後5:30」の午前・午後、テスト 3 件（残した行の全件比較、共有のハンドラ、SSE の待ちの上限）。すべて有効として対応・コミット済み（609efa4・ae9b3c4・8eba00f・23411b4・bf13835・52ebe45）。その前は同日の（5 回目。レビュー指摘 5 件（インライン 4・アーキテクチャ 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server・確認項目書。残っていない版の transcript、モデル取得の後の選び直しの失敗、`import *` の検査、同期誤差の期待値、手動 STT の lease 切れと小さいモデル。すべて有効として対応・コミット済み（000c508・c7ca3fb・c68a4b5・e35933f・b2a106e・778fafa）。その前は同日の（4 回目。レビュー指摘 5 件（インライン 4・アーキテクチャ 1）：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server。STT の再実行の途中の要約の再生成、メモリ不足の判定、期限の「今日」「昨日」、読み込み中のモデルの置き換え、録音の欠損とジョブの失敗を一緒に記録。すべて有効として対応・コミット済み（3c2c83d・08095a7・c099dab・a0f81a2・4ccf3e0）。その前は同日の（3 回目。レビュー指摘 9 件：Phase 2 サーバーの実装・テスト、Phase 2 server・基本設計・Phase 3 server・確認項目書。ディスク満杯の 507 と巻き戻し、ノートの `null` と省略、無音 Chunk のサンプリング STT、VAD のコミット後の lease 切れ、「today」「yesterday」、重複を比べる境界、モデルの取り直し、010 の連番の引き継ぎ。すべて有効として対応・コミット済み（9bc5f82・5d2a2d3・5d7553f・0a058df・66a6528・143744f）。その前は同日の（2 回目。レビュー指摘 6 件（インライン 4・アーキテクチャ 2）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 client / server。確定の前のディレクトリの同期、続いていない Chunk の Overlap、修復の後の VAD・STT の再開、STT の結果とジョブの完了を 1 トランザクションに、作り直したジョブの順序（`creation_seq`）、欠けた列と null の区別。すべて有効として対応・コミット済み（140c3a6・5a6dbd9・7232afa・d5facc2・e40a610）。その前は同日の（レビュー指摘 8 件（インライン 6・Minor 2）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 client / server。LLM の応答の上限、待機中の STT のワーカーが抱えるメモリ、期限の略記の曜日と「at」、Overlap の端数、VAD の最後の短い窓、起動時の照合の読み取り、ジョブの一覧の取り込み。すべて有効として対応・コミット済み（fb96860・e2a2740・bebbcbd・38c064b・2a8ee5f）。その前は 2026-12-25（2 回目。レビュー指摘 8 件（インライン 4・Minor 1・Nitpick 1・アーキテクチャ 2）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 client / server。確定の応答を失ったブラウザの登録し直し、あふれた SSE の購読、手動 STT の全件イベント、落とす前のモデル、回数切れの後の小さいモデル、一覧の後着、ジョブの行の検査。すべて有効として対応・コミット済み（2e4dd11・eb01bf7・8902597・366e323・5f3f4de）。その前は同日の（レビュー指摘 13 件（インライン 10・アーキテクチャ 3）と SonarQube Cloud の品質ゲート：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 client / server・確認項目書。ジョブの全件イベント、再送の前の同期、欠けた録音の一覧、落としたモデルの引き継ぎ、LLM の予算、`p.m.`、Reliability の 7 件ほか。アーキテクチャの 1 件（削除した会議 ID）は利用者判断（T-recreate）で未実装。コミット済み（8a9b7e4・07061fa・812b046・e4b327a・286d2d5・ba09e01）。その前は 2026-12-24（2 回目。レビュー指摘 19 件（インライン 15・Minor 1・アーキテクチャ 3）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 server・確認項目書。会議の世代（`generation`）、`DELETE` の `If-Match` 必須、作り直した会議のノートの最初の revision、再送の応答前の確かめ直し、ジョブのイベント、実際に読むモデルでの重ねの判定、Reduce の多段化、英語の期限の文の終わり、ディレクトリの同期ほか。すべて有効として対応・コミット済み（cc200cc・2ff49db・cf17b42・03d34ac・8cd16f0・6194292）。その前は同日の（レビュー指摘 20 件（インライン 15・Minor 2・アーキテクチャ 3）：Phase 2 サーバーの実装・テスト、Phase 2 client / server・基本設計・Phase 3 server・確認項目書。STT と要約の双方向の排他、確定直前の録音の欠け、本文の受信中に作り直された会議、大文字小文字だけが違う会議 ID、ノートの revision、期限の月名の日付、同点の重複ほか。すべて有効として対応・コミット済み（a2f67f9・92c09d9・c0755e4・fe88d86・2b6d8c0・896536f）。その前は 2026-12-23（2 回目。レビュー指摘 24 件：Phase 2 サーバーの実装・テストと Phase 2 / 3 server・基本設計・確認項目書。会議の削除（録音を消せるまで会議を残す）・PUT と確定の競合・確定前の `exclude-failed`・ノートの `If-Match` 必須・要約の検証・英語の重複判定・VAD の集計・モデルの選定・Ollama のプロキシ・lease の延長ほか。すべて有効として対応・未コミット。その前は同日の（利用者判断 3 件：T-mark-retry を「下書きの書き直しの成功で保存を再開」に決めて Phase 2 client の設計書に反映、Phase 2 サーバーを `phase1.py` と並べて配置（Step 2-a のうちサーバー設計書 §1.2 の 1・2。動いているのは今も `phase1.py`）、依存に psutil・pytest-asyncio を追加（uvicorn は素のまま）・未コミット。その前は 2026-12-19（レビュー指摘 1 件：本ファイルの T-win-acl の、実機で通す Windows の Python の版を、1 つの境目ではなく系列ごとの範囲（3.11 系は 3.11.10・3.12 系は 3.12.4・3.13 以降は 3.13.0b1。英語以外の Windows では 3.13.0b2）に書き直した。指摘の「3.12.3 を通す」は設計（CVE-2024-4030 の修正が無い版を断る）と逆なのでスキップ・未コミット。その前は 2026-12-18（レビュー指摘 1 件：Phase 2 client §10 `applyDraft` のエコーの判定を、`this.state.json` ではなくエディタに渡した時点で控えた内容（`shownContent`）と比べるように変え、回帰テストを 1 件足した・未コミット。その前は 2026-12-16（レビュー指摘 1 件：Phase 3 server §19・§22 の表と TL-03（`doctor --init-tls` で作り直したら、動いている `serve --tls` を再起動してから各端末で受け入れ直す）を対応・未コミット。その前は 2026-12-15（2 回目。レビュー指摘 3 件：Phase 2 client（印の書き込みを待つ間に入った編集が自分の分として 3 回試すのは、エコーか `onError` の中の編集が保存を予約し直すときだけと書き直し、エコーの無い経路のテストを 2 件足した。指摘の「予約し直す編集が無くても上限まで自動で試す」は既存の契約（1 回の失敗で offline）を変えるので採らず、T-mark-retry で利用者判断に回した）・基本設計 §15（英語以外の Windows では 3.13.0b1 の `mkdir(mode=0o700)` が `OSError` で失敗するので 3.13.0b2 以上を勧める）・Phase 2 server §14（`handle_transcribe` の置き換えの本文の staged の条件と merge ジョブの削除をコードと §22 の表にそろえた）の 3 件とも対応・未コミット。その前は 2026-12-15（レビュー指摘 3 件：Phase 2 server（期限の表現が文の終わり「。」「！」「？」をまたがない）・Phase 3 server と TL-03（TLS の作り直しは前と同じ `--host` で、証明書は各端末で受け入れ直す）・Phase 2 / 3 server（Windows の版の境目を正式版の 5 つ組で比べ、3.11.10rc1・3.12.4rc1 も断る）を対応。基本設計 §12.5 段 5 にも文の終わりの規則を書いた・未コミット。その前は 2026-12-14（レビュー指摘 1 件：Phase 2 / 3 server（`require_windows_mkdir_acl` がリリースレベルまで比べ、Windows の 3.13.0a1〜a6 も断る）を対応・未コミット。その前は 2026-12-13（2 回目。レビュー指摘 4 件：Phase 2 server（相対の年の時期の後ろの曜日「来年11月末金曜」を 1 つの表現にする）・本ファイル（T-rerun の解決済みの記録に今の staged の条件を書き、当時の論点を履歴と明記）の 2 件を対応、1 文字の URL の scheme（2026-12-01 と同じくドライブ文字と衝突）と確かめ直しの枠が無いときの回数（2026-12-12 と同じく利用者判断が要る）はスキップ・未コミット。その前は 2026-12-13（レビュー指摘 6 件：Phase 2 client（印の書き込みの回数が尽きた後のエコーは何もしない・待っていた前の書き込みの失敗を後の編集の回数に数えない）・Phase 2 / 3 server（Windows で mkdir(mode=0o700) が ACL を締めない Python の版なら CLI が起動時に断る・再試行の表の staged の条件）・Phase 3 server（TLS の前の鍵が残るのは鍵の置き換えより前の失敗だけ）・RP-06（raw 文字列の \ をまとめずに数える）の 6 件とも対応（表の写しは無いのでスキップ）・未コミット。その前は 2026-12-12（4 回目。レビュー指摘 5 件：Phase 2 基本設計（VAD が無音にした Chunk の空の入れ替えは merge を通った行があるときだけ・Overlap に使う前の Chunk の枠が無いときは再試行せず Overlap なしで続ける）・Phase 3 server（TLS の鍵を新しいファイルに書いて置き換える）・RP-02（rev-list と git grep の終了コードを確かめる・(1) の名前は行頭の 16 進も伏せる）の 5 件とも対応・未コミット。その前は 2026-12-12（3 回目。レビュー指摘 5 件：Phase 2 client（saving を知らせた onChange の中のエディタのエコーで印の書き込みの失敗の回数を数え直さない）・Phase 2 / 3 server（読み取りの枠が無く読み取りを始めなかった試行は回数を使わない `ReadSlotBusyError`）・RP-06 の走査（長い型の注釈をまとめて読む）・RP-02（パスにもトークンの形の値が入りうるので、出力は一時ファイルにだけ書き、見るときは伏せる）・Phase 2 基本設計（Overlap は実際に付けた長さ `prefix_ms` で捨て・ずらす）の 5 件とも対応・未コミット。その前は 2026-12-12（2 回目。レビュー指摘 5 件：Phase 2 client（読み込みの結果が分からない間に印を付けて書いた下書きがあれば、読み直しで印の無い値を読んでも creatingNotes を立てる）・RP-06 の走査（perl の式を環境変数で渡し GNU find の `{}` の検査を避ける・値の f 文字列の置換フィールドをたどる）の 3 件を対応、Phase 2 / 3 server の確かめ直しの枠が無いときの回数はスキップ（利用者判断が要る）・未コミット。その前は 2026-12-12（レビュー指摘 6 件：Phase 2 client（印の書き込みの失敗を知らせる onError の中の編集による保存の予約し直しを回数で止める・読み込み中に始めた書き込みが読み込みの後に移した印付きの下書きからも creatingNotes を戻す）・Phase 2 基本設計（`_read_off_loop`・`_recover_unreadable_chunk` の参照を server §20 に）・Phase 3 server（serve より先の `doctor --init-tls`・`user add` もデータディレクトリを作成の瞬間から 0700・鍵を作成の時点から 0600）・RP-06 の走査（f 文字列の置換フィールドをたどって括弧を数える）・未コミット。その前は 2026-12-10（レビュー指摘 5 件：Phase 2 client（読み込み中に編集が入った load() で、前のページの印付きの退避分から creatingNotes を戻す）・Phase 3 server（検証状態の件数と日付）・RP-06 の走査（名前を囲む括弧の中の隣り合う文字列を行をまたいで足す）・本ファイル（2026-12-09 と AU-02 のコミット状態・古い記録の状態は履歴だと明記）・コミット済み（0f30193・377511e・b5f2c87・c060d3c）。その前は 2026-12-09（レビュー指摘 9 件：Phase 2 client（revision 0 の下書きのまま差分 UI になる load() で creatingNotes を下ろさない）・Phase 3 server（再試行で queued に戻したら言語比率を保存し直す（`routes_jobs.py` を全文再掲に）・Live STT の読み取りの枠を確定のジョブと分ける・言語比率で merge が除いた行を数えない）・RP-06 の走査（識別子の連なりを 1 回だけ読む・Python の隣り合う文字列の長さを足す）・本ファイル（検証履歴・2026-12-08（2 回目）のコミット状態）・コミット済み（e13705f・bdb9009・48bb27c・1082c64）。その前は 2026-12-08（2 回目。レビュー指摘 6 件：Phase 2 client（読み込み中の書き込みが移した印付きの下書きから creatingNotes を戻す）・Phase 3 server（圧縮の読み取りの枠を確定のジョブと分ける・failed にした Chunk の言語比率を保存する・保存済みの話者ラベルを分離の新しい話者に使わない・フォールバックの主言語を音声の読み取りの後に読み直す）・本ファイル（2026-12-08 のコミット状態）・コミット済み（166b889・30d71e8・0fda94a）。その前は同日の（レビュー指摘 3 件：Phase 2 client（読み込みの失敗を知らせる onError の中の編集の下書きにも creatingNotes の印を付ける）・Phase 3 server（再実行中の言語比率をやり直しの結果（staged）で数える）・本ファイル（2026-12-07（2 回目）のコミット状態）・コミット済み（5477155・4130962・8adf9f4）。その前は 2026-12-07（2 回目。T-lease-merge の残り（利用者判断）：Runner の配信をトランザクションの中で確定する（Phase 2 / 3 server）・期限の照合で日本語の時間帯「午前／午後」を表現に含める（Phase 2 server・基本設計）・rebuild の止まった会議は既知の制限のまま・コミット済み（b70b811・e6d6a77・d4a9ef5・f0c4a9f）。その前は同日の（レビュー指摘 5 件：Phase 2 client（印の書き込みが同期的に投げたときの onError の中の編集・下書きのキーを読めなかった load() の creatingNotes）・Phase 3 server（`read_chunk_pcm` の行の読み直しを専用の接続で）・本ファイル（Live STT の記述・AU-02 のコミット状態）・コミット済み。その前は 2026-12-06（2 回目。AU-02：データディレクトリを作成の瞬間から 0700 にする。Phase 1 の実装（`minutes_local/phase1.py`・`server_tests`）と Phase 2 / 3 server の bootstrap の設計・Phase 1 設計書・確認項目書・コミット済み。その前は同日の（Phase 2 client（印の書き込みの失敗中の編集・退避先の読み込みの失敗）・Phase 2 / 3 server（`render_lines` の gap 判定）・RP-06 の走査（組み立てた型の中の引用符で囲んだ名前・開き括弧の後のコメント）のレビュー指摘 5 件・コミット済み。その前は 2026-12-05（3 回目。基本設計（手動 STT の無音 Chunk の空の入れ替え・gap の既知の制限）・Phase 3 server（Live の読み取り失敗で save_status を変えない）・RP-06 の走査（引用符で囲んだ注釈・重ねた括弧・テンプレートリテラル・長い値）のレビュー指摘 5 件・未コミット。その前は 2026-12-05（2 回目。Phase 2 / 3 server の `_read_off_loop` の上限の判定と RP-06 の走査（識別子の `$`・次の行の値）のレビュー指摘 3 件・未コミット。その前は 2026-12-05（Phase 2 client / server・Phase 3 server のレビュー指摘 3 件（creatingNotes のコメントの revision 0・下書きのキーを読めなかった load() の退避先の印・max_concurrent_stt の真偽値）・未コミット。その前は 2026-12-03（2 回目。Phase 2 client・セキュリティ確認項目書のレビュー指摘 4 件（revision 0 を読んだ load() で creatingNotes を下ろさない・RP-06 の組み立てた型の注釈・シンボリックリンク・2 つの対象の必須化）・未コミット。その前は同日の（Phase 2 client / server・Phase 3 server・セキュリティ確認項目書・本ファイルのレビュー指摘 6 件（読み込み直しで tabId が変わった後の creatingNotes の戻し・Runner の本数の上限・RP-06 の走査を表の外のスクリプトへ・検証履歴）・コミット済み。その前は 2026-12-02 の（5 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 5 件（自分のタブの退避先の項目からの creatingNotes の戻し・成功で終わった読み取りの後の打ち切り・RP-02 の大文字の 16 進・RP-06 の文字列の接頭辞と三重引用符）・コミット済み。その前は同日の（4 回目。T-lease-merge の残り：VAD・STT・圧縮の音声の読み取りをイベントループの外のスレッドで行い、上限で打ち切る（利用者判断：確かめ直しと同じ仕組みを一般化・対象は VAD・STT・圧縮）。Phase 2 server / 基本設計・Phase 3 server・未コミット。その前は同日の（3 回目。T-lease-merge の残り 2 件：STT の読み取り失敗を VAD と同じ形にする（利用者判断：共通化・前の Chunk が読めなければ Overlap なし）。Phase 2 server / 基本設計・Phase 3 server・未コミット）。その前は同日の（2 回目。基本設計・Phase 2 server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 4 件（月の時期の後ろの曜日・STT 再実行の記述・RP-06 の誤検知・VAD の確かめ直しのスレッドの終了）・未コミット）。その前は同日の（Phase 2 server・Phase 3 server のレビュー指摘 2 件（merge 前の再実行で無音になった Chunk の未 merge の行・Live の結果の再利用）・コミット済み。その前は 2026-12-01（5 回目。T-rerun：STT の再実行で公開中の segments を残す（利用者判断：staged で入れ替え・失敗した Chunk は前の行を残す）。基本設計・Phase 2 client / server・Phase 3 server・コミット済み。その前は同日の（4 回目。Phase 2 server・Phase 3 server・本ファイルのレビュー指摘 3 件（VAD の確かめ直しの枠が無いときの回数の扱い・最終更新の履歴。1 文字の URL の scheme はスキップ）・コミット済み。その前は同日の（3 回目。Phase 2 server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 3 件（VAD の確かめ直しの専用の上限付きスレッド・URL 形の既定のデータディレクトリ・RP-06 のエスケープした引用符）・コミット済み。その前は同日の（2 回目。Phase 2 client・Phase 3 server のレビュー指摘 17 件（要約の版だけの編集・採用した旧ビルドの下書きの照合・復旧の控えの消し方の 3 件を対応、STT の再実行は判断待ちで T-rerun に積み、13 件はスキップ）・コミット済み。その前は同日の（Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 9 件（取り込みの creatingNotes・印を書けなければ PUT を送らない・carry の印の順序・creatingNotes は成功でだけ下ろす・番号の付いた月の時期・既定のデータディレクトリの検査・VAD の修復の確かめ直しの上限・Sweeper の要約の種別名・RP-02・RP-06）・コミット済み。その前は 2026-11-30（3 回目。Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 5 件（load() の creatingNotes を戻す順序・翌週末・MINUTES_DATA_DIR の UNC パス・Sweeper の古い版の要約・AU-05 のキーの集合）・コミット済み。その前は同日の（2 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件（保存の登録の順序・作成の PUT 前の creatingNotes の書き込み・subprocess の引数の UNC パス・年と月の番号の付いた週・翌週・SE-07 の mDNS。Phase 3 の lease の判定はスキップ）・コミット済み。その前は同日の（Phase 2 client / server のレビュー指摘 3 件（作り直しをまたぐ creatingNotes・来年11月第2週・付いた英語の時刻の語の境目）・コミット済み。その前は 2026-11-29（5 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 4 件（届いたか分からない最初のノートの PUT の後に空にした編集・来月午後5時・分離のラベルの最大の対応・RP-02 の reflog）・未コミット。その前は同日の（4 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 4 件（読み込み中の dispose の GET・来月第2週金曜・分離のキャンセル後の枠・SE-07 の DNS の対照の名前）・コミット済み。その前は同日の（3 回目。Phase 2 client / server・Phase 3 client / server・セキュリティ確認項目書のレビュー指摘 6 件（取り込みの最後の確かめ直しと書き込みの解放の間の await・来月第2週・分離中の STT の lease の DoD の記述・012 の退避の途中で残った meeting.json・SE-07 の loopback の UDP・BR-01 のオリジンの設定と拒否の確認）・コミット済み。その前は同日の（2 回目。基本設計・Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件（一覧の通知の後の取り込みの確かめ直し・重なった取り込みの決着待ち・初旬・実行ファイルの検索の書き換え・§19 の参照・DB に無い旧階層の会議の録音・RP-02 のアーカイブの秘密）・コミット済み。その前は同日の（基本設計・Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 9 件（TLS なしの bind の規則・dispose 後の setDraft の再帰・bootstrap の名前の解決・last friday・来月20日金曜・FLAC のチャンネル数・RP-02 の音声の内容とアーカイブの展開・AU-04 の P3）・コミット済み。その前は 2026-11-28（Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 9 件（最初のノートの PUT 中に空にした編集・通常の書き込みの失敗の書き直し・束縛し直した名前の connect・import したコマンドの変数・分離の時間切れの表・012 の当て直し・SE-07 の応答・EG-05 の object-src・TL-01）・未コミット。その前は 2026-11-26（2 回目。利用者判断 2 件：作り直した merge の回数切れは現行のまま確定、Phase 2 server の `serve --bind` は 127.0.0.1 以外を拒否（T-bind 完了）・未コミット。その前は同日の（Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件（取り込みの決着を待つ dispose・要約のコミット後の完了の配信・作り直した merge の回数切れの扱い・見放した枠を待つ分離・時間切れの長さ・RP-02 のアーカイブ・lease の SQL）・コミット済み。その前は 2026-11-25（Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 5 件（作り直しをまたぐ戻せなかった退避分・書かずに持った編集の書き直し・subprocess のコマンドの限定・時間切れの係数を実行デバイスで選ぶ・SE-01 の非 loopback）・コミット済み。その前は 2026-11-19（3 回目。Phase 2 client / server / 基本設計・Phase 3 server のレビュー指摘 7 件（戻せなかった退避分を下書きに残す・UDP の sendto・結果の書き込みの fence の状態・固まった話者分離の時間切れ・バックアップのスキーマの検証・不正な終了時刻の控え・分離の lease の予約）・コミット済み。その前は同日の 2 回目（レビュー指摘 7 件（取り込みの判定後の編集で消した退避分を戻す・Runner の merge の失敗のイベント・英語の曜日と 24 時間制の時刻・コミット済みの要約を Sweeper が作り直さない・読めない meeting.json の会議を recording にする・AU-02 の作成時の権限・SE-07 の基準と重なる DNS の名前）・未コミット。その前は同日の（Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書・PROGRESS のレビュー指摘 10 件（下書きの書き込み失敗の onError の連鎖・socket の connect・相対の年と時刻・基本 DDL の staged_segments・バックアップの間隔・分離の OSError・meeting.json の上限・SE-07 の DNS の種類と記録の開始・handle_transcribe の staged の条件）・コミット済み。その前は 2026-11-18（Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 6 件（単独の相対の年の期限・合成の途中で落ちた要約の版・基本 DDL の staged_during_merge・rebuild の読み取り上限・VAD の OSError・SE-07 の期待する DNS 問い合わせ）・未コミット。その前は同日の（Phase 2 server・Phase 3 server・セキュリティ確認項目書・PROGRESS のレビュー指摘 6 件（merge の作り直しの順序を id で判定・`_socket` と低水準の接続・向け直しの 1 回読み・圧縮ファイルの読み取り上限・SE-07 のホスト走査・期限の区切りの次の作業）・未コミット。その前は同日の（Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 8 件（スラッシュの日付と時刻の区切り・コミット済み merge の回数切れ後の作り直し・rebuild の stat の OSError・分離の読み込み前の上限・分離の飢餓・SE-07 の eslogger と DNS。client の採用済み下書きはスキップ）・コミット済み。その前は同日の（Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件（読み込み中の dispose・os の別名・失敗の記録と版の比較の原子性・復元の取り消しの WAL・存在確認後の OSError・SE-07 の子孫・EG-10）・未コミット。その前は同日の（Phase 2 server・セキュリティ確認項目書のレビュー指摘 5 件（相対の日と時刻・名前で import した通信関数・EG-07・SE-07 のプロキシ・TL-05）・未コミット。その前は同日の（Phase 2 server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 6 件（日付と曜日・年が後ろのスラッシュの日付・向け直しの読み取り失敗・連番の名前の数字・SE-02・SE-07）・コミット済み。その前は同日の（Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 9 件（週末と時刻・時間帯の修飾・版が進んだ後の要約の失敗・バックアップ名の数字・UTF-8 にできないタイトル・EG-06・IN-07・SE-07・IN-01）・未コミット。その前は同日の（Phase 2 client / server / 基本設計・セキュリティ確認項目書・PROGRESS のレビュー指摘 7 件（別タブが移した前のインスタンスの下書き・月の時期と時刻・月と年の修飾・手動 STT の間の transcript は現行の挙動を明記して判断待ち・SE-04・RP-06・handle_transcribe の読み取り失敗）・コミット済み。その前は 2026-11-17（Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 4 件（日付に付いた英語の時刻・期限の向きの語は既知の制限・キャンセルした STT の数・EG-06 のホスト比較）・未コミット。その前は同日の Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 8 件（旧ビルドの項目の取り込みの消去・同じタブの後の退避分・週の修飾と時刻の期限・復元で失う手動 STT・確認項目書 3 件。Phase 3 の話者の引き継ぎは既知の制限として明記し判断待ち）・未コミット）。その前は同日のセキュリティ確認項目書 `docs/security-checklist.md` の作成・コミット済み。その前は 2026-11-16（Phase 2 client / server・Phase 3 client のレビュー指摘 5 件（採用前の自分のタブの下書き・相対の月と日・曜日と時刻・Live 遅延の DoD。取り込みの consumeHeld はスキップ）・未コミット。その前は同日の Phase 2 client / server・Phase 3 server のレビュー指摘 3 件（退避先の再利用で要約の版も比べる・英語の時刻の期限・書く前の merge と手動 STT）・コミット済み。その前は同日の Phase 2 client / server のレビュー指摘 3 件（同じタブの退避分の前後を writeId で判定・「来月の末」・取り込みの consumeHeld 待ちの間の編集）・コミット済み。その前は同日の Phase 2 client / server・Phase 3 server のレビュー指摘 3 件（旧ビルドの下書きの退避・相対の年の期限・lease 済みで枠を取る前の分離）・未コミット。その前は 2026-11-15（Phase 2 client / server / 基本設計・Phase 3 server のレビュー指摘 5 件（読み込み失敗を知らせる onError の中の編集・日付と時刻の組・merge 実行中の初回の結果の staged・分離の PCM 読み込みのスレッド化・撤回した STT と分離の排他）・未コミット。その前は Phase 2 client / server・Phase 3 server のレビュー指摘 4 件（下書きの読み込み失敗・2 桁の年の日付・next/this と曜日。Phase 3 の completed 分岐はスキップ）・未コミット。その前は Phase 2 client / server・Phase 3 server・PROGRESS のレビュー指摘 7 件（空にした未送信の編集・再来月末・英語の期限の語境界・圧縮の通常経路の後始末・分離中の STT・VAD 失敗時の修復・所有者の居ない会議の復元前の退避）・未コミット。その前は Phase 2 client / server・Phase 3 server・PROGRESS のレビュー指摘 5 件（退避分の一覧の更新・day after tomorrow・圧縮のやり直しの後始末・所有者の居ない会議の復元・T-lease-merge の記述）・未コミット。その前は Phase 2 client / server・Phase 3 server のレビュー指摘 10 件（8 件対応・担当者と期限のタスクへの掛かりは既知の制限として本文に明記）・未コミット。その前は Phase 2 client / server・Phase 3 server のレビュー指摘 7 件（取り込みの要約の版・取り込み後の置き換え・元号・週と曜日の組・分離の枠とキャンセル・失敗時の後続ジョブの配信）・未コミット。その前は同日のレビュー指摘 9 件（取り込みの書き込みの成否・未送信の編集の上書き・年の付いた期限・作った merge の配信・merge 中の手動 STT・分離の同時実行ほか。1 件スキップ）・未コミット。その前は同日のレビュー指摘 6 件（dispose 待機中の編集・書き込み ID・退避分の取り込み・複合の期限・深い JSON・missing の再検証）・未コミット。その前は 2026-11-14 の レビュー指摘 5 件・6 件・3 件・6 件・4 件に続き、Phase 2 client / server・Phase 3 server のレビュー指摘 4 件（採用時の同期的な失敗・置き換わった引用・分離の読み込み前の上限・VAD 失敗時の lease）・未コミット。その前は Phase 2 client / server・Phase 3 server のレビュー指摘 4 件（保存完了・採用の通知中の編集・撮り直し後の merge のイベント・バックアップ復元テストの名前）・未コミット。その前は Phase 2 client / server・Phase 3 server のレビュー指摘 6 件（待機中の acceptServer・writeDraft の入れ子・撮り直しの staging・タイムラインの上限・pyannote のテレメトリ・分離の lease）・未コミット、ブランチ `dev`。PR #14 までマージ済み）））

記録の状態：各記録の「未コミット」「コミットは利用者の指示待ち」は、その記録を書いた時点の状態（履歴）。2027-01-02（9 回目）の作業を始めた時点で作業ツリーに未コミットの変更は無く（HEAD は cf99a5b）、2027-01-02（8 回目）までの記録はすべてコミット済み（対応するコミットは `git log`。ee615bc のメッセージの「2026-12-16」は、2026-12-15（2 回目）の記録をコミットした日付）。今の未コミットの変更は 2027-01-02（9 回目）の記録だけ。

新しいセッションはこのファイルから始める。作業を終えたら「現在地」「次の作業」「セッションログ」を更新する（ルールは [CLAUDE.md](CLAUDE.md)）。

---

## 現在地

Phase 1（ブラウザ録音 → IndexedDB → ローカル常駐サーバーへ PUT → finalize）のクライアント側を、[docs/design-local-phase1.md](docs/design-local-phase1.md) §30 の Step 順に実装している（基本設計書・詳細設計書 `design-local-phase*.md` は 2026-11-12 にリポジトリ直下から `docs/` 配下へ移行済み）。

| Step | 内容（設計書の節） | 状態 | 完了判定 |
| --- | --- | --- | --- |
| 1-a | §16 WAV エンコーダ | ✅ 自動テスト済 | `chunk-standalone.test.ts` 通過 |
| 1-b | §14 Worklet（リサンプラ・VAD・蓄積） | ✅ 自動テスト済 | `long-recording.test.ts` / `resampler-aliasing.test.ts` 通過 |
| 1-c | §10 IndexedDB + §15 RecordingController | ✅ 保存・全WAV音声確認済み（次Stepへ進む） | 30秒×10件＋16.115125秒×1件、全件valid。利用者が全11件の音声を確認。Chrome単体再生は未確認として残す |
| 1-d | §17 LocalSaver / Scheduler + §18 BackendHealthMonitor | ✅ 実ブラウザで確認（T4-A 合格 2026-10-01、T4-B サーバー停止5分 合格 2026-10-03） | — |
| 1-e | §22 Finalizer + §23 Recovery | 🟡 強制終了 → 復旧 → `finalized` を実機確認（T4-C、2026-10-03） | **未**：終了時に未送信 Chunk がある状態からの再送（任意の C2） |
| 1-f | §19 ヘルス / §20 ページライフサイクル / §21 クォータ + §31 配線 + UI | 🟡 T4-D〜G 合格（2026-10-03・10-07）、H は一部確認 | **未**：H の既存 Chunk の聴取確認（既存11件の Chrome 再生は 2026-11-08 に全件最後までメディアエラーなく確認済み。書き出した WAV の再生と外部通信なしも確認済み）。観察 4 件を T12 に起票（不合格扱いにはしない） |
| 1-g | 60 分実録音 | ⏸ 保留（2026-11-08 利用者指示・再開指示待ち） | 120 Chunk・欠番なし・全件 `DB_REGISTERED`・外部通信なし |

Phase 2 は、1-g を保留のまま 2026-12-23 にサーバーから着手した（利用者判断）。順序は基本設計 §29・サーバー §25・ブラウザ側 §15.3。

| Step | 内容 | 状態 | 残り |
| --- | --- | --- | --- |
| 2-a | Phase 1 サーバーの置き換え（サーバー §1.2） | 🟡 並置まで済み（`__main__.py` 以外の 48 ファイル）。動いているのは今も `phase1.py` | 切り替え（T-p2s-cutover。利用者の承認が要る） |
| 2-b | ハードウェア検出・モデル選定 | 🟡 自動テスト済み。`doctor` は実機で `gpu_medium`（apple-silicon） | モデルの配置後に `doctor` の `stt` 行が `<モデル名>/int8` になること |
| 2-c〜2-f | ジョブ・STT・Merger・要約 | 🟡 自動テスト済み（Fake Provider） | 実モデル・実 Ollama、`kill -9` 後の再開、画面への表示 |
| 2-c1〜2-h1 | ブラウザ側 | ⬜ 未着手（設計書は検証済み） | T-p2c。2-g1 の前に D1・D2 の判断 |
| 2-i | 2 時間の耐久試験 | ⬜ 未着手 | — |

- Python の自動テスト（最新・2027-01-02（8 回目）、`.venv` の Python 3.14.7）：1,144 件通過・5 件 skip・12 件除外（skip は numpy が要る Silero の呼び出しで、`.venv` に numpy が無いため。設計書の検証の環境では走る。除外の理由はサーバー §1.2 の注）。
- Phase 1 サーバー（Python）: 2026-12-06（2 回目）の AU-02 の後、`server_tests` 12 件（10 件＋作成時の権限・既存の権限の締め直しの 2 件）が通過（`.venv/bin/python -m pytest -q server_tests`）。同時に `npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。
- 自動テスト（最新・62 回目の変更後）: TypeScript 24 ファイル / 479 件がすべて通過、`npm run typecheck` も通過（2026-11-10。Python は今回変更なし・未実行）。61 回目の変更後（回帰 3 件・新規 1 件を追加）は TypeScript 24 ファイル / 478 件・typecheck 通過（2026-11-10 にコミット 3a79126 の状態で実行して確認）。60 回目の変更後は TypeScript 24 ファイル / 474 件・typecheck 通過。59 回目の変更後は TypeScript 24 ファイル / 471 件・typecheck 通過。58 回目の変更後は TypeScript 24 ファイル / 466 件・typecheck 通過。57 回目の変更後は TypeScript 24 ファイル / 456 件・typecheck 通過。56 回目の変更後は TypeScript 23 ファイル / 446 件・Python 10 件・typecheck 通過。55 回目の変更後は TypeScript 444 件・typecheck 通過。53 回目の変更後は TypeScript 433 件・Python 10 件がすべて通過、`npm run typecheck` も通過（2026-11-09、build は未実行。Python は `PYTHONPATH=. uv run pytest server_tests`）。52 回目の変更後は TypeScript 427 件・typecheck 通過。51 回目の変更後は TypeScript 415 件・typecheck 通過。50 回目の変更後は TypeScript 410 件・typecheck 通過。49 回目の変更後は Python 10 件、TypeScript 403 件・typecheck 通過。48 回目の変更後は TypeScript 397 件・Python 10 件・typecheck 通過。45 回目の変更後は TypeScript 372 件・Python 10 件、typecheck・`npm run build` 通過。44 回目の変更後の記録は TypeScript 365 件・Python 10 件・typecheck 通過。それより前（停止理由の永続化以前）の記録は Python 7 件・TypeScript 352 件。`npm audit` は前回確認で 0 件（2026-11-06、vite 7.3.7・vitest 5.1.0・certifi 2026.10.23）。
- 設計書と src の同期: 変更した Phase 1 の埋め込みコードは `scripts/sync-design-code.mjs` で同期。後続 Phase 2 client の会議情報保持とバナー文言も反映。
- Phase 2 サーバーは `minutes_local/` に並置済み（切り替え前）。Phase 2 client と Phase 3 は設計書のみ（未実装）。設計書のコードは `scripts/verify-design-docs.sh` で検証済み（2027-01-02（9 回目）のレビュー指摘の後：Phase 2 server 1,149 件・Phase 3 server 1,362 件（pyflakes 通過、Python 3.12。スクリプトと同じ展開を、別の venv で 6 並列に分けて実行。client は変更が無いので実行していない）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。前回 2027-01-02（8 回目）の後：Phase 2 server 1,149 件・Phase 3 server 1,358 件（pyflakes 通過、Python 3.12）、Phase 2 client 723 件・Phase 3 client 758 件（tsc 通過）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。前回 2027-01-02（7 回目）の後：Phase 2 server 1,148 件・Phase 3 server 1,357 件（pyflakes 通過、Python 3.12。client は変更が無いので実行していない）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。前回 2027-01-02（6 回目）の後：Phase 2 server 1,145 件・Phase 3 server 1,354 件（pyflakes 通過、Python 3.12）、Phase 2 client 723 件・Phase 3 client 758 件（tsc 通過）。スクリプトの all をそのまま実行した。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。前回 2027-01-02（5 回目）の後：Phase 2 server 1,140 件・Phase 3 server 1,349 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テスト 1 件の単位で分けて並列に実行した合計で、集めた件数と一致。client は変更が無いので実行していない）。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。前回 2027-01-02（4 回目）の後：Phase 2 server 1,137 件・Phase 3 server 1,346 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テスト 1 件の単位で分けて並列に実行した合計で、集めた件数と一致。client は変更が無いので実行していない）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。前回 2027-01-02（3 回目）の後：Phase 2 server 1,133 件・Phase 3 server 1,341 件（pyflakes 通過、Python 3.12）、Phase 2 client 723 件・Phase 3 client 758 件（tsc 通過）。スクリプトと同じ手順を、テストのファイルごとに分けて並列に実行した合計で、server は集めた件数と一致。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。前回 2027-01-02（2 回目）の後：Phase 2 server 1,123 件・Phase 3 server 1,331 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テストのファイルごとに分けて並列に実行した合計。集めた件数と一致。client は変更が無いので実行していない）。前回 2027-01-01（3 回目）の後：Phase 2 server 1,117 件・Phase 3 server 1,325 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テストを分けて並列に実行した合計。client は変更が無いので実行していない）。前回 2026-12-28（2 回目）の後：Phase 2 server 1,102 件・Phase 3 server 1,310 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テストを分けて並列に実行した合計）。前回 2026-12-28（1 回目）の後：Phase 2 サーバー 1,081 件・Phase 3 サーバー 1,282 件（Python 3.11.17・3.12・3.14.7）、クライアントは Phase 2 が 722 件・Phase 3 が 757 件。前回 2026-12-27（6 回目）の後：Phase 2 server 986 件・Phase 3 server 1179 件（pyflakes 通過、Python 3.12。スクリプトの server と同じ手順を、テストのファイルごとに分けて並列に実行した合計）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。その前の 2026-12-27（5 回目）のレビュー指摘の後：Phase 2 server 911 件・Phase 3 server 1101 件（スクリプトの server をそのまま実行。pyflakes 通過、Python 3.12）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。その前の 2026-12-27（4 回目）のレビュー指摘の後：Phase 2 server 883 件・Phase 3 server 1073 件（スクリプトの server をそのまま実行。pyflakes 通過、Python 3.12）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。その前の 2026-12-27（3 回目）のレビュー指摘の後：Phase 2 server 879 件・Phase 3 server 1069 件（pyflakes 通過。Python 3.12。スクリプトの server と同じ手順を、テストのファイルごとに分けて並列に実行した合計。集めた件数と一致。Python 3.11.17 は `test_summary.py`・`test_phase1_server_compat.py`・`test_imports.py` だけ）、Phase 2 client 717 件・Phase 3 client 752 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-27（2 回目）のレビュー指摘の後：Phase 2 server 830 件・Phase 3 server 1020 件（pyflakes 通過。Python 3.12。スクリプトの server と同じ手順を、テストを分けて並列に実行した合計。集めた件数と実行した件数の一致も確かめた）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。その前の 2026-12-27（1 回目）のレビュー指摘の後：Phase 2 server 802 件・Phase 3 server 992 件（pyflakes 通過。Python 3.11.17・3.12.15・3.14.7 のどれでも。スクリプトと同じ手順を、テストのファイルごとに分けて並列に実行した合計。集めた件数と実行した件数の一致も確かめた）、Phase 2 client 717 件・Phase 3 client 752 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（6 回目）のレビュー指摘の後：Phase 2 server 771 件・Phase 3 server 962 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、テストを分けて並列に実行した合計）、Phase 2 client 715 件・Phase 3 client 750 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（5 回目）のレビュー指摘の後：Phase 2 server 739 件・Phase 3 server 927 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、テストのファイルごとに分けて並列に実行した合計）、Phase 2 client 715 件・Phase 3 client 750 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（4 回目）のレビュー指摘の後：Phase 2 server 729 件・Phase 3 server 917 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、テストごとに分けて並列に実行した合計。集めた件数と実行した件数の一致も確かめた）、Phase 2 client 715 件・Phase 3 client 750 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（3 回目）のレビュー指摘の後：Phase 2 server 695 件・Phase 3 server 882 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。版ごとに別の作業ディレクトリでスクリプトを並列に実行）、Phase 2 client 715 件・Phase 3 client 750 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（2 回目）のレビュー指摘の後：Phase 2 server 653 件・Phase 3 server 836 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、テストごとに分けて並列に実行した合計）、Phase 2 client 715 件・Phase 3 client 750 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-26（1 回目）のレビュー指摘の後：Phase 2 server 641 件・Phase 3 server 823 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、ファイルごとに分けて並列に実行した合計）、Phase 2 client 708 件・Phase 3 client 743 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-25（2 回目）のレビュー指摘の後：Phase 2 server 585 件・Phase 3 server 764 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。スクリプトと同じ手順を、ファイルごとに分けて並列に実行した合計）、Phase 2 client 706 件・Phase 3 client 741 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-25（1 回目）のレビュー指摘の後：Phase 2 server 567 件・Phase 3 server 746 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。3.12 はスクリプト、ほかの 2 つは同じ手順をファイルごとに分けて並列に実行した合計）、Phase 2 client 699 件・Phase 3 client 734 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-24（2 回目）のレビュー指摘の後：Phase 2 server 512 件・Phase 3 server 690 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。3.12 はスクリプト、ほかの 2 つは同じ手順を分けて並列に実行した合計）、Phase 2 client 694 件・Phase 3 client 729 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-24 のレビュー指摘の後：Phase 2 server 444 件・Phase 3 server 620 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも）、Phase 2 client 689 件・Phase 3 client 724 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-23（2 回目）のレビュー指摘の後：`server` で Phase 2 server 383 件・Phase 3 server 557 件（pyflakes 通過。Python 3.11.17・3.12・3.14.7 のどれでも。版ごとの手順は Phase 2 / 3 server §23.1）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書は今回変更なし・未実行。その前の 2026-12-23（1 回目）の変更の後：Phase 2 server 320 件・Phase 3 server 492 件（pyflakes 通過。Python 3.12 と 3.14.7。Phase 2 server と `server_tests` は、`requires-python` の下限を 3.12 から 3.11 に広げたので 3.11.17 でも確かめた）、Phase 2 client 686 件・Phase 3 client 721 件（tsc 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-18 のレビュー指摘の後：`client` で Phase 2 client 682 件・Phase 3 client 717 件（tsc 通過。回帰テストを 1 件足した）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。server の設計書は今回変更なし・未実行。その前の 2026-12-16 のレビュー指摘の後：`server` で Phase 2 server 318 件・Phase 3 server 490 件（pyflakes 通過。コメントと表だけの変更でテストは足していない）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書は今回変更なし・未実行。その前の 2026-12-15（2 回目）のレビュー指摘の後：`all` で Phase 2 client 681 件・Phase 3 client 716 件（tsc 通過。印の書き込みのテストを 2 件足した）・Phase 2 server 318 件・Phase 3 server 490 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-15 のレビュー指摘の後：`server` で Phase 2 server 318 件・Phase 3 server 490 件（pyflakes 通過。期限のテストを 5 件、版の判定のテストを 2 件足した）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書は今回変更なし・未実行。その前の 2026-12-14 のレビュー指摘の後：`server` で Phase 2 server 311 件・Phase 3 server 483 件（pyflakes 通過。版の判定のテストを 4 件足した）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書は今回変更なし・未実行。その前の 2026-12-13（2 回目）のレビュー指摘の後：`server` で Phase 2 server 307 件・Phase 3 server 479 件（pyflakes 通過。既存のテストにアサーションを足したので件数は同じ）、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。client の設計書は今回変更なし・未実行。その前の 2026-12-13 のレビュー指摘 6 件の後：`all` で Phase 2 client 32 ファイル 679 件・Phase 3 client 36 ファイル 714 件・Phase 2 server 307 件・Phase 3 server 479 件（tsc・pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-12（4 回目）のレビュー指摘の後：`server` で Phase 2 server 297 件・Phase 3 server 466 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client の設計書は今回変更なし・未実行。その前の 2026-12-12（3 回目）のレビュー指摘の後：`client` で Phase 2 client 677 件・Phase 3 client 712 件、`server` で Phase 2 server 296 件・Phase 3 server 464 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-12（2 回目）のレビュー指摘の後：`client` で Phase 2 client 676 件・Phase 3 client 711 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。server の設計書は今回変更なし・未実行。その前の 2026-12-12 のレビュー指摘 6 件の後：`all` で Phase 2 client 675 件・Phase 3 client 710 件・Phase 2 server 294 件・Phase 3 server 462 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-10 のレビュー指摘 5 件の後：`all` で Phase 2 client 671 件・Phase 3 client 706 件・Phase 2 server 294 件・Phase 3 server 457 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-09 のレビュー指摘 9 件の後：`all` で Phase 2 client 668 件・Phase 3 client 703 件・Phase 2 server 294 件・Phase 3 server 457 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-08（2 回目）のレビュー指摘 6 件の後：`all` で Phase 2 client 666 件・Phase 3 client 701 件・Phase 2 server 294 件・Phase 3 server 454 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-08 のレビュー指摘 3 件の後：`all` で Phase 2 client 664 件・Phase 3 client 699 件・Phase 2 server 294 件・Phase 3 server 450 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-07（2 回目）の T-lease-merge の後：`server` で Phase 2 server 294 件・Phase 3 server 449 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client は無変更のため未実行。その前の 2026-12-07 のレビュー指摘 5 件の後：`client` で Phase 2 client 662 件・Phase 3 client 697 件、`server` で Phase 2 server 291 件・Phase 3 server 446 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-06（2 回目）の AU-02 の後：`server` で Phase 2 server 291 件・Phase 3 server 445 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。client は無変更のため未実行。その前の 2026-12-06 のレビュー指摘 5 件の後：`all` で Phase 2 server 288 件・Phase 3 server 442 件（pyflakes 通過）・Phase 2 client 659 件・Phase 3 client 694 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-05（3 回目）のレビュー指摘 5 件の後：`server` で Phase 2 server 288 件・Phase 3 server 441 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-05（2 回目）のレビュー指摘 3 件の後：`server` で Phase 2 server 288 件・Phase 3 server 440 件（pyflakes 通過）、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-05 のレビュー指摘 3 件の後：`all` で Phase 2 server 285 件・Phase 3 server 437 件、Phase 2 client 32 ファイル 656 件・Phase 3 client 36 ファイル 691 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-03（2 回目）のレビュー指摘 4 件の後：`client` で Phase 2 client 32 ファイル 654 件・Phase 3 client 36 ファイル 689 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-03 のレビュー指摘 6 件の後：`all` で Phase 2 server 283 件・Phase 3 server 435 件（pyflakes 通過）、Phase 2 client 32 ファイル 653 件・Phase 3 client 36 ファイル 688 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-02（5 回目）のレビュー指摘 5 件の後：`client` で Phase 2 client 32 ファイル 652 件・Phase 3 client 36 ファイル 687 件、`server` で Phase 2 server 278 件・Phase 3 server 430 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-02（4 回目）の T-lease-merge の残りの後：`server` で Phase 2 server 277 件・Phase 3 server 429 件（pyflakes 通過）。その前の 2026-12-01（5 回目）の T-rerun の後：`all` で Phase 2 server 270 件・Phase 3 server 417 件（pyflakes 通過）、Phase 2 client 32 ファイル 651 件・Phase 3 client 36 ファイル 686 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-01（4 回目）のレビュー指摘 3 件の後：`server` で Phase 2 server 267 件・Phase 3 server 412 件（pyflakes 通過）。client・製品コードは無変更のため未実行。その前の 2026-12-01（3 回目）のレビュー指摘 3 件の後：`server` で Phase 2 server 266 件・Phase 3 server 411 件（pyflakes 通過）。client は無変更のため未実行。`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-12-01（2 回目）のレビュー指摘 17 件の後：`all` で Phase 2 server 264 件・Phase 3 server 409 件（pyflakes 通過）、Phase 2 client 32 ファイル 651 件・Phase 3 client 36 ファイル 686 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-12-01 のレビュー指摘 9 件の後：`all` で Phase 2 server 264 件・Phase 3 server 408 件（pyflakes 通過）、Phase 2 client 32 ファイル 649 件・Phase 3 client 36 ファイル 684 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-11-30（2 回目）のレビュー指摘 7 件の後：`all` で Phase 2 server 251 件・Phase 3 server 395 件（pyflakes 通過）、Phase 2 client 32 ファイル 644 件・Phase 3 client 36 ファイル 679 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。その前の 2026-11-30 のレビュー指摘 3 件の後：`server` で Phase 2 server 244 件・Phase 3 server 388 件（pyflakes 通過）、`client` で Phase 2 client 32 ファイル 642 件・Phase 3 client 36 ファイル 677 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-11-29（5 回目）のレビュー指摘 4 件の後：`server` で Phase 2 server 242 件・Phase 3 server 386 件（pyflakes 通過）、`client` で Phase 2 client 32 ファイル 641 件・Phase 3 client 36 ファイル 676 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-11-29（4 回目）のレビュー指摘 4 件の後：`all` で Phase 2 server 241 件・Phase 3 server 383 件（pyflakes 通過）、Phase 2 client 32 ファイル 640 件・Phase 3 client 36 ファイル 675 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-11-29（3 回目）のレビュー指摘 6 件の後：`server` で Phase 2 server 240 件・Phase 3 server 382 件（pyflakes 通過）、`client` で Phase 2 client 32 ファイル 639 件・Phase 3 client 36 ファイル 674 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。その前の 2026-11-29（2 回目）のレビュー指摘 7 件の後：`all` で Phase 2 server 239 件・Phase 3 server 379 件（pyflakes 通過）、Phase 2 client 32 ファイル 639 件・Phase 3 client 36 ファイル 674 件。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。同日 1 回目のレビュー指摘 9 件の後：`all` で Phase 2 server 224 件・Phase 3 server 362 件（pyflakes 通過）、Phase 2 client 32 ファイル 637 件・Phase 3 client 36 ファイル 672 件。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-28 のレビュー指摘 9 件の後：`all` で Phase 2 server 221 件・Phase 3 server 354 件（pyflakes 通過）、Phase 2 client 32 ファイル 636 件・Phase 3 client 36 ファイル 671 件。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-26 の T-bind の後：`server` で Phase 2 server 216 件・Phase 3 server 344 件、pyflakes も通過。client は変更なし・未実行。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-26 のレビュー指摘 7 件の後：`all` で Phase 2 server 210 件・Phase 3 server 338 件・Phase 2 client 32 ファイル 633 件・Phase 3 client 36 ファイル 668 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-25 のレビュー指摘 5 件の後：`all` で Phase 2 server 209 件・Phase 3 server 333 件・Phase 2 client 32 ファイル 632 件・Phase 3 client 36 ファイル 667 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-19 の 3 回目のレビュー指摘 7 件の後：`server` で Phase 2 server 194 件・Phase 3 server 315 件、pyflakes も通過。`client` で Phase 2 client 32 ファイル 627 件・Phase 3 client 36 ファイル 662 件、tsc も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2 回目のレビュー指摘 7 件の後：`server` で Phase 2 server 193 件・Phase 3 server 312 件、pyflakes も通過。`client` で Phase 2 client 32 ファイル 626 件・Phase 3 client 36 ファイル 661 件、tsc も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-18 の 7 回目のレビュー指摘 6 件の後：`server` で Phase 2 server 187 件・Phase 3 server 299 件、pyflakes も通過。client は今回変更なし・未実行。6 回目のレビュー指摘 8 件の後：`all` で Phase 2 server 186 件・Phase 3 server 295 件・Phase 2 client 32 ファイル 621 件・Phase 3 client 36 ファイル 656 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。5 回目のレビュー指摘 7 件の後：`all` で Phase 2 server 183 件・Phase 3 server 285 件・Phase 2 client 32 ファイル 621 件・Phase 3 client 36 ファイル 656 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。3 回目のレビュー指摘 6 件の後：`server` で Phase 2 server 180 件・Phase 3 server 281 件、pyflakes も通過。client は今回変更なし・未実行。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2 回目のレビュー指摘 9 件の後：`all` で Phase 2 server 177 件・Phase 3 server 276 件・Phase 2 client 32 ファイル 620 件・Phase 3 client 36 ファイル 655 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。1 回目の後：2026-11-18 のレビュー指摘 7 件の後：`all` で Phase 2 server 175 件・Phase 3 server 271 件・Phase 2 client 32 ファイル 620 件・Phase 3 client 36 ファイル 655 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-17 のレビュー指摘 4 件の後：`server` で Phase 2 server 174 件・Phase 3 server 270 件、pyflakes も通過。client は今回変更なし・未実行。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。同日のレビュー指摘 8 件の後：`all` で Phase 2 server 174 件・Phase 3 server 269 件・Phase 2 client 32 ファイル 617 件・Phase 3 client 36 ファイル 652 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-16 の 4 回目のレビュー指摘 5 件の後：`all` で Phase 2 server 174 件・Phase 3 server 269 件・Phase 2 client 32 ファイル 615 件・Phase 3 client 36 ファイル 650 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。同日 3 回目のレビュー指摘 3 件の後：`all` で Phase 2 server 172 件・Phase 3 server 267 件・Phase 2 client 32 ファイル 612 件・Phase 3 client 36 ファイル 647 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。同日 2 回目のレビュー指摘 3 件の後：`all` で Phase 2 server 171 件・Phase 3 server 265 件・Phase 2 client 32 ファイル 611 件・Phase 3 client 36 ファイル 646 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。同日 1 回目のレビュー指摘 3 件の後：`all` で Phase 2 server 170 件・Phase 3 server 264 件・Phase 2 client 32 ファイル 608 件・Phase 3 client 36 ファイル 643 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。2026-11-15 のレビュー指摘 5 件（時刻・分離のスレッド化ほか）の後：`all` で Phase 2 server 169 件・Phase 3 server 262 件・Phase 2 client 32 ファイル 607 件・Phase 3 client 36 ファイル 642 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-15 のレビュー指摘 4 件の後：`all` で Phase 2 server 168 件・Phase 3 server 259 件・Phase 2 client 32 ファイル 606 件・Phase 3 client 36 ファイル 641 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-15 のレビュー指摘 7 件の後：`all` で Phase 2 server 166 件・Phase 3 server 257 件・Phase 2 client 32 ファイル 603 件・Phase 3 client 36 ファイル 638 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-15 のレビュー指摘 5 件の後：`all` で Phase 2 server 163 件・Phase 3 server 251 件・Phase 2 client 32 ファイル 601 件・Phase 3 client 36 ファイル 636 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-15 のレビュー指摘 9 件の後：`all` で Phase 2 server 155 件・Phase 3 server 238 件・Phase 2 client 32 ファイル 594 件・Phase 3 client 36 ファイル 629 件、tsc・pyflakes も通過。`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。2026-11-15 のレビュー指摘 6 件の後：`server` と `client` で Phase 2 server 150 件・Phase 3 server 231 件・Phase 2 client 32 ファイル 592 件・Phase 3 client 36 ファイル 627 件、tsc・pyflakes も通過。2026-11-14 のレビュー指摘 4 件（置き換わった引用・分離の上限ほか）の後：`all` で Phase 2 server 146 件・Phase 3 server 219 件・Phase 2 client 31 ファイル 575 件・Phase 3 client 35 ファイル 610 件、tsc・pyflakes も通過。レビュー指摘 4 件（通知中の編集・merge のイベントほか）の後：`all` で Phase 2 server 145 件・Phase 3 server 217 件・Phase 2 client 31 ファイル 573 件・Phase 3 client 35 ファイル 608 件、tsc・pyflakes も通過。レビュー指摘 6 件（staging・テレメトリほか）の後：`all` で Phase 2 server 144 件・Phase 3 server 214 件・Phase 2 client 31 ファイル 569 件・Phase 3 client 35 ファイル 604 件、tsc・pyflakes も通過。レビュー指摘 3 件（acceptServer・carry・話者の引き継ぎ）の後：`all` で Phase 2 server 143 件・Phase 3 server 211 件・Phase 2 client 31 ファイル 566 件・Phase 3 client 35 ファイル 601 件、tsc・pyflakes も通過。レビュー指摘 6 件の後：`server` と `client` で Phase 2 server 143 件・Phase 3 server 210 件・Phase 2 client 31 ファイル 564 件・Phase 3 client 35 ファイル 599 件、tsc・pyflakes も通過。レビュー指摘 5 件の後：`server` と `client` で Phase 2 server 143 件・Phase 3 server 205 件・Phase 2 client 31 ファイル 562 件・Phase 3 client 35 ファイル 597 件、tsc・pyflakes も通過。2026-11-13 のレビュー指摘 2 件（transcribe 再試行・下書き失敗後の作り直し）の後：`all` で Phase 2 server 142 件・Phase 3 server 204 件・Phase 2 client 31 ファイル 561 件・Phase 3 client 35 ファイル 596 件。レビュー指摘 3 件（merge の lease・下書きの書き込み順）の後：`all` で Phase 2 server 141 件・Phase 3 server 203 件・Phase 2 client 31 ファイル 560 件・Phase 3 client 35 ファイル 595 件、tsc・pyflakes も通過。レビュー指摘 2 件（要約・VAD の lease 切れ後の回収）の後：`server` で Phase 2 server 140 件・Phase 3 server 202 件、pyflakes も通過。レビュー指摘 3 件の後：`server` で Phase 2 server 135 件・Phase 3 server 197 件、pyflakes も通過。client は今回変更なし・未実行。設計書レビュー 3 回目の後：Phase 2 server 131 件・Phase 3 server 193 件・Phase 2 client 31 ファイル 559 件・Phase 3 client 35 ファイル 594 件、tsc・pyflakes も通過）。

### 今回の変更と残課題

各記録のコミットの状態は書いた時点のもの（冒頭の「記録の状態」）。

- 2027-01-02（9 回目。レビュー指摘 1 件（インライン 1）・未コミット）：有効。変更は Phase 3 server の設計書だけ（`rebuild.py` と `test_codec_recovery.py`、§18 の本文、テストの対応表）。テストは 4 件増（修正前のコードで 4 件とも Red を確認）。DB のスキーマ・API の形・公開の関数の引数・`minutes_local/`・`src/` は変えていない。
  - **作り直した行の圧縮の記録（Phase 3 server §18 `rebuild`）**：`sha256_flac` が空のままで、控えを失った会議の録音を登録済みの内容だと確かめられず、控えを書き直せなかった。指摘と変えた所：(1) `AudioChunk` に渡すだけでは DB に残らない（Phase 2 の `upsert_chunk` は Phase 3 の列を書かない）。同じ理由で `codec` も `wav` になり、健全な圧縮ファイルを欠損とみなしていたので、両方を `update_chunk` で書く。(2) 「控えが無い・不正なときに限る」とはしない。控えが有効でも同じく空で、後から控えを失うと同じ不具合になる。
  - **読み取りを 1 回に**：向け直し（`_relink_chunk`）と同じく、検証したバイト列から大きさと sha256 を記録する。読んだ後に消えた録音を飛ばす挙動は変えていない（そのテストの差し替え先だけを変えた）。

- 2027-01-02（8 回目。レビュー指摘 1 件（インライン 1）・コミット済み（0b98a1d・0f8be79・06df190・cf99a5b））：有効（7 回目の変更で入った退行。それまでは失敗したプールも `_Worker.pool` に残り、サーバーの終了時の `shutdown` などで止まっていた）。テストは Phase 2 server に 1 件増（修正前のコードで Red を確認）。DB のスキーマ・API の形・公開の関数の引数・`phase1.py`・`src/` は変えていない。Phase 3 server の設計書は `executor.py` を載せ直していないので変更なし。
  - **最初の要求を渡せなかったプールのプロセス（server §16.2 `_Worker.submit`）**：プロセスを起動した後にプールの管理スレッドを起動できないと（スレッド数の上限など）、プールを捨てるだけでは、誰も使わないプロセスがサーバーの終了まで残りえた（再現を確認）。作ったばかりのプールは、止めてから例外を送出し直す。前からあるプールの失敗は、これまでどおり `_start` が作り直す。指摘のもう一方（列に残った要求を捨てる）は 7 回目に対応済み。

- 2027-01-02（7 回目。レビュー指摘 1 件（インライン 1）・コミット済み（e9eeac6・92e60af・aa980b1・7259db1））：有効（6 回目の変更で入った退行）。テストは Phase 2 server に 3 件増（修正前のコードで 3 件とも Red を確認）。DB のスキーマ・API の形・公開の関数の引数・`phase1.py`・`src/` は変えていない。
  - **新しいプールを作れないときのワーカーの入れ替え（server §16.2 `_Worker.submit`）**：入れ替えるときに新しいプールを作っていたので、資源の不足で作れないと、落ちたことが残らず、ワーカーは塞がったまま、待っている要求も止まった。タイムアウトの経路も同じだった（固まったワーカーも止まらない）。指摘の「コールバックで失敗を受けて戻す」ではなく、プールを次に使うときに作るようにして、入れ替えが失敗しない形にした。作れなければ、そのプールが要る要求だけが失敗する。
  - **プロセスを起動できなかったプール（同上）**：失敗で返した要求が列に残り、資源が戻った後の次の要求がその終わりを待っていた（前からある不具合）。最初の要求を渡せたプールだけを残す。
  - **挙動の変化**：プロセスプールを使えない環境では、サーバーの起動時ではなく、最初の STT で失敗する。

- 2027-01-02（6 回目。レビュー指摘 4 件・コミット済み）：有効 2 件・一部有効 1 件・スキップ 1 件。テストは Phase 2 server に 5 件増（3 件は修正前のコードで Red を確認。残りの 2 件は守り）。DB のスキーマ・API の形・公開の関数の引数・`phase1.py`・`src/` は変えていない。Phase 3 server の設計書は `executor.py` を載せ直していないので変更なし。
  - **落ちたワーカーの要求を OOM のままにする（server §16.2 `_release_when_done`）**：推論の終わりの知らせは、落ちた要求より先に、空きを待つ要求を起こす。待っていた要求が先に作り直すので、落ちた要求は「ほかが止めた」とみなして `JobError` になり、モデルを落とさずに再試行していた。知らせの中で作り直し、落ちたことを `_Worker.died` に残す。指摘の 1 つめの案（落ちた要求が受け取るまで空きにしない）は、その要求が取り消されていると誰も作り直さないので採らない（守りのテスト `test_worker_that_died_after_its_request_was_cancelled_is_replaced`）。
  - **ワーカーに届く前に取り消された要求（同上）**：指摘の「`resident_models()` が小さい方だけを返す」は、`_Worker.held`（32db382）で対応済みで、起きない。ただし読み込んでいないモデルも数え、`_Worker.model` も戻らず、次の要求を渡すワーカーの順を誤るので、渡す前の状態に戻すようにした。
  - **Windows で失敗するテスト**：`test_mac_writes_are_flushed_past_the_drive_cache` に、隣のテストと同じ skip を付けた。ディレクトリを開けないことを macOS 上で模して 4 件の失敗を確かめた（Windows の実機では未確認）。`test_mac_flush_failure_is_not_reported_as_saved` は、ディレクトリを開く前に失敗するので変えていない。
  - **スキップ（録音の読み取りの 1 件ごとの上限）**：fe2ba79 で対応済み。`deletion._read_sha256` が 1 件ごとに打ち切って遅れた結果を捨て、DELETE は行を消す前・`set_aside` の前に失敗し、控えは書かない。両方の経路のテストが `tests/test_route_guards.py` にある。`meeting.json` とディレクトリの一覧の上限が無いことは、T-stalled-io に記録済み。

- 2027-01-02（5 回目。レビュー指摘 1 件（インライン 1）・コミット済み）：有効。テストは Phase 2 server に 3 件増（`test_set_aside_directory_is_removed_only_after_the_moved_recordings_are_on_disk` の 3 通り。修正前のコードで 3 件とも Red を確認）。DB のスキーマ・API の形・関数の引数・`phase1.py`・`src/` は変えていない。Phase 3 server の設計書は `deletion.py` を載せ直していないので変更なし。
  - **退けた側のディレクトリを消す前の同期（server §10.4 `_move_back`）**：重なるファイルが無いと、移した先を同期せずに退けた側を消していた。電源断で移動だけが失われると、録音がどちらからも見えなくなりうる。指摘と変えた所：指摘の「移したら `moved` を立てる」だと、移した後の同期に失敗した次の起動で、移すものが無いので同期しないまま消す（その形のコピーで、3 通りのうち `retry` が Red のままになることを確かめた）。`moved` をやめ、消す前に必ず同期する。
  - **既存のテストの変更**：`test_set_aside_copy_is_kept_until_the_rewritten_recording_is_on_disk` の同期の記録に、退けた側を消す前の 2 回（`mic/` と会議のディレクトリ）を足した。重なった録音を消す前に同期することの確認は変えていない。
  - **変えていない所**：戻す先が無く、ディレクトリを丸ごと戻すとき（rename 1 回）は同期しない。その後に消すものが無いため。
- 2027-01-02（4 回目。レビュー指摘 2 件（インライン 2）・未コミット）：2 件とも有効。テストは Phase 2 server に 4 件増（1 件は修正前のコードで Red を確認。残りの 3 件は、置き換えてはいけない場合の守り）、Phase 3 server の設計書に 1 件増（同じテストの 3 件とも、前の警告文で Red を確認）。DB のスキーマ・API の形・`phase1.py`・`src/` は変えていない。
  - **壊れた控えの置き換え（server §10.4 `_move_back`）**：行き先の `meeting.json` から世代が分からなければ、退けた控えで置き換える。指摘と変えた所：(1) 退けた側のディレクトリの名前は世代なので、`generation_of` をそのまま使うと必ず `None` になる。会議 ID を渡せるようにした。(2) 「世代が読める」だけでなく、退けた録音の世代と同じときに限る（別の世代の控えを置くと、この会議の録音が別の世代のものとみなされる）。
  - **録り直した録音を取り戻す手順（Phase 3 server §2.4・§22 `_warn_other_recordings`）**：必ず、古い会議を削除する前にディレクトリを移させる。後の録音がすべて前と同じ内容だと、移さない削除は `204` で成功し、後の録音も消えることを再現した（前の手順は「削除できなければ移す」だったので防げない）。`set_aside` の規則は変えていない。
  - **インターフェースの変更**：`deletion.generation_of` に省略できる引数 `meeting_id`。
- 2027-01-02（3 回目。レビュー指摘 5 件（インライン 2・Minor 3）・コミット済み）：5 件とも有効。テストは Phase 2 server に 10 件増（8 件は修正前のコードで Red を確認。残りの 2 件は、正しい動作を変えないことの守り）、Phase 2 client の設計書に 1 件増（Red を確認）。DB のスキーマ・API の形・`phase1.py`・`src/` は変えていない。
  - **照合で読む録音の上限（server §10.4 `_read_sha256`）**：録音 1 件ごとに 10 秒で打ち切る。`DELETE` は行を消す前に `500`、控えを書く前の照合では控えを書かずに成功のまま。打ち切りを `OSError` の子（`TimeoutError`）にしたので、2 つのルートと Phase 3 の写しは変えずに済み、起動時の照合にも同じ上限が付く。枠は 2 つ（止まったスレッドが、やり直すたびに増えない）。
  - **内容の違う退けた録音（server §10.4 `_move_back`）**：同じ内容だと確かめられなければ、`000000.wav.1.aside` などの録音とみなさない名前で残す。指摘と変えた所：(1) 読めずに比べられないときも残す（失敗にすると、1 件の読めない録音のために、残りの録音がいつまでも戻らない）。(2) もう一度の削除の途中では比べず、どちらも残して一緒に消す（比べると、書き込みロックの中・イベントループの上で録音を読み、上の上限の意味が無くなる）。(3) 前に残した写しも、次に合わせるときに同じ規則で守る。
  - **補完の一覧（Phase 2 client §8、Phase 3 client §3.1）**：保留した `job`・`jobs` は、一覧を `onEvent` に渡し終えてから捨てる。並べ方の規則の候補 (a) は、要求の間に `job` だけが届いたときも取り直すことにした。上限の回数と、超えたときの扱いは、前から決まっていない（T-p2c）。
  - **取り消しのテスト（`test_stt_runtime.py`）**：`busy` は渡した時点で立ち、まだ始まっていない推論は取り消せてしまうので、渡した時点で実行中になるプールに替えた。取り消しでワーカーを空きにする実装では落ちることを確かめた。
  - **インターフェースの変更**：`deletion.put_back` に省略できる引数 `compare`、定数 `deletion.AUDIO_READ_TIMEOUT_S`。
  - **残るもの**：上限があるのは録音の内容の読み取りだけで、一覧・`meeting.json` の読み取り・rename・同期・録音を消す処理には無い（T-stalled-io）。残した `.aside` を使う画面・コマンドは無い（起動時に残したものはログに出る。もう一度の削除がコミットに失敗して残ったものは、ログにも出ない）。
- 2027-01-02（2 回目。レビュー指摘 2 件（インライン 1・Minor 1）・コミット済み（b3c67bc・41cad64・8dd3488・aa3d381・ac024b7・99ff19b））：2 件とも有効。テストは Phase 2 server に 6 件増（4 件は修正前のコードで Red を確認。残りの 2 件は、ふつうの削除が録音を読まないことの守り）。DB のスキーマ・API・`phase1.py`・`src/` は変えていない。
  - **退けた録音を消す前の同期（server §10.4 `_move_back`）**：再送の書き込みが rename の後の同期に失敗していると、行き先のファイルは見えていても電源断で失われうる。そこで退けた方を消すと、両方を失う。重なるファイルのあるディレクトリごとに 1 回、`recordings/` まで同期してから消す。同期できなければ退けた方を残す。
  - **削除の前の照合（server §10.4 `check_before_set_aside`・§21.3。Phase 3 server の `DELETE` にも反映）**：別の世代の控えがある場所の録音の照合（全部の sha256）を、会議の行を消す前に `_write_off_loop` で行う。指摘は `set_aside` の中の 1 か所だけだったが、`put_back` を通る同じ照合（控えが無く、退けた録音が残っているとき）もループで走っていたので、同じ結果を渡すようにした。
  - **残るもの**：会議の削除の rename・同期・録音を消す処理は、まだイベントループの上で走る（T-stalled-io）。`anyio` を `dependencies` に足すかは、引き続き利用者判断。
- 2027-01-02（1 回目。Dependabot #16・コミット済み（3b6917e））：vite 7.3.7 → 7.3.8（GHSA-p4f5-76q4-ffq7、Critical。`package.json` の下限も `^7.3.8`。lock で変わったのは vite だけ）。開発サーバーをネットワークへ公開したときだけ成り立つ脆弱性で、`vite.config.ts` は `127.0.0.1` に固定しているため、`npm run dev` のままなら条件に当たらない（`--host` を付けると当たる）。アラートは main に入るまで Open のまま。`npm audit` 0 件、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`npm run build`（Worklet は独立した JS）通過。
- 2027-01-01（3 回目。レビュー指摘 4 件（インライン 3・Minor 1）・未コミット）：4 件とも有効。テストは Phase 2 server に 5 件増（すべて修正前のコードで Red を確認）。DB のスキーマ・API・`phase1.py`・`src/` は変えていない。
  - **GPU の容量（server §9）**：推論に使う GPU がどれか決まらなくても、どの GPU も同じ容量なら、名前だけを不明にして容量は使う。前は容量も捨て、自動選定の予算が上限なしになっていた。**容量が違う GPU の混在は変えていない**（従来どおり不明で、予算は上限なし。最小値を使うと、表示用の小さい GPU があるだけで LLM が選ばれなくなる）。24,564 MiB と 24,576 MiB のような僅かな違いも、違う容量として扱う。
  - **読めない録音の一覧（server §10.4）**：`Path.glob` は一覧の失敗を捨てて空を返すので、読めないディレクトリを「録音はすべて登録済み」とみなしていた。起動時に別の世代の録音に混ぜ、重なった番号の退けた録音を消した（再現）。**動作の変更**：別の世代の控えがある場所の一覧を読めないときの `DELETE` は、`204` ではなく `500` になる。
  - **期限と同時に終わった STT（server §16.2）**：空いたワーカーで次の要求が始まった後に、前の要求が打ち切りに気づき、次の要求のワーカーを止めていた。自分の推論が終わっていなければ止める形にした（状態は足していない）。
  - **取り消された書き込みの待ち方（`_write_off_loop`。Phase 3 server にも反映）**：書き込みロックは前から終わるまで持っていた。実害は、anyio が取り消しを送り直すたびにループが空回りすること（0.1 秒で 4,723 回）。シールドで止めた。シールドは `Task.cancel()` を止めないので、待ち直しも残した。
  - **残るもの**：`minutes_local` が `anyio` を直接 import するようになった。FastAPI（starlette）と httpx が必ず入れるので動くが、`pyproject.toml` の宣言は `dev` だけ。`dependencies` に足すかは利用者判断（依存の追加は確認が必要なルール）。
- 2027-01-01（2 回目。レビュー指摘 3 件（インライン 2・Minor 1）・コミット済み（33968dd・144a182・e9236c1・25fcd1a・36aee83・7c2cc36））：3 件とも有効。1 件目は指摘の直し方の一部を採っていない。テストは Phase 2 server に 8 件増（5 件は修正前のコードで Red を確認。残りの 3 件は、正しい動作を変えないことの守り）。DB のスキーマ・API・`phase1.py`・`src/` は変えていない。
  - **控えを書く条件（server §10.4・§21.2、Phase 3 §20.2）**：会議の控え（`meeting.json`）を書く経路（作成・登録の再送・確定）を、`deletion.may_write_snapshot` の 1 か所で判定する。1 回目の対応（退けた録音が残っている間、登録の再送だけを止める）は、これに置き換えた。1 回目の後も、退けた録音が無いときの再送・確定の再送・削除の後の再登録の 3 つは、別の世代の録音に今の行の世代を書いていた（どれも再現）。
  - **指摘と変えた所**：(1) 書かないときも応答は成功のままにした。ブラウザは Chunk を送る前に必ず会議を登録するので（`local-saver.ts`）、失敗を返すと、残りの録音の保存も、壊れた録音の書き戻しも止まる。(2) 控えの世代が違っても、そこにある録音がすべて登録済みの内容なら書く。一律に断ると、DB の行を失って送り直した会議の控えが、前の世代のまま残る。(3) 退けた録音が残っていることだけでは断らない。同じ条件を満たせば、次の起動が控え無しでも合わせるので、結果が変わらない。断ると、確定の時刻を失う。
  - **動作の変更**：DB の行だけを失って登録し直した会議を、録音をすべて送り直す前に削除すると、前の録音が消えない（1 件も送り直していなければ 204 で録音が残り、途中なら 500。前はどちらも全部消えた。使い捨てのテストで変更の前後を比べた）。残してある別の録音と見分けられないので、消さない側に倒した。server §10.4 の既知の制限と、確認項目書の DL-01 に書いた。
  - **録音の照合（server §10.4）**：連番を数で比べる。Phase 3 の rebuild が登録する `mic/0.wav` を、別の録音とみなして削除を 500 で断っていた（再現）。
  - **`jobs` の並べ方（Phase 2 client §8、Phase 3 client §3.1。設計だけ）**：一覧の要求と重なった全件の規則を決め、「既知の制限」を置き換えた。行の `creationSeq` だけでは前後が決まらない。候補は 2 つ書き、どちらにするかは決めていない。**設計書のコードは、まだこの規則を満たさない**（T-p2c）。
- 2027-01-01（1 回目。レビュー指摘 2 件（アーキテクチャ）・コミット済み（39e80ef・71b01af・799f093・63432bf・52d43b8））：どちらも 2026-12-28（2 回目）に対応した指摘と同じで、指摘の書く挙動は 32db382 の直前のコードのもの。1 件は一部がまだ有効だった。DB のスキーマ・API・`phase1.py`・`src/` は変えていない。
  - **録音の世代（server §10.4・§21.2、Phase 3 §20.2。有効だった部分を対応）**：`put_back` は控え（`meeting.json`）の世代を信じるが、会議の登録の再送が、失われた控えを今の行の世代で書き直していた。DB を古いバックアップに戻し、録り直した録音の控えが失われていると、再送の後の起動で 2 つの録音を合わせ、退けた録音を消した（修正前に再現）。退けたまま戻せていない間は書かないようにした（`create_meeting`）。控えが残っていれば、修正前も起きない。
  - **STT の予算（スキップ）**：`_Worker.held` が、次のモデルでの推論が成功するか、ワーカーを作り直すまで、前のモデルも数える。
  - **残るもの**：確定の再送が控えの世代を書き換える経路と、戻った会議への PUT が録り直した録音を上書きする経路は、T-recreate の影響 (6) のまま（利用者判断）。
- 2026-12-28（2 回目。レビュー指摘 2 件（アーキテクチャ）と SonarQube Cloud の PR #18・コミット済み（32db382・b2aa2f6・95bfec8・96d4fc5・199d672・21985f7））：2 件とも有効として対応。Phase 2 server のテストは 21 件増、Phase 3 server に固有のものを 7 件。DB のスキーマ・`phase1.py`・`src/`・client の設計書は変えていない。
  - **録音の世代（server §10.4・§21.2、Phase 3 §2.4・§18・§22）**：会議を削除して同じ ID で録り直した後に、DB を削除の前のバックアップに戻すと、退けた前の録音を録り直した録音に混ぜていた。退けた録音が残っていなくても、`rebuild` は録り直した Chunk を古い会議に登録し、古い会議の `DELETE` は録り直した録音を全部消していた（3 つとも修正前に再現）。`meeting.json` に世代（`generation`）を書き、合わせる・登録する・消す前に確かめる。控えが無ければ、録音が行に登録済みの内容かで決める。確かめられなければ、何も動かさない。`rebuild` は控えの世代を行に引き継ぎ、混ざりうるディレクトリを `other_recordings` で警告する（案内どおり古い会議を消して `doctor --rebuild` を実行すると、録り直した方が戻る。ブラウザが同じ録音を送り直した場合は、どちらの録音かを決められず削除を 500 で断るので、ディレクトリを `recordings/` の外へ移してから消す手順も案内する。どちらの手順もテストで確かめた）。
  - **インターフェースの変更**：`deletion.set_aside`・`put_back` に省略できる引数 `registered` を足した。`meeting.json` に `generation` が増えた（API の応答は変わらない）。`DELETE` は、登録済みの録音と登録の無い録音が別の世代の控えの下に混ざっていれば `500` になる。
  - **STT のモデル（server §16.2、基本設計 §5.2）**：要求を渡した時点で前のモデルを忘れていたのを、次のモデルでの推論が成功するまで両方数えるようにした（`_Worker.held`）。**動作の変更**：モデルを替えた直後の 1 件の間は、実際には載る要約も待つことがある。
  - **SonarQube Cloud（PR #18。画像で見えたのは 36 件中 4 件）**：見えた 4 件はすべて対応。`_write_off_loop` の `CancelledError`（Reliability High）は、前から最後に再送出していて動作の不具合ではないが、`except` の中で再送出する形にした。待ち直しを再帰で書くと、anyio が取り消しをループの 1 周ごとに送り直すので際限なく深くなり、ハングする（既存のテストで分かった）。複合 assert は画像では行が分からなかったので、PR の新しい行にある 31 件をすべて分割した。手元の検査で見つけたのは合計 34 件で、**残り 2 件は何か分からない**。ゲートの結果は push するまで確かめられない。
  - **コードを変えていないもの**：戻った会議への PUT が録り直した録音を上書きする経路と、確定の再送が控えの世代を書き換える経路（どちらも再現した）。会議 ID の再利用の問題なので T-recreate の影響 (6) に足した。
- 2026-12-28（1 回目。過去のものを含むレビュー指摘のまとめ・コミット済み（b75c5f9・91b6041・f52e750・e7411f6・c58db76・33f6133））：1 件ずつ今のコードと照合した。対応済みだったのは、PUT の応答のファイルの照合・`holdsImported`・merge の完了の記録・本ファイルの使い回せない DB の境目・2026-12-27 の 4〜6 回目の指摘。Phase 2 server のテストは 95 件増（75 件は修正前のコードで Red を確認。残りの 20 件は、正しい動作を変えないことの守り）、Phase 3 server に固有のものを 8 件、Phase 2 client を 5 件足した（どちらも、旧い設計で落ちることを確かめた。守りの 2 件を除く）。DB のスキーマ・`phase1.py`・`src/` は変えていない。
  - **要約と STT の排他（server §13、Phase 3 §21）**：始めるときに選び直した LLM・STT モデルで判定し直し、一緒に載らなければ待機へ戻す（`_make_room_for_summary`・`handle_transcribe`）。推論中の LLM も数える（`ctx.llm_in_flight`）。lease を失った要約は transcript を LLM に送らない。
  - **merge の待ち（server §13）**：終わっていない Chunk がある間は lease しない（`repo.merge_blocked_sql`）。指摘の `requeue_job` だけだと、STT の再試行を待つ間、merge を取っては戻すことを繰り返すので、lease の側で止めた。消した merge を作り直せないときは、ジョブの全件を流す。
  - **STT のワーカー（server §16.2）**：プールを 1 本ずつに分けた。前は、1 本が落ちると、先に始めた無事な要求が OOM とされ、その会議のモデルが落ちた。並行した要求は巻き込まれない（前は `INTERNAL` で再試行）。
  - **トークンの見積もり（server §19.5）**：「3 文字で 1 トークン」は、日本語の文字起こしで実際の約半分だった。Qwen2.5・Qwen3・Llama 3.1・Gemma 2 のトークナイザで測り、文字の種類ごとの見積もりに替えた。**動作の変更**：日本語の会議は窓が 2〜3 倍に増え、要約の時間も延びる。Reduce の 1 回に入る区間も減り、1 区間の項目が多い会議（話題 6・決定 3・作業 5 など）では、LLM での統合をせずにつなぐだけになる。実際の Ollama では確かめていない（2-f の実機確認で、時間と、つなぐだけになる頻度を見る。多ければ `num_ctx` を増やすか、Reduce の予算を分ける）。
  - **ジョブの失敗と回収（server §11・§13・§14）**：文言の無い `MemoryError` も OOM とする。モデルを落とす一括更新も `updated_at` を進める。lease の切れた要約が待機に戻ったら、会議も `transcribed` に戻す。
  - **保存（server §10.1・§21.2・§22）**：macOS では `F_FULLFSYNC` まで頼む（Chunk 1 つで約 4 ms 増）。データディレクトリの親も起動のたびに同期する。書き込みはイベントループの外で行い、終わるまでロックを持つ。`meeting.json` は、書く前に会議の世代を確かめる。`phase1.py` はどれも変えていない（切り替えで消える）。
  - **会議の削除（server §10.4）**：退けたまま戻せなかった録音を、行き先が作り直されていても合わせる。戻す先の親が無ければ作る（Phase 3 への移行）。一覧を読めなくても起動は続ける。
  - **ハードウェアと LLM の目安（server §9）**：VRAM は CUDA の論理デバイス 0 のもの。**動作の変更**：性能の違う GPU を 2 枚以上積み、UUID も `CUDA_DEVICE_ORDER=PCI_BUS_ID` も指定していなければ、VRAM は不明（`gpu_small`）になる。LLM の目安は量子化の表記（q8・fp16 など）に合わせて増やす。
  - **API**：ASCII でないトークンは 401（前は 500）、会議が無いノートの読み取りは 404（前は番号を返した）、64 ビットに収まらない番号は 422（前は 500）、同期誤差の差の無限大は集計から除く。
  - **クライアント（client §3・§8・§11、Phase 3 client §3）**：知らない種別のジョブがあっても件数を数えられる。一覧の要求より前に保留した `job`・`jobs` は流さない（指摘のサーバー側の版は足していない。残る隙間は §8 に既知の制限として書いた）。
  - **起動コマンド**：案内を `python -m minutes_local …` に統一し、入らない `[project.scripts]` を消した（T-p2s-cutover の推奨のとおり）。
  - **コードを変えていないもの**：会議 ID の再利用（T-recreate）、Cookie（AU-10）、`settle_deletions` の起動順（T-p2s-cutover）。切り替えた後に Phase 1 へ戻す方法は、控えに戻すことと server §1.2 に書いた（そのまま Phase 1 で開くと、登録の再送に `transcribing` が返ることを使い捨てのスクリプトで再現した）。
- 2026-12-27（6 回目。レビュー指摘 6 件・コミット済み（23f34fe・d235f1d・fcaae64・e66a85e・5bf559d））：3 件が有効として対応。会議 ID の再利用の 3 件は、5 回目に 4 つの経路とも再現して T-recreate の影響 (5) に記録済みで、利用者判断のままコードを変えていない。Phase 2 server のテストは 75 件増（52 件は修正前のコードで Red を確認。残りの 23 件は、修正前から正しい判定を変えないことの守り）、Phase 3 server に固有のものを 3 件（修正を外した写しで落ちることを確かめた）。API の応答の形・DB のスキーマ・`phase1.py`・`src/`・client の設計書は変えていない。
  - **時計が戻ったときのジョブの順序（server §8・§21.4・Phase 3 §6・§8）**：画面は同じジョブの `updatedAt` の古い行を捨てるのに、サーバーは今の時刻をそのまま書いていたので、時計が戻った後の遷移が画面に届かず、前の状態のまま止まりえた。ジョブの状態を変える UPDATE と heartbeat（`repo.py` 11 か所・`pipeline.py` 2 か所・`repo_phase3.py` 2 か所）を `MAX(updated_at + 1, 今)` にした。列は足していない（移行済みの DB も使える）。
  - **期限のタイムゾーン（server §19.4 `_zoned_times`・`_has_unpaired_zone`、基本設計 §12.5 段 5）**：「5pm JST」が `quote` の「5pm PST」「5pm」で通っていた。時刻と隣のタイムゾーンの組が `quote` にもあることを求める。換算はしない。組にできないもの・時刻の直後の知らない語（「5pm XYZ」「5pm New York」「17:00 Asia/Tokyo」）は、期限全体が句として現れることを求める。時刻の後ろにふつうに続く語（「17時MTG」「5pm Friday」）は除く（`_NOT_ZONES`）。約 169 万組を修正前後で比べ（使い捨ての検査）、タイムゾーンの無い期限の判定が変わらないことを確かめた。
  - **既知の制限（タイムゾーン）**：タイムゾーンの無い期限（「5pm」）は、`quote` に付いていても（「5pm PST」）従来どおり通す。落とすと、「日本時間の午後5時」を「午後5時」と書いた正しい項目まで消える。「17:00-05:00」の「-05:00」は時刻の範囲と見分けられないので、タイムゾーンとして扱わない（`quote` の「17:00+05:00」でも通る）。列挙に無い漢字の地名（「広州時間」）も「終了時間」などと見分けられず、確かめない。
  - **行が消えた推論との排他（server §13、基本設計 §5.2、Phase 3 §9）**：重ねない設定でも、要約の途中で STT を再実行するとジョブの行が消え、推論が続いているのに別の Runner が STT を始めた。会議の削除・lease 切れの回収と、逆方向（STT の途中で行が消えて要約が始まる・走っているワーカーを止める）でも起きたので、行を消す側ではなく判定する側で直した。実行中のハンドラを `ctx.stt_in_flight`・`ctx.summary_in_flight` で数える（Phase 3 は STT の分が既にあり、要約の分を足した）。**動作の変更**：要約の途中で再実行すると、新しい STT は前の要約の推論が終わるまで待つ。
- 2026-12-27（5 回目。レビュー指摘 2 件・コミット済み（b44459f・8221807・9ace197・b7292d0））：インライン 1 件は有効として対応。アーキテクチャ 1 件は再現したが、ID の再利用を許すかが利用者判断（T-recreate）なのでコードを変えていない。Phase 2 server のテストは 28 件増（15 件は修正前のコードで Red を確認。残りの 13 件は、修正前から正しい判定を変えないことの守り）。API・DB のスキーマ・`phase1.py`・`src/`・client と Phase 3 の設計書は変えていない（Phase 3 に `validate.py` の写しは無い）。
  - **期限の年度（server §19.4・基本設計 §12.5 段 5）**：「来年度11月20日」が「来年度」と「11月20日」に分かれ、`quote` の「来年度に確認し、11月20日に提出」や「今年度11月20日に確認し、来年度に提出」の寄せ集めで通っていた。指摘は `_REL_YEAR_JA` だけを挙げていたが、月日を先に取る `_DATE` の年にも「度」が要る（片方だけだと「来年度11月」と「20日」に分かれる）。比較側は変えていない。同じ原因の「来年度11月」（「来年度の11月」が通らず、「来年度」だけの期限を裏付けていた）「来年度11月末」「来年度第2週金曜」「2027年度11月末」と、相対の年の後ろのスラッシュの月日（「来年11/20」「来年度11/20」）も直した。
  - **動作の変更**：年の無い期限は、「11月20日」なら年度の付いた `quote`、「11/20」なら相対の年・年度（「来年11/20」「来年度11/20」）の付いた `quote` では通らない（年の付いた日付と同じ扱い）。「来年度は11月20日」のように助詞を挟んだ `quote` も、「来年度11月20日」を裏付けない（「来年は11月20日」と同じ。通さない側）。約 162 万組を修正前後で比べ（使い捨ての検査）、変わったのは年度か、相対の年とスラッシュの月日を含む組だけで、新しく通るのは同じ表現が並んだ `quote` だけと確かめた。
  - **既知の制限（前から）**：「昨年」「翌年」「本年」（「度」付きも）は期限の表現の列挙に無く、後ろの月日だけで比べる（「昨年11月20日」は「昨年に確認し、11月20日に提出」で通る）。数字の年の後ろのスラッシュの月日（「2027年11/20」「2027年度11/20」）は年と組にしないので、年の無い「11/20」を裏付ける（年の付いた期限の寄せ集めは、句の一致で落ちる）。網羅性は基本設計 §28 の持ち越し。
  - **作り直した会議への処理の要求**：指摘の 2 つ（STT の再実行・失敗の除外）に加え、要約の再生成と無音の Chunk の手動 STT も同じ。4 つとも使い捨てのテストで再現し、T-recreate と server §26 R8 に足した。ジョブの再試行（`/jobs/{id}/retry`）はジョブの id で引くので起こらない。
- 2026-12-27（4 回目。レビュー指摘 7 件・コミット済み（84bef0a・55aca76・69daa4b・d7d976e・026711a））：インライン 4 件は有効。アーキテクチャ 3 件はコードを変えていない。Phase 2 server のテストは 4 件増（4 件とも修正前のコードで Red を確認）。API の応答の形・DB のスキーマ・`phase1.py`・`src/`・client と Phase 3 の設計書は変えていない。
  - **LLM の出力の読み取り（server §19.4・基本設計 §12.5 段 1）**：整数の桁数（`ValueError`）と入れ子の深さ（`RecursionError`）の上限を超えた出力も `SchemaValidationError` にし、1 回だけ作り直す。上限は外していない。指摘の直し方だけでは足りなかった：Python 3.14 では、読み取りを通った深い入れ子が、スキーマの検査の失敗の文言を作るときに `RecursionError` になる。文言に LLM の出力を載せないようにして塞いだ（`last_error` に会議の中身が残らなくなった）。Python 3.11〜3.14 で確かめた。
  - **テストの見逃し 2 件**：再生成のイベントのテストは、同じ行を待機に戻すので id だけでは順序が分からず、コミット済みの状態も見る（`_record_events` が id と状態を控える）。止まった記憶装置のテストは、会議の状態を書き換えてから確かめていたので、読むだけにした。どちらも、不具合を入れた写しで、前のテストは通り、今のテストは落ちることを確かめた。
  - **LG-01**：Phase 1 は、想定外の例外の原因をどこにも残さない（使い捨てのサーバーで確かめた）ので「未達」に直した。`phase1.py` は切り替えで消すので直していない。
  - **`settle_deletions` の起動順**：3 回目の確認のまま。今の起動は Phase 1 で、切り替えのときの確認は T-p2s-cutover にある。
  - **Cookie（AU-10）**：利用者判断のまま（T-p2s-cutover。推奨は受け付けない）。
  - **作り直した会議に届く SSE**：有効。再現して T-recreate と server §26 R8 に足した（実装は方針の判断の後）。
- 2026-12-27（3 回目。レビュー指摘 5 件・コミット済み（32558f8・c167946・ae503dc・ac9183f・57fc263））：4 件が有効、1 件（アーキテクチャ）は確認だけ。Phase 2 server のテストは 49 件増（50 件を足し、内部の関数を直接呼ぶ 1 件を置き換えた）。28 件は修正前のコードで Red を確認した。残りは、正しい判定・動作を変えないことの守り。Phase 3 の写しでも、修正前の版で落ちることを確かめた。API の応答の形・DB のスキーマ・`phase1.py`・`src/`・client の設計書は変えていない。
  - **書き込みロックの中の待ち（server §21.2・Phase 3 §20.2）**：録音の有無の確かめ直しとディレクトリの同期も、PUT・確定のどちらでも 10 秒で打ち切り、500 を返す（ブラウザは再送する）。確定の同期は、ディレクトリごとではなく全体で 1 回の上限にした（合わせて 20 秒。ブラウザの期限は 30 秒）。会議の登録の再送の同期（ロックの外）にも上限を付け、枠は分けた（重なるので、共有すると正常な再送が 500 になる）。書き込み（`write_atomic`）には付けていない（T-stalled-io）。
  - **期限の曜日と日付の組（server §19.4・基本設計 §12.5 段 5）**：**動作の変更**：「Friday 11/20」は、`quote` でもその 2 つが並んでいるときだけ通す（`_day_dates`）。指摘は英語の曜日だけだったが、「金曜11/20」「明日11/20」も同じ欠陥だったので合わせて直した。同じ曜日と日付を並べた書き方どうし 16,464 通りで、修正前後の判定が変わらないことを確かめた（使い捨ての検査）。項目を 2 つ並べた `quote`（18,720 通り）でも比べた。既知の制限：読点は区切りの違いとして問わないので、「金曜、11/20 に提出」のように続けて書いた別の句は、組とみなす。曜日と日付を読点だけで 3 つ以上続けた `quote`（「11/20, Friday, 11/23, Monday」）は、組を取り違えることがある（上の検査で残った差は、すべてこの形）。
  - **ハンドラのイベント（server §13・§20、Phase 3 §21）**：作ったジョブのイベントは、作ったトランザクションの中で確定する（`_created_job_events`）。コミットの後の配信の失敗は記録だけする（`_publish_committed`）。指摘の行のほかに、merge の `transcript_version` と要約の `summary_version` の配信は守られておらず、失敗するとコミット済みの merge・要約が再試行されていた。`_publish_created_job` は廃止。
  - **控えを読むテスト**：7 か所に `encoding="utf-8"` を付けた。Shift_JIS のロケール（`LC_ALL=ja_JP.SJIS`・`-X utf8=0`）で、修正前は `UnicodeDecodeError`、修正後は通ることを確かめた。
  - **`settle_deletions` の起動順**：設計書の `__main__.py` を展開して動かし、Phase 2・3 とも「ロック → `build_context` → `settle_deletions` → `sweep_once` → `resume_finalized` → Runner → 受け付け」の順と確かめた（使い捨てのスクリプト）。変更なし。常設テストは T-p2s-cutover。
- 2026-12-27（2 回目。レビュー指摘 5 件・コミット済み（5ad33a0・cb1d63d・9d853b2・89add72・4e18b92））：5 件とも有効。Phase 2 server のテストは 28 件増（15 件は修正前のコードで Red を確認した。残りの 13 件は、担当者の、修正前から正しい判定を変えないことの守り。Phase 3 の写しでも、修正前の版で落ちることを確かめた）。API の応答の形・DB のスキーマ・`phase1.py`・`src/`・client の設計書は変えていない。
  - **書き込みロックの中の録音の照合（server §21.2・Phase 3 §20.2）**：指摘は Phase 3 の設計書だったが、同じ欠陥が Phase 2 の実装にもあったので両方直した。ロックを待つ間に登録された Chunk の照合を、10 秒の上限と専用の枠で行う（`_recheck_under_lock`）。打ち切ったら 500（ブラウザは再送する）で、書き戻さない。`_read_off_loop` に省略できる引数 `timeout_s` を足した。
  - **merge の完了（server §14・§20、Phase 3 §21）**：`handle_merge` も結果と同じトランザクションでジョブを `completed` にする。前は、コミットの直後にワーカーが落ちると、要約まで終えた会議が `transcribed` に戻ったまま止まった。コミットの後に終わった撮り直しは、その行を消して merge を作り直す。消えた行の完了は Runner から流れないので、`handle_merge` が流す（merge の完了の `job` イベントは、ふつう 2 回流れる。2 回目に所要時間が付く）。前提が変わった既存のテスト 2 件（コミット済みの merge が回数切れになる前提）を書き直した。
  - **担当者（server §19.4・基本設計 §12.5 段 4）**：`_name_in` を足し、ラテン文字の名前は語の境目で比べる。空白の無い「SuzukiTaro」は「Suzuki Taro」に当たらなくなった（要確認に回る）。`prompts.py` は変えていない。
  - **重複の見直し（server §18.3・Phase 3 §14・基本設計 §11.3）**：指摘は「置き換えた行と比べ直す」だったが、それだけでは、残っている別の行との重複が 2 つとも残るので、残っている行のすべてと比べる。乱数の入力 12.8 万通りで、外した行が必ず残した行の重複で、残した行どうしは重複しないことを確かめた（使い捨ての検査）。
  - **モデルのロックのテスト**：相手がロックまで来たことを待ってから、待たされていることを見る。Phase 3 の言語判定の同じ形のテストも直した。ロックを無効にした写しで 3 件とも落ちる。
  - 残した課題：T-stalled-io。
- 2026-12-27（1 回目。レビュー指摘 7 件・コミット済み）：6 件が有効、1 件（Cookie 認証）は利用者判断のまま。Phase 2 server のテストは 31 件増（回帰テストは修正前のコードで Red を確認した。挙動を変えないことの守りは修正前から Green）、Phase 3 server に固有のものは 1 件減（`rebuild` のテストを 3 通りから 2 通りに直した）、Phase 2 client は 2 件増。クライアントの指摘 2 件は、修正前の reducer で再現した。Phase 3 の写しも、修正を 1 つずつ外した版で落ちることを確かめた。`phase1.py`・`src/`・Phase 3 client は無変更。DB のスキーマと API の応答の形は変えていない。
  - **消えたジョブの見分け方（client §11）**：**`UiState.jobsGeneration` と `jobs_loaded` の `jobsGeneration` を廃止**し、`UiState.jobsListedSeq` を足した。前は、要求の後にジョブの全件（`jobs`）を受けると一覧の応答を丸ごと捨てた。回数は会議をまたいで数えていたので、会議 A の全件で会議 B の一覧まで捨て、B のジョブが空のまま残った。サーバーが行ごとに送る `creationSeq`（使い回されない）で、消えたジョブの行だけを除く。W7 に、前の会議の購読を止めてから新しい会議を開く順序を書いた（イベントは会議 ID を持たない）。既知の制限：会議 A → B → A と開き直した直後、最初の全件を受ける前に、前に A を開いていたときの一覧が遅れて届くと、消えたジョブが一時的に出る。購読を始めるたびに全件を流す（§8 の補完）ので、そこで直る。
  - **要約の実行中の再生成（server §12・§21.3、基本設計 §12.7・§14）**：**動作の変更**：実行中（`leased` / `processing`）は `422 VALIDATION`。前は行を `pending` に戻したので、LLM が動いたまま STT の排他が外れ、要約も二重に走った。ワーカーが落ちて残った行は、lease 切れ（最長 5 分）まで断る。同じ排他の抜けが STT の再実行と会議の削除にも残る（T-active-summary）。
  - **起動時の録音の削除（server §10.4・§6、確認項目書 DL-01）**：`settle_deletions` は、行の削除をディスクに残してから録音を消す。残せなければ消さずに次の起動へ回す。`db.connection.flush_commits`・`storage.deletion.put_back_kept` を足した。**Phase 3 の動作の変更**：`doctor --rebuild` は、削除した会議の録音を消さずに残す（トランザクションの中では同期できない。次の `serve` が消す）。
  - **期限の英語の曜日と日本語の時刻（server §19.4、基本設計 §12.5 段 5）**：**動作の変更**：「Friday 午後5時」「Friday午後」を 1 つの表現にした。「Friday 17時」は「Friday」「17時」だけの期限を裏付けなくなった（「金曜17時」「Friday 5pm」と同じ扱い）。`quote` にそのまま写した期限が新たに落ちる例は、句の間に区切りのあるランダム入力約 9 万組では無い。区切りの無い連結（「17:00meow」など）を混ぜた約 11 万組では、新たに落ちるものが 371 件、新たに通るものが 383 件あった。途中の版で見つけた語の境目の誤りは直し、テストを足した。
  - **リンクを作るテスト（§23）**：3 か所を `_link_directory` にまとめ、Windows の権限エラー 1314 だけを skip にした。Windows の実機では未確認。
- 2026-12-26（6 回目。レビュー指摘 5 件・コミット済み（609efa4・ae9b3c4・8eba00f・23411b4・bf13835・52ebe45））：すべて有効（スキップなし）。Phase 2 server のテストは 32 件増、Phase 3 server に固有のものを 3 件。削除と時刻の回帰テストは、修正前のコードで Red を確認した（挙動を変えないことの守りは修正前から Green。電源断のテストは、同期を外した版で落ちることを確かめた。`test_interrupted_delete_is_settled_at_startup` の 2 件は新しい関数のテストなので、後始末をしない仮の関数で落ちただけ。行を見ずに消す版・1 件の失敗で止まる版で落ちることを確かめた）。残した行の全件比較は、行を 1 つ消す版で落ちることを確かめた（製品コードは元から正しい）。Phase 3 の写しも、修正を 1 つずつ外した版で落ちることを確かめた。`phase1.py`・`src/`・Phase 2 / 3 client は無変更。DB のスキーマは変えていない。
  - **中断した会議の削除（サーバー §10.4 `storage/deletion.py`（新規）・§21.3・§22、基本設計 §14、確認項目書 DL-01）**：**動作の変更**：2026-12-23（2 回目）の「録音 → 行」の順をやめた。録音を先に消し始めるので、途中で失敗すると、残った会議の録音が欠け、ブラウザに控えの無い Chunk は二度と直せなかった。録音を `recordings/.deleted/{世代}/` へ退け、行の削除をディスクに残してから消す。行の削除までに失敗すれば録音を戻す。**`500` の意味が 2 つになった**：会議が残っていれば録音は無傷、会議が無ければ録音が `.deleted/` に残っている。どちらも同じ要求の送り直しでやり直せ、録音の残りは次の起動でも消す。
  - **知っておくこと（削除）**：録音を消し終えられなかった会議は一覧に出ないので、画面を開き直すと送り直す手段が無い（次の起動が消す）。空き容量が無くて行の削除を書けないと `507` で何も消えない（前は録音が先に消えて空きができた）。`Database.flush`・`repo.get_meeting_by_generation` を足した。
  - **Phase 3**：`rebuild` は走査の前に退けた録音を決着させ、`.deleted/` を会議として読まない。
  - **期限の時刻（§19.4、基本設計 §12.5 段 5）**：**動作の変更**：「午後5:30」「午後の5時」の午前・午後まで比べる。「5:30」は「午後5:30」では裏付けられなくなった（「5時」と「午後5時」と同じ扱い）。旧版とのランダム入力約 4 万組の差分は、「午前」「午後」を含む組だけで、`quote` をそのまま写した期限が落ちる例は無い。
  - **テスト（§23）**：録音の欠けの検査（一覧・確定・再送）は、削除の失敗では欠けなくなったので、録音を直接消す形に Arrange を変えた。共有の `HANDLERS` を書き換えたまま戻さないテストが Phase 3 にも 1 件あり、合わせて直した。
- 2026-12-26（5 回目。レビュー指摘 5 件・コミット済み（000c508・c7ca3fb・c68a4b5・e35933f・b2a106e・778fafa））：すべて有効（スキップなし）。Phase 2 server のテストは 10 件増（インライン 1〜3 と手動 STT の回帰テストは、修正前のコードで Red を確認した。`import *` を違反にしない場合と、手動 STT の控えの扱いの 2 件は守りで、修正前から Green。後者は、控えを消さない版・`model_name` に書く版で落ちることを確かめた）。Phase 3 の写しは、修正を 1 つずつ外した版で、対応するテストが落ちることを確かめた。`phase1.py`・`src/`・Phase 2 / 3 client は無変更。
  - **DB のスキーマ**：`processing_jobs` に `attempt_stt_model` を足した。Phase 2 はまだ切り替えていないので、マイグレーション 4 をその場で直した（`creation_seq` と同じ。番号は増やしていない）。Phase 3 の 010 も同じ列順にした。
  - **手動 STT の lease 切れ（サーバー §13.2・§14、基本設計 §7.3）**：手動 STT のジョブは行に `model_name` が無く、最後の試行がワーカーごと落ちると、並行したジョブが小さいモデルに落としていても `failed` になった。試行が使うモデルを推論の前に控え、Sweeper が比べる。`model_name` には書かない（書くと次の試行の指定になり、設定を変えても前のモデルのまま走る）。
  - **まだ `failed` になる場合**：手動 STT の最後の試行が、推論の前の失敗（音声の読み取りの打ち切り）か、モデルを控える前の lease 切れで終わったとき。前と同じで、利用者の再試行を待つ。
  - **transcript の版（§21.3、基本設計 §14）**：**動作の変更**：`GET …/transcript?version=` は、今の版のほかは 404。merge は行の版を付け替えるので前の版は残っておらず、空の一覧の 200 を返していた。今の画面の設計（client）は版を指定しない。
  - **モデルの取得（§10.2）**：配置の後の `refresh_stt` が失敗しても `completed` と記録し、失敗はログに残す。前は `running` のまま残った。
  - **`import *`（§23.2、確認項目書 SE-02）**：`asyncio`・`os`・`socket`・`_socket`（下のモジュールを含む）からの `import *` を違反にした。
  - **同期誤差（§23）**：p95・p99 とも 3.0 であることを確かめる（製品コードは元から正しい）。
- 2026-12-26（4 回目。レビュー指摘 5 件・コミット済み（3c2c83d・08095a7・c099dab・a0f81a2・4ccf3e0））：すべて有効（スキップなし）。回帰テストは修正前のコードで Red を確認した（Phase 2 server で 34 件増、Phase 3 server に固有のものを 1 件。34 件には、挙動を変えないことの守りで修正前から Green のものを含む。`test_exclusion_before_the_failure_record_is_kept` は、今回の修正が作りうる競合の守り）。Phase 3 の写しは、修正を 1 つずつ外した版で、対応するテストが落ちることを確かめた。`phase1.py`・`src/`・Phase 2 / 3 client は無変更。DB のスキーマは変えていない。
  - **再実行の途中の要約（サーバー §8・§14、基本設計 §12.7）**：STT の再実行の途中（会議が `transcribing`）で受け付けた再生成は、再実行の merge が終わるまで lease しない（Phase 3 は `lease_job_fair` も）。前は、やり直しが残っているのに会議が `completed` になり、終わった要約の行が残って新しい版の要約も作られなかった。受け付け（202）は変えていない。再実行の STT が失敗したまま残っていれば、再試行か除外まで待つ。
  - **メモリ不足の判定（§3・§11）**：メモリ不足・確保の失敗を名指しする文言だけにした。前は `cublas`・`cuda error` を含むだけで OOM にしたので、cuBLAS のライブラリが無いだけで会議のモデルを tiny まで落としていた。文言は CTranslate2 のソースで確認した。CPU の `std::bad_alloc` は新しく OOM として扱う。
  - **期限の「今日」「昨日」（§19.4）**：T-ja-today。「一昨日」も足した（無いと「昨日」に縮む）。「本日」は「今日」と同じ表現とみなす。「明日」と同じ規則になるので、`quote` の「今日17時」は `deadline` の「今日」「17時」を裏付けなくなる。
  - **モデルの置き換え（§10.3 `storage/model_lock.py`・新規）**：読み込み（STT のワーカー、Phase 3 の言語判定）と置き換えを、モデルごとのファイルロックで順番に行う。Windows の経路は自動テストで通していない。
  - **見つけたが直していないもの**：「翌日」「前日」「当日」とひらがなの日の語にも、期限の照合の同じ穴がある（T-ja-rel-day）。
  - **録音の欠損（§14）**：Chunk の `missing` とジョブの `failed`（`INVALID_AUDIO`）を 1 つのトランザクションで記録する（`repo.mark_job_unreadable`）。これで要らなくなった `pipeline.restart_if_repaired`・`JobError.chunk_marked_missing` は消した。`finish_job` は、先に除外された（`cancelled`）ジョブを書き換えない。Runner の記録が失敗しても、`failed` のイベントは流す（`_publish_job`）。
- 2026-12-26（3 回目。レビュー指摘 9 件・コミット済み（9bc5f82・5d2a2d3・5d7553f・0a058df・66a6528・143744f））：すべて有効（スキップなし）。回帰テストは修正前のコードで Red を確認した（Phase 2 server で 42 件増、Phase 3 server に固有のものを 4 件。42 件には、挙動を変えないことの守りで修正前から Green のものを含む。モデルの置き換えの失敗と途中で落ちたときの 4 件は、新しい関数のテストなので、修正前のコードでは関数が無くて落ちただけ。サンプリングの Red は、実装後に機能を外した写しで確かめた）。`run_forever` の `on_failed` と、それを渡す Phase 3 の `serve` の配線にはテストが無い（`sweep_once` に直接渡す形だけを確かめた）。Phase 3 の写しは、修正を 1 つずつ外した版で、対応するテストが落ちることを確かめた。`phase1.py`・`src/`・Phase 2 / 3 client は無変更。DB のスキーマは変えていない。
  - **ディスク満杯（サーバー §6・§21.1）**：SQLite は満杯で自分から巻き戻すので、続けて出した `ROLLBACK` の失敗が元の `SQLITE_FULL` を隠していた。開いているときだけ巻き戻し、`SQLITE_FULL` は Phase 1 と同じ 507 にした。`COMMIT` が失敗するとトランザクションが開いたまま残り、以後の書き込みがすべて失敗する穴も合わせて塞いだ。
  - **ノート（§21.3）**：`lastAppliedSummaryVersion` は、`null` で消し、省略で残す。今の画面は必ず付けて送り、`null` は「反映していない」の意味だけで使う。
  - **サンプリング STT（§21.3・基本設計 §13.2）**：**動作の変更**：`vadSamplingRatio`（既定 0）を実装した（§26 R2）。選んだ無音 Chunk の結果は transcript に入り、発話があれば `vad_false_negative` に数える。手動の「この区間を文字起こし」の結果は、今も数えていない（R2 に残した）。
  - **VAD のコミット後の lease 切れ（§14）**：T-vad-commit の案のとおり。Phase 3 は、`sweep_once` / `run_forever` に足した `on_failed` で、話者分離が有効かを `serve` から渡す（渡さないと分離を飛ばして merge を作る）。
  - **期限の照合（§19.4）**：「today」「yesterday」「day before yesterday」を後ろの時刻と 1 つの表現にした。ほかの曜日と同じ規則になるので、`quote` の「today at 5pm」は `deadline` の「today」「5pm」を裏付けなくなり、「end of today」は「today」で通るようになった（「end of Friday」と同じ）。
  - **重複の排除（§18、基本設計 §11.3）**：比べるのは、続いた Chunk の境界の前後 3.5 秒に両方の行が掛かる組だけ。`resolve_source` の 3 つ目の引数は、連番の表から Chunk の表に変わった。今のクライアントの Chunk は必ず続いているので、ふだんの結果は変わらない。
  - **モデルの取得（§10.2）**：作業場所（`.{name}.staging`）に全ファイルをそろえてから、ディレクトリごと置き換える。取り直しの間は 2 つ分の空きが要る。途中で落ちたときの片付けは `serve` と次の取得が行う（`serve` の分は切り替え前なので設計書だけ）。
  - **010 の連番（Phase 3 server §4）**：`sqlite_sequence` の最大を引き継ぐ。
  - **見つけたが直していないもの**：日本語の「今日」「昨日」にも、英語と同じ穴がある（T-ja-today）。
- 2026-12-26（2 回目。レビュー指摘 6 件・コミット済み（140c3a6・5a6dbd9・7232afa・d5facc2・e40a610））：すべて有効（スキップなし）。回帰テストは修正前のコードで Red を確認した（Phase 2 server で 12 件増、Phase 2 client で 7 件増、Phase 3 server に固有のものを 1 件。`contiguous` の Overlap と、除外した STT を戻さないことの 2 件は、挙動を変えないことの守りで修正前から Green）。Phase 3 の写しは、修正を 1 つずつ外した版で、対応するテストが落ちることを確かめた。`phase1.py`・`src/` は無変更。
  - **確定の前の同期（サーバー §21.2）**：書き戻しが rename の後の同期に失敗した Chunk（PUT は 500）は、ファイルは見えていて一覧では `registered: true` なので、ブラウザは送り直さずに確定へ進めた。確定のトランザクションの中で、`verified` にする前に同期する（`_sync_chunk_directories`）。Phase 3 は `verified` を件数の確認より前に書いていたので、Phase 2 と同じ位置へ移した。
  - **Overlap（§16.4・§20、基本設計 §10.3）**：前の Chunk の終わりと今の Chunk の始まりが一致するときだけ付ける。今のクライアントの Chunk は必ず続いている（同じフレームから同じ丸めで出す）ので、ふだんの動作は変わらない。直したのは `overlap.py` ではなく呼び出し側の `handle_transcribe`（Phase 3 は `_run_stt`）。
  - **修復の後の再開（§14・§21.2、基本設計 §9.4）**：**動作の変更**：録音を読めずに `failed`（`INVALID_AUDIO`）になった VAD・STT は、同じ内容の再 PUT で待機に戻る（除外した STT は戻さない）。`missing` の記録と `failed` の記録は別のトランザクションで、確かめ直しの間ロックを待った PUT は必ずその間に入るので、Runner の側でも見る（`JobError.chunk_marked_missing`）。
  - **STT の完了（§14・§20、基本設計 §9.3）**：要約と同じ `repo.mark_job_committed` を、結果のトランザクションで呼ぶ。「Chunk は completed、ジョブは failed」の組は起きなくなった。それを前提にしていた既存のテスト 8 件は、印を外して回収させる形（`_expire_as_uncommitted`）に Arrange だけを変えた。
  - **ジョブの順序（サーバー §7・§21.4、client §11、基本設計 §8.5）**：`processing_jobs` に `creation_seq`（`INTEGER PRIMARY KEY AUTOINCREMENT`。`id` は `UNIQUE`）を足し、`GET /jobs`（`creationSeq`）とイベントに載せた。画面は、同じジョブは `updatedAt`、作り直したジョブは `creationSeq` で比べる。時刻はどれもサーバーの時計が戻ると逆転し、ふつうの `rowid` は一番新しい行を消すと番号を使い回す。
  - **欠けた列（client §3）**：指摘は `isJobSummary` だが、これは元から `undefined` を断る。原因は手前の `jobFromServerRow` の `?? null` で、そちらを直した。
  - **見つけたが直していないもの**：VAD にも同じ隙間がある（T-vad-commit）。
- 2026-12-26（1 回目。レビュー指摘 8 件・コミット済み（fb96860・e2a2740・bebbcbd・38c064b・2a8ee5f））：すべて有効（スキップなし）。回帰テストは修正前のコードで Red を確認した（Phase 2 server で 56 件増、Phase 2 client で 2 件増。挙動を変えないことの守りは修正前から Green）。Phase 3 server に固有の 3 件は、修正した処理だけを外した写しと、Phase 2 の判定に差し替えた写しで Red を確認した。`phase1.py`・`src/` は無変更。
  - **LLM の応答の上限（サーバー §5・§22、基本設計 §12.2）**：設計は `cpu_only` を 1,800 秒としていたが、実装は全区分で 600 秒だった。`Thresholds.llm_read_timeout_cpu_s` を足した。
  - **待機中の STT のワーカー（§9・§13・§16.2、基本設計 §5.2）**：ワーカーはジョブの後もモデルを抱えるのに、重ねる判定は 1 本分しか引いていなかった。本数分を引き、前のジョブで読んだモデルも数える。**数えるだけでは、排他にしても待機中のワーカーがメモリを占めたまま要約が始まるので、重ねない要約の前にワーカーを止めてモデルを手放す**（次の STT は読み直す）。`STTExecutor` に `resident_models`・`release_models`、`tiers.allow_concurrent_stt_and_llm` に必須の引数 `stt_workers` が増えた。**動作の変更**：12 GiB の GPU の large-v3（2 本）と 13B 級は、重ねずに順に走る。実際の VRAM では確かめていない。
  - **期限の照合（§19.4、基本設計 §12.5 段 5）**：略記の曜日（「Fri. 5pm」「Weds. 5pm」）は、残っていれば deadline 全体を句として求める。「11/20 at 5pm」は「11/20 5pm」と同じ 1 つの表現にした。`_TIME_SUFFIX` だけを直すと「11/20 at 5pm sharp」が落ちるので、時刻の後ろの語の境目も残す（「at」の無い「11/20 5pm sharp」が前から落ちていたのも直った）。旧版とのランダム入力 6 万件の差分を分類し、「at」も略記の曜日も含まない 30 件は全件、残りは分類ごとに例を見て、狙った変化であることを確かめた。旧版で通っていた「同じ文をそのまま写した期限」で落ちるものは無い。**動作の変更**：「11/20 at 5pm」の quote は、日付だけの「11/20」・時刻だけの「5pm」を裏付けない（「at」の無い形・「Friday at 5pm」と同じ扱い）。後ろに英語の語が続く「11/20 5pm sharp」も、日付だけの「11/20」を裏付けなくなった（後ろに何も続かない形と同じ）。
  - **Overlap と VAD（§16.4・§17、基本設計 §10.3・§13.1）**：付ける Overlap を 1 ms 単位にそろえた。512 サンプルに満たない最後の音声を捨てず、0 で埋めて判定する（長さは実際の音声の分だけ）。30 秒の Chunk は毎回、末尾の 16 ms を見ていなかった。
  - **起動時の照合（§14）**：`resume_finalized` の読み取りをイベントループの外に出し、専用の枠（2）と 30 秒の打ち切りを付けた。`serve` はこの後に要求を受け付けるので、止まった記憶装置があるとサーバーが起動しなかった。打ち切った会議は `finalized` のまま次の起動で拾う。
  - **ジョブの一覧（client §11）**：1 行ごとに全件を探していたのを索引にした（`putJobs`）。旧実装と 4,000 通りの操作列で結果が同じことを確かめた。
- 2026-12-25（2 回目。レビュー指摘 8 件・コミット済み（2e4dd11・eb01bf7・8902597・366e323・5f3f4de））：すべて有効（スキップなし）。回帰テストは修正前のコードで Red を確認した（Phase 2 server で 18 件増、Phase 2 client で 7 件増。挙動を変えないことの守り 3 件（確定前の会議の登録し直し・小さいモデルでも落ちるジョブ・読めない音声）は修正前から Green）。`phase1.py`・`src/` は無変更。
  - **登録し直しの応答（サーバー §21.2）**：確定の応答を失ったブラウザは会議の登録からやり直すが、Phase 2 サーバーは処理の状態（`transcribing` など）を返し、今のブラウザはそれを壊れた応答として扱うので、確定の再送に届かず「確定待ち」で止まっていた。確定後の会議は `finalized` と返す（Phase 1 の契約の値だけにする）。処理の状態は変えない。**T-p2s-cutover の前に必要だった修正。**
  - **SSE の購読のあふれ（§13.1・§21.5、基本設計 §14）**：古いイベントだけを落として接続を続けていたので、画面は欠けたことに気づかず、補完も走らなかった。終わりの印を入れて接続を閉じ、つなぎ直しの補完に任せる。キューの上限は変えない。
  - **手動 STT のイベント（§21.3・§21.4）**：作ったジョブだけを流していたので、消した merge（Phase 3 は話者分離も）の行が画面に残った。全件の `jobs` を流す。撮り直しの完了で消した merge が作り直されるまで残る制限は、そのまま。
  - **落とす前のモデル（§13.2 `_downgrade_stt`）**：会議のモデルが未記録のとき、今の設定のモデルから落としていた。OOM になったジョブが使ったモデルから落とす。合わせて、落とした後より小さいモデルで待つジョブを大きい方へ変えないようにした（この直し方で新しく起こりえたので）。
  - **回数切れの後の小さいモデル（§13.2・§14・§15、基本設計 §7.3・§9.1・§9.4）**：最後の試行の間に会議のモデルが落ちると、それを試さずに `failed` になり merge を止めていた。**動作の変更**：`max_attempts` を超えて、落とした後のモデルで続ける（続けるたびにモデルが小さくなるので最大 4 回）。`pipeline.retry_on_smaller_model` を Runner と Sweeper が使う。推論の時間切れにも使ったモデルを付けた（手動 STT のジョブは行に `model_name` が無い）。手動 STT の lease 切れと推論の前の失敗は、使ったモデルが分からないので従来どおり `failed`。
  - **ブラウザ側（client §3・§11）**：`jobs_loaded` に、一覧を要求した時点の `jobsGeneration` が必須になった（全件の置き換えより前に要求した応答を捨てる）。`jobFromServerRow` は値を既定値で補わず、`isJobSummary` に通らない行を捨てる（Phase 3 の `events.ts` は同じ関数を使うので無変更）。
  - **複雑さ**：`_on_failure` の後続処理を `_settle_failed` に、Sweeper の回数切れの扱いを `_fail_exhausted` に切り出した。SonarQube Cloud の判定は push するまで確かめられない。
- 2026-12-25（1 回目。レビュー指摘 13 件と SonarQube Cloud の品質ゲート・コミット済み（8a9b7e4・07061fa・812b046・e4b327a・286d2d5・ba09e01））：12 件が有効。アーキテクチャの 1 件目（削除した会議 ID）は既に起票済みの利用者判断（T-recreate）なので実装せず、影響の範囲を確かめて本文だけを直した。回帰テストは修正前に Red を確認した（Phase 2 server で 55 件増、Phase 2 client で 5 件増、Phase 3 server に固有のものを 1 件。Phase 3 の 1 件は、合わせる処理だけを外した写しで確認。挙動を変えないことの守りは修正前から Green）。`phase1.py`・`src/` は無変更。
  - **ジョブのイベント（サーバー §21.3・§21.4、client §8・§11、基本設計 §14）**：要約の再生成と手動 STT が、待機に入ったジョブを流していなかった。STT の再実行はジョブを作り直すのに、前の id が消えたことを伝えていなかった。全件の `jobs` イベントを足し、画面が置き換える（接続時の補完も同じ形で流す）。merge の行だけを作り直す経路は、画面が同じ種別・同じ Chunk の前の行と入れ替える。
  - **再送の前の同期（§21.2 `_sync_stored`）**：rename の後の同期に失敗した書き込みのやり直しが、ファイルがあるだけで 200 を返していた。Chunk の 2 経路と `meeting.json`。
  - **欠けた録音の一覧（§21.2、確認項目書 DL-01）**：途中で失敗した削除の後も `GET /chunks` が `registered: true` を返し、ブラウザが送り直さなかった。ファイルが無い・`missing` の Chunk は `false` にした。
  - **落としたモデルの引き継ぎ（§13 `_follow_downgrade`、基本設計 §7.3）**：OOM で落としたとき実行中だったジョブが、lease 切れ・時間切れ・利用者の再試行で、前のモデルのまま戻っていた。lease の時点で会議のモデルに合わせる。Phase 3 はライブ STT も同じ。
  - **LLM の選定（§9・§13.1、基本設計 §7.2）**：目安が予算を超えるモデルを自動で選んでいた。`tiers.select_llm` に引数 `budget_bytes` が増えた。**動作の変更**：予算内のモデルが無ければ未選定で待つ（理由をジョブの `last_error` に残す。設定で指定すれば予算を問わない）。
  - **ほか**：Ollama の一覧の形が違えば「届かない」にする。モデルの取得の同期に失敗したら、新しく置いた `model.bin` を残さない。録音の開始時刻が使えない同期誤差サンプルは、受け取った時刻のまま記録する。「5 p.m.」を「5pm」と同じ時刻とみなす。`BEGIN IMMEDIATE` の検査を構文木で行う。退避分を消す判定を `accepted` と比べる（client §10。取り込んだ下書きを失うことがあった）。
  - **SonarQube Cloud（PR #17、C Reliability Rating）**：ゲートを落としていたのは Reliability の 7 件だけで、すべて直した：`_heartbeat` の `CancelledError`、`whisper_files` の戻り値、`dict.fromkeys` 2 件、正規表現 3 件（繰り返しに上限を付けた。期限の側は旧版とランダム入力 12 万件で同じ結果。モデル名の側は 5 桁以上の大きさを読まなくなる）。画面の注釈にあった `Annotated` は 4 件とも直した。`executor.py` の `list()` は、別のスレッドが変えうる辞書の写しなので残す。残りの保守性の指摘（約 260 件。うち 215 件はテストの `assert` の分割）は、評価が A でゲートを妨げないので手を付けていない。**ゲートの結果は push するまで確かめられない。**
- 2026-12-24（2 回目。レビュー指摘 19 件・コミット済み（cc200cc・2ff49db・cf17b42・03d34ac・8cd16f0・6194292））：すべて有効（スキップなし）。回帰テストは修正前のコードか、修正を外した写しで Red を確認した（Phase 2 server で 68 件増、Phase 2 client で 5 件増、Phase 3 server に固有のものを 2 件。うち、挙動を変えないことの守りは修正前から Green：同じ文の期限が通る・小さいモデルなら重ねる・client の「revision 4 で始まる会議の最初の保存」など）。`phase1.py`・`src/` は無変更。
  - **会議の世代（サーバー §8・§21.2・§21.3、基本設計 §8・§14）**：`meetings.generation`（行を作るたびに振る乱数）を足し、作り直しの判定を作成時刻から替えた（同じミリ秒・時計の巻き戻しで見分けられなかった）。既存の行には移行で振る。
  - **`DELETE` の契約（§21.3、確認項目書 DL-01）**：`If-Match: <generation>` を必須にした（無ければ 428、違えば 404）。応答が失われて送り直した削除が、同じ ID で作り直した会議の録音を消していた。`GET /meetings`・`GET /meetings/{id}` が `generation` を返す。
  - **ノートの最初の revision（§21.3）**：削除のたびに番号を控え（ノートが無くても）、作り直した会議は `GET` がその番号を返す。消した会議の最初の保存（`If-Match: 0`）が、作り直した会議に入っていた。
  - **再送の `200`（§21.2）**：照合の後にロックの中で世代・行・ファイルを確かめ直す。待つ間に登録された Chunk も、ファイルが無ければ書き戻す（既存のテストは、ファイルが無いまま 200 を返すことを見逃していた）。ファイルが無事なのに `missing` のままの Chunk は、再送で `registered` に戻す（`OSError` を `missing` にしたので、一時的な失敗でも付くようになった）。Phase 3 は、照合の間の圧縮を欠損とみなさない。
  - **大文字小文字だけが違う ID（§21.2）**：録音のディレクトリが実際に同じになるときだけ断る。
  - **ジョブ（§13・§15・§20・§21.4）**：再試行・除外・merge が作った要約をイベントで流す。重ねてよいかを、選定ではなくジョブが実際に読む STT モデルで決める。並行した OOM の 2 件目を、落とした後のモデルで再試行する（T-oom-second・R9）。VAD・STT の `OSError` も確かめ直しを通す。`pipeline.exclude_failed`・`on_merge_completed` の戻り値が変わった。
  - **要約（§19.4・§19.5、基本設計 §12.3・§12.5 段 5）**：Reduce の入力を予算に収め、段階を分ける（どの 2 つも入らなければ LLM を通さずにつなぐ）。英語の期限が文の終わりをまたがない。「11/20。5pm」の「5pm」は、別の文の時刻として数えるようになった（前は既知の制限）。
  - **重複（§18.3、基本設計 §11.3）**：連番が隣り合う Chunk の間だけ比べる。
  - **保存（§10）**：rename の後にデータディレクトリまで同期する。モデルの取得も、内容とディレクトリを同期してから次のファイルへ進む。Phase 3 の圧縮も、WAV を消す前に同期する。
  - **テスト（§23.2）**：`BEGIN IMMEDIATE` を許すのを `db/connection.py` だけにした。環境変数の書き換えの検査が、`os`・`environ`・`putenv` の別名も見る。
  - **Phase 2 client §10**：エディタに渡さない控え（`accepted`）から下書き・`PUT`・引き継ぎを作る。その場で書き換えてから取り消した編集が、書き込み中・並んだ下書きに残っていた。
  - **見つけたが直していない（範囲外）**：`phase1.py` の `_write_atomic` はディレクトリを同期しない（切り替えで消える）。
- 2026-12-24（レビュー指摘 20 件・コミット済み（a2f67f9・92c09d9・c0755e4・fe88d86・2b6d8c0・896536f））：すべて有効（スキップなし）。回帰テストは修正前に Red を確認した（Phase 2 server で 61 件増。うち、挙動を変えないことの守りは修正前から Green）。検証の手順（§23.1）は、旧手順と新手順を同じスタブに通して比べた（自動テストではない）。Red を作れないのは、残りの候補を複製しない変更（Minor）だけ。`phase1.py`・`src/` は無変更。
  - **STT と要約の排他（サーバー §13、基本設計 §5.2、R6 を解決）**：重ねない設定でも、要約の途中で STT が始まっていた。双方向にした。Phase 3 はライブ STT も同じ。
  - **確定（§21.2）**：照合の後に会議の削除が途中で失敗すると、行はそのままで録音だけが欠け、欠けたまま確定していた。確定のロックの中でファイルの有無を見る（sha256 は計算し直さない）。Phase 3 は欠けた Chunk を `missing` にして再送させる。
  - **会議の作り直し（§21.2・§21.3・§26 R8）**：本文を受け取る間に削除・作り直された会議に、前の録音を登録しない（404）。ノートの revision は、削除した会議の続きの番号から始める（`retired_note_revisions`。会議の ID と番号だけを残す）。同じ ID の再登録は従来どおり 201。
  - **大文字小文字だけが違う会議 ID（§21.2・§21.3、確認項目書 DL-01）**：macOS・Windows の既定では録音のディレクトリが同じになり、片方の削除がもう片方の録音を消す。作成を 422 で断り、既にある組は削除も 422 で断る。
  - **計測値（§21.2 `_sync_sample`）**：`wallClockStartEpochMs`・`frameClockDriftMs` が範囲外だと PUT が 500 になり、送り直しても通らなかった。計測値だけを捨てる・補う。
  - **ヘルス（§21.2）**：`freeDiskBytes` が起動時の値のままだった。要求のたびに読む。
  - **通知（§20・§21.3）**：VAD が作った transcribe ジョブと、再実行で `transcribing` に戻った会議の状態を、コミットの後に流す。`pipeline.on_vad_completed` の戻り値は（適用したか, 作ったジョブの id）になった。
  - **再試行（§11、基本設計 §9.4）**：スキーマ不一致の再生成が、合成の 1 回とジョブの再試行で重なり、最大 4 回生成していた。ジョブとしては再試行しない。
  - **モデル（§9・§13・§19.6）**：区分外の STT を指定したときの目安が 0 だった（大きい STT を LLM と重ねる）。手動 STT の並行した OOM で 2 段落ちていた（推論に使ったモデルを `JobError.stt_model` で渡す）。注意書きが「13b」を「3b」に当てていた。
  - **期限の検証（§19.4、基本設計 §12.5 段 5）**：「Friday, November 20」が、曜日だけ同じ「Friday, November 27」で通っていた。切り出せない日付（月名・序数・曜日に添えた日）が残れば、全体を句として求める。
  - **重複（§18.2・§18.3）**：確信度が同点のとき、後の Chunk の行が先に始まると後の方を残していた。連番で決める（`resolve_source` に省略できる引数 `sequence`）。
  - **テスト（§23.1・§23.2）**：Reduce の応答の補助関数が根拠を引き継ぐ（全項目が検証で落ちていた）。argv[0] の変数の検査が match の捕捉・`except ... as`・def・class も見る。
  - **検証の手順（Phase 2 / 3 server §23.1）**：`uv venv` の失敗を見逃して 3.12 で通り、検証の失敗も終了コード 0 になっていた。スタブで失敗の経路を確かめた。
  - **Phase 2 client §10 `applyDraft`**：回数が尽きた後のエコーは何もしないので、エディタがその場で書き換えてから取り消した編集が `state.json` に残り、後の `resume()` が送っていた。知らせずに内容を戻す。書けずに持った下書き（`unwrittenDraft`）も同じオブジェクトなら戻す（戻さないと書き直しと `dispose()` に残る。テストで確かめた）。
  - **見つけたが直していない（範囲外）**：T-oom-second・T-diarize-summary（「次の作業」）。
- 2026-12-23（2 回目。レビュー指摘 24 件・未コミット）：すべて有効（スキップなし）。コードの指摘は、直す前に使い捨てのテスト（VAD は同じ集計の計算）で現行コードの再現を確かめた。足したテストは Phase 2 で 63 件・Phase 3 だけの 2 件。挙動を変えないことの守りと次の 3 つを除き、修正前に Red を確認した。3 つは修正前のコードで判定まで進まないので、修正前に起きることは使い捨てのテストと計算で確かめた：`test_db_import_is_detected_in_every_form`（検査の関数がテスト側にある）、`test_english_overlap_is_deduplicated_by_words`（足した関数の import で止まる）、`test_voiced_windows_count_whole_runs`（関数がまだ無い）。変更は `minutes_local/` 16 ファイル・`tests/` 8 ファイル（どちらも Phase 2 server の設計書と同じ内容）・基本設計・Phase 3 server・確認項目書・本ファイル。`phase1.py`・`src/`・client の設計書は無変更。
  - **会議の削除（サーバー §21.3、確認項目書 DL-01）**：行を先に消し、録音の削除の失敗を捨てていた。録音 → 行の順にし、どちらも書き込みロックの中で行う。消せなければ 500 で会議が残り、もう一度の削除でやり直せる（表やジョブは足していない。会議の行が「消し終えていない」印になる）。録音が既に無ければ消せたものとして扱う。
  - **PUT の重なり（§21.2）**：ファイルをロックの外で書いていたので、内容の違う PUT が重なると、先に登録した行と後のファイルが食い違い、後の方も 200 だった。確かめ直し・書き込み・登録を同じロックの中で行い、後の方は 409。待つ間に会議が消えていれば 404、同じ内容が登録済みなら確定後でも 200。
  - **確定の対象（§21.2）**：照合の間に削除・作り直された会議を、件数が合えば確定していた。会議の行（`created_at`）と Chunk の行（`id`・`sha256` の集合）で確かめ直す（404 / 409）。
  - **確定前の `exclude-failed`（§21.3）**：Chunk が 0 件の録音中の会議で merge が走り、以後の PUT が 409 になった。422 で断る。0 件で確定した会議の merge は従来どおり。
  - **ノートの `If-Match`（§21.3、§26 R5 を解決）**：基本設計 §14 の「必須」に合わせ、無ければ 428、revision として読めなければ 422。`repo.put_notes` も revision を必須にした。「²」で 500 になっていたのも直った。
  - **要約の検証（§19.4・§18.1）**：短縮 ID の対応を `segment_refs` 1 つにし、行に出す側と解決する側で共有（3 件以上の衝突・12 桁の衝突・切り詰めによる解決の 3 つを解消）。重複は採用した項目とだけ比べる。期限の「2027年の11月20日」を年まで 1 つの表現にする。
  - **英語の重複（§18.2、Phase 3 のエコーも）**：空白の無い `normalized_text` を分けて 1 語にしていたので、1 語違うだけで両方残った。`Candidate.words`（`normalize_words`）で比べる。
  - **VAD の集計（§17）**：512ms の発話を 320ms と数えて無音にしていた。区間の窓を先頭から数え、要る窓の数は切り上げる（`voiced_windows`）。`detect()` の配線は numpy のある検証用の環境で一度だけ確かめた（`.venv` に numpy が無いので自動テストは集計だけ）。
  - **モデルの選定（§9・§13.1）**：LLM の大きさを表記の全体で読む（「13b」が「3b」に当たっていた）。STT と重ねるかは選んだ LLM の目安で決め、選び直すたびに計算し直す。「mistral:latest」のように大きさを読めないモデルは重ねない（STT の後に要約する）。
  - **Ollama（§19.1、確認項目書 SE-09）**：プロキシの設定があると transcript がプロキシへ届いた。`trust_env=False` にした。`message` が `null` などの応答は `PROVIDER_UNREACHABLE` として待つ。
  - **ジョブ（§13.2・§20）**：lease の延長が DB のエラー 1 回で止まり、二重に実行されえた。続けるようにした。STT の実行中に別のジョブの OOM で落としたモデルを、完了時に元へ戻していたのも直した。
  - **ログ・トークン（§21.1・§22）**：500 の原因をサーバーのログに残す（メソッドとパスまで。LG-01・LG-04・LG-05 を更新）。トークンの部分書き込みを最後まで続ける。
  - **テスト自体の漏れ（§23.2・§23.3）**：`from .. import db` を見逃していた検査と、ヘッダの欠落だけで通っていた WAV・sha256 のテストを直した。
  - **Phase 3 server**：載せ直しているファイルに同じ変更を当てた。PUT はロックの中で所有者も確かめ直す（待つ間に別の利用者が同じ ID で作り直した会議に書かない）。`lan`・`flac`・`dev` の cryptography・soundfile・numpy に上限を付けた（DP-04）。検証状態の件数は 2026-12-12 のままだったので実測値にした。
  - **API の挙動の変更（切り替え前なので動いているサーバーには影響しない）**：`DELETE` は録音を消せないと 500 で会議が残る、`exclude-failed` は確定前に 422、ノートの PUT は `If-Match` が無いと 428・不正なら 422、確定は作り直された会議に 404・Chunk が入れ替わっていれば 409、Chunk の PUT は内容の違う後の方に 409（前は 200）・待つ間に会議が消えていれば 404（前は 409）。Phase 2 client は `If-Match` をいつも付けるので変更は要らない。
  - 残り：`phase1.py` L82 のトークンの書き込みは 1 回だけのまま（切り替えで消える）。DL-01 の実機（Windows の開いているファイル）、SE-09 の OS のプロキシ設定、LG-05 の例外の文言は確認項目書に書いた。
- 2026-12-23（T-mark-retry の決着と Phase 2 サーバーの並置・未コミット）：利用者判断 3 件（範囲は並置まで・T-mark-retry は書き直しの成功で再開・依存は足すが uvicorn は素のまま）。
  - **T-mark-retry（Phase 2 client §10 `retryHeldEdit`・§12・§15.1 W13）**：起票時の 2 案ではなく第 3 案。印付きの下書きは `scheduleHeldRetry` が 1・5・30 秒後に `onError` なしで書き直しているので、それが成功したら、印の書き込みの失敗で止めた保存を `resume()` で再開する。debounce は 1〜2 秒なので、回数が尽きた後の保存の予約（まだ `dirty`）より先に書き直せることがあり、そのときも再開する（最初の実装は `offline` のときだけ見ていて、この順序で止まった）。`onError` は最初の 1 回のまま、既存のテストの期待は 1 件も変えていない。PUT が届かなかった `offline` は `markWriteFailures` が 0（送る前に戻す）なので見分けられ、従来どおりサーバーの復帰を待つ。テスト 4 件（3 件は修正前に Red。残る 1 件は見分けの条件を外すと Red）。Phase 3 client に写しは無い。
  - **並置（サーバー §1.2 の 1・2）**：設計書から展開した 46 ファイルとテスト 13 ファイルを、土台 15（`test_migrate_and_fencing`）→ Merger 5（`test_overlap_and_merge`）→ 残り 26（ほかの全テスト）の順に置いた。Red は未配置の `ModuleNotFoundError` で確認し、空のエクスポートを置く段階は省いた（設計書のコードは展開して Red → Green 済みのため）。切り替えを前提にする 5 件（12 ケース）は `pyproject.toml` の `addopts` で除いた。
  - **設計書の手順の誤り（サーバー §1.2・§25）**：2 の完了条件（compat の全件通過）は、3 で差し替える CLI を呼ぶテストと、`phase1.py` の `BEGIN IMMEDIATE` で落ちる `test_begin_only_in_connection` があるので満たせなかった。§25 の「2-a は §5〜§8 と §21」も、`conftest.py` が全体を読み込むので成り立たない。どちらも実態に直した。
  - **`/openapi.json` が未認証で読めた（サーバー §21.1・Phase 3 server §20.1、確認項目書 LG-09）**：Phase 1 の実装は無効にしていたのに、Phase 2・3 の設計は `openapi_url` を残していた。`openapi_url=None` にし、`test_api_schema_and_docs_are_not_served` を足した（修正前に Phase 2・3 とも Red）。
  - **細工した Host ヘッダで認証を抜けられた（サーバー §21.1・Phase 3 server §20.1 `auth_and_headers`、確認項目書 AU-04）**：自動のセキュリティレビューの指摘。認証が要るかを `request.url.path` で決めていたが、`request.url` は Host ヘッダから組み立てるので、Host を検証しない版の Starlette では `Host: 127.0.0.1/x?` で `/v1/` の外に見え、トークンなしで通る。Phase 3 は同じ値を所有者の照合にも使っていた。実ソケットで確かめた結果：`uv.lock` の Starlette 1.7.0 は Host を検証するので通らず、`pyproject.toml` の範囲に入る FastAPI 0.115.0（Starlette 0.38.6）では 200 が返った。ルータと同じ `request.scope["path"]` で判定するように直し、`test_auth_decision_uses_routed_path_not_request_url` を足した（1.7.0 でも修正前に Red になるよう、細工した Host で組み立てた `request.url` を再現する）。直した後は 0.38.6 でも 401。
    - **`phase1.py`（L209）は同じ書き方のまま**：`uv sync` で入る版では通らないので、並置の範囲では変えていない。切り替えで消える。Chrome などのページからは Host を変えられないので、問題になるのは同じマシンの別の利用者・プロセスから（Phase 3 では LAN から）。
  - **依存（サーバー §2・Phase 3 server §1.1、確認項目書 DP-04）**：psutil 7.2.2・pytest-asyncio 1.5.0 を追加し、httpx を実行時へ移した。ほかの版は変わっていない。`uvicorn[standard]` は `uvicorn` にし、Phase 1 の上限を設計書にも引き継いだ。`stt`・`cuda` の extras は宣言だけで、入れていない（`uv.lock` には載る）。README の `uv sync --extra test` は `--extra dev` に変えた。
  - **実プロセスと移行の確認**：新しい CLI を別ポート（43118）・一時ディレクトリで起動し、認証・PUT と再送・確定・VAD ジョブの完了・`MODEL_MISSING` の待機・二重起動の拒否・Ctrl-C での終了を確かめた（待ち受けは 127.0.0.1 だけ）。`private/phase1-data` の複製で移行し、会議 11 件・Chunk 85 件の値が保たれ、録音の照合が 11 件とも通った。原本は無変更（前後のハッシュが一致）、複製は削除済み。
  - **照合スクリプト（`design-doc-sync`）**：Python・TOML のブロックも比べるようにした。前は Phase 2 サーバーの設計書を渡すと何も比べずに終了コード 0 だった。比べるブロックが無い文書は終了コード 2 にした。
  - 観察：マシンの負荷が高いとき（Vitest を 2 本同時に走らせ、別のプロジェクトの検査も動いていた）に、`backend-outage.test.ts` が 5 秒のタイムアウトで 1 回落ちた。どちらが効いたかは切り分けていない（単独では 8 回とも通過、負荷が下がった後に `--maxWorkers=4` で 2 本同時でも通過。T8 と同じ種類の不安定さ）。
  - 未確認：実モデル（faster-whisper・Silero）・Ollama との結合、新サーバーと実ブラウザの結合、Windows（T-win-acl）。
- 2026-12-19（レビュー指摘 1 件・未コミット）：一部有効。変更は本ファイルだけ（「次の作業」の T-win-acl の 1 行目）。設計書・製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **T-win-acl の版の書き方（本ファイル「次の作業」）**：「Windows の Python 3.11.10 以上（または 3.12.4 以上）」は 1 つの境目として読むと 3.12.0〜3.12.3 も含み（3.11.10 より新しい）、3.13 系も書いていなかった。判定そのもの（Phase 2 / 3 server §22 の `require_windows_mkdir_acl`）は既に系列ごとの範囲で、3.13.0a1〜a6 も断っている。本文を判定と基本設計 §15 にそろえ、系列ごとの範囲・正式版の境目・英語以外の Windows では 3.13.0b2 以上を書いた。
  - スキップ：指摘の「3.12.3 を通す」。Windows の 3.12.3 は `mkdir(mode=0o700)` が ACL を締めない（CVE-2024-4030 の修正は 3.12.4 から）ので、設計どおり断る（T-win-acl の 2 行目・P2 server §23 のテストも 3.12.3 を断る側に置いている）。3.12.3 を通すのは Windows 以外（同じテストの `linux` の組）。
- 2026-12-18（レビュー指摘 1 件・未コミット）：有効。変更は `docs/design-local-phase2-client.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。`applyDraft`・`sameContent` を載せているのは Phase 2 client だけ（Phase 3 client は `NotesStore` を載せ直していない。grep で確認）。
  - **エディタがその場で書き換えた内容をエコーと取り違える（Phase 2 client §10 `NotesStore.applyDraft`・§12 のテスト・§15.1 W13）**：`onChange(this.state)` が渡す `state.json` はインスタンスが持つオブジェクトそのもので、エディタがそれを持ったままその場で書き換えて `setDraft` に返すと、`this.state.json` も書き換わっているので `sameContent(content, this.state.json)` が真になる。印の書き込みの回数（`MARK_WRITE_ATTEMPTS`）が尽きた後なら、その編集はエコーとして早期リターンで捨てられた（状態・下書き・保存の予約のどれも変えない）。尽きる前でも `markWriteFailures` を数え直さなかった。直し方は指摘の 2 案のうち「独立した控えと比べる」：`state.json` を置き換えるたびに渡す前に `contentKey`（`sameContent` が比べるキーを並べ替えた JSON。`sameContent` もこれを使うように書き換えた）を `shownContent` に控え（コンストラクタ・`set()` の `json` を含む patch・`applyDraft`・`acceptServer`）、エコーはこれと比べる。`set()` は `json` を含む patch のときだけ控え直す（`sync` だけの更新で控え直すと、書き換えた後の内容を控えてしまう）。もう 1 案の「エディタに渡す状態を凍結・複製する」は、凍結はその場で書き換えるエディタを strict mode で投げさせ（エディタとの契約の変更）、複製は通知のたびに文書全体を写すので採らなかった。回数が尽きた後の本当のエコー（同じ内容を作り直して返す）は従来どおり何もしない（既存のテスト 2 件が通過）。
  - 回帰テスト：「印の書き込みが失敗し続けて offline で止まった後に、エディタが渡された内容をその場で書き換えて返した編集は、エコーとみなさずに保存する」。修正前のコードで Red を確認（`b.puts` が `[]`）。最初の版は offline の通知の中のエコーが無く、1 回の失敗で offline になって回数が尽きず、修正前でも通ってしまったので、offline の通知の中のエコーで 3 回使い切ること（`savings` が 3）を前提として確かめる形に直した。
  - 未変更：`holdsImported`（`importHeldDraft` が取り込んだ内容が今の内容かを見る）も `this.state.json` と比べるが、その場で書き換えられると「違う」と判定して項目を残す側に倒れる（重複は出ても内容は失わない）ので変えていない。`doSave` の `unchangedSince`（参照の比較）も、書き換えた後の `setDraft` で `state.json` が別のオブジェクトになるので今回の経路では誤らない。
- 2026-12-16（レビュー指摘 1 件・未コミット）：有効。変更は `docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。`doctor --init-tls` を書いているのはこの 2 つだけ（grep で確認。Phase 2 には TLS が無い）。
  - **TLS を作り直した後の serve の再起動（Phase 3 server §19 `generate_self_signed` のコメント・§22 の表の `doctor --init-tls` の行、TL-03）**：`doctor --init-tls` はロックを取らないので serve の動作中にも実行できるが、`_cmd_serve` は uvicorn に `ssl_certfile`・`ssl_keyfile` を渡すだけで、uvicorn は `Config.load()` の中で一度だけ `create_ssl_context` を作る（`.venv` の uvicorn で確認）。動いている serve は再起動するまで前の証明書を出し続け、再起動の前に各端末で受け入れ直すと前の証明書を受け入れることになる。手順を「`doctor --init-tls` の成功を確かめる → serve を同じ `--bind`・`--tls` で再起動 → 各端末で受け入れ直す」と書いた。鍵を置き換えた後に証明書の書き込みが失敗した場合も、動いている serve は前の組で動き続け、組にならないまま再起動すると起動しないので「次に起動する `serve --tls` は読み込めない」に直した。単一利用者のときは再起動で `rotate_token` がトークンも作り直す（Phase 1 §4.3・AU-09）ことも書いた。
  - 未変更：`_cmd_doctor` の表示（「ブラウザで初回に証明書の受け入れが必要です」）に再起動の案内は足していない（埋め込みコードの振る舞いの変更になるので、足すなら出力を確かめるテストを先に書く）。
- 2026-12-15（2 回目。レビュー指摘 3 件・未コミット）：3 件とも有効（1 件目は指摘の直し方を採らず記述とテストで対応）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。Phase 3 の設計書に該当する写しは無い（grep で確認）。
  - **印の書き込みの回数（Phase 2 client §10 `MARK_WRITE_ATTEMPTS` のコメント・§12 のテスト名・§15.1 W13）**：「印の書き込みを待つ間に入った内容の違う編集は、前の書き込みの失敗を数えずに自分の分として 3 回試す」と書いていたが、3 回になるのはテストの `saving` の通知の中のエコーが毎回保存を予約し直すからで、エコーも `onError` の中の編集も無ければ、後の編集は自分の印の書き込みを 1 回試して `offline` で止まる（展開して実測：1 + 1 回）。これは待つ間に編集の無い最初の失敗と同じ扱い（§12「最初のノートを作る PUT の前の印の書き込みが失敗したら PUT を送らず、印を書けてから送る」が 1 回の失敗で `offline`・`onError` 1 回を確かめている）で、前の書き込みの失敗は世代（`markWriteGeneration`）で数えていない。記述を「予約し直すのは待つ間に編集が入ったときだけ」に直し、テスト名を「エコーが予約し直す保存を…」にした。テストを 2 件足した：エコーの無い `onError` の中の編集が予約し直す保存を後の編集の分として 3 回試す（世代の比較を外すと 1 + 2 回で Red を確認）、予約し直す編集が無ければ後の編集は 1 回試して `offline` で止まり `resume()` で送る（今の契約を固定するテスト。Red の確認はしていない）。指摘の直し方（`saving` のままでも回数が残れば予約し直す）は、展開して当てると上の最初の失敗のテストだけが落ちた（1 回の失敗で `offline` にならず、`onError` も 3 回になる）。既存の契約を変えるので採らず、T-mark-retry に積んだ。
  - **3.13.0b1 と英語以外の Windows（基本設計 §15 の Python の版）**：CVE-2024-4030 の修正（gh-118486）は 3.13.0b1 に入ったが、ACL の SDDL が言語に依存する別名を使っていて、英語以外の Windows では `mkdir(mode=0o700)` が `OSError: [WinError 1332]` で失敗する（gh-118773。表題「tempfile.mkdtemp and pip fail on non-English Windows with 3.13.0b1」。修正は `Misc/NEWS.d/3.13.0b2.rst` の Security）。ACL を締めないまま作るのではなく作成が失敗する（安全側）ので、`require_windows_mkdir_acl` の境目は変えず、基本設計に「英語以外の Windows では 3.13.0b2 以上を勧める」と書いた。3.11・3.12 の境目はそのまま（`Modules/posixmodule.c` を v3.13.0b1・v3.13.0b2・v3.12.4・v3.11.10 のタグで比べ、b1 は名前（`CURRENT_USER`・`SYSTEM`）で ACL を組み、b2・3.12.4・3.11.10 は言語に依らない同じ SDDL `D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;OW)` を使うことを確かめた）。server §22 の docstring・エラー文言は無変更。
  - **`handle_transcribe` の置き換えの本文（Phase 2 server §14）**：段落の冒頭が「Chunk がまだ `completed` でなければ消してから入れる」「既に `completed` だった場合は完了済みの merge ジョブも消す」のままで、同じ段落の後半・§22 の表・コード（`replaced = completed or has_merged_segments`、実行中の merge でも staged、`delete_finished_job` は無条件）と食い違っていた。冒頭を「`completed`・merge を通った行がある・実行中の merge がある、のどれかなら staged、どれにも当たらないときだけ消してから入れる」「どちらの場合も（初めての完了でも）完了済みの merge ジョブを消す。ジョブの行だけで公開中の segments には触らない」に直した。コードは無変更（指摘の「merge ジョブの削除を staged の条件にそろえる」は、手動 STT の初めての完了で残った行が作り直しを止めるのでコードどおり無条件のままにした）。
- 2026-12-15（レビュー指摘 3 件・未コミット）：3 件とも有効。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **期限の表現が文の終わりをまたぐ（Phase 2 server §19 `_hint_text`・`_deadline_supported`／`_quote_hints` の docstring・`_TIME_SUFFIX` のコメント・§23 の表、基本設計 §12.5 段 5）**：`_hint_text` が「。」「！」「？」も落としていたので、quote の「来年11月末。金曜に提出」が「来年11月末金曜」になり、別の文の時期と曜日を寄せ集めて deadline の「来年11月末金曜」を裏付けていた（「明日？午後5時」「11/20。17:00」の日・日付と時刻も同じ）。文の終わり（`_SENTENCE_END`、NFKC 後の `[。!?]+`）で分けてから従来の処理をし、改行で連結する。空白で残すと `_TIME_SUFFIX` などの ` ?` が文をまたいでつなぐので、どの表現も当てない改行にした。読点・「の」は従来どおり落とす（「来週、金曜」）。「.」は「5 p.m.」「Fri.」や数字の間に現れるので境目にしない。回帰は `test_deadline_expression_does_not_cross_sentence_end`（4 件の parametrize。修正前に 4 件とも Red）、読点の側は `test_deadline_expression_within_a_sentence_ignores_commas`（修正前から Green の確認用）。Phase 3 server はこのファイルを載せ直していない。
  - 既知の制限として docstring に書いた（未対応）：英語の時刻の除去（`_ATTACHED_TIME_EN`）は `_spaced` の上で動き文の終わりを空白にするので、「11/20。5pm」の「5pm」は日付に付いた時刻として英語の側から除かれ、日本語の側も「11/20」だけになって、時刻だけの deadline「5pm」は通らない。通さない側で、修正前から同じ。英語の表現（`_EN_DEADLINE_HINTS`）も `_spaced` の上で切り出すので文の終わりをまたぎ、quote の「Friday? 5pm」が deadline の「friday 5pm」を裏付ける（修正前から同じ。今回の規則は日本語・数字の表現に限ると docstring に書いた）。
  - **TLS の作り直しの手順（Phase 3 server §19 `generate_self_signed` のコメント・§22 の表、TL-03）**：「`doctor --init-tls` をやり直せば両方を作り直す」とだけ書いていたが、`--host` を省くと `_cmd_doctor` は `127.0.0.1` だけの証明書を作り、LAN の端末からは名前の不一致になる。前と同じ `--host` を付けてやり直すこと、作り直した証明書を各端末で受け入れ直すことを書いた。`--bind` を `127.0.0.1` 以外にして `--tls` の無いときのエラー（§22 `_cmd_serve`）も `--host` の無い `doctor --init-tls` を案内していたので、すぐ下の行と同じ `doctor --init-tls --host <hostname>` にした（テストは `requires --tls` だけを見ている）。文言だけでテストは無い。TL-07（期限切れの作り直しの手順。未規定）は別の項目なので触っていない。
  - **版の境目が 3 つ組（Phase 2 / 3 server §22 `require_windows_mkdir_acl`・§22 の本文、基本設計 §15、AU-02）**：`version < (3, 11, 10)` は、前が同じで短いタプルを小さいとみなすので、3.11.10rc1 の `(3, 11, 10, "candidate", 1)` が境目以上になって通っていた（3.12.4rc1 も同じ）。境目を `(3, 11, 10, "final", 0)`・`(3, 12, 4, "final", 0)` の 5 つ組にし、下限も 5 つ組にそろえた。回帰は `test_require_windows_mkdir_acl_refuses_windows_python_without_mkdir_acl` に 3.11.10rc1・3.12.4rc1 の 2 件を足した（修正前に p2s・p3s とも Red）。Phase 3 server は `tests/test_phase1_server_compat.py` を載せ直していないので、同じテストが p3s の `bootstrap.py` にも掛かる。
- 2026-12-14（レビュー指摘 1 件・未コミット）：有効。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **Windows の 3.13 の先行版（Phase 2 / 3 server §22 の `bootstrap.require_windows_mkdir_acl`・`acquire_data_dir_lock` のコメント、基本設計 §15 の Python の版、AU-02）**：版を `sys.version_info[:3]` で取っていたので、3.13.0a1〜a6 は正式版と同じ `(3, 13, 0)` になって通り、`mkdir(mode=0o700)` が mode を無視したまま、`restrict_to_current_user` で締めるまで親の ACL でデータディレクトリを作っていた。CVE-2024-4030 の記録の影響範囲は `3.13.0a1` 以上 `3.13.0b1` 未満で、修正のコミット（cpython の PR #118488・#118515）が `v3.13.0b1` に含まれ `v3.13.0a6` に含まれないことを GitHub の比較で確かめた（3.13 の changelog は NEWS の項目を beta 2 に載せているが、コードは b1 に入っている）。`version` を `(major, minor, micro, releaselevel, serial)` の 5 つ組にし、`(3, 13, 0) <= version < (3, 13, 0, "beta", 1)` も断る。releaselevel は文字列の順（alpha < beta < candidate < final）がそのまま版の順になる。3 つ組の境界（`(3, 11, 10)` など）は 5 つ組と比べても今までどおりに働く。エラーの文言は先行版なら `3.13.0 (alpha 6)` のようにリリースレベルを添え、案内を「3.13.0b1 or later」にした。テストに渡す版はすべて 5 つ組にした（3 つ組の `(3, 13, 0)` は `(3, 13, 0, "beta", 1)` より小さいので断られる）。回帰テストは `test_require_windows_mkdir_acl_refuses_windows_python_without_mkdir_acl` の 3.13.0a1・a6 の 2 件で、修正前に Phase 2・Phase 3 とも Red（この 2 件だけ失敗）。通す側には 3.13.0b1・3.14.0a1 の 2 件を足した（3.13.0 正式版は前からあった 3 つ組を 5 つ組に書き換えただけ。件数は断る側 2 件・通す側 2 件の計 4 件増）。
  - 範囲外（未対応）：3.13.0b1 は英語以外の Windows で ACL の作成に失敗する不具合（cpython の issue #118773、修正は PR #118800・3.13 へは #118858 で 3.13.0b2 から）があるが、`mkdir(mode=0o700)` が `OSError: [WinError 1332] No mapping between account names and security IDs was done` で失敗して起動が止まる側なので（issue の再現ログで確認）、緩い権限のまま作ることにはならない。
- 2026-12-13（2 回目。レビュー指摘 4 件・未コミット）：2 件が有効、2 件はスキップ。変更は `docs/design-local-phase2-server.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **相対の年の時期の後ろの曜日（Phase 2 server §19 `_REL_YEAR_JA`・`validate` の docstring）**：`_REL_YEAR_JA` の月・年度の時期（末・旬・半期・季節など）の後ろに曜日が無く、「来年11月末金曜」が「来年11月末」と「金曜」に分かれていた。そのため、quote の「来年11月末に確認し、金曜に提出」の別の句の曜日を寄せ集めて裏付けていた（`_MONTH_PERIOD_JA` の「11月末金曜」で防いでいるのと同じ問題）。時期の後ろに `_DATE_WEEKDAY_JA` を付けた。時期の無い「来年11月金曜」には付けない（`_MONTH_PERIOD_JA` も時期の無い「11月金曜」には付けない）。回帰は `test_numbered_month_period_is_one_expression` に 4 つのアサーションを足した（修正前に、別の句の曜日の組で Red）。Phase 3 server はこのファイルを載せ直していない。
  - **T-rerun の解決済みの記録（本ファイルの次の作業 T-lease-merge）**：✅ 解決済みの行が「今 staged に置くのは `completed` のときと merge の実行中だけ」という解決前の状態のまま残っていた。今の条件（merge を通った行があれば `pending` に戻した Chunk でも staged に置く）を先に書き、残りの論点は解決前（2026-11-18）のものとして履歴だと明記した。
  - **スキップ：1 文字の URL の scheme（Phase 2 / 3 server §5 `_NETWORK_DATA_DIR`）**：2026-12-01（4 回目）と同じ理由。1 文字にすると Windows のドライブ文字の `C://minutes` を URL とみなして拒否する（`test_settings_from_env_accepts_local_data_dir` が受け付けることを確かめている）。登録された 1 文字の scheme は無く、POSIX では `x://…` はただの相対パスで外へ接続しない。
  - **スキップ：確かめ直しの枠が無いときの回数（Phase 2 / 3 server `_recheck_stored_pcm`）**：2026-12-12（2 回目）と同じく、利用者の判断が要る。2026-12-01 に「回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返す」として回数を使うと決め、docstring と表に書いてある。枠が無いことは `JobTimeoutError` の文言（`all recheck workers are busy`）に残り、`backoff_ms` の上限（10 分）付きで再試行される。変えるなら `counts_attempt=False` の専用のエラーにして 5 分ごとに回数を使わずに再試行し、Phase 2 / 3 の docstring と表（§15・§21）を直す。
- 2026-12-13（レビュー指摘 6 件・未コミット）：6 件とも有効（再試行の表の「写しにも同じ変更」だけは、写しが無いのでスキップ）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **回数が尽きた後のエコー（Phase 2 client §10 `NotesStore.applyDraft`・W13）**：印の書き込みが 3 回続けて失敗して止まった後、`doSave` が `offline` を知らせた `onChange` の中でエディタが今の内容を返す（エコー）と、エコーは回数を数え直さないのに `dirty` にして保存を予約し、入口で止める → `offline` を知らせる → エコー → … が debounce ごとに止まらなかった。尽きた後のエコーは何もしない（状態も下書きも変えず、知らせず、予約もしない。戻り値は `false`）。`offline` のまま知らせる案は、その通知の中のエコーがまた呼ばれて同期的な再帰（`Maximum call stack size exceeded`）になったので採らなかった。内容の違う編集・`resume()` は今までどおり数え直してまた試す。回帰テスト「印の書き込みが失敗し続けて offline で止まった通知の中で…」は修正前に Red（50 回で打ち切っても予約が残る）。
  - **待っていた前の書き込みの失敗（同 `doSave`・`markWriteGeneration`）**：印の書き込みを待つ間に入った内容の違う編集（または `resume()`）が回数を 0 に戻した後、その前に始めた書き込みの失敗を数えてしまい、後の編集が試せる回数が 3 回から 2 回に減っていた。数え直すたびに世代を進め、`doSave` は書き込みを始めたときの世代を控えて、同じ世代の失敗だけを数える。`onError` の中の編集とエコーは世代を進めないので、回数で止まるのは変わらない。回帰テスト「印の書き込みを待つ間に入った内容の違う編集は…」は修正前に Red（保存の試行が 4 回でなく 3 回）。
  - **Windows のデータディレクトリの作成（Phase 2 / 3 server §22 の `bootstrap.require_windows_mkdir_acl`・`__main__.main`・`acquire_data_dir_lock` のコメント、Phase 3 の `_cmd_doctor`・`_cmd_user` のコメント、基本設計 §15 の Python の版、AU-02）**：Windows の `mkdir(mode=0o700)` が新しいディレクトリを作成の瞬間から現在のユーザーと管理者だけに開く ACL にするのは Python 3.11.10・3.12.4 から（CVE-2024-4030）。`>=3.11` ではそれより前の版も動き、`restrict_to_current_user` で締めるまで親の ACL のままだった。`require_windows_mkdir_acl` を足し、Windows で 3.11.10 より前・3.12.0〜3.12.3 なら、CLI の `main` がどのコマンドでもデータディレクトリに触れる前に終了コード 2 で断る（`UnsafeWindowsPythonError`）。指摘が示した `requires-python` の引き上げは採らなかった。修正を版を変えずに取り込む Linux のディストリビューションの Python（Debian 12 の 3.11.2・Ubuntu 24.04 の 3.12.3）が `pipx install` できなくなる、Windows 以外には要らない破壊的な変更だった。なお指摘の「3.11.10 以上」だけでは 3.12.0〜3.12.3 が残る。回帰テストは Phase 2 の 10 件（版の判定 9 件と CLI 1 件）と Phase 3 の 3 件（`doctor --init-tls`・`user add`・`user list`）で、修正前に Red（関数が無い）。
  - **TLS の前の鍵が残る範囲（Phase 3 server §19 `generate_self_signed` のコメント・§22 の表、TL-03）**：「失敗しても前の鍵が残る」と書いていたが、残るのは鍵を置き換えるより前の失敗だけ。置き換えた後に証明書の書き込みが失敗すると、新しい鍵と前の（または書きかけの）証明書が組にならずに残り、`serve --tls` は読み込めない。記述をその範囲に狭め、`doctor --init-tls` をやり直せば両方を作り直すと書いた。実装は変えていない（2 つのファイルをまとめて原子的に置き換えることはできないので、どう直しても保証はできない）。
  - **RP-06 の raw 文字列（確認項目書 RP-06 の走査の perl）**：長さの数え方 `$n += length($body) - (エスケープの数)` が、raw 文字列（`r"…"` など）の `\` と続く文字も 1 文字にまとめていた。そのため `r"\a\b…"` のような値を半分の長さに数えて取りこぼしていた。値の始まりの接頭辞に `r` があれば（`r`・`rb`・`br`・`rf`・`fr`。大文字も）まとめない。grep（(1)）は変えていない。ERE では対を 2 文字に数えつつ `\"` で閉じないようにする書き方が無く、対を分けると閉じる引用符を越えて読む誤検知が増える。perl が同じ行の値も数えるので、走査の結果は perl が決める。実測は RP-06 の行に書いた。
  - **再試行の表（Phase 2 server §15 の「lease 切れ後の transcribe の再実行」）**：「`completed` でなければ消してから入れる」と書いていた。実際の `handle_transcribe` は、merge を通った行がある Chunk（STT の再実行で `pending` に戻ったもの）と、実行中の merge があるときも `staged_segments` に置く。表をこれに合わせた（初めての完了でも完了済みの merge を消すことも書いた）。指摘の「写しにも同じ変更」はスキップした。同じ表は他の設計書に無く（Phase 3 server は §15 の表を載せ直していない）、基本設計 §9 の結果の書き込みの行と本書 §14 の本文は、もともと正しい条件で書いてある。
  - `importHeldDraft` への影響：回数が尽きた状態で今と同じ内容と要約の版の退避分を取り込むと、書かずに `"kept"` を返して項目を残す（失うものは無い）。W13 とコメントに書いた。
  - 残課題：Windows の `mkdir(mode=0o700)` の ACL と `require_windows_mkdir_acl` の断り方は実機で確かめていない（次の作業の T-win-acl）。
- 2026-12-12（4 回目。レビュー指摘 5 件・未コミット）：5 件とも有効。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **空の入れ替えの条件（Phase 2 基本設計 §8 の `segment_replacements` のコメント）**：「VAD が無音にした Chunk は行の無い印（空の入れ替え）」と条件なしに書いていた（文も途中で切れていた）が、`on_vad_completed` が置くのは merge を通った行（`repo.has_merged_segments`）があるときだけ。条件と、無ければ置かないことを書き、やり直しの結果を置く条件にも §12.7 の「会議に実行中の merge がある」を足した（挙動は変えない）。
  - **Overlap に使う前の Chunk の枠が無いとき（Phase 2 基本設計 §9.4・§10.3、Phase 2 server §15・§16.4・§20、Phase 3 server §21 とその表）**：3 回目で足した `ReadSlotBusyError`（5 分ごとに回数を使わずに再試行）は `JobTimeoutError` の子なので、`handle_transcribe`（Phase 3 は `_run_stt`）の前の Chunk の読み取りでは捕まえて Overlap なしで続ける（再試行しない）。§9.4 の `TIMEOUT` の行・§10.3 の `prefix_ms` が 0 になる条件・server の表と docstring（`ReadSlotBusyError`・`_read_off_loop`・枠の定数のコメント）・`except` のコメントにこの例外を書いた。守りのテスト `test_transcribe_runs_without_overlap_when_no_read_slot_for_previous_chunk`（前の Chunk の読み取りだけ枠が無い。挙動は変えていないので修正前でも通る。Phase 3 の handlers でも通る）を足した。
  - **TLS の鍵の書き込み（Phase 3 server §19 `generate_self_signed`）**：既にある鍵を `O_TRUNC` でその場で切り詰めて書き直していたので、書き込みの途中で失敗する（ディスクの空きが無いなど）と前の鍵も失い、権限が緩かった間に開かれた記述子・別のハードリンクからは新しい鍵が読めた。同じディレクトリの新しい一時ファイル（`tempfile.mkstemp`。`O_CREAT | O_EXCL`・0600）に書いて fsync してから `os.replace` で置き換え、失敗したら一時ファイルを消して投げ直す。回帰テスト `test_generate_self_signed_keeps_old_key_when_writing_new_key_fails`（書き込みを ENOSPC で失敗させる。修正前は鍵が `b''` になり Red を確認）。既存の `test_generate_self_signed_creates_key_owner_only_from_creation` は鍵のディレクトリの中の `os.open` を見て `O_EXCL` も確かめるように直した。§22 の CLI の表・§23 の表・確認項目書 TL-03 も直した。
  - **残り（範囲外）**：`rotate_token`（Phase 2 / 3 server。Phase 1 のサーバーにも同じ形がある）もトークンのファイルを `O_TRUNC` でその場で書き直す。指摘の対象外なので変えていない。
  - **RP-02 の終了コード（security-checklist）**：`$(git rev-list --all --reflog)` が失敗すると空になり、版を渡さない `git grep` は作業ツリーだけを調べて 0 件で終わる（壊れた ref を置いたスクラッチのリポジトリで、rev-list が 128・git grep が 1・件数 0 を確かめた）。git grep のエラー（無い版を渡して 128 を確かめた）と、引数が長すぎるときの起動の失敗（macOS の sh で 126 を確かめた）も件数は 0。rev-list の終了コードが 0 で版が空でないこと、git grep の終了コードが 0 か 1 のときだけ数え、それ以外は判定保留にする（表のセルなので `|` を使わない書き方）。手順を sh で書いて、健全なリポジトリで 1 件、壊れた ref・コミットの無いリポジトリで判定保留を確かめた。(1) の `git log` も、終了コードが 0 のときだけ空を合格にする。
  - **RP-02 (1) の名前の伏せ方（security-checklist・本ファイルの 3 回目の記録）**：(2) の式は `<commit>:` の後の 16 進だけを伏せる（行頭の版を残す）ので、行頭から始まる `--name-only` の最上位の名前（`<64 桁の 16 進>.txt`）を伏せられなかった。(1) には行頭も伏せる式（`-e 's/^[0-9A-Fa-f]{64,}/<hex>/'` を足した 2 つの式）を分けた。BSD sed で、最上位の名前・`dir/<hex>`・`<hex>-<hex>`・`token-<hex>`・`.env.<hex>` が伏せられ、普通の名前は変わらないことを確かめた。3 回目の記録には訂正を足した（記録そのものは書き換えていない）。

- 2026-12-12（3 回目。レビュー指摘 5 件・未コミット）：5 件とも有効。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **エディタのエコーと印の書き込みの失敗の回数（Phase 2 client §10 `applyDraft`）**：`doSave` の `set({ sync: "saving" })` を知らせた `onChange` の中でエディタが今の内容を作り直して返すと、その `setDraft` は `onError` の外なので `markWriteFailures` を 0 に戻し、印の書き込みが失敗し続ける間、予約し直しが止まらなかった（3 回で止める入口の判定に届かない）。今の内容と要約の版をそのまま返した呼び出し（`sameContent`。`holdsImported` と同じ比べ方）では数え直さない。内容の違う編集と `resume()` は今までどおり数え直す。回帰テスト「保存が saving になった通知の中でエディタが今の内容を返しても…」（修正前はタイマーが尽きずに Red を確認）。W13 の表と `MARK_WRITE_ATTEMPTS`・`markWriteFailures`・`doSave` のコメントも直した。
  - **残り（範囲外・利用者の判断待ち）**：保存のたびに `saving` の通知でエコーするエディタは、IndexedDB もサーバーも正常なときにも PUT を繰り返す（展開した Phase 2 client でスクラッチのテストを回し、20 回の発火で PUT 20 回・`dirty` のままを確かめた。設計書には足していない）。`doSave` の `unchangedSince` は参照で比べるので、エコーの作り直したオブジェクトを未送信の編集とみなす。直し方は 2 つ：(a) `unchangedSince` を `sameContent` で比べる（1 行。保存中に元と同じ内容に戻した編集も送ったものとみなすが、サーバーにはその内容がある）、(b)「エディタへ内容を入れ直すのは内容が変わったとき（読み込み・取り込み・差分 UI の採用）だけで、`sync` だけが変わった通知では入れ直さない」を W8 の配線に書く。今回の回帰テストは印の書き込みが失敗し続ける間だけを見ている。
  - **読み取りの枠が無いときの回数（Phase 2 server §11 `retry.py`・§20 `_read_off_loop`、Phase 3 server §21 の同じ箇所）**：止まった読み取りが枠（`CHUNK_READ_MAX_WORKERS`）を占める間、読み取りを始めなかったジョブも `JobTimeoutError` で回数を使い、無事なファイルの VAD・STT が回数切れの `failed` になっていた（5 回目で failed）。`ReadSlotBusyError`（`JobTimeoutError` の子。記録は `TIMEOUT`、`counts_attempt = False`）にし、回数を使わずに 5 分ごとに再試行する。`JobTimeoutError` の子なので、STT の前の Chunk の読み取りは今までどおり Overlap なしで続ける。Phase 3 は Live STT・圧縮の枠でも同じ。確かめ直し（`_recheck_stored_pcm`）の枠が無いときは回数を使うまま（そのジョブのファイルは最初の読み取りで読めなかった。2026-12-12（2 回目）にスキップした指摘と同じ箇所で、方針は利用者の判断待ちのまま）。回帰テスト `test_busy_read_slots_retry_without_using_attempts`（修正前は p2s・p3s とも `('failed', 5, 'TIMEOUT')` で Red を確認）。Phase 2 server §15 の表（無期限 retry の行を足し、止まった音声の読み取りの行を直した）・§20 の定数のコメント、Phase 3 の枠のコメントと表（テスト名を追加）、基本設計 §9.4 の `TIMEOUT` の行を直した。
  - **RP-06 の長い型の注釈（security-checklist）**：perl の代入の式は型の注釈を 1 文字ずつ繰り返すグループで読み、Perl の繰り返しの上限（perl 5.34 で 65535 回。5 万文字は当たり、6 万 5536 文字から外れることを確かめた）を超える注釈（`api_token: list[` の後の空白 10 万個など）の後の代入を警告なしに外していた。続きを `++` でまとめて読む（引用符で囲んだ名前は 1 つずつ。14 万個並べた注釈は今も外れる）。変更前と比べて差は長い注釈の 8 例だけで、既存の 44 例・注釈の 14 例・展開した設計書のコード 229 ファイル・`site-packages`（68MB）で同じ結果、病的な入力 17 種で同じ時間を確かめた。表の「32766 回」は、この環境で測った値（perl 5.34.1 のグループの繰り返しで 65535 回）と「版で違う」に直した（perl5300delta が書く `{m,n}` の上限 65534 は、グループの `*` の実測と一致しないので載せていない）。
  - **RP-02 のパスの出力（security-checklist）**：`git grep -l` の `<commit>:<path>` と (1) の `--name-only` の名前は、値を名前にしたファイルでトークンを端末に出す。出力は `umask 077` の一時ファイルにだけ書いて端末には件数だけを出し、見るときはパスの中の 64 桁以上の 16 進を伏せる（`sed -E 's/([^0-9A-Fa-f])[0-9A-Fa-f]{64,}/\1<hex>/g'`。行頭の版は SHA-256 の 64 桁でも残ることを BSD sed で確かめた）。RP-06 の「RP-02 と同じ」は、ファイル名を伏せずに出すことと、その理由（対象が作業ツリーのコード）に直した。（訂正：この sed は行頭の 16 進を残すので、(1) の `--name-only` の名前（行頭から始まる）では最上位のファイルの名前を伏せられなかった。2026-12-12（4 回目）に (1) 用の式を分けた）
  - **Overlap の時刻の補正（Phase 2 基本設計 §10.3・server §16.4 の説明）**：本文と図は 3 秒（3000）で捨て・ずらすと書いていたが、実装（`build_input`・`to_absolute`）は実際に付けた長さ `prefix_ms`（前 Chunk が短ければその長さ、無い・読めない・打ち切ったときは 0）を使う。本文・図（`end ≤ P`）・server の説明を `prefix_ms` に直し、0 のときは冒頭のセグメントを捨てずずらさないことを書いた。実装は変えていないので、守りのテスト `test_to_absolute_uses_actual_prefix_and_keeps_opening_segments_without_overlap`（500 ms と 0 の 2 通り）を足した（修正前でも通る）。

- 2026-12-12（2 回目。レビュー指摘 5 件・未コミット）：3 件を対応、2 件（Phase 2 / 3 server の同じ指摘）をスキップ。変更は `docs/design-local-phase2-client.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **読み直しで結果が分かったときの印（Phase 2 client §10 `load()`・`readDraftForLoad`）**：退避先の読み込みが 1 回失敗し、その `onError` の中で空にした編集の下書きは `readUnsettled` で印付きに書かれるが、読み直しで印の無い項目だけを読むと `readUnsettled` を下ろすだけで `creatingNotes` を立てなかった。このインスタンスは `importHeldDraft` を確かめずに通し、読み込み直したインスタンスは同じ下書きから印を戻して断る（読み込み直すかで結果が変わる）。`readUnsettled` だけを理由に印を付けて書いたかを `markedWhileUnsettled` に控え（`creatingMark`）、結果が分かったとき（`settleRead`。退避先・下書きのキーの読み直しの成功と読み込みの終わり）に立っていれば `creatingNotes` を立てる。回帰テスト「退避先の読み込みの失敗を知らせる onError の中で空にした後、読み直しで印の無い項目だけを読んでも…」（Red を確認）。W13 の表と `hasUnsentEdits`・`Draft.creatingNotes` のコメントも直した。
  - **RP-06 の find の引数（security-checklist）**：perl の式に `{}`（文字クラスの `[^{}]` など）が 4 か所あり、GNU find は `-exec … {} +` で `{}` を含む引数が 2 つ以上あると「Only one instance of {} is supported」で走査を始めずに失敗する（きれいな対象でも判定保留）。式を環境変数 `RP06_PERL` で渡し、引数の perl は `eval` するだけにした（式が exit で終わらなければ die で 0 以外）。GNU find はこの環境に無い（docker も止まっている）ので、GNU の引数の検査をまねたラッパーで変更前の失敗と変更後の成功を確かめた。
  - **RP-06 の値の f 文字列（security-checklist）**：値の読み取りが f 文字列の置換フィールドをたどらず、Python 3.12 の外側と同じ引用符を使い直したフィールド（`f"{d["k"]}…"`）で値が途中で切れて外れていた。perl は再帰の式でフィールド（入れ子の f 文字列・使い直した引用符・# コメント・書式指定）をたどってから数え、grep は 1 段の入れ子まで読む（フィールドを 1 文字に数える）。最初の案（フィールドの中の文字列を f 文字列で読めなければ普通の文字列で読み直す）は、閉じていない `f"{` が 1000 個の 1 行で 60 秒を超えた（入れ子の段ごとに試し方が倍になる）。接頭辞で一度だけ決めて読み直さず、入れ子を 4 段までにした（それより深い値は変更前と同じ読み方）。病的な入力も大きさに比例して終わる（1.6MB で 4.3 秒。変更前と比べた組で最大 9 倍ほど遅い）。当たる例 9 個・当たらない例 6 個・既存の当たる例 8 個と、展開した設計書のコード 164 ファイルで変更前と同じ結果を確かめ、表の本文と確認の記録を直した。
  - **スキップ：確かめ直しの枠が無いときの回数（Phase 2 server `_recheck_stored_pcm`・Phase 3 server の同じ箇所）**：指摘は回数（`max_attempts`）を使わずに再試行し続けることを求めるが、2026-12-01 に「回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返す」として回数を使うと決め、docstring と表に書いてある。枠が無いことは `JobTimeoutError` の文言（`all recheck workers are busy`）で記録され、`backoff_ms` の上限（10 分）付きで再試行される。方針を変えるかは利用者の判断（変えるなら `counts_attempt=False` の専用のエラーで 5 分ごとに回数を使わずに再試行し、Phase 2 / 3 の両方の docstring と表を直す）。

- 2026-12-12（レビュー指摘 6 件・未コミット）：6 件とも有効。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **印の書き込みの失敗の予約し直し（Phase 2 client §10 `doSave`）**：最初のノートを作る PUT の前の印の書き込みが失敗し続け、その失敗を知らせる `onError` が毎回 `setDraft` すると、その編集が dirty の判定と自分の `schedule()` の両方から保存を予約し、印の書き込み → 失敗 → `onError` → 編集 → 保存 … が debounce ごとに止まらなかった。dirty の判定だけで数えても、後ろに並んだ編集の書き込みの失敗の `onError`（`"retry"`）の編集が `offline` の後に dirty へ戻して予約し直すので止まらない（その版でテストが Red のままなのを確かめた）。続けた失敗を `markWriteFailures` で数え、`MARK_WRITE_ATTEMPTS`（3）回に達したら `doSave` の入口で印を書きにいかずに `offline` で止める。印を書けた・印の要らない保存に進んだら 0 に戻し、書き込みの失敗を知らせる `onError` の外の編集（`applyDraft`）と `resume()` でも 0 に戻す（後の利用者の編集・復帰でまた試す）。公開インターフェースは無変更。回帰 1 件は修正前に Red（予約が尽きない）を確認し、`onError` の外の編集で数え直す 1 行を外すと後半が Red になることも確かめた。守りのテスト 1 件（止まった後も `resume()` で送る。数え直しを外すと Red）。本文（W13）も直した。
  - **読み込み中に始めた書き込みの `showHeld`（Phase 2 client §10）**：`showHeld` は呼ばれた時点の `loading` で `creatingNotes` を戻すかを決めていたので、サーバーを読む間に始めた編集の書き込みが `getNotes` の応答より後に終わり、別タブの印付きの下書きを移して一覧に足したときは戻さず、空にした編集を `importHeldDraft` が確かめずに置き換えた（`"removed"`）。`writeDraft` が呼んだ時点の `loading` を `issuedWhileLoading` に持ち、`showHeld` は `loading` か `issuedWhileLoading` なら印から戻す（一覧に足すか貯めるかは今の `loading` で決める）。読み込みの後に始めた書き込みが移した分からは今までどおり戻さない。回帰 1 件は修正前に Red を確認。守りのテスト 1 件（読み込みの後の書き込みでは戻さない。修正前も Green）。本文（`hasUnsentEdits()`・`load()` のコメント・W13）も直した。Phase 3 client は `NotesStore` を載せ直していない。
  - **参照の節番号（Phase 2 基本設計の失敗の表）**：`TIMEOUT`・`INVALID_AUDIO` の行の `_read_off_loop`・`_recover_unreadable_chunk` は詳細設計 server §20（`jobs/handlers.py`）にあるので §12 から §20 に直した（§12 は `jobs/pipeline.py`。同じ文書の `§12 on_vad_completed` は正しいので変えていない）。
  - **serve より先の CLI のデータディレクトリと鍵（Phase 3 server §19・§22）**：`doctor --init-tls` は `generate_self_signed` の `mkdir` が、`user add`（`user list`・`user remove` も）は `Database` の `mkdir` が、無いデータディレクトリを umask どおりに作り、既にある緩いディレクトリも締めずに鍵を作る・DB を開いていた。鍵は `write_bytes` の後で `chmod` していた。どちらの入口も先に `mkdir(mode=0o700)` と `restrict_to_current_user` を呼び、鍵は `os.open(..., 0o600)` と `fchmod` で作ってから `os.fdopen` で書く（`rotate_token` と同じ形）。回帰 5 件（鍵の `os.open` の mode・2 つの入口の作成時の mode・既存の 0o755 を鍵を作る・DB を開く時点で締めていること）は修正前に Red を確認。§22 の CLI の表・§23 の対応表・冒頭の検証状態（最上位のテスト関数 347 個（本書で足す 6 ファイルに 130 個）・pytest 462 件・2026-12-12）と、確認項目書の AU-02（対象に P3 を足した）・TL-03 も直した。
  - **RP-06 の走査（`docs/security-checklist.md`）**：括弧の深さの読み進めで f 文字列も 1 つの文字列としてまとめていたので、Python 3.12 の置換フィールドの中で同じ引用符を使い直した `f"{labels[")"]}"` の `)` を括弧と数え、囲む辞書を閉じたとみなして、その後の行をまたぐ隣り合う文字列を足さなかった。接頭辞（`f`・`rf`・`fr`。語の途中の `f` は除く）の付いた引用符からは、置換フィールドの中の括弧・文字列（入れ子の f 文字列も）・コメント・書式指定（`:` の後。`#` は文字）をスタック（`@fs`）でたどり、フィールドの中の括弧は外側の深さに数えない。どの文字も 1 回だけ読む（正規表現の再帰で読み直す形は、閉じていない f 文字列が続くと 2 乗で伸びるので使わない）。44 例のコーパスで変更前と比べ、差は f 文字列の 6 例だけ（新たに当たる 4 例と、最上位の `(`・`[` の使い直しで変更前が誤って当たっていた 2 例）。`site-packages`（65MB）と展開した server・client のコードでも結果と時間は変わらず、閉じていない f 文字列などの病的な入力 12 種も 8 万件で大きさに比例して 1 秒未満。
  - **本ファイル**：2026-12-10 の分を「コミット済み（0f30193・377511e・b5f2c87・c060d3c）」に直した。
  - **残り（範囲外）**：Phase 2 client・Phase 3 client 設計書の冒頭の検証状態も古い（2026-11-13 の「Vitest 31 ファイル 557 件」「35 ファイル 592 件」のまま。今回の実測は 32 ファイル 675 件・36 ファイル 710 件）。2026-12-10 に記録した Phase 2 server 設計書の冒頭の件数と同じく、今回の指摘の範囲外なので直していない。
- 2026-12-10（レビュー指摘 5 件・コミット済み（0f30193・377511e・b5f2c87・c060d3c））：5 件とも有効。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **読み込み中に編集が入った `load()`（Phase 2 client §10）**：下書きのキーが空と読めたとき、`load()` は自分のタブの退避先の項目の印からしか `creatingNotes` を戻さない。ページを読み込み直すと `tabId` が変わるので、前のページの印付きの下書き（退避先の前の `tabId` の項目）は別タブの項目として扱われ、読み込み中に入った編集を空にすると `importHeldDraft` が確かめずに置き換えていた（下書きを読んだときは、どの項目の印からも戻すので断る）。読み込み中に編集が入っていれば（`changedWhileLoading()`）、下書きを開いたときと同じくどの項目の印からも戻す。サーバーを読む間に入った編集は退避先の判定の後なので、`changedWhileLoading()` の分岐でも戻す。編集が無ければ今までどおり戻さない（最初の取り込みは確かめない）。回帰 2 件（退避先を読む間・サーバーを読む間）は修正前に Red（`"removed"`）を確認し、分岐の戻しを外すと後者が Red に戻ることも確かめた。守りのテスト 1 件（編集が無ければ確かめない）を足した。本文（`Draft.creatingNotes`・`hasUnsentEdits()` のコメント・§15.1 W13）も直した。Phase 3 client は `NotesStore` を載せていないので変更なし。
  - **検証状態（Phase 3 server 冒頭）**：`verify-design-docs.sh server` を通し（p2s 294・p3s 457）、展開した p3s を `ast` で数えて、18 ファイル・パラメータ展開前の最上位のテスト関数 344 個（Phase 2 から引き継ぐ 12 ファイルに 217 個・本書で足す 6 ファイルに 127 個。pytest は 457 件）と 2026-12-10 に直した。38 ファイル・全文差し替え 15・テストの差し替え 2 は実測でも同じ。§23.1 と §23 の対応表の「Phase 2 の 131 件」も件数を書かない形にした。
  - **RP-06 の走査（`docs/security-checklist.md`）**：Python の隣り合う文字列は、値の前に `(` が無いと同じ行のものしか足さず、辞書の `{…}`・関数呼び出しの引数の中で行をまたぐもの（`"api_token": "…"` の次の行に `"…"`）を拾わなかった。`.py`・`.pyi` のファイルでは、名前の位置の括弧の深さ（文字列と `#` コメントの中を除く）をファイルの写しで前から積み上げて数え（名前ごとに数え直さない）、括弧の中なら行をまたいで足す。最上位の文の次の行の文字列（docstring）は今までどおり足さない。他の拡張子は変えない（JavaScript の `{…}` は関数の本体でもあり、次の行の文字列は別の文）。31 例で変更前と比べ、差は括弧の中の 10 例だけ。検証用の `site-packages`（68MB）と展開した server・client のコードでも結果は変わらず、0.8〜2MB の合成ファイルで時間は大きさに比例した（1 秒未満）。
  - **本ファイル**：2026-12-09 の分（e13705f・bdb9009・48bb27c・1082c64）と、セッションログの AU-02（2026-12-06（2 回目）。2553138・a822e5a・2221d62・4057862・0dbb8ec・2aa9a84）を「コミット済み」に直した。それより古い記録の「未コミット」「コミットは利用者の指示待ち」は書き換えず、冒頭に「記録の状態」を書いて、書いた時点の状態（履歴）だと明記した（開始時点の作業ツリーは clean）。
  - **残り（範囲外）**：Phase 2 server 設計書の冒頭の検証状態も古い（「pytest 13 ファイル 131 件」・2026-11-13 のまま。展開した p2s の pytest は 294 件、`test_*.py` 12 ファイル・最上位のテスト関数 217 個）。今回の指摘は Phase 3 server だけなので直していない。

- 2026-12-09（レビュー指摘 9 件・コミット済み（e13705f・bdb9009・48bb27c・1082c64））：9 件とも有効。RP-06 の隣り合う文字列は perl だけで対応し、grep は変えていない（理由は下）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **revision 0 の下書きのまま差分 UI になる `load()`（Phase 2 client §10）**：印付きの revision 0 の空の下書きを読み、サーバーがノートのある revision（作成の PUT が届いていた）を返すと、`load()` は `creatingNotes` を下ろして差分 UI（json null・revision 0）にしていた。`hasUnsentEdits()` は revision 0 の空の内容を `creatingNotes` でしか未送信と見分けないので、`importHeldDraft` が空にした編集（サーバーのノートを消す未送信の編集）を確かめずに置き換えた。差分 UI の間の編集の下書きにも印が付かず、サーバーに届かない読み込み直しも印を戻せない。読んだ下書き（carry を含む）が revision 0 なら下ろさない（409 の差分 UI と同じく、後の保存の成功か、revision 0 でない下書きで読んだ `load()` まで立てたまま）。指摘のもう一案（`hasUnsentEdits()` で `serverNotes` の revision を見る）は、オフラインの読み込み直し（`serverNotes` が無い）で漏れるので採らなかった。公開インターフェースは無変更。回帰テスト 2 件（メモリ上の取り込み・差分 UI の間の編集の後のオフラインの読み込み直し。修正前は 2 件とも取り込みが置き換えて Red を確認）。Phase 3 の設計書は `NotesStore` を載せ直していない。
  - **再試行の言語比率（Phase 3 server §20.5 `routes_jobs.retry`）**：再実行で failed になった Chunk を再試行で queued に戻すと、その Chunk の前の行は数えない行になる（`repo_phase3.language_ratio`）が、比率を保存し直していなかった（failed の間に保存した、前の行を数えた比率のまま。確信度の低い再試行の STT が前の実行の主言語にフォールバックする）。retry ルートは Phase 2 の `routes_jobs.py`（Phase 3 では変更禁止だった）にあり、Phase 3 から差し込める箇所が無いので、全文再掲に移して queued に戻す分岐で同じトランザクションの中で保存し直す（§1 の表・冒頭のファイル数（38・うち 15 が差し替え）・`exclude_failed` の互換の説明も直した）。ほかに failed からやり直し待ちに戻す経路は無い（手動 STT は skipped から）。回帰テスト `test_retried_rerun_chunk_excludes_its_previous_rows_from_saved_ratio`（修正前は `{"en", "ja"}` のままで Red を確認）。
  - **Live STT の読み取りの枠（Phase 3 server §21 `_run_stt`）**：Live STT は確定のジョブと同じ `_read_slots` で読んでいた。止まった Live の読み取りが試行ごとに枠を占め、確定の VAD・STT の読み取りが枠不足の TIMEOUT で回数を使い切る。Live は `_live_read_slots`（`LIVE_READ_MAX_WORKERS = config.MAX_CONCURRENT_STT_LIMIT`。Live は Runner が 1 件ずつ読むので、止まった読み取りが無い間は枠不足にならない）で読む。2026-12-08（2 回目）の「残り（範囲外）」の Live の線引きはこれで置き換えた。回帰テスト `test_stalled_live_reads_leave_read_slots_for_final_jobs`（修正前は確定のジョブの読み取りが「all read workers are busy」で Red を確認）。Phase 2 には Live が無い。
  - **merge が除いた行の言語比率（Phase 3 server §6 `repo_phase3.language_ratio`）**：merge が除いた行（`dup_of`・`echo_of`。どの版にも載らない）も数えていたため、merge の後の比率が公開中の行の比率と違った（重なった Chunk の重複とエコーの言語を二重に数える）。`merge_reason` が NULL か `'kept'` の行だけを数える（staged の行・入れ替え待ち・やり直し待ちの条件はそのまま）。回帰テスト `test_language_ratio_counts_only_rows_the_merge_publishes`（修正前は除いた行の en を数えて Red を確認）。
  - **RP-06 の走査（`docs/security-checklist.md`）**：(1) perl の式は語の位置ごとに識別子の連なりを読み直し、語が続く連なりで時間が 2 乗で伸びた（`token` を続けた 1 行で、変更前の perl だけで 25KB に 5.2 秒、50KB に 20.7 秒、100KB に 82 秒）。連なりの先頭でだけ語を先読みし、連なりを 1 回で読む形にした（約 1MB で perl は 0.1 秒未満・大きさに比例、grep を含むスクリプト全体で 0.3 秒未満）。(2) Python の隣り合う文字列（`"01234567" "89abcdef"`）は、どれも 16 文字に届かなければ当たらなかった。perl で値を読み進めて長さを足す（括弧の中なら行をまたぐものと間のコメントも、括弧が無ければ同じ行のものと行末の `\` による継続だけ。括弧の無い代入の次の行の docstring は足さない）。grep は変えていない：ERE は引用符の種類をまたいだ長さの合計を、分け方を並べ尽くさない限り数えられない。perl はすべてのファイルを走査するので、スクリプトの判定としては拾う。既存の当たる例 53・当たらない例 13・文字列の中の行継続 5 の結果は変更前の perl と同じで、差は隣り合う文字列の 10 例だけ（値の式に `s` を付け忘れると行継続の 4 例を外すことを、比べ直しで確かめて直した）。
  - **本ファイル**：検証履歴に 2026-12-08（2 回目）の `all` の結果（666・701・294・454）を足し、その分を「コミット済み」に直した（最終更新の行・今回の変更と残課題・セッションログ）。
  - **残り（範囲外）**：括弧で包まない関数呼び出しの引数の中で行をまたぐ隣り合う文字列（`f(api_token="…"` の次の行に `"…")`）は足さない（括弧は値の前のものしか見ない）。→ 2026-12-10 に対応（`.py`・`.pyi` で名前を囲む括弧の深さを数える）。

- 2026-12-08（2 回目。レビュー指摘 6 件・コミット済み（166b889・30d71e8・0fda94a））：6 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **読み込み中の書き込みが移した印付きの下書き（Phase 2 client §10 `showHeld`）**：下書きのキーが空と読めた（`draft` が null）とき、`load()` は自分のタブの項目（`{tabId}`）の印からしか `creatingNotes` を戻さない。読んだ後に別タブが下書きのキーへ書いた印付きの下書きを、読み込み中の編集が上書きして退避先へ移すと（退避先を読む前でも、サーバーを読む間でも）、印が戻らず、空にした編集を `importHeldDraft` が確かめずに置き換えていた（キーを読むのが少し後なら `draft` から戻すので、読む順序で結果が変わる）。退避先を読む前に `relocateOwn` が `{tabId}` を `{tabId}:unread` へ移したときも同じく漏れる。読み込み中に移した分を貯める `showHeld` で、印付きなら `creatingNotes` を立てる（移したのは読み込み中の書き込みなので未送信の編集はあり、余計な確認は出ない）。公開インターフェースは無変更。回帰テスト 2 件（退避先を読む間・サーバーを読む間。`showHeld` の 1 行だけを外した版で 2 件だけ Red を確認）。Phase 3 の設計書は `NotesStore` を載せ直していない。
  - **圧縮の読み取りの枠（Phase 3 server §21 `_read_off_loop`・`handle_compress`）**：圧縮も確定のジョブ（VAD・STT・Live STT）と同じ `_read_slots` を使っていた。圧縮は 7 日を過ぎた会議の Chunk ごとに 1 件あり、古いファイルだけが止まる記憶装置では、止まった圧縮の読み取りが試行ごとに枠を占め、録ったばかりの会議の読み取りが枠不足の TIMEOUT で回数を使い切る。`_read_off_loop` に `slots` 引数（省略で `_read_slots`）を足し、圧縮は `_compress_read_slots`（`COMPRESS_READ_MAX_WORKERS = 2`）で読む。既存の `test_compress_read_runs_off_event_loop_and_times_out` が差し替える枠も圧縮の枠に直した。回帰テスト `test_stalled_compress_reads_leave_read_slots_for_final_jobs`（修正前は確定のジョブの読み取りが「all read workers are busy」で Red を確認）。Phase 2 には圧縮が無い。
  - **failed にした Chunk の言語比率（Phase 3 server §8 `on_transcribe_failed`）**：再実行でやり直しを待っていた Chunk は、failed になると前の行が数える行に戻る（`repo_phase3.language_ratio`）が、比率を保存し直していなかった（次の完了か merge まで、残す前の行を除いた比率のまま）。failed にした後で数え直して保存する（`completed` の Chunk は従来どおり変えずに戻る）。回帰テスト `test_failed_rerun_chunk_counts_its_previous_rows_in_saved_ratio`（修正前は `{"en"}` のままで Red を確認）。
  - **保存済みの話者ラベル（Phase 3 server §21 `handle_diarize`）**：話者の付いた segments が無いと、分離のラベルをそのまま付けていた。`meeting_speakers` に名前を保存したラベル（PUT /speakers はどのラベルも受け付ける）と重なると、その名前が別の話者に付く。`meeting_speakers` にラベルがあれば、話者の付いた segments が無くても `_align_labels` を通し、保存済みのラベルを避けて振り直す（初めての分離で `meeting_speakers` が空なら従来どおり）。回帰テスト `test_diarize_without_labelled_segments_does_not_reuse_saved_labels`（修正前は mic が S1 のままで Red を確認）。
  - **フォールバックの主言語（Phase 3 server §21 `_run_stt`）**：主言語を音声の読み取りの前に読んだ `meeting` から決めていた。読み取り（打ち切りまで 30 秒）・確かめ直し・判定を待つ間に完了した別の Chunk の比率を見ない。判定の後に比率を読み直して主言語を決める（会議が無い・空なら主言語なしで ja）。回帰テスト `test_low_confidence_fallback_rereads_ratio_after_audio_read`（STT の読み取りの間に比率を en にし、修正前は ja で Red を確認）。
  - **本ファイル**：2026-12-08（1 回目）の分（5477155・4130962・8adf9f4）を「コミット済み」に直した（最終更新の行・今回の変更と残課題・セッションログ）。
  - **残り（範囲外）**：読み込みが終わった後に別タブが書いた印付きの下書きを、このタブの編集が退避先へ移しても `creatingNotes` は戻さない（読み込み時の下書きのキー・退避先だけを根拠にする従来の線引き）。Live STT の読み取りは確定のジョブと同じ枠のまま（録ったばかりの Chunk を読むので、止まり方は確定のジョブと同じ）。

- 2026-12-08（レビュー指摘 3 件・コミット済み（5477155・4130962・8adf9f4））：3 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **読み込みの失敗を知らせる onError の中の編集（Phase 2 client §10 `load()`）**：下書きのキー・退避先を読み直しても読めなければ `creatingNotes` を立てるが、立てるのは失敗を `onError` に渡した後だった。`onError` の中の編集（`setDraft(null)` など）と読み直しを待つ間の編集の下書きは印なしで書かれ、読み込み直した・作り直したインスタンスは印を戻せない（空にした編集を確かめずに置き換える）。失敗を `onError` に渡す前に `readUnsettled` を立て、`creatingMark()`・`hasUnsentEdits()` は `creatingNotes` と同じく扱う。読み直しで読めたら下ろす（読めた値で印を決める。「読み直しで空と読めたら印を戻さない」既存テストは無変更で通過）。読み直しで、このインスタンスが仮の印を付けて書いた下書きを読むと、その印も戻す（断る側。フィールドの JSDoc に記載）。公開インターフェースは無変更（`hasUnsentEdits()` は読み込みの結果が分かるまでの間、空の revision 0 でも true を返す）。回帰テスト 2 件（下書きのキー・退避先。どちらも Red を確認：印が無い）。Phase 3 の client / server 設計書は `NotesStore` を載せ直していないので変更なし。
  - **再実行中の言語比率（Phase 3 server §2.3・`repo_phase3.language_ratio`）**：`transcript_segments` だけで数えていたので、再実行（`request_rerun_stt`。比率を空に戻し、公開中の行は残す）の最初の Chunk の完了が前の実行の比率に戻し（やり直しの結果は `staged_segments`）、以後の確信度の低い Chunk が前の実行の主言語にフォールバックしていた。次の merge が公開する行で数える：入れ替え待ちの Chunk は staged の行、やり直しを待つ Chunk（`BLOCKING_STT`）の merge 済みの行は数えない（やり直しの STT に失敗した Chunk は、除外すると前の行のまま merge するので数える）。公開中の行は消さない。merge の後は従来と同じ。回帰テスト `test_rerun_language_ratio_counts_staged_results`（修正前は途中の比率が `{"ja": 1.0}` で Red を確認）。Phase 2 server に言語比率は無い。
  - **本ファイル**：2026-12-07（2 回目）の分（b70b811・e6d6a77・d4a9ef5・f0c4a9f）を「コミット済み」に直した（最終更新の行・今回の変更と残課題・セッションログ）。

- 2026-12-07（2 回目。T-lease-merge の残り・コミット済み（b70b811・e6d6a77・d4a9ef5・f0c4a9f））：「次の作業」T-lease-merge の判断待ち 4 件のうち 3 件を利用者が判断した（Runner の配信は Sweeper と同じ形・日本語の時間帯は表現に含める・rebuild の止まった会議は既知の制限のまま。GPU の重ねは実測待ちで残す）。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。同日 1 回目（レビュー指摘 5 件）の分は、この作業の途中で利用者がコミットした（2f7c483・4373344・fadd1d7）。今回の変更はその後の差分だけ。
  - **Runner の配信（Phase 2 server §13・Phase 3 server §9）**：`_execute` は `mark_processing` のコミット後、ハンドラとハートビートの前に `_publish_job` で別の接続から読み直していた。その読み取りが失敗するとハンドラが走らず、lease 切れまで止まって試行を 1 回失う（最後の試行なら `failed`）。完了・失敗の後の読み直しの失敗では、イベントが二度と流れない。流す `job` / `meeting_status` を書き込みトランザクションの中で読んで確定し（`_job_events`。完了・失敗は後続のジョブを作った後に読む）、コミット後に `_publish` で流す（§14 の Sweeper と同じ）。要約のコミット後に完了の記録が失敗する経路だけは、ロールバックしたので読み直す `_publish_job` を残した（失敗は記録して元の例外を送出）。§14 の「Runner の `_publish_job` と同じ形」は `_job_events` に直し、テスト対応表（§23.9）に行を足した。回帰テスト `test_runner_publishes_job_events_without_reading_after_commit`（完了・retrying の 2 通り。`allowed_types` を固定し、ハンドラを DB を読まない Fake にして `ctx.db.read` を壊す）。修正前の p2s・p3s で Red（runner.py の `_publish_job` で `OperationalError`）、Phase 2 だけ直した時点で p2s は Green・p3s は Red のまま（Phase 3 が runner.py を全文で差し替えていることの確認）、Phase 3 も直して両方 Green を確認。Phase 3 は `test_jobs.py` を差し替えないので、同じテストが Phase 3 の runner.py も通る。
  - **日本語の時間帯（Phase 2 server §19.4・基本設計 §12.5 段 5）**：日付・曜日などの後ろの「午前」「午後」（時刻の付かないもの）を `_TIME_SUFFIX` に足した（`_TIME_OF_DAY_JA`。時刻 `_TIME` の後に試すので「午後5時」は従来どおり時刻）。`_hint_key` が「の」を落とすので quote の「来週金曜の午後」は通り、「来週金曜午前」・別の句の「午後」との寄せ集めは通らない。時間帯の付いた quote は時間帯の無い deadline「来週金曜」を裏付けない（時刻と同じ）。時間帯だけの表現（日付の無い「午後」）は切り出さない。「朝」「昼」「夜」は「朝会」「昼休み」「今夜」の中に現れるので対象外。回帰テスト `test_japanese_time_of_day_is_part_of_the_deadline_expression`（修正前は「来週金曜午前」が通って Red を確認）。変更後に summary のテスト 48 件（新規 1 件を含む）が通過。Phase 3 server はこの検証を載せ直していない。
  - **rebuild で meeting.json が読めない会議**：利用者判断で既知の制限のまま（Phase 3 §18・§2.4 に既に書いてある）。設計書は無変更。
  - **残り（範囲外）**：ハンドラのトランザクションで作ったジョブの配信（Phase 2 §20・Phase 3 `_publish_created_job`）は、今もコミットの後に読み直す（失敗は記録して戻る。テスト `test_publish_created_job_logs_instead_of_raising_after_commit`）。読めなければそのジョブのイベントは流れない。同じ形にするかは判断していない。

- 2026-12-07（レビュー指摘 5 件・コミット済み）：5 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **印の書き込みが同期的に投げたときの編集（Phase 2 client §10 `doSave`）**：`drafts.set` が同期的に投げると、印の書き込みの失敗を知らせる `onError` の中の `setDraft`（`sync` は `dirty`）の後に `set({ sync: "saving" })` が走って上書きし、`"unwritten"` の判定が `dirty` を見られずに `offline` にしていた（その編集は次の編集か `resume()` まで送られない）。`writeDraft` の同期部分の後に状態が変わっていれば（参照の比較）`saving` にせず `dirty` のまま残し、既存の予約し直しに任せる。印の書き込みを `set()` より前に鎖へ並べる順は変えていない（入れ替えると onChange の中の編集の書き込みが先に並ぶ）。本番の `IdbDraftStore` は Promise の executor の中で投げるので同期的には投げないが、`DraftStore` の契約と既存テストは同期的に投げる実装を想定している。回帰テスト「印の書き込みが同期的に投げ、その onError の中で編集が入っても…」（Red を確認）
  - **下書きのキーを読めなかった `load()`（Phase 2 client §10）**：`creatingNotes` を戻すのが退避先の項目に印があるときだけで、退避先が空か印の無い項目だけなら、空にした編集を失うもののない内容とみなし `importHeldDraft` が確かめずに置き換えていた（読めなかった下書き自体に印があったかもしれない）。`read === null` なら退避先を読む前に無条件に立てる（`hasUnsentEdits()`・`importHeldDraft` の `"unsent"`・`creatingMark` の印がそのまま効く。`draftUnread` では最初の書き込みの成功で下りるので代えられない）。代わりにオフラインで開くと編集が無くても `hasUnsentEdits()` が true になる（`heldUnread` と同じく断る側）。回帰テスト 2 件（退避先に印の無い項目だけ・退避先が空。どちらも Red を確認）。下書きのキーを常に読めない既存テストは期待値を変えずに通過。Phase 3 の client / server 設計書は `NotesStore` を載せ直していないので変更なし
  - **`read_chunk_pcm` の行の読み直し（Phase 3 server §21）**：読み取りのスレッド（`_read_off_loop`・分離のスレッド）から共有の `_read_conn`（`ctx.db.read()`）で行を読み直していた。SQLite は 1 つの接続の呼び出しを直列化するので、そこで止まるとループ側の読み取り（API・SSE・heartbeat）が接続を待ってループごと止まり、`CHUNK_READ_TIMEOUT_S` の打ち切りも働かない。`_lookup_chunk_isolated`（そのスレッドで開いて閉じる専用の接続・自動コミット・timeout 5 秒）で読む。Phase 2 server の読み取りは DB を読まないので対象外。回帰テスト `test_reader_lookup_off_loop_does_not_use_shared_read_conn`（Red を確認）
  - **本ファイル**：「次の作業」T-lease-merge の解決済みの項目から「Live STT も同じ経路」を除き、Live STT は確かめ直しの前に `InvalidAudioError` を投げて `save_status` を変えないと書いた（2026-12-05（3 回目）の変更）。AU-02（2026-12-06（2 回目））を「コミット済み」に直した（2553138 ほか）。
  - **残り（範囲外）**：最終更新の行の古い項目（2026-12-05（3 回目）以前）にも「未コミット」が残っている（直近の 2026-12-05・12-03・12-02 の分は git log でコミット済み）。今回の指摘は AU-02 だけなので直していない。→ 2026-12-10 に、冒頭に「記録の状態」を書き、古い記録の状態は書いた時点のもの（履歴）として読むことにした。

- 2026-12-06（2 回目。AU-02：データディレクトリを作成の瞬間から 0700 にする・コミット済み）：「次の作業」T-lease-merge の残りのうち、利用者の判断を要しない項目。変更は `minutes_local/phase1.py`・`server_tests/test_phase1_api.py`・`docs/design-local-phase1.md`・`docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。`src/`・`test/` は無変更。
  - **Phase 1（実装）**：`start_server_state` が mode を渡さずに `mkdir` してから `chmod(0o700)` していたので、作成から `chmod` までの間は umask どおり（既定 022 なら 0755）だった。`mkdir(mode=0o700, …)` にし、既存のディレクトリを締め直す `chmod` は残した。テスト 2 件を足した：`test_start_server_state_creates_data_dir_and_token_owner_only_from_creation`（`os.mkdir`・`os.open` を包んで作成時の mode を記録。修正前に Red（0o777）を確認）、`test_start_server_state_tightens_loose_existing_permissions`（既存の 0755 / 0644 を 0700 / 0600 に締め直す。今の実装で通る守りのテストなので、`chmod` を一時的に外して Red を確認）。`os.mkdir` の記録は作れた呼び出しだけにする（`Path.mkdir(exist_ok=True)` は既にあるディレクトリにも `os.mkdir(path, 0o777)` を呼ぶので、全部を記録すると後の no-op の mkdir が残り、修正が正しくても Red になる）。`umask 022` で新しいディレクトリに起動して `drwx------` / `-rw-------` も確かめた（`parents=True` で作った途中の親は 0755 のまま。mode を受けるのは末端だけ）。
  - **Phase 2 / 3 server（設計）**：`acquire_data_dir_lock`（serve で最初にデータディレクトリを作る）と `build_context`（doctor などの入口）も mode なしで `mkdir` し、後で `restrict_to_current_user` で締めていた。両方に `mode=0o700` を足した（Phase 3 は bootstrap.py を載せ直しているので同じ変更）。`tests/test_phase1_server_compat.py` に 3 件：`test_acquire_data_dir_lock_creates_data_dir_owner_only`・`test_build_context_creates_data_dir_owner_only`（修正前の展開で p2s・p3s とも Red を確認）、`test_rotate_token_creates_token_owner_only_from_creation`（Phase 1 のテストの token の部分を引き継ぐ守りのテスト。`rotate_token` の mode を一時的に 0o644 にした展開で Red、既存の最後の権限のテストは `fchmod` で通ったままであることを確認）。§1.2・§23.3.1・§25 と基本設計 §29 の「Phase 1 のサーバーテスト 10 件」を 12 件にし、対応表に 2 行足した。
  - **文書**：Phase 1 設計書 §12・§13 にデータディレクトリの 0700（作成時から・既存は締め直す）を書いた。確認項目書 AU-02 の手順に「作れた mkdir だけを記録する」を足し、事前評価を実装済みに書き直した（結果の列は実施時に書く）。
  - **残り（範囲外）**：Phase 3 server のテスト表「Phase 2 の回帰：Phase 2 §23 の 131 件」は以前から実測（今回 p2s 291 件）とずれている。AU-02 と無関係なので直していない。

- 2026-12-06（レビュー指摘 5 件・コミット済み）：5 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **印の書き込みの失敗中の編集（Phase 2 client §10 `doSave`）**：印の書き込みが `"unwritten"` のとき無条件に `offline` にしていたので、その失敗を知らせる `onError` の中の編集（`sync` は `dirty` に戻る）は、次の編集か `resume()` まで送られなかった。待つ間に `dirty` に戻っていれば `offline` にせず保存を予約し直す（予約した保存も先に印を書き、書けてから送る）。回帰テスト「印の書き込みの失敗を知らせる onError の中の編集は offline で止めず…」（Red を確認）。
  - **退避先の読み込みの失敗（Phase 2 client §10 `load()`）**：失敗を空の一覧として扱い、このタブの項目の印を戻さなかった（後の編集の下書きに印が付かず、`hasUnsentEdits()` が空にした編集を未送信とみなさない）。下書きのキーと同じく 1 回読み直し、読み直しても読めなければ（`heldUnread`）印があるものとして `creatingNotes` を戻す（下ろすのは他と同じくサーバーの状態が分かったときだけ）。回帰テスト 2 件（一度だけの失敗で読み直して戻す・読めないままでも印を付ける。どちらも Red を確認）。既存テスト「退避先の読み込みが失敗しても…」の `onError` の回数は読み直しの分で 2 回に直した。W13 の表と `hasUnsentEdits` のコメントも直した。
  - **`render_lines` の gap 判定（Phase 3 server §18。Phase 2 server も同じ式なので揃えた）**：`with_rows` が merge を通っていない行も数えていたので、merge の後に書かれた Live の行（`merge_reason` が無い）が STT に失敗した Chunk の gap を隠しえた。`merge_reason` が付く行だけを数える（版では絞らない。前の版から残した行・重複で外れた行も数える）。回帰テスト `test_failed_chunk_with_only_unmerged_live_rows_is_a_gap`（Red を確認）とテスト対応表の行を足した。
  - **RP-06（security-checklist）**：grep・perl の型の注釈（引用符なしの形）に、組み立てた型の中の引用符で囲んだ名前（`Optional["str"]`・`dict['str', 'str']`）を許した（対になった引用符の名前だけ。引用符を文字クラスに足すだけより狭い）。perl の開き括弧の後に `#` コメントの行を許し、`api_token = (  # …` の次の行の値を拾う。取り出したブロックで、当たる例 7 つが変更後だけ当たり、当たらない例 5 つと既存の当たる例 5 つが変更前と同じ、1 行の新しい形は grep だけでも当たり、現状の `src` `minutes_local` で 0 件（終了コード 0）を確かめ、表の本文と確認の記録を直した。

- 2026-12-05（3 回目。レビュー指摘 5 件・未コミット）：5 件とも有効として対応した。変更は `docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **無音 Chunk の空の入れ替え（基本設計 §12.7）**：本文は VAD が無音にした Chunk にいつも空の入れ替えを置くと読めたが、`on_vad_completed` は merge を通った行があるときだけ置く。本文をコードに合わせた（merge を通った行が無い Chunk は置かない）。
  - **手動 STT の間の gap（基本設計 §12.7）**：gap は Chunk の今の `stt_status` から求める（`render_lines`）ので、前の版で gap だった Chunk は受け付けで `pending` に戻ると、やり直しの merge まで `GET /transcript` の `gaps` から消える（版は変わらない）。版ごとに gap を保存する変更は大きいので、指摘の選択肢どおり既知の制限 (d) として書いた（「前の版を欠かさずに返す」は segments に限ると明記）。コードは無変更。
  - **Live の読み取り失敗（Phase 3 server §21 `_run_stt`）**：Live STT（`with_overlap=False`）も `_recover_unreadable_chunk` を通り、確かめ直しでも読めないと Chunk を `missing` にしていた。後で読めても確定の処理が欠損として扱う。Live は確かめ直さず、save_status を変えずに `InvalidAudioError` で止める（Live の失敗は後続に影響しない。§8 `on_job_failed`）。`_recover_unreadable_chunk` の docstring とテスト対応表も直した。新規テスト `test_live_stt_read_failure_does_not_mark_chunk_missing`（Live の失敗で save_status が変わらず、その後に読めれば確定の VAD が進む）。修正前の展開で Red（`missing`）を確認。
  - **RP-06（security-checklist）**：grep・perl の両方で、引用符で囲んだ型の注釈（`api_token: "str" = "…"`）、重ねた括弧（`(("…"))`）、`${…}` を含まないテンプレートリテラル（`` `…` ``）を拾うようにした。perl の値の式は `(…){16,}` で 1 文字ずつ繰り返していたので、Perl の繰り返しの上限（32766 回）を超える長い値（約 10 万文字の複数行の三重引用符など）で警告も出さずに外れていた。最初の 16 文字を先読みで数え、残りをまとめて読む形にした（指摘は三重引用符だけだが、同じ原因の通常の引用符の値（名前の次の行）とテンプレートリテラルも同じ形にした）。取り出したブロックで、当たる例 17 個が変更後だけ当たり、当たらない例 13 個と既存の当たる例 9 個が期待どおり、1 行の新しい形は grep だけでも当たり、現状の `src` `minutes_local` で 0 件（終了コード 0）を確かめ、表の本文と確認の記録を直した。

- 2026-12-05（2 回目。レビュー指摘 3 件・未コミット）：3 件とも有効として対応した。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **`_read_off_loop`（Phase 2 §12・Phase 3 §21）**：`wait_for` の上限切れの後に Future の状態を見ていたので、上限の時点では動いていた読み取りが、確かめるまでの間に失敗で終わると、その OSError（`TimeoutError` を含む）を投げ直し、打ち切りが読めないファイルとして確かめ直しへ進みえた。`asyncio.wait(timeout=…)` で上限の時点の状態を決め、終わっていなければ（その後に何で終わっても）`JobTimeoutError`、上限の前に終わっていればその結果・例外をそのまま返すようにした。後から終わった結果は待ちの Future を取り消して捨てる。回帰テスト Phase 2 `test_chunk_read_unfinished_at_deadline_is_job_timeout`（成功・ETIMEDOUT・OSError の 3 通り。修正前の展開で ETIMEDOUT・OSError の 2 件が Red を確認）に旧 `test_chunk_read_timeout_after_successful_read_is_job_timeout`（`wait_for` を差し替える前提で、新しい実装では意味を持たない）を置き換え、上限の前の失敗をそのまま投げる `test_chunk_read_failing_before_deadline_raises_read_error` を足した。Phase 3 の確認表の行も直した。確かめ直しの `_recheck_stored_pcm` は呼び出し側が `TimeoutError` を打ち切りとして扱う別の契約なので変えていない。
  - **RP-06（security-checklist）**：grep・perl の識別子の続きに `$` を許した（grep は二重引用符の中なので `\$`。`$-` がシェルの変数として展開されないように。perl も `$-` を変数として読まないように `\$`）。perl に、改行を含まない通常の引用符の値（`"…"`・`'…'`。エスケープは 1 文字）を足し、名前・代入の記号と別の行に書いた値を拾う（1 行の値は grep と重なって当たり、ファイル名が 2 回出ることがある）。設計書から取り出したブロックで、当たる例 6 つが変更後だけ当たり、当たらない例 4 つと既存の当たる例 6 つが変更前と同じ結果、現状の `src` `minutes_local` で 0 件（終了コード 0）を確かめ、表の本文と確認の記録を直した。

- 2026-12-05（レビュー指摘 3 件・コミット済み）：3 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **creatingNotes のコメント（Phase 2 client §10）**：「load() がサーバーに届けば戻さない」とあり、revision 0 を読んだときも印を捨てると読めた。戻した印はノートのある revision（> 0）を読んだときだけ下ろし、届かない・revision 0 なら戻したままと書き直した（コードは 2026-12-03 に修正済み）。
  - **下書きのキーを読めなかった load() の退避先の印（Phase 2 client §10 `load()`）**：読み直しも失敗すると `draft` が null になり、前のページ（別の tabId）の印付きの退避分から印を戻さなかった。読み込み直したページで空にした編集を、`importHeldDraft` が確かめずに置き換えた。`readDraftForLoad` の戻り値を `{ value } | null`（null＝読めなかった）にし、読めなかったときも全項目の印から戻す。読み直しで空と読めたときは従来どおり自分のタブの項目からだけ。新規テスト 2 件（読めなかったとき "unsent"・読み直しで空なら確かめずに取り込む）。前者は修正前の展開で Red を確認（後者は現状維持の確認）。
  - **max_concurrent_stt の真偽値（Phase 2 / 3 server `Settings.with_overrides`）**：bool は int の派生型なので `True` が 1 本として通っていた。範囲を見る前に bool を捨てる。Phase 3 の載せ直しにも同じ変更。新規テスト `test_boolean_max_concurrent_stt_override_is_ignored`（True / False）。True は修正前の展開で Red を確認。
- 2026-12-03（2 回目。レビュー指摘 4 件・未コミット）：4 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh client`（p2c 32 ファイル 654 件・p3c 36 ファイル 689 件）・`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。
  - **creatingNotes（Phase 2 client §10 `load()`）**：サーバーを読めた `load()` は revision に関係なく印を下ろしていた。届いたか分からない作成の PUT は revision 0 を読んだ後に確定しうるので、その後に空にした編集を `importHeldDraft` が確かめずに置き換えた。下ろすのをノートのある revision（> 0）を読んだときだけにした（PUT の成功では今までどおり下ろす）。立てたままなら空にした編集の PUT は先に印を書いて送り、作成の PUT が先に確定していれば 409 で差分 UI になる。本文（`creatingNotes`・`hasUnsentEdits` のコメント、§15.1 W13）も直した。既存テスト「…作り直した後もサーバーに届かない間は…」の末尾は、revision 0 の読み込みの後も "unsent"、空にした編集の PUT の成功後に "removed" へ変えた。新規テスト「revision 0 を読んだ load() の後に…PUT が確定しても…差分 UI になる」を足した。2 件とも修正前の展開で Red を確認。Phase 3 の設計書は NotesStore を載せ直していないので変更なし。
  - **RP-06（security-checklist）**：型の注釈は単純な名前だけで、`api_token: str | None = "…"` などに当たらなかった。grep・perl の注釈の部分に `|`・`[`・`]`・`,`・空白を許した。対象の `src`・`minutes_local` の片方が無いと残りだけを調べて合格になりえたので、2 つとも必須（無ければ終了コード 2）にした。grep -r・find はシンボリックリンクの先を読まず 0 件になりえたので、走査の前に `find -type l` で調べ、あれば終了コード 2（対象のディレクトリ自体がリンクでも当たる）。macOS で取り出したブロックそのままで、組み立てた型の注釈 4 件と三重引用符 1 件が当たり（変更前は 0）、短い値・関数呼び出しが当たらず、片方の対象が無い・リンク（ファイル・ディレクトリ自体・先の無いリンク）で 2、読めないファイルで 2、現状の `src` `minutes_local` で 0（終了コード 0）を確認。途中で、メッセージの `$d）` の全角括弧が `set -u` の下で変数名の一部と読まれて終了コード 1 になるのを見つけ、`${d}` にした。

- 2026-12-03（レビュー指摘 6 件・コミット済み）：6 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh all`（p2s 283 件・p3s 435 件・pyflakes 通過、p2c 32 ファイル 653 件・p3c 36 ファイル 688 件）・`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` 通過。
  - **creatingNotes（Phase 2 client §10 `load()`）**：`tabId` はページを開くたびに作り直す（§15.1 W8）ので、読み込み直したページは前のページの退避先の項目（印付き）を `this.deps.tabId` で引けず、印を戻せなかった。前の `tabId` を sessionStorage などで引き継ぐ案は、複製したタブが同じ `tabId` を持ち `writeId` の一意性が崩れるので採らない。下書き（carry を含む）を開いたときは退避先のどの項目の印からも戻し、空の状態から始めたときは今までどおり自分のタブの項目からだけ戻す（全項目から戻すと、未送信の編集が無いのに最初の取り込みが "unsent" になり、既存テスト「creatingNotes の付いた退避分を取り込んだ後に…」が落ちた）。下書きのキーを消す経路は無いので、読み込み直しの場面では下書きを開いている。回帰テスト「ページを読み込み直して tabId が変わっても…」は修正前の展開で Red を確認。
  - **Runner の本数と読み取りの枠（Phase 2 §5・§12、Phase 3 の config・handlers）**：`max_concurrent_stt` は settings テーブルの値をそのまま使い、`CHUNK_READ_MAX_WORKERS`（8）以上にすると止まった読み取りが無くても正常な読み取りが枠不足で TIMEOUT になりえた（`PUT /settings` は受け付けないので、表を直接書いたときだけ）。`config.MAX_CONCURRENT_STT_LIMIT = 4` を足し、`with_overrides` が 1〜4 の外の値を捨てる（0・負は Runner が無くなるのも防ぐ）。枠は 8 のまま（上限より大きく、止まった読み取りの分が残る）。Phase 3 の読み取り（Live STT・圧縮を含む）もすべてジョブで Runner が行うので、前提のコメントは両方の設計書で同じ形に直した。回帰テスト Phase 2 `test_out_of_range_max_concurrent_stt_override_is_ignored`（0・-1・5・16）は修正前の展開で Red を確認。`test_max_concurrent_stt_limit_leaves_read_slots_for_stalled_reads` は上限と枠の大小の守り。
  - **RP-06（security-checklist）**：表のセルでは `|` を `\|` と書くので、セルから写したコマンドは grep・perl が選択でなく文字の `|` として読み、偽の 0 件になりえた。コマンドを表の直後の「RP-06 の走査」のスクリプトへ移した。perl は `-0777 -ne`（`<>` の 2 引数の open）をやめ、`@ARGV` を 3 引数の `open` で開いて全体を読む。開けない・読めない・閉じられないファイルは名前を標準エラーに出して終了コード 2。grep の 2 と find の 0 以外（走査のエラー・perl の失敗）は判定保留（終了コード 2）にし、合格にしない。対象のディレクトリが 1 つも無いときも判定保留。macOS で、設計書から取り出したブロックそのままで、当たる例 14 件（8 つの形・記号・エスケープした引用符・接頭辞・三重引用符）が当たり（終了コード 1）、短い値・関数呼び出しは当たらず（0）、読めないファイル・読めないディレクトリ・対象なしで 2、`x|`・`-a`・`<b`・`touch PWNED|` という名前のファイルを実行せずに読む（`x|` の中の値は当たる）こと、現状の `src` `minutes_local` で 0 件（0）であることを確かめた。
  - **本ファイルの検証履歴**：「現在地」の検証の記録に 2026-12-02（4 回目・5 回目）の結果を、記録済みの件数のまま足した（5 回目は `sync-design-code.mjs --check` の記録が無いので書いていない）。

- 2026-12-02（5 回目。レビュー指摘 5 件・コミット済み）：5 件とも有効として対応した。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh client`（p2c 32 ファイル 652 件・p3c 36 ファイル 687 件）・`server`（p2s 278 件・p3s 430 件）・`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。4 回目までの変更はコミット済み（eb8b21e）。
  - **creatingNotes（Phase 2 client §10 `load()`）**：印付きの書き込みが別タブの新しい下書きに阻まれた（"held"）ときの退避先のこのタブの項目は、印付きの下書きそのもの（印を保つ。コードは元から）。`load()` は下書きのキーしか見ていなかったので、別タブが前のインスタンスの印付きの下書きを上書きしてこのタブの項目へ移した後に、引き継ぎ（carry）なしで作り直すと印を戻せなかった。退避先を読んだ直後に、このタブの項目（`{tabId}`）の印からも戻すようにした。Phase 3 の設計書は NotesStore を載せ直していないので変更なし。回帰テスト「下書きのキーに印が無くても、このタブの退避先の項目に creatingNotes があれば…」は修正前の展開で Red を確認。
  - **`_read_off_loop`（Phase 2 §12・Phase 3 §21）**：読み取りが成功で終わった直後に上限が来ると、`TimeoutError`（OSError の子）を投げ直し、呼び出し側が読めないファイルとして確かめ直しへ進んでいた。Future が失敗で終わったときだけその例外を投げ直し、それ以外はすべて `JobTimeoutError` にした。回帰テスト Phase 2 `test_chunk_read_timeout_after_successful_read_is_job_timeout`（Phase 3 の handlers でも通る）は修正前の展開で Red を確認。
  - **RP-02**：例の `git grep` に `-i` を付け、大文字の 16 進も拾う。
  - **RP-06**：grep の値の前に Python の接頭辞 `[rbuf]{0,2}` を許した。三重引用符（複数行を含む）は grep では行をまたげないので、`perl -0777` の式を足した（どちらもファイル名だけを出す）。表から取り出した式そのままで、接頭辞付き 2 件・三重引用符 3 件が当たり、短い値は当たらず、現状の `src` で 0 件を確認した。

- 2026-12-02（4 回目。T-lease-merge の残り：音声の読み取りをイベントループの外へ・未コミット）：利用者判断（確かめ直しと同じ仕組み（デーモンのスレッド・上限付きの枠・打ち切りは TIMEOUT）を一般化する・対象は VAD・STT・圧縮）どおりに設計へ反映した。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`（§9.4 の TIMEOUT の行）・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh server` は通過（p2s 277 件・p3s 429 件、pyflakes も通過）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。
  - **一般化（Phase 2 §12・Phase 3 §21）**：`_start_recheck_read` を `_start_daemon_read(fn, name)` にした。確かめ直しは `lambda: _read_stored_pcm(...)` を渡す（振る舞いは変えない）。
  - **`_read_off_loop`**：最初の読み取り（sha256 の照合・FLAC の復号を含む）をデーモンのスレッドで行う。`CHUNK_READ_TIMEOUT_S`（30 秒）で打ち切って `JobTimeoutError`（TIMEOUT）にし、missing にはしない。枠 `CHUNK_READ_MAX_WORKERS`（8）は確かめ直しの枠（2）とは別で、スレッドが終わるまで返さない。枠が無ければ読み取りを始めずに TIMEOUT にする（待たない）。`TimeoutError` は `OSError` の子なので、読み取り自体の `TimeoutError` は終わった Future のときだけ投げ直し、打ち切りと分ける（分けないと、Phase 3 の `except OSError` が打ち切りを拾い、確かめ直しへ進む）。
  - **呼び出し側**：Phase 2 は `handle_vad`・`handle_transcribe`、Phase 3 は `handle_vad`・`_run_stt`（Live STT も）・`handle_compress`。STT の前の Chunk の打ち切りは、Overlap なしで続ける。
  - **対象外**：再 PUT の照合（Phase 3 `routes_phase1._stored_chunk_intact`）は今もイベントループで読む。`handle_compress` の `exists`・`stat` と、往復の照合の `sha256_hex` もループの上に残る（ファイルを読み直さない小さな処理）。
  - テスト：Phase 2 `test_chunk_read_runs_off_event_loop_and_times_out`（vad / transcribe の 2 ケース）・`test_chunk_read_fails_fast_when_read_workers_are_busy`（Phase 3 の handlers でも通る）。Phase 3 `test_compress_read_runs_off_event_loop_and_times_out` は、修正前の展開で Red を確認した。Phase 3 `test_chunk_read_os_timeout_is_treated_as_unreadable` は挙動を変えないための守りで、修正前でも通る。
- 2026-12-02（3 回目。T-lease-merge の残り 2 件・未コミット）：利用者判断（VAD と同じ形を共通化・前の Chunk が読めなければ Overlap なしで続ける・前回の未コミット分はコミットせずに進める）どおりに設計へ反映した。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2.md`（§9.4 の表の 1 文）・本ファイル。製品コード（`src/`・`test/`）は無変更。新しい回帰テストは、修正前の展開ですべて Red を確認した。`scripts/verify-design-docs.sh server` は通過（p2s 274 件・p3s 424 件、pyflakes も通過）。`npm run typecheck`・`npm test`（24 ファイル 498 件）も通過。
  - **共通ヘルパー（Phase 2 §12・Phase 3 §21 `_recover_unreadable_chunk`）**：`handle_vad` の except 節の本体（lease の確認 → 書き込みロックの下で確かめ直す → 読めなければ missing。打ち切りと枠なしは TIMEOUT）を、そのまま関数に移した。`handle_vad` の振る舞いは変わらない。定数（`VAD_RECHECK_*`・`_recheck_slots`）は名前を変えず、VAD と STT で共有する。
  - **STT の今の Chunk**：Phase 2 の `handle_transcribe`（`InvalidWavError`）と Phase 3 の `_run_stt`（`InvalidWavError`・`OSError`。Live STT も同じ経路を通る）がヘルパーを使うようにした。これで、失効した旧ワーカーが修復済み・再試行中の Chunk を missing にしなくなった。Phase 3 の OSError は、これまで INTERNAL のまま回数切れまで再試行していた。
  - **前の Chunk（Overlap）**：前の Chunk の読み取りに失敗すると、今の Chunk を missing にしていた。これを別の try に分け、読めなければ `log.warning` を残して Overlap なしで続けるようにした。前の Chunk 自身はその Chunk のジョブに任せる。
  - 表：Phase 2 server の lease の表に「読めなかった Chunk の missing」の行を足した。Phase 3 server のテスト対応表の 2 行を STT に広げ、1 行を足した。
  - テスト：Phase 2 `test_transcribe_from_expired_lease_does_not_mark_chunk_missing`・`test_transcribe_does_not_mark_chunk_missing_after_repair`・`test_transcribe_with_unreadable_previous_chunk_runs_without_overlap`（Phase 3 の handlers でも通る）。Phase 3 `test_stt_rechecks_chunk_when_read_raises_os_error`（2 ケース）。
- 2026-12-02（2 回目。レビュー指摘 4 件・未コミット）：4 件とも有効。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh server` は通過（p2s 271 件・p3s 419 件）。
  - **月の時期の後ろの曜日（Phase 2 server `_MONTH_PERIOD_JA`）**：曜日を付けてよいのが「第N週」だけで、「11月末金曜」が「11月末」と「金曜」に分かれ、quote の「11月末に確認し、金曜に提出」の寄せ集めで通っていた。末・旬の後ろにも `_DATE_WEEKDAY_JA` を付けた。`test_numbered_month_period_is_one_expression` に 4 件追加（修正前に Red を確認）。
  - **STT 再実行の記述（基本設計 §10.5・§12.7「手動 STT の間の transcript」）**：「行を消さずに」「結果は staged に置く」を、サーバー仕様（merge を通っていない行を消す／merge を通った行か実行中の merge があるときだけ staged、無ければ `transcript_segments` へ直接）に合わせた。
  - **RP-06**：文字列の連結は当たらないという記述を外した（`token = "…16 文字以上…" + x` は当たる。macOS の grep で確認）。当たったファイルを値を出さずに誤検知か確かめてから 0 件を判定する手順を足した。`-l` は維持。
  - **VAD の確かめ直しのスレッド（Phase 2 / 3 server `_recheck_executor`）**：`ThreadPoolExecutor` のワーカーは終了時に join されるので、打ち切った後も止まった読み取りがあると終了が止まる。読み取りごとにデーモンのスレッドを立てる `_start_recheck_read` に置き換えた（同時数は `_recheck_slots` のまま、打ち切りと枠の返し方は不変）。`test_vad_repair_recheck_keeps_capacity_while_timed_out_reads_run` で読み取りのスレッドがデーモンであることを確かめる（旧実装のワーカーは `daemon=False` で Red）。
- 2026-12-02（レビュー指摘 2 件・コミット済み）：2 件とも有効。原因が共通（再実行の後に merge を通っていない行が残る）なので、Phase 2 / 3 server の `request_rerun_stt` で `merge_reason IS NULL` の行を消す 1 か所の修正で両方を直した。この行はどの版にも載っていないので公開中の transcript は変わらない。変更は `docs/design-local-phase2.md`（§12.7 の 1 文）・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh server` は通過（p2s 271 件・p3s 419 件）。typecheck・`npm test`（498 件）も通過。
  - **Phase 2（`on_vad_completed` の無音の分岐）**：merge が止まっている間（他の Chunk が `failed`）に再実行し、VAD が無音にすると、`has_merged_segments` が偽で入れ替えを置かず、`completed` だった Chunk の未 merge の行を後の merge が公開していた。回帰テスト `test_rerun_before_merge_drops_unmerged_rows_of_chunk_that_vad_now_finds_silent`（修正前に Red を確認）。
  - **Phase 3（`handle_transcribe` の再利用ガード）**：merge 前に再実行すると、未 merge の Live の行を Live の結果として再利用し、STT をやり直さず、選んだモデルも使わなかった。ガード自体は変えず、受付で行を捨てるようにした（ガードのコメントに注記）。回帰テスト `test_rerun_before_merge_does_not_reuse_live_rows`（修正前に Red を確認。STT の呼び出しが 1 回のまま）。
  - 挙動の変化：merge 前の再実行で STT に失敗して除外した Chunk は、前の行（未公開）が無いので gap になる。前の行の保持は公開済み（merge を通った）行に限る。
- 2026-12-01（5 回目。T-rerun・コミット済み）：利用者判断（staged に置いて merge で入れ替え、STT に失敗した Chunk は前の行を残す）を設計に反映した。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2-client.md`（コメントのみ）・本ファイル。製品コード（`src/`・`test/`）は無変更。新規の回帰テスト 5 件は、修正前（または該当箇所だけを戻した展開）で Red を確認した。
  - **受付（Phase 2 / 3 server `request_rerun_stt`）**：segments を消さない。Phase 3 は `meeting_speakers` も消さない。やり直しの間も `GET /transcript` は前の版を欠かさずに返す。
  - **入れ替え（`repo.has_merged_segments`・`handle_transcribe`）**：merge を通った行（`merge_reason` が付く）がある Chunk は、`completed` でなくても `staged_segments` に置き、merge の `promote_replacements` で入れ替える。Phase 3 はこの行を Live の結果として再利用せず STT をやり直し、前の話者を引き継ぐ（その後の分離は既存の作り直しの経路で、話者の無い行だけに前のラベルへ合わせて付ける）。
  - **無音（`on_vad_completed`）**：前の行がある Chunk を `skipped` にしたら、`ensure_merge_job` より先に空の入れ替えを置き、merge で前の行を消す。
  - **失敗・除外（§18 `render_lines`）**：入れ替えを置かないので前の行のまま merge し、行のある `failed` の Chunk は gap にしない。
  - 既知の制限を基本設計 §12.7 に明記：除外した Chunk は前のモデルの行のまま／無音区間の STT で拾い直した行は、再実行の VAD がまた無音にすると消える／話者の引き継ぎは時間の重なりによる。
  - テスト：Phase 2 `test_rerun_keeps_published_transcript_until_its_merge_replaces_it`・`test_rerun_keeps_previous_rows_of_chunk_whose_stt_failed_and_was_excluded`・`test_rerun_drops_previous_rows_of_chunk_that_vad_now_finds_silent`、Phase 3 `test_rerun_after_live_reuse_transcribes_again`・`test_rerun_keeps_speaker_names_and_carries_speakers`。
- 2026-12-01（4 回目。レビュー指摘 3 件・コミット済み）：2 件を有効として対応、1 件はスキップ。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。`scripts/verify-design-docs.sh server` は通過（p2s 267 件・p3s 412 件）。
  - **VAD の確かめ直しの枠が無いとき（Phase 2 server `_recheck_stored_pcm`・Phase 3 server §21 の表）**：枠が空くのを待たずに `JobTimeoutError`（TIMEOUT）にし、打ち切りと同じく `max_attempts` を 1 回使うことを docstring と表に明記した（挙動は変えない）。回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返すため。
  - **最終更新の履歴（本ファイル）**：2026-12-01 の 2 回目・1 回目を 3 回目と 2026-11-30 の間に入れた。あわせて、コミット済みの 12-01 の 1〜3 回目・11-30 の 3 回目の「未コミット」を「コミット済み」に直した。
  - **スキップ：1 文字の URL の scheme（server `_NETWORK_DATA_DIR`）**：1 文字にすると Windows のドライブ文字の `C://minutes` を URL とみなして拒否する。1 文字の scheme は登録されていない。2 文字以上に限る理由を正規表現の注記に書き、`test_settings_from_env_accepts_local_data_dir` に `C://minutes` を足して固定した（Phase 3 は Phase 2 のテストを流用）。
- 2026-12-01（3 回目。レビュー指摘 3 件・コミット済み）：3 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規の回帰テストは修正前の展開で Red を確認した（新しい関数・定数を使うテストは、無いときの値で読み替えて振る舞いで Red を確認）。`scripts/verify-design-docs.sh server` は通過（p2s 266 件・p3s 411 件）。
  - **VAD の確かめ直しの読み取り（Phase 2 server §12・Phase 3 server §21 `handle_vad`・`_recheck_stored_pcm`）**：打ち切った確かめ直しの読み取りが共有の既定の executor（`asyncio.to_thread`）のスレッドを止めたまま残り、取り外し中の記憶装置などで積み重なると VAD・STT などの `to_thread` まで止まった。専用の `ThreadPoolExecutor`（`VAD_RECHECK_MAX_WORKERS` = 2）と `BoundedSemaphore` で読み、枠はスレッドが実際に終わったとき（future の完了時）に返す。枠が無ければ読み取りを始めずに打ち切りと同じ扱い（missing にせず、ロックを手放して `JobTimeoutError`）。Phase 3 の確認表の行も更新。回帰 1 件（`test_vad_repair_recheck_keeps_capacity_while_timed_out_reads_run`）。
  - **既定のデータディレクトリの URL 形（Phase 2 / 3 server `config.py` `default_data_dir`・`settings_from_env`）**：`XDG_DATA_HOME=smb://host/share` は POSIX の Path で `smb:/host/share/…` に縮み、`_NETWORK_DATA_DIR` をすり抜けていた。元の環境変数の値を返す `_default_data_dir_base()` を足し、既定のままなら Path にする前の文字列で確かめる。回帰 1 ケース（既存テストの parametrize に追加）。
  - **RP-06 のエスケープした引用符（security-checklist）**：値を `[^\"]{16,}` で読んでいたので、`\"` の手前で値が切れて 16 文字に届かず取りこぼした。`([^\"\\]|\\.){16,}`（単引用符も同じ）にし、記号を含む値も引き続き拾う。macOS の grep でエスケープした引用符の 2 形が新しい式だけで当たり、短い値・関数呼び出し・連結が当たらず、現状 0 件を確認。
- 2026-12-01（2 回目。レビュー指摘 17 件・コミット済み）：3 件を有効として対応、1 件は利用者の判断待ち（F10）、13 件はスキップ。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規の回帰テストはすべて修正前の展開で Red を確認した（client 2 件・Phase 3 server 1 件。既存の Phase 3 テスト 1 件は `_warn_recovery` の引数に合わせて書き換え）。`scripts/verify-design-docs.sh all` は通過（p2s 264 件・p3s 409 件（pyflakes 通過）、Phase 2 client 32 ファイル 651 件・Phase 3 client 36 ファイル 686 件）。
  - **要約の版だけの編集（client §10 `doSave`）**：PUT の後の「保存中に編集が無いか」を `json` の参照だけで比べていた。`null` はクローンしても同じ値なので、内容が `null` のまま要約の版だけを変えた編集を送ったものとみなし、`saved` で控えていた。`json` と `lastAppliedSummaryVersion` の両方で比べる（`sync` の判定と控えの `saved` の両方）。回帰 1 件。
  - **採用した旧ビルドの下書きの照合（client §10 `evictionHoldId`・`ownsDraft`）**：`adoptedDraft` を識別（`DraftIdentity`）だけで持っていたので、writer・writeId の無い旧ビルドの下書きは revision と時刻が同じだけで採用した下書きとみなし、別の内容を退避せずに上書きしていた。`adoptedDraft` を `Draft` の複製で持ち、`isAdoptedDraft`（識別＋内容＋要約の版。`vacantHoldId` と同じ比較）で照合する。W13 も直した。回帰 1 件。Phase 3 client に写しは無い。
  - **復旧の控えの消し方（Phase 3 server §2.4・§22 `build_context`・`_warn_recovery`）**：`build_context` が作り直しの直後に控えを消し、警告はその後の `serve`・`doctor` が出していたので、間で止まると次の起動は復旧を知らせなかった。`_warn_recovery(recovery, db_path)` が知らせてから `finish_recovery` を呼ぶ。次の起動は作り直しだけをやり直す（件数は 0 のことがあると §2.4 の表に書いた）。新規 1 件・既存 1 件を更新。
  - **利用者の判断待ち（F10。基本設計 §10.5・§12.7 `request_rerun_stt`）**：STT の再実行は segments を先に消すので、再実行が失敗し続けると前の transcript が戻らない。完了済みの Chunk の撮り直しと同じく staged に置いて merge で入れ替える形に変えるかは、仕様の変更（再実行中の画面・失敗時の扱い・`handle_transcribe` の Chunk の状態と merge の作り方）になるため保留。次の作業 T-rerun に積んだ。
  - **スキップ（13 件）**：要約の引用と segments の入れ替え（基本設計 §12.7 に方針あり：要約は書き換えず、クライアントが照合して「生成時の引用」を出す）、`on_vad_completed` の merge の配信（ハンドラの中では VAD ジョブ自身が実行中なので `ensure_merge_job` は作らず、Runner の完了処理が作って流す）、引用の取得待ち（`citationNotice.pending` と W12 で対応済み）、Phase 3 の完了済み Chunk の分岐（失敗の記録が先で、`failed` の行が merge を止めるので再判定しても作られない）、採用した下書きの退避（内容は採用したインスタンスが持ち、書いたタブの後の書き込みは別の writeId で退避される。§10 の説明どおりの意図した扱い）、要約の完了時の版の比較（同じトランザクションで比べて同じ行を `pending` に戻し済み）、話者の引き継ぎに分離の区間を使う（区間は保存しておらず、既知の制限として明記済み。保存するならスキーマの変更）、EG-06 の棚卸し（EG-10 と EG-07 で対応済み）、スラッシュ日付と時刻（`_DIGIT_GAP`・`_SLASH_DATE_END` とテスト 2026/12/17 で対応済み）、import の別名と `shutil.which` の書き換え（検査と回帰テスト済み）、`load()` の `dispose` 後の GET（確認済み）、Phase 3 の `_REL_YEAR_JA`（Phase 3 に `validate.py` の写しは無く、Phase 2 の `_NUM_WEEK_JA` で対応済み）。
- 2026-12-01（レビュー指摘 9 件・コミット済み）：9 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規の回帰テストはすべて修正前のコードで Red を確認した（client 4 件は HEAD の設計書のコードに新テストを当てて、server 3 関数 = 4 ケースは修正前の展開で）。`scripts/verify-design-docs.sh all` は通過（p2s 264 件・p3s 408 件（pyflakes 通過）、Phase 2 client 32 ファイル 649 件・Phase 3 client 36 ファイル 684 件）、`npm run typecheck`・`npm test`（24 ファイル 498 件）・`sync-design-code.mjs --check` も通過。
  - **取り込みで creatingNotes を引き継ぐ（client §10 `importHeldDraft`）**：別タブの印の付いた退避分を取り込んでも印を引き継がず、取り込んだ内容を空にした編集を失うもののない内容とみなして、次の取り込みが確かめずに置き換えていた。`applyDraft` の前に立てる（取り込みの下書きにも印が付く）。回帰 1 件。
  - **印を書けなければ PUT を送らない（client §10 `doSave`・`writeDraft`）**：印の書き込みが失敗しても PUT を送っていたので、届いたのにタイムアウトした後に読み込み直すと印を戻せなかった。`writeDraft` の戻り値を `DraftWriteResult`（`"written"`・`"held"`・`"unwritten"`）にし、`"unwritten"` なら送らずに `offline`。別タブの新しい下書きがあって退避先に書いた `"held"` は送る（止めるとその間ずっと送れない）。印の書き込みは creatingNotes が立っている間の revision 0 の PUT のたびに行う（失敗後の再送も先に印を書く）。`applyDraft` の戻り値（boolean）は従来どおり。回帰 1 件。
  - **carry の印を書き込みより前に戻す（client §10 `load`）**：`writeDraft(carry)` が同期的に失敗すると、onError の中の編集の下書きに印が付かなかった。carry の印を書き始める前に戻す。回帰 1 件。
  - **creatingNotes は成功でだけ下ろす（client §10 `doSave`）**：4xx（409 を含む）でも下ろしていた。4xx は前の作成の PUT が届いたかを教えないので、成功か `load()` がサーバーの内容を読むまで立てたまま。フィールド・`hasUnsentEdits` の説明、W13 の表、既存テスト 1 件の名前（「応答を受けるまで」→「成功するまで」）も直した。回帰 1 件。Phase 3 client に `NotesStore` の写しは無い。
  - **番号の付いた月の時期（server §19.4 `_MONTH_PERIOD_JA`）**：「11月末」「11月上旬」が「月末」「上旬」に縮み、quote の「12月末」「12月上旬」で通っていた。指摘は `_REL_PERIOD_JA` だが、時期（末・初旬・上旬・中旬・下旬・番号の週）をまとめて持つ `_MONTH_PERIOD_JA` の月に番号の月（年・元号つきも）を足した。新規 1 関数（7 ケース）。後続フェーズに写しは無い。
  - **既定のデータディレクトリの検査（server §5 `settings_from_env`）**：`MINUTES_DATA_DIR` が無いときの既定（`LOCALAPPDATA`・`XDG_DATA_HOME` から作る）を確かめていなかった。既定の文字列も `_NETWORK_DATA_DIR` で確かめる（`MINUTES_DATA_DIR` は従来どおり Path にする前の文字列で）。新規 1 関数（2 ケース）。Phase 3 server の `config.py` にも同じ変更、§22 の説明も直した。
  - **VAD の修復の確かめ直しの上限（server §20／Phase 3 §21 `handle_vad`）**：書き込みロックを持ったまま保存済みファイルを読み、読み取りが止まるとロックを無期限に持っていた。ロックの下で読むのは修復と割り込ませないため（行の読み直しだけでは同じパス・同じ sha256 の書き戻しを見分けられない）なので保ち、`asyncio.wait_for` で `VAD_RECHECK_TIMEOUT_S`（10 秒）に打ち切る。打ち切ったら missing にせず、ロックを手放してから `JobTimeoutError`（TIMEOUT で再試行）。Phase 2・3 の両方の handlers に当てた。新規 1 件（Phase 2 の `test_jobs.py`。Phase 3 の展開でも通る）。
  - **Sweeper の要約の種別名（基本設計 §9.3）**：`summarize_meeting` → `synthesize_minutes`。
  - **RP-02・RP-06（security-checklist）**：RP-02 は `git grep -lE` で版とパスだけを出し、値は端末・ジョブの出力に出さない（見るなら `umask 077` の一時ファイルに書いて消す。gitleaks なら `--redact`）。アーカイブの走査も同じ扱い。RP-06 は値を引用符で閉じた 16 文字以上の文字列として拾う（記号を含む値も）。`-l` で値を出さない。macOS の grep で 8 形＋記号入り 2 形が当たり、短い値・関数呼び出し・連結が当たらず、現状 0 件を確認。
- 2026-11-30（3 回目。レビュー指摘 5 件・コミット済み）：5 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。回帰テストは修正前のコードに戻した展開先で Red を確認した（client 1 件・server 2 関数 = 5 ケース。ローカルパスの対照 1 関数 4 ケースは修正前も通る）。`scripts/verify-design-docs.sh all` は通過（p2s 260・p3s 404・phase2 client 645・phase3 client 680）。`npm run typecheck && npm test` も通過（498）。
  - **load() の creatingNotes を戻す順序（client §10 `load`）**：印は `!res.ok` の分岐でだけ戻していたので、退避先を読む間の書き込み（onError の中の編集・読み込み中の編集）は印の無い下書きで印の付いた下書きを上書きし、読み込み中に編集が入った経路（changedWhileLoading）は印を戻さないまま返っていた。下書きを決めた直後（退避先を読む前。carry なら最初の await の前）に戻し、下ろすのは従来どおりサーバーの状態が分かったときだけ。回帰 1 件。Phase 3 client に `load()` の写しは無い。
  - **翌週末（server §19.4 `_WEEK_END_JA`）**：週の修飾に「翌週」を足した。「翌週末」が「週末」に縮み、quote の「週末」で通っていた。新規 1 関数（8 ケース）。後続フェーズに写しは無い。
  - **MINUTES_DATA_DIR の UNC パス（server §5 `settings_from_env`・§22 `main`）**：UNC パス・URL を `NetworkDataDirError` で拒否し、`main` が終了コード 2 で返す（serve・doctor・token のどれもロック・ACL・トークンに触れない）。拡張長のローカルのドライブ（`\\?\C:\`）は通す。割り当てたネットワークドライブ（`Z:`）は文字列から見分けられないので対象外と明記。新規 2 関数（拒否 4 ケース・対照 4 ケース）。Phase 3 server の `config.py`・`__main__.py` にも同じ変更を当てた。
  - **Sweeper の古い版の要約（基本設計 §9.3）**：詳細設計 server の `sweep_once` は既に回数切れの判定の前に古い版の要約を戻していた。基本設計の表を追従させた。
  - **AU-05**：合格基準を「最上位のキーがちょうど `status` と `service`」にし、`capabilities` が無いことも残した。
- 2026-11-30（2 回目。レビュー指摘 7 件・コミット済み）：6 件を有効として対応、1 件スキップ。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規の回帰テストはすべて修正前の設計書で展開して Red を確認した（client 2 件・server 3 関数 = 7 ケース）。
  - **保存の登録の順序（client §10 `save`）**：`this.inflight = this.doSave()` は doSave の同期部分（`set({ sync: "saving" })` の onChange）が終わってから登録するので、その onChange の中の `dispose()` は送信中の PUT を待たずに返っていた。先に完了待ちの Promise を `inflight` に入れてから doSave を呼ぶ。回帰 1 件。Phase 3 client に写しは無い。
  - **作成の PUT 前の creatingNotes（client §10 `doSave`）**：編集の下書きは印を立てる前に書くので、最初のノートの PUT が届いたか分からないまま編集が無ければ、読み込み直したインスタンスは印を戻せなかった。印を立てたとき、PUT を送る前に今の内容の下書きを印付きで書き（鎖に並べて完了を待つ）、onChange の中の編集の書き込みはその後ろに並ぶ。回帰 1 件。既存テスト 1 件の書き込み列の期待値に印の書き込み（`["a"]`）を 1 つ足した。
  - **subprocess の引数の UNC パス（server §23.2 `test_imports.py`）**：argv[0] だけを照合していたので、`subprocess.run([icacls, '\\\\host\\share', ...])`（SMB で外へ接続）が通った。argv[1:] の文字列の定数（f-string の定数部分を含む）の値に `\\`・`//`・`://` があれば違反にする（`SUBPROCESS_NETWORK_LOCATION`）。実行時の値は検査の外と明記。新規 1 関数（5 ケース + ローカルパスの対照）。既存テスト 1 件の引数を URL から `--version` に替えた（import の違反だけを出す意図を保つ）。§3 の表と SE-02 にも書いた。Phase 3 server は `test_imports.py` を載せ直していない。
  - **年と月の番号の付いた週（server §19.4 `_REL_YEAR_JA`・新設 `_NUM_WEEK_JA`）**：「2027年11月第2週金曜」「11月第2週金曜」「来年第2週金曜」が「金曜」（または「来年」+「金曜」）に縮み、quote の「金曜」で通っていた。`_REL_YEAR_JA` の週の前の月を任意にし、絶対の年（元号を含む）・月の付いた番号の週と後ろの曜日を `_NUM_WEEK_JA` で 1 つの表現にした（`_ATTACHED_TIME_EN` にも足した）。新規 1 関数（7 ケース）。後続フェーズに写しは無い。
  - **翌週（server §19.4 `_DAY_JA`）**：週の修飾に「翌週」を足した。新規 1 関数（3 ケース：「金曜」だけの quote は不可、「翌週金曜」は可、修飾の無い「金曜」は従来どおり可）。
  - **SE-07 の mDNS**：DNS の抽出を `port 53 or udp port 5353` にし、tcpdump が mDNS の問い合わせに付ける `(QM)`・`(QU)` も grep で許した。(a) の照合は名前を最後の列から取る（`split()[-1]`）。mDNS は PID で切り分けられず LAN の他の機器の問い合わせも入るので、名前で (a)〜(c) に入れ、説明のつかない名前は「確定しない」としてやり直す（既存の規則のまま）。
  - **スキップ：Phase 3 の `lease_job_fair` の判定（§10 `run_once`）**：`allowed_types()` は `db.write()`（asyncio.Lock と BEGIN IMMEDIATE）の中で評価され、lease の UPDATE との間に await が無い。実行枠・見放した数もイベントループの上でしか変わらないので、判定が古くなる経路は無い。誤読を防ぐコメントだけ足した（`BEGIN` の文字列は `test_begin_only_in_connection` に当たるので書かない）。
- 2026-11-30（レビュー指摘 3 件・コミット済み）：3 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。回帰テスト 3 件（client 1・server 2 関数）は修正前の実装に戻して展開し、Red を確認した（新規のみが失敗：p2s 2・p3s 2・client 1）。
  - **作り直しをまたぐ creatingNotes（client §10 `Draft`・`setDraft`・`dispose`・`load`・§15.1 W13）**：前回の残課題。`Draft` に任意の `creatingNotes` を足し、立っている間に書く未送信の下書き（`setDraft` と `dispose()` の carry）に付ける（`creatingMark()`）。`load()` がサーバーに届かなければ、未送信の下書き（carry を含む）の印から `creatingNotes` を戻す。届けば revision で分かるので戻さない。下書きに載せたのは、書き込みが成功していると `dispose()` は `null` を返し、carry だけでは IndexedDB 経由の引き継ぎ（とリロード）を覆えないため。インターフェースの変更：`Draft.creatingNotes?: boolean`（任意で、旧ビルドの下書きはそのまま読める）。Phase 3 client に写しは無い。
  - **来年11月第2週（server §19.4 `_REL_YEAR_JA`）**：月の後ろの `第\d{1,2}週`（後ろの曜日も）を 1 つの表現にした。「来年11月第2週」が「来年11月」に縮み、quote の「来年11月第3週」で通っていた。新規 1 関数（9 ケース）。後続フェーズに写しは無い。
  - **付いた英語の時刻の語の境目（server §19.4 `_TIME_SUFFIX`）**：`_TIME_EN` の後ろに `(?![a-z])` を付けた。「明日5pmish」から「明日5pm」を切り出し、deadline の「明日5pm」を裏付けていた。後ろの数字は見ない（`_hint_text` は区切りを落とすので「5pm、11月…」は数字が続く。テストで保全）。新規 1 関数（6 ケース）。
- 2026-11-29（5 回目。レビュー指摘 4 件・未コミット）：4 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **届いたか分からない最初のノートの PUT（client §10 `doSave`・`hasUnsentEdits`・`load`・§15.1 W13）**：空でない内容で最初のノートを作る PUT が NETWORK・TIMEOUT・5xx で終わると `creatingNotes` が戻り、その後に空にした編集（revision 0・内容 null）を `importHeldDraft` が確かめずに置き換えていた（サーバーにはノートができているかもしれない）。届いたか分からない失敗では `creatingNotes` を立てたままにし、空に戻した内容の PUT でも引き継ぐ。後の PUT が応答（成功・4xx）を受けるか、`load()` がサーバーの内容を読んで適用したら戻す。回帰 1 件（修正前に Red を確認）。残課題（作り直したインスタンスが印を引き継がない）は 2026-11-30 に解決。Phase 3 client に `NotesStore` の写しは無い。
  - **来月午後5時（server §19.4 `_DEADLINE_HINTS`）**：時期の付かない「今週」「来週」「再来週」「今月」「再来月」「来月」「月末」が時刻を取り込まず、quote の「今月午後5時に確認し、来月に提出」の寄せ集めで deadline の「来月午後5時」が通った。`_REL_PERIOD_JA` に `_TIME_SUFFIX` を付けて 1 つの表現にし、`_ATTACHED_TIME_EN` にも足した（「来月 5pm」の時刻が時刻だけの deadline を裏付けない）。回帰 1 関数（9 ケース。修正前に Red を確認）。後続フェーズに写しは無い。
  - **分離のラベルの対応（Phase 3 server §21 `_align_labels`）**：重なりの大きい組から取る貪欲法で、合計が最大にならないことがあった（A–S1 10 秒・A–S2 9 秒・B–S1 8 秒で、A→S1 だけになり B が新しいラベル）。重なりの合計が最大の 1 対 1 の対応（`_max_weight_matching`。ハンガリアン法）に替え、分かれた・まとまった・相手の無いラベルの扱いを docstring に書いた。ラベルは source ごとに振るので、全体の最大は source ごとの最大と同じ。新規 2 関数（最大の対応の 1 件は修正前に Red を確認。分かれた・まとまった話者の 1 件は貪欲法でも通る挙動の固定）。
  - **RP-02 の reflog**：(2) の内容の走査の例を `git rev-list --all --reflog` にし、reflog だけに残るコミット（`reset`・`--amend`・`rebase` で外したもの、古い stash）も対象と明記した。
- 2026-11-29（4 回目。レビュー指摘 4 件・コミット済み）：4 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`。
  - **読み込み中の dispose（client §10 `load`）**：下書き・退避先を読む間に `dispose()` されても、古いインスタンスが古いトークンで `getNotes` を送っていた。読んだ後・`getNotes` の前にも `disposed` を見て戻る。§15.1 W8 の本文も直した。回帰 1 件（修正前に Red を確認）。Phase 3 client に `load` の写しは無い。
  - **来月第2週金曜（server §19.4 `_MONTH_PERIOD_JA`）**：「来月第2週金曜」が「来月第2週」と「金曜」に分かれ、quote の「来月第2週に確認し、来月第3週金曜に提出」の寄せ集めで通った。第N週の後ろに `_DATE_WEEKDAY_JA` を付けて 1 つの表現にした。回帰 1 件（8 ケース。修正前に Red を確認）。後続フェーズに写しは無い。
  - **分離のキャンセル後の枠（Phase 3 server §21 `handle_diarize` の finally・§2.2 の本文）**：キャンセル後は時間切れの上限が掛からず、見放しにも数えず、枠はスレッドが抜けるまで持つこと、キャンセルの元はサーバーの終了だけでその後プロセスとデーモンスレッドが終わることを明記した（挙動は変えていない）。既存のテストに `diarize_abandoned == 0` を足した（挙動の固定で、Red は無い）。
  - **SE-07 の DNS の対照**：対照の名前を基準と本番で別の一意の名前（`uuidgen` の乱数の名前）にし、(c) で除いていた対照の名前を除かないようにした。本番の対照 `CP` は `expected.txt` に足さず、(b) の出力が `CP` の 1 行だけであることを合格の条件にした。意図した問い合わせは引いた前後の時刻の窓で見分け、窓の外の `CP` の問い合わせは「確定しない」としてやり直す。
- 2026-11-29（3 回目。レビュー指摘 6 件・コミット済み）：6 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-client.md`（DoD の記述のみ）・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **取り込みの最後の確かめ直しと解放（client §10 `importHeldDraft`）**：`restoreIfReplaced` が async で、置き換わっていないときも `await` を挟むので、確かめた後・`finally` で書き込みを放す前にマイクロタスクの編集が入りえた。確かめを同期的にし、戻すときだけ `await` する（置き換わっていなければ確かめから解放まで await しない）。回帰テストは無し：間に入った編集は、修正後は解放の直後の編集になり、どちらも結果は "removed"・下書きは後の編集で、外から見て区別できない（Red にできない）。後続フェーズに `NotesStore` の写しは無い。
  - **来月第2週（server §19.4 `_MONTH_PERIOD_JA`）**：「来月第2週」が「来月」に縮み、quote の「来月第3週」で通った。時期に `第\d{1,2}週` を足した。回帰 1 件（6 ケース。修正前に Red を確認）。後続フェーズに写しは無い。
  - **分離中の STT の DoD（Phase 3 client §10 の DoD 表）**：`test_stt_is_not_leased_while_diarization_runs` は `allowed_types()` を見るだけなので、「単体」とし、Runner を通した lease は未テストに移した。
  - **012 の退避の途中で残った meeting.json（Phase 3 server §4 `_legacy_parts`）**：DB に行の無い会議の source を作業場所へ移した後・`meeting.json` を移す前に落ちると、再実行で旧階層と見分けられず `meeting.json` が取り残された。作業場所に同じ会議の source が退避済みなら旧階層とみなす（引数 `staged_dir` を追加。呼び出しは 1 か所）。回帰 1 件（印の有無の 2 ケース。修正前に Red を確認）。
  - **確認項目書**：SE-07 (3) に loopback の TCP 以外（UDP のデータグラム）の宛先と、受けたプロセスの外向きの記録の突き合わせを足した。BR-01 に `phase1.py`（P2 は `api/app.py` の `DEV_ORIGIN`）の設定の確認と、別のポート・許可したオリジンを接頭辞に持つホスト名の拒否の確認、許可したオリジンの対照を足した。
- 2026-11-29（2 回目。レビュー指摘 7 件・コミット済み）：7 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`（参照のみ）・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。コードの 5 件は回帰テストを先に書き、HEAD の実装に差し替えた展開先で Red を確認した。
  - **一覧の通知の後の確かめ直し（client §10 `importHeldDraft`）**：項目を消した後の `set()` の `onChange` の中の編集は、待たせた書き込みが取り込んだ内容の唯一の写しを上書きした。通知の後にもう一度 `holdsImported` を見て、置き換わっていれば `restoreHeld` してから書き込みを放す。回帰 1 件。
  - **重なった取り込みの決着待ち（client §10 `heldSettling`）**：1 つの Promise だけを持つので、同じ内容の 2 項目を続けて取り込むと、後から決着待ちに入った取り込みの決着で null に戻り、先の取り込みが消して戻す前の書き込みを通した。未決着の取り込みの集合にし、`writeDraft` の run と `dispose()` は全部の決着を待つ。`pendingRestore` の扱いは変えていない（1 件のまま）。回帰 1 件（最初の版は実際の順序を再現できず旧コードでも通ったため、順序を記録して作り直した）。Phase 3 client に写しは無い。
  - **初旬（server §19.4 `_MONTH_PERIOD_JA`・`_REL_YEAR_JA`・単独の時期）**：「来月初旬」が「来月」に縮み、quote の「来月中に」で通った。回帰 1 件（7 ケース）。後続フェーズに写しは無い。
  - **実行ファイルの検索の書き換え（server §23.2 `_lookup_offenders`）**：`shutil.which = ...`・`setattr`・`import x as shutil`・`str` の再定義・`PATH`/`PATHEXT`/`SystemRoot` の書き換え・キーを読めない `os.environ` の書き込み・`os.putenv` を違反にした。他の環境変数の定数のキーへの代入（Phase 3 の `HF_HUB_OFFLINE`）は通す。回帰 13 ケース＋対照 1 件。
  - **§19 の参照（基本設計 Phase 2 §表 3a）**：`_check_evidence`・`_supported_by` の参照を server §11 から §19.4 へ直した。
  - **DB に無い旧階層の会議（Phase 3 §4 `_migrate_012_move_recordings`・§2.5）**：復元した DB に行の無い会議の `recordings/{会議 ID}/` が旧階層のまま残り、直後の rebuild が利用者と会議として読んだ。印の有無を問わず、ファイルの形（`recordings/D/{mic|system}/` の直下の 6 桁の連番の音声）で見つけ、その部分と `meeting.json` だけを退避して統合する。所有者は DB の行があればその `local_user_id`、無ければ `LEGACY_OWNER = "local"`（旧階層を書く Phase 1・2 は利用者を作らない）。Chunk の無い旧階層の会議は対象外（既知の制限として docstring に記載）。回帰 1 件（印なし・印ありの 2 ケース）。
  - **確認項目書**：RP-02 の (4) で、上限つきで展開した各メンバー（入れ子を含む）を音声の署名に加えて (2) と同じ秘密の走査でも調べる。
- 2026-11-29（レビュー指摘 9 件・コミット済み）：9 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase1.md`（本文のみ）・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。コードの 6 件は回帰テストを先に書き、修正を戻した展開先で Red を確認した。
  - **TLS なしの bind（Phase 1 §4.4・Phase 3 §22 `LOOPBACK`）**：Phase 2 は `127.0.0.1` 以外を拒否するのに、Phase 3 は `localhost`・`::1` を TLS なしで通していた。Phase 3 も `127.0.0.1` だけにそろえ、エラー文も直した。`test_serve_refuses_lan_bind_without_tls` を `0.0.0.0`・`localhost`・`::1` の 3 ケースにし、ロックの取得で止める（修正前は `localhost` で本当に起動して止まらなかった）。Red 2 ケース。TL-01・Phase 3 §2.5 の本文も更新。
  - **dispose 後の setDraft の再帰（client §10 `applyDraft`）**：`dispose()` が返した後の編集を知らせる `onError` の中で `setDraft` を呼ぶと、知らせ直しが再帰してスタックが溢れた（修正前は 1559 回）。`reportingDisposedEdit` の間は知らせずに受け付けない。回帰 1 件。`importHeldDraft`・`acceptServer` の同じ形の知らせは指摘の範囲外で、今回は変えていない。
  - **bootstrap の名前の解決（server §23.2 `NETWORK_CALLS`）**：socket を許した `bootstrap.py` の `socket.gethostbyname(...)` などは DNS の問い合わせが外へ出るのに数えなかった。`getaddrinfo`・`getnameinfo`・`gethostbyname(_ex)`・`gethostbyaddr`・`getfqdn` を足した（`create_server` は数えない）。回帰 1 件。SE-02 も更新。
  - **last friday（server §19.4 `_EN_DAY`・`_EN_UNPAIRED_QUALIFIER`）**：deadline の「last friday」が quote の「friday」で通った。「last + 曜日」を 1 つの表現にし、組にならない「last week」などは句として求める。回帰 1 件（7 ケース）。
  - **来月20日金曜（server §19.4 `_DEADLINE_HINTS`）**：相対の月と日の後ろの曜日を別の表現として切り出し、別の句の寄せ集めで通った。`_DATE_WEEKDAY_JA` を付けて 1 つの表現にした。回帰 1 件（6 ケース）。
  - **FLAC のチャンネル数（Phase 3 §16 `FlacCodec.decode`）**：多チャンネルの FLAC をチャンネル数ぶん確保してから先頭だけを使っていた。`SoundFile` でチャンネル数とサンプルレートを先に見て、モノラル以外は復号の前に `ValueError`。回帰 1 件。
  - **確認項目書**：RP-02 に (3) 全履歴の全版の blob の音声の署名の走査（ファイル名を問わず、消したファイルも）を足し、(4) アーカイブは上限つきの展開（標準出力か保護した一時ディレクトリ）で先頭のバイトを見て、調べられないメンバーは判定保留にした。AU-04 に P3 のルートを足し、P3 server に全ルートの 401 のテスト `test_every_protected_route_rejects_missing_and_invalid_token`（単一・複数利用者。修正前から通るテストで、回帰ではない）を足した。
- 2026-11-28（レビュー指摘 9 件・未コミット）：9 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。コードの 6 件は回帰テストを先に書き、修正前の設計書を展開して Red を確認した（新規・追加ケースのみが失敗：p2s 6・p3s 7・client 3）。
  - **最初のノートの PUT 中に空にした編集（client §10 `hasUnsentEdits`）**：revision 0 で空でない内容の PUT が送信中に内容を null に戻すと、未送信の編集なしと判定して確認なしで取り込みが置き換えた（届いた PUT がサーバーに内容を置き、空にした編集は失われる）。`doSave` が `creatingNotes` を PUT の応答まで立て、その間は revision 0 の null も未送信として扱う。回帰 1 件。
  - **通常の書き込みの失敗の書き直し（client §10 `writeDraft`）**：書き直しは onError の中で持った編集だけで、onError の外の編集の書き込みが失敗すると、次の編集か `dispose()` まで IndexedDB に無いままだった。`"write"` の失敗でも回数を数え直して onError より前に `scheduleHeldRetry` する（別タブの新しい下書きで書かなかったときは予約しない）。回帰 2 件（書き直しで書ける・上限で止まる）。テストの `buildHeldEdit` に `editOnError` の引数を足した。
  - **束縛し直した名前の connect（server §23.2 `_network_calls`）**：socket を import したモジュールで `import sqlite3` の名前を `sqlite3 = socket.socket()` で束縛し直すと `.connect` を数えなかった。除くのは import 以外の束縛（`_non_import_bindings`）も socket の別名としての import も無い名前だけ。回帰 3 ケース。
  - **import したコマンドの変数（server §23.2 `_subprocess_offenders`）**：`from x import curl as icacls` など、`SUBPROCESS_BINDINGS` の名前を import で束縛すると通った。import の束縛と `from x import *` を違反にする。回帰 5 ケース（`smi` は別関数）。Phase 3 は `test_imports.py` を載せ直していないので写しは無い（Phase 2 の検査が p3s でも走る）。SE-02 も更新。
  - **分離の時間切れ（Phase 3 §3 の表）**：「タイムアウトは設けない」を §2.2・`handle_diarize` の上限（タイムライン × 実行デバイスの係数、下限 600 秒、`TIMEOUT` で merge へ）に合わせた。
  - **012 の当て直し（Phase 3 §4 `_migrate_012_move_recordings`）**：012 を適用済みの録音の階層に、012 より前のバックアップを復元して 012 を当て直すと、会議 ID `local` の「旧ディレクトリ」として利用者の階層 `recordings/local/` を退避し、他の会議の録音ごと入れ子にした。移し終えたら記録のコミット前に `{dataDir}/.recordings-012`（`MIGRATE_012_DONE`）を置き、あれば退避を飛ばして `local_path` だけを書き換える。回帰 1 件。§2.5 の本文と `usable_backup` の docstring も直した。
  - **確認項目書**：SE-07 の (2)・(3) は接続の向きを最初の SYN で決め、相手が `43117` へ始めた接続の応答を外部送信・想定外の loopback に数えない（IPv6 は表示の `Flags [S]` で見分ける）。EG-05 は `object-src` が `default-src 'self'` に代わりを求めることを書き、`'none'` を足すかは未決のまま。TL-01 は特定の IPv4・IPv6・ホスト名の拒否（ロックとトークンの前）と `--tls` の対照を確かめる手順にし、P3 server に対照のテスト `test_serve_accepts_lan_bind_with_tls`（4 ケース。修正前から通る対照）を足した。
- 2026-11-26（2 回目。利用者判断 2 件・コミット済み）：
  - **T-bind（完了）**：Phase 2 server の `_cmd_serve` は `127.0.0.1` 以外の `--bind` を、ロック・トークンに触る前に終了コード 2 で拒否する。Phase 1 §4.4 の本文と SE-01 も合わせた。回帰テスト 5 ケースは修正前の Red を確認（Phase 3 は以前から拒否）。製品コードは無変更。
  - **作り直した merge の回数切れ（確定）**：現行のまま、自動では作り直さない。文書は前回の対応で記載済み。
- 2026-11-26（レビュー指摘 7 件・コミット済み）：7 件とも有効として対応。変更は `docs/` の 5 ファイルと本ファイル。製品コードは無変更。コードの 4 件は回帰テストの Red を確認した。残り 3 件は文書だけ。
  - **`dispose()`（client §10）**：取り込みの項目を消して戻すまでの決着（`heldSettling`）も待つ。
  - **要約の完了の配信（server §13・Phase 3 §9 `_execute`）**：コミット済みの要約は Sweeper が拾わないので、`finish_job` が失敗しても読み直した行の `job`・`meeting_status` を流してから失敗を送出する。
  - **見放した枠を待つ分離（Phase 3 §9・§21）**：1 件ずつ lease して `TIMEOUT` の `failed` にし、話者分離なしで merge へ進む。枠を待っている間に見放されたときも諦める。lease の直後に枠が空き STT が走っていれば `pending` に戻す。
  - **分離の時間切れの長さ（Phase 3 §21）**：source ごとのタイムライン（間の無音を含む）の合計。
  - **作り直した merge の回数切れ（文書。判断）**：現行どおり自動では作り直さず、merge の再試行か後の merge まで staged で待つ、と両フェーズに明記した。
  - **RP-02・基本設計 §9.2 の lease の SQL（文書）**。
- 2026-11-25（レビュー指摘 5 件・コミット済み）：5 件とも有効として対応。変更は `docs/` の 5 ファイルと本ファイル。製品コードは無変更。回帰テストは修正前の Red を確認した。
  - **作り直しをまたぐ戻せなかった退避分（client §10）**：`load(carry)` は自分のタブの下書き（取り込んだ内容）を退避せずに上書きするので、`pendingRestore` が作り直しで消えると内容を失った。`dispose()` の戻り値を `DraftCarry`（`Draft` に省略可能な `pendingRestore`）にして引き継ぎ、`load()` は carry を書く前に受け取る。下書きには書かない。戻した項目は作り直した後の一覧にも出す。
  - **書かずに持った編集の書き直し（client §10）**：`deps.setTimer` で 1 秒・5 秒・30 秒の最大 3 回。書くのは発火時点の `unwrittenDraft`。失敗しても `onError` を呼ばない。書けたとき・`dispose()` で予約を消す。
  - **subprocess（server §23.2）**：import を許したモジュールでも `whoami.exe`・`icacls.exe`・`nvidia-smi` 以外の起動を違反にする（`_subprocess_offenders`）。SE-02 も更新。
  - **時間切れの係数（Phase 2 / 3 server・基本設計）**：区分ではなく実行デバイスで選ぶ。`_stt_timeout_s` は実在せず、`handle_transcribe` の式を両フェーズで直した。`DiarizationProvider` に `device` を足した。
  - **SE-01**：特定の非 loopback アドレスの拒否も確認する。**残り**：Phase 2 server の `_cmd_serve` は警告だけで拒否しないので、設計の修正が要る（今回は確認項目の更新だけ）。
- 2026-11-19（3 回目。Phase 2 client / server / 基本設計・Phase 3 server のレビュー指摘 7 件・コミット済み）：7 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **戻せなかった退避分（client §10 `NotesStore.importHeldDraft`・`writeDraft`）**：判定の後に入った編集の書き込みは、消した後・戻す前にこのタブの下書き（取り込んだ内容）を上書きするので、`restoreHeld` が失敗すると取り込んだ内容は IndexedDB のどこにも残らなかった。消す判定から戻すまでの間（`heldSettling`）、後の書き込みは書き始めずに待つ。戻せなければ `pendingRestore` に残し、次の書き込みが上書きする前に戻し直す（戻せなければその書き込みは失敗として書かず onError へ）。private の `restoreHeld` は reject するようにした（公開インターフェースは無変更）。回帰「消した項目を戻せなければ、後の編集の書き込みは取り込んだ下書きを上書きせず、戻せた後に書く」（修正前に Red）。
  - **UDP の sendto（server §23.2 `NETWORK_CALLS`・SE-02）**：socket を許した `bootstrap.py` で UDP のソケットを作れば `connect` を通らずに外へ送れた。`sendto`・`sendmsg` を足した。回帰 `test_network_calls_detects_datagram_send_in_allowed_socket_module`（修正前に Red）。
  - **結果の書き込みの fence（基本設計 §9.3）**：本文が `status = 'processing'` だけを通すと書いていたが、詳細設計の `lease_is_current` は `IN ('leased','processing')`。本文を詳細設計に合わせた（`lease_owner`・`attempts` の検査は維持）。
  - **固まった話者分離（Phase 3 §21 `handle_diarize`・§9 `allowed_types`・`_on_failure`・§7 `Thresholds`/`AppContext`）**：heartbeat が lease を延ばすので、生きたまま返らない分離は検出できず、枠も STT も止まり続けた。待つ時間に上限（全 Chunk の長さ × 係数、下限 600 秒。`diarize_timeout_*`）を設け、超えたらスレッドを見放す：ジョブは再試行せず `failed`（`TIMEOUT`）で merge へ、枠はスレッドが抜けるまで持ち、見放したスレッドは STT・要約の排他で数えない（`diarize_abandoned`）。`asyncio.to_thread` の既定の executor はインタープリタの終了時に join され、固まると再起動もできないので、デーモンスレッド（`_start_diarize_thread`）に替えた。回帰 `test_hung_diarize_times_out_and_keeps_the_slot_until_its_thread_exits`（修正前に Red）。係数は仮の値で、§24 の実機確認で見直す。
  - **分離の lease の予約（Phase 3 §9 `allowed_types`）**：STT を止めても `vad_chunk`（優先度 50）が絶えず届くと分離（150）が lease されなかった。STT が抜けていて分離を始められるなら、次の 1 件を分離だけにする。待ちの上限（分離：STT の時間切れ＋空いた Runner の次の lease、STT：待つ分離ごとに分離の時間切れ）を本文に書いた。回帰 `test_ready_diarize_is_leased_before_a_replenished_vad_queue`（修正前に Red）。
  - **バックアップのスキーマ（Phase 3 §17 `usable_backup`）**：`integrity_check` は表の無い DB や別のアプリの DB も通した。`schema_version` が 1 以上・`LATEST_SCHEMA_VERSION`（12。`migrations_phase3.py` に新設）以下であることも確かめ、満たさなければ 1 つ古いものへ下がる（読み取り専用で開く）。`test_restore_skips_broken_backup` に表の無い DB と新しすぎる版を足した（修正前に Red）。
  - **不正な終了時刻の控え（Phase 3 §18 `_snapshot_finalized`）**：終了時刻が不正な値でも `finalized` にしていた。確定 API は終了時刻を検証してから控えを書くので不正な値は壊れた印として、有効な epoch 値のときだけ確定とみなす（`recording` に戻す）。`test_rebuild_drops_malformed_end_time` の期待を `recording` に変えた（修正前に Red）。§2.4 と §20 の本文も直した。
  - 確認：`scripts/verify-design-docs.sh server` で Phase 2 server 194 件・Phase 3 server 315 件（pyflakes 通過）、`client` で Phase 2 client 32 ファイル 627 件・Phase 3 client 36 ファイル 662 件がすべて通過。Red は展開したコピーで修正を戻して確かめた。`npm run typecheck` と `npm test`（24 ファイル / 498 件）も通過。
- 2026-11-19（2 回目。Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件・コミット済み fc0db47 まで）：7 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。
  - **取り込みの判定後の編集（client §10 `NotesStore.importHeldDraft`）**：`consumeHeld` の判定（`matches`）が true を返した後・トランザクションの完了の通知までに入った編集は判定で止められず、退避分を消した後にその編集がこのタブの下書きを上書きして、取り込んだ内容がどこにも残らなかった。完了の後に `holdsImported` を確かめ直し、取り込んだ内容がもう今の内容でなければ項目を退避先へ戻す（新しい `DraftStore.restoreHeld(holdKey, value, place)`。1 つの readwrite トランザクションで、別タブがその間に同じ項目を書き直していれば `vacantHoldId` で空いている項目へ置き、一覧の項目もそこへ移す。失敗は onError へ）。**インターフェースの変更**：`DraftStore` に `restoreHeld` を足した（`IdbDraftStore`・テストの fake も実装）。回帰 2 件（元の項目へ戻す・別タブが書き直した項目は上書きせず `tab-B:1` へ戻す）、`IdbDraftStore.restoreHeld` の単体テスト 1 件（新しい API のテストで、回帰ではない）。W13 の配線表も直した。
  - **Runner の merge の失敗のイベント（server §9 `_on_failure`・Phase 3 の写し）**：failed で確定した merge を `on_job_failed`（`rerun_merge_for_staged`）が消して作り直すと、コミット後の `_publish_job(job.id)` が行を引けず、失敗のイベントが流れなかった。`on_job_failed` の前に行を控え、消えていれば控えを流す（完了時と同じ `removed=`。failed → 作り直した merge の順は変えない）。Sweeper は `RETURNING` の行を流すので元から流れていた。回帰 `test_failed_merge_replaced_for_staged_retry_still_publishes_its_failure`。
  - **英語の曜日と 24 時間制の時刻（server §20 `_EN_DAY_TIME`）**：曜日の後ろに 12 時間制しか付けなかったので、「friday 17:00」が「friday」と「17:00」に分かれ、quote の「Friday 9:00 … Monday 17:00」の寄せ集めで通った。時刻を `(?:{_TIME_EN}|\d{1,2}:\d{2})` にした。`test_english_time_must_match_the_quote` に 4 件（修正前に Red になるのは寄せ集めの 1 件。他の 3 件は修正前から成り立つガード）。基本設計 §12.5 段 5 も直した。修正後は quote の「Friday 17:00」が時刻だけの deadline「17:00」を裏付けない（「5pm」と同じ扱い）。
  - **コミット済みの要約（server §8 `repo.mark_job_committed`・§20 `handle_summary`・Phase 3 の写し）**：要約をコミットした後・`finish_job` の前にワーカーが落ち、その後に transcript の版が進むと、`list_expired_stale_summaries` が古い版の試行として戻し、要約を自動で作り直した（§12.7 は利用者の操作に限る）。行にコミット済みを示す値が無く、クエリだけでは区別できないので、`handle_summary` が要約と同じトランザクションでジョブを `completed` にする（lease は外さず、続く Runner の `finish_job` が所要時間とモデル名を記録して外す）。Sweeper の 3 つの規則はどれも `leased` / `processing` だけを見るので、版が同じ・回数切れのときも回収しない。新規 `test_committed_summary_is_not_requeued_when_transcript_advanced_before_lease_expired`、既存の `test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired` は「回収して failed」から「回収せず completed」に変えた（どちらも修正前に Red）。基本設計 §9.1 の状態遷移図と §12.7、`on_summary_failed` の docstring も直した。
  - **読めない meeting.json（Phase 3 §18 `_restored_status`）**：控えが読めない会議を `finalized` にしていたので、まだ送信中のブラウザの Chunk の PUT を 409 で断った（`_snapshot_finalized` は読めない控えを確定の根拠にしないのに、新規の行の経路だけ確定扱いだった）。`_snapshot_finalized` と同じ判定にそろえ、読めなければ `recording` にする。既存の `test_rebuild_tolerates_snapshot_that_is_not_an_object` の期待を `recording` に変えた（修正前に Red）。§2.4・§18 本文に既知の制限（ブラウザが確定を終えていた会議は `recording` のまま止まる）を書き、次の作業に積んだ。
  - **確認項目書 AU-02**：最後の権限（stat）だけでなく作成時の権限も確かめる手順にした（`os.open` と `os.mkdir` を包んで mode を記録し、0o600 / 0o700 を assert）。事前評価：トークンは実装済み、データディレクトリは不足（`phase1.py` は mode を渡さずに `mkdir` してから `chmod`）。コードの修正は次の作業に積んだ。
  - **確認項目書 SE-07**：基準の記録と本番の両方に出た名前は、サーバーが引かなかった証拠にならない。重なった名前を出す照合 (c)（対照の名前は除く）を足し、出たら静かな状態で取り直し、消えない名前はその名前について「確定しない」とする。合格条件 (6) を「(b) と (c) がどちらも出さない」にした。
  - 確認：`scripts/verify-design-docs.sh server` で Phase 2 server 193 件・Phase 3 server 312 件（pyflakes 通過）、`client` で Phase 2 client 32 ファイル 626 件・Phase 3 client 36 ファイル 661 件がすべて通過。Red は展開したコピーで修正を戻して確かめた。`npm run typecheck` と `npm test`（24 ファイル / 498 件）も通過。
- 2026-11-19（Phase 2 client / server / 基本設計・Phase 3 server・セキュリティ確認項目書・PROGRESS のレビュー指摘 10 件・コミット済み a8a742b まで）：10 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase2.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **下書きの書き込み失敗の連鎖（client §10 `NotesStore.writeDraft`・`applyDraft`）**：書き込みが失敗し続けると、onError の中の `setDraft` が書き込みを並べ、それも失敗して onError … と際限なく続いた（修正前の新テストはワーカーがメモリを使い切って落ちた）。失敗を知らせている間の状態 `reportingWriteFailure`（`"first"` / `"retry"`）を持ち、前の失敗の onError の中で並んだ書き込みも失敗したら、その onError の中の編集は IndexedDB に書かず、鎖に並べて `unwrittenDraft` に持つだけにする（`writeDraft(draft, hold)`。鎖に並べるのは、先に並んだ書き込みの成否が後の編集を消さないため）。書き直しは 1 回まで、`dispose()` は最新の編集を返し、onError の外の後の編集は書ける。最初の失敗の onError の中の編集は従来どおり書く（既存の入れ子のテストを保つ）。回帰 2 件（書き直しは 1 回・後の編集は書ける／作り直すと最新の編集を引き継ぐ）。
  - **socket の connect（server §23.2 `_network_calls`）**：`connect` を数えなかったので、`socket` を許した `bootstrap.py` の `socket.socket().connect` が検査をすり抜けた。`socket`・`_socket` を import したモジュールでだけ `.connect` を数え、受け手が他の import した名前（`sqlite3.connect`・`connection.connect`）なら数えない。回帰 `test_network_calls_detects_socket_connect`。確認項目書 SE-02 にも書いた。
  - **相対の年と時刻（server §20 `_REL_YEAR_JA`・`_ATTACHED_TIME_EN`）**：相対の年に `_TIME_SUFFIX` を付けず、quote の別の年の時刻と「来年度末」を寄せ集めて「来年度末午後5時」を裏付けた。他の相対の表現と同じく時刻まで 1 つの表現にし、英語の時刻も `_ATTACHED_TIME_EN` に足した。回帰は既存の `test_deadline_standalone_relative_year_must_match_the_quote` に 4 件。
  - **基本 DDL（基本設計 §8.6）**：`staged_segments` の `...` を詳細設計と同じ列の一覧にした。
  - **バックアップの間隔（Phase 3 §2.4）**：「最長 24 時間分」を、判定が 1 時間ごとなので最長でほぼ 25 時間、失敗が続けばさらに延びる、に直した（本ファイルの残課題の記述も）。
  - **分離の OSError（Phase 3 §11 `_load_and_diarize`）**：`read_chunk_pcm` の OSError で分離全体が失敗した。`(InvalidWavError, OSError)` で飛ばして続ける。回帰 `test_diarize_skips_chunk_that_raises_oserror`。
  - **meeting.json の上限（Phase 3 §18 `_load_snapshot`）**：全量を読んでいた。`MAX_SNAPSHOT_BYTES`（4 MiB。最長の会議でも 300 KB ほど）+ 1 バイトで読むのを止め、超えれば控えなしとして復元する。テスト 2 件（超える・ちょうど）。修正前の失敗は定数が無いことによるもので、挙動の Red は確かめていない。
  - **確認項目書 SE-07**：DNS の名前の抜き出しを問い合わせの種類を問わない形（`[A-Za-z0-9]+\? `）にした（`dns.txt`・`expected.txt` とも同じコマンド）。パケットの記録もサーバーの起動前に始め、順序（eslogger → パケット → サーバー起動 → 操作 → 60 秒 → パケット停止 → eslogger 停止）を明記した。実測は未。
  - **PROGRESS の手動 STT の残課題**：`handle_transcribe` が staged に置くのは `completed` のときだけ、を、merge の実行中なら `completed` でなくても置く、に直した。
  - 確認：`scripts/verify-design-docs.sh all` で Phase 2 server 191 件・Phase 3 server 310 件（pyflakes 通過）・Phase 2 client 32 ファイル 623 件・Phase 3 client 36 ファイル 658 件がすべて通過。`npm run typecheck` と `npm test`（24 ファイル / 498 件）も通過。
- 2026-11-18（8 回目。Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 6 件・未コミット）：6 件とも有効として対応（スキップなし。rebuild の「逐次の復号」は `AudioCodec.decode` がバイト列全体を取るので、読む量と復号の長さの上限で代えた）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 4 関数（Phase 2 server 2・Phase 3 server 2。パラメータ込みで 7 件）は修正前の設計書を展開して Red を確認した（Sweeper の「版が同じ」と期限の通る側は保全）。既存テスト 2 件（向け直しの読み取りの失敗・1 回読み）は差し替え先を `Path.read_bytes` から `Path.open` に直した。`scripts/verify-design-docs.sh server` は p2s 190 件・p3s 306 件が通過。インターフェースの変更：`processing_jobs` に `input_transcript_version INTEGER` 列を追加（Phase 2 のマイグレーション 4・基本設計 §8.5・Phase 3 の M010 の作り直し。`Job` モデルには足さない）、`repo.record_input_transcript_version`・`repo.list_expired_stale_summaries` を追加、`lease_job`・`repo_phase3.lease_job_fair` がこの列を消す、`storage/rebuild.py` に `REBUILD_MAX_CHUNK_SAMPLES`（30 秒の Chunk の 10 倍）と `_read_chunk_file` を追加。
  - **単独の相対の年（server §20 `_REL_YEAR_JA`）**：「来年」だけの deadline は期限の表現にならず `_phrase_in` の部分一致で比べ、quote の「再来年」が裏付けた。月日の無い相対の年を、後ろの月・年度・時期（「来年11月」「来年度末」「来年の末」「来年春」「来年度上期」）と 1 つの表現にする（年だけにすると「来年11月」が「来年」に縮み「来年3月」が通る）。`_phrase_in` は変えていない（この表現は表現の集合で比べる）。挙動の変化：quote の「来年11月20日」は deadline の「来年」「来年11月」を裏付けなくなった（年の無い月日・相対の月と日と同じ規則）。後ろの時期の語は列挙なので、列挙に無い語（「来年GW」など）は年だけに縮む。基本設計 §12.5 段 5 にも書いた。回帰 `test_deadline_standalone_relative_year_must_match_the_quote`。
  - **合成の途中で落ちた要約（server §8・§14 `sweep_once`・§20 `handle_summary`・基本設計 §12.7・Phase 3 §21 `handle_summary`・M010）**：ワーカーが合成中に落ちると失敗の報告が無く、版が進んでいても Sweeper が回数切れで `failed`（会議も `failed`）にした。`handle_summary` が合成の前に版をジョブの行へ控え、Sweeper が lease を外す前に今の版と比べ、違えば `requeue_job`（試行回数を戻す）。`lease_job` が列を消すので、控える前に落ちた試行は比べず回数を数える（前の試行の版で比べると際限なく戻す）。回帰 `test_sweep_requeues_expired_summary_only_when_transcript_advanced`（進んだ側は Red を確認、同じ版は保全、続けて控える前に落ちた試行が `failed` になることも確かめる）。
  - **基本 DDL（基本設計 §8.6）**：`segment_replacements` に `staged_during_merge TEXT` を足した（詳細設計と同じ定義）。
  - **rebuild の読み取り上限（Phase 3 §18 `_read_chunk_file`）**：`_chunk_from_file` が全量を読んだ。上限（`REBUILD_MAX_CHUNK_SAMPLES` を符号化した最悪の大きさ）+ 1 バイトで読むのを止め、超えれば `skipped_files` に入れて続ける。圧縮ファイルの復号も上限 + 1 サンプルで止める。同じ経路の `_relink_chunk`・`_file_matches_chunk` の読み取りも同じ関数にした。PUT には大きさの上限が無いので、上限（30 秒の Chunk の 10 倍）を超えるファイルを持つ既存の行は、rebuild で壊れた扱い（向け直しの対象・missing）になる。クライアントは 30 秒の Chunk しか送らないので実害は無い想定。回帰 `test_rebuild_skips_recording_larger_than_chunk_limit`（WAV・Fake）。
  - **VAD の OSError（Phase 3 §21 `handle_vad`）**：`read_chunk_pcm` の OSError を捕まえず、修復の確かめ直しと missing を通らなかった。`(InvalidWavError, OSError)` にした。回帰 `test_vad_rechecks_chunk_when_read_raises_os_error`（読み直せれば続ける・読めなければ missing）。Phase 2・3 の `handle_transcribe` も同じ形だが、修復の確かめ直しが無く、一時的な OSError を missing にするより再試行のほうが安全なので変えていない。
  - **確認項目書 SE-07**：DNS の照合を、URL の文字列から作ったホストの一覧だけでなく、記録とは別に先に決めた「期待する問い合わせ」の一覧（サーバーを起動しない同じ条件・同じ長さの基準の記録と対照の名前）とも比べる。一覧に無い名前は説明がつくまで「確定しない」、ホストの一覧に当たれば不合格。照合は各行の最後の語を名前として読む（対照の名前を名前だけの行で足せる）。合格の条件を 6 つにした。実測は未。
- 2026-11-18（7 回目。Phase 2 server・Phase 3 server・セキュリティ確認項目書・PROGRESS のレビュー指摘 6 件・未コミット）：6 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 5 関数（Phase 2 server 1・Phase 3 server 4）と、既存テストの変更 3 件（merge の 2 件の前提を同じミリ秒に・期限に 1 組追加・読み取り失敗の向け直しを 1 回読みに）。新規 4 関数と merge の 2 件は修正前に Red を確認した（FLAC の白色雑音のテストは `max_encoded_bytes` が無いことで Red。上限の値そのものの妥当性は修正後に Green で確かめた）。期限の 1 組は 6 回目の修正で既に通る保全。インターフェースの変更：`segment_replacements` に `staged_during_merge TEXT` 列を追加（未実装の Phase 2 のスキーマ。Phase 3 は作り直さない）、`repo.has_replacements_since` を `repo.has_replacements_staged_during(conn, meeting_id, merge_job_id)` に置き換え、`AudioCodec` に `max_encoded_bytes(max_samples)` を追加（`FakeCodec`・`FlacCodec`）、`storage/rebuild.py` に `_chunk_from_bytes`、`storage/files.py` に `_read_at_most`、`test_imports.py` に `_network_offenders` を切り出し。
  - **merge の作り直しの順序（server §12 `rerun_merge_for_staged`・§3 スキーマ・§8 `stage_replacement`・§14・Phase 3 §8）**：撮り直しと merge の行の前後を `created_at` の大小で決めていたので、同じミリ秒（と時計の巻き戻し）で作り直さなかった。`stage_replacement` が置いた時点で終わっていない merge の id を控え、失敗した merge の id と一致するときだけ作り直す。作り直した行は別の id なので、落ち続けても 1 度で止まる。回帰は既存の 2 テストの前提を「merge の行と撮り直しが同じミリ秒」にして Red を確認。
  - **`_socket` と低水準の接続（server §23.2 `NETWORK_ALLOWED`・`NETWORK_CALLS`）**：`import _socket` が `socket` の規則をすり抜けた。`_socket` をどのモジュールにも許さず、`connect_ex`・`sock_connect`・`sock_sendto` の呼び出しも違反にした（`connect` は `sqlite3.connect` と区別できないので数えない）。回帰 `test_low_level_socket_is_rejected_outside_allowed_modules`（違反の判定を `_network_offenders` に切り出して、一時ファイルに当てる）。SE-02 の記述も合わせた。
  - **向け直しの 1 回読み（Phase 3 §18 `_relink_chunk`）**：検証の読み取りと、大きさ・`sha256_flac` を記録する読み取りが別で、間に置き換わると検証していない内容を記録した。1 回だけ読み、そのバイト列で検証と記録をする（`_chunk_from_bytes`）。回帰 `test_rebuild_relink_records_the_bytes_it_validated`。既存の `test_rebuild_skips_relink_when_alternate_becomes_unreadable` は 2 回目の読み取りの失敗を前提にしていたので、1 回の読み取りの失敗に直した。
  - **圧縮ファイルの読み取り上限（Phase 3 §16 `read_pcm`・codec）**：圧縮ファイルは全量を読み込んでから復号の長さを見ていた。`codec.max_encoded_bytes(max_samples)`（FLAC は verbatim の PCM に 16 サンプルごと 20 バイトの見出しと 1 MiB のメタデータを見込む。ヘッダの長さは使わない）を超えて読まず、超えれば `PcmTooLongError`。WAV も `stat` の比較から同じ読み取り（ヘッダ + PCM まで）に変えた。上限 + 1 サンプルで止める復号と、その長さの検査は残した。回帰 `test_read_pcm_bounds_compressed_file_read_before_decoding`（全量の読み込みと復号を禁じて断ることを確かめる）・`test_flac_worst_case_bound_admits_incompressible_audio`（白色雑音の FLAC が上限に収まる）。
  - **確認項目書 SE-07**：ホストの走査を glob から、`sysconfig` で得た依存の置き場所で存在するディレクトリだけを読むループに変えた（入れていない pyannote などで zsh が止まらない。エラーを隠さない）。一覧が空でなく `huggingface.co` を含むことの確認は残した（zsh で、無い依存を飛ばして一覧が作られることをサンプルで確かめた）。
  - **PROGRESS の次の作業**：期限の区切り（「1/2 19:00」と「1/21 9:00」）の項目を解決済みにした（6 回目の `_hint_text`・`_hint_key`。この組をテストに足して通らないことを確かめた）。
- 2026-11-18（6 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 8 件・コミット済み）：7 件を有効として対応、1 件スキップ。変更は `docs/design-local-phase2-client.md`（コメントのみ）・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 8 関数（Phase 2 server 3・Phase 3 server 5。read_pcm の 1 つは 3 パラメータ）で、実行件数は p2s が 3 件・p3s が 10 件増えた（p3s は Phase 2 の 3 件を Phase 3 の pipeline でも実行）。7 関数は修正前に Red を確認した（分離の残りの上限は、展開先で上限を渡す呼び出しだけを戻して確認）。飢餓の「分離が待っていなければ従来の順」のテストは修正前から Green の保全テスト。書いていないテスト：Phase 2 の Runner `_on_failure` が作り直した merge を流すこと（Sweeper の経路だけを確かめた）。対応表（Phase 2 §23・Phase 3 §23.8）に新しいテストを載せた。インターフェースの変更：`read_pcm`・`read_chunk_pcm`・`AudioCodec.decode`（`FakeCodec`・`FlacCodec`）に `max_samples: int | None = None` を追加（既定値ありで既存の呼び出しは無変更。`read_chunk_pcm` を差し替える Phase 3 テストの spy 2 つは引数を足した）。`PcmTooLongError`（`storage/files.py`）、`repo.has_replacements_since`、`pipeline.rerun_merge_for_staged`（Phase 2・3）、`repo_phase3.has_ready_job` を追加。Phase 2 の Runner `_on_failure` が `on_job_failed` の戻り値を流すようにした。
  - **スラッシュの日付と時刻（server §20 `_hint_text`・`_hint_key`・`_TIME_SUFFIX`）**：`normalize` が区切りを落とし、「2026/12/1 7pm」が「2026/12/17」と読めて quote の 17 日が裏付けた（「12/1 17:00」も「12/11」に切れた）。期限の表現は数字と数字の間の区切りを空白 1 つで残した文字列（`_hint_text`）から deadline・quote の両方で切り出し、`_hint_key` が区切り（空白・読点・「の」）を空白 1 つにそろえる。区切りを書かずに続けた「2026/12/17pm」とは別の表現になる（通さない側）。後のフェーズの載せ直しは無い（`grep -l _SLASH_DATE_END docs/` が Phase 2 server だけ）。回帰 `test_slash_date_keeps_the_separator_before_a_time`。
  - **コミット済み merge の回数切れ（server §12 `on_job_failed`・§13 `_on_failure`・§14・Phase 3 §8）**：merge が書き込みをコミットした後・`finish_job` の前に lease が切れて回数切れになると、その間に staged に置いた撮り直しは、`failed` の行が一意制約で止めて公開されなかった。`on_job_failed` の merge の分岐が、その行より後に置いた入れ替え待ち（`created_at` で比べる）があれば行を消して `ensure_merge_job` で作り直す（vad の分岐と、Chunk の pending・未承認の failed で止める条件はそのまま）。書き込みの前に落ち続ける merge も 1 度は作り直すが、作り直した行は撮り直しより後なので、それも回数切れになれば作らない。回帰 `test_committed_merge_expiring_after_staged_retry_schedules_followup_merge` と、際限なく作らないことの `test_merge_failing_without_commit_is_not_recreated_endlessly`。
  - **rebuild の stat（Phase 3 §18 `rebuild`）**：録音を読んだ後に消えると `f.stat()` の `FileNotFoundError` で rebuild 全体が止まった。`OSError` を捕まえてそのファイルを `skipped_files` に入れて続ける。回帰 `test_rebuild_skips_recording_that_disappears_after_reading`。
  - **分離の読み込み前の上限（Phase 3 §16 `read_pcm`・codec・§21 `read_chunk_pcm`・`_load_and_diarize`）**：上限の検査が復号の後だけで、壊れた・差し替えられた圧縮ファイル 1 つで全量を PCM にした。`_load_and_diarize` は source ごとの残りのサンプル数を渡し、WAV はファイルの大きさで、圧縮ファイルは上限 + 1 サンプルで止めた復号の長さで `PcmTooLongError` にする（`InvalidAudioError` で断る。Chunk を飛ばす `InvalidWavError` とは分けた）。読んだ後の検査は残した。長さの検査は sha256 の照合より前なので、壊れていて上限も超えるファイルは飛ばさずに分離ごと断るようになった（コメントに明記）。回帰 `test_read_pcm_rejects_audio_longer_than_limit_before_decoding_all`（WAV・Fake・FLAC。FLAC は soundfile の `frames` で止まることを実物で確認）と `test_diarize_reads_each_chunk_within_remaining_timeline_budget`。
  - **分離の飢餓（Phase 3 §9 `allowed_types`）**：STT は分離より優先度が高く、ライブ STT が絶えず届くと実行中の STT が 0 にならず、分離が lease されなかった。lease できる分離が待っている間（`repo_phase3.has_ready_job`。再試行の待ち時間中は数えない）は新しい STT を lease せず、実行中の STT が抜けたら分離を lease する。回帰 `test_pending_diarize_is_admitted_despite_a_replenished_live_queue` と保全 `test_stt_keeps_priority_when_no_diarize_is_ready`。引き換えに、分離が待つ間は他の会議の確定 STT も止まる（従来も分離の実行中は止まる）。Phase 3 の `rerun_merge_for_staged` は、分離が待っている・実行中なら merge を作らない（その完了が作る）。分離の行が無く分離が有効なとき、Runner の完了処理は分離から作るがこちらは merge を作る差を既知として明記した。
  - **確認項目書 SE-07**：eslogger を動かすターミナルにフルディスクアクセスを求め、`eslogger.err` が空で `proc.jsonl` にサーバーの PID を子とする fork があることを確かめてから子孫を集める（満たさなければ「確定しない」）。DNS（UDP・TCP の 53 番）を同じ記録から読み、問い合わせの名前を同じディレクトリに書き出して、記録の前に依存のパッケージから抜き出したホストの一覧と照合する（mDNSResponder は PID に足さない）。前提に DNS のキャッシュの消去と、暗号化した DNS を使っていないことを足した。ホストの一覧が空でなく `huggingface.co` を含むこと、記録の間に一覧に無い名前を引いて `dns.txt` に出ることを陽性対照にした（満たさなければ確定しない）。合格の条件を 5 つにした（2026-11-18 にサンプルで、fork の確認が該当の PID だけ True、ホストの抜き出しがバイナリの中の URL も拾うこと、DNS の照合がサブドメインに当たり `nothuggingface.co` に当たらないことを確かめた。eslogger と tcpdump の実測は未）。
  - **スキップ：client の採用済み下書きの退避（client §10 `evictionHoldId` の `sameDraft`）**：`adoptedDraft` は `load()` の早期リターン（dispose・読み込み中の編集）の後でだけ立ち、その後のどの分岐も下書きの内容をエディタに入れるので、移さずに上書きする値は採用したインスタンスが持っている。書いたタブがまだ開いていても、その後の書き込みは別の `writeId` になり `sameDraft` に当たらず退避される。内容が両方から消えるのは、利用者が差分 UI で採用した内容を捨てたときだけ（明示の操作）。`evictionHoldId` のコメントが「書いたタブはもう無い」を前提にしていたので、この理由に書き換えた（コードは無変更）。
- 2026-11-18（5 回目。Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 7 件・未コミット）：7 件とも有効として対応（スキップなし。W8 は作業ツリーに対応済みの差分があり、検証だけ行った）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 4 関数とアサーション追加 2 件。テストのうち 4 件（client W8・os の別名・失敗の記録・OSError）は、コードの変更だけを戻した展開先で Red を確認した。インターフェースの変更：`JobError` に `input_transcript_version: int | None = None` を追加（既定値ありで既存の呼び出しは無変更）。Runner に `_input_advanced` を追加。
  - **読み込み中の dispose（client §10 `NotesStore.load`・W8）**：初回の `load()` の途中でトークン変更の作り直しが入ると、古いインスタンスが読んだ内容を適用して `onChange` を呼んだ。`load()` が最後の await の後に `disposed` を見て戻る。W8 に UI が置き換えた後のインスタンスの通知を無視することを追記。回帰「初回の load の途中でトークン変更で作り直しても…」。
  - **os の別名（server §23.2 `_network_calls`）**：`import os as o; o.system(...)` をすり抜けた。`import os` の別名を先に集め、その名前の属性呼び出しも `OS_PROCESS_CALLS` と照合する。回帰は `test_network_calls_detects_from_imports` に `o.execv` を追加。
  - **失敗の記録と版の比較（server §13 `_on_failure`・§20 `handle_summary`・Phase 3 も同じ）**：`handle_summary` が版を比べたトランザクションと、Runner が `failed` を記録するトランザクションが別で、その間に merge が版を進めると `failed` になった。`handle_summary` は合成に使った版を `JobError.input_transcript_version` に付けて投げるだけにし、`_on_failure` が記録と同じトランザクションで比べて `requeue_job` する。§14 の状態図と表、基本設計 §12.7 も合わせた。回帰 `test_summary_failure_requeues_when_merge_advances_after_handler_raises`（`_on_failure` に入る直前に版を進める）。
  - **復元の取り消し（Phase 3 §2.5・`_warn_unowned`・§22 の表）**：移した 3 つのファイルを戻す手順に、サーバーを止め、置き換えた `minutes.sqlite` と `-wal`・`-shm` を先に別名へ移すことを足した。回帰は `test_unowned_warning_asks_to_copy_the_database_first` のアサーション 1 行。
  - **存在確認後の OSError（Phase 3 `read_chunk_pcm`）**：`read_pcm` の `exists()` の後・`read_bytes()` の前に圧縮が WAV を消すと `FileNotFoundError` がそのまま出た。`OSError` も読み直しの対象にし、パスが変わっていなければ元の例外を投げる。§2.4 の (b) に追記。回帰 `test_reader_follows_chunk_replaced_between_exists_and_read`。
  - **確認項目書 SE-07**：子プロセスの PID を `pgrep -P` の繰り返しで控える手順を、`eslogger fork exec exit` でパケットの記録と同じ期間に途切れなく記録し、サーバーの PID から fork をたどって子孫をすべて集める手順に変えた（集める python のワンライナーは、子・孫を含み無関係の PID を除くことをサンプルで確認。eslogger の実測は未）。
  - **確認項目書 EG-10・EG-07**：通信を起こしうる呼び出しと接続先の代入を `src`・`dist` で列挙し、各箇所を EG-03・EG-04・CSP のどれが覆うかを決める EG-10 を足した（grep はサンプルで当たりと `==` の除外を確認）。EG-07 に録音の外の操作（読み込み・設定・再起動・書き出し・復旧・5 分の放置）を足した。1 章の項目数を 10 にした。

- 2026-11-18（4 回目。Phase 2 server・セキュリティ確認項目書のレビュー指摘 5 件・未コミット）：5 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。Phase 3 の設計書は `_DEADLINE_HINTS` と `test_imports.py` を載せ直していないので変更なし。新規テスト 2 関数（どちらも修正前に Red を確認）。`scripts/verify-design-docs.sh server` は p2s 182 件・p3s 283 件が通過、pyflakes も指摘なし。
  - **相対の日と時刻（server §19.4 `_DEADLINE_HINTS`）**：「明日」「明後日」が時刻と別の表現で、deadline「明日午後5時」が quote「明日確認し、明後日午後5時に提出」の寄せ集めで通った。`_REL_DAY_JA` に `_TIME_SUFFIX` を付けて 1 つの表現にし、`_ATTACHED_TIME_EN` にも足した（「明日 5pm」の時刻が時刻だけの deadline「5pm」を裏付けない）。回帰 `test_relative_day_and_time_are_one_expression`。
  - **名前で import した通信関数（server §23.2 `_network_calls`）**：属性の呼び出しだけを見ており、`from asyncio import open_connection as oc`・`from os import system` をすり抜けた。絶対 import の `ImportFrom` の元の名前（別名は問わない）を `NETWORK_CALLS`・`OS_PROCESS_CALLS`（`os` のときだけ）と照合する。回帰 `test_network_calls_detects_from_imports`。確認項目書 SE-02 の文言も合わせた。
  - **確認項目書 EG-07**：P1・P2 は `127.0.0.1` だけ、P3 の LAN モードは EG-08 で検証したページのオリジンも許すと分けた。
  - **確認項目書 SE-07**：ローカルのプロキシを経由すると外向きのパケットの PID がプロキシになり検査をすり抜けた。記録前にプロキシの設定が無いこと（環境変数・`scutil --proxy`）を確かめ、loopback も記録して、サーバーの PID の loopback の接続先が `43117`・`11434` だけであることを合格条件に足した。
  - **確認項目書 TL-05**：TLS 1.0 も試す。OpenSSL 3 と `@SECLEVEL=0` でクライアント側の制限を外し、クライアントが要求を出さずに終わった失敗は合格にしない。対照として TLS 1.2 は接続できること。

- 2026-11-18（3 回目。Phase 2 server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 6 件・未コミット）：6 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。Phase 3 の設計書は `_DEADLINE_HINTS` と `test_imports.py` を載せ直していないので、Phase 2 のコードの反映は無し。新規テスト 5 件（server 3 関数・Phase 3 の 2 件）のうち期限と rebuild の 4 件は修正前の設計書を展開して Red を確認した。依存規則の検査は、違反を置いたモジュール（`from urllib import request`・`asyncio.open_connection`・`os.system`）で失敗することを確かめた。公開インターフェースの変更は無い（モジュール内の `_DATE_WEEKDAY_JA`・`_SLASH_DATE_END` を追加）。
  - **日付と曜日（server §19.4 `_DEADLINE_HINTS`）**：「11月20日金曜」が「11月20日」と「金曜」に分かれ、quote「11月20日に確認し、金曜に提出」で通った。日付の後ろの曜日（「の」「曜日」を許す）を `_DATE_WEEKDAY_JA` で日付と 1 つの表現にした。曜日の付いた quote は曜日の無い deadline「11月20日」を裏付けない（時刻・年と同じ扱い）。回帰 `test_date_followed_by_weekday_is_one_hint`。
  - **年が後ろのスラッシュの日付（server §19.4 `_DATE`）**：「11/20/2026」が「11/20/20」で切れ、quote「11/20/2027」で通った。M/D/YYYY の選択肢を足し、3 つ組の終わりを `_SLASH_DATE_END`（後ろの数字は時刻の始まりのときだけ許す）にした。単に `(?!\d)` にすると、normalize が空白を落とした「11/205pm」「26/11/2017:00」の日付と時刻が切れる（既存テストで確認）。回帰 `test_slash_date_with_trailing_year_is_matched_as_a_full_date`（時刻付きの 4 行を含む）。
  - **向け直しの 2 回目の読み取り（Phase 3 `_relink_chunk`）**：検証の後の `f.read_bytes()` の `OSError` が rebuild・起動時の復元を止めた。失敗したらその Chunk を向け直さない。回帰 `test_rebuild_skips_relink_when_alternate_becomes_unreadable`。
  - **連番の名前の数字（Phase 3 rebuild）**：`str.isdigit()` が「²」を真にし、`int()` が投げて rebuild 全体が止まった。ASCII の数字だけを連番として受ける。回帰 `test_rebuild_skips_recording_named_with_non_ascii_digits`。
  - **確認項目書 SE-02・SE-07**：SE-02 に httpx 以外の通信手段を足し、検査 `test_network_modules_only_in_allowed_modules`（server §23.2）を設計書に足した（`socket` は `bootstrap.py`、`subprocess` は `bootstrap.py`・`hw/detect.py` だけ。asyncio の接続・子プロセスと `os.system` 系はどこにも無い）。§4 の規則の表と §25 の対応表も合わせた。SE-07 の記録を `mktemp -d` のディレクトリ（リポジトリの外・0700）に置き、`sudo tcpdump -r` で同じパスを読んでから消す手順にした。

- 2026-11-18（2 回目。Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 9 件・未コミット）：9 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 5 件（server 2 関数・アサーション追加 1 関数・Phase 3 の 2 件とパラメータ 1 件）は、コードの変更だけを戻した展開先で Red を確認した。公開インターフェースの変更は無い（モジュール内の `_WEEK_END_JA`・`_restored_title`・`_is_ascii_digits` を追加、`_EN_UNPAIRED_PERIOD` を `_EN_UNPAIRED_QUALIFIER` に改名）。
  - **週末と時刻（server §19.4 `_DEADLINE_HINTS`）**：「来週末午後5時」が「来週末」と「午後5時」に分かれ、quote「今週末午後5時に確認し、来週末に…」で通った。週末（「来週末」「来週の末」「週末」）を `_WEEK_END_JA` に切り出して `{_TIME_SUFFIX}` を付け、`_ATTACHED_TIME_EN` にも足した。回帰 `test_week_end_and_time_are_one_expression`（時刻の付かない週末と「来週中に11月20日」が従来どおり通ることも確かめる）。
  - **時間帯の修飾（server §19.4 `_deadline_supported`）**：「friday afternoon」は「friday」だけで比べ、quote「friday morning」で通った。組にならない修飾に `morning|afternoon|evening|night|noon` を足し（`_EN_UNPAIRED_QUALIFIER`）、残っていれば deadline 全体を句として求める。日本語の助詞・語（「中に」）は対象にしない。回帰はアサーション 3 行。
  - **版が進んだ後の要約の失敗（server §20 `handle_summary`・Phase 3 も同じ）**：合成の間に merge が版を進めた後に合成・検証が失敗すると、古い版に対する失敗で `failed` になり、会議も `failed`、新しい版の要約ジョブは一意制約で作られなかった。合成・検証を `try` で囲み、失敗時に版が進んでいれば成功時と同じ `repo.requeue_job` で同じ行を `pending` に戻す（試行回数は使わない。lease を失っていれば戻さず投げる）。版が同じなら従来どおり Runner の `_on_failure`。§14 の状態図と表、基本設計 §12.7 に追記。回帰 `test_summary_failure_after_merge_advances_transcript_requeues_instead_of_failing`。
  - **バックアップ名の数字（Phase 3 §2.4 `_name_parts`）**：`str.isdigit()` は「²」も真にし、`int()` が投げて一覧・定期のバックアップ・復元元の選択が止まった。ASCII の数字だけを受ける（`_is_ascii_digits`）。回帰 `test_backup_names_with_non_ascii_digits_are_ignored`。
  - **UTF-8 にできないタイトル（Phase 3 rebuild）**：`meeting.json` の孤立サロゲートのタイトルは str として通り、挿入で `UnicodeEncodeError` になって rebuild 全体が止まった。`_restored_title` で UTF-8 にできなければ「復元された会議」にする。控えの項目の表に追記。回帰 `test_rebuild_replaces_title_that_cannot_be_encoded` とパラメータ 1 件。
  - **確認項目書**：EG-06 にスキームの無い `//host/...` を足した（サンプルで確認）。IN-07 を全 `execute`／`executemany`／`executescript` の列挙と、連結・`%`・`format`・変数・f 文字列を拾う補助の grep にした（サンプルの 6 形が当たり、現状の `minutes_local` では既知の定数の f 文字列 2 件だけ）。SE-07 をその時点の `lsof`・`nettop` から、操作の前から後まで続ける `tcpdump -i pktap,all -k NP`（プロセス名・PID 付き）と子プロセスの PID の控えに変えた（オプションは macOS の man で確認。実測は未）。IN-01 で、パスの区切りが増減してルートに当たらない ID はルータの 404 を合格にした。

- 2026-11-18（Phase 2 client / server / 基本設計・セキュリティ確認項目書・PROGRESS のレビュー指摘 7 件・コミット済み）：6 件を有効として対応、1 件（手動 STT の間の transcript）は有効だが設計の決定が要るので、現行の挙動と未決事項を本文に明記し判断待ち。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。Phase 3 の設計書は該当コードを載せ直していないので無変更。新規テストは、修正前の設計書を展開して Red を確認した（client 1 件・server 2 関数。client のもう 1 件は修正前から通る挙動の固定）。インターフェースの変更：`DraftGuard` に必須の `relocateOwn` を追加（`IdbDraftStore`・テストの Fake・`IdbDraftStore` のテストの `guard` を更新）。
  - **別タブが移した前のインスタンスの下書き（client §10 `DraftGuard`・§10.1 `IdbDraftStore.set`）**：tab-B が上書きした tab-A の前のインスタンスの下書きは `held["tab-A"]` に入るが、同じ tabId で作り直したインスタンスの書き込みが `delete held[holdId]`（holdIfKept なら置き換え）で消し、`load()` は自分のタブの項目を一覧に出さないので失われた。置き換える・消す前に `relocateOwn` を呼び、このインスタンスが内容を持たない下書き（`writeSeqFloor` より前の通し番号で、carry でも採用した下書きでもない）を `{tabId}:unread` へ移して一覧に出す。このインスタンスが書いた下書きは従来どおり消す（生きているタブで項目が溜まらない）。回帰「別タブが自分のタブの項目へ移した前のインスタンスの下書きは…」（tab-B の上書き・読み込み中の編集・その後の書き込み）、挙動の固定「…このインスタンスが書いた下書きは、次の書き込みで消す」、`IdbDraftStore` のテスト 1 件。W13 に追記。
  - **月の時期と時刻（server §19.4 `_DEADLINE_HINTS`）**：「来月上旬午後5時」が「来月上旬」と「午後5時」に分かれ、quote「今月上旬午後5時に確認し、来月上旬に…」で通った。`_MONTH_PERIOD_JA` に切り出して `{_TIME_SUFFIX}` を付け、`_ATTACHED_TIME_EN` にも足した（quote「来月上旬 5pm」が時刻だけの deadline「5pm」を裏付けない）。回帰 `test_month_period_and_time_are_one_expression`。
  - **月と年の修飾（server §19.4 `_deadline_supported`）**：「next month 5pm」は「5pm」だけで比べ、quote「this month 5pm」で通った。`_EN_UNPAIRED_WEEK` を `_EN_UNPAIRED_PERIOD`（`(?:next|this)(?:week|month|year)`）に広げ、残っていれば deadline 全体を句として求める。回帰はアサーション 3 行。
  - **手動 STT の間の transcript（基本設計 §12.7）**：`request_rerun_stt` が受け付けた時点で全 Chunk の segments を消すので、やり直しの merge まで transcript が欠け、失敗した Chunk の行は戻らない。指摘は置き換えの確定まで残す形を求めるが、`handle_transcribe` は `completed` の Chunk でしか staged の経路を通らず（Phase 2）、Phase 3 は `completed` でない Chunk の既存行を Live の結果として再利用するので、行を残すだけでは成り立たない。現行の挙動と未決事項を §12.7 に明記し、次の作業に積んだ（判断待ち）。
  - **確認項目書 SE-04・RP-06**：SE-04 にリダイレクトの各段を含む全要求のクエリ文字列の検査を足した。RP-06 の grep を大文字小文字を問わない形（`-i`）にし、語を含む識別子（`apiToken`・`authToken`）・型注釈付きの代入・引用符付きのキーを拾い、値に `_`・`-` などを含めた。macOS の grep で、8 つの形が当たり、短い値・関数呼び出しが当たらないこと、現状の `src` `minutes_local` で 0 件であることを確かめた。
  - **PROGRESS の T-lease-merge**：既存の項目は「`_run_stt`（Phase 2 / 3）」としていたが、Phase 2 に `_run_stt` は無く、読み取り失敗の分岐は `handle_transcribe` の中にある（Phase 3 の `handle_transcribe` は `_run_stt` を通る）。Phase 3 `_run_stt` と Phase 2 `handle_transcribe` の項目に分けた。

- 2026-11-17（Phase 2 server / 基本設計・Phase 3 server・セキュリティ確認項目書のレビュー指摘 4 件・未コミット）：4 件とも有効として対応（スキップなし。1 件は既知の制限として明記）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。回帰 2 件は、コードの変更だけを戻した展開先で Red を確認した。公開インターフェースの変更は無い。
  - **日付に付いた英語の時刻（server §19.4 `_quote_hints`）**：quote「11/20 5pm」は日本語の表現「11/205pm」に加えて英語の表現「5pm」も数え、時刻だけの deadline「5pm」を通した。正規化前の quote で日付・日本語の曜日・相対の月と日に付いた英語の時刻（`_ATTACHED_TIME_EN`）を落としてから英語の表現を切り出す。別の句の時刻だけの表現は残す。日付・曜日の正規表現は `_DATE`・`_DAY_JA`・`_MONTH_DAY_JA` に切り出して `_DEADLINE_HINTS` と共有（挙動は同じ）。回帰はアサーション 3 行。基本設計 §12.5 段 5 に追記。
  - **期限の向きの語（基本設計 §12.5 段 5・server `_deadline_supported`）**：「11月20日まで」が quote「11月20日以降」で通る。否定・極性と同じ理由で既知の制限として本文と docstring に明記（コードは無変更）。server §19.4 に表の写しは無いので docstring に書いた。
  - **キャンセルした STT の数（Phase 3 server §21 `_run_stt`）**：ハンドラがキャンセルされると `_run_handler` が `stt_in_flight` を減らすが、ワーカーの推論は止まらず、その間に分離を lease しえた。`_run_handler` からは推論のタスクが見えないので、`_run_stt` で推論を shield したタスクで待ち、キャンセルで抜けるときは推論のタスクが終わる（推論の完了か、プールの作り直しでワーカーが止まる）まで数え続ける（`_hold_stt_until_done`。分離の `_release_when_done` と同じ形）。回帰 `test_cancelled_stt_keeps_blocking_diarize_until_inference_ends`。
  - **確認項目書 EG-06**：URL の文字列に `127.0.0.1`・`localhost` を含むかで除いていたのを、`urllib.parse` でホスト名を取り出して完全一致で除く形にした（`localhost.evil.example` やクエリの `127.0.0.1` を見逃さない）。サンプルで動作を確かめた。

- 2026-11-17（Phase 2 client / server・Phase 3 server・セキュリティ確認項目書のレビュー指摘 8 件・未コミット）：7 件を有効として対応、1 件は有効だが前提が違うため既知の制限として明記し判断待ち。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/security-checklist.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 3 件（client 2・server のアサーション追加 1 関数）は、コードの変更だけを戻した設計書で Red を確認した。公開インターフェースの変更は無い（モジュール内の関数 `sameBody` を追加）。
  - **旧ビルドの項目の取り込み（client §10 `importHeldDraft`）**：writeId の無い項目は識別（revision・savedAt）が重なりうるので、選んだ後に同じ識別の別の内容へ置き換わっていても `consumeHeld` が消した。writeId の無い項目に限り、内容と要約の版も選んだ下書きと比べる。W13 に追記。回帰 1 件。
  - **同じタブの後の退避分（client §10 `evictionHoldId`）**：通し番号が後の同じタブの下書きが、前の退避分を上書きした。同じ tabId で作り直したインスタンスは採用するまで前の内容を持たない（`{tabId}:unread` を 2 回たどる経路）ので、後の書き込みが前の内容を含むとは限らない。内容と要約の版が同じとき（`sameBody`）だけ重ね、違えば空いている次の項目へ移す。既存テスト（時計の巻き戻し）は内容を同じにして意図を保ち、内容の違う場合の回帰 1 件を追加。W13 に追記。
  - **週の修飾と時刻の期限（server 段 5 `_deadline_supported`）**：「next week 5pm」は組にならない「next week」が切り出されず、「5pm」だけで比べて quote「this week 5pm」が通った。組にならない週の修飾（`_EN_UNPAIRED_WEEK`）が残る deadline は、deadline 全体が句として quote に現れることも求める。挙動の変化：「next week at 5pm」の quote は通さない側に倒す（テストに明記）。基本設計 §12.5 段 5 に追記。回帰はアサーション 5 行。
  - **復元で失う手動 STT（Phase 3 server §2.4・`rebuild`）**：バックアップの後に行った手動の STT は失われ、その Chunk は `skipped` のまま残るので手動の STT をもう一度実行する、と記述を足した（コードは無変更）。
  - **確認項目書（RP-02・SE-04・IN-07）**：RP-02 は FLAC と、履歴の全版の内容の走査を足し、「実施済」を「一部実施」に改めた（2 つとも行うまで合格にしない）。SE-04 はプロトコル上必要なヘッダを許し、会議のデータ・アプリのトークン・`HF_TOKEN` が無いことを基準にした。IN-07 の grep に `-r` を足した（ディレクトリを対象にしてエラーになっていた）。
  - **判断待ち：撮り直しの話者の引き継ぎ（Phase 3 server §21 `handle_transcribe` の carried）**：指摘は「既存の分離の区間を Chunk の時間範囲で使う」だが、分離の区間（turns）は保存していない。引き継げるのは前の話者付き segments の時間範囲だけで、重ならない新しい segments は話者なしで残る。この経路に来るのはコミット後に lease が切れたジョブの再試行（同じ音声・同じモデル）だけ（`request_rerun_stt` は通らない）なので、実害は小さい。既知の制限としてコメントに書いた。案：(a) 揃えた後の turns を新しいテーブルに保存して使う（会議の削除・バックアップ・rebuild でも扱い、確認項目書 DL-01・PV-06 の対象に入る）、(b) 制限として受容する。

- 2026-11-17（セキュリティ確認項目書の作成・未コミット）：[docs/security-checklist.md](docs/security-checklist.md) を新規作成した。16 観点・143 項目（外部送信・認証・ブラウザ起点の攻撃・入力検証・資源・画面・保存データ・削除・ログ・LLM とモデル・TLS・認可・依存・リポジトリ・同意）。各項目に確認方法・合格基準・対象フェーズ・事前評価（コードと設計書を読んだ見立て）を付けた。製品コード（`src/`・`test/`・`minutes_local/`）と設計書は無変更。確認の実施結果は未記入。
  - 残課題：同書「事前評価で見つかった、判断・確認が要る事項」の 13 件は方針が未決（利用者の判断待ち）。設計に関わるのは AZ-04（Phase 3 `POST /v1/meetings` が他人の会議の状態と `dataPath` を返す疑い）、SE-01（Phase 2 の `--bind` が非 loopback を拒否しない）、LG-09（Phase 2・3 の `/openapi.json` が未認証）、AU-10（発行されない Cookie の受け付け）、DL-01（削除の `rmtree(ignore_errors=True)`）、AU-08（Phase 1 §4.3 の「標準出力にも 1 回だけ表示する」が実装と食い違う）。いずれも今回は設計書を直していない。

- 2026-11-16（Phase 2 client / server・Phase 3 client のレビュー指摘 5 件・4 回目・未コミット）：4 件を有効として対応、1 件スキップ。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-client.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。Phase 3 の設計書は NotesStore・`_DEADLINE_HINTS` を載せ直していないので、コードの反映は無し。新規テスト 5 件のうち 4 件は Red を確認（3 件は修正前の設計書で、`draftWritten` の 1 件はそのガードを外して）。採用後は移さないことを確かめる 1 件は、修正前から Green の保全テスト。公開インターフェースの変更は無い（private フィールドの追加のみ）。
  - **採用前の自分のタブの下書き（client §10 `evictionHoldId`・`readDraftForLoad`）**：作り直したインスタンスの `load()` が前のインスタンスの未送信の下書きを読んだ後、採用する前に編集が入ると（`changedWhileLoading`）、同じタブの下書きとして退避せずに上書きして失った（作り直したインスタンスは空で始まるので、その内容はメモリに無い）。読んだ下書きを `loadedDraft` に記録し、採用するか書けた書き込みが上書きするまで、その下書きに限って `includeOwn` で `{tabId}:unread` へ移す。このインスタンスが一度書けた後に読んだ値は記録しない（`draftWritten`。無いと、読み直しで読んだ自分の編集を採用前の下書きとして `{tabId}:unread` へ移し、読めなかった元の下書きを上書きする）。JSDoc・W13 に追記。回帰 2 件・保全 1 件。
  - **相対の月と日（server 段 5 `_DEADLINE_HINTS`）**：「来月20日」が「来月」に縮み（「20日」はどの候補にも当たらない）、quote「来月21日に提出」に通った。`(?:再来月|今月|来月)の?\d{1,2}日` を時刻付きで組にし、単独の「来月」より前に置く。挙動の変化：日の付いた quote は日の無い deadline「来月」を裏付けない（年・時刻と同じ扱い）。回帰 1 件。
  - **曜日と時刻（server 段 5）**：「来週金曜」と「17時」を別々に切り出し、quote の別の句の曜日と時刻を寄せ集めて「来週金曜17時」が通った。曜日（週の修飾付き・単独）の後ろに時刻を付けて 1 つの表現にする（`_TIME_SUFFIX` を日付と共有）。「金曜日」の「日」を挟めるようにし、`_hint_key` が「曜日」を「曜」にそろえる。挙動の変化：時刻の付いた quote は時刻の無い曜日を裏付けない。基本設計 §12.5 段 5 に追記。回帰 1 件。
  - **Live 遅延の DoD（Phase 3 client §10）**：統合テストが確かめるのは分離の実行中に STT・Live を lease しないこと（1 つの会議）までで、別の会議の分離中に届いた Live の Chunk は未テストと明記した。
  - **スキップ：取り込みの consumeHeld（client §10 `importHeldDraft`）**：主下書きが別タブに置き換えられても、置き換えたタブが取り込んだ下書きを採用していなければ、置き換える書き込みが同じトランザクションの中でその下書き（そのタブから見て別タブの未送信の下書き）を `evictionHoldId` で `held[このタブ]` へ移す。採用していれば、内容はそのタブのエディタにある。どちらでも内容は失われない。

- 2026-11-16（Phase 2 client / server・Phase 3 server のレビュー指摘 3 件・3 回目・未コミット）：3 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。新規テスト 3 件は修正前の設計書で Red を確認。
  - **退避先の再利用（client §10 `vacantHoldId`）**：同じ項目に重ねる条件が書き込みの識別と内容だけで、識別・内容が同じで要約の版（`lastAppliedSummaryVersion`）だけ違う旧ビルドの下書きを 1 項目に重ね、取り込みで引き継ぐ版を失った。版も一致するときだけ重ねる。JSDoc・W13 に追記。回帰 1 件。
  - **英語の時刻の期限（server 段 5 `_TIME_EN`）**：「5pm」「9am」を切り出さず、quote「next Friday 9am」が deadline「next Friday 5pm」を裏付けた。`_TIME_EN` を足し、英語の曜日・tomorrow（`_EN_DAY_TIME`）と日付の後ろに付けて 1 つの表現にする（「at」は `_hint_key` が落とす）。`_TIME` より前に試し「5:30pm」を「5:30」と切らない。日付＋英語の時刻を quote 側の日本語の表現から捨てないよう `_is_japanese_hint` を足した。挙動の変化：「5pm」と「17:00」、「5pm next friday」と「next friday 5pm」は別の表現（通さない側）。基本設計 §12.5 段 5 に追記。回帰 1 件（寄せ集めの拒否・日付＋時刻を含む）。
  - **書く前の merge と手動 STT（Phase 3 §8 `on_transcribe_completed`）**：lease 済みの merge が書く前に手動 STT の Chunk が初めて完了すると、その merge が作り直す分離より先に staged 行を話者なしで公開し（要約ジョブも作る）、完了済みの行が残って分離の後の merge も一意制約で作れなかった。分離を作り直すのと同じトランザクションで merge の行を状態を問わず消す（`repo_phase3.discard_meeting_job`。実行中のワーカーは lease の検査で書かない。pending に戻すと分離より先に lease されうるので戻さない）。テスト表に追記。回帰 1 件（中間状態の版を確かめる）。

- 2026-11-16（Phase 2 client / server のレビュー指摘 3 件・2 回目・未コミット）：3 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。Phase 3 の設計書は該当コードを載せ直していないので無変更。新規テスト 4 件は修正前の設計書で Red を確認。
  - **同じタブの退避分の前後（client §10 `evictionHoldId`・`withHeld`）**：savedAt（`Date.now()`）で比べていたので、時計が巻き戻ると後の書き込みを古いとみなして捨てた。`writeOrder`（writeId の通し番号。ページごとに単調）で比べ、writeId が無いなど前後が分からなければ `vacantHoldId` で `{id}:1`… の空き項目へ移して両方を残す（`legacyHoldId` は `vacantHoldId` を使う形に整理）。既存テスト「同じタブの後の退避分は残す」に writeId を付けた。回帰 2 件。W13 に追記。
  - **「来月の末」（server 段 5 `_DEADLINE_HINTS`）**：月・週と時期の組の間に「の」を挟めず、「来月の末」が「来月」に縮んで quote の「来月に提出」に通った。`の?` を足した（`_hint_key` が「の」を落とすので「来月末」と同じ表現）。回帰 1 件（「来週の末」「今月の上旬」も確認）。
  - **取り込みの consumeHeld 待ちの間の編集（client §10 `importHeldDraft`）**：内容の確認から `consumeHeld` の判定までの間に入った編集が取り込んだ内容を置き換えても項目を消した。確認を `holdsImported` にまとめ、`consumeHeld` の `matches` の中でも確かめ直す（判定と削除は同じトランザクション）。回帰 1 件。W13 に追記。

- 2026-11-16（Phase 2 client / server・Phase 3 server のレビュー指摘 3 件・未コミット）：3 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **旧ビルドの下書きの退避（client §10 `evictionHoldId`）**：writer の無い下書きはすべて `legacy` の 1 項目に移し、savedAt で比べていたので、別の旧ビルドのタブの下書きが後から上書きされると片方を捨てた（古ければ移さず、新しければ前の項目を置き換える）。`legacyHoldId` を足し、別の下書きが入っている項目には重ねず `legacy:1`・`legacy:2`… の空き項目へ移す（同じ書き込みの識別と内容なら同じ項目）。writer のある項目と `:unread` の扱いは変えていない。W13 に追記。回帰 1 件。
  - **相対の年の期限（server §19.4 `_DEADLINE_HINTS`）**：「再来年」「来年」を切り出さず、quote「再来年11月20日までに提出」が deadline「来年11月20日」を裏付けた。日付の年の候補に `(?:再来年|来年|今年|去年)の?` を足した（「再来年」を先に置く）。挙動の変化：年の無い月日の deadline は、相対の年の付いた quote では裏付けない（数字の年と同じ扱い）。基本設計 §12.5 段 5 に追記。回帰 1 件。
  - **lease 済みで枠を取る前の分離（Phase 3 server §9 `allowed_types`）**：分離の lease は枠（`diarize_slots_full`）だけで判定していたので、lease した分離が `handle_diarize` で枠を取る前に別の Runner が次の分離を lease し、枠を待つ間 Runner の 1 枠を塞いだ。行と枠の両方を見る `diarize_running` で判定する（`stt_running` の条件はそのまま）。既存の `test_requeued_diarize_waits_for_the_running_attempt` は最後に行を残したまま lease できることを確かめていたので、Runner と同じく行を `completed` にしてから確かめる形に直した。回帰 1 件。
  - Red：追加したテスト 3 件は修正前の設計書で失敗することを確かめた。

- 2026-11-15（Phase 2 client / server / 基本設計・Phase 3 server のレビュー指摘 5 件・未コミット）：5 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。製品コード（`src/`・`test/`）は無変更。
  - **読み込み失敗を知らせる `onError` の中の編集（client §10 `readDraftForLoad`）**：`draftUnread` を読み直しの後に立てていたので、最初の失敗の `onError` の中の `setDraft` が、まだ読めていない自分のタブの下書きを退避せずに上書きした。失敗ごとに `onError` を呼ぶ前に立て、読み直しが成功しても下ろさない（下ろすのは書けた書き込み。採用した下書きは `adoptedDraft` で移さない）。読み直しの回数は従来どおり 1 回。W13・`evictionHoldId`・フィールドの説明を更新。回帰 1 件。
  - **日付と時刻の組（server §19.4 `_DEADLINE_HINTS`）**：時刻を切り出さず、deadline「11月20日午後5時」が quote「11月20日午前9時」で通った。`_TIME`（「午前/午後」＋「時」＋「分/半」、`HH:MM`。「2時間」は除く）を足し、日付の後の時刻は日付と 1 つの表現にした（「の」を挟んでよい）。時刻だけの表現も切り出す。挙動の変化：時刻の無い日付・時刻だけの deadline は、時刻の付いた quote では裏付けない（年と同じ扱い）。基本設計 §12.5 段 5 に追記。回帰 1 件。
  - **merge 実行中の初回の結果（基本設計 §9.3「結果の書き込み」）**：本文は「`completed` でなければ消してから入れる」だけで、詳細設計 `handle_transcribe` の「実行中の merge があれば初回でも `staged_segments` に置く」と食い違っていた。本文を詳細設計に合わせ、Runner が merge の完了時に入れ替え待ちを見て作り直すことも書いた。コードは変えていないのでテストは足していない（既存の `test_manual_stt_committed_during_merge_schedules_followup_merge`・`test_manual_stt_finishing_after_running_merge_remerges` が固定している）。
  - **分離の PCM 読み込み（Phase 3 server §21 `handle_diarize`）**：`read_chunk_pcm` の読み込みと復号（1 source 最大約 461 MB）をイベントループで行っていた。読み込み・読んだ量の上限の確認・分離を 1 つのスレッドの `_load_and_diarize` にまとめた（枠の返却をスレッドの終わりに一本化するため）。タイムラインの上限（`check_timeline_span`）は従来どおり読む前にループで確かめる。回帰 1 件。
  - **撤回した STT と分離（Phase 3 server §9 `allowed_types`）**：`request_rerun_stt` がジョブの行を消すと、推論が続いていても `stt_running` が 0 になり分離を lease した。`AppContext.stt_in_flight` を足し、`JobRunner._run_handler` が STT（`STT_TYPES`）のハンドラが抜けるまで数える。`allowed_types` は行の数に足して判定する（タイムアウト時は `_stop_pool` がワーカーを kill するので、ハンドラが抜けた時点で推論も止まっている）。副作用：撤回した STT が走っている間は `synthesize_minutes` も lease しない（同じ `stt_running` を見る）。回帰 1 件。
  - Red：追加したテスト（client 1・server 1・Phase 3 server 2）は修正前の設計書で失敗することを確かめた。途中、`runner3.handlers` がモジュール共通の `HANDLERS` なのに直接差し替えたせいで、無関係の 32 件が巻き添えで失敗した。新しいテストは `monkeypatch.setitem` で戻す形にした（既存の `test_diarize_rejects_too_long_timeline_before_reading_pcm` は直接差し替えたまま。ラップしているだけなので実害はない）。

- 2026-11-15（Phase 2 client / server・Phase 3 server のレビュー指摘 4 件・未コミット）：3 件を有効として対応、1 件スキップ。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・本ファイル。
  - **下書きの読み込み失敗（client §10 `load()`）**：`drafts.get(draftKey)` が投げると `load()` ごと止まり、`getNotes` まで進まなかった（ノートが開けず、`loading` も戻らない）。`readDraftForLoad` で 1 回読み直し、それでも失敗したら下書きなしとしてサーバーの内容で開く。読めなかった下書きは消さない：`draftUnread` を立て、最初に下書きのキーへ書けるまで、上書きされる未送信の下書きを自分のタブのものも退避先へ移す（`evictionHoldId` の `includeOwn`）。移す項目は `{tabId}:unread`（自分のタブの項目は書けた書き込みが同じトランザクションで消すため）。別タブ・前のページの下書きは従来の退避で残る。W13 に追記。回帰 3 件（一時的な失敗の読み直し・読めないままの退避・2 回目以降は自分の書き込みを移さない）。
  - **2 桁の年の日付（server §19.4 `_DEADLINE_HINTS`）**：「26/11/20」が「26/11」と切り出され、quote の「26/11/21」が通った。`(?:\d{4}|\d{2})/\d{1,2}/\d{1,2}` にした。基本設計 §12.5 段 5 にも追記。回帰 1 件。
  - **next / this と曜日（同上・`_EN_DEADLINE_HINTS`）**：「next friday」が「friday」に縮み、quote の「this friday」で通った。`(?:next|this) ?曜日` を組として足した（deadline・quote の両方）。「next friday」と「friday next week」は別の表現として比べる（通さない側）。回帰 1 件。
  - **スキップ：Phase 3 `on_transcribe_failed` の completed 分岐で `ensure_merge_job` を呼ぶ**：呼んでも、`_all_chunks_terminal` が failed の transcribe ジョブ（いま failed にしたこのジョブ）を見て待つので、merge は作られない。利用者の再試行か除外を待つのが設計（`test_sweeper_keeps_chunk_completed_by_worker_before_lease_expired`）で、再試行の完了か除外が merge を作る。挙動が変わらないので触らない。
  - Red：追加したテスト（server 2・client 3）は、展開したコードの修正だけを戻して失敗することを確かめた。

- 2026-11-15（Phase 2 client / server・Phase 3 server・PROGRESS のレビュー指摘 7 件・未コミット）：7 件とも有効として対応（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase3-client.md`（ライブの遅延の記述 1 行）・本ファイル。
  - **空にした未送信の編集（client §10 `hasUnsentEdits`・W13）**：`json !== null` を前提にしていたので、サーバーにあるノートを空にした未送信の編集（`setDraft(null)`）を `importHeldDraft` が確かめずに置き換えた。指摘どおり null の前提を外すだけだと、サーバーに届かず下書きも無い `load()`（null・revision 0・offline）でも毎回確認が出るので、「内容が null かつ revision 0」だけを除いた。回帰 1 件＋素朴な修正で壊れないことの確認 1 件。
  - **再来月末（server §19.4 `_DEADLINE_HINTS`）**：「再来月」が無く、quote の「再来月末」から「来月末」が切り出されて deadline「来月末」を通した。月の組と単独に「再来月」を足した。同じ形の「再来週末」（「再来週」に縮む）も直した。基本設計 §12.5 段 5 にも追記。回帰 1 件。
  - **英語の期限の語境界（同 `_deadline_supported`）**：quote の英語の表現を正規化（空白を落とす）後に切り出していたので、「Simon day」が「monday」、「meow」が「eow」、「deodorant」が「eod」、「Fridays」が「friday」に当たった。`_quote_hints` を追加し、英語の表現だけを正規化前の quote（`_spaced`。`_phrase_in` と共有）から語の境目つきで切り出す（`_EN_DEADLINE_HINTS`）。日本語・数字は従来どおり。deadline 側は変えていない。回帰 1 件。
  - **圧縮の通常経路の後始末（Phase 3 `handle_compress`）**：切り替えのコミットの後、確かめずに WAV を消していたので、その間の再 PUT の修復が書き戻した WAV を消しえた（前回「範囲外」とした窓）。やり直しの経路の確かめ直しを `_unlink_wav_if_still_compressed` にまとめ、両方から呼ぶ。指摘の「元の WAV パスを指したまま」は切り替え後の行に当てはまらないので、比べるのは切り替えた先のパス。§2.4 (c) を更新。回帰 1 件。
  - **分離中の STT（Phase 3 `allowed_types`）**：STT は分離の実行中でも lease され、合算の VRAM は実測していなかった。予算を決める実測値が無いので、分離の実行中（行または実行枠）は STT（ライブを含む）を lease しない形にした。引き換えに、ライブ文字起こしと他の会議の STT は分離が終わるまで待つ。§3 の表・§9 の変更点・コメント・ライブの遅延の記述（server §2 の表・確認の表、client の確認の表）を更新。既存の `test_manual_stt_finishing_during_diarize_reruns_the_diarize` は Runner が STT を走らせる前提だったので、Runner が lease しないことを確かめてから排他の外で直接走らせる形に直した（分離側の後ろ盾の確認として残す）。回帰 1 件。
  - **VAD 失敗時の修復（Phase 2 / 3 `handle_vad`）**：読めなかった後・missing を書く前に再 PUT の修復が入ると、無事な Chunk を missing にし、再試行しない INVALID_AUDIO で VAD が止まった。同じトランザクションで行を読み直して照合し（`_read_stored_pcm`。`_stored_chunk_intact`／`chunk_file_intact` と同じ規則。jobs から api を import しないので handlers に置いた）、無事ならその PCM で VAD を続ける。指摘は Phase 3 だけだったが Phase 2 も同じ競合なので両方直した。基本設計 §9.4 のエラー表にも追記。回帰 1 件（Phase 2 のテスト。Phase 3 の検証でも走る）。
  - **所有者の居ない会議の復元前の退避（Phase 3 §2.5・§3 の表・CLI の表・`_warn_unowned`）**：手順が DB をそのまま置き換えさせていて、選んだバックアップの後のノートと要約が戻せなくなった。置き換える前に今の DB を `-wal`・`-shm` ごと `{dataDir}` 直下で別名へ**移させる**（指摘はコピーだが、コピーだと落ちた serve の WAL が隣に残り、置いたバックアップに適用されて壊れる。移せば残すことと取り違えの防止を両方満たす。`backups/`・`tmp/`・`recordings/` の下は起動処理・rebuild が触るので避ける）。移したファイルを戻さない限りノートと要約が失われることを警告に書いた。テスト 1 件（文言。修正前の文言に無い句を検査するので Red は自明、実行しての確認はしていない）。
  - Red：上の回帰テスト（server 6・client 1）は、展開した設計書のコードで修正だけを戻して失敗することを確かめた。
  - 残課題：`_run_stt`（Phase 2 / 3）の読み取り失敗の分岐も、lease の確認も修復の確かめ直しもせずに missing を書く。今回は範囲外として残す。分離と STT を重ねるかは、合算の VRAM を実測してから決める。

- 2026-11-15（Phase 2 client / server・Phase 3 server・PROGRESS のレビュー指摘 5 件・未コミット）：5 件とも有効として対応。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・本ファイル。
  - **退避分の一覧の更新（client §10 `writeDraft`・W13）**：書き込みが別タブの下書きを退避先へ移しても `heldDrafts` は `load()` まで変わらなかった。`writeDraft` が `evict` を包んで移した項目を覚え、書けたら `showHeld` で一覧に足す（同じタブは `savedAt` の新しい方。`withHeld`）。`load()` の最中は state を変えずに貯めて、一覧を組み立てるときに足す（state を変えると `changedWhileLoading` で carry を採用しなくなる）。`DraftStore` のインターフェースは変えていない。後続フェーズの設計書に写しなし。回帰 1 件＋読み込み中の退避で carry を採用するテスト 1 件（こちらは修正前も通る。素朴な修正で壊れないことの確認）。
  - **「day after tomorrow」（server §19.4 `_DEADLINE_HINTS`）**：中の「tomorrow」が切り出され、deadline「tomorrow」が quote「the day after tomorrow」に通った。`day ?after ?tomorrow` を 1 つの表現として `tomorrow` の前に足した。基本設計 §12.5 段 5 にも追記。回帰 1 件（単独の tomorrow が通ることも確認）。Phase 3 に写しなし。
  - **圧縮のやり直しの後始末（Phase 3 `handle_compress`）**：読み取りロックで読んだ行が圧縮済みなら、確かめ直さずに WAV を消していた。書き込みロックの下で lease・codec・`local_path` を確かめ直し、圧縮済みのままのときだけ消す。§2.4 (c) を更新。既存の `test_compress_retry_removes_wav_left_by_crash` は完了済みのジョブを渡していたので、lease し直したジョブに直した（`_leased_again`）。回帰 1 件（修復後の WAV が残る）。通常の経路の末尾の unlink は今回触っていない（残る窓：切り替えのコミット後〜unlink の間に圧縮ファイルが壊れて修復が入ると、書き戻した WAV を消しうる。範囲外。同日の次のレビューで対応済み）。
  - **所有者の居ない会議の復元（Phase 3 rebuild・CLI）**：DB をバックアップなしで作り直すと、利用者 ID の階層の会議はどのトークンからも見えない。所有者の付け替えは設計が範囲外としていて、認可の変更にあたるので足していない。`RebuildReport.owners_without_user` を追加し、起動時の復旧の警告と `doctor --rebuild` が ID・見えないこと・手順（その利用者を含むバックアップがあれば DB を置き換え → `doctor --rebuild` → `user list` で消し直し。`user remove` した利用者なら想定どおりで戻さない）を出す（`_warn_unowned`）。§2.5・制限の表・CLI の表に既知の制限として明記。回帰 1 件＋既存テストに `local` を報告しない検査を追加。（同日の次のレビューで、置き換える前に今の DB を WAL ごと `{dataDir}` の直下で別名へ移す手順と、選んだバックアップの後のノートと要約は移したファイルを戻さない限り失われる警告を、§2.5・表・`_warn_unowned` に加えた）
  - **T-lease-merge の記述（本ファイル）**：要約中の手動 STT は `handle_summary` の版の照合と `requeue_job` で対応済みと書き換え、決めることの依頼を消した。Runner の `_publish_job` の件は未確認のまま残す。
  - Red：追加したテスト（server 1・Phase 3 server 3（1 件は既存テストへの検査の追加）・client 1）が修正前の設計書で失敗することを確認した。
  - 提案（未対応・要判断）：`user add --id <recordings の ID>` などで、`users` を失った後に同じ ID の利用者を作り直せるようにするか。認可の境界を動かすので、利用者の判断を待つ。

- 2026-11-15（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 10 件・未コミット）：8 件を有効として修正、2 件（段 4・5 のタスクへの掛かり）は決定的に検証できないため既知の制限として本文に明記した。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`。
  - **取り込みの要約の版（`importHeldDraft`）**：内容（`sameContent`）だけを比べて項目を消していた。`lastAppliedSummaryVersion` も比べ、違えば残す。回帰 1 件。
  - **退避先の読み込み失敗（`load()`）**：`drafts.get(heldKey)` が投げると load 全体が止まり、carry・未送信の下書きの採用と保存の予約が行われなかった。`reportError` に渡し、退避分なしで続ける。回帰 1 件。
  - **取得待ちの引用（`citationNotice`・W12）**：transcript が要約より古い・無いとき「飛べない引用なし」と同じ戻り値になり、W12 が根拠リンクを出していた。**インターフェース変更**：`CitationNotice` に `pending: boolean` を追加。W12・基本設計 §12.7 に「pending の間はリンクを出さない」を追記。既存テストの期待値を更新し、pending の検査を追加。
  - **期限の句の境界（`_deadline_supported`）**：期限の表現を含まない deadline を正規化後の部分文字列で比べ、「next week」が「next weekend」に通った。正規化前の quote で、英数字の端だけ境界を見る `_phrase_in` を追加（日本語は従来どおり部分文字列）。**シグネチャ変更**：第 2 引数が正規化前の quote。回帰 1 件。
  - **合成中の版の前進（Phase 2 / 3 `handle_summary`）**：合成の間に merge が版を進めても古い版の要約を保存し、会議を completed にしていた。merge の要約ジョブは一意制約で作れないので、指摘の「キャンセル」だけでは要約ジョブが無くなる。新しい `repo.requeue_job` で同じ行を pending に戻し（試行回数は戻す・lease を外す）、新しい版で合成し直す。状態遷移図（基本設計・server §13 相当）と表に追記。回帰 1 件。
  - **作ったジョブの配信の例外（Phase 2 / 3 `_publish_created_job`）**：コミット後の読み直し・配信の例外が Runner に伝わり、終わった試行を失敗として記録した。`except Exception` で `log.exception` して戻る。Phase 2 handlers に `log` を追加。回帰 1 件。
  - **evidenceSpan の完全 ID（`validate`）**：採用した項目の `evidenceSpan.segmentId` が LLM の短縮 ID のまま保存されていた。`_resolved_span` で完全 ID にする（位置はそのまま）。回帰 1 件。
  - **BUSINESS_VALIDATION の表（基本設計 §9 のエラー表）**：「除外後に残る項目が 0 の場合のみ failed」が段 7・実装と食い違っていた。「summary が空」に直した（文書のみ）。
  - **担当者・期限のタスクへの掛かり（基本設計 §12.5 段 4・5）**：quote に名前・期限があるだけで、別のタスクのものでも通る。係り受けの解析なしに決定的には判定できず、既存テスト（「今月上旬に確認し、来月下旬に提出」の両方を通す）とも衝突するため、段 3a の否定と同じく既知の制限として本文と `_deadline_supported` の docstring に明記した。コードは変えていない。
  - Red：追加したテスト 7 件（server 4・client 3）を修正前の設計書で展開して失敗を確認した。
  - 検証：`scripts/verify-design-docs.sh all` が通過（p2s 162・p3s 248・phase2 client 599・phase3 client 634。修正前は 158・244・597・632）。`npm run typecheck`・`npm test`（498 件）も通過。
  - 残課題：段 4・5 の掛かりの検証を強めるか（例：quote に期限の表現が複数あれば落とす）は利用者の判断待ち。

- 2026-11-15（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 7 件・未コミット）：7 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`。製品コード（`src/`・`test/`）は無変更。
  - **取り込みの要約の版（`importHeldDraft`）**：取り込んだ内容に今の状態の `lastAppliedSummaryVersion` を付けていた。取り込んだ下書きの版を引き継ぐ。回帰 1 件。
  - **取り込み後の置き換え（`importHeldDraft`・W13）**：取り込みの書き込みが成功しても、書き込みを待つ間に後の編集（onChange の中の `setDraft` など）が内容を置き換えると、取り込んだ内容がどこにも無いまま項目を消した。待った後の内容を `sameContent`（JSON で比べ、オブジェクトのキーの順序だけは無視）で取り込んだ内容と比べ、違えば `"kept"`。キーの順序だけ違うエコーは消す（重複を残さない）。それ以外の違い（既定値の補完・ブロック ID の振り直し）は残す側に倒す。回帰 1 件・エコーのガード 1 件。
  - **元号（Phase 2 server `_DEADLINE_HINTS`）**：「令和8年11月20日」を「8年11月20日」と切り出し、平成 8 年の同じ月日を裏付けた（「令和元年」は月日だけになった）。元号＋年（数字か「元」）まで 1 つの表現にする。回帰 1 件。
  - **週と曜日の組（同上・基本設計 §12.5 段 5）**：quote の「今週金曜」の「金曜」と別の「来週」を寄せ集めて「来週金曜」を裏付けた。週と曜日の組を 1 つの表現にし、`_hint_key` で「の」・空白・英語の語順（friday next week）をそろえて比べる。英語は normalize が空白を落とすので「next week」「this week」「end of」が一度も当たっておらず、「next week friday」が「friday」に縮んで「this week friday」に通っていた（指摘 5。行番号は phase2.md ではなく server §19.4 を指していた）。英語の組だけ空白を任意にした。組でない「next week」「end of」は部品として切り出さないまま（空白も任意にすると「end of month」が「end of the week」に、「next weekend」が「next week」に通るのを advisor の確認で見つけ、テストで Red を確かめてから戻した）。部品だけの「金曜」は組の quote では裏付けない（組の表現と同じ扱い）。回帰 2 件。
  - **分離の枠とキャンセル（Phase 3 `handle_diarize`）**：`async with ctx.diarize_slots` は、分離を待つハンドラがキャンセルされるとスレッドが走ったまま枠を返した。キャンセルするのは現状サーバーの終了（lifespan の `t.cancel()`）だけだが、設計書が述べる保証（スレッドが抜けるまで枠を持つ）を破る。`acquire()` ＋ `try/finally` にし、スレッドを `create_task` ＋ `shield` で待ち、キャンセルで抜けたときはタスクの完了通知（`_release_when_done`）で枠を返す。回帰 1 件。
  - **失敗時の後続ジョブの配信（Phase 2 / 3 `on_job_failed`・Runner `_on_failure`・Sweeper）**：分離が failed で確定して `on_diarize_finished` が作った merge を流していなかった。**インターフェース変更**：`on_job_failed` が `str | None`（作ったジョブの id）を返す（Phase 2 版は常に None）。Runner はコミット後に `_publish_job`、Sweeper はトランザクションの中で行を読み、コミット後に他の回収分と一緒に流す（Phase 3 は `sweeper.py` を差し替えないので Phase 2 側を変えた）。前回の残課題「Sweeper・`_on_failure` 経由の `on_diarize_finished`」はこれで解消。回帰 2 件。
  - Red：追加したテストを修正前の設計書で展開して失敗を確認した（server 6 件・client 2 件。エコーのガードは修正前から通る）。
  - 検証：`scripts/verify-design-docs.sh all` が通過（p2s 158・p3s 244・phase2 client 597・phase3 client 632。修正前は 155・238・594・629）。`npm run typecheck`・`npm test`（498 件）・Phase 1 の照合も通過。
  - 残課題：作った merge を流していない経路は `exclude-failed` のルートと Chunk 0 件の会議の `on_finalized` が残る（lease 時に流れる）。

- 2026-11-15（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 9 件・未コミット）：8 件を有効として対応、1 件をスキップした。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`。製品コード（`src/`・`test/`）は無変更。
  - **取り込みの書き込みの成否（`importHeldDraft`）**：取り込みの書き込みが同期的に失敗し、`onError` の中の `setDraft`（取り込む前の内容）の書き込みが成功すると `unwrittenDraft` が null に戻り、取り込んだ内容の唯一の控え（退避先の項目）を消した。取り込んだ編集そのものの書き込みの成否を見る（`setDraft` の本体を `applyDraft` に分け、`writeDraft` は `Promise<boolean>` を返す）。回帰 1 件。
  - **未送信の編集の上書き（`importHeldDraft`・W13）**：取り込みはエディタの内容とこのタブの下書きを置き換え、自分のタブの下書きは退避しないので、未送信の編集を黙って失った。未送信（`hasUnsentEdits()`：dirty・saving・offline・conflict）なら `"unsent"` を返して何も変えず、UI が確かめてから `{ replaceUnsent: true }` で呼び直す。**インターフェース変更**：戻り値を `boolean` から `HeldImportResult`（`"removed" | "kept" | "unsent"`）に、第 2 引数 `options` と `hasUnsentEdits()` を追加（既存テスト 2 件の期待を更新）。回帰 1 件。
  - **スキップ：`doSave` の `stillSame` に `lastAppliedSummaryVersion` を足す**：`setDraft` は毎回 `structuredClone` で新しい `json` を作るので、要約の版だけの編集でも参照が変わり `stillSame` は false になる。他に版を変える経路（load・acceptServer）は `json` も置き換える。挙動は変わらない（BlockNote の `json` はブロックの配列で、`structuredClone` で必ず別の参照になる前提。プリミティブの `json` なら参照が同じままになるが、エディタは渡さない）。
  - **年の付いた期限（Phase 2 server `_DEADLINE_HINTS`）**：「2026年11月20日」の quote が「2027年11月20日」を裏付けた（月日だけを切り出す）。年（4 桁・2 桁・元号の数字）まで 1 つの表現にする。同じ理由で「2026/11/20」が「26/11」と切り出され、同じ年月の別の日も通っていたので `\d{4}/\d{1,2}/\d{1,2}` も足した。年の無い月日は年の付いた quote では裏付けない（組の表現と同じ扱い）。基本設計 §12.5 段 5 も更新し、参照を server §11 → §19.4 に直した。回帰 1 件。
  - **作った merge の配信（Phase 2 / 3 `handle_transcribe`・Runner）**：最後の Chunk の transcribe はハンドラの中で merge を作り、vad の完了では Runner が作るが、どちらも流さず lease までイベントに出なかった。`on_transcribe_completed` が id を返し、`handle_transcribe` がコミット後に流す（`_publish_created_job`）。Runner は vad・transcribe の完了と Phase 3 の分離の完了（`on_diarize_finished` が id を返す）で作ったジョブを `followup` で流す。`on_vad_completed` の中の `ensure_merge_job` は自分の vad ジョブが processing なので作れず、変えていない。回帰 2 件（parametrize）。
  - **merge 中の手動 STT（Phase 2 / 3 `handle_transcribe`）**：merge の書き込みの後・完了の記録の前に手動 STT の Chunk が初めて完了すると、入れ替え待ちが無いので作り直されず、その Chunk が transcript に入らなかった（Phase 3 では作り直した分離の話者も）。受け付け時に実行中だった merge が先に終わった場合も、完了済みの行が一意制約で作り直しを止めた。実行中の merge があれば初めての完了でも staged に置き、完了済みの merge は初めての完了でも消す。Phase 2 にも同じ欠陥があったので両方に当てた。回帰 Phase 2 2 件・Phase 3 1 件。
  - **分離の同時実行（Phase 3 `handle_diarize`・`AppContext.diarize_slots`）**：`requeue_running_job` で pending に戻した分離の次の試行が、旧い試行のスレッド（止められない）と並んで走った。実行枠 `MAX_CONCURRENT_DIARIZE = 1` を Chunk を読む前に取る。Runner の `allowed_types` も行の数に加えて枠が埋まっていることを分離の実行中とみなし、その間は分離と（STT と並べない設定なら）要約を lease しない（旧い試行のスレッドは行に出ない）。上限は 1 本分のピーク（§3）しか見積もっていないことを根拠に 1 とし、上げるのは §24 の実機確認の後と明記。回帰 1 件。
  - Red：追加したテストを修正前の設計書で展開して失敗を確認した（server 7 件・client 4 件）。
  - 残課題：作った merge を流していない経路が残る（lease 時に流れる）。Sweeper・`_on_failure` 経由の `on_diarize_finished`（分離の失敗）、`exclude-failed` のルート、Chunk 0 件の会議の `on_finalized`。期限の照合は相対的な年（「来年11月20日」と「今年11月20日」）を区別しない（網羅性は基本設計 §28 の持ち越し事項）。

- 2026-11-15（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 6 件・未コミット）：6 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`。製品コード（`src/`・`test/`）は無変更。
  - **dispose 待機中の編集（`NotesStore.setDraft`）**：`dispose()` が送信中の PUT を待つ間の編集は IndexedDB に書かず戻り値だけで引き継いでいたので、待機中に閉じると失った。書き込みも鎖に足す（`dispose()` は鎖が空になるまで待つ）。戻り値での引き継ぎは従来どおり。既存テスト 1 件の期待（書き込み回数）を変え、待機中に IndexedDB にあることを足した（Red 確認）。
  - **書き込み ID（`Draft.writeId`・`sameDraft`）**：同じタブが同じ revision・同じミリ秒に書いた 2 つの下書きを、採用した下書きと取り違えて退避しなかった。書き込みごとに `nextWriteId`（`tabId:通し番号`）を付け、`sameDraft` で比べる。回帰 1 件。
  - **退避分の取り込み（W13・`importHeldDraft`・`DraftStore.consumeHeld`）**：`setDraft` だけで取り込むと項目が消えず一覧に出続けた。下書きを書けてから、選んだときと同じ書き込みの項目だけを 1 トランザクションで消す。**インターフェース変更**：`DraftStore` に `consumeHeld` を追加（`IdbDraftStore`・テストの偽物・テスト内の `drafts` リテラル 12 か所を更新）。回帰 2 件・IdbDraftStore 1 件。
  - **複合の期限（Phase 2 server `_DEADLINE_HINTS`）**：「今月上旬に確認し、来月下旬に提出」の部品が「来月上旬」を裏付けた。月・週と時期の組を 1 つの表現として切り出す（部品だけの「上旬」も組を裏付けない）。基本設計 §12.5 段 5 にも記述。回帰 1 件。
  - **深い JSON（Phase 3 `_load_snapshot`・`pending_recovery`）**：`json.loads` の `RecursionError` を読めない控えとして扱う。回帰 2 件。
  - **missing の再検証（Phase 3 `rebuild`）**：missing の行はファイルを同じ場所に戻しても見直されなかった。内容が行と一致すれば verified に戻す（`RebuildReport.chunks_reverified` を追加）。回帰 1 件。
  - Red：展開物で修正を 1 つずつ外すと、追加・変更したテストがすべて失敗した。

- 2026-11-14（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 4 件・未コミット）：4 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`。
  - **採用時の同期的な失敗（`NotesStore.acceptServer`）**：書き込みの鎖が空だと採用した版の控えは同期的に書き始め、`drafts.set` が同期的に投げると `catch → onError → setDraft` がその中で走る。その後の `set()` が状態を採用した版で上書きし、`dispose()` の待機中なら編集の代わりに採用した版を未保存として引き継いだ。状態の更新 → フラグの戻し → 書き込み → `onChange(this.state)` の順にする。回帰 1 件（PUT の 409 で `dispose()` が送信中の保存を待つ間に、conflict の通知から採用する）。
  - **置き換わった引用（基本設計 §12.7）**：撮り直しの入れ替え（`promote_replacements`）・手動 STT・未完了の Chunk の再試行は segments の行を消して作り直し、生成済みの要約の `sourceSegmentIds` が消えた行を指す。方針を基本設計 §12.7 に書いた：要約は書き換えない、クライアントが表示中の transcript が要約より新しい版のときだけ照合し、見つからない引用は transcript へ飛ばさず保存済みの `quote`（話題は「作り直されました」）を出して再生成を案内する。`evidenceSpan.segmentId` は検証で `sourceSegmentIds` のどれかに限られるので後者だけ見る。client §11 に selector `unresolvedCitations` を追加（新規 1 件）。API は変えていない。Phase 2 / 3 server の `promote_replacements`・`request_rerun_stt`・Phase 3 `run_merge` から §12.7 を参照。
  - **分離の読み込み前の上限（Phase 3 `handle_diarize`）**：全 Chunk の PCM を読んでから `assemble_timeline`（pyannote の経路だけ）で上限を見ていた。読む前に行の時刻で 1 source の長さを確かめ（`check_timeline_span`、`MAX_TIMELINE_MS` を流用）、読み込み中も読んだ量が上限を超えた時点でやめる。ファイルの大きさは使わない（圧縮済みの Chunk は小さい）。`assemble_timeline` の検査は残す。回帰 1 件。
  - **VAD 失敗時の lease（Phase 2 / 3 `handle_vad`）**：`InvalidWavError` の分岐が lease を見ずに Chunk を `missing` にしていた。成功時と同じ `lease_is_current` で守り、例外は従来どおり投げる。回帰 1 件（p3s でも Phase 3 のコードに対して走る）。
  - 確認：`verify-design-docs.sh all` が通過（Phase 2 server 146・Phase 3 server 219・Phase 2 client 575・Phase 3 client 610）。Red：作業ツリーの複製でコード修正だけを戻すと、回帰 3 件がすべて失敗した（client 1 件は Phase 2 / 3 の両方、VAD は p2s / p3s の両方、分離は p3s）。`unresolvedCitations` は新しい関数なので Red はない。
  - **残り（未対応）**：`handle_transcribe` の `InvalidWavError` の分岐（Phase 2 / 3）も lease を見ずに `missing` にする（同じ形。指摘の範囲外なので未修正）。引用の表示（quote と案内の文言）は client の UI 実装で `unresolvedCitations` を使って出す。

- 2026-11-14（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 4 件・未コミット）：4 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md` のみ。
  - **保存完了の通知中の編集（`NotesStore.doSave`）**：`set({ sync: "saved" })` の `onChange` の中で `setDraft` が呼ばれると、未送信の内容を `stillSame`（true）のまま `saved: true` で控えた。控えの `saved` は書く時点の `this.state.json` と送った `snapshot.json` で比べ直す。後続フェーズに同じ保存処理の写しはない（`docs/*.md` を `stillSame` で検索して確認）。回帰 1 件。
  - **採用の通知中の編集（`NotesStore.acceptServer`）**：`set()` を先に呼んでいたため、`onChange` の中の `setDraft` の書き込みが採用した版（`saved: true`）の書き込みより先に並んで上書きされ、`dispose()` の待機中なら立て直した `editedWhileDisposing` を後から下ろしていた。`setDraft` と同じく、控えの書き込みとフラグの戻しを `set()` より前にする。回帰 2 件（通常時・待機中）。
  - **撮り直し後に作り直す merge のイベント（Phase 2 / 3 Runner `_execute`）**：`delete_finished_job` で完了済みの merge の行を消した後に `_publish_job(job.id)` が行を引けず、完了のイベントも作り直した merge のイベントも流れなかった。消す前に行を控え（`_publish_job(..., removed=)`）、`ensure_merge_job` が返す新しいジョブの id と合わせてコミット後に流す。インターフェース変更：`ensure_merge_job` の戻り値を `bool` から作ったジョブの id（`str | None`）にした（呼び出し側は戻り値を使っていない）。既存の `test_transcribe_retry_during_merge_schedules_followup_merge` にイベントの検証を足した。
  - **バックアップ復元のテスト（Phase 3 `test_restore_skips_broken_backup`）**：壊れた候補の名前（`minutes-9999999999999.sqlite`）が `_name_parts` の規約（`minutes-{世代}-{epoch ms}.sqlite`）に合わず、`list_backups` が除いていたため、空・破損のファイルを退ける経路を通っていなかった。`good` より新しい世代の規約どおりの名前にし、復元の前に `list_backups` の順を確かめる。
  - 確認：`verify-design-docs.sh all` が通過（Phase 2 server 145・Phase 3 server 217・Phase 2 client 573・Phase 3 client 608）。Red：作業ツリーの複製でコード修正だけを戻すと、追加・拡張したテスト 4 件がすべて失敗した（p2s / p3s の各 1 件、Phase 2 / 3 client の各 3 件）。バックアップのテストはテストだけの修正なので Red はない。

- 2026-11-14（Phase 2 client / server・Phase 3 server 設計書のレビュー指摘 6 件・未コミット）：6 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-client.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md` のみ。
  - **待機中の `acceptServer()`**：`dispose()` の待機中に編集してからサーバー版を採用すると、`editedWhileDisposing` が残り、`dispose()` がサーバー版を `saved: false` で引き継いで新しいインスタンスが送り直した。採用時に下ろす（後から入った編集は `setDraft` が立て直す）。回帰 2 件（採用前の編集は引き継がない・採用後の編集は引き継ぐ）。
  - **`writeDraft()` の入れ子**：`drafts.set` が同期的に投げると、`catch → reportError → onError → setDraft` の入れ子の `writeDraft` が件数 0 と見て並行に書き始め、その末尾を外側が上書きした。`dispose()` は件数が残るのに決着済みの末尾を待ち続ける（マイクロタスクで回り続け、IndexedDB の完了が来ない）。件数と末尾（gate）を `run()` の前に確定させ、同期的な書き始めは保つ。回帰 1 件。
  - **撮り直しの置き換え（Phase 2 / 3 `handle_transcribe`）**：完了済みの Chunk の再試行が segments をその場で消し、作り直す merge のコミットまで（失敗すればその後も）公開中の版からその区間が抜けた。新しい結果を `staged_segments`（印は `segment_replacements`。0 件の結果も入れ替えるため分けた）に置き、`run_merge` が版を上げるのと同じトランザクションで `repo.promote_replacements` が入れ替える。表は Phase 2 のマイグレーション 5 に足した（未実装なので番号は増やさない）。`UNIQUE (chunk_id, segment_index)`（Invariant 5）は変えない。手動 STT は置き場も消す。Phase 3 は `set_segment_speaker` が置き場にも書き（話者の引き継ぎと分離の再試行で話者を失わない）、`handle_merge` が入れ替え後に言語比率を取り直す。回帰 1 件（merge の失敗で巻き戻り、やり直しで版 2 になる）。完了前の Chunk はその場で置き換える（どの版にも載っていない）。基本設計 §8.6（表）・§9.2「結果の書き込み」・§11 の merge の入力と冪等性も合わせた。
  - **タイムラインの上限（Phase 3 `assemble_timeline`）**：開始時刻が離れた Chunk があると、間の無音を埋めるために際限なく確保した。`MAX_TIMELINE_MS`（4 時間、1 source 約 461 MB）を超えたら確保の前に `InvalidAudioError`（話者分離なしで続行）。既存の設計に会議の長さの上限は無かったので新しく決めた（§3 のリスク表にも記載）。回帰 1 件。
  - **pyannote のテレメトリ**：pyannote.audio 4.x は既定で OpenTelemetry により `otel.pyannote.ai` へ利用状況を送り、`HF_HUB_OFFLINE` では止まらない。`PYANNOTE_METRICS_ENABLED=false` で止める。許す版を `>=3.1,<4.1` に狭め、その全リリースの wheel を確認した（3.1.0〜3.4.0 は送信のコードなし、4.0.0〜4.0.7 は送信の 3 関数すべてがこの変数で止まる。4.0.6 は未公開）。opentelemetry-sdk 1.34.0 で、記録が無ければ送信 0 回を実測。言語判定が同じプロセスで faster_whisper（huggingface_hub）を先に import するので、`_load` での `HF_HUB_OFFLINE` 設定は間に合わなかった。両方の変数を `build_context` の最初で設定する（`_load` にも単体利用のために残す）。`config.yaml` が pyannoteAI の製品パイプライン（`pipelines.pyannoteai.*`。`sdk` は音声を Web API へ送る）を指したら `MODEL_MISSING`。構築後に判定するが、pyannoteai-sdk 0.4.0 の `Client.__init__` は通信しないことを確認した。単体テストは pyannote 本体が要るので無し（3-h の実機確認に 60 秒以上の待ちと 3.x / 4.x の両方を足した）。
  - **分離の lease（Phase 3 `handle_diarize`）**：書き込みの前に `lease_is_current` を見ていなかった。失効していれば何も書かない。回帰 1 件。
  - 確認：`verify-design-docs.sh all` が通過（Phase 2 server 144・Phase 3 server 214・Phase 2 client 569・Phase 3 client 604。p3s は Phase 2 のテストも含む）。追加したテストの Red は実行していない（`writeDraft` の入れ子のテストは、旧コードでは失敗ではなくマイクロタスクの無限ループで止まる）。

- 2026-11-14（Phase 2 client / Phase 3 server 設計書のレビュー指摘 3 件・コミット済み）：3 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md` のみ。
  - **返した後の `acceptServer()`**：`dispose()` が戻り値を返した後でも控えを書き、新しいインスタンスの下書きを後から上書きできた。`setDraft()` と同じく `handedOff` で受け付けず `onError` に知らせる。`dispose()` の待機中（返す前）は従来どおり受け付ける（鎖が空になるまで待たれる）。回帰 1 件。
  - **`load(carry)` の即時書き込み**：引き継いだ内容はメモリ（`unwrittenDraft`）にしかなく、編集も保存もないまま閉じると失われた。最初の await より前に `writeDraft(carry)` で書き始める（成功で `unwrittenDraft` が null、失敗で carry のまま `onError`）。回帰 1 件。既存の「一度も書けないまま再度作り直す」テストは、中間のインスタンスも書けない `deps` に変えて意図を保った。
  - **transcribe 再試行での話者（Phase 3 `handle_transcribe`）**：話者分離の完了後に Chunk の segments を置き換えると、新しい segments は話者なしで、`ensure_merge_job` は分離を作り直さず merge へ進んでいた。置き換える前の segments の話者を、同じ source で時間の重なりが最大のものから移す（`_assign_speakers` を流用）。分離を再実行しないのは、ラベルが振り直されて利用者が付けた名前と食い違うため。回帰 1 件（`test_transcribe_retry_after_diarize_keeps_speakers`）。残課題：分離の実行中に置き換えが起きると、分離は古い segments に割り当てるので新しい segments は話者なしになる（未対応）。
  - 確認：`verify-design-docs.sh all` が通過（Phase 2 server 143・Phase 3 server 211・Phase 2 client 566・Phase 3 client 601）。追加したテストの Red は実行していない。

- 2026-11-14（Phase 2 client / Phase 3 server 設計書のレビュー指摘 6 件・コミット済み）：6 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-client.md`・`docs/design-local-phase3-server.md` のみ。
  - **`NotesStore.dispose()` 中の編集**：`dispose()` が鎖の末尾を 1 回 await した後の `setDraft()` は書き込みを足し、待たれないまま新しいインスタンスの `load()` と競合していた。`dispose()` の開始後の `setDraft()` は書き込みを足さず、最新の状態を戻り値（carry）で引き継ぐ。戻り値を返した後の `setDraft()` は受け付けず `onError` に知らせる。`dispose()` は鎖が空になるまで待つ（`acceptServer` などが待機中に足した書き込みも待つ）。回帰 1 件。
  - **`setDraft()` の写し取り**：`json` を参照のまま持ち、エディタが同じオブジェクトを書き換えると、並んだ書き込みと `doSave` の snapshot が変わった。入口で `structuredClone` する（呼び出しごとに別のオブジェクトなので `stillSame` の参照比較も保たれる）。回帰 1 件。
  - **確定前のバックアップからの復元（Phase 3 `rebuild`）**：DB にない会議だけを作り、既存の行は見なかったので、確定前に取ったバックアップから戻した会議は `recording` のまま `resume_finalized` に拾われなかった。確定前の状態の既存の行は、確定時の控え（`endedAtEpochMs` あり）があれば `finalized` にし、欠けた終了時刻・総フレーム数・停止理由を補う（`RebuildReport.meetings_finalized`）。回帰 1 件（起動時の復旧から `resume_finalized` でジョブができるまで）。
  - **圧縮の一時ファイル（`handle_compress`）**：最終パスへ直接書いてから lease を確かめ、失敗時に最終パスを消していたので、lease を失った旧い試行が別の試行の確定ファイルを上書き・削除できた。試行ごとの `*.staging` に書き、lease の確認と同じ書き込みロックの下で `os.replace`、後始末はその試行の一時ファイルだけ。テストの途中で、旧い試行がエンコード後に WAV の大きさを測って `FileNotFoundError`（一時ファイルが残る）になることが分かったので、大きさはエンコード前に測る。回帰 1 件。
  - **時計の巻き戻り（バックアップ）**：直近が未来なら毎周作り、作った世代（名前の時刻が未来の世代より前）を世代管理が直後に消していた。`backup.generations()` で未来の世代を最も古い扱いにし、`prune_backups`（`now` を追加）・`restore_latest` で使う。`backup_due` は未来の世代を直近として数えない。回帰 1 件。
  - **Chunk の時刻の組（`rebuild`）**：開始だけを検証し、既定の終了（開始 + 長さ）が SQLite INTEGER を超えたり、終了が開始より前だったりした。`_chunk_offsets()` で組として検証し、使えなければ連番から仮定した値にする（それも収まらない連番、2⁶³ 以上の連番のファイルは飛ばす）。既存の parametrize に 2 件追加。
  - 確認：`verify-design-docs.sh server` と `client` が通過（Phase 2 server 143・Phase 3 server 210・Phase 2 client 564・Phase 3 client 599）。追加したテストの Red（修正前のコードで失敗すること）は実行していない。

- 2026-11-14（Phase 2 server / client / 基本設計のレビュー指摘 5 件・未コミット）：5 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2.md`・`docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2-client.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **transcribe の segments 置き換え**：結果のコミット後に lease 切れで回収されたジョブの再試行は `INSERT OR IGNORE` で足すだけで、件数・区切りが変わった新しい結果と前の attempt の行が混ざった。`handle_transcribe` は lease の検査の後、同じ書き込みトランザクションで Chunk の segments を消してから入れる。前の結果のコミット時に作られた merge が回収までに終わっていると、置き換えた区間がその版から消え、一意制約で merge を作り直せない。そのため Chunk が既に `completed` なら完了済みの merge ジョブも消す（手動 STT と同じ。版が上がり、会議は `transcribed`、要約は自動では作り直さない）。§14 本文・§15 の表・Invariant 5 を更新。Phase 3 の `handle_transcribe` は既存 segments があると Live の結果として再利用していたので、再利用を `completed` でない Chunk に限り、`completed` の Chunk は同じく置き換える（§10・Invariant 5 も更新）。Red（Phase 3 の旧コードで旧い segments が残る）を確認。回帰 1 件。
  - **基本設計 §9.3「結果の書き込み」**：segments の書き込みと完了報告を「同じトランザクション」としていたが、詳細設計どおり別のトランザクションと書き直した。その間の lease 切れ（`pending` に戻す・回数切れで `failed`）での収束と、置き換え・merge の作り直しを書く。
  - **基本設計 §9.5 の失敗行と §9.6 の状態遷移**：vad・merge の失敗は再試行のみで除外の対象外と明記。`transcribing --> failed`（transcribe の失敗）を削除し、会議の `failed` は要約の失敗だけで起きると追記。`failed --> transcribing : 再試行` は詳細設計（要約の再試行は `on_summary_started` で `summarizing`）に合わせ、`failed --> summarizing`（要約の再試行・再生成）と `failed --> transcribing`（STT 再実行）に分けた。
  - **`NotesStore.load(carry)` の carry 保持**：引き継いだ内容を書き込みが成功するまで `unwrittenDraft` に持ち、その前にもう一度作り直されても `dispose()` が返す（`carry` が null なら従来どおり）。説明コメントを更新。回帰 1 件（Red は未実行。修正前は 2 回目の `dispose()` が null を返し、IndexedDB の古い `["a"]` を送る）。
  - **§15.1 W8 `setToken` の直列化**：作り直しは直列で、途中に届いたトークンは最新の 1 つだけを持ち、前の作り直しの後に最新のトークンで作り直す。要求を送れるのは最新の `NotesStore` だけ。確認の列に「続けて呼ばれても 1 回だけ送る」を追加。
  - 確認：`verify-design-docs.sh server` と `client` が通過（Phase 2 server 143・Phase 3 server 205・Phase 2 client 562・Phase 3 client 597）。

- 2026-11-13（Phase 2 server / client 設計書のレビュー指摘 2 件・未コミット）：2 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase2-client.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **lease 切れ後の transcribe 再試行**：結果をコミットした後に回数切れで回収された transcribe ジョブを再試行すると、`POST /jobs/{id}/retry` が `completed` の Chunk を `queued` に戻し、再試行がまた失敗すると `on_transcribe_failed` が `completed` を見られず `failed`（書き込み済みの segments が gap）にした。retry は `completed` の Chunk を戻さない（成功すれば `on_transcribe_completed` が `completed` を書き直す）。§14 本文・§15 の表を更新。`routes_jobs.py` は Phase 3 で変更禁止なので Phase 3 にも効く。テストは再試行の失敗を lease 切れの回収で作る（Phase 3 の `handle_transcribe` は既存の segments を再利用して STT を呼ばないので、STT の失敗では再試行が失敗しない）。Red（Chunk が `failed`）を確認。回帰 1 件。
  - **下書きの書き込み失敗後の作り直し（`NotesStore`）**：編集の下書きの書き込みが失敗した後、debounce の保存の前に `setToken` で作り直すと、`dispose()` が保存を止め、IndexedDB に無い最新の編集を失った（`onError` の説明は「debounce の保存で送る」と約束していた）。最後の書き込みが失敗した下書きを `unwrittenDraft` に持ち、`dispose()` が返す（`Promise<Draft | null>`）。新しいインスタンスは `load(carry)` で IndexedDB の下書きより優先する。`Draft` を export。`onError`・`dispose()` の説明と §15.1 W8 を更新。Red（`["a"]` しか残らず最新の `["ab"]` が送られない）を Phase 2 client で確認。回帰 1 件。
  - 確認：`verify-design-docs.sh all` 通過（Phase 2 server 142・Phase 3 server 204・Phase 2 client 561・Phase 3 client 596）。

- 2026-11-13（Phase 2 server / client 設計書のレビュー指摘 3 件・未コミット）：2 件を修正、1 件をスキップした。変更は `docs/design-local-phase2-server.md`・`docs/design-local-phase3-server.md`・`docs/design-local-phase2-client.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **スキップ：`on_merge_completed` で終端の要約ジョブを作り直す**：基本設計 §12.7 が「`transcript_version` が進んだ後の再生成は自動では起動せず、UI の操作でのみ起動する」と決めており、`test_manual_transcribe_of_skipped_chunk_reaches_the_transcript` もその挙動（`transcribed`・要約の版 1）を固定している。`transcribed` の会議に完了済みの要約ジョブが残っても、再生成（`reset_job_for_rerun`）で抜けられる。
  - **`handle_merge` の lease 検査（T-lease-merge を解消）**：書き込みトランザクションの先頭で `lease_is_current` を確かめ、失効していれば transcript・会議・要約ジョブのどれも書かない。§15 の表に行を追加。Phase 3 の `handle_merge` にも同じ修正（`merge_echo` の記録も検査の後）。Red（版が 1 に進み会議が `transcribed`）を確認。回帰 1 件。
  - **Phase 2 client `NotesStore` の下書きの書き込み順**：`setDraft`・`acceptServer`・`doSave` の IndexedDB 書き込みを `writeDraft()` の鎖で発行順に直列化し、`dispose()` は鎖の末尾まで待つ。失敗は鎖の中で `onError` に渡す（`onError` が投げても鎖は止めず `console.error`。`setDraft` の失敗も `onError` に届くようになった）。鎖が空なら呼び出しの中で同期的に書き始める（`then` で遅らせると、待たずに作り直したインスタンスの `load()` が書き込み前を読む。既存テスト 2 件がこれで Red になったので直した）。**実装の `SettingsStore` はトランザクションを同期的に作るので本番では起きない**。`DraftStore` のインターフェースが完了順を保証せず、設計書のテスト自身が順序の入れ替わる Store で検証しているための対策。§10 本文と §15.1 W8 を更新。Red（作り直したインスタンスが `["a"]` を `saved: true` で読み、編集が失われる）を Phase 2 / 3 client の両方で確認。回帰 1 件。
  - 確認：`verify-design-docs.sh all` 通過（Phase 2 server 141・Phase 3 server 203・Phase 2 client 560・Phase 3 client 595、tsc・pyflakes 指摘なし）。`npm run typecheck` 通過、`npm test` 24 ファイル / 498 件通過。
  - **残り（未対応）**：`MERGED_STATUSES` に `summarizing` が含まれるので、要約の実行中に手動 STT（無音 Chunk）を受けると merge が走って会議が `transcribed` に戻り、その後に古い版の要約が `completed` を書く。今回の指摘とは別件。Runner の `_publish_job` のコミット後の読み直しも残る。

- 2026-11-13（Phase 2 server 設計書のレビュー指摘 2 件・未コミット）：2 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-server.md` と `docs/design-local-phase3-server.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **lease 切れ後の要約回収**：`handle_summary` が要約と会議の `completed` をコミットした後、`finish_job` の前に lease が切れて回数切れで回収されると、`on_summary_failed` が会議を `failed` にした。`completed` の会議は変えない（ジョブは `failed` のまま。transcribe と同じ方針）。Runner の失敗経路では `on_summary_started` が `summarizing` にしているので `completed` は来ない。ハンドラの結果とジョブ完了を 1 トランザクションにする案は Runner とハンドラの契約が変わるので採らなかった。§14 の表と本文、§15 の表を更新。Phase 3 の `on_summary_failed` にも同じ修正。Red（会議が `failed`）を確認。回帰 1 件。
  - **lease 切れ後の VAD 再試行**：VAD の結果をコミット → transcribe 完了 → vad ジョブが回数切れで回収 → vad を再試行、の順で Chunk が `queued` のまま止まった。原因は 2 か所。(1) `POST /jobs/{id}/retry` が vad の再試行でも Chunk を `queued` にしていた、(2) `on_vad_completed` が適用済みの Chunk にも結果を書いた（transcribe ジョブは一意制約で作り直されない）。retry は `transcribe_chunk` のときだけ `queued` にし、`on_vad_completed` は `pending` の Chunk にだけ適用する（戻り値 `bool`。`handle_vad` は適用したときだけ VAD の値を書く）。merge は再試行した vad の完了後に Runner の `ensure_merge_job` が作る。`routes_jobs.py` は Phase 3 で載せ直していないので、Phase 3 の `compress_chunk` などの再試行で Chunk が `queued` に戻る問題も同時に直る。Phase 3 の `on_vad_completed` / `handle_vad` にも同じ修正。Red（Chunk が `queued`）を確認。回帰 1 件。
  - 確認：`verify-design-docs.sh server` 通過（Phase 2 server 140・Phase 3 server 202、pyflakes 指摘なし）。`npm run typecheck` 通過、`npm test` 24 ファイル / 498 件通過。client は今回変更なし・未実行。
  - **残り（未対応）**：vad の回収時（`on_job_failed` の vad の分岐）に、結果をコミット済みなら `ensure_merge_job` を呼ぶ照合は入れていない。現状は利用者の再試行まで会議が `transcribing` で待つ（再試行すれば進む）。

- 2026-11-13（Phase 2 server 設計書のレビュー指摘 4 件・未コミット）：4 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-server.md` と `docs/design-local-phase3-server.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **Sweeper のコミット後の読み直し**：`_publish` がコミット後に `db.read()` でジョブと会議を読み直していた。読み取りが失敗するとイベントが失われ、次の周は回収済みのジョブを選ばないので二度と流れない。流す内容（RETURNING の行と、`on_job_failed` の後に読んだ会議）を書き込みトランザクションの中で確定させ、配信だけをコミット後に行う。`_publish(events, jobs, meetings)` に変更（sweeper 内部のみ）。読み取りを失敗させて例外になることを Red で確認。回帰 1 件。
  - **lease 切れ後の transcribe 回収**：ハンドラが Chunk を `completed` にコミットした後、`finish_job` の前に lease が切れて回数切れで回収されると、`on_transcribe_failed` が Chunk を `failed`（gap）に上書きした。`completed` の Chunk は変えない（ジョブは `failed` のまま。再試行・除外のどちらでも gap にならない）。§14 の表と本文、§15 の表を更新。Phase 3 の `on_transcribe_failed` にも同じ修正。Red を確認。回帰 1 件。ハンドラの結果とジョブ完了を 1 トランザクションにする案は Runner とハンドラの契約が変わるので採らなかった。
  - **`handle_vad` の lease 検査**：失効した旧ワーカーの VAD が Chunk を進め、transcribe ジョブを作っていた。2 つの書き込み（モデル未配置の分岐と通常の分岐）の先頭で `lease_is_current` を確かめる。§15 の表に行を追加。Phase 3 の `handle_vad` にも同じ修正。Chunk が `queued` に進むことを Red で確認。回帰 1 件。
  - **テストヘルパー `_expire_exhausted`**：lease 時点の Job（attempts=1）を返していたので、要約のテストが attempts の不一致だけで弾かれていた。`repo.get_job` で読み直して返す（attempts の不一致に頼らない。回収後は `lease_owner` も NULL なので、status の検査だけを切り分けるわけではない）。
  - 確認：`verify-design-docs.sh` 全体通過（Phase 2 server 138・Phase 3 server 200・client 559 / 594）。`npm run typecheck` 通過、`npm test` 24 ファイル / 498 件通過。
  - **残り（未対応）**：Runner の `_publish_job` も同じくコミット後に読み直す（指摘の範囲外）。T-lease-merge と合わせて見直す。

- 2026-11-13（Phase 2 server 設計書のレビュー指摘 3 件・コミット済み e891bad）：3 件とも有効として対応した（スキップなし）。変更は `docs/design-local-phase2-server.md` と `docs/design-local-phase3-server.md` のみ。製品コード（`src/`・`test/`）は無変更。
  - **lease を失った要約の書き込み**：`handle_summary` が lease を確かめずに要約を書き、会議を `completed` にしていた。Sweeper が回数切れで `failed`（会議も `failed`）にした後でも書けてしまう（修正前は会議が `completed` になることを Red で確認）。書き込みトランザクションの先頭で `lease_is_current` を確かめる。Phase 3 の `handle_summary` にも同じ修正。回帰 1 件。
  - **Sweeper の配信**：回収したジョブと会議の状態を SSE に流していなかった（画面が `processing` のまま止まる）。`sweep_once(db, events)` / `run_forever(db, events, stop, …)` に変え、コミット後に `job` / `meeting_status` を流す。`repo.sweep_expired` は件数ではなく戻したジョブ（`list[Job]`）を返す。起動処理（Phase 2 / 3）とテストの呼び出しも更新。配信 0 件の Red を確認。回帰 1 件。
  - **vad / merge の失敗**：`on_job_failed` に分岐を明記し、§14 にジョブ種別ごとの失敗時の状態表を追加。どちらの失敗でも Chunk と会議は変えず（会議の `failed` は merge 済みを意味する）、失敗したジョブの再試行で進む。挙動は従来と同じなので、テストは保存確認 2 件（修正前から Green）。Phase 3 の `on_job_failed` にも同じ分岐。
  - 確認：`verify-design-docs.sh server` 通過（Phase 2 server 135・Phase 3 server 197）。`npm run typecheck` 通過、`npm test` 24 ファイル / 498 件通過。
  - **残り（未対応）**：`handle_merge` も lease を確かめずに書く（今回の指摘の範囲外）。次の作業の T-lease-merge に積んだ。

- 2026-11-13（設計書の厳しめレビュー 3 回目・未コミット）：前回「読んでいない」と残した **Phase 3 server の固有部分**（pyannote・FLAC・scheduler・バックアップ・rebuild・CLI）を、カバレッジの低いファイルから読んだ。欠陥は実験かテストの Red で確かめてから直した。製品コード（`src/`・`test/`・`minutes_local/`）と Phase 1 設計書・クライアント設計書は無変更。
  - **Phase 2 / 3 server（lease 切れの回数上限）**：Sweeper が lease 切れのジョブを回数を見ずに `pending` へ戻していた。実行するたびにプロセスを落とすジョブ（話者分離のメモリ不足など）が、**再起動のたびに永久に実行される**（6 回目も lease できることを Red で確認）。`repo.fail_exhausted_expired` → `pipeline.on_job_failed`（新規。Runner の `_on_failure` と共用）。基本設計 §9 の状態遷移図と Sweeper の行も更新。回帰 2 件。
  - **Phase 2 / 3 server（常駐ループ）**：`JobRunner.run_forever` / `sweeper.run_forever` / Phase 3 の `scheduler.run_forever` が、1 周の例外（DB のロック・ディスク満杯）で Task ごと黙って終わった（以後ジョブが 1 件も動かない）。記録して続ける。回帰 3 件。
  - **Phase 3 server（話者分離）**：実 Provider が Chunk の PCM を単純に連結していて、無音で STT を省いた Chunk 1 つにつき**後ろの話者区間が 30 秒ずつ前へずれた**（`FakeDiarizationProvider` は Chunk ごとの絶対時刻で作るので検出できなかった）。`assemble_timeline()` で絶対時刻に置く。`num_speakers`（人数の指定）に上限を渡していたのを `max_speakers` に。一時 WAV を OS の一時ディレクトリから `{dataDir}/tmp` へ。`HF_HUB_OFFLINE=1`、実行デバイスの指定、Pipeline の差し替え口（`pipeline=`。pyannote なしで本物のコードを通す）。回帰 3 件。
  - **Phase 3 server（バックアップと復旧）**：書きかけのバックアップが正規の名前で残り復元元に選ばれた／バックアップが 1 つもないと壊れた DB のまま**起動できなかった**／復元後にバックアップより後の会議が DB に戻らなかった（`_restored` を捨てていた）／起動のたびにバックアップを作り、再起動 7 回で古い世代が全部消えた。`.part` → 付け替え、検査に通る最新から復元、なければ空で起動、復元後に `rebuild` を自動実行（`AppContext.recovery`、警告を表示）、バックアップは直近から 24 時間で判定。回帰 5 件。
  - **Phase 3 server（rebuild）**：`meeting.json` の型が合わない項目（文字列の時刻、オブジェクトでない最上位など 7 通りを Red で確認）で rebuild 全体が例外で止まった。全項目を検証して既定値に置き換える。確定前の会議は `finalized` ではなく `recording` に戻す（ブラウザの残りの Chunk を 409 で断らない）。`doctor --rebuild` は serve の動作中は断る（ロック）。回帰 4 件。
  - **Phase 3 server（圧縮）**：圧縮の切り替えに lease の検査がなく STT の再実行後も切り替えた／読み取りの直前に置き換わると正常な Chunk を `missing` にした／コミット後・WAV 削除前に落ちると WAV が残り続けた。`read_chunk_pcm()`（行の読み直し）ほか。回帰 3 件。**実コーデックを実行して確認**（soundfile 0.14.0 / libsndfile 1.2.2、往復がビット一致・破損入力は ValueError）。検証スクリプトが `soundfile` を入れて実コーデックのテストを走らせるようにした。
  - **Phase 3 server（CLI・依存）**：`user add` の同名がトレースバック、利用者を失効させる手段がなかった（`user remove` を追加）。本文が参照する extras（`lan`・FLAC・話者分離）が **`pyproject.toml` に定義されていなかった**（§1.1 を新設。`dev` に `cryptography` もなく、テストが import で落ちる状態だった）。
  - 本文：Phase 3 §2.2 / §2.4 / §2.5 / §3 / §11 / §12（実 Provider の契約の表）/ §17 / §18（控えの項目ごとの扱いの表）/ §22（場面ごとの動作の表）/ §23.8 / §24（3-h の実機項目と書き戻す場所）を更新。本文と食い違っていた記述（「`completed` 遷移ごとのバックアップ」「`.flac.part`」「所要時間を記録」）を実装に合わせた。
  - 確認：`verify-design-docs.sh all` 通過（Phase 2 server 131・Phase 3 server 193・Phase 2 client 559・Phase 3 client 594、pyflakes 指摘なし）。Phase 1 埋め込み同期一致。対応表のテスト名は全件の実在を機械的に照合した。新規テストのうち、新しい API を import するもの（Phase 3 の `test_codec_recovery.py`・`test_diarization.py`）は、修正前の Red を 1 件ずつではなく、同じ内容の実験（10 件が失敗）と収集エラーで確認した。
  - **残り（要判断）**：(1) 複数利用者に切り替えると既存の会議（所有者 `local`）が誰からも見えなくなる。引き継ぐ手段を設けるか（Phase 3 §2.5・§3）。(2) `completed` ごとのバックアップをやめ 24 時間ごとにした（判定が 1 時間ごとなので間隔は最長でほぼ 25 時間、作成の失敗が続けばさらに延び、その間の要約・ノートを失いうる）。この方針でよいか。(3) サーバーの通常終了が lease を返さない（Phase 2 server §26 R7）。R1〜R6 は前回のまま。
  - **残り（未対応）**：pyannote 本体・faster-whisper の言語判定・実 TLS は未実行（Phase 3 server §24.3 の 3-h の表）。`__main__.py` の `serve` / `doctor` の本体はテストなし（カバレッジ 48%）。**Phase 2 / 3 のクライアント設計書と Phase 1 設計書は今回読んでいない**。Phase 3 の finalize は圧縮済み Chunk を存在だけで数える（前回からの残り）。

- 2026-11-13（設計書の厳しめレビュー 2 回目・未コミット）：`docs/` の Phase 2 / 3 設計書を、展開したコードの**カバレッジ**（テストが一度も実行していない行）を起点にレビューした。前回までのレビューは「テストが通るか」で見ていたので、Fake Provider が通らない経路（実モデル・CLI・SSE・未テストのエンドポイント）が手つかずだった。見つけた欠陥は実験かテストの Red で確かめてから直した。製品コード（`src/`・`test/`・`minutes_local/`）は無変更。Phase 1 設計書も無変更（src と一致のまま）。
  - **Phase 2 server（SSE）**：`wait_for(gen.__anext__())` のタイムアウトで非同期ジェネレータごと終わり、**最初の keepalive（15 秒の無通信）の次の周回で接続が必ず落ちた**（実験で `RuntimeError: async generator raised StopAsyncIteration` を確認）。`EventBroker.attach()` / `detach()` を足し、SSE はキューを直接待つ。回帰 1 件。
  - **Phase 2 / 3 server（実行デバイス）**：Apple Silicon は区分が `gpu_*` になり `float16` → `device="cuda"` を選んでいた（基本設計 §7.2 は「Apple Silicon は int8」。**開発機の Mac では STT が必ず失敗する**）。`SttCandidate.device` / `STTRequest.device` を足し、CUDA 以外は CPU の int8 にする（`tiers.for_backend`）。`compute_type` から device を推測する箇所をなくした（`gpu_small` の int8 が CPU で走っていた点も直る）。Phase 3 の `FasterWhisperLanguageDetector` も同じ。
  - **Phase 2 / 3 server（モデルの選び直し）**：`ModelSelection` が起動時のままで、後から起動した Ollama・後から配置／取得したモデル・`PUT /settings` の変更が再起動まで反映されなかった。新規 `jobs/selection.py`（`select_models` を bootstrap から移動、`refresh_stt` / `refresh_llm`）。`list_models()` を `SummaryProvider` の Protocol に入れ、「届かない（None）」と「届くがモデルなし（[]）」を区別（後者は `MODEL_MISSING`）。Ollama の 404 は `ModelMissingError`。
  - **Phase 2 server（プロセスプール）**：タイムアウトしたワーカーが止まらずプールを塞ぎ、ワーカーが落ちると `BrokenProcessPool` のまま以後の STT が全滅した（基本設計 §5.1 の「プールの再生成」が未設計）。`PoolExecutor` がプールを作り直す。巻き込まれたジョブは `INTERNAL`、原因のジョブは `OOM`。実プロセスのテスト 2 件。
  - **Phase 2 / 3 server（ダウングレード）**：同じモデルで 2 件が OOM すると 2 段落ちた／未配置の段へ落とすと `MODEL_MISSING` で止まった／落としても前のモデルをワーカーが握ったままだった／`"cuda"` を含むだけで OOM 扱いにしていた。それぞれ修正（`is_oom_message`）。
  - **Phase 2 server（モデル取得）**：`large-v3` のファイル名が違う（`vocabulary.json`・`preprocessor_config.json`。2026-11-13 に配布元の一覧で確認）、リダイレクト先 `us.aws.cdn.hf.co` が allowlist 外で**全モデルの取得が失敗**、しかも失敗がバックグラウンドのタスクの例外として消えていた。リダイレクトは要求の前に検査、`model.bin` を最後に取得、結果は新規 `ModelDownloads` → `GET /v1/models` の `downloads`。
  - **Phase 2 / 3 server（操作系エンドポイント、すべて未テストだった）**：録音中の `transcript/rerun` が会議を `transcribing` に進め**以後の Chunk の PUT が 409**になった／無音 Chunk の手動 STT を `skipped` 以外に呼ぶと Chunk が `queued` で固まり、成功しても transcript に入らなかった／`PUT /settings` が無検証で、モデル指定を外す手段がなかった／存在しない会議の `exclude-failed` が 500。前提条件を §21.3 の表にし、回帰 7 件（すべて修正前に Red）。
  - **Phase 2 client**：`Phase2Client` が成功応答を `json as T` で通していた（CLAUDE.md「サーバー応答は型ガードを通す」に反する。Phase 3 はデコーダ方式で対処済みだった）。デコーダ 11 個を `contracts-phase2.ts` に足し、`meetingId` の一致まで見る。フィクスチャはサーバー設計書を展開して取得した実応答。新規 `test/phase2-client.test.ts` 5 件（3 件は修正前に Red）。
  - 確認：`verify-design-docs.sh all` 通過（Phase 2 server 128・Phase 3 server 164・Phase 2 client 557・Phase 3 client 592、pyflakes 指摘なし）。Phase 1 埋め込み同期 DIFF 0。`test_stt_runtime.py` の 17 件は新しい API を import するため、修正前の Red は収集エラーとして確認（1 件ずつの Red ではない）。
  - **残り（未対応・要判断）**：Phase 2 server §26 に R1〜R6 として記載（取得中の health `degraded`、`vad_sampling_ratio` を読むコードがない、LLM の OOM 時の縮退、SSE の job が snake_case、`If-Match` なしの上書き、要約実行中の STT の排他）。**Phase 3 固有の部分（pyannote・FLAC・LAN / TLS・scheduler・rebuild）は今回読んでいない**（カバレッジは `pyannote_provider.py` 0%・`codec.py` 52%・`scheduler.py` 59%・`__main__.py` 28%）。`__main__.py`（`serve` / `doctor`）は両フェーズともテストなし。Phase 2 / 3 の画面層は未決事項 D1・D2（Phase 2 client §15.2）の判断待ちのまま。Apple Silicon の実機で `doctor` と実モデルの STT を確かめる（Step 2-b）。

- 2026-11-12（PR #14 の 7 回目の指摘・未コミット）：CodeRabbit 6 件（nitpick 1 件を含む）を検証し、すべて有効として対応した（スキップなし）。新規テストは修正前の設計書で Red を確認（Phase 2 / 3 の両方）。製品コード（`src/`・`test/`）は無変更。
  - **Phase 2 client §11 `jobs_loaded`**：アクションに `meetingId`（`JobListResponse.meetingId` を渡す）を足し、表示中の会議と違えば捨てる（`transcript_loaded` と同じ）。会議の切り替え前の一覧取得の後着が新しい会議の jobs に混ざっていた。会議切り替えのテストに 2 段の確認を追加。Phase 3 client は `state.ts` を載せ直していないので対象外。
  - **Phase 2 / 3 client `backfill()`**：`failed` を `onError` より先に立て、`onError` の例外は `console.error` に記録して続ける。`onError` が投げると保留の解放と取り直しの予約が飛んでいた。回帰 1 件。
  - **Phase 2 / 3 client `FetchEventSource.run()`/`pump()`**：listener の例外で抜けたとき、`pump` がストリームを `reader.cancel()` し、`run` の catch で `controller.abort()` する（`this.controller = null` の前）。接続が開いたまま残っていた。回帰 1 件。
  - **Phase 2 server 修復（PUT 再送）**：照合を `pipeline.chunk_file_intact()`（`to_thread`）に替え、読めないファイルで 500 にせず書き戻す。未使用になった `sha256_file` の import を削除。Phase 3 は `_stored_chunk_intact` が `OSError` を受けていなかったので同じく欠損扱いにした。回帰 1 件（root では skip）。
  - **Phase 2 / 3 server finalize**：書き込みトランザクションで読み直した会議が `None`（照合中に削除）なら 404。従来は「finalized」の成功応答を返していた。回帰 1 件。
  - **nitpick `scripts/extract-design-code.py`**：argparse 化。不明なオプション・`--help` はファイルを開く前に終了コード 2 で止まる（従来は `--` で始まる未知の引数を黙って無視）。
  - 追加の指摘 2 件（同日・有効）：**Phase 2 / 3 client `FetchEventSource`** の再接続で出す error を `emitError()` で listener ごとに例外を受けて配る（`run()` の try の外なので、投げると `waitBeforeRetry()` に進まず再接続が止まり、残りの listener も呼ばれなかった）。回帰 1 件。**Phase 2 server** の修復テストの skip 条件を `not hasattr(os, "geteuid") or os.geteuid() == 0` にした（Windows で収集時に AttributeError。chmod(0) で読めなくもできない）。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過。`verify-design-docs.sh all`：Phase 2 server 102 件・Phase 3 server 138 件・Phase 2 client 552 件・Phase 3 client 587 件、pyflakes 指摘なし。

- 2026-11-12（PR #14 の 6 回目の指摘・244090c でコミット済み）：CodeRabbit 4 件を検証し、3 件を修正、1 件をスキップした。新規テストは修正前に Red を確認。製品コード（`src/`・`test/`）は無変更。
  - **スキップ：Phase 2 client `NotesStore.save()`**（送信の完了後に dirty なら schedule）：送信中の編集は `setDraft` がタイマーを予約し、`doSave` も `stillSame` が false なら `schedule()` を呼ぶので、dirty のまま予約なしで残る経路がない。
  - **Phase 2 / 3 server（`chunk_file_intact`）**：照合中のファイルシステムのエラー（権限・照合中の削除など）を `OSError` で受けて False（欠損）にする。存在確認も `is_file()` に変更。起動時の回収がサーバーの起動ごと止まらず、finalize も 500 ではなく 409 になる。回帰 1 件。
  - **Phase 2 / 3 server（`X-Chunk-Meta`）**：`vadScore` / `hasVoice` を必須にし、欠落を既定値（0 / True）で補わない（`hasVoice` を True で補うと無音の Chunk まで文字起こしに回る）。§21 の照合表も「どちらも必須」に更新。テストの `_meta` 2 か所に両フィールドを追加し、欠落の 2 ケースを追加（回帰 2 件）。
  - **Phase 2 / 3 server（finalize）**：`chunk_file_intact`（sha256 でファイル全体を読む）を `asyncio.to_thread` で実行し、イベントループを塞がない。書き込みトランザクションの前のまま。非ブロックを確かめるテストはなし（既存の finalize のテストで挙動が同じことを確認）。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過。`verify-design-docs.sh all`：Phase 2 server 100 件・Phase 3 server 136 件・Phase 2 client 549 件・Phase 3 client 584 件、pyflakes 指摘なし。
  - 残り：リポジトリの Phase 1 サーバー（`minutes_local/phase1.py`）は `vadScore` / `hasVoice` を既定値で補ったまま（Phase 2 で置き換える対象。§25 Step 2-a）。

- 2026-11-12（PR #14 の 5 回目の指摘・未コミット）：CodeRabbit 5 件（nitpick 1 件を含む）を検証し、すべて有効として対応した（スキップなし）。新規テストは修正前に Red を確認（nitpick のテスト強化は現行の挙動の確認）。製品コード（`src/`・`test/`）は無変更。
  - **Phase 2 client §15.1 W2**：テストの期待値を §4 の 1 に合わせた。ロックが `heldLocks` に入るのは、Mic か System のメモリ待機が残るときと Mic の最終保存に失敗したときだけ。Mic が保存しきり両方空なら Mic の `stop()` が解放済みで、System の失敗で reject しても `heldLocks` には入らない。
  - **Phase 2 client §10 NotesStore**：`doSave` は保存後の控え（新しい revision）の書き込みを `await` してから返す。`dispose()` はその完了まで待つ（`void` で投げていたので、作り直したインスタンスの `load()` が古い revision の控えを読んで conflict になった）。書き込みの失敗は新規の任意 dep `onError` に渡す（サーバーには保存済みなので状態は saved のまま。未処理の reject にしない）。回帰 2 件。
  - **Phase 2 / 3 client（`request`）**：成功応答の本文を `res.json().catch(() => null)` で読んでいた。読み取り中の中断・通信断は外の catch で TIMEOUT / NETWORK に、壊れた JSON（`SyntaxError`）は成功応答なら `MALFORMED`、エラー応答なら従来どおり status で返す。204 は本文なし。回帰 3 件（Phase 2 の 2 件は Phase 3 でも走る）。
  - **Phase 2 / 3 server（`resume_finalized`）**：始める前に finalize と同じ規則（source ごとの連番の連続、新規 `pipeline.chunk_file_intact()`）でファイルを照合し、欠損・破損があれば `finalized` のまま残す（直れば次の起動で拾う。件数は `resume_finalized_skipped` の metric）。`chunk_file_intact` は Phase 3 の pipeline（全文差し替え）で圧縮済みを存在だけで見る形にし、両 Phase の finalize もこれを使う。sha256 は書き込みロックの外で計算。引数に `data_dir` を追加（呼び出し元は両 Phase の `__main__`）。既存テストに破損と修復の場合を追加。
  - **Phase 3 client（nitpick）**：STORAGE の再同期テストで、積んだ 1 件がサーバーに 1 回だけ届くこと（`putCount`・`arrivalOrder`）まで確かめる。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過・Phase 1 埋め込み同期一致。`verify-design-docs.sh all`：Phase 2 server 97 件・Phase 3 server 133 件・Phase 2 client 549 件・Phase 3 client 584 件、pyflakes 指摘なし。
  - 残り：Phase 1 の `src/api/local-saver.ts`・`meeting-registrar.ts`・`backend-health-monitor.ts` も成功応答の本文を `json().catch(() => null)` で読む（読み取り中のタイムアウトが壊れた応答と区別されない）。今回の指摘範囲外。要否を判断する。`NotesStore.setDraft` / `acceptServer` の控えの書き込みも `void` のまま（失敗が未処理の reject になりうる）。

- 2026-11-12（PR #14 の 4 回目の指摘・未コミット）：CodeRabbit 8 件を検証し、すべて有効として修正した（スキップなし）。新規・変更テストは修正前に Red を確認（ルートの ACL 失敗時に配下へ触らないテストと Windows の st_mode のガードは、旧コードでも通る／mac では実行されない保存確認）。製品コード（`src/`・`test/`）は無変更。
  - **Phase 2 / 3 client（SSE の保留）**：補完の途中で再接続したら、前の接続の保留を捨てずに新しい補完を始める前に流す（「前の保留 → 新しい補完 → 新しい保留」の時間順）。捨てると補完に含まれない `progress` と、新しい補完も失敗したときの status を失った。既存テスト 1 件の期待値を更新、回帰 1 件。Phase 2 サーバーは `progress` を送らない（Phase 3 は Live の 1 種だけ）ので、切断中に落ちた `progress` を補完する経路はない。
  - **Phase 2 / 3 client（バックオフ）**：`FetchEventSource` は 200 を受けただけではバックオフを戻さない。`SSE_STABLE_MS`（30 秒、keep-alive 2 回分）切れずに続き、その間にデータを 1 回以上受け取った接続の後で戻す（判定タイマーは finally で止める）。回帰 1 件。
  - **Phase 2 client（reducer）**：`meeting_loaded` で別の会議を開いたら会議ごとの状態（transcript・summary・jobs・progress・stale の印）を捨て、表示設定（backend・showRejected・confidenceDimBelow）は残す。transcript / summary の応答は表示中の会議と違えば捨て、版の比較は同じ会議の中だけで行う。**前回入れた版の比較の退行**（会議 A の v3 を表示中に B を開くと B の v1 を捨てた）を直したもの。回帰 1 件。
  - **Phase 2 / 3 server（icacls）**：ルートを先に `/inheritance:r /grant:r *SID:(OI)(CI)F` で締め、既存の配下を名前順に 1 件ずつ `/reset`（ディレクトリは `/T`）。ルートには `/reset` も再帰もかけない（前回の「`/reset /T` を先に」は、再起動のたびに締めたルートを親の継承へ戻し、2 回目が失敗すると緩いまま残った）。**前回分を一部戻した**：ルート自身に付いた他の主体への明示 ACE は消えない（付けられるのは所有者か管理者だけで、ACL では防げない。docstring に記載）。テストを順序検証に変更、ルート失敗時に配下へ触らないテストを追加。
  - **Phase 2 / 3 server（トークン）**：新規 `acquire_data_dir_lock()`（`data_dir/serve.lock` を flock / msvcrt で排他）。`serve` は migrate より前に取り、取れなければトークンを作り直さずに終了（別ポートの 2 つ目の `serve` が動いているサーバーのトークンを壊さない）。回帰 1 件。
  - **Phase 2 / 3 server（移行した会議）**：新規 `sweeper.resume_finalized()`。`serve` の起動時に `finalized` のまま止まった会議（Phase 1 で確定した会議、Phase 3 の `doctor --rebuild` が復元した会議）へ `on_finalized` を呼ぶ（`transcribing` に進むので 2 回目は拾わない。`insert_job` は冪等）。Phase 3 では diarize が既定の False になる。回帰 1 件。
  - **Phase 2 server（テスト）**：トークンの st_mode の assert を Windows 以外に限定、Unix 用の restrict のテストは Windows で skip。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過・Phase 1 埋め込み同期一致。`verify-design-docs.sh all`：Phase 2 server 97 件・Phase 3 server 133 件・Phase 2 client 545 件・Phase 3 client 579 件、pyflakes 指摘なし。設計書冒頭の件数も実測値に更新。
  - 残り：icacls・msvcrt のロックは Windows 実機で未確認。SonarCloud の S8707 3 件は前回の判断待ちのまま。

- 2026-11-12（PR #14 の 3 回目の指摘・未コミット）：CodeRabbit 5 件を検証し、すべて有効として修正した（スキップなし）。新規・変更テスト 3 件はすべて修正前に Red を確認。製品コード（`src/`・`test/`）は無変更。
  - **Phase 2 client §15.3**：Step 2-d2 の W8 が `NotesStore` を生成するのに、§10 NotesStore は後の 2-g1 にあった。§10 と `notes-store.test.ts` を 2-d2 へ移し、2-g1 はノートの編集 UI（D2 の決定後）だけにした（§15.2「W1〜W8 は D2 を待たずに進められる」と一致）。
  - **Phase 2 client §11**：`transcript_loaded` / `summary_loaded` は、表示中より古い版の応答なら捨てる（後着した v2 が v3 を巻き戻し、stale の印は消えているので取り直されなかった）。同じ版は受け入れる。回帰 1 件。Phase 3 は `state.ts` 変更なしなので同期先なし。
  - **Phase 2 / 3 server**：`restrict_to_current_user()` の Windows 分岐は、先に `icacls <dir> /reset /T /Q` でツリー全体の明示 ACE を消して継承に戻し、その後で `/inheritance:r /grant:r *SID:(OI)(CI)F`（`/inheritance:r` だけでは他の主体への明示 ACE がルート・既存の配下に残った）。既存テストを 2 回の呼び出しの順序検証に変更。
  - **Phase 3 client**：`MeetingEventsClient.receive()` は補完中でも `live_segment` を保留せず即座に `onLiveSegment` へ渡す（ペイロードで判定。status などは従来どおり保留）。補完中の再接続で保留ごと捨てられ、次の poll まで出なかった。回帰 1 件。
  - **scripts**：`verify-design-docs.sh` は `VERIFY_DIR` 未指定時の一時ディレクトリを EXIT の trap で消す（INT / TERM も EXIT を通す）。`VERIFY_DIR` 指定時は残す。成功・失敗の両方で消えることを確認。
  - **SonarCloud（Quality Gate: Security Rating C）**：PR の脆弱性 5 件のうち `npx` の 2 件は既に CLOSED。残りは `scripts/extract-design-code.py` の S8707（コマンドライン引数による Path Traversal、27・44・45 行）の 3 件で、コードは変えていない。taint の経路を見ると、`commonpath` のガードは比較の基準 `out` 自体が `sys.argv` 由来なので、設計書の見出しのパスしか拘束しない（Sonar の判定は taint モデル上は正しい）。`open(doc)` は無検査。実害は、引数を操作されたエージェントが `<out>/{src,test,tests,minutes_local}/…`・`<out>/pyproject.toml` を書く、任意ファイルから見出し付きブロックを読む、の範囲。shell:S7679（`verify-design-docs.sh` の `init_packages` の `$1`）は `pkg_root` に代入して修正済み。**要判断**：SonarCloud で 3 件を Safe / Accept にする（推奨）か、信頼できる基準（`__file__` から求めたリポジトリの `docs/`、一時ディレクトリ）の内側に引数を限定する（`VERIFY_DIR` の置き場所が制限される。Sonar が認識するかは再解析まで不明）。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過。`verify-design-docs.sh all`：Phase 2 server 94 件・Phase 3 server 130 件・Phase 2 client 542 件・Phase 3 client 576 件、pyflakes 指摘なし。
  - 残り：`/reset /T` と `/inheritance:r` の間は親の ACL を一時的に継承する（docstring に記載）。icacls の実挙動は Windows 実機で未確認（前回の残りと合わせて確認する）。

- 2026-11-12（PR #14 の追加指摘・未コミット）：CodeRabbit 10 件を検証し、すべて有効として修正した（スキップなし）。新規テストはすべて修正前に Red を確認（JSON 破損の 1 件のみ、現行の挙動を固定する保存確認で修正前から Green）。
  - **Phase 1 src**：`finalizer.ts` の `GET /chunks` の本文読み取りで `null`（壊れた応答）にするのは `SyntaxError` だけにし、abort 以外の通信エラー（`TypeError` など）も `network` として返す（回帰 1 件・保存確認 1 件）。Phase 1・Phase 2 client の設計書に同じ差分を反映。
  - **Phase 2 / 3 client**：`MeetingEventsClient` の補完が失敗したら、同じ接続のまま 1・5・15 秒後に最大 3 回取り直す（新規 export `BACKFILL_RETRY_DELAYS_MS`。再接続・close で取り消し、取り直しも保留からやり直す）。`fetchJobs` / `fetchMeeting` のコメントに「期限までに必ず settle する」契約を明記（`Phase2Client` の `timeoutMs` が本文読み取りまで覆う）。`NotesStore.dispose()` を `Promise<void>` にし、送信中の PUT の完了を待つ（待たずに作り直すと、新しいインスタンスが確定前の revision を読み、保存中の編集が 409 の競合になった）。配線表 W8 に「`dispose()` の完了を待ってから `load()`」を追記。回帰 3 件。
  - **Phase 2 / 3 server**：finalize は件数・連番が合っていても、欠損・破損した登録済み Chunk が 1 件でもあれば 409（期待より多く登録され、余りが壊れたまま確定した）。§21 の照合表も更新。データディレクトリの権限は新規 `restrict_to_current_user()`：Unix は 0700、Windows は `icacls` で継承を外し、`whoami /user` で得た現在のユーザー SID にだけ付与（昇格の有無で付与先が変わらない。SID が取れなければ起動を止める）。回帰 4 件（Windows 分岐は `sys.platform` と `subprocess.run` を差し替えて確認）。
  - **Phase 3 server**：rebuild は `meeting.json` の `endedAtEpochMs` が 0 以上・SQLite INTEGER 内の整数でなければ `None` にして復元を続ける（`_stop_metadata` と同じ判定を `_is_sqlite_epoch_ms` に切り出し）。再 PUT の修復判定は圧縮済み Chunk も `read_pcm` で復号して WAV の sha256 と照合し、壊れていれば WAV に書き戻して `registered` にする。`FlacCodec.decode` は libsndfile の例外（RuntimeError 系）を `ValueError` に包み、`AudioCodec.decode` の約束（壊れた入力は ValueError）にそろえた（STT 側の `read_pcm` もクラッシュせず `InvalidWavError` になる。FLAC の分岐は soundfile 未導入の検証環境では未実行）。回帰 7 件。
  - **scripts**：`verify-design-docs.sh` は `server` / `client` / `all` 以外の対象を exit 2 で拒否（何も検査せずに OK と出していた）。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 498 件通過・Phase 1 埋め込み同期一致。`verify-design-docs.sh all`：Phase 2 server 94 件・Phase 3 server 130 件・Phase 2 client 541 件・Phase 3 client 574 件、pyflakes 指摘なし。設計書冒頭の検証件数も実測値に更新。
  - finalize の新しい 409 は、期待件数より多く登録され余りが壊れた場合だけに効く。Phase 1 の Finalizer は期待件数を「IDB とサーバー登録済みの連番の最大 + 1」で作るので余りも数に入り、壊れた余りは従来から件数不一致の 409 になる（既存クライアントに新しい再送ループは生じない）。
  - 残り：`restrict_to_current_user()` の Windows 分岐は実機（昇格・非昇格の両方で起動）で未確認。Phase 3 の finalize は圧縮済み Chunk を存在だけで数える（修復判定と違い復号しない）。確定 API の `endedAtEpochMs` に上限がなく、2**63 以上で 500 になりうる（今回の指摘範囲外。要否を判断）。

- 2026-11-12（PR #14 のレビュー指摘・SonarCloud・未コミット）：CodeRabbit 18 件と SonarCloud の Security 指摘 5 件を検証し、すべて有効として修正した（スキップなし）。
  - **Phase 1 src**：`finalizer.ts` の `GET /chunks` で、本文の読み取り中のタイムアウト（abort）を壊れた応答（`malformed`）ではなく `network` として返す（回帰テスト 1 件、修正前に Red を確認）。Phase 1・Phase 2 client の設計書にも同じ差分を反映。
  - **Phase 2 / 3 server**：finalize の `meeting_status` 通知を `meeting.json` の書き出し（507 になりうる）より先に行う。作成・再送の `meeting.json` を DB の会議行から書く（Phase 2 は `_meeting_json`、Phase 3 は `write_meeting_json`）。`serve` は待ち受けポートを確保（新規 `bind_listen_socket`）してからトークンを作り直す。確定・Live STT と Live 結果の再利用は lease を先に検査する（segments が空でも旧ワーカーが完了にしない）。`fchmod` がない環境（Windows の Python 3.12 以前）では `chmod`。Phase 3 の移行 012 は旧ディレクトリを `.migrate-012/` へ退避してから統合し、作業場所は 012 の記録のコミット後に片付ける（会議 ID `local` で他の会議の録音ごと消えた）。
  - **Phase 2 / 3 client**：SSE は初回接続でも補完し、補完中の live イベントは保留して補完の後に流す（世代番号で古い接続の補完を捨てる）。`FetchEventSource` に接続期限 10 秒と無通信 45 秒の監視（新規 export `SSE_CONNECT_TIMEOUT_MS` / `SSE_IDLE_TIMEOUT_MS`）。補完中の保留は接続ごとにやり直す（前の接続の古い status を流さない）。stale の版の印は大きい方を残す。`NotesStore.dispose()` を追加（送信中の保存が終わっても送り直しを予約しない）。配線表 W2（ロックは Mic の `RecordingController`、`finally` で受け取る）・W7・W8・W11 と 2-h1 を更新。
  - **scripts**：抽出の閉じフェンスを CommonMark どおり（同じ文字・開き以上の長さ）に、出力先の外へのパスを拒否（Sonar S8707）。verify は `VERIFY_DIR` を絶対パス化、抽出を関数化、pyflakes の指摘と失敗を NG に、`npx` をやめて `node_modules/.bin` を直接使う（Sonar S6505）。
  - 確認：`npm run typecheck` 通過・TypeScript 24 ファイル / 496 件通過。`verify-design-docs.sh all`：Phase 2 server 90 件・Phase 3 server 119 件・Phase 2 client 30 ファイル 536 件・Phase 3 client 34 ファイル 569 件、pyflakes 指摘なし。新規テストは `bind_listen_socket` 以外、修正前のコードで Red を確認。
  - 残り：SonarCloud の再解析で S8707（`open(doc)` の 26 行目）が残る場合は、CLI 引数の読み込みなので SonarCloud 上で「Safe」とするかを利用者が判断する。

- 2026-11-12（設計書レビュー・未コミット）：`docs/` の設計書を、コードブロックを実ファイルに展開して tsc・Vitest・pytest を回す方法でレビューし、見つけた不整合を修正した（製品コード `src/`・`minutes_local/`・`test/`・`server_tests/` は無変更。Phase 1 設計書も無変更で src と一致のまま）。
  - **Phase 3 server**：(1) マイグレーション番号が Phase 2 の 008（`sync_samples`）と衝突し、Phase 3 の列追加が丸ごと適用されなかった → 009〜012 に振り直し。(2) 全文差し替えの 14 ファイル＋テスト 2 ファイルが古い Phase 2 を元にしており、fencing token（`finish_job` / `insert_segments` の `attempts`）・`sync_samples`・要約の `quote` / `evidenceSpan`・docstring が巻き戻る状態だった → Phase 2 現行に Phase 3 の差分だけを載せ直した。(3) Live STT の書き込みにも fencing を適用。(4) `meeting.json` を `write_atomic`（一意な一時ファイル）で書き、終了時刻のキーを Phase 1/2 と同じ `endedAtEpochMs` に統一。(5) `on_finalized` に話者分離フラグを渡す。
  - **Phase 2 server**：Phase 1 互換ルートが実装済みの `minutes_local/phase1.py` より緩かった → 会議 ID の形式検査（`..` を登録できると `DELETE` の `rmtree` がデータディレクトリの外へ届いた）、PUT のヘッダ・`X-Chunk-Meta` の検証、破損ファイルの再送による修復、確定の連番検査・キー検査、作成時の `meeting.json`、CORS（`http://127.0.0.1:5173`）と preflight、422 / 500 の `ApiErrorBody`、起動ごとのトークン再生成を追加。確定の再送で `meeting_status: transcribing` を流し直す不具合、Chunk 0 件の会議が `transcribing` で止まる不具合も修正。`web_dir` によるアプリ配信を追加（基本設計 §15・Phase 3 LAN モードの前提だったがコードがなかった）。`server_tests` 10 件の内容を `tests/test_phase1_server_compat.py`（43 件）へ移植し、変更前の設計では失敗することを確認。移行手順を §1.2 に追加。
  - **Phase 2 client**：Finalizer が Phase 1 現行から離れた再実装で、Phase 1 のテスト 22 件を壊していた → 「Phase 1 現行 + 2 系統の差分」に作り直し、`FinalizeResult` は変えない（Phase 1 側の変更は `test/app.test.ts` の 1 か所）。SSE の復号を `TextDecoder` に変更（TS 7 の型エラー）。アプリへの組み込みが未記載だったので、配線表・未決事項・ブラウザ側の実装順序を §15 に追加。
  - **Phase 3 client**：`events.ts` が「全文」と言いながら `FetchEventSource` を省いていた → 全文に。非 loopback の http の拒否文言を `disallowed host` 始まりに（Phase 1 のテストが通る）。逆同期テストが Scheduler の内部状態に依存していた点を修正。
  - 追加：`scripts/extract-design-code.py`・`scripts/verify-design-docs.sh`。`CLAUDE.md` と `design-doc-sync` スキルに手順を追記。
  - **未決事項（利用者の判断待ち、Phase 2 client §15.2）**：画面の描画方式（素の DOM か UI フレームワークか）とノートのエディタ（BlockNote は React が必要）。外部依存の追加を伴う。決まるまでサーバー側の全 Step と、ブラウザ側の録音・確定・SSE の部分は進められる。
  - 残課題（設計書に未反映・次回のレビュー対象）：Phase 3 の `routes_jobs.exclude_failed` が話者分離フラグを渡さない（Phase 2 のファイルを変更禁止にしているため。除外後に話者分離を飛ばして merge へ進む）／Phase 3 の圧縮が `size_bytes` を圧縮後の値に書き換える（`GET /chunks` の `sizeBytes` が変わる）／Phase 2 `request_rerun_stt` の冗長な UPDATE と未使用変数／Phase 2・3 の画面層（DOM）のコードは設計書にない。

- 2026-11-12（ドキュメント整理・未コミット）：リポジトリ直下に配置していた基本設計書・詳細設計書 6 ファイル（`design-local-phase1.md` / `design-local-phase2.md` / `design-local-phase2-client.md` / `design-local-phase2-server.md` / `design-local-phase3-client.md` / `design-local-phase3-server.md`）を `docs/` 配下へ移行した。あわせて関連ドキュメント（`README.md`・`CLAUDE.md`・`PROGRESS.md`・`.claude/skills/design-doc-sync/SKILL.md`・`.claude/skills/implement-design-step/SKILL.md` および各設計書ヘッダ）へ移行した旨と新パスを反映し、同期スクリプト（`scripts/sync-design-code.mjs`・`.claude/skills/design-doc-sync/scripts/check_design_sync.py`）の既定パスを更新した（製品コードの変更なし）。
- 2026-11-10（63 回目・未コミット）：レビュー指摘 18 件を検証し 7 件を修正、11 件スキップ。(1) `pendingCountsText` の最大の連番・endFrame を Math.max への展開でなくループで求める（`hasSequenceGap` も。30 万件で RangeError になった）。(2) 直接送信の PUT が成功したら（DB 未登録でも）`health.lastSuccessfulLocalSaveAt` を `performance.now()` で更新（56 回目は読む箇所がないためスキップしたが、62 回目で Scheduler 側を performance 時計に揃えたので経路を揃えた）。(3) Controller は `createMediaStreamSource` が使うトラック（Web Audio の仕様どおり id 最小、新規 `selectSourceTrack()`）だけを切断監視する（53 回目のスキップを変更。1 本なら挙動は同じ）。(4) `BackendHealthMonitor.checkOnce()` の失敗応答・例外の経路にも、開始時と現在のトークンの比較を入れる（古いトークンの失敗が新しいトークンの HEALTHY・capabilities を消した）。(5) サーバーが受け付けない停止の検出時刻（NaN・小数・負数）は、Controller と App（`unsavedStops`）が記録せず未観測として停止を完了する。復旧は不正な観測（不明な理由も）を片方だけの行と同じく両方外して書き直し、Finalizer は不正な保存値を省いて確定する（新規 `isValidStopObservation()` / `isValidStopDetectedAt()`。55 回目の懸念どおり `put()` では拒否しない）。(6) ネットワーク失敗の再試行の予約が発火して会議ロックが使用中だったら、間隔を延ばして予約し直す（`MEETING_BUSY_IN_THIS_TAB` / `MEETING_LOCKED_BY_OTHER_TAB` を export。60 回目のスキップを変更：別タブの起動時復旧が一時的にロックを持つと、確定されないまま予約が消えた）。(7) `main.ts` の「書き出し」は `discardableMemoryBacklog()` の会議の分も同じ書き出しに入れ、破棄の確認は書き出しに含めた会議だけに出す（60 回目のスキップを変更。現状の経路では差が出ないが、保証をコードで閉じた）。スキップ：Stop ボタンの件（`releaseRecording` が解放時に有効化し、A の遅い完了は `recording` が B なので早期 return 済み）、手動再試行の通知（`manualRetryNeedsNotice()` が同じ理由の失敗も出す。57 回目に対応済み）、Phase 2 client の `stop()` の両方失敗（62 回目に `AggregateError` で対応済み）、`dispose()` 時のロック（src から呼ばれず、`heldLocks` も解放しない）、NETWORK 失敗後の中止済み Chunk の再投入（直後の pump の `markAllPendingUnavailable()` が中止を確かめて外すことをプローブで確認。pending は 0 に戻る）、`markAllPendingUnavailable()` の中止判定失敗（50 回目と同じ。再開可能な状態の間の書き換えだけで、次の pump で読み直す）、復旧の状態不一致時の `SAVING` 再送（44 回目と同じ。停止したタブのスケジューラが送り、確保の照合で二重送信に耐える。タブを閉じていれば次回起動で復旧）、読めなかった会議の同じ実行内での読み直し（56 回目と同じ）、`put()` の 401 とトークン確認の間の隙間（57 回目と同じ。間にタスク境界がない）、内訳の不完全表示をサーバー停止中に保つ件（50 回目と同じ）、drain で直接送った末尾のフレーム数の件（最終保存に成功していれば flush 後の値が IDB にあり、失敗時は `unsavedStops` が同じ `sessionClock` を持ち、離脱確認も続く。IDB に書けない状態でほかに残す先がない）。回帰テスト 14 件（内訳 1・Controller 5（時刻 1・トラック 1・検出時刻 3）・Monitor 2・Finalizer 4・復旧 1・App 1。修正前の Red を確認）。保存確認のテスト 2 件（トラックの「登録前に終了」・Monitor の「トークン不変なら従来どおり UNREACHABLE」。修正前から通る）。実機確認に追加：README「次の実機確認」6（確定中止後の書き出しに中止した会議の WAV が入り、破棄の確認がその会議だけに出る）。インターフェース変更：`selectSourceTrack()`・`isValidStopObservation()`・`isValidStopDetectedAt()`・`MEETING_BUSY_IN_THIS_TAB`・`MEETING_LOCKED_BY_OTHER_TAB` を export（既存の呼び出し元の変更なし）。`main.ts` は Vitest 対象外（typecheck のみ）。TypeScript 495 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文（§12 停止理由、§15 トラック監視・直接送信、§18 トークン差し替え、§31 ネットワーク再試行・書き出しと破棄）、Phase 2 client の RecordingController（トラック監視・検出時刻・直接送信）と Finalizer を更新。
- 2026-11-10（62 回目・未コミット）：レビュー指摘 4 件を検証し全件修正。(1) Phase 2 client の `MultiSourceRecorder.stop()`（設計書のみ）は Mic の停止も失敗したとき、Mic の失敗を先頭・System の失敗を 2 番目にした `AggregateError` を投げる（従来は Mic の例外が System の失敗を消していた。片方だけの失敗は従来どおりその例外を投げる）。設計書のテストに 1 件追加。(2) PROGRESS の見出しとテスト件数を更新（61 回目の 478 件は HEAD で実行して確認）。(3) 確定中止の確認文言から「確定済みにはなりません」を外し、「このブラウザからの自動再送・確定は再開しません。サーバーで確定済みになっていた場合は取り消しません」にする（タイムアウトした確定 POST をサーバーが処理済みのことがある。指摘箇所は app.ts だが文言は `pending-actions.ts`）。(4) `LocalSaveScheduler` の `health.lastSuccessfulLocalSaveAt` を任意の `perfNow`（既定 `performance.now()`）で記録する（型の契約は performance.now() だが、App が渡す `now` は Date.now だった。再試行の `now` は変更なし）。回帰テスト 1 件（(4)、修正前の Red を確認）。インターフェース変更：`SchedulerDeps.perfNow?` を追加（任意、呼び出し元の変更なし）。Phase 1 埋め込み同期（DIFF 0）。
- 2026-11-09（61 回目・コミット済み）：レビュー指摘 5 件を検証し全件修正。(1) Phase 2 client の RecordingController に `discardMemoryBacklog()` を戻す（`SessionController` が Phase 1 から引き継ぐ契約。drain と同じ `drainQueue` で直列化し、空にした後の処理を `onMemoryBacklogEmptied()` にまとめ、ロック解放は `otherSourceBacklogCount` も数える）。§4 の配線に「破棄は Mic と System の両方で呼び、App が合計 0 でロックを解放する」を追加。(2) README の報告項目に 5（ZIP）の結果を追加。(3) `measureMissingTailMs()` は Chunk が 1 件もない（`chunkCount === 0`）とき終わりを 0 とし、`audioFrameCount` 全体を欠けとして返す（従来は 0 を返し、最初の Chunk も届かずに確定した会議を警告しなかった）。(4) `RecordingController` は `start()` の準備中（`starting`。ロック取得後、Worklet ノード生成前で `node === null`）に drain・破棄が空で終わってもロックを解放しない（サーバー復帰の drain が準備中に走ると、録音を始める会議のロックが外れた）。(5) `finalizeResultText()` は `reason: "network"` に「サーバーが使えるようになれば自動で再試行します」と案内する（従来は「確定できませんでした」「再試行してください」で、App の自動再試行を伝えていなかった）。回帰テスト 3 件（(3) Finalizer 1・(4) Controller 1・(5) View 1。修正前の Red を確認）、新規テスト 1 件（(3) の欠けなし側）。既存テスト 1 件の fixture を修正（`recordAndSave(h, 0)` が Chunk 0 件で `audioFrameCount: 1600` を残しており、コメントの「最後の Chunk の終わりに揃える」と矛盾 → 0）。インターフェース変更なし（Phase 2 設計書の Controller に `discardMemoryBacklog()` を追加）。Phase 1 埋め込み同期（DIFF 0）・本文（§15 準備中のロック、§22 Chunk 0 件の欠けと network の文言）、Phase 2 client の RecordingController（破棄・準備中のロック）と Finalizer（Chunk 0 件の欠け）を更新。
- 2026-11-09（60 回目・未コミット）：レビュー指摘 7 件を検証し 4 件を修正、3 件スキップ。(1) README の残りの実機確認に 5（WAV 書き出しの ZIP 化）を追加。(2) 確定の会議登録が `tokenChanged` で失敗したら、現在のトークンが確定開始時と同じ（A → B → A）でも Barrier の後にやり直す（従来はトークンの不一致だけで判定し、`setToken` の確定は借用中のロックに弾かれるので、次の契機まで確定しなかった）。(3) 起動時復旧の書き直し（停止理由の補修・`audioFrameCount` の補い）に失敗した会議は `unreadMeetingIds` で報告して Chunk も再投入せず、起動と他の会議の復旧を続ける（従来は例外で `createApp` ごと止まった）。App は `unreadMeetingIds` の会議を再読み込みまで確定しない（`retryFinalize()` が `startup recovery not saved; reload to retry`。読み直しに失敗した会議も同じく確定しなくなった＝挙動変更。起動時の通知文言も「読み書きできませんでした」に）。(4) テスト「drain 後もメモリ待機が残っていれば確定を再試行しない」は drain の Promise の決着と後続の IDB 読み取りまで待つ（ガードを外すと Red になることを確認）。スキップ：ネットワーク再試行のタイマーがロック使用中で終わる件（ロックを持つ側＝このタブの確定・中止、または別タブがその会議の確定を自分で進め、ネットワーク失敗なら自分の再試行を予約する）、`main.ts` の書き出しと破棄の確認の対象がずれる件（停止後のメモリ待機は増えず、`recording_stopped` 時点で件数が確定し、残る controller はすべて `stoppedWithBacklog` に入るので、破棄の対象は必ず書き出し対象に含まれる）、`dispose()` 時のロックの持ち主の件（`dispose()` は src から呼ばれず、呼んでも `heldLocks` を解放しないのでロックはタブが閉じるまで残る＝安全側）。回帰テスト 3 件（(2) App 1・(3) recovery 1・App 1、修正前の Red を確認）。テスト強化 1 件（(4)）。インターフェース変更：`RecoveryReport.unreadMeetingIds` に書き直しの失敗も含める、`retryFinalize()` の失敗 detail に `startup recovery not saved; reload to retry` を追加。Phase 1 埋め込み同期（DIFF 0）・本文（§12 復旧の書き直し失敗、§31 登録の tokenChanged）を更新。後続フェーズに同じコードの写しはない。
- 2026-11-09（59 回目・コミット済み 8e5e10f まで）：レビュー指摘 8 件を検証し 7 件を修正、1 件スキップ。(1) App の drain は実行中に来た直接送信の drain 要求（サーバー復帰・`setToken`）を、実行中の drain が直接送信でも記録し、終わってからメモリ待機が残れば直接送信で送り直す（確定再試行の直接送信 PUT が接続失敗する間の `setToken` の復旧が捨てられ、借用中のロックで確定再試行も弾かれていた）。(2) `acquireMeetingLock()` は取れなかったとき、このタブの使用中（借用中の保持ロック・取得中の `acquiredLocks`）か別タブかを返し、`retryFinalize()` は前者を `meeting is busy in this tab` で返す。(3) Scheduler の NETWORK / TIMEOUT 失敗は自タブの確保が残るときだけ `onBackendUnreachable()` を呼ぶ（別タブが確保し直した古い試行の遅いタイムアウトで、このタブの送信を止めていた）。(4) 起動時復旧は停止理由と検出時刻の片方だけの行から両方を外して書き直す（`MeetingStore.put()` が拒否して起動ごと止まり、確定も 422 になる）。(5)〜(7) テスト：Scheduler の会議登録 POST を認証より前で数えて 1 回を確認（FakeLocalServer は認証で弾いた要求を記録しないため、従来の 0 件は何も確かめていなかった）、古いトークンの 401 を新しいチェックの完了後に届けて前後で HEALTHY を確認、drain の重なりテストで登録済み＋メモリ待機の連番集合を照合。スキップ：直接送信でメモリ待機から外した末尾のフレーム数（タブ内では `unsavedStops` の `sessionClock` と `directRegisteredEndFrames` が保持し、ロック・離脱確認・controller もそれが残る間は外れない。失われるのは再読み込み・クラッシュだけで、外さなくても音声ごと失われる。サーバーは `total_audio_frames` を保存するだけで拒否しない。再読み込み後の復元には一覧 API に `endFrame` が要る＝API 変更のため「保留・メモ」に記録）。回帰テスト 4 件（(1)(2)(3)(4)、修正前の Red を確認）。ガードのテスト 1 件（別タブ保持時の文言、修正前から通る）。テスト強化 3 件（(5)〜(7)、修正前から通る）。インターフェース変更：App 内部の `acquireMeetingLock()` の戻り値を `MeetingLockResult`（private）に、`retryFinalize()` の失敗 detail に `meeting is busy in this tab` を追加。`acquiredLocks` 経路（`tryAcquireMeetingLock` で取得中の同タブ競合）は専用テストなし。Phase 1 埋め込み同期（DIFF 0）・本文（§12 停止理由の復旧、§18 配線、§31 drain・ロック競合の文言）を更新。後続フェーズに同じコードの写しはない。
- 2026-11-09（58 回目・未コミット）：レビュー指摘 5 件を検証し全件修正。(1) `MeetingRegistrar` の登録 POST は試行ごとに `AbortController` とタイムアウトを持つ（トークン変更の送り直しが 1 回目の待ち時間の残りしか使えず、到達できるサーバーへの登録が `TIMEOUT` になった）。(2) 確定中止した会議のメモリ待機を、WAV の保存を確認した後に破棄できる（`App.discardMemoryBacklog()`・`discardableMemoryBacklog()`、`RecordingController.discardMemoryBacklog()`。破棄で離脱確認・保持ロック・バナーの件数・controller の控えを外す。`confirmAbandon()` は中止後に 3 つ目の確認を出し、断った場合は「書き出し」ボタンの後に同じ確認を出す）。(3) `main.ts` の確定中止のキャンセル・失敗時は、会議 ID（`data-meeting-id`）で今の行を探してボタンを戻す（書き出し・中止を待つ間の再描画で元のボタンが外れていた）。失敗の通知は維持。(4) Finalizer は接続失敗・タイムアウト（一覧・確定 POST・会議登録の `NETWORK` / `TIMEOUT`）に `reason: "network"` を付け、App は `backoffMs()` の間隔で確定の再試行を予約する（ポーリングの合間の瞬断ではヘルス状態が変わらず、再試行されなかった）。予約は世代で管理し、確定・中止・他の失敗で消す。発火時にサーバーが使えなければ復帰通知に任せる。(5) `RecordingController.stop()` は重なった呼び出しで実行中の停止を共有し、完了まで `start()` を拒否する（後から終わる stop の後始末が次の録音の入力・`onmessage`・ロックを外しえた）。回帰テスト 3 件（(1) Registrar 1・(4) App 1・(5) Controller 1。修正前の Red を確認）。新規テスト 7 件（(2) Controller 2・App 2・`confirmAbandon` 3。メソッドがなかったため Red は回帰の確認ではない）。既存テスト 1 件を変更（停止の重なりで Worklet への `stop` が 2 回送られるのを待っていた → 1 回）。インターフェース変更：`FinalizeResult.reason` に `"network"`、`SessionController` に `discardMemoryBacklog`、`AbandonActions.discardBacklog?`、`discardBacklogQuestion()`、`App.discardMemoryBacklog()` / `discardableMemoryBacklog()`、`RecordingController.discardMemoryBacklog()`。`main.ts`（(3) と破棄の配線）は Vitest 対象外で typecheck のみ。実機確認に追加：確定中止で破棄の確認が出て、OK 後にタブを閉じても確認が出ない・バナーが消える／書き出し待ちの間に一覧が更新されても、キャンセル後にボタンが押せる。Phase 1 埋め込み同期（DIFF 0）・本文（§15 stop の共有、§17.1 Registrar のタイムアウト、§22 network の再試行、§31 破棄と行の復元）、Phase 2 client の RecordingController（stop の共有）と Finalizer（`reason: "network"`）を更新。
- 2026-11-09（57 回目・未コミット）：レビュー指摘 9 件を検証し 8 件を修正、1 件スキップ。(1) `LocalSaver.put()` のタイムアウトを PUT ごとに張り直す（トークン変更の送り直しが会議確認を待つ間に最初の期限が切れると、中断済みの signal で送って即 `TIMEOUT` になった）。Phase 3 client の LocalSaver にも同じ修正。(2) Scheduler の送信前の確保と `markAllPendingUnavailable()` を `isResumable()` で判定し、non-retryable の `LOCAL_SAVE_FAILED`（`resumeAll` の再送が 409・422 になった後）を前の試行のリトライタイマーが再送・`BACKEND_UNAVAILABLE` に書き戻さない。(3) App は確定・確定中止した会議の controller・drain・`meetingFallbacks` を手放す（`releaseSettledMeeting`。メモリ待機・未保存の停止状態が残れば保つ）。(4) 手動「再試行」の失敗は前回と同じ理由でも通知欄に出す（`manualRetryNeedsNotice()`、理由が変わったときは `finalize_pending` に任せて重ねない）。(5) メモリ待機の WAV 書き出しを 1 回のダウンロードに（複数は新規 `src/export/zip.ts` の無圧縮 ZIP、外部依存なし。入れたファイル名を通知欄に表示）。(6) 確定中止の最初の確認に「キャンセルで中止も取りやめ」を明記、`exportWav` は Promise も受ける。(7) README の停止理由の確認に停止前後の時刻の控えと、検出時刻がその時間帯（±5秒）に入るかの確認を追加。(8) T4-H の状態を「Chrome 再生は全件確認済み・聴取のみ未確認」に統一し、2026-10-07 の再開点を履歴と明記（README も同様）。スキップ：`put()` が 401 を返す直前のトークン確認と Scheduler の処理の間にトークンが変わる件（確認から `return`・`runOne` の続きまでは同じマイクロタスク列で、`setToken` のトークン代入は IDB 保存完了という別タスクの後なので割り込めない）。回帰テスト 5 件（Scheduler 2・LocalSaver 1・App 1・確認文言のアサーション 1、修正前の Red を確認）。新規テスト 6 件（`manualRetryNeedsNotice` 3・ZIP 3。関数がなかったため Red は回帰の確認ではない。`main.ts` の配線は typecheck のみ）。インターフェース変更：`AbandonActions.exportWav` が `void | Promise<void>` を返せる、`manualRetryNeedsNotice()` を追加、新規 `src/export/zip.ts`。`main.ts` は Vitest 対象外（typecheck のみ）。ZIP は unzip -t・Python zipfile・ditto で展開でき、中身のハッシュ一致を確認。実ブラウザでの書き出しは未確認で、次の実機確認に追加（メモリ待機 2 件以上で「複数ファイルのダウンロード」確認なしに ZIP が 1 つ保存される、Finder で開ける、通知のファイル名と一致、各 WAV が再生できる）。Phase 1 埋め込み同期（DIFF 0）・本文（§9 遷移表、§17 二重送信防止・LocalSaver のタイムアウト、§31 controller の解放・書き出し・手動再試行）、Phase 3 client の LocalSaver を更新。
- 2026-11-09（56 回目・未コミット）：レビュー指摘 7 件を検証し 4 件を修正、3 件スキップ。(1) Phase 2 client の Mic `stop()` は最終の読み取りで会議がなければ、最初の読み書きが成功していても reject（`firstMissing` を削除）。(2) Python の旧スキーマ移行テストは `DROP COLUMN`（SQLite 3.35 以上）をやめ、停止理由列のない会議表を直接作ってから起動する（移行を無効にすると落ちることを確認）。(3) `onBackendAvailable()` の再投入と確定の再試行を別々の try に（`recording` の一覧が読めなければ再投入はせず、確定は続ける）。(4) `listPendingFinalize()` は `unsavedStops` と IDB の両方にある会議を、IDB の状態＋保持中の `sessionClock` で返す。スキップ：直接送信の成功で `lastSuccessfulLocalSaveAt` を更新する件（この値を読む箇所が src にない。設定しても挙動が変わらない）、起動時復旧で読めなかった会議を同じ実行内で読み直す件（主な原因の接続切断はページの寿命の間は直らず、既に `unreadMeetingIds` で再読み込みを案内している）、App テストで本物の Controller を使う nitpick（`recording-controller.test` が本物の Controller で drain の IDB 書き戻しを検証済み。49 回目と同じ判断）。回帰テスト 2 件（(3)(4)、修正前の Red を確認）。インターフェース変更なし。Phase 1 埋め込み同期（DIFF 0）・§31 本文、Phase 2 client §6 の `stop()` コードと本文を更新。
- 2026-11-09（55 回目・未コミット）：レビュー指摘 7 件を検証し 6 件を修正、1 件スキップ。(1) App は直接送信の件数と連番→endFrame（`directRegisteredEndFrames`。従来の `directRegisteredEndFrame`・`directRegisteredSeqs` を 1 つに統合）を確定成功時に消す（確定待ちの間は保つ）。(2) `listPendingFinalize()` は `stop_requested` と `finalizing` の取得を別々に試み、片方の失敗でも読めたほうを返す。(3) 両方に載った会議は会議 ID で 1 行にまとめ、`main.ts` の再試行・確定中止は同じ会議の操作中ならクリックを無視する。(4) 末尾を直接送信した会議でも末尾の欠けを測る：Finalizer に `offIdbEndFrame` を追加し、`measureMissingTailMs` は最後の連番が IDB になければその値を使う（指摘は Controller の配列を残す案だったが、App が既に endFrame を持つので Finalizer に渡す形にした）。(5)(6) IDB・確定中止テストの nitpick。スキップ：`MeetingStore.put()` の検出時刻をサーバーの制約（0 以上・SQLite 整数上限・整数）で検証する件（値は `Date.now()` 由来の整数だけで、put で拒否すると 422 の理論上の可能性が停止状態の保存失敗に変わり、かえって確定できなくなる）。回帰テスト 4 件（(1)+(4) の App 1・Finalizer 1・(2) 1・(3) 1、修正前の Red を確認）。インターフェース変更：`FinalizerDeps.offIdbEndFrame`（任意）、`measureMissingTailMs` の第 4 引数（任意）。`main.ts` は Vitest 対象外（typecheck のみ）。Phase 1 埋め込み同期（DIFF 0）・§22・§31 本文、Phase 2 client の Finalizer を更新。
- 2026-11-09（54 回目・未コミット）：レビュー指摘 9 件を検証し全件修正。(1) Phase 2 client の Finalizer に `onBackendUnauthorized` を追加し、`GET /chunks`・`POST /finalize` の 401/403 で Monitor へ伝える（Phase 1 と同じ）。(2) Phase 2 client の `stop()` は System の停止が失敗しても Mic を止め、その後で System の失敗を投げる。(3) App：停止状態を書けていない間も離脱確認を続け、書き直せてメモリ待機も空になったら外す（`releaseLifecycleIfSettled`）。(4) `listPendingFinalize()` は `finalizing` の取得だけ失敗しても `stop_requested` を返す。(5) `retryFinalize()` の停止状態書き直しの失敗も `finalizeIssues` に記録し `finalize_pending` を通知（`recordFinalizeIssue` に共通化、同じ stage/detail は重ねない）。(6) `App.whenBackendRecoverySettled()` を追加し、テストの `settleMonitor` が復帰時の復旧完了まで待つ。(7) crash-recovery テストの片付けを finally へ。(8) App テストの FakeController が `backlog` を WAV として書き出す。IDB 外の連番・endFrame・中止後の書き出しのテスト 2 件を追加。(9) Controller の停止が重なっても最初の停止理由を保つテストを追加。回帰テスト 3 件（(3)(4)(5)、修正前の Red を確認）。テスト追加 4 件（(8) 2 件・(9) 2 ケース。修正前から通る）。インターフェース変更：`App.whenBackendRecoverySettled()` を追加。Monitor 通知の復旧失敗は `AppEvent.error` で通知するようにした。TypeScript 440 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・§31 本文、Phase 2 client §6・§7 を更新。
- 2026-11-09（53 回目・未コミット）：レビュー指摘 11 件を検証し 10 件を修正、1 件スキップ。(1) Phase 2 client の `MultiSourceRecorder.stop()` の検出時刻の既定値を `Date.now()` に（`deps.now` はドリフト計測用の performance 時計）。(2) App：サーバー停止中の確定再試行の drain（IDB への書き戻しだけ）の実行中にサーバーが戻ったら、その要求を記録し、drain を終えた直後に直接送信で drain し直す（復帰時の drain と確定が実行中の drain・借用中のロックに弾かれ、次の復帰まで末尾が残る問題）。(3) `main.ts` の確定待ち一覧の更新を世代番号から単一実行＋後続 1 回の再実行に（読み込みが 5 秒より遅いと一度も描画されない問題）。(4) Scheduler：`RETRYING` の期限前に `runOne()` に来た Chunk は残り時間のタイマーで再投入（即時再投入で期限まで空回り）。(5) Scheduler：成功の書き戻しも自タブの確保が残るときだけ行い、`onChunkSaved` もそのときだけ（52 回目の「成功は確保に関係なく書く」を変更。古い `registered: false` が新しい `DB_REGISTERED` を `SAVED` に戻すため）。(6) Controller の `drainMemoryBacklog()` を直列化（Phase 2 client の Controller にも同じ修正）。(7) `MeetingStore.put()` は停止理由と検出時刻の片方だけの会議を拒否。(8) Controller テストのトラックを `stop()` で `ended` にし、録り直しは新しいトラックで行う。(9) サーバーテストで最初の確定後に `meeting.json` を消し、再試行が最初の値で作り直すことを確認。(10) 確定中止で WAV 書き出し後に最後の確認を断るテストを追加。スキップ：Controller の監視トラックを `createMediaStreamSource` の 1 本に絞る件（`getUserMedia({ audio: true })` の音声トラックは 1 本で、全トラックの監視と挙動が変わらない。複数トラックのストリームを受ける経路はない）。回帰テスト 5 件（修正前の Red を確認：Scheduler 2・Controller 1・IDB 1・App 1）、テスト強化 3 件（トラックの再現性・サーバー snapshot・中止キャンセル。いずれも修正前から通る）。インターフェース変更：`MeetingStore.put()` が片方だけの停止情報で reject（呼び出し元は常に組で書くため影響なし）。`main.ts` は Vitest 対象外（typecheck のみ）。Phase 1 埋め込み同期（DIFF 0）・本文（§9.2 確保の規則、§12 停止理由、§15 drain の直列化、§31 retryFinalize・一覧更新）、Phase 2 client（`stop()` の既定値、Controller の drain 直列化）を更新。
- 2026-11-08（52 回目・コミット済み 311c863 まで）：レビュー指摘 7 件をすべて有効と判定して修正。(1) `retryFinalize()` はサーバーが使えなくてもメモリ待機の drain を試す（IDB への書き戻しだけ。`directSaver` は送信前に失敗を返し、`memory_backlog_export_required` も重ねない）。(2) drain の直接送信が `tokenChanged` で送れなければ通知せず、drain を終えた直後に同じ引数で drain し直す（並行しない。`setToken` の drain が実行中の drain に弾かれて末尾が残る問題）。(3) Scheduler の `runOne()` は送信可否の確認と `SAVING` の確保を同じ `updateSaveState()` で行い、失敗の書き戻しは自タブの確保（`attempts` が確保時の値の `SAVING`）が残るときだけ行う（`updateClaimed()`・`recoverFailedRun()` も同じ）。(4) `tokenChanged` の回は確保時に足した `attempts` を戻す。(5) 起動時復旧はロック後に読み直した会議レコードで `audioFrameCount` を補う。(6) `FinalizeResult` の失敗に `reason: "unauthorized"` を追加（登録の `UNAUTHORIZED`・一覧／確定の 401/403・トークン未設定）、`finalizeResultText` は detail の正規表現をやめてこれで判定。(7) Registrar テストで `unauthorizedReported: true` を確認。回帰テスト 9 件（修正前の Red を確認）、ガードのテスト 3 件（オフライン時に直接送信しない・meetingId が "HTTP 403" で終わる一覧を認証エラーにしない・認証分類の UI 文言）を追加。インターフェース変更：`FinalizeResult` に任意の `reason`、App 内部の drain に `direct` 引数（private）。TypeScript 427 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文（§9.2 遷移表と確保の規則、§17 二重送信防止、§22 認証分類、§23 復旧、§31 retryFinalize・配線表）、Phase 2 client（Finalizer の `reason`、drain の記述）を更新。
- 2026-11-08（51 回目・コミット済み 3bff8f5 まで）：レビュー指摘 13 件を検証し 8 件を修正、5 件スキップ。(1) `LocalSaver.put()` の送り直しは `ensureMeeting` の確認後に最新トークンを読む。(2) 送り直し中もトークンが替わり続けた失敗に `tokenChanged: true` を付け（`MeetingRegistrar` も同じ）、Scheduler は試行上限に数えずすぐ再投入する（上限の回で `LOCAL_SAVE_FAILED` に残り、送信中で `setToken` の `resumeAll` に拾われなかった Chunk が止まる問題）。(3) `retryFinalize()` は停止状態の書き直しより前にメモリ待機を drain（書き直し失敗で確定は止めたまま）。(4) 起動時復旧は `stop_requested` の会議も `audioFrameCount` を保存済み Chunk の最大 endFrame まで補う（大きい値は維持）。(5) App テストの固定 50ms 待ちを、LIST 2 回と Scheduler の待機 0 件の待ちに置換。(6) Phase 2 client の Mic `stop()` は両方の読み取りで会議がなければ reject。(7) Phase 3 client の LocalSaver を Phase 1 現行全文（`ensureMeeting`・`unauthorizedReported`・`isRetryableError`・上記 1〜2）＋許可 origin に組み直し。(8) Phase 3 server に rebuild の停止理由の組（有効値の保持・不正値 6 通りの除去）のテストを追加。スキップ：Phase 3 client の 401 とトークンの対応付け（送り直しで既に古いトークンの 401 を報告しない）、トークン世代番号（A→B→A で A の 401 は現在のトークン A の失効を正しく示す）、ヘルスチェックの失敗経路のトークン照合（接続不能・5xx はトークンと無関係な到達性の観測で、次のポーリングで回復する）、Scheduler の中止後の NETWORK 再投入（`markAllPendingUnavailable` が中止会議のキーを外し、`runOne` が送信前に中止を確かめるので再送されない）、`pendingCountsText` の `Math.max` 展開（会議あたり数百件で引数上限に遠い）。回帰テスト 5 件追加・1 件強化（すべて修正前の Red を確認）。`fail()` の戻り型を失敗側に絞った（private）。TypeScript 415 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文（§9.2 遷移表、§17.1、§23、§31）を更新。
- 2026-11-08（50 回目・未コミット）：レビュー指摘 15 件を検証し 13 件を修正、2 件スキップ。(1) サーバー照合の不一致で送り直した Chunk の保存完了で 1 回だけ確定を確認し直す（`mismatchRechecked`、再び不一致なら止める）。(2) `listPendingFinalize()` は IDB の一覧取得に失敗しても `error` を通知して `unsavedStops` の会議を返す。(3) サーバー復帰時、確定中止した会議のメモリ待機は drain しない。(4) `prepareChunkPut()` は IDB 読み取り失敗時に `abandoned` を確かめ直してから送る。(5) 再試行ボタンで確定中止ボタンも無効化。(6) 確定待ちの内訳が読めなくても行とボタンを出す（`main.ts`）。(7) Controller は最終保存に失敗したら drain で空になってもロックを解放しない（`finalStopUnsaved`）。(8) 保持中のロックを渡すまで `start()` を拒否。(9) `LocalSaver` はトークン変更で送り直す前に `ensureMeeting` を再確認。(10) テスト：送り直し回数の固定、最終保存失敗後の drain でのロック保持、停止状態書き直しのテストをサーバー停止で始めて自動再試行の競合を除去（flaky を確認して修正）。(11) Phase 2 client の MultiSourceRecorder テストに停止引数の受け渡しを追加。既存テスト「照合不一致による再送完了で確定と再送を繰り返さない」の読み取り回数を 1→2 に更新（1 回の再確認を許す仕様変更）。スキップ：Scheduler の `markAllPendingUnavailable` の中止判定失敗（`LOCAL_SAVE_PENDING` と `BACKEND_UNAVAILABLE` はどちらも再開可能で、送信前に `runOne`／`resumeAll` が中止を再確認するため挙動が変わらない）、確定待ちの不完全表示をサーバー停止中に常時付ける件（末尾の直接送信は `audioFrameCount` との比較 `hasUnknownTail` で既に不完全と表示される。最終保存も失敗して再読み込みした場合はサーバー照合なしには判定できず、サーバー状態では解決しない）。`main.ts` の変更は Vitest 対象外（typecheck のみ）。TypeScript 410 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文（§15 ロック、§17 LocalSaver、§31 T10・中止・確定待ち表示）、Phase 2 client の Controller とテストを更新。Phase 3 client の LocalSaver は `ensureMeeting` を持たないので対象外。
- 2026-11-08（49 回目・コミット済み 0bd53e7 まで）：レビュー指摘 10 件を検証し 9 件を修正、1 件スキップ。(1) ヘルスチェックの成功も応答待ち中にトークンが替わったら捨てる。(2) Controller の drain はクォータ超過でもサーバーに登録できれば直接送る（停止後に末尾が永久に残らない）。(3) 最終保存に失敗した Controller はロックを保持し、App は停止状態を書き直すまでロックを解放しない（別タブが古い audioFrameCount で確定しない）。(4) 停止後もメモリ待機が残る間はページライフサイクルを外さず離脱確認を続ける。(5) 起動時復旧でロック後の読み直しに失敗した会議は触らず `unreadMeetingIds` で報告し、起動を続ける。(6) 一覧の認証エラーのテストを、会議登録は通して一覧だけ弾く形に組み直す。(7) 確定中止の確認文言のテストを強化。(8) Phase 3 rebuild は `endedAt` がなければ `endedAtEpochMs` を読む（テストを設計書に追加）。(9) 本ファイルの最新テスト集計を更新。スキップ：App テストで本物の Controller のクォータ経路を通す nitpick（`recording-controller.test` の既存テストが本物で同じ経路を検証済み）。TypeScript 403 件・Python 10 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文、Phase 2 client、Phase 3 server を更新。
- 2026-11-08（48 回目・コミット済み 5e05dd9 まで）：レビュー指摘 15 件を全件有効と判定して修正。(1) ヘルスチェックの 401/403 も失効回数に数える（応答待ち中にトークンが変わった 401 は無視）。(2) `LocalSaver` は 401 の本文読み取り後にトークン変化を確かめる。(3) 確定の会議登録がトークン変更中に失敗したら `finalizeTokenChanged` でやり直す。(4) 停止状態を IDB に書けなかった会議は `unsavedStops` で確定待ちに残し、会議ロック下で書き直す（`recording` なら丸ごと、`stop_requested` なら最終の `audioFrameCount` と未記録の停止理由だけ。それ以外は上書きしない。`session.stop()` は reject せず結果を返す）。(5) `retryFinalize` はサーバーが使えればメモリ待機を先に drain。(6) サーバー復帰時の drain を IDB の一覧取得より前へ。(7) 共有の IDB 保存警告は他の会議のメモリ待機が空になるまで外さない（Controller の `otherMeetingsBacklogCount`）。(8) 確定待ちの欠番判定を IDB 外の連番（`App.offIdbSequenceNos()`）で行う。(9) マイク切断の警告文言から保存の約束を外す。(10) pydantic v2 を依存に明記し lock 更新。(11) README の SQLite 確認を会議 ID 指定に。(12) Phase 2 client の `stop()` で最初の読み取り失敗でも flush し、最後に stop_requested と停止理由を書く。(13) テストの FakeController を本物と同じく開始時からロック保持にし、停止処理中の別タブ確定・中止の拒否をテスト。TypeScript 397 件・Python 10 件・typecheck 通過。Phase 1 埋め込み同期（DIFF 0）・本文、Phase 2 client、Phase 3 client を更新。
- 2026-11-08（47 回目・コミット済み f836da1 まで）：PR #12 の SonarCloud 品質ゲート失敗（新規コードの重複 3.3% > 3%）に対応。重複は `test/app.test.ts`（中止テスト 2 件の Arrange、25 行）と `test/recording-controller.test.ts`（メモリ待機のロック保持テスト 3 件の Arrange、37 行）のみで、それぞれ `abandonWhileRequestHeld()` / `startWithUnsavableBacklog()` に切り出した。テストの振る舞いは不変、TypeScript 383 件・typecheck 通過。
- 2026-11-08（46 回目・コミット済み 218e72e まで）：レビュー指摘 10 件を全件有効と判定して修正。(1) `LocalSaver.put()` は送信中にトークンが変わった 401/403 を新しいトークンで送り直し、それでも変われば再試行できる `UNKNOWN` で返す（古いトークンの 401 で失効報告・新トークンのヘルス成功の打ち消しをしない。Monitor は無変更）。(2) 直接送信の PUT の 401/403 を App が Monitor へ報告。(3) `prepareChunkPut()` は会議ロックを持たない会議の中止判定が読めなければ retryable で PUT を始めない。(4) Finalizer に `ensureMeeting` を追加し、一覧取得前に毎回会議を登録（Chunk 0 件の会議が 404 で止まらない）。(5) Scheduler：`runOne()` の中止判定の読み取り失敗は状態に触れず再投入、`resumeAll()` は会議ごとに判定して失敗した会議だけ次回へ、`markAllPendingUnavailable()` の settled 除去に index 確認。テストハーネスは `requireMeetingRegistration` 時に一覧・確定も 404 にし、`LIST:` / `FINALIZE:` を記録。テスト 11 件追加（うち 9 件と、既存の認証回復テスト 2 件の強化は修正前の Red を確認。残り 2 件は報告しない側のガード）。Phase 1 埋め込み同期（DIFF 0）・本文、Phase 2 client（Finalizer の登録、Mic/System のメモリ待機両方でのロック保持）、Phase 3 client LocalSaver、Phase 3 server rebuild の停止理由の組検証を更新。TypeScript 383 件・typecheck 通過。
- 2026-11-08（45 回目・コミット済み 8e550a0 まで）：CodeRabbit 指摘対応。(1) サーバーの `stopDetectedAtEpochMs` を SQLite 整数上限で検証（範囲外は 422）。(2) 会議登録の 401/403 を Scheduler が二重に Monitor へ報告しない（`unauthorizedReported`）。(3) 失効報告より前に始めたヘルスチェックの成功で `unauthorized` を解除しない。(4) `stop()` の最初の状態保存失敗が最終保存で回復したら停止を完了して確定へ進む（失敗は `onError`）。(5) メモリ待機が残る Controller の `start()` を拒否。(6) サーバー復帰時、確定の前に停止後のメモリ待機を drain（従来の残課題を解消）。(7) IDB が読めなくてもこのタブで中止した会議へ PUT しない。(8) 中止した会議の Chunk を待機件数から外す（`discardMeeting()`）。(9) 中止確認のキャンセルでボタンを即時復帰。テスト追加・Red確認済み。Phase 2 server の finalize にコミット後の `meeting.json` 書き出しを追加。ドキュメント網羅率（docstring）はスキップ。Python 10件・TypeScript 372件・typecheck・build 通過。テスト以外のサーバー起動はしていない。

- **最新：利用者指示で停止中。** 本作業のテスト・API・Viteを停止。5173・5188・43117・43118に待ち受けなし、関連テストプロセスも残っていないことを確認した。以下の過去ログの「起動中」は現在の状態ではない。
- 停止理由の永続化は作業途中・未コミット。`manual` / `mic_ended` と検出時刻をIDB→確定API→SQLite／`meeting.json`へ保存し、既存DBの列追加と旧データの未記録扱いを実装。追加テストのRedを確認後、TypeScript 358件・Python 10件、typecheck・buildが通過。Phase 1の埋め込みコード同期も確認済み。
- 2026-11-08（44 回目・未コミット）：レビュー指摘対応。(1) `stop()` は `stop_requested` の保存に失敗しても Worklet の末尾を Chunk にしてから切り離す。(2) メモリ待機が残る会議は stop 後も会議ロックを保持し、`takeMeetingLock()` で App が受け取って確定・中止に借用、空になったら解放（別タブが末尾欠けのまま確定しない）。(3) 確定待ちの不完全表示を件数でなく末尾フレームの網羅で判定（`App.offIdbEndFrame()`、`PendingCounts.offIdbEndFrame`）。(4) 開始処理中のマイク切断のテストを追加。復旧の状態不一致時の `SAVING` 再送とドキュメント網羅率はスキップ。TypeScript 365件・typecheck 通過。Phase 1 §15・App 配線表、Phase 2 client の Controller を同期。
- 残課題（44 回目から）：~~stop 後にメモリ待機が残ったまま、サーバー復帰で自動 drain する経路がない~~（45 回目で解消。ただし IDB にもサーバーにも送れない間はタブを閉じるまでロックを保持）。Phase 2 の System 側メモリ待機のロック保持は 46 回目で設計済み（Mic・System 両方のメモリ待機が空になるまで保持）、実装は未着手。
- 再開時の残り：後続フェーズ設計書の変更レビュー、専用Chromeによる停止理由保存の結合検証、READMEの確認手順更新。ブラウザ検証は利用者の中断で実行完了していない。通常APIは旧コードのまま停止したため、通常データへの列追加は次回起動時になる。テスト・サーバーの再開は利用者の指示を待つ。

- 2026-11-08（43 回目）：マイク切断試験の案内後に作られた最新会議 `bbd1a297-f448-42b6-8c08-c69839d01d1d`（無題の会議、10:11:21〜10:11:34 JST）を照合。13.25725秒・212,116サンプル・seq 0の1 Chunkが登録済み、サーバー状態は `finalized`。WAVのヘッダ・バイト数・SHA-256・サンプル数と、SQLite／`meeting.json`の確定値が一致。証跡は `private/next-action-2026-11-08/mic-disconnect-result.json`。サーバーに停止理由は記録されないため、T12-b は物理切断による自動停止・通知の利用者報告待ち。

- 2026-11-08（41 回目）：利用者の確認依頼を受け、最新の「無題の会議」`f4ea99b6-a1f7-4804-a9c2-126a4e2130f5`（09:58:56〜09:59:33 JST）を読み取り照合。実サーバーで `finalized`、seq 0・1 の2件が登録済み。30秒＋6.8080625秒＝36.8080625秒、計588,929サンプル。連番・offsetの連続性、WAVヘッダ（16 kHz / 16 bit / mono）、バイト数、SHA-256、SQLiteと `meeting.json` の確定フレーム数が一致。両WAVはゼロ振幅ではない（音の内容・聴取は未確認）。証跡は `private/next-action-2026-11-08/manual-recording-result.json`。
- 2026-11-08（42 回目）：利用者が「再試行ボタンは押さずに確定した」と報告。前回の実サーバー照合と合わせ、T10（停止後の自動確定）の実機確認を合格とした。ブラウザIDBの直接確認は今回の証跡に含めない。残りは T12-b の物理切断と T4-H の聴取。通常 API と Vite は引き続き起動中。

- 2026-11-08（40 回目）：通常の保存先 `private/phase1-data/` で API と Vite を起動し、Chrome でアプリを表示。更新したトークンをローカルのクリップボードにコピーした。実マイクの35秒録音・停止を利用者へ依頼し、結果待ち。今回の終了時点では実機確認用の両サーバーを起動したままにしている。
- T4-H の追加証跡：既存会議 `68c2f545…` の11 WAVを SQLite の SHA-256・サンプル数と照合。専用 Chrome 156.0.8078.80 のネイティブプレーヤーで各ファイルを最後まで再生し、全件 `ended: true`・メディアエラーなし。消音・16倍速のため聴取確認は代替しない。pageerror・HTTP(S) リクエストなし。`private/next-action-2026-11-08/existing-playback-result.json` と再生用 `existing-playback.html` に保存。H は利用者の聴取報告待ちとして維持。

- 2026-11-08（39 回目）：専用の実 FastAPI サーバーと Chrome 156.0.8078.80（使い捨てプロファイル・合成マイク）で T10/T12 を結合確認。A の末尾 PUT を保留して B を開始し、A の自動確定前後とも B の停止ボタンが有効なこと、B の停止・確定まで確認。実 HTTP 401 の表示、通常停止会議の復旧文言、トークン修正後の再送・自動確定、合成 ended による停止・末尾保存、中止のキャンセル／確定・再読み込み・WAV 保持も通過。
- 確定した 4 会議は各 1 Chunk、全件 `DB_REGISTERED`。IDB のフレーム総数と実 SQLite の確定値、WAV の 16 kHz / 16 bit / mono ヘッダ・サンプル数・SHA-256 が一致。pageerror・アプリの外部ホスト宛て要求は 0 件。検証記録・スクリプト・画像は `private/next-action-2026-11-08/`（Git 対象外）。検証 API の保存先は `/private/tmp/minutes-next-verification`。既存会議は変更していない。
- 残りは実マイクでの短時間録音・物理切断と T4-H の既存 Chunk の Chrome 再生。手順は README「次の実機確認」。60 分録音は保留継続。今回のコード修正はなし。

- 2026-11-08（ddf41e1〜6a240d0 でコミット済み）：T10/T12 差分のレビュー指摘を対応。トークン更新中の会議登録・確定の 401 の扱い、確定中止と PUT の競合（`prepareChunkPut()`）、直接送信完了後の確定再試行、マイク切断の録音ごとの判定と登録前終了の検出、復旧中に別タブが状態を進めた会議の除外、確定待ちの内訳（`SAVED`・直接送信・不完全表示）、次の録音の停止ボタンを修正。変更は `src/api/meeting-registrar.ts`・`src/app/app.ts`・`src/main.ts`・`src/recording/recording-controller.ts`・`src/recording/recovery.ts`・`src/ui/recording-view.ts`、対応テスト、設計書 Phase 1 / Phase 2 client。
- 残課題（2026-11-08 レビュー対応から）: `src/main.ts` の停止ボタンは Vitest 対象外。「録音 A を停止 → 確定待ちの間に録音 B を開始 → B の停止ボタンが押せる」は39回目の実サーバー＋合成マイクによる Chrome 検証で確認済み。停止後の Scheduler は会議ロックを持たないため、別タブの送信中 `SAVING` を復旧が重複再送しうる（冪等 PUT で吸収）。再読み込み後の直接送信件数は復元できず、不完全表示にとどまる。

- 2026-11-08：T10 を TDD で修正。T12-a〜d と共通通知・件数表示を TDD で実装済み。専用 Chrome プロファイルでの模擬 API・合成マイクによる画面検証も通過。実マイクと既存会議での確認は未実施。1-g は利用者指示で保留。着手時からあった本ファイルの T4-H などの訂正は保持した。

- 着手時の作業ツリーは clean。2026-09-27 の「文書3件が未コミット」という引き継ぎ記述は現状と異なっていた。
- Python / FastAPI / SQLite の最小サーバー、5 API、トークン更新、CORS、原子的Chunk保存、冪等PUT、finalize検証を実装。ローカルループバックの health 応答を確認。サーバー用テスト4件が通過。
- クライアントの PUT 前会議登録を `MeetingRegistrar` に共通化。起動時復旧と直接送信も登録後に送る。並行登録、登録失敗からの再試行、IDB読取障害、トークン更新中の401をテスト。停止後バナーの誤表示も修正。
- 28 回目のレビュー対応（コミット済み 0a9f364・9178e96）：サーバーの finalize を先勝ちにし（`BEGIN IMMEDIATE` で PUT と直列化、コミット後に確定値から `meeting.json` を書く）、確定済み会議への新しい Chunk の PUT を `409 CONFLICT_MEETING_FINALIZED` で拒否。`ApiErrorBody.code` に同コードを追加。Phase 1 §12・Phase 2/3 server 設計書にも反映。変更は `minutes_local/phase1.py`・`server_tests/test_phase1_api.py`・`src/api/contracts.ts`・設計書3件。
- 29 回目のレビュー対応（コミット済み e44341d・13d2e84・6263d40、PR #8 で main へマージ済み）：`_write_atomic` を書き込みごとに一意な `.part`（`mkstemp`）へ変更し、同時 finalize の `meeting.json` 書き込みで一時ファイルを奪い合う問題を修正（Python 回帰テスト1件、修正前に Red を確認）。Phase 1 §12.1・Phase 2/3 server の `write_atomic` とテストに反映。README の強制終了手順をタスクマネージャー経由に、停止後の「録音は継続中」を不具合報告対象に修正。変更は `minutes_local/phase1.py`・`server_tests/test_phase1_api.py`・`README.md`・設計書3件・本ファイル。
- 31 回目（コミット済み ed90d84・ecd198a・53199a4）：実ブラウザで `/v1/health`・会議登録・PUT が**送信前に** `TypeError: Illegal invocation` で失敗していた（`this.fetchImpl(...)` のメソッド呼び出し。Node の fetch は this を検査しないため自動テストで検出できず）。`BackendHealthMonitor`・`LocalSaver`・`MeetingRegistrar` で fetch をローカル変数に取り出して呼ぶよう修正。回帰テスト3件（`test/harness.ts` の `browserLikeFetch`、修正前に Red を確認）。Phase 1 §17/§18 の埋め込みコードと Phase 2/3 client の同型4か所も修正。Playwright の Chromium で health 200・バナー解消を確認。
- README に Step 1-c の起動・読み取り専用のChunk検証・WAV再生手順を追加。実機画像で11件のIDB保存と `stop_requested` を確認。タイトル固定の検証スクリプトが「無題の会議」を見つけられなかったため、最新会議を検証する手順に修正。その後、全件の整合性と全11件の音声再生を確認済み（Chrome再生は未確認）。
- 実機画像で判明した停止後の「録音は継続中」バナーはコードと表示文言テストで修正済み。実ブラウザでの表示確認は残す。
- 残課題（1201352 から継続）: `src/main.ts` の停止後書き出しは Node の Vitest 対象外のため回帰テストなし。§28.3 の手動確認で「サーバー停止＋IDB 書き込み失敗 → 停止 → 書き出し」を確認する
- 残課題（前回から継続）: `enforceQuota` の `meetingId` 引数は未使用（API 維持のため残置）／Scheduler が saver を掴んだ後の `setToken` 競合の app レベルテストは未追加

---

## 次の作業

依存関係と並行実行の可否を明記する。「並行可」のタスクは、別エージェントや別セッションに分けても衝突しない（触るファイルが重ならない）。

### T-p2s-cutover. Phase 2 サーバーへ切り替える（Step 2-a の後半。2026-12-23 起票・利用者の承認が要る）

- 作業はサーバー設計書 §1.2 の 3〜5：`__main__.py` を §22 の CLI に差し替え、`phase1.py` と `server_tests/` を消し、`pyproject.toml` の `testpaths` と `addopts` を戻し、README を直す。完了条件は `pytest` の全件通過（`server_tests` を消し、除外なしで 1,081 件。numpy の無い環境ではうち 5 件が skip）と、ブラウザからの PUT・確定。
- 切り替えると変わること：起動は `python -m minutes_local serve`。既定のデータの場所は OS の利用者ディレクトリになるので、今の録音を使うには `MINUTES_DATA_DIR=private/phase1-data` が要る。初回の起動で確定済みの 11 会議が `transcribing` に進む（モデルが無い間は `MODEL_MISSING` で待つ）。**先に `private/phase1-data` の控えを取る。**
- 2026-12-24（2 回目）より前のコードで移行した DB（2026-12-23 に実データの複製で試したものなど）は使い回さず（`retired_note_revisions` の番号の意味も変わった）、Phase 1 の原本から移行し直す。`retired_note_revisions` は既存の移行（006 相当）の中に足したので、移行済みの DB には作られず、会議の削除（録音を消した後）とノートの最初の保存が 500 になる。
- 2026-12-26（2 回目）より前のコードで移行した DB も使い回さない（`processing_jobs` に `creation_seq` を足した。既存の移行の中に足したので、移行済みの DB には作られず、ジョブを読むと失敗する）。
- 2026-12-26（5 回目）より前のコードで移行した DB も使い回さない（`processing_jobs` に `attempt_stt_model` を足した。同じく、移行済みの DB には作られず、ジョブを取れない）。
- 切り替えたら、`serve` が起動時に `settle_deletions` を呼ぶこと（サーバー §10.4・§22）の常設テストを足す（今は `__main__.py` が設計書だけなので、使い捨てのスクリプトで確かめた）。行の削除をディスクに残すまで録音を消さないこと（`settle_deletions` の中の `flush_commits`）は 2026-12-27 に入れ、常設テストもある。切り替えでは、ロックを取った後・録音を読む回収（`sweep_once`・`resume_finalized`）の前・トランザクションの外・要求の受け付けの前に呼ぶことを確かめる（設計書のコードがこの順なのは、2026-12-27（3 回目）に展開して確かめた）。
- 先に決めること（Phase 1 の実装と設計が違う点）：トークンの値を標準出力に出すか（確認項目書 AU-08。Phase 1 はパスだけ）、アクセスログを出すか（LG-03。Phase 1 は出さない）、発行していない `minutes_token` Cookie を受け付けるか（AU-10）。推奨はどれも Phase 1 に合わせる（出さない・出さない・受け付けない）。Cookie を受け付けるなら、切り替えの前に、変更系の要求の `Origin` の検査を足す（確認項目書 BR-02。今の `api/app.py` は Cookie だけで通し、`Origin` を見ない。2026-12-27 のレビューでも指摘）。
- **T-recreate も切り替えの前に決める**（Phase 1 のサーバーには `DELETE` が無いので、切り替えで初めて起こる）。
- 起動の案内は `python -m minutes_local serve` にそろえた（2026-12-28。`pyproject.toml` の `[project.scripts]` も消した）。
- 切り替えた後に Phase 1 へ戻すときは、控えに戻す（server §1.2。Phase 2 が起動したデータディレクトリを、そのまま Phase 1 で開かない）。
- 合わせて直す：確認項目書の `phase1.py`・`server_tests` へのリンクと P2 の「設計」の評価、`design-doc-sync` の既定の対象にサーバー設計書を加える。サーバー §26 の R1〜R4・R6・R7 は切り替えを妨げない（R5 は 2026-12-23（2 回目）、R6・R9 は 2026-12-24 に対応済み。R8 の残りも妨げない）。

### T-oom-second. 並行した OOM の 2 件目が、落とす前のモデルのまま再試行される ✅ 完了（2026-12-24・2 回目）

- `_downgrade_stt` の「既に落とした後」の分岐で、そのジョブの `model_name` を会議のモデルに合わせた（Phase 2 / 3）。会議のモデルの方が大きいときは合わせない。

### T-vad-commit. VAD の結果のコミット後に lease が切れると、無音の会議が止まる ✅ 完了（2026-12-26・3 回目。下の案のとおり。Phase 3 は `sweep_once` の `on_failed` で渡す）

- `handle_vad` のコミットの後・`finish_job` の前に最後の試行の lease が切れると、vad ジョブは `failed`、Chunk は `skipped`（または `queued`）になる。それが会議で最後に終わる Chunk だと、`ensure_merge_job` を呼ぶものが無く、利用者が vad を再試行するまで `transcribing` のまま（使い捨てのテストで再現した。音声のある Chunk なら、後の STT の完了が merge を作る）。STT の同じ隙間は 2026-12-26（2 回目）に直した。
- 案：`pipeline.on_job_failed` の `vad_chunk` で `ensure_merge_job` を呼ぶ（Chunk が `pending` のままなら作られないので、本当の失敗では変わらない）。Phase 3 は `diarize` の引数の渡し方を決める（`on_job_failed` は受け取っていない）。

### T-ja-today. 期限の「今日」「昨日」を時刻と 1 つの表現にする ✅ 完了（2026-12-26・4 回目。「本日」は「今日」と同じ表現とみなす）

- `_REL_DAY_JA` は「明日」「明後日」だけなので、`quote` の「昨日午後5時」が `deadline` の「今日午後5時」を裏付ける（「本日」も同じ。使い捨てのスクリプトで確かめた）。英語の「today」「yesterday」は 2026-12-26（3 回目）に直した。
- 案：「今日」「本日」「昨日」「一昨日」を足す。長い方（「一昨日」）を先に置く。「本日」と「今日」を同じ表現とみなすかを決める。並行可（触るのは `llm/validate.py` とその設計書だけ）。

### T-ja-rel-day. 期限の「翌日」「前日」「当日」とひらがなの「きのう」などを、時刻と 1 つの表現にする（2026-12-26 起票）

- `_REL_DAY_JA`（「明日」「明後日」「今日」「本日」「昨日」「一昨日」）に無い日の語は、時刻だけの表現に縮む。`quote` の「前日17時」が `deadline` の「翌日17時」を、「きょう17時」が「きのう17時」を裏付ける（使い捨てのスクリプトで確かめた）。
- 案：語を足す。ひらがなは語の境目が分からない（「あす」は「明日」だが「あすか」にも当たる）ので、時刻が続くときだけ切り出すかを決める。並行可（触るのは `llm/validate.py` とその設計書だけ）。

### T-stalled-io. 止まった記憶装置で、録音の書き込みとロックの前の照合が上限なしに待つ（2026-12-27・2 回目に起票。3 回目と 2026-12-28 に一部対応）

- 対応済み：書き込みロックの中の、録音の全体の照合（2 回目）・ファイルの有無の確かめ直し・ディレクトリの同期（3 回目）。同期は、内容を変えず何度行っても同じなので、打ち切った後に終わっても害が無いと判断した。
- 2026-12-28：PUT・会議の作成・確定の書き込みを、イベントループの外で行うようにした（`handlers._write_off_loop`）。止まっても、読み取りの API・SSE は動く。
- 残り：(1) 止まった書き込みは、終わるまで書き込みロックを持つので、ほかの書き込み（PUT・ジョブの記録・lease の延長）は待つ。`_shares_recordings` と、会議の削除（`storage/deletion.py`）の rename・同期・録音を消す処理は、まだイベントループの上で走る（削除の前の照合は 2027-01-02 に外へ出し、録音の読み取りに 1 件ごとの上限を付けた。ディレクトリの一覧と `meeting.json` の読み取りには、まだ上限が無い）。(2) ロックの前の照合（PUT の再送・確定・一覧の `asyncio.to_thread`）。ロックは持たないが、止まると共有の executor のスレッドを占める。
- 案：(2) は `_read_off_loop` を通す。(1) は、一時ファイルまでをロックの外で書き、rename だけをロックの中で行うなど。

### T-active-summary. 要約の実行中の STT の再実行・会議の削除で、STT との排他が外れる ✅ 完了（2026-12-27・6 回目。下の案 (a)。`ctx.summary_in_flight`）

- `pipeline.request_rerun_stt` と `DELETE /v1/meetings/{id}` は、実行中の要約のジョブの行を消す。LLM の推論は止まらないのに、排他（`Runner.allowed_types`）は行だけを見るので、重ねない設定でも推論の途中で STT が始まる（使い捨てのテストで、行が消えることを確かめた。起きるのは Runner が 2 つ以上のときだけ）。結果は lease の検査で捨てられるので、データは壊れない。影響は GPU のメモリ不足。
- 案：(a) 実行中の要約を、行ではなくプロセスの中で数える（`AppContext` に持ち、ハンドラの前後で増減する）。再実行も削除も受け付けたまま、排他だけを保てる。(b) 再生成と同じく断る（要約が長いと、数分のあいだ削除もできない）。推奨は (a)。T-diarize-summary と触る場所が重なる。

### T-diarize-summary. 要約の実行中に話者分離を始めない（Phase 3。2026-12-24 起票・要方針確認）

- 分離の実行中は要約を始めないが、逆は止めていない（Phase 3 server §9 (8)）。重ねない設定の GPU では、要約の途中で分離が始まると VRAM を取り合う。分離の予約（`diarize_waiting`）との組み合わせを決めてから直す。合わせて決めること：分離の前にも、待機中の STT のワーカーがモデルを抱えたままになる（要約の前は 2026-12-26 に手放すようにした。分離の前は未対応）。

### T-recreate. 削除した会議 ID の再利用を断るか（2026-12-24 起票・利用者判断）

- サーバー §26 R8 の残り。ノートの最初の保存と送り直した `DELETE` は見分ける（2026-12-24（2 回目））。残るのは、作り直した後に始まった前の録音の作成・PUT・確定（Phase 1 §12 の契約で、要求が会議 ID しか持たない）。2026-12-25 に使い捨てのテストと `src/api/local-saver.ts` で確かめた影響：(1) ブラウザに未送信の Chunk が残っていると、送る前に同じ ID を登録し直すので、**削除した会議と録音が、録音し直さなくても戻る**。(2) 同じ ID で別の録音をしていれば、前の録音の PUT が空いた連番に入り、本来の音声が 409 になる。(3) 前の録音の確定も、件数が合えば通り、前の終了時刻と長さが入る。
- 2026-12-27（4 回目）に足した影響：(4) 開いたままの SSE が、作り直した会議の状態とジョブを受け取る（会議 ID だけで購読し、`DELETE` でも閉じない）。Phase 3 では、別の利用者が同じ ID で作り直しても届く。どちらも使い捨てのテストで再現した。`DELETE` で購読を閉じるだけでは足りない（画面は会議 ID でつなぎ直し、`/events` は会議の有無を見ずに 200 を返す）。
- 2026-12-27（5 回目）に足した影響：(5) 削除の前に開いた画面からの処理の要求（STT の再実行・失敗の除外・要約の再生成・無音の Chunk の手動 STT）が、作り直した会議に掛かる（会議 ID と今の状態だけを見る）。4 つとも使い捨てのテストで再現した。再実行はジョブをすべて作り直し、除外は失敗した Chunk を欠けたまま要約まで進める。
- 2026-12-28（2 回目）に足した影響：(6) 作り直した後に DB だけを削除の前のバックアップに戻すと、戻った会議への PUT（修復の書き戻しを含む）が、録り直した録音を上書きする（使い捨てのテストで再現）。復旧（`put_back`・`rebuild`）と `DELETE` は録音の世代を確かめる。戻った会議の登録・確定の再送が控えの世代を書き換える経路は、2027-01-01（2 回目）に塞いだ。残るのは PUT の上書きだけ。戻った古い会議を自動で消して録り直した方を戻す案は、既存の行を消すので採らず、警告で手順を示すだけにした。
- 案：(a) 今のまま。(b) 削除した ID での作成を断る（サーバーだけで 6 つとも塞げる。サーバーで削除した会議を、ブラウザに残る録音から送り直せなくなる）。(c) 作成の応答で世代を返し、PUT と確定に付けさせる（作り直しを許したまま (2)(3) を塞げるが、Phase 1 §12 の契約とブラウザの変更が要り、(1) は塞げない。(4) は、購読も世代で区切れば塞げる。(5) は、4 つの要求にも `DELETE` と同じ `If-Match` の世代を付けさせれば塞げる）。推奨は (b)。DL-04（ブラウザ側のデータの削除）と合わせて、切り替え（T-p2s-cutover）の前に決める。

### T-p2c. Phase 2 のブラウザ側（Step 2-c1 から）

- ブラウザ側設計書 §15.3 の順に、2-c1（型・契約型）→ 2-c2（RecordingController）→ 2-c3（Finalizer）。サーバーの切り替えを待たずに進められる。T-p2s-cutover と並行可（触るのは `src/`・`test/`）。
- 2-g1 の前に D1（描画方式）・D2（ノートのエディタ）の判断が要る（§15.2）。
- `events.ts` を実装するとき、一覧の要求と重なった `jobs` の並べ方（client §8 の規則 1〜3）を満たす方法を決める：(a) 要求の間に `job` か `jobs` が届いたら一覧を取り直す（ブラウザだけで済む。推奨。取り直しの上限と、超えたときの扱いも決める）、(b) サーバーが発番済みの最大の `creation_seq` を付ける。設計書のコードはまだ満たさない。決めたら Phase 3 client §3.1 のコードにも当てる（2027-01-01 起票）。

### T-mark-retry. 印の書き込みの失敗の後、保存を自動で再開する ✅ 完了（2026-12-23・利用者判断：下書きの書き直しの成功で再開）

- 設計に反映済み（「今回の変更と残課題」の 2026-12-23）。起票時の案 (a) 今のまま・(b) 上限まで自動で試す、のどちらでもない第 3 案。

### T-win-acl. Windows のデータディレクトリの ACL を実機で確かめる（2026-12-13 起票・Phase 2 server の実装時）

- Windows の、`require_windows_mkdir_acl` が通す Python（系列ごとに、3.11 系は 3.11.10 以上・3.12 系は 3.12.4 以上・3.13 以降は 3.13.0b1 以上。3.11・3.12 の境目は正式版で、3.11.10rc1・3.12.4rc1 は断る。3.12.0〜3.12.3 は 3.11.10 より新しくても断る。英語以外の Windows では 3.13.0b1 は作成が `OSError` で失敗するので 3.13.0b2 以上。基本設計 §15）で、まだ無いデータディレクトリを `serve`（Phase 3 は `doctor --init-tls`・`user add` も）で作り、作成の直後（`restrict_to_current_user` の前）の ACL が現在のユーザー・SYSTEM・Administrators だけで、継承を切っていることを `icacls` で確かめる。
- 3.11.9 か 3.12.3 では、どのコマンドもデータディレクトリを作らずに終了コード 2 で終わることを確かめる（3.13.0a1〜a6 も断るが、先行版は入手しにくいので自動テストだけで確かめる）。
- 自動テストは版を引数で渡して判定と CLI の配線だけを確かめている（P2 server §23 の `test_require_windows_mkdir_acl_*`・`test_cli_refuses_windows_python_without_mkdir_acl_before_touching_data_dir`、P3 server §23 の `test_cli_before_serve_refuses_windows_python_without_mkdir_acl`）。並行可（実装と同時でよい）。

### T-rerun. STT の再実行で公開中の segments を残す ✅ 完了（2026-12-01・利用者判断：staged で入れ替え・失敗した Chunk は前の行を残す）

- 設計に反映済み（「今回の変更と残課題」の 2026-12-01（5 回目））。撮り直しの話者の引き継ぎが分離の区間を保存していない既知の制限は、そのまま残す（基本設計 §12.7）。

### T-lease-merge. `handle_merge` の lease 検査（lease 検査は 2026-11-13 に対応済み。残りは GPU の重ねの実測だけ）

`handle_merge` の lease 検査は Phase 2 / 3 とも入れた（回帰テスト `test_merge_from_expired_lease_does_not_write_transcript`）。要約の実行中（`summarizing`）に手動 STT の merge が版を進める件は、2026-11-15 に `handle_summary` が書き込みトランザクションで会議の `transcript_version` を読み直し、合成に使った版と違えば保存せず `repo.requeue_job` で同じ行を `pending` に戻す形で対応した（Phase 2 / 3。新しい版で合成し直す）。残りは次のとおり。

- ✅ 解決済み（2026-12-02・利用者判断：VAD と同じ形を共通化・前の Chunk が読めなければ Overlap なし）：Phase 3 の `_run_stt` と Phase 2 の `handle_transcribe` の読み取り失敗が、lease の確認も修復の確かめ直しもせずに Chunk を missing にしていた件。`handle_vad` の扱いを `_recover_unreadable_chunk` に切り出して共有した（Phase 3 の STT は OSError も捕まえる）。Live STT（`with_overlap=False`）はこの経路を通らない：2026-12-05（3 回目）から、読み取りに失敗したら確かめ直しの前に `InvalidAudioError` を投げ、`save_status` を変えない（欠損の判定は確定の VAD・STT に任せる）。前の Chunk（Overlap）の読み取り失敗で今の Chunk を missing にしていたのも直した（詳細は「今回の変更と残課題」の 2026-12-02（3 回目））。
- ✅ 解決済み（2026-12-01・T-rerun）：手動 STT（`request_rerun_stt`）の間も公開中の segments を残し、失敗したやり直しでも残すか（2026-11-18 のレビュー指摘。基本設計 §12.7 に現行の挙動と既知の制限を明記した）。今の実装：Phase 2 / 3 の `handle_transcribe` は、Chunk に merge を通った行（`repo.has_merged_segments`）があれば、`request_rerun_stt` が `pending` に戻した Chunk でも新しい結果を `staged_segments` に置き、次の merge で入れ替える（Chunk が `completed` のとき、会議に実行中（`leased` / `processing`）の merge があるときも同じ。どれでもなければ旧行をその場で消してから入れる。Phase 2 server §20 `handle_transcribe`・§15 の表）。以下は解決前（2026-11-18）に挙げた論点で、履歴として残す（今の実装の手引きにしない。決めた内容は上の T-rerun と「今回の変更と残課題」の 2026-12-01（5 回目））。当時決めることとしたもの：Phase 2 の `handle_transcribe` が `pending` に戻した Chunk の旧行を staged の経路で置き換えるか（当時 staged に置いたのは、Chunk が `completed` のときと、`completed` でなくても merge が実行中のときだけ）、Phase 3 の `handle_transcribe` の Live 結果の再利用と旧行の見分け方、VAD が `skipped` にした Chunk の旧行の扱い、`exclude_failed` 後の merge が旧行を含めるか、Phase 3 の `meeting_speakers` を消す時期。
- ✅ 解決済み（2026-12-02・利用者判断：確かめ直しと同じ仕組みを一般化・対象は VAD・STT・圧縮）：VAD・STT の `read_chunk_pcm`（Phase 2 / 3）がイベントループで読み込み・復号していた件。`_read_off_loop`（デーモンのスレッド・専用の枠 `CHUNK_READ_MAX_WORKERS`・`CHUNK_READ_TIMEOUT_S` で打ち切って TIMEOUT）で読むようにした。再 PUT の照合（`routes_phase1._stored_chunk_intact`）は今もイベントループで読む（対象外。詳細は「今回の変更と残課題」の 2026-12-02（4 回目））。
- ✅ 解決済み（2026-12-07・2 回目。利用者判断：表現に含める・午前／午後に限る）：期限の照合で、日本語の時間帯（「来週金曜午後」の「午後」。時刻の無いもの）を比べず、quote の「来週金曜午前」で通っていた件。日付・曜日などの後ろの「午前」「午後」を時刻と同じく 1 つの表現にした（`_TIME_OF_DAY_JA`。詳細は「今回の変更と残課題」の 2026-12-07（2 回目））。
- ✅ 解決済み（2026-11-18）：期限の照合で「1/2 19:00」と「1/21 9:00」が同じ表現になった件。数字と数字の間の区切りを残して切り出す（`_hint_text`・`_hint_key`）ようにし、`test_slash_date_keeps_the_separator_before_a_time` にこの組を足して通らないことを確かめた。区切りを書かずに続けた入力（「1/219:00」）は曖昧なまま（書いた本人にも区切れないので、別の表現として通さない側に倒れる）。
- 分離と STT を GPU で重ねるか（2026-11-15 に、合算の VRAM を実測していないので重ねない形にした。ライブ文字起こしが分離の間止まる）。実機で合算の最大値を測り、予算に収まれば設定で重ねられるようにするかを判断する。
- ✅ 判断済み（2026-12-07・2 回目。利用者判断：既知の制限のまま）：Phase 3 の rebuild で `meeting.json` が読めない会議（終了時刻が不正な値の控えを含む。2026-11-19 の 3 回目）は `recording` にした（送信中のブラウザの Chunk を断らないため）。ブラウザが確定を終えていた会議は `recording` のまま止まり、文字起こしされない。DB とバックアップを失い、さらに控えも壊れたときだけ起きるので、確定を進める経路は足さない（Phase 3 §18・§2.4 の既知の制限）。FLAC の有無で見分ける案は、圧縮が `completed` から `compress_after_days` 日後なので確定直後の会議を救えない。
- ✅ 解決済み（2026-12-06・2 回目）：Phase 1 の `start_server_state`（`minutes_local/phase1.py`）がデータディレクトリを mode を渡さずに `mkdir` してから `chmod(0o700)` していた件（確認項目書 AU-02。2026-11-19）。`mkdir(mode=0o700)` にし、Phase 2 / 3 server の `acquire_data_dir_lock`・`build_context` も同じ形に直した（詳細は「今回の変更と残課題」の 2026-12-06（2 回目））。
- ✅ 解決済み（2026-12-07・2 回目。利用者判断：Sweeper と同じ形）：Runner の `_publish_job` がコミット後に `db.read()` で読み直していた件。流す行を書き込みトランザクションの中で確定する（`_job_events`）。開始の後の読み直しの失敗でハンドラが走らなくなる問題も合わせて解消した（Phase 2 §13・Phase 3 §9）。ハンドラ側の `_publish_created_job` は今も読み直す（範囲外。「今回の変更と残課題」の 2026-12-07（2 回目））。

### T0. 2026-09-26 までの未コミット変更のコミット ✅ 完了（T10/T12 レビュー修正も 6a240d0 までコミット済み）

### T1. レビュー修正の回帰テスト追加 ✅ 完了（2026-09-26・19 回目）

2026-09-25 のレビュー修正のうち、テストがないもの。どれも修正箇所を一時的に外して Red になることを確認済み。src は無変更。

| ID | 対象 | テストで再現する状況 | 触るファイル |
| --- | --- | --- | --- |
| T1-a | BackendHealthMonitor | ✅ `checkOnce` の応答待ち中に `stop()` → `start()` しても、ポーリングが 1 系統だけになる | `test/backend-health-monitor.test.ts` |
| T1-b | LocalSaveScheduler | ✅ backend 停止中に N 回 `enqueue` しても、各キーへの `BACKEND_UNAVAILABLE` 書き込みは 1 回だけ。復帰 → 再停止したら再び書く | `test/local-save-scheduler.test.ts` |
| T1-c | RecordingController | ~~`flush()` と `stop()` が重なっても、`stop()` は自分の `flushed` まで解決しない~~ → requestId 化の回帰テストで対応済み（2026-09-25） | — |
| T1-d | RecordingController | ✅ `stop()` 中に `meetingStore.put` が reject しても、トラック停止・`onmessage` の解除・会議ロックの解放が行われる | `test/recording-controller.test.ts` |

### T1-f. IDB 書き込みの非クォータ失敗と versionchange からの回復 ✅ 完了（2026-09-26・利用者判断：直接送信＋書き出し）

- `drainMemoryBacklog()` はクォータ以外の失敗で `directSaver`（`LocalSaver`）からサーバーへ直接 PUT し、失敗したら例外を投げてメモリ待機に残す。`exportMemoryBacklog()` で WAV を書き出せる。
- Finalizer は IDB にない連番でもサーバーに登録済みなら揃っているとみなす。
- 残り：UI 配線は T3、書き出した WAV をサーバーへ取り込む経路は保留・メモへ。

### T1-e. stop タイムアウト時の扱い ✅ 完了（2026-09-26・利用者判断：検出して警告）

- 状態は増やさない。Finalizer が確定時に `totalAudioFrames` と最後の Chunk の `endFrame` を比べ、欠けがあれば `{ ok: true, missingTailMs }` を返す（`measureMissingTailMs()` を export）。警告表示は T3。
- phase2-client §22 の「finalizing から再試行して失敗しても stop_requested に戻る」テストは、Phase 2 実装時に追加する。

### T2. Step 1-f: §20 / §21 の実装 ✅ 完了（2026-09-26・20 回目）

- 設計書のコードをそのまま配置し、テストを新規に書いた（`test/page-lifecycle.test.ts` 6 件、`test/quota-monitor.test.ts` 11 件）。
- DOM ライブラリは追加していない。`window` / `document` / `navigator` は `vi.stubGlobal` で差し替える（§24.1 に追記）。Node の `Event.returnValue` は旧仕様のアクセサなので、beforeunload の Fake はデータプロパティで上書きしている。
- `drainMemoryBacklog()` との連携は、§21 のコードが `QuotaAction` を返すだけで呼び出し側の責務なので、T3 の配線に移した。

### T3. アプリの配線と最小 UI ✅ 完了（2026-09-27）

設計は [docs/design-local-phase1.md](docs/design-local-phase1.md) §31（アプリの組み立て）。利用者判断（2026-09-26）：Vite を追加し、配線は設計書に節を足してから実装する。

| ID | 内容 | 状態 |
| --- | --- | --- |
| T3-a | Vite 7.3.6（devDependency）、`vite.config.ts`（127.0.0.1・strictPort・worker は ES）、`index.html`（§4.4 の CSP を meta で）、`src/main.ts`（Worklet を `?worker&url` で解決） | ✅ `npm run build` で Worklet が独立した JS として出る。dev サーバーで配信を確認 |
| T3-b | `src/app/app.ts`（`createApp` / `App` / `RecordingSession`）。§31.2 の配線表どおりに、Monitor↔Scheduler、起動時復旧、backend 復帰時の resumeAll と finalize 再試行、`setToken`、クォータ、drain、ページライフサイクル、stop → finalize をつないだ | ✅ `test/app.test.ts` 20 件。配線を 1 本ずつ外すと Red になることを確認済み |
| T3-c | 最小 DOM UI（§31.4） | ✅ 表示文言は Vitest、画面は Playwright で確認 |

T3-c の内容（§31.4）:
- `src/ui/recording-view.ts`（表示文言を作る純関数。28 件）と `src/main.ts`（DOM の薄い層）、`index.html`（画面と最小スタイル）
- `app.ts` に `listPendingFinalize()` / `retryFinalize()` を追加（「確定待ち」の手動再試行。backend 復帰時の自動再試行も同じ経路）
- Playwright で dev サーバーの画面を確認済み：サーバー未接続のバナー、ヘルプ文言が出る。コンソールのエラーなし（favicon は `data:,`）、通信先は 127.0.0.1 のみ
- 実マイクでの録音・同意ダイアログ・getUserMedia 拒否・タブの切り替えは未確認（T4）

### T4. 手動確認（Step 1-c / 1-d / 1-e / 1-f / 1-g）【A〜G 合格（2026-10-07）・H は既存 Chunk の再生待ち・任意の C2 と 1-g が残り】

- 1-c 結果：会議 `68c2f545-ff0a-4741-8f43-3b2fd46711c2`（無題の会議）。seq 0〜9 は各480,000サンプル、seq 10 は257,842サンプル。計316.115125秒、欠番なし、`fullChunks: 10` / `partialChunks: 1` / `allValid: true`。全11件の音声を利用者が確認した。Chromeでの単体再生は未確認（再生アプリ・OS・Chrome版も未取得）。外部通信ゼロの実機確認も未完了。録り直しは求めず、Chromeの確認を残して1-dへ進むと案内済み。

- 起動は `npm run dev` → http://127.0.0.1:5173/ 。1-c（実マイク → IDB）はサーバーなしでも確認できる（DevTools の Application → IndexedDB `minutes-local`）。
- 利用者承認済みの順序：1-c の5分実録音を利用者が操作して結果報告 → Python / FastAPI / SQLite の最小サーバーを実装 → 1-d〜1-f を結合確認。1-g の60分実録音は次回。詳細な1-cの手順は [README.md](README.md)。
- 最小サーバーは §12 の5 APIを実装済み。保存先は `private/phase1-data/`、127.0.0.1:43117。Pythonテストでトークン更新、CORS、原子的保存、冪等性、破損・容量不足・不完全な確定を検証済み。実ブラウザのPUTは未確認。
- 会議作成APIの配線漏れは修正済み。通常送信・復旧・直接送信は共通の登録を通り、録音開始はサーバーを待たない。
- 結果は [docs/design-local-phase1.md](docs/design-local-phase1.md) §28 の「状況」列に反映する。

### 次セッションの再開点：T4 実機再確認チェックリスト（2026-10-01 作成・A〜G 合格、H は一部確認）

- **履歴（2026-11-08・42 回目時点の T10 結果。最新の状態ではない）**：T10 は合格。利用者が手動再試行なしの確定を報告し、会議 `f4ea99b6…` の36.8080625秒・2 Chunk・サーバー確定済みの照合結果と一致。T12-b の案内後の会議 `bbd1a297…` は保存・確定済みまで43回目に照合した。まず物理切断で自動停止し通知が出たかを利用者へ確認する。その後、既存11 WAVの聴取（T4-H）を確認する。H の既存11件の Chrome 再生は全件最後までメディアエラーなく完了（2026-11-08・40 回目。消音・16倍速）、音が聞こえるかの聴取確認だけが未確認。**現在は通常 API・Vite とも停止中**（44 回目に利用者指示で停止）。テストとサーバーの再起動は利用者の指示があってから行う。

- **履歴：次セッションの再開点（2026-10-07 終了時。最新の状態ではない。T4-H の現状は上の項目と「現在地」の表を参照）**：
  1. 両サーバーは停止済み。T4 の必須項目 A〜G は合格。H は既存 Chunk の Chrome 再生が未確認で、結果を確認するまで合格としない（書き出した WAV の再生と外部通信なしは確認済み）。※その後 2026-11-08 に Chrome 再生は全件確認済み。残りは聴取確認のみ。
  2. **2026-11-08・39 回目更新**：T10/T12 は実装・自動テストに加え、実サーバー＋合成マイクの Chrome 結合確認済み。次は README「次の実機確認」に沿った実マイクでの短時間録音・物理切断と T4-H の既存 Chunk 再生確認。1-g（60 分実録音）は利用者指示で保留し、明示的な再開指示まで実施しない。
  3. 任意：C2（サーバー停止中に強制終了 → 再起動・トークン保存 → 開き直して再送）。
  4. ブラウザの IDB に会議 `6a108d86…`（G 書き出し）が確定待ちで残っている（Chunk は書き出した WAV にしかない）。再読み込み後の扱いは未確認。T12-d を参照。
  5. 書き出した WAV 2 件のコピーが `private/g-export/`（git 対象外）にある。不要なら削除してよい。
- **項目 F・G 合格、H は一部確認（2026-10-07）**：Chrome は利用者の**別プロファイル**で最初に開いてしまい、IDB が空だった（プロファイルごとに IDB が別）。前回と同じプロファイルで再開。
  - 前回の会議 `73f09961…` は、誤ったトークンで照合が 401 → 正しいトークンの保存（10:04:18）と同時に自動で `finalized`（14 Chunk・6,291,936 サンプル一致）。
  - F-1 画面ロック：会議 `da231ba0…`。Shift + Command + Q（ログアウト確認）→ すぐ Control + Command + Q でロック、約 20 秒後に解除。seq 0〜5 は欠番なく 0.07〜0.12 秒で登録、警告なし → **合格**（観測のみ）。
  - F-2 マイク切断：会議 `9a7c2188…`。「マイクが切断されました…」を表示。切断後は WAV がすべて 0 のまま停止まで続く（約 27 秒）。3 Chunk・`finalized` → **合格**。
  - G 書き出し：会議 `6a108d86…`。サーバー停止＋putChunk 失敗注入で、エラー通知・赤い警告・書き出しボタンが表示。書き出した 2 件（30.000 秒・20.218 秒、16 kHz/16 bit/mono、雑音 RMS 約 10）を確認 → **合格**。会議は確定待ちから抜けられない（T12-d）。
  - H：G で書き出した WAV を Chrome のタブで再生（0:20/0:20）。全試験で通信先は 127.0.0.1 のみ。合格条件の既存 Chunk の再生は未実施 → **保留**（書き出した WAV は既存 Chunk の代わりにしない）。
  - 記録は §28.1・§28.3・§28.4 に反映。
- **項目 F 途中（2026-10-03）**：会議 `73f09961…`（17:36:22 開始）。タブ切替（17:38:06〜17:38:21）・最小化（17:38:34〜17:39:08）とも、その間の seq 3・4 が予定どおり登録され警告なし → **合格**。画面ロックは未実施：利用者が記号「⌃」を Control と読めず別のキーを押し、何かのダイアログが出たまま約 1 分待った（文言・消え方は未確認）。その間 seq 5・6 の保存/送信が約 51 秒・21 秒遅れ、17:40:13 に同時登録。音声は欠けていない（全 Chunk 480,000 サンプル・offset 連続、seq 7 以降は通常の遅れ約 0.5 秒）。→ T11。
- **項目 E 合格（2026-10-03）**：同意キャンセルは何も表示せず録音・マイク要求・`POST /v1/meetings` なし（§3.9 はエラー表示を要求しないので、表の「エラー表示」はキャンセル時は不要と読む）。マイク Block では「マイクの使用が許可されていません…」を表示し録音せず、開始ボタンは再び有効。サーバーの会議数は 6 件のまま。**次は項目 F**（マイク権限を Allow に戻してから）。
- **項目 D 合格（2026-10-03）**：会議 `5bf17d06…`。録音中に別タブを開いても、新タブのお知らせ・確定待ちとも空で、元タブの seq 0〜3 は 30 秒間隔のまま登録。停止（17:23:31）で末尾 seq 4 の登録と同時刻に確定待ち（T10 と同じ）。停止後は両タブの確定待ちに表示され、新タブ側の「再試行」で `finalized`（5 Chunk・2,158,041 サンプル一致）。**次は項目 E**。
- **項目 C 合格（2026-10-03）**：会議 `d250e47c…`。seq 0〜8 登録後、録音 4:30〜5:00 の間にタスクマネージャーでタブを終了（時刻は控え損ね、サーバーの登録時刻から推定）。再読み込みで「前回中断された会議が 1 件」→ 手動操作なしで `finalized`（17:15:19）。`totalAudioFrames` 4,320,000 = 9 Chunk 分で一致、WAV 9 件。未送信 Chunk がなかったので再送経路は未検証。必要なら C2：サーバー停止中に強制終了 → サーバー再起動・トークン保存 → 開き直して再送を確認。**次は項目 D**。
- **項目 B 合格（2026-10-03）**：会議 `fb47e917…`。seq 0〜4 登録後にサーバーを 16:49:55〜16:55:15 停止。停止中はバナーの保持件数が増え、health は約5秒ごとに失敗、PUT なし、`[BackendHealthMonitor]` 警告は1回のみ。再起動直後は旧トークンで `POST /v1/meetings` 401 → 新トークン保存（16:55:42）で滞留 seq 5〜16 の12件が連番順に登録。停止後 26 Chunk（12,380,951 サンプル）全件 `registered`・WAV 26件・`meeting.json` 一致・`finalized`。確定は `waiting_local_save` から手動「再試行」（→ T10）。**次は項目 C**。
  - 途中経過：最初の会議 `c8512a13…`（7 Chunk）は旧トークンで 401 → 保存で seq 0〜5 を一括再送（401 復帰の実機確認）。利用者が誤って録音停止したため B には使わず、「再試行」で `finalized`。DevTools Network のフィルタに `health` が残っていて PUT が見えなかった点に注意。
- **項目 A 合格（2026-10-01）**：`68c2f545…` 11 Chunk・`e8328b9e…` 1 Chunk とも SQLite `finalized`・全件 `registered`・WAV と `meeting.json` あり。サンプル合計も 1-c の記録と一致。2 件目は `waiting_local_save` で止まり手動「再試行」で確定（§31.2 の既知の制約）。**次は項目 B**。
- 項目 A 中に見つかった別問題：保存済みトークンが 17 文字の非 ASCII（クリップボードの取り違え）で、全 fetch がヘッダー生成時に `non ISO-8859-1 code point` で失敗し「サーバー未接続」と表示されていた。再保存で解消。
- **2026-10-01 31 回目**：項目 A の最中に、ブラウザから 43117 への要求が1件も出ない不具合を発見・修正（上記「今回の変更」）。これ以前の「実ブラウザ確認済み」報告でサーバーにデータが無かったのはこれが原因。修正後、利用者のタブを再読み込みして A から再開する。

- 利用者は一度実ブラウザで確認したと報告したが、2026-10-01 にサーバー側を読み取り専用で照会すると、`private/phase1-data/minutes.sqlite` は meetings 0 件・audio_chunks 0 件、`recordings/` なし（最終更新 2026-09-28 11:44）。**実ブラウザの PUT が既定データ領域に届いた証拠はない**。1-d は通過扱いにしない。
- 利用者の依頼で、確認項目を下表にまとめた。利用者が再確認して結果を報告 → Claude がサーバー側を照合（SQLite・`recordings/<id>/` の WAV 件数と `meeting.json`・`GET /v1/meetings/<id>/chunks`・サーバーログ）→ §28 と本ファイルへ記録、の順。報告は途中の項目まででよい。
- 再開時の Claude 側：`npm run dev` と `.venv/bin/python -m minutes_local` をバックグラウンドで起動し `/v1/health` 200 を確認。起動のたびトークンが変わるので `pbcopy < private/phase1-data/token` でクリップボードへ渡す（値は表示しない）。2026-10-01 のセッションでは両サーバーを起動したが、終了時に停止した。
- 共通：Chrome で **http://127.0.0.1:5173/**（localhost 不可）。DevTools の Network（Preserve log）と Application → IndexedDB `minutes-local` を開く。項目ごとに会議ID・OK/NG、NG なら HTTP ステータス・画面表示・Console を報告。

| # | 項目 | 操作 | 合格条件 |
| --- | --- | --- | --- |
| A | 1-d 既存会議の送信・確定 | トークン保存 → 確定待ちの `68c2f545…` で「再試行」 | `POST /v1/meetings` 200/201、`PUT …/chunks/mic/0〜10` 200/201、`GET …/chunks`・`POST …/finalize` 200。IDB で会議 `finalized`・11件 `DB_REGISTERED`。停止後に「録音は継続中」が出ない。**サーバー側照合**：SQLite に会議1件・Chunk 11件、`recordings/68c2…/` に WAV 11件と `meeting.json`、GET 一覧 seq 0〜10 全件 registered |
| B | 1-d/1-e サーバー停止5分 | 新規会議で録音 → サーバー停止（Claude に依頼可）→ 5分継続 → 再起動・新トークン入力 | 停止中「サーバー未接続」表示と IDB 滞留。復帰後に連番順で再送・全件 `DB_REGISTERED`。録音停止後 `finalized` |
| C | 1-e 強制終了 | 別の新規会議で Chunk が1件以上入ったら Chrome タスクマネージャーでタブのプロセスを終了 → 同じ URL を開き直す | 保存済み Chunk が再送され `finalized` まで進む（直近最大30秒の欠落は仕様） |
| D | 1-f 別タブ | 録音中に同じ URL を別タブで開く | 録音中の会議が勝手に `stop_requested` / `finalized` へ移らない |
| E | 1-f 同意・権限 | 同意キャンセル／マイク権限拒否 | 録音が始まらずエラー表示 |
| F | 1-f 録音中の異常 | マイク切断・タブ切替・最小化・画面ロックを個別に | 警告表示。録音状態と Chunk 連番を記録（画面ロックは観測のみ） |
| G | 1-f WAV 書き出し | 下の手順5のとおり（サーバー停止＋putChunk 失敗注入 → 停止 → 書き出し → 再生 → 注入解除） | 警告表示、書き出した WAV が再生できる |
| H | 横断 | Chrome で既存 Chunk を1件再生、全試験で Network を監視 | 再生できる。127.0.0.1 以外への通信なし |

1-g（60分実録音）は別試験として最後。以下は各項目の詳細手順（旧版、内容は上表と同じ）。

### 実機確認の詳細手順

以下は順番に実施する。自動テストとループバックの `/v1/health` は通過したが、**2026-09-28 時点で既存会議の実サーバー登録は未確認**。最後の読み取り専用API確認では会議 `68c2f545-ff0a-4741-8f43-3b2fd46711c2` に404が返った。ブラウザの録音データと `private/phase1-data/` は削除せず、Step 1-c の5分録音もやり直さない。

1. **起動・準備**：2026-09-28 の作業終了時にVite（5173）とAPI（43117）は利用者の依頼で停止済み。リポジトリで `git status --short` を確認し、今回の未コミット差分を保持する。`lsof -nP -iTCP:5173 -sTCP:LISTEN` と `lsof -nP -iTCP:43117 -sTCP:LISTEN` で待受を確認し、停止していれば別ターミナルで `npm run dev`、`.venv/bin/python -m minutes_local` を起動する（依存がなければ先に `npm ci` / `uv sync --extra test`）。サンドボックス内で bind が `EPERM` ならサンドボックス外の起動を申請する。サーバー起動のたびトークンは再生成されるので、現行の `private/phase1-data/token`（0600）の内容をブラウザのトークン欄に入力する。トークン値はログ・報告・コミットに載せない。Chromeでは `localhost` ではなく **http://127.0.0.1:5173/** を使う（既存IndexedDBと同じオリジン）。
2. **1-d：既存11 Chunkの送信・確定**：Chromeで上記URLを開き、DevTools の Network（Preserve log）と Application → IndexedDB → `minutes-local` を表示する。トークンを保存し、画面に「確定待ち」が残れば対象会議の「再試行」を押す。Networkで `POST /v1/meetings` が200/201、同会議の `PUT /chunks/mic/0`〜`10` が200/201、`GET /chunks` と `POST /finalize` が200であることを確認する。OPTIONSはCORSプリフライトなので正常。IDBの対象会議が `finalized`、11件のChunkが `DB_REGISTERED`、GET一覧で seq 0〜10・全件 `registered: true` なら1-dの実機判定を通す。停止後バナーに「録音は継続中」が出ないことと、Networkに外部ホストがないことも記録する。失敗時はHTTPステータス・画面通知・Consoleを記録し、データ削除や録り直しをせず原因を調べる。
3. **1-d/1-e：停止・復旧**：別の新規会議で録音を始め、サーバーをCtrl+Cで止めて5分間録音を続ける。録音中はタブを維持し、IDBの滞留Chunkと「サーバー未接続」表示を確認する。録音を続けたままサーバーを再起動して新しいトークンを入力し、連番順に再送され全件 `DB_REGISTERED` になることを確認してから録音停止し、`finalized` を確認する。強制終了の試験はさらに別の新規会議で、Chunkが1件以上IDBに入った後、Chromeのタスクマネージャーから録音タブのプロセスを終了して再度同じURLを開く（通常のタブ閉じはpagehideを通るため代用しない）。保存済みChunkが再送され、会議が確定待ちから復旧することを確認する。直近最大30秒が失われうることは仕様として記録する。
4. **1-f：ブラウザの手動項目**：新規会議で一方のタブが録音中に同じURLを別タブで開き、前者が勝手に `stop_requested` / `finalized` へ移らないことを確認する。同意キャンセル、マイク権限拒否、録音中のマイク切断、タブ切替、最小化、画面ロックを個別に試し、画面の警告・録音状態・Chunk連番を記録する。画面ロック時のAudioContext動作はOS依存として観測結果のみ記す。Chrome単体での11 WAV再生と外部通信ゼロも、この機会に確認する。
5. **1-f：IDB障害＋サーバー停止時のWAV書き出し**：既存会議に触らず短い新規会議を開始し、サーバーを停止する。DevTools Consoleで `const { ChunkStore } = await import('/src/storage/idb.ts'); window.__minutesOriginalPutChunk = ChunkStore.prototype.putChunk; ChunkStore.prototype.putChunk = async function () { throw new Error('T4 injected IDB write failure'); };` を実行する。30秒以上録音して1件以上のChunk生成を待ち、録音停止後、警告と「WAVを書き出す」ボタンからファイルを保存して再生確認する。最後に `ChunkStore.prototype.putChunk = window.__minutesOriginalPutChunk; delete window.__minutesOriginalPutChunk;` で注入を解除する（ページ再読み込みでも解除されるが、書き出し完了前は再読み込みしない）。この試験で書き出したWAVのサーバー取込経路は未設計なので、ファイルを手元に保持する。
6. **記録と次段階**：各試験の会議ID、Chunk件数・連番、IDB状態、HTTPステータス、警告・エラー、外部通信の有無を [docs/design-local-phase1.md](docs/design-local-phase1.md) §28 と本ファイルへ反映する。失敗時は原因と再試験条件を記し、通過扱いにしない。必要な修正後は `.venv/bin/python -m pytest -q`、`npm run typecheck`、`npm test`、`npm run build`、`node scripts/sync-design-code.mjs --check`、`git diff --check` を実行する。1-g の60分実録音（120 Chunk、欠番なし、全件 `DB_REGISTERED`、外部通信なし）は別の試験として最後に実施する。コミットは利用者の指示・承認後のみ行う。

### T11. ダイアログ表示中に Chunk の保存・送信が止まる疑い【2026-10-07 再現せず・保留】

- T4-F で、何らかのダイアログ（⌘Q による「Chrome を終了しますか」や、ページの離脱確認の可能性）が出ている約 1 分間、seq 5・6 の登録が遅れた。ページのメインスレッドが止まるダイアログ（beforeunload の確認など）であれば、Worklet が作った Chunk の IDB 書き込みも待たされ、その間のクラッシュで「直近最大 30 秒」を超えて失われうる。
- 次回、利用者にダイアログの文言を確認するか、録音中に Command + Q を押して再現する。原因がページのダイアログなら、§20 に「確認ダイアログ中は保存が止まる」旨を書くか、警告の出し方を見直す。
- 2026-10-07：ダイアログは macOS のログアウト確認（Shift + Command + Q、56 秒のカウントダウン付き）と判明。今回はその表示中・画面ロック中とも遅れなし（0.07〜0.12 秒）。前回の 51 秒の遅れは再現せず原因不明のまま。ダイアログを出していた時間が前回より短かった可能性がある。

### T12. T4（2026-10-07）で見つかった観察【2026-11-08 実サーバー結合確認済み・実マイク確認待ち】

- a. **誤ったトークンが画面に出ない**：`/v1/health` は認証なしでも 200 を返し、`unauthorized` は PUT の 401 でしか立たない（`src/api/backend-health-monitor.ts`）。送る Chunk がないと、Finalizer の `list HTTP 401` だけが通知に出る。案：Finalizer・Registrar の 401 も Monitor に知らせる、または health の `capabilities` 欠落を「トークン不一致の疑い」として表示する。
- b. **マイク切断後も無音のまま録音が続く**：警告で停止を促す設計（§15）どおりだが、長い会議で見落とすと無音の Chunk がたまる。自動停止や無音の継続時間の表示を検討する。
- c. **「前回中断された会議」の文言**：通常停止で確定待ち（`stop_requested`）だった会議も、再読み込み時に「前回中断された会議が 1 件あります」と出る（起動時復旧が `stop_requested` も数える）。文言を「確定待ちの会議」と分けるか検討する。
- d. **Chunk を失った会議を確定待ちから外せない**：G のように IDB にもサーバーにも Chunk がない会議は、再試行しても `waiting_local_save` のまま。トークン保存時の自動再試行では通知も出なかった。利用者が「確定を諦める」操作（または書き出した WAV の取り込み）が Phase 1 にない。
- 付随：「サーバー未接続 —— 0 個の Chunk を…」の件数は IDB の Chunk だけを数え、メモリ待機の Chunk は赤い警告で別に示す。2 本の帯の数字が食い違って見える。

#### 共通方針と受入条件（2026-11-08）

次アクションの依頼により a → c → b → d の順に実装済み。各不具合の回帰テストで修正前の Red → 修正後の Green を確認した。過去の T4 合格項目の判定は変更しない。39 回目に実サーバー＋合成マイクで再確認済み。実マイク・既存会議での再確認は未実施。

- a：Registrar／Finalizer の 401/403 を Monitor に通知。送信 Chunk がない場合、直接送信、認証修正後の復帰を検証。
- c：復旧前の状態を保存し、中断と確定待ちの件数を分ける。別タブの状態変更はロック取得後に再確認。
- b：mic の ended で通常停止を一度だけ実行。手動停止との競合、mute では停止しないこと、メモリ未保存時の書き出し案内を検証。
- d：確認付き「確定を中止」でローカルの `abandoned` に永続化。データは削除せず、復旧・再送・確定から除外。確定 POST 中の中止拒否、キャンセル、書き出し失敗時の中止防止、再起動後の保持を検証。中止前から送信中の PUT は取り消さない。既存会議 `6a108d86…` は変更していない。
- 共通：会議ごとの失敗理由・保存先別件数、同じ失敗通知の重複抑止を実装。画面検証は `/tmp/minutes-t12-browser.cjs`、画像は `/tmp/minutes-t12-ui.png`（専用 origin 127.0.0.1:5188・使い捨てプロファイル・模擬 API・合成マイク、アプリの外部ホスト宛てリクエストなし／pageerror なし）。

- **共通**：「何が失敗したか」「音声がどこまで保存されているか」「次にできる操作」を同じ画面に示す。再試行で回復可能な状態と、操作が必要な状態を分け、成功通知で失敗を隠さない。自動再試行の失敗も会議ごとに表示し、同じ通知を連打しない。
- **a／認証**：Registrar・Finalizer の 401/403 も Monitor に伝える。health 200 や capabilities 欠落だけで認証の成否を推測しない。トークン修正への導線を表示し、正しいトークン保存後に送信・確定を再試行する。受入条件：送信 Chunk がゼロでも一覧／確定／会議登録の認証失敗を表示でき、修正後に回復する。トークン自体は通知・ログに出さない。
- **b／マイク切断**：トラックの ended（切断確定）で通常の停止処理を一度だけ呼び、取得済み音声を保存する。単なる無音・一時的 mute は自動停止の根拠にしない。切断で停止したことと、マイクを選び直して新しい録音を始める操作を示す。受入条件：手動停止との競合でも二重停止せず、切断後に無音 Chunk を作り続けない。保存不能なら書き出しを促す。
- **c／起動時文言**：復旧前の status に基づき、recording の中断と stop_requested／finalizing の確定待ちを分けて通知する。受入条件：通常停止の再読み込みでは「前回中断」と表示せず、混在時はそれぞれの件数と確定待ち一覧への導線を示す。別タブで録音中の会議は対象外。
- **d／回復不能**：「確定を中止して一覧から外す」を追加する方針。確定成功とは扱わず、専用の中止状態で永続化する。音声・メタデータ・サーバー側データは削除しない。操作時に対象会議と未保存音声の可能性を説明し、メモリ待機があれば先に WAV 書き出しを案内したうえで明示確認を取る。受入条件：会議ロック下で録音／確定処理との競合を防ぎ、再読み込み後も中止状態が残り、自動再試行対象から外れる。書き出し済み WAV の取り込みは今回の範囲外。既存の `6a108d86…` を現時点で変更しない。
- **件数表示**：IDB 内の未送信件数と、メモリ内の未保存件数を保存先名付きで区別し、0 件でも未保存音声がないと誤認させない。
- a → c → b → d の順で TDD 実装済み。d は永続状態・復旧・UI を合わせて検証した。1-g の保留解除はこれらの完了から自動判断せず、利用者の再開指示を待つ。

### T10. 録音停止のたびに「確定待ち」になる ✅ 完了（2026-11-08 実機確認合格）

- 実機結果：会議 `f4ea99b6…`、36.8080625秒・2 Chunk、サーバーで登録・確定済み。利用者が手動の「再試行」を押さずに確定したと報告。WAVのサンプル数・ハッシュ・連番・offsetの連続性は41回目に照合済み。

- T4-A・`c8512a13`・T4-B・T4-D の 4 回に加え、2026-10-07 の F-1・F-2・G でも（計 7 回）、停止直後は末尾 Chunk が PUT 中のため Barrier が `waiting_local_save` で止まり、手動の「再試行」が要った。§31.2 の「既知の制約」は実際には毎回起こる。
- 対応：Scheduler が成功状態を IDB に書き終えた後に App へ通知し、停止済みの会議をロック付きで自動再試行する。実行中の Barrier と通知が重なった場合は再判定を予約する。自動再試行は保存待ちからの復帰に限定し、照合不一致からの再送ループは回帰テストで防ぐ。録音中・別タブのロック保持中・メモリ未保存時は確定しない。停止後／Barrier 実行中の完了の 2 件で Red → Green を確認。復帰時の複数 Chunk と保護条件も回帰テストに追加。UI 文言も自動再試行に合わせた。60 分実録音は実施していない。
- 付随の観察：`MeetingRegistrar` は成功結果を覚えないため、PUT 2 件ごとに冪等な `POST /v1/meetings` が出る。実害はないが、要求数を減らすなら登録済み会議をメモする。

### T9. T4-A で見つかった UI/診断の改善 ✅ 完了（a・c 2026-10-01、b 2026-10-03）

- a. ✅ 完了（2026-10-01・32 回目）：`App.setToken` が空白を含まない印字可能 ASCII 以外を保存せずエラーにする。テスト3件（修正前に Red を確認）。§4.3・§31.2 に反映。
  - 元の課題：トークン保存時に形式を検証する（ISO-8859-1 外・空白混入を拒否して通知）。現状は `trim()` のみで、不正な値を保存すると全通信が送信前に例外になり「サーバー未接続」とだけ出る。
- b. ✅ 完了（2026-10-03・33 回目）：`BackendHealthMonitor.checkOnce` の例外で UNREACHABLE にしたとき、`<name>: <message>` を `console.warn` に残す。同じ理由は連続して出さず、到達できたらリセット。テスト2件（修正前に Red を確認）。§18 の本文に追記。`LocalSaver`・`MeetingRegistrar` は元から理由を `fail()` に残しているため対象外。`App` の `getMeeting` フォールバックの `catch {}` は代替値を返す設計なので据え置き。
  - 元の課題：`BackendHealthMonitor.checkOnce` などの `catch {}` で UNREACHABLE とした理由を `console.warn` に残す（原因特定に時間を要した）。
- c. ✅ 完了（2026-10-01・32 回目、文言修正を採用）：「確定待ち（サーバーへの保存が終わったら、確定待ちの会議の「再試行」を押してください）」に変更。Chunk 登録完了時の自動再試行は後日 T10（2026-11-08）で実装。
  - 元の課題：`finalizeResultText` の `waiting_local_save` 文言「サーバーへの保存が終わると自動で確定します」が §31.2 の既知の制約（自動再試行されない）と食い違う。文言を直すか、Chunk 登録完了時に Barrier を再試行する配線を足すかを決める。

### T5. 録音中の会議を起動時復旧から守る ✅ 完了（9 回目のレビュー対応）

- 2026-09-25 のレビュー指摘（3 回目）。別タブで録音中に新しいタブが開くと、`recoverOnStartup` がその会議を `stop_requested` に落とし、Barrier の自動再試行で録音中に finalize されうる（§3.1 で複数タブの同時録音を許している）。
- 対応: 会議ごとの Web Lock（`src/recording/meeting-lock.ts`）。`start()` が recording を書く前に取得し `stop()` の finally で解放、`recoverOnStartup` はロック保持中の会議と Chunk に触らない。`RecordingControllerDeps.locks` と `recoverOnStartup` の第 4 引数 `locks` を追加し、テストはハーネスの `FakeLockManager` を使う。

### T6. stop() の Worklet 無応答をどう扱うか ✅ 完了（T1-e で対応）

- 専用の失敗状態は足さず、Finalizer の `missingTailMs` で検出・警告する方針に決定。クラッシュ復旧した会議は §23 が `audioFrameCount` を最大 `endFrame` から復元するので欠けとは判定されない。

### T7. 起動時復旧が non-retryable の Chunk も再送する ✅ 完了（5 回目のレビュー対応）

- `recoverOnStartup` は GENERATED / SAVING の Chunk だけを `LOCAL_SAVE_PENDING` に書き戻すようにした。non-retryable の `LOCAL_SAVE_FAILED` は `isResumable` で除外され、再送されない。

### T8. テストハーネスの固定 tick 待ちを条件待ちにする【T0 の後／テストのみ・要方針確認】

- 背景（16 回目のレビュー指摘、今回は見送り）: `test/harness.ts` の `advance()` は `setTimeout(0)` を 10 回、`test/local-save-scheduler.test.ts` の `advance` は 20 回回して非同期処理の完了を待つ。`FakeServer` の `sha256Hex`（crypto.subtle）と `Blob.arrayBuffer()` は libuv のスレッドプールで完了するため、負荷が高いと tick 数が足りずに不安定になりうる。
- 見送った理由: 指摘の案（`advance()` から待ちを外し、最終状態を `vi.waitFor` でポーリングする）では、`for (…) await h.advance(600_000)` のように「1 回の advance で保存と再試行タイマーの登録まで済んでいる」ことを前提にしたループが崩れる（タイマー登録前に時計だけ進む）。`backend-outage.test.ts`（設計書と完全一致）も同じ前提に立っている。
- 案: `advance()` の中で「待つ条件」を固定 tick 数から条件にする（例: Scheduler の `pendingCount` と送信中の数がともに 0 になり、FakeServer に処理中の要求がなくなるまで待つ。上限つき）。Scheduler に送信中の数を読むゲッターを足すかは要確認。
- 対象: `test/harness.ts`、`test/local-save-scheduler.test.ts`、`test/crash-recovery.test.ts`、`test/finalizer.test.ts`、`test/backend-outage.test.ts`、および設計書の対応するテストのコードブロック。

### 保留・メモ

- T1-f で書き出した WAV（`exportMemoryBacklog()`）をサーバーへ取り込む経路は未設計。必要になったら Phase 2 以降で API を検討する。
- 直接送信した末尾の `endFrame` は IDB に残らず、再読み込み・クラッシュ後の復旧は IDB の Chunk だけで `audioFrameCount` を補うため小さくなりうる（サーバーは保存するだけで確定は通る。末尾の欠けの計測が過小になる）。直すなら `ChunkListResponse` に `endFrame` を足して復旧・Finalizer で補う（API 変更・要確認、59 回目のスキップ）。
- `package.json` に lint スクリプトがない。コミット前の確認は現状 `typecheck` + `test` のみ。
- 設計書のテストコード（`test/harness.ts`、`test/crash-recovery.test.ts`、`test/chunk-standalone.test.ts`、`test/resampler-aliasing.test.ts`）は、実装側にテストを足したため設計書と一致しない。設計書側は「最低限のテスト集合」という扱いで許容している。

---

## セッションログ

新しい順。1 セッション 3〜5 行まで。各記録のコミットの状態は書いた時点のもの（冒頭の「記録の状態」）。

### 2027-01-02（9 回目。レビュー指摘 1 件）

- 有効。Red で再現してから対応した。指摘どおりの直し方だけでは DB に残らないことを確かめ、`codec` も一緒に直した。詳しくは「今回の変更と残課題」。
- コミットは利用者の指示待ち。次は 7 回目の記録と同じ（T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c）。

### 2027-01-02（7 回目。レビュー指摘 1 件）

- 有効。Red で再現してから対応した。同じ原因のタイムアウトの経路と、起動に失敗したプールに要求が残る不具合も直した。詳しくは「今回の変更と残課題」。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-02（6 回目。レビュー指摘 4 件）

- 使い捨てのテストで現行コードの挙動を確かめてから判定した。有効 2 件・一部有効 1 件を対応し、録音の読み取りの上限は fe2ba79 で対応済みのためスキップ。詳しくは「今回の変更と残課題」。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-02（5 回目。レビュー指摘 1 件）

- Red で再現してから対応した。指摘どおりフラグを足すだけでは、同期に失敗した後のやり直しが同期しないまま消すので、必ず同期する形にした。詳しくは「今回の変更と残課題」。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-02（4 回目。レビュー指摘 2 件）

- 2 件とも再現してから対応した。控えの指摘は文面どおりに書くと条件が一度も真にならないので、会議 ID と世代の照合を足した。詳しくは「今回の変更と残課題」。
- 検証（3 つの一式、計 3,620 件）は、テスト 1 件の単位で 8 分割・8 並列にして 1 分 56 秒だった。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-02（3 回目。レビュー指摘 5 件）

- 5 件とも対応した。「内容を比べてから消す」は、`_move_back` が削除の途中（書き込みロックの中・イベントループの上）でも呼ばれるので、そのまま足すと 1 件目の指摘（上限の無い読み取り）を作り直す。呼び出し元ごとに、比べるかどうかを分けた。詳しくは「今回の変更と残課題」。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-02（2 回目。レビュー指摘 2 件）

- 2 件とも Red で再現してから対応した。照合は要るときだけ行う（常に行うと、読めない録音のある会議を消せなくなる）。詳しくは「今回の変更と残課題」。
- 検証を 5 並列にしても 2 分 24 秒かかった。大きいテストのファイル 1 つの待ち時間が長いので、次はファイルの中も分ける。

### 2027-01-02（1 回目。Dependabot #16 と、対応済みの指摘 4 件の確認）

- vite を 7.3.8 へ更新した。「Dependabot has taken too long」は、手動の更新で足りるので設定は変えていない。
- 指摘 4 件は 2027-01-01（3 回目）の差分で修正済み。回帰テスト 5 件が HEAD（7c2cc36）のコードで Red、今のコードで Green になることを確かめ直した。コードは変えていない。

### 2027-01-01（3 回目。レビュー指摘 4 件）

- 4 件とも Red で再現してから対応した。STT の競合のテストは、完了を別のスレッドから知らせないと再現しない（同じスレッドからだと、期限より先に結果が届く）。
- 容量が違う GPU の混在と、`anyio` の依存の宣言は変えていない。詳しくは「今回の変更と残課題」。

### 2027-01-01（2 回目。レビュー指摘 3 件）

- 控えを書く条件を 1 か所にまとめ、録音の照合を連番の数にした（どちらも Red で再現してから対応）。`jobs` の並べ方は設計の規則だけを決めた。詳しくは「今回の変更と残課題」。
- Python 1,107 件通過・5 件 skip・12 件除外、展開した設計書は Phase 2 server 1,112 件・Phase 3 server 1,320 件（3.12。ファイルごとに分けて並列に実行した合計）、typecheck・`npm test`（498）・sync --check 通過。client の設計書は本文だけを変え、展開したコードが変更前と同じことを確かめたので、client の検証は実行していない。
- 判定を外す・指摘どおり一律に断る・名前の桁数で比べる、の 3 つのコピーで、対応するテストがそれぞれ 5・1・1 件落ちることを確かめた。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2027-01-01（1 回目。レビュー指摘 2 件）

- 2 件とも 2026-12-28（2 回目）と同じ指摘。STT の予算は対応済みでスキップ。録音の世代は、会議の登録の再送が失われた控えを書き直す経路が残っていたので、Red で再現してから対応した（回帰テスト 1 件と、正しい動作を変えないことの守り 1 件）。詳しくは「今回の変更と残課題」。
- 対応済みの分は、展開した Phase 3 server のコピーで保護を 1 つずつ外して確かめた（`_belongs_to`・`_holds_other_recording`・`_Worker.held` で、それぞれ 6・5・2 件落ちる）。
- Python 1,099 件通過・5 件 skip・12 件除外、展開した設計書は Phase 2 server 1,104 件・Phase 3 server 1,312 件（3.12。どれもファイルごとに分けて並列に実行した合計）、typecheck・`npm test`（498）・sync --check 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-28（2 回目。レビュー指摘 2 件と SonarQube Cloud の PR #18）

- DB を古いバックアップに戻したときの録音の世代の取り違えと、STT のモデルを替える間の予算の見落としを、Red で再現してから対応した。SonarQube は画像で見えた 4 件と、同じ規則に当たる PR の新しい行を直した。詳しくは「今回の変更と残課題」。
- Python 1,097 件通過・5 件 skip・12 件除外（3.14.7。`server_tests` の 12 件を含む）、展開した設計書は Phase 2 server 1,102 件・Phase 3 server 1,310 件（3.12。変更したテストの 3 ファイル 375 件は 3.11.17 でも。スクリプトの server と同じ手順を、テストを分けて並列に実行した合計）、typecheck・`npm test`（498）・sync --check 通過。client の設計書と `src/` は変えていないので、client の検証は実行していない。
- コミットは利用者の指示待ち。push の後に SonarQube Cloud のゲートと、残り 2 件の内容を確かめる。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-28（1 回目。過去のものを含むレビュー指摘のまとめ）

- 貼り付けられた指摘（過去の回の分を含む）を今のコードと照合し、まだ有効なものを Red で再現してから対応した。Phase 2 client / server・基本設計・Phase 3 client / server・確認項目書を合わせた。詳しくは「今回の変更と残課題」。
- Python 1,076 件通過・5 件 skip・12 件除外、設計書の検証（p2s 1,081・p3s 1,282 を Python 3.11.17・3.12・3.14.7、client 722・757）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（6 回目。レビュー指摘 6 件）

- 3 件（時計が戻ったときのジョブの順序・期限のタイムゾーン・行が消えた推論との排他）を Red で再現してから対応した。会議 ID の再利用の 3 件は T-recreate に記録済み。Phase 2 server・基本設計・Phase 3 server を合わせた。詳しくは「今回の変更と残課題」。
- Python 981 件通過・5 件 skip・12 件除外、設計書の検証（p2s 986・p3s 1179 を Python 3.12。client は変更が無いので未実行）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（5 回目。レビュー指摘 2 件）

- 期限の年度と月日の組（「来年度11月20日」）を Red で再現してから対応した。作り直した会議への処理の要求は再現して T-recreate と server §26 R8 に足した（コードは変えていない）。Phase 2 server・基本設計を合わせた。詳しくは「今回の変更と残課題」。
- Python 906 件通過・5 件 skip・12 件除外、設計書の検証（p2s 911・p3s 1101 を Python 3.12。client は変更が無いので未実行）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（4 回目。レビュー指摘 7 件）

- 7 件を検証し、インライン 4 件を対応した。アーキテクチャ 3 件はコードを変えず、SSE の件を T-recreate に足した。Phase 2 server・基本設計・確認項目書を合わせた。詳しくは「今回の変更と残課題」。
- Python 878 件通過・5 件 skip・12 件除外、設計書の検証（p2s 883・p3s 1073 を Python 3.12。client は変更が無いので未実行）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（3 回目。レビュー指摘 5 件）

- 5 件を検証し、4 件を対応した（`settle_deletions` の起動順は設計どおりで変更なし）。Phase 2 server・基本設計・Phase 3 server を合わせ、T-stalled-io を残りの分に書き直した。詳しくは「今回の変更と残課題」。
- Python 874 件通過・5 件 skip・12 件除外、設計書の検証（p2s 879・p3s 1069 を Python 3.12、client 717・752）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（2 回目。レビュー指摘 5 件）

- 5 件すべてを検証して対応し、Phase 2 server・基本設計・Phase 3 server を合わせた。T-stalled-io を起票した。詳しくは「今回の変更と残課題」。
- Python 825 件通過・5 件 skip・12 件除外、設計書の検証（p2s 830・p3s 1020 を Python 3.12）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-27（レビュー指摘 7 件）

- 7 件を検証し、6 件を対応した（Cookie 認証は利用者判断のまま）。Phase 2 client / server・基本設計・Phase 3 server・確認項目書を合わせ、T-active-summary を起票した。詳しくは「今回の変更と残課題」。
- Python 797 件通過・5 件 skip・12 件除外、設計書の検証（p2s 802・p3s 992 を Python 3.11.17・3.12.15・3.14.7、client 717・752）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate と Cookie（AU-10）の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（6 回目。レビュー指摘 5 件）

- 5 件すべてを検証して対応し、Phase 2 server・基本設計・Phase 3 server・確認項目書を合わせた。`storage/deletion.py` を足し、会議の削除の順序を変えた。詳しくは「今回の変更と残課題」。
- Python 766 件通過・5 件 skip・12 件除外、設計書の検証（p2s 771・p3s 962 を Python 3.11.17・3.12・3.14.7、client 715・750）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（5 回目。レビュー指摘 5 件）

- 5 件すべてを検証して対応し、Phase 2 server・基本設計・Phase 3 server・確認項目書を合わせた。`processing_jobs.attempt_stt_model` を足した。詳しくは「今回の変更と残課題」。
- Python 734 件通過・5 件 skip・12 件除外、設計書の検証（p2s 739・p3s 927 を Python 3.11.17・3.12・3.14.7、client 715・750）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（4 回目。レビュー指摘 5 件）

- 5 件すべてを Red で再現してから対応し、Phase 2 server・基本設計・Phase 3 server を合わせた。`storage/model_lock.py` を足した。T-ja-today を完了にした。詳しくは「今回の変更と残課題」。
- Python 724 件通過・5 件 skip・12 件除外、設計書の検証（p2s 729・p3s 917 を Python 3.11.17・3.12・3.14.7、client 715・750）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（3 回目。レビュー指摘 9 件）

- 9 件すべてを Red で再現してから対応し（満杯は本物の `SQLITE_FULL` で再現）、Phase 2 server・基本設計・Phase 3 server・確認項目書を合わせた。T-vad-commit を完了にし、T-ja-today を起票した。詳しくは「今回の変更と残課題」。
- Python 690 件通過・5 件 skip・12 件除外、設計書の検証（p2s 695・p3s 882 を Python 3.11.17・3.12・3.14.7、client 715・750）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（2 回目。レビュー指摘 6 件）

- 6 件すべてを Red で再現してから対応し、Phase 2 client / server・基本設計・Phase 3 client / server を合わせた。詳しくは「今回の変更と残課題」。VAD の同じ隙間を T-vad-commit に起票した。
- Python 648 件通過・5 件 skip・12 件除外、設計書の検証（p2s 653・p3s 836 を Python 3.11.17・3.12・3.14.7、client 715・750）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-26（レビュー指摘 8 件）

- 8 件すべてを Red で再現してから対応し、Phase 2 client / server・基本設計・Phase 3 client / server を合わせた。詳しくは「今回の変更と残課題」。
- Python 636 件通過・5 件 skip・12 件除外、設計書の検証（p2s 641・p3s 823 を Python 3.11.17・3.12・3.14.7、client 708・743）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-25（2 回目。レビュー指摘 8 件）

- 8 件すべてを Red で再現してから対応し、Phase 2 client / server・基本設計・Phase 3 client / server を合わせた。詳しくは「今回の変更と残課題」。
- Python 585 件通過・12 件除外、設計書の検証（p2s 585・p3s 764 を Python 3.11.17・3.12・3.14.7、client 706・741）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。push の後に SonarQube Cloud のゲートを確かめる。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-25（レビュー指摘 13 件と SonarQube Cloud の品質ゲート）

- 12 件を Red で再現してから対応し、Phase 2 client / server・基本設計・Phase 3 client / server・確認項目書を合わせた。削除した会議 ID（T-recreate）は利用者判断のまま、影響を確かめて書き直した。品質ゲートの原因（Reliability 7 件）を直した。詳しくは「今回の変更と残課題」。
- Python 567 件通過・12 件除外、設計書の検証（p2s 567・p3s 746 を Python 3.11.17・3.12・3.14.7、client 699・734）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。push の後に SonarQube Cloud のゲートを確かめる。次は T-recreate の判断・T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-24（2 回目。レビュー指摘 19 件）

- 19 件（インライン 15・Minor 1・アーキテクチャ 3）を再現してから全件対応し、Phase 2 client / server・基本設計・Phase 3 server・確認項目書を合わせた。詳しくは「今回の変更と残課題」。
- `pytest` 512 件通過・12 件除外、設計書の検証（p2s 512・p3s 690 を Python 3.11.17・3.12・3.14.7、client 694・729）、typecheck・`npm test`（498）・sync --check 通過。
- コミットは利用者の指示待ち。次は T-p2s-cutover（承認待ち）・T-p2c。

### 2026-12-24（レビュー指摘 20 件）

- 20 件（インライン 15・Minor 2・アーキテクチャ 3）を再現してから全件対応し、Phase 2 client / server・基本設計・Phase 3 server・確認項目書を合わせた。詳しくは「今回の変更と残課題」。
- `pytest` 444 件通過・12 件除外、`verify-design-docs.sh`（p2s 444・p3s 620 を Python 3.11.17・3.12・3.14.7、client 689・724）、typecheck・`npm test`（498）・sync --check 通過。
- コミット済み（a2f67f9・92c09d9・c0755e4・fe88d86・2b6d8c0・896536f）。次は T-p2s-cutover（承認待ち）・T-oom-second・T-p2c。

### 2026-12-23（2 回目。レビュー指摘 24 件）

- Phase 2 サーバーの指摘 24 件を再現してから全件対応し、Phase 2 server・基本設計・Phase 3 server・確認項目書を合わせた。主なもの：録音を消せるまで会議を残す削除、PUT と確定の競合、確定前の `exclude-failed`、ノートの `If-Match` 必須（R5）、短縮 ID の共有、英語の重複、VAD の集計、Ollama のプロキシ。
- `pytest` 383 件通過・12 件除外、`verify-design-docs.sh server`（p2s 383・p3s 557）を Python 3.11.17・3.12・3.14.7 で通過、typecheck・`npm test`（498）・sync --check 通過。client は無変更のため未実行。コミットは利用者の指示待ち。次は T-p2s-cutover（承認待ち）か T-p2c。

### 2026-12-23（T-mark-retry の決着と Phase 2 サーバーの並置）

- Phase 2 client §10：印の書き込みの失敗で止めた保存を、下書きの書き直しの成功で再開する（テスト 4 件）。
- Phase 2 サーバーの 46 ファイルとテスト 13 ファイルを `phase1.py` と並べて配置した。設計書 §1.2・§25 の手順の誤りと、未認証の `/openapi.json`、細工した Host で認証を抜けられる判定（Phase 2・3）を直した。
- 実プロセスでの起動と、実データの複製での移行を確かめた。原本と `phase1.py` は無変更。
- `pytest` 320 件通過・12 件除外、`verify-design-docs.sh` の server・client、`npm run typecheck`・`npm test` 通過。未コミット。次は T-p2s-cutover（承認待ち）か T-p2c。

### 2026-12-19（レビュー指摘 1 件）

- 本ファイルの T-win-acl：実機で通す Windows の Python の版を、系列ごとの範囲（3.11.10・3.12.4・3.13.0b1、英語以外の Windows では 3.13.0b2）に書き直した。「3.12.3 を通す」は設計と逆なのでスキップ。
- 文書だけの変更。`npm run typecheck`・`npm test`（24 ファイル 498 件）通過。未コミット。

### 2026-12-18（レビュー指摘 1 件）

- Phase 2 client §10 `applyDraft`：エコーの判定を `this.state.json` ではなく、エディタに渡した時点で控えた `contentKey`（`shownContent`）と比べるようにした。エディタが渡された `state.json` をその場で書き換えて返すと、回数が尽きた後はその編集をエコーとして捨てていた。
- 回帰テスト 1 件（修正前で Red を確認）。`verify-design-docs.sh client` で Phase 2 client 682 件・Phase 3 client 717 件、`npm run typecheck`・`npm test`（498 件）・`sync-design-code.mjs --check` 通過。未コミット。

### 2026-12-16（レビュー指摘 1 件）

- Phase 3 server §19・§22 の表・TL-03：`doctor --init-tls` で作り直したら、動いている `serve --tls` は起動時に読み込んだ前の組を使い続けるので、成功を確かめてから再起動し、その後で各端末で受け入れ直すと書いた（単一利用者はトークンも入れ直す）。
- `verify-design-docs.sh server`（p2s 318・p3s 490）・typecheck・`npm test`（498）・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-15（2 回目。レビュー指摘 3 件）

- Phase 2 client：印の書き込みを待つ間に入った編集が 3 回試すのはエコーか `onError` の中の編集が予約し直すときだけと書き直し、テスト 2 件を足した（1 件は世代の比較を外して Red を確認）。指摘の「上限まで自動で試す」は既存の契約を変えるので T-mark-retry に回した。基本設計 §15：英語以外の Windows では 3.13.0b2 以上を勧める（gh-118773）。Phase 2 server §14：`handle_transcribe` の本文をコードと表にそろえた。
- `verify-design-docs.sh all`（client p2 681・p3 716、server p2s 318・p3s 490）・typecheck・`npm test`（498）・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-15（レビュー指摘 3 件）

- Phase 2 server：`_hint_text` が文の終わり（「。」「！」「？」）を改行で残し、期限の表現が別の文の時期と曜日・日付と時刻をつながない。Phase 3 server・TL-03：TLS の作り直しは前と同じ `--host` で行い、証明書を各端末で受け入れ直すと書いた。Phase 2 / 3 server：`require_windows_mkdir_acl` の境目を正式版の 5 つ組にし、3.11.10rc1・3.12.4rc1 も断る（基本設計 §15・AU-02 も合わせた）。
- 回帰 6 件（期限 4・版 2）は修正前に Red を確認。`verify-design-docs.sh server`（p2s 318・p3s 490）・typecheck・`npm test`（498）・sync --check 通過。client は無変更のため未実行。コミットは利用者の指示待ち。

### 2026-12-14（レビュー指摘 1 件）

- Phase 2 / 3 server：`require_windows_mkdir_acl` が `sys.version_info` のリリースレベルまで比べ、Windows の 3.13.0a1〜a6（CVE-2024-4030 の修正は 3.13.0b1 から）も断る。基本設計 §15・AU-02 も合わせた。回帰 2 件（3.13.0a1・a6）は修正前に Red を確認。`verify-design-docs.sh server`（p2s 311・p3s 483）・typecheck・`npm test`（498）・sync --check 通過。client は無変更のため未実行。コミットは利用者の指示待ち。

### 2026-12-12（4 回目。レビュー指摘 5 件）

- Phase 2 基本設計：空の入れ替えは merge を通った行があるときだけ、Overlap に使う前の Chunk の枠が無いときは再試行せず Overlap なしで続ける（server の表・docstring も）。Phase 3 server：TLS の鍵を一時ファイルに書いて `os.replace` で置き換える。RP-02：rev-list と git grep の終了コードを確かめ、(1) の名前は行頭の 16 進も伏せる。回帰 1 件（TLS）は Red を確認、守り 1 件（Overlap）。`verify-design-docs.sh server`（p2s 297・p3s 466）・typecheck・`npm test`（498）・sync --check 通過。client は無変更のため未実行。コミットは利用者の指示待ち。

### 2026-12-12（3 回目。レビュー指摘 5 件）

- Phase 2 client：`saving` を知らせた `onChange` の中のエディタのエコー（同じ内容・版）では印の書き込みの失敗の回数を数え直さない。Phase 2 / 3 server：読み取りの枠が無く読み取りを始めなかった試行は `ReadSlotBusyError`（TIMEOUT・回数を使わない）。RP-06：長い型の注釈を `++` でまとめて読む。RP-02：パスも一時ファイルにだけ書き、見るときは伏せる。基本設計 §10.3：Overlap は `prefix_ms` で捨て・ずらす。回帰 2 件（client 1・server 1）は Red を確認、守り 1 件（overlap）。`verify-design-docs.sh client`（p2c 677・p3c 712）・`server`（p2s 296・p3s 464）・typecheck・`npm test`（498）・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-12（2 回目。レビュー指摘 5 件）

- Phase 2 client：読み込みの結果が分からない間に印を付けて書いた下書きがあれば、読み直しで印の無い値を読んでも `creatingNotes` を立てる（`settleRead`）。RP-06：perl の式を環境変数で渡して GNU find の `{}` の検査を避け、値の f 文字列の置換フィールドをたどる（入れ子 4 段まで・読み直さない）。Phase 2 / 3 server の確かめ直しの枠が無いときの回数は、2026-12-01 の方針（回数を使う）と逆なのでスキップし、利用者の判断に回した。回帰 1 件（client）は Red を確認。`verify-design-docs.sh client`（p2c 676・p3c 711）・typecheck・`npm test`（498）・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-12（レビュー指摘 6 件）

- Phase 2 client：印の書き込みが続けて 3 回失敗したら `doSave` の入口で止め（`onError` の外の編集・`resume()` で数え直す）、読み込み中に始めた書き込みが読み込みの後に移した印付きの下書きからも `creatingNotes` を戻す。Phase 2 基本設計：`_read_off_loop`・`_recover_unreadable_chunk` を server §20 に。Phase 3 server：`doctor --init-tls`・`user add` もデータディレクトリを先に 0700 で作って締め、鍵を作成の時点から 0600 にする。RP-06：f 文字列の置換フィールドをたどって括弧を数える。回帰 7 件（client 2・server 5）は Red を確認。`verify-design-docs.sh all`（p2c 675・p3c 710・p2s 294・p3s 462）・typecheck・`npm test`（498）・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-10（レビュー指摘 5 件）

- Phase 2 client：読み込み中に編集が入った `load()` は、下書きのキーが空と読めても退避先のどの項目の印からも `creatingNotes` を戻す（サーバーを読む間の編集も）。Phase 3 server：検証状態を 18 ファイル・最上位のテスト関数 344 個（pytest 457 件）・2026-12-10 に直した。RP-06：`.py`・`.pyi` で名前を囲む括弧の中の隣り合う文字列を行をまたいで足す。PROGRESS：12-09 と AU-02 をコミット済みに直し、古い記録の状態は履歴だと明記した。回帰 2 件（client）は Red を確認。`verify-design-docs.sh all`（p2c 671・p3c 706・p2s 294・p3s 457）・typecheck・`npm test`（498）・sync --check 通過。コミット済み（0f30193・377511e・b5f2c87・c060d3c）。

### 2026-12-09（レビュー指摘 9 件）

- Phase 2 client：revision 0 の下書きのまま差分 UI になる `load()` で `creatingNotes` を下ろさない。Phase 3 server：再試行で queued に戻したら言語比率を保存し直す（`routes_jobs.py` を全文再掲に移した）・Live STT の読み取りの枠を確定のジョブと分ける・言語比率で merge が除いた行を数えない。RP-06：perl は識別子の連なりを 1 回だけ読み、Python の隣り合う文字列の長さを足す（grep は変えない）。PROGRESS の検証履歴と 12-08（2 回目）のコミット状態を直した。回帰 5 件（client 2・server 3）は Red を確認。RP-06 は 88 例のコーパスで変更前の perl と比べ、差は隣り合う文字列の 10 例だけ。`verify-design-docs.sh all`（p2c 668・p3c 703・p2s 294・p3s 457）・typecheck・`npm test`（498）・sync --check 通過。コミット済み（e13705f・bdb9009・48bb27c・1082c64）。

### 2026-12-08（2 回目。レビュー指摘 6 件）

- Phase 2 client：読み込み中の書き込みが退避先へ移した印付きの下書きから `creatingNotes` を戻す（`showHeld`）。Phase 3 server：圧縮の読み取りの枠を確定のジョブと分ける・failed にした Chunk の言語比率を保存する・保存済みの話者ラベルを分離の新しい話者に使わない・フォールバックの主言語を読み取りの後に読み直す。PROGRESS の 12-08（1 回目）をコミット済みに直した。回帰 6 件（client 2・server 4）は Red を確認。`verify-design-docs.sh all`（p2c 666・p3c 701・p2s 294・p3s 454）・typecheck・`npm test`（498）・sync --check 通過。コミット済み（166b889・30d71e8・0fda94a）。

### 2026-12-08（レビュー指摘 3 件）

- Phase 2 client：`load()` の読み込みの失敗を `onError` に渡す前に `readUnsettled` を立て、その中の編集の下書きにも `creatingNotes` の印を付ける。Phase 3 server：再実行中の言語比率を staged の行で数え、やり直しを待つ Chunk の前の行を数えない。PROGRESS の 12-07（2 回目）をコミット済みに直した。回帰 3 件（client 2・server 1）は Red を確認。`verify-design-docs.sh all`（p2c 664・p3c 699・p2s 294・p3s 450）・typecheck・`npm test`（498）・sync --check 通過。コミット済み（5477155・4130962・8adf9f4）。

### 2026-12-07（2 回目。T-lease-merge の残り）

- 判断待ち 4 件を利用者に確認し、3 件を決めた（GPU の重ねは実測待ち）。Phase 2 / 3 server：Runner の配信を書き込みトランザクションの中で確定し、コミット後に読み直さない（開始の後の読み直しの失敗でハンドラが止まる問題も解消）。Phase 2 server・基本設計：日付・曜日の後ろの「午前／午後」を期限の表現に含める。rebuild の止まった会議は既知の制限のまま。回帰 2 件（Runner は p2s・p3s とも Red、時間帯は p2s で Red を確認）。`verify-design-docs.sh server`（p2s 294・p3s 449）・typecheck・`npm test`（498）・sync --check 通過。同日 1 回目の分は利用者がコミット済み（2f7c483 ほか）。この回の分もコミット済み（b70b811・e6d6a77・d4a9ef5・f0c4a9f）。

### 2026-12-07（レビュー指摘 5 件）

- Phase 2 client：印の書き込みが同期的に投げたときも、onError の中の編集の `dirty` を `saving` で上書きしない。下書きのキーを読めなかった `load()` は退避先の中身を問わず `creatingNotes` を立てる。Phase 3 server：`read_chunk_pcm` の行の読み直しを専用の接続で行う。PROGRESS の Live STT の記述と AU-02 のコミット状態を直した。回帰 4 件（client 3・server 1）は Red を確認。`verify-design-docs.sh`（p2c 662・p3c 697・p2s 291・p3s 446）・typecheck・`npm test`（498）・sync --check 通過。コミット済み（2f7c483・4373344・fadd1d7）。

### 2026-12-06（2 回目。AU-02 のデータディレクトリの作成時の権限）

- Phase 1 の `start_server_state` をデータディレクトリを `mkdir(mode=0o700)` で作る形にした（既存は `chmod` で締め直す）。Phase 2 / 3 server の `acquire_data_dir_lock`・`build_context` も同じ形にした。テストは Phase 1 で 2 件、Phase 2 で 3 件。どれも Red を確認した（守りのテストはコードを一時的に緩めて確認）。`os.mkdir` の記録は作れた呼び出しだけに限った。`server_tests` 12 件、`verify-design-docs.sh server`（p2s 291・p3s 445）、typecheck、`npm test`（498）、sync --check が通過。コミット済み（2553138・a822e5a・2221d62・4057862・0dbb8ec・2aa9a84）。

### 2026-12-06（レビュー指摘 5 件）

- Phase 2 client：印の書き込みの失敗中に入った編集を `offline` で止めずに予約し直す。退避先の読み込みを 1 回読み直し、読めなければ印があるものとして `creatingNotes` を戻す。Phase 2 / 3 server：`render_lines` は `merge_reason` の付く行だけを gap の判定に数える。RP-06：`Optional["str"]` と開き括弧の後のコメントを拾う。回帰 4 件（client 3・server 1）は Red を確認。`verify-design-docs.sh all`（p2c 659・p3c 694・p2s 288・p3s 442）・typecheck・`npm test`（498）通過。コミットは利用者の指示待ち。

### 2026-12-03（レビュー指摘 6 件）

- 読み込み直しで `tabId` が変わっても、下書きを開いたときは退避先のどの項目の印からも creatingNotes を戻す（Phase 2 client）。`max_concurrent_stt` を 1〜4（`MAX_CONCURRENT_STT_LIMIT`）に抑え、読み取りの枠 8 を使い切らない（Phase 2 / 3 server）。RP-06 の走査を表の外のスクリプトへ移し、3 引数の open・エラーは判定保留にした。検証履歴に 12-02 の結果を足した。回帰 2 件（client 1・server 1）は Red を確認。`verify-design-docs.sh all`（p2c 653・p3c 688・p2s 283・p3s 435）・typecheck・`npm test`・sync --check 通過。コミットは利用者の指示待ち。

### 2026-12-02（5 回目。レビュー指摘 5 件）

- `load()` が自分のタブの退避先の項目からも creatingNotes を戻す（Phase 2 client）、`_read_off_loop` は失敗で終わった読み取りの例外だけを投げ直す（Phase 2 / 3 server）、RP-02・RP-06 の走査の式を広げた。回帰 2 件は Red を確認。`verify-design-docs.sh`（p2c 652・p3c 687・p2s 278・p3s 430）・typecheck・`npm test` 通過。コミットは利用者の指示待ち。

### 2026-12-02（4 回目。音声の読み取りをイベントループの外へ）

- VAD・STT・圧縮の読み取りを `_read_off_loop`（デーモンのスレッド・専用の枠・30 秒で打ち切って TIMEOUT）で行うようにした（Phase 2 / 3 server・基本設計）。回帰 3 関数（4 ケース）は Red を確認。守りのテスト 1 件は修正前でも通る。`verify-design-docs.sh server`（p2s 277・p3s 429）・typecheck・`npm test` 通過。2・3 回目と合わせてコミットは利用者の指示待ち。

### 2026-12-02（3 回目。T-lease-merge の残り 2 件）

- STT の読み取り失敗を `_recover_unreadable_chunk` で VAD と共通にし、前の Chunk が読めないときは Overlap なしで続けるようにした（Phase 2 / 3 server・基本設計）。回帰 4 関数（5 ケース）は Red を確認。`verify-design-docs.sh server`（p2s 274・p3s 424）・typecheck・`npm test` 通過。2 回目と合わせてコミットは利用者の指示待ち。

### 2026-12-02（2 回目。レビュー指摘 4 件）

- 月の時期と曜日の 1 表現化・STT 再実行の記述の同期・RP-06 の誤検知の扱い・VAD の確かめ直しのデーモンスレッド化（詳細は「今回の変更と残課題」）。`verify-design-docs.sh server` 通過。コミットは利用者の指示待ち。

### 2026-12-02（レビュー指摘 2 件）

- 再実行の受付で merge を通っていない行を捨て、Phase 2 の無音の Chunk の行の公開と Phase 3 の Live の行の再利用を直した（詳細は「今回の変更と残課題」）。回帰 2 件は Red を確認。`verify-design-docs.sh server`・typecheck・`npm test` 通過。コミットは利用者の指示待ち。

### 2026-12-01（5 回目。T-rerun）

- T-rerun を利用者判断（staged で入れ替え・失敗した Chunk は前の行を残す）どおりに設計へ反映（基本設計・Phase 2 server / client・Phase 3 server）。回帰 5 件は Red を確認。`verify-design-docs.sh all`・typecheck・`npm test`・`sync-design-code.mjs --check` 通過。4 回目と合わせてコミットは利用者の指示待ち。

### 2026-12-01（4 回目。レビュー指摘 3 件）

- 2 件を対応（VAD の確かめ直しの枠が無いときの回数の扱いの明記・最終更新の履歴）、1 文字の URL の scheme はドライブ文字と衝突するためスキップ（詳細は「今回の変更と残課題」）。`verify-design-docs.sh server` 通過。コミットは利用者の指示待ち。

### 2026-12-01（2 回目。レビュー指摘 17 件）

- 3 件を対応、1 件（STT の再実行）は判断待ちで T-rerun に積み、13 件をスキップ（詳細は「今回の変更と残課題」）。`verify-design-docs.sh all`・typecheck・`npm test` 通過。コミットは利用者の指示待ち。

### 2026-12-01（レビュー指摘 9 件）

- 9 件を検証してすべて対応（詳細は「今回の変更と残課題」）。`verify-design-docs.sh all`・typecheck・`npm test` 通過。コミットは利用者の指示待ち。

### 2026-11-30（2 回目。レビュー指摘 7 件）

- 6 件を検証して対応、Phase 3 の lease の判定は既にロックの中で評価しているのでスキップ（詳細は「今回の変更と残課題」）。`verify-design-docs.sh all`・typecheck・`npm test` 通過。コミットは利用者の指示待ち。

### 2026-11-29（5 回目。レビュー指摘 4 件）

- 4 件を検証して対応（詳細は「今回の変更と残課題」）。コミットは利用者の指示待ち。

### 2026-11-29（2 回目。レビュー指摘 7 件）

- 7 件を検証して対応（詳細は「今回の変更と残課題」）。コミットは利用者の指示待ち。

### 2026-11-29（レビュー指摘 9 件）

- 9 件を検証して対応（詳細は「今回の変更と残課題」）。コミットは利用者の指示待ち。

### 2026-11-28（レビュー指摘 9 件）

- 9 件を検証して対応（詳細は「今回の変更と残課題」）。コミットは利用者の指示待ち。

### 2026-11-26（レビュー指摘 7 件）

- 7 件を検証して対応（詳細は「今回の変更と残課題」）。T-bind は同日、利用者判断により拒否で対応済み。

### 2026-11-25（レビュー指摘 5 件）

- 5 件を検証して対応（詳細は「今回の変更と残課題」）。次は SE-01（Phase 2 の `serve --bind` の拒否）の設計修正を判断する。

### 2026-11-17（セキュリティ確認項目書の作成）

- `docs/security-checklist.md` を新規作成（16 観点・143 項目）。`minutes_local/phase1.py`・`src/` の該当箇所と、設計書の認証・CORS・CSP・モデル取得・LAN・認可の節を読んで事前評価を付けた。
- 判断・確認が要る事項 13 件を同書の冒頭にまとめた（方針は未決）。製品コード・設計書は無変更なのでテストは実行していない。未コミット。

### 2026-11-15（Phase 2 client / server / 基本設計・Phase 3 server のレビュー指摘 5 件）

- 有効 5 件：`draftUnread` を `onError` の前に立てる、日付と時刻を 1 つの表現に、基本設計 §9.3 に merge 実行中の初回の staged を明記、分離の PCM 読み込みをスレッドへ、撤回した STT を `stt_in_flight` で数えて分離を lease しない。
- 確認：`verify-design-docs.sh all` 通過（169・262・607・642 件）、`npm run typecheck`・`npm test`（498 件）・`sync-design-code.mjs --check` 通過。未コミット。

### 2026-11-13（Phase 2 server 設計書のレビュー指摘 4 件）

- 有効 4 件：Sweeper の配信内容をトランザクション内で確定、`on_transcribe_failed` は completed の Chunk を変えない、`handle_vad` の lease 検査、`_expire_exhausted` の読み直し。Phase 3 server にも同じ変更を当てた。
- 回帰 3 件（Red を確認）。`verify-design-docs.sh` 全体通過。未コミット。

### 2026-11-13（Phase 2 server 設計書のレビュー指摘 3 件）

- 有効 3 件：`handle_summary` の lease 検査、Sweeper のコミット後の配信、vad / merge 失敗時の状態表。Phase 3 server にも同じ変更を当てた。
- 回帰 2 件（Red を確認）と保存確認 2 件。`verify-design-docs.sh server` 通過。コミット済み（e891bad）。

### 2026-11-13（設計書の厳しめレビュー 3 回目）

- Phase 3 server の固有部分（話者分離・バックアップ・rebuild・圧縮・CLI）を、カバレッジの低いファイルからレビュー。lease 切れの回数上限と常駐ループの保護は Phase 2 にも及ぶ（基本設計 §9 も更新）。詳細は「今回の変更と残課題」。
- 検証：`verify-design-docs.sh all` 通過（Phase 2 server 131・Phase 3 server 193・client 559 / 594）。実 FLAC コーデックを実行して確認。検証スクリプトに `soundfile`・`numpy` を追加。
- 未コミット。要判断 3 件（既存会議の引き継ぎ・バックアップの頻度・終了時の lease）。クライアント設計書は未レビュー。

### 2026-11-13（レビュー指摘 2 件：ノートの保存中の編集・jobs の後着）

- `NotesStore.save()`：送信中の保存を待って返る経路で、待った後も `dirty` なら `schedule()` で予約し直す。PUT 成功後の控えの書き込み中に入った編集は doSave の `stillSame` 判定をすり抜け、予約されずに `dirty` のまま残っていた（Phase 2 client §10。Phase 3 client は載せ直していない）。回帰 1 件（修正前に Red）。
- `jobs_loaded` に会議 ID を持たせて表示中の会議と違えば捨てる指摘は、既に `meetingId` とガード・テストがあるためスキップ。
- 検証：`scripts/verify-design-docs.sh client` 通過（Phase 2 client 559・Phase 3 client 594）。製品コードは無変更のため `npm test` は未実行。未コミット。

### 2026-11-13（レビュー指摘 3 件：補完の再生・エラー応答の本文・閉じていないブロック）

- `MeetingEventsClient.backfill()` の保留分の再生を `replay()` にまとめ、コールバックの例外を 1 件ごとに記録して続ける（次の補完・取り直しを飛ばさない）。`Phase2Client` / `Phase3Client` の `request()` は、エラー応答の本文の読み取り失敗を TIMEOUT / NETWORK にせず status で返す。Phase 2 client を直し、Phase 3 client の載せ直しにも同じ変更を当てた。
- `scripts/extract-design-code.py`：閉じていないコードブロックがあれば終了コード 1 で失敗させる（前フェーズのファイルのまま検証が通るのを防ぐ）。フェンスの 3 文字までのインデントも受け付け、本文から開きのインデント分を取り除く（CommonMark。インデントした差し替えブロックを黙って取りこぼさない）。全設計書の展開結果は変更前と同一。
- 検証：追加した回帰テスト 2 件が修正前のコードで Red になることを確認。`scripts/verify-design-docs.sh` 通過（Phase 2 server 128・Phase 3 server 164・Phase 2 client 558・Phase 3 client 593）。製品コードは無変更のため `npm test` は未実行。未コミット。

### 2026-11-13（設計書の厳しめレビュー 2 回目）

- 展開したコードのカバレッジを起点に、テストが通っていない経路をレビュー。SSE が最初の keepalive で落ちる、Apple Silicon で STT が cuda を選ぶ、モデルの選定が起動時のまま、プールが作り直されない、モデル取得が全滅、録音中の rerun が保存を止める、クライアントが応答を無検証で通す、を修正。詳細は「今回の変更と残課題」。
- 検証：`scripts/verify-design-docs.sh all` 通過（Phase 2 server 128・Phase 3 server 164・Phase 2 client 557・Phase 3 client 592）。製品コードは無変更のため `npm test` は未実行。未コミット。
- 次：Phase 3 固有部分のレビュー（未着手）と、Phase 2 server §26 の R1〜R6・未決事項 D1 / D2 の判断。

### 2026-11-12（Phase 2 / 3 設計書のレビューと修正）

- 設計書のコードブロックを展開して tsc・Vitest・pytest を回し、Phase 3 server の全面的な巻き戻り（古い Phase 2 が元）とマイグレーション番号の衝突、Phase 2 server の Phase 1 互換ルートの緩み（会議 ID 検査・CORS など）、Phase 2 client の Finalizer の乖離、Phase 3 client の欠落を修正した。詳細は「今回の変更と残課題」。
- 検証：`scripts/verify-design-docs.sh all` が通過（Phase 2 server 87・Phase 3 server 115・Phase 2 client 527・Phase 3 client 560）。Phase 1 は `sync-design-code.mjs --check` で一致。製品コードは無変更のため `npm test` は未実行。
- 次：Phase 2 client §15.2 の未決事項（描画方式・エディタ）を利用者に確認する。Phase 1 の残り（T4-H の聴取、T12-b、任意の C2、保留中の 1-g）は変わらず。

### 2026-11-12（設計書の `docs/` 移行）

- リポジトリ直下の `design-local-phase*.md`（6 ファイル）を新設した `docs/` 配下へ移動した。
- `README.md`・`CLAUDE.md`・`PROGRESS.md`・`.claude/skills/`・各設計書の参照パスを更新し、`docs/` へ移行した旨を記載した。
- `scripts/sync-design-code.mjs` と `check_design_sync.py` の参照先を `docs/design-local-phase1.md` に更新し、同期確認を通した。コミット未実施。

### 2026-11-08（49 回目・レビュー指摘 10 件）

- 9 件を修正、1 件スキップ（既存テストで同じ経路を検証済み）。新規テストは修正前の Red を確認（文言・テスト組み直しの 2 件を除く）。
- Phase 1 同期（DIFF 0）、Phase 2 client・Phase 3 server に波及。コミット未実施。

### 2026-11-08（48 回目・レビュー指摘 15 件）

- 15 件すべて有効と判定し修正（コード 9・テスト 1・文書 5）。修正前の Red を確認したテストを中心に追加。flush 後の最終保存だけ失敗する経路も追加で修正。
- Phase 1 同期（DIFF 0）、Phase 2 client・Phase 3 client に波及。重複は前回のヘルパーへ寄せ直した。コミット未実施。

### 2026-11-08（47 回目・SonarCloud 重複率）

- PR #12 の品質ゲート（新規コードの重複 3.3%）をテストのヘルパー抽出で解消。f836da1 までコミット済み。

### 2026-11-08（46 回目・レビュー指摘 10 件）

- 10 件すべて有効と判定し修正（コード 6・テスト 1・文書 3）。テスト 11 件追加（Red 確認 9 件＋既存 2 件強化）。
- Phase 1 同期（DIFF 0）、Phase 2 client・Phase 3 client/server に波及。コミット未実施。

### 2026-11-08（45 回目・CodeRabbit 指摘対応）

- 指摘 19 件を照合し、18 件を修正（コード 9・テスト 3・文書 6）、docstring 網羅率はスキップ。回帰テストは修正前の Red を確認。
- Phase 1 埋め込みコード同期（チェッカー DIFF 0）、Phase 1 本文、Phase 2 client の Controller、Phase 2/3 server の確定 API を更新。README に停止理由の3か所確認と、サーバー側 WAV の読取専用再生手順を追加。
- コミット未実施。API・Vite は停止のまま。

### 2026-11-08（43 回目・マイク切断試験の保存結果を照合）

- 最新会議 `bbd1a297…` は13.25725秒・1 Chunk、サーバー登録・確定済み。WAVの形式・サンプル数・サイズ・ハッシュとSQLite／`meeting.json`の確定値を読み取り照合し一致。
- サーバーの記録だけでは停止理由を判定できないため、物理切断による自動停止と通知表示の報告を待ち、T12-bはまだ合格にしない。
- 証跡を `private/next-action-2026-11-08/mic-disconnect-result.json` に保存。製品コード変更なし、コミット未実施。T10合格・H聴取待ち・60分録音保留を維持。

### 2026-11-08（42 回目・T10 実機確認合格）

- 利用者が「再試行」ボタンを押さずに確定したと報告。会議 `f4ea99b6…` の前回のサーバー・WAV照合と合わせ、T10の実機確認を合格に更新。
- 次は T12-b の物理切断と T4-H の既存音声の聴取。60分録音は保留を維持。
- 進捗・README・Phase 1設計書を更新。製品コード変更なし、コミット未実施。

### 2026-11-08（41 回目・利用者の録音結果を確認）

- 最新の「無題の会議」`f4ea99b6…` を確認。36.8080625秒、seq 0・1、サーバーで全件登録済み・`finalized`。
- WAVのヘッダ・サンプル数・SHA-256・ファイルサイズ・offset連続性、SQLiteと `meeting.json` の確定値を照合して一致。音声はゼロ振幅ではない。証跡を `private/next-action-2026-11-08/manual-recording-result.json` に保存。
- 手動再試行の有無とIDB状態はサーバーから断定できないため、T10自動確定の実機合格は操作報告待ち。T12物理切断・H聴取・60分録音の保留は維持。
- 製品コード変更なし。API・Viteは起動継続、文書差分は未コミット。

### 2026-11-08（40 回目・実機確認の開始と既存 WAV 再生）

- 通常の API と Vite を起動、Chrome にアプリを開き、トークンをクリップボードへコピー。利用者へ実マイクでの35秒録音・停止を依頼し、結果待ち。
- 既存会議 `68c2f545…` の11 WAVの連番・ヘッダ・サンプル数・SHA-256を読み取り検証。Chromeのネイティブプレーヤーで全件を最後までエラーなく再生（消音・16倍速）。外部HTTP(S)通信・pageerrorなし。
- 結果と聴取用ページを `private/next-action-2026-11-08/` に保存。T4-H は聴取待ち、T10実マイク・T12物理切断も結果待ち。60分録音は保留。
- 製品コード変更なし。前回の文書差分を保持。実機確認用サーバーは起動中、コミット未実施。

### 2026-11-08（39 回目・Next アクションの結合確認）

- 実サーバー＋専用 Chrome＋合成マイクで T10/T12 を確認。A の末尾 PUT 待ち中に B を録音し、停止ボタン・両会議の自動確定、401 復帰、復旧文言、合成切断停止、中止と WAV 保持が通過。
- 4 会議の IDB・SQLite・実 WAV を照合し、サンプル数・ハッシュ・確定状態が一致。pageerror・外部ホスト宛てアプリ通信なし。証跡は `private/next-action-2026-11-08/`。
- 初回検証の照合失敗は Playwright の非同期条件待ちが原因。明示的な状態ポーリングへ修正して再実行し通過。製品コードの変更なし。
- TypeScript 352 件・Python 7 件、typecheck・build 通過。実マイク／既存音声の確認手順を README に用意。60 分録音は保留、既存データは未変更。検証用 API と Vite は停止済み。今回の文書差分は未コミット。

### 2026-11-08（38 回目・T12 実装）

- T12-a/c/b/d を TDD で実装。認証失敗の伝達、復旧前の状態別通知、mic ended による一度だけの停止、確認付き確定中止（データ保持・再開除外）を追加。
- 確定待ち一覧に失敗理由・保存先別件数を表示。同じ失敗通知を抑止し、マイク停止時の UI 解放と WAV 書き出しを接続。
- TypeScript 23 ファイル／331 件・Python 7 件、typecheck・build・設計コード同期・diff check 通過。専用 Chrome で認証復帰・中止／再読み込み・合成マイク切断と末尾 1 Chunk 保存を確認、pageerror と外部ホストへのアプリ通信なし。
- 1-g は引き続き保留。T4-H と実マイク／実サーバーでの短時間再確認は残す。既存録音データには触れていない。コミット未実施。

### 2026-11-08（37 回目・T10 修正／T12 方針整理）

- T10：停止後の末尾保存完了と Barrier 実行中の完了で Red を確認し、成功通知と再判定の配線で Green。録音中・別タブロック・メモリ待機の保護、復帰時の複数 Chunk も検証。照合不一致の再送ループも Red → Green で防止。UI の文言テストも Red → Green。
- T12：4 件を共通の失敗通知・保存状況・復帰操作の方針にまとめ、各項目の受入条件と実装順を記録。実装は次回。
- 1-g は利用者指示で保留。60 分実録音・T10 の実機検証は未実施。T4-H の保留も維持。
- 検証：TypeScript 313 件・Python 7 件、typecheck・build・設計コード同期・差分チェック。コミットはしていない。

### 2026-11-06（36 回目・依存脆弱性の対応）

- Dependabot 9 件に加え、npm audit のみで出る tinypool（Critical 2）・source-map-js（High）を精査。実害のある経路はなかったが全件更新で解消。
- vite 7.3.7・vitest 5.1.0・source-map-js 1.2.2・certifi 2026.10.23 へ更新。vitest は 3.2.x では tinypool が残り、4.1.x は npm 10.9.8 の依存解決がクラッシュするため 5 系を採用。`vi.fn` の型が厳密になったので `test/page-lifecycle.test.ts` の宣言を `Mock<...>` に変更。
- certifi は 2026.10.18 に固定しない（emSign ルートを全削除した版。アドバイザリは 10.19 以降を推奨）。Windows で使う場合、launch-editor 系の修正が vite 7.3.7 に含まれることが前提。
- PR #11 のマージで Dependabot の 9 件はすべて `fixed`（open 0 を確認）。src・設計書は無変更。
- レビュー指摘 2 件を検証し修正：T4-H は再生対象が書き出した WAV で合格条件の既存 Chunk と異なるため保留に訂正（35 回目のログは当時の記録として残す）／古い `npm audit` の保留メモを削除。

### 2026-10-07（35 回目・T4 項目 F〜H 合格）

- 着手時の作業ツリーは clean。両サーバーを起動しトークンを渡したが、利用者が Chrome の別プロファイルで開いており IDB が空 → 元のプロファイルで再開。
- 前回の `73f09961…` を確定。F-1 画面ロック・F-2 マイク切断・G WAV 書き出し・H 再生／外部通信なしがすべて合格。結果を §28 と本ファイルに記録。src は無変更。
- 観察 4 件を T12 に起票。T10 は今日だけで 3 回再現。T11 のダイアログは macOS のログアウト確認と判明（遅れは再現せず）。
- 反省：Console 用コードのコピーでクリップボードのトークンが上書きされ、誤ったトークンを保存させた。トークンの保存は、ほかのコピーを挟まないよう手順の直前に案内する。両サーバー停止済み。

### 2026-10-03（34 回目・T4 項目 B〜E 合格、F 途中）

- T9-b は利用者がコミット済み（4dc9d5f・9dfc146・1bbbe81）。B の記録も 2eac422・6de6df7 でコミット済み。
- T4-C 合格（会議 `d250e47c…`、強制終了後の復旧で自動 `finalized`）。手順説明で「終了時刻を控える」を事前に伝えず、時刻はサーバー記録から推定した。
- T4-B を実施し合格（会議 `fb47e917…`、26 Chunk、停止中12件を連番順に再送）。401 からの復帰も実機で確認。§28.2・§28.4 と本ファイルに記録。
- 停止のたびに手動「再試行」が要る点を T10 として起票。C では末尾 Chunk が送信中でなかったため再試行は不要だった（T10 の仮説と整合）。D・E も合格。F はタブ切替・最小化のみ合格、画面ロックは未実施（T11 の観測あり）。両サーバー停止済み。
- 案内の反省：キー操作は記号（⌃⌘）でなく「Control + Command + Q」と書く。時刻の記録など「後で必要になる操作」は試験前に伝える。

### 2026-10-03（33 回目・T9-b）

- 着手時の作業ツリーは clean（32 回目の変更はコミット済み 1e57bd6・2cd0d4b・8df9be4）。
- T9-b（ヘルスチェック失敗理由の `console.warn`）を TDD で実装し、Phase 1 §18 を同期。typecheck・306 件通過。未コミット。
- 次は T4 項目 B（サーバー停止5分）。Console の `[BackendHealthMonitor] health check failed:` で停止中の理由を確認できる。

### 2026-10-01（32 回目・T9 a/c）

- 31 回目の変更は利用者がコミット済み（ed90d84・ecd198a・53199a4）。
- T9-a（トークン形式の検証）と T9-c（確定待ち文言）を TDD で実装し、Phase 1 設計書を同期。typecheck・304 件通過。未コミット。
- 項目 B と T9-b は利用者の指示で次回以降。サーバー2つは30分の制限で停止済み（再開時に起動し直し、トークンを再保存する）。

### 2026-10-01（31 回目・T4 項目 A で fetch 不具合を発見）

- 両サーバーを起動しトークンを渡したが、トークン保存後も「サーバー未接続」。curl・CORS は正常で、ブラウザから要求が出ていなかった。
- 原因は `this.fetchImpl(...)` による Illegal invocation（health・会議登録・PUT の3経路）。TDD で修正し、Phase 1/2/3 client 設計書も同期。typecheck・301 件通過。未コミット。
- 保存済みトークンが非 ASCII だったことも判明し再保存で解消。項目 A 合格（2 会議・12 Chunk が finalized）。改善 3 件を T9 に記録。次は項目 B。

### 2026-10-01（30 回目・T4 再確認の準備）

- 利用者は実ブラウザ確認済みと報告したが、サーバーの SQLite は会議0件・Chunk0件で `recordings/` もなく、1-d の通過を裏付けられなかった。
- 利用者の依頼で確認項目 A〜H を「次セッションの再開点」にまとめた。両サーバーを起動しトークンを渡したが、利用者の時間の都合で中断し、サーバーは停止。
- PROGRESS の「29 回目は未コミット」という古い記述を訂正（PR #8 でマージ済み）。src・設計書は無変更。

### 2026-09-28（29 回目・レビュー対応）

- 指摘 3 件を検証し全件有効。一時ファイル共有による同時 finalize の `FileNotFoundError` を一意な `.part` で修正（回帰テストは修正前に Red を確認）。
- README：強制終了試験をChromeタスクマネージャーでのプロセス終了に、停止後の「録音は継続中」を既知の表示不整合から不具合報告対象に変更。
- 28 回目の残課題（`meeting.json.part` の共有）は解消。

### 2026-09-28（28 回目・レビュー対応）

- 指摘 3 件を検証。有効 2 件：同時 finalize で DB と `meeting.json` の確定値が食い違う／確定後の会議に新しい Chunk が登録される → 修正（Python 回帰テスト 2 件、修正前に Red を確認）。
- スキップ 1 件：`MeetingRegistrar` の成功キャッシュ（毎 PUT の POST は冪等でループバック内のため観測できる不具合がなく、キャッシュすると 404 時の無効化経路が新たに必要になる）。
- 残課題：同じ会議への同時 finalize は `meeting.json.part` を共有するため、まれに後発側の `os.replace` が失敗しうる（再送で回復）。

### 2026-09-28（27 回目・Step 1-d 実装）

- FastAPI / SQLite の最小サーバーと5 APIを実装。Pythonテスト4件、ループバックの health 応答を確認。録音データとトークンは `private/phase1-data/` に保持。
- PUT 前の会議登録を通常送信・復旧・直接送信に共通化し、並行登録とIDB障害時のフォールバックを追加。停止後バナーの文言も修正。
- TypeScript 22ファイル / 298件、型チェック、ビルドが通過。README・Phase 1/2 設計を更新。次は利用者のブラウザで既存11Chunkの実サーバー送信を確認する。
- 残る1-d〜1-gの実機確認手順を本ファイルへ集約。利用者依頼により終了時に5173と43117の両待受を停止し、`lsof` で待受なしを確認。

### 2026-09-27（26 回目・引き継ぎ）

- 利用者の追加画像で完全Chunk10件＋端数1件、全件valid・欠番なしを確認。利用者から全11件の音声確認済みとの報告を受領。
- 1-cは次Stepへ進める状態として記録。Chrome単体再生・外部通信の実機確認は未確認のまま残す。
- 利用者のusage残量により実装は次セッションへ。最小サーバー・会議登録配線・検証順序を本ファイルに集約。未コミットは文書3件のみ。

### 2026-09-27（25 回目・実機画像の確認）

- 画像から11件のChunk保持、会議の停止・確定待ちを確認。完全Chunk数・ハッシュ・音声再生は画像から判断できないため未確認。
- Consoleのエラーは検証手順のタイトル固定が原因。READMEを最新会議の選択に修正し、録り直し不要と案内。
- 停止後の「録音は継続中」は表示不整合として記録。Step 1-c は合格扱いにせず追加結果を待つ。

### 2026-09-27（24 回目・T4 着手）

- 承認済み計画に従い、Step 1-c の開発サーバーを起動し、利用者に5分録音の操作を案内。
- README に会議を限定したChunk検証・個別WAV保存／ブラウザ再生手順を追加。実機確認は未実施扱いを維持。
- 前回の未コミット変更の記述とテスト件数を訂正。次は利用者の実機結果を確認してから1-dへ進む。

### 2026-09-27（23 回目）

- レビュー指摘 1 件（有効）：`startRecording` の二重開始ガードが `session` だけを見ており、await 中の同時開始（別会議 ID）を通していた → 開始中フラグを `finally` で下ろす形で追加（回帰テスト 2 件、並行開始は修正前に Red を確認）。

### 2026-09-27（22 回目）

- T3-c：設計書 §31.4 を追加し、表示文言の純関数 `recording-view.ts`（28 件）と DOM 層 `main.ts`・`index.html` を実装。`app.ts` に確定待ちの一覧と手動再試行を追加（3 件）。
- `recovered` が `createApp` の中で届くため、そのときまだない `app` を参照して起動が失敗する不具合を、実装中に見つけて回避した。
- Playwright で画面・コンソール・通信先を確認。次は T4（実マイク・実サーバーでの手動確認）。

### 2026-09-27（21 回目）

- T3-a：Vite を追加し、127.0.0.1 の開発サーバーと、Worklet を別エントリで出力するビルドを用意。§4.4 に「`frame-ancestors` は meta では無効」を追記。
- T3-b：設計書 §31 を追加し、`src/app/app.ts` を TDD で実装（15 件）。`attachPageLifecycle` の引数を `Pick<RecordingController, "flush">` に絞った（§20）。
- レビュー指摘 2 件を検証。有効 1 件：`directSaver` が録音開始時の LocalSaver を固定していた → 送るたびに現在の saver を引く口に変更（回帰テスト 2 件）。スキップ 1 件：`enforceQuota` の「削除後も 95% 以上」は次の Chunk の確認で `export_required` になり、停止後は守る IDB 書き込みがないため（§21 の API も変えない）。
- 次は T3-c（最小 DOM UI）。

### 2026-09-26（20 回目）

- T2-a（§20 `page-lifecycle.ts`）と T2-b（§21 `quota-monitor.ts`）を TDD で実装。テスト 17 件追加、設計書の MISSING が 0 件に。
- `design-local-phase1.md` §24.1 にテスト環境（DOM ライブラリなしで globals を差し替える）を追記。
- 次は T3（配線と最小 UI。Vite など依存の追加は要確認）。

### 2026-09-26（19 回目）

- T1-a / T1-b / T1-d の回帰テストを 4 件追加（src 無変更）。各テストは修正箇所を一時的に外して Red を確認済み。
- `test/recording-controller.test.ts` の `setup()` に `nodePort`（AudioWorkletNode 側のポート）を追加。
- 次は T2（§20 / §21）。

### 2026-09-26（18 回目）

- トラックの `ended` リスナーを `AbortController` の signal 付きで登録し、`stop()` で解除するように修正（回帰テスト 1 件追加）。
- `design-local-phase1.md` および `design-local-phase2-client.md` を実装と同期。

### 2026-09-26（17 回目）

- レビュー指摘 3 件を検証。有効は 1 件（implement-design-step の設計書参照が phase1 固定）で修正。
- スキップ: §24.2/§24.4 のテストブロック（long-recording は MATCH、crash-recovery は 7 件すべて掲載済みで `flushMessages` もない。差分は許容範囲の DIFF(i) のみ）。`ended` リスナーの AbortController 化（`mediaStream` はインスタンス固定で同じトラックを指し、理由の重複も排除済みのため観測できる不具合がない）。

### 2026-09-26（13 回目）

- 利用者判断により T1-e（末尾の欠けを検出して警告）と T1-f（IDB に書けない Chunk をサーバーへ直接送り、だめなら WAV 書き出し）を実装した。T6 は T1-e で解消。
- インターフェース変更: `FinalizeResult` の成功に `missingTailMs?`、`RecordingControllerDeps.directSaver?`、`RecordingController.exportMemoryBacklog()`、`measureMissingTailMs()` を export（すべて追加のみ）。

### 2026-09-26（12 回目）

- 指摘 4 件を検証し 3 件を修正（start 前半の失敗でのトラック解放、Finalizer / ヘルスチェックの `redirect: "error"`、タイムアウトテストの fake timers 化）。回帰テスト 4 件は修正前に Red を確認した。
- ended リスナーの AbortController 化はスキップ（stop / rollBack でトラックを止めるため、止めたトラックは ended を発火せず挙動が変わらない）。

### 2026-09-26（11 回目）

- 指摘 4 件を検証し、すべて修正した（Scheduler の保存済み Chunk の書き戻し、起動時復旧の resumeAll が録音中の会議に触れる問題、start 失敗時のトラック解放、ended リスナー）。回帰テスト 5 件は修正前に Red を確認した。
- インターフェース変更: `LocalSaveScheduler.resumeAll(skipMeetingIds?: ReadonlySet<string>)`（省略可・既存呼び出しは変更なし）。

### 2026-09-26（10 回目）

- 指摘 4 件を検証し、すべて修正した（Worklet の VAD 境界、LocalSaver の redirect、`start()` 失敗時の巻き戻し、設計書 §24.2 / §24.4）。回帰テスト 3 件は修正前に Red を確認した。
- 方針変更: 設計書の更新指摘は必ず対応する。7 回目に見送ったテストブロックの同期もここで対応した。
- PROGRESS の T5 を完了表記にし、T1-f の「degradedReasons に出ない」という古い記述を直した。

### 2026-09-25（9 回目）

- 指摘 3 件を検証した。会議ロック（Web Lock）で録音と復旧を協調させる指摘と、非クォータ書き込み失敗を degradedReasons に出す指摘は修正した（回帰テストは修正前に Red を確認）。
- ChunkStore の再オープン（アップグレード後は `VersionError` で直らない）と stop 未完了状態（抜け出す経路がない）は見送り、T1-f / T1-e に理由を追記した。

### 2026-09-25（7 回目）

- CodeRabbit の指摘 6 件を検証し、5 件を修正した。回帰テスト 2 件（Finalizer の重複呼び出し、`isMeetingRecord`）は修正前に Red を確認した。
- 設計書 §24.1 / §24.2 のテストブロックを実装のイベント同期に揃える指摘は、テストブロックは「最低限の集合」で差分を許容する方針のため見送った。

### 2026-09-25（6 回目）

- CodeRabbit の指摘 5 件を検証した。4 件（照合スクリプト 2・PROGRESS の T7・Finalizer の `endedAt`）を修正し、`finalChunkCount` を `stop()` で確定させる案は復旧経路に影響するため T6 に追記して見送った。`endedAt` の回帰テストは修正前に Red を確認した。

### 2026-09-25（4 回目）

- CodeRabbit の指摘 11 件（インライン 9・nitpick 2）を検証した。10 件を修正し、`stop()` タイムアウト時の専用状態は設計判断が要るため T6 に回した。回帰テスト 4 件（scheduler・recovery・finalizer・idb）は修正前のコードで Red になることを確認した。
- `listUnfinished` の索引化は振る舞いが変わらないため、既存テストで確認した。起動時復旧の non-retryable 再送は T7 に積んだ。

### 2026-09-25（3 回目）

- CodeRabbit の指摘 6 件（インライン 5・nitpick 1）を検証した。5 件を修正し、回帰テスト 6 件は修正前のコードで Red になることを確認した。Web Lock による復旧との排他は設計判断が要るため T5 に回した。

### 2026-09-25（2 回目）

- CodeRabbit の指摘 9 件（インライン 6・範囲外 2・nitpick 1）を検証し、すべて有効と判定して修正した。回帰テスト 8 件は、修正前のコードで Red になることを確認した。
- Worklet プロトコルを変更した: `flush` / `stop` / `flushed` に `requestId` が必須になった。`RecordingControllerDeps.setTimer` を省略可能な引数として追加した。
- Finalizer は `stop_requested` / `finalizing` の会議だけを進める（`finalizing` は POST 中のクラッシュからの再試行のため許可）。

### 2026-09-25

- CodeRabbit のレビュー指摘 6 件を検証し、全件修正した（詳細は「未コミットの変更」）。回帰テストは Finalizer の 2 件のみ追加し、残りは T1 に回した。
- `design-local-phase1.md` と `design-local-phase2-client.md` を実装に同期した。phase2-client にも同じ不具合があったため、同じ形で修正した。
- `CLAUDE.md`（開発ルール）、`PROGRESS.md`（本ファイル）、プロジェクトスキル 3 件を追加した。
