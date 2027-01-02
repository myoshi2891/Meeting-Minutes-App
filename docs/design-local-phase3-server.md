# 議事録Webアプリケーション Phase 3 詳細設計書 ── サーバー側（Python）

**対象:** Phase 2 詳細設計（`docs/design-local-phase2-server.md`）の `minutes_local` パッケージに対する Phase 3 の追加・変更。Live STT（準リアルタイム）／話者分離／日英言語認識／FLAC 事後圧縮と高度な復旧／LAN 共有。
**上位文書:** Phase 2 基本設計書 §20〜§24（Phase 3 概要）。Phase 3 には基本設計が存在しないため、本書 §2 で基本設計相当の判断を先に確定する。
**対となる文書:** Phase 3 詳細設計書 ── ブラウザ側（`docs/design-local-phase3-client.md`）。
**配置:** `docs/design-local-phase3-server.md`（2026-11-12 にリポジトリ直下から `docs/` 配下へ移行）。
**設計方針:** Local-First / Zero External Data Egress / Recording-First / Fault-Tolerant / At-Least-Once / Hardware-Aware Degradation。v4.0 の Recording is Source of Truth と Invariant 1〜10 を継承する。LAN 共有は「利用者自身が管理する LAN 内」に限定し、インターネット公開は対象外。
**検証状態:** 本書の全 `python` コードブロック（38 ファイル。うち 15 は Phase 2 ファイルの全文差し替え、2 は Phase 2 テストの差し替え）は Phase 2 のパッケージに上書き・追加され、Phase 2 のテストと本書のテスト（計 18 ファイル、パラメータ展開前の最上位のテスト関数 589 個。うち Phase 2 から引き継ぐ 12 ファイルに 438 個、本書で足す 6 ファイルに 151 個。pytest が展開して集めるのは 1,282 件）が Fake Provider による pytest で、Python 3.11.17・3.12・3.14.7 のどれでも全件通過することを確認している（2026-12-28、§23）。`pyproject.toml` も本書で差し替える（§1.1）。再現は、3.12 が `scripts/verify-design-docs.sh server`、3.11.17 と 3.14.7 が §23.1「ほかの Python の版で確かめる」の手順。**全文差し替えのファイルは「Phase 2 の現行ファイルに Phase 3 の差分を当てたもの」である。** Phase 2 側を直したら同じ変更を本書のブロックにも当てる（当て忘れると、Phase 3 の実装で Phase 2 の修正が巻き戻る）。FLAC は実コーデックで往復と破損入力を確かめた（soundfile 0.14.0 / libsndfile 1.2.2、macOS arm64。検証スクリプトが `soundfile` を入れて §23.6 の `test_flac_codec_roundtrip_is_bit_exact` を走らせる）。pyannote の実 Provider は Pipeline だけを差し替えて、時刻の組み立て・引数・一時ファイルの扱いを確かめている（§23.4）。pyannote 本体・faster-whisper の言語判定・実 TLS 接続は設計時点では実行していない（Step 3-h）。

---

停止理由の追加契約（Phase 1 §12）を継承する。`stopReason` / `stopDetectedAtEpochMs` は対で省略可能、既存会議は未記録のまま保持し、最初の確定値を上書きしない。`mic_ended` は音声トラック終了の観測であり物理切断の断定ではない。

# 1. 目的と範囲、Phase 2 からの変更一覧

| 区分 | ファイル | 内容 |
| --- | --- | --- |
| 変更禁止 | `api/routes_models.py`、`api/sse.py`、`api/common.py`、`db/connection.py`、`db/migrate.py`、`db/repo.py`、`jobs/retry.py`、`jobs/sweeper.py`、`jobs/events.py`、`jobs/context.py` 以外の `jobs/*`、`stt/provider.py`、`stt/fake_provider.py`、`stt/executor.py`、`stt/worker.py`、`stt/faster_whisper_provider.py`、`stt/overlap.py`、`stt/confidence.py`、`vad/*`、`merge/normalize.py`、`merge/dedupe.py`、`llm/*`（`prompts.py` 以外）、`hw/*`、`storage/models_dir.py`、`storage/model_lock.py`、`storage/deletion.py` | Phase 2 のまま。Phase 1 §12・Phase 2 §14 の API 契約はレスポンス形状を変えない（追加のみ） |
| 変更（全文再掲） | `pyproject.toml`（§1.1）、`config.py`、`db/models.py`、`jobs/context.py`、`jobs/pipeline.py`、`jobs/runner.py`、`jobs/handlers.py`、`merge/merger.py`、`llm/prompts.py`、`storage/files.py`、`api/app.py`、`api/routes_phase1.py`、`api/routes_meetings.py`、`api/routes_jobs.py`、`bootstrap.py`、`__main__.py` | §4〜§22 で全文を示す |
| 新規 | `db/migrations_phase3.py`、`db/repo_phase3.py`、`jobs/live.py`、`jobs/scheduler.py`、`diarization/*`、`merge/echo.py`、`stt/language.py`、`storage/codec.py`、`storage/backup.py`、`storage/rebuild.py`、`auth/users.py`、`auth/tls.py`、`api/routes_phase3.py` | — |

## 1.1 依存の追加 `pyproject.toml`（変更）

Phase 3 の機能はどれも任意の依存（extras）で有効になる。入っていなければその機能だけが無効になり、サーバーは Phase 2 と同じに動く。実行時・開発用の依存と `flac`・`lan` は、検証した版の次のメジャー版の手前を上限にする（確認項目書 DP-04。2026-12-23 に確かめた版は cryptography 51.0.1・soundfile 0.14.0・numpy 2.4.6（Python 3.11）と 2.5.5（3.12・3.14））。ML の `stt`・`cuda`・`diarization` は DP-06 で決める。

```toml
# pyproject.toml
[project]
name = "minutes-local"
version = "0.3.0"
description = "議事録アプリ ローカル常駐サーバー（Phase 3）"
requires-python = ">=3.11"
# FastAPI は pydantic v1 も許すが、model_validator と Field(strict=) を使うので v2 を明示する。版そのものは uv.lock で固定する
dependencies = [
  "fastapi>=0.115,<1",
  "uvicorn>=0.30,<1",
  "httpx>=0.27,<1",
  "pydantic>=2.7,<3",
  "psutil>=5.9,<8",
]

[project.optional-dependencies]
stt = ["faster-whisper>=1.0", "onnxruntime>=1.17"]
cuda = ["faster-whisper>=1.0", "onnxruntime-gpu>=1.17"]
flac = ["soundfile>=0.12,<1", "numpy>=1.26,<3"]
lan = ["cryptography>=42,<52"]
diarization = ["pyannote.audio>=3.1,<4.1"]   # 4.1 以降はテレメトリ（§12 の表「通信」）の止め方を確かめていない
dev = ["pytest>=8,<10", "pytest-asyncio>=0.23,<2", "anyio>=4,<5", "cryptography>=42,<52", "soundfile>=0.12,<1", "numpy>=1.26,<3"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
testpaths = ["tests"]
```

| extras | 入れると有効になるもの | 入っていないとき |
| --- | --- | --- |
| `flac` | `compress_chunk`（§16 `FlacCodec`）。`numpy` は `faster-whisper` も使うが、STT を入れない構成でも圧縮できるよう明示する | `ctx.codec is None`。圧縮ジョブを作らない。既に FLAC になった Chunk は読めない（`InvalidWavError`）ので、圧縮を使い始めたら外さない |
| `lan` | `doctor --init-tls`（§19 `auth/tls.py`） | `--init-tls` が ImportError で終わる。証明書を別の手段で用意すれば `serve --tls` は動く |
| `diarization` | 話者分離（§12 `PyannoteDiarizationProvider`）。PyTorch を連れてくるので大きい | モデルを配置していても `ModelMissingError` → 話者分離なしで merge へ進む |
| `dev` | テスト。`cryptography` と `soundfile` は §23.7 の証明書のテストと §23.6 の実コーデックのテストが使う（`soundfile` がなければ後者は skip） | — |

---

# 2. Phase 3 の設計判断（基本設計相当）

## 2.1 Live STT（準リアルタイム）

| 候補 | 内容 | 採否 |
| --- | --- | --- |
| A. 準リアルタイム | 録音中に PUT された Chunk を finalize を待たず STT し、未マージの生セグメントを Live Transcript ペインに出す。遅延 = 30 秒（Chunk 長）+ STT 時間（話者分離の実行中は、分離が終わるまで STT を lease しないので、その分も遅れる。§9） | **採用** |
| B. 真のストリーミング | 数百 ms 単位で音声を送りサーバーで逐次 STT | 不採用。録音中の AudioWorklet と GPU/CPU を奪い合い、`NO_AUDIO_FRAMES` を誘発しうる（Invariant 8 の観点）。ブラウザ側の Zero External Data Egress を保ったまま実装するには WebSocket が必要で CSP が広がる |
| C. Web Speech API | ブラウザ組み込み | 不採用。実装がクラウド STT に音声を送る場合があり Zero External Data Egress に反する |

確定事項：

* Live は **Experimental Preview**（v4.0 §81・§100）。Live の失敗・遅延は録音にも確定 STT にも影響しない（Invariant 1）
* `meetings.live_stt_enabled`（作成時に `settings.live_stt_enabled` を写し、`PUT /v1/meetings/{id}/live` で会議単位に切替）
* ジョブ種別 `live_transcribe_chunk`（`priority=80`：`vad_chunk`(50) より後、`transcribe_chunk`(100) より先）。VAD は掛けず、ブラウザ側 `has_voice` を使う（プレビューなので false negative は許容。確定 STT が後から救う）
* 確定 STT（`transcribe_chunk`）は、同一 Chunk の Live セグメントが既にあれば STT を**再利用**（`stt_provider` を呼ばず `completed` にする）。同一モデル・同一入力なので結果は同じ。ただし Live は Overlap を付けないため境界品質が僅かに劣る。利用者が「STT 再実行」を選べば Overlap 付きで撮り直せる
* Live State Machine（v4.0 §82）はサーバー側で算出して `GET /meetings/{id}` の `liveState` に載せる。判定：未有効 `DISABLED`／有効だが Chunk なし `STARTING`／最古の未完了 Live ジョブの経過 < 90 秒 `RUNNING`／90〜300 秒 `DEGRADED`／300 秒超または STT モデルなし `STOPPED`
* ハードウェア区分 `gpu_small` / `cpu_only` では `settings.live_stt_enabled` の既定を false にし、有効化時に警告を返す（強制はしない）

## 2.2 話者分離

| 候補 | 内容 | 採否 |
| --- | --- | --- |
| A. 会議単位のダイアライゼーション（pyannote 系） | finalize 後、確定 STT 完了後に会議全体を処理し、セグメントにラベルを付ける | **採用** |
| B. Chunk 単位 | Chunk ごとに独立処理 | 不採用。Chunk をまたぐ同一話者のラベルが一致しない |
| C. 話者埋め込みのオンライン更新（Live 中） | Live 中に話者を出す | 不採用（Phase 3 でも対象外）。精度・負荷とも実測なしに設計できない |

確定事項：

* ジョブ種別 `diarize_meeting`（`priority=150`：全 `transcribe_chunk` 完了後、`merge_transcript`(200) の前）。依存関係は `transcribe 完了 → diarize → merge → summary` に変わる
* `DiarizationProvider` 抽象 + pyannote 実 Provider（遅延 import）+ Fake。モデルは利用者が `{dataDir}/models/diarization/` に配置する。Phase 2 §7.4 のような取得の経路は用意しない（配置の規約と理由は §12）
* 実 Provider に渡す音声は、source ごとに Chunk を絶対時刻の位置へ置いて連続させる（`assemble_timeline()`）。話者分離に渡すのは STT が完了した Chunk だけなので、無音で STT を省いた Chunk の区間は無音で埋める。単純に連結すると、省いた Chunk 1 つにつき後ろの話者区間が 30 秒ずつ前へずれ、別の人の発言にラベルが付く
* 話者分離はサーバーのプロセス内（デーモンスレッド。§21 `_start_diarize_thread`）で走らせる。STT のようなプロセスプールには入れない（1 会議 1 回で、ワーカーにモデルを持たせておく利点がない）。その代わり、メモリ不足で OS に止められるとサーバーごと落ちる。この場合も、lease 切れの回数上限（Phase 2 §14）で `failed` になり、話者分離なしで merge へ進む（落ち続けて会議が止まったままにはならない）。同時に走らせる分離は `MAX_CONCURRENT_DIARIZE`（1）本までに絞る（`AppContext.diarize_slots`。§7）。1 本分のピーク（全 Chunk の PCM とモデル。§3 の表）しか見積もっておらず、2 本分が載ることは確かめていないため。上げるのは §24 の実機確認で最大メモリを測ってから。`requeue_running_job` で `pending` に戻した分離の次の試行も、旧い試行のスレッド（スレッドは止められない）が抜けて枠を返すまで分離を始めない。分離を待つハンドラがキャンセルされたときも、枠はスレッドが抜けるまで返さない（§21 `handle_diarize` の `_release_when_done`）。キャンセルの後は待つ時間の上限（下記）は掛からず、スレッドを見放しにも数えない（走っているだけのスレッドを STT と要約の排他から外さない）。キャンセルの元はサーバーの終了（§21 `main` の終了処理）だけで、その後プロセスが終わってデーモンスレッドも止まるので、枠を持ったまま次の分離を待たせ続けることはない。分離を待つ間も Runner の heartbeat が lease を延ばすので、生きたまま固まった分離は lease 切れでは見つからない。待つ時間に上限（source ごとのタイムラインの長さ（間の無音を含む）の合計 × 係数、下限 600 秒。`Thresholds.diarize_timeout_*`）を設け、超えたらスレッドを見放す：ジョブは再試行せず `failed`（`TIMEOUT`）にして話者分離なしで merge へ進み、枠はスレッドが抜けるまで持つ（次の分離は始めない）。見放したスレッドは STT と要約の排他では数えない（`AppContext.diarize_abandoned`。固まったまま STT・要約まで止め続けない。VRAM を抱えていれば STT は OOM の扱いに任せる）。スレッドは結果を返せば捨てられて枠を返し、返さなければプロセスの終了で止まる（分離は既定の executor ではなくデーモンスレッドで走らせる。既定の executor のスレッドはインタープリタの終了時に join され、固まっているとサーバーを止められない）。抜けないまま枠が空かなければ、分離はサーバーを再起動するまで始まらない（ログに出す）。その間に来た分離は待たせず、lease してすぐ `failed`（`TIMEOUT`）にし、話者分離なしで merge へ進む（§9 `allowed_types`・§21 `_acquire_diarize_slot`）。
* mic と system は**別々に**ダイアライズし、ラベルに source 接頭辞を付けない代わりに `meeting_speakers` で `(label → 名前)` を利用者が割り当てる。mic 側は通常 1 話者（利用者本人）だが、会議室のマイクで複数人が話す場合もあるため固定しない
* ラベルは `S1..Sn`。名前は AI に推定させない（v4.0 §63、Invariant 9）。`meeting_speakers` にあるラベル（名前を保存したラベル）は、分離の新しい話者に使わない（話者の付いた segments が無くても避けて振り直す。§21 `handle_diarize`）
* 分離失敗（モデル未配置・OOM 上限到達・プロセスごと落ちる失敗の繰り返し）は `merge` を止めない。`speaker_id=NULL` のまま続行し、UI に「話者分離なし」を表示
* エコー（system の音声を mic が拾う）は、mic/system 間で時間重なり ≥ 0.5 かつ正規化テキスト類似度 ≥ 0.8 のとき mic 側を `merge_reason='echo_of:<system_id>'` で除外する。話者埋め込みの類似は使わない（Provider 依存を避ける。Phase 2 基本設計 §21 からの変更）

## 2.3 日英の言語認識

Phase 2 では `settings.language` が `ja` / `en` / `auto` で、`auto` は「最初の Chunk で判定し会議単位で固定」だった（Phase 2 基本設計 §10.2）。Phase 3 では次に拡張する。

| 候補 | 内容 | 採否 |
| --- | --- | --- |
| A. Chunk 単位判定 | Chunk ごとに `detect_language` を掛け、その言語で `transcribe` | **採用** |
| B. セグメント単位判定 | Whisper の出力後にテキストから言語を判定 | 補助として採用（Whisper は 1 回の `transcribe` で 1 言語を仮定するため、Chunk 内のコードスイッチは Chunk 主言語で認識される。これは Whisper の制約として明記し、セグメントの `language` 列には Chunk 判定結果を入れる） |
| C. 2 言語で 2 回 STT して良い方を採る | — | 不採用。処理時間が倍になり、選択基準（logprob）も言語間で比較可能でない |

確定事項：

* `LanguageDetector` 抽象（`detect(pcm) -> (language, probability)`）。faster-whisper の `detect_language` を使う実 Provider + Fake。実 Provider は STT のワーカーと同じモデルのファイルをサーバーのプロセスで読むので、読み込みの間は同じロックを持つ（Phase 2 §10.3）
* `settings.language == "auto"` のとき Chunk ごとに判定。確信度 < 0.6（設定値）なら会議の主言語（`meetings.language_ratio_json` の最大）にフォールバック、主言語未確定なら `ja`。主言語は音声の読み取り・判定を待った後に比率を読み直して決める（読む前の会議の行は、その間に完了した Chunk の比率を見ない）
* `meetings.language_ratio_json`：セグメントの `language` 列の時間加重比率 `{"ja": 0.7, "en": 0.3}`。STT 完了ごと（やり直しの STT に失敗して `failed` にしたとき、その Chunk を再試行で `queued` に戻したときも）に更新。数えるのは次の merge が公開する行で、merge が除いた行（`dup_of`・`echo_of`）は数えず、撮り直し・STT の再実行の入れ替え待ちは `staged_segments` の行で数え、再実行でやり直しを待つ Chunk の前の行（merge 済み）は数えない（公開中の行は消さずに残す。§8 `request_rerun_stt`。やり直しの STT に失敗した Chunk は、除外すると前の行のまま merge するので数える）。再実行は比率を空に戻し、確信度の低い Chunk は、やり直しの結果の主言語にフォールバックする（前の実行の主言語に戻らない）
* 要約の言語：主言語比率 ≥ 0.6 なら主言語で system prompt を選ぶ。混在（< 0.6）なら `settings.summary_language`（既定 `ja`）に従い、プロンプトに「他言語の発言は原文のまま引用する」注記を加える
* Merger の類似度は既に言語別（文字 / 単語）。エコー検出も同じ関数を使う（英語の単語は、空白の無い `normalized_text` ではなく `text` から取る。Phase 2 §18.2）
* 実測項目：短い Chunk（部分 Chunk）での判定精度、混在 Chunk の認識品質

## 2.4 FLAC 事後圧縮と高度な復旧

確定事項：

* ブラウザ側 WAV 生成は変えない。`compress_chunk` ジョブ（`priority=400`、最低優先）が `completed` から `compress_after_days`（既定 7 日）経過した会議の Chunk を FLAC 化する
* `AudioCodec` 抽象（`encode` / `decode`）。実 Provider は `soundfile`（libsndfile、extras）。Fake は「マジック + 無圧縮 PCM」の自前コンテナで、検証ロジック（復元一致・不一致時の保持）をテストする
* 圧縮の原子性：メモリ上で符号化 → 復元して `build_wav(pcm)` の sha256 が `audio_chunks.sha256`（WAV 値、不変）と一致することを確かめる → `write_atomic` で `.flac` を書く → 最終パスへ置き換えてディレクトリを同期（置き換えがディスクに残る前に WAV を消すと、電源断で両方を失う） → `local_path` / `codec='flac'` / `sha256_flac` 更新 → WAV 削除。不一致は `.flac` を書かずに `INVALID_AUDIO`（non-retryable）。WAV は残る
* 圧縮と他の処理の競合：(a) 切り替えの更新は lease の現行の所有者だけが行い、Chunk の `local_path` / `sha256` が読んだ時のままであることも確かめる。STT の再実行（ジョブを行ごと消す）や再 PUT の修復（WAV に書き戻す）が先に起きていたら、WAV のまま残して作った `.flac` を消す。圧縮ファイルは試行ごとに別の一時ファイル（`*.staging`）に書き、lease の確認と同じ書き込みロックの下で最終パスへ置き換える。後始末で消すのはその試行の一時ファイルだけなので、lease を失った旧い試行が、別の試行の確定した圧縮ファイルを上書き・削除することはない。(b) 音声を読む側（VAD・STT・話者分離）は、読み取りに失敗したら Chunk の行を読み直し、パスが変わっていれば新しいパスから読む（`read_chunk_pcm()`。存在確認の後に消えて OSError になった場合も同じ）。読み直さないと、置き換わった直後の読み取りが「ファイルなし」になり、正常な Chunk を `missing` にしてしまう。VAD・STT・圧縮の読み取りはイベントループの外のデーモンのスレッドで行い、上限で打ち切る（§21 `_read_off_loop`。話者分離は分離のスレッドの中で読む）。どちらのスレッドでも、行の読み直しはイベントループと共有の接続（`ctx.db.read()` の `_read_conn`）を使わず、そのスレッドで開いて閉じる専用の接続で行う（`_lookup_chunk_isolated`）。共有の接続の上で止まると、ループ側の読み取り（API・SSE・heartbeat）がその接続を待ってループごと止まり、上限の打ち切りも働かない。(c) WAV を消すのは、更新のコミットの後の通常の経路も、コミット後・WAV の削除前に落ちた回のやり直しのジョブも、書き込みロックの下で lease が現行で、Chunk がまだ圧縮済み（通常の経路は切り替えた先のパス、やり直しは読んだときと同じパス）のときだけ（`_unlink_wav_if_still_compressed`）。コミットの後・読んだ後に再 PUT の修復が WAV に書き戻していれば、その WAV が正なので残す
* `read_pcm` は拡張子で分岐し、FLAC の場合も WAV sha256 で照合する（`sha256` 列の意味を変えない）
* 圧縮の WAV の読み取りは、VAD・STT と同じくイベントループの外で打ち切るが、枠は確定のジョブ（VAD・STT）と分ける（`COMPRESS_READ_MAX_WORKERS`。§21 `_read_off_loop`）。古いファイルだけが止まる記憶装置で、圧縮の止まった読み取りが録ったばかりの会議の読み取りの枠を埋めない。Live STT の読み取りも別の枠（`LIVE_READ_MAX_WORKERS`）で行う。Live は失敗しても後続に影響しない（確定の STT が後から救う）ので、止まった Live の読み取り（試行ごとに 1 つずつ枠を占める）が、確定の VAD・STT の読み取りの枠を埋めない
* バックアップ：`VACUUM INTO {dataDir}/backups/minutes-{世代番号}-{epoch ms}.sqlite`。**直近のバックアップから 24 時間たっていたら作る**（起動時と 1 時間ごとに判定。基準はファイル名の時刻で、プロセスの起動からの経過ではない）。世代数 `backup_generations`（既定 7）。起動のたびに作ると、短時間に再起動を 7 回くり返しただけで古い世代がすべて押し出される。使うたびにサーバーを起動する使い方でも 1 日 1 世代になる。世代管理・復元元の選択・期日の判定の「新しい順」は名前の時刻ではなく世代番号（既存の最大 + 1、ファイル名に残る）で決める。時刻で並べると、時計が戻った後に作った世代が前の世代より古い扱いになり、時計が追いつくと元の順に戻って、どちらでも新しい世代を消す・古い世代から復元する。最新の世代の時刻が現在より未来なら（作った後に時計が戻った）期日として作る（戻った後に作った世代は番号が最大なので、作った直後に消さず、毎周作り直さない）。`completed` 遷移ごとのバックアップは行わない（DB 全体の複製なので会議 1 件ごとには重く、世代もその分早く回る。判定は 1 時間ごとなので、バックアップの間隔は 24 時間を超えて最長でほぼ 25 時間になり、作成が失敗すれば次の成功までさらに延びる。その間の要約とノートは失われうる。録音と transcript は録音ファイルから作り直せる）
* バックアップは `.part` に書いてから名前を付け替える。書きかけ・失敗したファイルは正規の名前では残らず、復元元にも世代管理の対象にもならない
* 起動時 `PRAGMA integrity_check`。`ok` 以外なら、壊れたファイルを `minutes.sqlite.corrupt-{epoch}` に退避し、**検査に通る最も新しいバックアップ**を復元して開く（最新が壊れている・このアプリのスキーマ（`schema_version`）を持たなければ 1 つ古いものへ下がる）。使えるバックアップが 1 つもなければ**空の DB で起動する**（起動を止めない。サーバーが動いていなければブラウザは Chunk を送れない）
* 復元の直後に、録音ファイルから DB にない会議と Chunk を作り直す（下の rebuild と同じ処理を `build_context` が自動で行う）。バックアップより後に録音した会議は DB にないが、ファイルは残っているためである。作り直した会議は transcript から処理し直す。バックアップより後の要約とノートは失われる。バックアップより後に行った手動の文字起こし（無音と判定した Chunk の手動 STT。`POST .../chunks/{source}/{sequenceNo}/transcribe`）も失われ、その Chunk は `skipped` のまま残る（バックアップの時点で STT の前なら、処理し直しで再び `skipped` になる）。手動の STT はもう一度実行する。起動時に、復元元と作り直した件数を標準エラーに警告として出す（黙って古い状態に戻さない）
* `doctor --rebuild`：`recordings/` を走査し、`meeting.json`（finalize 時に書く。Phase 1 §13 の規約を Phase 3 で実装）と WAV/FLAC ヘッダから `meetings` / `audio_chunks` の欠損行を再構築する。既存行は上書きしない。会議の削除の途中で退けた録音（`recordings/.deleted/`。Phase 2 §10.4）は、走査の前に、会議の行が残っていれば元へ戻す。戻す先に別の録音があれば、同じ世代だと確かめられたときだけ合わせる。行が無ければ会議として復元せず、録音はそのまま残す（消すのは次の `serve`。`rebuild` は書き込みトランザクションの中で動くので、行の削除がディスクに残ったことを確かめられない）。**serve が動いているデータディレクトリには実行しない**（ロックが取れなければ終了コード 1。同じ Chunk の行を 2 つのプロセスが作り合う）
* 録り直した会議との区別：会議を削除して同じ ID で録り直した後に、DB を削除の前のバックアップに戻すと、行は前の世代に戻るのに、`recordings/{userId}/{meetingId}/` には後の世代の録音がある。rebuild は、控えの世代（`meeting.json` の `generation`）が行と違うディレクトリと、退けた録音を同じ世代だと確かめられずに戻せなかった会議のディレクトリからは、行に Chunk も確定の状態も足さず、ファイルも動かさない（足すと 2 つの録音が 1 つの会議に混ざる）。行の Chunk は、内容が合わないものが `missing` になる。ディレクトリを `RebuildReport.other_recordings` に入れ、起動時の復旧の警告と `doctor --rebuild` の出力が手順を示す：サーバーを止めてディレクトリを `recordings/` の外（`{dataDir}` の直下。`backups/`・`tmp/` の下は避ける）へ移し、起動して古い会議を画面で削除し、サーバーを止めてディレクトリを戻してから `doctor --rebuild` を実行すると、後の録音が会議として戻る。**ディレクトリは、削除できなかったときだけでなく、必ず削除の前に移す。** 移さずに削除したときの結果は内容の重なり方で変わり（Phase 2 §10.4 `set_aside`）、後の録音がすべて古い会議に登録済みの内容だと（ブラウザが同じ録音を送り直した）、古い会議の録音とみなされて一緒に消え、削除は `204` で成功する。一部だけ同じなら `500` で断られ、1 つも同じでなければ残る。rebuild は何も動かしていないので、手順を始める前なら、元の DB に戻せば元の状態に戻る。**どちらを残すかは自動で決めない**（古い行を消すと、その要約とノートも失われる）
* 再構築した会議の状態：`meeting.json` に有効な終了時刻（`endedAtEpochMs`。SQLite INTEGER に収まる 0 以上の整数）があれば `finalized`（確定済み。serve の起動時にジョブを作る）、作成時の控えのまま（終了時刻なし）なら **`recording`** に戻す。確定前の会議を `finalized` にすると、ブラウザが持っている未送信の Chunk の PUT を 409 で断ってしまう（Recording-First）。`recording` に戻せば、Phase 1 の Recovery が残りを送って確定する。`meeting.json` が読めない（無い・壊れている）会議と、終了時刻が不正な値（範囲外・整数でない。控えが壊れた印）の会議も `recording` にする。確定したかが分からず、`finalized` にすると、まだ送信中のブラウザの Chunk を断る（録音を失う側に倒さない）。ブラウザが確定を終えていた会議は `recording` のまま止まり、文字起こしされない（既知の制限。サーバー側に確定を進める経路は無く、利用者の判断を待つ。PROGRESS「次の作業」）。確定前に取ったバックアップから戻した会議は、行が `recording` などの確定前の状態で残る。確定時の控えがあれば、既存の行も `finalized` に進め、欠けている終了時刻などを控えから補う（ブラウザは確定を終えて再送しないので、そのままでは `resume_finalized` が拾わない）
* 逆同期：`GET /chunks` は `save_status='missing'` の Chunk を `registered=false` で返す（Phase 1 契約の `registered` フィールドの意味の範囲内）。ブラウザ側が IndexedDB の Blob から再 PUT する（client 文書 §6）

## 2.5 LAN 共有

確定事項：

* 既定は Phase 1〜2 と同じ `127.0.0.1` 単一利用者。`serve --bind 0.0.0.0 --tls` を明示したときだけ LAN モード。`--tls` なしの `127.0.0.1` 以外への bind は拒否する（`localhost`・`::1` を含む。Phase 2 と同じ。トークンが平文で LAN を流れるため）
* TLS：`doctor --init-tls --host <hostname or IP>` で自己署名証明書（`cryptography`、extras `lan`）。ブラウザは初回に証明書の受け入れが必要（断定しない事項 §3）
* 認証：`users` テーブル（`id`, `name`, `token_hash`, `created_at`）。`python -m minutes_local user add <name>` がトークンを 1 回だけ表示する（同名は拒否）。`user remove <id>` で失効させる（トークンを漏らした・利用者が抜けた。会議と録音は消さない）。`user list` で一覧。`users` が空なら従来の `token` ファイルで `local` ユーザーとして動作（後方互換）。DB をバックアップから復元すると（§2.4）`users` もその時点に戻り、バックアップの後に `user remove` で失効させた利用者のトークンがまた通る。運用者は復元の後に `user list` で確かめ、失効させたままにすべき利用者を `user remove` でもう一度消す（serve は復元の警告でこれを促す）
* 単一利用者と複数利用者の切り替えは**起動時に決まる**（`AppContext.multi_user`）。最初の利用者を追加した後・最後の利用者を削除した後は、サーバーの再起動で反映する。複数利用者の間の追加・削除は再起動なしで効く（トークンは要求ごとに `users` を引く）。複数利用者に切り替えると `token` ファイルは使えなくなり、それまでに録音した会議（所有者 `local`）は誰からも見えなくなる（利用者を全員削除して単一利用者に戻すと見える）。既存の会議を特定の利用者へ引き継ぐ手段は本書の範囲外（§3）
* 所有者の居ない会議の復元：rebuild（§2.4）は所有者を `recordings/{userId}/` の階層で決めるので、DB をバックアップなしで作り直して `users` が空になると、複数利用者のときの会議（所有者は各利用者の ID）は残るが、サーバーは単一利用者（`local`）で動き、どのトークンからも見えない（404）。`user add` は新しい ID を振るので、同じ ID の利用者は作り直せない。付け替えの手段も設けない（上の項目と同じ。所有者を変えるコマンドは認可の境界を動かすので、別に設計する）。rebuild は `users` に行の無い所有者 ID（`local` を除く）を `RebuildReport.owners_without_user` に入れ、起動時の復旧の警告と `doctor --rebuild` の出力がその ID・見えないこと・取る手順を表示する（`_warn_unowned`）。手順は、サーバーを止め、まず今の DB を `{dataDir}` の直下で別名へ移して残し（例：`minutes.sqlite.before-restore-<epoch>`。WAL なので `minutes.sqlite-wal`・`minutes.sqlite-shm` があれば、同じ名前の後ろに `-wal`・`-shm` を付けて一緒に移す。コピーではなく移すのは、落ちた serve の WAL が `minutes.sqlite` の隣に残ったままだと、置いたバックアップを開いたときにその WAL が適用されて壊れるため。`backups/` の下に置くと世代管理や復元元の候補に、`tmp/` の下に置くと serve の起動で消され、`recordings/` の下は rebuild が走査する）、`{dataDir}/backups/` のうちその利用者を含むバックアップで DB を置き換え、`doctor --rebuild` でバックアップの後の会議を足すこと。rebuild が戻すのは録音から作れる会議と Chunk だけなので、選んだバックアップの後に作られたノートと要約（とバックアップの後の会議の文字起こしの結果。会議はもう一度文字起こしされる）は置き換えで失われる。置き換える前の状態に戻すときは、サーバーを止め、置き換えに使った `minutes.sqlite` と、あれば `minutes.sqlite-wal`・`minutes.sqlite-shm` を同じく `{dataDir}` の直下で別名へ移してから（例：`minutes.sqlite.replaced-<epoch>`。戻すファイルの隣に置き換え後の WAL が残ると、戻した DB を開いたときに適用されて壊れる）、移しておいた 3 つのファイルを元の名前に戻す（そのときは所有者の居ない会議もまた見えなくなる）。置き換えると、そのバックアップの後に `user remove` した利用者のトークンも戻るので、`user list` で確かめて消し直す。そのバックアップが無ければ会議は API から開けない（音声は `recordings/{userId}/` に残る）。`user remove` した利用者の会議も録音を消さないので同じく報告されるが、これは想定どおりで、戻さない（警告もそう書く）。既知の制限とする
* 認可：認証ミドルウェアが `/v1/meetings/{id}/...` と `/v1/jobs/{id}/...` の所有者を照合し、他人の会議は `404`（存在を漏らさない）。`GET /v1/meetings` は自分の会議のみ
* ファイル階層：`recordings/{userId}/{meetingId}/{source}/{seq}.wav`。マイグレーション 012 が既存の `recordings/{meetingId}/` を `recordings/local/{meetingId}/` へ移動し `local_path` を更新する。旧ディレクトリは新しい階層を作る前に `{dataDir}/.migrate-012/` へ退避してから統合する（会議 ID が `local` だと旧ディレクトリと新しい階層の親が重なるため）。移し終えたら `{dataDir}/.recordings-012` を置き（DB の外。消さない）、012 より前のバックアップを復元して 012 を当て直すときは、録音を動かさずに `local_path` だけを書き換える（録音の階層は移行済みで、`recordings/local/` は利用者の階層の親。退避すると他の会議の録音ごと入れ子にする）。復元した DB に行の無い会議の旧階層（バックアップより後に録音した会議）は、印の有無を問わずファイルの形（`recordings/D/{mic|system}/` の直下の連番の音声ファイル。移行後の階層ではそこに音声ファイルが来ない）で見つけ、その部分だけを移す。所有者は旧階層を書いた唯一の利用者 `local`（Phase 1・2 は利用者を作らず、どの会議も `local_user_id` の既定値 `local`）。残すと直後の rebuild が `recordings/{会議 ID}/{source}/` を利用者と会議として読む。Phase 3 は未実装で、印の無い移行済みの階層は無いので、印の無いときの判定は設けない
* ジョブの公平性：`lease_job` を「利用者ごとの実行中ジョブ数が少ない利用者を優先」に変更（`ORDER BY running_per_user, priority, created_at`）。GPU は依然 1 台なので、同時実行数の上限は Phase 2 と同じ
* CSP と origin：**API origin はページ origin と同一とする**（前提契約）。サーバーが `/` でアプリ自身を配信するので `connect-src 'self'` で吸収され変更不要、同一 origin なので CORS 設定も不要。LAN モードとは「ページ自体を LAN の https origin から開く」ことであり、loopback から開いたページが別ホストの API を叩く構成ではない。**別オリジン配信は対象外**で、ブラウザ側 `validateConnection()` がページ origin 以外を `NOT_PAGE_ORIGIN` で拒否して実装レベルでも強制する（クライアント側 §7.3）。将来対象化する場合は CSP `connect-src` への対象 origin 追加と、`Authorization` ヘッダを伴う preflight に対応した CORS 設定の両方が必要になる
* インターネット公開・リバースプロキシ・OS ログイン連携は対象外

---

# 3. 断定してはいけない箇所と実測・監視で担保する箇所

| 事項 | 断定しない理由 | 担保 |
| --- | --- | --- |
| pyannote の話者数推定と精度、必要 VRAM | 会議の話者数・音質・重なり発話で大きく変わる。VRAM は 2〜4 GiB 程度が報告されるが環境依存 | `usage_metrics(diarize_duration_ms, diarize_speakers)` を記録。STT と分離を合わせた VRAM の最大値は実測していないので、GPU では重ねない：`diarize_meeting` は STT の実行中に lease せず、分離の実行中（行または実行枠）は STT（ライブを含む）を lease しない（`JobRunner.allowed_types`）。引き換えに、ライブ文字起こしと他の会議の STT は分離が終わるまで待つ。合算の最大値を実測し、VRAM の予算に収まると確かめるまで、重ねる設定は設けない |
| pyannote のモデルの配置と API（版による違い） | 配布形態・`config.yaml` の書式・Pipeline の戻り値は pyannote.audio の版で変わる。本書は pyannote 本体を実行していない | 本書が固定するのは Provider の外側の契約だけ（§12：`config.yaml` の場所、通信させない、連続した WAV を渡す、区間を絶対時刻で返す）。実物の配置手順と戻り値の形は Step 3-h で確かめ、§12 の表を実測で更新する |
| 話者分離の所要時間とメモリ（CPU） | 会議の長さに比例し、CPU では実時間に近い時間がかかりうる。全 Chunk の PCM をメモリに載せる（60 分で 1 source あたり約 115 MB、WAV 化でその倍） | 実行中は heartbeat が lease を延ばす（Phase 2 §13）。待つ時間には上限（source ごとのタイムラインの長さ（間の無音を含む）の合計 × 実行デバイスの係数（CPU 5.0・GPU 1.0）、下限 600 秒。`Thresholds.diarize_timeout_*`）を設け、超えたら固まった分離のスレッドを見放してジョブを再試行せず `failed`（`TIMEOUT`）にし、話者分離なしで merge へ進む（§2.2・§21 `handle_diarize` の `_diarize_timeout_s`）。係数は実測で見直す。1 source のタイムラインが 4 時間（`MAX_TIMELINE_MS`、約 461 MB）を超える会議は、PCM を読む前に `INVALID_AUDIO` で話者分離なしにする（§12 `handle_diarize` が Chunk の行の時刻で確かめ（`check_timeline_span`）、読み込み中の量と `assemble_timeline` の確保前にも確かめる。開始時刻の壊れた Chunk で際限なく読み込み・確保しない）。プロセスごと落ちた場合は lease 切れの回数上限で `failed` → 話者分離なしで続行（§2.2） |
| 複数利用者への切り替え時の既存会議 | 所有者 `local` の会議をどの利用者に引き継ぐかは運用の判断 | 引き継ぎの手段は設けない。`user add` が切り替えの影響を表示する（§22） |
| `users` を失った後に復元した会議 | バックアップなしで DB を作り直すと、利用者の ID の階層から復元した会議の所有者が `users` に居ない | 付け替えの手段は設けない。警告で ID と手順（今の DB を `-wal`・`-shm` ごと `{dataDir}` の直下で別名へ移して残す → その利用者を含むバックアップを置く → `doctor --rebuild` → `user list` で消し直し）を示し、選んだバックアップの後のノートと要約は、移したファイルを戻さない限り失われることも示す。`user remove` した利用者の会議も報告され、それは戻さない（§2.5） |
| Whisper の言語判定精度（短い Chunk・混在） | `detect_language` は先頭 30 秒の特徴量で判定し、確信度が低いことがある | 確信度をセグメントごとに `usage_metrics(language_prob)` に記録。< 0.6 のフォールバック率を監視 |
| Live STT が録音に影響しない | 同一マシンで STT が走ると CPU/GPU が競合する | ブラウザ側 `NO_AUDIO_FRAMES` 発生時に Live を自動停止（client 文書 §8）。`usage_metrics(live_lag_ms)` を記録 |
| FLAC ライブラリ（libsndfile）の可用性 | OS ごとに配布形態が異なる | extras 未導入なら `compress_chunk` を生成しない（`ctx.codec is None`） |
| 自己署名証明書のブラウザ受け入れ | ブラウザ・OS の証明書ストア設定に依存 | `doctor --init-tls` が受け入れが必要なことを表示する。受け入れ前は `/v1/health` に到達できないため `UNREACHABLE` として扱われる。`--host` には LAN の端末がアドレスバーに入れる名前か IP を渡す（省略時は `127.0.0.1` だけの証明書になり、LAN からは名前の不一致になる） |
| LAN 内の遅延・帯域 | Wi-Fi 品質に依存。1 Chunk 約 1 MB / 30 秒なので帯域は小さいが、遅延はある | ブラウザ側の `LocalSaver` タイムアウト（30 秒）で吸収。`BACKEND_UNAVAILABLE` の頻度を監視 |
| `VACUUM INTO` の所要時間 | DB サイズに比例 | `asyncio.to_thread` で実行し API をブロックしない。所要時間を `usage_metrics(backup_duration_ms)` に記録 |
| `INSERT ... SELECT *` によるテーブル再作成の列順一致 | 手作業のマイグレーションで列順がずれると壊れる | §23.1 のマイグレーションテストで Phase 2 DB からの適用を検証 |

---

# 4. SQLite マイグレーション 009〜012 `db/migrations_phase3.py`

Phase 2 の `db/migrate.py` は変更せず、Phase 3 のマイグレーションを別モジュールに置く。`bootstrap.build_context` が `migrate(db)` の直後に `apply_phase3(db, data_dir)` を呼ぶ。012 はファイル移動を伴うため Python で実装する。

```python
# minutes_local/db/migrations_phase3.py
"""Phase 3 のマイグレーション（009〜012）。Phase 2 の migrate.py は変更しない。"""
from __future__ import annotations

import re
import shutil
import sqlite3
from pathlib import Path

from .connection import Database, now_ms
from .migrate import _exec_multi, current_version

# 009: 会議・Chunk の列追加、話者テーブル
M009 = """
ALTER TABLE meetings ADD COLUMN language_ratio_json TEXT;
ALTER TABLE meetings ADD COLUMN live_stt_enabled INTEGER NOT NULL DEFAULT 0;
ALTER TABLE meetings ADD COLUMN summary_language TEXT;
ALTER TABLE audio_chunks ADD COLUMN codec TEXT NOT NULL DEFAULT 'wav';
ALTER TABLE audio_chunks ADD COLUMN sha256_flac TEXT;
CREATE TABLE IF NOT EXISTS meeting_speakers (
  meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  label      TEXT NOT NULL,
  name       TEXT,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (meeting_id, label)
);
"""

# 010: processing_jobs の job_type CHECK 拡張（SQLite は CHECK を ALTER できないため再作成）
M010 = """
CREATE TABLE processing_jobs_new (
  creation_seq  INTEGER PRIMARY KEY AUTOINCREMENT,  -- 作った順の番号。消した行の番号も使い回さない（画面が、作り直したジョブと入れ替えるのに使う）
  id            TEXT NOT NULL UNIQUE,
  meeting_id    TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id      TEXT REFERENCES audio_chunks(id) ON DELETE CASCADE,
  job_type      TEXT NOT NULL
                  CHECK (job_type IN ('vad_chunk','transcribe_chunk','merge_transcript','synthesize_minutes',
                                      'live_transcribe_chunk','diarize_meeting','compress_chunk')),
  status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','leased','processing','retrying','completed','failed','cancelled')),
  priority      INTEGER NOT NULL DEFAULT 100,
  attempts      INTEGER NOT NULL DEFAULT 0,
  max_attempts  INTEGER NOT NULL DEFAULT 5,
  lease_until   INTEGER,
  lease_owner   TEXT,
  next_run_at   INTEGER NOT NULL DEFAULT 0,
  model_name    TEXT,
  error_class   TEXT
                  CHECK (error_class IS NULL OR error_class IN
                    ('OOM','MODEL_MISSING','INVALID_AUDIO','PROVIDER_UNREACHABLE',
                     'SCHEMA_VALIDATION','BUSINESS_VALIDATION','TIMEOUT','INTERNAL')),
  last_error    TEXT,
  duration_ms   INTEGER,
  created_at    INTEGER NOT NULL,
  updated_at    INTEGER NOT NULL,
  input_transcript_version INTEGER,  -- 要約の試行が合成に使う transcript の版。handle_summary が控え、lease で消す（sweeper が比べる）
  attempt_stt_model TEXT  -- model_name の無い STT（手動 STT）の試行が使うモデル。handle_transcribe が控え、lease で消す（sweeper が比べる）
);
INSERT INTO processing_jobs_new SELECT * FROM processing_jobs;
-- 使い終えた番号の最大（sqlite_sequence）も引き継ぐ。行を写すだけだと残っている行の最大に戻り、消した行の番号を使い回す
DELETE FROM sqlite_sequence WHERE name = 'processing_jobs_new';
INSERT INTO sqlite_sequence (name, seq) SELECT 'processing_jobs_new', seq FROM sqlite_sequence WHERE name = 'processing_jobs';
DROP TABLE processing_jobs;
ALTER TABLE processing_jobs_new RENAME TO processing_jobs;
CREATE UNIQUE INDEX IF NOT EXISTS uq_transcribe_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'transcribe_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_vad_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'vad_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_merge_job
  ON processing_jobs(meeting_id) WHERE job_type = 'merge_transcript';
CREATE UNIQUE INDEX IF NOT EXISTS uq_summary_job
  ON processing_jobs(meeting_id) WHERE job_type = 'synthesize_minutes';
CREATE UNIQUE INDEX IF NOT EXISTS uq_live_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'live_transcribe_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_diarize_job
  ON processing_jobs(meeting_id) WHERE job_type = 'diarize_meeting';
CREATE UNIQUE INDEX IF NOT EXISTS uq_compress_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'compress_chunk';
CREATE INDEX IF NOT EXISTS idx_jobs_runnable
  ON processing_jobs(status, next_run_at, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_lease ON processing_jobs(status, lease_until);
"""

# 011: 利用者
M011 = """
CREATE TABLE IF NOT EXISTS users (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL UNIQUE,
  token_hash TEXT NOT NULL UNIQUE,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_meetings_user ON meetings(local_user_id, created_at);
"""

PHASE3_SQL: list[tuple[int, str]] = [(9, M009), (10, M010), (11, M011)]
# このビルドが知る最新の schema_version（012 はファイル移動を伴うので PHASE3_SQL の外で記録する）。
# 復元元のバックアップの検証（storage/backup.usable_backup）が、これより新しい版を断る
LATEST_SCHEMA_VERSION = 12


MIGRATE_012_STAGING = ".migrate-012"
# 録音の階層を移し終えた印（{dataDir} の直下。DB の外に置き、消さない）。012 より前のバックアップを復元して 012 を当て直すとき
# （storage/backup.usable_backup は古い版も通す）、復元した DB は移行前の local_path を持つが、録音はもう移行後の階層にある
MIGRATE_012_DONE = ".recordings-012"
# DB に行の無い旧階層の会議の所有者。旧階層（recordings/{meetingId}/）を書くのは Phase 1・2 だけで、Phase 2 は利用者を作らない
# （どの会議も local_user_id の既定値 'local'。Phase 2 §7）。所有者の方針を新たに決めるのではなく、旧階層を書いた唯一の利用者に戻す
LEGACY_OWNER = "local"
_LEGACY_SOURCES = ("mic", "system")
_CHUNK_FILE = re.compile(r"\d{6}\.(?:wav|flac)")


def _legacy_parts(meeting_dir: Path, staged_dir: Path) -> list[Path]:
    """recordings/D が旧階層の会議なら、その旧階層の部分（source のディレクトリと meeting.json）。旧階層でなければ空。

    旧階層は recordings/{meetingId}/{source}/{seq}.wav、移行後は recordings/{userId}/{meetingId}/{source}/{seq}.wav。移行後の
    recordings/{userId}/{会議 ID}/ の直下には Chunk のファイルが無い（会議 ID が mic・system でも source のディレクトリを挟む）ので、
    recordings/D/{mic|system}/ の直下に Chunk のファイル（6 桁の連番）があれば D は旧階層の会議と決まる。DB の行もマーカーも見ない。
    D は移行後の利用者のディレクトリを兼ねうる（会議 ID "local"）ので、D ごとではなく旧階層の部分だけを返す。
    Chunk の無い旧階層の会議（meeting.json だけ）は見分けられないので対象外（rebuild も Chunk の無い会議を作らない）。
    ただし作業場所の同じ会議（staged_dir = {dataDir}/.migrate-012/D）に source のディレクトリが退避済みなら、D は旧階層の会議と決まる。
    退避は source を meeting.json より先に移すので、その間に落ちた再実行では meeting.json だけが残る。見分けずに返すと
    meeting.json が旧階層に取り残され、移行後の階層の会議から失われる"""
    sources = [meeting_dir / name for name in _LEGACY_SOURCES if (meeting_dir / name).is_dir()
               and any(p.is_file() and _CHUNK_FILE.fullmatch(p.name) for p in (meeting_dir / name).iterdir())]
    if not sources and not any((staged_dir / name).is_dir() for name in _LEGACY_SOURCES):
        return []
    snapshot = meeting_dir / "meeting.json"
    return sources + ([snapshot] if snapshot.is_file() else [])


def _merge_tree(src: Path, dst: Path) -> None:
    """src の中身を dst へ移し、src を消す。dst に同じパスのファイルがあれば dst を残す。src は作業場所の中だけを渡す。"""
    for p in sorted(src.rglob("*")):
        if p.is_file():
            target = dst / p.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.move(str(p), str(target))
    shutil.rmtree(src)


def _migrate_012_move_recordings(conn: sqlite3.Connection, data_dir: Path) -> int:
    """recordings/{meetingId}/ → recordings/{userId}/{meetingId}/。local_path を書き換える。戻り値は書き換えた Chunk 数。

    旧ディレクトリは、新しい階層を作る前にすべて recordings/ の外の作業場所（{dataDir}/.migrate-012/）へ退避する。
    会議 ID は利用者 ID（既定 "local"）と同じ値を取りうる（SAFE_ID）。その場で移すと旧ディレクトリ recordings/local/ が
    新しい階層の親と重なり、旧ディレクトリの片付けが他の会議の録音ごと消す。
    途中で落ちたら apply_phase3 が 012 を記録しないので再実行される。退避を終えた印（.staged）があれば退避を飛ばし、
    新しい階層を旧ディレクトリと取り違えない。local_path の書き換えは 012 の記録と同じトランザクションで行い、
    作業場所（印を含む）は apply_phase3 が 012 の記録をコミットした後に片付ける。
    移し終えたら、記録のコミットより前に {dataDir}/.recordings-012 を置く（MIGRATE_012_DONE）。それがあれば録音の階層は移行済みなので、
    退避を飛ばし、local_path だけを書き換える（012 より前のバックアップを復元した DB）。recordings/{会議 ID} は移行後の階層では
    利用者のディレクトリでありうる（会議 ID "local"）ので、旧ディレクトリとして退避しない。退避済みの分（.staged の後に落ちた再実行）は
    印より前に統合し終えているが、残っていれば統合する。
    DB に行の無い旧階層の会議（DB を復元したバックアップより後に録音した会議）も、印の有無を問わず毎回ファイルの形で見つけて
    （_legacy_parts）その部分だけを退避し、統合する。所有者は DB に行があればその local_user_id、無ければ LEGACY_OWNER。
    残すと、直後の rebuild（§18）が recordings/{会議 ID}/{source}/ を利用者と会議として読み、別の会議を作ってしまう
    """
    staging = data_dir / MIGRATE_012_STAGING
    staged = staging / ".staged"
    done = data_dir / MIGRATE_012_DONE
    recordings = data_dir / "recordings"
    meetings = conn.execute("SELECT id, local_user_id FROM meetings").fetchall()
    if not staged.exists() and not done.exists():
        staging.mkdir(parents=True, exist_ok=True)
        for m in meetings:
            old_dir = recordings / m["id"]
            if old_dir.is_dir() and not (staging / m["id"]).exists():
                shutil.move(str(old_dir), str(staging / m["id"]))
        staged.touch()
    # DB に行の無い旧階層の会議と、印の後に残った旧階層の部分。ファイルの形だけで見分けるので、どの状態の再実行でも同じ結果になる
    if recordings.is_dir():
        for meeting_dir in sorted(p for p in recordings.iterdir() if p.is_dir()):
            for part in _legacy_parts(meeting_dir, staging / meeting_dir.name):
                target = staging / meeting_dir.name / part.name
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(part), str(target))
            if meeting_dir.is_dir() and not any(meeting_dir.iterdir()):
                meeting_dir.rmdir()
    owners = {m["id"]: m["local_user_id"] for m in meetings}
    if staging.is_dir():
        for src in sorted(p for p in staging.iterdir() if p.is_dir()):
            _merge_tree(src, recordings / owners.get(src.name, LEGACY_OWNER) / src.name)
    # 記録のコミットより前に置く。コミットの前に落ちた再実行も、移し終えた階層を旧ディレクトリと取り違えない
    data_dir.mkdir(parents=True, exist_ok=True)
    done.touch()
    rows = conn.execute(
        "SELECT c.id, c.local_path, m.local_user_id FROM audio_chunks c JOIN meetings m ON m.id = c.meeting_id "
        "WHERE c.local_path LIKE 'recordings/%'").fetchall()
    moved = 0
    for r in rows:
        parts = r["local_path"].split("/")
        if len(parts) != 4:  # recordings/{meetingId}/{source}/{file} 以外は移行の対象外
            continue
        new_rel = f"recordings/{r['local_user_id']}/{parts[1]}/{parts[2]}/{parts[3]}"
        conn.execute("UPDATE audio_chunks SET local_path = ? WHERE id = ?", (new_rel, r["id"]))
        moved += 1
    return moved


def apply_phase3(db: Database, data_dir: Path) -> int:
    """未適用の 009〜012 を順に適用する。戻り値は適用数。"""
    applied = 0
    for version, ddl in PHASE3_SQL:
        with db.write_sync() as conn:
            if current_version(conn) >= version:
                continue
            _exec_multi(conn, ddl)
            conn.execute("INSERT INTO schema_version(version, applied_at) VALUES (?, ?)", (version, now_ms()))
            applied += 1
    with db.write_sync() as conn:
        if current_version(conn) < 12:
            _migrate_012_move_recordings(conn, data_dir)
            conn.execute("INSERT INTO schema_version(version, applied_at) VALUES (12, ?)", (now_ms(),))
            applied += 1
    # 012 の記録がコミットされてから片付ける。先に印を消すと、記録前に落ちた再実行が新しい階層を旧ディレクトリと取り違える
    staging = data_dir / MIGRATE_012_STAGING
    if staging.exists():
        (staging / ".staged").unlink(missing_ok=True)
        staging.rmdir()      # 統合で空になっている。残っていれば想定外なので OSError で止める
    return applied
```

010 で `foreign_keys = ON` のまま `DROP TABLE processing_jobs` を実行できるのは、`processing_jobs` が親テーブルではないためである。`INSERT ... SELECT *` は列順が Phase 2 §7 の DDL と同一であることに依存する（§3 の断定しない事項。§23.1 で検証）。`creation_seq` の使い終えた番号の最大（`sqlite_sequence`）は、行と一緒には写らない。番号の大きいジョブが消えていると、写した行の最大から振り直して前のジョブの番号を使い回し、画面が作り直したジョブを古い行とみなして捨てる（Phase 2 §21.4）ので、`DROP` の前に引き継ぐ（§23.2 `test_apply_phase3_does_not_reuse_job_sequence_numbers`）。

---

# 5. 設定 `config.py`（変更）

Phase 2 §5 に Phase 3 の設定値を追加した全文。

```python
# minutes_local/config.py
"""サーバー設定。既定値 → 環境変数 → settings テーブル の順で上書きする。Phase 3 で LAN / Live / 圧縮 / 言語の項目を追加。"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


def _default_data_dir_base() -> str | None:
    """default_data_dir の元にする環境変数の値（Path にする前の文字列）。macOS・未設定・空なら None。"""
    if sys.platform == "darwin":
        return None
    return os.environ.get("LOCALAPPDATA" if sys.platform.startswith("win") else "XDG_DATA_HOME") or None


def default_data_dir() -> Path:
    """OS 別の利用者データディレクトリ（Phase 1 §13）。クラウド同期対象になりやすい場所は避ける。"""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "minutes-local"
    base = _default_data_dir_base()
    if base:
        return Path(base) / "minutes-local"
    if sys.platform.startswith("win"):
        return Path.home() / "minutes-local"
    return Path.home() / ".local" / "share" / "minutes-local"


@dataclass(frozen=True)
class Thresholds:
    """基本設計 §11〜§13 のしきい値。固定仕様ではなく設定値。"""
    vad_threshold: float = 0.5
    vad_min_speech_ms: int = 250
    vad_min_voiced_ms: int = 500
    overlap_ms: int = 3000
    merge_window_ms: int = 3500
    merge_time_overlap_ratio: float = 0.5
    merge_text_similarity: float = 0.8
    merge_containment_min_ratio: float = 0.3
    merge_containment_max_ratio: float = 0.95
    confidence_dim_below: float = 0.4
    stt_timeout_factor_gpu: int = 10
    stt_timeout_factor_cpu: int = 60
    llm_connect_timeout_s: float = 10.0
    llm_read_timeout_s: float = 600.0
    llm_read_timeout_cpu_s: float = 1800.0   # GPU の無い区分（cpu_only）。基本設計 §12.2
    llm_ctx_fill_ratio: float = 0.6
    # Phase 3：話者分離の待ち時間の上限（handle_diarize）。source ごとのタイムラインの長さ（間の無音を含む）の合計 × 係数（Provider の実行デバイスで選ぶ）、下限 diarize_timeout_min_s。
    # 係数は §24 の実機確認で 60 分・2 source の所要時間を測って見直す（それまでは大きめに取り、正常な分離を断たない）
    diarize_timeout_factor_gpu: float = 1.0
    diarize_timeout_factor_cpu: float = 5.0
    diarize_timeout_min_s: float = 600.0
    # Phase 3
    language_min_prob: float = 0.6          # これ未満は会議の主言語にフォールバック
    language_dominant_ratio: float = 0.6    # これ以上なら主言語で要約
    echo_time_overlap_ratio: float = 0.5
    echo_text_similarity: float = 0.8
    live_degraded_after_s: int = 90
    live_stopped_after_s: int = 300


# Runner の本数（max_concurrent_stt）の上限。音声の読み取りの枠（jobs.handlers.CHUNK_READ_MAX_WORKERS = 8）より小さくする。
# 普段同時に読むのは Runner の数までなので、全 Runner が読んでいても、止まった読み取りが占める分の枠が残る。
# 既定の選定（hw.tiers.max_concurrent_stt）は 2 まで。settings テーブルの 1〜上限の外の値は with_overrides が捨てる。
# Live STT の読み取りの枠（jobs.handlers.LIVE_READ_MAX_WORKERS）はこの値と同じ（全 Runner が Live を読んでも枠不足にしない）
MAX_CONCURRENT_STT_LIMIT = 4


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=default_data_dir)
    bind_host: str = "127.0.0.1"
    port: int = 43117
    ollama_base_url: str = "http://127.0.0.1:11434"
    language: str = "ja"              # "ja" | "en" | "auto"
    stt_model: str | None = None      # None = ハードウェア検出の推奨
    llm_model: str | None = None
    max_concurrent_stt: int | None = None
    live_stt_enabled: bool = False    # Phase 3 §2.1（gpu_small / cpu_only は bootstrap が既定 False を保つ）
    vad_sampling_ratio: float = 0.0   # §13.2 無音 Chunk のサンプリング STT（既定オフ）
    web_dir: Path | None = None       # ブラウザアプリのビルド出力（index.html を含む）。None なら配信しない（Phase 2 §21.1）
    # Phase 3
    summary_language: str = "ja"      # 混在会議の要約言語
    diarization_enabled: bool = True  # Provider があれば有効
    compress_after_days: int = 7
    backup_generations: int = 7
    tls_enabled: bool = False
    thresholds: Thresholds = field(default_factory=Thresholds)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "minutes.sqlite"

    @property
    def recordings_dir(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def token_path(self) -> Path:
        return self.data_dir / "token"

    @property
    def tmp_dir(self) -> Path:
        """処理中だけ使う一時ファイル（話者分離に渡す WAV）。serve が起動時に空にする（§22）。"""
        return self.data_dir / "tmp"

    @property
    def tls_cert_path(self) -> Path:
        return self.data_dir / "tls" / "cert.pem"

    @property
    def tls_key_path(self) -> Path:
        return self.data_dir / "tls" / "key.pem"

    def with_overrides(self, values: dict[str, Any]) -> "Settings":
        """settings テーブルの値で上書きする。未知キーは無視し、型が合わないもの・範囲外か真偽値の max_concurrent_stt は捨てる。"""
        allowed = {
            "language": str, "stt_model": (str, type(None)), "llm_model": (str, type(None)),
            "max_concurrent_stt": (int, type(None)), "live_stt_enabled": bool,
            "vad_sampling_ratio": float, "ollama_base_url": str,
            "summary_language": str, "diarization_enabled": bool, "compress_after_days": int, "backup_generations": int,
        }
        kwargs: dict[str, Any] = {}
        for key, expected in allowed.items():
            if key in values and isinstance(values[key], expected) and not (expected is float and isinstance(values[key], bool)):
                kwargs[key] = values[key]
        # 範囲外の Runner の本数は捨てる（MAX_CONCURRENT_STT_LIMIT。0・負は Runner が無くなり、上限超えは読み取りの枠を使い切る）。
        # bool は int の派生型で上の isinstance を通るので、範囲を見る前に捨てる（True を 1 本として受け付けない）
        concurrent = kwargs.get("max_concurrent_stt")
        if isinstance(concurrent, bool) or (isinstance(concurrent, int) and not 1 <= concurrent <= MAX_CONCURRENT_STT_LIMIT):
            del kwargs["max_concurrent_stt"]
        return replace(self, **kwargs)


# ネットワーク上の場所（UNC パス「\\host\share」「//host/share」・拡張長の「\\?\UNC\…」、URL「scheme://」）。
# 拡張長・デバイスの名前空間のローカルのドライブ（「\\?\C:\…」「\\.\C:\…」）は除く。
# URL の scheme は 2 文字以上に限る（1 文字にすると Windows のドライブ文字の「C://minutes」を URL とみなして拒否する。1 文字の scheme は登録されていない）
_NETWORK_DATA_DIR = re.compile(r"^(?:[\\/]{2}(?![?.][\\/][A-Za-z]:)|[A-Za-z][A-Za-z0-9+.-]+://)")


class NetworkDataDirError(ValueError):
    """データディレクトリ（MINUTES_DATA_DIR、無ければ既定）がネットワーク上の場所を指している。"""


def settings_from_env(base: Settings | None = None) -> Settings:
    """環境変数で上書きする。使うデータディレクトリがネットワーク上の場所なら NetworkDataDirError（どのコマンドも起動しない）。

    データディレクトリを作る・開く（mkdir・SQLite）と、Windows の ACL の設定（build_context の restrict_to_current_user が
    icacls に渡す）が、UNC パスなら SMB で外へ接続する（設計書 §4.4 Zero External Data Egress）。build_context より前のここで拒否する。
    MINUTES_DATA_DIR が無いときの既定（default_data_dir。Windows の LOCALAPPDATA・XDG_DATA_HOME から作る）も同じく確かめる
    （リダイレクトされたプロファイルなどで UNC パスになる）。MINUTES_DATA_DIR も既定の元の環境変数も Path にする前の文字列で確かめる
    （POSIX の Path は「smb://host」の「//」を 1 つに縮め、URL の形を見分けられなくなる）。
    ネットワークドライブに割り当てたドライブ文字（「Z:\」）は文字列から見分けられないので対象外
    """
    s = base or Settings()
    data_dir = os.environ.get("MINUTES_DATA_DIR")
    port = os.environ.get("MINUTES_PORT")
    kwargs: dict[str, Any] = {}
    if data_dir:
        if _NETWORK_DATA_DIR.match(data_dir):
            raise NetworkDataDirError(f"MINUTES_DATA_DIR must be a local path, not a network location: {data_dir!r}")
        kwargs["data_dir"] = Path(data_dir)
    else:
        # 既定のままなら、元の環境変数を Path にする前の文字列でも確かめる（XDG_DATA_HOME=smb://host/share は Path で smb:/host/… になる）
        raw = _default_data_dir_base() if s.data_dir == default_data_dir() else None
        shown = raw if raw is not None and _NETWORK_DATA_DIR.match(raw) else str(s.data_dir)
        if _NETWORK_DATA_DIR.match(shown):
            raise NetworkDataDirError(f"the default data directory must be a local path, not a network location: {shown!r}. Set MINUTES_DATA_DIR to a local path")
    if port and port.isdigit():
        kwargs["port"] = int(port)
    web_dir = os.environ.get("MINUTES_WEB_DIR")
    if web_dir:
        kwargs["web_dir"] = Path(web_dir)
    return replace(s, **kwargs)
```

---

# 6. モデル `db/models.py`（変更）と `db/repo_phase3.py`（新規）

```python
# minutes_local/db/models.py
"""SQLite 行に対応する pydantic モデル。Phase 3 でジョブ種別・列・テーブルを追加。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Source = Literal["mic", "system"]
MeetingStatus = Literal[
    "created", "recording", "finalizing", "finalized",
    "transcribing", "transcribed", "summarizing", "completed", "failed",
]
SttStatus = Literal["pending", "queued", "processing", "completed", "skipped", "failed"]
JobType = Literal[
    "vad_chunk", "transcribe_chunk", "merge_transcript", "synthesize_minutes",
    "live_transcribe_chunk", "diarize_meeting", "compress_chunk",
]
JobStatus = Literal["pending", "leased", "processing", "retrying", "completed", "failed", "cancelled"]
ErrorClass = Literal[
    "OOM", "MODEL_MISSING", "INVALID_AUDIO", "PROVIDER_UNREACHABLE",
    "SCHEMA_VALIDATION", "BUSINESS_VALIDATION", "TIMEOUT", "INTERNAL",
]
Codec = Literal["wav", "flac", "fake"]
LiveState = Literal["DISABLED", "STARTING", "RUNNING", "DEGRADED", "STOPPED"]

JOB_PRIORITY: dict[str, int] = {
    "vad_chunk": 50, "live_transcribe_chunk": 80, "transcribe_chunk": 100, "diarize_meeting": 150,
    "merge_transcript": 200, "synthesize_minutes": 300, "compress_chunk": 400,
}


class Meeting(BaseModel):
    id: str
    local_user_id: str = "local"
    title: str
    status: MeetingStatus
    session_start_epoch_ms: int
    native_sample_rate: int
    consent_confirmed_at: int
    ended_at: int | None = None
    total_audio_frames: int | None = None
    stop_reason: Literal["manual", "mic_ended"] | None = None
    stop_detected_at: int | None = None
    transcript_version: int = 0
    stt_model_used: str | None = None
    llm_model_used: str | None = None
    created_at: int
    updated_at: int
    generation: str = ""     # 行ごとの乱数（repo.insert_meeting が振る）。同じ ID で作り直した会議を見分ける
    # Phase 3
    language_ratio_json: str | None = None
    live_stt_enabled: bool = False
    summary_language: str | None = None


class AudioChunk(BaseModel):
    id: str
    meeting_id: str
    source: Source
    sequence_no: int
    start_offset_ms: int
    end_offset_ms: int
    duration_ms: int
    sample_count: int
    local_path: str
    size_bytes: int
    sha256: str
    vad_score: float = 0.0
    has_voice: bool = True
    vad_source: Literal["browser_rms", "server_silero"] = "browser_rms"
    server_vad_score: float | None = None
    save_status: Literal["registered", "verified", "missing"] = "registered"
    stt_status: SttStatus = "pending"
    created_at: int
    # Phase 3
    codec: Codec = "wav"
    sha256_flac: str | None = None


class Job(BaseModel):
    creation_seq: int        # 作った順の番号（DB が振る）。作り直したジョブの番号は、消した前のジョブより必ず大きい
    id: str
    meeting_id: str
    chunk_id: str | None
    job_type: JobType
    status: JobStatus
    priority: int
    attempts: int
    max_attempts: int
    lease_until: int | None = None
    lease_owner: str | None = None
    next_run_at: int = 0
    model_name: str | None = None
    error_class: ErrorClass | None = None
    last_error: str | None = None
    duration_ms: int | None = None
    created_at: int
    updated_at: int


class Segment(BaseModel):
    id: str
    meeting_id: str
    chunk_id: str
    source: Source
    segment_index: int
    start_ms: int
    end_ms: int
    text: str
    normalized_text: str | None = None
    language: str | None = None
    confidence: float | None = None
    no_speech_prob: float | None = None
    merged_version: int | None = None
    merge_reason: str | None = None
    speaker_id: str | None = None
    speaker_confidence: float | None = None
    created_at: int


class SummaryVersion(BaseModel):
    id: str
    meeting_id: str
    version: int
    transcript_version: int
    model_name: str
    prompt_version: str
    result_json: str
    raw_response_json: str | None = None
    validation_json: str
    generated_at: int


class Notes(BaseModel):
    meeting_id: str
    blocknote_json: str
    revision: int
    last_applied_summary_version: int | None = None
    updated_at: int


class Speaker(BaseModel):
    meeting_id: str
    label: str
    name: str | None = None
    updated_at: int


class User(BaseModel):
    id: str
    name: str
    token_hash: str
    created_at: int
```

```python
# minutes_local/db/repo_phase3.py
"""Phase 3 で追加するクエリ。Phase 2 の repo.py は変更しない。"""
from __future__ import annotations

import json
import sqlite3

from .connection import now_ms
from .models import Job, Meeting, Segment, Speaker
from .repo import _row, merge_blocked_sql


# ---- 利用者スコープ ----

def list_meetings_for_user(conn: sqlite3.Connection, user_id: str) -> list[Meeting]:
    rows = conn.execute("SELECT * FROM meetings WHERE local_user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()
    return [_row(Meeting, r) for r in rows]


def meeting_owner(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    row = conn.execute("SELECT local_user_id FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    return None if row is None else str(row["local_user_id"])


def job_owner(conn: sqlite3.Connection, job_id: str) -> str | None:
    row = conn.execute(
        "SELECT m.local_user_id AS u FROM processing_jobs j JOIN meetings m ON m.id = j.meeting_id WHERE j.id = ?", (job_id,)
    ).fetchone()
    return None if row is None else str(row["u"])


# ---- 公平 lease（§2.5） ----

def has_ready_job(conn: sqlite3.Connection, job_type: str, now: int) -> bool:
    """job_type のジョブが lease できる状態で待っているか（pending / retrying で next_run_at が過ぎた。lease_job_fair と同じ条件）。"""
    row = conn.execute(
        "SELECT 1 FROM processing_jobs WHERE job_type = ? AND status IN ('pending','retrying') AND next_run_at <= ? LIMIT 1",
        (job_type, now),
    ).fetchone()
    return row is not None


def lease_job_fair(conn: sqlite3.Connection, owner: str, allowed_types: list[str], now: int,
                   lease_ms: int = 300_000) -> Job | None:
    """利用者ごとの実行中ジョブ数が少ない利用者を優先する。単一利用者では Phase 2 の lease_job と同じ順序になる。
    要約を、会議が transcribing の間（STT の再実行の途中で再生成を受け付けたとき）は取らないのも、merge を、終わっていない Chunk がある間は取らないのも
    同じ（Phase 2 §8 lease_job）。"""
    if not allowed_types:
        return None
    ph = ",".join("?" for _ in allowed_types)
    row = conn.execute(
        f"""UPDATE processing_jobs
            SET status = 'leased', lease_until = ?, lease_owner = ?, attempts = attempts + 1, updated_at = MAX(updated_at + 1, ?),
                input_transcript_version = NULL, attempt_stt_model = NULL
            WHERE id = (
              SELECT j.id FROM processing_jobs j
              JOIN meetings m ON m.id = j.meeting_id
              LEFT JOIN (
                SELECT m2.local_user_id AS uid, COUNT(*) AS running
                FROM processing_jobs j2 JOIN meetings m2 ON m2.id = j2.meeting_id
                WHERE j2.status IN ('leased','processing') GROUP BY m2.local_user_id
              ) r ON r.uid = m.local_user_id
              WHERE j.status IN ('pending','retrying') AND j.next_run_at <= ? AND j.job_type IN ({ph})
                AND NOT (j.job_type = 'synthesize_minutes' AND m.status = 'transcribing')
                AND NOT (j.job_type = 'merge_transcript' AND {merge_blocked_sql('j')})
              ORDER BY COALESCE(r.running, 0) ASC, j.priority ASC, j.created_at ASC LIMIT 1
            )
            RETURNING *""",
        (now + lease_ms, owner, now, now, *allowed_types),
    ).fetchone()
    return _row(Job, row)


# ---- 話者 ----

def list_speakers(conn: sqlite3.Connection, meeting_id: str) -> list[Speaker]:
    rows = conn.execute("SELECT * FROM meeting_speakers WHERE meeting_id = ? ORDER BY label", (meeting_id,)).fetchall()
    return [_row(Speaker, r) for r in rows]


def upsert_speaker(conn: sqlite3.Connection, meeting_id: str, label: str, name: str | None) -> None:
    conn.execute(
        "INSERT INTO meeting_speakers (meeting_id, label, name, updated_at) VALUES (?,?,?,?) "
        "ON CONFLICT(meeting_id, label) DO UPDATE SET name = excluded.name, updated_at = excluded.updated_at",
        (meeting_id, label, name, now_ms()),
    )


def set_segment_speaker(conn: sqlite3.Connection, segment_id: str, label: str | None, confidence: float | None) -> None:
    """撮り直して入れ替え待ちの segments（Phase 2 staged_segments）にも付ける。入れ替えで話者を失わない。"""
    conn.execute("UPDATE transcript_segments SET speaker_id = ?, speaker_confidence = ? WHERE id = ?", (label, confidence, segment_id))
    conn.execute("UPDATE staged_segments SET speaker_id = ?, speaker_confidence = ? WHERE id = ?", (label, confidence, segment_id))


def staged_segments_of_meeting(conn: sqlite3.Connection, meeting_id: str) -> list[Segment]:
    rows = conn.execute("SELECT * FROM staged_segments WHERE meeting_id = ? ORDER BY source, start_ms, segment_index", (meeting_id,)).fetchall()
    return [_row(Segment, r) for r in rows]


# ---- 言語 ----

def language_ratio(conn: sqlite3.Connection, meeting_id: str) -> dict[str, float]:
    """セグメントの時間加重比率（§2.3）。次の merge が公開する行で数える。

    撮り直しの入れ替え待ち（segment_replacements）がある Chunk は、公開中の行ではなく staged_segments の行を数える（空の入れ替えは 0）。
    やり直しを待っている Chunk（pipeline.BLOCKING_STT）の merge を通った行は、STT の再実行（pipeline.request_rerun_stt）が残した
    前の実行の結果なので数えない。公開中の行は閲覧用に残したまま、比率だけをやり直しの結果で作る。transcript_segments だけで
    数えると、再実行の最初の Chunk の完了が前の実行の比率に戻し（やり直しの結果は staged にある）、以後の確信度の低い Chunk が
    前の実行の主言語にフォールバックする。merge を通っていない行（Live の結果・初めての完了）は従来どおり数える。
    やり直しの STT に失敗した Chunk（failed）は待っていないので前の行を数える（除外（exclude-failed）すると前の行のまま merge する）。
    merge が除いた行（dup_of・echo_of。どの版にも載らない）は数えない。数えると、重なった Chunk の重複とエコーの言語を二重に数える。
    数えるのは merge を通っていない行（merge_reason が NULL）と、merge が残した行（'kept'）だけ。
    merge の後（入れ替え待ちが無く、全 Chunk が終わっている）は公開中の行の比率と同じ
    """
    rows = conn.execute(
        "SELECT language, SUM(end_ms - start_ms) AS d FROM ("
        " SELECT language, start_ms, end_ms FROM staged_segments WHERE meeting_id = ?"
        " UNION ALL"
        " SELECT s.language, s.start_ms, s.end_ms FROM transcript_segments s JOIN audio_chunks c ON c.id = s.chunk_id"
        " WHERE s.meeting_id = ?"
        " AND NOT EXISTS (SELECT 1 FROM segment_replacements r WHERE r.chunk_id = s.chunk_id)"
        " AND (s.merge_reason IS NULL OR s.merge_reason = 'kept')"   # merge が除いた行（dup_of・echo_of）は公開されない
        " AND NOT (s.merge_reason IS NOT NULL AND c.stt_status IN ('pending', 'queued', 'processing'))"   # pipeline.BLOCKING_STT
        ") WHERE language IS NOT NULL GROUP BY language",
        (meeting_id, meeting_id),
    ).fetchall()
    total = sum(float(r["d"]) for r in rows)
    if total <= 0:
        return {}
    return {str(r["language"]): round(float(r["d"]) / total, 4) for r in rows}


def save_language_ratio(conn: sqlite3.Connection, meeting_id: str, ratio: dict[str, float]) -> None:
    conn.execute("UPDATE meetings SET language_ratio_json = ?, updated_at = ? WHERE id = ?", (json.dumps(ratio), now_ms(), meeting_id))


def primary_language(ratio: dict[str, float]) -> tuple[str | None, float]:
    if not ratio:
        return None, 0.0
    lang = max(ratio, key=lambda k: ratio[k])
    return lang, ratio[lang]


# ---- Live ----

def requeue_running_job(conn: sqlite3.Connection, meeting_id: str, job_type: str) -> bool:
    """実行中（leased / processing）の会議単位のジョブを pending に戻す。戻したら True。

    lease_owner を消すので、実行中のワーカーは lease_is_current・finish_job・heartbeat_job のどれも通らず、結果を書かない
    （Phase 2 基本設計 §9.3 の fencing）。attempts は戻さない：次の lease で進み、同じ owner の文字列で lease し直しても
    旧ワーカーと区別できる。戻した実行も 1 回と数えるので、max_attempts はその分早く尽きる
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'pending', lease_owner = NULL, lease_until = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?) "
        "WHERE meeting_id = ? AND job_type = ? AND status IN ('leased','processing')",
        (now_ms(), meeting_id, job_type),
    )
    return cur.rowcount > 0


def segments_of_chunk(conn: sqlite3.Connection, chunk_id: str) -> list[Segment]:
    rows = conn.execute("SELECT * FROM transcript_segments WHERE chunk_id = ? ORDER BY segment_index", (chunk_id,)).fetchall()
    return [_row(Segment, r) for r in rows]


def live_segments_since(conn: sqlite3.Connection, meeting_id: str, since_created_at: int) -> list[Segment]:
    """since_created_at を**含む**境界で返す（クライアント側 §2.1・§3.2）。

    created_at は epoch ms で一意でも単調増加でもない。handle_live_transcribe は 1 チャンク分の
    セグメントを同じ now_ms() の値で書き込むため、同一ミリ秒に複数行が並ぶのは常態である。
    排他境界（created_at > ?）にすると、cursor と同じミリ秒に後から挿入された行が次回以降の
    検索条件から永久に外れる。境界ミリ秒の再送は受信側が id で重複排除する契約になっている。
    並びは (created_at, id) で決める。start_ms は一意でなく、同点時の順序が安定しない。
    """
    rows = conn.execute(
        "SELECT * FROM transcript_segments WHERE meeting_id = ? AND created_at >= ? ORDER BY created_at, id",
        (meeting_id, since_created_at),
    ).fetchall()
    return [_row(Segment, r) for r in rows]


def discard_meeting_job(conn: sqlite3.Connection, meeting_id: str, job_type: str) -> bool:
    """会議単位のジョブの行を状態を問わず消す。消したら True。

    実行中（leased / processing）の行を消すと、そのワーカーは lease_is_current・finish_job・heartbeat_job のどれも通らず、結果を書かない
    （requeue_running_job と同じ fencing）。pending に戻さないのは、戻すと消したかった条件（分離の作り直し）が済む前に lease されうるため。
    次の行は呼び出し側の規則（on_diarize_finished など）が作る
    """
    cur = conn.execute("DELETE FROM processing_jobs WHERE meeting_id = ? AND job_type = ?", (meeting_id, job_type))
    return cur.rowcount > 0


def oldest_open_job_age_ms(conn: sqlite3.Connection, meeting_id: str, job_type: str, now: int) -> int | None:
    row = conn.execute(
        "SELECT MIN(created_at) AS c FROM processing_jobs WHERE meeting_id = ? AND job_type = ? AND status IN ('pending','leased','processing','retrying')",
        (meeting_id, job_type),
    ).fetchone()
    if row is None or row["c"] is None:
        return None
    return now - int(row["c"])


# ---- 圧縮 ----

def chunks_to_compress(conn: sqlite3.Connection, completed_before: int) -> list[tuple[str, str]]:
    """(meeting_id, chunk_id)。completed かつ ended_at が閾値より前で codec='wav' の Chunk。"""
    rows = conn.execute(
        """SELECT c.meeting_id AS m, c.id AS c FROM audio_chunks c JOIN meetings mt ON mt.id = c.meeting_id
           WHERE mt.status = 'completed' AND mt.ended_at IS NOT NULL AND mt.ended_at < ? AND c.codec = 'wav' AND c.save_status != 'missing'""",
        (completed_before,),
    ).fetchall()
    return [(str(r["m"]), str(r["c"])) for r in rows]
```

---

# 7. 実行コンテキスト `jobs/context.py`（変更）

Phase 3 の Provider（話者分離・言語判定・コーデック）と LAN モードのフラグを追加した全文。

```python
# minutes_local/jobs/context.py
"""ジョブハンドラと API が共有する依存。Phase 3 で diarization / language / codec / 利用者モードを追加。"""
from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass, field

from ..config import Settings
from ..db import repo
from ..db.connection import Database
from ..diarization.provider import DiarizationProvider
from ..hw.detect import Hardware
from ..hw.tiers import SttCandidate, Tier
from ..llm.provider import SummaryProvider
from ..storage.backup import Recovery
from ..storage.codec import AudioCodec
from ..stt.executor import STTExecutor
from ..stt.language import LanguageDetector
from ..storage.models_dir import ModelDownloads
from ..vad.provider import VADProvider
from .events import EventBroker

# 同時に走らせる話者分離（DiarizationProvider.diarize）の上限。1 回の分離は全 Chunk の PCM（60 分で 1 source あたり約 115 MB、
# WAV 化でその倍。上限は 1 source 4 時間 = 約 461 MB）とモデルを同じプロセスに載せる（§3 の表）。2 本分が載る余裕は確かめていない
# （§24 の実機確認で 60 分・2 source の最大メモリを測る）。上げるのは、その実測で 2 本分のピークがメモリに収まると確かめてから
MAX_CONCURRENT_DIARIZE = 1
STT_TYPES = ("transcribe_chunk", "live_transcribe_chunk")


@dataclass
class ModelSelection:
    tier: Tier
    stt: SttCandidate | None
    llm: str | None
    installed_stt: set[str]
    available_llm: list[str]
    ollama_reachable: bool
    max_concurrent_stt: int
    allow_concurrent_stt_and_llm: bool


@dataclass
class AppContext:
    settings: Settings
    db: Database
    hardware: Hardware
    models: ModelSelection
    stt: STTExecutor
    vad: VADProvider | None
    llm: SummaryProvider
    events: EventBroker = field(default_factory=lambda: EventBroker())
    downloads: ModelDownloads = field(default_factory=lambda: ModelDownloads())   # モデル取得の状態（§10.2）
    server_version: str = "0.3.0"
    # Phase 3
    diarization: DiarizationProvider | None = None
    language: LanguageDetector | None = None
    codec: AudioCodec | None = None
    multi_user: bool = False       # users テーブルが空でなければ True（起動時に決める。切り替えは再起動で反映。§2.5）
    tls_enabled: bool = False
    recovery: Recovery | None = None   # 起動時に壊れた DB を作り直したときの記録（§2.4）。正常な起動では None
    # 話者分離の実行枠（handle_diarize）。asyncio.to_thread のスレッドは止められないので、pending に戻した分離
    # （requeue_running_job）の次の試行は、旧い試行のスレッドが抜けて枠を返すまで待つ
    diarize_slots: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(MAX_CONCURRENT_DIARIZE))
    # 実行中の STT（ライブを含む）のハンドラの数（JobRunner._run_handler が数える）。STT の再実行（request_rerun_stt）が
    # ジョブの行を消しても推論は止まらないので、行が無くても抜けるまで分離を lease しない（JobRunner.allowed_types）
    stt_in_flight: int = 0
    # 実行中の要約のハンドラの数（同じく _run_handler が数える）。要約の途中で行が消えても（再実行・会議の削除・lease 切れの回収）、LLM の推論が
    # 終わるまで STT を lease しない（Phase 2 §13）
    summary_in_flight: int = 0
    # 実行中の要約が使っている LLM（handle_summary が出し入れする）。推論中に設定・モデルの画面で選定（models.llm）が変わっても、走っているのは前の LLM なので、
    # STT と重ねてよいかはこれも数えて決める（selection.may_overlap）
    llm_in_flight: list[str] = field(default_factory=list)
    # 時間切れで見放した分離のスレッドの数（handle_diarize の _abandon_until_done）。スレッドは止められないので枠（diarize_slots）は
    # 抜けるまで持ち続ける（次の分離は始めない）が、固まったスレッドが STT と要約まで止めないよう、その排他では走っていない扱いにする
    diarize_abandoned: int = 0

    @property
    def diarization_active(self) -> bool:
        return self.diarization is not None and self.settings.diarization_enabled


def count_running_stt(conn: sqlite3.Connection, ctx: AppContext) -> int:
    """実行中の STT の数（分離と重ねない判定。JobRunner.allowed_types と handle_diarize）。

    行に加えて実行中のハンドラ（ctx.stt_in_flight）も数える。STT の再実行（request_rerun_stt）が行を消した旧い試行は
    行に出ないが、推論が終わってハンドラが抜けるまで GPU を使う。行だけで判定すると、その推論と並んで分離を始める
    """
    return sum(repo.count_jobs(conn, None, t, ["leased", "processing"]) for t in STT_TYPES) + ctx.stt_in_flight


def is_diarizing(conn: sqlite3.Connection, ctx: AppContext) -> bool:
    """GPU を使っている分離があるか。時間切れで見放したスレッドだけが枠を埋めているなら数えない（JobRunner.allowed_types の diarize_live と同じ規則）。"""
    rows = repo.count_jobs(conn, None, "diarize_meeting", ["leased", "processing"])
    return rows > 0 or (ctx.diarize_slots.locked() and ctx.diarize_abandoned < MAX_CONCURRENT_DIARIZE)
```

---

# 8. ジョブ生成規則 `jobs/pipeline.py`（変更）

依存関係を `transcribe 完了 → diarize（任意）→ merge → summary` に変える。`ensure_merge_job` は `diarize` フラグを必須引数に取り、話者分離が有効なら `diarize_meeting` を先に生成する。`on_job_failed` も `diarize` を受け取る（使うのは、結果をコミットした後に `failed` になった VAD の後だけ。Phase 2 §14）。Phase 2 の Sweeper は話者分離が有効かを知らないので、`serve` が `ctx.diarization_active` を添えた後続処理を `sweep_once` / `run_forever` の `on_failed` に渡す（§22）。渡さないと、分離を飛ばして merge を作る。

```mermaid
flowchart LR
    F[POST /finalize] --> V[vad_chunk × N]
    V --> T[transcribe_chunk × N]
    T -->|全 chunk 終端| D{diarization_active?}
    D -->|yes| DI[diarize_meeting]
    D -->|no| M[merge_transcript]
    DI -->|completed / failed| M
    M --> S[synthesize_minutes]
    S --> C[completed]
    C -.->|N 日後・日次| CP[compress_chunk × N]
    L[PUT chunk 中 live_stt_enabled] -.-> LT[live_transcribe_chunk]
    LT -.->|segments 再利用| T
```

```python
# minutes_local/jobs/pipeline.py
"""ジョブ生成規則。Phase 3 で diarize と live を追加。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job
from ..hw.tiers import is_smaller_stt
from ..storage.files import sha256_file

BLOCKING_STT = ("pending", "queued", "processing")


def chunk_file_intact(data_dir: Path, chunk: AudioChunk) -> bool:
    """登録済み Chunk のファイルが存在し、WAV なら sha256 が登録時と一致するか（圧縮済みは存在だけを見る）。
    finalize と起動時の回収（Phase 2 の sweeper.resume_finalized）が同じ規則で照合する。"""
    path = data_dir / chunk.local_path
    # ファイルシステムのエラーは「欠損」として False（起動時の回収で起動ごと止めず、finalize を 500 にしない。Phase 2 §12）
    try:
        return path.is_file() and (chunk.codec != "wav" or sha256_file(path) == chunk.sha256)
    except OSError:
        return False


def missing_chunk_files(data_dir: Path, chunks: list[AudioChunk]) -> list[AudioChunk]:
    """ファイルが無くなっている（確かめられない）Chunk。内容は見ない（finalize が照合の後に、書き込みロックの中で使う。Phase 2 §12）。"""
    def present(chunk: AudioChunk) -> bool:
        try:
            return (data_dir / chunk.local_path).is_file()
        except OSError:
            return False
    return [c for c in chunks if not present(c)]


def on_finalized(conn: sqlite3.Connection, meeting_id: str, diarize: bool = False) -> int:
    """全 Chunk に vad_chunk を生成し、meeting を transcribing にする。戻り値は新規ジョブ数。"""
    created = 0
    for chunk in repo.list_chunks(conn, meeting_id):
        if repo.insert_job(conn, meeting_id, "vad_chunk", chunk_id=chunk.id) is not None:
            created += 1
    repo.set_meeting_status(conn, meeting_id, "transcribing")
    if created == 0:
        # Chunk が 1 件もない会議（開始直後の停止など。Phase 1 のクライアントは 0 件でも確定する）は、
        # 完了を契機に merge を起こす vad ジョブがない。ここで判定しないと transcribing のまま止まる
        ensure_merge_job(conn, meeting_id, diarize)
    return created


def on_vad_completed(conn: sqlite3.Connection, chunk: AudioChunk, has_voice: bool, model_name: str | None,
                     diarize: bool) -> tuple[bool, str | None]:
    """戻り値は（結果を適用したか, 作った transcribe ジョブの id。呼び出し側がコミット後に流す）。適用するのは Chunk が pending のときだけ（再試行で適用済みの Chunk に来る。Phase 2 §12）。"""
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status != "pending":
        ensure_merge_job(conn, chunk.meeting_id, diarize)
        return False, None
    created: str | None = None
    if has_voice:
        repo.update_chunk(conn, chunk.id, stt_status="queued")
        created = repo.insert_job(conn, chunk.meeting_id, "transcribe_chunk", chunk_id=chunk.id, model_name=model_name)
    else:
        repo.update_chunk(conn, chunk.id, stt_status="skipped")
        if repo.has_merged_segments(conn, chunk.id):
            # STT の再実行で無音になった Chunk の前の行は、空の入れ替えで次の merge が消す。ensure_merge_job より先に置く（Phase 2 §12）
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
    ensure_merge_job(conn, chunk.meeting_id, diarize)
    return True, created


def on_transcribe_completed(conn: sqlite3.Connection, chunk: AudioChunk, diarize: bool) -> str | None:
    """戻り値は作ったジョブ（diarize_meeting か merge_transcript）の id（ensure_merge_job）。呼び出し側がコミット後にイベントを流す。"""
    current = repo.get_chunk(conn, chunk.id)
    first_completion = current is None or current.stt_status != "completed"
    repo.update_chunk(conn, chunk.id, stt_status="completed")
    if diarize and first_completion:
        # 話者分離の入力は、分離の開始時に completed だった Chunk（handle_diarize の targets）。後から初めて completed になった
        # Chunk（無音と判定した Chunk の手動 STT。transcribe_silent_chunk）の音声には話者区間が無い。
        # 撮り直し（前から completed）は前の segments の話者を引き継ぐので対象にしない（handle_transcribe の carried）
        # - 実行中（leased / processing）：pending に戻す。実行中のワーカーの結果は lease の検査で捨てられ（finish_job も通らず
        #   on_diarize_finished は呼ばれない）、次の lease がこの Chunk を含めて分離し直す。行は同じなので一意制約は保つ
        # - 終端（completed / failed / cancelled）：この Chunk より先に終わった分離。消して、下の ensure_merge_job に作り直させる
        #   （残すと ensure_merge_job は分離を済んだものとみなして merge へ進む）
        # - pending / retrying：まだ入力を読んでいないので何もしない
        repo_phase3.requeue_running_job(conn, chunk.meeting_id, "diarize_meeting")
        repo.delete_finished_job(conn, chunk.meeting_id, "diarize_meeting")
        # merge の行は状態を問わず消す。lease 済みの merge が書く前（handle_transcribe は実行中の merge を見て結果を staged に置く）だと、
        # その merge が作り直す分離より先に staged 行を昇格させ、話者の無い segments を公開する。完了まで行が残ると
        # on_diarize_finished も一意制約で merge を作れない。消せば実行中のワーカーは lease の検査で書かず、作り直した分離の完了が
        # merge を作る（on_diarize_finished）。pending に戻すと分離より先に lease されうる（repo_phase3.discard_meeting_job）
        repo_phase3.discard_meeting_job(conn, chunk.meeting_id, "merge_transcript")
    return ensure_merge_job(conn, chunk.meeting_id, diarize)


def on_transcribe_failed(conn: sqlite3.Connection, chunk: AudioChunk) -> None:
    """failed は merge をブロックする。利用者が retry か exclude_failed を選ぶまで待つ（v4.0 §97〜§98）。

    completed の Chunk は変えない。failed にすると書き込み済みの segments が gap になる（Phase 2 §14）。ハンドラは結果と同じ
    トランザクションでジョブも completed にする（repo.mark_job_committed）ので、結果を書いた試行はここに来ない。念のため残す
    言語比率は failed にした後で数え直して保存する（handle_transcribe の完了と同じ）。再実行でやり直しを待っていた Chunk の前の行は、
    failed になると数える行に戻る（repo_phase3.language_ratio）。保存しないと、次の完了か merge まで、残す前の行を除いた比率のままになる。
    再試行（retry_failed_job）で queued に戻すと、その行はまた数えない（再試行のトランザクションで保存し直す）
    """
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status == "completed":
        return
    repo.update_chunk(conn, chunk.id, stt_status="failed")
    repo_phase3.save_language_ratio(conn, chunk.meeting_id, repo_phase3.language_ratio(conn, chunk.meeting_id))


def on_job_failed(conn: sqlite3.Connection, job: Job, diarize: bool = False) -> str | None:
    """ジョブが failed で確定した後の後続処理。Runner（ハンドラの失敗）と Sweeper（lease 切れで回数切れ）が同じ規則を使う。

    戻り値は後続処理で作ったジョブの id（diarize_meeting の失敗で作った merge、入れ替え待ちの撮り直しを公開する merge、結果をコミットした後に
    failed になった VAD の後の分離か merge。作らなければ None）。Runner と Sweeper がコミット後に流す（完了時の後続ジョブと同じ。流さないと
    lease されるまで pending の行がイベントに出ない）。
    diarize は話者分離が有効か（ctx.diarization_active）。Runner と、serve が Sweeper に渡す後続処理（§22）が渡す。使うのは VAD の失敗だけ
    """
    if job.job_type == "transcribe_chunk":
        on_transcribe_failed(conn, job_of_chunk(conn, job))
    elif job.job_type == "synthesize_minutes":
        on_summary_failed(conn, job.meeting_id)
    elif job.job_type == "vad_chunk":
        # Chunk も会議も変えず、失敗したジョブの再試行を待つ（Phase 2 §12・§14 の表）。Chunk が pending のままなら何も作らない。
        # 結果をコミットした後に最後の試行の lease が切れたときは、最後の Chunk なら後に続ける完了が無いので、ここで分離か merge へ進む
        return ensure_merge_job(conn, job.meeting_id, diarize)
    elif job.job_type == "merge_transcript":
        return rerun_merge_for_staged(conn, job)
    elif job.job_type == "diarize_meeting":
        # 話者分離の失敗は transcript を止めない（§2.2）
        return on_diarize_finished(conn, job.meeting_id)
    # live_transcribe_chunk / compress_chunk の失敗は後続に影響しない
    return None


def retry_on_smaller_model(conn: sqlite3.Connection, job: Job, ran_with: str | None, next_run_at: int) -> Job | None:
    """回数切れで failed にした STT のジョブを、会議のモデルが使ったモデル（ran_with）より小さければ、そのモデルの再試行に戻す。

    戻り値は戻した行（戻さなければ None）。Runner（再試行できる失敗）と Sweeper（lease 切れ）が、on_job_failed の前に同じトランザクションで呼ぶ。
    会議のモデルは、最後の試行自身か並行したジョブの OOM で落ちる（Runner._downgrade_stt）。回数だけで failed にすると、会議が選んだモデルを
    一度も試さないまま、その Chunk が merge を止める（基本設計 §7.3）。戻すたびに使うモデルは必ず小さくなるので、モデルの段数を超えては続かない。
    試行回数は戻さない。attempts は旧ワーカーを見分ける番号でもあり（repo.lease_is_current）、戻すと次の試行の番号が、lease を失った試行と重なる。
    使ったモデルが分からなければ戻さない（行に model_name の無い手動 STT のジョブの、推論の前の失敗（音声の読み取りの打ち切りなど）と、
    モデルを控える前（repo.record_attempt_stt_model）の lease 切れ）
    """
    if job.job_type != "transcribe_chunk" or ran_with is None:
        return None
    meeting = repo.get_meeting(conn, job.meeting_id)
    if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, ran_with):
        return None
    conn.execute("UPDATE processing_jobs SET status = 'retrying', model_name = ?, next_run_at = ?, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND status = 'failed'",
                 (meeting.stt_model_used, next_run_at, now_ms(), job.id))
    return repo.get_job(conn, job.id)


def retry_failed_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """failed のジョブを待機に戻す（試行回数も戻す）。failed でなければ何もせず False。利用者の再試行と、録音の修復の後の再開が使う。"""
    if not repo.retry_job(conn, job_id):
        return False
    job = repo.get_job(conn, job_id)
    # queued に戻すのは transcribe だけ。vad の再試行で queued にすると、VAD の結果が適用済みの Chunk
    # （completed など）を戻してしまい、transcribe ジョブは既存なので作り直されず止まる（Phase 2 §14）
    # transcribe でも completed の Chunk は戻さない。queued にすると、再試行が失敗したとき on_transcribe_failed が completed を見られず
    # failed（書き込み済みの segments が gap）にする。再試行が成功すれば on_transcribe_completed が completed を書き直す
    if job is not None and job.chunk_id is not None and job.job_type == "transcribe_chunk":
        chunk = repo.get_chunk(conn, job.chunk_id)
        if chunk is not None and chunk.stt_status != "completed":
            repo.update_chunk(conn, job.chunk_id, stt_status="queued")
            # Phase 3：queued に戻した Chunk の前の行（STT の再実行が残した merge 済みの行）は、やり直しを待つ間は数えない
            # （repo_phase3.language_ratio）。failed の間はその行を数えた比率を保存している（§8 on_transcribe_failed）。
            # 同じトランザクションで保存し直さないと、再試行の STT が確信度の低いとき、前の実行の主言語にフォールバックする（§21 _run_stt）
            repo_phase3.save_language_ratio(conn, chunk.meeting_id, repo_phase3.language_ratio(conn, chunk.meeting_id))
    return True


def restart_unreadable_jobs(conn: sqlite3.Connection, chunk_id: str) -> list[str]:
    """録音が無事にあると確かめた Chunk の、録音を読めずに failed になった VAD・STT を待機に戻す。戻り値は戻したジョブの id。

    INVALID_AUDIO は再試行しない失敗なので、録音を書き戻すだけでは進まない。確定の再送も、確定済みの会議にはジョブを作らない。戻さないと、
    録音は直ったのに、利用者がジョブを再試行するまで merge が止まる。除外した STT（cancelled）は利用者の判断なので戻さない。
    ジョブの failed は Chunk の missing と同じトランザクションで記録してある（Phase 2 §8 mark_job_unreadable）ので、直後の再 PUT でも、試行が落ちた後でも見つかる。
    呼び出し側（Chunk の PUT）が、修復と同じトランザクションで呼び、コミット後にイベントを流す
    Live・圧縮・話者分離の失敗は会議を止めないので戻さない
    """
    rows = conn.execute(
        """SELECT id FROM processing_jobs WHERE chunk_id = ? AND job_type IN ('vad_chunk','transcribe_chunk')
           AND status = 'failed' AND error_class = 'INVALID_AUDIO'""", (chunk_id,)
    ).fetchall()
    return [r["id"] for r in rows if retry_failed_job(conn, r["id"])]


def rerun_merge_for_staged(conn: sqlite3.Connection, job: Job) -> str | None:
    """failed で確定した merge の後に、入れ替え待ちの撮り直しを公開する merge を作る（Phase 2 §12 rerun_merge_for_staged と同じ規則）。

    この merge が終わる前に置いた撮り直し（stage_replacement が控えた merge の id）があるときだけ作る（書き込みの前に落ち続ける merge を際限なく作り直さない）。
    作り直した行も回数切れになったら、自動では作り直さない（has_replacements_staged_during が一致しない）。入れ替え待ちは staged に
    残り、transcript は前の版のまま待つ（受け入れた遅れ。失われはしない）。公開するのは、利用者による failed の merge の再試行か、後の
    撮り直し・手動 STT の完了が作る merge（どちらも控えた id を問わず、会議の入れ替え待ちをすべて入れ替える。promote_replacements）。
    作り直した merge の実行中に置いた撮り直しはその行の id を控えるので、もう 1 度だけ作り直す。
    作るのは merge で、分離はやり直さない（Runner が merge の完了で作り直す merge と同じ。分離は終端なので ensure_merge_job も merge を作る）。
    分離の有効・無効（Runner の diarization_active）はここでは持たない（Sweeper からも呼ばれる）ので、on_diarize_finished と同じく
    全 Chunk が終端のときだけ merge を直接作る。分離が終わっていなければ（作り直した分離が待っている・実行中）作らない
    （その分離の完了が on_diarize_finished で merge を作る。先に merge を作ると話者の無い segments を公開する）。
    既知の差：Runner の完了処理（ensure_merge_job）は、分離の行が無く分離が有効なら分離から作るが、ここは merge を作る
    （merge の後に分離を有効にした会議で、撮り直しの公開に分離を挟まない）
    """
    if not repo.has_replacements_staged_during(conn, job.meeting_id, job.id):
        return None
    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
    if not _all_chunks_terminal(conn, job.meeting_id):
        return None
    if repo.count_jobs(conn, job.meeting_id, "diarize_meeting", ["pending", "leased", "processing", "retrying"]) > 0:
        return None
    return repo.insert_job(conn, job.meeting_id, "merge_transcript")


def _all_chunks_terminal(conn: sqlite3.Connection, meeting_id: str) -> bool:
    counts = repo.count_chunks_by_stt(conn, meeting_id)
    if any(counts[s] > 0 for s in BLOCKING_STT):
        return False
    if repo.count_jobs(conn, meeting_id, "vad_chunk", ["pending", "leased", "processing", "retrying"]) > 0:
        return False
    # 未承認の failed transcribe ジョブがあれば待つ
    if repo.count_jobs(conn, meeting_id, "transcribe_chunk", ["failed"]) > 0:
        return False
    return True


def ensure_merge_job(conn: sqlite3.Connection, meeting_id: str, diarize: bool) -> str | None:
    """全 Chunk が終端なら、話者分離が有効なら diarize_meeting、無効なら merge_transcript を生成する。

    戻り値は作ったジョブの id（作らなかった・既存なら None）。呼び出し側がコミット後にイベントを流すのに使う。
    """
    if not _all_chunks_terminal(conn, meeting_id):
        return None
    if diarize:
        # diarize が既に終端（completed/failed/cancelled）なら merge へ
        if repo.count_jobs(conn, meeting_id, "diarize_meeting", ["completed", "failed", "cancelled"]) > 0:
            return repo.insert_job(conn, meeting_id, "merge_transcript")
        return repo.insert_job(conn, meeting_id, "diarize_meeting")
    return repo.insert_job(conn, meeting_id, "merge_transcript")


def on_diarize_finished(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """成功・失敗いずれでも merge へ進む（分離失敗は transcript を止めない）。戻り値は作った merge ジョブの id。

    ensure_merge_job と同じく、全 Chunk が終端になるまで merge を作らない。分離の実行中に手動 STT（transcribe_silent_chunk）で
    queued に戻った Chunk があると、その STT より先に merge が走り、拾い直した segments が話者の無いまま公開される。
    その Chunk が completed になると on_transcribe_completed がこの行を消し、ensure_merge_job が分離から作り直す
    """
    if not _all_chunks_terminal(conn, meeting_id):
        return None
    return repo.insert_job(conn, meeting_id, "merge_transcript")


def exclude_failed(conn: sqlite3.Connection, meeting_id: str, diarize: bool = False) -> tuple[list[str], str | None]:
    """failed の transcribe ジョブを cancelled にし、merge（分離が有効なら分離）を進める。戻り値は（除外したジョブの id, 作ったジョブの id。
    作らなければ None）。呼び出し側がコミット後にイベントを流す（Phase 2 §12 と同じ）。"""
    rows = conn.execute(
        "SELECT id FROM processing_jobs WHERE meeting_id = ? AND job_type = 'transcribe_chunk' AND status = 'failed'",
        (meeting_id,),
    ).fetchall()
    for r in rows:
        # updated_at も進める。画面は updated_at の古い行を捨てる
        conn.execute("UPDATE processing_jobs SET status = 'cancelled', updated_at = MAX(updated_at + 1, ?) WHERE id = ?", (now_ms(), r["id"]))
    return [r["id"] for r in rows], ensure_merge_job(conn, meeting_id, diarize)


def on_merge_completed(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """基本設計 §12.1：transcribed にし、summary ジョブを生成（INSERT OR IGNORE）。戻り値は作った要約ジョブの id（既存なら None）。
    呼び出し側がコミット後にイベントを流す。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")
    return repo.insert_job(conn, meeting_id, "synthesize_minutes")


def on_summary_started(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "summarizing")


def on_summary_completed(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "completed")


def on_summary_deferred(conn: sqlite3.Connection, meeting_id: str) -> None:
    """要約が retrying に戻った：transcribed に戻し、transcript の閲覧を妨げない。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")


def on_summary_failed(conn: sqlite3.Connection, meeting_id: str) -> None:
    """transcript は残る（Invariant 2）。meeting は failed だが transcribed 版の閲覧は可能。

    completed の会議は変えない（要約をコミット済み）。handle_summary は要約と同じトランザクションでジョブも completed にする
    （repo.mark_job_committed）ので、finish_job の前に lease が切れても Sweeper は回収せず、ここには来ない。念のため残す（Phase 2 §14）。
    """
    current = repo.get_meeting(conn, meeting_id)
    if current is not None and current.status == "completed":
        return
    repo.set_meeting_status(conn, meeting_id, "failed")


def request_regenerate_summary(conn: sqlite3.Connection, meeting_id: str) -> bool:
    """要約ジョブを待機に戻す（無ければ作る）。要約が実行中なら何もせず False。

    実行中の行を待機に戻しても、LLM の推論は止まらない。行だけを見る排他（Runner.allowed_types）が外れ、推論の途中で STT が始まり、
    同じ会議の要約も二重に走る
    """
    if repo.count_jobs(conn, meeting_id, "synthesize_minutes", ["leased", "processing"]) > 0:
        return False
    repo.reset_job_for_rerun(conn, meeting_id, "synthesize_minutes")
    repo.insert_job(conn, meeting_id, "synthesize_minutes")
    return True


def request_rerun_stt(conn: sqlite3.Connection, meeting_id: str, stt_model: str | None) -> int:
    """STT 再実行：chunk を pending に戻し、vad からやり直す（基本設計 §10.5）。

    公開中の segments と話者の名前（meeting_speakers）は消さない（Phase 2 §12 request_rerun_stt）。やり直しの結果は staged に置いて
    merge で入れ替え、前の行の話者を引き継ぐ（§21 handle_transcribe の carried）。分離が有効なら、その後の分離は話者の付いた行を
    変えず、話者の無い行だけに前のラベルへ合わせて付ける（handle_diarize の作り直しの経路）。利用者が付けた名前はそのまま使える。
    入れ替えで消えた segments を引用している要約は書き換えない（Phase 2 基本設計 §12.7「transcript が進んだ後の引用」）。
    """
    # ジョブは行ごと消す。実行中のハンドラは lease の検査（行がない）で結果を書けなくなる（§8 lease_is_current）
    conn.execute("DELETE FROM processing_jobs WHERE meeting_id = ?", (meeting_id,))
    # まだ merge されていない撮り直しの結果も捨てる（Phase 2 §12 request_rerun_stt）
    conn.execute("DELETE FROM segment_replacements WHERE meeting_id = ?", (meeting_id,))
    # merge を通っていない行（Live の結果・merge 前の再実行・merge 待ちの手動 STT の結果）はどの版にも載っていないので捨てる
    # （Phase 2 §12 request_rerun_stt）。残すと handle_transcribe が Live の結果として再利用し、やり直しにならない（選んだモデルも使わない）
    conn.execute("DELETE FROM transcript_segments WHERE meeting_id = ? AND merge_reason IS NULL", (meeting_id,))
    for chunk in repo.list_chunks(conn, meeting_id):
        repo.update_chunk(conn, chunk.id, stt_status="pending")
    # 言語比率は空に戻し、やり直しの結果から数え直す（公開中の前の行は数えない。repo_phase3.language_ratio）
    repo.update_meeting(conn, meeting_id, stt_model_used=stt_model, status="transcribing", language_ratio_json=None)
    return on_finalized(conn, meeting_id)


def job_of_chunk(conn: sqlite3.Connection, job: Job) -> AudioChunk:
    if job.chunk_id is None:
        raise ValueError(f"job {job.id} has no chunk")
    chunk = repo.get_chunk(conn, job.chunk_id)
    if chunk is None:
        raise ValueError(f"chunk {job.chunk_id} not found")
    return chunk
```

---

# 9. Runner `jobs/runner.py`（変更）

変更点：(1) 公平 lease（`repo_phase3.lease_job_fair`。会議が `transcribing` の間は要約を取らないのと、終わっていない Chunk がある間は merge を取らないのは Phase 2 §8 と同じ）、(2) `allowed_types` に Phase 3 のジョブ種別、(3) `diarize_meeting` と STT は GPU で重ねない（双方向の排他。分離は STT の実行中に lease せず、STT（ライブを含む）は分離の実行中に lease しない。合算の VRAM を実測していないため。§3）。分離の実行中は、行（`leased` / `processing`）に加えて実行枠（`ctx.diarize_slots`）が埋まっていることでも判定する（pending に戻した分離の旧い試行のスレッドは行に出ない。行がある間も枠が埋まっている間も、次の分離を lease しない。lease した分離が枠を取る前に、別の Runner が次の分離を lease して枠を待たないため）。STT の実行中は、行に加えて実行中のハンドラの数（`ctx.stt_in_flight`。`_run_handler` が数える）でも判定する（STT の再実行 `request_rerun_stt` が行を消しても、旧い試行の推論はハンドラが抜けるまで GPU を使う）、(4) `diarize_meeting` の失敗時に merge へ進む、(5) 完了後と失敗後のフックが `diarize` フラグを渡す、(6) lease できる分離が待っている間は新しい STT（ライブを含む）を lease せず、実行中の STT が抜けたら次の 1 件を分離だけに予約する（`repo_phase3.has_ready_job`。STT は分離より優先度が高く、ライブ STT が絶えず届くと実行中の STT が 0 にならず分離が飢える。予約しないと、優先度の高い `vad_chunk`（50）が絶えず届く間（公平 lease で別の利用者のジョブが先に来る場合も）分離（150）が lease されない。待つ分離が無くなれば優先度の順に戻る。再試行の待ち時間中の分離と、枠が埋まっていて始められない分離は数えない）。分離の待ちの上限は実行中の STT が抜けるまで（STT の時間切れ）と空いた Runner の次の lease、STT の待ちの上限は待っている分離ごとに分離の時間切れ（§21 `_diarize_timeout_s`。時間切れの後は見放したスレッドを STT の排他で数えない）、(7) 見放したスレッドが枠を埋めている間は、待っている分離を 1 件ずつ lease し、その場で `TIMEOUT` の `failed` にして merge へ進める（STT の実行中でも lease する。§21 `_acquire_diarize_slot`）、(8) STT と要約の双方向の排他（Phase 2 §13）はライブ STT にも掛ける（重ねない設定では、要約の実行中は新しいライブ STT も lease しない。要約の時間だけライブの表示が遅れる）。重ねてよいかを、実行中・これから lease するジョブが実際に読む STT モデルで決めるのも Phase 2 と同じで、ライブ STT のジョブも数える（`repo.active_stt_models(conn, now, STT_TYPES)`）。行が消えた試行の推論も、STT（`ctx.stt_in_flight`）と要約（`ctx.summary_in_flight`）の両方で終わるまで数えるのも Phase 2 と同じ。重ねない要約の前に待機中の STT のワーカーのモデルを手放すのも Phase 2 と同じ（`_release_idle_stt_models`）で、走っているかの判定にはライブ STT と `ctx.stt_in_flight` も数える。要約の実行中に分離を始めることは止めていない（分離の実行中に要約は始めない。既知の制限。PROGRESS「次の作業」）。

```python
# minutes_local/jobs/runner.py
"""lease 取得 → ハンドラ実行 → 完了/retry/failed の記録。Phase 3 で公平 lease と新ジョブ種別に対応。"""
from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..db.models import Job
from ..hw.tiers import STT_DOWNGRADE_ORDER, downgrade_stt, is_smaller_stt
from . import pipeline
from .context import MAX_CONCURRENT_DIARIZE, STT_TYPES, AppContext, count_running_stt
from .events import jobs_event
from .retry import JobError, RetryDecision, backoff_ms, decide, normalize_exception
from .selection import may_overlap

log = logging.getLogger(__name__)

Handler = Callable[[AppContext, Job], Awaitable[str | None]]
"""ハンドラは成功時に None（または使用モデル名）を返し、失敗時に JobError を送出する。"""

JobEvent = tuple[str, dict[str, Any]]
"""流すイベント（会議 ID, イベント）。書き込みトランザクションの中で組み立て、コミットの後に流す（JobRunner._job_events）。"""

HEARTBEAT_INTERVAL_S = 60.0
LEASE_MS = 300_000
GPU_HEAVY = ("transcribe_chunk", "live_transcribe_chunk", "diarize_meeting")


class JobRunner:
    def __init__(self, ctx: AppContext, handlers: dict[str, Handler], worker_index: int = 0) -> None:
        self.ctx = ctx
        self.handlers = handlers
        self.owner = f"{os.getpid()}:{worker_index}"
        self._stop = asyncio.Event()

    # ---- 排他規則（基本設計 §5.2） ----

    def allowed_types(self) -> list[str]:
        types = ["vad_chunk", "merge_transcript", "compress_chunk"]
        with self.ctx.db.read() as conn:
            stt_running = count_running_stt(conn, self.ctx)
            summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + self.ctx.summary_in_flight
            diarize_rows = repo.count_jobs(conn, None, "diarize_meeting", ["leased", "processing"])
            # lease できる状態で待っている分離。再試行の待ち時間中（next_run_at が先）は数えない（待つ間に STT を止めない）
            diarize_ready = repo_phase3.has_ready_job(conn, "diarize_meeting", now_ms())
            # 要約と重ねてよいかは、選定中のモデルではなく、実行中・これから lease する STT（ライブを含む）が実際に読むモデルで決める（Phase 2 §13）
            overlap = may_overlap(self.ctx, repo.active_stt_models(conn, now_ms(), STT_TYPES))
        # 実行枠（ctx.diarize_slots）が埋まっていれば分離が走っている。pending に戻した分離（requeue_running_job）の旧い試行は
        # 行を見ても分からないが、スレッドが抜けるまで枠を持つ。行だけで判定すると、そのスレッドと並んで次の分離や要約を lease する
        diarize_slots_full = self.ctx.diarize_slots.locked()
        diarize_running = diarize_rows > 0 or diarize_slots_full
        # 見放したスレッドが枠を埋めている間、待っている分離は始められない。待たせると、その会議の merge と要約がサーバーの再起動まで
        # 止まる。1 件ずつ lease し、handle_diarize がその場で時間切れと同じ failed にして、話者分離なしで merge へ進む。
        # GPU を使わずすぐ終わるので、STT の実行中でも lease し、新しい STT を待たせるのもその 1 件の間だけ。予約しないと、
        # 優先度の高い STT・vad_chunk が絶えず届く間は lease されない
        if diarize_ready and self.ctx.diarize_abandoned >= MAX_CONCURRENT_DIARIZE:
            return ["diarize_meeting"]
        # GPU を使っている分離。時間切れで見放したスレッド（ctx.diarize_abandoned。handle_diarize）だけが枠を埋めているなら数えない。
        # 枠は抜けるまで返さない（次の分離は始めない）が、固まったスレッドで STT と要約まで止め続けない（止まる上限を時間切れで切る）。
        # 固まったスレッドが VRAM を抱えていれば STT は OOM になりうる。そのときは STT の OOM の扱い（再試行とモデルの格下げ）に任せる
        diarize_live = diarize_rows > 0 or (diarize_slots_full and self.ctx.diarize_abandoned < MAX_CONCURRENT_DIARIZE)
        # lease できる分離が待っていても、枠が埋まっていれば始められない。そのときは STT を止めない
        diarize_waiting = diarize_ready and not diarize_running
        # STT と分離は GPU で重ねない（双方向の排他）。STT と分離を合わせた VRAM の最大値は実測しておらず、予算を決められないため。
        # 分離の実行中（行または枠）は STT（ライブを含む）を lease しない。引き換えに、ライブ文字起こしと他の会議の STT は
        # 分離が終わるまで待つ（実測して合算の予算を決めれば重ねてよい。§3 の表）。実行中の STT は止めない（lease 済みは走りきる）
        # 分離が待っていれば、新しい STT も lease しない（次の 1 件を分離に充てる）。STT は優先度が分離より高く、ライブ STT が
        # 絶えず届くと（複数の Runner なら lease が重なって）実行中の STT が 0 にならず、分離が永久に lease されない。
        # 実行中の STT は走りきり、抜けたら下の予約で分離を lease する。待つ分離が無くなれば従来の優先度の順に戻る
        # 予約：STT が抜けていて分離を始められるなら、次の 1 件は分離だけにする。vad_chunk（優先度 50）は分離（150）より先に
        # lease されるので、録音中の会議の vad_chunk が絶えず届くと（利用者ごとの公平 lease で別の利用者のジョブが先に来る場合も）
        # 分離が lease されない。分離の待ちの上限は、実行中の STT が抜けるまで（STT の時間切れ）と、空いた Runner の次の lease。
        # STT の待ちの上限は、待っている分離ごとに分離の時間切れ（handle_diarize の _diarize_timeout_s）。時間切れの後は見放した
        # スレッドを STT の排他で数えない（diarize_live）ので、分離が固まっても STT は止まり続けない
        if stt_running == 0 and diarize_waiting:
            return ["diarize_meeting"]
        # 重ねない設定では、要約の実行中も新しい STT（ライブを含む）を lease しない（要約と STT の排他は双方向。Phase 2 §13）
        if not diarize_live and not diarize_waiting and (summary_running == 0 or overlap):
            types[1:1] = ["live_transcribe_chunk", "transcribe_chunk"]
        # diarize は STT 実行中には lease しない（GPU 排他）。
        # 分離の実行中（行または枠）も lease しない（lease しても枠を待つだけで、Runner の 1 枠を何時間も塞ぐ）。
        # 枠だけで判定すると、lease した分離が枠を取る前（handle_diarize の acquire の前）に別の Runner が次の分離を lease する
        if stt_running == 0 and not diarize_running:
            types.append("diarize_meeting")
        if (stt_running == 0 and not diarize_live) or overlap:
            types.append("synthesize_minutes")
        return types

    def _release_idle_stt_models(self, conn: sqlite3.Connection) -> None:
        """重ねない要約を始める前に、待機中の STT のワーカーが抱えるモデルを手放す（Phase 2 §13 と同じ）。run_once が lease と同じ書き込みロックの中で呼ぶ。
        走っている STT があれば何もしない。ライブ STT と、行が消えた旧い試行（ctx.stt_in_flight）も数える（止めると推論を巻き込む）"""
        if count_running_stt(conn, self.ctx) > 0:
            return
        if not may_overlap(self.ctx, repo.active_stt_models(conn, now_ms(), STT_TYPES)):
            self.ctx.stt.release_models()

    # ---- 1 件実行 ----

    async def run_once(self) -> bool:
        """1 件 lease して実行する。実行したら True、対象なしなら False。"""
        now = now_ms()
        async with self.ctx.db.write() as conn:
            # 排他の判定（allowed_types）は書き込みロック（db.write() の asyncio.Lock と SQLite の書き込みロック）を取った後に評価し、lease の UPDATE との間に
            # await を挟まない。判定の後に別の Runner が STT・分離を lease して判定を古くすることはない
            job = repo_phase3.lease_job_fair(conn, self.owner, self.allowed_types(), now, LEASE_MS)
            if job is not None:
                job = self._follow_downgrade(conn, job)
                if job.job_type == "synthesize_minutes":
                    self._release_idle_stt_models(conn)
        if job is None:
            return False
        await self._execute(job)
        return True

    async def run_until_idle(self, max_jobs: int = 10_000) -> int:
        """テストと finalize 直後の同期実行用。対象がなくなるまで回す。"""
        n = 0
        while n < max_jobs and await self.run_once():
            n += 1
        return n

    async def run_forever(self, idle_sleep_s: float = 1.0) -> None:
        while not self._stop.is_set():
            try:
                ran = await self.run_once()
            except Exception:  # noqa: BLE001
                # ハンドラの例外は _execute が JobError にして記録する。ここへ来るのは lease や結果の記録そのものの失敗
                # （DB のロック・ディスク満杯）。ループを終わらせると、サーバーは Chunk を受け取り続けるのに以後のジョブが
                # 1 件も動かない。lease したままのジョブは Sweeper が期限切れで回収する
                log.exception("job runner iteration failed; retrying")
                ran = False
            if not ran:
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=idle_sleep_s)
                except asyncio.TimeoutError:
                    pass

    def stop(self) -> None:
        self._stop.set()

    # ---- 内部 ----

    async def _execute(self, job: Job) -> None:
        handler = self.handlers.get(job.job_type)
        if handler is None:
            async with self.ctx.db.write() as conn:
                repo.finish_job(conn, job.id, self.owner, job.attempts, "failed", error_class="INTERNAL",
                                last_error=f"no handler for {job.job_type}")
            return

        async with self.ctx.db.write() as conn:
            if not repo.mark_processing(conn, job.id, self.owner, job.model_name):
                return  # Sweeper に回収済み
            if job.job_type == "synthesize_minutes":
                pipeline.on_summary_started(conn, job.meeting_id)
            # 流す行はこのトランザクションの中で読んで確定する（_job_events）。コミットの後に読み直すと、その読み取りの失敗で
            # ハンドラもハートビートも始まらず、ジョブは lease 切れまで止まって試行を 1 回失う
            processing_events = self._job_events(conn, job.id)
        self._publish(processing_events)

        hb = asyncio.create_task(self._heartbeat(job.id))
        started = time.monotonic()
        try:
            model_used = await self._run_handler(handler, job)
        except BaseException as exc:  # noqa: BLE001 - JobError に正規化して記録する
            hb.cancel()
            if isinstance(exc, asyncio.CancelledError):
                raise
            err = normalize_exception(exc)
            try:
                await self._on_failure(job, err, int((time.monotonic() - started) * 1000))
            except Exception:
                # 録音を読めなかった失敗は、ハンドラが failed をコミット済み（repo.mark_job_unreadable）。下の完了の記録の失敗と同じく、ここで流す
                if err.error_class == "INVALID_AUDIO":
                    self._publish_job(job.id)
                raise
            return
        hb.cancel()
        duration = int((time.monotonic() - started) * 1000)
        removed: Job | None = None   # 下で消した完了済みの行の控え（消した後は読み直せない）
        followup: str | None = None  # この完了処理で作った・作り直したジョブの id
        try:
            async with self.ctx.db.write() as conn:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, "completed", duration_ms=duration)
                if ok and model_used is not None:
                    conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (model_used, job.id))
                if ok and job.job_type in ("vad_chunk", "transcribe_chunk"):
                    # 自分自身が processing のままではハンドラ内の ensure_merge_job が成立しないため、完了確定後に再判定する。
                    # 作ったジョブは下で流す（流さないと lease されるまで pending の行がイベントに出ない）
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id, self.ctx.diarization_active)
                if ok and job.job_type == "merge_transcript" and repo.has_replacements(conn, job.meeting_id):
                    # merge の書き込みのコミット後に置いた撮り直しは、この merge では入れ替わっていない。handle_merge が結果と一緒に
                    # completed にする（repo.mark_job_committed）ので、撮り直しの完了がこの行を消して merge を作り直し、ok は False になる。
                    # ここには来ないはずだが、入れ替え待ちを残したまま終えないよう、念のため作り直す。
                    # 消す前に完了を記録した行を控える。消した後は行を引けず、完了のイベントが流れない
                    removed = repo.get_job(conn, job.id)
                    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id, self.ctx.diarization_active)
                if ok and job.job_type == "diarize_meeting":
                    followup = pipeline.on_diarize_finished(conn, job.meeting_id)
                # 流す行は、後続のジョブを作った後（会議の状態が決まった後）にこのトランザクションの中で読んで確定する
                events = self._settled_events(conn, job, removed, followup)
        except Exception:
            # STT・merge・要約は、ハンドラが結果と一緒に completed をコミット済み（repo.mark_job_committed）。この記録が失敗しても行は
            # Sweeper の対象にならず、ここで流さないと完了のイベントがどこからも流れない（画面が processing・summarizing のまま止まる）。
            # このトランザクションはロールバックしたので、中で読んだ行は使えず、読み直した行を流す（_publish_job）。
            # 失敗は隠さず、そのまま送出する
            if job.job_type in ("transcribe_chunk", "merge_transcript", "synthesize_minutes"):
                self._publish_job(job.id)
            raise
        # どちらもコミットの後に流す（コミット前に流すと、購読側が読み直したときに行がまだない・ロールバックで消える）
        self._publish(events)

    async def _run_handler(self, handler: Handler, job: Job) -> str | None:
        """ハンドラを実行する。STT は抜けるまで ctx.stt_in_flight に数える（allowed_types が分離と、重ねない設定では要約を lease しない）。
        要約は ctx.summary_in_flight に数える（重ねない設定では STT を lease しない。Phase 2 §13）。

        抜けるのは推論が終わったとき（行を消されていれば lease の検査で結果を捨てる）か、タイムアウトでプールを作り直したとき
        （ワーカーごと止まる。Phase 2 §13 PoolExecutor）。ハンドラがキャンセルで抜けても推論のワーカーは止まらないので、
        その分は _run_stt が推論の終わりまで数え続ける（_hold_stt_until_done。ここでは推論のタスクが見えない）
        """
        stt, summary = int(job.job_type in STT_TYPES), int(job.job_type == "synthesize_minutes")
        self.ctx.stt_in_flight += stt
        self.ctx.summary_in_flight += summary
        try:
            return await handler(self.ctx, job)
        finally:
            self.ctx.stt_in_flight -= stt
            self.ctx.summary_in_flight -= summary

    async def _on_failure(self, job: Job, err: JobError, duration_ms: int) -> None:
        now = now_ms()
        d = decide(err, job.attempts, job.max_attempts, now)
        if job.job_type == "diarize_meeting" and (not err.counts_attempt or err.error_class == "TIMEOUT"):
            # モデル未配置等の無期限 retry では待たず failed にし、merge へ進める（§2.2）。時間切れ（handle_diarize）も再試行しない。
            # 固まったスレッドが抜けるまで枠が空かず、再試行しても分離は始められない（_acquire_diarize_slot）。merge と要約へ進める
            d = RetryDecision("failed", None, True)
        followup: str | None = None  # 失敗の後続処理で作ったジョブの id（分離の失敗で作った merge）
        removed: Job | None = None   # 後続処理が消した failed の行の控え（消した後は読み直せない）
        async with self.ctx.db.write() as conn:
            # 要約の失敗は、合成に使った版（handle_summary が付ける）と今の版を、この記録と同じトランザクションで比べる。
            # 進んでいれば古い版に対する失敗なので記録せず、同じ行を pending に戻す（requeue_job。試行回数は戻す。§12.7）。
            # lease を失っていれば requeue_job も finish_job も 0 行で、何も書かない
            requeued = self._input_advanced(conn, job, err) and repo.requeue_job(conn, job.id, self.owner, job.attempts)
            if not requeued:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, d.next_status, error_class=err.error_class,
                                     last_error=err.message[:2000], next_run_at=d.next_run_at, duration_ms=duration_ms)
                if not ok:
                    return  # 旧ワーカーの報告は無視（基本設計 §9.3）
                if not d.consume_attempt:
                    conn.execute("UPDATE processing_jobs SET attempts = attempts - 1 WHERE id = ?", (job.id,))
                ran_with = err.stt_model or job.model_name
                if err.error_class == "OOM" and job.job_type in GPU_HEAVY and job.job_type != "diarize_meeting":
                    self._downgrade_stt(conn, job, ran_with)
                if d.next_status == "failed":
                    followup, removed = self._settle_failed(conn, job, err, ran_with, now)
                elif job.job_type == "synthesize_minutes":
                    # Ollama 未起動等で待機に戻る：transcript は閲覧可能な transcribed に戻す（基本設計 §26.4）
                    pipeline.on_summary_deferred(conn, job.meeting_id)
                repo.record_metric(conn, f"job_error_{err.error_class.lower()}", 1, meeting_id=job.meeting_id)
            # 完了時と同じく、流す行は後続処理の後にこのトランザクションの中で読んで確定する
            events = self._settled_events(conn, job, removed, followup)
        # 完了時と同じく、どちらもコミットの後に流す
        self._publish(events)

    def _settle_failed(self, conn, job: Job, err: JobError, ran_with: str | None, now: int) -> tuple[str | None, Job | None]:  # type: ignore[no-untyped-def]
        """failed と記録したジョブの後続処理。_on_failure の書き込みトランザクションの中で、モデルを落とした後（_downgrade_stt）に呼ぶ。

        戻り値は（後続処理で作ったジョブの id, 後続処理が消した failed の行の控え）。流すのは呼び出し側がコミットの後に行う。
        再試行できる失敗の回数切れで、会議のモデルが使ったモデル（ran_with）より小さければ、failed にせずにそのモデルで続ける。
        """
        if err.retryable and pipeline.retry_on_smaller_model(conn, job, ran_with, now + backoff_ms(job.attempts)) is not None:
            return None, None
        # merge の失敗では、後続処理が failed の行を消して作り直すことがある（rerun_merge_for_staged）。消す前に控え、
        # 消えていれば控えを流す。消した後は行を引けず、失敗のイベントが流れない（完了時と同じ）
        failed_row = repo.get_job(conn, job.id)
        followup = pipeline.on_job_failed(conn, job, self.ctx.diarization_active)
        return followup, failed_row if repo.get_job(conn, job.id) is None else None

    @staticmethod
    def _input_advanced(conn, job: Job, err: JobError) -> bool:  # type: ignore[no-untyped-def]
        """ハンドラが失敗に付けた入力の transcript の版（handle_summary）が、今の会議の版と違うか。付いていなければ False。"""
        if err.input_transcript_version is None:
            return False
        current = repo.get_meeting(conn, job.meeting_id)
        return current is not None and current.transcript_version != err.input_transcript_version

    def _downgrade_stt(self, conn, job: Job, ran_with: str | None) -> None:  # type: ignore[no-untyped-def]
        """会議単位でモデルを 1 段落とす（基本設計 §7.3）。ran_with は失敗したジョブが使ったモデル（ハンドラが失敗に付けた
        stt_model。無ければ lease 時点の model_name。手動 STT のジョブは model_name が無い）。

        落とすのは「モデル 1 つにつき 1 段」。同じモデルで並行して走っていた 2 件がどちらも OOM になっても、
        2 件目は既に落とした後なので会議のモデルを変えない（失敗 1 件につき 1 段にすると small → tiny まで落ちる）。
        ただし 2 件目のジョブの行には前のモデルが残っている（1 件目の一括更新のときは実行中だった）ので、落とした後のモデルに合わせる。
        会議のモデルが未記録なら ran_with から落とす。今の設定で選んだモデルは、ジョブを作った後に変わっていることがある。
        落とす先は配置済みのモデルに限る（未配置の段を選ぶと MODEL_MISSING で待ち続ける）。
        """
        meeting_id = job.meeting_id
        m = repo.get_meeting(conn, meeting_id)
        current = (m.stt_model_used if m else None) or ran_with or (self.ctx.models.stt.name if self.ctx.models.stt else None)
        if current is None:
            return
        if ran_with is not None and ran_with != current:
            if is_smaller_stt(current, ran_with):       # 会議のモデルの方が大きければ合わせない（もう一度 OOM になる）
                conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ? AND status IN ('pending','retrying')", (current, job.id))
            return
        nxt = downgrade_stt(current)
        while nxt is not None and nxt not in self.ctx.models.installed_stt:
            nxt = downgrade_stt(nxt)
        if nxt is None:
            return
        repo.update_meeting(conn, meeting_id, stt_model_used=nxt)
        # 落とした後のモデルより小さいモデルで待っているジョブ（設定を変えた後に作ったもの）は、大きい方へ変えない
        larger = STT_DOWNGRADE_ORDER[:STT_DOWNGRADE_ORDER.index(nxt)]
        # updated_at も進める。画面は updated_at の古い行だけを捨てるので、同じ値だと、更新の前に読んだ応答の後着が新しいモデルを前に戻す
        conn.execute(
            f"""UPDATE processing_jobs SET model_name = ?, updated_at = MAX(updated_at + 1, ?)
                WHERE meeting_id = ? AND job_type IN ('transcribe_chunk','live_transcribe_chunk') AND status IN ('pending','retrying')
                AND (model_name IS NULL OR model_name IN ({','.join('?' for _ in larger)}))""",
            (nxt, now_ms(), meeting_id, *larger),
        )
        repo.record_metric(conn, "stt_downgrade", 1, model_name=nxt, meeting_id=meeting_id)

    @staticmethod
    def _follow_downgrade(conn, job: Job) -> Job:  # type: ignore[no-untyped-def]
        """会議のモデルが落とされていれば、lease した STT のジョブもそのモデルに合わせる（基本設計 §7.3）。run_once が lease と同じトランザクションで呼ぶ。

        落としたときの一括更新（_downgrade_stt）は待機中の行だけを変える。そのとき実行中・failed だったジョブは、lease 切れの回収（Sweeper）・
        OOM 以外の失敗・利用者の再試行で、前のモデルのまま待機に戻る。戻す側で合わせると経路ごとに漏れるので、次に使うここで合わせる。
        会議のモデルの方が大きければ合わせない（_downgrade_stt と同じ）。model_name の無いジョブ（手動 STT）は、ハンドラが会議のモデルで走らせる
        """
        if job.job_type not in STT_TYPES or job.model_name is None:
            return job
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, job.model_name):
            return job
        conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (meeting.stt_model_used, job.id))
        return job.model_copy(update={"model_name": meeting.stt_model_used})

    async def _heartbeat(self, job_id: str) -> None:
        """lease を延長し続ける。終わらせるのは取り消し（_execute）だけで、CancelledError は捕まえずにそのまま通す。"""
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
            try:
                async with self.ctx.db.write() as conn:
                    repo.heartbeat_job(conn, job_id, self.owner, now_ms(), LEASE_MS)
            except sqlite3.Error:
                # DB のロック・ディスク満杯。1 回の失敗でやめると、走っているジョブの lease が切れて Sweeper が戻し、二重に実行される。
                # lease は延長の間隔より長い（LEASE_MS）ので、次の周の延長で間に合う
                log.exception("lease renewal for job %s failed; retrying", job_id)

    @staticmethod
    def _job_events(conn, job_id: str, *, removed: Job | None = None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """流す job と meeting_status を、書き込みトランザクションの接続で読んで組み立てる（流すのはコミットの後に _publish で）。

        コミットの後に別の接続で読み直さない（Phase 2 §14 の Sweeper と同じ）。読み直しが失敗すると、開始ではハンドラもハートビートも
        始まらずに lease 切れまで止まり（試行を 1 回失う）、完了・失敗ではイベントが二度と流れない（画面は processing のまま）。
        removed はこのトランザクションで消した行の控え（消した行は読み直せないので控えを流す）。
        """
        job = removed if removed is not None else repo.get_job(conn, job_id)
        if job is None:
            return []
        events: list[JobEvent] = [(job.meeting_id, {"type": "job", "job": job.model_dump()})]
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is not None:
            events.append((job.meeting_id, {"type": "meeting_status", "status": meeting.status}))
        return events

    def _settled_events(self, conn, job: Job, removed: Job | None, followup: str | None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """完了・失敗を記録したジョブと、後続処理で作ったジョブ（followup）のイベント。removed は後続処理が消した行の控え。

        行を消したのに同じ種別の行を作り直さなかったとき（ほかの Chunk を待つ merge）は、今の全件も流す。画面が前の行を入れ替えるのは、同じ種別の
        新しい行が届いたときだけなので、消えた行の控えだけを流すと、もう無い merge が残る
        """
        events = self._job_events(conn, job.id, removed=removed)
        created = repo.get_job(conn, followup) if followup is not None else None
        if created is not None:
            events += self._job_events(conn, created.id)
        if removed is not None and (created is None or created.job_type != removed.job_type):
            events.append((job.meeting_id, jobs_event(conn, job.meeting_id)))
        return events

    def _publish(self, events: list[JobEvent]) -> None:
        """_job_events で確定したイベントを流す。DB を読まない。"""
        for meeting_id, event in events:
            self.ctx.events.publish(meeting_id, event)

    def _publish_job(self, job_id: str) -> None:
        """コミットの後に読み直して流す。ハンドラが結果（STT・merge・要約の完了、録音を読めなかった失敗）をコミットした後に、Runner の記録が失敗した
        経路（_execute）だけが使う。その記録のトランザクションはロールバックしたので、中で読んだ行は使えない。"""
        try:
            with self.ctx.db.read() as conn:
                events = self._job_events(conn, job_id)
            self._publish(events)
        except Exception:  # noqa: BLE001  元の失敗（呼び出し側が送出する）を配信の失敗で置き換えない
            log.exception("publishing the committed job failed")
```

`diarize_meeting` が `MODEL_MISSING` / `PROVIDER_UNREACHABLE` で無期限 retry になる場合、Phase 2 の規則では 5 分ごとに待ち続け、その間 merge も summary も進まない。話者分離はプレビュー性の機能なので、`_on_failure` の冒頭で `RetryDecision("failed")` に置き換え、merge へ進める（§2.2「分離失敗は merge を止めない」の具体化）。時間切れ（`TIMEOUT`。§21 `handle_diarize` が固まった分離を見放したとき）も同じく再試行せず `failed` にする。見放したスレッドが枠を持ったままなので、再試行しても分離は始められない。その間に待っている別の会議の分離も、lease してその場で同じ `TIMEOUT` の `failed` にする（GPU を使わないので STT の実行中でも lease する。新しい STT を待たせるのはその 1 件の間だけ。lease の直後に枠が空き、STT が走っていれば `pending` に戻す）。入れ替え待ちを公開する merge を作り直しても回数切れになったときの扱い（自動では作り直さず、merge の再試行か後の merge まで待つ）は Phase 2 §14 と同じ。

流す `job` / `meeting_status` を書き込みトランザクションの中で確定し、コミットの後に読み直さない扱い（`_job_events`・`_publish`）は Phase 2 §13 と同じ。分離の完了で作った merge（`on_diarize_finished`）も、後続のジョブとして同じトランザクションの中で読む。

lease した STT のジョブを落とした後のモデルに合わせる `_follow_downgrade`（Phase 2 §13）は、ライブ STT（`live_transcribe_chunk`）にも掛ける（`STT_TYPES`）。回数切れの後に落とした後のモデルで続ける `pipeline.retry_on_smaller_model`（Phase 2 §13.2）は、確定 STT（`transcribe_chunk`）だけに掛ける。ライブ STT の失敗は後続を止めず、その Chunk は確定後の STT が処理する。

---

# 10. Live STT `jobs/live.py`

```python
# minutes_local/jobs/live.py
"""録音中の Chunk を finalize を待たず STT する準リアルタイム経路。§2.1。"""
from __future__ import annotations

import sqlite3

from ..db import repo, repo_phase3
from ..db.models import AudioChunk, LiveState, Meeting
from .context import AppContext


def live_allowed(ctx: AppContext) -> bool:
    return ctx.models.stt is not None


def default_live_enabled(ctx: AppContext) -> bool:
    """会議作成時の既定値。gpu_small / cpu_only では settings に関わらず false（§2.1）。"""
    if ctx.models.tier in ("gpu_small", "cpu_only"):
        return False
    return ctx.settings.live_stt_enabled and live_allowed(ctx)


def on_chunk_registered(conn: sqlite3.Connection, ctx: AppContext, meeting: Meeting, chunk: AudioChunk) -> str | None:
    """PUT chunk 直後に呼ぶ。Live 有効かつ has_voice なら live_transcribe_chunk を生成。VAD は掛けない。"""
    if not meeting.live_stt_enabled or meeting.status != "recording" or not live_allowed(ctx):
        return None
    if not chunk.has_voice:
        return None
    model = meeting.stt_model_used or (ctx.models.stt.name if ctx.models.stt else None)
    return repo.insert_job(conn, meeting.id, "live_transcribe_chunk", chunk_id=chunk.id, model_name=model)


def compute_live_state(conn: sqlite3.Connection, ctx: AppContext, meeting: Meeting, now: int) -> LiveState:
    if not meeting.live_stt_enabled:
        return "DISABLED"
    if not live_allowed(ctx):
        return "STOPPED"
    if meeting.status != "recording":
        return "STOPPED"
    chunks = repo.list_chunks(conn, meeting.id)
    if not chunks:
        return "STARTING"
    age = repo_phase3.oldest_open_job_age_ms(conn, meeting.id, "live_transcribe_chunk", now)
    th = ctx.settings.thresholds
    if age is None:
        return "RUNNING"
    if age > th.live_stopped_after_s * 1000:
        return "STOPPED"
    if age > th.live_degraded_after_s * 1000:
        return "DEGRADED"
    return "RUNNING"


def set_live_enabled(conn: sqlite3.Connection, meeting_id: str, enabled: bool) -> None:
    repo.update_meeting(conn, meeting_id, live_stt_enabled=int(enabled))
```

Live で生成されたセグメントは `transcript_segments` に通常どおり挿入され（`merged_version=NULL`）、finalize 後の `transcribe_chunk` が同一 Chunk のセグメント有無を見て STT を省略する（§21 `handle_transcribe`）。Chunk が既に `completed` のときは省略せず、Phase 2 と同じく segments を置き換える（Phase 2 詳細設計 §14）。Live は Overlap を付けないため、境界品質は確定 STT より僅かに劣る（§2.1）。

---

# 11. 日次スケジューラ `jobs/scheduler.py`

`compress_chunk` の生成と、バックアップ・世代管理を行う。起動時と 1 時間ごとに `run_once()` を呼ぶ。

| 処理 | 頻度 | 判定 |
| --- | --- | --- |
| `compress_chunk` の生成 | 毎回（冪等。同じ Chunk のジョブは 1 件。`uq_compress_job`） | `completed` から `compress_after_days` 経過した会議の WAV の Chunk。`ctx.codec is None` なら何もしない |
| バックアップ + 世代管理 | 直近のバックアップから 24 時間以上たっていたとき | `backup_due()`。基準はバックアップのファイル名の時刻（§2.4） |

ループは 1 回の失敗（ディスク満杯、DB のロック）を記録して次の回へ進む（Phase 2 §14 の常駐ループと同じ）。`run_once(ctx, now=...)` の `now` は期日の判定とバックアップのファイル名に使う時刻で、テストが差し替える（実時間を待たない）。

```python
# minutes_local/jobs/scheduler.py
"""定期処理：compress_chunk の生成、バックアップと世代管理。§2.4。"""
from __future__ import annotations

import asyncio
import logging
import time

from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..storage import backup
from .context import AppContext

log = logging.getLogger(__name__)

CHECK_INTERVAL_S = 3600.0                  # 起動時と 1 時間ごとに、やることがあるかを見る
BACKUP_INTERVAL_MS = 24 * 3600 * 1000      # 直近のバックアップからこれだけ経っていたら作る


async def schedule_compression(ctx: AppContext) -> int:
    """codec が使えるときだけ。戻り値は生成したジョブ数。"""
    if ctx.codec is None:
        return 0
    threshold = now_ms() - ctx.settings.compress_after_days * 24 * 3600 * 1000
    created = 0
    async with ctx.db.write() as conn:
        for meeting_id, chunk_id in repo_phase3.chunks_to_compress(conn, threshold):
            if repo.insert_job(conn, meeting_id, "compress_chunk", chunk_id=chunk_id, max_attempts=2) is not None:
                created += 1
    return created


def backup_due(ctx: AppContext, now: int) -> bool:
    """直近のバックアップから BACKUP_INTERVAL_MS 経っているか。1 つもなければ True。

    プロセスの起動からの経過ではなく、ファイル名の時刻で決める。使うたびにサーバーを起動しても 1 日 1 世代になり、
    短時間に再起動を繰り返しても古い世代を押し出さない。直近は世代番号が最大の世代（list_backups の末尾）。
    その時刻が未来なら（作った後に時計が戻った）作る。作らないまま待ち続けると、戻った後のノートと要約にバックアップがない。
    作った世代は番号が最大なので、次の周からはそれを直近として 1 日待つ（毎周作っては消すことはない）。
    """
    files = backup.list_backups(ctx.settings.backups_dir)
    latest = backup.backup_time_ms(files[-1]) if files else None
    return latest is None or latest > now or now - latest >= BACKUP_INTERVAL_MS


async def run_once(ctx: AppContext, now: int | None = None) -> dict[str, int]:
    """1 回分。圧縮ジョブの生成（冪等）と、期日が来ていればバックアップと世代管理。

    now は期日の判定とバックアップのファイル名に使う時刻（テストが差し替える。省略時は現在）。
    """
    t = now_ms() if now is None else now
    compressed = await schedule_compression(ctx)
    if not backup_due(ctx, t):
        return {"compress_jobs": compressed, "backup": 0, "pruned": 0}
    started = time.monotonic()
    await asyncio.to_thread(backup.create_backup, ctx.db, ctx.settings.backups_dir, t)
    pruned = backup.prune_backups(ctx.settings.backups_dir, ctx.settings.backup_generations)
    async with ctx.db.write() as conn:
        repo.record_metric(conn, "backup_created", 1)
        repo.record_metric(conn, "backup_duration_ms", int((time.monotonic() - started) * 1000))
    return {"compress_jobs": compressed, "backup": 1, "pruned": pruned}


async def run_forever(ctx: AppContext, stop: asyncio.Event, interval_s: float = CHECK_INTERVAL_S) -> None:
    while not stop.is_set():
        try:
            await run_once(ctx)
        except Exception:  # noqa: BLE001
            # ディスク満杯・DB のロックで 1 回失敗しても、ループを終わらせない（終わると再起動までバックアップも圧縮も止まる）
            log.exception("scheduled maintenance failed; retrying at the next check")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
        except asyncio.TimeoutError:
            pass
```

---

# 12. 話者分離 `diarization/`

実 Provider（`pyannote_provider.py`）が守る契約を先に示す。pyannote 本体は設計時点で実行していないので、本書が固定するのは Provider の**外側**（何を渡し、何を受け取り、どこに何を置くか）である。内側（配布物の書式・Pipeline の戻り値の形）は版で変わりうるので、Step 3-h で実物に合わせてこの表を更新する（§3）。

| 項目 | 規約 | 確かめ方 |
| --- | --- | --- |
| モデルの場所 | `{dataDir}/models/diarization/config.yaml`（Pipeline の設定）。このファイルがあれば `build_context` が実 Provider を作る。設定が参照するモデル（セグメンテーション・話者埋め込み）のファイルも同じディレクトリの下に置き、設定からは**絶対パス**で指す（相対パスの基準は pyannote の版に依存する） | 3-h |
| 取得 | サーバーは取得しない。利用者が配布元から取得して配置する（設計時点の理解では、配布元が利用条件への同意を求める配布形態で、サーバーが代わりに取得できない） | 3-h |
| 通信 | import の前に `HF_HUB_OFFLINE=1` と `PYANNOTE_METRICS_ENABLED=false` を設定する。前者で、設定が Hub 上のモデル名を指していても取りに行かず、ロードの失敗として現れる。後者で、4.x が既定で送る利用状況のテレメトリ（OpenTelemetry、送信先 `otel.pyannote.ai`）を止める。どちらも `build_context`（§22）がプロセスの最初に設定する（言語判定が同じプロセスで faster_whisper を先に import するので、分離のロード時では `HF_HUB_OFFLINE` が効かない）。許す版は `>=3.1,<4.1` で、その全リリースの wheel を確かめた（3.1.0〜3.4.0 は送信のコードなし、4.0.0〜4.0.7 は送信の 3 関数がすべてこの変数で止まる）。版の上限を上げるときは同じ確認をやり直す。読み込んだパイプラインが pyannoteAI の製品パイプライン（`pyannote.audio.pipelines.pyannoteai.*`。`sdk` は音声を Web API へ送る）なら `MODEL_MISSING` にする（Zero External Data Egress） | 3-h（ネットワークを切らずにロードと分離を行い、4.0.0 の送信間隔（60 秒）より長く待って外向きの接続がないことを見る。3.x と 4.x の両方） |
| 入力 | source ごとに `assemble_timeline()` で連続させた 16 kHz・mono・PCM16 の WAV を `{dataDir}/tmp/` に書き、そのパスを渡す。終わったら消す。OS の一時ディレクトリは使わない（録音がデータディレクトリの外に出る） | `test_pyannote_provider_keeps_absolute_time_across_skipped_chunk` |
| 引数 | 話者数の上限があれば `max_speakers`。`num_speakers`（人数の指定）には渡さない。`handle_diarize` は上限を渡さない（推定に任せる） | 同上 |
| 戻り値 | `itertracks(yield_label=True)` で `(区間, _, 話者)` を列挙できるもの。区間の `start` / `end` は渡した WAV の先頭からの秒。結果のオブジェクトが `speaker_diarization` 属性を持つ版では、その属性を使う | 3-h |
| 時刻 | 区間の秒に、その source の先頭 Chunk の絶対開始 ms を足して `SpeakerTurn` にする | `test_speaker_after_silent_chunk_is_not_shifted` |
| ラベル | `(source, Pipeline の話者)` の出現順に `S1, S2, …`。mic と system で同じ人が話していても別のラベルになる（§2.2） | `test_diarize_assigns_labels_and_names_are_user_assigned` |
| 実行デバイス | `Hardware.gpu.backend == "cuda"` のときだけ `cuda`。Apple Silicon・GPU なしは `cpu`（STT と同じ。Phase 2 §9） | 3-h |
| 失敗 | 設定なし・`pyannote.audio` なしは `ModelMissingError`（待たずに話者分離なしで続行。§9）。メモリ不足は `OOMError`。それ以外は Runner が `INTERNAL` として回数つきで再試行する | `test_diarize_model_missing_does_not_wait`、`test_diarize_failure_does_not_block_merge` |

`PyannoteDiarizationProvider(pipeline=...)` で Pipeline を差し替えられる。テストは pyannote を入れずに、Provider の本物のコード（時刻の組み立て・一時ファイル・引数・ラベル付け）を通す。`FakeDiarizationProvider` は Chunk ごとに絶対時刻で区間を作るので、「連結すると時刻がずれる」種類の不具合を検出できない。実 Provider の経路を確かめるテストでは Fake ではなくこの差し替えを使う。

```python
# minutes_local/diarization/provider.py
"""話者分離 Provider 抽象。会議単位・source 別に SpeakerTurn 列を返す。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..jobs.retry import InvalidAudioError

# 1 source あたりのタイムラインの上限（先頭の Chunk の開始から最後の Chunk の終わりまで）。16 kHz・PCM16 で 1 ms = 32 バイトなので
# 4 時間で約 461 MB、bytes への変換と WAV 化の一時的な複製を足しても上限が決まる。開始時刻が壊れた Chunk が 1 つあるだけで、
# 間の無音を埋めるために際限なく確保しないようにする
MAX_TIMELINE_MS = 4 * 60 * 60 * 1000


@dataclass(frozen=True)
class SpeakerTurn:
    source: str          # "mic" | "system"
    start_ms: int        # Session Clock 上の絶対 ms
    end_ms: int
    label: str           # "S1", "S2", ...
    confidence: float


@dataclass(frozen=True)
class DiarizationRequest:
    meeting_id: str
    # source ごとの (絶対開始 ms, PCM16 16kHz) の列。STT を省いた無音 Chunk・読めなかった Chunk は入らない（間が空く）。
    # 連続した音声が要る Provider は assemble_timeline() で組み立てる
    pcm_by_source: dict[str, list[tuple[int, bytes]]]
    models_dir: str
    work_dir: str                       # 一時ファイルの置き場所（{dataDir}/tmp）。音声をデータディレクトリの外に書かない
    max_speakers: int | None = None     # 話者数の上限。None は Provider の推定に任せる


@dataclass(frozen=True)
class DiarizationResult:
    turns: tuple[SpeakerTurn, ...]
    speaker_count: int
    duration_ms: int = 0


class DiarizationProvider(Protocol):
    device: str   # "cuda" | "cpu"。時間切れの係数を選ぶ（handle_diarize の _diarize_timeout_s）

    def diarize(self, req: DiarizationRequest) -> DiarizationResult: ...


def assemble_timeline(chunks: list[tuple[int, bytes]], max_ms: int = MAX_TIMELINE_MS) -> tuple[int, bytes]:
    """(先頭の絶対開始 ms, 連続した PCM)。各 Chunk を絶対時刻の位置に置き、渡されなかった区間を無音で埋める。

    単純に連結すると、間の Chunk が 1 つ抜けるたびに後ろの音声が Chunk 長（30 秒）ずつ前へ詰まり、Provider が返す区間が
    会議の時刻とずれて、別の人の発言に話者ラベルが付く。16 kHz では 1 ms = 16 サンプルなので、位置は誤差なく決まる。
    長さが max_ms を超えるときは、確保する前に InvalidAudioError（再試行しない）にする。話者分離なしで続行する（§2.2）。
    """
    if not chunks:
        return 0, b""
    ordered = sorted(chunks, key=lambda c: c[0])
    base_ms = ordered[0][0]
    even = [(start_ms, pcm[: len(pcm) - len(pcm) % 2]) for start_ms, pcm in ordered]     # PCM16 の半端な 1 バイトは捨てる
    total = max((start_ms - base_ms) * 32 + len(pcm) for start_ms, pcm in even)
    if total > max_ms * 32:
        raise InvalidAudioError(f"diarization timeline too long: {total // 32} ms > {max_ms} ms")
    buf = bytearray(total)
    for start_ms, pcm in even:
        offset = (start_ms - base_ms) * 32
        buf[offset:offset + len(pcm)] = pcm
    return base_ms, bytes(buf)


def timeline_bounds(spans: list[tuple[str, int, int]]) -> dict[str, tuple[int, int]]:
    """(source, 開始 ms, 終了 ms) の並びから、source ごとのタイムラインの (先頭, 末尾)。"""
    bounds: dict[str, tuple[int, int]] = {}
    for source, start_ms, end_ms in spans:
        lo, hi = bounds.get(source, (start_ms, end_ms))
        bounds[source] = (min(lo, start_ms), max(hi, end_ms))
    return bounds


def check_timeline_span(spans: list[tuple[str, int, int]], max_ms: int = MAX_TIMELINE_MS) -> None:
    """(source, 開始 ms, 終了 ms) の並びから、assemble_timeline が組み立てる長さを PCM を読む前に確かめる。超えれば InvalidAudioError。

    全 Chunk の PCM を読んでから assemble_timeline で弾くと、上限を超える会議でもその前に全部をメモリに載せる。
    長さは Chunk の行の時刻で決め、ファイルの大きさは使わない（圧縮済みの Chunk はファイルが小さい）。
    行の時刻より長く復号される Chunk は、handle_diarize のスレッド（_load_and_diarize）の読み込み中の上限と assemble_timeline が弾く。
    """
    for source, (lo, hi) in sorted(timeline_bounds(spans).items()):
        if hi - lo > max_ms:
            raise InvalidAudioError(f"diarization timeline too long: {source} {hi - lo} ms > {max_ms} ms")
```

```python
# minutes_local/diarization/fake_provider.py
"""テスト用。mic は S1 固定、system は 30 秒ごとに S2 / S3 を交互に割り当てる（決定的）。"""
from __future__ import annotations

from ..jobs.retry import JobError
from .provider import DiarizationProvider, DiarizationRequest, DiarizationResult, SpeakerTurn


class FakeDiarizationProvider(DiarizationProvider):
    def __init__(self, fail_with: JobError | None = None) -> None:
        self.device = "cpu"
        self.fail_with = fail_with
        self.calls: list[DiarizationRequest] = []

    def diarize(self, req: DiarizationRequest) -> DiarizationResult:
        self.calls.append(req)
        if self.fail_with is not None:
            raise self.fail_with
        turns: list[SpeakerTurn] = []
        labels: set[str] = set()
        for source, chunks in req.pcm_by_source.items():
            for i, (start_ms, pcm) in enumerate(chunks):
                dur = len(pcm) // 32
                label = "S1" if source == "mic" else ("S2" if i % 2 == 0 else "S3")
                labels.add(label)
                turns.append(SpeakerTurn(source, start_ms, start_ms + dur, label, 0.9))
        return DiarizationResult(tuple(turns), len(labels))
```

```python
# minutes_local/diarization/pyannote_provider.py
"""pyannote.audio の実 Provider。遅延 import。モデルは {models_dir}/diarization/ に利用者が配置する（Zero External Data Egress）。"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

from ..jobs.retry import ModelMissingError, OOMError, is_oom_message
from ..storage.files import build_wav
from .provider import DiarizationProvider, DiarizationRequest, DiarizationResult, SpeakerTurn, assemble_timeline


class PyannoteDiarizationProvider(DiarizationProvider):
    def __init__(self, device: str = "cpu", pipeline: Any = None) -> None:
        """device は "cuda" か "cpu"（bootstrap が Hardware.gpu.backend から決める。Apple Silicon は cpu）。

        pipeline はテスト用の差し替え（`pipeline(wav のパス, **kwargs)` で itertracks() を持つ結果を返すもの）。
        pyannote 本体なしで、時刻の組み立て・引数・一時ファイルの扱いを確かめられる（§23.4）。
        """
        self.device = device
        self._pipeline: Any = pipeline

    def _load(self, models_dir: Path) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        config = models_dir / "diarization" / "config.yaml"
        if not config.exists():
            raise ModelMissingError("diarization model not installed (models/diarization/config.yaml)")
        # config.yaml が Hugging Face Hub 上のモデル名を指していても、取りに行かせない（Zero External Data Egress）。
        # 配置が足りなければ通信せず、ロードの失敗として現れる。huggingface_hub は import 時に読むので、本番は build_context（§22）が
        # プロセスの最初に設定する。ここでも設定するのは、Provider を単体で使う場合（build_context を通らない）のため
        os.environ["HF_HUB_OFFLINE"] = "1"
        # pyannote.audio 4.x は既定で利用状況（モデル・パイプラインの初期化、処理した音声の長さ）を OpenTelemetry で
        # otel.pyannote.ai へ送る。HF_HUB_OFFLINE では止まらない。許す版（>=3.1,<4.1）の全リリースの wheel で確かめた：
        # 3.1.0〜3.4.0 には送信のコードが無い。4.0.0〜4.0.7 は送信の 3 関数がどれもこの環境変数を呼ぶたびに見て、"false" なら何も記録しない
        # （import 時は未設定のときだけ既定値 true を入れる）。記録が無ければ送信処理は何も送らない（opentelemetry-sdk 1.34.0 で実測）。
        # set_telemetry_metrics(..., save_choice_as_default=True) はパッケージ内の設定を書き換えるので使わない
        os.environ["PYANNOTE_METRICS_ENABLED"] = "false"
        try:
            from pyannote.audio import Pipeline  # type: ignore[import-not-found]
        except ImportError as e:
            raise ModelMissingError(f"pyannote.audio not installed: {e}") from e
        try:
            pipeline = Pipeline.from_pretrained(str(config))
            # config.yaml は利用者が置く。4.x の pipelines.pyannoteai.* を指していると、sdk は実行時に音声を pyannoteAI の Web API へ
            # アップロードし、local は別パッケージ（pyannoteai）に処理を委ねる（通信しないことを確かめていない）。
            # どちらも受け付けず、オープンソースのローカルのパイプラインだけを使う（Zero External Data Egress）
            if type(pipeline).__module__.startswith("pyannote.audio.pipelines.pyannoteai"):
                raise ModelMissingError("diarization config points to a pyannoteAI hosted pipeline; only local models are allowed")
            if self.device != "cpu":
                import torch  # type: ignore[import-not-found]
                pipeline.to(torch.device(self.device))      # 既定は CPU。移さないと GPU があっても CPU で走る
        except Exception as e:  # noqa: BLE001
            if is_oom_message(str(e)):
                raise OOMError(str(e)) from e
            raise
        self._pipeline = pipeline
        return pipeline

    def _run(self, pipeline: Any, pcm: bytes, work_dir: Path, max_speakers: int | None) -> Any:
        """1 source 分を一時 WAV にして Pipeline に渡し、話者区間（Annotation）を返す。

        一時ファイルはデータディレクトリの中（work_dir）に作る。OS の一時ディレクトリは、他の OS ユーザーから読める設定がありうる。
        Windows は開いたままのファイルを別のハンドルで開けないので、閉じてから渡し、終わったら自分で消す
        （強制終了で残った分は serve が起動時に work_dir ごと消す。§22）。
        """
        work_dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=work_dir, prefix="diarize-", suffix=".wav")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(build_wav(pcm))
            # max_speakers は上限。num_speakers（人数の指定）に渡すと、その人数ちょうどに分けられてしまう
            kwargs = {"max_speakers": max_speakers} if max_speakers else {}
            try:
                output = pipeline(name, **kwargs)
            except Exception as e:  # noqa: BLE001
                if is_oom_message(str(e)):
                    raise OOMError(str(e)) from e
                raise
        finally:
            Path(name).unlink(missing_ok=True)
        # pyannote.audio 4 系は結果のオブジェクト（speaker_diarization に Annotation）を返し、3 系は Annotation そのものを返す
        return getattr(output, "speaker_diarization", output)

    def diarize(self, req: DiarizationRequest) -> DiarizationResult:
        pipeline = self._load(Path(req.models_dir))
        started = time.monotonic()
        turns: list[SpeakerTurn] = []
        labels: set[str] = set()
        next_label = 1
        label_map: dict[tuple[str, str], str] = {}
        for source, chunks in req.pcm_by_source.items():
            if not chunks:
                continue
            # Chunk の間（無音で STT を省いた Chunk・欠損）を無音で埋めて、区間の時刻を会議の時刻に合わせる
            base_ms, pcm = assemble_timeline(chunks)
            annotation = self._run(pipeline, pcm, Path(req.work_dir), req.max_speakers)
            for turn, _, speaker in annotation.itertracks(yield_label=True):
                key = (source, str(speaker))
                if key not in label_map:
                    label_map[key] = f"S{next_label}"
                    next_label += 1
                label = label_map[key]
                labels.add(label)
                turns.append(SpeakerTurn(source, base_ms + int(turn.start * 1000), base_ms + int(turn.end * 1000), label, 1.0))
        return DiarizationResult(tuple(turns), len(labels), int((time.monotonic() - started) * 1000))
```

セグメントへの割当は `handle_diarize`（§21）で行う。各セグメントに対して同一 source の `SpeakerTurn` のうち時間重なりが最大のものを選び、重なりがなければ `NULL` のままにする。

---

# 13. 言語判定 `stt/language.py`

```python
# minutes_local/stt/language.py
"""Chunk 単位の言語判定。§2.3。"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ..storage.model_lock import model_files_lock


@dataclass(frozen=True)
class LanguageGuess:
    language: str      # "ja" | "en" | ...
    probability: float


class LanguageDetector(Protocol):
    def detect(self, pcm: bytes) -> LanguageGuess: ...


class FakeLanguageDetector(LanguageDetector):
    """テスト用。script(pcm) で決める。既定は ja / 0.95。"""

    def __init__(self, script: Callable[[bytes], LanguageGuess] | None = None) -> None:
        self.script = script
        self.calls = 0

    def detect(self, pcm: bytes) -> LanguageGuess:
        self.calls += 1
        return self.script(pcm) if self.script is not None else LanguageGuess("ja", 0.95)


class FasterWhisperLanguageDetector(LanguageDetector):
    """faster-whisper の detect_language。先頭 30 秒の特徴量で判定するため短い Chunk では確信度が下がる（§3）。"""

    def __init__(self, models_dir: Path, model_name: str, compute_type: str, device: str = "cpu") -> None:
        self.models_dir = models_dir
        self.model_name = model_name
        self.compute_type = compute_type
        self.device = device           # SttCandidate.device。compute_type から推測しない（Phase 2 §9）
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
        # 読み終わるまで、モデルの取り直しの置き換えを待たせる（STT のワーカーと同じ。Phase 2 §10.3）
        with model_files_lock(self.models_dir, self.model_name, exclusive=False):
            self._model = WhisperModel(str(self.models_dir / "whisper" / self.model_name), device=self.device, compute_type=self.compute_type)
        return self._model

    def detect(self, pcm: bytes) -> LanguageGuess:
        import numpy as np  # type: ignore[import-not-found]
        model = self._load()
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        lang, prob, _ = model.detect_language(audio)
        return LanguageGuess(str(lang), float(prob))


def resolve_chunk_language(setting: str, guess: LanguageGuess | None, primary: str | None, min_prob: float) -> tuple[str | None, str]:
    """(transcribe に渡す language, 判定理由)。setting が ja/en なら固定。"""
    if setting != "auto":
        return setting, "fixed"
    if guess is not None and guess.probability >= min_prob:
        return guess.language, "detected"
    if primary is not None:
        return primary, "fallback_primary"
    return "ja", "fallback_default"
```

---

# 14. エコー除去 `merge/echo.py` と Merger（変更）

```python
# minutes_local/merge/echo.py
"""mic が system の音声を拾ったセグメントを検出する。§2.2。"""
from __future__ import annotations

from ..db.models import Segment
from .dedupe import Candidate, similarity, time_overlap_ratio
from .normalize import normalize, normalize_words


def _cand(s: Segment) -> Candidate:
    return Candidate(s.id, s.chunk_id, s.start_ms, s.end_ms, s.normalized_text or normalize(s.text), normalize_words(s.text), s.confidence or 0.0)


def detect_echo(mic: list[Segment], system: list[Segment], *, overlap_ratio: float, text_similarity: float) -> dict[str, str]:
    """戻り値は mic セグメント id → system セグメント id。時間重なりと正規化テキスト類似度で判定する。"""
    out: dict[str, str] = {}
    sys_c = sorted((_cand(s) for s in system), key=lambda c: c.start_ms)
    for m in mic:
        mc = _cand(m)
        best: tuple[float, str] | None = None
        for sc in sys_c:
            if sc.start_ms > mc.end_ms:
                break
            if sc.end_ms < mc.start_ms:
                continue
            if time_overlap_ratio(mc, sc) < overlap_ratio:
                continue
            sim = similarity(mc, sc)
            if sim >= text_similarity and (best is None or sim > best[0]):
                best = (sim, sc.id)
        if best is not None:
            out[m.id] = best[1]
    return out
```

```python
# minutes_local/merge/merger.py
"""同一 source 内の重複解決 + mic/system 間のエコー除去。決定的・冪等。Phase 3 でエコーと話者名を追加。"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from ..config import Thresholds
from ..db import repo, repo_phase3
from ..db.models import AudioChunk, Segment
from .dedupe import Candidate, Decision, decide_pair
from .echo import detect_echo
from .normalize import normalize, normalize_words, segment_refs


@dataclass(frozen=True)
class MergeReport:
    transcript_version: int
    kept: int
    dropped: int
    echo: int


def _candidates(segments: list[Segment], chunks: Mapping[str, AudioChunk]) -> list[Candidate]:
    return [
        Candidate(s.id, s.chunk_id, s.start_ms, s.end_ms, s.normalized_text or normalize(s.text), normalize_words(s.text), s.confidence or 0.0,
                  chunks[s.chunk_id].sequence_no if s.chunk_id in chunks else 0)
        for s in segments
    ]


def _near_shared_boundary(a: Candidate, b: Candidate, chunks: Mapping[str, AudioChunk], window_ms: int) -> bool:
    """2 つの行が、続いた Chunk の境界の前後 window_ms に両方とも掛かるか（基本設計 §11.3）。

    同じ音声が 2 度文字起こしされるのは、Overlap を付けた境界だけ。付けるのは、連番が隣り合い、前の Chunk の終わりが次の Chunk の始まりと
    一致するとき（jobs/handlers.py handle_transcribe）。それ以外の行は、時刻と文面が重なっても別の発話
    """
    first, second = sorted((chunks[a.chunk_id], chunks[b.chunk_id]), key=lambda c: c.sequence_no)
    if second.sequence_no - first.sequence_no != 1 or first.end_offset_ms != second.start_offset_ms:
        return False
    boundary = second.start_offset_ms
    return all(s.start_ms <= boundary + window_ms and s.end_ms >= boundary - window_ms for s in (a, b))


def resolve_source(segments: list[Segment], th: Thresholds, chunks: Mapping[str, AudioChunk] | None = None) -> dict[str, str]:
    """1 source 分。戻り値は segment_id → merge_reason（'kept' または 'dup_of:<id>'）。
    chunks は chunk_id → Chunk。重複とみなすのを続いた Chunk の境界の近くだけにするのと、確信度が同点のとき先行 Chunk を残すのに使う
    （渡さなければ、どの Chunk の間も比べ、先に始まる側を残す）。"""
    cands = sorted(_candidates(segments, chunks or {}), key=lambda c: (c.start_ms, c.end_ms, c.id))
    reason: dict[str, str] = {c.id: "kept" for c in cands}
    dropped: list[tuple[Candidate, Candidate]] = []      # 外した順の（外した行, 代わりに残した行）

    def decide(a: Candidate, b: Candidate) -> Decision:
        if chunks is not None and not _near_shared_boundary(a, b, chunks, th.merge_window_ms):
            return "keep_both"
        return decide_pair(a, b, overlap_ratio=th.merge_time_overlap_ratio, text_similarity=th.merge_text_similarity,
                           containment_min=th.merge_containment_min_ratio, containment_max=th.merge_containment_max_ratio)

    for i, a in enumerate(cands):
        if reason[a.id] != "kept":
            continue
        for j in range(i + 1, len(cands)):      # 残りを複製しない（書き込みトランザクションの中で走る。窓の外に出たら抜ける）
            b = cands[j]
            if b.start_ms > a.end_ms + th.merge_window_ms:
                break
            if reason[b.id] != "kept":
                continue
            d = decide(a, b)
            if d == "keep_a":
                reason[b.id] = f"dup_of:{a.id}"
                dropped.append((b, a))
            elif d == "keep_b":
                reason[a.id] = f"dup_of:{b.id}"
                dropped.append((a, b))
                break
    # 代わりに残した行が、後で別の行に置き換わっていれば、外した行を見直す。置き換えた行の重複とは限らない（同じ Chunk の別の発話など）ので、
    # 外したままにすると、その発話がどの行にも残らない。残っている行のどれかの重複なら外したまま（指す先だけを変える）、どれとも重複しなければ残す。
    # 後に外した行から見る（代わりの行が見直しで戻れば、その重複は外したままでよい）。残した行はもう外さないので、1 回で終わる
    for lost, winner in reversed(dropped):
        if reason[winner.id] == "kept":
            continue
        cover = next((k for k in cands if reason[k.id] == "kept" and decide(lost, k) != "keep_both"), None)
        reason[lost.id] = "kept" if cover is None else f"dup_of:{cover.id}"
    return reason


def run_merge(conn: sqlite3.Connection, meeting_id: str, th: Thresholds) -> MergeReport:
    meeting = repo.get_meeting(conn, meeting_id)
    if meeting is None:
        raise ValueError(f"meeting not found: {meeting_id}")
    new_version = meeting.transcript_version + 1
    # 撮り直した Chunk の結果を入れ替える。版を上げるのと同じトランザクションなので、失敗すれば公開中の版が残る（Phase 2 §18）。
    # 消した行を引用している要約は書き換えない（Phase 2 基本設計 §12.7。クライアントが生成時の引用として出す）
    repo.promote_replacements(conn, meeting_id)
    all_segments = repo.list_segments(conn, meeting_id)
    chunks = {c.id: c for c in repo.list_chunks(conn, meeting_id)}
    for s in all_segments:
        if s.normalized_text is None:
            s.normalized_text = normalize(s.text)
            conn.execute("UPDATE transcript_segments SET normalized_text = ? WHERE id = ?", (s.normalized_text, s.id))
    kept_by_source: dict[str, list[Segment]] = {"mic": [], "system": []}
    reasons: dict[str, str] = {}
    for source in ("mic", "system"):
        segs = [s for s in all_segments if s.source == source]
        r = resolve_source(segs, th, chunks)
        reasons.update(r)
        kept_by_source[source] = [s for s in segs if r[s.id] == "kept"]
    echo = detect_echo(kept_by_source["mic"], kept_by_source["system"], overlap_ratio=th.echo_time_overlap_ratio, text_similarity=th.echo_text_similarity)
    for mic_id, sys_id in echo.items():
        reasons[mic_id] = f"echo_of:{sys_id}"
    kept = dropped = 0
    for sid, reason in reasons.items():
        if reason == "kept":
            repo.set_merge_result(conn, sid, new_version, "kept")
            kept += 1
        else:
            repo.set_merge_result(conn, sid, None, reason)
            dropped += 1
    repo.update_meeting(conn, meeting_id, transcript_version=new_version)
    return MergeReport(new_version, kept, dropped, len(echo))


@dataclass(frozen=True)
class TranscriptLine:
    segment_id: str
    source: str
    start_ms: int
    end_ms: int
    text: str
    speaker_id: str | None = None
    speaker_name: str | None = None
    language: str | None = None


@dataclass(frozen=True)
class Gap:
    source: str
    start_ms: int
    end_ms: int


def render_lines(conn: sqlite3.Connection, meeting_id: str, version: int) -> tuple[list[TranscriptLine], list[Gap]]:
    """確定 transcript を時系列に並べ、stt_status='failed' の Chunk を gap として返す。

    STT の再実行で失敗し、前の行を残した Chunk は gap にしない（Phase 2 §18 render_lines）。
    """
    segs = repo.list_segments(conn, meeting_id, merged_version=version)
    names = {sp.label: sp.name for sp in repo_phase3.list_speakers(conn, meeting_id)}
    lines = [TranscriptLine(s.id, s.source, s.start_ms, s.end_ms, s.text, s.speaker_id,
                            names.get(s.speaker_id) if s.speaker_id else None, s.language) for s in segs]
    # merge を通った行（merge_reason が付く）だけを数える。版は問わない（前の版から残した行も文字起こしはできている）。
    # merge を通っていない Live の行はどの版にも載らないので、数えると STT に失敗した Chunk の gap を隠す
    with_rows = {s.chunk_id for s in repo.list_segments(conn, meeting_id) if s.merge_reason is not None}
    gaps = [Gap(c.source, c.start_offset_ms, c.end_offset_ms)
            for c in repo.list_chunks(conn, meeting_id) if c.stt_status == "failed" and c.id not in with_rows]
    return lines, gaps


def format_for_llm(lines: list[TranscriptLine], gaps: list[Gap]) -> str:
    """[mm:ss] [source] [S1:名前] [seg:id] text。話者は割当済みのときだけ付ける（Invariant 9）。"""
    refs = segment_refs(ln.segment_id for ln in lines)
    rows: list[tuple[int, str]] = []
    for ln in lines:
        speaker = ""
        if ln.speaker_id:
            speaker = f" [{ln.speaker_id}:{ln.speaker_name}]" if ln.speaker_name else f" [{ln.speaker_id}]"
        rows.append((ln.start_ms, f"[{_mmss(ln.start_ms)}] [{ln.source}]{speaker} [seg:{refs[ln.segment_id]}] {ln.text}"))
    for g in gaps:
        rows.append((g.start_ms, f"[{_mmss(g.start_ms)}] [{g.source}] [seg:—] （この区間は文字起こしに失敗しました）"))
    rows.sort(key=lambda r: r[0])
    return "\n".join(r[1] for r in rows)


def _mmss(ms: int) -> str:
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"
```

---

# 15. プロンプト `llm/prompts.py`（変更）

混在会議と話者ラベルの扱いを追加。`PROMPT_VERSION` を `v2` に上げる（`meeting_summary_versions.prompt_version` で追跡できる）。

```python
# minutes_local/llm/prompts.py
"""prompt_version v2：混在言語と話者ラベルの注記を追加。"""
from __future__ import annotations

PROMPT_VERSION = "v2"

SYSTEM_JA = (
    "あなたは会議の文字起こしから議事録を作成するアシスタントです。"
    "出力は必ず指定された JSON スキーマに従ってください。"
    "文字起こしに書かれていない決定事項・担当者・期限を作ってはいけません。"
    "各項目の sourceSegmentIds には、根拠となる行の [seg:XXXXXXXX] の XXXXXXXX を必ず 1 つ以上入れてください。"
    "話者名を推測してはいけません。行頭の [S1:名前] のように名前が明示されている場合のみ、その名前を担当者に使ってよいです。"
    "名前のないラベル（[S2] など）は担当者として使わず null にしてください。"
)

SYSTEM_EN = (
    "You create meeting minutes from a transcript. Output must follow the given JSON schema. "
    "Never invent decisions, assignees, or deadlines that are not in the transcript. "
    "Every item must cite at least one [seg:XXXXXXXX] id in sourceSegmentIds. "
    "Do not guess speaker names; use a name as assignee only when it appears explicitly as [S1:Name]. "
    "Labels without a name (e.g. [S2]) must not be used as assignees; set assignee to null."
)

MIXED_NOTE_JA = "この会議には日本語と英語が混在しています。議事録は日本語で書き、他言語の発言を引用する場合は原文のまま引用してください。"
MIXED_NOTE_EN = "This meeting mixes Japanese and English. Write the minutes in English; quote utterances in other languages verbatim."


def system_prompt(language: str, mixed: bool = False) -> str:
    base = SYSTEM_EN if language == "en" else SYSTEM_JA
    if not mixed:
        return base
    return base + " " + (MIXED_NOTE_EN if language == "en" else MIXED_NOTE_JA)


def map_prompt(transcript_text: str, window_index: int, window_total: int) -> str:
    head = "" if window_total == 1 else f"（これは会議の {window_index + 1}/{window_total} 番目の区間です）\n"
    return f"{head}以下の文字起こしから議事録 JSON を作成してください。\n\n{transcript_text}"


def reduce_prompt(partials_json: list[str]) -> str:
    joined = "\n\n".join(f"--- 区間 {i + 1} ---\n{p}" for i, p in enumerate(partials_json))
    return (
        "以下は同じ会議を区間ごとに要約した JSON です。重複を統合し、会議全体の議事録 JSON を 1 つ作成してください。"
        "sourceSegmentIds・quote・evidenceSpan は、元の値を一字も変えずにそのまま引き継いでください。\n\n" + joined
    )
```

`llm/map_reduce.py` の `synthesize` は `system_prompt(language)` を内部で呼んでいるため、混在注記を渡すには `synthesize` の引数を増やす必要がある。`map_reduce.py` は変更禁止としたので、`handle_summary` は `language` に `"ja"` / `"en"` を渡し、混在注記は `synthesize` の `transcript_text` 先頭に 1 行として前置する（§21）。`system_prompt(language, mixed)` の `mixed` はブラウザ側の表示用と将来の `map_reduce` 改修に備えた拡張点である。

---

# 16. コーデック `storage/codec.py` とファイル入出力 `storage/files.py`（変更）

```python
# minutes_local/storage/codec.py
"""音声コーデック抽象。FLAC は soundfile（libsndfile）を遅延 import。Fake は検証ロジックのテスト用。"""
from __future__ import annotations

import io
import struct
from typing import Protocol


class AudioCodec(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def extension(self) -> str: ...
    def encode(self, pcm: bytes) -> bytes: ...
    # 壊れた入力は ValueError で返す（read_pcm が InvalidWavError に包む）。max_samples を渡したら、それを超える分は復号しない
    # （返すのは最大 max_samples + 1 サンプル。超えたかどうかは read_pcm が長さで判定する。全量を PCM にしてから比べない）
    def decode(self, data: bytes, max_samples: int | None = None) -> bytes: ...
    # max_samples サンプルの音声を符号化したファイルの最悪の大きさ。read_pcm はこれを超えて読まない（全量を読み込む前に断る）
    def max_encoded_bytes(self, max_samples: int) -> int: ...


class FakeCodec:
    """マジック + サンプル数 + 無圧縮 PCM。corrupt=True で復元不一致を再現する。"""
    name = "fake"
    extension = ".fake"
    MAGIC = b"MLFK"

    def __init__(self, corrupt: bool = False) -> None:
        self.corrupt = corrupt

    def encode(self, pcm: bytes) -> bytes:
        return self.MAGIC + struct.pack("<I", len(pcm)) + pcm

    def max_encoded_bytes(self, max_samples: int) -> int:
        return 8 + max_samples * 2

    def decode(self, data: bytes, max_samples: int | None = None) -> bytes:
        if len(data) < 8 or data[:4] != self.MAGIC:
            raise ValueError("not a fake container")
        n, = struct.unpack_from("<I", data, 4)
        if max_samples is not None:
            n = min(n, (max_samples + 1) * 2)
        pcm = data[8:8 + n]
        if self.corrupt and pcm:
            return pcm[:-2] + b"\x00\x00"
        return pcm


class FlacCodec:
    name = "flac"
    extension = ".flac"

    def encode(self, pcm: bytes) -> bytes:
        import numpy as np  # type: ignore[import-not-found]
        import soundfile as sf  # type: ignore[import-not-found]
        buf = io.BytesIO()
        sf.write(buf, np.frombuffer(pcm, dtype=np.int16), 16000, format="FLAC", subtype="PCM_16")
        return buf.getvalue()

    def max_encoded_bytes(self, max_samples: int) -> int:
        """最悪の符号化の大きさ。圧縮の効かない音声は verbatim になり、PCM（16 bit・モノラルで 2 バイト/サンプル）に、フレームごとの
        見出し・CRC と subframe の見出し（合わせて 20 バイト以下）が付く。FLAC のブロックは最小 16 サンプルなので 16 サンプルごとに
        20 バイトを見込む（libsndfile の既定のブロックは 4096 サンプルで、実際の余分ははるかに小さい）。メタデータ（STREAMINFO・
        padding・コメント・シークテーブル）に 1 MiB を見込む。ファイルのヘッダの長さは使わない（壊れていると信じられない）"""
        return max_samples * 2 + (max_samples // 16 + 1) * 20 + (1 << 20)

    def decode(self, data: bytes, max_samples: int | None = None) -> bytes:
        import numpy as np  # type: ignore[import-not-found]
        import soundfile as sf  # type: ignore[import-not-found]
        # 読むフレーム数を上限 + 1 で止める（ヘッダのフレーム数は壊れていると信じられない。-1 は全量）
        frames = -1 if max_samples is None else max_samples + 1
        try:
            with sf.SoundFile(io.BytesIO(data)) as f:
                # チャンネル数とサンプルレートは復号の前に見る。復号はフレーム数 × チャンネル数を確保するので、多チャンネルのファイルを
                # 読んでから先頭のチャンネルだけを使うと、上限（max_samples・max_encoded_bytes はモノラル前提）の何倍も確保してしまう。
                # 書くのはモノラルだけ（encode）なので、それ以外は壊れたファイルとして断る
                if f.channels != 1:
                    raise ValueError(f"unexpected channel count {f.channels}")
                if f.samplerate != 16000:
                    raise ValueError(f"unexpected sample rate {f.samplerate}")
                audio = f.read(frames=frames, dtype="int16")
        except RuntimeError as e:
            # 壊れたファイルの libsndfile の例外（RuntimeError 系）を、AudioCodec.decode の約束どおり ValueError にそろえる。
            # read_pcm はこれを InvalidWavError に変えるので、呼び出し側（修復判定・STT）は 1 種類の例外だけを扱えばよい
            raise ValueError(f"flac decode failed: {e}") from e
        return np.asarray(audio, dtype=np.int16).tobytes()


def codec_for_extension(ext: str, codec: AudioCodec | None) -> AudioCodec | None:
    if ext == ".wav":
        return None
    if codec is not None and codec.extension == ext:
        return codec
    return None
```

```python
# minutes_local/storage/files.py
"""録音ファイルの原子的書き込み、sha256、WAV ヘッダ検証。Phase 3 で利用者階層とコーデック分岐を追加。"""
from __future__ import annotations

import errno
import hashlib
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .codec import AudioCodec

WAV_HEADER_BYTES = 44
WAV_SAMPLE_RATE = 16000
WAV_CHANNELS = 1
WAV_BITS = 16


class InvalidWavError(ValueError):
    pass


class PcmTooLongError(ValueError):
    """read_pcm の max_samples を超える音声。壊れた音声（InvalidWavError）とは分ける（呼び出し側は Chunk を飛ばさずに断る）。"""


@dataclass(frozen=True)
class WavHeader:
    data_bytes: int
    sample_count: int


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_wav_header(data: bytes) -> WavHeader:
    """PCM16 / mono / 16kHz 固定仕様に準拠していなければ InvalidWavError。"""
    if len(data) < WAV_HEADER_BYTES:
        raise InvalidWavError(f"too short: {len(data)} bytes")
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE" or data[12:16] != b"fmt " or data[36:40] != b"data":
        raise InvalidWavError("missing RIFF/WAVE/fmt/data markers")
    riff_size, = struct.unpack_from("<I", data, 4)
    fmt_size, audio_format, channels, sample_rate, byte_rate, block_align, bits = struct.unpack_from("<IHHIIHH", data, 16)
    data_bytes, = struct.unpack_from("<I", data, 40)
    if fmt_size != 16 or audio_format != 1:
        raise InvalidWavError(f"not PCM (fmt_size={fmt_size}, format={audio_format})")
    if channels != WAV_CHANNELS or sample_rate != WAV_SAMPLE_RATE or bits != WAV_BITS:
        raise InvalidWavError(f"unexpected format ch={channels} sr={sample_rate} bits={bits}")
    if block_align != 2 or byte_rate != 32000:
        raise InvalidWavError("blockAlign/byteRate mismatch")
    if riff_size != 36 + data_bytes:
        raise InvalidWavError("riff size mismatch")
    if WAV_HEADER_BYTES + data_bytes != len(data):
        raise InvalidWavError(f"data size {data_bytes} != actual {len(data) - WAV_HEADER_BYTES}")
    if data_bytes == 0 or data_bytes % 2:
        raise InvalidWavError(f"empty or odd-sized PCM16 data: {data_bytes} bytes")
    return WavHeader(data_bytes=data_bytes, sample_count=data_bytes // 2)


def build_wav(pcm: bytes) -> bytes:
    """テストと FLAC 復元用。PCM16 LE バイト列に 44 バイトヘッダを付ける。"""
    data_bytes = len(pcm)
    header = b"RIFF" + struct.pack("<I", 36 + data_bytes) + b"WAVE" + b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, WAV_CHANNELS, WAV_SAMPLE_RATE, 32000, 2, WAV_BITS
    ) + b"data" + struct.pack("<I", data_bytes)
    return header + pcm


def chunk_relative_path(meeting_id: str, source: str, sequence_no: int, user_id: str = "local") -> str:
    """Phase 3：recordings/{userId}/{meetingId}/{source}/{seq}.wav（§2.5）。"""
    return f"recordings/{user_id}/{meeting_id}/{source}/{sequence_no:06d}.wav"


def meeting_dir(meeting_id: str, user_id: str = "local") -> str:
    return f"recordings/{user_id}/{meeting_id}"


def sync_fd(fd: int) -> None:
    """fd の内容を、電源断でも失われないところまで書き出す。

    macOS の fsync は、記憶装置の書き込みキャッシュに渡すところまでしか待たない（man 2 fsync）。その先は F_FULLFSYNC で頼む。
    頼めないファイルシステム（ネットワーク共有など）では fsync までで成功とする。書き出しそのものの失敗は、どちらも呼び出し側へ上げる
    """
    os.fsync(fd)
    if sys.platform != "darwin":
        return
    import fcntl      # Windows には無い
    try:
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOTTY):
            raise


def sync_directories(leaf: Path, top: Path) -> None:
    """leaf から親をたどって top まで（両端を含む。top は leaf の祖先か leaf 自身）のディレクトリを同期する。

    rename とディレクトリの作成は、それを載せているディレクトリを同期するまで、電源断で失われうる。失敗は呼び出し側へ上げる。
    同期の仕組みが無い環境では何もしない：Windows はディレクトリを開いて同期できず、EINVAL・ENOTSUP はファイルシステムが対応していない
    （どちらも、保存に失敗したわけではない）
    """
    if sys.platform.startswith("win"):
        return
    for directory in (leaf, *leaf.parents):
        fd = os.open(directory, os.O_RDONLY)
        try:
            sync_fd(fd)
        except OSError as e:
            if e.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise
        finally:
            os.close(fd)
        if directory == top:
            return


def write_atomic(data_dir: Path, relative_path: str, data: bytes) -> Path:
    """書き込みごとに一意な {path}.{ランダム}.part に書き、fsync 後に rename し、ディレクトリを同期する（Phase 1 §12.1）。

    ディレクトリは、作ったかどうかを問わず data_dir まで同期する。作ったものだけにすると、同期に失敗した後のやり直し
    （ディレクトリは既にある）が、同期しないまま成功を返す
    """
    final = data_dir / relative_path
    final.parent.mkdir(parents=True, exist_ok=True)
    # 同時書き込みで一時ファイルを奪い合わないよう、書き込みごとに一意な .part を使う
    fd, part = tempfile.mkstemp(dir=final.parent, prefix=final.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            sync_fd(f.fileno())
        os.replace(part, final)
    except BaseException:
        Path(part).unlink(missing_ok=True)
        raise
    sync_directories(final.parent, data_dir)
    return final


def _read_at_most(path: Path, limit: int, relative_path: str) -> bytes:
    """path を limit バイトまで読む。超えるファイルは limit + 1 バイトで読むのをやめ、PcmTooLongError で断る（全量を読み込まない）。"""
    with path.open("rb") as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise PcmTooLongError(f"file larger than {limit} bytes: {relative_path}")
    return data


def read_pcm(data_dir: Path, relative_path: str, expected_sha256: str | None = None, codec: AudioCodec | None = None,
             max_samples: int | None = None) -> bytes:
    """WAV または圧縮ファイルを読み、PCM を返す。expected_sha256 は常に WAV 形式での値（§2.4）。

    max_samples を渡すと、それより長い音声は全量を PCM にする前に PcmTooLongError で断る。読む量そのものを上限で止める
    （WAV はヘッダ + PCM の大きさ、圧縮ファイルは codec.max_encoded_bytes。超えれば全量を読まずに断る）。圧縮ファイルはさらに、
    上限 + 1 サンプルで止めた復号の長さで判定する（ヘッダの長さは壊れていると信じられない）
    """
    path = data_dir / relative_path
    if not path.exists():
        raise InvalidWavError(f"file missing: {relative_path}")
    if path.suffix != ".wav" and (codec is None or codec.extension != path.suffix):
        raise InvalidWavError(f"no codec for {path.suffix}: {relative_path}")
    if max_samples is None:
        data = path.read_bytes()
    else:
        limit = (codec.max_encoded_bytes(max_samples) if path.suffix != ".wav" and codec is not None
                 else WAV_HEADER_BYTES + max_samples * 2)
        data = _read_at_most(path, limit, relative_path)
    if path.suffix == ".wav":
        if expected_sha256 is not None and sha256_hex(data) != expected_sha256:
            raise InvalidWavError(f"sha256 mismatch: {relative_path}")
        parse_wav_header(data)
        return data[WAV_HEADER_BYTES:]
    if codec is None:
        raise InvalidWavError(f"no codec for {path.suffix}: {relative_path}")   # 上で確かめ済み（型を絞る）
    try:
        pcm = codec.decode(data, max_samples)
    except ValueError as e:
        raise InvalidWavError(f"decode failed: {relative_path}: {e}") from e
    if max_samples is not None and len(pcm) > max_samples * 2:
        raise PcmTooLongError(f"longer than {max_samples} samples: {relative_path}")
    if expected_sha256 is not None and sha256_hex(build_wav(pcm)) != expected_sha256:
        raise InvalidWavError(f"sha256 mismatch after decode: {relative_path}")
    return pcm
```

---

# 17. バックアップと整合性検査 `storage/backup.py`

| 関数 | 役割 | 落とし穴への対処 |
| --- | --- | --- |
| `create_backup` | `VACUUM INTO` で `minutes-{世代番号}-{epoch ms}.sqlite` を作る | `.part` に書いてから名前を付け替える。書きかけを正規の名前で残さない。世代番号は既存の最大 + 1（同じミリ秒の 2 回目も前の世代を上書きしない） |
| `list_backups` | 完成したバックアップを古い順に返す | ファイル名の世代番号で並べる（時刻で並べると時計の巻き戻りと追いつきで順が入れ替わる）。`.part` と規約外の名前は含めない |
| `prune_backups` | 新しい方から `keep` 世代を残す | 中断で残った `.part` も消す |
| `restore_latest` | 壊れた DB を退避し、復元元にできる最も新しいバックアップを置く | DB に触る前に復旧中の控え（`minutes.sqlite.recovering`）を置き、`build_context` が `rebuild` を終え、起動（`serve`・`doctor`）が復旧の警告を出してから消す（`_warn_recovery` → `finish_recovery`）。途中で止まれば次の起動が控えを見て、DB が無くても初回起動とみなさずにやり直す。警告を出す前に止まったときも、次の起動が作り直し（既存の行は上書きしない）をやり直してもう一度知らせる（そのときの作り直しの件数は 0 のことがある）。コピーは別名に書いてから付け替える。候補ごとに `integrity_check` をかけ、壊れていれば 1 つ古いものへ下がる。空のファイルは検査に通るので、大きさも見る。`integrity_check` は表の無い DB や別のアプリの DB も通すので、`schema_version` が 1 以上・このビルドの最新（`LATEST_SCHEMA_VERSION`）以下であることも確かめ、満たさなければ 1 つ古いものへ下がる（`usable_backup`）。使えるものがなければ DB を置かない（空で起動し、§18 が作り直す）。`users` もバックアップの時点に戻るので、その後に失効させた利用者のトークンがまた通る。運用者は復元の後に、失効させたままにすべき利用者をもう一度消す（§2.5） |
| `Recovery` | 起動時に DB を作り直した記録（復元元・作り直した件数） | `AppContext.recovery` に載せ、`serve` / `doctor` が警告として出す（§22） |

```python
# minutes_local/storage/backup.py
"""VACUUM INTO によるバックアップ、世代管理、起動時の integrity_check と復元。§2.4。"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..db.connection import Database
from ..db.migrations_phase3 import LATEST_SCHEMA_VERSION
from .rebuild import RebuildReport

PREFIX = "minutes-"
SUFFIX = ".sqlite"
PART_SUFFIX = ".part"


@dataclass
class Recovery:
    """起動時に壊れた DB を作り直した記録（§2.4）。serve と doctor が利用者に知らせる。"""
    restored_from: Path | None                                       # 復元元。None は使えるバックアップがなく、空の DB から始めた
    rebuilt: RebuildReport = field(default_factory=RebuildReport)    # 録音ファイルから作り直した件数（build_context が埋める）


def create_backup(db: Database, backups_dir: Path, now: int | None = None) -> Path:
    """`minutes-{世代番号}-{epoch ms}.sqlite` を作る。now は名前に入れる時刻（省略時は現在。定期処理は期日の判定に使った時刻を渡す）。

    世代番号は既存の最大 + 1。並び（世代管理・復元元の選択）は時刻ではなくこの番号で決める。時刻で並べると、時計が戻った後に
    作った世代が前の世代より古い扱いになり、時計が追いつくと元の順に戻るので、どちらの時点でも新しい世代を消す・古い世代から復元する。
    書きかけを正規の名前で残さない。`.part` に書き、終わってから名前を付け替える。途中で失敗・強制終了しても、
    list_backups()（復元元と世代管理の対象）には完成したファイルしか現れない。
    """
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000) if now is None else now
    existing = list_backups(backups_dir)
    gen = (backup_generation(existing[-1]) or 0) + 1 if existing else 1
    while any(backups_dir.glob(f"{PREFIX}{gen}-*{SUFFIX}")):
        gen += 1                                 # 規約外の名前と重なっても前の世代を上書きしない
    target = backups_dir / f"{PREFIX}{gen}-{stamp}{SUFFIX}"
    part = target.with_name(target.name + PART_SUFFIX)
    part.unlink(missing_ok=True)                 # VACUUM INTO は既存のファイルへ書けない
    try:
        # VACUUM INTO はトランザクション外で実行する。読み取り接続でよい。
        with db.read() as conn:
            conn.execute("VACUUM INTO ?", (str(part),))
        os.replace(part, target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return target


def _name_parts(path: Path) -> tuple[int, int] | None:
    """(世代番号, epoch ms)。規約外の名前は None。"""
    if not (path.name.startswith(PREFIX) and path.name.endswith(SUFFIX)):
        return None
    gen, sep, stamp = path.name[len(PREFIX):-len(SUFFIX)].partition("-")
    # ASCII の数字だけを受ける。str.isdigit() は「²」なども真にするが int() は投げ、一覧・定期のバックアップ・復元元の選択が止まる
    if not (sep and _is_ascii_digits(gen) and _is_ascii_digits(stamp)):
        return None
    return int(gen), int(stamp)


def _is_ascii_digits(text: str) -> bool:
    return text.isascii() and text.isdigit()


def backup_generation(path: Path) -> int | None:
    """ファイル名に入っている世代番号。規約外の名前は None。"""
    parts = _name_parts(path)
    return parts[0] if parts is not None else None


def backup_time_ms(path: Path) -> int | None:
    """ファイル名に入っている作成時刻（epoch ms）。規約外の名前は None。期日の判定だけに使い、並びには使わない。"""
    parts = _name_parts(path)
    return parts[1] if parts is not None else None


def list_backups(backups_dir: Path) -> list[Path]:
    """完成したバックアップを世代番号の順（古い順）に返す。書きかけ（.part）と規約外の名前は含めない。

    世代管理・復元元の選択・期日の判定は、この順で揃える。番号はファイル名に残るので、時計が戻っても追いついても変わらない。
    """
    if not backups_dir.exists():
        return []
    numbered = [(_name_parts(p), p) for p in backups_dir.glob(f"{PREFIX}*{SUFFIX}") if p.is_file()]
    return [p for _, p in sorted((parts, p) for parts, p in numbered if parts is not None)]


def prune_backups(backups_dir: Path, keep: int) -> int:
    """新しい方（世代番号の大きい方）から keep 世代を残して消す。前回の中断で残った書きかけ（.part）も消す。
    戻り値は消した世代数。"""
    files = list_backups(backups_dir)
    removed = 0
    for p in files[:-keep] if keep > 0 else files:
        p.unlink(missing_ok=True)
        removed += 1
    if backups_dir.exists():
        for part in backups_dir.glob(f"{PREFIX}*{SUFFIX}{PART_SUFFIX}"):
            part.unlink(missing_ok=True)
    return removed


def integrity_ok(db_path: Path) -> bool:
    if not db_path.exists():
        return True
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            return row is not None and row[0] == "ok"
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        return False


def backup_schema_version(path: Path) -> int | None:
    """バックアップの schema_version（適用済みのマイグレーションの最大番号）。表が無い・読めない・整数でなければ None。

    読み取り専用で開く（検査で復元元のファイルを書き換えない・無いファイルを作らない）。
    """
    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        finally:
            conn.close()
    except (sqlite3.DatabaseError, OSError, ValueError):
        # 表が無い（sqlite3.OperationalError は DatabaseError）・SQLite のファイルでない・パスを URI にできない
        return None
    version = row[0] if row is not None else None
    return version if isinstance(version, int) and not isinstance(version, bool) else None


def usable_backup(path: Path) -> bool:
    """復元元にできるか。空でなく、integrity_check に通り、このアプリのスキーマ（schema_version が 1 以上、このビルドの最新以下）を持つ。

    空のファイルは integrity_check には通るが、会議が 1 件も入っていない。integrity_check は SQLite のファイルとしての健全さしか
    見ないので、表の無い DB や別のアプリの DB も通る。それを復元すると、起動時の migrate が空の DB と同じく表を作り、
    会議の無い DB で始まる（より古い正しいバックアップがあっても使わない）。古い版は復元の後に migrate・apply_phase3 が上げるので通す
    （012 より前の版でも、録音の階層は移し直さずに local_path だけを書き換える。migrations_phase3.MIGRATE_012_DONE）。
    このビルドより新しい版は、このビルドが知らない列・表を持つので断る。
    """
    try:
        if path.stat().st_size == 0 or not integrity_ok(path):
            return False
    except OSError:
        return False
    version = backup_schema_version(path)
    return version is not None and 1 <= version <= LATEST_SCHEMA_VERSION


def recovery_marker(db_path: Path) -> Path:
    """復旧の途中を示す控え。restore_latest が DB に触る前に置き、rebuild を終えて利用者に知らせてから消す（_warn_recovery）。"""
    return db_path.with_name(db_path.name + ".recovering")


def pending_recovery(db_path: Path) -> Recovery | None:
    """前回の復旧が終わっていなければ（控えが残っていれば）その記録。控えが読めなくても復旧中として扱う（復元元は不明）。"""
    marker = recovery_marker(db_path)
    if not marker.exists():
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        # 入れ子の深すぎる JSON は RecursionError（ValueError ではない）。読めない控えとして扱い、起動を止めない
        data = None
    source = data.get("restoredFrom") if isinstance(data, dict) else None
    return Recovery(restored_from=Path(source) if isinstance(source, str) else None)


def finish_recovery(db_path: Path) -> None:
    """rebuild まで終え、利用者に知らせた（__main__ の _warn_recovery）。控えを消す（次の起動は通常どおり）。"""
    recovery_marker(db_path).unlink(missing_ok=True)


def restore_latest(db_path: Path, backups_dir: Path) -> Path | None:
    """壊れた DB を退避し、復元元にできる最も新しいバックアップをコピーする。戻り値は復元元。

    最新のものが壊れていれば 1 つ古いものへ下がる。使えるものが 1 つもなければ None を返し、DB のファイルは置かない
    （呼び出し側が空の DB として開き、録音ファイルから作り直す。§18）。壊れたファイルはどちらの場合も
    `minutes.sqlite.corrupt-{epoch}` に残す。

    users テーブルもバックアップの時点に戻る。バックアップの後に `user remove` で失効させた利用者は行ごと戻り、
    そのトークンがまた通る。運用者は復元の後、失効させたままにすべき利用者を `user remove` でもう一度消す（§2.5・serve の警告）。

    途中で止まっても（退避の後・コピーの途中）次の起動で続きからやり直せるよう、DB に触る前に控え（recovery_marker）を置く。
    控えがあれば open_database_with_recovery は DB が無くても初回起動とみなさない。コピーは別名に書いてから名前を付け替え、
    書きかけの DB を正規の名前で残さない。
    """
    source = next((p for p in reversed(list_backups(backups_dir)) if usable_backup(p)), None)
    marker = recovery_marker(db_path)
    marker_tmp = marker.with_name(marker.name + ".part")
    marker_tmp.write_text(json.dumps({"restoredFrom": str(source) if source is not None else None}), encoding="utf-8")
    os.replace(marker_tmp, marker)
    if db_path.exists():
        shutil.move(str(db_path), str(db_path.with_name(f"{db_path.name}.corrupt-{int(time.time())}")))
    for extra in (db_path.with_name(db_path.name + "-wal"), db_path.with_name(db_path.name + "-shm")):
        extra.unlink(missing_ok=True)
    if source is not None:
        part = db_path.with_name(db_path.name + ".restoring")
        shutil.copy2(source, part)
        os.replace(part, db_path)
    return source
```

---

# 18. 再構築 `storage/rebuild.py` と `meeting.json`

finalize 時に `meeting.json` を書き出し（§20.2）、`doctor --rebuild` がそれと音声ファイルから欠損行を復元する。書くのは会議の行をコミットした後で、書き込みロックを取り直して世代を確かめてから、その時点の会議と Chunk の行で書く（§20.2 `_write_meeting_json`。Phase 2 §21.2 と同じ）。別の世代の録音がある場所には書かない（Phase 2 §10.4 `may_write_snapshot`。書くと、rebuild がその録音を行の会議に登録する）。終了時刻のキーは Phase 1/2 の確定 API と同じ `endedAtEpochMs` で書く（移行 012 が `recordings/local/` へ移すだけの Phase 1/2 の `meeting.json` と同じキーで読める）。会議の作成時に書く控え（Phase 2 §21.2）には終了時刻がなく、その場合 rebuild は `ended_at` を NULL にする（終了時刻を失わない）。`meeting.json` は手で編集・破損しうる外部入力なので、停止理由（`stopReason`）と検出時刻（`stopDetectedAtEpochMs`）は `Meeting` を組み立てる前に組で検証する（`_stop_metadata()`）。未知の停止理由で `Meeting` の検証が失敗したり、範囲外の時刻で SQLite への挿入が `OverflowError` になったりすると、rebuild 全体が止まって他の会議も復元できなくなるためである。停止理由が `manual` / `mic_ended` のどちらかで、検出時刻が確定 API と同じ範囲（0〜2⁶³−1、SQLite INTEGER の上限）の整数（`bool` を除く）のときだけ両方を残し、どちらかが不正なら両方を `None` にする。

停止理由と終了時刻だけでなく、**控えのすべての項目**を同じ方針で扱う。型や範囲が合わない項目は既定値に置き換え、例外にしない。

| 項目 | 合わないときの値 | 判定 |
| --- | --- | --- |
| 最上位 | 控えなし（`{}`）として扱う | JSON として読めない、オブジェクトでない、ファイルが読めない |
| `generation` | 新しい世代を振る | サーバーが振る形でない、`meetingId` がディレクトリの名前と違う（Phase 2 §10.4 `generation_of`）、同じ世代の会議が既にある。合えば行に引き継ぐ（振り直すと、次の rebuild と削除が、その録音を別の世代のものとみなす） |
| `title` | `"復元された会議"` | 空でない文字列でない、UTF-8 にできない（JSON の孤立サロゲート。`_restored_title`） |
| `sessionStartEpochMs` / `nativeSampleRate` / `consentConfirmedAt` | `0` | 0 以上・SQLite INTEGER 内の整数でない（`_int_or`） |
| `endedAtEpochMs` / `totalAudioFrames` | `NULL` | 同上 |
| `stopReason` と `stopDetectedAtEpochMs` | 組ごと `NULL` | `_stop_metadata()` |
| `chunks` | 空（時刻は下の仮定で補う） | 配列でない。要素がオブジェクトでない・`source` が `mic` / `system` でない・`sequenceNo` が整数でない要素は、その要素だけ捨てる |
| `chunks[].startOffsetMs` | `sequenceNo × 30000` | 整数でない。30 秒の Chunk が隙間なく並んでいたと仮定する（一時停止があった会議では時刻がずれる。控えがあれば起きない） |
| `chunks[].endOffsetMs` | `start + 実際の長さ` | 整数でない |
| `chunks[].vadScore` / `hasVoice` | `0.0` / `True` | 0〜1 の数値でない / 真偽値でない。有音かどうか分からなければ有音として扱う（Invariant 7） |
| `chunks[].sha256` | — | 文字列で、ファイルの値と違えばそのファイルを復元しない（`skipped_files`） |

利用者（`local_user_id`）は控えの `localUserId` ではなく**ディレクトリの階層**（`recordings/{userId}/…`）で決める。ファイルの置き場所と所有者が食い違うと、以後の Chunk が別の階層に書かれる。

復元する会議の状態は `_restored_status()` が決める（§2.4）。確定時の控えには終了時刻が入るので、有効な終了時刻（SQLite INTEGER に収まる 0 以上の整数）があれば `finalized`、作成時の控えのままなら `recording`、控えが読めない・終了時刻が不正な値なら `recording`（確定したかが分からない。確定 API は終了時刻を検証してから控えを書くので、不正な値は控えが壊れた印。§2.4 の既知の制限）。

圧縮ファイルから作り直す Chunk の行には、`codec` と `sha256_flac`（検証したのと同じバイト列の sha256）も記録する。`sha256` は復元した WAV の値のまま。控えが読めるかどうかにはよらない（控えは後から失われることもある）。Phase 2 の `repo.upsert_chunk` は Phase 3 が足した列を書かないので、`AudioChunk` に渡すだけでは残らず、続けて `repo.update_chunk` で書く。残らないと、`codec` は既定の `wav` になり、健全な圧縮ファイルを欠損とみなし（§8 `chunk_file_intact`）、圧縮済みの Chunk をもう一度圧縮の対象にする。`sha256_flac` が無いと、控えを失った会議の録音を登録済みの内容だと確かめられず（Phase 2 §10.4 `may_write_snapshot`）、控えを書き直せない。

rebuild を呼ぶのは 2 か所だけである。`doctor --rebuild`（データディレクトリのロックを取ってから。§22）と、`build_context` の起動時の復旧（壊れた DB を復元した直後。§22）。動いているサーバーと並行して呼ばない。

```python
# minutes_local/storage/rebuild.py
"""recordings/ の走査による meetings / audio_chunks の再構築。既存行は上書きしない。§2.4。"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeGuard

from ..auth.users import LOCAL_USER_ID
from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Meeting
from .codec import AudioCodec
from .deletion import DELETED_DIR, generation_of, is_set_aside, put_back_kept
from .files import WAV_HEADER_BYTES, build_wav, parse_wav_header, sha256_hex, write_atomic
from .files import meeting_dir as meeting_rel_dir


@dataclass
class RebuildReport:
    meetings_created: int = 0
    meetings_finalized: int = 0     # 既存の確定前の行（確定前のバックアップから戻した）を控えに合わせて finalized にした数
    chunks_created: int = 0
    chunks_relinked: int = 0        # 既存の行が指すファイルがなく、同じ音声の別のファイル（圧縮後の FLAC など）へ向け直した数
    chunks_marked_missing: int = 0
    chunks_reverified: int = 0      # 前に missing にした行のファイルが戻り（直り）、行の内容と一致したので verified に戻した数
    skipped_files: list[str] | None = None
    # 走査した会議の所有者（ディレクトリの利用者 ID）のうち、users に行が無いもの（local を除く）。その会議はどのトークンからも
    # 見えない（404）。DB を失って users が空になった・その利用者を追加する前のバックアップから戻した場合に起きる。§2.5
    owners_without_user: list[str] = field(default_factory=list)
    # 会議の行と違う世代の録音が置いてある（同じ世代だと確かめられないものを含む）会議のディレクトリ。data_dir からの相対パス。
    # 古いバックアップから戻した行と、その後に同じ ID で録り直した録音の組で起きる。行にも録音にも手を付けていない
    other_recordings: list[str] = field(default_factory=list)


def write_meeting_json(data_dir: Path, meeting: Meeting, chunks: list[AudioChunk]) -> Path:
    """finalize 時のスナップショット。Phase 1 §13 の規約。キーは Phase 2 の meeting.json に Chunk 一覧と利用者を足したもの。

    write_atomic で書く（書き込みごとに一意な一時ファイル + fsync、Phase 1 §12.1）。同時 finalize が同じ一時ファイルを奪い合わない。
    """
    payload: dict[str, Any] = {
        "meetingId": meeting.id, "generation": meeting.generation, "localUserId": meeting.local_user_id, "title": meeting.title,
        "sessionStartEpochMs": meeting.session_start_epoch_ms, "nativeSampleRate": meeting.native_sample_rate,
        "consentConfirmedAt": meeting.consent_confirmed_at, "endedAtEpochMs": meeting.ended_at,
        "totalAudioFrames": meeting.total_audio_frames,
        "stopReason": meeting.stop_reason, "stopDetectedAtEpochMs": meeting.stop_detected_at,
        "chunks": [{"source": c.source, "sequenceNo": c.sequence_no, "startOffsetMs": c.start_offset_ms,
                    "endOffsetMs": c.end_offset_ms, "sampleCount": c.sample_count, "sha256": c.sha256,
                    "vadScore": c.vad_score, "hasVoice": c.has_voice} for c in chunks],
    }
    rel = f"{meeting_rel_dir(meeting.id, meeting.local_user_id)}/meeting.json"
    return write_atomic(data_dir, rel, json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8"))


# 録音ファイル 1 つの音声の上限（サンプル数）。録音の Chunk は 30 秒（480,000 サンプル。Phase 1 §8）で、その 10 倍を見込む。
# rebuild は利用者のディスク上のファイルを読む（壊れた・別の版が書いた・手で置いたものでありうる）。超えるファイルは全量を読まずに
# 飛ばし（skipped_files）、残りの復元を続ける。上限なしに読むと、1 つの巨大なファイルで起動時の復元がメモリを使い切って止まる
REBUILD_MAX_CHUNK_SAMPLES = 480_000 * 10


def _read_chunk_file(path: Path, codec: AudioCodec | None) -> bytes | None:
    """録音ファイルを上限（REBUILD_MAX_CHUNK_SAMPLES を符号化した最悪の大きさ）まで読む。超える・読めないときは None。

    大きさを stat で確かめてから読むと、その間に置き換わったファイルを全量読む。読む量そのものを上限 + 1 バイトで止める（read_pcm と同じ）
    """
    max_samples = REBUILD_MAX_CHUNK_SAMPLES
    limit = (codec.max_encoded_bytes(max_samples) if codec is not None and codec.extension == path.suffix
             else WAV_HEADER_BYTES + max_samples * 2)
    try:
        with path.open("rb") as fh:
            data = fh.read(limit + 1)
    except OSError:
        return None
    return data if len(data) <= limit else None


def _chunk_from_file(path: Path, codec: AudioCodec | None) -> tuple[int, str, bytes] | None:
    """(sample_count, wav_sha256, pcm) をファイルから復元。読めない・上限を超えるときは None。"""
    data = _read_chunk_file(path, codec)
    if data is None:
        return None
    return _chunk_from_bytes(path, data, codec)


def _chunk_from_bytes(path: Path, data: bytes, codec: AudioCodec | None) -> tuple[int, str, bytes] | None:
    """読んだ内容 data（path の拡張子で形式を決める）から (sample_count, wav_sha256, pcm) を復元。形式が合わない・上限を超えるときは None。

    圧縮ファイルの復号は上限 + 1 サンプルで止める（codec.decode の max_samples）。ファイルの大きさが上限に収まっても、
    符号化の形式によっては復号した PCM がはるかに大きくなりうる
    """
    max_samples = REBUILD_MAX_CHUNK_SAMPLES
    if path.suffix == ".wav":
        try:
            h = parse_wav_header(data)
        except ValueError:
            return None
        if h.sample_count > max_samples:
            return None
        return h.sample_count, sha256_hex(data), data[WAV_HEADER_BYTES:]
    if codec is not None and codec.extension == path.suffix:
        try:
            pcm = codec.decode(data, max_samples)
        except ValueError:
            return None
        if not pcm or len(pcm) > max_samples * 2:
            return None
        return len(pcm) // 2, sha256_hex(build_wav(pcm)), pcm
    return None


# ---- meeting.json の読み取り ----
# 控えは利用者のディスク上のファイルで、壊れている・手で書き換えられている・別の版が書いたものでありうる。
# 項目ごとに型と範囲を確かめ、合わなければ既定値に置き換える。1 つの会議の壊れた控えで rebuild 全体（1 トランザクション）を止めない

# meeting.json の上限（バイト）。書くのは会議 1 件の項目と Chunk の一覧で、最長の会議（4 時間・2 source・30 秒の Chunk で 960 件、
# 1 件 300 バイト前後）でも 300 KB ほど。超えるものは控えとして読まない（壊れた・手で置いた巨大なファイルで起動時の復旧がメモリを使い切らない）
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024


def _load_snapshot(path: Path) -> dict[str, Any]:
    """meeting.json を読む。ない・読めない・上限（MAX_SNAPSHOT_BYTES）を超える・最上位がオブジェクトでないときは空（控えなしとして復元する）。

    大きさを stat で確かめてから読むと、その間に置き換わったファイルを全量読む。読む量そのものを上限 + 1 バイトで止める（_read_chunk_file と同じ）
    """
    try:
        with path.open("rb") as f:
            raw = f.read(MAX_SNAPSHOT_BYTES + 1)
        if len(raw) > MAX_SNAPSHOT_BYTES:
            return {}
        # UnicodeDecodeError は ValueError のサブクラス
        loaded = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        # 入れ子の深すぎる JSON は ValueError ではなく RecursionError になる。1 つの会議の控えで rebuild・起動時の復旧を止めない
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _is_sqlite_epoch_ms(value: object) -> TypeGuard[int]:
    """確定 API と同じく 0 以上の整数で、SQLite INTEGER に収まるか（範囲外は insert で OverflowError）。"""
    # bool は int のサブクラスなので明示的に除く
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 2**63 - 1


def _int_or(value: object, default: int) -> int:
    """0 以上で SQLite INTEGER に収まる整数ならその値、そうでなければ default。"""
    return value if _is_sqlite_epoch_ms(value) else default


def _restored_title(value: object) -> str:
    """空でなく UTF-8 にできる文字列ならその値、そうでなければ「復元された会議」。
    JSON の孤立サロゲート（"\\ud800"）は str として読めるが、SQLite への挿入で UnicodeEncodeError になり rebuild 全体が止まる。"""
    if not isinstance(value, str) or not value:
        return "復元された会議"
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return "復元された会議"
    return value


def _chunk_offsets(mc: dict[str, Any], seq: int, duration: int) -> tuple[int, int] | None:
    """Chunk の開始・終了時刻を組で検証する。控えの値（終了が不正・欠落なら開始 + 長さで補う）が、両方とも SQLite INTEGER に収まり
    終了 >= 開始なら採用する。そうでなければ、30 秒の Chunk が隙間なく並んでいたと仮定した値（Phase 1 §14 の Chunk 長）にする。
    個別の検証だけでは、範囲内の開始 + 長さが上限を超えたり終了が開始より前になったりして、挿入（OverflowError）で rebuild 全体が止まる。
    既定の値も収まらない（連番が大きすぎる）ときは None（呼び出し側がファイルを飛ばす）。
    """
    start, end = mc.get("startOffsetMs"), mc.get("endOffsetMs")
    if isinstance(start, int) and _is_sqlite_epoch_ms(start):
        if not (isinstance(end, int) and _is_sqlite_epoch_ms(end)):
            end = start + duration                       # 終了だけ不正・欠落なら開始 + 長さで補う（従来どおり）
        if _is_sqlite_epoch_ms(end) and end >= start:
            return start, end
    fallback = seq * 30000
    return (fallback, fallback + duration) if _is_sqlite_epoch_ms(fallback + duration) else None


def _stop_metadata(meta: dict[str, Any]) -> tuple[str | None, int | None]:
    """meeting.json の停止理由と検出時刻を組で検証する。片方でも不正なら両方 None（Meeting の検証で rebuild 全体を止めない）。"""
    reason, detected = meta.get("stopReason"), meta.get("stopDetectedAtEpochMs")
    if reason in ("manual", "mic_ended") and _is_sqlite_epoch_ms(detected):
        return reason, detected
    return None, None


def _restored_status(meta: dict[str, Any]) -> str:
    """復元する会議の状態。確定時の控えには有効な終了時刻（SQLite INTEGER に収まる 0 以上の整数）が入る。

    終了時刻が不正な値（範囲外・整数でない）の控えは、確定したかが分からないものとして recording にする。確定 API は終了時刻を
    検証してから控えを書くので、不正な値は控えが壊れた・書き換えられた印で、確定の根拠にしない（finalized にすると録音を失う側に倒れる）。

    控えが作成時のまま（終了時刻なし）なら recording に戻す。ブラウザは未送信の Chunk と確定の要求をまだ持っていて、
    finalized にすると Chunk の PUT を 409 で断ってしまう（Recording-First）。確定は Phase 1 の Recovery がやり直す。
    控えそのものが読めない会議も recording にする。確定したかが分からない（_snapshot_finalized と同じく、読めない控えを確定の
    根拠にしない）。finalized にすると、まだ送信中のブラウザの Chunk を断り、録音を失う。ブラウザが確定を終えていた会議は
    recording のまま止まり、文字起こしされない（既知の制限。§2.4）。
    """
    return "finalized" if _snapshot_finalized(meta) else "recording"


PRE_FINALIZE_STATUSES = ("created", "recording", "finalizing")


def _snapshot_finalized(meta: dict[str, Any]) -> bool:
    """控えが確定時のもの（終了時刻が有効な SQLite の epoch 値）か。読めない控え（空）も、終了時刻が不正な控えも確定とみなさない
    （確定したかが分からない。既存の行を動かす根拠にも、新しい行を finalized にする根拠にもしない）。"""
    return _is_sqlite_epoch_ms(meta.get("endedAtEpochMs"))


def _snapshot_chunks(meta: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    """控えの Chunk 一覧を (source, sequenceNo) で引けるようにする。形の合わない要素は捨てる。"""
    raw = meta.get("chunks")
    out: dict[tuple[str, int], dict[str, Any]] = {}
    for c in raw if isinstance(raw, list) else []:
        if isinstance(c, dict) and c.get("source") in ("mic", "system") and _is_sqlite_epoch_ms(c.get("sequenceNo")):
            out[(c["source"], c["sequenceNo"])] = c
    return out


def _vad_score(value: object) -> float:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1
    return float(value) if ok else 0.0      # type: ignore[arg-type]


def _codec_of(path: Path) -> str:
    return "wav" if path.suffix == ".wav" else ("flac" if path.suffix == ".flac" else "fake")


def _file_matches_chunk(path: Path, chunk: AudioChunk, codec: AudioCodec | None) -> bool | None:
    """path が chunk の音声として読めるか。True：読めて内容が行と一致。False：ない・読めない・形式が壊れている・内容が違う。
    None：この環境では確かめられない（圧縮ファイルで、行に sha256_flac がなく codec も合わない）。健全かもしれないので壊れた扱いにしない。
    """
    if path.suffix != ".wav" and chunk.sha256_flac is not None:
        # 圧縮ファイルは行に控えたファイルの sha256 と比べる（codec がなくても確かめられる）
        data = _read_chunk_file(path, codec)   # 上限を超える・読めないときは None（壊れた扱い）
        return data is not None and sha256_hex(data) == chunk.sha256_flac
    if path.suffix != ".wav" and (codec is None or codec.extension != path.suffix):
        return None if path.exists() else False
    restored = _chunk_from_file(path, codec)
    return restored is not None and restored[1] == chunk.sha256


def _relink_chunk(conn: sqlite3.Connection, data_dir: Path, chunk: AudioChunk, f: Path, codec: AudioCodec | None) -> bool:
    """既存の Chunk の行が指すファイルがない（または壊れている）とき、同じ連番のファイル f が同じ音声なら、行を f へ向け直す。向け直したら True。

    古いバックアップから戻すと、その後に圧縮した Chunk の行は消した WAV を指したまま残る（handle_compress は WAV を消す）。
    向け直さないと下の走査が missing にし、残っている圧縮ファイルを使わない。f を復元した WAV の sha256 が行と一致したときだけ
    向け直す（検証していないファイルを指さない）。行そのもの（ID・時刻・STT の状態）は変えない。
    行が指すファイルが残っていても、壊れていれば（_file_matches_chunk が False）向け直す。健全なとき・確かめられないときは向け直さない。
    """
    rel = str(f.relative_to(data_dir))
    if rel == chunk.local_path or _file_matches_chunk(data_dir / chunk.local_path, chunk, codec) is not False:
        return False
    # f は 1 回だけ読み、検証したそのバイト列から大きさと sha256_flac を記録する。読み直すと、その間に置き換わった
    # 検証していない内容を記録してしまう。読めなければ（権限・取り外し）この Chunk だけ向け直さず、rebuild と起動時の復元を止めない
    encoded = _read_chunk_file(f, codec)   # 上限を超える・読めないときは None（_chunk_from_file と同じ）
    if encoded is None:
        return False
    restored = _chunk_from_bytes(f, encoded, codec)
    if restored is None or restored[1] != chunk.sha256:
        return False
    repo.update_chunk(conn, chunk.id, local_path=rel, codec=_codec_of(f), size_bytes=len(encoded), save_status="verified",
                      sha256_flac=None if f.suffix == ".wav" else sha256_hex(encoded))
    return True


def _meeting_dirs(recordings: Path) -> list[Path]:
    """recordings/{userId}/{meetingId}/ の一覧。削除の途中で退けた録音（recordings/.deleted/{世代}/。Phase 2 §10.4）は会議ではないので除く
    （読むと、削除した会議を「.deleted」という利用者の会議として復元する）。"""
    return sorted(p for p in recordings.glob("*/*") if p.is_dir() and p.parent.name != DELETED_DIR)


def _holds_other_recording(recordings: Path, meeting_dir: Path, meeting: Meeting) -> bool:
    """meeting_dir にあるのが、行の会議とは別の世代の録音か。同じ世代だと確かめられないときも True。

    控えに世代があれば、それで決める。無ければ（Phase 1 が書いた控えなど）行の会議の録音とみなすが、この会議の退けた録音を put_back_kept が
    戻さなかったときは、同じ世代だと確かめられなかったということなので、別の録音として扱う
    """
    generation = generation_of(meeting_dir)
    if generation is not None:
        return generation != meeting.generation
    return is_set_aside(recordings, meeting.generation)


def _recheck_files(conn: sqlite3.Connection, data_dir: Path, meeting_id: str, codec: AudioCodec | None, report: RebuildReport) -> None:
    """会議の Chunk の行を、行が指すファイルと照合する。

    DB にあるがファイルがない Chunk を missing に。verified の Chunk はファイルがあっても読めなければ（壊れている・内容が違う）
    missing にする（存在するだけで読める Chunk として扱わない）。確かめられない圧縮ファイル（None）はそのまま。
    verified でない行（registered）は存在だけを見る（従来どおり）。
    missing の行も確かめ直す。ファイルを同じ場所に戻した（直した）とき、_relink_chunk は同じパスを向け直さないので、
    ここで見ないと missing のまま残る。内容が行と一致したときだけ verified に戻し、それ以外（ない・違う・確かめられない）は missing のまま
    """
    for c in repo.list_chunks(conn, meeting_id):
        path = data_dir / c.local_path
        if c.save_status == "missing":
            if _file_matches_chunk(path, c, codec) is True:
                repo.update_chunk(conn, c.id, save_status="verified")
                report.chunks_reverified += 1
            continue
        broken = _file_matches_chunk(path, c, codec) is False if c.save_status == "verified" else not path.exists()
        if broken:
            repo.update_chunk(conn, c.id, save_status="missing")
            report.chunks_marked_missing += 1


def rebuild(conn: sqlite3.Connection, data_dir: Path, codec: AudioCodec | None) -> RebuildReport:
    """recordings/{userId}/{meetingId}/ を走査し、DB にない会議と Chunk の行を作る。既存の行は上書きしない。

    既存の行と別の世代の録音が置いてあるディレクトリ（_holds_other_recording）からは、行に何も足さない。足すと 2 つの録音が 1 つの会議に混ざる。
    ファイルも動かさず、report.other_recordings で知らせる。

    既存の Chunk の行が指すファイルがない・壊れているときは、同じ連番で内容（WAV の sha256）が一致するファイルへ向け直す（_relink_chunk）。
    古いバックアップから戻した行が、その後の圧縮で消えた WAV を指しているためである。

    例外は確定の状態だけ。確定前に取ったバックアップから戻すと、会議の行は recording のまま残る。確定時の控えがあれば
    finalized に進め、欠けている終了時刻・総フレーム数・停止理由を控えから補う。ブラウザは確定を終えて再送しないので、
    recording のままだと resume_finalized（finalized だけを拾う）がジョブを作らず、文字起こしされないまま止まる。

    Chunk の STT の状態はバックアップの時点のまま動かさない（控えにもファイルにも STT の結果は無い）。バックアップの後に行った
    手動の STT（無音と判定した Chunk の transcribe_silent_chunk）は失われ、その Chunk は skipped のまま残る
    （バックアップの時点で STT の前なら、処理し直しで VAD が再び skipped にする）。手動の STT はもう一度実行する。

    呼び出すのは、そのデータディレクトリを使う serve がいないとき（`doctor --rebuild` はロックを取る。§22）か、
    serve 自身の起動時（DB の復元の直後。§22 build_context）だけ。動いているサーバーと並行すると、同じ Chunk の行を取り合う。
    """
    report = RebuildReport(skipped_files=[])
    recordings = data_dir / "recordings"
    if not recordings.exists():
        return report
    # 途中で落ちた会議の削除の録音を先に戻す。退けたままだと、行の残っている会議の録音が見つからず、下で missing にしてしまう。
    # 行の無い会議の録音はここでは消さない（書き込みトランザクションの中では、行の削除がディスクに残ったことを確かめられない）。次の serve が消す
    put_back_kept(conn, recordings, lambda m: data_dir / meeting_rel_dir(m.id, m.local_user_id))
    for meeting_dir in _meeting_dirs(recordings):
        # 利用者はディレクトリの階層で決める（ファイルの置き場所と local_user_id を食い違わせない）
        user_id, meeting_id = meeting_dir.parent.name, meeting_dir.name
        meta = _load_snapshot(meeting_dir / "meeting.json")
        t = now_ms()
        existing = repo.get_meeting(conn, meeting_id)
        if existing is not None and _holds_other_recording(recordings, meeting_dir, existing):
            report.other_recordings.append(meeting_dir.relative_to(data_dir).as_posix())
            _recheck_files(conn, data_dir, meeting_id, codec, report)
            continue
        if existing is not None and existing.status in PRE_FINALIZE_STATUSES and _snapshot_finalized(meta):
            ended, frames = meta.get("endedAtEpochMs"), meta.get("totalAudioFrames")
            fields: dict[str, Any] = {"status": "finalized"}
            if existing.ended_at is None and _is_sqlite_epoch_ms(ended):
                fields["ended_at"] = ended
            if existing.total_audio_frames is None and _is_sqlite_epoch_ms(frames):
                fields["total_audio_frames"] = frames
            stop_reason, stop_detected_at = _stop_metadata(meta)
            if existing.stop_reason is None and stop_reason is not None:
                fields["stop_reason"], fields["stop_detected_at"] = stop_reason, stop_detected_at
            repo.update_meeting(conn, meeting_id, **fields)
            report.meetings_finalized += 1
        if existing is None:
            stop_reason, stop_detected_at = _stop_metadata(meta)
            title, ended, frames = meta.get("title"), meta.get("endedAtEpochMs"), meta.get("totalAudioFrames")
            repo.insert_meeting(conn, Meeting(
                id=meeting_id, local_user_id=user_id, title=_restored_title(title),
                status=_restored_status(meta),  # type: ignore[arg-type]
                session_start_epoch_ms=_int_or(meta.get("sessionStartEpochMs"), 0),
                native_sample_rate=_int_or(meta.get("nativeSampleRate"), 0), consent_confirmed_at=_int_or(meta.get("consentConfirmedAt"), 0),
                # 終了時刻のキーは全フェーズで endedAtEpochMs。不正な値（範囲外・整数でない）は None にする
                ended_at=ended if _is_sqlite_epoch_ms(ended) else None,
                total_audio_frames=frames if _is_sqlite_epoch_ms(frames) else None, created_at=t, updated_at=t,
                stop_reason=stop_reason, stop_detected_at=stop_detected_at,
            ))
            generation = generation_of(meeting_dir)
            if generation is not None and repo.get_meeting_by_generation(conn, generation) is None:
                # 録音の世代を引き継ぐ。insert_meeting が振り直したままだと、次の rebuild と削除が、この録音を別の世代のものとみなす
                repo.update_meeting(conn, meeting_id, generation=generation)
            report.meetings_created += 1
        meta_chunks = _snapshot_chunks(meta)
        for source in ("mic", "system"):
            sdir = meeting_dir / source
            if not sdir.is_dir():
                continue
            for f in sorted(sdir.iterdir()):
                # ASCII の数字だけを連番として受ける。str.isdigit() は「²」なども真にするが int() は投げ、rebuild 全体（起動時の復元）が止まる
                if f.suffix not in (".wav", ".flac", ".fake") or not (f.stem.isascii() and f.stem.isdigit()):
                    continue
                seq = int(f.stem)
                if not _is_sqlite_epoch_ms(seq):
                    # 連番が SQLite INTEGER に収まらない名前。照会・挿入の OverflowError で rebuild 全体を止めない
                    report.skipped_files.append(str(f.relative_to(data_dir)))
                    continue
                known = repo.get_chunk_by_key(conn, meeting_id, source, seq)
                if known is not None:
                    if _relink_chunk(conn, data_dir, known, f, codec):
                        report.chunks_relinked += 1
                    continue
                # f は 1 回だけ読み、検証したそのバイト列から大きさと sha256_flac を記録する（_relink_chunk と同じ）
                encoded = _read_chunk_file(f, codec)
                restored = None if encoded is None else _chunk_from_bytes(f, encoded, codec)
                if encoded is None or restored is None:
                    report.skipped_files.append(str(f.relative_to(data_dir)))
                    continue
                sample_count, wav_sha, _ = restored
                mc = meta_chunks.get((source, seq), {})
                if isinstance(mc.get("sha256"), str) and mc["sha256"] != wav_sha:
                    report.skipped_files.append(str(f.relative_to(data_dir)))
                    continue
                duration = int(sample_count / 16)
                offsets = _chunk_offsets(mc, seq, duration)
                if offsets is None:
                    # 連番が大きすぎて既定の時刻も SQLite INTEGER に収まらない。挿入で rebuild 全体を止めない
                    report.skipped_files.append(str(f.relative_to(data_dir)))
                    continue
                start, end = offsets
                try:
                    f.stat()
                except OSError:
                    # 読んだ後に消えた・読めなくなった（取り外し・別プロセスの削除）。このファイルだけ飛ばし、rebuild 全体
                    # （1 トランザクション。起動時の復元）を止めない
                    report.skipped_files.append(str(f.relative_to(data_dir)))
                    continue
                has_voice = mc.get("hasVoice")
                chunk = repo.upsert_chunk(conn, AudioChunk(
                    id=repo.new_id(), meeting_id=meeting_id, source=source, sequence_no=seq,  # type: ignore[arg-type]
                    start_offset_ms=start, end_offset_ms=end, duration_ms=duration,
                    sample_count=sample_count, local_path=str(f.relative_to(data_dir)), size_bytes=len(encoded), sha256=wav_sha,
                    # 有音かどうかが分からなければ有音として扱う（無音と決めつけて STT を省かない。Invariant 7）
                    vad_score=_vad_score(mc.get("vadScore")), has_voice=has_voice if isinstance(has_voice, bool) else True,
                    save_status="verified", created_at=t,
                ))
                # upsert_chunk（Phase 2）は Phase 3 が足した列を書かない。codec が既定の wav のままだと、健全な圧縮ファイルを欠損とみなす
                repo.update_chunk(conn, chunk.id, codec=_codec_of(f), sha256_flac=None if f.suffix == ".wav" else sha256_hex(encoded))
                report.chunks_created += 1
        _recheck_files(conn, data_dir, meeting_id, codec, report)
    # 既存の会議も含めて数える（doctor --rebuild をやり直しても、見えないままの会議を報告し続ける）
    owners = {p.parent.name for p in _meeting_dirs(recordings)} - {LOCAL_USER_ID}
    report.owners_without_user = sorted(
        o for o in owners if conn.execute("SELECT 1 FROM users WHERE id = ?", (o,)).fetchone() is None
    )
    return report
```

---

# 19. 利用者と TLS `auth/`

```python
# minutes_local/auth/users.py
"""利用者とトークン。users が空なら単一利用者モード（token ファイル、user_id='local'）。§2.5。"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3

from ..db.connection import now_ms
from ..db.models import User
from ..db.repo import _row, new_id

LOCAL_USER_ID = "local"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(conn: sqlite3.Connection, name: str) -> tuple[User, str]:
    """戻り値の token は 1 回しか表示しない。"""
    token = secrets.token_urlsafe(32)
    user = User(id=new_id(), name=name, token_hash=hash_token(token), created_at=now_ms())
    conn.execute("INSERT INTO users (id, name, token_hash, created_at) VALUES (?,?,?,?)", (user.id, user.name, user.token_hash, user.created_at))
    return user, token


def list_users(conn: sqlite3.Connection) -> list[User]:
    return [_row(User, r) for r in conn.execute("SELECT * FROM users ORDER BY created_at").fetchall()]


def user_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"])


def find_user_by_token(conn: sqlite3.Connection, token: str) -> User | None:
    h = hash_token(token)
    for r in conn.execute("SELECT * FROM users").fetchall():
        if hmac.compare_digest(str(r["token_hash"]), h):
            return _row(User, r)
    return None


def delete_user(conn: sqlite3.Connection, user_id: str) -> bool:
    return conn.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount == 1
```

```python
# minutes_local/auth/tls.py
"""自己署名証明書の生成。cryptography は extras（lan）。§2.5。"""
from __future__ import annotations

import datetime as dt
import ipaddress
import os
import tempfile
from pathlib import Path


def generate_self_signed(cert_path: Path, key_path: Path, hostnames: list[str], days: int = 825) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostnames[0] if hostnames else "minutes-local")])
    sans: list[x509.GeneralName] = []
    for h in hostnames:
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            sans.append(x509.DNSName(h))
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    # 鍵は同じディレクトリの新しい一時ファイル（tempfile.mkstemp。O_CREAT | O_EXCL で、作成の時点から 0600）に書き、書き終えてから
    # 鍵のパスへ置き換える（os.replace。同じディレクトリなので原子的）。作成の時点から 0600 にするのは確認項目書 TL-03（書いた後で chmod すると、
    # その間だけ umask どおりの権限で他者が読める）。既にある鍵をその場で切り詰めて書き直すと、書き込みの途中で失敗した・落ちたときに
    # 前の鍵も失い、権限が緩かった間に開かれたファイル記述子や別のハードリンクからは新しい鍵が読める（後から締めても、開いた記述子は読める）。
    # 置き換えれば前の鍵の権限は引き継がない。失敗したら一時ファイルを消して投げ直す（前の鍵は残る）。
    # 前の鍵が残るのは置き換えより前の失敗だけ。置き換えた後に下の証明書の書き込みが失敗すると、新しい鍵と前の（または書きかけの）
    # 証明書が組にならずに残り、次に起動する serve --tls は読み込めない。前と同じ --host を付けて doctor --init-tls をやり直せば両方を作り直す
    # （--host を省くと 127.0.0.1 だけの証明書になり、LAN の端末からは名前の不一致で検証に通らない）。
    # 動いている serve --tls は、作り直しが成功しても失敗しても、起動時に読み込んだ前の証明書と鍵を使い続ける（uvicorn は TLS の設定を起動時にだけ作る）。
    # 作り直したら doctor --init-tls の成功を確かめてから serve を同じ --bind・--tls で再起動し、その後で各端末で受け入れ直す
    # （再起動の前に受け入れても端末に見えるのは前の証明書。組にならないまま再起動すると serve --tls は起動しない）。
    # 単一利用者のときは再起動でトークンも作り直すので、各端末でトークンも入れ直す（Phase 1 §4.3。利用者別のトークンは変わらない）
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    fd, part_name = tempfile.mkstemp(prefix=f".{key_path.name}.", suffix=".part", dir=key_path.parent)
    part = Path(part_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(pem)
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, key_path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def certificate_hostnames(cert_path: Path) -> list[str]:
    from cryptography import x509
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return [str(v) for v in san.get_values_for_type(x509.DNSName)] + [str(v) for v in san.get_values_for_type(x509.IPAddress)]
```

---

# 20. API `api/`

## 20.1 認証と所有者照合 `api/app.py`（変更）

トークンを `user_id` に解決し、`/v1/meetings/{id}/...` と `/v1/jobs/{id}/...` の所有者を照合する。他人の会議は `404`。

```python
# minutes_local/api/app.py
"""FastAPI アプリ。Phase 2 の CORS・エラー応答の統一・アプリ配信に、Phase 3 で利用者認証と所有者照合を追加。"""
from __future__ import annotations

import hmac
import logging
import re
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ..auth.users import LOCAL_USER_ID, find_user_by_token
from ..db import repo_phase3
from ..db.connection import is_storage_full
from ..jobs.context import AppContext
from .common import error_body

log = logging.getLogger(__name__)

CSP = (
    "default-src 'self'; connect-src 'self' http://127.0.0.1:43117 http://localhost:43117; "
    "worker-src 'self'; script-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
)
MEETING_PATH = re.compile(r"^/v1/meetings/([^/]+)(?:/|$)")
JOB_PATH = re.compile(r"^/v1/jobs/([^/]+)(?:/|$)")

# Vite の開発サーバー（Phase 1 §31.1）。Phase 1 §12 が CORS を許可する唯一の配信元
DEV_ORIGIN = "http://127.0.0.1:5173"
CORS_METHODS = ["GET", "POST", "PUT", "DELETE"]
# Authorization を付ける要求はすべて preflight になる。If-Match はノートの楽観ロック（§21.3）
CORS_HEADERS = ["Authorization", "Content-Type", "X-Chunk-SHA256", "X-Chunk-Meta", "If-Match"]


def create_app(ctx: AppContext, token: str) -> FastAPI:
    from . import routes_jobs, routes_meetings, routes_models, routes_phase1, routes_phase3, sse

    # API の仕様書は配らない（確認項目書 LG-09）。/v1/ の外なので認証が掛からず、openapi_url を残すと未認証で読める
    app = FastAPI(title="minutes-local", version=ctx.server_version, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    app.state.token = token

    @app.middleware("http")
    async def auth_and_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # 認証が要るかと会議の所有者（_ownership_denied）は、ルータと同じ値で決める。request.url は Host ヘッダから組み立てるので、
        # Host を検証しない版の Starlette では、細工した Host（「127.0.0.1/x?」）で /v1/ の外に見せられ、どちらの確認も受けずに通る
        path: str = request.scope["path"]
        user_id = _resolve_user(request, ctx, token)
        request.state.authenticated = user_id is not None
        request.state.user_id = user_id or LOCAL_USER_ID
        # OPTIONS（preflight）はトークンを運べないので認証しない（Phase 1 §12）
        if path.startswith("/v1/") and path != "/v1/health" and request.method != "OPTIONS":
            if user_id is None:
                return JSONResponse(error_body("UNAUTHORIZED", "invalid or missing token"), status_code=401)
            denied = _ownership_denied(path, user_id, ctx)
            if denied:
                return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        try:
            response = await call_next(request)
        except Exception as e:
            if is_storage_full(e):
                # DB の書き込みのディスク満杯。ファイルの書き込み（ENOSPC。各ルート）と同じく 507 にする（Phase 1 §12。500 だと満杯と分からない）
                log.error("database is full: %s %r", request.method, path)
                return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
            # ブラウザ側は応答本文を ApiErrorBody として読む（Phase 1 §12）。スタックトレースや既定の HTML を返さない。
            # 原因はサーバーのログにだけ残す。書くのはメソッドとパスまで（クエリ・ヘッダは書かない。パスは %r で改行を無害にする）
            log.exception("unhandled error: %s %r", request.method, path)
            return JSONResponse(error_body("INTERNAL", "internal server error"), status_code=500)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    # 後から足したミドルウェアが外側になる。CORS を最も外側に置き、401・422・500・507 にも CORS ヘッダを付ける。
    # 付いていないと、ブラウザは応答を読めず原因を NETWORK と区別できない
    app.add_middleware(CORSMiddleware, allow_origins=[DEV_ORIGIN], allow_methods=CORS_METHODS, allow_headers=CORS_HEADERS)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # FastAPI 既定の {"detail": [...]} ではなく、他のエラーと同じ形で返す
        return JSONResponse(error_body("VALIDATION", "invalid request"), status_code=422)

    app.include_router(routes_phase1.router)
    app.include_router(routes_meetings.router)
    app.include_router(routes_jobs.router)
    app.include_router(routes_models.router)
    app.include_router(routes_phase3.router)
    app.include_router(sse.router)
    # ブラウザアプリ（`npm run build` の出力）の配信。ルータより後に置き、/v1/ を覆わない。
    # 認証は /v1/ だけに掛かる（アプリ本体に秘密はなく、トークンは利用者が画面で入力する）
    web = ctx.settings.web_dir
    if web is not None and (web / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        return header[7:].strip()
    return request.cookies.get("minutes_token")


def _resolve_user(request: Request, ctx: AppContext, token: str) -> str | None:
    presented = _bearer(request)
    if presented is None:
        return None
    if ctx.multi_user:
        with ctx.db.read() as conn:
            user = find_user_by_token(conn, presented)
        return user.id if user is not None else None
    # バイト列で比べる。compare_digest は ASCII でない str に TypeError を投げ、認証の前に 500 になる（Phase 2 §21.1）
    return LOCAL_USER_ID if hmac.compare_digest(presented.encode("utf-8"), token.encode("utf-8")) else None


def _ownership_denied(path: str, user_id: str, ctx: AppContext) -> bool:
    """存在する会議 / ジョブの所有者が異なるときだけ True。存在しないものはルータに任せる（404 は同じ）。"""
    m = MEETING_PATH.match(path)
    if m is not None:
        with ctx.db.read() as conn:
            owner = repo_phase3.meeting_owner(conn, m.group(1))
        return owner is not None and owner != user_id
    j = JOB_PATH.match(path)
    if j is not None:
        with ctx.db.read() as conn:
            owner = repo_phase3.job_owner(conn, j.group(1))
        return owner is not None and owner != user_id
    return False
```

## 20.2 Phase 1 互換ルート `api/routes_phase1.py`（変更）

変更点：(1) `POST /meetings` が `local_user_id` と `live_stt_enabled` を設定、(2) `PUT chunk` の保存先に利用者階層、登録後に Live フック、(3) `GET /chunks` が `missing` を `registered=false` で返す（録音のファイルが無い Chunk は Phase 2 から `registered=false`）、(4) `finalize` が `meeting.json` を書く。レスポンス形状は不変。

新しい Chunk の PUT は、書き込みロックの中で確かめ直すとき（Phase 2 §21.2「同じ番号の PUT の重なり」）に会議の所有者も照合する。§20.1 の所有者の照合はロックを待つ前に済んでいるので、待つ間に会議が削除され、別の利用者が同じ ID で作り直すと、照合していない会議に録音を書いてしまう。確かめるのは会議の世代（`generation`。Phase 2 §8）で、作り直した会議は所有者が誰でも世代が違うので `404` を返す。確定は Phase 2 と同じく会議の行（世代）と Chunk の行の集合で確かめ直すので、作り直された会議を確定しない。照合で欠損・破損と分かった Chunk の `missing` は、Phase 2 と違い件数の 409 より前の別のトランザクションで書く（§2.4 逆同期）。行の `id` で書くので、作り直された会議の Chunk には触れない。`verified` は Phase 2 と同じく、確定のトランザクションの中で、録音のディレクトリを同期した後に書く（`_sync_chunk_directories`。同期の前に書くと、電源断で失われうる録音を確かめたものとして残す）。

Phase 2 と同じく、作成は、大文字小文字だけが違う ID の会議と録音のディレクトリが同じ実体になるときに断り（比べるのは利用者の階層なので、別の利用者の会議とは重ならない）、PUT は本文を受け取る前に見た会議の行（世代）のままかを確かめ、確定は照合の後もファイルが残っているかを確かめる（Phase 2 §21.2）。確定の直前に欠けていた Chunk は `missing` にしてから 409 を返し、`GET /chunks` が `registered=false` を返してブラウザに再送させる（§2.4 逆同期）。作成と削除で比べる録音のディレクトリは、どちらも所有者の階層（`recordings/{userId}/{meetingId}/`）で作る。

登録済み Chunk の再送も Phase 2 と同じく、照合（スレッド）の後に書き込みロックの中で会議の世代・Chunk の行・録音の有無を確かめ直してから `200` を返す（`_settle_registered_chunk`。待つ間に同じ内容が登録された PUT も同じ関数を通る。録音が無事なら、ディレクトリを同期してから返すのも Phase 2 と同じ）。Phase 3 に固有なのは圧縮で、照合の間に圧縮が WAV を別のファイルへ切り替えることがある。ロックの前に照合できなかった・照合したファイルが今の行と違うときは、今の行のファイルをもう一度照合し、無事なら書き戻さない（圧縮済みの Chunk を WAV に戻さない）。ロックの中の照合・有無の確かめ直し・ディレクトリの同期は、Phase 2 と同じく `PUT_RECHECK_TIMEOUT_S` で打ち切る（`_recheck_under_lock`・`_sync_stored`。圧縮済みの Chunk の復号も含む。確定の有無の確かめ直しと同期も同じ）。打ち切ったら、ロックを手放して `500` を返し、書き戻さない。書き戻すときは WAV のパスへ書いて行を `codec='wav'` に戻し、圧縮済みのパスへ WAV を書かない。

```python
# minutes_local/api/routes_phase1.py
"""Phase 1 §12 の契約。形状は変更禁止、検証規則は Phase 2 §21.2 のまま。Phase 3 で利用者階層・Live フック・meeting.json・missing を追加。"""
from __future__ import annotations

import asyncio
import base64
import errno
import json
import math
import re
import shutil
import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Meeting
from ..jobs import live, pipeline
from ..jobs.context import AppContext
from ..jobs.handlers import _read_off_loop, _write_off_loop
from ..storage import deletion
from ..storage.files import (InvalidWavError, chunk_relative_path, meeting_dir, parse_wav_header, read_pcm, sha256_hex,
                             sync_directories, write_atomic)
from ..storage.rebuild import write_meeting_json
from .common import error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# meetingId はファイルパス（recordings/{meetingId}/…）に使うので形式を固定する。".." や区切り文字を通さない
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
SHA256_HEX = re.compile(r"[0-9a-f]{64}\Z")
# finalize 前の状態。これ以外の会議には新しい Chunk を足さず、確定値も書き換えない
OPEN_STATUSES = ("created", "recording", "finalizing")
# PUT と確定が、登録済みの録音を書き込みロックの中で確かめ直す読み取り（_recheck_under_lock）と、ディレクトリの同期（_sync_stored）の、1 回ごとの上限（秒）と枠。
# 上限はジョブの確かめ直し（handlers.VAD_RECHECK_TIMEOUT_S）と同じ。1 つの要求がロックの中で行うのは確かめ直しと同期の 1 回ずつなので、合わせても
# ブラウザの PUT・確定の期限（30 秒）より短い。普段はロックの中なので 1 件ずつ。枠はスレッドが終わるまで返らず、ジョブの枠とは分ける
PUT_RECHECK_TIMEOUT_S = 10.0
_put_recheck_slots = threading.BoundedSemaphore(2)
# 会議の登録の再送が行う同期の枠。ロックの外で重なるので、上の枠とは分け、ブラウザが同時に開く接続の数（6 本）より多くする
_reregister_sync_slots = threading.BoundedSemaphore(8)
_T = TypeVar("_T")


class CreateMeetingRequest(BaseModel):
    meetingId: str
    title: str
    sessionStartEpochMs: int = Field(ge=0)
    nativeSampleRate: int = Field(gt=0)
    consentConfirmedAt: int = Field(ge=0)


class FinalizeRequest(BaseModel):
    expectedChunkCounts: dict[str, int]
    endedAtEpochMs: int = Field(ge=0)
    totalAudioFrames: int = Field(ge=0)
    stopReason: Literal["manual", "mic_ended"] | None = None
    stopDetectedAtEpochMs: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)  # SQLite INTEGER の上限（Phase 1 §12）

    @model_validator(mode="after")
    def validate_stop_observation(self) -> "FinalizeRequest":
        if (self.stopReason is None) != (self.stopDetectedAtEpochMs is None):
            raise ValueError("stopReason and stopDetectedAtEpochMs must be supplied together")
        return self


def _free_disk_bytes(ctx: AppContext) -> int:
    """いまの空き容量。要求のたびに読む（起動時の値のままだと、録音で減っても画面に出ない）。読めなければ hw.detect と同じく 0。"""
    try:
        return shutil.disk_usage(ctx.settings.data_dir).free
    except OSError:
        return 0


def _capabilities(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    hw, m, s = ctx.hardware, ctx.models, ctx.settings
    return {
        "service": "minutes-local", "version": ctx.server_version, "dataDir": str(s.data_dir),
        "freeDiskBytes": _free_disk_bytes(ctx),
        "gpu": {"available": hw.gpu.available, "name": hw.gpu.name, "vramBytes": hw.gpu.vram_bytes},
        "cpuCores": hw.cpu_cores, "totalMemoryBytes": hw.total_memory_bytes,
        "sttModel": m.stt.name if m.stt else None, "llmModel": m.llm, "maxConcurrentStt": m.max_concurrent_stt,
        "tier": m.tier,
        "availableSttModels": [
            {"name": n, "computeType": m.stt.compute_type if m.stt else "int8", "estimatedMemoryBytes": 0, "installed": True}
            for n in sorted(m.installed_stt)
        ],
        "availableLlmModels": [{"name": n, "parameterSizeB": None, "quantization": None, "estimatedMemoryBytes": None}
                               for n in m.available_llm],
        "ollamaReachable": m.ollama_reachable, "allowConcurrentSttAndLlm": m.allow_concurrent_stt_and_llm,
        # Phase 3
        "diarizationAvailable": ctx.diarization is not None, "languageDetectionAvailable": ctx.language is not None,
        "codec": ctx.codec.name if ctx.codec else None, "multiUser": ctx.multi_user, "tls": ctx.tls_enabled,
        "liveSttAllowed": live.live_allowed(ctx),
    }


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    body: dict[str, Any] = {"status": "ok", "service": "minutes-local"}
    if getattr(request.state, "authenticated", False):
        body["capabilities"] = _capabilities(request)
    return body


def _shares_recordings(ctx: AppContext, conn: sqlite3.Connection, m: Meeting) -> bool:
    """新しい会議の録音のディレクトリが、大文字小文字だけが違う ID の会議と同じ実体になるか。書き込みロックの中で呼ぶ（Phase 2 §21.2 と同じ）。

    比べるのは利用者ごとのディレクトリ（§2.5）なので、別の利用者の会議とは重ならない。
    """
    for other in repo.list_case_variants(conn, m.id):
        directory = ctx.settings.data_dir / meeting_dir(other.id, other.local_user_id)
        directory.mkdir(parents=True, exist_ok=True)
        if same_directory(ctx.settings.data_dir / meeting_dir(m.id, m.local_user_id), directory):
            return True
    return False


@router.post("/meetings")
async def create_meeting(req: CreateMeetingRequest, request: Request) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(req.meetingId):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    t = now_ms()
    m = Meeting(id=req.meetingId, local_user_id=request.state.user_id, title=req.title, status="recording",
                session_start_epoch_ms=req.sessionStartEpochMs, native_sample_rate=req.nativeSampleRate,
                consent_confirmed_at=req.consentConfirmedAt, created_at=t, updated_at=t)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, m.id) is None and _shares_recordings(ctx, conn, m):
            # 大文字小文字を区別しないファイルシステムでは、既にある会議と録音のディレクトリが同じになる（片方の削除がもう片方の録音を消す）
            return JSONResponse(error_body("VALIDATION", "meetingId differs only in case from an existing meeting"), status_code=422)
        created = repo.insert_meeting(conn, m)
        if created:
            repo.update_meeting(conn, m.id, live_stt_enabled=int(live.default_live_enabled(ctx)))
        current = repo.get_meeting(conn, req.meetingId)
    assert current is not None
    # 録音メタデータの控え（Phase 1 §13）。作成時に書き、再送時はファイルが失われているときだけ書き直す
    # （finalize 後の再送で、確定値を持つ meeting.json を作成時の内容へ戻さない）。
    # 書くときは finalize と同じ write_meeting_json で DB の会議行と Chunk から書く。作成時の要求から書くと、
    # 確定後に控えが失われて再送されたとき、確定値と Chunk 一覧のない控えに戻る
    rel = f"{meeting_dir(current.id, current.local_user_id)}/meeting.json"
    if created or not (ctx.settings.data_dir / rel).is_file():
        failed = await _write_meeting_json(ctx, current)
    else:
        failed = await _sync_stored(ctx, [rel], _reregister_sync_slots)
    if failed is not None:
        return failed
    # status は Phase 1 の契約の値（finalized まで）で返す。確定の応答を受け取れなかったブラウザは、登録からやり直して確定を再送する。処理の状態
    # （transcribing など）をそのまま返すと、壊れた応答として扱われて確定の再送に届かず、「確定待ち」のまま止まる。今の状態は GET /meetings/{id} が返す
    status = current.status if current.status in OPEN_STATUSES else "finalized"
    body = {"meetingId": current.id, "status": status, "dataPath": meeting_dir(current.id, current.local_user_id)}
    return JSONResponse(body, status_code=201 if created else 200)


async def _store(write: Callable[[], object]) -> JSONResponse | None:
    """write（write_atomic など）をイベントループの外で行い、終わるまで待つ（_write_off_loop）。書き込みロックの中で呼ぶ。

    戻り値は返すべき失敗の応答（ディスク満杯）。書けたら None
    """
    try:
        await _write_off_loop(write)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _write_meeting_json(ctx: AppContext, meeting: Meeting) -> JSONResponse | None:
    """meeting の控え（meeting.json）を、今の行の内容で書く。会議の行をコミットした後に呼ぶ。戻り値は _store と同じ。

    コミットの後・書く前に、会議が削除・作り直しされうるので、書き込みロックを取り直して世代を確かめる。もう無ければ書かない（書くと、消した録音の
    ディレクトリを作り直すか、作り直した会議の控えを前の会議のものにする）。呼び出し側の操作はコミット済みなので、失敗にはしない。
    別の世代の録音がある場所にも書かない（deletion.may_write_snapshot。DB を古いバックアップに戻した後など）。これも失敗にしない：ブラウザは Chunk を
    送る前に必ず登録するので、登録を失敗にすると、残りの録音を保存できず、壊れた録音も書き戻せない。確定を失敗にすると、何度やり直しても終わらない
    """
    async with ctx.db.write() as conn:
        current = repo.get_meeting(conn, meeting.id)
        if current is None or current.generation != meeting.generation:
            return None
        save = partial(write_meeting_json, ctx.settings.data_dir, current, repo.list_chunks(conn, current.id))
        directory = ctx.settings.data_dir / meeting_dir(current.id, current.local_user_id)
        generation, registered = current.generation, deletion.registered_audio(conn, current.id)

        def write() -> None:
            if deletion.may_write_snapshot(directory, generation, registered):
                save()
        return await _store(write)


async def _sync_stored(ctx: AppContext, relative_paths: list[str], slots: threading.BoundedSemaphore | None = None) -> JSONResponse | None:
    """既にあるファイルを書き直さずに成功を返す前に、それらのファイルのディレクトリを data_dir まで同期する。

    前の書き込みが rename の後の同期に失敗していると（write_atomic が例外を上げ、500 を返した）、ファイルは見えていても電源断で失われうる。
    あることだけを見て成功を返すと、ブラウザは保存できたものとして手元の録音を消しうる。内容は rename の前に同期してある。
    戻り値は返すべき失敗の応答（ディスク満杯）。同期できたら None。止まった同期は _recheck_under_lock と同じく打ち切って JobTimeoutError を上げる
    （同期できたか分からないので、成功を返さない）。上限はディレクトリごとではなく全体で 1 回。slots を省略すれば書き込みロックの中の枠を使う
    """
    data_dir = ctx.settings.data_dir
    directories = dict.fromkeys((data_dir / p).parent for p in relative_paths)

    def sync() -> None:
        for directory in directories:
            sync_directories(directory, data_dir)
    try:
        await _read_off_loop(sync, "directory sync", _put_recheck_slots if slots is None else slots, PUT_RECHECK_TIMEOUT_S)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _sync_chunk_directories(ctx: AppContext, chunks: list[AudioChunk]) -> JSONResponse | None:
    """Chunk の録音を載せているディレクトリ（source ごとに 1 つ）をすべて同期する。戻り値と失敗の扱いは _sync_stored と同じ。

    書き戻しの rename の後の同期に失敗した Chunk（PUT は 500）も、ファイルは見えていて、一覧では registered: true になる。ブラウザは
    送り直さずに確定へ進み、確定の成功を見て手元の録音を消しうるので、確定の側でも同期する
    """
    return await _sync_stored(ctx, [c.local_path for c in chunks])


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_meta(header: str, meeting_id: str, source: str, sequence_no: int, sample_count: int, sha: str, size: int) -> dict[str, Any]:
    """X-Chunk-Meta（Base64URL の JSON）を復号し、URL・WAV と食い違えば ValueError（→ 422）。

    メタデータは録音時刻の正なので、既定値で補わない。食い違ったまま登録すると transcript の時刻がずれる。
    """
    try:
        meta = json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))
    except ValueError as e:      # binascii.Error / JSONDecodeError / UnicodeDecodeError はすべて ValueError の派生
        raise ValueError("invalid X-Chunk-Meta") from e
    if not isinstance(meta, dict):
        raise ValueError("metadata must be an object")
    if (meta.get("meetingId") != meeting_id or meta.get("source") != source
            or meta.get("sequenceNo") != sequence_no or meta.get("sampleCount") != sample_count):
        raise ValueError("metadata does not match URL or WAV")
    start, end = meta.get("startOffsetMs"), meta.get("endOffsetMs")
    if not _is_int(start) or not _is_int(end) or start < 0 or end < start:
        raise ValueError("invalid timing")
    # VAD の結果も既定値で補わない。hasVoice を True で補うと無音の Chunk まで文字起こしに回る（欠落は 422）
    score = meta.get("vadScore")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("invalid vadScore")
    if not isinstance(meta.get("hasVoice"), bool):
        raise ValueError("invalid hasVoice")
    if (meta.get("sha256", sha) != sha or meta.get("sizeBytes", size) != size
            or meta.get("sampleRate", 16000) != 16000 or meta.get("channels", 1) != 1):
        raise ValueError("metadata does not match WAV")
    return meta


def _stored_chunk_intact(ctx: AppContext, chunk: AudioChunk) -> bool:
    """保存済みファイルを read_pcm で読み、WAV の sha256 まで一致するか。"""
    try:
        read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256, ctx.codec)
    except InvalidWavError:        # 欠損・sha256 不一致・復号の失敗（コーデックは失敗を ValueError で返し、read_pcm が包む）
        return False
    except OSError:                # 権限・照合中の削除など読めないファイルも欠損として修復へ進める（500 にしない。chunk_file_intact と同じ規則）
        return False
    return True


def _sync_sample(meta: dict[str, Any], duration_ms: int, received_at: int) -> tuple[int, float] | None:
    """同期誤差サンプル（基本設計 §16.3.1）の (記録時刻, ずれ)。記録しないなら None。received_at は受け取った時刻（Chunk の created_at と同じ値）。

    frameClockDriftMs は Phase 1 の ChunkTimingMetadata に後から足した optional フィールドなので、欠落や非数値は 422 にせず無視する
    （Phase 1 クライアントがそのまま Phase 2 サーバーに繋がる、§2 の後方互換）。計測値のために録音の保存を止めないので、
    float・SQLite INTEGER に収まらない値もここで除く（挿入で OverflowError になると、Chunk の登録ごと巻き戻って 500 になる）。
    """
    drift = meta.get("frameClockDriftMs")
    if isinstance(drift, bool) or not isinstance(drift, (int, float)):
        return None
    try:
        drift_ms = float(drift)
    except OverflowError:
        return None
    if not math.isfinite(drift_ms):
        return None
    wall_start = meta.get("wallClockStartEpochMs")
    if not _is_int(wall_start) or not -2**63 <= wall_start + duration_ms <= 2**63 - 1:
        return received_at, drift_ms      # 時刻が無い・使えない。受け取った時刻は録音の終わりより後なので、長さは足さない（足すと未来になる）
    return wall_start + duration_ms, drift_ms


@router.put("/meetings/{meeting_id}/chunks/{source}/{sequence_no}")
async def put_chunk(meeting_id: str, source: str, sequence_no: int, request: Request,
                    x_chunk_sha256: Annotated[str | None, Header()] = None,
                    x_chunk_meta: Annotated[str | None, Header()] = None) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id) or source not in ("mic", "system") or sequence_no < 0:
        return JSONResponse(error_body("VALIDATION", "invalid chunk key"), status_code=422)
    if (request.headers.get("content-type") != "audio/wav" or x_chunk_sha256 is None
            or not SHA256_HEX.fullmatch(x_chunk_sha256) or x_chunk_meta is None):
        return JSONResponse(error_body("VALIDATION", "invalid chunk headers"), status_code=422)
    # この PUT が送られた先の会議。本文を受け取る間に削除され、同じ ID で作り直された会議に登録しないよう、受け取る前に控える
    with ctx.db.read() as conn:
        addressed = repo.get_meeting(conn, meeting_id)
    data = await request.body()
    try:
        header = parse_wav_header(data)
    except InvalidWavError as e:
        return JSONResponse(error_body("VALIDATION", "invalid wav", str(e)), status_code=422)
    sha = sha256_hex(data)
    if x_chunk_sha256 != sha:
        return JSONResponse(error_body("VALIDATION", "sha256 header mismatch"), status_code=422)
    try:
        meta = _validate_meta(x_chunk_meta, meeting_id, source, sequence_no, header.sample_count, sha, len(data))
    except ValueError as e:
        return JSONResponse(error_body("VALIDATION", str(e)), status_code=422)

    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        if meeting is None or addressed is None or meeting.generation != addressed.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        existing = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
    if existing is not None:
        if existing.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        # 圧縮済み（codec != wav）も復号して WAV の sha256 と照合する（read_pcm と同じ検証）。存在だけを見ると壊れた控えを修復しない。
        # 照合はスレッドで行い、その間に会議・Chunk が削除されていれば、登録済みと返さず、書き戻しもしない（Phase 2 §21.2 と同じ）
        intact = await asyncio.to_thread(_stored_chunk_intact, ctx, existing)
        async with ctx.db.write() as conn:
            latest = repo.get_meeting(conn, meeting_id)
            current = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
            if latest is None or latest.generation != meeting.generation or current is None or current.id != existing.id:
                return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
            # 照合の間に圧縮が別のファイルへ切り替えていれば（local_path が違う）、照合したのは今の録音ではない
            settled = await _settle_registered_chunk(ctx, conn, latest, current, data, intact and current.local_path == existing.local_path)
            if isinstance(settled, JSONResponse):
                return settled
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, settled.id))
        _publish(ctx, restarted)
        return JSONResponse(_chunk_response(settled), status_code=200)   # 冪等再送（Phase 2 基本設計 §11）
    if meeting.status not in OPEN_STATUSES:
        # 確定後の会議には新しい Chunk を足さない（登録済み Chunk の再送・修復は上で受け付け済み）
        return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)

    rel = chunk_relative_path(meeting_id, source, sequence_no, meeting.local_user_id)
    duration_ms = round(header.sample_count / 16)
    chunk = AudioChunk(
        id=repo.new_id(), meeting_id=meeting_id, source=source, sequence_no=sequence_no,  # type: ignore[arg-type]
        start_offset_ms=meta["startOffsetMs"], end_offset_ms=meta["endOffsetMs"],
        duration_ms=duration_ms, sample_count=header.sample_count, local_path=rel, size_bytes=len(data), sha256=sha,
        vad_score=float(meta["vadScore"]), has_voice=meta["hasVoice"], created_at=now_ms(),
    )
    sample = _sync_sample(meta, duration_ms, chunk.created_at)

    live_job: str | None = None
    restarted = []
    async with ctx.db.write() as conn:
        # 読み取った後に会議が削除・確定された場合と、同じ番号の PUT が先に登録した場合に備え、書き込みロック下で確かめ直す
        latest = repo.get_meeting(conn, meeting_id)
        if latest is None or latest.generation != meeting.generation:
            # 所有者の照合（app.py の _ownership_denied）はロックを待つ前に済んでいる。削除された後に別の利用者が同じ ID で作り直した
            # 会議には書かない（世代が違う。rel も前の所有者のパス）
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        registered = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if registered is not None and registered.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        if registered is None:
            if latest.status not in OPEN_STATUSES:
                return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)
            # ファイルも同じロックの中で書く。外で書くと、内容の違う PUT が重なったとき、先に登録した行のファイルを後の PUT が上書きする
            failed = await _store(partial(write_atomic, ctx.settings.data_dir, rel, data))
            if failed is not None:
                return failed
        else:
            # 待つ間に同じ内容が登録された。200 を返すのは録音があるときだけなので、無い・壊れていれば書き戻す（上の再送と同じ）
            settled = await _settle_registered_chunk(ctx, conn, latest, registered, data, False)
            if isinstance(settled, JSONResponse):
                return settled
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, settled.id))
        stored = repo.upsert_chunk(conn, chunk)
        if sample is not None:
            # 冪等再送で重複しないよう INSERT OR IGNORE（UNIQUE (meeting_id, source, sequence_no)）
            repo.insert_sync_sample(conn, meeting_id, source, sequence_no, *sample)
        if stored.id == chunk.id:
            live_job = live.on_chunk_registered(conn, ctx, latest, stored)     # ロックの下で読み直した会議で決める
    _publish(ctx, restarted)
    if live_job is not None:
        ctx.events.publish(meeting_id, {"type": "progress", "jobType": "live_transcribe_chunk", "done": 0, "total": 1})
    return JSONResponse(_chunk_response(stored), status_code=201 if stored.id == chunk.id else 200)


def _publish(ctx: AppContext, events: list[tuple[str, dict[str, Any]]]) -> None:
    """トランザクションの中で確定した job イベント（routes_jobs.job_events）を、コミットの後に流す。"""
    for target, event in events:
        ctx.events.publish(target, event)


async def _recheck_under_lock(check: Callable[[], _T], what: str) -> _T:
    """登録済みの録音が無事かを、書き込みロックの中で確かめ直す（check は、全体を読む照合か、ファイルの有無の確かめ）。

    ロックの中で読むのは、確かめてから応答・書き戻しをするまでに、削除や別の修復を割り込ませないため。読み取りが止まる（取り外し中の記憶装置など）と、
    ロックを待つ書き込み（ほかの PUT・ジョブの記録・lease の延長）がすべて止まるので、PUT_RECHECK_TIMEOUT_S で打ち切る。
    打ち切り・枠が無いときは JobTimeoutError のまま上げる：書き込みロックを手放して 500 になり、ブラウザが再送する。無事か分からないので、
    成功も返さず、壊れているとみなして書き戻しもしない（同じ記憶装置への書き込みも止まりうる）。
    打ち切ってもスレッドは止まらず、ロックを手放した後も続く。渡してよいのは読むだけの処理（と _sync_stored の同期）で、書き込み（write_atomic）は
    渡さない：後から rename が起きると、削除された会議の録音を作り直し、後の修復を上書きする（書き込みは、終わるまで待つ _store で行う）
    """
    return await _read_off_loop(check, what, _put_recheck_slots, PUT_RECHECK_TIMEOUT_S)


async def _settle_registered_chunk(ctx: AppContext, conn: sqlite3.Connection, meeting: Meeting, chunk: AudioChunk, data: bytes,
                                   checked: bool) -> AudioChunk | JSONResponse:
    """登録済みの Chunk の録音が確かにある状態にして、その行を返す。書き込みロックの中で呼ぶ。data は同じ内容（呼び出し側が sha256 の一致を確かめた）。

    checked は、このファイルをロックの前に照合して無事だったか。無事でも、照合の後に録音だけが失われる（手で消した・記憶装置の故障など）こともあるので、
    有無は見直す。無い・壊れていれば WAV として書き戻す（修復・逆同期。§2.4。確定後の会議でも受け付ける）。圧縮済みだった Chunk も WAV に戻し、
    圧縮済みのパスへ WAV を書かない。戻り値の JSONResponse は返すべき失敗の応答（ディスク満杯）
    """
    if checked:
        present = not await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, [chunk]), chunk.id)
    else:
        present = await _recheck_under_lock(partial(_stored_chunk_intact, ctx, chunk), chunk.id)
    if present:
        failed = await _sync_stored(ctx, [chunk.local_path])       # 書き直さずに成功を返す前に同期する（Phase 2 §21.2）
        if failed is not None:
            return failed
        if chunk.save_status != "missing":
            return chunk
    repaired: dict[str, Any] = {"save_status": "registered"}     # ファイルは無事（手動で戻された等）なのに missing のままなら、印だけ直す
    if not present:
        rel = chunk_relative_path(meeting.id, chunk.source, chunk.sequence_no, meeting.local_user_id)
        failed = await _store(partial(write_atomic, ctx.settings.data_dir, rel, data))
        if failed is not None:
            return failed
        repaired.update(local_path=rel, codec="wav", sha256_flac=None, size_bytes=len(data))
    repo.update_chunk(conn, chunk.id, **repaired)
    return chunk.model_copy(update=repaired)


def _chunk_response(c: AudioChunk) -> dict[str, Any]:
    return {"meetingId": c.meeting_id, "source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256,
            "sizeBytes": c.size_bytes, "path": c.local_path, "registered": c.save_status != "missing"}


@router.get("/meetings/{meeting_id}/chunks")
async def list_chunks(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
    # 録音が無い Chunk（手で消した・記憶装置の故障など。行は残る）と、欠損・破損と記録した Chunk は registered: false で返す。ブラウザの確定処理は
    # この一覧で送り直す Chunk を決める。行があるだけで true にすると、送り直さないまま手元の録音を消し、直せなくなる
    gone = {c.id for c in await asyncio.to_thread(pipeline.missing_chunk_files, ctx.settings.data_dir, chunks)}
    return {"meetingId": meeting_id, "chunks": [
        {"source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256, "sizeBytes": c.size_bytes,
         "registered": c.id not in gone and c.save_status != "missing"}      # §2.4 逆同期：missing は registered=false
        for c in chunks]}


@router.post("/meetings/{meeting_id}/finalize")
async def finalize(meeting_id: str, req: FinalizeRequest, request: Request) -> Any:
    """Finalization Barrier のサーバー側：件数一致 + 連番の連続 + ファイル存在 + sha256 照合 → finalized → ジョブ生成。"""
    ctx = get_ctx(request)
    if (not SAFE_ID.fullmatch(meeting_id) or set(req.expectedChunkCounts) != {"mic", "system"}
            or any(v < 0 for v in req.expectedChunkCounts.values())):
        return JSONResponse(error_body("VALIDATION", "invalid finalize request"), status_code=422)
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        chunks = repo.list_chunks(conn, meeting_id)
    if meeting is None:
        return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    counts = {"mic": 0, "system": 0}
    missing: list[str] = []
    for c in chunks:
        # sha256 の計算はファイル全体を読むので、イベントループを塞がないようスレッドで行う（書き込みトランザクションの前）
        if not await asyncio.to_thread(pipeline.chunk_file_intact, ctx.settings.data_dir, c):
            missing.append(f"{c.source}/{c.sequence_no}")
            continue
        counts[c.source] += 1
    # 件数不一致で 409 を返す前に missing を記録し、GET /chunks が registered=false を返せるようにする（§2.4 逆同期）
    async with ctx.db.write() as conn:
        for c in chunks:
            if f"{c.source}/{c.sequence_no}" in missing:
                repo.update_chunk(conn, c.id, save_status="missing")
    for source, expected in req.expectedChunkCounts.items():
        if counts.get(source, 0) != expected:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: have {counts.get(source, 0)}, expected {expected}",
                                           ", ".join(missing) or None), status_code=409)
        # 件数が合っていても連番に穴があれば確定しない（0,1,3 の 3 件を「3 件そろった」と扱わない）
        seqs = sorted(c.sequence_no for c in chunks if c.source == source)
        if seqs != list(range(len(seqs))):
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: sequence gap"), status_code=409)
    # 件数が期待と合っていても、登録済みで欠損・破損した Chunk があれば確定しない（期待より多く登録されていて、余りが壊れた場合）
    if missing:
        return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks", ", ".join(missing)), status_code=409)
    transitioned = False
    async with ctx.db.write() as conn:
        # 先に確定した値を正とする。書き込みロック下で確かめ直し、2 回目以降は更新しない
        current = repo.get_meeting(conn, meeting_id)
        # 照合の間に削除された会議を「確定した」と返さない。同じ ID で作り直された会議（世代が違う）も、照合した会議ではない。
        # Chunk 0 件の会議は下の Chunk の比較では見分けられないので、会議の行でも確かめる（Phase 2 §21.2 と同じ）
        if current is None or current.generation != meeting.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 確定するのは照合した Chunk の行だけ。件数で比べると、入れ替わった行を照合せずに確定する
        stored = repo.list_chunks(conn, meeting_id)
        if current.status in OPEN_STATUSES and {(c.id, c.sha256) for c in stored} != {(c.id, c.sha256) for c in chunks}:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "chunks changed during finalize"), status_code=409)
        # 照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける。ファイルが残っているかをロックの中で確かめ直す（Phase 2 §21.2）。
        # 欠けた Chunk は missing にし、GET /chunks が registered=false を返してブラウザに再送させる（§2.4 逆同期）
        gone = await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, stored), meeting_id)
        if gone:
            for c in gone:
                repo.update_chunk(conn, c.id, save_status="missing")
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks",
                                           ", ".join(f"{c.source}/{c.sequence_no}" for c in gone)), status_code=409)
        # 見えているだけの録音を確定しない。修復も同じロックの中で書き戻すので、確かめた後に同期されていないファイルは増えない（Phase 2 §21.2）
        failed = await _sync_chunk_directories(ctx, stored)
        if failed is not None:
            return failed
        for c in chunks:
            repo.update_chunk(conn, c.id, save_status="verified")
        if current.status in OPEN_STATUSES:
            repo.update_meeting(conn, meeting_id, status="finalized", ended_at=req.endedAtEpochMs, total_audio_frames=req.totalAudioFrames,
                                stop_reason=req.stopReason, stop_detected_at=req.stopDetectedAtEpochMs)
            pipeline.on_finalized(conn, meeting_id, ctx.diarization_active)
            transitioned = True
        snapshot = repo.get_meeting(conn, meeting_id)
    # 状態の遷移はコミット済みなので、控えの書き出しより先に通知する。書き出しが 507 で終わると、
    # 再送は transitioned が False になり、この遷移を通知する機会がなくなる（Phase 2 §21.2 と同じ）。
    # 再送（確定済み会議への 2 回目以降の POST）では状態を進めていないので通知しない。
    # 毎回 transcribing を流すと、completed の会議の画面が再送のたびに処理中へ戻る
    if transitioned and snapshot is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": snapshot.status})
    # コミット後に確定値から書き、meeting.json が DB より先行しないようにする。再送でも毎回書き直す（Phase 1 §12。別の世代の録音があれば書かない）
    if snapshot is not None:
        failed = await _write_meeting_json(ctx, snapshot)
        if failed is not None:
            return failed
    return {"meetingId": meeting_id, "status": "finalized", "registeredChunkCounts": counts}
```

## 20.3 会議ルート `api/routes_meetings.py`（変更）

変更点：(1) `GET /meetings` を利用者スコープに、(2) `GET /meetings/{id}` に `liveState` / `languageRatio` / `speakers` / `diarized`、(3) transcript に `speakerId` / `speakerName` / `language`、(4) `exclude-failed` は `routes_jobs.py`（§20.5。再試行の言語比率のほかは Phase 2 のまま。確定前の会議は 422）が `pipeline.exclude_failed(conn, meeting_id)` を旧シグネチャで呼ぶため、`pipeline.exclude_failed` は `diarize` 引数を省略可にする（§8 のコードでは必須にしたので、§21 の後に示す互換ラッパで吸収する）。削除（`If-Match` に会議の世代が必須。録音を `recordings/.deleted/` へ退け、会議の行の削除が確定してから消す。途中で失敗しても、残った会議の録音は欠けない。Phase 2 §10.4）とノートの `If-Match`（必須。無ければ 428。最初の番号は `GET` が返す）、transcript の `version`（今の版だけ。ほかは 404）は Phase 2 §21.3 と同じで、消すディレクトリだけが利用者階層（`recordings/{userId}/{meetingId}`）になる。

```python
# minutes_local/api/routes_meetings.py
"""会議・transcript・summary・notes・settings。Phase 3 で利用者スコープ・Live 状態・話者・言語を追加。"""
from __future__ import annotations

import json
import re
from functools import partial
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..jobs import live, pipeline
from ..jobs.events import jobs_event
from ..jobs.handlers import _write_off_loop
from ..jobs.selection import refresh_llm, refresh_stt
from ..storage import deletion
from ..storage.files import meeting_dir
from .common import MERGED_STATUSES, POST_FINALIZE_STATUSES, clean_settings, error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# If-Match に載せるノートの revision（0 以上の 10 進数）。str.isdigit() は「²」も通し、int() は 4300 桁を超えると例外になる
REVISION = re.compile(r"[0-9]{1,18}")
# SQLite の INTEGER に収まる番号。収まらない int を渡すと OverflowError で 500 になる
SqliteInt = Annotated[int, Field(ge=-2**63, le=2**63 - 1)]


class RerunRequest(BaseModel):
    sttModel: str | None = None


class NotesPutRequest(BaseModel):
    blocknoteJson: Any
    lastAppliedSummaryVersion: SqliteInt | None = None


class SettingsPutRequest(BaseModel):
    language: str | None = None
    sttModel: str | None = None
    llmModel: str | None = None
    vadSamplingRatio: float | None = None
    liveSttEnabled: bool | None = None
    summaryLanguage: str | None = None
    diarizationEnabled: bool | None = None


@router.get("/meetings")
async def list_meetings(request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        ms = repo_phase3.list_meetings_for_user(conn, request.state.user_id)
    return {"meetings": [{"meetingId": m.id, "title": m.title, "status": m.status, "createdAt": m.created_at,
                          "transcriptVersion": m.transcript_version, "generation": m.generation} for m in ms]}


@router.get("/meetings/{meeting_id}")
async def meeting_detail(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
        stt_counts = repo.count_chunks_by_stt(conn, meeting_id)
        latest = repo.latest_summary(conn, meeting_id)
        drift = repo.sync_drift_percentiles(conn, meeting_id)      # 基本設計 §16.3.1
        live_state = live.compute_live_state(conn, ctx, m, now_ms())
        speakers = repo_phase3.list_speakers(conn, meeting_id)
        diarized = repo.count_jobs(conn, meeting_id, "diarize_meeting", ["completed"]) > 0
    return {
        "meetingId": m.id, "title": m.title, "status": m.status,
        "chunkCounts": {"mic": sum(1 for c in chunks if c.source == "mic"), "system": sum(1 for c in chunks if c.source == "system")},
        "sttStatusCounts": stt_counts, "transcriptVersion": m.transcript_version,
        "latestSummaryVersion": latest.version if latest else None,
        "sttModelUsed": m.stt_model_used, "llmModelUsed": m.llm_model_used, "syncDriftMs": drift,
        "generation": m.generation,      # DELETE の If-Match に使う
        # Phase 3
        "liveState": live_state, "liveSttEnabled": m.live_stt_enabled,
        "languageRatio": json.loads(m.language_ratio_json) if m.language_ratio_json else {},
        "speakers": [{"label": s.label, "name": s.name} for s in speakers], "diarized": diarized,
        "codecs": sorted({c.codec for c in chunks}),
    }


@router.delete("/meetings/{meeting_id}", status_code=204)
async def delete_meeting(meeting_id: str, request: Request, if_match: Annotated[str | None, Header()] = None) -> Response:
    ctx = get_ctx(request)
    # If-Match（会議の世代。GET が返す）は必須。会議 ID だけだと、応答が失われて送り直した削除が、その間に同じ ID で作り直した会議の録音を消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    recordings_dir = ctx.settings.recordings_dir
    moved: Path | None = None      # 退けた録音の元の場所
    try:
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, meeting_id)
            if m is not None and m.generation == if_match:
                recordings = ctx.settings.data_dir / meeting_dir(meeting_id, m.local_user_id)
                if any(same_directory(recordings, ctx.settings.data_dir / meeting_dir(v.id, v.local_user_id))
                       for v in repo.list_case_variants(conn, meeting_id)):
                    # 大文字小文字だけが違う ID の会議と、録音のディレクトリを共有している（区別しないファイルシステム）。消すと、残る会議の録音も消える。
                    # 作成時に断る（routes_phase1 create_meeting）ので、ここに来るのはその検査より前からある行だけ（Phase 2 §21.3 と同じ）
                    return JSONResponse(error_body("VALIDATION", "recordings are shared with a meeting whose id differs only in case"), status_code=422)
                # 録音を消し始めるのは、行の削除が確定した後（storage/deletion.py）。先に消し始めると、途中の失敗・中断で、残った会議の録音が欠ける。
                # 書き込みロックの中で退け、Chunk の PUT（登録・修復の書き込み）と重ねない
                registered = deletion.registered_audio(conn, meeting_id)      # 行を消す前に読む
                # 照合は録音をすべて読むので、イベントループの外で行う。取り消されても、読み終わるまでロックを持つ（_write_off_loop）。行を消した後は
                # await を挟まない（失敗したとき、ロックを手放した後に録音を戻すので、その前にほかの要求を割り込ませない）
                check = partial(deletion.check_before_set_aside, recordings_dir, recordings, m.generation, registered)
                ours = await _write_off_loop(check)
                repo.delete_meeting(conn, meeting_id)
                deletion.set_aside(recordings_dir, recordings, m.generation, registered, ours)
                moved = recordings
            elif not deletion.is_set_aside(recordings_dir, if_match) or repo.get_meeting_by_generation(conn, if_match) is not None:
                # 世代が違えば、指した会議はもう無い（削除は済んでいる）。録音だけを消し終えていなければ、下で続きを消す
                return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    except BaseException:
        # 失敗（COMMIT の失敗を含む）で会議の行は残った。ロックは外れているが、ここまで await を挟まないので、ほかの要求・ジョブは割り込まない
        if moved is not None:
            deletion.put_back(recordings_dir, moved, if_match)
        raise
    # ここから先に失敗しても会議は残らない。500 を返し、録音は退けたまま残る（同じ要求の送り直しか、次の起動で消す）
    await ctx.db.flush()
    deletion.discard(recordings_dir, if_match)
    return Response(status_code=204)


@router.get("/meetings/{meeting_id}/transcript")
async def transcript(meeting_id: str, request: Request, version: int | None = None) -> Any:
    from ..merge.merger import render_lines
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        v = m.transcript_version
        if version is not None and version != v:
            # 読めるのは今の版だけ（run_merge は残す行の版を新しい版に付け替える）。空の一覧を 200 で返すと、発話の無い会議と区別できない
            return JSONResponse(error_body("NOT_FOUND", "transcript version not available"), status_code=404)
        lines, gaps = render_lines(conn, meeting_id, v)
        seq_by_chunk = {c.id: c.sequence_no for c in repo.list_chunks(conn, meeting_id)}
        segs = {s.id: s for s in repo.list_segments(conn, meeting_id, merged_version=v)}
    return {
        "meetingId": meeting_id, "transcriptVersion": v,
        "segments": [{"id": ln.segment_id, "source": ln.source, "startMs": ln.start_ms, "endMs": ln.end_ms, "text": ln.text,
                      "confidence": segs[ln.segment_id].confidence, "language": ln.language,
                      "chunkSequenceNo": seq_by_chunk.get(segs[ln.segment_id].chunk_id, -1),
                      "speakerId": ln.speaker_id, "speakerName": ln.speaker_name} for ln in lines],
        "gaps": [{"source": g.source, "startMs": g.start_ms, "endMs": g.end_ms} for g in gaps],
    }


@router.get("/meetings/{meeting_id}/segments")
async def segments(meeting_id: str, request: Request, includeRejected: bool = False) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        segs = repo.list_segments(conn, meeting_id)
    if not includeRejected:
        segs = [s for s in segs if s.merged_version is not None]
    return {"meetingId": meeting_id, "segments": [s.model_dump() for s in segs]}


@router.get("/meetings/{meeting_id}/summary")
async def summary(meeting_id: str, request: Request, version: SqliteInt | None = None) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        s = repo.latest_summary(conn, meeting_id, version)
    if s is None:
        return JSONResponse(error_body("NOT_FOUND", "summary not found"), status_code=404)
    return {"meetingId": meeting_id, "version": s.version, "summary": json.loads(s.result_json),
            "validation": json.loads(s.validation_json)}


@router.post("/meetings/{meeting_id}/summary/regenerate", status_code=202)
async def regenerate(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None or m.transcript_version == 0:
            return JSONResponse(error_body("VALIDATION", "transcript not ready"), status_code=422)
        if not pipeline.request_regenerate_summary(conn, meeting_id):
            return JSONResponse(error_body("VALIDATION", "summary is already running"), status_code=422)
        jobs = [j for j in repo.list_jobs(conn, meeting_id) if j.job_type == "synthesize_minutes"]
        events = job_events(conn, [j.id for j in jobs])
    # コミットの後に流す（retry と同じ。流さないと、ほかのジョブが走っている間、開いている画面は completed のまま）
    for target, event in events:
        ctx.events.publish(target, event)
    return {"jobId": jobs[0].id if jobs else None}


@router.post("/meetings/{meeting_id}/transcript/rerun", status_code=202)
async def rerun(meeting_id: str, req: RerunRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと会議が transcribing に進み、以後の Chunk の PUT が「確定済み」の 409 になる
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        if req.sttModel is not None and req.sttModel not in ctx.models.installed_stt:
            # 未配置のモデルで作り直すと、全 Chunk が MODEL_MISSING の待機に入る（前の版のまま transcript が進まない）
            return JSONResponse(error_body("VALIDATION", "stt model is not installed"), status_code=422)
        n = pipeline.request_rerun_stt(conn, meeting_id, req.sttModel)
        restarted = repo.get_meeting(conn, meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # 作り直したジョブの全件（画面のジョブを置き換えさせる）と、transcribing に戻った会議を、コミットの後に流す（Phase 2 §21.3 と同じ）
    ctx.events.publish(meeting_id, replaced)
    if restarted is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": restarted.status})
    return {"jobsCreated": n}


@router.get("/meetings/{meeting_id}/notes")
async def get_notes(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            # 控えた revision（repo.delete_meeting）は返さない。消した会議の画面が自分の revision とみなし、作り直した会議の最初のノートとして保存できてしまう
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        n = repo.get_notes(conn, meeting_id)
        revision = repo.notes_revision(conn, meeting_id)
    if n is None:
        # 最初の保存はこの revision を If-Match に付ける。同じ ID の会議を前に削除していれば 0 ではない（repo.delete_meeting）
        return {"meetingId": meeting_id, "blocknoteJson": None, "revision": revision, "lastAppliedSummaryVersion": None}
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.put("/meetings/{meeting_id}/notes")
async def put_notes(meeting_id: str, req: NotesPutRequest, request: Request,
                    if_match: Annotated[str | None, Header()] = None) -> Any:
    ctx = get_ctx(request)
    # If-Match は必須（基本設計 §14）。無い・読めないときに無条件の上書きとして通すと、別の画面の新しい保存を 409 なしで消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    if REVISION.fullmatch(if_match) is None:
        return JSONResponse(error_body("VALIDATION", "If-Match must be a revision number"), status_code=422)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 反映した要約の版は、null なら消し、省略なら前の値のままにする
        n = repo.put_notes(conn, meeting_id, json.dumps(req.blocknoteJson, ensure_ascii=False), int(if_match), req.lastAppliedSummaryVersion,
                           keep_summary_version="lastAppliedSummaryVersion" not in req.model_fields_set)
    if n is None:
        return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "revision mismatch"), status_code=409)
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.post("/meetings/{meeting_id}/chunks/{source}/{sequence_no}/transcribe", status_code=202)
async def transcribe_silent_chunk(meeting_id: str, source: str, sequence_no: SqliteInt, request: Request) -> Any:
    """has_voice=0 の Chunk を手動で STT（基本設計 §13.2）。"""
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        c = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if m is None or c is None:
            return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
        if m.status not in MERGED_STATUSES:
            # merge の前（録音中・transcribing）は受けない。実行待ちの merge が、この Chunk の STT より先に走りうる
            return JSONResponse(error_body("VALIDATION", "transcript is not ready"), status_code=422)
        if c.stt_status != "skipped":
            # 対象は VAD が無音と判定した Chunk だけ。それ以外は transcribe ジョブが既にあり（一意制約）、
            # ジョブを作れないまま queued にすると、終端にならない Chunk が残って merge が永久に止まる
            return JSONResponse(error_body("VALIDATION", "chunk is not a skipped chunk"), status_code=422)
        job_id = repo.insert_job(conn, meeting_id, "transcribe_chunk", chunk_id=c.id)
        if job_id is None:
            return JSONResponse(error_body("VALIDATION", "chunk already has a transcribe job"), status_code=422)
        repo.update_chunk(conn, c.id, stt_status="queued", has_voice=True)
        # 完了済みの merge ジョブを消す。この Chunk の STT が終わると ensure_merge_job が作り直し、transcript の版が上がる。
        # 要約は自動では作り直さない（会議は transcribed に戻る。利用者が再生成を選ぶ）
        repo.delete_finished_job(conn, meeting_id, "merge_transcript")
        # 完了済みの話者分離も消す。分離は completed の Chunk だけを入力にしたので、この Chunk の音声の区間には話者区間がない。
        # 残すと ensure_merge_job が分離を作り直さずに merge へ進み、拾い直した segments は話者の無いまま公開される。
        # 作り直した分離は、話者の付いた segments を変えず、話者の無い segments だけに付ける（handle_diarize の _align_labels）。
        # 分離が実行待ち・実行中なら、ここでは消せない（一意制約の行は 1 つ）。この Chunk の STT の完了時に
        # on_transcribe_completed が、実行中の分離を pending に戻すか、先に終わった分離を消して作り直させる。
        # 分離が先に終わっても、on_diarize_finished はこの Chunk が終端になるまで merge を作らない
        repo.delete_finished_job(conn, meeting_id, "diarize_meeting")
        repo.record_metric(conn, "vad_manual_transcribe", 1, meeting_id=meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # コミットの後に、今の全件を流す（Phase 2 §21.3 と同じ）。作ったジョブだけを流すと、消した merge・分離の行が画面に残る
    ctx.events.publish(meeting_id, replaced)
    return {"jobId": job_id}


@router.put("/settings")
async def put_settings(req: SettingsPutRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    values = {k: v for k, v in {
        "language": req.language, "stt_model": req.sttModel, "llm_model": req.llmModel, "vad_sampling_ratio": req.vadSamplingRatio,
        "live_stt_enabled": req.liveSttEnabled, "summary_language": req.summaryLanguage, "diarization_enabled": req.diarizationEnabled,
    }.items() if v is not None}
    error = clean_settings(values)      # 検査に通らなければ 1 つも保存しない
    if error is not None:
        return JSONResponse(error_body("VALIDATION", error), status_code=422)
    async with ctx.db.write() as conn:
        for k, v in values.items():
            repo.put_setting(conn, k, v)
    ctx.settings = ctx.settings.with_overrides(values)
    # モデルの指定を変えたら選定をやり直す（やり直さないと再起動するまで前のモデルで走る）
    if "stt_model" in values:
        refresh_stt(ctx)
    if "llm_model" in values:
        await refresh_llm(ctx)
    warnings: list[str] = []
    if values.get("live_stt_enabled") and ctx.models.tier in ("gpu_small", "cpu_only"):
        warnings.append("この区分では Live STT が録音に影響する可能性があります（§2.1）")
    return {"updated": sorted(values), "warnings": warnings}
```

## 20.4 Phase 3 ルート `api/routes_phase3.py`

```python
# minutes_local/api/routes_phase3.py
"""話者・Live・利用者・復旧。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..auth.users import list_users
from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..jobs import live
from .common import error_body, get_ctx

router = APIRouter(prefix="/v1")


class SpeakersPutRequest(BaseModel):
    speakers: list[dict[str, str | None]]   # [{label, name}]


class LivePutRequest(BaseModel):
    enabled: bool


@router.get("/meetings/{meeting_id}/speakers")
async def get_speakers(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        labels = {r["speaker_id"] for r in conn.execute(
            "SELECT DISTINCT speaker_id FROM transcript_segments WHERE meeting_id = ? AND speaker_id IS NOT NULL", (meeting_id,)).fetchall()}
        names = {s.label: s.name for s in repo_phase3.list_speakers(conn, meeting_id)}
    return {"meetingId": meeting_id, "speakers": [{"label": lb, "name": names.get(lb)} for lb in sorted(labels | set(names))]}


@router.put("/meetings/{meeting_id}/speakers")
async def put_speakers(meeting_id: str, req: SpeakersPutRequest, request: Request) -> Any:
    """ラベル → 名前。名前は利用者が付ける（Invariant 9）。"""
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        for sp in req.speakers:
            label = sp.get("label")
            if not label:
                continue
            repo_phase3.upsert_speaker(conn, meeting_id, label, sp.get("name") or None)
        speakers = repo_phase3.list_speakers(conn, meeting_id)
    return {"meetingId": meeting_id, "speakers": [{"label": s.label, "name": s.name} for s in speakers]}


@router.get("/meetings/{meeting_id}/live")
async def get_live(meeting_id: str, request: Request, since: int = 0) -> Any:
    """未マージの生セグメント（Live Transcript ペイン用）。

    since は created_at（epoch ms）で、**境界を含む**（live_segments_since 参照）。
    返す cursor は取得したセグメントの最大 created_at なので、次回の呼び出しでは
    その 1 ミリ秒分が再送される。受信側は id で重複排除すること（クライアント側 §2.1）。
    """
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        segs = repo_phase3.live_segments_since(conn, meeting_id, since)
        state = live.compute_live_state(conn, ctx, m, now_ms())
    return {"meetingId": meeting_id, "liveState": state,
            "segments": [{"id": s.id, "source": s.source, "startMs": s.start_ms, "endMs": s.end_ms, "text": s.text,
                          "language": s.language, "confidence": s.confidence, "createdAt": s.created_at} for s in segs],
            "cursor": max((s.created_at for s in segs), default=since)}


@router.put("/meetings/{meeting_id}/live")
async def put_live(meeting_id: str, req: LivePutRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        live.set_live_enabled(conn, meeting_id, req.enabled and live.live_allowed(ctx))
        m = repo.get_meeting(conn, meeting_id)
    return {"meetingId": meeting_id, "liveSttEnabled": bool(m and m.live_stt_enabled), "allowed": live.live_allowed(ctx)}


@router.get("/users/me")
async def me(request: Request) -> Any:
    ctx = get_ctx(request)
    uid = request.state.user_id
    name = "local"
    if ctx.multi_user:
        with ctx.db.read() as conn:
            names = {u.id: u.name for u in list_users(conn)}
        name = names.get(uid, uid)
    return {"userId": uid, "name": name, "multiUser": ctx.multi_user}
```

## 20.5 ジョブルート `api/routes_jobs.py`（変更）

Phase 2 §21.4 からの変更点：`POST /jobs/{id}/retry` が transcribe の Chunk を `queued` に戻したとき、同じトランザクションで言語比率を数え直して保存する（§2.3。処理は §8 `pipeline.retry_failed_job` にあり、録音の修復の後の自動の再開でも同じ）。STT の再実行で failed になった Chunk の前の行は、failed の間は数え、再試行でやり直しを待つ間は数えない（§6 `repo_phase3.language_ratio`）。`exclude-failed` は Phase 2 のまま `pipeline.exclude_failed(conn, meeting_id)` を 2 引数で呼ぶ（§21 の後の互換の既定値）。変えたジョブをコミットの後に流すのも Phase 2 §21.4 と同じ。

```python
# minutes_local/api/routes_jobs.py
"""ジョブの一覧・再試行・failed の除外。Phase 3 で再試行の言語比率の保存を追加（pipeline.retry_failed_job）。"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..db import repo
from ..jobs import pipeline
from .common import POST_FINALIZE_STATUSES, error_body, get_ctx

router = APIRouter(prefix="/v1")

STATUSES = ("pending", "leased", "processing", "retrying", "completed", "failed", "cancelled")


def job_view(j: Any) -> dict[str, Any]:
    return {"jobId": j.id, "creationSeq": j.creation_seq, "jobType": j.job_type, "status": j.status, "chunkId": j.chunk_id, "attempts": j.attempts,
            "errorClass": j.error_class, "lastError": j.last_error, "modelName": j.model_name,
            "durationMs": j.duration_ms, "updatedAt": j.updated_at}


def job_events(conn: sqlite3.Connection, job_ids: list[str]) -> list[tuple[str, dict[str, Any]]]:
    """流す job イベント（会議 ID, イベント）。書き込みトランザクションの中で読んで確定し、コミットの後に流す（Runner._job_events と同じ）。"""
    jobs = (repo.get_job(conn, job_id) for job_id in job_ids)
    return [(j.meeting_id, {"type": "job", "job": j.model_dump()}) for j in jobs if j is not None]


@router.get("/meetings/{meeting_id}/jobs")
async def list_jobs(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        jobs = repo.list_jobs(conn, meeting_id)
    counts = dict.fromkeys(STATUSES, 0)
    for j in jobs:
        counts[j.status] += 1
    return {"meetingId": meeting_id, "jobs": [job_view(j) for j in jobs], "counts": counts}


@router.post("/jobs/{job_id}/retry")
async def retry(job_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        ok = pipeline.retry_failed_job(conn, job_id)      # 言語比率の保存（Phase 3）もここで行う
        events = job_events(conn, [job_id])
    if not ok:
        return JSONResponse(error_body("VALIDATION", "job is not failed"), status_code=422)
    # ワーカーが拾うまで待たせずに pending を流す（流さないと、ほかのジョブが走っている間、別の画面は failed のまま）
    for meeting_id, event in events:
        ctx.events.publish(meeting_id, event)
    return {"jobId": job_id, "status": "pending"}


@router.post("/meetings/{meeting_id}/jobs/exclude-failed")
async def exclude_failed(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            # 確かめないと、merge ジョブの挿入が外部キー違反になり 500 を返す
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと、Chunk がまだ 1 件も無い会議に merge が作られて transcribed に進み、以後の Chunk の PUT が
            # 「確定済み」の 409 になる。0 件で確定した会議の merge は on_finalized が作る
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        excluded, merge = pipeline.exclude_failed(conn, meeting_id)
        events = job_events(conn, [*excluded, *([merge] if merge is not None else [])])
    for target, event in events:
        ctx.events.publish(target, event)
    return {"meetingId": meeting_id, "excluded": len(excluded)}
```


---

# 21. ジョブハンドラ `jobs/handlers.py`（変更）

追加：`handle_live_transcribe`、`handle_diarize`、`handle_compress`。変更：`handle_transcribe`（言語判定・Live 結果の再利用・言語比率）、`handle_summary`（要約言語・話者名付き入力）。

```python
# minutes_local/jobs/handlers.py
"""7 種のジョブ本体。ML 処理は db.write() の外で行い、結果の書き込みだけをトランザクションに入れる。"""
from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import closing, suppress
from pathlib import Path
from typing import TypeVar

import anyio

from ..config import MAX_CONCURRENT_STT_LIMIT
from ..db import repo, repo_phase3
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job, Segment, SummaryVersion
from ..diarization.provider import MAX_TIMELINE_MS, DiarizationProvider, DiarizationRequest, DiarizationResult, SpeakerTurn, check_timeline_span, timeline_bounds
from ..llm.caveats import caveats_for
from ..llm.map_reduce import synthesize
from ..llm.prompts import MIXED_NOTE_EN, MIXED_NOTE_JA, PROMPT_VERSION
from ..llm.schema import MeetingSummary, SummaryValidationReport
from ..llm.validate import SegmentIndex, validate
from ..merge.merger import format_for_llm, render_lines, run_merge
from ..merge.normalize import normalize
from ..stt.confidence import confidence
from ..stt.language import LanguageGuess, resolve_chunk_language
from ..stt.overlap import build_input, to_absolute
from ..stt.provider import STTRequest, STTResult
from ..storage.files import InvalidWavError, PcmTooLongError, build_wav, read_pcm, sha256_hex, sync_directories, write_atomic
from . import pipeline
from .context import MAX_CONCURRENT_DIARIZE, STT_TYPES, AppContext, count_running_stt, is_diarizing
from .events import jobs_event
from .retry import InvalidAudioError, JobTimeoutError, ModelMissingError, ProviderUnreachableError, ReadSlotBusyError, normalize_exception
from .runner import JobEvent, JobRunner
from .selection import may_overlap, refresh_llm, refresh_stt

log = logging.getLogger(__name__)

DEFAULT_LLM_CTX_TOKENS = 8192
# VAD・STT が音声を読めなかった後、書き込みロックの下で保存済みファイルを確かめ直す読み取りの上限（秒）。超えたら missing にせず TIMEOUT にする。
# 名前は VAD のままだが、確かめ直し（_recover_unreadable_chunk）と枠（_recheck_slots）は VAD と STT で共有する
VAD_RECHECK_TIMEOUT_S = 10.0
# 確かめ直しの読み取りは既定の executor（asyncio.to_thread。VAD・STT なども使う）ではなく、専用の上限付きのスレッドで行う。
# 打ち切った読み取りのスレッドは止められないので、終わるまで枠を占めたままにする。枠が無ければ読み取りを始めずに打ち切り扱いにする
# （取り外し中の記憶装置で止まった読み取りが積み重なり、共有の executor を使い切って他のジョブまで止めないため）
VAD_RECHECK_MAX_WORKERS = 2
# 読み取りのスレッドはデーモンにする（ThreadPoolExecutor は使わない）。ThreadPoolExecutor のワーカーは終了時に join されるので、
# 打ち切った後も止まったままの読み取りがあると、サーバーの終了（インタープリタの終了）がその読み取りを待って止まる。
# デーモンのスレッドは読むだけで何も書かないので、終了時に置き去りにしてよい。同時に動く数は _recheck_slots が抑える
_recheck_slots = threading.BoundedSemaphore(VAD_RECHECK_MAX_WORKERS)
# ジョブ（VAD・STT・Live STT・圧縮）の最初の音声の読み取りの上限（秒）と枠（Live STT と圧縮の枠は下の _live_read_slots・_compress_read_slots）。普段は 1 秒未満。読み取りはイベントループの外のデーモンのスレッドで行う（_read_off_loop）。
# 確かめ直し（VAD_RECHECK_* / _recheck_slots）とは枠を分ける。共有すると、普段の読み取りが確かめ直しの枠を埋める。
# 普段同時に読むのは Runner の数（max_concurrent_stt）まで（ハンドラは 1 つずつ読む）。Runner の本数は config.MAX_CONCURRENT_STT_LIMIT（4）までに
# 抑えてあり（settings テーブルの範囲外の値は with_overrides が捨てる）、この枠より小さい。枠が尽きるのは止まった読み取りが溜まったときだけ
# （そのときのジョブは読み取りを始めずに ReadSlotBusyError で、回数を使わずに待つ。STT が Overlap に使う前の Chunk の読み取りは待たずに Overlap なしで続ける）
CHUNK_READ_TIMEOUT_S = 30.0
CHUNK_READ_MAX_WORKERS = 8
_read_slots = threading.BoundedSemaphore(CHUNK_READ_MAX_WORKERS)
# 圧縮（compress_chunk）の読み取りは、確定のジョブ（VAD・STT）の枠（_read_slots）とは別の枠で行う。圧縮は completed から
# compress_after_days を過ぎた会議の Chunk ごとに 1 件あり、古いファイルだけが止まる記憶装置（クラウドの同期が手元から外したファイル・
# 傷んだ領域など）では、圧縮の止まった読み取りが試行のたびに枠を 1 つずつ占め続ける。共有すると、録ったばかりの会議の VAD・STT の
# 読み取りが枠不足で待ち続ける（ReadSlotBusyError。回数は使わない）。圧縮は最低優先で急がないので、枠は小さくてよい。枠が無いときの扱い（読まずに ReadSlotBusyError）は同じ
COMPRESS_READ_MAX_WORKERS = 2
_compress_read_slots = threading.BoundedSemaphore(COMPRESS_READ_MAX_WORKERS)
# Live STT（live_transcribe_chunk）の読み取りも、確定のジョブの枠とは別の枠で行う。Live は録音中の Chunk ごとに 1 件あり、失敗しても
# 後続に影響しない（確定の STT が後から救う。§8 on_job_failed）。記憶装置が止まると、止まった Live の読み取りが試行ごとに枠を 1 つずつ
# 占める。共有すると、確定の VAD・STT の読み取りが枠不足で待ち続ける（ReadSlotBusyError）。Live の読み取りは Runner が 1 件ずつ行うので、
# 普段同時に読むのは Runner の数（上限 config.MAX_CONCURRENT_STT_LIMIT）まで。同じ数にして、止まった読み取りが無い間は枠不足にしない
LIVE_READ_MAX_WORKERS = MAX_CONCURRENT_STT_LIMIT
_live_read_slots = threading.BoundedSemaphore(LIVE_READ_MAX_WORKERS)
_T = TypeVar("_T")


def read_chunk_pcm(ctx: AppContext, chunk: AudioChunk, max_samples: int | None = None) -> bytes:
    """Chunk の PCM を読む。行を読んでからファイルを開くまでの間に圧縮（§2.4）がファイルを置き換えていたら、行を読み直して読む。

    読み直さないと、置き換わった直後の読み取りが「ファイルなし」で失敗し、呼び出し側が正常な Chunk を missing にする。
    read_pcm の存在確認の後・読み取りの前に置き換わると OSError（FileNotFoundError）になるので、それも読み直しの対象にする。
    パスが変わっていなければ本当の欠損・破損なので、元の例外をそのまま返す。
    max_samples は read_pcm に渡す（超えれば PcmTooLongError。読み直しの対象ではない）。
    イベントループの外のスレッド（_read_off_loop・分離のスレッド）から呼ぶ。行の読み直しは共有の接続を使わない（_lookup_chunk_isolated）
    """
    try:
        return read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256, ctx.codec, max_samples)
    except (InvalidWavError, OSError):
        fresh = _lookup_chunk_isolated(ctx, chunk.id)
        if fresh is None or fresh.local_path == chunk.local_path:
            raise
        return read_pcm(ctx.settings.data_dir, fresh.local_path, fresh.sha256, ctx.codec, max_samples)


def _lookup_chunk_isolated(ctx: AppContext, chunk_id: str) -> AudioChunk | None:
    """read_chunk_pcm の行の読み直し。共有の _read_conn（ctx.db.read()）を使わず、呼んだスレッドで専用の接続を開いて閉じる。

    共有の接続はイベントループの上の読み取り（API・SSE・heartbeat・ハンドラ）も使い、SQLite は 1 つの接続の呼び出しを 1 つずつ通す。
    読み取りのスレッドがその接続の上で止まる（取り外し中の記憶装置・busy_timeout の待ち）と、ループ側の読み取りが接続を待ってループごと止まり、
    CHUNK_READ_TIMEOUT_S の打ち切り（ループの上のタイマー）も働かない。専用の接続なら待つのはこのスレッドだけで、
    _read_off_loop は上限で打ち切り、スレッドは接続ごと置き去りにする（デーモン。終われば接続を閉じ、枠を返す）。
    読み直すのは失敗した読み取りの後だけなので、接続を開く手間は普段の読み取りにかからない。
    _read_conn と同じく自動コミットの接続で、コミット済みの最新の行を読む（圧縮の切り替えを追える）。
    待つ上限（timeout）は共有の接続の busy_timeout と同じ 5 秒
    """
    with closing(sqlite3.connect(ctx.db.path, isolation_level=None, timeout=5.0)) as conn:
        conn.row_factory = sqlite3.Row
        return repo.get_chunk(conn, chunk_id)


def _read_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """保存済みファイルを読み、WAV の sha256 まで照合する。読めなければ None。

    規則は routes_phase1._stored_chunk_intact と同じ（欠損・sha256 不一致・復号の失敗・OSError は読めない扱い）。
    jobs から api を import しない（向きが逆になる）ので、同じ規則をここにも置く
    """
    try:
        return read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256, ctx.codec)
    except (InvalidWavError, OSError):
        return None


def _start_daemon_read(fn: Callable[[], _T], name: str) -> Future[_T]:
    """fn（音声の読み取り。_write_off_loop は書き込み）をデーモンのスレッドで始め、その結果を Future で返す。

    asyncio.wait_for の打ち切りで Future が取り消されたら（まだ始まっていなければ）読まずに終わる。
    fn の例外は Future に入れ、呼び出し側の await で投げ直す（握りつぶさない）。
    既定の executor（asyncio.to_thread）は使わない。止まった読み取りのスレッドが VAD・STT の to_thread を埋め、終了時の join でサーバーの停止も止める
    """
    future: Future[_T] = Future()

    def run() -> None:
        if not future.set_running_or_notify_cancel():
            return
        try:
            result = fn()
        except BaseException as exc:
            future.set_exception(exc)
            return
        future.set_result(result)

    threading.Thread(target=run, name=name, daemon=True).start()
    return future


async def _read_off_loop(fn: Callable[[], _T], what: str, slots: threading.BoundedSemaphore | None = None,
                         timeout_s: float | None = None) -> _T:
    """ジョブの音声の読み取り（sha256 の照合・復号を含む）を、イベントループの外のデーモンのスレッドで行う。

    ループで読むと、止まった記憶装置（取り外し中など）の読み取りが API・SSE・heartbeat まで止める。
    fn はループと共有するもの（ctx.db.read() の _read_conn など）を使わない。止まった fn がそれを握ると、ループ側が待ってループごと止まる
    （read_chunk_pcm の行の読み直しは専用の接続。_lookup_chunk_isolated）。
    timeout_s（省略すれば CHUNK_READ_TIMEOUT_S）で打ち切って JobTimeoutError（TIMEOUT。Runner が再試行する）にする。無事か分からないので missing にしない。
    枠（slots。省略すれば確定のジョブの _read_slots。Live STT は _live_read_slots、圧縮は _compress_read_slots、起動時の照合は Phase 2 の sweeper._resume_read_slots、PUT・確定の確かめ直しと同期は routes_phase1._put_recheck_slots ほか）は読み取りのスレッドが実際に終わったときに返す。
    枠が無ければ読み取りを始めずに ReadSlotBusyError にする（枠が空くのを待たない。待つと、止まった読み取りが枠を占める間、待つ Runner も止まる）。
    ReadSlotBusyError は TIMEOUT として記録し、回数（max_attempts）を使わずに 5 分ごとに再試行する（ジョブのファイルを読んでいないので、
    無事なファイルのジョブを回数切れにしない。確定のジョブ・Live STT・圧縮のどの枠でも同じ。ただし STT が Overlap に使う前の Chunk の読み取りは、
    打ち切りと同じく _run_stt が捕まえて Overlap なしで続ける）。確かめ直しの _recheck_stored_pcm の枠が
    無いときは回数を使う（そのジョブのファイルは最初の読み取りで読めなかった）。fn の例外（InvalidWavError・OSError）はそのまま投げ直す
    """
    slots = _read_slots if slots is None else slots   # 返す先を取った時点のものに固定する
    limit_s = CHUNK_READ_TIMEOUT_S if timeout_s is None else timeout_s
    if not slots.acquire(blocking=False):
        raise ReadSlotBusyError(f"chunk read skipped: all read workers are busy ({what})")
    try:
        future = _start_daemon_read(fn, "chunk-read")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    read = asyncio.wrap_future(future)
    try:
        done, _pending = await asyncio.wait({read}, timeout=limit_s)
    except BaseException:
        read.cancel()   # 呼び出し側の取り消し。読み取りのスレッドは止められないので、結果を捨てる
        raise
    if not done:
        # 上限の時点で終わっていなければ、その後に何で終わっても打ち切り（JobTimeoutError）にする。
        # 上限の後に Future の状態を見ると、直後に失敗で終わった読み取りの OSError（TimeoutError を含む）を投げ直し、
        # 呼び出し側の except OSError が打ち切りを読めないファイルとして確かめ直しへ進めてしまう
        read.cancel()   # 後から終わった結果・例外は捨てる（取り出されない例外の警告を出さない）
        raise JobTimeoutError(f"chunk read exceeded {limit_s:.0f}s: {what}")
    # 上限の前に終わった。読み取り自体の例外（InvalidWavError・OSError。ETIMEDOUT の TimeoutError も）はそのまま投げ直す
    return read.result()


async def _write_off_loop(fn: Callable[[], _T]) -> _T:
    """録音・控えの書き込みを、イベントループの外のデーモンのスレッドで行い、終わるまで待つ。書き込みロックの中で呼ぶ。

    ループで書くと、止まった記憶装置（取り外し中など）が、読み取りの API・SSE まで止める。読み取り（_read_off_loop）と違って上限を付けず、
    呼び出し側が取り消されても、終わるまで抜けない。書き込みのスレッドは止められないので、先に抜けてロックを手放すと、その間に削除・作り直しされた
    会議の場所へ、後からの rename が前の録音を置く。取り消しは、終わった後に伝える
    """
    work = asyncio.wrap_future(_start_daemon_read(fn, "storage-write"))
    try:
        await asyncio.wait({work})
    except asyncio.CancelledError:
        # 取り消しは、この要求が終わるまで何度でも届く。最初の 1 つを下で伝えるので、残りは捨てて待ち直す。anyio はイベントループの 1 周ごとに
        # 送り直すので、シールドで止める（止めないと、書き込みが終わるまでループが空回りする）。シールドは Task.cancel() を止めないので、待ち直しも要る
        with anyio.CancelScope(shield=True):
            while not work.done():
                with suppress(asyncio.CancelledError):
                    await asyncio.wait({work})
        if work.exception() is not None:      # 取り出さない例外の警告を出さず、記録に残す
            log.error("a write failed after its request was cancelled: %s", work.exception())
        raise
    return work.result()


async def _recheck_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """_read_stored_pcm を専用のスレッドで行い、VAD_RECHECK_TIMEOUT_S で打ち切る（TimeoutError）。

    枠（VAD_RECHECK_MAX_WORKERS）は読み取りのスレッドが実際に終わったときに返す。打ち切った後もスレッドが止まっている間は返さない。
    枠が無ければ読み取りを始めずに TimeoutError にする（呼び出し側は打ち切りと同じく missing にせず再試行に回す）。
    枠が空くのを待たない。枠が無いときも打ち切りと同じ JobTimeoutError（TIMEOUT）で、回数（max_attempts）を 1 回使う。
    回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返す
    （_read_off_loop の枠が無いとき（ReadSlotBusyError。回数を使わない）と違い、このジョブのファイルは最初の読み取りで読めなかった）
    """
    slots = _recheck_slots   # 返す先を取った時点のものに固定する
    if not slots.acquire(blocking=False):
        raise TimeoutError("stored audio recheck skipped: all recheck workers are busy")
    try:
        future = _start_daemon_read(lambda: _read_stored_pcm(ctx, chunk), "vad-recheck")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    return await asyncio.wait_for(asyncio.wrap_future(future), VAD_RECHECK_TIMEOUT_S)


def _stt_model_for(ctx: AppContext, meeting_id: str, conn) -> str | None:  # type: ignore[no-untyped-def]
    m = repo.get_meeting(conn, meeting_id)
    if m is not None and m.stt_model_used:
        return m.stt_model_used
    return ctx.models.stt.name if ctx.models.stt else None


def _created_job_events(conn: sqlite3.Connection, job_id: str | None) -> list[JobEvent]:
    """ハンドラのトランザクションで作ったジョブのイベント（作っていなければ空）。Runner と同じく、書き込みトランザクションの中で読んで確定し、
    コミットの後に _publish_committed で流す（Phase 2 §13）。コミットの後に読み直すと、その失敗で pending のイベントが流れない"""
    return [] if job_id is None else JobRunner._job_events(conn, job_id)


def _publish_committed(ctx: AppContext, events: list[JobEvent]) -> None:
    """ハンドラが書き込みをコミットした後のイベントを流す。DB は読まない。

    配信の失敗を Runner へ伝えると、終わった試行が失敗として記録され再試行される（completed にした行も、lease が残っている間は retrying に戻る）。
    記録だけして続ける（購読側は再接続時の補完で追いつく。Phase 2 §13）。Exception だけを捕まえ、CancelledError は止めない
    """
    for meeting_id, event in events:
        try:
            ctx.events.publish(meeting_id, event)
        except Exception:
            log.exception("failed to publish a %s event after commit", event["type"])


# ---- vad ----

def _sampled_for_stt(chunk: AudioChunk, ratio: float) -> bool:
    """無音と判定した Chunk を、判定の誤りを測るために STT に回すか（設定 vad_sampling_ratio。基本設計 §13.2）。0 なら回さず、1 ならすべて回す。
    乱数ではなく Chunk の ID で決める（VAD をやり直しても同じ結果になる）。"""
    return int(sha256_hex(chunk.id.encode())[:8], 16) < ratio * 2**32


async def handle_vad(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
    if ctx.vad is None:
        # モデル未配置：ブラウザ側の has_voice をそのまま採用し、vad_source は browser_rms のまま。
        # 例外を投げずに戻るので runner は processing_jobs.status を completed にし、Phase 2 基本設計 §9.5 の
        # transcribe_chunk 生成へ進む。skipped は audio_chunks.stt_status 専用の値であり、
        # processing_jobs.status には存在しない（Phase 2 基本設計 §13.1）。
        async with ctx.db.write() as conn:
            # lease が失効していれば書かない（Phase 2 基本設計 §9.3）。検査と書き込みは同じトランザクションで行う
            if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
                return None
            to_stt = chunk.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
            _, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn),
                                                   ctx.diarization_active)
            events = _created_job_events(conn, created)
        _publish_committed(ctx, events)
        return None
    try:
        pcm = await _read_off_loop(lambda: read_chunk_pcm(ctx, chunk), chunk.id)
    except (InvalidWavError, OSError) as e:
        # 読めないファイル（権限・取り外し。read_chunk_pcm は読み直しても読めなければ OSError のまま返す）も、壊れた WAV と同じく
        # 修復を確かめ直し、無事でなければ missing にする。OSError のまま投げると INTERNAL で再試行を回数切れまで繰り返し、Chunk も missing にならない
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    result = await asyncio.to_thread(ctx.vad.detect, pcm)
    async with ctx.db.write() as conn:
        # 失効した旧ワーカーが書くと、failed の vad ジョブを残したまま Chunk が進む（Phase 2 §12 handle_vad）
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        # 既に適用済み（再試行で queued / completed の Chunk に来た）なら、VAD の値も書き換えない。
        # サンプリングで STT に回す無音の Chunk も、has_voice には VAD の判定（無音）を残す
        to_stt = result.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
        applied, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn),
                                                     ctx.diarization_active)
        if applied:
            repo.update_chunk(conn, chunk.id, has_voice=result.has_voice, server_vad_score=result.voiced_ratio, vad_source="server_silero")
        events = _created_job_events(conn, created)
    # 作った transcribe はコミットの後に流す（流さないと lease されるまでイベントに出ない。Phase 2 §20 と同じ）
    _publish_committed(ctx, events)
    return None


async def _recover_unreadable_chunk(ctx: AppContext, job: Job, chunk: AudioChunk, error: Exception) -> bytes:
    """確定のジョブ（VAD・STT）が Chunk の音声を読めなかった後の扱い。修復済みならその PCM を返し、そうでなければ例外を投げる。

    Live STT は呼ばない（_run_stt。Live の読み取りの失敗では save_status を変えず、欠損の判定は確定の VAD・STT に任せる）。

    読めなければ（lease が現行なら）missing にして InvalidAudioError、確かめ直しを打ち切ったら missing にせず JobTimeoutError。
    missing と一緒にジョブも failed にする（repo.mark_job_unreadable）。Runner は、投げた例外から残りの記録（所要時間・計測値）を行う。
    lease が失効していれば何も書かずに InvalidAudioError（旧ワーカーの報告は finish_job の fencing が無視する）
    """
    repaired: bytes | None = None
    recheck_failure: str | None = None
    async with ctx.db.write() as conn:
        # 成功時と同じく、失効した旧ワーカーは Chunk を書かない（Phase 2 §12 _recover_unreadable_chunk）。例外はそのまま投げる。
        # 確かめずに missing にすると、失効した旧ワーカーが、修復済みで再試行中の Chunk を missing にしうる
        if repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            # 読めなかった後・このロックを取る前に再 PUT の修復（書き込みロックの下で書き戻す）が入っていれば、ファイルは無事。
            # 同じトランザクションで行を読み直して照合し（_stored_chunk_intact と同じ規則）、無事なら missing にせずジョブを続ける。
            # 確かめずに missing にすると、修復した Chunk を欠損と記録し、再試行しない INVALID_AUDIO でジョブが止まる
            current = repo.get_chunk(conn, chunk.id)
            # 読み取りは書き込みロックを持ったまま行う。修復も同じロックの下で書き戻すので、確かめてから missing を書くまでに
            # 割り込まない（行だけを読み直すのでは足りない。修復は同じパス・同じ sha256 で書き戻すことがある）。
            # 読み取りが止まる（取り外し中の記憶装置など）と、ロックを待つ書き込み（PUT・他のジョブ）がすべて止まるので、
            # VAD_RECHECK_TIMEOUT_S で打ち切る。打ち切ったら、無事かは分からないので missing にせず、ロックを手放してから
            # JobTimeoutError（TIMEOUT。Runner が再試行する）にする。読み取りのスレッドは止められないが、読むだけで何も書かない。
            # 止まったスレッドが共有の executor を埋めないよう、専用の上限付きのスレッドで読む（_recheck_stored_pcm）
            if current is not None:
                try:
                    repaired = await _recheck_stored_pcm(ctx, current)
                except TimeoutError as te:
                    recheck_failure = str(te) or f"stored audio recheck exceeded {VAD_RECHECK_TIMEOUT_S:.0f}s"
            if repaired is None and recheck_failure is None:
                repo.update_chunk(conn, chunk.id, save_status="missing")
                repo.mark_job_unreadable(conn, job.id, job.lease_owner or "", job.attempts, str(error))
                if job.job_type == "transcribe_chunk":
                    # この後に落ちると Runner の後続処理（on_job_failed）は走らない。Chunk が queued のままだと、除外しても merge が作られない
                    pipeline.on_transcribe_failed(conn, chunk)
    if recheck_failure is not None:
        raise JobTimeoutError(recheck_failure) from error
    if repaired is None:
        raise InvalidAudioError(str(error)) from error
    return repaired


# ---- STT 共通 ----

async def _run_stt(ctx: AppContext, job: Job, chunk: AudioChunk, *, with_overlap: bool) -> tuple[STTResult, int, str, str, LanguageGuess | None] | None:
    """(結果, prefix_ms, モデル名, 使用言語, 判定結果)。実行中の要約と一緒に載らず、始めずに待機へ戻したら None。"""
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, job.meeting_id)
        prev = repo.get_chunk_by_key(conn, chunk.meeting_id, chunk.source, chunk.sequence_no - 1) if with_overlap else None
    if meeting is None:
        raise InvalidAudioError("meeting missing")
    if ctx.models.stt is None:
        refresh_stt(ctx)   # 起動後に配置・取得したモデルを拾う。起動時の選定のままだと、再起動するまで待ち続ける
    model_name = job.model_name or meeting.stt_model_used or (ctx.models.stt.name if ctx.models.stt else None)
    if model_name is None:
        raise ModelMissingError("no STT model available")
    async with ctx.db.write() as conn:
        # lease の判定（Runner.allowed_types）の後に、使うモデル（上の refresh_stt）や LLM の選定が変わっていれば、実行中の要約と一緒に載るとは限らない。
        # 載らなければ始めずに待機へ戻す（試行回数も戻す）。要約が終わるまで lease されないので、取り直しは繰り返さない
        summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + ctx.summary_in_flight
        if summary_running > 0 and not may_overlap(ctx, [model_name]):
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        if job.model_name is None:
            # この後ワーカーごと落ちると失敗は報告されず、使ったモデルは行からも読めない。Sweeper が回数切れのときに見る（Phase 2 §14 _fail_exhausted）
            repo.record_attempt_stt_model(conn, job.id, job.lease_owner or "", job.attempts, model_name)
    compute = ctx.models.stt.compute_type if ctx.models.stt else "int8"
    device = ctx.models.stt.device if ctx.models.stt else "cpu"
    try:
        # Live STT（with_overlap=False）は Live の枠で読む。止まった Live の読み取りが確定の VAD・STT の枠を埋めない
        pcm = await _read_off_loop(lambda: read_chunk_pcm(ctx, chunk), chunk.id, _read_slots if with_overlap else _live_read_slots)
    except (InvalidWavError, OSError) as e:
        if not with_overlap:
            # Live STT は save_status を変えない。録音中の一時的な失敗で missing にすると、後で読めても確定の処理が欠損として扱う。
            # 欠損の判定は確定の VAD・STT に任せ、Live は INVALID_AUDIO（再試行しない）で止める（Live の失敗は後続に影響しない。§8 on_job_failed）
            raise InvalidAudioError(str(e)) from e
        # handle_vad と同じく、OSError（権限・取り外し）も含めて lease の確認と修復の確かめ直しを通してから missing にする
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    prev_pcm: bytes | None = None
    # Overlap は、前の Chunk の終わりが今の Chunk の始まりと一致するときだけ付ける（Phase 2 §12 handle_transcribe）
    if prev is not None and prev.end_offset_ms == chunk.start_offset_ms:
        # 前の Chunk は Overlap に使うだけ。読めなければ Overlap なしで続け、ここでは missing にしない（Phase 2 §12 handle_transcribe）
        prev_chunk = prev   # lambda に渡す（mypy は外側の絞り込みを lambda の中へ持ち込まない）
        try:
            prev_pcm = await _read_off_loop(lambda: read_chunk_pcm(ctx, prev_chunk), prev_chunk.id)
        except (InvalidWavError, OSError, JobTimeoutError) as e:   # 打ち切り・枠が無いとき（ReadSlotBusyError）も Overlap なしで続ける（待たない）
            log.warning("overlap skipped: previous chunk %s unreadable: %s", prev.id, e)

    th = ctx.settings.thresholds
    stt_input, prefix_ms = build_input(prev_pcm, pcm, th.overlap_ms)

    # 言語（§2.3）：auto なら Chunk ごとに判定
    guess: LanguageGuess | None = None
    if ctx.settings.language == "auto" and ctx.language is not None:
        guess = await asyncio.to_thread(ctx.language.detect, pcm)
    # 確信度の低いときのフォールバック先（主言語）は、待った後（音声の読み取り・判定）に比率を読み直して決める。最初に読んだ meeting は、
    # 読み取りの打ち切り（CHUNK_READ_TIMEOUT_S）と確かめ直しの分まで古くなりうり、その間に完了した別の Chunk が保存した比率
    # （再実行の最初の結果を含む）を見ない。空（まだ結果が無い・再実行が戻した NULL）なら主言語なしで ja にする
    with ctx.db.read() as conn:
        fresh = repo.get_meeting(conn, job.meeting_id)
    ratio_json = fresh.language_ratio_json if fresh is not None else None
    primary, _ = repo_phase3.primary_language(json.loads(ratio_json) if ratio_json else {})
    language, _reason = resolve_chunk_language(ctx.settings.language, guess, primary, th.language_min_prob)

    # 係数は実行デバイス（STTRequest.device）で選ぶ。区分で選ぶと、gpu_* でも CPU で走る Apple Silicon を GPU の上限で切る
    factor = th.stt_timeout_factor_cpu if device == "cpu" else th.stt_timeout_factor_gpu
    timeout_s = max(30.0, chunk.duration_ms / 1000 * factor)
    req = STTRequest(pcm=stt_input, model_name=model_name, compute_type=compute, device=device, models_dir=str(ctx.settings.models_dir),
                     language=language, beam_size=1 if ctx.models.tier == "cpu_only" else 5)
    # 推論は別のタスクで待ち、shield で包む。このハンドラがキャンセルされても（サーバーの終了など）推論のワーカーは止まらない
    # （ProcessPool の実行中のタスクも asyncio.to_thread のスレッドも cancel できない）。_run_handler の数（ctx.stt_in_flight）は
    # ハンドラが抜けた時点で減るので、キャンセルで抜けるときは、推論が終わるかプールの作り直しでワーカーが止まって
    # タスクが終わるまで、ここで 1 つ数えておく（_hold_stt_until_done。数えないと、その推論と並んで分離を lease する）
    work = asyncio.ensure_future(ctx.stt.transcribe(req, timeout_s))
    try:
        result = await asyncio.shield(work)
    except asyncio.TimeoutError as e:
        timed_out = JobTimeoutError(f"stt timeout after {timeout_s:.0f}s")
        timed_out.stt_model = model_name       # 回数切れなら、Runner がこれより小さいモデルで続けられるかを決める（下と同じく、行からは読めない）
        raise timed_out from e
    except asyncio.CancelledError:
        if not work.done():
            _hold_stt_until_done(ctx, work)
        raise
    except Exception as exc:
        # 推論に使ったモデルを失敗に付けて投げる（手動 STT のジョブは model_name が無い。Runner の _downgrade_stt。Phase 2 §20 と同じ）
        err = normalize_exception(exc)
        err.stt_model = model_name
        if err is exc:
            raise
        raise err from exc
    return result, prefix_ms, model_name, language, guess


def _hold_stt_until_done(ctx: AppContext, work: asyncio.Future[STTResult]) -> None:
    """キャンセルで抜けたハンドラの推論を、終わるまで ctx.stt_in_flight に数える（allowed_types が分離を lease しない）。

    _run_handler の finally が減らすより前に増やすので、数は 0 に落ちない。プールの作り直し（タイムアウト・異常終了・サーバーの終了）で
    ワーカーが止まると、推論のタスクは BrokenProcessPool などで終わり、そこで返す（handle_diarize の _release_when_done と同じ）
    """
    ctx.stt_in_flight += 1

    def done(task: asyncio.Future[STTResult]) -> None:
        if not task.cancelled() and task.exception() is not None:
            log.warning("stt finished after its handler was cancelled: %s", task.exception())
        ctx.stt_in_flight -= 1
    work.add_done_callback(done)


def _segments_from(result: STTResult, chunk: AudioChunk, prefix_ms: int, language: str) -> list[Segment]:
    t = now_ms()
    absolute = to_absolute(result.segments, chunk.start_offset_ms, prefix_ms)
    return [
        Segment(id=repo.new_id(), meeting_id=chunk.meeting_id, chunk_id=chunk.id, source=chunk.source, segment_index=i,
                start_ms=a.start_ms, end_ms=a.end_ms, text=a.text, normalized_text=normalize(a.text),
                language=result.language or language, confidence=confidence(a.avg_logprob, a.no_speech_prob),
                no_speech_prob=a.no_speech_prob, created_at=t)
        for i, a in enumerate(absolute)
    ]


async def handle_transcribe(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
        existing = repo_phase3.segments_of_chunk(conn, chunk.id)
    # 再利用するのは Live の結果だけ。Chunk が既に completed なら、既存の segments は前の attempt の確定結果
    # なので、Phase 2 と同じく撮り直して置き換える（Phase 2 詳細設計 §14）。
    # merge を通った行（merge_reason が付く）は、STT の再実行（request_rerun_stt）が残した前の結果で、Live の結果ではない。
    # 再利用するとやり直しにならないので、撮り直して置き換える。merge 前の再実行では、まだ merge を通っていない Live の行を
    # request_rerun_stt が捨てる（§8）ので、ここで再利用しない（選んだモデルで撮り直す）
    if existing and chunk.stt_status != "completed" and all(s.merge_reason is None for s in existing):
        # Live STT の結果を再利用（§2.1）。完了にするのは lease の現行の所有者だけ（Phase 2 基本設計 §9.3）
        async with ctx.db.write() as conn:
            if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
                return None
            created = pipeline.on_transcribe_completed(conn, chunk, ctx.diarization_active)
            repo.record_metric(conn, "stt_reused_live", 1, meeting_id=chunk.meeting_id)
            if not chunk.has_voice:
                repo.record_metric(conn, "vad_false_negative", 1, meeting_id=chunk.meeting_id)     # 下の撮り直しの経路と同じ
            repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)    # 下の撮り直しの経路と同じ
            events = _created_job_events(conn, created)
        _publish_committed(ctx, events)
        return None
    done = await _run_stt(ctx, job, chunk, with_overlap=True)
    if done is None:
        return None
    result, prefix_ms, model_name, language, guess = done
    segments = _segments_from(result, chunk, prefix_ms, language)
    async with ctx.db.write() as conn:
        # lease が失効していれば書かず、以降の集計と完了処理も行わない（Phase 2 基本設計 §9.3）。
        # 書いた件数では判定しない。無音で segments が空だと失効していても 0 件になり、旧ワーカーが Chunk を完了にしてしまう
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return model_name
        # この Chunk の結果を置き換える。前の結果で merge が終わっていれば作り直して版を上げる（Phase 2 詳細設計 §14・手動 STT と同じ）
        current = repo.get_chunk(conn, chunk.id)
        # STT の再実行は Chunk を pending に戻すが前の行を残す。merge を通った行があれば撮り直しと同じ扱い（Phase 2 §12 handle_transcribe）
        replaced = current is not None and (current.stt_status == "completed" or repo.has_merged_segments(conn, chunk.id))
        # 話者分離が終わっていると、ensure_merge_job は diarize_meeting を作り直さず merge へ進む。
        # 置き換える前の segments の話者を、同じ source で時間の重なりが最大のものから新しい segments へ移す（§21 の割当と同じ規則）。
        # 分離を再実行しないのは、ラベル（S1, S2…）が振り直されて利用者が付けた名前と食い違うため。話者の無い segments は移さない
        # 既知の制限：分離の区間（turns）は保存していないので、引き継げるのは前の話者付き segments の時間範囲だけ。それと時間が
        # 重ならない新しい segments（前の試行が拾わなかった発話）は話者なしで残る。ここに来るのは、完了済みの Chunk の再試行（結果と同じ
        # トランザクションでジョブも完了にするので、今は起きない）と、STT の再実行（request_rerun_stt。前の行を残して pending に戻す）。再実行では、分離が有効なら
        # その後の分離が話者の無い segments に前のラベルへ合わせて付ける（handle_diarize の作り直しの経路）
        previous = repo_phase3.segments_of_chunk(conn, chunk.id) if replaced else []
        # まだ書き込んでいない実行中の merge があれば、初めての完了（手動 STT）でも staged に置く。書き込みをコミットした merge は completed なので
        # 数えず、下の delete_finished_job で消して作り直す（Phase 2 §12 handle_transcribe）。
        # 話者分離を作り直すとき（初めての完了）は、on_transcribe_completed が実行中の merge の行を消す（書く前なら書かせない）。
        # 分離は staged 行にも話者を付け、その完了後の merge が入れ替える
        merge_running = repo.count_jobs(conn, chunk.meeting_id, "merge_transcript", ["leased", "processing"]) > 0
        if replaced or merge_running:
            # 前の結果は公開中の版に載っていることがあるので消さず、次の merge が版を上げるのと同じトランザクションで入れ替える
            # （Phase 2 §12 handle_transcribe・repo.promote_replacements）。下の話者の付け直しは staged_segments にも届く
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts, staged=True)
        else:
            repo.delete_segments_of_chunk(conn, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts)
        carried = tuple(SpeakerTurn(p.source, p.start_ms, p.end_ms, p.speaker_id,
                                    p.speaker_confidence if p.speaker_confidence is not None else 0.0)
                        for p in previous if p.speaker_id is not None)
        if carried:
            for sid, label, conf in _assign_speakers(segments, carried):
                repo_phase3.set_segment_speaker(conn, sid, label, conf)
        # 初めての完了でも完了済みの merge を消す。手動 STT を受け付けた時点で実行中だった merge が先に終わっていると、
        # 残した行が一意制約で作り直しを止める（Phase 2 §12 handle_transcribe）
        merge_removed = repo.delete_finished_job(conn, chunk.meeting_id, "merge_transcript")
        # 会議のモデルが未記録のときだけ記録する。STT の前に読んだ meeting では決めない（その間に別のジョブの OOM で落としたモデルを
        # 元に戻し、残りの Chunk がまた OOM になる。Runner の _downgrade_stt。Phase 2 §20 と同じ）
        latest = repo.get_meeting(conn, chunk.meeting_id)
        if latest is not None and latest.stt_model_used is None:
            repo.update_meeting(conn, chunk.meeting_id, stt_model_used=model_name)
        repo.record_metric(conn, "stt_seconds", chunk.duration_ms / 1000, model_name=model_name, meeting_id=chunk.meeting_id)
        if result.model_load_ms:
            repo.record_metric(conn, "stt_model_load_ms", result.model_load_ms, model_name=model_name)
        if segments and not chunk.has_voice:
            # 無音と判定した Chunk（サンプリングで STT に回したもの）に発話があった（Phase 2 基本設計 §13.2）
            repo.record_metric(conn, "vad_false_negative", 1, meeting_id=chunk.meeting_id)
        if guess is not None:
            repo.record_metric(conn, "language_prob", guess.probability, meeting_id=chunk.meeting_id)
        repo_phase3.save_language_ratio(conn, chunk.meeting_id, repo_phase3.language_ratio(conn, chunk.meeting_id))
        created = pipeline.on_transcribe_completed(conn, chunk, ctx.diarization_active)
        # ジョブも同じトランザクションで completed にする（Phase 2 §12 handle_transcribe）。コミット後に最後の試行の lease が切れても、
        # Sweeper がコミット済みのジョブを failed にして merge を止めない
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events = _created_job_events(conn, created)
        if merge_removed and repo.count_jobs(conn, chunk.meeting_id, "merge_transcript", ["pending"]) == 0:
            # ほかの Chunk か話者分離を待つので、merge を作り直していない。今の全件を流し、消した merge を画面からも消す（Phase 2 §20 handle_transcribe）
            events.append((chunk.meeting_id, jobs_event(conn, chunk.meeting_id)))
    # 作ったジョブはコミットの後に流す（Runner の完了処理の ensure_merge_job は既存で None を返す）
    _publish_committed(ctx, events)
    return model_name


async def handle_live_transcribe(ctx: AppContext, job: Job) -> str | None:
    """Overlap なし・確定パイプラインに影響しない（chunk.stt_status は触らない）。"""
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
        if repo_phase3.segments_of_chunk(conn, chunk.id):
            return None
    done = await _run_stt(ctx, job, chunk, with_overlap=False)
    if done is None:
        return None
    result, prefix_ms, model_name, language, _ = done
    segments = _segments_from(result, chunk, prefix_ms, language)
    async with ctx.db.write() as conn:
        # 確定 STT と同じ fencing（Phase 2 基本設計 §9.3）。失効したワーカーの結果は書かず、SSE にも流さない。
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return model_name
        repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts)
        repo.record_metric(conn, "live_lag_ms", now_ms() - chunk.created_at, meeting_id=chunk.meeting_id)
    _publish_committed(ctx, [(chunk.meeting_id, {"type": "live_segment", "segment": {
        "id": s.id, "source": s.source, "startMs": s.start_ms, "endMs": s.end_ms, "text": s.text,
        "language": s.language, "confidence": s.confidence, "createdAt": s.created_at}}) for s in segments])
    return model_name


# ---- 話者分離 ----

def _assign_speakers(segments: list[Segment], turns: tuple[SpeakerTurn, ...]) -> list[tuple[str, str | None, float | None]]:
    out: list[tuple[str, str | None, float | None]] = []
    by_source: dict[str, list[SpeakerTurn]] = {}
    for t in turns:
        by_source.setdefault(t.source, []).append(t)
    for s in segments:
        best: SpeakerTurn | None = None
        best_overlap = 0
        for t in by_source.get(s.source, []):
            ov = min(s.end_ms, t.end_ms) - max(s.start_ms, t.start_ms)
            if ov > best_overlap:
                best, best_overlap = t, ov
        out.append((s.id, best.label if best else None, best.confidence if best else None))
    return out


def _max_weight_matching(weight: list[list[int]]) -> list[int]:
    """重みの合計が最大になる 1 対 1 の対応（ハンガリアン法、O(n^3)）。weight は n×n で、行 i に対応する列を返す。

    同じ入力には同じ対応を返す（決定的）。合計が最大の対応が複数あるときにどれを返すかは、この手順の進め方で決まる
    """
    n = len(weight)
    inf = float("inf")
    u: list[float] = [0.0] * (n + 1)
    v: list[float] = [0.0] * (n + 1)
    p = [0] * (n + 1)      # p[j]: 列 j に対応する行（1 始まり。0 は未対応）
    way = [0] * (n + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv: list[float] = [inf] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, n + 1):
                if used[j]:
                    continue
                cur = -weight[i0 - 1][j - 1] - u[i0] - v[j]   # 重みの最大化を費用の最小化として解く
                if cur < minv[j]:
                    minv[j], way[j] = cur, j0
                if minv[j] < delta:
                    delta, j1 = minv[j], j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0 != 0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    row_to_col = [0] * n
    for j in range(1, n + 1):
        if p[j] != 0:
            row_to_col[p[j] - 1] = j - 1
    return row_to_col


def _align_labels(segments: list[Segment], turns: tuple[SpeakerTurn, ...], taken: set[str]) -> tuple[SpeakerTurn, ...]:
    """作り直した分離のラベルを、前の分離で segments に付いたラベルへ付け替える（利用者が付けた名前と食い違わせない）。

    分離をやり直すとラベル（S1, S2…）は振り直される。新しいラベルと前のラベルを 1 対 1 で対応付け、対応した組の
    時間が重なる長さ（同じ source の区間どうしだけを数える）の合計が最大になる対応を選ぶ。重なりの大きい組から順に取る
    貪欲法は使わない（1 組目が両方の相手を取り、合計が小さくなることがある）。ラベルは source ごとに振るので
    （§2.2）、組は同じ source の中だけにでき、全体の最大は source ごとの最大と同じになる。
    - 1 人が 2 つの新しいラベルに分かれた：重なりの合計が最大になる方だけが前のラベルを継ぎ、もう一方は新しいラベルになる
    - 2 人が 1 つの新しいラベルにまとまった：そのラベルは合計が最大になる方の前のラベルを継ぐ。もう一方の前のラベルは、
      新しい区間に使われないだけで、付いている segments と名前は変えない
    - 前のラベルと重ならない新しいラベル、最大の対応で相手が残らなかった新しいラベルは、taken（segments と meeting_speakers の
      ラベル）と前のラベルのどれとも重ならない新しいラベルにする。重なりが 0 の組は対応とみなさない
    """
    overlap: dict[tuple[str, str], int] = {}
    for s in segments:
        if s.speaker_id is None:
            continue
        for t in turns:
            ov = min(s.end_ms, t.end_ms) - max(s.start_ms, t.start_ms)
            if t.source == s.source and ov > 0:
                overlap[(t.label, s.speaker_id)] = overlap.get((t.label, s.speaker_id), 0) + ov
    # 行と列を名前順に並べ、足りない側を重み 0 で埋めて正方にする（同じ入力に同じ対応を返す）
    news = sorted({t.label for t in turns})
    olds = sorted({old for _, old in overlap})
    size = max(len(news), len(olds))
    weight = [[overlap.get((news[i], olds[j]), 0) if i < len(news) and j < len(olds) else 0 for j in range(size)]
              for i in range(size)]
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for i, j in enumerate(_max_weight_matching(weight)):
        if i < len(news) and j < len(olds) and weight[i][j] > 0:
            mapping[news[i]] = olds[j]
            used.add(olds[j])
    reserved = set(taken) | set(olds)
    n = 1
    for new in sorted({t.label for t in turns} - set(mapping)):
        while f"S{n}" in reserved:
            n += 1
        mapping[new] = f"S{n}"
        reserved.add(mapping[new])
    return tuple(SpeakerTurn(t.source, t.start_ms, t.end_ms, mapping[t.label], t.confidence) for t in turns)


DIARIZE_SLOT_POLL_S = 1.0


async def _acquire_diarize_slot(ctx: AppContext) -> None:
    """分離の実行枠を取る。見放したスレッドが枠を埋めていれば、待たずに JobTimeoutError（話者分離なしで merge へ進む）。

    スレッドは止められず、いつ枠が空くか分からない。待つ間は行が processing のままで STT も止める。待っている間に見放されたときも
    諦める。acquire をタイムアウトで打ち切ると、取れた枠を漏らしうるので、空くのを見てから取る（空いていれば acquire は待たない）
    """
    while ctx.diarize_slots.locked():
        if ctx.diarize_abandoned >= MAX_CONCURRENT_DIARIZE:
            raise JobTimeoutError("diarization slot is held by an abandoned thread; restart the server to free it")
        await asyncio.sleep(DIARIZE_SLOT_POLL_S)
    await ctx.diarize_slots.acquire()


def _release_when_done(slots: asyncio.Semaphore, worker: asyncio.Future[DiarizationResult]) -> None:
    """分離のスレッドが抜けたら実行枠を返す（handle_diarize がキャンセル・時間切れで先に抜けたとき）。

    返すのは Future の完了の通知（イベントループの上で呼ばれる）。スレッドの関数の finally で返すと、ループの外から Semaphore に
    触ることになる。結果は捨てる（呼び出し元は抜けている）。例外は取り出して、未取得の警告を出さない
    """
    def done(task: asyncio.Future[DiarizationResult]) -> None:
        if not task.cancelled() and task.exception() is not None:
            log.warning("diarization finished after its handler left: %s", task.exception())
        slots.release()
    worker.add_done_callback(done)


def _abandon_until_done(ctx: AppContext, worker: asyncio.Future[DiarizationResult]) -> None:
    """時間切れで見放したスレッドを、抜けるまで ctx.diarize_abandoned に数える（JobRunner.allowed_types が STT と要約の排他で除く）。"""
    ctx.diarize_abandoned += 1

    def done(_: asyncio.Future[DiarizationResult]) -> None:
        ctx.diarize_abandoned -= 1
        log.warning("abandoned diarization thread exited; the diarization slot is free again")
    worker.add_done_callback(done)


def _start_diarize_thread(fn: Callable[[], DiarizationResult]) -> asyncio.Future[DiarizationResult]:
    """fn をデーモンスレッドで走らせ、結果をイベントループの Future で返す。

    asyncio.to_thread（既定の executor）は使わない。既定の executor のスレッドはインタープリタの終了時に join されるので、
    固まった分離が残っていると、サーバーを止めてもプロセスが抜けず、再起動で回復できない。デーモンスレッドはプロセスの終了で止まる。
    結果はループのスレッドで Future に渡す（call_soon_threadsafe）。ループが閉じた後（サーバーの終了）に届いた結果は捨てる
    """
    loop = asyncio.get_running_loop()
    future: asyncio.Future[DiarizationResult] = loop.create_future()

    def deliver(outcome: Callable[[], None]) -> None:
        try:
            loop.call_soon_threadsafe(lambda: None if future.done() else outcome())
        except RuntimeError:
            log.info("diarization finished after the event loop closed; the result is discarded")

    def run() -> None:
        try:
            result = fn()
        except Exception as e:  # noqa: BLE001  ハンドラ側（normalize_exception）で分類する
            error = e   # except を抜けると e は消える。後でループのスレッドが呼ぶ lambda には別の名前で渡す
            deliver(lambda: future.set_exception(error))
            return
        deliver(lambda: future.set_result(result))

    threading.Thread(target=run, name="diarize", daemon=True).start()
    return future


def _diarize_timeout_s(ctx: AppContext, targets: list[AudioChunk]) -> float:
    """分離を待つ時間の上限（秒）。source ごとのタイムラインの長さ（間の無音を含む）の合計 × 分離の実行デバイス（Provider の device）の係数、下限 diarize_timeout_min_s。

    分離を待つ間も Runner の heartbeat が lease を延ばすので、生きたまま固まった分離（返らない provider.diarize）は lease 切れでは
    見つからない。この上限で見つける（STT の stt_timeout_factor と同じ考え方）
    """
    th = ctx.settings.thresholds
    # 区分（ctx.models.tier）では選ばない。Apple Silicon は区分が gpu_* でも分離は CPU で走る（§22 build_context）
    on_cpu = ctx.diarization is None or ctx.diarization.device == "cpu"
    factor = th.diarize_timeout_factor_cpu if on_cpu else th.diarize_timeout_factor_gpu
    # 分離に渡すのは Chunk の間を無音で埋めた音声（assemble_timeline）。Chunk の長さの合計では、無音で STT を省いた分だけ短く見積もる
    bounds = timeline_bounds([(c.source, c.start_offset_ms, c.end_offset_ms) for c in targets])
    audio_s = sum(hi - lo for lo, hi in bounds.values()) / 1000
    return max(th.diarize_timeout_min_s, audio_s * factor)


def _load_and_diarize(ctx: AppContext, provider: DiarizationProvider, meeting_id: str, targets: list[AudioChunk]) -> DiarizationResult:
    """分離のスレッドの本体。Chunk の PCM を読んで復号し（FLAC を含む）、分離する。

    読み込みと復号もスレッドで行う。イベントループで行うと、1 source あたり最大約 461 MB の読み込みと復号の間、API・SSE・
    heartbeat が止まる。分離と同じスレッドにまとめるのは、実行枠（diarize_slots）の返却をスレッドの終わりに一本化するため
    （読み込みだけを別のスレッドにすると、その間にハンドラがキャンセルされたとき、読み込みが続いたまま枠が返る）
    """
    pcm_by_source: dict[str, list[tuple[int, bytes]]] = {}
    loaded: dict[str, int] = {}
    limit = MAX_TIMELINE_MS * 32   # 1 source あたりの上限（16 kHz・PCM16 で 1 ms = 32 バイト）
    for c in targets:
        # 読む前に、この source の残りの量（サンプル数）を上限として渡す。壊れた・差し替えられた圧縮ファイルが行の時刻よりはるかに
        # 長く復号されても、全量を PCM にする前に断る（Chunk ごとに上限全体を渡すと、1 つで約 461 MB を確保しうる）。
        # 長さの検査は sha256 の照合より前なので、壊れていて上限も超えるファイルは、飛ばす（InvalidWavError）のではなく分離ごと断る
        try:
            pcm = read_chunk_pcm(ctx, c, max_samples=(limit - loaded.get(c.source, 0)) // 2)
        except PcmTooLongError as e:
            raise InvalidAudioError(f"diarization input too large: {c.source}") from e
        except (InvalidWavError, OSError):
            # 壊れた Chunk も、読めない Chunk（権限・I/O エラー。read_chunk_pcm は読み直しても変わらなければ元の OSError を返す）も飛ばし、
            # 読める Chunk で分離を続ける。OSError を通すと、1 つの Chunk で会議全体の話者分離が失敗する
            continue
        # 読んだ後にも確かめる（二重の守り。読む前の上限と同じ値）
        loaded[c.source] = loaded.get(c.source, 0) + len(pcm)
        if loaded[c.source] > limit:
            raise InvalidAudioError(f"diarization input too large: {c.source} {loaded[c.source]} bytes")
        pcm_by_source.setdefault(c.source, []).append((c.start_offset_ms, pcm))
    req = DiarizationRequest(meeting_id=meeting_id, pcm_by_source=pcm_by_source, models_dir=str(ctx.settings.models_dir),
                             work_dir=str(ctx.settings.tmp_dir))
    return provider.diarize(req)


async def handle_diarize(ctx: AppContext, job: Job) -> str | None:
    if ctx.diarization is None:
        raise ModelMissingError("diarization provider not available")
    # 実行枠（ctx.diarize_slots。上限は MAX_CONCURRENT_DIARIZE）を取ってから Chunk を読む。PCM を読んだ後に待つと、待つ間も
    # 読んだ分（1 source あたり最大約 461 MB）を抱える。pending に戻された旧い試行（requeue_running_job）は、lease を失っても
    # asyncio.to_thread のスレッドを止められないので、スレッドが抜けて枠を返すまで次の試行は分離を始めない。
    # 待つ間も Runner の heartbeat が lease を延ばす（待っている試行は Runner の 1 枠を占める）
    # 枠は async with で持たない。分離を待つハンドラがキャンセルされる（サーバーの終了など）と、async with はスレッドが走ったまま
    # 枠を返し、次の試行が並んで分離を始める。スレッドを待つ間に抜けたときは、スレッドが抜けた時点で枠を返す（_release_when_done）
    provider = ctx.diarization
    await _acquire_diarize_slot(ctx)
    worker: asyncio.Future[DiarizationResult] | None = None
    try:
        with ctx.db.read() as conn:
            stt_running = count_running_stt(conn, ctx)
            chunks = repo.list_chunks(conn, job.meeting_id)
        if stt_running > 0:
            # 見放したスレッドを見て STT の実行中に lease し（JobRunner.allowed_types）、ここまでの間に枠が空いた。GPU で STT と
            # 重ねないよう pending に戻す（試行回数も戻す）。通常の lease は STT が無いときだけで、この行がある間は STT も lease されない
            async with ctx.db.write() as conn:
                repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        targets = [c for c in chunks if c.stt_status == "completed"]
        # PCM を読む前に、行の時刻で 1 source のタイムラインの長さを確かめる（assemble_timeline と同じ上限。§9 の表）。
        # 超えれば InvalidAudioError（再試行しない）で、話者分離なしで merge へ進む（§2.2）
        check_timeline_span([(c.source, c.start_offset_ms, c.end_offset_ms) for c in targets])
        # PCM の読み込み・復号（読んだ量の上限の確認を含む）と分離を 1 つのデーモンスレッドで行う（_load_and_diarize）。
        # スレッドの終わりは Future で受け、shield で包んで待つ。このハンドラがキャンセル・時間切れで抜けても Future は残り、
        # スレッドの終わりを知らせる（枠はそこで返す。下の finally）
        worker = _start_diarize_thread(functools.partial(_load_and_diarize, ctx, provider, job.meeting_id, targets))
        timeout_s = _diarize_timeout_s(ctx, targets)
        try:
            result = await asyncio.wait_for(asyncio.shield(worker), timeout_s)
        except asyncio.TimeoutError as e:
            # 生きたまま固まった分離。スレッドは止められないので見放す：枠は抜けるまで持ち（finally の _release_when_done。次の分離は
            # 始めない）、STT と要約の排他では数えない（_abandon_until_done）。ジョブは再試行せず failed にし、話者分離なしで
            # merge へ進む（Runner._on_failure）。スレッドが後で抜ければ結果は捨て（ハンドラは抜けている）、枠を返す。
            # 抜けなければ、プロセスの終了（サーバーの再起動）で止まる（デーモンスレッド。_start_diarize_thread）
            _abandon_until_done(ctx, worker)
            log.error("diarization of meeting %s did not finish in %.0fs; abandoning its thread (restart the server to free the slot "
                      "if it never exits)", job.meeting_id, timeout_s)
            raise JobTimeoutError(f"diarization timeout after {timeout_s:.0f}s") from e
        async with ctx.db.write() as conn:
            # lease が失効していれば何も書かない（Phase 2 基本設計 §9.3）。分離は長く走るので、失効した旧ワーカーが
            # merge の後でラベルを上書きしたり、新しい attempt の結果を古い結果で置き換えたりする
            if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
                return None
            # 割り当てる segments は書き込みトランザクションの中で読み直す。分離の実行中に completed の Chunk を撮り直すと
            # （handle_transcribe）、前の segments にまだ話者が無いので引き継ぎ（carried）は空のまま新しい staged 行が入り、
            # 開始時に読んだ ID だけに書くと、その行は話者の無いまま次の merge で昇格する。読み直せば staged 行にも付く。
            # 撮り直して入れ替え待ちの segments にも付ける（失敗した分離の再試行は merge の後に走りうる。入れ替えで話者を失わない）
            segments = repo.list_segments(conn, job.meeting_id) + repo_phase3.staged_segments_of_meeting(conn, job.meeting_id)
            turns = result.turns
            saved = {sp.label for sp in repo_phase3.list_speakers(conn, job.meeting_id)}
            if saved or any(s.speaker_id is not None for s in segments):
                # 作り直した分離（無音と判定した Chunk を手動 STT した後。transcribe_silent_chunk）。話者の付いた segments は変えず、
                # 話者の無い segments（拾い直した音声）だけに、前のラベルへ付け替えた区間で付ける。失敗すれば何も変えずに merge へ進む。
                # 話者の付いた segments が無くても、meeting_speakers にラベルがあれば（名前は任意のラベルに保存できる。PUT /speakers）
                # 同じく通す。対応付ける前のラベルが無いので、新しいラベルはすべて保存済みのラベルを避けて振り直す（_align_labels）。
                # 振り直さないと、分離のラベルが保存済みのラベルと重なったとき、その名前が別の話者に付く
                taken = {s.speaker_id for s in segments if s.speaker_id is not None} | saved
                turns = _align_labels(segments, turns, taken)
                segments = [s for s in segments if s.speaker_id is None]
            assignments = _assign_speakers(segments, turns)
            for sid, label, conf in assignments:
                repo_phase3.set_segment_speaker(conn, sid, label, conf)
            for label in sorted({lb for _, lb, _ in assignments if lb}):
                conn.execute("INSERT OR IGNORE INTO meeting_speakers (meeting_id, label, name, updated_at) VALUES (?,?,NULL,?)",
                             (job.meeting_id, label, now_ms()))
            repo.record_metric(conn, "diarize_duration_ms", result.duration_ms, meeting_id=job.meeting_id)
            repo.record_metric(conn, "diarize_speakers", result.speaker_count, meeting_id=job.meeting_id)
        return None
    finally:
        if worker is None or worker.done():
            ctx.diarize_slots.release()   # スレッドを始める前に抜けた（タイムラインの上限など）か、スレッドが抜けている
        else:
            # スレッドがまだ走っている（キャンセル・時間切れで抜けた）。枠はスレッドが抜けるまで持つ。
            # キャンセルで抜けたときは、時間切れの上限はもう掛からず（wait_for ごとキャンセルされる）、見放しにも数えない
            # （_abandon_until_done は時間切れのときだけ。走っているだけのスレッドを STT と要約の排他から外さない）。
            # キャンセルの元はサーバーの終了（main の finally のタスクのキャンセル）だけで、その後 asyncio.run が抜けてプロセスが終わり、
            # デーモンスレッドも止まる。枠を持ったまま次の分離を待たせ続けることはない
            _release_when_done(ctx.diarize_slots, worker)


# ---- merge / summary ----

async def handle_merge(ctx: AppContext, job: Job) -> str | None:
    async with ctx.db.write() as conn:
        # lease が失効していれば何も書かない（Phase 2 §12 handle_merge）
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if repo.merge_is_blocked(conn, job.id):
            # lease の後に手動 STT を受け付けた。その Chunk を欠いた版を書かず、待機へ戻す（試行回数も戻す）。Chunk が終わるまで lease されない（repo.lease_job）
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        report = run_merge(conn, job.meeting_id, ctx.settings.thresholds)
        # handle_transcribe の時点の比率は、入れ替え待ちを staged の行で数えている（repo_phase3.language_ratio）。
        # 入れ替えた後の segments（公開中の行）で取り直す
        repo_phase3.save_language_ratio(conn, job.meeting_id, repo_phase3.language_ratio(conn, job.meeting_id))
        created = pipeline.on_merge_completed(conn, job.meeting_id)
        repo.record_metric(conn, "merge_echo", report.echo, meeting_id=job.meeting_id)
        # ジョブも同じトランザクションで completed にする（STT・要約と同じ。Phase 2 §20 handle_merge）
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events: list[JobEvent] = [(job.meeting_id, {"type": "transcript_version", "transcriptVersion": report.transcript_version})]
        # この後・Runner の完了の記録の前に終わった撮り直し・手動 STT は、completed のこの行を消して merge を作り直すので、ここで流す（Phase 2 §20）
        committed = repo.get_job(conn, job.id)
        if committed is not None:
            events.append((job.meeting_id, {"type": "job", "job": committed.model_dump()}))
        # 作った要約も流す（handle_transcribe の merge と同じ。流さないと lease されるまでイベントに出ない）
        events += _created_job_events(conn, created)
    _publish_committed(ctx, events)
    return None


def _summary_language(ctx: AppContext, ratio: dict[str, float]) -> tuple[str, bool]:
    """(要約言語, 混在フラグ)。§2.3。"""
    primary, share = repo_phase3.primary_language(ratio)
    th = ctx.settings.thresholds
    if primary in ("ja", "en") and share >= th.language_dominant_ratio:
        return primary, False
    if not ratio:
        return ("en" if ctx.settings.language == "en" else "ja"), False
    lang = ctx.settings.summary_language if ctx.settings.summary_language in ("ja", "en") else "ja"
    return lang, True


def _make_room_for_summary(ctx: AppContext, conn: sqlite3.Connection) -> bool:
    """選び直した LLM（ctx.llm_in_flight）で要約を始めてよいか。実行中の STT（ライブを含む）・話者分離と一緒に載らなければ False。書き込みロックの中で呼ぶ。

    lease の判定（Runner.allowed_types）は選び直す前の LLM で行っている。載らず、STT も走っていなければ、待機中のワーカーが抱えるモデルを手放す
    （Runner._release_idle_stt_models と同じ。選び直す前の LLM なら重ねられたときは、まだ手放していない）
    """
    if may_overlap(ctx, repo.active_stt_models(conn, now_ms(), STT_TYPES)):
        return True
    if count_running_stt(conn, ctx) > 0 or is_diarizing(conn, ctx):
        return False
    ctx.stt.release_models()
    return True


async def handle_summary(ctx: AppContext, job: Job) -> str | None:
    await refresh_llm(ctx)   # サーバーより後に起動した Ollama・後から pull したモデルを拾う（/api/tags を 1 回、期限 2 秒）
    llm_model = ctx.models.llm
    if llm_model is None:
        if not ctx.models.ollama_reachable:
            raise ProviderUnreachableError("ollama not reachable")
        if ctx.models.available_llm and ctx.settings.llm_model is None:
            # モデルはあるが、どれも目安が予算を超えるので自動では選ばない（§9 select_llm）。利用者が設定で指定すれば使う
            raise ModelMissingError("no installed LLM model fits the memory budget; select one in settings to use it anyway")
        raise ModelMissingError("no LLM model available")
    ctx.llm_in_flight.append(llm_model)      # 推論の間に選定が変わっても、STT と重ねてよいかをこの LLM でも決める（may_overlap）
    try:
        return await _summarize(ctx, job, llm_model)
    finally:
        ctx.llm_in_flight.remove(llm_model)


async def _summarize(ctx: AppContext, job: Job, llm_model: str) -> str | None:
    async with ctx.db.write() as conn:
        # LLM の選び直しを待つ間に lease を失っていれば、LLM を呼ばない。会議 ID だけで読むと、会議が削除されて同じ ID で作り直されたとき、
        # 前のジョブが別の録音の transcript を送る。検査・読み取り・版の控えは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if not _make_room_for_summary(ctx, conn):
            # 実行中の STT が終わるまで待機に戻す（試行回数も戻す）。STT が走っている間は lease されないので、取り直しは繰り返さない
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            pipeline.on_summary_deferred(conn, job.meeting_id)
            return None
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None:
            raise InvalidAudioError("meeting missing")
        lines, gaps = render_lines(conn, job.meeting_id, meeting.transcript_version)
        seg_texts = {ln.segment_id: ln.text for ln in lines}
        # 合成に使う版をジョブの行へ控える。合成の途中でワーカーが落ちて lease が切れたとき、Sweeper が
        # この版と今の版を比べ、進んでいれば古い版に対する試行として回数に数えずに同じ行を戻す（§14 sweeper.sweep_once。§12.7）。
        # ハンドラの失敗は JobError.input_transcript_version で同じ比較をする（Runner._on_failure）
        repo.record_input_transcript_version(conn, job.id, job.lease_owner or "", job.attempts, meeting.transcript_version)
    ratio = json.loads(meeting.language_ratio_json) if meeting.language_ratio_json else {}
    language, mixed = _summary_language(ctx, ratio)
    text = format_for_llm(lines, gaps)
    if mixed:
        text = (MIXED_NOTE_EN if language == "en" else MIXED_NOTE_JA) + "\n" + text
    th = ctx.settings.thresholds
    try:
        synth = await synthesize(ctx.llm, llm_model, language, text, DEFAULT_LLM_CTX_TOKENS, th.llm_ctx_fill_ratio)
        index = SegmentIndex(seg_texts)
        accepted, rejected, unresolved = validate(synth.draft, index)
    except Exception as exc:
        # 合成・検証の失敗に、合成に使った transcript の版を付けて投げる。Runner の _on_failure が、失敗を記録する書き込み
        # トランザクションの中で今の版と比べ、進んでいれば failed にせず同じ行を pending に戻す（古い版に対する失敗。failed に
        # すると会議も failed になり、新しい版の要約ジョブは実行中のこの行が一意制約で先にあるので作られていない）。
        # 比較をここで別のトランザクションで行うと、比較の後・失敗の記録の前に merge が版を進めたとき failed になる。
        # CancelledError は捕まえない
        err = normalize_exception(exc)
        err.input_transcript_version = meeting.transcript_version
        if err is exc:
            raise
        raise err from exc
    total = len(synth.draft.topics) + len(synth.draft.decisions) + len(synth.draft.actionItems)
    t = now_ms()
    summary = MeetingSummary(
        **accepted.model_dump(), rejected=rejected, modelName=llm_model, promptVersion=PROMPT_VERSION,
        transcriptVersion=meeting.transcript_version, generatedAt=t,
        modelCaveats=caveats_for(meeting.stt_model_used, llm_model),
    )
    report = SummaryValidationReport(schemaValid=True, schemaRetries=synth.schema_retries, mapWindows=synth.map_windows,
                                     totalItems=total, rejectedItems=len(rejected), unresolvedSegmentIds=unresolved)
    async with ctx.db.write() as conn:
        # lease が失効していれば要約も会議の completed も書かない（基本設計 §9.3）。Sweeper が回数切れで failed にした後に
        # 書くと、failed のジョブと completed の会議が組になる。検査と書き込みは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return llm_model
        # 合成の間に merge（撮り直しの入れ替え・手動 STT の後）が transcript の版を進めていれば、古い版の要約を保存せず、
        # 会議も completed にしない（merge が transcribed にした状態のまま）。merge の on_merge_completed が作ろうとする要約ジョブは、
        # 実行中のこの行が一意制約（uq_summary_job）で先にあるので作られない。この試行を取り消して同じ行を pending に戻し、
        # 新しい版で合成し直す（まだ要約を保存していないので、§12.7 の「進んだ後の再生成」ではなく元の要求の続き）
        current = repo.get_meeting(conn, job.meeting_id)
        if current is not None and current.transcript_version != meeting.transcript_version:
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return llm_model
        version = repo.next_summary_version(conn, job.meeting_id)
        repo.insert_summary(conn, SummaryVersion(
            id=repo.new_id(), meeting_id=job.meeting_id, version=version, transcript_version=meeting.transcript_version,
            model_name=llm_model, prompt_version=PROMPT_VERSION, result_json=summary.model_dump_json(),
            raw_response_json=synth.raw, validation_json=report.model_dump_json(), generated_at=t,
        ))
        repo.update_meeting(conn, job.meeting_id, llm_model_used=llm_model, summary_language=language)
        repo.record_metric(conn, "llm_schema_fail", synth.schema_retries, model_name=llm_model, meeting_id=job.meeting_id)
        pipeline.on_summary_completed(conn, job.meeting_id)
        # ジョブも同じトランザクションで completed にする（lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちても、
        # Sweeper はコミット済みの試行を回収しない。回収すると要約を作り直し（版が進んでいれば §12.7 の自動の再生成になる）、
        # 回数切れなら failed にする
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
    _publish_committed(ctx, [(job.meeting_id, {"type": "summary_version", "version": version})])
    return llm_model


# ---- 圧縮 ----

async def handle_compress(ctx: AppContext, job: Job) -> str | None:
    """WAV → コーデック。復元して WAV sha256 が一致したときだけ WAV を消す（§2.4）。"""
    codec = ctx.codec
    if codec is None:
        raise ModelMissingError("codec not available")
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
    if chunk.codec != "wav":
        # 切り替えのコミット後・WAV の削除前に落ちた回のやり直し。残っている WAV を消す（圧縮済みが正なので、消してよい）
        await _unlink_wav_if_still_compressed(ctx, job, chunk.id, chunk.local_path)
        return codec.name
    wav_path = ctx.settings.data_dir / chunk.local_path
    if not wav_path.exists():
        raise InvalidAudioError(f"wav missing: {chunk.local_path}")
    # 大きさはエンコードの前に測る。後で測ると、その間に lease を引き継いだ試行が確定して WAV を消していると失敗し、一時ファイルが残る
    wav_size = wav_path.stat().st_size
    try:
        # VAD・STT と同じく、ループの外で読んで打ち切る（JobTimeoutError は TIMEOUT で再試行。WAV はそのまま）。
        # 枠は圧縮の枠（_compress_read_slots）。止まった圧縮の読み取りが確定のジョブの枠を埋めない
        pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256, None), chunk.id,
                                   _compress_read_slots)
    except InvalidWavError as e:
        raise InvalidAudioError(str(e)) from e          # 壊れた WAV は圧縮しない（再試行しても直らない）
    encoded = await asyncio.to_thread(codec.encode, pcm)
    restored = await asyncio.to_thread(codec.decode, encoded)
    if sha256_hex(build_wav(restored)) != chunk.sha256:
        raise InvalidAudioError("round-trip mismatch; keeping wav")
    new_rel = str(Path(chunk.local_path).with_suffix(codec.extension))
    new_path = ctx.settings.data_dir / new_rel
    # 試行ごとに別の一時ファイルへ書く（同じディレクトリなので os.replace は原子的）。最終パスへ直接書くと、lease を失った
    # 旧い試行が、確定した別の試行の圧縮ファイルを上書きしたり、後始末で消したりする。拡張子が .staging なので rebuild は拾わない
    staging = write_atomic(ctx.settings.data_dir, f"{new_rel}.{repo.new_id()}.staging", encoded)
    saved_bytes = wav_size - len(encoded)
    try:
        async with ctx.db.write() as conn:
            # 切り替えるのは lease の現行の所有者だけ（Phase 2 基本設計 §9.3）。STT の再実行はジョブを行ごと消し（§8）、
            # 再 PUT の修復は Chunk を書き戻す。どちらかが先に起きていたら WAV のまま残し、この試行の一時ファイルだけを消す（finally）
            current = repo.get_chunk(conn, chunk.id)
            if (not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts)
                    or current is None or current.local_path != chunk.local_path or current.sha256 != chunk.sha256):
                return codec.name
            # lease の確認と同じ書き込みロックの下で置き換える。確認の後に別の試行が割り込んで先に確定することはない
            os.replace(staging, new_path)
            # この後で WAV を消す。置き換えがディスクに残る前に消すと、電源断で両方を失う
            sync_directories(new_path.parent, new_path.parent)
            repo.update_chunk(conn, chunk.id, local_path=new_rel, codec=codec.name, sha256_flac=sha256_hex(encoded), size_bytes=len(encoded))
            repo.record_metric(conn, "compress_saved_bytes", saved_bytes, meeting_id=chunk.meeting_id)
    finally:
        staging.unlink(missing_ok=True)   # 置き換えた後は存在しない。消すのはこの試行の一時ファイルだけ
    # 切り替えのコミットの後に再 PUT の修復が入ると、同じパスへ WAV を書き戻す。確かめずに消すとその WAV を消す
    await _unlink_wav_if_still_compressed(ctx, job, chunk.id, new_rel)
    return codec.name


async def _unlink_wav_if_still_compressed(ctx: AppContext, job: Job, chunk_id: str, compressed_rel: str) -> None:
    """圧縮済みの Chunk の隣に残る WAV を消す（§2.4 (c)）。

    消すのは書き込みロックの下で、lease が現行で、Chunk がまだ圧縮済みのファイル（compressed_rel）を指しているときだけ。
    再 PUT の修復は書き込みロックの下で WAV に書き戻して codec を wav に戻すので、確かめた後・消すまでの間に割り込まない。
    修復が先に入っていれば、その WAV が正なので残す
    """
    async with ctx.db.write() as conn:
        current = repo.get_chunk(conn, chunk_id)
        if (repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts)
                and current is not None and current.codec != "wav" and current.local_path == compressed_rel):
            (ctx.settings.data_dir / compressed_rel).with_suffix(".wav").unlink(missing_ok=True)


HANDLERS = {
    "vad_chunk": handle_vad,
    "transcribe_chunk": handle_transcribe,
    "live_transcribe_chunk": handle_live_transcribe,
    "diarize_meeting": handle_diarize,
    "merge_transcript": handle_merge,
    "synthesize_minutes": handle_summary,
    "compress_chunk": handle_compress,
}
```

`routes_jobs.py`（§20.5。`exclude-failed` は Phase 2 のまま）は `pipeline.exclude_failed(conn, meeting_id)` を 2 引数で呼ぶ。§8 の `exclude_failed` は `diarize` を必須にしたため、互換のため既定値を持たせる。§8 のコードは次の 1 行を差し替えたものとする。

```text
def exclude_failed(conn: sqlite3.Connection, meeting_id: str, diarize: bool = False) -> tuple[list[str], str | None]:
```

`diarize=False` で呼ばれた場合、話者分離が有効でも `merge_transcript` が直接生成される（`INSERT OR IGNORE` で `diarize_meeting` は生成されない）。除外操作は利用者の明示的判断なので、この経路では話者分離を省略する挙動を仕様とする。

---

# 22. 起動処理 `bootstrap.py`（変更）と CLI `__main__.py`（変更）

Phase 2 §22 からの変更点。

| 場面 | 動作 |
| --- | --- |
| `build_context`：DB が壊れている | `open_database_with_recovery` が退避と復元を行い（§17）、マイグレーションの後で `rebuild` が録音ファイルから行を作り直す（§18）。結果は `AppContext.recovery`。正常なら `None` |
| `serve` | ロック → 一時ディレクトリ（`{dataDir}/tmp`）を空にする → 途中で落ちたモデルの取得の後始末（Phase 2 §10.2） → `build_context` → 復旧していれば警告を標準エラーに出す → 以降は Phase 2 と同じ（bind → トークン → 途中で落ちた会議の削除の後始末（Phase 2 §10.4） → sweep → `resume_finalized` → Runner・Sweeper・定期処理のループ。Sweeper には話者分離が有効かを添えた後続処理を渡す。§8）。復旧で `finalized` に戻った会議は `resume_finalized` がジョブを作る |
| `doctor`（serve が動いていない） | ロックを取り、`build_context(recover=True)`。壊れた DB はここでも復旧する |
| `doctor`（serve が動いている） | ロックが取れないので `build_context(recover=False)`。使用中の DB を退避・復元しない。DB が開けなければ「サーバーを再起動して復旧する」と出して終了コード 1 |
| `doctor --rebuild` | ロックが取れなければ何もせず終了コード 1（「サーバーを止めてから」）。取れたら `rebuild` を実行して件数を出す。行と別の世代の録音があるディレクトリがあれば、その場所と取り戻す手順を警告する（`_warn_other_recordings`。§2.4）。`users` に行の無い所有者の会議があれば、その ID と手順（置き換える前に今の DB を `-wal`・`-shm` ごと `{dataDir}` の直下で別名へ移す）を警告し、選んだバックアップの後のノートと要約は移したファイルを戻さない限り失われる。戻すときはサーバーを止め、置き換えた DB を `-wal`・`-shm` ごと別名へ移してから戻すことも示す（`_warn_unowned`。§2.5） |
| `doctor --init-tls [--host …]` | 証明書を作って終了する（DB もロックも触らない）。serve より先に実行しても、データディレクトリを作成の瞬間から 0700 にし、既にあれば締めてから作る（確認項目書 AU-02。鍵は新しいファイルに作成の時点から 0600 で書いてから置き換え（既にある鍵をその場で書き直さない。前の鍵が残るのは鍵を置き換えるより前の失敗だけで、置き換えた後に証明書の書き込みが失敗すると、新しい鍵と前の・書きかけの証明書が組にならずに残り、次に起動する `serve --tls` は読み込めない。前と同じ `--host` を付けて `doctor --init-tls` をやり直せば両方を作り直す。`--host` を省くと `127.0.0.1` だけの証明書になり、LAN の端末からは名前の不一致で検証に通らない。作り直した証明書は、serve を再起動してから各端末で受け入れ直す（下記））、Windows では締めたディレクトリの ACL を継承する。TL-03）。既存の証明書は上書きする。動いている `serve --tls` は、作り直しが成功しても失敗しても、起動時に読み込んだ前の証明書と鍵を使い続ける（uvicorn は TLS の設定を起動時にだけ作る）。作り直したら `doctor --init-tls` の成功を確かめてから serve を同じ `--bind`・`--tls` で再起動し、その後で各端末で受け入れ直す（再起動の前に受け入れても端末に見えるのは前の証明書。組にならないまま再起動すると `serve --tls` は起動しない）。単一利用者のときは再起動でトークンも作り直すので、各端末でトークンも入れ直す（Phase 1 §4.3。利用者別のトークンは変わらない） |
| `user add <name>` | DB を開く前に、データディレクトリを作成の瞬間から 0700 にし、既にあれば締める（serve より先に実行しても。確認項目書 AU-02。`user remove`・`user list` も同じ経路）。同名は終了コード 1（トレースバックにしない）。最初の 1 人のときは、再起動で複数利用者に切り替わること・`token` ファイルが使えなくなること・既存の会議が見えなくなることを表示する（§2.5） |
| `user remove <id>` | 利用者を削除する。トークンは次の要求から通らない。会議と録音は消さない。最後の 1 人のときは、再起動で単一利用者に戻ることを表示する。該当なしは終了コード 1 |

```python
# minutes_local/bootstrap.py
"""AppContext の組み立て。Phase 3 で integrity_check / Phase 3 マイグレーション / 新 Provider / 利用者モードを追加。"""
from __future__ import annotations

import csv
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path

from .auth.users import user_count
from .config import Settings
from .db import repo
from .db.connection import Database
from .db.migrate import migrate
from .db.migrations_phase3 import apply_phase3
from .diarization.provider import DiarizationProvider
from .hw import tiers
from .hw.detect import Hardware, detect
from .jobs.context import AppContext
from .jobs.selection import select_models
from .llm.provider import SummaryProvider
from .storage import backup
from .storage.codec import AudioCodec
from .storage.rebuild import rebuild
from .stt.executor import InlineExecutor, PoolExecutor, STTExecutor
from .stt.language import LanguageDetector
from .stt.provider import STTProvider
from .storage.files import sync_directories
from .storage.models_dir import silero_model_path
from .vad.provider import VADProvider


def rotate_token(path: Path) -> str:
    """32 バイトの乱数トークンを作り直して 0600 で書く。`serve` が起動のたびに呼ぶ（Phase 1 §4.3 の短命性）。

    作成時点から 0600 にする（write_text の後で chmod すると、その間だけ他者が読める）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        # 既存ファイルの権限が緩かった場合も締める。Windows の Python 3.12 以前には fchmod がないのでパスで行う
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        else:
            os.chmod(path, 0o600)
        rest = token.encode("ascii")
        while rest:      # os.write は途中までしか書かないことがある。全部書けるまで続け、失敗（ディスク満杯など）は送出する
            rest = rest[os.write(fd, rest):]
        os.fsync(fd)
    finally:
        os.close(fd)
    return token


def bind_listen_socket(host: str, port: int) -> socket.socket:
    """待ち受けポートを確保する。`serve` はこれが成功してからトークンを作り直す（Phase 2 §22 と同じ）。

    先にトークンを書くと、ポートが使用中で起動に失敗したとき、動いている既存のサーバーが受け付けるトークンと
    ファイル（`python -m minutes_local token` の表示）が食い違う。確保できなければ OSError（EADDRINUSE など）を送出する。
    """
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    return socket.create_server((host, port), family=family)


def read_token(path: Path) -> str | None:
    """現在のトークン。`token` コマンド用。サーバーを一度も起動していなければ None。"""
    if not path.is_file():
        return None
    return path.read_text(encoding="ascii").strip() or None


def open_database_with_recovery(settings: Settings) -> tuple[Database, backup.Recovery | None]:
    """integrity_check に失敗したら、壊れた DB を退避し、直近のバックアップ（なければ空の DB）で開く（§2.4）。

    壊れていなければ 2 番目は None。使えるバックアップがなくても起動は止めない。サーバーが動いていなければブラウザは
    Chunk を送れず、録音ファイルが残っていれば会議は作り直せる（Invariant 10）。作り直しは build_context が行う。

    前回の復旧が途中で止まっていれば（backup.pending_recovery）、DB が無くても初回起動とみなさない。DB が無い・壊れていれば
    復元からやり直し、復元済みなら作り直し（rebuild）だけをやり直す。控えが無ければ従来どおり（DB が無ければ初回起動）。
    """
    pending = backup.pending_recovery(settings.db_path)
    if pending is not None:
        if settings.db_path.exists() and backup.integrity_ok(settings.db_path):
            return Database(settings.db_path), pending
        restored = backup.restore_latest(settings.db_path, settings.backups_dir)
        return Database(settings.db_path), backup.Recovery(restored_from=restored)
    if backup.integrity_ok(settings.db_path):
        return Database(settings.db_path), None
    restored = backup.restore_latest(settings.db_path, settings.backups_dir)
    return Database(settings.db_path), backup.Recovery(restored_from=restored)


def _default_codec() -> AudioCodec | None:
    try:
        import soundfile  # type: ignore[import-not-found]  # noqa: F401
    except ImportError:
        return None
    from .storage.codec import FlacCodec
    return FlacCodec()


class UnsafeWindowsPythonError(RuntimeError):
    """Windows で mkdir(mode=0o700) が新しいディレクトリの ACL を締めない Python の版で起動しようとした（require_windows_mkdir_acl）。"""


def require_windows_mkdir_acl(platform: str | None = None, version: tuple[int, int, int, str, int] | None = None) -> None:
    """Windows では、mkdir(mode=0o700) が新しいディレクトリを作成の瞬間から現在のユーザーと管理者（SYSTEM・Administrators）だけに開く
    ACL にする Python（3.11 は 3.11.10 の正式版から、3.12 は 3.12.4 の正式版から、3.13 は先行版の 3.13.0b1 から。CVE-2024-4030）でなければ
    UnsafeWindowsPythonError を投げる。

    それより前の版は Windows で mode を無視し、データディレクトリは restrict_to_current_user で締めるまで親の ACL を継承して、
    他の利用者から開ける（確認項目書 AU-02）。CLI（__main__.main）がデータディレクトリに触れる前に呼ぶ。
    Windows 以外は mode が効くので確かめない。pyproject.toml の requires-python で版を上げないのは、修正を版を変えずに
    取り込むディストリビューションの Python（Debian 12 の 3.11.2・Ubuntu 24.04 の 3.12.3 など）まで締め出すため。
    version は sys.version_info と同じ (major, minor, micro, releaselevel, serial)。先行版は版の番号が正式版と同じ（3.11.10rc1 は
    (3, 11, 10, "candidate", 1)、3.13.0a1〜a6 は (3, 13, 0, "alpha", …)）なので、リリースレベルまで比べないと通してしまう。境目も
    (3, 11, 10, "final", 0) のように 5 つ組で書く。3 つ組の (3, 11, 10) と比べると、前が同じで短いタプルが小さいとみなされ、
    3.11.10rc1・3.12.4rc1 が境目以上になって通る。releaselevel は文字列の順（"alpha" < "beta" < "candidate"
    < "final"）がそのまま版の順になる。引数を省くと実行中の sys.platform・sys.version_info を使う（テストは明示して渡す）
    """
    platform = sys.platform if platform is None else platform
    if version is None:
        info = sys.version_info
        version = (info.major, info.minor, info.micro, info.releaselevel, info.serial)
    if not platform.startswith("win"):
        return
    if (version < (3, 11, 10, "final", 0) or (3, 12, 0, "alpha", 0) <= version < (3, 12, 4, "final", 0)
            or (3, 13, 0, "alpha", 0) <= version < (3, 13, 0, "beta", 1)):
        major, minor, micro, level, serial = version
        found = f"{major}.{minor}.{micro}" + ("" if level == "final" else f" ({level} {serial})")
        raise UnsafeWindowsPythonError(
            f"Python {found} on Windows does not restrict new directories created with mode 0o700 (CVE-2024-4030). "
            "Use Python 3.11.10 or later, 3.12.4 or later, or 3.13.0b1 or later.")


def restrict_to_current_user(path: Path) -> None:
    """ディレクトリを現在の OS ユーザーだけが使えるようにする（録音・トークン・DB を置く）。

    Unix は 0700。Windows の os.chmod は読み取り専用属性しか変えず ACL に効かないので、icacls で設定する。
    1. 先にルートの継承を外し（/inheritance:r）、現在のユーザーの SID にだけフルコントロールを与える（(OI)(CI) で配下へ継承）。
       ここから後の操作は権限を狭める方向だけになる。
    2. 既存の配下を 1 件ずつ /reset で継承に戻す（ディレクトリは /T で再帰、ファイルは単体）。/inheritance:r は
       継承した ACE しか外さず、他の主体へ明示的に与えた ACE が配下に残るため（Windows は既定で走査チェックを省くので、
       配下のファイルは親を読めなくてもパス指定で開ける）。戻した配下はルートの SID の ACE だけを継承する。
       ルートには /reset も再帰の操作もかけない。かけると親の継承が戻り、失敗・中断したときに前より緩い状態で残る。
    /C（エラーを無視して続行）は付けない。1 つでも設定できなければ例外にする（1 が失敗すれば配下に触らない。2 の途中で
    止まってもルートは締めたまま）。ルート自身に他の主体への明示 ACE が付いていれば残るが、サーバーが作ったディレクトリに
    それを付けられるのは所有者か管理者だけで、その相手には ACL を掃除しても防げない。
    付与先を名前や Administrators でなくトークンのユーザー SID にするのは、管理者として昇格して起動しても
    付与先が変わらず、昇格せずに起動したときに本人が締め出されないため（昇格時の既定の所有者は Administrators になりうる）。
    ACL を設定できなければ例外で起動を止める（緩い権限のまま録音を置かない）。
    """
    if not sys.platform.startswith("win"):
        os.chmod(path, 0o700)
        return
    system32 = Path(os.environ.get("SystemRoot", "C:\\Windows")) / "System32"
    # PATH 上の同名の実行ファイルを拾わないよう、System32 の絶対パスで呼ぶ
    out = subprocess.run([str(system32 / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
                         check=True, capture_output=True, text=True).stdout
    row = next(csv.reader([out.strip()]), [])
    sid = row[1] if len(row) == 2 else ""
    if not re.fullmatch(r"S-1-\d+(-\d+)+", sid):
        raise RuntimeError(f"cannot determine current user SID: {out.strip()!r}")
    icacls = str(system32 / "icacls.exe")
    subprocess.run([icacls, str(path), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                   check=True, capture_output=True, text=True)
    for entry in sorted(os.scandir(path), key=lambda e: e.name):
        recurse = ["/T"] if entry.is_dir(follow_symlinks=False) else []
        subprocess.run([icacls, entry.path, "/reset", *recurse, "/Q"], check=True, capture_output=True, text=True)


def create_data_dir(data_dir: Path) -> None:
    """データディレクトリを（無ければ親ごと）作り、それを載せている親を同期する。

    作成の瞬間から 0700（restrict_to_current_user で締めるまでの間も、umask どおりの権限で開けない。
    確認項目書 AU-02）。Windows では mode=0o700 が、作成したディレクトリを作成の瞬間から現在のユーザーと管理者（SYSTEM・Administrators）
    だけに開く ACL にする（Python 3.11.10・3.12.4・3.13.0b1 から。CVE-2024-4030。それより前の版は mode を無視して親の ACL を継承するので、
    __main__.main が require_windows_mkdir_acl で起動を断る）。既存のディレクトリと、付与先をユーザー SID だけに絞るのは
    restrict_to_current_user。
    録音の書き込み（write_atomic）が同期するのはデータディレクトリまでなので、親を同期しないと、保存の成功を返した録音ごと電源断で消えうる。
    既にあっても毎回同期する（前の起動が、作った後の同期に失敗していることがある）。書き込めない祖先には何も作れないので飛ばす
    （読めない祖先を開こうとすると、起動できなくなる）
    """
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for parent in data_dir.resolve().parents:
        if os.access(parent, os.R_OK | os.W_OK):
            sync_directories(parent, parent)


def acquire_data_dir_lock(data_dir: Path) -> int | None:
    """データディレクトリを使う serve を 1 つに限る。取れたらロックを持つ fd、他の serve が持っていれば None。

    ポートの確保だけでは、別のポートで起動した 2 つ目の serve が同じデータディレクトリのトークンを作り直し、
    動いている 1 つ目のサーバーのトークンと `token` の表示が食い違う（DB のジョブも 2 つのプロセスが取り合う）。
    fd はサーバーが動いている間閉じずに持つ。プロセスが終われば OS がロックを外す（ファイルは消さない）。
    """
    create_data_dir(data_dir)
    fd = os.open(data_dir / "serve.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform.startswith("win"):
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


async def build_context(settings: Settings, *, stt_provider: STTProvider | None = None, vad_provider: VADProvider | None = None,
                        llm_provider: SummaryProvider | None = None, hardware: Hardware | None = None,
                        diarization_provider: DiarizationProvider | None = None, language_detector: LanguageDetector | None = None,
                        codec: AudioCodec | None = None, tls_enabled: bool = False, recover: bool = True) -> AppContext:
    """recover=False は、動いている serve の横で呼ぶ `doctor` 用。壊れた DB の退避・復元をしない（使用中の DB を動かさない）。"""
    # モデルの取得とテレメトリを止める（Zero External Data Egress。§12 の表「通信」）。どのモデルを読むよりも前に、プロセスの最初で設定する。
    # huggingface_hub は import 時に HF_HUB_OFFLINE を読む。言語判定（FasterWhisperLanguageDetector）は同じプロセスで faster_whisper を
    # import し、transcribe は話者分離より先に走るので、PyannoteDiarizationProvider._load での設定だけでは間に合わない。
    # STT の ProcessPool（spawn）のワーカーも、起動時の環境を受け継ぐ
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "false"
    create_data_dir(settings.data_dir)
    restrict_to_current_user(settings.data_dir)   # 録音・トークン・DB を置く。他の OS ユーザーに読ませない
    db, recovery = open_database_with_recovery(settings) if recover else (Database(settings.db_path), None)
    migrate(db)
    apply_phase3(db, settings.data_dir)
    codec = codec if codec is not None else _default_codec()
    if recovery is not None:
        # 復元元のバックアップより後に録音した会議（バックアップがなければ全部）は DB にない。録音ファイルから行を作り直す（§18）。
        # 確定済みの会議は finalized で戻り、serve の resume_finalized がジョブを作る。要約とノートは作り直せない
        with db.write_sync() as conn:
            recovery.rebuilt = rebuild(conn, settings.data_dir, codec)
        # 控えはここでは消さない。呼び出し側（__main__ の _warn_recovery）が利用者に知らせてから消す。ここで消すと、知らせる前に
        # 止まった（この後のモデル・Ollama の確認、bind の前など）とき、次の起動は復旧を知らせず、古い状態に戻ったことが伝わらない。
        # 残った控えで次の起動がやり直すのは作り直しだけ（DB が無事なら復元はしない。rebuild は既存の行を上書きしない）
    with db.read() as conn:
        settings = settings.with_overrides(repo.get_settings(conn))
        multi_user = user_count(conn) > 0

    hw = hardware or detect(settings.data_dir)

    if llm_provider is None:
        from .llm.ollama_provider import OllamaProvider
        th = settings.thresholds
        # 区分は select_models と同じ規則で決める（Provider はモデルの一覧を取るのに要るので、選定より先に作る）
        read_timeout_s = th.llm_read_timeout_cpu_s if tiers.classify(hw) == "cpu_only" else th.llm_read_timeout_s
        llm_provider = OllamaProvider(settings.ollama_base_url, th.llm_connect_timeout_s, read_timeout_s)
    # None = 届かない（Ollama 未起動）、[] = 届くがモデルがない。起動は止めず、後で選び直す（jobs/selection.py）
    listed = await llm_provider.list_models()
    models = select_models(settings, hw, listed or [], listed is not None)

    stt: STTExecutor = InlineExecutor(stt_provider) if stt_provider is not None else PoolExecutor(models.max_concurrent_stt)

    vad: VADProvider | None = vad_provider
    if vad is None:
        p = silero_model_path(settings.models_dir)
        if p is not None:
            th = settings.thresholds
            try:
                from .vad.silero_provider import SileroVADProvider
                vad = SileroVADProvider(p, th.vad_threshold, th.vad_min_speech_ms, th.vad_min_voiced_ms)
            except ImportError:
                # モデルは置いてあるが onnxruntime（extras の stt / cuda）が入っていない。起動を止めず、未配置と同じく
                # ブラウザ側の VAD で進める（doctor の vad 行に NOT INSTALLED と出る）
                vad = None

    diarization = diarization_provider
    if diarization is None and (settings.models_dir / "diarization" / "config.yaml").exists():
        from .diarization.pyannote_provider import PyannoteDiarizationProvider
        # STT と同じく、GPU で走らせるのは CUDA だけ（Apple Silicon・GPU なしは CPU。Phase 2 §9）
        diarization = PyannoteDiarizationProvider(device="cuda" if hw.gpu.backend == "cuda" else "cpu")

    language = language_detector
    if language is None and models.stt is not None and stt_provider is None:
        from .stt.language import FasterWhisperLanguageDetector
        language = FasterWhisperLanguageDetector(settings.models_dir, models.stt.name, models.stt.compute_type, models.stt.device)

    return AppContext(settings=settings, db=db, hardware=hw, models=models, stt=stt, vad=vad, llm=llm_provider,
                      diarization=diarization, language=language, codec=codec,
                      multi_user=multi_user, tls_enabled=tls_enabled, recovery=recovery)
```

```python
# minutes_local/__main__.py
"""CLI：serve / token / doctor / user。Phase 3 で --tls / --bind / --rebuild / --init-tls / user add・remove・list を追加。"""
from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import sqlite3
import sys
from pathlib import Path

from .bootstrap import (UnsafeWindowsPythonError, acquire_data_dir_lock, bind_listen_socket, build_context, create_data_dir, read_token,
                        require_windows_mkdir_acl, restrict_to_current_user, rotate_token)
from .config import NetworkDataDirError, Settings, settings_from_env
from .db.models import Job
from .storage.backup import Recovery, finish_recovery
from .storage.deletion import settle_deletions
from .storage.files import meeting_dir
from .storage.models_dir import settle_whisper_downloads

# TLS なしで待ち受けてよいアドレス。Phase 1〜2 と同じく 127.0.0.1 だけ（localhost・::1 も TLS が要る）。
# localhost は名前の解決（hosts の書き換え）で loopback 以外に向きうる。::1 は Phase 2 が拒否しており、Phase 3 で TLS なしに広げない
LOOPBACK = ("127.0.0.1",)


def _warn_recovery(recovery: Recovery | None, db_path: Path) -> None:
    """起動時に壊れた DB を作り直したことを知らせる（§2.4）。黙って古い状態に戻さない。

    知らせてから復旧の控えを消す（finish_recovery）。知らせる前に止まれば控えが残り、次の起動がもう一度知らせる。
    その起動の作り直しは前回の分を上書きしないので、件数（meetings+…）は 0 のことがある（復元元は控えから読む）
    """
    if recovery is None:
        return
    source = recovery.restored_from.name if recovery.restored_from is not None else "none (started from an empty database)"
    r = recovery.rebuilt
    print(f"WARNING: the database was corrupt and has been recovered. backup: {source}. "
          f"rebuilt from recordings: meetings+{r.meetings_created} chunks+{r.chunks_created} skipped={len(r.skipped_files or [])}. "
          "Summaries and notes saved after the backup are lost; rebuilt meetings are transcribed again. "
          "Users removed after the backup are restored and their tokens work again; run `python -m minutes_local user list` "
          "and remove them again with `python -m minutes_local user remove <id>`.", file=sys.stderr)
    _warn_unowned(r.owners_without_user)
    _warn_other_recordings(r.other_recordings)
    finish_recovery(db_path)


def _warn_other_recordings(directories: list[str]) -> None:
    """会議の行と違う世代の録音が見つかったことを知らせる（§18）。どちらの録音を残すかは利用者が決めるので、取れる手段を書く。

    録音を recordings/ の外へ移している間に古い会議を削除させ、戻してから rebuild に会議を作り直させる。移すのは、削除に失敗したときだけでなく必ず先：
    録り直した録音がすべて古い会議に登録済みの内容だと（ブラウザが同じ録音を送り直した）、削除は古い会議の録音とみなして一緒に消し、成功する
    （storage/deletion.set_aside）。一部だけ同じなら断られ（500）、1 つも同じでなければ残るが、どれに当たるかは利用者には分からない
    """
    if not directories:
        return
    print(f"WARNING: these directories hold a different recording from the meeting with the same ID in the database: {', '.join(directories)}. "
          "This happens when the database was restored from a backup taken before that meeting was deleted and recorded again under the same ID. "
          "No recording was moved, merged or deleted; the restored meeting is listed, but its audio that differs from these files is reported as missing. "
          "To recover the recording in these directories, stop the server, move the directory out of recordings/ "
          "(directly under <dataDir>, not under backups/ or tmp/), start the server, delete the restored meeting in the app, stop the server, "
          "move the directory back, and run `python -m minutes_local doctor --rebuild`. Always move the directory before deleting the meeting: "
          "if both recordings contain the same audio, deleting the meeting can delete this recording too. "
          "To go back instead, stop the server and put the original database files back.",
          file=sys.stderr)


def _warn_unowned(owners: list[str]) -> None:
    """users に行の無い利用者の会議を知らせる（§2.5）。所有者の付け替えはできないので、取れる手段を書く。

    user remove で消した利用者の会議もここに出る（録音は消さない）。その場合は想定どおりで、戻さない。
    置き換える前に今の DB を -wal・-shm ごと dataDir の直下で別名へ移させる（backups/・tmp/・recordings/ の下は起動処理・rebuild が触る）。
    コピーではなく移す：落ちた serve の WAL が隣に残ると、置いたバックアップを開いたときに適用されて壊れる。
    rebuild は録音から会議と Chunk を戻すだけなので、選んだバックアップの後のノートと要約は、移したファイルを戻さない限り失われる。
    戻すときも、サーバーを止め、置き換えた DB を -wal・-shm ごと別名へ移してから戻させる（置き換え後の WAL が戻した DB に適用されないように）。
    バックアップで置き換えるとその後に消した利用者のトークンも戻るので、置き換えたら user list で確かめて消し直す
    """
    if not owners:
        return
    print(f"WARNING: meetings under recordings/<id>/ belong to users that are not registered: {', '.join(owners)}. "
          "No token can open them (the API answers 404). If these users were removed with `python -m minutes_local user remove`, "
          "this is expected; do not restore them. Otherwise, if a backup in <dataDir>/backups/ contains these users, stop the server, "
          "first move (do not copy) the current database aside to a separate name directly under <dataDir> (for example "
          "minutes.sqlite.before-restore-<epoch>, and move minutes.sqlite-wal and minutes.sqlite-shm along with it as "
          "...-wal and ...-shm if they exist; a WAL left next to the restored file would be applied to it; "
          "not under backups/, tmp/ or recordings/), then put the backup in place as minutes.sqlite and run "
          "`python -m minutes_local doctor --rebuild`; then run `python -m minutes_local user list` and remove again any user that was removed "
          "after that backup. Notes and summaries created after that backup are lost unless you move the set-aside files back "
          "(rebuild only recovers meetings and chunks from the recordings). To move them back, stop the server, first move "
          "the replacement minutes.sqlite and its minutes.sqlite-wal and minutes.sqlite-shm (if they exist) aside to another "
          "separate name directly under <dataDir> (for example minutes.sqlite.replaced-<epoch>), then rename the set-aside "
          "files back to minutes.sqlite, minutes.sqlite-wal and minutes.sqlite-shm. Without such a backup the meetings cannot be "
          "reassigned to another user; the audio files stay under recordings/<id>/.", file=sys.stderr)


def _cmd_token(args: argparse.Namespace) -> int:
    s = settings_from_env()
    token = read_token(s.token_path)
    if token is None:
        print("token file not found. Start the server once with `python -m minutes_local serve`.", file=sys.stderr)
        return 1
    print(token)
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    s = settings_from_env()
    if args.init_tls:
        from .auth.tls import generate_self_signed
        hosts = args.host or ["127.0.0.1"]
        # serve より先に実行しても、鍵を置くデータディレクトリを作成の瞬間から 0700 にし、既にあるものも締めてから作る（確認項目書 AU-02・TL-03。
        # generate_self_signed の mkdir は無いデータディレクトリを umask どおりに作る。Windows の鍵は締めたディレクトリの ACL を継承する。
        # Windows で mode が効かない Python は main が先に断る（require_windows_mkdir_acl））
        create_data_dir(s.data_dir)
        restrict_to_current_user(s.data_dir)
        generate_self_signed(s.tls_cert_path, s.tls_key_path, hosts)
        print(f"tls          : generated {s.tls_cert_path} for {hosts}")
        print("               ブラウザで初回に証明書の受け入れが必要です（§3）。")
        return 0
    # serve が動いていなければロックが取れる。DB を書き換える処理（壊れた DB の復元・rebuild）は、取れたときだけ行う
    lock = acquire_data_dir_lock(s.data_dir)
    try:
        if args.rebuild and lock is None:
            print(f"ERROR: stop the server before `doctor --rebuild` ({s.data_dir} is in use).", file=sys.stderr)
            return 1
        return _doctor_report(s, rebuild_requested=bool(args.rebuild), recover=lock is not None)
    finally:
        if lock is not None:
            os.close(lock)


def _doctor_report(s: Settings, *, rebuild_requested: bool, recover: bool) -> int:
    try:
        ctx = asyncio.run(build_context(s, recover=recover))
    except sqlite3.DatabaseError as e:
        # recover=False（serve が動いている）で DB が壊れていた場合。使用中の DB は動かさない
        print(f"ERROR: cannot open {s.db_path} ({e}). Restart the server to recover from the latest backup.", file=sys.stderr)
        return 1
    _warn_recovery(ctx.recovery, s.db_path)
    if rebuild_requested:
        from .storage.rebuild import rebuild
        with ctx.db.write_sync() as conn:
            report = rebuild(conn, s.data_dir, ctx.codec)
        print(f"rebuild      : meetings+{report.meetings_created} chunks+{report.chunks_created} missing={report.chunks_marked_missing} skipped={report.skipped_files}")
        _warn_unowned(report.owners_without_user)
        _warn_other_recordings(report.other_recordings)
    m, hw = ctx.models, ctx.hardware
    print(f"dataDir      : {s.data_dir}")
    print(f"sqlite       : {ctx.db.path}")
    print(f"tier         : {m.tier} (gpu={hw.gpu.name or 'none'}, vram={hw.gpu.vram_bytes}, cores={hw.cpu_cores})")
    print(f"stt          : {m.stt.name + '/' + m.stt.compute_type if m.stt else 'NOT AVAILABLE'} installed={sorted(m.installed_stt)}")
    print(f"vad          : {'silero' if ctx.vad else 'NOT INSTALLED (browser VAD only)'}")
    print(f"diarization  : {'available' if ctx.diarization else 'NOT INSTALLED'}")
    print(f"language     : {'available' if ctx.language else 'fixed (' + s.language + ')'}")
    print(f"codec        : {ctx.codec.name if ctx.codec else 'NOT AVAILABLE (wav only)'}")
    print(f"ollama       : {'reachable' if m.ollama_reachable else 'unreachable'} llm={m.llm}")
    print(f"concurrency  : stt={m.max_concurrent_stt} stt+llm={'yes' if m.allow_concurrent_stt_and_llm else 'no'}")
    print(f"users        : {'multi-user' if ctx.multi_user else 'single (token file)'}")
    ctx.stt.shutdown()
    ctx.db.close()
    return 0


def _cmd_user(args: argparse.Namespace) -> int:
    from .auth.users import create_user, delete_user, list_users, user_count
    from .db.connection import Database
    from .db.migrate import migrate
    from .db.migrations_phase3 import apply_phase3
    s = settings_from_env()
    # serve より先に user add を実行しても、DB を置くデータディレクトリを作成の瞬間から 0700 にし、既にあるものも DB を開く前に締める
    # （確認項目書 AU-02。Database の path.parent.mkdir は無いデータディレクトリを umask どおりに作る。Windows で mode が効かない Python は
    # main が先に断る（require_windows_mkdir_acl））。list・remove も同じ経路
    create_data_dir(s.data_dir)
    restrict_to_current_user(s.data_dir)
    db = Database(s.db_path)
    migrate(db)
    apply_phase3(db, s.data_dir)
    try:
        if args.user_cmd == "add":
            try:
                with db.write_sync() as conn:
                    user, token = create_user(conn, args.name)
                    count = user_count(conn)
            except sqlite3.IntegrityError:
                print(f"ERROR: user {args.name!r} already exists.", file=sys.stderr)   # users.name は UNIQUE
                return 1
            print(f"user {user.name} ({user.id}) created. token (shown once):\n{token}")
            if count == 1:
                # 単一利用者と複数利用者の切り替えは起動時に決まる（§2.5）
                print("note: restart the server to switch to multi-user mode. The token file stops working, and meetings "
                      "recorded so far (owner `local`) are hidden until every user is removed.")
        elif args.user_cmd == "remove":
            with db.write_sync() as conn:
                removed = delete_user(conn, args.user_id)
                count = user_count(conn)
            if not removed:
                print(f"ERROR: no such user id: {args.user_id}", file=sys.stderr)
                return 1
            # 会議と録音は消さない（その利用者の会議は、誰からも見えないまま残る）
            print(f"user {args.user_id} removed. The token is no longer accepted.")
            if count == 0:
                print("note: restart the server to return to single-user mode (token file).")
        else:
            with db.read() as conn:
                for u in list_users(conn):
                    print(f"{u.id}  {u.name}")
        return 0
    finally:
        db.close()


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    from .api.app import create_app
    from .jobs import pipeline, scheduler, sweeper
    from .jobs.handlers import HANDLERS
    from .jobs.runner import JobRunner

    s = settings_from_env()
    lan = args.bind not in LOOPBACK
    if lan and not args.tls:
        print("ERROR: binding to anything other than 127.0.0.1 requires --tls (token would be sent in clear text). Run `doctor --init-tls --host <hostname>` first.", file=sys.stderr)
        return 2
    if args.tls and not (s.tls_cert_path.exists() and s.tls_key_path.exists()):
        print(f"ERROR: TLS files not found under {s.tls_cert_path.parent}. Run `doctor --init-tls --host <hostname>`.", file=sys.stderr)
        return 2

    async def main() -> int:
        # 同じデータディレクトリの serve は 1 つだけ。migrate より前に取り、取れなければ何も変えずに終わる
        # （別のポートで動いている既存のサーバーのトークンを作り直さない）
        lock = acquire_data_dir_lock(s.data_dir)
        if lock is None:
            print(f"ERROR: another server is using {s.data_dir}. The token was not changed.", file=sys.stderr)
            return 1
        try:
            return await run()
        finally:
            os.close(lock)

    async def run() -> int:
        # 前回の強制終了で残った一時ファイル（話者分離に渡した WAV）を消す。ロックを持っているので、使用中のものはない
        shutil.rmtree(s.tmp_dir, ignore_errors=True)
        settle_whisper_downloads(s.models_dir)      # 途中で落ちたモデルの取得の後始末（Phase 2 §10.2。モデルを選ぶ build_context より先）
        ctx = await build_context(s, tls_enabled=bool(args.tls))
        _warn_recovery(ctx.recovery, s.db_path)
        try:
            sock = bind_listen_socket(args.bind, s.port)
        except OSError as e:
            # ポートの確保に失敗したらトークンを書き換えない（既存のサーバーが動いていれば、そのトークンが有効なまま）
            print(f"ERROR: cannot listen on {args.bind}:{s.port} ({e}). The token was not changed.", file=sys.stderr)
            ctx.stt.shutdown()
            ctx.db.close()
            return 1
        token = rotate_token(s.token_path)      # 起動のたびに作り直す（Phase 1 §4.3）。利用者別トークン（users テーブル）は作り直さない
        if not ctx.multi_user:
            print(f"token: {token}")
        app = create_app(ctx, token)
        stop = asyncio.Event()

        def on_failed(conn: sqlite3.Connection, job: Job) -> str | None:
            # Phase 2 の Sweeper は話者分離が有効かを知らない。渡さないと、VAD の失敗の後に分離を飛ばして merge を作る（§8 on_job_failed）
            return pipeline.on_job_failed(conn, job, ctx.diarization_active)
        with ctx.db.read() as conn:
            settle_deletions(conn, s.recordings_dir, lambda m: s.data_dir / meeting_dir(m.id, m.local_user_id))   # 途中で落ちた会議の削除の後始末（Phase 2 §10.4）
        await sweeper.sweep_once(ctx.db, ctx.events, on_failed)
        # Phase 1 で確定した会議と doctor --rebuild が復元した会議のジョブを作る（Phase 2 §14）。diarize は既定の False
        await sweeper.resume_finalized(ctx.db, s.data_dir)
        runners = [JobRunner(ctx, HANDLERS, i) for i in range(ctx.models.max_concurrent_stt)]
        tasks = [asyncio.create_task(r.run_forever()) for r in runners]
        tasks.append(asyncio.create_task(sweeper.run_forever(ctx.db, ctx.events, stop, on_failed=on_failed)))
        tasks.append(asyncio.create_task(scheduler.run_forever(ctx, stop)))
        kwargs = {"ssl_certfile": str(s.tls_cert_path), "ssl_keyfile": str(s.tls_key_path)} if args.tls else {}
        config = uvicorn.Config(app, host=args.bind, port=s.port, log_level="info", **kwargs)
        server = uvicorn.Server(config)
        try:
            await server.serve(sockets=[sock])
        finally:
            stop.set()
            for r in runners:
                r.stop()
            for t in tasks:
                t.cancel()
            ctx.stt.shutdown()
            ctx.db.close()
        return 0

    return asyncio.run(main())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m minutes_local")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--bind", default="127.0.0.1")
    p_serve.add_argument("--tls", action="store_true")
    p_serve.set_defaults(fn=_cmd_serve)
    sub.add_parser("token").set_defaults(fn=_cmd_token)
    p_doc = sub.add_parser("doctor")
    p_doc.add_argument("--rebuild", action="store_true")
    p_doc.add_argument("--init-tls", action="store_true")
    p_doc.add_argument("--host", action="append")
    p_doc.set_defaults(fn=_cmd_doctor)
    p_user = sub.add_parser("user")
    user_sub = p_user.add_subparsers(dest="user_cmd", required=True)
    p_add = user_sub.add_parser("add")
    p_add.add_argument("name")
    p_remove = user_sub.add_parser("remove")
    p_remove.add_argument("user_id")
    user_sub.add_parser("list")
    p_user.set_defaults(fn=_cmd_user)
    args = parser.parse_args(argv)
    try:
        # データディレクトリに触れる前に、Windows で mkdir(mode=0o700) が ACL を締めない Python を断る（bootstrap.require_windows_mkdir_acl）
        require_windows_mkdir_acl()
        return int(args.fn(args))
    except (NetworkDataDirError, UnsafeWindowsPythonError) as e:
        # データディレクトリに何もしないまま終わる（ロック・ACL・トークン・DB に触れない）
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```

---

# 23. テストコード

## 23.1 ハーネス（変更）と Phase 2 テストの回帰

Phase 2 §23.1 の `tests/conftest.py` を、Phase 3 の Fake（話者分離・言語判定・コーデック）を注入できる `ctx3` / `client3` / `runner3` 付きに差し替える。既定の `ctx` は Phase 2 と同じ構成（Phase 3 の Provider なし）にし、Phase 2 のテスト（§23）がそのまま通ることを回帰条件とする。物理パスを見るテストは `conftest.py` の `recording_dir()`（Phase 3 は利用者階層を挟む）を通すので変更不要。唯一の例外は `test_phase1_contract.py` の「ファイルの物理パス」の期待値で、§2.5 の利用者階層に合わせて更新する（API 契約は不変）。

**ほかの Python の版で確かめる。** `scripts/verify-design-docs.sh` は、作業ディレクトリに仮想環境（`venv`）が無ければ Python 3.12 で作り、あればそれを使う。別の版では、その版の仮想環境を先に置いた作業ディレクトリを `VERIFY_DIR` で渡す。依存の導入・コードブロックの展開・pyflakes・pytest はスクリプトが同じように行い、Phase 2 の設計書に続けて本書を重ねて検証する（Phase 2 server §23.1 と同じ手順）。確かめる版は、`requires-python` の下限の系列（3.11.17）とリポジトリの `.venv` の版（3.14.7）。

```bash
(                                                      # どこで失敗しても 0 以外で終わる（|| break だと、ループの終了コードが 0 になる）
  for v in 3.11.17 3.14.7; do
    d=$(mktemp -d) || exit 1
    echo "作業ディレクトリ: $d"                          # 失敗したらここを調べる（消すのは成功したときだけ）
    uv venv --python "$v" "$d/venv" || exit 1          # 入っていない版は uv が取得する。失敗のまま続けると、スクリプトが 3.12 で作って通ってしまう
    "$d/venv/bin/python" --version || exit 1           # Python 3.11.17 / Python 3.14.7
    VERIFY_DIR="$d" scripts/verify-design-docs.sh server || exit 1
    rm -rf "$d"
  done
)
```

```python
# tests/conftest.py
from __future__ import annotations

import base64
import json
import math
import re
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.api.app import create_app
from minutes_local.bootstrap import build_context
from minutes_local.config import Settings
from minutes_local.diarization.fake_provider import FakeDiarizationProvider
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.hw.tiers import SttCandidate
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.provider import LLMRequest
from minutes_local.storage.codec import FakeCodec
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.language import FakeLanguageDetector, LanguageGuess
from minutes_local.storage.files import build_wav, sha256_hex
from minutes_local.vad.fake_provider import FakeVADProvider

TOKEN = "test-token"
BASE = "http://127.0.0.1:43117"
CPU_HW = Hardware(gpu=GpuInfo(False, None, None, None), cpu_cores=4, total_memory_bytes=16 * 1024 ** 3, free_disk_bytes=10 * 1024 ** 3)
GPU_HW = Hardware(gpu=GpuInfo(True, "test-gpu", 16 * 1024 ** 3, "cuda"), cpu_cores=8, total_memory_bytes=32 * 1024 ** 3, free_disk_bytes=10 * 1024 ** 3)


def sine_pcm(seconds: float, freq: float = 440.0, amplitude: float = 0.3) -> bytes:
    n = int(seconds * 16000)
    return struct.pack(f"<{n}h", *(int(amplitude * 32767 * math.sin(2 * math.pi * freq * i / 16000)) for i in range(n)))


def silence_pcm(seconds: float) -> bytes:
    return b"\x00\x00" * int(seconds * 16000)


def _reduced_summary(partials: list[dict[str, Any]]) -> dict[str, Any]:
    """区間ごとの要約（Reduce の入力）を 1 つにまとめる。根拠はそのまま引き継ぎ、同じ内容の項目は先のものだけを残す。"""
    def merged(field: str, key: str) -> list[dict[str, Any]]:
        first: dict[str, dict[str, Any]] = {}
        for item in (item for p in partials for item in p[field]):
            first.setdefault(item[key], item)
        return list(first.values())
    return {"summary": "テスト会議の要約", "topics": merged("topics", "title"), "decisions": merged("decisions", "text"),
            "actionItems": merged("actionItems", "task")}


def valid_summary_response(req: LLMRequest) -> str:
    """transcript 中の [seg:xxxxxxxx] を根拠として引用する、検証を通る応答。Reduce の要求には、区間の要約の根拠を引き継いで返す。"""
    # Reduce の入力は transcript の行ではなく区間の要約の JSON（prompts.reduce_prompt）。[seg:…] を探すと根拠が空になり、全項目が検証で落ちる
    partials = re.findall(r"^--- 区間 \d+ ---\n(.*)$", req.user, re.MULTILINE)
    if partials:
        return json.dumps(_reduced_summary([json.loads(p) for p in partials]), ensure_ascii=False)
    # 段階2（v4.0 §66.2）を通すには、逐語引用とその位置まで揃える必要がある。
    # 本文を伴わないダミー応答にすると検証が素通りし、回帰テストの意味がなくなる
    hits = re.findall(r"\[seg:([0-9a-f]{8,12})\]\s*(.*)", req.user)
    first = hits[:1]
    ids = [h[0] for h in first]
    quote = first[0][1] if first else ""
    span = {"segmentId": ids[0], "start": 0, "end": len(quote)} if first else {"segmentId": "", "start": 0, "end": 0}
    evidence = {"sourceSegmentIds": ids, "quote": quote, "evidenceSpan": span}
    return json.dumps({
        "summary": "テスト会議の要約",
        "topics": [{"title": "話題A", "description": "説明", "sourceSegmentIds": ids}],
        # claim は quote に裏付けられている必要があるので、引用本文から作る
        "decisions": [{"text": quote, **evidence}],
        "actionItems": [{"task": quote, "assignee": None, "deadline": None, **evidence}],
    }, ensure_ascii=False)


class AlternatingLanguage:
    """呼び出し順に ja / en を交互に返す決定的な判定器。"""

    def __init__(self) -> None:
        self.n = 0

    def __call__(self, pcm: bytes) -> LanguageGuess:
        self.n += 1
        return LanguageGuess("ja" if self.n % 2 == 1 else "en", 0.9)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def stt_provider() -> FakeSTTProvider:
    return FakeSTTProvider()


@pytest.fixture
def llm_provider() -> FakeSummaryProvider:
    return FakeSummaryProvider([valid_summary_response] * 10)


@pytest.fixture
def diarization_provider() -> FakeDiarizationProvider:
    return FakeDiarizationProvider()


@pytest.fixture
def language_detector() -> FakeLanguageDetector:
    return FakeLanguageDetector(AlternatingLanguage())


def _pin_stt(c: AppContext) -> None:
    c.models.stt = SttCandidate("small", "int8", 0)
    c.models.installed_stt = {"small", "base", "tiny"}


@pytest.fixture
async def ctx(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider) -> AsyncIterator[AppContext]:
    """Phase 2 と同じ構成（話者分離・言語判定・コーデックなし）。"""
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=CPU_HW)
    _pin_stt(c)
    try:
        yield c
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.fixture
async def ctx3(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
               diarization_provider: FakeDiarizationProvider, language_detector: FakeLanguageDetector) -> AsyncIterator[AppContext]:
    """Phase 3 構成：GPU 区分（Live 既定有効）、話者分離・言語判定・Fake コーデックあり。"""
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=GPU_HW,
                            diarization_provider=diarization_provider, language_detector=language_detector, codec=FakeCodec())
    _pin_stt(c)
    try:
        yield c
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.fixture
def runner(ctx: AppContext) -> JobRunner:
    return JobRunner(ctx, HANDLERS)


@pytest.fixture
def runner3(ctx3: AppContext) -> JobRunner:
    return JobRunner(ctx3, HANDLERS)


async def _client_for(c: AppContext, token: str = TOKEN) -> httpx.AsyncClient:
    app = create_app(c, token)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE)
    client.headers["Authorization"] = f"Bearer {token}"
    return client


@pytest.fixture
async def client(ctx: AppContext) -> AsyncIterator[httpx.AsyncClient]:
    c = await _client_for(ctx)
    try:
        yield c
    finally:
        await c.aclose()


@pytest.fixture
async def client3(ctx3: AppContext) -> AsyncIterator[httpx.AsyncClient]:
    c = await _client_for(ctx3)
    try:
        yield c
    finally:
        await c.aclose()


def recording_dir(ctx: AppContext, meeting_id: str, user_id: str = "local") -> Path:
    """会議の録音ディレクトリ。Phase 3 は利用者階層を挟む（§2.5）。"""
    return ctx.settings.data_dir / "recordings" / user_id / meeting_id


async def create_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> None:
    r = await client.post("/v1/meetings", json={"meetingId": meeting_id, "title": "t", "sessionStartEpochMs": 0,
                                                "nativeSampleRate": 48000, "consentConfirmedAt": 1})
    assert r.status_code in (200, 201)


async def put_chunk(client: httpx.AsyncClient, meeting_id: str, seq: int, pcm: bytes, source: str = "mic",
                    meta: str | None = None) -> httpx.Response:
    """meta は X-Chunk-Meta の中身（Base64URL 済み）。未指定なら既定のメタデータを組み立てる。"""
    wav = build_wav(pcm)
    duration = len(pcm) // 32
    if meta is None:
        # Phase 1 のクライアントが送る ChunkTimingMetadata のうち、サーバーが照合する項目（§21.2）
        body = {"meetingId": meeting_id, "source": source, "sequenceNo": seq, "sampleCount": len(pcm) // 2,
                "startOffsetMs": seq * 30000, "endOffsetMs": seq * 30000 + duration, "vadScore": 0.5, "hasVoice": True}
        meta = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return await client.put(f"/v1/meetings/{meeting_id}/chunks/{source}/{seq}", content=wav,
                            headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": meta})


async def finalize(client: httpx.AsyncClient, meeting_id: str, mic: int, system: int = 0) -> httpx.Response:
    return await client.post(f"/v1/meetings/{meeting_id}/finalize",
                             json={"expectedChunkCounts": {"mic": mic, "system": system}, "endedAtEpochMs": 1, "totalAudioFrames": mic * 480000})


async def delete_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> httpx.Response:
    """画面と同じく、会議の詳細で読んだ世代を付けて削除する（§21.3）。"""
    generation = (await client.get(f"/v1/meetings/{meeting_id}")).json().get("generation", "")
    return await client.delete(f"/v1/meetings/{meeting_id}", headers={"If-Match": generation})


ChunkFactory = Callable[[float], bytes]
```

```python
# tests/test_phase1_contract.py
"""Phase 2 §23.3 と同一。Phase 3 の利用者階層に合わせ物理パスの期待値だけ更新（API 契約は不変）。"""
from __future__ import annotations

import base64
import json

import httpx

from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.storage.files import build_wav, sha256_hex
from tests.conftest import BASE, TOKEN, create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def test_health_without_token_has_no_capabilities(ctx: AppContext) -> None:
    from minutes_local.api.app import create_app
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        r = await c.get("/v1/health")
        assert r.status_code == 200
        assert r.json()["service"] == "minutes-local"
        assert "capabilities" not in r.json()
        assert (await c.get("/v1/meetings")).status_code == 401


async def test_health_with_token(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/health")
    caps = r.json()["capabilities"]
    assert caps["tier"] == "cpu_only" and caps["sttModel"] == "small"
    assert caps["multiUser"] is False and caps["tls"] is False


async def test_create_meeting_idempotent(client: httpx.AsyncClient) -> None:
    body = {"meetingId": "m-x", "title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 44100, "consentConfirmedAt": 1}
    assert (await client.post("/v1/meetings", json=body)).status_code == 201
    assert (await client.post("/v1/meetings", json=body)).status_code == 200


async def test_put_chunk_idempotent_and_conflict(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    pcm = sine_pcm(30)
    r1 = await put_chunk(client, "m-1", 0, pcm)
    assert r1.status_code == 201 and r1.json()["registered"] is True and r1.json()["sizeBytes"] == 960044
    r2 = await put_chunk(client, "m-1", 0, pcm)
    assert r2.status_code == 200 and r2.json()["sha256"] == r1.json()["sha256"]
    r3 = await put_chunk(client, "m-1", 0, sine_pcm(30, freq=880))
    assert r3.status_code == 409 and r3.json()["code"] == "CONFLICT_HASH_MISMATCH"
    assert (ctx.settings.data_dir / "recordings/local/m-1/mic/000000.wav").exists()       # Phase 3 §2.5 の階層
    assert not list((ctx.settings.data_dir / "recordings/local/m-1/mic").glob("*.part"))


async def test_put_chunk_rejects_invalid_wav_and_bad_hash(client: httpx.AsyncClient) -> None:
    """壊れた WAV と、本文と違う sha256 をそれぞれ断る。ほかのヘッダは正しくし、理由も見る（ヘッダの欠落でも 422 になるので、それでは通さない）。"""
    # Arrange: 1 秒の正しい Chunk のメタデータ
    await create_meeting(client)
    meta = base64.urlsafe_b64encode(json.dumps({
        "meetingId": "m-1", "source": "mic", "sequenceNo": 0, "sampleCount": 16000,
        "startOffsetMs": 0, "endOffsetMs": 1000, "vadScore": 0.5, "hasVoice": True}).encode()).decode().rstrip("=")

    async def put(content: bytes, sha256: str) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/chunks/mic/0", content=content,
                                headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256, "X-Chunk-Meta": meta})
    wav = build_wav(sine_pcm(1))
    # Act
    broken = await put(b"RIFFxxxx", sha256_hex(b"RIFFxxxx"))
    mismatched = await put(wav, "0" * 64)
    # Assert
    assert broken.status_code == 422
    assert (broken.json()["code"], broken.json()["error"]) == ("VALIDATION", "invalid wav")
    assert mismatched.status_code == 422
    assert (mismatched.json()["code"], mismatched.json()["error"]) == ("VALIDATION", "sha256 header mismatch")
    assert (await put(wav, sha256_hex(wav))).status_code == 201          # 同じメタデータで、正しい本文と sha256 なら通る


async def test_list_and_finalize(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(3):
        await put_chunk(client, "m-1", seq, sine_pcm(30) if seq != 1 else silence_pcm(30))
    r = await client.get("/v1/meetings/m-1/chunks")
    assert [c["sequenceNo"] for c in r.json()["chunks"]] == [0, 1, 2]
    bad = await finalize(client, "m-1", mic=4)
    assert bad.status_code == 409 and bad.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    ok = await finalize(client, "m-1", mic=3)
    assert ok.status_code == 200 and ok.json()["registeredChunkCounts"] == {"mic": 3, "system": 0}
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "transcribing"
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3
        assert all(c.save_status == "verified" for c in repo.list_chunks(conn, "m-1"))
    assert (ctx.settings.data_dir / "recordings/local/m-1/meeting.json").exists()        # Phase 3 §2.4
    again = await finalize(client, "m-1", mic=3)
    assert again.status_code == 200
    with ctx.db.read() as conn:
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3  # 冪等
```

## 23.2 マイグレーション

```python
# tests/test_migration_phase3.py
"""Phase 2 の DB とファイル配置から 009〜012 を適用する。"""
from __future__ import annotations

from pathlib import Path

import pytest

from minutes_local.db import repo
from minutes_local.db.connection import Database, now_ms
from minutes_local.db.migrate import current_version, migrate
from minutes_local.db.migrations_phase3 import apply_phase3
from minutes_local.db.models import AudioChunk, Meeting
from minutes_local.storage import deletion
from minutes_local.storage.files import build_wav, meeting_dir
from minutes_local.storage.rebuild import rebuild
from tests.conftest import sine_pcm


def test_apply_phase3_moves_files_and_extends_job_types(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    t = now_ms()
    with db.write_sync() as conn:
        repo.insert_meeting(conn, Meeting(id="m", title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                          consent_confirmed_at=1, created_at=t, updated_at=t))
        old_rel = "recordings/m/mic/000000.wav"
        (data_dir / old_rel).parent.mkdir(parents=True)
        (data_dir / old_rel).write_bytes(build_wav(sine_pcm(1)))
        repo.upsert_chunk(conn, AudioChunk(id="c", meeting_id="m", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                                           duration_ms=1000, sample_count=16000, local_path=old_rel, size_bytes=1, sha256="x", created_at=t))
        repo.insert_job(conn, "m", "transcribe_chunk", chunk_id="c")
    assert current_version(db._read_conn) == 8                                  # Phase 2 の最終版（008 sync_samples）

    applied = apply_phase3(db, data_dir)
    assert applied == 4
    with db.read() as conn:
        assert current_version(conn) == 12
        chunk = repo.get_chunk(conn, "c")
        assert chunk.local_path == "recordings/local/m/mic/000000.wav" and chunk.codec == "wav"
        assert (data_dir / chunk.local_path).exists() and not (data_dir / old_rel).exists()
        jobs = repo.list_jobs(conn, "m")
        assert len(jobs) == 1 and jobs[0].job_type == "transcribe_chunk"       # 再作成で行が保たれる
        assert conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
    with db.write_sync() as conn:
        assert repo.insert_job(conn, "m", "diarize_meeting") is not None       # 新しい job_type が CHECK を通る
        assert repo.insert_job(conn, "m", "diarize_meeting") is None           # uq_diarize_job
    assert apply_phase3(db, data_dir) == 0                                      # 冪等
    db.close()


def test_delete_interrupted_before_the_migration_is_put_back_after_it(tmp_path: Path) -> None:
    """会議の削除の途中（録音を退けた後・行の削除のコミットの前）で落ち、次の起動が Phase 3 への移行を伴うときも、録音は新しい場所へ戻る。
    移行は、ほかに録音が無ければ recordings/local/ を作らないので、親を作らないと戻せず、起動のたびに失敗する（Phase 2 §10.4 put_back）。"""
    # Arrange: Phase 2 の配置で、唯一の会議の録音が退けたまま
    data_dir = tmp_path / "data"
    recordings = data_dir / "recordings"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    t = now_ms()
    with db.write_sync() as conn:
        repo.insert_meeting(conn, Meeting(id="m", title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                          consent_confirmed_at=1, created_at=t, updated_at=t))
        rel = "recordings/m/mic/000000.wav"
        (data_dir / rel).parent.mkdir(parents=True)
        (data_dir / rel).write_bytes(build_wav(sine_pcm(1)))
        repo.upsert_chunk(conn, AudioChunk(id="c", meeting_id="m", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                                           duration_ms=1000, sample_count=16000, local_path=rel, size_bytes=1, sha256="x", created_at=t))
        generation = repo.get_meeting(conn, "m").generation
    deletion.set_aside(recordings, recordings / "m", generation)
    # Act
    apply_phase3(db, data_dir)
    with db.read() as conn:
        deletion.settle_deletions(conn, recordings, lambda m: data_dir / meeting_dir(m.id, m.local_user_id))
        chunk = repo.get_chunk(conn, "c")
    # Assert
    assert (data_dir / chunk.local_path).is_file() and not deletion.is_set_aside(recordings, generation)
    db.close()


@pytest.mark.parametrize("survivors", [0, 1], ids=["all-deleted", "highest-deleted"])
def test_apply_phase3_does_not_reuse_job_sequence_numbers(tmp_path: Path, survivors: int) -> None:
    """processing_jobs を作り直しても、消したジョブの creation_seq を使い回さない。使い回すと、画面が新しいジョブを古い行とみなして捨てる。"""
    # Arrange: ジョブを 3 件作り、番号の大きい方から消す
    data_dir = tmp_path / "data"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    t = now_ms()
    with db.write_sync() as conn:
        for mid in ("m1", "m2", "m3"):
            repo.insert_meeting(conn, Meeting(id=mid, title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                              consent_confirmed_at=1, created_at=t, updated_at=t))
            repo.insert_job(conn, mid, "merge_transcript")
        highest = conn.execute("SELECT MAX(creation_seq) AS n FROM processing_jobs").fetchone()["n"]
        conn.execute("DELETE FROM processing_jobs WHERE creation_seq > ?", (survivors,))
    # Act
    apply_phase3(db, data_dir)
    with db.write_sync() as conn:
        job_id = repo.insert_job(conn, "m3", "merge_transcript")
        assert job_id is not None
        recreated = repo.get_job(conn, job_id)
    # Assert
    assert recreated is not None and recreated.creation_seq > highest
    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM processing_jobs").fetchone()["n"] == survivors + 1
        assert [r["name"] for r in conn.execute("SELECT name FROM sqlite_sequence WHERE name LIKE 'processing_jobs%'")] == ["processing_jobs"]
    db.close()


def test_apply_phase3_keeps_other_recordings_when_meeting_id_equals_user_id(tmp_path: Path) -> None:
    """会議 ID "local" の旧ディレクトリ recordings/local/ は新しい階層の親と重なる。他の会議の録音を消さずに移す。"""
    data_dir = tmp_path / "data"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    t = now_ms()
    with db.write_sync() as conn:
        for mid in ("local", "m"):
            repo.insert_meeting(conn, Meeting(id=mid, title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                              consent_confirmed_at=1, created_at=t, updated_at=t))
            rel = f"recordings/{mid}/mic/000000.wav"
            (data_dir / rel).parent.mkdir(parents=True)
            (data_dir / rel).write_bytes(build_wav(sine_pcm(1)))
            (data_dir / f"recordings/{mid}/meeting.json").write_text(mid)
            repo.upsert_chunk(conn, AudioChunk(id=f"c-{mid}", meeting_id=mid, source="mic", sequence_no=0, start_offset_ms=0,
                                               end_offset_ms=1000, duration_ms=1000, sample_count=16000, local_path=rel,
                                               size_bytes=1, sha256="x", created_at=t))

    apply_phase3(db, data_dir)
    with db.read() as conn:
        for mid in ("local", "m"):
            chunk = repo.get_chunk(conn, f"c-{mid}")
            assert chunk.local_path == f"recordings/local/{mid}/mic/000000.wav"
            assert (data_dir / chunk.local_path).is_file()
            assert (data_dir / f"recordings/local/{mid}/meeting.json").read_text() == mid
    assert not (data_dir / ".migrate-012").exists()
    db.close()


def test_apply_phase3_on_restored_pre_012_backup_keeps_migrated_recordings(tmp_path: Path) -> None:
    """012 を適用済みの録音の階層に、012 より前のバックアップ（Phase 2 の local_path）を復元して 012 を当て直しても、録音を動かさない。
    会議 ID "local" の旧ディレクトリ recordings/local/ は、移行後は利用者の階層の親なので、退避すると他の会議の録音ごと入れ子にする。"""
    # Arrange: Phase 2 の DB とファイル配置に 012 を当てる
    data_dir = tmp_path / "data"
    t = now_ms()

    def phase2_db(path: Path) -> Database:
        db = Database(path)
        migrate(db)
        with db.write_sync() as conn:
            for mid in ("local", "m"):
                repo.insert_meeting(conn, Meeting(id=mid, title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                                  consent_confirmed_at=1, created_at=t, updated_at=t))
                repo.upsert_chunk(conn, AudioChunk(id=f"c-{mid}", meeting_id=mid, source="mic", sequence_no=0, start_offset_ms=0,
                                                   end_offset_ms=1000, duration_ms=1000, sample_count=16000,
                                                   local_path=f"recordings/{mid}/mic/000000.wav", size_bytes=1, sha256="x", created_at=t))
        return db

    first = phase2_db(data_dir / "minutes.sqlite")
    for mid in ("local", "m"):
        (data_dir / f"recordings/{mid}/mic").mkdir(parents=True)
        (data_dir / f"recordings/{mid}/mic/000000.wav").write_bytes(build_wav(sine_pcm(1)))
    apply_phase3(first, data_dir)
    first.close()
    # Act: DB を 012 より前のバックアップ（同じ会議・Phase 2 の local_path）に置き換えたものとして、もう一度 012 まで当てる
    restored = phase2_db(tmp_path / "restored.sqlite")
    applied = apply_phase3(restored, data_dir)
    # Assert: 録音は移行後の場所のまま。local_path は移行後の階層を指す
    assert applied == 4
    with restored.read() as conn:
        for mid in ("local", "m"):
            chunk = repo.get_chunk(conn, f"c-{mid}")
            assert chunk.local_path == f"recordings/local/{mid}/mic/000000.wav"
            assert (data_dir / chunk.local_path).is_file()
    assert not (data_dir / "recordings/local/local/local").exists()
    assert not (data_dir / ".migrate-012").exists()
    restored.close()


@pytest.mark.parametrize("migrated_before", [False, True])
def test_apply_phase3_recovers_legacy_recording_missing_from_restored_db(tmp_path: Path, migrated_before: bool) -> None:
    """012 より前のバックアップ（会議 b の行が無い）を復元して 012 を当てても、旧階層に残る b の録音を移行後の階層へ移し、
    rebuild が b を所有者 local の会議として作り直す。012 の印（.recordings-012）が既にあっても同じ。"""
    # Arrange: DB には会議 a だけ。b の録音は旧階層 recordings/b/ にある。印ありのときは a は移行後の階層にある
    data_dir = tmp_path / "data"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    t = now_ms()
    a_rel = "recordings/a/mic/000000.wav"
    with db.write_sync() as conn:
        repo.insert_meeting(conn, Meeting(id="a", title="t", status="completed", session_start_epoch_ms=0, native_sample_rate=48000,
                                          consent_confirmed_at=1, created_at=t, updated_at=t))
        repo.upsert_chunk(conn, AudioChunk(id="c-a", meeting_id="a", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                                           duration_ms=1000, sample_count=16000, local_path=a_rel, size_bytes=1, sha256="x", created_at=t))
    a_file = data_dir / ("recordings/local/a/mic/000000.wav" if migrated_before else a_rel)
    a_file.parent.mkdir(parents=True)
    a_file.write_bytes(build_wav(sine_pcm(1)))
    (data_dir / "recordings/b/mic").mkdir(parents=True)
    (data_dir / "recordings/b/mic/000000.wav").write_bytes(build_wav(sine_pcm(1)))
    (data_dir / "recordings/b/meeting.json").write_text("{}", encoding="utf-8")
    if migrated_before:
        (data_dir / ".recordings-012").touch()
    # Act
    apply_phase3(db, data_dir)
    with db.write_sync() as conn:
        rebuild(conn, data_dir, None)
    # Assert: b は移行後の階層へ移り、旧階層は残らない。rebuild は b を local の会議として作り、旧階層を別の会議と読まない
    assert (data_dir / "recordings/local/b/mic/000000.wav").is_file()
    assert (data_dir / "recordings/local/b/meeting.json").is_file()
    assert not (data_dir / "recordings/b").exists()
    with db.read() as conn:
        b = repo.get_meeting(conn, "b")
        assert b is not None and b.local_user_id == "local"
        chunk = repo.get_chunk_by_key(conn, "b", "mic", 0)
        assert chunk is not None and chunk.local_path == "recordings/local/b/mic/000000.wav"
        assert repo.get_meeting(conn, "mic") is None
        assert repo.get_chunk(conn, "c-a").local_path == "recordings/local/a/mic/000000.wav"
    assert not (data_dir / ".migrate-012").exists()
    db.close()


@pytest.mark.parametrize("migrated_before", [False, True])
def test_apply_phase3_resumes_legacy_snapshot_after_source_was_staged(tmp_path: Path, migrated_before: bool) -> None:
    """DB に行の無い旧階層の会議 b の退避の途中（source を作業場所へ移した後・meeting.json を移す前）で落ちても、再実行で
    meeting.json を移行後の階層へ移し、旧階層を残さない。012 の印（.recordings-012）が既にあっても同じ。"""
    # Arrange: b の mic は作業場所に退避済み。meeting.json だけが旧階層に残っている
    data_dir = tmp_path / "data"
    db = Database(data_dir / "minutes.sqlite")
    migrate(db)
    staging = data_dir / ".migrate-012"
    (staging / "b/mic").mkdir(parents=True)
    (staging / "b/mic/000000.wav").write_bytes(build_wav(sine_pcm(1)))
    if migrated_before:
        (data_dir / ".recordings-012").touch()
    else:
        (staging / ".staged").touch()
    (data_dir / "recordings/b").mkdir(parents=True)
    (data_dir / "recordings/b/meeting.json").write_text("{}", encoding="utf-8")
    # Act
    apply_phase3(db, data_dir)
    with db.write_sync() as conn:
        rebuild(conn, data_dir, None)
    # Assert: 録音と meeting.json はそろって移行後の階層にあり、旧階層も作業場所も残らない
    assert (data_dir / "recordings/local/b/mic/000000.wav").is_file()
    assert (data_dir / "recordings/local/b/meeting.json").is_file()
    assert not (data_dir / "recordings/b").exists()
    assert not staging.exists()
    with db.read() as conn:
        b = repo.get_meeting(conn, "b")
        assert b is not None and b.local_user_id == "local"
    db.close()
```

## 23.3 Live STT

```python
# tests/test_live.py
from __future__ import annotations

import asyncio

import httpx
import pytest

from minutes_local.db import repo, repo_phase3
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job, JobType
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.jobs import handlers, live
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.jobs.sweeper import sweep_once
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.merge.merger import render_lines
from minutes_local.stt.fake_provider import FakeSTTProvider
from tests.conftest import create_meeting, finalize, put_chunk, sine_pcm


async def test_live_stt_is_not_leased_while_a_summary_is_running(ctx3: AppContext, runner3: JobRunner) -> None:
    """重ねない設定では、要約の実行中にライブ STT も始めない（§9 (8)。Phase 2 の STT と要約の双方向の排他）。"""
    # Arrange
    ctx3.models.allow_concurrent_stt_and_llm = False
    stt = {"live_transcribe_chunk", "transcribe_chunk"}
    assert stt <= set(runner3.allowed_types())
    # Act
    async with ctx3.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','summarizing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('j','m','synthesize_minutes','processing',300,?,?)", (t, t))
    # Assert: GPU を使わないジョブは止めない
    types = set(runner3.allowed_types())
    assert not stt & types and {"vad_chunk", "merge_transcript", "compress_chunk"} <= types
    ctx3.models.allow_concurrent_stt_and_llm = True
    assert stt <= set(runner3.allowed_types())


async def test_live_stt_waits_for_a_summary_whose_row_vanished(ctx3: AppContext, runner3: JobRunner) -> None:
    """要約の行が消えても（STT の再実行・会議の削除）、LLM の推論が終わるまでライブ STT も始めない（§9 `_run_handler`。Phase 2 §13）。"""
    # Arrange: 重ねない設定で、要約のハンドラが推論の途中
    ctx3.models.allow_concurrent_stt_and_llm = False
    stt = {"live_transcribe_chunk", "transcribe_chunk"}
    async with ctx3.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m','synthesize_minutes','pending',1,1)")
    started, release = asyncio.Event(), asyncio.Event()

    async def infer(_ctx: AppContext, _job: Job) -> str | None:
        started.set()
        await release.wait()
        return None
    task = asyncio.create_task(JobRunner(ctx3, {"synthesize_minutes": infer}, 1).run_once())
    try:
        await asyncio.wait_for(started.wait(), 10)
        # Act
        async with ctx3.db.write() as conn:
            conn.execute("DELETE FROM processing_jobs")
        # Assert
        assert not stt & set(runner3.allowed_types())
    finally:
        release.set()
        await asyncio.wait_for(task, 10)
    assert stt <= set(runner3.allowed_types())


@pytest.mark.parametrize("transition", ["lease", "requeue"])
async def test_phase3_job_transitions_advance_updated_at_when_the_clock_goes_back(ctx3: AppContext, transition: str) -> None:
    """Phase 3 の lease と差し戻しも、時計が戻っても updated_at を進める（Phase 2 §8。画面は古い行を捨てる）。"""
    # Arrange: 前の遷移は、時計が 1 時間進んでいたときに書かれた
    before = now_ms() + 3_600_000
    async with ctx3.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('j','m','merge_transcript',?,1,?)",
                     ("pending" if transition == "lease" else "processing", before))
        # Act
        if transition == "lease":
            assert repo_phase3.lease_job_fair(conn, "w", ["merge_transcript"], now_ms()) is not None
        else:
            assert repo_phase3.requeue_running_job(conn, "m", "merge_transcript")
        # Assert
        assert repo.get_job(conn, "j").updated_at == before + 1


async def test_live_stt_overlap_follows_the_model_it_will_load(ctx3: AppContext, runner3: JobRunner) -> None:
    """ライブ STT も、選定中のモデルではなく実際に読むモデルで、要約と重ねてよいかを決める（§9。Phase 2 §13 `selection.may_overlap`）。"""
    # Arrange: 6 GiB の GPU。選定（small）だけを見れば 8B 級（5 GiB）と重ねられる。会議は large-v3（3 GiB）に決まっている
    gib = 1024 ** 3
    ctx3.hardware = Hardware(gpu=GpuInfo(True, "test-gpu", 6 * gib, "cuda"), cpu_cores=8, total_memory_bytes=32 * gib, free_disk_bytes=gib)
    ctx3.models.tier, ctx3.models.llm, ctx3.models.allow_concurrent_stt_and_llm = "gpu_medium", "llama3.1:8b", True
    async with ctx3.db.write() as conn:
        for mid, status, model in (("m-live", "recording", "large-v3"), ("m-llm", "summarizing", None)):
            conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                         "VALUES (?,'t',?,0,16000,1,?,1,1)", (mid, status, model))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('live','m-live','live_transcribe_chunk','pending',1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m-llm','synthesize_minutes','processing',1,1)")
    # Act / Assert
    assert not {"live_transcribe_chunk", "transcribe_chunk"} & set(runner3.allowed_types())
    async with ctx3.db.write() as conn:
        repo.update_meeting(conn, "m-live", stt_model_used="small")
    assert "live_transcribe_chunk" in runner3.allowed_types()


@pytest.mark.parametrize("running", ["none", "live", "handler"])
async def test_idle_workers_are_released_only_when_no_stt_is_running(ctx3: AppContext, monkeypatch: pytest.MonkeyPatch, running: str) -> None:
    """重ねない要約の前に待機中のワーカーを手放す（§9。Phase 2 §13）。ライブ STT と、行が消えた旧い試行の推論が走っている間は止めない。"""
    # Arrange
    ctx3.models.allow_concurrent_stt_and_llm = False
    async with ctx3.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m','synthesize_minutes','pending',1,1)")
        if running == "live":
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('live','m','live_transcribe_chunk','processing',1,1)")
    if running == "handler":
        ctx3.stt_in_flight = 1
    events: list[str] = []
    monkeypatch.setattr(ctx3.stt, "release_models", lambda: events.append("release"), raising=False)

    async def summarize(_ctx: AppContext, _job: Job) -> str | None:
        events.append("summary")
        return None
    runner = JobRunner(ctx3, {"synthesize_minutes": summarize})
    monkeypatch.setattr(runner, "allowed_types", lambda: ["synthesize_minutes"])
    # Act
    assert await runner.run_once()
    # Assert
    assert events == (["release", "summary"] if running == "none" else ["summary"])


def _six_gib_gpu(ctx3: AppContext) -> None:
    """6 GiB の GPU。small（0.5 GiB）と 8B 級（5 GiB）は重ねられ、13B 級（8 GiB）と large-v3（3 GiB）は載らない。"""
    gib = 1024 ** 3
    ctx3.hardware = Hardware(gpu=GpuInfo(True, "test-gpu", 6 * gib, "cuda"), cpu_cores=8, total_memory_bytes=32 * gib, free_disk_bytes=gib)
    ctx3.models.tier, ctx3.models.llm, ctx3.models.allow_concurrent_stt_and_llm = "gpu_medium", "llama3.1:8b", True


@pytest.mark.parametrize("running", ["live", "handler", "diarize", "abandoned"])
async def test_summary_waits_for_live_stt_and_diarization_when_its_llm_grows(ctx3: AppContext, llm_provider: FakeSummaryProvider, running: str) -> None:
    """要約が始めるときに選び直した LLM が載らなければ、ライブ STT・行が消えた試行・話者分離が走っている間は推論を始めない（Phase 2 §20 `_make_room_for_summary`）。
    時間切れで見放した分離のスレッドだけなら待たない（§9。待つと、固まったスレッドが要約まで止める）。"""
    # Arrange: lease の判定は 8B 級。始めるときに 13B 級になる
    _six_gib_gpu(ctx3)
    llm_provider.models = ["llama2:13b"]
    ctx3.settings = ctx3.settings.with_overrides({"llm_model": "llama2:13b"})
    async with ctx3.db.write() as conn:
        for mid in ("m", "m-other"):
            conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,transcript_version,created_at,updated_at) "
                         "VALUES (?,'t','transcribed',0,16000,1,1,1,1)", (mid,))
        assert repo.insert_job(conn, "m", "synthesize_minutes") is not None
        job = repo_phase3.lease_job_fair(conn, "w", ["synthesize_minutes"], now_ms())
        if running in ("live", "diarize"):
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('gpu','m-other',?,'processing',1,1)",
                         ("live_transcribe_chunk" if running == "live" else "diarize_meeting",))
    assert job is not None
    if running == "handler":
        ctx3.stt_in_flight = 1
    if running == "abandoned":
        await ctx3.diarize_slots.acquire()
        ctx3.diarize_abandoned = 1
    # Act
    await handlers.handle_summary(ctx3, job)
    # Assert
    waits = running != "abandoned"
    with ctx3.db.read() as conn:
        after = repo.get_job(conn, job.id)
    assert (len(llm_provider.requests), after.status, after.attempts) == ((0, "pending", 0) if waits else (1, "completed", 1))
    assert ctx3.llm_in_flight == []


@pytest.mark.parametrize("live_stt", [True, False], ids=["live", "final"])
async def test_stt_whose_model_grew_waits_for_the_running_summary(client3: httpx.AsyncClient, ctx3: AppContext, stt_provider: FakeSTTProvider, live_stt: bool) -> None:
    """ライブ STT も確定の STT も、始めるときのモデルが実行中の要約と一緒に載らなければ、推論を始めずに待機へ戻す（Phase 2 §20 handle_transcribe）。"""
    # Arrange
    _six_gib_gpu(ctx3)
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(1))
    job_type: JobType = "live_transcribe_chunk" if live_stt else "transcribe_chunk"
    async with ctx3.db.write() as conn:
        [chunk] = repo.list_chunks(conn, "m-1")
        conn.execute("DELETE FROM processing_jobs")
        assert repo.insert_job(conn, "m-1", job_type, chunk_id=chunk.id, model_name="large-v3") is not None
        job = repo_phase3.lease_job_fair(conn, "w", [job_type], now_ms())
    assert job is not None
    ctx3.summary_in_flight = 1
    # Act
    assert await (handlers.handle_live_transcribe if live_stt else handlers.handle_transcribe)(ctx3, job) is None
    # Assert
    with ctx3.db.read() as conn:
        after = repo.get_job(conn, job.id)
    assert stt_provider.calls == [] and (after.status, after.attempts) == ("pending", 0)


async def test_live_job_follows_a_downgrade_made_while_it_ran(ctx3: AppContext) -> None:
    """ライブ STT のジョブも、実行中に会議のモデルが落とされたら、次の実行は落とした後のモデルで走る（§9 `_follow_downgrade`。Phase 2 §13）。"""
    # Arrange: small で作られたライブのジョブが lease 切れで待機に戻った。その間に会議のモデルは base に落ちている
    async with ctx3.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                     "VALUES ('m-live','t','recording',0,16000,1,'base',1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,model_name,created_at,updated_at) "
                     "VALUES ('live','m-live','live_transcribe_chunk','pending','small',1,1)")
    seen: list[str | None] = []

    async def record(_ctx: AppContext, job: Job) -> str | None:
        seen.append(job.model_name)
        return None
    # Act
    assert await JobRunner(ctx3, {"live_transcribe_chunk": record}).run_once()
    # Assert
    with ctx3.db.read() as conn:
        assert seen == ["base"] and repo.get_job(conn, "live").model_name == "base"


async def test_live_job_created_on_put_and_reused_after_finalize(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                stt_provider: FakeSTTProvider) -> None:
    await create_meeting(client3)
    detail = (await client3.get("/v1/meetings/m-1")).json()
    assert detail["liveSttEnabled"] is False and detail["liveState"] == "DISABLED"      # settings 既定は off
    r = await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    assert r.json() == {"meetingId": "m-1", "liveSttEnabled": True, "allowed": True}
    assert (await client3.get("/v1/meetings/m-1")).json()["liveState"] == "STARTING"

    received: list[dict] = []

    async def collect() -> None:
        async for ev in ctx3.events.subscribe("m-1"):
            if ev.get("type") == "live_segment":
                received.append(ev)
                if len(received) >= 6:
                    break

    t = asyncio.create_task(collect())
    await asyncio.sleep(0)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    with ctx3.db.read() as conn:
        assert repo.count_jobs(conn, "m-1", "live_transcribe_chunk", ["pending"]) == 1
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 0             # Live は VAD を掛けない
    assert (await client3.get("/v1/meetings/m-1")).json()["liveState"] == "RUNNING"
    assert await runner3.run_until_idle() == 1
    await asyncio.wait_for(t, 5)
    assert len(received) == 6 and received[0]["segment"]["startMs"] == 0
    live_view = (await client3.get("/v1/meetings/m-1/live", params={"since": 0})).json()
    assert len(live_view["segments"]) == 6 and live_view["liveState"] == "RUNNING"
    # since は境界を含むので、cursor を渡すと境界ミリ秒の分だけが再送される（新規は増えない）。
    # 排他境界にすると、この 1 ミリ秒に後から追記されたセグメントが永久に取り出せなくなる
    replay = (await client3.get("/v1/meetings/m-1/live", params={"since": live_view["cursor"]})).json()
    assert all(s["createdAt"] == live_view["cursor"] for s in replay["segments"])
    assert {s["id"] for s in replay["segments"]} <= {s["id"] for s in live_view["segments"]}
    with ctx3.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "pending"    # 確定パイプラインには触らない

    calls_before = len(stt_provider.calls)
    await finalize(client3, "m-1", mic=1)
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert m.status == "completed" and len(segs) == 6
    assert len(stt_provider.calls) == calls_before                                     # Live 結果を再利用し STT を呼ばない
    assert (await client3.get("/v1/meetings/m-1")).json()["liveState"] == "STOPPED"     # recording 終了


async def test_committed_live_reuse_is_not_recovered_as_a_failed_job(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """Live の結果の再利用も、Chunk の完了と同じトランザクションでジョブを completed にする。コミット後に最後の試行の lease が切れても、
    failed のジョブが merge を止めない（撮り直しの経路は Phase 2 の test_committed_transcribe_is_not_recovered_and_does_not_block_the_merge）。"""
    # Arrange: Live の結果がある Chunk を確定し、transcribe のジョブを、再利用のコミットの直後に落とす
    await create_meeting(client3)
    await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await runner3.run_until_idle()
    await finalize(client3, "m-1", mic=1)
    assert await runner3.run_once() is True        # vad
    async with ctx3.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx3, job)
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))
    # Act / Assert
    assert await sweep_once(ctx3.db, ctx3.events) == 0
    with ctx3.db.read() as conn:
        after = repo.get_job(conn, job.id)
    assert after is not None and after.status == "completed"


async def test_rerun_after_live_reuse_transcribes_again(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                        stt_provider: FakeSTTProvider) -> None:
    """STT の再実行が残した前の行（merge 済み）は Live の結果として再利用せず、STT をやり直す（§21 handle_transcribe）。"""
    # Arrange: Live の結果を再利用して merge まで終えた会議
    await create_meeting(client3)
    await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await runner3.run_until_idle()
    await finalize(client3, "m-1", mic=1)
    await runner3.run_until_idle()
    calls_before = len(stt_provider.calls)
    # Act
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner3.run_until_idle()
    # Assert: STT を呼び直し、版が上がる（前の行と混ざらない）
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1")
    assert len(stt_provider.calls) == calls_before + 1
    assert m.status == "completed" and m.transcript_version == 2
    assert len(segs) == 6 and all(s.merged_version == 2 for s in segs)


async def test_rerun_before_merge_does_not_reuse_live_rows(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                           stt_provider: FakeSTTProvider) -> None:
    """merge 前の再実行は、まだ merge を通っていない Live の行も捨てて STT をやり直す（§8 request_rerun_stt・§21 handle_transcribe）。"""
    # Arrange: Live の結果がある Chunk を確定し、merge の前に別のモデルで再実行する
    await create_meeting(client3)
    await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await runner3.run_until_idle()
    await finalize(client3, "m-1", mic=1)
    with ctx3.db.read() as conn:
        live_rows = repo.list_segments(conn, "m-1")
    assert live_rows and all(s.merge_reason is None for s in live_rows)
    calls_before = len(stt_provider.calls)
    # Act
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    await runner3.run_until_idle()
    # Assert: 選んだモデルで STT を呼び直し、Live の行は版に入らない
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1")
    assert len(stt_provider.calls) == calls_before + 1
    assert m.status == "completed" and m.transcript_version == 1
    assert segs and all(s.text.startswith("base-") and s.merged_version == 1 for s in segs)


async def test_failed_chunk_with_only_unmerged_live_rows_is_a_gap(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """merge を通っていない Live の行（merge_reason が無い）はどの版にも載らないので、STT に失敗した Chunk の gap を隠さない（§18 render_lines）。"""
    # Arrange: Live の行だけがある Chunk を、確定の STT に失敗した状態にする
    await create_meeting(client3)
    await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        repo.update_chunk(conn, chunk.id, stt_status="failed")
    # Act
    with ctx3.db.read() as conn:
        assert repo.list_segments(conn, "m-1") and all(s.merge_reason is None for s in repo.list_segments(conn, "m-1"))
        lines, gaps = render_lines(conn, "m-1", 0)
    # Assert: 行を出さず、その区間を gap として返す
    assert lines == []
    assert [(g.source, g.start_ms, g.end_ms) for g in gaps] == [("mic", chunk.start_offset_ms, chunk.end_offset_ms)]


async def test_live_state_degrades_with_lag(client3: httpx.AsyncClient, ctx3: AppContext) -> None:
    await create_meeting(client3)
    await client3.put("/v1/meetings/m-1/live", json={"enabled": True})
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        now = now_ms()
        assert live.compute_live_state(conn, ctx3, m, now) == "RUNNING"
        assert live.compute_live_state(conn, ctx3, m, now + 120_000) == "DEGRADED"
        assert live.compute_live_state(conn, ctx3, m, now + 400_000) == "STOPPED"


async def test_live_disabled_on_small_tier_by_default(client: httpx.AsyncClient, ctx: AppContext) -> None:
    ctx.settings = ctx.settings.with_overrides({"live_stt_enabled": True})
    await create_meeting(client)
    assert (await client.get("/v1/meetings/m-1")).json()["liveSttEnabled"] is False    # cpu_only は既定 off（§2.1）
    r = await client.put("/v1/settings", json={"liveSttEnabled": True})
    assert r.json()["warnings"]
```

## 23.4 話者分離とエコー

```python
# tests/test_diarization.py
from __future__ import annotations

import asyncio
import hashlib
import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from minutes_local.config import Thresholds
from minutes_local.db import repo, repo_phase3
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job, Segment
from minutes_local.diarization.fake_provider import FakeDiarizationProvider
from minutes_local.diarization.provider import MAX_TIMELINE_MS, DiarizationRequest, DiarizationResult, SpeakerTurn, assemble_timeline
from minutes_local.diarization.pyannote_provider import PyannoteDiarizationProvider
from minutes_local.storage.files import parse_wav_header
from minutes_local.jobs.context import AppContext
from minutes_local.jobs import handlers as handlers_module, pipeline
from minutes_local.jobs.handlers import _align_labels, handle_diarize, handle_vad
from minutes_local.jobs.pipeline import on_diarize_finished, request_rerun_stt
from minutes_local.jobs.retry import InvalidAudioError, JobTimeoutError, ModelMissingError
from minutes_local.jobs.runner import JobRunner
from minutes_local.jobs.sweeper import sweep_once
from minutes_local.merge.echo import detect_echo
from minutes_local.merge.merger import format_for_llm, render_lines, run_merge
from minutes_local.merge.normalize import normalize
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.provider import STTRequest, STTSegment
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


def _text_by_pcm(req: STTRequest) -> list[STTSegment]:
    """mic と system で異なるテキストを返す。同一テキストはエコー（§2.2）として除外されるため。"""
    tag = hashlib.md5(req.pcm[-64000:]).hexdigest()[:6]
    step = 5 * 16000 * 2
    return [STTSegment(start / 32000, min(start + step, len(req.pcm)) / 32000, f"{tag}-seg{i}", -0.2, 0.05)
            for i, start in enumerate(range(0, len(req.pcm), step))]


async def _two_source_meeting(client3: httpx.AsyncClient, stt_provider: FakeSTTProvider | None = None) -> None:
    if stt_provider is not None:
        stt_provider.script = _text_by_pcm
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30), source="mic")
        await put_chunk(client3, "m-1", seq, sine_pcm(30, freq=660), source="system")
    assert (await finalize(client3, "m-1", mic=2, system=2)).status_code == 200


async def test_diarize_assigns_labels_and_names_are_user_assigned(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                  diarization_provider: FakeDiarizationProvider, stt_provider: FakeSTTProvider) -> None:
    await _two_source_meeting(client3, stt_provider)
    n = await runner3.run_until_idle()
    assert n == 4 + 4 + 1 + 1 + 1                                                     # vad×4, stt×4, diarize, merge, summary
    with ctx3.db.read() as conn:
        segs = repo.list_segments(conn, "m-1", merged_version=1)
        assert {s.speaker_id for s in segs if s.source == "mic"} == {"S1"}
        assert {s.speaker_id for s in segs if s.source == "system"} == {"S2", "S3"}
        assert all(s.speaker_confidence == 0.9 for s in segs)
    assert len(diarization_provider.calls) == 1 and set(diarization_provider.calls[0].pcm_by_source) == {"mic", "system"}
    detail = (await client3.get("/v1/meetings/m-1")).json()
    assert detail["diarized"] is True and [s["label"] for s in detail["speakers"]] == ["S1", "S2", "S3"]
    assert all(s["name"] is None for s in detail["speakers"])                          # 名前は AI が付けない（Invariant 9）

    r = await client3.put("/v1/meetings/m-1/speakers", json={"speakers": [{"label": "S1", "name": "田中"}]})
    assert r.json()["speakers"][0] == {"label": "S1", "name": "田中"}
    tr = (await client3.get("/v1/meetings/m-1/transcript")).json()
    mic_seg = next(s for s in tr["segments"] if s["source"] == "mic")
    assert mic_seg["speakerId"] == "S1" and mic_seg["speakerName"] == "田中"
    with ctx3.db.read() as conn:
        lines, gaps = render_lines(conn, "m-1", 1)
    text = format_for_llm(lines, gaps)
    assert "[mic] [S1:田中] [seg:" in text and "[system] [S2] [seg:" in text


async def test_transcribe_retry_after_diarize_keeps_speakers(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                             diarization_provider: FakeDiarizationProvider, stt_provider: FakeSTTProvider) -> None:
    # Arrange: 話者分離と merge まで終えた後、completed の Chunk の transcribe ジョブを再試行に戻す（コミット後の lease 切れの回収と同じ）
    await _two_source_meeting(client3, stt_provider)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        job = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk")
        conn.execute("UPDATE processing_jobs SET status = 'pending', attempts = 0, next_run_at = 0 WHERE id = ?", (job.id,))
    # Act
    await runner3.run_until_idle()
    # Assert: 分離は再実行せず、作り直した transcript でも差し替えた segments が元の話者を持つ
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=m.transcript_version)
    assert m.transcript_version == 2 and len(diarization_provider.calls) == 1
    assert {s.speaker_id for s in segs if s.source == "mic"} == {"S1"}
    assert {s.speaker_id for s in segs if s.source == "system"} == {"S2", "S3"}


async def test_rerun_keeps_speaker_names_and_carries_speakers(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                              diarization_provider: FakeDiarizationProvider,
                                                              stt_provider: FakeSTTProvider) -> None:
    """STT の再実行は利用者が付けた話者の名前を消さず、新しい segments は前の話者を引き継ぐ（§8 request_rerun_stt）。"""
    # Arrange: 分離と merge まで終え、S1 に名前を付ける
    await _two_source_meeting(client3, stt_provider)
    await runner3.run_until_idle()
    await client3.put("/v1/meetings/m-1/speakers", json={"speakers": [{"label": "S1", "name": "田中"}]})
    # Act
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    during = (await client3.get("/v1/meetings/m-1/transcript")).json()
    await runner3.run_until_idle()
    # Assert: やり直しの間も後も、mic の行は S1（田中）のまま
    assert during["transcriptVersion"] == 1 and during["segments"]
    tr = (await client3.get("/v1/meetings/m-1/transcript")).json()
    assert tr["transcriptVersion"] == 2
    mic = [s for s in tr["segments"] if s["source"] == "mic"]
    system = [s for s in tr["segments"] if s["source"] == "system"]
    assert mic and all(s["speakerId"] == "S1" and s["speakerName"] == "田中" for s in mic)
    assert system and {s["speakerId"] for s in system} == {"S2", "S3"}


async def test_diarize_without_labelled_segments_does_not_reuse_saved_labels(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                             runner3: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """話者の付いた segments が無くても、meeting_speakers にあるラベルは新しい話者に使わない（保存済みの名前を別の話者に付けない）。"""
    # Arrange: 分離の前に S1 に名前が保存されている（PUT /speakers はどのラベルも受け付ける）
    await _two_source_meeting(client3, stt_provider)
    await client3.put("/v1/meetings/m-1/speakers", json={"speakers": [{"label": "S1", "name": "田中"}]})
    # Act
    await runner3.run_until_idle()
    # Assert: 分離のラベル（S1〜S3）は保存済みの S1 を避けて振り直し、田中の名前はどの segments にも付かない
    with ctx3.db.read() as conn:
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert {s.speaker_id for s in segs if s.source == "mic"} == {"S2"}
    assert {s.speaker_id for s in segs if s.source == "system"} == {"S3", "S4"}


async def test_diarize_failure_does_not_block_merge(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                    diarization_provider: FakeDiarizationProvider) -> None:
    await _two_source_meeting(client3)
    diarization_provider.fail_with = InvalidAudioError("bad audio")
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
        jobs = {j.job_type: j.status for j in repo.list_jobs(conn, "m-1") if j.job_type in ("diarize_meeting", "merge_transcript")}
    assert m.status == "completed" and all(s.speaker_id is None for s in segs)
    assert jobs == {"diarize_meeting": "failed", "merge_transcript": "completed"}


async def test_diarize_rejects_too_long_timeline_before_reading_pcm(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                    diarization_provider: FakeDiarizationProvider,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """1 source のタイムラインが上限を超える会議は、Chunk の PCM を読む前に話者分離なしにする（§9 の表）。"""
    # Arrange: mic の 2 つ目の Chunk の時刻を上限の先へずらす（開始時刻の壊れた Chunk）
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE audio_chunks SET start_offset_ms = start_offset_ms + ?, end_offset_ms = end_offset_ms + ? "
                     "WHERE meeting_id = 'm-1' AND source = 'mic' AND sequence_no = 1", (MAX_TIMELINE_MS, MAX_TIMELINE_MS))
    reads_in_diarize: list[str] = []
    in_diarize = False
    real_read = handlers_module.read_chunk_pcm

    def spy(c: AppContext, chunk: Any, max_samples: int | None = None) -> bytes:
        if in_diarize:
            reads_in_diarize.append(chunk.id)
        return real_read(c, chunk, max_samples)

    real_diarize = runner3.handlers["diarize_meeting"]

    async def diarize_flagged(c: AppContext, job: Any) -> str | None:
        nonlocal in_diarize
        in_diarize = True
        try:
            return await real_diarize(c, job)
        finally:
            in_diarize = False

    monkeypatch.setattr(handlers_module, "read_chunk_pcm", spy)
    monkeypatch.setitem(runner3.handlers, "diarize_meeting", diarize_flagged)   # HANDLERS は共有なのでテストの後に戻す
    # Act
    await runner3.run_until_idle()
    # Assert: PCM を 1 件も読まず、Provider も呼ばずに失敗し、merge は進む
    with ctx3.db.read() as conn:
        jobs = {j.job_type: j for j in repo.list_jobs(conn, "m-1") if j.job_type in ("diarize_meeting", "merge_transcript")}
    assert reads_in_diarize == [] and diarization_provider.calls == []
    assert jobs["diarize_meeting"].status == "failed" and jobs["diarize_meeting"].error_class == "INVALID_AUDIO"
    assert jobs["merge_transcript"].status == "completed"


async def test_diarize_reads_chunk_pcm_off_the_event_loop(client3: httpx.AsyncClient, runner3: JobRunner,
                                                         diarization_provider: FakeDiarizationProvider,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """話者分離の Chunk の読み込みと復号は、イベントループではなくワーカースレッドで行う（§21 handle_diarize）。"""
    # Arrange: 分離のハンドラの中の read_chunk_pcm が、イベントループの上で呼ばれたかを記録する
    await _two_source_meeting(client3)
    on_loop: list[bool] = []
    in_diarize = False
    real_read = handlers_module.read_chunk_pcm

    def spy(c: AppContext, chunk: Any, max_samples: int | None = None) -> bytes:
        if in_diarize:
            try:
                asyncio.get_running_loop()
                on_loop.append(True)
            except RuntimeError:
                on_loop.append(False)
        return real_read(c, chunk, max_samples)

    real_diarize = runner3.handlers["diarize_meeting"]

    async def diarize_flagged(c: AppContext, job: Any) -> str | None:
        nonlocal in_diarize
        in_diarize = True
        try:
            return await real_diarize(c, job)
        finally:
            in_diarize = False

    monkeypatch.setattr(handlers_module, "read_chunk_pcm", spy)
    monkeypatch.setitem(runner3.handlers, "diarize_meeting", diarize_flagged)   # HANDLERS は共有なのでテストの後に戻す
    # Act
    await runner3.run_until_idle()
    # Assert: 4 Chunk をすべてイベントループの外で読み、分離も 1 回走った
    assert on_loop == [False] * 4
    assert len(diarization_provider.calls) == 1


async def test_diarize_reads_each_chunk_within_remaining_timeline_budget(client3: httpx.AsyncClient, runner3: JobRunner,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """分離は Chunk ごとに、その source の残りの上限（サンプル数）を read_chunk_pcm に渡す。上限全体を毎回渡すと、
    長く復号される Chunk 1 つで上限分の PCM を確保しうる（§11 _load_and_diarize。読んだ後の検査は二重の守りとして残す）。"""
    # Arrange: 分離の中の読み取りに渡した上限を source ごとに記録する
    await _two_source_meeting(client3)
    budgets: dict[str, list[int | None]] = {}
    in_diarize = False
    real_read = handlers_module.read_chunk_pcm

    def spy(c: AppContext, chunk: Any, max_samples: int | None = None) -> bytes:
        if in_diarize:
            budgets.setdefault(chunk.source, []).append(max_samples)
        return real_read(c, chunk, max_samples)

    real_diarize = runner3.handlers["diarize_meeting"]

    async def diarize_flagged(c: AppContext, job: Any) -> str | None:
        nonlocal in_diarize
        in_diarize = True
        try:
            return await real_diarize(c, job)
        finally:
            in_diarize = False

    monkeypatch.setattr(handlers_module, "read_chunk_pcm", spy)
    monkeypatch.setitem(runner3.handlers, "diarize_meeting", diarize_flagged)
    # Act
    await runner3.run_until_idle()
    # Assert: 1 つ目は上限全体、2 つ目は 1 つ目（30 秒 = 480000 サンプル）を引いた残り
    full = MAX_TIMELINE_MS * 16
    assert budgets == {"mic": [full, full - 480000], "system": [full, full - 480000]}


async def test_diarize_skips_chunk_that_raises_oserror(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                       diarization_provider: FakeDiarizationProvider,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """分離の中で Chunk の読み取りが OSError（権限・I/O エラー）になっても、その Chunk を飛ばし、読める Chunk で分離を続ける（壊れた Chunk と同じ）。"""
    # Arrange: 分離の中の読み取りだけ、mic の 1 つ目の Chunk で OSError を投げる
    await _two_source_meeting(client3)
    in_diarize = False
    real_read = handlers_module.read_chunk_pcm

    def failing(c: AppContext, chunk: Any, max_samples: int | None = None) -> bytes:
        if in_diarize and chunk.source == "mic" and chunk.sequence_no == 0:
            raise PermissionError("denied")
        return real_read(c, chunk, max_samples)

    real_diarize = runner3.handlers["diarize_meeting"]

    async def diarize_flagged(c: AppContext, job: Any) -> str | None:
        nonlocal in_diarize
        in_diarize = True
        try:
            return await real_diarize(c, job)
        finally:
            in_diarize = False

    monkeypatch.setattr(handlers_module, "read_chunk_pcm", failing)
    monkeypatch.setitem(runner3.handlers, "diarize_meeting", diarize_flagged)
    # Act
    await runner3.run_until_idle()
    # Assert: 分離は完了し、読めた Chunk（mic 1 つ・system 2 つ）だけを渡した
    with ctx3.db.read() as conn:
        status = next(j.status for j in repo.list_jobs(conn, "m-1") if j.job_type == "diarize_meeting")
    assert status == "completed"
    assert len(diarization_provider.calls) == 1
    assert {s: len(v) for s, v in diarization_provider.calls[0].pcm_by_source.items()} == {"mic": 1, "system": 2}


async def test_diarize_model_missing_does_not_wait(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                  diarization_provider: FakeDiarizationProvider) -> None:
    await _two_source_meeting(client3)
    diarization_provider.fail_with = ModelMissingError("no model")
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"                      # 無期限 retry で止まらない（§9）


def _seg(i: str, source: str, chunk: str, s: int, e: int, text: str, index: int = 0) -> Segment:
    return Segment(id=i, meeting_id="m", chunk_id=chunk, source=source, segment_index=index, start_ms=s, end_ms=e, text=text,
                   normalized_text=normalize(text), confidence=0.5, created_at=0)


async def test_echo_from_system_is_dropped_on_mic(ctx3: AppContext) -> None:
    from minutes_local.db.models import AudioChunk, Meeting
    t = now_ms()
    async with ctx3.db.write() as conn:
        repo.insert_meeting(conn, Meeting(id="m", title="t", status="transcribing", session_start_epoch_ms=0, native_sample_rate=16000,
                                          consent_confirmed_at=1, created_at=t, updated_at=t))
        for cid, src in (("c-mic", "mic"), ("c-sys", "system")):
            repo.upsert_chunk(conn, AudioChunk(id=cid, meeting_id="m", source=src, sequence_no=0, start_offset_ms=0, end_offset_ms=30000,
                                               duration_ms=30000, sample_count=480000, local_path="x", size_bytes=1, sha256="x", created_at=t))
        # insert_segments は lease を検証する（Phase 2 §8 の fencing）。テストでも実際に lease したジョブの名義で書く
        repo.insert_job(conn, "m", "transcribe_chunk", chunk_id="c-mic")
        job = repo.lease_job(conn, "w-test", ["transcribe_chunk"], now_ms())
        assert job is not None
        written = repo.insert_segments(conn, [
            _seg("s1", "system", "c-sys", 1000, 4000, "来週までに対応します"),
            _seg("m1", "mic", "c-mic", 1200, 4100, "来週までに対応します。"),   # エコー
            _seg("m2", "mic", "c-mic", 5000, 8000, "了解しました", index=1),    # 本人の発話
        ], job_id=job.id, owner="w-test", attempts=job.attempts)
        assert written == 3
        report = run_merge(conn, "m", Thresholds())
        rows = {r["id"]: (r["merged_version"], r["merge_reason"]) for r in conn.execute("SELECT id, merged_version, merge_reason FROM transcript_segments").fetchall()}
    assert report.echo == 1 and report.kept == 2
    assert rows["m1"] == (None, "echo_of:s1") and rows["m2"] == (1, "kept") and rows["s1"] == (1, "kept")


def test_english_echo_is_compared_by_words() -> None:
    """英語のエコーも単語単位の類似度で見つける（Phase 2 §18.2 `similarity`）。空白の無い normalized_text では 1 語になり、1 語違うだけで 0 になる。"""
    # Arrange: 8 語のうち 1 語だけ聞き違えたエコー
    system = [_seg("s1", "system", "c-sys", 1000, 4000, "We should ship the new release on Friday.")]
    mic = [_seg("m1", "mic", "c-mic", 1200, 4100, "We should ship this new release on Friday")]
    # Act / Assert
    assert detect_echo(mic, system, overlap_ratio=0.5, text_similarity=0.8) == {"m1": "s1"}


# ---- 実 Provider の時刻の組み立て（pyannote 本体なしで確かめる。§12） ----

class _FakeTurn:
    def __init__(self, start: float, end: float) -> None:
        self.start, self.end = start, end


class _FakeAnnotation:
    def __init__(self, tracks: list[tuple[float, float, str]]) -> None:
        self.tracks = tracks

    def itertracks(self, yield_label: bool = False) -> Iterator[tuple[_FakeTurn, None, str]]:
        for start, end, speaker in self.tracks:
            yield _FakeTurn(start, end), None, speaker


class _FakePipeline:
    """pyannote の Pipeline の代わり。渡された WAV の場所・長さと引数を記録し、決めた区間（秒）を返す。"""

    def __init__(self, tracks: list[tuple[float, float, str]]) -> None:
        self.tracks = tracks
        self.calls: list[tuple[Path, int, dict[str, Any]]] = []

    def __call__(self, path: str, **kwargs: Any) -> _FakeAnnotation:
        self.calls.append((Path(path), parse_wav_header(Path(path).read_bytes()).sample_count, kwargs))
        return _FakeAnnotation(self.tracks)


def test_assemble_timeline_pads_gaps_with_silence() -> None:
    """Chunk を絶対時刻の位置に置く。渡されなかった区間（無音で STT を省いた Chunk・欠損）は無音で埋め、後ろの時刻をずらさない。"""
    # Arrange: 1 秒の Chunk が 2 秒目と 5 秒目にある（順不同で渡す）
    one = b"\x01\x00" * 16000
    # Act
    base_ms, pcm = assemble_timeline([(5000, one), (2000, one)])
    # Assert: 2〜3 秒が音声、3〜5 秒が無音、5〜6 秒が音声
    assert base_ms == 2000 and len(pcm) == 4 * 32000
    assert pcm[:32000] == one and pcm[32000:96000] == b"\x00" * 64000 and pcm[96000:] == one
    assert assemble_timeline([]) == (0, b"")


def test_assemble_timeline_rejects_too_long_timeline_before_allocating() -> None:
    """開始時刻が離れた Chunk があっても、間を埋めるための確保をせず、再試行しない失敗にする。"""
    # Arrange: 1 秒の Chunk が 0 秒目と、上限を 1 ms 超える位置にある。上限ちょうどまでは組み立てる
    one = b"\x01\x00" * 16000
    # Act / Assert
    with pytest.raises(InvalidAudioError):
        assemble_timeline([(0, one), (10_000, one)], max_ms=10_999)
    base_ms, pcm = assemble_timeline([(0, one), (10_000, one)], max_ms=11_000)
    assert base_ms == 0 and len(pcm) == 11_000 * 32


def test_pyannote_provider_keeps_absolute_time_across_skipped_chunk(tmp_path: Path) -> None:
    """無音で STT を省いた Chunk があっても、後ろの Chunk の話者区間が会議の時刻からずれない。"""
    # Arrange: 0〜30 秒と 60〜90 秒の Chunk（30〜60 秒は渡されない）。Pipeline は 60〜90 秒に 2 人目を返す
    pipeline = _FakePipeline([(0.0, 30.0, "SPEAKER_00"), (60.0, 90.0, "SPEAKER_01")])
    provider = PyannoteDiarizationProvider(pipeline=pipeline)
    chunk = sine_pcm(30)
    req = DiarizationRequest(meeting_id="m", pcm_by_source={"mic": [(0, chunk), (60000, chunk)]}, models_dir=str(tmp_path / "models"),
                             work_dir=str(tmp_path / "tmp"), max_speakers=4)
    # Act
    result = provider.diarize(req)
    # Assert: Pipeline には 90 秒の連続した音声が渡り、区間は絶対時刻のまま返る
    path, samples, kwargs = pipeline.calls[0]
    assert samples == 90 * 16000
    assert [(t.start_ms, t.end_ms, t.label) for t in result.turns] == [(0, 30000, "S1"), (60000, 90000, "S2")]
    assert kwargs == {"max_speakers": 4}                                              # 上限であって、人数の指定（num_speakers）ではない
    assert path.parent == tmp_path / "tmp" and not path.exists()                      # 音声はデータディレクトリの中に置き、終わったら消す


async def test_speaker_after_silent_chunk_is_not_shifted(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """無音 Chunk を挟んだ会議でも、後ろの Chunk のセグメントに正しい話者が付く（実 Provider の経路を Pipeline だけ差し替えて通す）。"""
    # Arrange: 音声・無音・音声の 3 Chunk。0〜30 秒が A、60〜90 秒が B
    pipeline = _FakePipeline([(0.0, 30.0, "A"), (60.0, 90.0, "B")])
    ctx3.diarization = PyannoteDiarizationProvider(pipeline=pipeline)
    await create_meeting(client3)
    for seq, pcm in enumerate([sine_pcm(30), silence_pcm(30), sine_pcm(30)]):
        await put_chunk(client3, "m-1", seq, pcm)
    await finalize(client3, "m-1", mic=3)
    # Act
    await runner3.run_until_idle()
    # Assert
    with ctx3.db.read() as conn:
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert {s.speaker_id for s in segs if s.start_ms < 30000} == {"S1"}
    assert {s.speaker_id for s in segs if s.start_ms >= 60000} == {"S2"}
    assert pipeline.calls[0][0].parent == ctx3.settings.data_dir / "tmp"


async def test_manual_transcribe_of_skipped_chunk_gets_speakers_without_relabeling(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                                   runner3: JobRunner) -> None:
    """無音と判定した Chunk を手動 STT すると、分離を作り直して拾い直した segments に話者を付ける。前の話者・ラベルの名前は変えない。"""
    # Arrange: 0〜30 秒が A、60〜90 秒が B。中央の Chunk は小さな声で、サーバー VAD が無音と判定する（false negative）
    pipeline = _FakePipeline([(0.0, 30.0, "A"), (60.0, 90.0, "B")])
    ctx3.diarization = PyannoteDiarizationProvider(pipeline=pipeline)
    ctx3.vad = FakeVADProvider(rms_threshold=0.1)
    await create_meeting(client3)
    for seq, pcm in enumerate([sine_pcm(30), sine_pcm(30, amplitude=0.02), sine_pcm(30)]):
        await put_chunk(client3, "m-1", seq, pcm)
    await finalize(client3, "m-1", mic=3)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        skipped = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
        assert skipped is not None and skipped.stt_status == "skipped"
        repo_phase3.upsert_speaker(conn, "m-1", "S2", "佐藤")
        before = {(s.start_ms, s.speaker_id) for s in repo.list_segments(conn, "m-1", merged_version=1)}
    # 作り直した分離はラベルを振り直す：中央（拾い直した声）が 2 番目に現れるので、付け替えなければ S2（佐藤）になる
    pipeline.tracks = [(0.0, 30.0, "A"), (30.0, 60.0, "C"), (60.0, 90.0, "B")]
    # Act
    assert (await client3.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
    await runner3.run_until_idle()
    # Assert
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None and m.transcript_version == 2
        segs = repo.list_segments(conn, "m-1", merged_version=2)
        speakers = {sp.label: sp.name for sp in repo_phase3.list_speakers(conn, "m-1")}
    # 拾い直した Chunk の segments。隣の Chunk の前置き（重なり）の segment は前の話者のまま
    recovered = [s for s in segs if s.chunk_id == skipped.id]
    assert len(pipeline.calls) == 2 and recovered
    # 拾い直した声（30 秒以降）は前のラベルと重ならない新しいラベル。付け替えなければ S2（佐藤）になる。
    # 先頭の segment は前置きで 0〜30 秒の A と長く重なるので S1（§21 の割当の規則どおり）
    assert all(s.speaker_id is not None for s in recovered)
    assert {s.speaker_id for s in recovered if s.start_ms >= 30000} == {"S3"}
    assert {(s.start_ms, s.speaker_id) for s in segs if s not in recovered} == before   # 前の segments の話者は変えない
    assert speakers == {"S1": None, "S2": "佐藤", "S3": None}


def _labeled_segment(seg_id: str, start_ms: int, end_ms: int, speaker: str, source: str = "system") -> Segment:
    return Segment(id=seg_id, meeting_id="m-1", chunk_id="c-1", source=source, segment_index=0, start_ms=start_ms, end_ms=end_ms,
                   text="x", speaker_id=speaker, created_at=0)


def test_align_labels_maximizes_total_overlap_instead_of_taking_the_largest_pair_first() -> None:
    """作り直した分離のラベルは、重なりの合計が最大になる 1 対 1 の対応で前のラベルを継ぐ（最大の組を先に取る貪欲法ではない）。"""
    # Arrange: A は S1 と 10 秒、S2 と 9 秒重なる。B は S1 とだけ 8 秒重なる。
    # 貪欲法は A→S1 を取り、B は相手が無く新しいラベルになる（合計 10 秒）。最大は A→S2・B→S1（合計 17 秒）
    segments = [_labeled_segment("s1", 0, 18000, "S1"), _labeled_segment("s2", 20000, 29000, "S2")]
    turns = (SpeakerTurn("system", 0, 10000, "A", 1.0), SpeakerTurn("system", 20000, 29000, "A", 1.0),
             SpeakerTurn("system", 10000, 18000, "B", 1.0))
    # Act
    aligned = _align_labels(segments, turns, {"S1", "S2"})
    # Assert
    assert [t.label for t in aligned] == ["S2", "S2", "S1"]


def test_align_labels_handles_split_merged_and_unmatched_speakers() -> None:
    """分かれた話者は重なりの大きい方だけが前のラベルを継ぎ、まとまった話者は 1 つだけ継ぎ、相手の無いラベルは新しいラベルになる。"""
    # Arrange: mic の S1 は作り直しで A（6 秒）と B（4 秒）に分かれた。system の S2（5 秒）と S3（3 秒）は C にまとまった。
    # D は前のどのラベルとも重ならない
    segments = [_labeled_segment("m1", 0, 10000, "S1", source="mic"),
                _labeled_segment("y1", 0, 5000, "S2"), _labeled_segment("y2", 5000, 8000, "S3")]
    turns = (SpeakerTurn("mic", 0, 6000, "A", 1.0), SpeakerTurn("mic", 6000, 10000, "B", 1.0),
             SpeakerTurn("system", 0, 8000, "C", 1.0), SpeakerTurn("system", 30000, 31000, "D", 1.0))
    # Act
    labels = [t.label for t in _align_labels(segments, turns, {"S1", "S2", "S3", "S4"})]
    # Assert: A→S1、C→S2。B と D は taken・前のラベルと重ならない新しいラベル（S5・S6）。S3 は新しい区間に使われない
    assert labels == ["S1", "S5", "S2", "S6"]


async def _skipped_chunk_queued_for_manual_stt(client3: httpx.AsyncClient, ctx3: AppContext,
                                               runner3: JobRunner) -> tuple[_FakePipeline, str]:
    """中央の Chunk を無音と判定させて merge まで進め、その Chunk を手動 STT に回す（STT はまだ走らせない）。"""
    pipeline = _FakePipeline([(0.0, 30.0, "A"), (60.0, 90.0, "B")])
    ctx3.diarization = PyannoteDiarizationProvider(pipeline=pipeline)
    ctx3.vad = FakeVADProvider(rms_threshold=0.1)
    await create_meeting(client3)
    for seq, pcm in enumerate([sine_pcm(30), sine_pcm(30, amplitude=0.02), sine_pcm(30)]):
        await put_chunk(client3, "m-1", seq, pcm)
    await finalize(client3, "m-1", mic=3)
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        skipped = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
        assert skipped is not None and skipped.stt_status == "skipped"
    pipeline.tracks = [(0.0, 30.0, "A"), (30.0, 60.0, "C"), (60.0, 90.0, "B")]
    assert (await client3.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
    return pipeline, skipped.id


async def _diarize_without_the_queued_chunk(ctx3: AppContext) -> Job:
    """話者分離を別のワーカーで lease し、手動 STT の Chunk が queued のうちに分離を終える（入力に含まれない）。"""
    async with ctx3.db.write() as conn:
        assert repo.insert_job(conn, "m-1", "diarize_meeting") is not None
        old = repo_phase3.lease_job_fair(conn, "w-old", ["diarize_meeting"], now_ms())
        assert old is not None
    assert await handle_diarize(ctx3, old) is None
    return old


async def _report_diarize_completed(ctx3: AppContext, job: Job) -> None:
    """Runner の完了処理と同じ：完了を記録できたときだけ on_diarize_finished を呼ぶ。"""
    async with ctx3.db.write() as conn:
        if repo.finish_job(conn, job.id, job.lease_owner or "", job.attempts, "completed"):
            on_diarize_finished(conn, "m-1")


def _assert_recovered_chunk_has_speakers(ctx3: AppContext, chunk_id: str) -> None:
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None and m.transcript_version == 2
        recovered = [s for s in repo.list_segments(conn, "m-1", merged_version=2) if s.chunk_id == chunk_id]
    assert recovered and all(s.speaker_id is not None for s in recovered)
    assert {s.speaker_id for s in recovered if s.start_ms >= 30000} == {"S3"}


async def test_manual_stt_finishing_during_diarize_reruns_the_diarize(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                      runner3: JobRunner) -> None:
    """分離の実行中に手動 STT の Chunk が完了すると、実行中の分離は結果を残さず、その Chunk を含めて分離し直してから merge する。"""
    # Arrange: 分離が Chunk を読まずに結果を書いた後、完了を報告する前に、手動 STT が完了する
    pipeline, chunk_id = await _skipped_chunk_queued_for_manual_stt(client3, ctx3, runner3)
    old = await _diarize_without_the_queued_chunk(ctx3)
    # Runner は分離の実行中に STT を lease しない（GPU で重ねない。§9 allowed_types）。排他の外で走った STT（後ろ盾の確認）として
    # 手動 STT を直接 lease して実行する（分離は lease 中なので merge は作れない）
    assert await runner3.run_once() is False
    async with ctx3.db.write() as conn:
        stt = repo_phase3.lease_job_fair(conn, runner3.owner, ["transcribe_chunk"], now_ms())
        assert stt is not None
    await runner3._execute(stt)
    # Act: 旧ワーカーが完了を報告し、残りを流す
    await _report_diarize_completed(ctx3, old)
    await runner3.run_until_idle()
    # Assert: 分離は 3 回（最初・入力の古い分離・作り直し）。拾い直した segments に話者が付く
    assert len(pipeline.calls) == 3
    _assert_recovered_chunk_has_speakers(ctx3, chunk_id)


async def test_diarize_finishing_before_manual_stt_does_not_merge_early(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                        runner3: JobRunner) -> None:
    """手動 STT の Chunk より先に分離が終わっても merge を作らず、Chunk の完了後に分離を作り直してから merge する。"""
    # Arrange
    pipeline, chunk_id = await _skipped_chunk_queued_for_manual_stt(client3, ctx3, runner3)
    old = await _diarize_without_the_queued_chunk(ctx3)
    # Act: 分離が手動 STT より先に完了する
    await _report_diarize_completed(ctx3, old)
    with ctx3.db.read() as conn:
        merge_jobs = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
    await runner3.run_until_idle()
    # Assert: Chunk が queued の間は merge を作らない。作り直した分離が拾い直した segments に話者を付ける
    assert merge_jobs == []
    assert len(pipeline.calls) == 3
    _assert_recovered_chunk_has_speakers(ctx3, chunk_id)


async def test_manual_stt_committed_during_merge_rediarizes_then_remerges(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                         runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """merge の書き込みの後・完了の記録の前に手動 STT の Chunk が初めて完了すると、分離を作り直し、その後の merge が話者付きで入れる。"""
    # Arrange: 2 つ目・3 つ目の Chunk を無音と判定させて merge まで進め、2 つ目を手動 STT に回す
    pipeline = _FakePipeline([(0.0, 30.0, "A"), (30.0, 60.0, "C"), (60.0, 90.0, "B")])
    ctx3.diarization = PyannoteDiarizationProvider(pipeline=pipeline)
    ctx3.vad = FakeVADProvider(rms_threshold=0.1)
    await create_meeting(client3)
    for seq, pcm in enumerate([sine_pcm(30), sine_pcm(30, amplitude=0.02), sine_pcm(30, amplitude=0.02)]):
        await put_chunk(client3, "m-1", seq, pcm)
    await finalize(client3, "m-1", mic=3)
    await runner3.run_until_idle()
    assert (await client3.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
    real_merge = runner3.handlers["merge_transcript"]
    done_during_merge = False

    async def merge_then_transcribe(c: AppContext, merge_job: Job) -> str | None:
        nonlocal done_during_merge
        result = await real_merge(c, merge_job)
        if not done_during_merge:
            # 2 つ目の Chunk で作り直した merge の実行中に、3 つ目の Chunk の手動 STT を完了させる
            done_during_merge = True
            assert (await client3.post("/v1/meetings/m-1/chunks/mic/2/transcribe")).status_code == 202
            async with c.db.write() as conn:
                job = repo_phase3.lease_job_fair(conn, "w-manual", ["transcribe_chunk"], now_ms())
                assert job is not None
            await handlers_module.handle_transcribe(c, job)
            async with c.db.write() as conn:
                assert repo.finish_job(conn, job.id, "w-manual", job.attempts, "completed")
        return result

    monkeypatch.setitem(runner3.handlers, "merge_transcript", merge_then_transcribe)   # HANDLERS は共有なのでテスト後に戻す
    # Act
    await runner3.run_until_idle()
    # Assert: 版 3 に 3 つ目の Chunk が話者付きで入る
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        last = repo.get_chunk_by_key(conn, "m-1", "mic", 2)
        assert m is not None and last is not None
        recovered = [s for s in repo.list_segments(conn, "m-1", merged_version=m.transcript_version) if s.chunk_id == last.id]
    assert done_during_merge and m.transcript_version == 3
    assert recovered and all(s.speaker_id is not None for s in recovered)


async def test_removed_merge_replaced_by_a_diarization_publishes_the_whole_list(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の完了が終わった merge の行を消し、先に話者分離を作り直すときも、今の全件を流す。画面が入れ替えるのは同じ種別の行だけなので、
    分離のジョブだけを流すと、消えた merge が残る（Phase 2 §20 handle_transcribe）。"""
    # Arrange: 手動 STT を受け付けた時点で実行中だった merge が、先に終わっている
    _, chunk_id = await _skipped_chunk_queued_for_manual_stt(client3, ctx3, runner3)
    async with ctx3.db.write() as conn:
        merge_id = repo.insert_job(conn, "m-1", "merge_transcript")
        conn.execute("UPDATE processing_jobs SET status = 'completed' WHERE id = ?", (merge_id,))
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx3.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    monkeypatch.setattr(runner3, "allowed_types", lambda: ["transcribe_chunk"])
    assert await runner3.run_once()
    # Assert
    with ctx3.db.read() as conn:
        jobs = {j.id: j.job_type for j in repo.list_jobs(conn, "m-1")}
    assert merge_id not in jobs and "diarize_meeting" in jobs.values()
    assert [{j["id"] for j in e["jobs"]} for e in published if e["type"] == "jobs"] == [set(jobs)]


async def test_manual_stt_committed_before_leased_merge_writes_discards_that_merge(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                                    runner3: JobRunner) -> None:
    """lease 済みの merge が書く前に手動 STT の Chunk が初めて完了すると、その merge は書かず、作り直した分離の後の merge が話者付きで入れる。"""
    # Arrange: merge を別のワーカーが lease した後（まだ書いていない）に、中央の Chunk を手動 STT に回す（回した後では lease できない）
    pipeline, chunk_id = await _skipped_chunk_queued_for_manual_stt(client3, ctx3, runner3)
    async with ctx3.db.write() as conn:
        assert repo.insert_job(conn, "m-1", "merge_transcript") is not None
        assert repo_phase3.lease_job_fair(conn, "w-merge", ["merge_transcript"], now_ms()) is None
        repo.update_chunk(conn, chunk_id, stt_status="skipped")
        merge = repo_phase3.lease_job_fair(conn, "w-merge", ["merge_transcript"], now_ms())
        assert merge is not None
        repo.update_chunk(conn, chunk_id, stt_status="queued")
        stt = repo_phase3.lease_job_fair(conn, runner3.owner, ["transcribe_chunk"], now_ms())
        assert stt is not None
    # Act: 手動 STT が先にコミットし、その後に lease 済みの merge が書こうとする
    await runner3._execute(stt)
    await handlers_module.handle_merge(ctx3, merge)
    with ctx3.db.read() as conn:
        after_stale_merge = repo.get_meeting(conn, "m-1")
        published = [s for s in repo.list_segments(conn, "m-1", merged_version=2) if s.chunk_id == chunk_id]
    await runner3.run_until_idle()
    # Assert: 古い merge は話者の無い segments を公開しない。分離を作り直した後の merge が版 2 に話者付きで入れる
    assert after_stale_merge is not None and after_stale_merge.transcript_version == 1
    assert published == []
    assert len(pipeline.calls) == 2
    _assert_recovered_chunk_has_speakers(ctx3, chunk_id)


class _BlockingDiarization:
    """最初の呼び出しを gate が開くまで止める話者分離。同時に走っている呼び出しの最大数を記録する。"""

    def __init__(self) -> None:
        self.entered, self.gate = threading.Event(), threading.Event()
        self.calls = 0
        self.running = 0
        self.max_running = 0
        self.device = "cpu"
        self._lock = threading.Lock()

    def diarize(self, req: DiarizationRequest) -> DiarizationResult:
        with self._lock:
            self.calls += 1
            self.running += 1
            self.max_running = max(self.max_running, self.running)
            first = self.calls == 1
        try:
            if first:
                self.entered.set()
                self.gate.wait(5)
            return DiarizationResult(turns=(), speaker_count=0)
        finally:
            with self._lock:
                self.running -= 1


async def test_requeued_diarize_waits_for_the_running_attempt(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """pending に戻した分離（requeue_running_job）の次の試行は、旧い試行のスレッドが抜けるまで分離を始めない（§21 handle_diarize）。"""
    # Arrange: 旧い試行が分離の実行中に pending へ戻され、次の試行が lease される
    provider = _BlockingDiarization()
    ctx3.diarization = provider
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        repo.insert_job(conn, "m-1", "diarize_meeting")
        old = repo_phase3.lease_job_fair(conn, "w-old", ["diarize_meeting"], now_ms())
        assert old is not None
    old_attempt = asyncio.create_task(handle_diarize(ctx3, old))
    assert await asyncio.to_thread(provider.entered.wait, 5)
    async with ctx3.db.write() as conn:
        assert repo_phase3.requeue_running_job(conn, "m-1", "diarize_meeting")
        fresh = repo_phase3.lease_job_fair(conn, "w-new", ["diarize_meeting"], now_ms())
        assert fresh is not None
    # Assert: 行は pending に戻っても、旧い試行のスレッドが枠を持つ間は Runner が分離（と STT と並べない要約）を lease しない
    types = runner3.allowed_types()
    assert "diarize_meeting" not in types
    assert "synthesize_minutes" not in types or ctx3.models.allow_concurrent_stt_and_llm
    new_attempt = asyncio.create_task(handle_diarize(ctx3, fresh))
    for _ in range(20):
        await asyncio.sleep(0.01)
    # Act / Assert: 旧い試行が抜けるまで、次の試行は分離を始めない
    assert provider.calls == 1
    provider.gate.set()
    assert await old_attempt is None
    assert await new_attempt is None
    assert provider.calls == 2 and provider.max_running == 1
    # Act / Assert: 次の試行の行を Runner と同じく完了にすれば（行も枠も空く）、分離をまた lease できる
    async with ctx3.db.write() as conn:
        assert repo.finish_job(conn, fresh.id, "w-new", fresh.attempts, "completed")
    assert "diarize_meeting" in runner3.allowed_types()


async def test_cancelled_diarize_keeps_the_slot_until_its_thread_exits(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """分離を待つハンドラがキャンセルされても（サーバーの終了など）、スレッドが抜けるまで実行枠を返さない（§21 handle_diarize）。"""
    # Arrange: 分離のスレッドが走っている
    provider = _BlockingDiarization()
    ctx3.diarization = provider
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        repo.insert_job(conn, "m-1", "diarize_meeting")
        job = repo_phase3.lease_job_fair(conn, "w-old", ["diarize_meeting"], now_ms())
        assert job is not None
    attempt = asyncio.create_task(handle_diarize(ctx3, job))
    assert await asyncio.to_thread(provider.entered.wait, 5)
    # Act: 待っているハンドラをキャンセルする
    attempt.cancel()
    with pytest.raises(asyncio.CancelledError):
        await attempt
    # Assert: スレッドが走っている間は枠を持ち、Runner は分離を lease しない。キャンセルは見放しに数えない
    assert ctx3.diarize_slots.locked()
    assert "diarize_meeting" not in runner3.allowed_types()
    assert ctx3.diarize_abandoned == 0
    # Act: スレッドが抜ける
    provider.gate.set()
    for _ in range(500):
        if not ctx3.diarize_slots.locked():
            break
        await asyncio.sleep(0.01)
    # Assert: 抜けたら枠を返す
    assert not ctx3.diarize_slots.locked()
    assert provider.calls == 1 and provider.max_running == 1


async def test_stt_is_not_leased_while_diarization_runs(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """分離の実行中（行または実行枠）は STT（ライブを含む）を lease しない（GPU で重ねない。合算の VRAM を実測していない。§3）。"""
    # Arrange
    await _two_source_meeting(client3)
    stt = {"transcribe_chunk", "live_transcribe_chunk"}
    assert stt <= set(runner3.allowed_types())
    async with ctx3.db.write() as conn:
        repo.insert_job(conn, "m-1", "diarize_meeting")
        job = repo_phase3.lease_job_fair(conn, "w-1", ["diarize_meeting"], now_ms())
        assert job is not None
    # Act / Assert: 分離の行が lease されている間は STT を lease しない
    assert not (stt & set(runner3.allowed_types()))
    # Act / Assert: 行が無くなっても（pending に戻した旧い試行など）、実行枠が埋まっている間は lease しない
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE id = ?", (job.id,))
    await ctx3.diarize_slots.acquire()
    try:
        assert not (stt & set(runner3.allowed_types()))
    finally:
        ctx3.diarize_slots.release()
    # Act / Assert: 分離が終われば STT をまた lease する
    assert stt <= set(runner3.allowed_types())


async def test_pending_diarize_is_admitted_despite_a_replenished_live_queue(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                            runner3: JobRunner) -> None:
    """ライブ STT が絶えず届いても、待っている分離を飢えさせない（§9 allowed_types）。分離が lease できる状態で待っていれば
    新しい STT を lease せず、実行中の STT が抜けたら次の 1 件を分離に充てる。"""
    # Arrange: 分離が待っている。ライブ STT が 1 件実行中で、次のライブ STT も届いている
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE meeting_id = 'm-1'")
        chunks = repo.list_chunks(conn, "m-1")
        diarize_id = repo.insert_job(conn, "m-1", "diarize_meeting")
        for c in chunks[:2]:
            repo.insert_job(conn, "m-1", "live_transcribe_chunk", chunk_id=c.id)
        running = repo_phase3.lease_job_fair(conn, "w-live", ["live_transcribe_chunk"], now_ms())
        assert running is not None
    stt = {"transcribe_chunk", "live_transcribe_chunk"}
    # Act / Assert: STT の実行中は、次の STT も分離も lease しない（実行中の STT が抜けるのを待つ）
    types = set(runner3.allowed_types())
    assert not (stt & types) and "diarize_meeting" not in types
    # Act: 実行中の STT が終わり、その間にもライブ STT が届き続ける
    async with ctx3.db.write() as conn:
        assert repo.finish_job(conn, running.id, "w-live", running.attempts, "completed")
        repo.insert_job(conn, "m-1", "live_transcribe_chunk", chunk_id=chunks[2].id)
    # allowed_types はコミット済みの状態を読む（run_once と同じく、lease の書き込みの前に決める）
    types = set(runner3.allowed_types())
    async with ctx3.db.write() as conn:
        leased = repo_phase3.lease_job_fair(conn, runner3.owner, list(types), now_ms())
    # Assert: 届いているライブ STT より先に、分離を lease する
    assert leased is not None and leased.id == diarize_id


async def test_ready_diarize_is_leased_before_a_replenished_vad_queue(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """vad_chunk（優先度 50）が絶えず届いても、始められる分離（150）を飢えさせない（§9 allowed_types の予約）。
    STT が抜けていて分離が待っていれば、次の 1 件は分離だけにする。"""
    # Arrange: 分離が待っている。録音中の会議の vad_chunk も届いている（分離より優先度が高い）
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE meeting_id = 'm-1'")
        chunks = repo.list_chunks(conn, "m-1")
        diarize_id = repo.insert_job(conn, "m-1", "diarize_meeting")
        for c in chunks[:2]:
            repo.insert_job(conn, "m-1", "vad_chunk", chunk_id=c.id)
    # Act
    types = runner3.allowed_types()
    async with ctx3.db.write() as conn:
        leased = repo_phase3.lease_job_fair(conn, runner3.owner, types, now_ms())
    # Assert: 届いている vad_chunk より先に分離を lease する
    assert types == ["diarize_meeting"]
    assert leased is not None and leased.id == diarize_id


@pytest.mark.parametrize(("tier", "device", "factor"), [("gpu_medium", "cpu", 5.0), ("gpu_medium", "cuda", 1.0), ("cpu_only", "cpu", 5.0)])
def test_diarize_timeout_follows_provider_device_not_tier(ctx3: AppContext, tier: Any, device: str, factor: float) -> None:
    """時間切れの係数は Provider の device で選ぶ。Apple Silicon は区分が gpu_* でも分離は CPU で走る（§21 _diarize_timeout_s）。"""
    # Arrange: 60 分 × 2 source（下限 600 秒より長い）
    ctx3.models.tier = tier
    ctx3.diarization = PyannoteDiarizationProvider(device=device)
    targets: Any = [SimpleNamespace(source=s, start_offset_ms=0, end_offset_ms=3_600_000, duration_ms=3_600_000) for s in ("mic", "system")]
    # Act
    timeout_s = handlers_module._diarize_timeout_s(ctx3, targets)
    # Assert
    assert timeout_s == 7200 * factor


def test_diarize_timeout_counts_gaps_in_each_source_timeline(ctx3: AppContext) -> None:
    """時間切れは、分離に渡す音声の長さ（source ごとのタイムライン。間の無音を含む）で決める。Chunk の長さの合計では足りない。"""
    # Arrange: mic は 0〜30 秒と 3570〜3600 秒だけ（間は無音）、system は 600〜2400 秒
    ctx3.diarization = PyannoteDiarizationProvider(device="cpu")
    targets: Any = [SimpleNamespace(source=s, start_offset_ms=a, end_offset_ms=b, duration_ms=b - a) for s, a, b in
                    (("mic", 3_570_000, 3_600_000), ("mic", 0, 30_000), ("system", 600_000, 2_400_000))]
    # Act
    timeout_s = handlers_module._diarize_timeout_s(ctx3, targets)
    # Assert: (3600 + 1800) 秒 × CPU の係数 5
    assert timeout_s == 5400 * 5.0


async def test_hung_diarize_times_out_and_keeps_the_slot_until_its_thread_exits(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                               runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """生きたまま固まった分離（heartbeat が lease を延ばすので lease 切れでは見つからない）は時間切れで見放す（§21 handle_diarize）。
    ジョブは再試行せず failed にして話者分離なしで merge・要約へ進む。枠はスレッドが抜けるまで返さず（次の分離は始めない）、
    見放したスレッドは STT と要約の排他では数えない。スレッドが抜ければ枠を返す。"""
    # Arrange: 分離が gate まで返らない。時間切れを短くする
    provider = _BlockingDiarization()
    ctx3.diarization = provider
    monkeypatch.setattr(handlers_module, "_diarize_timeout_s", lambda ctx, targets: 0.05)
    await _two_source_meeting(client3)
    try:
        # Act
        await runner3.run_until_idle()
        # Assert: 分離は時間切れで failed（再試行しない）、merge と要約は進む
        with ctx3.db.read() as conn:
            m = repo.get_meeting(conn, "m-1")
            jobs = {j.job_type: (j.status, j.error_class) for j in repo.list_jobs(conn, "m-1")
                    if j.job_type in ("diarize_meeting", "merge_transcript")}
        assert provider.calls == 1
        assert jobs == {"diarize_meeting": ("failed", "TIMEOUT"), "merge_transcript": ("completed", None)}
        assert m is not None and m.status == "completed"
        # Assert: スレッドが走っている間は枠を持つ。見放したスレッドは STT の排他では数えない
        assert ctx3.diarize_slots.locked() and ctx3.diarize_abandoned == 1
        types = set(runner3.allowed_types())
        assert "diarize_meeting" not in types and {"transcribe_chunk", "live_transcribe_chunk"} <= types
    finally:
        provider.gate.set()
    # Act: スレッドが抜ける
    for _ in range(500):
        if not ctx3.diarize_slots.locked():
            break
        await asyncio.sleep(0.01)
    # Assert: 枠を返し、見放した数も戻る
    assert not ctx3.diarize_slots.locked() and ctx3.diarize_abandoned == 0


async def test_pending_diarize_fails_over_to_merge_while_an_abandoned_thread_holds_the_slot(
        client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, diarization_provider: FakeDiarizationProvider) -> None:
    """見放したスレッドが枠を持ったままでも、後から来た会議の分離は待ち続けず時間切れと同じ failed になり、話者分離なしで
    merge・要約へ進む（§9 allowed_types・§21 _acquire_diarize_slot）。別の会議の STT は止めない。"""
    # Arrange: 見放したスレッドが枠を持っている。別の STT も実行中
    await ctx3.diarize_slots.acquire()
    ctx3.diarize_abandoned = 1
    await _two_source_meeting(client3)
    for _ in range(50):
        with ctx3.db.read() as conn:
            if repo.count_jobs(conn, "m-1", "diarize_meeting", ["pending"]) > 0:
                break
        assert await runner3.run_once()
    ctx3.stt_in_flight = 1
    waiting_types = runner3.allowed_types()
    # Act
    assert await runner3.run_once()
    types_after = set(runner3.allowed_types())
    ctx3.stt_in_flight = 0
    await runner3.run_until_idle()
    # Assert
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        jobs = {j.job_type: (j.status, j.error_class) for j in repo.list_jobs(conn, "m-1")
                if j.job_type in ("diarize_meeting", "merge_transcript")}
    assert waiting_types == ["diarize_meeting"]
    assert jobs == {"diarize_meeting": ("failed", "TIMEOUT"), "merge_transcript": ("completed", None)}
    assert m is not None and m.status == "completed"
    assert diarization_provider.calls == []
    assert {"transcribe_chunk", "live_transcribe_chunk"} <= types_after
    assert ctx3.diarize_slots.locked()   # 枠はスレッドが抜けるまで返さない


async def test_diarize_waiting_for_the_slot_gives_up_when_its_holder_is_abandoned(
        client3: httpx.AsyncClient, ctx3: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """枠を待っている分離も、枠を持つスレッドが見放されたら待ち続けない（待つ間は行が processing のままで STT を止める）。"""
    # Arrange
    monkeypatch.setattr(handlers_module, "DIARIZE_SLOT_POLL_S", 0.01)
    await _two_source_meeting(client3)
    await ctx3.diarize_slots.acquire()
    async with ctx3.db.write() as conn:
        assert repo.insert_job(conn, "m-1", "diarize_meeting") is not None
        job = repo_phase3.lease_job_fair(conn, "w-1", ["diarize_meeting"], now_ms())
    assert job is not None
    waiting = asyncio.create_task(handle_diarize(ctx3, job))
    await asyncio.sleep(0.03)
    assert not waiting.done()
    # Act
    ctx3.diarize_abandoned = 1
    done, _ = await asyncio.wait([waiting], timeout=2)
    # Assert
    waiting.cancel()
    assert done == {waiting} and isinstance(waiting.exception(), JobTimeoutError)
    assert ctx3.diarize_slots.locked()


async def test_diarize_returns_to_pending_when_the_slot_frees_up_while_stt_is_running(
        client3: httpx.AsyncClient, ctx3: AppContext, diarization_provider: FakeDiarizationProvider) -> None:
    """見放したスレッドを見て STT の実行中に lease した分離は、始める前に枠が空いていれば pending に戻す（GPU で STT と重ねない）。"""
    # Arrange
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        job_id = repo.insert_job(conn, "m-1", "diarize_meeting")
        job = repo_phase3.lease_job_fair(conn, "w-1", ["diarize_meeting"], now_ms())
    assert job_id is not None and job is not None
    ctx3.stt_in_flight = 1
    # Act
    await handle_diarize(ctx3, job)
    # Assert: 試行回数も戻す
    with ctx3.db.read() as conn:
        after = repo.get_job(conn, job_id)
    assert after is not None and (after.status, after.attempts) == ("pending", 0)
    assert diarization_provider.calls == [] and not ctx3.diarize_slots.locked()


async def test_stt_keeps_priority_when_no_diarize_is_ready(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """分離が待っていない（無い、または再試行の待ち時間中）なら、従来どおり STT を lease し、優先度の順（ライブ STT が先）に戻る（§9）。"""
    # Arrange: ライブ STT が届いている。分離は再試行の待ち時間中（next_run_at が先）
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE meeting_id = 'm-1'")
        chunk = repo.list_chunks(conn, "m-1")[0]
        live_id = repo.insert_job(conn, "m-1", "live_transcribe_chunk", chunk_id=chunk.id)
        diarize_id = repo.insert_job(conn, "m-1", "diarize_meeting")
        conn.execute("UPDATE processing_jobs SET status = 'retrying', next_run_at = ? WHERE id = ?", (now_ms() + 600_000, diarize_id))
    # Act
    types = runner3.allowed_types()
    async with ctx3.db.write() as conn:
        leased = repo_phase3.lease_job_fair(conn, runner3.owner, types, now_ms())
    # Assert: STT を lease でき、ライブ STT が先に選ばれる
    assert {"transcribe_chunk", "live_transcribe_chunk"} <= set(types)
    assert leased is not None and leased.id == live_id


async def test_leased_diarize_blocks_next_diarize_before_taking_the_slot(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """lease した分離が実行枠を取る前（handle_diarize の acquire の前）でも、次の分離を lease しない（§9 allowed_types）。

    枠だけで判定すると、別の Runner が次の分離を lease し、枠を待つ間 Runner の 1 枠を塞ぐ
    """
    # Arrange: 分離の行が lease されたが、まだ枠を取っていない
    await _two_source_meeting(client3)
    async with ctx3.db.write() as conn:
        repo.insert_job(conn, "m-1", "diarize_meeting")
        job = repo_phase3.lease_job_fair(conn, "w-1", ["diarize_meeting"], now_ms())
        assert job is not None
    assert not ctx3.diarize_slots.locked()
    # Act
    types = runner3.allowed_types()
    # Assert
    assert "diarize_meeting" not in types


async def test_withdrawn_running_stt_blocks_diarize_until_it_ends(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の再実行（request_rerun_stt）が行を消した実行中の STT も、その試行が抜けるまで分離を lease させない（§9 allowed_types）。

    行を消しても推論は止まらない（ハンドラは推論の後の lease の検査で結果を捨てる）。行だけで判定すると、推論と分離が GPU で重なる
    """
    # Arrange: STT のハンドラが推論の途中で止まっている
    await _two_source_meeting(client3)
    entered, gate = asyncio.Event(), asyncio.Event()

    async def blocking_stt(c: AppContext, job: Job) -> str | None:
        entered.set()
        await gate.wait()
        return None

    monkeypatch.setitem(runner3.handlers, "transcribe_chunk", blocking_stt)   # HANDLERS は共有なのでテストの後に戻す
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE meeting_id = 'm-1'")
        chunk = repo.list_chunks(conn, "m-1")[0]
        repo.insert_job(conn, "m-1", "transcribe_chunk", chunk_id=chunk.id)
        job = repo_phase3.lease_job_fair(conn, runner3.owner, ["transcribe_chunk"], now_ms())
        assert job is not None
    running = asyncio.create_task(runner3._execute(job))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        assert "diarize_meeting" not in runner3.allowed_types()
        # Act: STT の再実行がジョブの行を消す（実行中の試行は止まらない）
        async with ctx3.db.write() as conn:
            request_rerun_stt(conn, "m-1", None)
        # Assert: 行は無くても、旧い試行が走っている間は分離を lease しない
        assert "diarize_meeting" not in runner3.allowed_types()
    finally:
        # Act: 旧い試行が抜ける（失敗しても止まったタスクを残さない）
        gate.set()
        await asyncio.wait_for(running, 5)
    # Assert: 抜けたら分離を lease できる
    assert "diarize_meeting" in runner3.allowed_types()


class _UncancellableSTT:
    """推論が gate で止まる STT の実行器。実物（PoolExecutor）と同じく、呼び出し側をキャンセルすると待つのはすぐやめるが、
    推論そのもの（ワーカーの実行中のタスク）は止まらない。推論を別のタスクにして shield で待つことで模す。"""

    def __init__(self) -> None:
        self.entered, self.gate = asyncio.Event(), asyncio.Event()
        self.inference: asyncio.Task[None] | None = None

    async def _infer(self) -> None:
        self.entered.set()
        await self.gate.wait()
        raise RuntimeError("stopped by the test")   # 結果は使わない（ハンドラはキャンセル済み）

    async def transcribe(self, req: Any, timeout_s: float) -> Any:
        if self.inference is None:
            self.inference = asyncio.create_task(self._infer())
        await asyncio.shield(self.inference)
        return None

    def shutdown(self) -> None:
        return None


async def test_cancelled_stt_keeps_blocking_diarize_until_inference_ends(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                        runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """STT のハンドラがキャンセルされても（サーバーの終了など）、推論が終わるまで ctx.stt_in_flight に数え、分離を lease させない（§21 _run_stt）。"""
    # Arrange: STT の推論が走っている。行は STT の再実行で消し、実行中の数だけで判定させる
    await _two_source_meeting(client3)
    stt = _UncancellableSTT()
    monkeypatch.setattr(ctx3, "stt", stt)
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM processing_jobs WHERE meeting_id = 'm-1'")
        chunk = repo.list_chunks(conn, "m-1")[0]
        repo.insert_job(conn, "m-1", "transcribe_chunk", chunk_id=chunk.id)
        job = repo_phase3.lease_job_fair(conn, runner3.owner, ["transcribe_chunk"], now_ms())
        assert job is not None
    running = asyncio.create_task(runner3._execute(job))
    await asyncio.wait_for(stt.entered.wait(), 5)
    async with ctx3.db.write() as conn:
        request_rerun_stt(conn, "m-1", None)
    # Act: ハンドラをキャンセルする
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(running, 5)
    # Assert: ハンドラは抜けたが、推論が走っている間は数え続け、分離を lease しない
    assert stt.inference is not None and not stt.inference.done()
    assert ctx3.stt_in_flight == 1
    assert "diarize_meeting" not in runner3.allowed_types()
    # Act: 推論が終わる
    stt.gate.set()
    for _ in range(500):
        if ctx3.stt_in_flight == 0:
            break
        await asyncio.sleep(0.01)
    # Assert: 終わったら数を返し、分離を lease できる
    assert ctx3.stt_in_flight == 0
    assert "diarize_meeting" in runner3.allowed_types()


def _record_published(ctx3: AppContext, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """ctx3.events.publish に流れたイベントを記録する（配信もそのまま行う）。"""
    published: list[dict[str, Any]] = []
    real_publish = ctx3.events.publish

    def record(meeting_id: str, event: dict[str, Any]) -> None:
        published.append(event)
        real_publish(meeting_id, event)
    monkeypatch.setattr(ctx3.events, "publish", record)
    return published


async def _until_diarize_job(ctx3: AppContext, runner3: JobRunner) -> None:
    while True:
        with ctx3.db.read() as conn:
            if any(j.job_type == "diarize_meeting" for j in repo.list_jobs(conn, "m-1")):
                return
        assert await runner3.run_once() is True


def _merge_job_ids(ctx3: AppContext) -> list[str]:
    with ctx3.db.read() as conn:
        return [j.id for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]


async def test_failed_diarize_publishes_the_merge_job_it_creates(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """ハンドラの失敗で分離が failed に確定して作った merge ジョブは、コミット後に流す（成功時の後続ジョブと同じ）。"""
    # Arrange: 分離はモデル未配置で失敗する（待たずに failed）
    ctx3.diarization = FakeDiarizationProvider(fail_with=ModelMissingError("no diarization model"))
    await _two_source_meeting(client3)
    await _until_diarize_job(ctx3, runner3)
    published = _record_published(ctx3, monkeypatch)
    # Act
    assert await runner3.run_once() is True
    # Assert: 作った merge ジョブが lease される前にイベントに出る
    merges = _merge_job_ids(ctx3)
    assert len(merges) == 1
    assert any(e["type"] == "job" and e["job"]["id"] == merges[0] and e["job"]["status"] == "pending" for e in published)


async def test_exhausted_diarize_publishes_the_merge_job_it_creates(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """lease 切れで回数を使い切って分離が failed に確定して作った merge ジョブも、Sweeper がコミット後に流す。"""
    # Arrange: 分離のジョブが待機になるまで進める
    await _two_source_meeting(client3)
    await _until_diarize_job(ctx3, runner3)
    published = _record_published(ctx3, monkeypatch)
    # Act: lease しては結果を報告せずに落ちる、を max_attempts 回くり返す
    for _ in range(5):
        async with ctx3.db.write() as conn:
            job = repo_phase3.lease_job_fair(conn, "w-dead", ["diarize_meeting"], now_ms())
            assert job is not None
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
        await sweep_once(ctx3.db, ctx3.events)
    # Assert
    merges = _merge_job_ids(ctx3)
    assert len(merges) == 1
    assert any(e["type"] == "job" and e["job"]["id"] == merges[0] and e["job"]["status"] == "pending" for e in published)


@pytest.mark.parametrize("by_runner", [False, True], ids=["sweeper", "runner"])
async def test_vad_failing_after_its_committed_result_goes_through_diarization(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                               monkeypatch: pytest.MonkeyPatch, by_runner: bool) -> None:
    """最後の Chunk を無音と記録した後に VAD が failed で確定しても、話者分離が有効なら分離から続ける。merge を直接作ると、話者の無い transcript を公開する。"""
    # Arrange: 0 番は文字起こしまで済み、1 番（無音）は VAD の結果だけをコミットした
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await put_chunk(client3, "m-1", 1, silence_pcm(30))
    await finalize(client3, "m-1", mic=2)
    async with ctx3.db.write() as conn:
        last = next(j for j in repo.list_jobs(conn, "m-1") if j.chunk_id == repo.list_chunks(conn, "m-1")[1].id)
        conn.execute("UPDATE processing_jobs SET next_run_at = ? WHERE id = ?", (now_ms() + 3_600_000, last.id))
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0, max_attempts = 1 WHERE id = ?", (last.id,))
    # Act
    if by_runner:
        async def commit_then_fail(ctx: AppContext, job: Job) -> str | None:
            await handle_vad(ctx, job)
            raise JobTimeoutError("after the commit")
        monkeypatch.setitem(runner3.handlers, "vad_chunk", commit_then_fail)
        assert await runner3.run_once() is True
    else:
        async with ctx3.db.write() as conn:
            vad = repo_phase3.lease_job_fair(conn, "w-dead", ["vad_chunk"], now_ms())
        assert vad is not None and vad.id == last.id
        await handle_vad(ctx3, vad)
        async with ctx3.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (vad.id,))
        await sweep_once(ctx3.db, ctx3.events, lambda conn, job: pipeline.on_job_failed(conn, job, ctx3.diarization_active))
    # Assert
    with ctx3.db.read() as conn:
        jobs = {j.job_type: j.status for j in repo.list_jobs(conn, "m-1") if j.job_type in ("diarize_meeting", "merge_transcript")}
        assert repo.get_job(conn, last.id).status == "failed"
    assert jobs == {"diarize_meeting": "pending"}


async def test_diarize_that_keeps_crashing_does_not_block_merge(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """話者分離がプロセスごと落ち続けても（メモリ不足など）、回数を使い切ったら話者分離なしで merge へ進む。"""
    # Arrange: 話者分離のジョブが待機になるまで進める
    await _two_source_meeting(client3)
    while True:
        with ctx3.db.read() as conn:
            if any(j.job_type == "diarize_meeting" for j in repo.list_jobs(conn, "m-1")):
                break
        assert await runner3.run_once() is True
    # Act: lease しては結果を報告せずに落ちる、を max_attempts 回くり返す
    for _ in range(5):
        async with ctx3.db.write() as conn:
            job = repo_phase3.lease_job_fair(conn, "w-dead", ["diarize_meeting"], now_ms())
            assert job is not None
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
        await sweep_once(ctx3.db, ctx3.events)
    await runner3.run_until_idle()
    # Assert: 会議は完了し、話者ラベルは付かない
    with ctx3.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert meeting is not None and meeting.status == "completed"
    assert segs and all(s.speaker_id is None for s in segs)


async def test_expired_diarize_worker_does_not_write_speakers(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                              diarization_provider: FakeDiarizationProvider) -> None:
    """lease が切れた旧ワーカーは、話者分離を終えても結果を書かない（Phase 2 基本設計 §9.3）。"""
    # Arrange: 話者分離のジョブを lease し、結果を書く前に lease を失効させて回収する
    await _two_source_meeting(client3)
    while True:
        with ctx3.db.read() as conn:
            if any(j.job_type == "diarize_meeting" for j in repo.list_jobs(conn, "m-1")):
                break
        assert await runner3.run_once() is True
    async with ctx3.db.write() as conn:
        old = repo_phase3.lease_job_fair(conn, "w-old", ["diarize_meeting"], now_ms())
        assert old is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (old.id,))
    await sweep_once(ctx3.db, ctx3.events)
    # Act: 旧ワーカーが分離を終えて書こうとする
    assert await handle_diarize(ctx3, old) is None
    # Assert: 分離は走ったが、話者ラベルも話者の一覧も書かれない
    with ctx3.db.read() as conn:
        segs = repo.list_segments(conn, "m-1")
        speakers = conn.execute("SELECT COUNT(*) AS n FROM meeting_speakers WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert len(diarization_provider.calls) == 1
    assert segs and all(s.speaker_id is None for s in segs)
    assert speakers == 0
```

## 23.5 言語認識

```python
# tests/test_language.py
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import types
from contextlib import AbstractContextManager, closing
from pathlib import Path

import httpx
import pytest

from minutes_local.db import repo, repo_phase3
from minutes_local.db.models import AudioChunk
from minutes_local.jobs import handlers as handlers_module, pipeline
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.retry import InvalidAudioError
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.prompts import MIXED_NOTE_JA, SYSTEM_EN, SYSTEM_JA
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.storage import models_dir
from minutes_local.storage.model_lock import model_files_lock
from minutes_local.stt.language import FakeLanguageDetector, FasterWhisperLanguageDetector, LanguageGuess, resolve_chunk_language
from tests.conftest import create_meeting, finalize, put_chunk, sine_pcm


def test_resolve_chunk_language_rules() -> None:
    assert resolve_chunk_language("en", LanguageGuess("ja", 0.99), "ja", 0.6) == ("en", "fixed")
    assert resolve_chunk_language("auto", LanguageGuess("en", 0.9), "ja", 0.6) == ("en", "detected")
    assert resolve_chunk_language("auto", LanguageGuess("en", 0.4), "ja", 0.6) == ("ja", "fallback_primary")
    assert resolve_chunk_language("auto", LanguageGuess("en", 0.4), None, 0.6) == ("ja", "fallback_default")
    assert resolve_chunk_language("auto", None, None, 0.6) == ("ja", "fallback_default")


def test_model_is_not_replaced_while_language_detection_loads_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """言語判定も、STT のワーカーと同じモデルのファイルをサーバーのプロセスで読む。読み込みの間は、モデルの取り直しの置き換えを待たせる（Phase 2 §10.3）。"""
    # Arrange: 配置済みのモデル（old）と、取得を終えた新しいモデル（new）
    final = models_dir.whisper_model_dir(tmp_path, "tiny")
    final.mkdir(parents=True)
    staging = models_dir.prepare_whisper_download(tmp_path, "tiny")
    staging.mkdir()
    for fname in ("config.json", "model.bin"):
        (final / fname).write_bytes(b"old")
        (staging / fname).write_bytes(b"new")
    publisher = threading.Thread(target=models_dir.publish_whisper_model, args=(tmp_path, "tiny", tmp_path), daemon=True)
    at_lock = threading.Event()          # 置き換えがロックまで来たことを確かめてから、待っているかを見る（Phase 2 test_stt_runtime.py と同じ）

    def announced(models: Path, name: str, *, exclusive: bool) -> AbstractContextManager[None]:
        at_lock.set()
        return model_files_lock(models, name, exclusive=exclusive)
    monkeypatch.setattr(models_dir, "model_files_lock", announced)
    read: list[bytes] = []
    waiting: list[bool] = []

    def slow_model(path: str, **_: object) -> object:
        read.append((Path(path) / "config.json").read_bytes())
        publisher.start()
        assert at_lock.wait(5)
        publisher.join(timeout=0.5)      # 置き換えが読み込みを待たなければ、ここで終わる
        waiting.append(publisher.is_alive())
        read.append((Path(path) / "model.bin").read_bytes())
        return object()
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=slow_model))
    # Act
    FasterWhisperLanguageDetector(tmp_path, "tiny", "int8")._load()
    publisher.join(timeout=5)
    # Assert
    assert waiting == [True] and read == [b"old", b"old"]
    assert (final / "model.bin").read_bytes() == b"new"


async def test_auto_detects_per_chunk_and_mixed_summary_language(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                 stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider) -> None:
    await client3.put("/v1/settings", json={"language": "auto", "summaryLanguage": "ja"})
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    assert [c.language for c in stt_provider.calls] == ["ja", "en"]                     # Chunk ごとに判定
    with ctx3.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert {s.language for s in segs} == {"ja", "en"}
    ratio = json.loads(m.language_ratio_json)
    # Chunk 1 は Overlap 3 秒ぶん長い（33 秒）ため en がやや多い：ja ≈ 30/63、en ≈ 33/63
    assert abs(ratio["ja"] - 30 / 63) < 0.01 and abs(ratio["en"] - 33 / 63) < 0.01
    assert (await client3.get("/v1/meetings/m-1")).json()["languageRatio"] == ratio
    # 混在（主言語比率 < 0.6）→ summary_language=ja、注記付き
    req = llm_provider.requests[0]
    assert req.system == SYSTEM_JA and MIXED_NOTE_JA in req.user        # 注記は map_prompt の見出し行の直後に入る
    assert m.summary_language == "ja"


async def test_dominant_language_selects_prompt(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                llm_provider: FakeSummaryProvider) -> None:
    ctx3.language = None                                                                # 判定器なし → fixed
    await client3.put("/v1/settings", json={"language": "en"})
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await finalize(client3, "m-1", mic=1)
    await runner3.run_until_idle()
    req = llm_provider.requests[0]
    assert req.system == SYSTEM_EN and MIXED_NOTE_JA not in req.user
    with ctx3.db.read() as conn:
        assert json.loads(repo.get_meeting(conn, "m-1").language_ratio_json) == {"en": 1.0}


async def test_rerun_language_ratio_counts_staged_results(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                          stt_provider: FakeSTTProvider) -> None:
    """STT の再実行中の言語比率は、やり直しの結果（staged）で数える。公開中の前の行は残したまま、確信度の低い Chunk は
    やり直しの主言語にフォールバックする（§2.3・repo_phase3.language_ratio）。"""
    # Arrange: 前の実行は 2 Chunk とも ja と判定して merge まで終える
    await client3.put("/v1/settings", json={"language": "auto"})
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("ja", 0.95))
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    # 再実行では最初の STT を en と確信し、次の STT は確信度が低い（判定は ja）
    guesses = iter([LanguageGuess("en", 0.95), LanguageGuess("ja", 0.3)])
    ctx3.language = FakeLanguageDetector(lambda pcm: next(guesses))
    calls_before = len(stt_provider.calls)
    # Act: 再実行し、最初の STT が終わるまで 1 件ずつ進める
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    while len(stt_provider.calls) == calls_before:
        assert await runner3.run_once()
    with ctx3.db.read() as conn:
        mid_ratio = json.loads(repo.get_meeting(conn, "m-1").language_ratio_json)
        published = repo.list_segments(conn, "m-1", merged_version=1)
    await runner3.run_until_idle()
    # Assert: 途中の比率はやり直した Chunk の結果だけ（前の行も、やり直しを待つ Chunk の前の行も数えない）。前の行は公開したまま
    assert mid_ratio == {"en": 1.0}
    assert published and {s.language for s in published} == {"ja"}
    # 確信度の低い 2 つ目の STT は、前の実行の ja ではなく、やり直しの主言語 en にフォールバックする
    assert [c.language for c in stt_provider.calls[calls_before:]] == ["en", "en"]
    with ctx3.db.read() as conn:
        assert json.loads(repo.get_meeting(conn, "m-1").language_ratio_json) == {"en": 1.0}


async def test_failed_rerun_chunk_counts_its_previous_rows_in_saved_ratio(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                          stt_provider: FakeSTTProvider) -> None:
    """再実行で STT に失敗した Chunk は前の行を数え直すので、failed にしたときに比率も保存し直す（§8 on_transcribe_failed）。"""
    # Arrange: 前の実行は 2 Chunk とも ja。再実行の最初の STT を en と確信し、比率がやり直しの結果（en）だけのところで止める
    await client3.put("/v1/settings", json={"language": "auto"})
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("ja", 0.95))
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("en", 0.95))
    calls_before = len(stt_provider.calls)
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    while len(stt_provider.calls) == calls_before:
        assert await runner3.run_once()
    async with ctx3.db.write() as conn:
        assert json.loads(repo.get_meeting(conn, "m-1").language_ratio_json) == {"en": 1.0}
        waiting = next(c for c in repo.list_chunks(conn, "m-1") if c.stt_status != "completed")
        # Act: 残りの Chunk の STT が回数切れで failed になる
        pipeline.on_transcribe_failed(conn, waiting)
    # Assert: failed の Chunk の前の行（ja）を数え直した比率を保存する（次の完了・merge を待たない）
    with ctx3.db.read() as conn:
        ratio = json.loads(repo.get_meeting(conn, "m-1").language_ratio_json)
    assert set(ratio) == {"en", "ja"}


async def test_retried_rerun_chunk_excludes_its_previous_rows_from_saved_ratio(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                               stt_provider: FakeSTTProvider) -> None:
    """再実行で failed になった Chunk を再試行（POST /jobs/{id}/retry）で queued に戻したら、やり直しを待つその Chunk の前の行を
    数えない比率を同じトランザクションで保存し直す（§8 pipeline.retry_failed_job）。"""
    # Arrange: 前の実行は 2 Chunk とも ja。再実行では最初の STT が再試行しない失敗で failed になり、もう 1 つは en で完了する
    await client3.put("/v1/settings", json={"language": "auto"})
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("ja", 0.95))
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("en", 0.95))
    stt_provider.fail_first = InvalidAudioError("corrupt")
    assert (await client3.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        failed = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk" and j.status == "failed")
        assert set(json.loads(repo.get_meeting(conn, "m-1").language_ratio_json)) == {"en", "ja"}
    # Act
    assert (await client3.post(f"/v1/jobs/{failed.id}/retry")).status_code == 200
    # Assert: 再試行を待つ Chunk の前の行（ja）を数えない（再試行の STT が確信度の低いとき、前の実行の ja にフォールバックしない）
    with ctx3.db.read() as conn:
        assert json.loads(repo.get_meeting(conn, "m-1").language_ratio_json) == {"en": 1.0}


async def test_language_ratio_counts_only_rows_the_merge_publishes(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """merge が除いた行（dup_of・echo_of）は公開されないので数えない。merge の後の比率は公開中の行の比率と同じ（repo_phase3.language_ratio）。"""
    # Arrange: 2 Chunk とも ja で merge まで終え、公開中の 2 行を en の重複・エコーとして除いた行にする
    await client3.put("/v1/settings", json={"language": "auto"})
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("ja", 0.95))
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        kept = conn.execute("SELECT id FROM transcript_segments WHERE meeting_id = 'm-1' AND merge_reason = 'kept' ORDER BY start_ms, id").fetchall()
        assert len(kept) >= 3
        for row, reason in ((kept[1], f"dup_of:{kept[0]['id']}"), (kept[2], f"echo_of:{kept[0]['id']}")):
            conn.execute("UPDATE transcript_segments SET language = 'en', merge_reason = ?, merged_version = NULL WHERE id = ?", (reason, row["id"]))
        # Act
        ratio = repo_phase3.language_ratio(conn, "m-1")
    # Assert: 除いた行の en を数えない
    assert ratio == {"ja": 1.0}


async def test_low_confidence_fallback_rereads_ratio_after_audio_read(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                      stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """確信度の低い Chunk のフォールバック先は、音声を読んだ後に読み直した比率の主言語（読む前に読んだ会議の行ではない）。"""
    # Arrange: 判定の確信度は低い。STT が音声を読む間に、別の Chunk の完了が比率（en）を保存する
    await client3.put("/v1/settings", json={"language": "auto"})
    ctx3.language = FakeLanguageDetector(lambda pcm: LanguageGuess("ja", 0.3))
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    await finalize(client3, "m-1", mic=1)
    original = handlers_module.read_chunk_pcm

    def read_then_ratio_saved(ctx: AppContext, chunk: AudioChunk, max_samples: int | None = None) -> bytes:
        pcm = original(ctx, chunk, max_samples)
        with closing(sqlite3.connect(ctx.db.path, isolation_level=None, timeout=5.0)) as conn:
            if conn.execute("SELECT 1 FROM processing_jobs WHERE job_type = 'transcribe_chunk' AND status IN ('leased','processing')").fetchone():
                conn.execute("UPDATE meetings SET language_ratio_json = ? WHERE id = 'm-1'", (json.dumps({"en": 1.0}),))
        return pcm
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", read_then_ratio_saved)
    # Act
    await runner3.run_until_idle()
    # Assert: 読んだ後の比率の主言語 en にフォールバックする（読む前の空の比率なら ja）
    assert [c.language for c in stt_provider.calls] == ["en"]
```

## 23.6 圧縮・バックアップ・復旧

```python
# tests/test_codec_recovery.py
from __future__ import annotations

import asyncio
import io
import json
import os
import shutil
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.bootstrap import build_context, open_database_with_recovery
from minutes_local.config import Settings
from minutes_local.db import repo, repo_phase3
from minutes_local.db.migrations_phase3 import LATEST_SCHEMA_VERSION
from minutes_local.db.models import Meeting
from minutes_local.db.connection import Database, now_ms
from minutes_local.jobs import scheduler
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import handle_compress, read_chunk_pcm
from minutes_local.jobs.pipeline import chunk_file_intact
from minutes_local.jobs.runner import JobRunner
from minutes_local.jobs.sweeper import resume_finalized
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.storage import backup, deletion
from minutes_local.storage.codec import FakeCodec
from minutes_local.storage.files import PcmTooLongError, build_wav, read_pcm, sha256_hex
from minutes_local.storage import rebuild as rebuild_module
from minutes_local.storage.rebuild import RebuildReport, rebuild
from minutes_local.stt.fake_provider import FakeSTTProvider
from tests.conftest import GPU_HW, create_meeting, finalize, put_chunk, sine_pcm


async def _completed_meeting(client3: httpx.AsyncClient, runner3: JobRunner, ctx3: AppContext) -> None:
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    await finalize(client3, "m-1", mic=2)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE meetings SET ended_at = 1 WHERE id = 'm-1'")              # 7 日以上前に終了したことにする


async def test_compress_replaces_wav_after_roundtrip(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    await _completed_meeting(client3, runner3, ctx3)
    assert await scheduler.schedule_compression(ctx3) == 2
    assert await scheduler.schedule_compression(ctx3) == 0                              # 冪等
    assert await runner3.run_until_idle() == 2
    with ctx3.db.read() as conn:
        chunks = repo.list_chunks(conn, "m-1")
    for c in chunks:
        assert c.codec == "fake" and c.local_path.endswith(".fake") and c.sha256_flac is not None
        assert (ctx3.settings.data_dir / c.local_path).exists()
        assert not (ctx3.settings.data_dir / c.local_path).with_suffix(".wav").exists()
        pcm = read_pcm(ctx3.settings.data_dir, c.local_path, c.sha256, FakeCodec())      # WAV sha256 で照合できる
        assert len(pcm) == 960000
    # 圧縮後も finalize の検証（codec != wav はファイル存在のみ）と transcript 取得が壊れない
    assert (await finalize(client3, "m-1", mic=2)).status_code == 200
    assert (await client3.get("/v1/meetings/m-1/transcript")).status_code == 200


@pytest.mark.parametrize("corrupt", ["truncated", "garbage"])
async def test_resend_repairs_corrupted_compressed_chunk(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                         corrupt: str) -> None:
    """圧縮済みファイルが残っていても、復号した WAV の sha256 が合わなければ再 PUT で WAV に書き戻す（§2.4 修復）。"""
    # Arrange: 圧縮した後、Chunk 0 の圧縮ファイルを壊す
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        c = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    path = ctx3.settings.data_dir / c.local_path
    data = path.read_bytes()
    path.write_bytes(data[:-100] if corrupt == "truncated" else b"xx")
    # Act: ブラウザが同じ内容を再送する
    r = await put_chunk(client3, "m-1", 0, sine_pcm(30))
    # Assert
    assert r.status_code == 200 and r.json()["registered"] is True
    with ctx3.db.read() as conn:
        repaired = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert repaired.codec == "wav" and repaired.save_status == "registered"
    assert len(read_pcm(ctx3.settings.data_dir, repaired.local_path, repaired.sha256)) == 960000


async def test_resend_during_compression_keeps_the_compressed_chunk(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """再送の照合の間に圧縮が別のファイルへ切り替えて WAV を消しても、録音が欠けたとみなして WAV に戻さない（§20.2 `_settle_registered_chunk`）。"""
    # Arrange: WAV を指す行を読んだ後、照合を始める前で止める
    from minutes_local.api import routes_phase1
    await _completed_meeting(client3, runner3, ctx3)
    loop, started, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    real_check, results = routes_phase1._stored_chunk_intact, []

    def delayed_check(ctx: AppContext, chunk: Any) -> bool:
        if not results:
            loop.call_soon_threadsafe(started.set)
            resume.wait(timeout=5)
        results.append(real_check(ctx, chunk))
        return results[-1]
    monkeypatch.setattr(routes_phase1, "_stored_chunk_intact", delayed_check)
    resending = asyncio.create_task(put_chunk(client3, "m-1", 0, sine_pcm(30)))
    await asyncio.wait_for(started.wait(), timeout=5)
    # Act: 照合の前に圧縮が終わる
    assert await scheduler.schedule_compression(ctx3) == 2
    await runner3.run_until_idle()
    resume.set()
    r = await resending
    # Assert: 前の WAV は読めなかったが、今の行の圧縮済みファイルは無事
    assert results == [False, True] and r.status_code == 200
    with ctx3.db.read() as conn:
        after = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert after.codec == "fake" and r.json()["path"] == after.local_path
    assert not (ctx3.settings.data_dir / after.local_path).with_suffix(".wav").exists()


async def test_compress_keeps_wav_when_roundtrip_mismatches(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    await _completed_meeting(client3, runner3, ctx3)
    ctx3.codec = FakeCodec(corrupt=True)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    with ctx3.db.read() as conn:
        chunks = repo.list_chunks(conn, "m-1")
        jobs = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "compress_chunk"]
    assert all(c.codec == "wav" and (ctx3.settings.data_dir / c.local_path).exists() for c in chunks)
    assert all(j.status == "failed" and j.error_class == "INVALID_AUDIO" for j in jobs)


async def test_backup_prune_and_restore(ctx3: AppContext) -> None:
    s = ctx3.settings
    paths = [backup.create_backup(ctx3.db, s.backups_dir) for _ in range(3)]
    assert all(p.exists() for p in paths) and len(backup.list_backups(s.backups_dir)) == 3
    assert backup.prune_backups(s.backups_dir, keep=2) == 1
    assert backup.list_backups(s.backups_dir) == paths[1:]
    ctx3.db.close()
    s.db_path.write_bytes(b"garbage" * 100)                                             # DB 破損を再現
    assert backup.integrity_ok(s.db_path) is False
    db, recovery = open_database_with_recovery(s)
    assert recovery is not None and recovery.restored_from == paths[-1] and backup.integrity_ok(s.db_path)
    assert any(p.name.startswith("minutes.sqlite.corrupt-") for p in s.data_dir.iterdir())
    db.close()
    ctx3.db = Database(s.db_path)                                                        # fixture の close 用


async def test_backup_order_survives_clock_catching_up(ctx3: AppContext) -> None:
    """時計が戻った後に作った世代は、時計が追いついた後も前の世代より新しい（並びは名前の時刻ではなく世代番号）。"""
    # Arrange: 時計が進んでいた間に 1 世代、戻った後に 1 世代作る
    day = 24 * 3600 * 1000
    t0 = now_ms()
    d = ctx3.settings.backups_dir
    ahead = backup.create_backup(ctx3.db, d, t0 + day)
    after_rollback = backup.create_backup(ctx3.db, d, t0)
    # Act: 時計が両方の時刻を過ぎた後の並び・期日の判定・世代管理
    order = backup.list_backups(d)
    due = scheduler.backup_due(ctx3, t0 + day + 3600 * 1000)
    pruned = backup.prune_backups(d, keep=1)
    # Assert: 戻った後の世代が最新のまま（復元元は末尾から選ぶ）。期日はそれから 25 時間で来て、世代管理でも残る
    assert order == [ahead, after_rollback]
    assert due is True
    assert pruned == 1 and backup.list_backups(d) == [after_rollback]


async def test_rebuild_from_recordings(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        before = {c.sequence_no: c.sha256 for c in repo.list_chunks(conn, "m-1")}
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")                            # CASCADE で chunks も消える
        assert repo.get_meeting(conn, "m-1") is None
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
        after = {c.sequence_no: c.sha256 for c in repo.list_chunks(conn, "m-1")}
    assert report.meetings_created == 1 and report.chunks_created == 2 and report.skipped_files == []
    assert m is not None and m.local_user_id == "local" and m.status == "finalized" and m.title == "t"
    assert after == before
    assert report.owners_without_user == []          # 単一利用者の local は users に行が無くても見える


@pytest.mark.parametrize("row_kept", [True, False])
async def test_rebuild_puts_back_an_interrupted_delete_first(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, row_kept: bool) -> None:
    """削除の途中で落ちたデータディレクトリの rebuild は、行の残っている会議の録音を先に戻し（Phase 2 §10.4）、Chunk を missing にしない。
    削除した会議は復元せず、録音は次の serve の後始末まで残す（トランザクションの中では、行の削除がディスクに残ったことを確かめられない）。"""
    # Arrange: 録音を退けた後に落ちた（row_kept：行の削除のコミットの前、それ以外：後）
    await _completed_meeting(client3, runner3, ctx3)
    recordings = ctx3.settings.recordings_dir
    async with ctx3.db.write() as conn:
        deletion.set_aside(recordings, recordings / "local" / "m-1", repo.get_meeting(conn, "m-1").generation)
        if not row_kept:
            repo.delete_meeting(conn, "m-1")
    # Act
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        meetings = conn.execute("SELECT id, local_user_id FROM meetings").fetchall()
        chunks = repo.list_chunks(conn, "m-1")
    # Assert
    assert (report.meetings_created, report.chunks_marked_missing, report.owners_without_user) == (0, 0, [])
    assert [tuple(m) for m in meetings] == ([("m-1", "local")] if row_kept else [])
    assert [(ctx3.settings.data_dir / c.local_path).is_file() for c in chunks] == ([True, True] if row_kept else [])
    assert len(list(recordings.rglob("*.wav"))) == 2
    # serve の起動時の後始末が、行の無い会議の録音だけを消す
    with ctx3.db.read() as conn:
        deletion.settle_deletions(conn, recordings, lambda m: recordings / m.local_user_id / m.id)
    assert len(list(recordings.rglob("*.wav"))) == (2 if row_kept else 0)


def _recorded_files(settings: Settings) -> dict[str, bytes]:
    root = settings.recordings_dir
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


async def _database_lost_after_the_meeting_was_recorded_again(client3: httpx.AsyncClient, ctx3: AppContext, settings: Settings,
                                                              monkeypatch: pytest.MonkeyPatch, leftover: bool, freq: float = 880.0,
                                                              count: int = 3) -> tuple[str, str]:
    """2 件の会議のバックアップの後、会議を削除し、同じ ID で count 件の録音をして確定した後に、DB が壊れた状態。戻り値は前と後の会議の世代。

    leftover：前の録音は消し終えず、.deleted に残っている（削除のコミットの後、録音を消すところで失敗した）。
    freq：後の録音の音の高さ。440 なら、初めの 2 件は前の録音と同じ内容になる（ブラウザが同じ録音を送り直した）
    """
    async def record(count: int, freq: float) -> str:
        await create_meeting(client3)
        for seq in range(count):
            assert (await put_chunk(client3, "m-1", seq, sine_pcm(1, freq=freq))).status_code == 201
        assert (await finalize(client3, "m-1", mic=count)).status_code == 200
        return str((await client3.get("/v1/meetings/m-1")).json()["generation"])

    def refuse(path: Path) -> None:
        raise PermissionError(13, "in use", str(path))
    older = await record(2, 440.0)
    assert backup.create_backup(ctx3.db, settings.backups_dir) is not None
    with monkeypatch.context() as m:
        if leftover:
            m.setattr(deletion.shutil, "rmtree", refuse)
        deleted = await client3.delete("/v1/meetings/m-1", headers={"If-Match": older})
    assert deleted.status_code == (500 if leftover else 204)
    newer = await record(count, freq)
    ctx3.db.close()
    for suffix in ("-wal", "-shm"):
        settings.db_path.with_name(settings.db_path.name + suffix).unlink(missing_ok=True)
    settings.db_path.write_bytes(b"garbage" * 100)
    return older, newer


@pytest.mark.parametrize("leftover", [True, False])
async def test_recovery_keeps_recordings_of_two_generations_apart(
        client3: httpx.AsyncClient, ctx3: AppContext, settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], leftover: bool) -> None:
    """古いバックアップから戻った会議と、同じ ID で録り直した別の世代の録音を混ぜない。退けた録音を合わせず（合わせると、DB を元に戻しても
    分けられない）、録り直した Chunk を古い会議に登録しない。何が起きたかと、録り直した録音を取り戻す手順を知らせる。"""
    from minutes_local import __main__ as cli
    # Arrange
    older, newer = await _database_lost_after_the_meeting_was_recorded_again(client3, ctx3, settings, monkeypatch, leftover)
    before = _recorded_files(settings)
    # Act: serve の起動と同じ順（復元と作り直し → 途中で落ちた削除の後始末）
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    try:
        with c.db.read() as conn:
            deletion.settle_deletions(conn, settings.recordings_dir, lambda m: settings.recordings_dir / m.local_user_id / m.id)
            meeting = repo.get_meeting(conn, "m-1")
            chunks = repo.list_chunks(conn, "m-1")
        # Assert: ファイルは 1 つも動かず、古い会議は自分の 2 件だけを（読めないものとして）持つ
        assert _recorded_files(settings) == before
        assert meeting is not None
        assert meeting.generation == older
        assert [(chunk.sequence_no, chunk.save_status) for chunk in chunks] == [(0, "missing"), (1, "missing")]
        assert c.recovery is not None
        assert c.recovery.rebuilt.other_recordings == ["recordings/local/m-1"]
        cli._warn_recovery(c.recovery, settings.db_path)
        assert "recordings/local/m-1" in capsys.readouterr().err
        # Act: 案内と違い、ディレクトリを移さずに古い会議を削除してから作り直す（内容が 1 つも重ならなければ、録り直した録音は消えない）
        async with c.db.write() as conn:
            registered = deletion.registered_audio(conn, "m-1")
            repo.delete_meeting(conn, "m-1")
            deletion.set_aside(settings.recordings_dir, settings.recordings_dir / "local" / "m-1", older, registered)
        deletion.discard(settings.recordings_dir, older)
        with c.db.write_sync() as conn:
            report = rebuild(conn, settings.data_dir, c.codec)
            recovered = repo.get_meeting(conn, "m-1")
            recovered_chunks = repo.list_chunks(conn, "m-1")
        # Assert: 録り直した会議が、元の世代のまま 3 件そろって戻る
        assert report.other_recordings == []
        assert recovered is not None
        assert (recovered.generation, recovered.status) == (newer, "finalized")
        assert [(chunk.sequence_no, chunk.save_status) for chunk in recovered_chunks] == [(0, "verified"), (1, "verified"), (2, "verified")]
    finally:
        c.stt.shutdown()
        c.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


@pytest.mark.parametrize(("leftover", "count"), [(True, 3), (False, 3), (False, 2)])
async def test_recording_sent_again_with_the_same_audio_is_recovered_by_moving_it_aside(
        client3: httpx.AsyncClient, ctx3: AppContext, settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], leftover: bool, count: int) -> None:
    """案内の手順（ディレクトリを recordings/ の外へ移してから古い会議を削除し、戻して作り直す）で、後の録音がそろって戻る。
    後の録音が前と同じ内容を含む（ブラウザが同じ録音を送り直した）と、移さない削除は、一部だけ同じなら断られ、すべて同じなら（count が 2）成功して
    後の録音も消す。失敗してから移すのでは間に合わないので、案内は必ず先に移させる。"""
    from minutes_local import __main__ as cli
    from tests.conftest import _client_for
    # Arrange
    older, newer = await _database_lost_after_the_meeting_was_recorded_again(client3, ctx3, settings, monkeypatch, leftover, freq=440.0, count=count)
    before = _recorded_files(settings)
    directory, aside = settings.recordings_dir / "local" / "m-1", settings.data_dir / "m-1.newer"

    def settle(c: AppContext) -> None:
        with c.db.read() as conn:
            deletion.settle_deletions(conn, settings.recordings_dir, lambda m: settings.recordings_dir / m.local_user_id / m.id)
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    api = await _client_for(c)
    try:
        settle(c)
        assert c.recovery is not None
        cli._warn_recovery(c.recovery, settings.db_path)
        warning = capsys.readouterr().err
        steps = [warning.find(step) for step in ("move the directory out of recordings/", "delete the restored meeting", "move the directory back",
                                                 "doctor --rebuild")]
        assert -1 not in steps and steps == sorted(steps)
        if count == 3:
            # Act / Assert: 移さない削除は断られ、何も動かない
            refused = await api.delete("/v1/meetings/m-1", headers={"If-Match": older})
            assert refused.status_code == 500
            assert _recorded_files(settings) == before
        # Assert: 行には、前の会議の 2 件だけがある（内容が同じなので読める）
        with c.db.read() as conn:
            assert [(chunk.sequence_no, chunk.save_status) for chunk in repo.list_chunks(conn, "m-1")] == [(0, "verified"), (1, "verified")]
        # Act: 案内の手順
        directory.rename(aside)
        settle(c)
        assert (await api.delete("/v1/meetings/m-1", headers={"If-Match": older})).status_code == 204
        aside.rename(directory)
        with c.db.write_sync() as conn:
            report = rebuild(conn, settings.data_dir, c.codec)
            recovered = repo.get_meeting(conn, "m-1")
            recovered_chunks = repo.list_chunks(conn, "m-1")
        # Assert
        assert report.other_recordings == []
        assert recovered is not None
        assert recovered.generation == newer
        assert [(chunk.sequence_no, chunk.save_status) for chunk in recovered_chunks] == [(seq, "verified") for seq in range(count)]
        assert _recorded_files(settings) == {name: data for name, data in before.items() if not name.startswith(deletion.DELETED_DIR)}
    finally:
        await api.aclose()
        c.stt.shutdown()
        c.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


async def test_recovery_does_not_register_chunks_it_cannot_attribute(
        client3: httpx.AsyncClient, ctx3: AppContext, settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """控えが失われて世代が分からなくても、退けた録音を戻せなかった会議には、そこにある未登録の Chunk を足さない（別の世代の録音かもしれない）。"""
    # Arrange
    await _database_lost_after_the_meeting_was_recorded_again(client3, ctx3, settings, monkeypatch, leftover=True)
    (settings.recordings_dir / "local" / "m-1" / "meeting.json").unlink()
    before = _recorded_files(settings)
    # Act
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    # Assert
    try:
        with c.db.read() as conn:
            chunks = repo.list_chunks(conn, "m-1")
        assert _recorded_files(settings) == before
        assert [chunk.sequence_no for chunk in chunks] == [0, 1]
        assert c.recovery is not None
        assert c.recovery.rebuilt.other_recordings == ["recordings/local/m-1"]
    finally:
        c.stt.shutdown()
        c.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


@pytest.mark.parametrize("taken", [False, True])
async def test_rebuilt_meeting_keeps_the_generation_of_its_recording(client3: httpx.AsyncClient, ctx3: AppContext, taken: bool) -> None:
    """作り直した行は、控えの世代を引き継ぐ。振り直すと、次の rebuild と削除が、その会議の録音を別の世代のものとみなす。
    同じ世代の会議が既にあれば（手で書き換えた控え）引き継がない。世代は会議ごとに 1 つ。"""
    # Arrange
    await create_meeting(client3)
    await create_meeting(client3, "m-2")
    assert (await put_chunk(client3, "m-1", 0, sine_pcm(1))).status_code == 201
    generation = (await client3.get(f"/v1/meetings/{'m-2' if taken else 'm-1'}")).json()["generation"]
    snapshot = ctx3.settings.recordings_dir / "local" / "m-1" / "meeting.json"
    snapshot.write_text(json.dumps({**json.loads(snapshot.read_text(encoding="utf-8")), "generation": generation}), encoding="utf-8")
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
    # Act
    with ctx3.db.write_sync() as conn:
        rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        rebuilt = repo.get_meeting(conn, "m-1")
        again = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
    # Assert
    assert rebuilt is not None
    assert (rebuilt.generation == generation) is not taken
    assert again.other_recordings == (["recordings/local/m-1"] if taken else [])


async def test_rebuild_reports_owners_without_user(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """users に行の無い利用者の階層から復元した会議は、その所有者 ID を報告する（どのトークンからも見えない。§2.4）。"""
    # Arrange: DB を失って users も空。録音は利用者 u-gone の階層にある
    await _completed_meeting(client3, runner3, ctx3)
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
    recordings = ctx3.settings.data_dir / "recordings"
    (recordings / "u-gone").mkdir()
    os.replace(recordings / "local" / "m-1", recordings / "u-gone" / "m-1")
    # Act
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert
    assert report.meetings_created == 1 and m is not None and m.local_user_id == "u-gone"
    assert report.owners_without_user == ["u-gone"]
    # Act / Assert: その利用者を含むバックアップから users が戻れば、もう報告しない
    with ctx3.db.write_sync() as conn:
        conn.execute("INSERT INTO users (id, name, token_hash, created_at) VALUES ('u-gone', 'gone', 'h', 0)")
        again = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
    assert again.owners_without_user == []


async def test_rebuild_relinks_chunk_compressed_after_backup(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """古いバックアップから戻した行が圧縮で消えた WAV を指していても、同じ音声の圧縮ファイルへ向け直す。内容の合わないファイルは指さない。"""
    # Arrange: 圧縮を終えた後、行だけを圧縮前（バックアップの時点）に戻す。2 つ目の Chunk の圧縮ファイルは壊す
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        old_rows = sorted(repo.list_chunks(conn, "m-1"), key=lambda c: c.sequence_no)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        for c in old_rows:
            repo.update_chunk(conn, c.id, local_path=c.local_path, codec="wav", sha256_flac=None, size_bytes=c.size_bytes)
    broken = (ctx3.settings.data_dir / old_rows[1].local_path).with_suffix(".fake")
    broken.write_bytes(b"garbage")
    # Act
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        good = repo.get_chunk(conn, old_rows[0].id)
        bad = repo.get_chunk(conn, old_rows[1].id)
    # Assert: 行は作り直さずに向け直し、壊れた方は missing にする
    assert (report.chunks_created, report.chunks_relinked, report.chunks_marked_missing) == (0, 1, 1)
    assert good is not None and good.local_path.endswith(".fake") and good.codec == "fake" and good.save_status == "verified"
    assert len(read_pcm(ctx3.settings.data_dir, good.local_path, good.sha256, FakeCodec())) == 960000
    assert bad is not None and bad.local_path == old_rows[1].local_path and bad.save_status == "missing"


async def test_rebuild_relinks_only_when_existing_recording_is_corrupt(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                       runner3: JobRunner) -> None:
    """行が指すファイルが残っていても壊れていれば、検証した別のファイルへ向け直す。健全なら向け直さない。代わりがなければ missing。"""
    # Arrange: 圧縮後に行だけを圧縮前（WAV）に戻す。1 つ目の WAV は壊れたまま残り、2 つ目の WAV は元の内容で残っている
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        old_rows = sorted(repo.list_chunks(conn, "m-1"), key=lambda c: c.sequence_no)
    intact_wav = (data_dir / old_rows[1].local_path).read_bytes()
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        for c in old_rows:
            repo.update_chunk(conn, c.id, local_path=c.local_path, codec="wav", sha256_flac=None, size_bytes=c.size_bytes)
    (data_dir / old_rows[0].local_path).write_bytes(b"garbage")
    (data_dir / old_rows[1].local_path).write_bytes(intact_wav)
    # Act
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, data_dir, ctx3.codec)
        first = repo.get_chunk(conn, old_rows[0].id)
        second = repo.get_chunk(conn, old_rows[1].id)
    # Assert: 壊れた方だけを圧縮ファイルへ向け直し、健全な WAV を指す方はそのまま
    assert (report.chunks_relinked, report.chunks_marked_missing) == (1, 0)
    assert first is not None and first.local_path.endswith(".fake") and first.save_status == "verified"
    assert second is not None and second.local_path == old_rows[1].local_path and second.save_status == "verified"
    # Act: 2 つ目の WAV も壊し、代わりの圧縮ファイルを消す
    (data_dir / old_rows[1].local_path).write_bytes(b"garbage")
    (data_dir / old_rows[1].local_path).with_suffix(".fake").unlink()
    with ctx3.db.write_sync() as conn:
        again = rebuild(conn, data_dir, ctx3.codec)
        second = repo.get_chunk(conn, old_rows[1].id)
        first = repo.get_chunk(conn, old_rows[0].id)
    # Assert: 代わりがなければ missing。向け直した 1 つ目は健全なので、壊れた WAV へ戻さない
    assert (again.chunks_relinked, again.chunks_marked_missing) == (0, 1)
    assert second is not None and second.save_status == "missing"
    assert first is not None and first.local_path.endswith(".fake") and first.save_status == "verified"


async def test_rebuild_keeps_end_time_from_phase2_snapshot(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """meeting.json の終了時刻のキーは Phase 1/2 と同じ endedAtEpochMs。移行 012 で移した Phase 2 の控えからも、rebuild は終了時刻を失わない。"""
    await _completed_meeting(client3, runner3, ctx3)
    path = ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json"
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    assert "endedAt" not in snapshot and snapshot["endedAtEpochMs"] is not None          # Phase 2 §21.2 の確定 API と同じキー
    for key in ("localUserId", "chunks"):                                                # Phase 2 の控えにはない項目を落とす
        del snapshot[key]
    path.write_text(json.dumps(snapshot), encoding="utf-8")
    async with ctx3.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
    with ctx3.db.write_sync() as conn:
        rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    assert m is not None and m.ended_at == snapshot["endedAtEpochMs"] and m.ended_at is not None


def _rewrite_snapshot_and_rebuild(ctx3: AppContext, **fields: object) -> tuple[RebuildReport, Meeting | None]:
    """meeting.json の項目を書き換え、DB 行を消してから rebuild する。"""
    path = ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json"
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    snapshot.update(fields)
    path.write_text(json.dumps(snapshot), encoding="utf-8")
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        return report, repo.get_meeting(conn, "m-1")


async def test_rebuild_keeps_valid_stop_pair(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """有効な停止理由と検出時刻の組は、rebuild 後もそのまま残る。"""
    await _completed_meeting(client3, runner3, ctx3)
    report, m = _rewrite_snapshot_and_rebuild(ctx3, stopReason="mic_ended", stopDetectedAtEpochMs=1_700_000_000_000)
    assert report.meetings_created == 1 and report.skipped_files == []
    assert m is not None and m.stop_reason == "mic_ended" and m.stop_detected_at == 1_700_000_000_000


@pytest.mark.parametrize(("reason", "detected"), [
    ("unplugged", 1),                 # 未知の停止理由
    ("manual", -1),                   # 範囲外（負）
    ("manual", 2**63),                # 範囲外（SQLite INTEGER 超過）
    ("manual", True),                 # bool は int のサブクラスだが時刻ではない
    ("manual", "1"),                  # 文字列
    (None, 1),                        # 片方だけ
])
async def test_rebuild_drops_malformed_stop_pair(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                 reason: object, detected: object) -> None:
    """不正な停止理由・検出時刻は組ごと None にし、rebuild 全体を止めない（会議と Chunk は復元する）。"""
    await _completed_meeting(client3, runner3, ctx3)
    report, m = _rewrite_snapshot_and_rebuild(ctx3, stopReason=reason, stopDetectedAtEpochMs=detected)
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert m is not None and m.status == "finalized" and m.stop_reason is None and m.stop_detected_at is None


@pytest.mark.parametrize("ended", [-1, 2**63, True, "1700000000000", 1.5])
async def test_rebuild_drops_malformed_end_time(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, ended: object) -> None:
    """SQLite INTEGER に入らない・整数でない終了時刻は None にし、rebuild 全体を止めない（会議と Chunk は復元する）。
    確定したかが分からないので、会議は recording に戻す（不正な終了時刻を確定の根拠にしない。§20 _restored_status）。"""
    # Arrange / Act
    await _completed_meeting(client3, runner3, ctx3)
    report, m = _rewrite_snapshot_and_rebuild(ctx3, endedAtEpochMs=ended)
    # Assert
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert m is not None and m.status == "recording" and m.ended_at is None


async def test_audio_lost_after_the_file_check_is_reported_for_resync(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の後・確定の前に欠けた Chunk は、確定を断るときに missing にし、GET /chunks で再送の対象に出す（§20.2）。"""
    # Arrange: 照合は通り、確定のロックを取る前にファイルが消える
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(1))
    with ctx3.db.read() as conn:
        path = ctx3.settings.data_dir / repo.list_chunks(conn, "m-1")[0].local_path

    def intact_then_removed(_data_dir: Path, _chunk: object) -> bool:
        path.unlink()
        return True
    # Act
    with monkeypatch.context() as m:
        m.setattr("minutes_local.jobs.pipeline.chunk_file_intact", intact_then_removed)
        r = await finalize(client3, "m-1", mic=1)
    # Assert
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    assert (await client3.get("/v1/meetings/m-1/chunks")).json()["chunks"][0]["registered"] is False
    assert (await put_chunk(client3, "m-1", 0, sine_pcm(1))).status_code == 200
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200


async def test_missing_chunk_is_reported_for_resync(client3: httpx.AsyncClient, ctx3: AppContext) -> None:
    await create_meeting(client3)
    pcm = sine_pcm(30)
    await put_chunk(client3, "m-1", 0, pcm)
    with ctx3.db.read() as conn:
        c = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    (ctx3.settings.data_dir / c.local_path).unlink()                                    # ディスク障害を再現
    r = await finalize(client3, "m-1", mic=1)
    assert r.status_code == 409
    listed = (await client3.get("/v1/meetings/m-1/chunks")).json()["chunks"]
    assert listed[0]["registered"] is False                                             # ブラウザ側が逆同期する契機
    r2 = await put_chunk(client3, "m-1", 0, pcm)                                        # 逆同期（同一内容の再 PUT）
    assert r2.status_code == 200 and r2.json()["registered"] is True
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200


def test_flac_codec_roundtrip_is_bit_exact() -> None:
    """実コーデック（libsndfile）。往復で PCM が 1 ビットも変わらず、壊れた入力は ValueError になる（extras 未導入なら skip）。"""
    pytest.importorskip("soundfile")
    from minutes_local.storage.codec import FlacCodec
    # Arrange: 極値（-32768 / 32767）を含む 1 秒
    codec = FlacCodec()
    pcm = sine_pcm(1) + (-32768).to_bytes(2, "little", signed=True) + (32767).to_bytes(2, "little", signed=True)
    # Act
    encoded = codec.encode(pcm)
    # Assert
    assert codec.decode(encoded) == pcm and len(encoded) < len(pcm)
    for broken in (b"", b"xx", encoded[: len(encoded) // 2]):
        with pytest.raises(ValueError):
            codec.decode(broken)


def test_flac_decode_rejects_non_mono_before_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    """モノラル以外の FLAC は、復号（チャンネル数ぶんの確保）の前に ValueError で断る。上限はモノラル前提なので、読んでから先頭の
    チャンネルだけを使うと上限の何倍も確保する（extras 未導入なら skip）。"""
    sf = pytest.importorskip("soundfile")
    import numpy as np
    from minutes_local.storage.codec import FlacCodec
    # Arrange: 8 チャンネルの FLAC。復号に進めば失敗するようにする
    buf = io.BytesIO()
    sf.write(buf, np.zeros((1600, 8), dtype=np.int16), 16000, format="FLAC", subtype="PCM_16")
    codec = FlacCodec()

    def no_decode(*args: object, **kwargs: object) -> object:
        raise AssertionError("must not decode a non-mono file")

    monkeypatch.setattr(sf.SoundFile, "read", no_decode)
    monkeypatch.setattr(sf, "read", no_decode)
    # Act / Assert
    with pytest.raises(ValueError, match="channel"):
        codec.decode(buf.getvalue(), max_samples=1600)


@pytest.mark.parametrize("kind", ["wav", "fake", "flac"])
def test_read_pcm_rejects_audio_longer_than_limit_before_decoding_all(tmp_path: Path, kind: str) -> None:
    """max_samples を超える音声は、全量を PCM にする前に PcmTooLongError で断る（話者分離のタイムラインの上限。§11 _load_and_diarize）。
    上限以内なら従来どおり読む。圧縮ファイルの復号は上限 + 1 サンプルで止める（ヘッダの長さを信じない）"""
    codec: object = None
    if kind == "flac":
        pytest.importorskip("soundfile")
        from minutes_local.storage.codec import FlacCodec
        codec = FlacCodec()
    elif kind == "fake":
        codec = FakeCodec()
    # Arrange: 1 秒（16000 サンプル）の音声
    pcm = sine_pcm(1)
    data = build_wav(pcm) if codec is None else codec.encode(pcm)  # type: ignore[attr-defined]
    name = "a.wav" if codec is None else f"a{codec.extension}"  # type: ignore[attr-defined]
    (tmp_path / name).write_bytes(data)
    # Act / Assert: 上限が長さちょうどなら読める。1 サンプル足りなければ断る
    assert read_pcm(tmp_path, name, None, codec, max_samples=16000) == pcm  # type: ignore[arg-type]
    with pytest.raises(PcmTooLongError):
        read_pcm(tmp_path, name, None, codec, max_samples=15999)  # type: ignore[arg-type]
    if codec is not None:
        # 復号そのものも上限 + 1 サンプルで止まる（全量を確保しない）
        assert len(codec.decode(data, max_samples=100)) == 101 * 2  # type: ignore[attr-defined]


def test_read_pcm_bounds_compressed_file_read_before_decoding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """圧縮ファイルは、上限に対する最悪の符号化の大きさ（codec.max_encoded_bytes）を超えて読まず、復号の前に PcmTooLongError で断る。
    ヘッダの長さ（FakeCodec の n）は見ない。全量を読み込まない（Path.read_bytes を使わない）"""
    # Arrange: ヘッダは 1 秒と書いてあるが、後ろに大きなごみが続くファイル
    codec = FakeCodec()
    name = "a.fake"
    (tmp_path / name).write_bytes(codec.encode(sine_pcm(1)) + b"\x00" * 1_000_000)

    def no_full_read(self: Path) -> bytes:
        raise AssertionError("read_pcm must not read the whole file")

    def no_decode(self: FakeCodec, data: bytes, max_samples: int | None = None) -> bytes:
        raise AssertionError("decode must not run on an oversized file")

    monkeypatch.setattr(Path, "read_bytes", no_full_read)
    monkeypatch.setattr(FakeCodec, "decode", no_decode)
    # Act / Assert
    with pytest.raises(PcmTooLongError):
        read_pcm(tmp_path, name, None, codec, max_samples=16000)


def test_flac_worst_case_bound_admits_incompressible_audio(tmp_path: Path) -> None:
    """圧縮の効かない音声（白色雑音）の FLAC も、長さちょうどの上限なら読める（通常の符号化の余分を見込んだ上限。§16 max_encoded_bytes）。"""
    pytest.importorskip("soundfile")
    from minutes_local.storage.codec import FlacCodec
    # Arrange
    codec = FlacCodec()
    pcm = os.urandom(32000)
    data = codec.encode(pcm)
    (tmp_path / "a.flac").write_bytes(data)
    # Act / Assert: 符号化した大きさは上限の中にあり、読める
    assert len(data) <= codec.max_encoded_bytes(16000)
    assert read_pcm(tmp_path, "a.flac", None, codec, max_samples=16000) == pcm


# ---- 圧縮と読み取りの競合 ----

async def _compress_job(ctx3: AppContext, seq: int = 0):  # type: ignore[no-untyped-def]
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", seq)
        job = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "compress_chunk" and j.chunk_id == chunk.id)
    return chunk, job


async def test_reader_follows_chunk_replaced_by_compression(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """読み取りの直前に圧縮でファイルが置き換わっても、行を読み直して新しいパスから読む（Chunk を欠損にしない）。"""
    # Arrange: 圧縮前に読んだ行（WAV のパス）を持ったまま、圧縮が終わる
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        stale = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    assert not (ctx3.settings.data_dir / stale.local_path).exists()
    # Act
    pcm = read_chunk_pcm(ctx3, stale)
    # Assert
    assert len(pcm) == 960000


async def test_reader_follows_chunk_replaced_between_exists_and_read(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                    runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """read_pcm の存在確認の後に圧縮が WAV を消して OSError になっても、行を読み直して新しいパスから読む。"""
    # Arrange: 圧縮前の行を持ったまま圧縮を終え、古いパスの読み取りは存在確認を通った後の FileNotFoundError にする
    from minutes_local.jobs import handlers as handlers_module
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        stale = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    real = handlers_module.read_pcm

    def racing(data_dir: Path, relative_path: str, *args: object, **kwargs: object) -> bytes:
        if relative_path == stale.local_path:
            raise FileNotFoundError(relative_path)
        return real(data_dir, relative_path, *args, **kwargs)  # type: ignore[arg-type]
    monkeypatch.setattr(handlers_module, "read_pcm", racing)
    # Act
    pcm = read_chunk_pcm(ctx3, stale)
    # Assert
    assert len(pcm) == 960000


async def test_reader_lookup_off_loop_does_not_use_shared_read_conn(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                    runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """イベントループの外の読み取り（_read_off_loop）で行を読み直すときは、共有の _read_conn（ctx.db.read()）を使わない。
    共有の接続の上で止まると、ループ側の読み取り（API・SSE・heartbeat）がその接続を待ってループごと止まり、打ち切りも働かない。"""
    # Arrange: 圧縮前の行を持ったまま圧縮を終える。ctx.db.read() を呼んだスレッドを記録する
    from minutes_local.jobs import handlers as handlers_module
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        stale = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    real_read = ctx3.db.read
    callers: list[str] = []

    @contextmanager
    def recording_read() -> Iterator[sqlite3.Connection]:
        callers.append(threading.current_thread().name)
        with real_read() as conn:
            yield conn
    monkeypatch.setattr(ctx3.db, "read", recording_read)
    # Act: ジョブと同じく、イベントループの外のデーモンのスレッドで読む
    pcm = await handlers_module._read_off_loop(lambda: read_chunk_pcm(ctx3, stale), stale.id)
    # Assert: 新しいパスから読めて、読み直しは読み取りのスレッドから共有の接続を使っていない
    assert len(pcm) == 960000
    assert "chunk-read" not in callers


@pytest.mark.parametrize("readable_on_recheck", [True, False])
async def test_vad_rechecks_chunk_when_read_raises_os_error(client3: httpx.AsyncClient, ctx3: AppContext,
                                                            monkeypatch: pytest.MonkeyPatch, readable_on_recheck: bool) -> None:
    """VAD の読み取りが OSError（権限・取り外し）でも、読めない WAV と同じく修復を確かめ直す。読めれば VAD を続け、読めなければ
    missing にして INVALID_AUDIO で止める（OSError のまま投げると missing にならず、再試行を回数切れまで繰り返す）。"""
    # Arrange: vad ジョブを lease し、その Chunk の 1 回目の読み取りを PermissionError にする
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import InvalidAudioError
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200
    async with ctx3.db.write() as conn:
        vad = repo_phase3.lease_job_fair(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None

    def unreadable(*_args: object, **_kwargs: object) -> bytes:
        raise PermissionError("denied")
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", unreadable)
    if not readable_on_recheck:
        monkeypatch.setattr(handlers_module, "read_pcm", unreadable)
    # Act
    if readable_on_recheck:
        await handlers_module.handle_vad(ctx3, vad)
    else:
        with pytest.raises(InvalidAudioError):
            await handlers_module.handle_vad(ctx3, vad)
    # Assert
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    if readable_on_recheck:
        assert chunk.save_status != "missing" and chunk.stt_status != "pending"
    else:
        assert chunk.save_status == "missing"


@pytest.mark.parametrize("readable_on_recheck", [True, False])
async def test_stt_rechecks_chunk_when_read_raises_os_error(client3: httpx.AsyncClient, ctx3: AppContext,
                                                            monkeypatch: pytest.MonkeyPatch, readable_on_recheck: bool) -> None:
    """STT（_run_stt）の読み取りが OSError でも、VAD と同じく修復を確かめ直す。読めれば STT を続け、読めなければ missing にして
    INVALID_AUDIO で止める（OSError のまま投げると INTERNAL で再試行を回数切れまで繰り返し、Chunk も missing にならない）。"""
    # Arrange: VAD を済ませて transcribe ジョブを lease し、その Chunk の 1 回目の読み取りを PermissionError にする
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import InvalidAudioError
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200
    async with ctx3.db.write() as conn:
        vad = repo_phase3.lease_job_fair(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers_module.handle_vad(ctx3, vad)
    async with ctx3.db.write() as conn:
        job = repo_phase3.lease_job_fair(conn, "w-1", ["transcribe_chunk"], now_ms())
        assert job is not None

    def unreadable(*_args: object, **_kwargs: object) -> bytes:
        raise PermissionError("denied")
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", unreadable)
    if not readable_on_recheck:
        monkeypatch.setattr(handlers_module, "read_pcm", unreadable)
    # Act
    if readable_on_recheck:
        await handlers_module.handle_transcribe(ctx3, job)
    else:
        with pytest.raises(InvalidAudioError):
            await handlers_module.handle_transcribe(ctx3, job)
    # Assert
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, job.chunk_id or "")
    assert chunk is not None
    if readable_on_recheck:
        assert chunk.save_status != "missing" and chunk.stt_status == "completed"
    else:
        assert chunk.save_status == "missing"


async def test_live_stt_read_failure_does_not_mark_chunk_missing(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """Live STT（_run_stt の with_overlap=False）は読めなくても save_status を変えない。欠損の判定は確定の VAD・STT に任せる。
    確かめ直しでも読めない状態で missing にすると、後で読めるようになっても確定の処理がその Chunk を欠損として扱う。"""
    # Arrange: Live を有効にして Chunk を置き、live ジョブを lease する。読み取りと確かめ直しの両方を PermissionError にする
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import InvalidAudioError
    await create_meeting(client3)
    assert (await client3.put("/v1/meetings/m-1/live", json={"enabled": True})).json()["allowed"] is True
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    async with ctx3.db.write() as conn:
        live_job = repo_phase3.lease_job_fair(conn, "w-1", ["live_transcribe_chunk"], now_ms())
        assert live_job is not None
    with ctx3.db.read() as conn:
        before = repo.get_chunk(conn, live_job.chunk_id or "")
    assert before is not None

    def unreadable(*_args: object, **_kwargs: object) -> bytes:
        raise PermissionError("denied")
    original_read_chunk_pcm, original_read_pcm = handlers_module.read_chunk_pcm, handlers_module.read_pcm
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", unreadable)
    monkeypatch.setattr(handlers_module, "read_pcm", unreadable)
    # Act: Live は読めずに止まる
    with pytest.raises(InvalidAudioError):
        await handlers_module.handle_live_transcribe(ctx3, live_job)
    # Assert: save_status は変わらない
    with ctx3.db.read() as conn:
        after_live = repo.get_chunk(conn, live_job.chunk_id or "")
    assert after_live is not None and after_live.save_status == before.save_status
    # Act: 読めるようになった後の確定の VAD
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", original_read_chunk_pcm)
    monkeypatch.setattr(handlers_module, "read_pcm", original_read_pcm)
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200
    async with ctx3.db.write() as conn:
        vad = repo_phase3.lease_job_fair(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers_module.handle_vad(ctx3, vad)
    # Assert: 確定の VAD はその Chunk を読んで進む
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None and chunk.save_status != "missing" and chunk.stt_status != "pending"


async def test_compress_does_not_switch_after_job_was_withdrawn(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """STT の再実行がジョブを消した後は、実行中だった圧縮が Chunk を切り替えない（WAV のまま、圧縮ファイルも残さない）。"""
    # Arrange: 圧縮ジョブを lease した後で、再実行がジョブを行ごと消す
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    async with ctx3.db.write() as conn:
        job = repo_phase3.lease_job_fair(conn, "w-old", ["compress_chunk"], now_ms())
        assert job is not None
        conn.execute("DELETE FROM processing_jobs WHERE id = ?", (job.id,))
    # Act
    await handle_compress(ctx3, job)
    # Assert
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, job.chunk_id)
    path = ctx3.settings.data_dir / chunk.local_path
    assert chunk.codec == "wav" and path.exists() and not path.with_suffix(".fake").exists()


async def test_compress_read_runs_off_event_loop_and_times_out(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """圧縮の WAV の読み取りも、VAD・STT と同じくデーモンのスレッドで行い、打ち切って TIMEOUT にする（Chunk は WAV のまま）。"""
    # Arrange: 圧縮ジョブを lease し、WAV の読み取りが止まる
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import JobTimeoutError
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    async with ctx3.db.write() as conn:
        job = repo_phase3.lease_job_fair(conn, "w-1", ["compress_chunk"], now_ms())
        assert job is not None
    release = threading.Event()
    readers: list[threading.Thread] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        readers.append(threading.current_thread())
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers_module, "read_pcm", hanging)
    monkeypatch.setattr(handlers_module, "_compress_read_slots", threading.BoundedSemaphore(4), raising=False)
    monkeypatch.setattr(handlers_module, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    try:
        # Act
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handle_compress(ctx3, job), 5)
    finally:
        release.set()
    # Assert
    assert readers and all(t is not threading.main_thread() and t.daemon for t in readers)
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, job.chunk_id)
    assert chunk is not None and chunk.codec == "wav" and (ctx3.settings.data_dir / chunk.local_path).exists()


async def test_stalled_compress_reads_leave_read_slots_for_final_jobs(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """止まった圧縮の読み取りは圧縮の枠だけを占め、確定のジョブ（VAD・STT）の読み取りの枠（_read_slots）を残す。"""
    # Arrange: 枠はどちらも 1。圧縮の WAV の読み取りが止まり、打ち切った後もスレッドが枠を持ったまま残る
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import JobTimeoutError
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    async with ctx3.db.write() as conn:
        job = repo_phase3.lease_job_fair(conn, "w-1", ["compress_chunk"], now_ms())
        assert job is not None
    release = threading.Event()

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers_module, "read_pcm", hanging)
    monkeypatch.setattr(handlers_module, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers_module, "_compress_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers_module, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    try:
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handle_compress(ctx3, job), 5)
        # Act: 止まった圧縮の読み取りが残ったまま、確定のジョブの読み取りをする
        pcm = await asyncio.wait_for(handlers_module._read_off_loop(lambda: b"final", "vad"), 5)
    finally:
        release.set()
    # Assert: 枠不足の TIMEOUT にならずに読める
    assert pcm == b"final"


async def test_stalled_live_reads_leave_read_slots_for_final_jobs(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """止まった Live STT の読み取りは Live の枠だけを占め、確定のジョブ（VAD・STT）の読み取りの枠（_read_slots）を残す。"""
    # Arrange: 枠はどちらも 1。Live の Chunk の読み取りが止まり、打ち切った後もスレッドが枠を持ったまま残る
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import JobTimeoutError
    await create_meeting(client3)
    assert (await client3.put("/v1/meetings/m-1/live", json={"enabled": True})).json()["allowed"] is True
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    async with ctx3.db.write() as conn:
        live_job = repo_phase3.lease_job_fair(conn, "w-1", ["live_transcribe_chunk"], now_ms())
        assert live_job is not None
    release = threading.Event()

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers_module, "read_chunk_pcm", hanging)
    monkeypatch.setattr(handlers_module, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers_module, "_live_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers_module, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    try:
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handlers_module.handle_live_transcribe(ctx3, live_job), 5)
        # Act: 止まった Live の読み取りが残ったまま、確定のジョブの読み取りをする
        pcm = await asyncio.wait_for(handlers_module._read_off_loop(lambda: b"final", "vad"), 5)
    finally:
        release.set()
    # Assert: 枠不足の TIMEOUT にならずに読める
    assert pcm == b"final"


async def test_chunk_read_os_timeout_is_treated_as_unreadable(client3: httpx.AsyncClient, ctx3: AppContext,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """読み取り自体の TimeoutError（OSError の子。ETIMEDOUT など）は、打ち切りではなく読めないファイルとして扱う。

    確かめ直しでも読めなければ missing にして INVALID_AUDIO で止める（打ち切りの JobTimeoutError と型だけでは見分けられない）
    """
    # Arrange: vad ジョブを lease し、読み取りも確かめ直しも TimeoutError を投げる
    from minutes_local.jobs import handlers as handlers_module
    from minutes_local.jobs.retry import InvalidAudioError
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    assert (await finalize(client3, "m-1", mic=1)).status_code == 200
    async with ctx3.db.write() as conn:
        vad = repo_phase3.lease_job_fair(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None

    def timed_out(*_args: object, **_kwargs: object) -> bytes:
        raise TimeoutError("ETIMEDOUT")
    monkeypatch.setattr(handlers_module, "read_pcm", timed_out)
    # Act
    with pytest.raises(InvalidAudioError):
        await handlers_module.handle_vad(ctx3, vad)
    # Assert
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None and chunk.save_status == "missing"


async def test_compress_stale_attempt_keeps_committed_file(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    """lease を失った旧い試行は、別の試行が確定した圧縮ファイルを上書きも削除もしない（試行ごとの一時ファイルに書く）。"""
    # Arrange: 旧い試行がエンコード中に lease を失い、その間に新しい試行が同じ Chunk を圧縮して確定する
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    async with ctx3.db.write() as conn:
        stale = repo_phase3.lease_job_fair(conn, "w-old", ["compress_chunk"], now_ms())
        assert stale is not None
    entered, gate = threading.Event(), threading.Event()
    real_encode = ctx3.codec.encode

    def slow_encode(pcm: bytes) -> bytes:
        if not entered.is_set():
            entered.set()
            gate.wait(5)
        return real_encode(pcm)

    monkeypatch.setattr(ctx3.codec, "encode", slow_encode)
    old_attempt = asyncio.create_task(handle_compress(ctx3, stale))
    assert await asyncio.to_thread(entered.wait, 5)
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_owner = 'w-new', attempts = attempts + 1, status = 'processing' WHERE id = ?",
                     (stale.id,))
        fresh = repo.get_job(conn, stale.id)
    assert fresh is not None
    await handle_compress(ctx3, fresh)
    # Act: 旧い試行のエンコードを終わらせる
    gate.set()
    await old_attempt
    # Assert: 確定した圧縮ファイルが残り、一時ファイルも残らない
    with ctx3.db.read() as conn:
        chunk = repo.get_chunk(conn, stale.chunk_id)
    assert chunk is not None and chunk.codec == "fake"
    final = ctx3.settings.data_dir / chunk.local_path
    assert final.exists() and read_chunk_pcm(ctx3, chunk)
    assert not list(final.parent.glob("*.staging"))


async def _leased_again(ctx3: AppContext, job_id: str):  # type: ignore[no-untyped-def]
    """完了済みのジョブを、やり直しの試行が lease し直した状態にする（落ちた試行の後に Sweeper が戻し、別の試行が取った）。"""
    async with ctx3.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_owner = 'w-retry', attempts = attempts + 1, status = 'processing' WHERE id = ?",
                     (job_id,))
        job = repo.get_job(conn, job_id)
    assert job is not None
    return job


async def test_compress_retry_removes_wav_left_by_crash(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """切り替えのコミット後・WAV の削除前に落ちた場合、やり直しのジョブが残った WAV を消す。"""
    # Arrange: 圧縮済みの Chunk の隣に WAV が残っていて、やり直しの試行がジョブを lease している
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    chunk, done = await _compress_job(ctx3)
    job = await _leased_again(ctx3, done.id)
    leftover = (ctx3.settings.data_dir / chunk.local_path).with_suffix(".wav")
    leftover.write_bytes(b"left by crash")
    # Act
    await handle_compress(ctx3, job)
    # Assert
    assert not leftover.exists() and (ctx3.settings.data_dir / chunk.local_path).exists()


async def test_compress_retry_keeps_wav_repaired_after_read(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """やり直しの試行が圧縮済みの行を読んだ後に、再 PUT の修復が WAV に書き戻していたら、その WAV を消さない。"""
    # Arrange: 圧縮した後、やり直しの試行が読む行（圧縮済み）を取っておく。その後に圧縮ファイルが壊れ、再 PUT が WAV に書き戻す
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    stale, done = await _compress_job(ctx3)
    job = await _leased_again(ctx3, done.id)
    (ctx3.settings.data_dir / stale.local_path).write_bytes(b"xx")
    r = await put_chunk(client3, "m-1", 0, sine_pcm(30))
    assert r.status_code == 200
    monkeypatch.setattr("minutes_local.jobs.pipeline.job_of_chunk", lambda _conn, _job: stale)
    # Act
    await handle_compress(ctx3, job)
    # Assert: 書き戻した WAV が残り、読める
    with ctx3.db.read() as conn:
        repaired = repo.get_chunk(conn, stale.id)
    assert repaired is not None and repaired.codec == "wav"
    assert len(read_pcm(ctx3.settings.data_dir, repaired.local_path, repaired.sha256)) == 960000


async def test_compress_keeps_wav_repaired_after_switch(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """切り替えのコミットの後・WAV の削除の前に、再 PUT の修復が WAV に書き戻していたら、その WAV を消さない。"""
    # Arrange: 圧縮ジョブを lease する。一時ファイルの後始末（コミットの後・WAV の削除の前）の直後に修復を差し込む
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    async with ctx3.db.write() as conn:
        job = repo_phase3.lease_job_fair(conn, "w-1", ["compress_chunk"], now_ms())
        assert job is not None
    with ctx3.db.read() as conn:
        original = repo.get_chunk(conn, job.chunk_id)
    assert original is not None
    wav = ctx3.settings.data_dir / original.local_path
    wav_bytes = wav.read_bytes()
    real_unlink = Path.unlink

    def unlink_then_repair(self: Path, missing_ok: bool = False) -> None:
        real_unlink(self, missing_ok=missing_ok)
        if self.name.endswith(".staging"):
            # 圧縮ファイルが壊れ、再 PUT が WAV に書き戻した（routes_phase1 の修復と同じ書き込み）
            wav.write_bytes(wav_bytes)
            with ctx3.db.write_sync() as conn:
                repo.update_chunk(conn, original.id, local_path=original.local_path, codec="wav", sha256_flac=None,
                                  size_bytes=len(wav_bytes))
    monkeypatch.setattr(Path, "unlink", unlink_then_repair)
    # Act
    await handle_compress(ctx3, job)
    # Assert: 書き戻した WAV が残り、読める
    with ctx3.db.read() as conn:
        repaired = repo.get_chunk(conn, original.id)
    assert repaired is not None and repaired.codec == "wav"
    assert len(read_pcm(ctx3.settings.data_dir, repaired.local_path, repaired.sha256)) == 960000


# ---- バックアップ ----

async def test_backup_failure_leaves_no_partial_file(ctx3: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """書きかけのバックアップを正規の名前で残さない（残ると復元元に選ばれる）。"""
    # Arrange: 一時ファイルから正規の名前への付け替えで失敗させる
    def fail_replace(_src: object, _dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    # Act / Assert
    with pytest.raises(OSError):
        backup.create_backup(ctx3.db, ctx3.settings.backups_dir)
    assert list(ctx3.settings.backups_dir.iterdir()) == []


async def test_restore_skips_broken_backup(ctx3: AppContext) -> None:
    """最新のバックアップが壊れていても、検査に通る最も新しいものから復元する。integrity_check に通っても、このアプリの
    スキーマ（schema_version が 1 以上・このビルドの最新以下）を持たないものは飛ばし、1 つ古いものへ下がる。"""
    # Arrange
    s = ctx3.settings
    good = backup.create_backup(ctx3.db, s.backups_dir)
    gen, stamp = backup.backup_generation(good), backup.backup_time_ms(good)
    assert gen is not None and stamp is not None
    # 規約どおりの名前（minutes-{世代}-{epoch ms}.sqlite）で good より新しい世代にする。規約外だと list_backups が除き、
    # 壊れた候補を退ける経路を通らない
    empty = s.backups_dir / f"minutes-{gen + 1}-{stamp}.sqlite"
    corrupt = s.backups_dir / f"minutes-{gen + 2}-{stamp}.sqlite"
    empty.write_bytes(b"")                                                               # 空のファイルは integrity_check に通るが中身がない
    corrupt.write_bytes(b"partial")
    # integrity_check には通るが、このアプリのスキーマを持たない DB（表が無い・別のアプリ・このビルドより新しい版）
    foreign = s.backups_dir / f"minutes-{gen + 3}-{stamp}.sqlite"
    newer = s.backups_dir / f"minutes-{gen + 4}-{stamp}.sqlite"
    with closing(sqlite3.connect(foreign)) as conn:
        conn.execute("CREATE TABLE other (x INTEGER)")
        conn.commit()
    shutil.copyfile(good, newer)
    with closing(sqlite3.connect(newer)) as conn:
        conn.execute("INSERT INTO schema_version(version, applied_at) VALUES (?, 0)", (LATEST_SCHEMA_VERSION + 1,))
        conn.commit()
    assert backup.integrity_ok(foreign) and backup.integrity_ok(newer)
    # 新しい順に newer → foreign → corrupt → empty → good を試す
    assert backup.list_backups(s.backups_dir) == [good, empty, corrupt, foreign, newer]
    ctx3.db.close()
    s.db_path.write_bytes(b"garbage" * 100)
    # Act
    db, recovery = open_database_with_recovery(s)
    # Assert
    assert recovery is not None and recovery.restored_from == good and backup.integrity_ok(s.db_path)
    db.close()


async def test_backup_names_with_non_ascii_digits_are_ignored(ctx3: AppContext) -> None:
    """世代・時刻に ASCII 以外の数字（「²」は str.isdigit() が真で int() が投げる）を含む名前は規約外として除き、定期のバックアップを止めない。"""
    # Arrange
    s = ctx3.settings
    good = backup.create_backup(ctx3.db, s.backups_dir)
    odd_gen = s.backups_dir / "minutes-²-1.sqlite"
    odd_stamp = s.backups_dir / "minutes-1-1²3.sqlite"
    odd_gen.write_bytes(b"")
    odd_stamp.write_bytes(b"")
    # Act
    listed = backup.list_backups(s.backups_dir)
    newer = backup.create_backup(ctx3.db, s.backups_dir)
    # Assert: 名前の解析は None を返し、一覧にも復元元にも入らない
    assert backup.backup_generation(odd_gen) is None and backup.backup_time_ms(odd_stamp) is None
    assert listed == [good]
    assert backup.list_backups(s.backups_dir) == [good, newer]
    ctx3.db = Database(s.db_path)                                                        # fixture の close 用


@pytest.mark.parametrize("with_backup", [True, False])
async def test_startup_recovery_rebuilds_meetings_missing_from_database(
        client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, settings: Settings,
        stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider, with_backup: bool) -> None:
    """DB が壊れたら、バックアップ（なければ空の DB）で起動し、録音ファイルから会議を作り直す。起動を止めない。"""
    # Arrange: バックアップの後で録音した会議がある状態で DB が壊れる
    backed_up = backup.create_backup(ctx3.db, settings.backups_dir) if with_backup else None
    await _completed_meeting(client3, runner3, ctx3)
    ctx3.db.close()
    settings.db_path.write_bytes(b"garbage" * 100)
    # Act
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    # Assert
    try:
        assert c.recovery is not None and c.recovery.restored_from == backed_up
        assert c.recovery.rebuilt.meetings_created == 1 and c.recovery.rebuilt.chunks_created == 2
        with c.db.read() as conn:
            m = repo.get_meeting(conn, "m-1")
        assert m is not None and m.status == "finalized"                                 # serve が resume_finalized でジョブを作り直す
    finally:
        c.stt.shutdown()
        c.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


async def test_interrupted_restore_resumes_on_next_start(
        client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, settings: Settings,
        stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """壊れた DB を退避した後、バックアップのコピー中に止まっても、次の起動は空の DB の初回起動とみなさず復旧をやり直す。"""
    # Arrange: バックアップの後で録音した会議がある状態で DB が壊れ、復元のコピーで落ちる
    from minutes_local import __main__ as cli
    backed_up = backup.create_backup(ctx3.db, settings.backups_dir)
    await _completed_meeting(client3, runner3, ctx3)
    ctx3.db.close()
    settings.db_path.write_bytes(b"garbage" * 100)
    real_copy = backup.shutil.copy2

    def crash(src: object, dst: object) -> None:
        raise OSError("killed during copy")

    monkeypatch.setattr(backup.shutil, "copy2", crash)
    with pytest.raises(OSError):
        open_database_with_recovery(settings)
    monkeypatch.setattr(backup.shutil, "copy2", real_copy)
    assert not settings.db_path.exists() and backup.pending_recovery(settings.db_path) is not None
    # Act: 次の起動
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    # Assert: 復元からやり直し、録音ファイルから作り直し、復旧を知らせてから控えを消す
    try:
        assert c.recovery is not None and c.recovery.restored_from == backed_up
        assert c.recovery.rebuilt.meetings_created == 1
        cli._warn_recovery(c.recovery, settings.db_path)
        assert backup.pending_recovery(settings.db_path) is None
    finally:
        c.stt.shutdown()
        c.db.close()
    # 控えが無ければ、次の起動は通常どおり（復旧なし）
    again = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    try:
        assert again.recovery is None
    finally:
        again.stt.shutdown()
        again.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


async def test_recovery_warning_survives_exit_before_it_is_printed(
        client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, settings: Settings,
        stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider, capsys: pytest.CaptureFixture[str]) -> None:
    """復旧した起動が警告を出す前に止まっても、次の起動はもう一度復旧を知らせる。控えを消すのは警告を出した後（§2.4）。"""
    # Arrange: DB が壊れ、起動が復旧したが、警告（_warn_recovery）を出す前に止まった
    from minutes_local import __main__ as cli
    backed_up = backup.create_backup(ctx3.db, settings.backups_dir)
    await _completed_meeting(client3, runner3, ctx3)
    ctx3.db.close()
    settings.db_path.write_bytes(b"garbage" * 100)
    first = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    first.stt.shutdown()
    first.db.close()
    # Act: 次の起動
    second = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    try:
        # Assert: 復旧を覚えていて知らせる。知らせた後は控えが無く、その次の起動は通常どおり
        assert second.recovery is not None and second.recovery.restored_from == backed_up
        cli._warn_recovery(second.recovery, settings.db_path)
        assert "database was corrupt" in capsys.readouterr().err
        assert backup.pending_recovery(settings.db_path) is None
    finally:
        second.stt.shutdown()
        second.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


async def test_startup_recovery_finalizes_meeting_backed_up_before_finalize(
        client3: httpx.AsyncClient, ctx3: AppContext, settings: Settings,
        stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider) -> None:
    """確定前のバックアップから戻した会議（行は recording）も、確定時の控えに合わせて finalized にし、起動時にジョブを作る。"""
    # Arrange: 録音中にバックアップを取り、その後で確定してから DB が壊れる
    await create_meeting(client3)
    for seq in range(2):
        await put_chunk(client3, "m-1", seq, sine_pcm(30))
    backed_up = backup.create_backup(ctx3.db, settings.backups_dir)
    assert (await finalize(client3, "m-1", mic=2)).status_code == 200
    ctx3.db.close()
    settings.db_path.write_bytes(b"garbage" * 100)
    # Act
    c = await build_context(settings, stt_provider=stt_provider, llm_provider=llm_provider, hardware=GPU_HW, codec=FakeCodec())
    try:
        with c.db.read() as conn:
            restored = repo.get_meeting(conn, "m-1")
        resumed = await resume_finalized(c.db, settings.data_dir)
        with c.db.read() as conn:
            m = repo.get_meeting(conn, "m-1")
            vad_jobs = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "vad_chunk"]
        # Assert: 行はバックアップから戻り（作り直さない）、控えに合わせて finalized になり、serve の起動時の回収でジョブができる
        assert c.recovery is not None and c.recovery.restored_from == backed_up
        assert c.recovery.rebuilt.meetings_created == 0 and c.recovery.rebuilt.meetings_finalized == 1
        assert restored is not None and restored.status == "finalized" and restored.ended_at is not None
        assert resumed == 1 and m is not None and m.status == "transcribing" and len(vad_jobs) == 2
    finally:
        c.stt.shutdown()
        c.db.close()
    ctx3.db = Database(settings.db_path)                                                 # fixture の close 用


# ---- 日次処理 ----

async def test_scheduler_backs_up_only_when_a_day_has_passed(ctx3: AppContext) -> None:
    """起動のたびにバックアップを作らない（短時間の再起動の繰り返しで、古い世代が押し出されない）。"""
    # Arrange
    day = 24 * 3600 * 1000
    t0 = now_ms()
    # Act
    first = await scheduler.run_once(ctx3, now=t0)
    second = await scheduler.run_once(ctx3, now=t0 + day - 1)
    third = await scheduler.run_once(ctx3, now=t0 + day)
    # Assert
    assert (first["backup"], second["backup"], third["backup"]) == (1, 0, 1)
    assert [backup.backup_time_ms(p) for p in backup.list_backups(ctx3.settings.backups_dir)] == [t0, t0 + day]


async def test_scheduler_keeps_backup_made_after_clock_rollback(ctx3: AppContext) -> None:
    """時計が戻っても、戻った後の世代を作った直後に消さず、毎周作り直さない（未来の時刻の世代から先に消す）。"""
    # Arrange: 時計が進んでいた間に世代数いっぱいまで作った（名前の時刻はどれも戻った後の現在より未来）
    day = 24 * 3600 * 1000
    t0 = now_ms()
    keep = ctx3.settings.backup_generations
    for i in range(keep):
        backup.create_backup(ctx3.db, ctx3.settings.backups_dir, t0 + (i + 1) * day)
    # Act
    first = await scheduler.run_once(ctx3, now=t0)
    second = await scheduler.run_once(ctx3, now=t0 + 3600 * 1000)
    # Assert: 戻った後に 1 世代作って残し、未来の世代を 1 つ消す。次の周は作らない
    stamps = [backup.backup_time_ms(p) for p in backup.list_backups(ctx3.settings.backups_dir)]
    assert (first["backup"], first["pruned"], second["backup"]) == (1, 1, 0)
    assert t0 in stamps and len(stamps) == keep
    assert t0 + day not in stamps                                                        # 最も古い扱いの未来の世代から消える


async def test_scheduler_loop_survives_failed_iteration(ctx3: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """バックアップの失敗（ディスク満杯など）で日次処理のループが終わらない。"""
    # Arrange: 1 回目のバックアップだけ失敗させる
    stop = asyncio.Event()
    calls = 0
    real = backup.create_backup

    def flaky(db: Database, backups_dir, now=None):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("disk full")
        stop.set()
        return real(db, backups_dir, now)

    monkeypatch.setattr(backup, "create_backup", flaky)
    # Act
    await asyncio.wait_for(scheduler.run_forever(ctx3, stop, interval_s=0.01), timeout=5)
    # Assert: 失敗の後の周回でバックアップができている
    assert calls == 2 and len(backup.list_backups(ctx3.settings.backups_dir)) == 1


# ---- 再構築（壊れた meeting.json・確定前の会議） ----

async def test_rebuild_restores_unfinalized_meeting_as_recording(client3: httpx.AsyncClient, ctx3: AppContext) -> None:
    """確定前の控えしかない会議は recording で復元する。ブラウザが残りの Chunk を送って確定できる（finalized にすると 409 で受け取れない）。"""
    # Arrange: 確定していない会議の行が失われる
    await create_meeting(client3)
    await put_chunk(client3, "m-1", 0, sine_pcm(30))
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        # Act
        rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert: 続きの Chunk と確定を受け付ける
    assert m is not None and m.status == "recording"
    assert (await put_chunk(client3, "m-1", 1, sine_pcm(30))).status_code in (200, 201)
    assert (await finalize(client3, "m-1", mic=2)).status_code == 200


@pytest.mark.parametrize("fields", [
    {"sessionStartEpochMs": "abc"},                                                   # 数値でない
    {"nativeSampleRate": None},
    {"totalAudioFrames": 2**70},                                                      # SQLite INTEGER 超過
    {"title": 123},
    {"title": "会議\ud800"},                                                           # UTF-8 にできない（孤立サロゲート）
    {"chunks": [1]},                                                                  # 要素がオブジェクトでない
    {"chunks": {"source": "mic"}},                                                    # 配列でない
    {"chunks": [{"source": "mic", "sequenceNo": "x"}]},
    {"chunks": [{"source": "mic", "sequenceNo": 0, "startOffsetMs": "z", "endOffsetMs": None, "vadScore": "high", "hasVoice": "yes"}]},
    {"chunks": [{"source": "mic", "sequenceNo": 0, "startOffsetMs": 2**63 - 1}]},                   # 開始 + 長さが SQLite INTEGER 超過
    {"chunks": [{"source": "mic", "sequenceNo": 0, "startOffsetMs": 5000, "endOffsetMs": 1000}]},  # 終了が開始より前
])
async def test_rebuild_tolerates_malformed_snapshot_fields(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                           fields: dict[str, object]) -> None:
    """meeting.json の項目が壊れていても既定値に置き換え、rebuild 全体を止めない（会議と Chunk は復元する）。"""
    # Arrange / Act
    await _completed_meeting(client3, runner3, ctx3)
    report, m = _rewrite_snapshot_and_rebuild(ctx3, **fields)
    # Assert
    assert report.meetings_created == 1 and report.chunks_created == 2 and m is not None
    with ctx3.db.read() as conn:
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert first is not None and (first.start_offset_ms, first.end_offset_ms, first.has_voice) == (0, 30000, True)


async def test_rebuild_tolerates_deeply_nested_snapshot(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """入れ子の深すぎる meeting.json（json.loads が RecursionError）でも、控えなしとして復元し、rebuild を止めない。"""
    # Arrange
    await _completed_meeting(client3, runner3, ctx3)
    (ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json").write_text("[" * 100_000, encoding="utf-8")
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert m is not None and m.title == "復元された会議"


async def test_rebuild_treats_oversized_snapshot_as_unreadable(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """上限を超える meeting.json は全量を読まずに読めない控えとして扱い、控えなしとして復元する（rebuild を止めない）。"""
    # Arrange: 正しい JSON だが上限を 1 バイト超える（中身が読まれていればタイトルが復元される）
    await _completed_meeting(client3, runner3, ctx3)
    head = '{"title": "大きすぎる控え", "pad": "'
    body = head + "x" * (rebuild_module.MAX_SNAPSHOT_BYTES - len(head.encode("utf-8")) - 2) + '"}'
    path = ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json"
    path.write_text(body + " ", encoding="utf-8")
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert
    assert len(body.encode("utf-8")) == rebuild_module.MAX_SNAPSHOT_BYTES
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert m is not None and m.title == "復元された会議"


async def test_rebuild_reads_snapshot_at_the_size_limit(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """上限ちょうどの meeting.json は読む（境界）。"""
    # Arrange
    await _completed_meeting(client3, runner3, ctx3)
    head = '{"title": "上限ちょうど", "pad": "'
    body = head + "x" * (rebuild_module.MAX_SNAPSHOT_BYTES - len(head.encode("utf-8")) - 2) + '"}'
    (ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json").write_text(body, encoding="utf-8")
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert
    assert m is not None and m.title == "上限ちょうど"


async def test_rebuild_replaces_title_that_cannot_be_encoded(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """UTF-8 にできないタイトル（JSON の孤立サロゲート）は既定のタイトルに置き換える。正しいタイトルはそのまま残す。"""
    # Arrange / Act
    await _completed_meeting(client3, runner3, ctx3)
    broken_report, broken = _rewrite_snapshot_and_rebuild(ctx3, title="会議\ud800")
    kept_report, kept = _rewrite_snapshot_and_rebuild(ctx3, title="定例")
    # Assert
    assert broken_report.meetings_created == 1 and broken is not None and broken.title == "復元された会議"
    assert kept_report.meetings_created == 1 and kept is not None and kept.title == "定例"


def test_deeply_nested_recovery_marker_counts_as_unreadable(settings: Settings) -> None:
    """復旧の控えが入れ子の深すぎる JSON でも、読めない控え（復元元は不明の復旧中）として扱い、起動を止めない。"""
    # Arrange
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    backup.recovery_marker(settings.db_path).write_text("{\"a\":" * 100_000, encoding="utf-8")
    # Act
    recovery = backup.pending_recovery(settings.db_path)
    # Assert
    assert recovery is not None and recovery.restored_from is None


async def test_rebuild_reverifies_missing_chunk_whose_file_was_restored(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                       runner3: JobRunner) -> None:
    """missing にした行のファイルを同じ場所に戻すと、次の rebuild が内容を確かめて verified に戻す。内容が違えば missing のまま。"""
    # Arrange: 1 つ目のファイルを壊して rebuild で missing にする
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        rows = sorted(repo.list_chunks(conn, "m-1"), key=lambda c: c.sequence_no)
    path = data_dir / rows[0].local_path
    intact = path.read_bytes()
    path.write_bytes(b"garbage")
    with ctx3.db.write_sync() as conn:
        assert rebuild(conn, data_dir, ctx3.codec).chunks_marked_missing == 1
    # Act: 別の内容のままもう一度、元の内容に戻してもう一度
    with ctx3.db.write_sync() as conn:
        still_broken = rebuild(conn, data_dir, ctx3.codec)
        broken_row = repo.get_chunk(conn, rows[0].id)
    path.write_bytes(intact)
    with ctx3.db.write_sync() as conn:
        repaired = rebuild(conn, data_dir, ctx3.codec)
        row = repo.get_chunk(conn, rows[0].id)
    # Assert
    assert still_broken.chunks_reverified == 0 and broken_row is not None and broken_row.save_status == "missing"
    assert (repaired.chunks_reverified, repaired.chunks_marked_missing) == (1, 0)
    assert row is not None and row.save_status == "verified" and row.local_path == rows[0].local_path


async def test_rebuild_skips_relink_when_alternate_becomes_unreadable(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                       runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """向け直す先のファイルが読めなくても（権限・取り外し）、rebuild を止めずにその Chunk だけ向け直さない。"""
    # Arrange: 圧縮後に行だけを圧縮前（WAV）に戻す。1 つ目の圧縮ファイルは読み取り（検証と記録に使う 1 回）で失敗させる
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        old_rows = sorted(repo.list_chunks(conn, "m-1"), key=lambda c: c.sequence_no)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        for c in old_rows:
            repo.update_chunk(conn, c.id, local_path=c.local_path, codec="wav", sha256_flac=None, size_bytes=c.size_bytes)
    flaky = (data_dir / old_rows[0].local_path).with_suffix(".fake")
    reads = {"n": 0}
    original = Path.open

    def open_failing(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == flaky:
            reads["n"] += 1
            raise PermissionError("unreadable")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_failing)
    # Act
    with ctx3.db.write_sync() as conn:
        report = rebuild(conn, data_dir, ctx3.codec)
        first = repo.get_chunk(conn, old_rows[0].id)
        second = repo.get_chunk(conn, old_rows[1].id)
    # Assert: 読めなかった方は向け直さず（行が指す WAV はないので missing）、もう一方は向け直す
    assert reads["n"] == 1
    assert (report.chunks_relinked, report.chunks_marked_missing) == (1, 1)
    assert first is not None and first.local_path == old_rows[0].local_path and first.save_status == "missing"
    assert second is not None and second.local_path.endswith(".fake") and second.save_status == "verified"


async def test_rebuild_relink_records_the_bytes_it_validated(client3: httpx.AsyncClient, ctx3: AppContext,
                                                              runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """向け直しは向け直す先を 1 回だけ読み、検証したそのバイト列から大きさと sha256_flac を記録する。
    読み直すと、その間に置き換わった別の内容を、検証していないまま行に記録してしまう。"""
    # Arrange: 圧縮後に行だけを圧縮前（WAV）に戻す。1 つ目の圧縮ファイルは、2 回目以降の読み取りで別の内容を返す
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        old_rows = sorted(repo.list_chunks(conn, "m-1"), key=lambda c: c.sequence_no)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    async with ctx3.db.write() as conn:
        for c in old_rows:
            repo.update_chunk(conn, c.id, local_path=c.local_path, codec="wav", sha256_flac=None, size_bytes=c.size_bytes)
    changing = (data_dir / old_rows[0].local_path).with_suffix(".fake")
    validated = changing.read_bytes()
    reads = {"n": 0}
    original = Path.open

    def open_changing(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == changing:
            reads["n"] += 1
            return io.BytesIO(validated if reads["n"] == 1 else validated + b"\x00\x00")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_changing)
    # Act
    with ctx3.db.write_sync() as conn:
        rebuild(conn, data_dir, ctx3.codec)
        first = repo.get_chunk(conn, old_rows[0].id)
    # Assert: 記録した大きさと sha256 は、検証した 1 回目の内容のもの
    assert first is not None and first.local_path.endswith(".fake")
    assert first.size_bytes == len(validated) and first.sha256_flac == sha256_hex(validated)


@pytest.mark.parametrize("snapshot", ["valid", "lost", "invalid"])
async def test_rebuild_records_compressed_file_of_new_rows(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner, snapshot: str) -> None:
    """圧縮ファイルから作り直した行に、codec と圧縮ファイルの sha256 が残る（sha256 は WAV の値のまま）。残らないと、健全な圧縮ファイルを
    欠損とみなし、控えを失った会議の録音を、登録済みの内容だと確かめられない。"""
    # Arrange: 圧縮を終えた後に会議の行を失う。控え（meeting.json）は、そのまま・無い・壊れているの 3 通り
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    with ctx3.db.read() as conn:
        wav_sha = {c.sequence_no: c.sha256 for c in repo.list_chunks(conn, "m-1")}
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    meeting_dir = data_dir / "recordings" / "local" / "m-1"
    if snapshot == "lost":
        (meeting_dir / "meeting.json").unlink()
    elif snapshot == "invalid":
        (meeting_dir / "meeting.json").write_text("{broken", encoding="utf-8")
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, data_dir, ctx3.codec)
        meeting = repo.get_meeting(conn, "m-1")
        chunks = repo.list_chunks(conn, "m-1")
        registered = deletion.registered_audio(conn, "m-1")
    # Assert
    assert report.chunks_created == 2 and {c.sequence_no: c.sha256 for c in chunks} == wav_sha
    for c in chunks:
        content = (data_dir / c.local_path).read_bytes()
        assert c.local_path.endswith(".fake") and c.save_status == "verified"
        assert (c.codec, c.sha256_flac, c.size_bytes) == ("fake", sha256_hex(content), len(content))
        assert chunk_file_intact(data_dir, c)
    # 控えが後から失われても、録音がこの会議のものだと確かめられる
    (meeting_dir / "meeting.json").unlink(missing_ok=True)
    assert meeting is not None and deletion.may_write_snapshot(meeting_dir, meeting.generation, registered)


async def test_rebuild_new_row_records_the_bytes_it_validated(client3: httpx.AsyncClient, ctx3: AppContext,
                                                               runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """行を作り直すときも録音を 1 回だけ読み、検証したそのバイト列から大きさと sha256_flac を記録する（向け直しと同じ）。"""
    # Arrange: 圧縮後に会議の行を失う。1 つ目の圧縮ファイルは、2 回目以降の読み取りで別の内容を返す
    data_dir = ctx3.settings.data_dir
    await _completed_meeting(client3, runner3, ctx3)
    await scheduler.schedule_compression(ctx3)
    await runner3.run_until_idle()
    changing = sorted((data_dir / "recordings" / "local" / "m-1" / "mic").glob("*.fake"))[0]
    validated = changing.read_bytes()
    reads = {"n": 0}
    original = Path.open

    def open_changing(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == changing:
            reads["n"] += 1
            return io.BytesIO(validated if reads["n"] == 1 else validated + b"\x00\x00")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_changing)
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        rebuild(conn, data_dir, ctx3.codec)
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    # Assert: 記録は 1 回目の内容のもの。作った後の照合（_recheck_files）が、置き換わった内容に気づいて missing にする
    assert first is not None
    assert (first.size_bytes, first.sha256_flac, first.save_status) == (len(validated), sha256_hex(validated), "missing")


async def test_rebuild_skips_recording_that_disappears_after_reading(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                     runner3: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """録音を読んだ後に消えても（取り外し・別プロセスの削除）、rebuild を止めずにそのファイルだけ飛ばし、残りを復元する。"""
    # Arrange: 会議の行を消す。1 つ目の録音は、中身を読んだ直後に消えるようにする
    await _completed_meeting(client3, runner3, ctx3)
    data_dir = ctx3.settings.data_dir
    mic = data_dir / "recordings" / "local" / "m-1" / "mic"
    vanishing = sorted(mic.glob("*.wav"))[0]
    original = rebuild_module._chunk_from_bytes

    def read_then_vanish(path: Path, data: bytes, codec: object) -> object:
        restored = original(path, data, codec)  # type: ignore[arg-type]
        if path == vanishing:
            path.unlink()
        return restored

    monkeypatch.setattr(rebuild_module, "_chunk_from_bytes", read_then_vanish)
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, data_dir, ctx3.codec)
        chunks = repo.list_chunks(conn, "m-1")
    # Assert: 消えた録音は飛ばした一覧に載り、もう一方は復元する
    assert report.meetings_created == 1 and report.chunks_created == 1
    assert report.skipped_files == [str(vanishing.relative_to(data_dir))]
    assert [c.sequence_no for c in chunks] == [1]


@pytest.mark.parametrize("compressed", [False, True])
async def test_rebuild_skips_recording_larger_than_chunk_limit(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner,
                                                               monkeypatch: pytest.MonkeyPatch, compressed: bool) -> None:
    """上限（REBUILD_MAX_CHUNK_SAMPLES）を超える録音は全量を読まずに飛ばし、残りを復元する（壊れた・巨大なファイルで起動時の復元がメモリを使い切らない）。"""
    # Arrange: 会議の行と控え（meeting.json）を消し、2 つ目の録音だけ上限（30 秒の Chunk がちょうど収まる大きさ）を超える長さにする
    await _completed_meeting(client3, runner3, ctx3)
    data_dir = ctx3.settings.data_dir
    mic = data_dir / "recordings" / "local" / "m-1" / "mic"
    files = sorted(mic.glob("*.wav"))
    big = files[1]
    if compressed:
        big.unlink()
        big = big.with_suffix(".fake")
        big.write_bytes(FakeCodec().encode(sine_pcm(31)))
    else:
        big.write_bytes(build_wav(sine_pcm(31)))
    (mic.parent / "meeting.json").unlink(missing_ok=True)
    monkeypatch.setattr(rebuild_module, "REBUILD_MAX_CHUNK_SAMPLES", 480000, raising=False)
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, data_dir, ctx3.codec)
        chunks = repo.list_chunks(conn, "m-1")
    # Assert: 上限を超えた録音は飛ばした一覧に載り、上限に収まる 30 秒の録音は復元する
    assert report.skipped_files == [str(big.relative_to(data_dir))]
    assert [c.sequence_no for c in chunks] == [0]


async def test_rebuild_skips_recording_named_with_non_ascii_digits(client3: httpx.AsyncClient, ctx3: AppContext,
                                                                   runner3: JobRunner) -> None:
    """連番の名前に ASCII 以外の数字（「²」は str.isdigit() が真で int() が投げる）があっても、そのファイルだけ除いて復元する。"""
    # Arrange: 会議の行を消し、正しい録音の横に「².wav」を置く
    await _completed_meeting(client3, runner3, ctx3)
    mic = ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "mic"
    (mic / "².wav").write_bytes(sorted(mic.glob("*.wav"))[0].read_bytes())
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        chunks = repo.list_chunks(conn, "m-1")
    # Assert: 正しい録音は復元し、規約外の名前は Chunk にしない
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert sorted(c.sequence_no for c in chunks) == [0, 1]


async def test_rebuild_tolerates_snapshot_that_is_not_an_object(client3: httpx.AsyncClient, ctx3: AppContext, runner3: JobRunner) -> None:
    """meeting.json の最上位がオブジェクトでなくても、控えなしとして復元する。確定したかが分からないので recording にする
    （finalized にすると、まだ送信中のブラウザの Chunk の PUT を断る。§2.4）。"""
    # Arrange
    await _completed_meeting(client3, runner3, ctx3)
    (ctx3.settings.data_dir / "recordings" / "local" / "m-1" / "meeting.json").write_text("[1, 2]", encoding="utf-8")
    # Act
    with ctx3.db.write_sync() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        report = rebuild(conn, ctx3.settings.data_dir, ctx3.codec)
        m = repo.get_meeting(conn, "m-1")
    # Assert
    assert report.meetings_created == 1 and report.chunks_created == 2
    assert m is not None and m.title == "復元された会議" and m.status == "recording"
```

## 23.7 LAN 共有

```python
# tests/test_users_lan.py
from __future__ import annotations

import asyncio
import errno
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.auth.tls import certificate_hostnames, generate_self_signed
from minutes_local.auth.users import create_user
from minutes_local.db import repo, repo_phase3
from minutes_local.db.connection import now_ms
from minutes_local.jobs.context import AppContext
from tests.conftest import BASE, _client_for, create_meeting, put_chunk, recording_dir, sine_pcm


async def _two_users(ctx3: AppContext) -> tuple[tuple[str, str], tuple[str, str]]:
    async with ctx3.db.write() as conn:
        a, ta = create_user(conn, "alice")
        b, tb = create_user(conn, "bob")
    ctx3.multi_user = True
    return (a.id, ta), (b.id, tb)


@pytest.mark.parametrize("multi_user", [False, True])
async def test_every_protected_route_rejects_missing_and_invalid_token(ctx3: AppContext, multi_user: bool) -> None:
    """/v1/ の全ルート（Phase 3 で足した live・speakers・users/me を含む）は、トークンなし・誤ったトークンで 401（AU-04）。
    /v1/health と OPTIONS（preflight）は除く。単一利用者と複数利用者の両方で確かめる"""
    # Arrange: create_app が載せる全ルータのルートを列挙する（足したルートを表に書き忘れても漏れない）。
    # app.routes は FastAPI の版によって含めたルータを展開しないので、各ルータの routes を見る
    from fastapi.routing import APIRoute
    from minutes_local.api import routes_jobs, routes_meetings, routes_models, routes_phase1, routes_phase3, sse
    from minutes_local.api.app import create_app
    if multi_user:
        await _two_users(ctx3)
    app = create_app(ctx3, "right-token")
    routes = [(m, r.path) for module in (routes_phase1, routes_meetings, routes_jobs, routes_models, routes_phase3, sse)
              for r in module.router.routes if isinstance(r, APIRoute) and r.path.startswith("/v1/") and r.path != "/v1/health"
              for m in sorted(r.methods - {"HEAD", "OPTIONS"})]
    paths = {path for _, path in routes}
    assert {"/v1/meetings/{meeting_id}/live", "/v1/meetings/{meeting_id}/speakers", "/v1/users/me"} <= paths
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as anon:
        for method, path in routes:
            url = path.replace("{", "").replace("}", "")   # パスの変数は名前をそのまま値にする（認証は経路の照合より前）
            # Act
            missing = await anon.request(method, url)
            invalid = await anon.request(method, url, headers={"Authorization": "Bearer wrong-token"})
            # Assert
            assert (method, path, missing.status_code, invalid.status_code) == (method, path, 401, 401)


async def test_users_are_isolated(ctx3: AppContext) -> None:
    (aid, ta), (bid, tb) = await _two_users(ctx3)
    ca, cb = await _client_for(ctx3, ta), await _client_for(ctx3, tb)
    try:
        assert (await ca.get("/v1/users/me")).json() == {"userId": aid, "name": "alice", "multiUser": True}
        anon = httpx.AsyncClient(transport=ca._transport, base_url=BASE)
        assert (await anon.get("/v1/meetings", headers={"Authorization": "Bearer test-token"})).status_code == 401   # 旧 token は無効
        await create_meeting(ca, "m-a")
        r = await put_chunk(ca, "m-a", 0, sine_pcm(30))
        assert r.json()["path"] == f"recordings/{aid}/m-a/mic/000000.wav"
        assert (ctx3.settings.data_dir / r.json()["path"]).exists()
        assert (await cb.get("/v1/meetings/m-a")).status_code == 404                     # 存在を漏らさない
        assert (await cb.get("/v1/meetings/m-a/chunks")).status_code == 404
        assert (await cb.put("/v1/meetings/m-a/chunks/mic/1", content=b"x")).status_code == 404
        assert [m["meetingId"] for m in (await cb.get("/v1/meetings")).json()["meetings"]] == []
        assert [m["meetingId"] for m in (await ca.get("/v1/meetings")).json()["meetings"]] == ["m-a"]
        assert (await ca.get("/v1/health")).json()["capabilities"]["multiUser"] is True
    finally:
        await ca.aclose()
        await cb.aclose()


async def test_put_waiting_for_the_lock_does_not_write_into_a_meeting_recreated_by_another_user(ctx3: AppContext,
                                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """所有者の照合はロックを待つ前に済む。待つ間に会議が削除され、別の利用者が同じ ID で作り直したら、その会議に録音を書かずに 404 を返す。"""
    # Arrange: alice の PUT が書き込みロックを待つ間に、同じ ID の会議が bob のものになる
    (aid, ta), (bid, _) = await _two_users(ctx3)
    ca = await _client_for(ctx3, ta)
    read, real_get = asyncio.Event(), repo.get_chunk_by_key

    def reading(*args: Any) -> Any:
        read.set()
        return real_get(*args)
    try:
        await create_meeting(ca, "m-a")
        monkeypatch.setattr(repo, "get_chunk_by_key", reading)
        async with ctx3.db.write() as conn:
            putting = asyncio.create_task(put_chunk(ca, "m-a", 0, sine_pcm(1)))
            await asyncio.wait_for(read.wait(), timeout=5)
            meeting = repo.get_meeting(conn, "m-a")
            repo.delete_meeting(conn, "m-a")
            assert repo.insert_meeting(conn, meeting.model_copy(update={"local_user_id": bid}))
        # Act
        r = await putting
    finally:
        await ca.aclose()
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    with ctx3.db.read() as conn:
        assert repo.list_chunks(conn, "m-a") == []
    assert not (recording_dir(ctx3, "m-a", aid) / "mic").exists()


async def test_fair_lease_prefers_user_with_fewer_running_jobs(ctx3: AppContext) -> None:
    (aid, _), (bid, _) = await _two_users(ctx3)
    t = now_ms()
    async with ctx3.db.write() as conn:
        for mid, uid in (("m-a", aid), ("m-b", bid)):
            conn.execute("INSERT INTO meetings (id,local_user_id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES (?,?,?,'transcribing',0,16000,1,?,?)", (mid, uid, "t", t, t))
        # alice は既に 1 件実行中、両者に pending が 1 件ずつ（alice の方が先に作られている）
        # 同一会議に同種ジョブは 1 件（部分一意インデックス）なので、alice の実行中と待機は別種にする
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('ja-run','m-a','diarize_meeting','processing',150,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('ja-pend','m-a','merge_transcript','pending',200,?,?)", (t - 10, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('jb-pend','m-b','merge_transcript','pending',200,?,?)", (t, t))
        first = repo_phase3.lease_job_fair(conn, "w", ["merge_transcript"], t + 1)
        second = repo_phase3.lease_job_fair(conn, "w", ["merge_transcript"], t + 1)
    assert first is not None and first.id == "jb-pend"                                  # bob（実行中 0 件）が先
    assert second is not None and second.id == "ja-pend"


def test_generate_self_signed_certificate(tmp_path: Path) -> None:
    cert, key = tmp_path / "tls" / "cert.pem", tmp_path / "tls" / "key.pem"
    generate_self_signed(cert, key, ["minutes.local", "192.168.1.10"])
    assert cert.exists() and key.exists()
    assert (key.stat().st_mode & 0o777) == 0o600
    assert set(certificate_hostnames(cert)) == {"minutes.local", "192.168.1.10"}


def test_generate_self_signed_creates_key_owner_only_from_creation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """鍵を書いた後に締めるだけでは、その間は umask どおりの権限で読める（確認項目書 TL-03・AU-02 の作成時の権限）。"""
    # Arrange: 既にある鍵の権限は緩い。鍵のディレクトリの中の os.open（鍵を書く一時ファイル）の引数を記録する
    cert, key = tmp_path / "tls" / "cert.pem", tmp_path / "tls" / "key.pem"
    key.parent.mkdir()
    key.write_bytes(b"old")
    key.chmod(0o644)
    opened: list[tuple[int, int]] = []
    real_open = os.open

    def recording_open(file: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if Path(file).parent == key.parent:
            opened.append((flags, mode))
        return real_open(file, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", recording_open)
    # Act
    generate_self_signed(cert, key, ["minutes.local"])
    # Assert: 新しいファイルを作成の時点から 0600 で作り（既にあるファイルは開かない）、既にあった鍵を置き換える
    assert opened
    assert all(flags & os.O_CREAT and flags & os.O_EXCL and mode == 0o600 for flags, mode in opened)
    if not sys.platform.startswith("win"):   # Windows の st_mode は ACL を表さない（データディレクトリの ACL で守る）
        assert key.stat().st_mode & 0o777 == 0o600
    assert key.read_bytes().startswith(b"-----BEGIN PRIVATE KEY-----")


def test_generate_self_signed_keeps_old_key_when_writing_new_key_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """鍵の書き込みが途中で失敗しても（ディスクの空きが無いなど）、前の鍵を消さず、書きかけのファイルも残さない。"""
    # Arrange: 既にある鍵。鍵の書き込みは ENOSPC で失敗する（開いたファイルは閉じる）
    cert, key = tmp_path / "tls" / "cert.pem", tmp_path / "tls" / "key.pem"
    key.parent.mkdir()
    key.write_bytes(b"old key")
    real_fdopen = os.fdopen

    class FailingWriter:
        def __init__(self, f: Any) -> None:
            self._f = f

        def __enter__(self) -> FailingWriter:
            return self

        def __exit__(self, *exc: object) -> None:
            self._f.close()

        def fileno(self) -> int:
            return int(self._f.fileno())

        def flush(self) -> None:
            self._f.flush()

        def write(self, _data: bytes) -> int:
            raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "fdopen", lambda fd, *args, **kwargs: FailingWriter(real_fdopen(fd, *args, **kwargs)))
    # Act
    with pytest.raises(OSError):
        generate_self_signed(cert, key, ["minutes.local"])
    # Assert: 前の鍵がそのまま残り、一時ファイルも残らない
    assert key.read_bytes() == b"old key"
    assert sorted(p.name for p in key.parent.iterdir()) == ["key.pem"]


def _record_created_dir_modes(monkeypatch: pytest.MonkeyPatch) -> dict[Path, int]:
    """実際に作れた os.mkdir の mode だけを記録する（Phase 2 の test_phase1_server_compat.py と同じ。exist_ok の no-op を除く）。"""
    created: dict[Path, int] = {}
    real_mkdir = os.mkdir

    def recording_mkdir(path: str | os.PathLike[str], mode: int = 0o777, *, dir_fd: int | None = None) -> None:
        real_mkdir(path, mode, dir_fd=dir_fd)
        created[Path(path)] = mode

    monkeypatch.setattr(os, "mkdir", recording_mkdir)
    return created


@pytest.mark.parametrize("argv", [["doctor", "--init-tls", "--host", "minutes.local"], ["user", "add", "alice"]])
def test_cli_before_serve_creates_data_dir_owner_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    """serve より先に doctor --init-tls・user add を実行しても、データディレクトリは作成の瞬間から 0700（確認項目書 AU-02）。

    Database の path.parent.mkdir と generate_self_signed の cert_path.parent.mkdir は、無いデータディレクトリを umask どおりに作る。
    """
    from minutes_local.__main__ import main
    # Arrange: まだ無いデータディレクトリ
    data_dir = tmp_path / "data"
    monkeypatch.setenv("MINUTES_DATA_DIR", str(data_dir))
    created = _record_created_dir_modes(monkeypatch)
    # Act
    code = main(argv)
    # Assert
    assert code == 0
    assert created[data_dir] == 0o700


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows の st_mode は ACL を表さない。ACL は Phase 2 の restrict_to_current_user のテストで確かめる")
@pytest.mark.parametrize("argv", [["doctor", "--init-tls"], ["user", "add", "alice"]])
def test_cli_before_serve_tightens_existing_data_dir_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    """既にあるデータディレクトリの権限が緩くても、鍵を作る・DB を開く前に締める（確認項目書 AU-02・TL-03）。"""
    from minutes_local.__main__ import main
    from minutes_local.auth import tls
    from minutes_local.db import connection
    # Arrange: 緩い権限のデータディレクトリ。鍵を作る・DB を開く時点のディレクトリの権限を記録する
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    data_dir.chmod(0o755)
    monkeypatch.setenv("MINUTES_DATA_DIR", str(data_dir))
    modes: list[int] = []
    real_generate, real_init = tls.generate_self_signed, connection.Database.__init__

    def recording_generate(cert_path: Path, key_path: Path, hostnames: list[str]) -> None:
        modes.append(data_dir.stat().st_mode & 0o777)
        real_generate(cert_path, key_path, hostnames)

    def recording_init(self: connection.Database, path: Path) -> None:
        modes.append(data_dir.stat().st_mode & 0o777)
        real_init(self, path)

    monkeypatch.setattr(tls, "generate_self_signed", recording_generate)
    monkeypatch.setattr(connection.Database, "__init__", recording_init)
    # Act
    code = main(argv)
    # Assert
    assert code == 0
    assert modes and all(m == 0o700 for m in modes)


@pytest.mark.parametrize("argv", [["doctor", "--init-tls", "--host", "minutes.local"], ["user", "add", "alice"], ["user", "list"]])
def test_cli_before_serve_refuses_windows_python_without_mkdir_acl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                   capsys: pytest.CaptureFixture[str], argv: list[str]) -> None:
    """Windows の古い Python（mkdir(mode=0o700) が ACL を締めない。CVE-2024-4030）では、serve より先のコマンドもデータディレクトリを作らない（AU-02）。"""
    # Arrange: Windows の 3.11.9 として確かめさせる。まだ無いデータディレクトリ
    from minutes_local import __main__ as cli
    from minutes_local import bootstrap
    data_dir = tmp_path / "data"
    monkeypatch.setenv("MINUTES_DATA_DIR", str(data_dir))
    real_check = bootstrap.require_windows_mkdir_acl
    monkeypatch.setattr(cli, "require_windows_mkdir_acl", lambda: real_check("win32", (3, 11, 9, "final", 0)))
    # Act
    code = cli.main(argv)
    # Assert: 鍵も DB も作らずに 2 で終わる
    assert code == 2
    assert not data_dir.exists()
    assert "CVE-2024-4030" in capsys.readouterr().err


@pytest.mark.parametrize("bind", ["0.0.0.0", "localhost", "::1"])
def test_serve_refuses_lan_bind_without_tls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                                           bind: str) -> None:
    """TLS なしで待ち受けてよいのは 127.0.0.1 だけ。localhost・::1 も --tls が要る（Phase 2 と同じ規則。基本設計 §4.4）。"""
    # Arrange: ロックの取得で止める（拒否されずに進んでも、実際に待ち受けない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act
    code = cli.main(["serve", "--bind", bind])
    # Assert: ロックも取らずに終わる
    assert code == 2 and locked == []
    assert "requires --tls" in capsys.readouterr().err
    # 特定の非 loopback アドレス（IPv4・IPv6）とホスト名も、ロックとトークンに触る前に拒否することは、
    # Phase 2 の test_serve_refuses_non_loopback_bind_before_touching_anything（Phase 3 の _cmd_serve でも通る）が確かめる


@pytest.mark.parametrize("bind", ["0.0.0.0", "192.168.1.10", "fd00::10", "minutes.example"])
def test_serve_accepts_lan_bind_with_tls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bind: str) -> None:
    """拒否の対照：証明書と鍵があれば、非 loopback の bind も --tls 付きなら検査を通り、ロックの取得まで進む（TL-01）。"""
    # Arrange: ロックの取得で止める（実際には待ち受けない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    (tmp_path / "tls").mkdir()
    (tmp_path / "tls" / "cert.pem").write_text("cert", encoding="ascii")
    (tmp_path / "tls" / "key.pem").write_text("key", encoding="ascii")
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act
    code = cli.main(["serve", "--bind", bind, "--tls"])
    # Assert
    assert code == 1 and len(locked) == 1


def test_user_cli_rejects_duplicate_name_and_removes_user(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                          capsys: pytest.CaptureFixture[str]) -> None:
    """user add は同名を拒否し（トレースバックにしない）、user remove でトークンを失効できる。"""
    from minutes_local.__main__ import main
    # Arrange
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    assert main(["user", "add", "alice"]) == 0
    # Act / Assert: 同名は 1 で終わる
    assert main(["user", "add", "alice"]) == 1
    assert "already exists" in capsys.readouterr().err
    assert main(["user", "list"]) == 0
    user_id = capsys.readouterr().out.split()[0]
    # Act / Assert: 削除は 1 回だけ成功し、一覧から消える
    assert main(["user", "remove", user_id]) == 0
    assert main(["user", "remove", user_id]) == 1
    capsys.readouterr()
    assert main(["user", "list"]) == 0
    assert capsys.readouterr().out == ""


def test_doctor_rebuild_refuses_while_server_is_running(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                        capsys: pytest.CaptureFixture[str]) -> None:
    """serve が使っているデータディレクトリには rebuild をかけない（同じ Chunk の行を 2 つのプロセスが作り合う）。"""
    from minutes_local.__main__ import main
    from minutes_local.bootstrap import acquire_data_dir_lock
    # Arrange: 動いている serve の代わりにロックを持つ
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    lock = acquire_data_dir_lock(tmp_path)
    assert lock is not None
    try:
        # Act / Assert
        assert main(["doctor", "--rebuild"]) == 1
        assert "stop the server" in capsys.readouterr().err
    finally:
        os.close(lock)


def test_unowned_warning_asks_to_copy_the_database_first(capsys: pytest.CaptureFixture[str]) -> None:
    """所有者の居ない会議の警告は、置き換える前に今の DB を WAL ごと別名へ移させ、バックアップの後のノートと要約が失われることを伝える（§2.5）。"""
    from minutes_local.__main__ import _warn_unowned
    # Act
    _warn_unowned(["u-gone"])
    # Assert
    err = capsys.readouterr().err
    assert "u-gone" in err
    assert "first move (do not copy) the current database aside" in err and "minutes.sqlite-wal" in err
    assert "Notes and summaries created after that backup are lost unless you move the set-aside files back" in err
    # 戻すときも、置き換えた DB を WAL ごと先に移させる（置き換え後の WAL が戻した DB に適用されない）
    assert "To move them back, stop the server, first move the replacement minutes.sqlite and its minutes.sqlite-wal" in err
    # Act / Assert: 報告する ID が無ければ何も出さない
    _warn_unowned([])
    assert capsys.readouterr().err == ""
```

## 23.8 テストと設計判断の対応

| §2 の判断 | テスト |
| --- | --- |
| Live：PUT 直後に生成、VAD なし、確定パイプラインに触れない、finalize 後に再利用 | `test_live_job_created_on_put_and_reused_after_finalize` |
| Live の結果の再利用も、Chunk の完了と同じトランザクションでジョブを `completed` にする（コミット後の lease 切れで `failed` にならない。§21 `handle_transcribe`） | `test_committed_live_reuse_is_not_recovered_as_a_failed_job` |
| STT の再実行が残した前の行（merge 済み）は Live の結果として再利用せず、STT をやり直す（§21 `handle_transcribe`）。merge 前の再実行は merge を通っていない Live の行を捨て、選んだモデルで撮り直す（§8 `request_rerun_stt`） | `test_rerun_after_live_reuse_transcribes_again`、`test_rerun_before_merge_does_not_reuse_live_rows` |
| merge を通っていない Live の行（`merge_reason` が無い）は、STT に失敗した Chunk の gap を隠さない。前の版から残した行（`merge_reason` が付く）は版を問わず行として数える（§18 `render_lines`） | `test_failed_chunk_with_only_unmerged_live_rows_is_a_gap` |
| Live State（RUNNING / DEGRADED / STOPPED） | `test_live_state_degrades_with_lag` |
| Live の小区分既定オフと警告 | `test_live_disabled_on_small_tier_by_default` |
| 話者ラベル割当・名前は利用者・LLM 入力の `[S1:名前]` | `test_diarize_assigns_labels_and_names_are_user_assigned` |
| 話者分離の後に transcribe の再試行で segments を置き換えても話者を引き継ぐ（分離は再実行しない） | `test_transcribe_retry_after_diarize_keeps_speakers` |
| STT の再実行は話者の名前（`meeting_speakers`）を消さず、新しい segments は前の話者を引き継ぐ（§8 `request_rerun_stt`） | `test_rerun_keeps_speaker_names_and_carries_speakers` |
| 無音と判定した Chunk の手動 STT は分離を作り直し、拾い直した segments だけに話者を付ける（前の話者・名前付きのラベルは変えない） | `test_manual_transcribe_of_skipped_chunk_gets_speakers_without_relabeling` |
| 話者の付いた segments が無くても、`meeting_speakers` にあるラベル（保存済みの名前）は分離の新しい話者に使わず、避けて振り直す（§21 `handle_diarize`・`_align_labels`） | `test_diarize_without_labelled_segments_does_not_reuse_saved_labels` |
| 作り直した分離のラベルは、重なりの合計が最大になる 1 対 1 の対応で前のラベルを継ぐ（貪欲法ではない）。分かれた話者は重なりの大きい方だけが継ぎ、まとまった話者は 1 つだけ継ぎ、相手の無いラベルは新しいラベルになる（`_align_labels`） | `test_align_labels_maximizes_total_overlap_instead_of_taking_the_largest_pair_first`・`test_align_labels_handles_split_merged_and_unmatched_speakers` |
| 手動 STT の Chunk が分離の実行中に完了したら、実行中の分離を pending に戻して結果を捨てさせ、その Chunk を含めて分離し直してから merge する（§8 `on_transcribe_completed`・`repo_phase3.requeue_running_job`） | `test_manual_stt_finishing_during_diarize_reruns_the_diarize` |
| 分離が手動 STT の Chunk より先に終わっても merge を作らず（`on_diarize_finished` は全 Chunk の終端を待つ）、Chunk の完了で分離を作り直す | `test_diarize_finishing_before_manual_stt_does_not_merge_early` |
| merge の実行中（書き込みの後・完了の記録の前）に手動 STT の Chunk が初めて完了しても、結果を staged に置き、分離を作り直してから作り直した merge が話者付きで入れる（§21 `handle_transcribe`） | `test_manual_stt_committed_during_merge_rediarizes_then_remerges` |
| lease 済みの merge が書く前に手動 STT の Chunk が初めて完了すると、その merge の行を消して書かせず（話者の無い segments を公開しない）、作り直した分離の完了後の merge が話者付きで入れる（§8 `on_transcribe_completed`・`repo_phase3.discard_meeting_job`） | `test_manual_stt_committed_before_leased_merge_writes_discards_that_merge` |
| 同時に走らせる話者分離は `MAX_CONCURRENT_DIARIZE` 本まで。pending に戻した分離の次の試行は、旧い試行のスレッドが抜けるまで分離を始めず、その間 Runner は分離と（STT と並べない設定なら）要約を lease しない。lease した分離の行がある間も（枠を取る前でも）次の分離を lease しない。分離を待つハンドラがキャンセルされても、スレッドが抜けるまで枠を返さない（§7 `diarize_slots`・§9 `allowed_types`・§21 `handle_diarize`） | `test_requeued_diarize_waits_for_the_running_attempt`、`test_cancelled_diarize_keeps_the_slot_until_its_thread_exits`、`test_leased_diarize_blocks_next_diarize_before_taking_the_slot` |
| 結果をコミットした後に VAD が failed で確定したとき、話者分離が有効なら merge ではなく分離から続ける（Runner・Sweeper のどちらでも。§8 `on_job_failed`） | `test_vad_failing_after_its_committed_result_goes_through_diarization` |
| 分離が failed で確定して作った merge ジョブ（`on_job_failed` の戻り値）は、Runner の失敗時も Sweeper の回数切れも、コミット後に流す（完了時の後続ジョブと同じ。§8 `on_job_failed`・§9 `_on_failure`・Phase 2 §14 `sweep_once`） | `test_failed_diarize_publishes_the_merge_job_it_creates`、`test_exhausted_diarize_publishes_the_merge_job_it_creates` |
| lease できる分離が待っていれば、ライブ STT が絶えず届いても新しい STT を lease せず、実行中の STT が抜けたら次の 1 件を分離に予約する（vad_chunk が絶えず届いても分離が先）。待つ分離が無い（再試行の待ち時間中を含む）なら従来の優先度の順（§9 `allowed_types`・`repo_phase3.has_ready_job`） | `test_pending_diarize_is_admitted_despite_a_replenished_live_queue`、`test_stt_keeps_priority_when_no_diarize_is_ready`、`test_ready_diarize_is_leased_before_a_replenished_vad_queue` |
| 固まった分離は時間切れで見放し、ジョブは再試行せず failed にして話者分離なしで merge・要約へ進む。枠はスレッドが抜けるまで返さず、見放したスレッドは STT と要約の排他で数えない（§21 `handle_diarize`・§9 `_on_failure`・`allowed_types`） | `test_hung_diarize_times_out_and_keeps_the_slot_until_its_thread_exits` |
| 見放したスレッドが枠を持つ間に来た・待っている分離は、待たずに `failed` にして merge へ進む。STT は止めず、枠が空いて STT と重なるなら `pending` に戻す（§9 `allowed_types`・§21 `_acquire_diarize_slot`） | `test_pending_diarize_fails_over_to_merge_while_an_abandoned_thread_holds_the_slot`、`test_diarize_waiting_for_the_slot_gives_up_when_its_holder_is_abandoned`、`test_diarize_returns_to_pending_when_the_slot_frees_up_while_stt_is_running` |
| STT と分離の時間切れの係数は、区分ではなく実行デバイスで選ぶ（Apple Silicon は `gpu_*` でも CPU。§21 `handle_transcribe`・`_diarize_timeout_s`） | `test_stt_timeout_follows_device_not_tier`（Phase 2）、`test_diarize_timeout_follows_provider_device_not_tier`、長さは `test_diarize_timeout_counts_gaps_in_each_source_timeline` |
| 分離の読み込みは、Chunk ごとにその source の残りの上限を渡し、上限を超える音声は全量を PCM にする前に断る（読む量を WAV はヘッダ + PCM、圧縮ファイルは最悪の符号化の大きさ `max_encoded_bytes` で止め、圧縮ファイルはさらに上限 + 1 サンプルで止めた復号で判定。§16 `read_pcm`・§21 `_load_and_diarize`） | `test_read_pcm_rejects_audio_longer_than_limit_before_decoding_all`、`test_read_pcm_bounds_compressed_file_read_before_decoding`、`test_flac_worst_case_bound_admits_incompressible_audio`、`test_diarize_reads_each_chunk_within_remaining_timeline_budget` |
| 書き込みをコミットした merge は、同じトランザクションで `completed` にするので回収しない。その後に終わった撮り直しと、書き込みの前に failed になった merge の実行中に置いた撮り直しは、作り直した merge が公開する（同じミリ秒でも）。落ち続ける merge は際限なく作り直さない（§8 `rerun_merge_for_staged`・§21 `handle_merge`。Phase 2 のテストを Phase 3 の pipeline で実行） | `test_committed_merge_is_not_recovered_and_does_not_reopen_the_meeting`、`test_committed_merge_expiring_after_staged_retry_schedules_followup_merge`、`test_merge_failing_without_commit_is_not_recreated_endlessly`（Phase 2 §23） |
| 登録済みの録音を書き込みロックの中で照合する読み取り（復号を含む）が止まったら、上限で打ち切ってロックを手放し、`500` を返す（成功も書き戻しもしない。§20.2 `_recheck_under_lock`） | Phase 2 `test_phase1_server_compat.py` の `test_stalled_recheck_of_a_chunk_registered_while_waiting_releases_the_write_lock`（Phase 3 の routes でも通る） |
| 書き込みロックの中の録音の有無の確かめ直しとディレクトリの同期が止まったら、打ち切って `500` を返す（行・会議・ジョブを変えない。§20.2） | Phase 2 `test_phase1_server_compat.py` の `test_stalled_storage_does_not_hold_the_write_lock_or_acknowledge`（Phase 3 の routes でも通る） |
| ハンドラが作ったジョブのイベントは、コミットの後に DB を読まずに流す。配信に失敗しても、コミット済みのジョブを再試行しない（§21） | Phase 2 `test_jobs.py` の `test_created_job_is_published_without_reading_after_the_commit`、`test_failed_notification_does_not_rerun_a_committed_job`（Phase 3 のハンドラでも通る） |
| 重複として残した行が別の行に置き換わったら、外した行を見直す（§14 `resolve_source`） | Phase 2 `test_overlap_and_merge.py` の `test_rows_dropped_for_a_replaced_row_are_reconsidered`・`test_separate_utterance_survives_the_merge_when_its_cover_is_replaced`（Phase 3 の merger でも通る） |
| 分離失敗 / モデル未配置 / プロセスごと落ち続けても merge へ | `test_diarize_failure_does_not_block_merge`、`test_diarize_model_missing_does_not_wait`、`test_diarize_that_keeps_crashing_does_not_block_merge` |
| 実 Provider：無音 Chunk を挟んでも話者区間の時刻がずれない、上限は `max_speakers`、一時ファイルはデータディレクトリの中 | `test_assemble_timeline_pads_gaps_with_silence`、`test_pyannote_provider_keeps_absolute_time_across_skipped_chunk`、`test_speaker_after_silent_chunk_is_not_shifted` |
| エコー除去（英語は単語単位で比べる） | `test_echo_from_system_is_dropped_on_mic`、`test_english_echo_is_compared_by_words` |
| 言語判定がモデルを読み込んでいる間は、取り直したモデルに置き換えない（§13） | `test_model_is_not_replaced_while_language_detection_loads_it` |
| Chunk 単位言語判定・比率・混在時の要約言語 | `test_auto_detects_per_chunk_and_mixed_summary_language`、`test_dominant_language_selects_prompt`、`test_resolve_chunk_language_rules` |
| STT の再実行中の言語比率はやり直しの結果（staged）で数え、公開中の前の行は残す。確信度の低い Chunk はやり直しの主言語にフォールバックする（§2.3・`repo_phase3.language_ratio`） | `test_rerun_language_ratio_counts_staged_results` |
| やり直しの STT に失敗して failed にした Chunk は前の行を数え直し、その比率を保存する（§8 `on_transcribe_failed`） | `test_failed_rerun_chunk_counts_its_previous_rows_in_saved_ratio` |
| その Chunk を再試行（`POST /jobs/{id}/retry`）で queued に戻したら、前の行を数えない比率を同じトランザクションで保存し直す（§8 `pipeline.retry_failed_job`。録音の修復の後の再開も同じ） | `test_retried_rerun_chunk_excludes_its_previous_rows_from_saved_ratio` |
| 比率は merge が除いた行（`dup_of`・`echo_of`）を数えない。merge の後は公開中の行の比率と同じ（§6 `repo_phase3.language_ratio`） | `test_language_ratio_counts_only_rows_the_merge_publishes` |
| 確信度の低い Chunk のフォールバック先の主言語は、音声の読み取り・判定を待った後に読み直した比率で決める（空なら ja。§21 `_run_stt`） | `test_low_confidence_fallback_rereads_ratio_after_audio_read` |
| 圧縮の往復検証・不一致時の保持 | `test_compress_replaces_wav_after_roundtrip`、`test_compress_keeps_wav_when_roundtrip_mismatches`、`test_flac_codec_roundtrip_is_bit_exact`（実コーデック。`soundfile` がなければ skip） |
| 圧縮と他の処理の競合（読み取りの読み直し・再実行後は切り替えない・残った WAV の掃除） | `test_reader_follows_chunk_replaced_by_compression`、`test_compress_does_not_switch_after_job_was_withdrawn`、`test_compress_retry_removes_wav_left_by_crash` |
| バックアップ・整合性・再構築・逆同期 | `test_backup_prune_and_restore`、`test_rebuild_from_recordings`、`test_rebuild_keeps_end_time_from_phase2_snapshot`、`test_missing_chunk_is_reported_for_resync` |
| バックアップの原子性・壊れたバックアップと、このアプリのスキーマを持たない（`schema_version` が無い・新しすぎる）バックアップを復元元にしない | `test_backup_failure_leaves_no_partial_file`、`test_restore_skips_broken_backup` |
| バックアップは 24 時間に 1 回・定期処理のループが失敗で終わらない | `test_scheduler_backs_up_only_when_a_day_has_passed`、`test_scheduler_loop_survives_failed_iteration` |
| 圧縮後の古い行を検証した圧縮ファイルへ向け直す。行が指すファイルが壊れていれば向け直し、健全なら向け直さない。代わりがなければ `missing` | `test_rebuild_relinks_chunk_compressed_after_backup`、`test_rebuild_relinks_only_when_existing_recording_is_corrupt`、`test_rebuild_relink_records_the_bytes_it_validated` |
| 圧縮ファイルから作り直した行に `codec` と `sha256_flac` を記録する（控えの有無によらない。値は検証した 1 回の読み取りのもの。§18 `rebuild`） | `test_rebuild_records_compressed_file_of_new_rows`、`test_rebuild_new_row_records_the_bytes_it_validated` |
| rebuild は、読んだ後に消えた・読めなくなった録音をそのファイルだけ飛ばし、残りを復元する（§18 `rebuild`） | `test_rebuild_skips_recording_that_disappears_after_reading` |
| rebuild は、上限（`REBUILD_MAX_CHUNK_SAMPLES`）を超える録音を全量を読まずに飛ばし、残りを復元する。読む量を上限 + 1 バイトで止め、圧縮ファイルの復号も上限で止める（§18 `_read_chunk_file`） | `test_rebuild_skips_recording_larger_than_chunk_limit` |
| VAD・STT（`_run_stt`）の読み取りが OSError（権限・取り外し）でも、壊れた WAV と同じく修復を確かめ直し、読めなければ missing にして INVALID_AUDIO で止める（§21 `_recover_unreadable_chunk`）。Live STT（`with_overlap=False`）は確かめ直さず、save_status を変えずに INVALID_AUDIO で止める（欠損の判定は確定の VAD・STT に任せ、後で読めれば確定の処理は進む） | `test_vad_rechecks_chunk_when_read_raises_os_error`、`test_stt_rechecks_chunk_when_read_raises_os_error`、`test_live_stt_read_failure_does_not_mark_chunk_missing` |
| VAD・STT（Live STT を含む）・圧縮の音声の読み取りは、イベントループではなくデーモンのスレッドで行い、`CHUNK_READ_TIMEOUT_S` で打ち切って TIMEOUT にする（missing にしない。圧縮は WAV のまま）。枠（`CHUNK_READ_MAX_WORKERS`）は確かめ直しとは別で、スレッドが終わるまで返さず、枠が無ければ読み取りを始めずに TIMEOUT にする（`ReadSlotBusyError`。回数を使わずに 5 分ごとに再試行する。どの枠でも同じ。STT が Overlap に使う前の Chunk の読み取りだけは、再試行にせず Overlap なしで続ける。§21 `_read_off_loop`）。圧縮の読み取りは確定のジョブ（VAD・STT）とも別の枠（`COMPRESS_READ_MAX_WORKERS`）で行い、止まった圧縮の読み取りが確定のジョブの枠を埋めない。Live STT の読み取りも別の枠（`LIVE_READ_MAX_WORKERS`。Runner の上限 `MAX_CONCURRENT_STT_LIMIT` と同じ数）で行い、止まった Live の読み取りが確定のジョブの枠を埋めない。圧縮の置き換えを追う行の読み直しは、共有の `_read_conn` ではなく読み取りのスレッドで開く専用の接続で行う（§21 `_lookup_chunk_isolated`） | Phase 2 `test_jobs.py` の `test_chunk_read_runs_off_event_loop_and_times_out`・`test_chunk_read_fails_fast_when_read_workers_are_busy`・`test_busy_read_slots_retry_without_using_attempts`・`test_transcribe_runs_without_overlap_when_no_read_slot_for_previous_chunk`（Phase 3 の handlers でも通る）、`test_compress_read_runs_off_event_loop_and_times_out`、`test_stalled_compress_reads_leave_read_slots_for_final_jobs`、`test_stalled_live_reads_leave_read_slots_for_final_jobs`、`test_reader_lookup_off_loop_does_not_use_shared_read_conn` |
| 読み取り自体の `TimeoutError`（OSError の子。ETIMEDOUT など）は打ち切りと分け、読めないファイルとして確かめ直しを経て missing・INVALID_AUDIO にする。投げ直すのは上限の前に失敗で終わったときだけで、上限の時点で終わっていなければ、直後に成功・失敗のどちらで終わっても打ち切りの TIMEOUT にする（§21 `_read_off_loop`） | `test_chunk_read_os_timeout_is_treated_as_unreadable`、Phase 2 `test_jobs.py` の `test_chunk_read_unfinished_at_deadline_is_job_timeout`・`test_chunk_read_failing_before_deadline_raises_read_error` |
| STT が読めなかった Chunk も、lease が失効していれば missing にせず、修復済みなら missing にせず続ける。Overlap に使う前の Chunk が読めなければ Overlap なしで続け、どちらの Chunk も missing にしない（§21 `_run_stt`） | Phase 2 `test_jobs.py` の `test_transcribe_from_expired_lease_does_not_mark_chunk_missing`・`test_transcribe_does_not_mark_chunk_missing_after_repair`・`test_transcribe_with_unreadable_previous_chunk_runs_without_overlap`（Phase 3 の handlers でも通る） |
| 修復の確かめ直しは書き込みロックの下で行い（修復と割り込まない）、`VAD_RECHECK_TIMEOUT_S` で打ち切る。打ち切ったら missing にせず、ロックを手放して TIMEOUT で再試行に回す。読み取りは共有の executor ではなく専用の上限付きのスレッド（`VAD_RECHECK_MAX_WORKERS`）で行い、打ち切った読み取りもスレッドが終わるまで枠を占め、枠が無ければ読み取りを始めずに TIMEOUT にする（枠は待たず、打ち切りと同じく回数 `max_attempts` を 1 回使う。VAD と STT で共有する。§21 `_recover_unreadable_chunk`） | Phase 2 `test_jobs.py` の `test_vad_repair_recheck_is_bounded_and_does_not_mark_missing_on_timeout`・`test_vad_repair_recheck_keeps_capacity_while_timed_out_reads_run`（Phase 3 の handlers でも通る） |
| 起動時の復旧（バックアップあり / なし）で録音ファイルから作り直す。復元の途中で止まっても次の起動がやり直す | `test_startup_recovery_rebuilds_meetings_missing_from_database`、`test_interrupted_restore_resumes_on_next_start` |
| 古いバックアップから戻った会議と、同じ ID で録り直した別の世代の録音を混ぜない。手順どおりに録り直した方を取り戻せる（§2.4・§18） | `test_recovery_keeps_recordings_of_two_generations_apart`、`test_recording_sent_again_with_the_same_audio_is_recovered_by_moving_it_aside`、`test_recovery_does_not_register_chunks_it_cannot_attribute`、`test_rebuilt_meeting_keeps_the_generation_of_its_recording` |
| 復旧の控えは警告を出してから消す。警告の前に止まっても次の起動がもう一度知らせる（§2.4・§22 `_warn_recovery`） | `test_recovery_warning_survives_exit_before_it_is_printed` |
| 壊れた `meeting.json` で rebuild を止めない・確定前の会議と、読めない控えの会議（確定したかが分からない）は `recording` に戻す | `test_rebuild_drops_malformed_stop_pair`、`test_rebuild_drops_malformed_end_time`、`test_rebuild_tolerates_malformed_snapshot_fields`、`test_rebuild_tolerates_snapshot_that_is_not_an_object`、`test_rebuild_restores_unfinalized_meeting_as_recording` |
| 利用者分離・階層・公平 lease・TLS・LAN bind 拒否 | `test_users_lan.py` |
| 重ねない設定では、要約の実行中にライブ STT も lease しない。重ねてよいかは、ライブ STT が実際に読むモデルで決める（§9） | `test_live_stt_is_not_leased_while_a_summary_is_running`、`test_live_stt_overlap_follows_the_model_it_will_load` |
| 要約の行が消えても、LLM の推論が終わるまで STT（ライブを含む）を lease しない（§9 `_run_handler`） | `test_live_stt_waits_for_a_summary_whose_row_vanished` |
| Phase 3 の lease・差し戻しも、時計が戻っても `updated_at` を必ず進める（Phase 2 §8） | `test_phase3_job_transitions_advance_updated_at_when_the_clock_goes_back` |
| 重ねない要約の前に待機中の STT のワーカーのモデルを手放す。ライブ STT と、行が消えた旧い試行の推論が走っている間は止めない（§9） | `test_idle_workers_are_released_only_when_no_stt_is_running` |
| 再送の照合の間に圧縮が切り替えた Chunk を WAV に戻さない（§20.2 `_settle_registered_chunk`） | `test_resend_during_compression_keeps_the_compressed_chunk` |
| 照合の後に欠けた Chunk は missing にして確定を断り、逆同期で再送させる（§20.2・§2.4） | `test_audio_lost_after_the_file_check_is_reported_for_resync` |
| PUT がロックを待つ間に別の利用者が同じ ID で作り直した会議には書かない（§20.2） | `test_put_waiting_for_the_lock_does_not_write_into_a_meeting_recreated_by_another_user` |
| CLI：同名の利用者の拒否と削除、serve の動作中は `doctor --rebuild` を断る | `test_user_cli_rejects_duplicate_name_and_removes_user`、`test_doctor_rebuild_refuses_while_server_is_running` |
| CLI：serve より先の `doctor --init-tls`・`user add` も、データディレクトリを作成の瞬間から 0700 にし、既にあれば鍵を作る・DB を開く前に締める。鍵は新しいファイルに作成の時点から 0600 で書いてから置き換える（その場で書き直すと、書き込みの失敗で前の鍵を失い、緩かった間に開かれた記述子から新しい鍵が読める。§19 `generate_self_signed`・§22 `_cmd_doctor`・`_cmd_user`） | `test_generate_self_signed_creates_key_owner_only_from_creation`、`test_generate_self_signed_keeps_old_key_when_writing_new_key_fails`、`test_cli_before_serve_creates_data_dir_owner_only`、`test_cli_before_serve_tightens_existing_data_dir_first` |
| マイグレーション 009〜012 | `test_apply_phase3_moves_files_and_extends_job_types`、`test_apply_phase3_keeps_other_recordings_when_meeting_id_equals_user_id` |
| 要約が始めるときに選び直した LLM が載らなければ、ライブ STT・話者分離が走っている間は推論を始めない。見放した分離のスレッドは待たない。STT（ライブを含む）も、始めるときのモデルが実行中の要約と一緒に載らなければ待つ（§21 `_make_room_for_summary`・`_run_stt`。Phase 2 §13） | `test_summary_waits_for_live_stt_and_diarization_when_its_llm_grows`、`test_stt_whose_model_grew_waits_for_the_running_summary` |
| 消した merge の代わりに話者分離を作り直すときも、今のジョブの全件を流す（画面が入れ替えるのは同じ種別の行だけ。Phase 2 §21.4） | `test_removed_merge_replaced_by_a_diarization_publishes_the_whole_list` |
| 移行の前に落ちた会議の削除の録音を、移行の後の場所（`recordings/local/…`）へ戻す（Phase 2 §10.4 `put_back`） | `test_delete_interrupted_before_the_migration_is_put_back_after_it` |
| Phase 2 の回帰 | Phase 2 §23 のテストの全件（`test_phase1_contract.py` は物理パスのみ更新。`test_phase1_server_compat.py` は `recording_dir()` 経由なので無変更） |

---

# 24. Invariant 対応・DoD・実装順序

## 24.1 Invariant 1〜10（Phase 3 で影響する箇所）

| Invariant | Phase 3 での担保 |
| --- | --- |
| 1 Live STT failure ≠ Recording failure | `live.on_chunk_registered` はジョブを生成するだけで PUT の成否に影響しない（例外は `insert_job` の冪等失敗のみ）。`handle_live_transcribe` は `stt_status` を触らない。Live ジョブの失敗は後続に影響しない（§9 `_on_failure`）。ブラウザ側は `NO_AUDIO_FRAMES` で Live を自動停止（client 文書 §8） |
| 2 AI failure ≠ Transcript loss | Phase 2 と同じ。要約言語の判定（§21 `_summary_language`）は読み取りのみ |
| 3 STT failure ≠ Recording loss | `handle_compress` は往復検証に成功し、lease が現行で、Chunk が読んだ時のままのときだけ WAV を消す。`read_pcm` は FLAC でも WAV sha256 で照合。読み取りは圧縮による置き換えを読み直して追う（`read_chunk_pcm`。正常な Chunk を `missing` にしない）。`rebuild` は既存行を上書きせず、確定前の会議を `recording` に戻して残りの Chunk を受け取れるようにする |
| 4 Queue failure ≠ Job metadata loss | 010 のテーブル再作成は `INSERT ... SELECT *` で行を保つ（§23.2）。`processing_jobs` が唯一の Job Store である点は不変 |
| 5 Duplicate delivery ≠ Duplicate transcript | `uq_live_job` / `uq_diarize_job` / `uq_compress_job`。`handle_live_transcribe` と `handle_transcribe` は既存セグメントがあれば挿入しない（`handle_transcribe` は `completed` の Chunk の再試行だけ、segments を置き換える） |
| 6 AI regeneration ≠ Manual note overwrite | 変更なし |
| 7 VAD false negative ≠ Original audio loss | Live はブラウザ VAD の `has_voice=false` をスキップするだけで、確定 STT は Phase 2 の経路（サーバー VAD + 手動 STT）で救済できる |
| 8 Browser tab hidden ≠ timer-based recording failure | サーバー側の日次スケジューラ・Sweeper は録音と無関係 |
| 9 Speaker source ≠ Speaker identity | ラベル `S1..Sn` は経路でも人物でもない。名前は `PUT /speakers` で利用者のみが付け、プロンプト v2 は名前付きラベル以外を担当者にしない（§15）。`validate` 段 4 は Phase 2 のまま |
| 10 Queue ≠ Source of Truth | `rebuild` が `recordings/` + `meeting.json` から `meetings` / `audio_chunks` を再構築できる。`backup` は SQLite を再構築可能なメタデータとして扱う。DB が壊れてバックアップが 1 つもなくても、空の DB で起動して録音ファイルから作り直す（§22） |

## 24.2 Definition of Done（Phase 3 サーバー側）

| 項目 | 状況 | 担保箇所 |
| --- | --- | --- |
| Live STT が録音中に段階的に出る（遅延 30〜60 秒。話者分離の実行中は分離が終わるまで遅れる。§9） | 設計済・テスト済（生成・再利用）・実機（遅延） | §10、§23.3 |
| Live 有効時に `NO_AUDIO_FRAMES` が増えない | 実機 | client 文書 §8、`usage_metrics(live_lag_ms)` |
| 話者ラベルが付き、名前は利用者が割り当てる | 設計済・テスト済（Fake と、Pipeline を差し替えた実 Provider）・実機（pyannote 本体。§12 の表の「3-h」の行） | §12、§20.4、§23.4 |
| 話者分離なしでも transcript / 要約が完了する | テスト済 | §23.4 |
| 日英混在会議で Chunk ごとに言語が付き、要約言語が規則どおり | 設計済・テスト済・実機（判定精度） | §13、§21、§23.5 |
| FLAC 化後も STT 再実行・transcript 取得・finalize 再実行が動く | テスト済（Fake コーデック。実コーデックは往復と破損入力のみ）・実機（実コーデックでの一連の動作） | §16、§23.6 |
| DB 破損から自動復元（バックアップなしでも起動）、復元後に録音ファイルから自動で作り直す、`doctor --rebuild` で行を再構築 | テスト済 | §17、§18、§22、§23.6 |
| バックアップが 1 日 1 世代で、再起動の繰り返しで古い世代を失わない | テスト済 | §11、§23.6 |
| 欠損 Chunk が `registered=false` で返り、再 PUT で復旧 | テスト済 | §20.2、§23.6 |
| 利用者ごとの分離、公平 lease、TLS 証明書、LAN bind の TLS 必須 | テスト済（証明書生成）・実機（ブラウザ受け入れ・LAN 遅延） | §19、§20.1、§23.7 |
| Phase 1 §12・Phase 2 §14 の契約が不変 | テスト済 | §23.1（Phase 2 テストの回帰） |
| 外部通信ゼロ（`httpx` は 2 モジュールのみ。ほかの通信手段も許可したモジュールだけ） | テスト済 | Phase 2 `test_imports.py` が Phase 3 でも通る |

## 24.3 実装順序

| Step | 内容 | 通過すべきテスト |
| --- | --- | --- |
| 3-a | §1.1 `pyproject.toml`、§4 マイグレーション、§5〜§6 設定とモデル、§16 ファイル階層 | `test_migration_phase3.py`、Phase 2 の回帰 |
| 3-b | §7〜§9 パイプラインと Runner、§20 API | Phase 2 の回帰、`test_phase1_contract.py` |
| 3-c | §10 Live + §20.4 | `test_live.py` |
| 3-d | §12 話者分離 + §14 エコー + §15 プロンプト v2 | `test_diarization.py` |
| 3-e | §13 言語判定 + §21 `_summary_language` | `test_language.py` |
| 3-f | §16 コーデック + §11 スケジューラ + §17 バックアップ + §18 再構築 | `test_codec_recovery.py` |
| 3-g | §19 利用者・TLS + §20.1 所有者照合 + §22 CLI | `test_users_lan.py` |
| 3-h | 実機：pyannote / faster-whisper `detect_language` / libsndfile / LAN 2 台構成 | §24.2 の実機項目 |

Step の順序で気を付ける点：

* Phase 2 のファイルのうち `jobs/sweeper.py` と `db/repo.py` は Phase 3 で変更しないが、Phase 2 側の `pipeline.on_job_failed()`（Phase 2 §12）は Phase 3 の `jobs/pipeline.py` で `diarize_meeting` の分岐を足した版に置き換わる（§8）。この版は分離の失敗で作った merge ジョブ、入れ替え待ちの撮り直しを公開する merge（`rerun_merge_for_staged`）、VAD の失敗の後に作った分離か merge の id を返し、Phase 2 の Sweeper（`sweep_once`）はその行をトランザクションの中で読んでコミット後に流す（Phase 2 の版が返すのは後の 2 つで、どちらも merge）。3-b で `pipeline.py` を差し替えるときに落とさない
* 3-d の話者分離のテストは pyannote を入れずに通る（Pipeline の差し替え。§12）。`diarization` extras を入れるのは 3-h
* 3-f の `test_flac_codec_roundtrip_is_bit_exact` は `soundfile` がなければ skip になる。`dev` extras（§1.1）を入れて、skip ではなく通過になっていることを確かめる

3-h（実機）で確かめる項目と、結果を書き戻す場所：

| 項目 | 手順 | 書き戻す場所 |
| --- | --- | --- |
| pyannote のモデルの配置 | 配布元から取得し `{dataDir}/models/diarization/` に置く。`config.yaml` の参照をローカルの絶対パスにする。`doctor` の `diarization` 行が `available` になる | §12 の表「モデルの場所」「取得」 |
| 通信しないこと | ネットワークをつないだまま話者分離を 1 回実行し、終わってから 60 秒以上待っても外向きの接続が出ないことを確かめる（`HF_HUB_OFFLINE`・`PYANNOTE_METRICS_ENABLED`）。pyannote.audio 3.x と 4.x の両方で行う | §12 の表「通信」 |
| Pipeline の戻り値 | 入れた版で `itertracks(yield_label=True)` が使えるか、`speaker_diarization` 属性を経由するか | §12 の表「戻り値」、`_run()` の末尾 |
| 所要時間とメモリ | 60 分・2 source の会議で `diarize_duration_ms` とプロセスの最大メモリを記録する（Apple Silicon は CPU） | §3 の表 |
| 言語判定 | 日英混在の録音で `language_prob` と判定結果を確かめる | §3 の表 |
| FLAC の一連の動作 | `compress_after_days=0` にして圧縮 → STT の再実行 → transcript 取得 | §24.2 |
| LAN | 2 台構成で `doctor --init-tls --host <名前>` → `serve --bind 0.0.0.0 --tls` → 別の端末から証明書を受け入れて録音 | §3 の表、§24.2 |

---

*本書のコードは Fake Provider によるテストで検証済みだが、pyannote の話者分離、Whisper の言語判定、libsndfile の FLAC、自己署名 TLS のブラウザ受け入れ、LAN 越しの遅延は実機でのみ確認できる。§24.2 の実機項目を通過したものだけを Phase 3 サーバー側の完了とする。*
