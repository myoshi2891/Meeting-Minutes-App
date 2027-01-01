# 議事録Webアプリケーション Phase 2 / Phase 3 基本設計書（完全ローカル処理版）

**対象フェーズ:** Phase 2 ── finalize 済み会議を、利用者のマシン上だけで「確定 transcript → AI 議事録 → 手動編集」まで処理する。System Audio の追加を含む。
**Phase 3:** Live STT / 話者分離 / FLAC / 高度な復旧 / LAN 共有 ── 方針と接続点のみ（概要レベル）。
**設計方針:** Local-First / Zero External Data Egress / Recording-First / Fault-Tolerant / At-Least-Once / Hardware-Aware Degradation
**上位文書:** システム設計書 v4.0、Phase 1 詳細設計書（`docs/design-local-phase1.md`）。本書は両者の「Recording is Source of Truth」原則と Invariant 1〜10 を変更せずに継承する。
**粒度:** 基本設計。アーキテクチャ・API 契約・SQLite スキーマ・状態遷移・アルゴリズム方針までを確定し、実装コードは TypeScript 型定義と SQL DDL に限る。Python 側はモジュール構成と責務の記述にとどめる。
**技術選定（確定）:** 常駐サーバーは Python（FastAPI + SQLite + faster-whisper + Ollama HTTP API）。
**配置:** `docs/design-local-phase2.md`（2026-11-12 にリポジトリ直下から `docs/` 配下へ移行）。

---

# 1. エグゼクティブサマリー

Phase 1 は「Mic 音声を 30 秒 Standalone WAV として IndexedDB と常駐サーバーに保存し、finalize する」までを詳細設計した。Phase 2 のゴールは次の一文で表す。

> **finalize 済み会議が、外部への通信なしに、利用者のマシン上だけで確定 transcript と AI 議事録になる。**

そのために Phase 2 で追加する要素は 3 群に分かれる。

| 群 | 要素 | v4.0 / Phase 1 での位置づけ |
| --- | --- | --- |
| 録音の拡張（ブラウザ） | System Audio（2 系統目の `pcm-chunker`）、Mic/System ドリフト実測 | v4.0 §12〜§13、Phase 1 §8.3・§29 |
| 処理基盤（サーバー） | ハードウェア検出、SQLite ジョブテーブル（Queue の代替）、Retry / Sweeper / failed（DLQ の代替）、STT ワーカー、サーバー側 VAD | v4.0 §20〜§27・§44〜§56、Phase 1 §3.7・§25 |
| 成果物の生成（サーバー + ブラウザ） | Transcript Merger、要約（ローカル LLM）、Hallucination 対応、`meeting_summary_versions`、BlockNote 手動編集 | v4.0 §38〜§41・§57〜§72、Phase 1 §3.8・§3.10 |

Phase 2 で「壊れても録音と transcript を失わない」ことを保証する障害は次の通り。

* STT ワーカーのクラッシュ、GPU OOM、モデルファイル未配置
* Ollama 未起動、応答不正（JSON schema 不一致）、幻覚
* SQLite の一時的ロック競合（`SQLITE_BUSY`）
* サーバープロセスの再起動（lease 中のジョブ）
* System Audio の取得不可（ブラウザ・OS・共有対象依存）

---

# 2. Phase 1 からの継承事項と変更禁止事項

| 区分 | 内容 | 根拠 |
| --- | --- | --- |
| 変更禁止 | Invariant 1〜10、Recording is Source of Truth | v4.0 §125 |
| 変更禁止 | Phase 1 §12 の API 契約（`/v1/health`、`POST /v1/meetings`、`PUT chunk`、`GET chunks`、`POST finalize`）。Phase 2 は**追加のみ**で、既存エンドポイントのリクエスト／レスポンス形状を変えない | 後方互換。Phase 1 クライアントが Phase 2 サーバーに対してそのまま動く |
| 変更禁止 | ブラウザ側の Standalone WAV 生成（PCM16 / Mono / 16kHz、30 秒）。FLAC 化はサーバー側の事後処理に限定（§22） | Phase 1 §14〜§16 |
| 変更禁止 | ファイル配置規約 `{dataDir}/recordings/{meetingId}/{source}/{seq}.wav` と `.part` → `rename` の原子的書き込み | Phase 1 §12.1・§13 |
| 継承（追記可） | SQLite `audio_chunks` の列。Phase 2 は `stt_status` / `vad_source` / `server_vad_score` を追加する | v4.0 §74 |
| 継承 | ハードウェア区分とモデルフォールバック表（Phase 1 §3.7）。本書 §7 で確定 | — |
| 継承 | Hallucination 対応方針「除外 + `rejected` 保持 + 警告」（Phase 1 §3.8）。本書 §12 で確定 | — |
| 継承 | Zero External Data Egress の唯一の例外候補「モデルファイルの明示操作によるダウンロード」（Phase 1 §25）。本書 §7.4 で確定 | — |

---

# 3. Phase 2 / Phase 3 のスコープ表

v4.0 §114 の Phase 分けと、Phase 1 §29 の持ち越し一覧を突き合わせた結果。

| 項目 | 出典 | 配置 | 本書のセクション |
| --- | --- | --- | --- |
| System Audio | v4.0 Phase 2 | Phase 2 | §16 |
| VAD（サーバー側高精度化） | v4.0 Phase 2、Phase 1 §3.2 | Phase 2 | §13 |
| Queue → SQLite ジョブテーブル | v4.0 Phase 2 | Phase 2 | §9 |
| Retry / DLQ | v4.0 Phase 2 | Phase 2 | §9 |
| STT（faster-whisper） | v4.0 Phase 1 Step 3（Groq）の読み替え | Phase 2 | §10 |
| Transcript Merger | Phase 1 §3.10 | Phase 2 | §11 |
| 要約（ローカル LLM） | v4.0 Phase 1 Step 5（Gemini）の読み替え | Phase 2 | §12 |
| Hallucination 除外 UI | Phase 1 §3.8 | Phase 2 | §12、§18 |
| BlockNote エディタ | v4.0 Phase 1 | Phase 2 | §19 |
| ハードウェア検出 | Phase 1 §3.7 | Phase 2 | §7 |
| Mic/System ドリフト実測 | Phase 1 §8.3、v4.0 §123 | Phase 2 | §16.3 |
| モデルファイルの配置・取得 | Phase 1 §25 | Phase 2 | §7.4 |
| Live STT | v4.0 Phase 3 | Phase 3 | §20 |
| 話者分離 | v4.0 Phase 3 | Phase 3 | §21 |
| FLAC | v4.0 Phase 3 | Phase 3 | §22 |
| 高度な復旧 | v4.0 Phase 3 | Phase 3 | §23 |
| LAN 共有 | Phase 1 §3.1 | Phase 3 | §24 |
| リサンプラ -40dB 基準の見直し | Phase 1 §3.3 | Phase 2（STT 導入時に実測） | §27 |

---

# 4. 全体アーキテクチャ

```mermaid
flowchart TB
    subgraph Browser["ブラウザ（同一オリジン、Phase 1 + 拡張）"]
        MIC[Mic<br/>pcm-chunker #1<br/>source=mic] --> IDB[(IndexedDB)]
        SYS[System Audio<br/>pcm-chunker #2<br/>source=system] --> IDB
        IDB --> SAVER[LocalSaveScheduler]
        UI[UI<br/>Transcript / Summary / BlockNote<br/>ジョブ進捗 / モデル表示]
    end

    subgraph Server["常駐サーバー（127.0.0.1:43117、Python 単一プロセス）"]
        API[FastAPI<br/>api/]
        DB[(SQLite WAL<br/>minutes.sqlite)]
        JOBS[JobRunner<br/>jobs/<br/>lease / retry / sweeper]
        STT[STT Worker<br/>stt/<br/>ProcessPoolExecutor × 1..N]
        VAD[Silero VAD<br/>stt/vad]
        MERGE[Transcript Merger<br/>merge/]
        LLMAD[LLM Adapter<br/>llm/]
        HW[HW Detector<br/>hw/]
        FS[("{dataDir}/recordings/")]
        SSE[SSE<br/>/v1/meetings/{id}/events]
    end

    subgraph External["同一マシン上の別プロセス"]
        OLLAMA[Ollama<br/>127.0.0.1:11434]
        MODELS[("モデルファイル<br/>{dataDir}/models/")]
    end

    SAVER -->|PUT chunk / finalize| API
    UI -->|GET transcript / summary<br/>PUT notes / retry| API
    API --> DB
    API --> FS
    API --> SSE --> UI
    API -.->|finalize 時にジョブ生成| JOBS
    JOBS --> DB
    JOBS --> STT
    STT --> VAD
    STT --> FS
    STT --> MODELS
    STT --> DB
    JOBS --> MERGE --> DB
    JOBS --> LLMAD -->|HTTP| OLLAMA
    LLMAD --> DB
    HW --> API
    HW --> STT
```

データの流れは v4.0 §41 の Source of Truth 順序をローカルに読み替えたものである。

```text
{dataDir}/recordings/*.wav（原音）
      ↓ STT Worker
transcript_segments（chunk 単位、Overlap 込み）
      ↓ Transcript Merger
transcript_segments.merged_version = N（確定 transcript）
      ↓ LLM Adapter
meeting_summary_versions（版管理された AI 議事録）
      ↓ 利用者操作のみ
meeting_notes（BlockNote JSON、利用者所有）
```

ローカル LLM の出力を transcript の原本にしない点、AI 議事録が手動ノートを上書きしない点は v4.0 §41・§69 と同じである。

---

# 5. 常駐サーバーのプロセス構成

## 5.1 選定

**単一 Python プロセス（FastAPI + asyncio）に、STT 実行専用の `ProcessPoolExecutor` を持たせる構成を採る。Ollama は別プロセスとして利用者が起動する（またはサーバーが子プロセスとして起動を試みる）。**

| 構成案 | 利点 | 欠点 | 判断 |
| --- | --- | --- | --- |
| A. 単一プロセス + ProcessPool（STT） | インストール・起動が 1 コマンド。SQLite への書き込み主体が 1 プロセスに集約され、ロック競合が単純 | STT がクラッシュしても API は生き残るが、プールの再生成が必要 | **採用** |
| B. API プロセスとワーカープロセスを分離 | ワーカー再起動が独立。LAN 共有時に GPU マシンだけワーカーにできる | 利用者が 2 プロセス管理する。SQLite の複数プロセス書き込みで `SQLITE_BUSY` の頻度が上がる | Phase 3 の LAN 共有拡張点として §24 に残す |
| C. STT をスレッドで実行 | 最も単純 | faster-whisper（CTranslate2）は GIL を解放するが、モデルロードと OOM の隔離ができない | 不採用 |

## 5.2 GPU 占有の原則

GPU（CUDA / Metal）を握るのは STT ワーカープロセスだけとし、API プロセスは GPU を初期化しない。Ollama は自身で GPU を使うため、STT と LLM が同時に走ると VRAM を奪い合う。この競合は次の規則で捌く。

| 規則 | 内容 |
| --- | --- |
| 同時実行の排他 | `synthesize_minutes` ジョブは、実行中（`leased` / `processing`）の `transcribe_chunk` が 0 件のときだけ lease する（ジョブ種別間の優先度：STT > 要約）。逆も同じで、要約の実行中は新しい `transcribe_chunk` を lease しない（要約の側だけを止めると、要約の途中で始まった STT が同じ GPU に載る）。STT の再実行・会議の削除・lease 切れの回収で行が消えても・待機に戻っても、推論が終わるまでは実行中として数える（行の状態は推論を止めない）。どちらも、下の VRAM 予算で重ねてよいと判定したときは掛けない。判定に使う STT の必要量は、選定中のモデルではなく、実行中・これから lease するジョブが実際に読むモデルと、ワーカーが前のジョブで読んで抱えているモデル（別のモデルに替えている間は、替え終わるまで前のモデルも）のもの（再実行で指定したモデル・前のモデルのままの会議を含む。詳細設計 server §13 `allowed_types`）。LLM の必要量も、選定中のものに加えて、実行中の要約が使っているもので見る（推論中に設定を変えても、走っているのは前の LLM）。要約は始めるときに LLM を、STT は未配置だったときにモデルを選び直すので、選び直した後にもう一度判定し、載らなければ始めずに待機へ戻す（試行回数は使わない）。STT のワーカーはジョブが終わってもモデルを手放さず、STT の終わりを待つだけでは LLM の分が空かないので、重ねない要約を始める前に待機中のワーカーを止めてモデルを手放す（次の STT は読み直す） |
| VRAM 予算 | HW Detector が `vramBytes` から STT モデルの必要量（§7.2 の表）をワーカーの本数（`maxConcurrentStt`）分引いた残りを Ollama 用として見積もり（ワーカーは 1 本ずつモデルを抱える。1 本分だけ引くと、large-v3 を 2 本で持つ 12 GiB の GPU に 13B 級を重ねて 14 GiB になる）、残りが LLM モデルの必要量を下回る場合は「STT 完了後に要約」を強制する。必要量は選んだ LLM の目安（§7.2 の表。表に無い大きさは、それ以上で最小の表の値。表は q4 の値なので、モデル名に q8・fp16 などの表記があればビット数に合わせて増やす）で、見積もれないモデル（表の最大を超える・名前から大きさを読めない）でも強制する。区分の候補に無い STT モデルを利用者が指定したときの必要量は、§7.2 の表のそのモデルの最大の値とする（0 とみなさない）。STT・LLM のどちらを選び直しても計算し直す（詳細設計 server §9・§13.1） |
| OOM 時 | STT の OOM は retryable。1 段小さいモデルに落として再試行（§9.4）。LLM の OOM（Ollama が 5xx を返す）も retryable で、`num_ctx` を縮めるか 1 段小さい LLM に落とす |

「GPU を同時に使っても壊れない」ことは断定しない。上記は競合を減らす規則であり、OOM は必ず起きうる前提で retryable にしている（§6）。

## 5.3 起動シーケンス

```mermaid
sequenceDiagram
    participant U as 利用者
    participant CLI as CLI（minutes_local）
    participant HW as HW Detector
    participant DB as SQLite
    participant API as FastAPI
    participant POOL as STT Pool
    participant OL as Ollama

    U->>CLI: python -m minutes_local serve
    CLI->>DB: open + migrate（schema_version 確認）
    CLI->>HW: detect()
    HW-->>CLI: capabilities（gpu / vram / cpu / 推奨モデル）
    CLI->>CLI: モデルファイル存在確認（{dataDir}/models/）
    CLI->>POOL: 起動（maxConcurrentStt ワーカー、モデルは遅延ロード）
    CLI->>OL: GET /api/tags（到達確認。失敗しても続行）
    CLI->>API: bind 127.0.0.1:43117（失敗なら即終了）
    CLI->>CLI: token 生成 → {dataDir}/token（0600）+ 標準出力
    CLI->>DB: Sweeper：lease 期限切れジョブを pending に戻す
    API-->>U: /v1/health が status=ok
```

Ollama 未到達・モデル未配置は起動失敗にしない。`/v1/health` の `capabilities.sttModel` / `llmModel` が `null` になり、該当ジョブは `pending` のまま待つ（Invariant 3, 4 のローカル版）。

---

# 6. 断定してはいけない箇所と実測・監視で担保する箇所

Phase 1 §5 に加えて、Phase 2 で新たに「断定しない」事項。

| 事項 | 断定しない理由 | 実測・監視での担保 |
| --- | --- | --- |
| faster-whisper のモデルサイズ別の精度・速度 | ハードウェア・言語・話者・音質で大きく変わる | `processing_jobs.duration_ms` と `transcript_segments.confidence` を全件記録し、モデル別に集計する UI を持つ（§18） |
| Ollama の Structured Output（`format` に JSON schema）がスキーマに常に準拠する | モデル・量子化・プロンプト長で準拠率が変わる | Schema Validation 失敗率を `provider_usage` 相当のテーブル（§8.8）に記録。失敗時は 1 回だけ再生成し、再失敗は `failed` |
| GPU を STT と Ollama が共有しても OOM しない | VRAM の空き・断片化・他アプリの使用に依存 | §5.2 の排他規則 + OOM を retryable にする。OOM 回数を記録 |
| `getDisplayMedia({ audio: true })` で System Audio が取れる | ブラウザ・OS・共有対象（画面全体 / ウィンドウ / タブ）で可否が異なる | 取得不可は Mic-only で継続（v4.0 §13）。取得可否をブラウザ・OS 別に記録 |
| Silero VAD の false negative 率 | 言語・小声・BGM で変わる | `has_voice=false` だが STT が非空を返した Chunk の割合を集計（Phase 1 §3.2 の指標） |
| Transcript Merger の重複排除しきい値 | STT のセグメント境界の癖に依存 | しきい値は設定値。重複排除の判定ログを残し、誤結合・取りこぼしを利用者が UI で確認できるようにする |
| SQLite の WAL モードで単一プロセス内の同時読み書きが `SQLITE_BUSY` にならない | 長い読み取りトランザクション中のチェックポイントで発生しうる | `busy_timeout=5000`、書き込みは短いトランザクションに限定、`SQLITE_BUSY` 回数を記録 |
| 1 時間会議の STT 所要時間 | 上記すべてに依存 | §27 の見積もり式で目安を出し、実測で置き換える |

---

# 7. ハードウェア検出とモデル選定

## 7.1 検出手順（起動時、`hw/` モジュール）

| 順 | 検出項目 | 方法 | 失敗時 |
| --- | --- | --- | --- |
| 1 | CUDA GPU | `ctranslate2.get_cuda_device_count()` と `torch.cuda`（torch がある場合のみ）。VRAM は `nvidia-smi` の出力のうち、推論に使う GPU（CUDA の論理デバイス 0）の行のもの。`nvidia-smi` は `CUDA_VISIBLE_DEVICES` を見ずに全部の GPU を並べるので、UUID か `CUDA_DEVICE_ORDER=PCI_BUS_ID` の番号で対応を取る。どちらの指定も無ければ、どの GPU も同じ容量のときだけその値を使う。それ以外（MIG・一致しない UUID を含む）は不明にする（詳細設計 server §9） | `gpu.available=false` |
| 2 | Apple Silicon | `platform.machine() == "arm64"` かつ macOS。統合メモリのため `vramBytes` は「物理メモリの 50%」を暫定値とし、`gpu.name="apple-silicon"` を返す | 同上 |
| 3 | CPU コア数 | `os.cpu_count()`（物理コアが取れる場合は物理コア） | 1 |
| 4 | 物理メモリ | `psutil.virtual_memory().total` | 0（区分 CPU 小） |
| 5 | 空きディスク | `shutil.disk_usage(dataDir).free` | 0 |
| 6 | Ollama 到達性 | `GET http://127.0.0.1:11434/api/tags`、タイムアウト 2 秒（接続から応答の全体まで） | `llmModel=null` |
| 7 | モデルファイル | `{dataDir}/models/whisper/{name}/` の存在。Ollama のモデルは `/api/tags` の一覧 | 未配置は候補から除外 |

検出結果は `capabilities`（Phase 1 §7 の `LocalBackendCapabilities`）として `/v1/health` で返す。Phase 2 では次を追加する。

```typescript
// src/api/contracts-phase2.ts（Phase 1 の contracts.ts に追加する型。既存型は変更しない）
import type { LocalBackendCapabilities } from "../types/recording";

export type HardwareTier = "gpu_large" | "gpu_medium" | "gpu_small" | "cpu_only";

export interface LocalBackendCapabilitiesV2 extends LocalBackendCapabilities {
  readonly tier: HardwareTier;
  /** 検出済み・配置済みで実際に選べる STT モデル */
  readonly availableSttModels: ReadonlyArray<SttModelInfo>;
  /** Ollama /api/tags から得た LLM モデル */
  readonly availableLlmModels: ReadonlyArray<LlmModelInfo>;
  readonly ollamaReachable: boolean;
  readonly maxConcurrentStt: number;
  /** STT と LLM を同時に走らせてよいか（§5.2 の VRAM 予算判定） */
  readonly allowConcurrentSttAndLlm: boolean;
}

export interface SttModelInfo {
  readonly name: string;                 // "large-v3" | "medium" | "small" | "base" | "tiny"
  readonly computeType: "float16" | "int8_float16" | "int8";
  readonly estimatedMemoryBytes: number; // §7.2 の表から
  readonly installed: boolean;
}

export interface LlmModelInfo {
  readonly name: string;                 // Ollama のモデル名（例: "qwen2.5:7b-instruct-q4_K_M"）
  readonly parameterSizeB: number | null;
  readonly quantization: string | null;
  readonly estimatedMemoryBytes: number | null;
}
```

## 7.2 ハードウェア区分とフォールバック順序（確定）

Phase 1 §3.7 の表を、必要メモリの目安を添えて確定する。数値は「起動時に候補を絞るための閾値」であり、精度・速度の保証値ではない（§6）。

| 区分 `tier` | 条件 | STT 候補（優先順）と目安メモリ | LLM 候補（優先順） | `maxConcurrentStt` | STT/LLM 同時実行 |
| --- | --- | --- | --- | --- | --- |
| `gpu_large` | VRAM ≥ 12 GiB | large-v3 float16（約 3 GiB）→ medium float16（約 1.5 GiB）→ small | 13B 級 q4（約 8 GiB）→ 8B 級 q4（約 5 GiB） | 2 | 可（VRAM 残 ≥ LLM 目安） |
| `gpu_medium` | 6 ≤ VRAM < 12 GiB | medium int8_float16（約 1 GiB）→ small → base | 8B 級 q4 → 7B 級 q4 | 1 | 条件付き |
| `gpu_small` | VRAM < 6 GiB | small int8（約 0.5 GiB）→ base → tiny | 7B 級 q4（約 4.5 GiB）→ 3B 級 q4（約 2 GiB） | 1 | 不可（STT 完了後に要約） |
| `cpu_only` | GPU なし | base int8（約 0.3 GiB）→ tiny int8 | 3B 級 q4 → 1.5B 級 | 1（コア数 ≥ 8 なら 2） | 可（CPU/RAM は共有だが排他不要。ただし RAM 合計を確認） |

Apple Silicon は統合メモリのため `tier` は物理メモリで判定する（32 GiB 以上 = `gpu_large` 相当、16 GiB = `gpu_medium` 相当、8 GiB = `gpu_small` 相当）。faster-whisper は Metal を直接使わず CPU（Accelerate）で動くため、Apple Silicon では `computeType=int8` を既定にする。

選定規則：区分ごとの候補を優先順に走査し、**配置済み（installed）かつ目安メモリが予算内**の最初のモデルを採用する。利用者が設定画面で明示的に選んだモデルは、予算超過であっても採用する（警告表示のみ）。LLM の大きさは、Ollama のモデル名の表記の全体（「7b」「1.5b」）で読む。部分文字列で比べると、「13b」が 3B 級に当たり、小さい区分で大きいモデルを選ぶ。予算は、GPU があれば VRAM（Apple Silicon は物理メモリの半分）、無ければ物理メモリの半分で、STT と LLM のどちらも、起動時と選び直しで同じ値を使う。LLM の候補に無い大きさしか無いときも、目安が予算を超えるもの（表の最大を超える大きさは、表の最大の値より多く使うとみなす）は選ばず、予算内のモデルが無ければ未選定にする。大きさを読めない名前は除かない。

## 7.3 ダウングレード

GPU OOM で STT ジョブが失敗した場合、次の候補に落として再試行する（§9.4）。ダウングレードは**ジョブ単位ではなく会議単位**で記録し（`meetings.stt_model_used`）、同一会議内で Chunk ごとにモデルが混在する事態を避ける。一度落としたら、その会議の残りジョブは落とした後のモデルで処理する（同じモデルで並行して走っていて、後から OOM になったジョブの再試行も、lease 切れ・時間切れ・利用者の再試行で待機に戻ったジョブも含む。会議のモデルをもう 1 段落とすことはしない）。最初に落とすときは、OOM になったジョブが使ったモデルの 1 段下にする（ジョブを作った後に設定のモデルが変わっていても、今の設定からは決めない）。試行回数を使い切っていても、落とした後のモデルをまだ試していなければ `failed` にせず、そのモデルで続ける（会議が選んだモデルを試さないまま、その Chunk が merge を止めないため。続けるたびにモデルは小さくなるので、段数を超えては続かない）。ワーカーごと落ちた試行も同じで、手動 STT のように行にモデルの指定が無いジョブは、試行が使うモデルを推論の前に控えておき、それと比べる。落とす前から走っていた別のジョブが後から完了しても、会議のモデルを元に戻さない。

## 7.4 モデルファイルの配置と取得 ── Zero External Data Egress の唯一の例外

| 方式 | 内容 | 採否 |
| --- | --- | --- |
| 手動配置 | 利用者が `{dataDir}/models/whisper/{name}/` に CTranslate2 形式のモデルを置く。Ollama は `ollama pull` を利用者が実行する | **既定** |
| 明示操作によるダウンロード | 設定画面の「モデルを取得」ボタン → `POST /v1/models/download`。サーバーは Hugging Face（faster-whisper の公式配布元）へ通信する | 採用（例外として明記） |
| 起動時の自動ダウンロード | — | **不採用** |

例外の設計上の扱い：

* サーバーの外向き通信はこのエンドポイントの処理中に限り、接続先ホストを allowlist（`huggingface.co` とそのリダイレクト先の CDN。ホスト名の一覧はサーバー側詳細設計 §10.2 の `DOWNLOAD_ALLOWLIST` が正）に固定する。リダイレクトは 1 段ずつたどり、要求を出す前に行き先を確かめる（Phase 1 §4.4 のサーバー側 allowlist を実装する初めての箇所）
* 取得したファイルは作業場所に置き、全ファイルがそろってからモデルのディレクトリごと置き換える。途中で失敗しても、配置済みのモデルは前のまま使える（詳細設計 server §10.2）。同じモデルを読み込んでいる間は置き換えを待ち、置き換えの間は読み込みを待たせる（§10.3）
* ダウンロード中は `/v1/health.status = "degraded"` とし、理由を `downloading_model` として返す
* 音声・transcript・要約のいかなるデータも、この通信に含まれない。送信するのはモデル名だけである
* ブラウザ側の CSP `connect-src` は変更しない（ブラウザは Hugging Face と通信しない）
* 設定画面に「この操作はモデル配布元へ通信します。会議データは送信されません」と表示し、既定はオフ

---

# 8. SQLite スキーマ DDL

v4.0 §73〜§76 の Postgres DDL を SQLite に翻訳し、Phase 2 のテーブルを追加する。Phase 1 のサーバー実装（最小スタブ）が `meetings` / `audio_chunks` を既に持っている場合、`CREATE TABLE IF NOT EXISTS` は既存テーブルをそのまま残すため列は増えない。§8.2 の列補完ステップで不足列を追加し、既存データを保持したまま Phase 2 のスキーマへ上げる。

## 8.1 接続設定

```sql
-- 接続ごとに実行する PRAGMA
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
```

`synchronous = NORMAL` は WAL モードで「プロセスクラッシュでは失われないが OS クラッシュでは直近トランザクションを失いうる」設定である。録音の原本は WAV ファイルと IndexedDB にあり、SQLite は再構築可能なメタデータであるため許容する（§23 の高度な復旧で WAV からの `audio_chunks` 再構築を扱う）。

## 8.2 マイグレーション方式

```sql
-- 001_schema_version.sql
CREATE TABLE IF NOT EXISTS schema_version (
  version    INTEGER PRIMARY KEY,
  applied_at INTEGER NOT NULL          -- epoch ms
);
```

`db/migrations/NNN_*.sql` を番号順に適用し、`schema_version` に記録する。各ファイルは 1 トランザクションで適用する。ロールバック用 SQL は書かない（ローカルの単一利用者環境では、失敗時は起動前に `minutes.sqlite` のバックアップ（§23）から戻す方が単純）。

### 8.2.1 既存 DB（Phase 1 スタブ）からのアップグレード

`CREATE TABLE IF NOT EXISTS` は既存テーブルの列を検査しない。Phase 1 の `meetings` / `audio_chunks` を持つ DB に 002 / 003 を適用しても `transcript_version` や `stt_status` は増えず、Phase 2 のクエリが列不在で失敗する。そのため `migrate.py` は各マイグレーションの SQL を適用した後、同じトランザクション内で `PRAGMA table_info` を検査して不足列を追加する。

```python
# migrate.py（抜粋）
# 各マイグレーションで「あるべき列」を宣言する。NOT NULL 列は必ず DEFAULT を持つ（ALTER TABLE ADD COLUMN の制約）。
REQUIRED_COLUMNS: dict[str, dict[str, str]] = {
    "meetings": {
        "local_user_id": "TEXT NOT NULL DEFAULT 'local'",
        "native_sample_rate": "INTEGER NOT NULL DEFAULT 48000",
        "total_audio_frames": "INTEGER",
        "transcript_version": "INTEGER NOT NULL DEFAULT 0",
        "stt_model_used": "TEXT",
        "llm_model_used": "TEXT",
    },
    "audio_chunks": {
        "vad_source": "TEXT NOT NULL DEFAULT 'browser_rms'",
        "server_vad_score": "REAL",
        "save_status": "TEXT NOT NULL DEFAULT 'registered'",
        "stt_status": "TEXT NOT NULL DEFAULT 'pending'",
    },
}

def ensure_columns(conn: sqlite3.Connection, table: str, required: dict[str, str]) -> list[str]:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    added: list[str] = []
    for name, ddl in required.items():
        if name in existing:
            continue
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
        added.append(name)
    return added
```

| 規則 | 内容 |
| --- | --- |
| 追加のみ | 不足列は `ALTER TABLE ADD COLUMN` で追加する。既存行には DEFAULT が入る。列名は上の宣言以外を動的に組み立てない（SQL 文字列連結の対象を定数に限定する） |
| 再構築が必要な変更 | 既存列の CHECK 制約の変更（Phase 1 の `meetings.status` に `transcribing` 以降の状態を加える等）や NOT NULL 化は ADD COLUMN で表現できない。この場合は `CREATE TABLE meetings_new` → `INSERT INTO meetings_new (...) SELECT ... FROM meetings` → `DROP TABLE meetings` → `ALTER TABLE meetings_new RENAME TO meetings` → インデックス再作成の順（SQLite 公式の再構築手順）で行い、既存行を保持する。外部キーを持つ表の再構築は `PRAGMA foreign_keys = OFF` をトランザクションの外で先に実行し、終了後 `PRAGMA foreign_key_check` で検証する |
| schema_version | SQL 適用と列補完（または再構築）を 1 トランザクションでコミットし、その後に `schema_version` を記録する。列補完だけが先に走って途中で落ちた状態を作らない |
| 起動時の検査 | `schema_version` が最新でも `ensure_columns` は毎回実行する（差分なしなら no-op）。手動で触られた DB や中断されたアップグレードからの復帰を単純にする |
| テスト | `transcript_version` / `stt_status` を持たない Phase 1 相当の `meetings` / `audio_chunks` を作り行を入れた DB に対し、マイグレーション後に (1) 両列が `PRAGMA table_info` に現れる、(2) 既存行が残り DEFAULT 値が入っている、(3) `schema_version` が最新である、(4) 同じ DB にもう一度適用しても何も変わらない、を検証する |

## 8.3 meetings

```sql
-- 002_meetings.sql
CREATE TABLE IF NOT EXISTS meetings (
  id                     TEXT PRIMARY KEY,                 -- UUID v4（ブラウザ生成）
  local_user_id          TEXT NOT NULL DEFAULT 'local',    -- v4.0 user_id の読み替え（Phase 1 §3.1）
  title                  TEXT NOT NULL DEFAULT '無題の会議',
  status                 TEXT NOT NULL
                           CHECK (status IN ('created','recording','finalizing','finalized',
                                             'transcribing','transcribed',
                                             'summarizing','completed','failed')),
  session_start_epoch_ms INTEGER NOT NULL,
  native_sample_rate     INTEGER NOT NULL,                 -- Phase 1 §5：16000 と仮定しない証跡
  consent_confirmed_at   INTEGER NOT NULL,                 -- Phase 1 §3.9
  ended_at               INTEGER,
  total_audio_frames     INTEGER,                          -- finalize 時に確定
  transcript_version     INTEGER NOT NULL DEFAULT 0,       -- Merger 実行ごとに +1
  stt_model_used         TEXT,                             -- §7.3 会議単位で固定
  llm_model_used         TEXT,
  created_at             INTEGER NOT NULL,
  updated_at             INTEGER NOT NULL,
  -- 会議の行を作るたびに振る乱数。同じ ID で作り直した会議を見分ける（作成時刻は同じ値になりうる）。DELETE の If-Match に使う
  generation             TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_meetings_status ON meetings(status);
```

Meeting State Machine（v4.0 §42）は Phase 1 の `finalized` の後に `transcribing → transcribed → summarizing → completed` を追加した形になる（§9.6）。

## 8.4 audio_chunks

```sql
-- 003_audio_chunks.sql
CREATE TABLE IF NOT EXISTS audio_chunks (
  id               TEXT PRIMARY KEY,                       -- UUID v4（サーバー生成）
  meeting_id       TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  source           TEXT NOT NULL CHECK (source IN ('mic','system')),
  sequence_no      INTEGER NOT NULL,
  start_offset_ms  INTEGER NOT NULL,
  end_offset_ms    INTEGER NOT NULL,
  duration_ms      INTEGER NOT NULL,
  sample_count     INTEGER NOT NULL,
  local_path       TEXT NOT NULL,                          -- v4.0 r2_key の読み替え。{dataDir} からの相対パス
  size_bytes       INTEGER NOT NULL,
  sha256           TEXT NOT NULL,
  -- VAD：ブラウザ RMS 値とサーバー Silero 値を両方保持（§13）
  vad_score        REAL NOT NULL DEFAULT 0,                -- ブラウザ側 RMS スコア
  has_voice        INTEGER NOT NULL DEFAULT 1,             -- 最終判定（サーバー側で上書きされうる）
  vad_source       TEXT NOT NULL DEFAULT 'browser_rms'
                     CHECK (vad_source IN ('browser_rms','server_silero')),
  server_vad_score REAL,
  -- 状態
  save_status      TEXT NOT NULL DEFAULT 'registered'
                     CHECK (save_status IN ('registered','verified','missing')),
  stt_status       TEXT NOT NULL DEFAULT 'pending'
                     CHECK (stt_status IN ('pending','queued','processing','completed','skipped','failed')),
  created_at       INTEGER NOT NULL,
  UNIQUE (meeting_id, source, sequence_no)                 -- v4.0 §17 の論理一意キー
);
CREATE INDEX IF NOT EXISTS idx_chunks_meeting_stt ON audio_chunks(meeting_id, stt_status);
```

v4.0 §74 との差分：`upload_status` は「サーバーに届いた時点で registered」のためローカルでは `save_status`（`verified` = finalize 時の sha256 照合済み、`missing` = §23 の復旧で検出したファイル欠落）に読み替える。

## 8.5 processing_jobs

```sql
-- 004_processing_jobs.sql
CREATE TABLE IF NOT EXISTS processing_jobs (
  creation_seq  INTEGER PRIMARY KEY AUTOINCREMENT,  -- 作った順の番号。消した行の番号も使い回さない（画面が、作り直したジョブと入れ替えるのに使う）
  id            TEXT NOT NULL UNIQUE,
  meeting_id    TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id      TEXT REFERENCES audio_chunks(id) ON DELETE CASCADE,
  job_type      TEXT NOT NULL
                  CHECK (job_type IN ('vad_chunk','transcribe_chunk','merge_transcript','synthesize_minutes')),
  status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','leased','processing','retrying','completed','failed','cancelled')),
  priority      INTEGER NOT NULL DEFAULT 100,              -- 小さいほど先。STT=100, VAD=50, merge=200, summary=300
  attempts      INTEGER NOT NULL DEFAULT 0,
  max_attempts  INTEGER NOT NULL DEFAULT 5,
  lease_until   INTEGER,                                   -- epoch ms。processing 中のハートビートで延長
  lease_owner   TEXT,                                      -- ワーカー識別子（pid:index）
  next_run_at   INTEGER NOT NULL DEFAULT 0,                -- retrying の再実行時刻
  model_name    TEXT,                                      -- 実行に使ったモデル（ダウングレード追跡）
  error_class   TEXT
                  CHECK (error_class IS NULL OR error_class IN
                    ('OOM','MODEL_MISSING','INVALID_AUDIO','PROVIDER_UNREACHABLE',
                     'SCHEMA_VALIDATION','BUSINESS_VALIDATION','TIMEOUT','INTERNAL')),
  last_error    TEXT,
  duration_ms   INTEGER,                                   -- 実測記録（§6）
  created_at    INTEGER NOT NULL,
  updated_at    INTEGER NOT NULL,
  input_transcript_version INTEGER,                        -- 要約の試行が合成に使う transcript の版（§12.7。lease で消す）
  attempt_stt_model TEXT                                   -- model_name の無い STT（手動 STT）の試行が使うモデル（§7.3。lease で消す）
);
-- v4.0 §47 / §58 の部分一意インデックスは SQLite でもそのまま書ける
CREATE UNIQUE INDEX IF NOT EXISTS uq_transcribe_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'transcribe_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_vad_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'vad_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_merge_job
  ON processing_jobs(meeting_id) WHERE job_type = 'merge_transcript';
CREATE UNIQUE INDEX IF NOT EXISTS uq_summary_job
  ON processing_jobs(meeting_id) WHERE job_type = 'synthesize_minutes';
-- lease 取得用：pending/retrying を priority, created_at 順に取る
CREATE INDEX IF NOT EXISTS idx_jobs_runnable
  ON processing_jobs(status, next_run_at, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_lease ON processing_jobs(status, lease_until);
```

`merge_transcript` と `synthesize_minutes` は会議につき 1 行だが、再実行（利用者の「再生成」）は同じ行を `pending` に戻して `attempts` をリセットする。版は `transcript_version` / `meeting_summary_versions.version` で追跡するため、ジョブ行を増やす必要はない。

## 8.6 transcript_segments

```sql
-- 005_transcript_segments.sql
CREATE TABLE IF NOT EXISTS transcript_segments (
  id              TEXT PRIMARY KEY,
  meeting_id      TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id        TEXT NOT NULL REFERENCES audio_chunks(id) ON DELETE CASCADE,
  source          TEXT NOT NULL CHECK (source IN ('mic','system')),
  segment_index   INTEGER NOT NULL,                        -- chunk 内の連番
  start_ms        INTEGER NOT NULL,                        -- Session Clock 上の絶対 ms（Overlap 補正済み）
  end_ms          INTEGER NOT NULL,
  text            TEXT NOT NULL,
  normalized_text TEXT,                                    -- §11.2 の正規化結果
  language        TEXT,                                    -- faster-whisper の判定（"ja" / "en"）
  confidence      REAL,                                    -- §10.4
  no_speech_prob  REAL,
  -- Merger の結果
  merged_version  INTEGER,                                 -- この行が採用された transcript_version。NULL = 未マージ or 重複として除外
  merge_reason    TEXT,                                    -- 'kept' / 'dup_of:<id>' / 'overlap_trim'
  -- Phase 3 拡張点（v4.0 §14）。Phase 2 では常に NULL
  speaker_id         TEXT,
  speaker_confidence REAL,
  created_at      INTEGER NOT NULL,
  UNIQUE (chunk_id, segment_index)                         -- v4.0 §48 の冪等キー
);
CREATE INDEX IF NOT EXISTS idx_segments_meeting_time ON transcript_segments(meeting_id, start_ms);
CREATE INDEX IF NOT EXISTS idx_segments_merged ON transcript_segments(meeting_id, merged_version);

-- 完了済みの Chunk を撮り直した結果の置き場（§9.2 の表「結果の書き込み」）。次の merge_transcript が transcript_version を
-- 上げるのと同じトランザクションで transcript_segments と入れ替える。0 件の結果も入れ替えるので、Chunk ごとの印と行を分ける。
-- STT 再実行（§10.5・§12.7）のやり直しの結果も、前の行（merge を通った行）があるか、会議に実行中の merge がある Chunk はここに置く。
-- VAD が無音にした Chunk は、merge を通った行（repo.has_merged_segments）があるときだけ行の無い印（空の入れ替え）を置き、次の merge で前の行を消す。
-- merge を通った行が無ければ置かない（公開中の版に載る行が無い。§12.7）
CREATE TABLE IF NOT EXISTS segment_replacements (
  chunk_id            TEXT PRIMARY KEY REFERENCES audio_chunks(id) ON DELETE CASCADE,
  meeting_id          TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  created_at          INTEGER NOT NULL,
  staged_during_merge TEXT   -- 置いた時点で終わっていなかった merge ジョブの id（無ければ NULL）。その merge が回数切れで failed になったとき作り直すかを決める
);
CREATE TABLE IF NOT EXISTS staged_segments (
  -- 列は transcript_segments と同じ（promote_replacements が同じ列名で写す）。chunk_id だけ segment_replacements(chunk_id) を参照する
  id              TEXT PRIMARY KEY,
  meeting_id      TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id        TEXT NOT NULL REFERENCES segment_replacements(chunk_id) ON DELETE CASCADE,
  source          TEXT NOT NULL CHECK (source IN ('mic','system')),
  segment_index   INTEGER NOT NULL,
  start_ms        INTEGER NOT NULL,
  end_ms          INTEGER NOT NULL,
  text            TEXT NOT NULL,
  normalized_text TEXT,
  language        TEXT,
  confidence      REAL,
  no_speech_prob  REAL,
  merged_version  INTEGER,
  merge_reason    TEXT,
  speaker_id         TEXT,
  speaker_confidence REAL,
  created_at      INTEGER NOT NULL,
  UNIQUE (chunk_id, segment_index)
);
```

## 8.7 meeting_summary_versions / meeting_notes

```sql
-- 006_summary_and_notes.sql
CREATE TABLE IF NOT EXISTS meeting_summary_versions (
  id                    TEXT PRIMARY KEY,
  meeting_id            TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  version               INTEGER NOT NULL,
  transcript_version    INTEGER NOT NULL,                  -- どの確定 transcript から生成したか
  model_name            TEXT NOT NULL,
  prompt_version        TEXT NOT NULL,
  result_json           TEXT NOT NULL,                     -- MeetingSummary（検証後、rejected 込み）
  raw_response_json     TEXT,                              -- LLM の生出力（デバッグ用。PII を含むためエクスポート対象外）
  validation_json       TEXT NOT NULL,                     -- §12.5 の検証結果
  generated_at          INTEGER NOT NULL,
  UNIQUE (meeting_id, version)
);

-- 利用者所有の手動ノート（v4.0 §69〜§72）。AI は書き込まない。
CREATE TABLE IF NOT EXISTS meeting_notes (
  meeting_id            TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
  blocknote_json        TEXT NOT NULL,
  -- 楽観ロック：ブラウザは PUT 時に取得時の revision を送り、不一致なら 409
  revision              INTEGER NOT NULL DEFAULT 0,
  -- 「先頭に追加」等で取り込んだ AI 議事録の版。差分表示の起点。NULL は取り込んでいない（PUT の null で消える。省略なら前の値のまま）
  last_applied_summary_version INTEGER,
  updated_at            INTEGER NOT NULL
);

-- 同じ ID で作り直した会議のノートの最初の revision（会議の ID と番号だけ。内容は残さない）。会議を削除するたびに、その会議の画面が
-- 使いうるどの番号よりも大きい番号を控える（ノートを一度も保存していなくても）。0 から始めると、消した会議で待っていた保存の
-- If-Match が一致し、新しいノートを上書きするか、まだ空のノートに前の内容を入れる
CREATE TABLE IF NOT EXISTS retired_note_revisions (
  meeting_id            TEXT PRIMARY KEY,
  revision              INTEGER NOT NULL
);
```

## 8.8 settings / usage_metrics

```sql
-- 007_settings_and_metrics.sql
CREATE TABLE IF NOT EXISTS settings (
  key        TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);

-- v4.0 §101 provider_usage のローカル読み替え。クォータ監視ではなく、§6 の実測担保のための記録。
CREATE TABLE IF NOT EXISTS usage_metrics (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  metric       TEXT NOT NULL,      -- 'stt_seconds' | 'stt_duration_ms' | 'stt_oom' | 'llm_duration_ms' | 'llm_schema_fail' | 'sqlite_busy' | 'vad_false_negative'
  model_name   TEXT,
  meeting_id   TEXT,
  amount       REAL NOT NULL,
  recorded_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_metric_time ON usage_metrics(metric, recorded_at);
```

## 8.9 v4.0 スキーマからの読み替え一覧

| v4.0 | 本書 | 理由 |
| --- | --- | --- |
| `uuid` / `gen_random_uuid()` | `TEXT`、アプリ側で UUID v4 生成 | SQLite に UUID 型がない |
| `timestamptz` / `now()` | `INTEGER` epoch ms、アプリ側で付与 | ブラウザ側の `Date.now()` と単位を揃える |
| `references auth.users` | `local_user_id TEXT DEFAULT 'local'` | Phase 1 §3.1 |
| `r2_key` | `local_path` | ローカルファイル |
| `upload_status` | `save_status` | 到達 = 登録のため意味が変わる |
| RLS | なし | 単一利用者。API のトークン認証で代替 |
| `provider_usage` | `usage_metrics` | クォータ監視ではなく実測記録 |
| Queue 本体 | `processing_jobs` がそのままキュー | §9 |

---

# 9. ジョブ実行基盤（Queue の代替）

v4.0 §20〜§27・§44〜§56 で Cloudflare Queues + DB の二層だった構造を、SQLite `processing_jobs` の一層に畳む。Queue と DB の順序問題（v4.0 §44〜§45）、24 時間 retention（§54）、operation 課金（§20〜§21）は前提ごと消える。代わりに「単一プロセス内でジョブを取り合う」設計になる。

## 9.1 状態遷移図

```mermaid
stateDiagram-v2
    [*] --> pending : finalize / 前段ジョブ完了 / 利用者の再実行
    pending --> leased : JobRunner が UPDATE ... RETURNING で取得（lease_until = now + 5min）
    leased --> processing : ワーカーが実行開始（heartbeat で lease 延長）
    processing --> completed : 成功（要約は保存と同じトランザクションで completed にし、lease は Runner が外す。§12.7）
    processing --> retrying : retryable エラー かつ attempts < max_attempts
    processing --> retrying : STT が回数切れになったが、会議のモデルが使ったモデルより小さい（落とした後のモデルで続ける。§7.3。Sweeper の回収も同じ）
    processing --> failed : non-retryable エラー または attempts >= max_attempts
    retrying --> pending : next_run_at 到達（backoff）
    leased --> retrying : Sweeper が回数切れの lease 期限切れを検出したが、会議のモデルの方が小さい（STT だけ。§7.3）
    leased --> pending : Sweeper が lease 期限切れを検出（attempts < max_attempts）
    processing --> pending : Sweeper が lease 期限切れを検出（ワーカークラッシュ、attempts < max_attempts）
    processing --> pending : 要約の合成の間に transcript の版が進んだ（要約は保存しない。§12.7）
    leased --> failed : Sweeper が lease 期限切れを検出（attempts >= max_attempts）
    processing --> failed : Sweeper が lease 期限切れを検出（attempts >= max_attempts）
    pending --> cancelled : 会議削除 / 利用者キャンセル
    retrying --> cancelled : 同上
    failed --> pending : 利用者が「再試行」（attempts をリセット）
    completed --> [*]
    cancelled --> [*]
```

## 9.2 lease 取得

v4.0 §49 の Job Lock を SQLite で書くと次になる（SQLite 3.35 以降の `RETURNING`）。

```sql
-- JobRunner が 1 件取得する。:now は epoch ms、:owner はワーカー識別子
UPDATE processing_jobs
SET status = 'leased',
    lease_until = :now + 300000,
    lease_owner = :owner,
    attempts = attempts + 1,
    updated_at = MAX(updated_at + 1, :now),   -- 状態を変える UPDATE はどれも同じ。時計が戻っても必ず進める（画面は古い行を捨てる）
    input_transcript_version = NULL,      -- 前の試行が控えた版を引き継がない（§12.7）
    attempt_stt_model = NULL              -- 同じく、前の試行が使ったモデル（§7.3）
WHERE id = (
  SELECT id FROM processing_jobs
  WHERE status IN ('pending', 'retrying')
    AND next_run_at <= :now
    AND job_type IN (:allowed_types)      -- §5.2 の排他規則で許可された種別
    -- STT の再実行の途中（会議が transcribing）は要約を取らない（§12.7）
    AND NOT (job_type = 'synthesize_minutes'
             AND EXISTS (SELECT 1 FROM meetings m WHERE m.id = processing_jobs.meeting_id AND m.status = 'transcribing'))
  ORDER BY priority ASC, created_at ASC
  LIMIT 1
)
RETURNING id, meeting_id, chunk_id, job_type, attempts, model_name;
```

`RETURNING` が 0 行なら「取得できるジョブがない」。同一プロセス内で複数ワーカーが同時に呼んでも、SQLite の書き込みロックで直列化される。

## 9.3 heartbeat と Sweeper

| 仕組み | 内容 |
| --- | --- |
| heartbeat | `processing` 中のワーカーは 60 秒ごとに `UPDATE ... SET lease_until = now + 300000 WHERE id = ? AND lease_owner = ?` を発行する。STT 1 Chunk は通常 5 分未満だが、CPU-only の large モデルなど長時間の場合に備える。延長の書き込みが失敗しても（DB のロック・ディスク満杯）記録して次の周で続ける（1 回の失敗でやめると、走っているジョブの lease が切れて二重に実行される） |
| Sweeper | 30 秒ごとに `status IN ('leased','processing') AND lease_until < now` を `pending` に戻し、`last_error = 'lease expired'` を記録する。起動時にも 1 回実行する（§5.3）。**先に、lease の切れた要約（`synthesize_minutes`）のうち、合成に使った transcript の版（ハンドラが控えた入力の版）が今の版より古いものを、回数を見ずに `pending` に戻し、その試行の回数を返す**（古い版に対する試行なので数えない。`failed` にすると会議も `failed` になり、新しい版の要約が利用者の再試行まで作られない。Runner の失敗時の版の比較と同じ。詳細設計 server `sweeper.sweep_once`・§12.7）。**この例外に当たらず `attempts >= max_attempts` のものは `pending` に戻さず `failed`（`error_class = INTERNAL`）にし、ハンドラの失敗と同じ後続処理を行う**（会議のモデルが、その試行のモデルより小さく落とされていた STT は、落とした後のモデルで続ける。§7.3）。lease 切れはワーカーがジョブを抱えたまま落ちたことを意味し、Runner の回数判定を通らない。回数を見ずに戻すと、実行するたびにプロセスを落とすジョブ（メモリ不足で OS に止められる等）が再起動のたびに永久に実行される |
| 二重実行 | Sweeper で戻された後に旧ワーカーが完了報告を送ってきた場合、`UPDATE ... WHERE id = :id AND lease_owner = :owner AND attempts = :attempts` が 0 行になるため無視される。§9.2 の `RETURNING` が返す `attempts` を fencing token としてワーカーが持ち回り、完了報告と結果の書き込みの両方に付ける |
| 結果の書き込み | 結果の書き込みと完了報告は別のトランザクションである。ハンドラは 1 つの書き込みトランザクションで、先に `SELECT 1 FROM processing_jobs WHERE id = :id AND lease_owner = :owner AND attempts = :attempts AND status IN ('leased','processing')` を検証し、0 行なら何も書かずに結果を破棄する（lease した直後の `leased` も、`mark_processing` の後の `processing` も正規の実行中として通す。失効した旧ワーカーは状態ではなく `lease_owner` と `attempts` で弾く。詳細設計 server `repo.lease_is_current`）。通れば、その Chunk の `transcript_segments` を新しい結果で置き換え、Chunk を `completed` にする。Chunk がまだ `completed` でなく、merge を通った行（STT 再実行が残した前の結果。§10.5）も無く、会議にまだ書き込んでいない実行中（`leased` / `processing`）の merge も無ければ消してから入れる。既に `completed`、または merge を通った行があれば、前の結果が公開中の版に載っていることがあるので消さず、新しい結果を `staged_segments` に置き（Chunk ごとの印は `segment_replacements`）、次の merge が版を上げるのと同じトランザクションで入れ替える（§8.6。merge が失敗しても公開中の版は欠けない）。初めて完了する Chunk（手動 STT の無音 Chunk）でも、まだ書き込んでいない実行中の merge があれば同じく `staged_segments` に置く。staged に置いた結果は、その merge が入れ替えて版を上げる。merge が失敗して `failed` になったら、入れ替え待ち（`segment_replacements` の行）を見て merge を作り直す。merge が版を書いた後に終わった STT は、`completed` になっているその merge の行を消して作り直す（詳細設計 server §14）。完了報告（ジョブの `completed`）はその後に Runner が上記の fencing 付き UPDATE で行う。検証によって、lease 失効後の旧ワーカーが `INSERT OR IGNORE` で `UNIQUE (chunk_id, segment_index)` を先に埋め、正規の再試行（`attempts` が進んだ側）の結果が無視される事態を防ぐ。同一 attempt の重複報告は `UNIQUE` + `INSERT OR IGNORE` で冪等のまま（Invariant 5）。2 つのトランザクションの間で lease が切れると、Sweeper が回数に応じてジョブを `pending` に戻すか `failed` にする。STT・merge・要約はこれを避けるため、結果と同じトランザクションでジョブも `completed` にする（詳細設計 server `repo.mark_job_committed`。lease は完了報告が外す）。Sweeper はコミット済みの行を拾わず、結果のある Chunk のジョブが `failed` になって merge を止めることも、コミット済みの merge がやり直されて、要約まで終えた会議が `transcribed` に戻ることもない。VAD は、`failed` になっても結果は残っているので、後続の処理が merge の生成を確かめ直す（§9.5）。撮り直しでは、やり直した attempt が segments を置き換えるので前の結果と混ざらない。前の結果で merge が終わっていた場合は、置き場への書き込みと同じトランザクションで完了済みの merge ジョブを消して作り直し、その merge が入れ替えて transcript の版を上げる（詳細設計 §14） |

## 9.4 Retry 分類とバックオフ

v4.0 §50〜§51 をローカルの障害種別に読み替える。

| `error_class` | 発生源 | retryable | 追加動作 |
| --- | --- | --- | --- |
| `OOM` | CUDA OOM・メモリの確保の失敗（文言がそれを名指しするものと、Python の `MemoryError`（文言が空のことが多いので型で見る）だけ。cuBLAS のほかの失敗やライブラリが無いことは含めない）、Ollama 5xx（メモリ） | yes | STT：会議単位でモデルを 1 段ダウングレード（§7.3）。LLM：`num_ctx` を半減、次に 1 段小さいモデル |
| `MODEL_MISSING` | モデル未配置 | yes（無期限） | `next_run_at = now + 5min`。`attempts` は増やさない。UI に「モデルを配置してください」 |
| `PROVIDER_UNREACHABLE` | Ollama 未起動 | yes（無期限） | 同上 |
| `TIMEOUT` | STT / LLM が上限時間を超過。VAD・STT の音声の読み取り（イベントループの外のスレッドで行う）が上限（30 秒）を超えたときも同じで、無事か分からないので Chunk を missing にしない（詳細設計 server §20 `_read_off_loop`）。読み取りの枠が止まった読み取りで埋まり、読み取りを始めなかったときも `TIMEOUT` として記録する | yes | backoff。枠が無く読み取りを始めなかったときは `next_run_at = now + 5min` で、`attempts` は増やさない（ファイルを読んでいないので、無事なファイルのジョブを回数切れの `failed` にしない。詳細設計 server §11 `ReadSlotBusyError`）。例外は STT が Overlap に使う前の Chunk の読み取りで、打ち切り・枠が無いときとも待たず、再試行にもせず、Overlap なしで続ける（§10.3。詳細設計 server §20 `handle_transcribe`） |
| `INVALID_AUDIO` | WAV ヘッダ不正、sha256 不一致、ファイルを読めない（権限・I/O エラー。読み取りの打ち切りは `TIMEOUT`） | **no** | `audio_chunks.save_status = 'missing'`、UI で該当 Chunk を表示。VAD・STT は missing を書く前に、同じ書き込みトランザクションで Chunk の行を読み直してファイルを照合し、読めなかった後に再 PUT の修復（§23 の逆同期）が書き戻していれば missing にせず、その音声で続ける。lease が失効した旧ワーカーは missing を書かない（§9.3。詳細設計 server §20 `_recover_unreadable_chunk`）。STT が Overlap に使う前の Chunk が読めないときは Overlap なしで続け、どちらの Chunk も missing にしない。録音原本はブラウザ IndexedDB から再送可能（Phase 1 §23）。同じ内容の再 PUT で録音が戻ったら、このエラーで `failed` になっていた VAD・STT を自動で待機に戻す（除外した STT は戻さない。`missing` とジョブの `failed` は同じトランザクションで記録するので、直後にワーカーが落ちても戻せる。詳細設計 server §14） |
| `SCHEMA_VALIDATION` | LLM 出力が JSON schema 不一致 | **no**（再生成は要約の合成の中で 1 回だけ） | 再生成時は temperature を下げる。2 回目失敗で `failed`。ジョブとしては再試行しない（再試行すると、もう一度 2 回生成する。詳細設計 server §11 `SchemaValidationError`） |
| `BUSINESS_VALIDATION` | `summary` が空 | **no** | §12.5 段 7。段 3〜6 で全項目が除外されても、`summary` があれば成功扱い |
| `INTERNAL` | その他例外 | yes | backoff |

バックオフは Phase 1 §9.3 と同じ系列（2s, 5s, 10s, 30s, 60s …）に ±20% ジッター。`max_attempts` 既定 5。上限到達は `failed`（STT で、落とした後のモデルをまだ試していなければ続ける。§7.3）とし、v4.0 §52〜§53 の DLQ に相当する扱い（UI に「文字起こしに失敗しました [再試行]」）。DLQ という別キューは作らない。`failed` 行そのものが DLQ である。

## 9.5 ジョブの生成順序と依存関係

```mermaid
flowchart LR
    F[POST /finalize 成功] --> V["vad_chunk × N<br/>（source 別・chunk 別）"]
    V -->|has_voice 確定| T["transcribe_chunk × N<br/>（has_voice=false は生成時点で skipped。<br/>サンプリングで選んだものを除く。§13.2）"]
    T -->|全 chunk completed/skipped| M[merge_transcript × 1]
    M -->|transcript_version +1| S[synthesize_minutes × 1]
    S --> C[meetings.status = completed]
```

| 遷移 | 生成条件（すべて同一トランザクション内で判定） | v4.0 対応 |
| --- | --- | --- |
| finalize → `vad_chunk` | `audio_chunks` 全行に対し `INSERT OR IGNORE` | §44（DB → Queue の順序は不要） |
| `vad_chunk` 完了 → `transcribe_chunk` | `has_voice=1` なら `pending`、`0` なら `audio_chunks.stt_status='skipped'` にしてジョブを作らない（`vadSamplingRatio` で選んだ Chunk は、`0` でもジョブを作る。§13.2） | §32 |
| `transcribe_chunk` 完了 → `merge_transcript` | `SELECT COUNT(*) FROM audio_chunks WHERE meeting_id=? AND stt_status NOT IN ('completed','skipped')` が 0 | §57〜§60 |
| `merge_transcript` 完了 → `synthesize_minutes` | 即時。ただし §5.2 の排他規則で lease は STT 完了後 | §61 |
| いずれかが `failed` | 後続を生成しない。`transcribe_chunk` の失敗は UI で「失敗 Chunk を再試行 / 除外して生成」を選ばせる。`vad_chunk` と `merge_transcript` の失敗は再試行のみで、除外の対象ではない（`exclude-failed` が取り消すのは `transcribe_chunk` の `failed` ジョブだけ。詳細設計 §14）。例外：結果をコミットした後に `failed` で確定した `vad_chunk` は、全 Chunk が終わっていれば `merge_transcript` を生成する（後に生成する完了が無く、会議が止まるため） | §97〜§98 |

待機中の `merge_transcript` は、後から受け付けた無音 Chunk の手動 STT（§13.2）が終わる（または除外される）まで始めない。始めると、その Chunk を欠いた版を公開する（詳細設計 server §13）。

「除外して生成」は確定後の会議だけで受け付ける（録音中に通すと、Chunk がまだ無い会議に merge が作られて確定済みに進み、以後の Chunk を保存できない）。選んだ場合、`failed` の `transcribe_chunk` を `cancelled` にし、`audio_chunks.stt_status='failed'` のまま `merge_transcript` を生成する。要約の入力には「この区間は文字起こしに失敗しました」を明示的に挿入する（v4.0 §98：AI に黙って欠落データを渡さない）。

## 9.6 Meeting State Machine（Phase 2 拡張）

```mermaid
stateDiagram-v2
    [*] --> created
    created --> recording
    recording --> finalizing : Phase 1 Finalization Barrier
    finalizing --> finalized : POST /finalize 200
    finalized --> transcribing : vad/transcribe ジョブ生成
    transcribing --> transcribed : merge_transcript completed
    transcribed --> summarizing : synthesize_minutes leased
    summarizing --> completed : summary version 保存
    summarizing --> transcribed : 合成の間に merge が transcript の版を進めた（要約は保存せず、同じジョブで合成し直す。§12.7）
    summarizing --> failed : summary failed（transcript は残る）
    failed --> summarizing : 要約の再試行・再生成
    failed --> transcribing : 利用者が STT 再実行
    completed --> summarizing : 利用者が再生成
    completed --> transcribing : 利用者が STT 再実行（モデル変更時）
```

会議の `failed` は要約の失敗だけで起きる。transcribe・VAD・merge のジョブが失敗しても会議は `transcribing` のまま残り、失敗したジョブの再試行（transcribe は除外も可）を待つ。会議の `failed` は「merge が 1 回は終わった」を意味するためである（詳細設計 §14）。`failed` は「会議データの消失」ではない（v4.0 §105）。`transcribed` まで到達していれば transcript は閲覧・編集できる。

---

# 10. STT パイプライン（`transcribe_chunk`）

## 10.1 入出力

| 項目 | 内容 |
| --- | --- |
| 入力 | `audio_chunks` 1 行（`local_path`、`sha256`、`start_offset_ms`、`source`）と、同一 `source` の直前 Chunk（Overlap 用。存在し、終わりが今の Chunk の始まりと一致すれば。§10.3） |
| 前処理 | (1) ファイルの SHA-256 を再計算し `sha256` と照合。不一致は `INVALID_AUDIO`（non-retryable）。(2) WAV ヘッダ検証（Phase 1 §16 と同じ 13 フィールド）。(3) 続いている直前 Chunk があれば、その末尾 3 秒（48,000 サンプル）を先頭に連結（§10.3） |
| 実行 | faster-whisper `WhisperModel.transcribe()`。モデルは `meetings.stt_model_used`（未設定なら `capabilities` の推奨）。プール内でモデルはプロセスごとに 1 回ロードしキャッシュする |
| 後処理 | Overlap 分のセグメントを除去（§10.3）、絶対時刻へ補正、`confidence` 算出（§10.4）、`transcript_segments` へ `INSERT OR IGNORE` |
| 出力 | `audio_chunks.stt_status = 'completed'`、`processing_jobs.duration_ms`、`usage_metrics(stt_seconds, stt_duration_ms)` |

## 10.2 faster-whisper のパラメータ方針

| パラメータ | 方針 | 理由 |
| --- | --- | --- |
| `language` | 既定は会議設定の `language`（`ja` / `en` / `auto`）。`auto` は最初の `has_voice=1` Chunk で判定し、会議単位で固定する | Chunk ごとに自動判定すると短い Chunk で誤判定しやすい。日英混在会議は `auto` を選ばせず、主言語を指定させる |
| `vad_filter` | `False` | VAD は §13 で別ジョブとして実行済み。二重に掛けると `skipped` 判定と食い違う |
| `beam_size` | `gpu_*` は 5、`cpu_only` は 1 | 速度と精度のトレード。設定値 |
| `word_timestamps` | `True` | Merger（§11）が Overlap 境界を単語単位で切るため |
| `condition_on_previous_text` | `False` | Chunk 独立性を保つ。前 Chunk の幻覚が伝播するのを防ぐ |
| `initial_prompt` | 会議設定の用語リスト（任意） | 固有名詞の認識補助。利用者入力のみ、AI 生成しない |
| `compute_type` | §7.2 の区分による | — |
| タイムアウト | Chunk 実時間（30 秒）× 係数（実行デバイスが `cuda` なら 10、`cpu` なら 60。区分では選ばない。Apple Silicon は `gpu_*` でも CPU で走る）。超過は `TIMEOUT` retryable | 無限待ちを避ける。係数は設定値 |

## 10.3 Overlap の扱い

v4.0 §38 の通り、録音ファイルは Overlap しない。STT 入力を組む際に前 Chunk 末尾 3 秒を連結し、結果から先頭に付けた分（`prefix_ms`）に**完全に収まる**（`end ≤ prefix_ms`）セグメントを捨てる。境界を跨ぐセグメントは保持し、`start_ms` / `end_ms` を `chunk.start_offset_ms - prefix_ms + segment.start` / `+ segment.end` で絶対時刻に補正する。`prefix_ms` は実際に付けた長さで、3 秒（`overlap_ms`）とは限らない：前 Chunk が 3 秒より短ければその長さ（1 ms 未満の端数は付けない。付けると、整数の `prefix_ms` と付けた長さが食い違う）、前 Chunk が無い（最初の Chunk）・前 Chunk の終わりが今の Chunk の始まりと一致しない・読めない・読み取りを打ち切った・読み取りの枠が無かったときは 0（Overlap なしで続ける。§9.4）。離れた音声をつなぐと、またいだセグメントの時刻が録音の無い区間に入り、離れた発話が 1 つの文になる。0 のときは、今の Chunk の冒頭のセグメントを前 Chunk の担当とみなして捨てず、先頭に付けた分のずらしもしない（`start_ms = chunk.start_offset_ms + segment.start`。`end ≤ 0` で捨てるのは 0 ms で終わる長さ 0 のものだけ）。詳細設計 server §16.4 `build_input`・`to_absolute`。

```mermaid
flowchart LR
    A["Chunk N-1 末尾 P ms<br/>（P = prefix_ms：min(overlap_ms = 3000, N-1 の長さ)。<br/>N-1 が無い・続いていない・読めない・枠が無ければ 0）"] --- B["Chunk N（30s）"]
    A -.->|"連結して STT 入力（30s + P）"| C["セグメント列"]
    C --> D{"end ≤ P?"}
    D -->|yes| E["捨てる<br/>（N-1 が担当済み。P = 0 なら長さ 0 のものだけ）"]
    D -->|no| F["保持<br/>start_ms = offset_N − P + start"]
```

境界を跨ぐセグメントは Chunk N-1 の末尾セグメントと重複しうる。この重複は STT 段階では除去せず、Merger（§11）が `merge_reason='dup_of:<id>'` で解決する。理由は、STT ジョブは Chunk 単位で独立・冪等であるべきで、隣接 Chunk の結果を参照して自分の出力を変えると再実行時の結果が順序依存になるためである。

## 10.4 confidence

faster-whisper のセグメントは `avg_logprob`（対数確率の平均）と `no_speech_prob` を持つ。`confidence` は次で 0..1 に写像する。

```text
confidence = clamp(exp(avg_logprob), 0, 1) × (1 − no_speech_prob)
```

これは正規化された指標ではなく、モデル間・言語間で比較可能な値でもない（§6）。UI（§18）では会議内の相対値として「薄く表示するしきい値」（既定 0.4、設定値）にのみ使う。`word_timestamps=True` のとき単語ごとの `probability` も得られるが、Phase 2 ではセグメント単位のみ保存する。

## 10.5 冪等性

`transcript_segments` の `UNIQUE (chunk_id, segment_index)` と `INSERT OR IGNORE` により、同一ジョブが二重実行されても行は増えない。ただし**モデルを変えて再実行**する場合は既存行を新しい結果で置き換える必要がある。「STT 再実行」操作（§14）は merge を通った行（`merge_reason` が付く。公開中の版に載っている）を消さない。受け付けたトランザクションで、ジョブ・まだ入れ替えていない撮り直しの結果（`segment_replacements`）・merge を通っていない行（`merge_reason` が NULL。どの版にも載っていない）を消し、Chunk を `pending` に戻す（詳細設計 server §12 `request_rerun_stt`）。やり直しの最初の結果は、その Chunk に merge を通った行があるか、会議に実行中（`leased` / `processing`）の merge があれば、撮り直しと同じく `staged_segments` に置き、次の `merge_transcript` が `transcript_version` を進めるのと同じトランザクションで入れ替える（§8.6、§12.7「手動 STT の間の transcript」）。どちらも無い Chunk（merge 前の再実行）は、公開中の版に載る行が無いので `transcript_segments` へ直接書く（詳細設計 server §20 `handle_transcribe`）。どちらでも、やり直しの間に公開中の版は欠けない。

---

# 11. Transcript Merger（`merge_transcript`）

Phase 1 §3.10 で先送りした重複排除アルゴリズムを確定する。

## 11.1 入力と出力

| 項目 | 内容 |
| --- | --- |
| 入力 | 会議の全 `transcript_segments`（`merged_version IS NULL` または前回版）。`source` 別に `start_ms` 順。読む前に、同じトランザクションで撮り直した Chunk の行を `staged_segments` から入れ替える（§8.6） |
| 出力 | 各行の `merged_version` と `merge_reason` を更新。`meetings.transcript_version` を +1。除外行は `merged_version = NULL`、`merge_reason = 'dup_of:<id>'` |
| 冪等性 | 同じ入力集合に対して同じ結果を出す（決定的）。再実行は `transcript_version` を進めるだけで、行を削除しない（撮り直した Chunk の古い行を入れ替えで消すのを除く） |

## 11.2 正規化

`normalized_text` は次の順で生成し、比較にのみ使う（表示は `text`）。

1. Unicode NFKC 正規化
2. 全角英数字 → 半角、カタカナは全角に統一
3. 句読点・記号（`。、，．,.!?！？「」()（）`）と空白を除去（英語の類似度に使う単語は、除去する位置で区切って別に取る。§11.3）
4. 英字を小文字化
5. 日本語の長音・促音のゆれは扱わない（Phase 2 では過剰な同一視を避ける）

## 11.3 Overlap 重複排除（同一 source 内）

隣接 Chunk 境界（`chunk N-1` の末尾 3 秒と `chunk N` の先頭 3 秒に相当する時間窓）にあるセグメント対だけを比較対象にする。会議全体で総当たりはしない。比べるのは、連番が隣り合い、前の Chunk の終わりが次の Chunk の始まりと一致する組だけ（§10.3 で Overlap を付ける条件と同じ）。それ以外の行は、時刻と文面が重なっても同じ音声ではない。行は窓に一部でも掛かれば対象にする（境界をまたぐ長い発話を外さない）。

```mermaid
flowchart TB
    S["同一 source のセグメントを start_ms 順に走査"] --> W{"続いた Chunk の境界の<br/>±3.5s 窓に両方掛かる?"}
    W -->|no| K1[kept]
    W -->|yes| T{"時間重なり率 ≥ 0.5?"}
    T -->|no| K2[kept]
    T -->|yes| D{"正規化テキストの<br/>類似度 ≥ 0.8?"}
    D -->|no| K3["kept（別発話とみなす）"]
    D -->|yes| P{"一方が他方を包含?"}
    P -->|"yes（部分重複）"| L["長い方を kept<br/>短い方を dup_of"]
    P -->|"no（ほぼ同一）"| E["confidence が高い方を kept<br/>同点なら先行 Chunk 側"]
```

| 判定 | 定義 | 既定値（設定値） |
| --- | --- | --- |
| 時間重なり率 | `overlap_ms / min(dur_a, dur_b)` | 0.5 |
| 類似度 | `1 − levenshtein(norm_a, norm_b) / max(len_a, len_b)`。日本語は文字単位、英語は単語単位（`normalized_text` には空白が無いので、単語は `text` を同じ規則で正規化しながら区切って取る）。正規化後に `norm_a` または `norm_b` が空（記号やフィラーだけの発話）なら類似度 0 として扱い、この式を評価しない（`max(len_a, len_b) = 0` での除算を起こさない） | 0.8 |
| 包含 | `norm_a` が `norm_b` の部分文字列（またはその逆）で、長さ比が 0.3〜0.95 | — |

「部分重複」は Chunk 境界で発話が切れ、N-1 側が前半だけ、N 側が全文を拾ったケースである。長い方を残すことで文が復元される。「表記ゆれ」は類似度しきい値 0.8 で吸収する範囲にとどめ、しきい値未満は別発話として両方残す（取りこぼしより二重残しを選ぶ。利用者が UI で削除できる）。

**残した行が置き換わったとき。** 重複として残した行 A が、後で別の行 C に負けて外れることがある。A の重複として先に外した行 X は、C の重複とは限らない（X と C が同じ Chunk の別の発話なら、時刻も重ならない）。外したままにすると、X の発話がどの行にも残らない。走査の後に、代わりの行が外れた X を見直す：残っている行のどれかと上の規則で重複するなら外したまま `dup_of` をその行に変え、どれとも重複しなければ `kept` に戻す。見直しでは、残っている行を外さない（順序によらず 1 回で終わる）。除外した行の `dup_of` は、いつも残っている行を指す。

## 11.4 mic / system の時系列統合

mic と system は別々の話者経路であり、内容の重複排除は行わない（同じ発言が両方に入ることは、スピーカー出力をマイクが拾うエコー以外では起きない）。統合は単純に `start_ms` 順のマージであり、Session Clock（Phase 1 §8）が両 source で共通の基準であることが前提になる。Mic/System のドリフトが §16.3 の受入基準を超えた場合、Merger は補正を行わず、UI に「同期誤差が大きい会議」と表示する。

エコー（system の音声を mic が拾う）は Phase 2 では扱わない。Phase 3 の話者分離（§21）で「mic 側の system 由来音声」を検出する可能性を接続点として残す。

## 11.5 出力フォーマット（要約への入力）

v4.0 §62 に従い、確定 transcript は次の行形式で要約ジョブに渡す。

```text
[00:12] [mic] [seg:3f1a…] 仕様について確認します。
[00:18] [system] [seg:9c02…] 来週までに対応します。
[05:30] [mic] [seg:—] （この区間は文字起こしに失敗しました）
```

`[seg:<id 先頭 8 桁>]` を含めるのは、`sourceSegmentIds` の実在チェック（§12.5）で LLM が参照できる ID を与えるためである。8 桁への短縮は、ローカル LLM のコンテキスト長を節約するためで、サーバー側で完全 ID に復元する。先頭 8 桁が衝突する行は（何件でも）すべて 12 桁に伸ばし、12 桁でも衝突すれば完全 ID を使う。行に出す側と復元する側は同じ対応を使い、復元するのは行に出した形か完全 ID とちょうど一致するものだけとする（詳細設計 server §18.1 `segment_refs`）。

---

# 12. 要約（`synthesize_minutes`）

## 12.1 起動条件

v4.0 §57〜§60 の Summary Trigger Transaction を SQLite で再現する。

```sql
-- merge_transcript 完了時、同一トランザクション内で実行
BEGIN IMMEDIATE;
  -- 全 chunk が completed / skipped / (除外承認済みの) failed であることを確認
  SELECT COUNT(*) FROM audio_chunks
   WHERE meeting_id = :meeting_id
     AND stt_status IN ('pending','queued','processing');
  -- 0 件のときのみ
  INSERT OR IGNORE INTO processing_jobs
    (id, meeting_id, job_type, status, priority, created_at, updated_at)
  VALUES (:job_id, :meeting_id, 'synthesize_minutes', 'pending', 300, :now, :now);
  UPDATE meetings SET status = 'transcribed', updated_at = :now WHERE id = :meeting_id;
COMMIT;
```

`BEGIN IMMEDIATE` で書き込みロックを先に取るため、v4.0 §60 の `SELECT ... FOR UPDATE` と同じ効果を得る。

## 12.2 Ollama 呼び出し契約

| 項目 | 内容 |
| --- | --- |
| エンドポイント | `POST http://127.0.0.1:11434/api/chat` |
| `model` | `meetings.llm_model_used`（未設定なら `capabilities` の推奨） |
| `format` | `MeetingSummary` の JSON Schema（§12.4）。Ollama は `format` に JSON Schema オブジェクトを受け付ける |
| `stream` | `false` |
| `options.temperature` | 初回 0.2、Schema Validation 失敗後の再生成は 0.0 |
| `options.num_ctx` | transcript のトークン数 + 出力余裕（2,048）。モデル上限を超える場合は §12.3 の分割 |
| `keep_alive` | `"5m"`。要約完了後に VRAM を解放し STT と競合しないようにする |
| タイムアウト | 接続 10 秒、応答 600 秒（`cpu_only` は 1,800 秒）。設定値 |
| 接続先の allowlist | `127.0.0.1` / `localhost` のみ。Ollama の URL は設定可能だが Phase 1 §4.4 の allowlist を通す。環境変数・OS のプロキシは使わない（URL が `127.0.0.1` でも、ループバックを除外していないプロキシの設定があると transcript がプロキシへ届く。詳細設計 server §19.1） |

## 12.3 長い会議の分割

ローカル LLM のコンテキスト長は 4k〜32k トークン程度であり、2 時間会議の transcript（日本語で 3〜5 万文字）は収まらないことがある。方針は Map-Reduce とする。

1. transcript を、`num_ctx` から出力の分（2,048）を除いた残りの 60% 以内に収まる時間窓に分割（発話境界で切る）。長さは、文字の種類ごとの多めの見積もりでトークンに直して比べる（日本語は 1 文字で 1 トークンと数える。詳細設計 server §19.5 `estimate_tokens`）
2. 各窓で「窓内の要約 + 決定事項 + アクションアイテム」を `MeetingSummary` と同じスキーマで生成（Map）
3. 窓ごとの結果を連結し、再度 LLM に「統合」させる（Reduce）。`sourceSegmentIds`・`quote`・`evidenceSpan` は Map 段階の値を保持させる。Reduce の入力も指示文を含めて予算に収め、全部が入らなければ、収まる組ごとに段階を分けて統合する。どの 2 つも 1 回に入らなければ LLM を通さずにつなぐ（1 区間の項目が多い会議で起きる。重複の統合と全体の要約文の書き直しは行われない。超えて送ると Ollama が入力を黙って切り、前の区間の決定事項が消える。詳細設計 server §19.5）
4. Reduce の出力に対して §12.5 の検証を行う

窓が 1 つで済む会議は Map = 最終出力とし Reduce を省く。分割数は `meeting_summary_versions.validation_json` に記録する。

## 12.4 出力スキーマ

v4.0 §64 を継承し、除外項目を保持する `rejected` を追加する。

```typescript
// src/api/contracts-summary.ts
export interface SummaryTopic {
  readonly title: string;
  readonly description: string;
  readonly sourceSegmentIds: ReadonlyArray<string>;
}

/** quote が引用元セグメント本文のどこにあるかを示す半開区間 [start, end)（v4.0 §66.1）。 */
export interface EvidenceSpan {
  readonly segmentId: string;
  readonly start: number;
  readonly end: number;
}

export interface SummaryActionItem {
  readonly task: string;
  readonly assignee: string | null;
  readonly deadline: string | null;
  readonly sourceSegmentIds: ReadonlyArray<string>;
  /** 引用元セグメント本文からの逐語引用。サーバー側で位置と逐語一致を検証済み（v4.0 §66.2）。§12.7 の「生成時の引用」に使う */
  readonly quote: string;
  /** segmentId は sourceSegmentIds のどれか（保存する形は完全 ID。LLM が返す短縮 ID はサーバーが解決して保存する。詳細設計 server §19 `_resolved_span`） */
  readonly evidenceSpan: EvidenceSpan;
}

export interface SummaryDecision {
  readonly text: string;
  readonly sourceSegmentIds: ReadonlyArray<string>;
  readonly quote: string;
  readonly evidenceSpan: EvidenceSpan;
}

/** LLM が生成する形（format に渡す JSON Schema はこの型から生成する） */
export interface MeetingSummaryDraft {
  readonly summary: string;
  readonly topics: ReadonlyArray<SummaryTopic>;
  readonly decisions: ReadonlyArray<SummaryDecision>;
  readonly actionItems: ReadonlyArray<SummaryActionItem>;
}

export type RejectionReason =
  | "SEGMENT_ID_NOT_FOUND"      // sourceSegmentIds に実在しない ID
  | "SEGMENT_ID_EMPTY"          // sourceSegmentIds が空
  | "ASSIGNEE_NOT_IN_TRANSCRIPT" // 担当者名が transcript に出現しない
  | "DEADLINE_NOT_IN_TRANSCRIPT" // 期限表現が transcript に出現しない
  | "DUPLICATE"
  | "QUOTE_NOT_VERBATIM"        // quote が引用元セグメント本文に逐語で存在しない
  | "EVIDENCE_SPAN_MISMATCH"    // evidenceSpan が quote の位置と一致しない／引用元 ID を指していない
  | "CLAIM_NOT_SUPPORTED";      // 決定内容・タスクが quote に裏付けられていない

export interface RejectedItem {
  readonly kind: "topic" | "decision" | "actionItem";
  readonly item: SummaryTopic | SummaryDecision | SummaryActionItem;
  readonly reasons: ReadonlyArray<RejectionReason>;
}

/** 検証後に保存・表示する形 */
export interface MeetingSummary extends MeetingSummaryDraft {
  readonly rejected: ReadonlyArray<RejectedItem>;
  readonly modelName: string;
  readonly promptVersion: string;
  readonly transcriptVersion: number;
  readonly generatedAt: number;
  /** モデル別の既知の弱点注記（§12.6）。UI に常時表示 */
  readonly modelCaveats: ReadonlyArray<string>;
}

export interface SummaryValidationReport {
  readonly schemaValid: boolean;
  readonly schemaRetries: number;
  readonly mapWindows: number;
  readonly totalItems: number;
  readonly rejectedItems: number;
  readonly unresolvedSegmentIds: ReadonlyArray<string>;
}
```

## 12.5 検証と Hallucination 対応（確定）

v4.0 §65〜§66 の Schema Validation + Business Validation を次の順で実行する。

| 段 | 検証 | 失敗時 |
| --- | --- | --- |
| 1 | JSON としてパース可能（読み取りの上限＝整数の桁数・入れ子の深さを超えるものも、パースできないとみなす） | `SCHEMA_VALIDATION`。temperature 0 で 1 回再生成。再失敗は `failed` |
| 2 | JSON Schema 準拠（必須キー・型・配列） | 同上 |
| 3 | 各項目の `sourceSegmentIds` が非空で、全 ID が `transcript_segments`（`merged_version = 現在版`）に実在（行に出した短縮 ID か完全 ID とちょうど一致。長い ID を切り詰めて合わせない。§11.5） | **該当項目を `rejected` へ移す**（`SEGMENT_ID_NOT_FOUND` / `SEGMENT_ID_EMPTY`）。再生成しない |
| 3a | `decisions` / `actionItems` の逐語引用（v4.0 §66.2 段階2。詳細設計 server §19.4 `_check_evidence`・`_supported_by`）。上から順に見て、最初に落ちた検査の理由を付ける：(1) `evidenceSpan.segmentId` が `sourceSegmentIds`（解決後）のどれかで、`[start, end)` がそのセグメント本文の範囲内 → (2) `quote` が空でなく、そのセグメント本文に逐語で出現 → (3) 本文の `[start, end)` が `quote` と一致 → (4) (1)〜(3) を通ったときだけ、決定内容（`text`）・タスク（`task`）の正規化後の文字バイグラムの 50% 以上が `quote` に出現。(4) が測るのは語彙の重なりで、含意ではない：`quote` を否定・反転した主張（「据え置きで決定しました」に対する「据え置きで決定しなかった」）も文字が重なれば通る。否定・極性の検査は入れず、既知の制限として受け入れる（日本語の否定は語尾・助詞・言い換えで表れ、決定的な規則では誤検出と見逃しが多い。逐語の `quote` と根拠の位置は (1)〜(3) で保証され、UI は採用した項目ごとに根拠リンク（`sourceSegmentIds` から Transcript の該当行へスクロール。§18）を出すので、利用者が元発言と照らして矛盾に気づける） | 該当項目を `rejected`。(1)・(3) は `EVIDENCE_SPAN_MISMATCH`、(2) は `QUOTE_NOT_VERBATIM`、(4) は `CLAIM_NOT_SUPPORTED`。再生成しない |
| 4 | `assignee` が非 null なら、その名前が `quote` に**名前として**出現（詳細設計 server §19.4 `_name_in`）。プロンプトの「名前が明示されている場合のみ記入する」（同 §19.3）を確かめる段なので、文字の並びがあるだけでは通さない。`quote` は句読点・空白を落とさず空白にそろえた形（NFKC・小文字）で比べる。ラテン文字の名前は、語の境目で始まり・終わることを求める：「Ken」は「token」に、「Al」は「final」に、「Ina」は「in a」に当たらず、「Ken's」「Suzukiさん」には当たる（アクセント付きの文字も語の一部とみなし、「Jos」は「José」に当たらない）。日本語は語の境目を文字から決められないので部分文字列で比べ（「田中」は「田中さん」に当たる）、姓と名の間の空白・中黒の有無は問わない。参照セグメント全体ではなく引用の中を見る（同じセグメントに出る別人の名前を担当者にさせない）。確かめるのは名前が `quote` にあることで、その人がこの項目のタスクに掛かることではない：1 つの `quote` に複数の人とタスクがある（「田中さんが資料を作り、鈴木さんが会場を予約」）と、別のタスクの人も通る。どの人がどのタスクに掛かるかは係り受けの解析が要り、決定的な規則では誤検出と見逃しが多いので、既知の制限として受け入れる（段 3a (4) の否定と同じ扱い。UI の根拠リンクで利用者が元発言と照らす） | 該当項目を `rejected`（`ASSIGNEE_NOT_IN_TRANSCRIPT`）。v4.0 §63「AI に話者名を推定させない」の実装 |
| 5 | `deadline` が非 null なら、`deadline` の期限表現（日付・曜日・相対表現。「来週」「月末」等）のすべてが `quote` にも出現する。期限表現を含まない `deadline`（「次回の定例まで」）は、正規化後の文字列がそのまま `quote` に出現する。`quote` に期限表現があるだけでは通さない（`quote` の「来週」は `deadline` の「月末」を裏付けない）。月・週と時期の組（「来月上旬」「今週末」）は 1 つの表現として比べ、`quote` の別の日付の部品を寄せ集めて通さない（「今月上旬に確認し、来月下旬に提出」は「来月上旬」を裏付けない）。週と曜日の組（「来週金曜」「next week friday」）も 1 つの表現として比べ、`quote` の「今週金曜」と別の「来週」を寄せ集めて通さない（「next friday」「this friday」も週の修飾まで 1 つの表現として比べ、`quote` の「this friday」で `deadline` の「next friday」を通さない。「の」の有無と英語の語順「friday next week」は同じ表現とみなす。英語の組は正規化で空白が落ちた形でも切り出す。空白を必須にすると「next week friday」が「friday」だけに縮んで「this week friday」に通る。組でない英語の「next week」「end of」は部品として切り出さず、文字列そのものが `quote` に現れることを求める。部品にすると「end of month」が「end of the week」に、「next weekend」が「next week」に通る。組でない週の修飾と時刻を併せ持つ `deadline`（「next week 5pm」）は、時刻に加えて `deadline` 全体が句として `quote` に現れることを求め、`quote` の「this week 5pm」で通さない（時刻だけで比べると週の修飾が落ちる）。期限表現として切り出さない日付が残る `deadline`（英語の月名の日付「Friday, November 20」、序数「Friday the 20th」、略記の曜日「Fri. 5pm」、曜日に添えた日「来週金曜(20日)」）も同じく全体を句として求め、曜日だけが同じ `quote` の「Friday, November 27」や、時刻だけが同じ `quote` の「Mon. 5pm」で通さない（略記の曜日と略さない曜日は別の書き方として通さない。月名の略記「Nov」・序数「20th」・時刻の前の「at」の違いは問わない。日と月の順序の違いは別の書き方として通さない。年は `deadline` にあれば `quote` にも求めるが、年の無い英語の月名の日付は、日本語・数字の日付と違い、年の付いた `quote` でも通る）。曜日・相対の日（「Friday」「tomorrow」「金曜」「明日」）と月日の日付を並べた `deadline`（「Friday 11/20」「11/20 (Friday)」「金曜11/20」）は、その 2 つが `quote` でも並んでいることを求め、「Friday に確認し、11/20 に提出」や「Monday 11/20, Friday 11/27」の別の句の曜日と日付を寄せ集めて「Friday 11/20」を通さない（語順と区切りは問わない。曜日だけ・日付だけの `deadline` は、並んだ `quote` でも裏付ける。曜日と日付を読点だけで続けて並べた `quote`（「11/20, Friday, 11/23, Monday」）は、どの 2 つが組かを文字から決められず、取り違えることがある。既知の制限とする）。「day after tomorrow」は「明後日」と同じく 1 つの表現として比べ、その中の「tomorrow」で `deadline` の「tomorrow」を通さない（「today」「yesterday」「day before yesterday」も同じ。後ろの時刻とも 1 つの表現とし、`quote` の「yesterday at 5pm」で `deadline` の「today 5pm」を通さない。日本語の「今日」「昨日」「一昨日」も同じで、`quote` の「昨日午後5時」で `deadline` の「今日午後5時」を通さない。「本日」は「今日」と同じ表現とみなす）。`quote` の英語の期限表現は、正規化前の `quote` で語として現れるもの（前後が英数字でない）だけを数える。正規化で空白が落ちると「Simon day」が「monday」に、「meow」が「eow」に当たる）。「再来月」「再来週」は組（「再来月末」「再来週末」）も単独も 1 つの表現として比べ、その中の「来月末」「再来週」で `deadline` の「来月末」「再来週末」を通さない。年の付いた日付（「2026年11月20日」「26年11月20日」「2026/11/20」「26/11/20」）も年まで 1 つの表現として比べ、年の違う同じ月日を通さない（年と月日の間の「の」の有無は問わない。「2026年の11月20日」）。元号の付いた年（「令和8年」「令和元年」）は元号まで比べ、元号の違う同じ年・月日を通さない。相対の年（「再来年」「来年」「今年」「去年」。「の」の有無は問わない）も月日と 1 つの表現として比べ、`quote` の「再来年11月20日」で `deadline` の「来年11月20日」を通さない。月日の付かない相対の年（「来年」「来年11月」「来年度末」「来年春」）も、後ろの月・年度・時期と 1 つの表現として比べ、`quote` の「再来年」で `deadline` の「来年」を、「来年3月」で「来年11月」を通さない（部分文字列で比べると「来年」が「再来年」の中に当たる）。年度（「来年度11月20日」「来年度11月」「2027年度11月末」）も「度」まで含めて 1 つの表現として比べ、`quote` の別の句の年度と月日（「来年度に確認し、11月20日に提出」）を寄せ集めて通さない。「度」の有無は別の表現とみなす（来年度の 2 月は、来年の 2 月ではない）。相対の年・年度の後ろのスラッシュの月日（「来年度11/20」）も同じ。時刻にタイムゾーンの付いた `deadline`（「5pm JST」「11月20日午後5時（日本時間）」）は、`quote` の同じ時刻にも同じタイムゾーンが付いていることを求める（「5pm PST」「5pm」では通さない）。換算はせず、書き方の違うタイムゾーン（「JST」と「UTC+9」「日本時間」）は別の表現とみなす。タイムゾーンの無い `deadline` は、`quote` に付いていても通す（既知の制限）。年の無い月日の `deadline` は、年の付いた `quote` では裏付けない。日付に付いた時刻（「11月20日午後5時」「11/21 17:00」。「の」の有無は問わない）も日付と 1 つの表現として比べ、同じ日付の別の時刻（`quote` の「11月20日午前9時」）を通さない。時刻の前の「午前」「午後」は、「5時」にも「5:30」にも含めて比べる（`quote` の「午前5:30」「5:30」で `deadline` の「午後5:30」を通さない）。時刻の無い日付・時刻だけの `deadline` も、時刻の付いた `quote` では裏付けない（年と同じ扱い。英語の時刻も同じで、`quote` の「11/20 5pm」「11/20 at 5pm」は `deadline` の「5pm」を裏付けない。「at」の有無は問わず、「reviews it 11/20 and calls at 5pm」の別の句の日付と時刻は `deadline` の「11/20 at 5pm」を裏付けない）。日本語の曜日に付いた時刻（「来週金曜9時」「月曜日の17時」。「金曜日」と「金曜」は同じ表現とみなす）も曜日と 1 つの表現として比べ、`quote` の「来週金曜9時、月曜17時」の別の句の曜日と時刻を寄せ集めて `deadline` の「来週金曜17時」を通さない。日付・曜日などに付いた日本語の時間帯（「来週金曜午後」「11月20日の午後」。時刻の付かない「午前」「午後」に限り、「午前中」は「午前」と同じとみなす）も時刻と同じく 1 つの表現として比べ、`quote` の「来週金曜午前」や、別の句の「午後」との寄せ集め（「来週金曜に確認し、午後に提出」）で通さない（時間帯の無い `deadline` も、時間帯の付いた `quote` では裏付けない。「朝」「昼」「夜」は「朝会」「昼休み」「今夜」のように語の中に現れるので比べない）。相対の月と日（「来月20日」「再来月の5日」）も 1 つの表現として比べ、`quote` の「来月21日」の「来月」で `deadline` の「来月20日」を通さない（日の付いた `quote` は日の無い「来月」を裏付けない）。英語の時刻（「5pm」「9 am」「5:30pm」）も、日付・英語の曜日（「next friday 5pm」「tomorrow at 9am」。「at」の有無は問わない。「5 p.m.」「5 P.M.」は「5pm」と同じとみなす）と 1 つの表現として比べ、`quote` の「next Friday 9am」で `deadline` の「next Friday 5pm」を通さない（別の句の曜日と時刻も寄せ集めない）。英語の曜日の後ろの 24 時間制の時刻（「friday 17:00」）も曜日と 1 つの表現とし、`quote` の「friday 9:00 … monday 17:00」の寄せ集めで通さない。英語の曜日・日の後ろの日本語の時刻・時間帯（「Friday 午後5時」「Fridayの17時」「Friday午後」）も同じで、`quote` の「Friday 午前9時に確認し、Monday 午後5時に提出」の寄せ集めで通さない（時刻の付いた曜日は、曜日だけ・時刻だけの `deadline` も裏付けない）。期限表現は、日本語・数字・英語のどれも、文の終わり（「。」「！」「？」と英語の「.」）をまたいで 1 つの表現にしない：`quote` の「来年11月末。金曜に提出」「11/20。17:00」は別の文の部品の寄せ集めで、`deadline` の「来年11月末金曜」「11/20 17:00」を通さない。英語も同じで、`quote` の「Friday. 5pm is the call」「November 20. 5pm is the call」は `deadline` の「Friday 5pm」「November 20 5pm」を通さず、1 つの文の「Friday at 5pm」は通す（読点「、」と「の」は区切りの違いとして問わない。「.」は、後ろが空白・文末か、英字の後ろの数字のときだけ文の終わりとみなし、月・曜日の略記「Nov.」「Fri.」と「p.m.」、数字の間の「.」は除く）。12 時間制と 24 時間制（「5pm」と「17:00」）は換算せず別の表現とする。相対表現を日付に換算した `deadline`（`quote` は「来週」、`deadline` は「11月20日」）も通さない：換算の基準（会議の日付・タイムゾーン）を検証は持たず、換算の正しさを確かめられない。期限表現を含まない `deadline` が英数字で始まる・終わるときは、`quote` の中でも英数字に挟まれない句全体として現れることを求める（「next week」は「next weekend」に、「end of month」は「end of monthly」に通らない）。日本語は語の境目を文字から決められないので部分文字列で比べる。確かめるのは期限表現が `quote` にあることで、その期限がこの項目のタスクに掛かることではない：1 つの `quote` に複数のタスクと期限がある（「今月上旬に確認し、来月下旬に提出」）と、別のタスクの期限も通る。段 4 と同じ理由で既知の制限とする。期限表現の前後の向き・範囲の語（「まで」「以降」「から」「以前」「by」「after」）も比べない：`deadline` の「11月20日まで」は `quote` の「11月20日以降」でも通る。向きは期限表現の外の助詞・語で表れ、言い換え（「以後」「より後」）も多く、決定的な規則では誤検出と見逃しが多いので、段 3a (4) の否定・極性と同じく既知の制限とする（UI の根拠リンクで利用者が元発言と照らす）。詳細設計 server §19.4 `_deadline_supported` | 該当項目を `rejected`（`DEADLINE_NOT_IN_TRANSCRIPT`） |
| 6 | `topics` / `decisions` / `actionItems` 内で、既に採用した項目と正規化テキストが重複 | 後続を `rejected`（`DUPLICATE`）。段 3〜5 で落ちた項目は重複の基準にしない（根拠の無い項目が先に来ても、同じ内容の正しい項目を採用する） |
| 7 | `summary` が空でない | `BUSINESS_VALIDATION`（non-retryable）。ただし 3〜6（3a を含む）で全項目が除外されても `summary` があれば成功扱い |

「再生成ではなく除外」を採る理由は Phase 1 §3.8 の通り（軽量モデルは再生成でも同種の幻覚を再現しやすく、時間もかかる）。除外された項目は UI（§18）で「AI が生成したが根拠を確認できなかった項目」として折りたたみ表示し、利用者が元発言を見て手動で採用できる。採用操作は `meeting_notes` への書き込みであり、`meeting_summary_versions` は変更しない。

## 12.6 モデル別の既知の弱点注記

Phase 1 §3.8 で先送りした注記テーブルを、静的な設定ファイル `llm/caveats.json` として持つ。内容の例（実測で更新する）。

| モデル区分 | 注記 |
| --- | --- |
| STT tiny / base | 日本語の固有名詞・数字の誤認識が多い。専門用語は `initial_prompt` に登録することを推奨 |
| STT small / medium | 話者交代の直後の単語を落としやすい |
| LLM 3B 級 | 担当者・期限の抽出精度が低く、除外率が高くなる。決定事項は要約より信頼できる |
| LLM 7〜8B 級 | 長い会議（Map-Reduce 適用時）で窓をまたぐ話題の統合が弱い |
| 全般 | `sourceSegmentIds` の根拠表示を必ず確認すること |

注記はモデル名のパターン（`tiny|base` 等）で引き、`MeetingSummary.modelCaveats` に含める。

## 12.7 版管理と再生成

v4.0 §67〜§68 を継承する。再生成は新しい `version` 行を追加し、旧版を削除しない。`transcript_version` が進んだ後の再生成は自動では起動せず、UI の「再生成」操作でのみ起動する（利用者が transcript を修正した直後に AI が勝手に上書きする体験を避ける）。STT の再実行の途中（会議が `transcribing`）で受け付けた再生成は、再実行の merge が終わるまで始めず、新しい版の要約として 1 回だけ走らせる（詳細設計 server §8 `repo.lease_job`）。始めると、やり直しが残っているのに会議が `completed` になる。その間も前の版の transcript と要約は読める。再実行の STT が失敗したまま残っていれば、再試行か除外で merge が終わるまで待つ。要約の実行中（`leased` / `processing`）に受け付けた再生成は断る（`422`。何も変えない）。実行中のジョブを待機に戻しても LLM の推論は止まらず、STT との排他（§5.2）だけが外れるためである（詳細設計 server §12 `request_regenerate_summary`）。

**合成の間に transcript が進んだとき。** 要約の合成中に merge（撮り直しの入れ替え・手動 STT の後）が `transcript_version` を進めたら、その要約は保存せず、会議も `completed` にしない。同じ要約ジョブを `pending` に戻し、新しい版で合成し直す（詳細設計 server §20 `handle_summary`、§8 `repo.requeue_job`）。合成・検証が失敗したときも、版が進んでいれば失敗として記録せずに同じく戻す（試行回数は使わない。版の比較は失敗を記録するのと同じトランザクションで行う）。合成の途中でワーカーが落ちて lease が切れたとき（失敗の報告が無い）も同じで、合成の前にジョブの行へ控えた版（`processing_jobs.input_transcript_version`。lease のたびに消す）を Sweeper が回収と同じトランザクションで今の版と比べ、進んでいれば回数切れでも `failed` にせずに戻す（詳細設計 server §14）。控える前に落ちた試行は比べず、従来どおり回数を数える。要約を保存した試行は、保存と同じトランザクションでジョブを `completed` にするので、その後にワーカーが落ちても Sweeper は回収せず、版が進んでいても作り直さない（上の「進んだ後の再生成」は利用者の操作に限る）。古い版に対する失敗で `failed` にすると、会議も `failed` になり、新しい版の要約は利用者が再試行するまで作られない。版が同じなら従来どおり失敗として扱う。merge は要約ジョブを作ろうとするが、実行中の行が一意制約で先にあるので作れず、そのまま保存すると新しい版の transcript に古い版の要約が組になる。まだ要約を保存していないので、上の「進んだ後の再生成」ではなく元の要求（初回の要約・利用者の再生成）の続きとして扱う。

**transcript が進んだ後の引用。** 要約の `sourceSegmentIds`（と、そのどれかを指す `evidenceSpan.segmentId`）は、生成時の transcript 版（`MeetingSummary.transcriptVersion`）の segment を指す。その後に segments の行を消して作り直す処理がある：撮り直しの入れ替え（詳細設計 §8 `repo.promote_replacements`）、手動 STT（`request_rerun_stt`。やり直しの結果を撮り直しと同じく入れ替える）、未完了の Chunk の再試行（`handle_transcribe`）。無音区間の STT（`transcribe_silent_chunk`）は行を足すだけで消さない。消えた行を指す引用は次のように扱う（Phase 3 も同じ）。

* 要約は書き換えない・消さない（`result_json` は生成時のまま。上の「旧版を削除しない」と同じ）。サーバーは引用を付け替えない。
* クライアントは、表示中の transcript が要約と同じ版か新しい版のとき、引用先が transcript にあるかを照合する（詳細設計 client §11 `unresolvedCitations`）。同じ版でも照合する。行の入れ替えはいつも版を上げるのと同じトランザクションで行うので、同じ版なら引用先はそろっていて結果は変わらない。版の比較だけに頼らず、行の有無で決める。表示中の transcript が要約より古い（取得待ち）・まだ無いときだけ照合せず、取り直しを待つ。この間は、どの項目にも transcript への根拠リンクを出さない（飛び先が要約の版の行か分からない。詳細設計 client §11 `citationNotice` の `pending`、§15.1 W12）。
* 見つからない引用は transcript へ飛ばさない。決定事項・アクションは生成時に保存した逐語引用（`quote`）を「生成時の引用」として出し、話題（引用を持たない）は「根拠の行は作り直されました」と出す。あわせて「transcript が更新されました。必要なら再生成してください」と案内する（再生成は上のとおり利用者の操作でのみ）。

**手動 STT の間の transcript。** 手動 STT（`request_rerun_stt`）は公開中の segments を消さない。受け付けたトランザクションでジョブとまだ入れ替えていない撮り直しの結果（`segment_replacements`）、merge を通っていない行（どの版にも載っていない。Phase 3 の Live の結果も含む）を消し、Chunk を `pending` に戻して vad からやり直す（詳細設計 server §12）。やり直しの最初の結果は、その Chunk に merge を通った行があるか、会議に実行中の merge があれば、撮り直しと同じく `staged_segments` に置き、merge が次の版を上げるのと同じトランザクションで入れ替える（§8.6、詳細設計 server §8 `repo.promote_replacements`）。どちらも無い Chunk（merge 前の再実行）は、公開中の版に載る行が無いので `transcript_segments` へ直接書く（詳細設計 server §20 `handle_transcribe`。§10.5）。その間も `GET /transcript` は前の版の segments を欠かさずに返す（gap は下の既知の制限 (d)）。Chunk ごとの扱いは次のとおり（Phase 3 も同じ）。

* STT が成功した Chunk：merge を通った行（`merge_reason` が付く。詳細設計 server §8 `repo.has_merged_segments`）があれば、`completed` でなくても入れ替えの経路を通る（詳細設計 server §20 `handle_transcribe`）。
* VAD が無音（`skipped`）にした Chunk：merge を通った行（`repo.has_merged_segments`）があるときだけ、行の無い入れ替え（空の入れ替え）を置き、merge で前の行を消す（詳細設計 server §12 `on_vad_completed`）。やり直しの結果を正とする。merge を通った行が無い Chunk（merge 前の再実行など）は、公開中の版に載る行が無いので入れ替えを置かない（merge を通っていない行は受け付けた時点で捨てている）。
* STT に失敗した Chunk：入れ替えを置かない。ジョブの再試行が成功すれば入れ替え、`exclude_failed` で除外すれば前の行（merge を通った行）のまま merge する。行が残るので gap にしない（merge 前の再実行では前の行が無いので gap になる）（詳細設計 server §18 `render_lines`。gap は行の無い `failed` の Chunk だけ）。
* Phase 3：merge を通った行は Live の結果とみなさず STT をやり直す。話者の名前（`meeting_speakers`）は消さず、新しい行は時間の重なりで前の話者を引き継ぐ。分離が有効なら、その後の分離は話者の無い行だけに前のラベルへ合わせて付ける（詳細設計 Phase 3 server §8 `request_rerun_stt`、§21 `handle_transcribe`）。

既知の制限：(a) 失敗して除外した Chunk の行は前のモデルの結果のまま残る（`stt_model_used` は新しいモデルを指す）。(b) 無音と判定した Chunk を無音区間の STT（`transcribe_silent_chunk`）で拾い直した後に手動 STT を行い、VAD がまた無音にすると、空の入れ替えで拾い直した行も消える（もう一度、無音区間の STT で拾い直せる）。(c) Phase 3 の話者の引き継ぎは時間の重なりによるもので、分離の区間を保存していない（撮り直しと同じ制限）。(d) 前の版で gap だった Chunk（STT に失敗して除外した、行の無い Chunk）は、受け付けた時点で `pending` に戻るので、やり直しの merge が版を上げるまで `GET /transcript` の `gaps` から消える（版は変わらない）。gap は版ごとに保存せず、Chunk の今の `stt_status` から求めるため（詳細設計 server §18 `render_lines`）。やり直しの merge の後は、その結果（行が入る、またはまた失敗して除外すれば gap）に従う。録音（WAV）は消さないので、再試行・もう一度の手動 STT で作り直せる。

---

# 13. サーバー側 VAD（`vad_chunk`）

## 13.1 方針

**Silero VAD をサーバー側で全 Chunk に対して実行し、`has_voice` を上書きする。ブラウザ側の RMS 値は `vad_score` に残し、`vad_source` で由来を記録する。**

ブラウザ VAD を「ヒント」に格下げする理由は、RMS 方式は環境ノイズ（空調・キーボード）を音声と誤判定しやすく（false positive）、STT スキップの効果が薄いためである。false negative の方向（小声を無音扱い）は Silero でも起きうるため、録音は削除しない（Invariant 7）。

| 項目 | 内容 |
| --- | --- |
| モデル | Silero VAD（ONNX、約 2 MB）。`{dataDir}/models/vad/` に配置。CPU で実行（GPU 不要） |
| 入力 | Chunk の WAV（16kHz mono。Silero の要求と一致） |
| 判定 | 512 サンプル窓の確率列から、`threshold`（既定 0.5）以上が `min_speech_ms`（既定 250ms。満たす最小は 8 窓 = 256ms）以上続く区間を、その始まりの窓から音声とし、Chunk 内の音声区間合計が `min_voiced_ms`（既定 500ms）以上なら `has_voice=1`。512 サンプルに満たない最後の窓は 0 で埋めて判定し、長さには埋めた分を数えない（捨てると、ちょうど 500ms の発話が 480ms になり無音と判定される） |
| 出力 | `audio_chunks.has_voice`、`server_vad_score`（音声区間の割合 0..1）、`vad_source='server_silero'` |
| 優先度 | STT より先（`priority=50`）。VAD は軽いので全 Chunk の VAD を先に終わらせ、STT ジョブ数を確定させる |
| モデル未配置 | VAD を実行せず、ブラウザ側の `has_voice` をそのまま採用して `vad_source='browser_rms'` のまま `processing_jobs.status = 'completed'` にし、§9.5 の `transcribe_chunk` 生成へ進む（VAD 不在で処理を止めない）。`skipped` は `audio_chunks.stt_status` にのみ使う値であり、`processing_jobs.status` に `skipped` は存在しない。モデル配置を待って再試行する設定（既定オフ）では §9.4 の `MODEL_MISSING` として `retrying` にし、`attempts` を増やさない |

## 13.2 false negative 率の実測

Phase 1 §3.2 の指標を実装する。`has_voice=0` の Chunk も利用者が UI で「この区間を文字起こし」を選べるようにし、その結果が非空だった件数を `usage_metrics(vad_false_negative)` に記録する。加えて、設定で「無音判定 Chunk の 10% をサンプリングして STT にかける」オプションを持ち、`skipped` の妥当性を継続的に測る。この設定は既定オフ（CPU/GPU 時間を消費するため）。`PUT /v1/settings` の `vadSamplingRatio`（0〜1）で割合を決め、選ぶかは Chunk の ID で決める（やり直しても同じ結果になる）。選んだ Chunk は `has_voice=0` のまま STT に回し、結果は手動のときと同じく transcript に入る。非空なら `vad_false_negative` に数える（手動の結果は今は数えていない。詳細設計 server §26 R2）。

---

# 14. API 契約の拡張

Phase 1 §12 のエンドポイントは変更しない。以下を追加する。すべて `Authorization: Bearer` 必須。

| メソッド | パス | 用途 | 成功 |
| --- | --- | --- | --- |
| `GET` | `/v1/health` | Phase 1 と同じ。`capabilities` が `LocalBackendCapabilitiesV2` になる（フィールド追加のみ） | `200` |
| `GET` | `/v1/models` | STT / LLM の候補一覧と選択状態 | `200 ModelsResponse` |
| `POST` | `/v1/models/download` | §7.4 の明示ダウンロード。`{ kind: "stt", name }` | `202` |
| `PUT` | `/v1/settings` | 言語、モデル選択、しきい値等 | `200` |
| `GET` | `/v1/meetings` | 一覧（status、作成日時、世代 `generation`） | `200` |
| `GET` | `/v1/meetings/{id}` | 詳細（status、chunk 数、ジョブ集計、モデル） | `200 MeetingDetailResponse` |
| `DELETE` | `/v1/meetings/{id}` | 会議と録音ファイルの削除（確認付き）。`If-Match: <generation>` 必須（`GET` で読んだ世代。無ければ `428`、違えば `404`。応答が失われて送り直した削除が、同じ ID で作り直した会議を消さない）。会議の行の削除が確定してから録音を消す：途中で失敗しても（`500`）、残った会議の録音は 1 つも欠けない。会議が消えた後で録音を消し終えなければ、それも `500` で、同じ要求の送り直しか次の起動で続きを消す。大文字小文字だけが違う ID の会議と録音のディレクトリを共有していれば `422` で断る（詳細設計 server §21.3） | `204` |
| `GET` | `/v1/meetings/{id}/transcript?version=` | 確定 transcript（既定は最新版）。残しているのは最新版だけなので、ほかの版を指定すると `404` | `200 TranscriptResponse` |
| `GET` | `/v1/meetings/{id}/segments?includeRejected=` | Merger 前の全セグメント（デバッグ・重複確認用） | `200` |
| `GET` | `/v1/meetings/{id}/summary?version=` | AI 議事録 | `200 SummaryResponse` |
| `POST` | `/v1/meetings/{id}/summary/regenerate` | 再生成（新 version）。STT の再実行の途中なら、その merge の後に始める。要約の実行中は `422`（§12.7） | `202 { jobId }` |
| `POST` | `/v1/meetings/{id}/transcript/rerun` | STT 再実行（モデル変更時）。`{ sttModel?: string }` | `202` |
| `GET` | `/v1/meetings/{id}/jobs` | ジョブ一覧と状態 | `200 JobListResponse` |
| `POST` | `/v1/jobs/{jobId}/retry` | `failed` → `pending` | `200` |
| `POST` | `/v1/meetings/{id}/jobs/exclude-failed` | 失敗 Chunk を除外して続行（§9.5）。確定前の会議は `422` | `200` |
| `GET` | `/v1/meetings/{id}/notes` | BlockNote JSON | `200 NotesResponse` |
| `PUT` | `/v1/meetings/{id}/notes` | 保存。`If-Match: <revision>` 必須（無ければ `428`、revision として読めなければ `422`。無条件の上書きにしない）。ノートがまだ無いときも `GET` の `revision` を付ける（ふつうは 0。同じ ID の会議を前に削除していれば 0 ではない） | `200` / `409` |
| `POST` | `/v1/meetings/{id}/chunks/{source}/{seq}/transcribe` | `has_voice=0` の Chunk を手動で STT（§13.2） | `202` |
| `GET` | `/v1/meetings/{id}/events` | SSE。ジョブ状態変化・進捗。STT 再実行と無音 Chunk の手動 STT はジョブを消して作り直すので、全件（`jobs`）を流して画面のジョブを置き換えさせる。読み取りが遅れて購読のキューがあふれたら、サーバーから接続を閉じる（画面はつなぎ直して補完する） | `text/event-stream` |

```typescript
// src/api/contracts-phase2.ts（続き）
import type { MeetingSummary, SummaryValidationReport } from "./contracts-summary";

export type JobType = "vad_chunk" | "transcribe_chunk" | "merge_transcript" | "synthesize_minutes";
export type JobStatus = "pending" | "leased" | "processing" | "retrying" | "completed" | "failed" | "cancelled";
export type JobErrorClass =
  | "OOM" | "MODEL_MISSING" | "INVALID_AUDIO" | "PROVIDER_UNREACHABLE"
  | "SCHEMA_VALIDATION" | "BUSINESS_VALIDATION" | "TIMEOUT" | "INTERNAL";

export type MeetingStatusV2 =
  | "created" | "recording" | "finalizing" | "finalized"
  | "transcribing" | "transcribed" | "summarizing" | "completed" | "failed";

export interface JobSummary {
  readonly jobId: string;
  /** ジョブを作った順の番号（processing_jobs.creation_seq）。作り直したジョブの番号は、消えた前のジョブより必ず大きい */
  readonly creationSeq: number;
  readonly jobType: JobType;
  readonly status: JobStatus;
  readonly chunkId: string | null;
  readonly attempts: number;
  readonly errorClass: JobErrorClass | null;
  readonly lastError: string | null;
  readonly modelName: string | null;
  readonly durationMs: number | null;
  readonly updatedAt: number;
}

export interface JobListResponse {
  readonly meetingId: string;
  readonly jobs: ReadonlyArray<JobSummary>;
  readonly counts: Readonly<Record<JobStatus, number>>;
}

export interface MeetingDetailResponse {
  readonly meetingId: string;
  readonly title: string;
  readonly status: MeetingStatusV2;
  readonly chunkCounts: Readonly<Record<"mic" | "system", number>>;
  readonly sttStatusCounts: Readonly<Record<"pending" | "queued" | "processing" | "completed" | "skipped" | "failed", number>>;
  readonly transcriptVersion: number;
  readonly latestSummaryVersion: number | null;
  readonly sttModelUsed: string | null;
  readonly llmModelUsed: string | null;
  /** §16.3 で実測した mic/system 同期誤差（system なしなら null） */
  readonly syncDriftMs: { readonly p95: number; readonly p99: number } | null;
  /** 会議の行ごとの乱数。DELETE の If-Match に使う（ブラウザ側の型には、削除の画面を作るときに足す） */
  readonly generation: string;
}

export interface TranscriptSegmentView {
  readonly id: string;
  readonly source: "mic" | "system";
  readonly startMs: number;
  readonly endMs: number;
  readonly text: string;
  readonly confidence: number | null;
  readonly language: string | null;
  readonly chunkSequenceNo: number;
  /** Phase 3 拡張点 */
  readonly speakerId: string | null;
}

export interface TranscriptResponse {
  readonly meetingId: string;
  readonly transcriptVersion: number;
  readonly segments: ReadonlyArray<TranscriptSegmentView>;
  /** stt_status='failed' で除外された区間 */
  readonly gaps: ReadonlyArray<{ readonly source: "mic" | "system"; readonly startMs: number; readonly endMs: number }>;
}

export interface SummaryResponse {
  readonly meetingId: string;
  readonly version: number;
  readonly summary: MeetingSummary;
  readonly validation: SummaryValidationReport;
}

export interface NotesResponse {
  readonly meetingId: string;
  readonly blocknoteJson: unknown;
  readonly revision: number;
  readonly lastAppliedSummaryVersion: number | null;
}

export interface ModelsResponse {
  readonly stt: ReadonlyArray<{ readonly name: string; readonly installed: boolean; readonly selected: boolean; readonly recommended: boolean }>;
  readonly llm: ReadonlyArray<{ readonly name: string; readonly selected: boolean; readonly recommended: boolean }>;
  readonly ollamaReachable: boolean;
}

/** SSE のイベント。event: フィールドに type、data: に JSON */
export type MeetingEvent =
  | { readonly type: "job"; readonly job: JobSummary }
  /** 会議の今のジョブの全件。手元のジョブをこの一覧で置き換える（STT の再実行で作り直され、前の jobId は消える） */
  | { readonly type: "jobs"; readonly jobs: ReadonlyArray<JobSummary> }
  | { readonly type: "meeting_status"; readonly status: MeetingStatusV2 }
  | { readonly type: "transcript_version"; readonly transcriptVersion: number }
  | { readonly type: "summary_version"; readonly version: number }
  | { readonly type: "progress"; readonly jobType: JobType; readonly done: number; readonly total: number };
```

SSE を選ぶ理由：進捗はサーバー → ブラウザの一方向で十分であり、WebSocket より CSP と実装が単純。`connect-src` に既に `127.0.0.1:43117` が含まれるため追加設定は不要。

ただしブラウザ標準の `EventSource` は使わず、`fetch` + `ReadableStream` で読む。`EventSource` はリクエストヘッダを付けられず、トークンを IndexedDB に置く本設計（Phase 1 §4.3 の `Set-Cookie` は任意扱い）では `Authorization: Bearer` を送れないためである。Phase 3 のマルチユーザーは利用者ごとに別トークンを持つため、Cookie 1 本での代替も成立しない。`EventSource` の自動再接続が失われるぶんは指数バックオフ（1s → 最大 30s）を自前で持つ。切断中の取りこぼしと、読み取りが遅れて購読のキューからあふれた分（サーバーが接続を閉じる。詳細設計 server §13.1 `EventBroker`）は、再接続時に `GET /meetings/{id}`（`status` と `transcriptVersion` / `latestSummaryVersion`）と `GET /jobs` で埋める。transcript / summary の本文は取りに行かず版だけを反映し、UI が必要とした時点で取得する。

---

# 15. Python モジュール構成

実装コードは書かない。パッケージ名を `minutes_local` とし、責務と依存方向を定める。

```text
minutes_local/
  __main__.py          # CLI エントリ（serve / token / models / doctor）
  config.py            # dataDir、ポート、しきい値の既定値と settings テーブルの読み書き
  api/
    app.py             # FastAPI アプリ生成、認証ミドルウェア、CORS、CSP ヘッダ
    routes_phase1.py   # Phase 1 §12 のエンドポイント（変更禁止）
    routes_meetings.py # §14 の会議・transcript・summary・notes
    routes_jobs.py     # §14 のジョブ操作
    routes_models.py   # §14 のモデル一覧・ダウンロード
    sse.py             # /events
  db/
    connection.py      # PRAGMA 適用、接続プール（プロセス内 1 書き込み接続 + 読み取り接続）
    migrate.py         # schema_version と migrations/*.sql の適用
    migrations/        # 001_〜008_ の SQL（§8、§16.3.1）
    repo_*.py          # テーブルごとのクエリ（meetings / chunks / jobs / segments / summaries / notes / metrics）
  jobs/
    runner.py          # lease 取得ループ（§9.2）、種別ごとの handler ディスパッチ、heartbeat
    sweeper.py         # §9.3
    retry.py           # error_class → retryable / backoff / downgrade（§9.4）
    pipeline.py        # §9.5 のジョブ生成規則（finalize → vad → transcribe → merge → summary）
  hw/
    detect.py          # §7.1
    tiers.py           # §7.2 の表と選定規則
  stt/
    provider.py        # STTProvider 抽象（v4.0 §79）
    faster_whisper_provider.py
    worker.py          # ProcessPoolExecutor 側のエントリ。モデルキャッシュ、OOM 捕捉
    overlap.py         # §10.3
    confidence.py      # §10.4
  vad/
    silero.py          # §13
  merge/
    normalize.py       # §11.2
    dedupe.py          # §11.3
    merger.py          # §11.1 / §11.4 / §11.5
  llm/
    provider.py        # SummaryProvider 抽象
    ollama_provider.py # §12.2
    prompts/           # prompt_version ごとのテンプレート
    schema.py          # MeetingSummaryDraft の JSON Schema 生成
    validate.py        # §12.5
    map_reduce.py      # §12.3
    caveats.json       # §12.6
  storage/
    files.py           # {dataDir}/recordings の読み書き、.part → rename、sha256
    models_dir.py      # モデル配置確認、§7.4 のダウンロード（allowlist 付き）
```

| 依存方向の規則 | 内容 |
| --- | --- |
| `api/` → `db/`, `jobs/pipeline`, `storage/` | ルータはジョブを直接実行しない。生成するだけ |
| `jobs/` → `stt/`, `vad/`, `merge/`, `llm/`, `db/` | ハンドラは Provider 抽象経由で呼ぶ |
| `stt/worker.py` | 別プロセスで動くため、`db/` を import しない。結果は戻り値で返し、書き込みは `jobs/runner.py` が行う（SQLite 書き込み主体を 1 プロセスに保つ、§5.1） |
| `hw/` | 他モジュールに依存しない |
| 外部通信 | `storage/models_dir.py` の allowlist 付きダウンロードと `llm/ollama_provider.py` の `127.0.0.1` のみ。それ以外のモジュールは `httpx` / `urllib` を import しない（lint で検査） |

| パッケージング | 内容 |
| --- | --- |
| 配布 | `pipx install minutes-local`（PyPI または wheel ファイル）。配布するときに、`pyproject.toml` へ `[build-system]` と `[project.scripts]`（`minutes-local` コマンド）を合わせて足す。それまでの起動は `python -m minutes_local`（`[build-system]` が無いと `uv` はコマンドを入れない。詳細設計 server §1.2）。GPU 向けは `minutes-local[cuda]` extra で CTranslate2 の CUDA ビルドを引く |
| Python | 3.11 以上。Windows では 3.11.10 以上（3.12 系は 3.12.4 以上、3.13 系は先行版の 3.13.0b1 以上）が要り、それより前の版（先行版の 3.11.10rc1・3.12.4rc1・3.13.0a1〜a6 を含む。版の番号は正式版と同じなので、リリースレベルで見分ける）ではどのコマンドもデータディレクトリに触れずに終了コード 2 で終わる（`require_windows_mkdir_acl`）。Windows の `mkdir(mode=0o700)` が新しいデータディレクトリを作成の瞬間から現在のユーザーと管理者だけに開く ACL にするのがこの版からで（CVE-2024-4030）、それより前は mode を無視して親の ACL を継承し、`restrict_to_current_user` で締めるまでの間、他の利用者から開ける。ただし英語以外の Windows では、3.13.0b1 の `mkdir(mode=0o700)` が ACL の作成に失敗して `OSError`（WinError 1332）を投げ、新しいデータディレクトリを確実には作れないので、3.13.0b2 以上を勧める（gh-118773。3.13.0b2 で修正された。ACL を締めないまま作るのではなく作成が失敗するので、`require_windows_mkdir_acl` は 3.13.0b1 を断らない。3.11・3.12 の境目と英語の Windows はこのまま）。Windows 以外は mode が効くので版を問わない（`requires-python` で上げると、修正を版を変えずに取り込むディストリビューションの Python まで締め出す。詳細設計 server §22） |
| 主要依存 | fastapi, uvicorn, faster-whisper, onnxruntime（Silero）, httpx（Ollama）, psutil |
| 起動 | `python -m minutes_local serve`。初回は `python -m minutes_local doctor` でハードウェア・モデル配置・Ollama 到達性を診断 |
| 静的ファイル | ブラウザアプリのビルド成果物を同梱し `GET /` で配信する（Phase 1 §4.3 の Cookie 方式が使える） |

---

# 16. System Audio 取得（ブラウザ）

## 16.1 取得と制約

| 項目 | 内容 |
| --- | --- |
| API | `navigator.mediaDevices.getDisplayMedia({ video: true, audio: true })`。`audio` だけの要求は多くのブラウザで拒否されるため `video` を同時に要求し、video トラックは取得直後に `stop()` する |
| 可否 | ブラウザ・OS・共有対象で異なる。Chrome/Edge（Windows）は画面全体・タブで音声取得可、macOS は画面全体の音声取得に OS 側の制限があり、タブ共有のみ確実。Firefox / Safari は Best Effort（v4.0 §113） |
| 断定しない | 「System Audio が取れる」ことを前提にしない。取得失敗・音声トラックなし・利用者が共有ダイアログで音声を外した場合はすべて **Mic-only mode** で継続（v4.0 §13） |
| 同意 | 録音開始前の同意確認（Phase 1 §3.9）に「画面共有中の相手の音声も録音されます」を追加する。System Audio を有効にする操作自体が user activation を要するため、同意ダイアログと同じクリックで `getDisplayMedia` を呼ぶ |
| 共有停止 | 利用者がブラウザの「共有を停止」を押すと `track.ended` が発火する。System 系統だけ停止し、Mic は継続。`RecordingHealth.degradedReasons` に `SYSTEM_TRACK_ENDED` を追加 |

## 16.2 パイプライン構成

Mic と同一 `AudioContext` に流し、2 本目の `pcm-chunker` を `source="system"` で動かす。Phase 1 のコードは変更せず、インスタンス化を 2 回行う。

```mermaid
flowchart LR
    M[getUserMedia<br/>Mic] --> MS[MediaStreamSource]
    D[getDisplayMedia<br/>System] --> DS[MediaStreamSource]
    MS --> W1["pcm-chunker #1<br/>source=mic"]
    DS --> W2["pcm-chunker #2<br/>source=system"]
    W1 --> C1["RecordingController(mic)"]
    W2 --> C2["RecordingController(system)"]
    C1 --> IDB[(IndexedDB<br/>chunkKey に source 含む)]
    C2 --> IDB
    IDB --> S[LocalSaveScheduler<br/>共有 1 インスタンス]
```

| 拡張点（Phase 1 §17 参照） | 内容 |
| --- | --- |
| `RecordingController` | `source` をコンストラクタ引数に追加（Phase 1 は `"mic"` 固定で `persistChunk` 内にリテラルがある）。2 インスタンスは `audioFrameCount` が source ごとに独立するため同じ `SessionClock` オブジェクトを共有せず、それぞれ `createSessionClock` を呼ぶ。ただし `startOffsetMs` / `endOffsetMs` は会議タイムライン（Mic の `sessionStartEpochMs`）基準に正規化する：System 側は `start()` の `StartOptions.timelineOriginEpochMs` に Mic の `sessionStartEpochMs` を受け取り、`persistChunk` は `frameToOffsetMs(startFrame) + (clock.sessionStartEpochMs − timelineOriginEpochMs)` を `startOffsetMs` とする（Mic は差 0 で Phase 1 と同じ値）。これにより `audio_chunks.start_offset_ms` が両 source で同じ原点を持ち、§11.4 の `start_ms` 順マージが成立する。`meetings.session_start_epoch_ms` には Mic 側の値を記録する |
| `sequenceNo` | source ごとに 0 から採番。`chunkKey` が source を含むため IndexedDB 上で衝突しない |
| `finalizeMeeting` | `expectedChunkCounts.system` に実数を入れる。System が途中で止まった会議は、その時点までの Chunk 数 |
| `LocalSaveScheduler` | 共有。`insertSorted` は `chunkKey` の文字列順なので `mic:*` が `system:*` より先に並ぶが、順序保証は source 内で十分（サーバーは source 別に `sequence_no` を見る） |
| IndexedDB | スキーマ変更なし（`by_meeting_seq` は既に `source` を含む）。`DB_VERSION` は 1 のまま |
| `pcm-chunker` | 変更なし。System Audio はステレオで来ることが多いが、Phase 1 §14.3 のモノミックスがそのまま効く |

## 16.3 Mic/System ドリフト実測

Phase 1 §8.3 の `frameClockDriftMs` を両 source で記録し、その差を同期誤差とする。

| 項目 | 内容 |
| --- | --- |
| 測定 | 30 秒ごと（Chunk 生成時）に `drift_mic − drift_system` を `meetings` に紐づく `sync_samples` としてサーバーへ送る（`X-Chunk-Meta` に `frameClockDriftMs` を追加。Phase 1 の `ChunkTimingMetadata` に optional フィールドを足す形で後方互換） |
| 受入基準 | v4.0 §123：60 分で P95 < 100ms、P99 < 250ms |
| 超過時 | Merger は補正しない（§11.4）。`MeetingDetailResponse.syncDriftMs` を UI に表示し「同期誤差が大きい会議」と注記する。補正アルゴリズム（片側の `start_ms` をドリフト分ずらす）は実測データが集まってから Phase 3 で検討する |
| 断定しない | 共通 AudioContext は同期基準であってドリフトゼロの保証ではない（v4.0 §5.1）。`getDisplayMedia` の音声トラックは別のクロックドメインから来るため、Mic より大きなドリフトが観測されうる |

### 16.3.1 `sync_samples` の永続化と集計

```sql
-- 008_sync_samples.sql
CREATE TABLE IF NOT EXISTS sync_samples (
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id           TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  source               TEXT NOT NULL CHECK (source IN ('mic','system')),
  sequence_no          INTEGER NOT NULL,
  sampled_at_epoch_ms  INTEGER NOT NULL,       -- wallClockStartEpochMs + durationMs（Chunk 生成時刻）
  frame_clock_drift_ms REAL NOT NULL,          -- ChunkTimingMetadata.frameClockDriftMs
  created_at           INTEGER NOT NULL,
  UNIQUE (meeting_id, source, sequence_no)
);
CREATE INDEX IF NOT EXISTS idx_sync_samples_meeting ON sync_samples(meeting_id, sampled_at_epoch_ms);
```

| 項目 | 内容 |
| --- | --- |
| 保存 | `PUT /chunks/{source}/{seq}` の登録処理で、`X-Chunk-Meta` の `frameClockDriftMs` が有限の数値である場合のみ `INSERT OR IGNORE`（冪等再送で重複しない）。フィールドがない Phase 1 クライアントは行を作らず、数値でない値は 422 にせず無視する（`ChunkTimingMetadata` の optional 互換を維持） |
| 対の作り方 | 集計時に system の各サンプルに対し、`sampled_at_epoch_ms` が最も近い mic のサンプルを組にする（source ごとに開始時刻が異なるため `sequence_no` では揃わない）。相手が 30 秒より離れている（片側が停止した後）サンプルは対にしない。対の差 `drift_mic − drift_system` の絶対値を同期誤差とする |
| 集計期間 | 会議全体のうち両 source のサンプルが存在する区間。受入基準（60 分で P95 < 100ms、P99 < 250ms）の判定は録音 60 分以上の会議についてのみ行い、短い会議は参考値として表示する |
| 応答 | `MeetingDetailResponse.syncDriftMs` は `GET /meetings/{id}` のたびに `sync_samples` から対を作り p95 / p99 を計算して返す（`percentile` の定義はクライアント §6 と同じ nearest-rank）。system のサンプルがない会議は `null`。メモリ上のキャッシュは持たず、サーバー再起動後も SQLite の行から同じ値を返す |
| 保持 | 会議削除時に CASCADE。エクスポート対象外。§23 のバックアップには含まれる |

---

# 17. Phase 1 クライアントの拡張点まとめ

| Phase 1 のファイル | 変更種別 | 内容 |
| --- | --- | --- |
| `src/types/recording.ts` | 追加 | `DegradedReason` に `SYSTEM_TRACK_ENDED` / `SYSTEM_UNAVAILABLE`。`ChunkTimingMetadata` に `frameClockDriftMs?: number`（optional） |
| `src/recording/recording-controller.ts` | 変更 | `source: AudioSource` をコンストラクタ引数化。`persistChunk` のリテラル `"mic"` を置き換え |
| `src/recording/finalizer.ts` | 変更 | `expectedChunkCounts.system` を実数に。`listByMeeting(meetingId, "system")` も検証対象に |
| `src/api/contracts.ts` | 追加のみ | `contracts-phase2.ts` / `contracts-summary.ts` を新設。既存型は変更しない |
| `src/api/backend-health-monitor.ts` | 変更なし | `capabilities` の型が広がるだけ（構造的部分型で互換） |
| `src/storage/idb.ts` | 変更なし | — |
| `src/worklet/pcm-chunker.worklet.ts` | 変更なし | — |
| 新規 | 追加 | `src/recording/system-audio.ts`（`getDisplayMedia` と track 監視）、`src/api/events.ts`（SSE クライアント）、`src/ui/*`（§18） |

Phase 1 のテスト（§24 の 11 件）は変更後もそのまま通ることを回帰条件とする。`RecordingController` の引数追加により `test/harness.ts` の `makeChunkRecord` は影響を受けない（`RecordingController` を直接使っていないため）。

---

# 18. UI 構成

v4.0 §80 のレイアウトをローカル版の要素で埋める。Phase 3 の Live Transcript ペインは Phase 2 では空（「Phase 3 で提供」の表示）。

```text
┌──────────────────────────────────────────────────────────────┐
│ Meeting Header                                               │
│ ● Recording 32:21 │ サーバー: 接続中 │ STT: medium(int8) │ LLM: 8B │
│ 滞留 Chunk: 0 │ IDB 使用率: 12% │ 同期誤差 P95: 42ms            │
├───────────────────────────┬──────────────────────────────────┤
│ Final Transcript          │ BlockNote（Manual Notes）        │
│  [00:12][mic] …           │                                  │
│  [00:18][system] …        │  ← 利用者所有。AI は書かない      │
│  （薄字 = confidence 低）  │                                  │
│  （区間失敗 = [再試行]）    │                                  │
├───────────────────────────┤──────────────────────────────────┤
│ Jobs                      │ AI Summary（version N）          │
│  VAD 120/120  STT 87/120  │  summary / topics / decisions /   │
│  merge –  summary –       │  actionItems（各項目に根拠リンク）│
│  [失敗 3 件: 再試行 / 除外] │  ▸ 根拠を確認できなかった項目 (2) │
│                           │  ⚠ モデル注記                     │
│                           │  [先頭に追加] [差分を見る] [再生成] │
└───────────────────────────┴──────────────────────────────────┘
```

| 要素 | データ源 | 要点 |
| --- | --- | --- |
| ヘッダのサーバー・モデル・同期誤差 | `/v1/health`、`GET /meetings/{id}` | Phase 1 §3.6 の「録音は継続中」表示を維持。モデル名は常時表示（Phase 1 §3.8） |
| Final Transcript | `GET /transcript` + SSE `transcript_version` | `confidence < 0.4` を薄字。`gaps` を「文字起こし失敗区間」として表示し `[再試行]` |
| Jobs | `GET /jobs` + SSE `job` / `progress` | v4.0 §53 の「文字起こしに失敗しました [再試行]」。`exclude-failed` は確認ダイアログ付き |
| AI Summary | `GET /summary` | 各項目の `sourceSegmentIds` をクリックで Transcript の該当行へスクロール（v4.0 §64 の追跡可能性を UI に出す）。`rejected` は折りたたみ。`modelCaveats` を常時表示 |
| BlockNote | `GET/PUT /notes` | §19 |
| 同期誤差警告 | `syncDriftMs` | 受入基準超過時のみ表示 |

---

# 19. BlockNote と AI Summary の分離

v4.0 §69〜§72 をそのまま継承する。ローカル版で変わるのは保存先だけである。

| 項目 | 内容 |
| --- | --- |
| データ所有 | `meeting_notes.blocknote_json` は利用者所有。サーバーのジョブは一切書き込まない（`jobs/` から `repo_notes` への依存を lint で禁止） |
| AI → ノート | 「先頭に追加」「差分を見る」「破棄」の 3 操作のみ（v4.0 §71）。「先頭に追加」は AI Summary を BlockNote ブロックに変換してクライアント側で挿入し、`last_applied_summary_version` を更新する |
| 自動上書き禁止 | 新しい `summary_version` が生成されても `meeting_notes` は変わらない。UI に「新しい AI 議事録があります」バナーを出すのみ |
| Autosave | debounce 1〜2 秒で `PUT /notes`（`If-Match: revision`）。同時に IndexedDB `settings` ストアに `notes:{meetingId}` として一時保存し、サーバー未起動時の編集を失わない（v4.0 §72 の localStorage 相当）。サーバー復帰時に IndexedDB 側が新しければ PUT、`409` なら差分 UI |
| 楽観ロック | `revision` 不一致（別タブで編集）は `409` を返し、上書きしない |
| Live STT | Phase 3 でも BlockNote へ直接挿入しない（v4.0 §83）。Transcript からの「議事録へ追加」操作のみ（§84） |

---

# 20. Phase 3 概要 ── Live STT

| 項目 | 方針 |
| --- | --- |
| 位置づけ | Experimental Preview（v4.0 §81・§100）。録音の Source of Truth にしない。Live STT の失敗は録音・確定 STT に連鎖させない（Invariant 1） |
| 方式 | ブラウザが録音中に IndexedDB へ書いた Chunk を、finalize を待たずにサーバーが逐次 STT する「準リアルタイム」。真のストリーミング（数百 ms 遅延）はローカル STT の CPU/GPU 負荷が録音と競合するため採らない。遅延目標は 30〜60 秒（1 Chunk 分 + STT 時間） |
| 接続点 | Phase 1 の PUT 経路をそのまま使う。`meetings.status='recording'` 中でも `vad_chunk` / `transcribe_chunk` を生成する設定（`live_stt_enabled`）を持つ。Merger は走らせず、`GET /segments` の生セグメントを Live Transcript ペインに出す |
| State Machine | v4.0 §82 の `DISABLED → STARTING → RUNNING → DEGRADED → RECONNECTING → STOPPED` を、サーバー到達性（`LocalBackendHealth`）とジョブ遅延で駆動 |
| ハードウェア制約 | `gpu_small` / `cpu_only` では既定オフ。録音中の STT がマシンを圧迫して AudioWorklet のドロップ（`NO_AUDIO_FRAMES`）を誘発しないことを実測で確認してから有効化する |
| Web Speech API | ローカル版では採用しない。ブラウザ実装がクラウド STT に音声を送る場合があり、Zero External Data Egress に反する |

---

# 21. Phase 3 概要 ── 話者分離

| 項目 | 方針 |
| --- | --- |
| 位置づけ | `source`（mic/system）は入力経路であり話者ではない（Invariant 9）。話者分離はこれを補うもので、置き換えるものではない |
| 方式 | pyannote 系の話者ダイアライゼーションをローカルで実行（GPU 推奨、モデルは §7.4 の明示ダウンロード対象）。Chunk 単位ではなく会議単位（finalize 後、Merger の前）で実行し、`transcript_segments.speaker_id` / `speaker_confidence` を埋める |
| 名前付け | AI に「田中さん」と推定させない（v4.0 §63）。`speaker_id` は `S1`, `S2` のラベルで、利用者が UI で名前を割り当てる（`meeting_speakers` テーブルを追加） |
| 要約への影響 | `[00:12] [mic] [S1:田中]` の形で LLM に渡す。`assignee` 検証（§12.5 段 4）は割り当て済み名前も出現候補に含める |
| エコー検出 | mic 側に system 由来の音声が混入するケースを、話者埋め込みの類似で検出し `merge_reason='echo_of:<id>'` で除外する接続点（§11.4） |
| スキーマ | `transcript_segments` の 2 列は Phase 2 で既に確保済み（§8.6） |

---

# 22. Phase 3 概要 ── FLAC 移行

| 項目 | 方針 |
| --- | --- |
| 範囲 | **サーバー側の事後圧縮に限定。** ブラウザの Standalone WAV 生成（Phase 1 §14〜§16）は変えない。ブラウザで FLAC をエンコードすると Worklet の CPU 予算と Chunk 単体再生可能性の検証コストが増える |
| タイミング | `meetings.status='completed'` から一定期間（設定値、既定 7 日）後に `compress_chunk` ジョブ（新 `job_type`）で WAV → FLAC 変換。STT 完了前には圧縮しない |
| 整合 | `audio_chunks.local_path` を `.flac` に更新し、`sha256` は **WAV のまま保持**（`sha256_flac` 列を追加）。IndexedDB 側の sha256 照合（Phase 1 §22）は WAV 値で行われるため、FLAC 化後も照合できるようにする |
| 復元 | FLAC は可逆なので `.flac → .wav` で元の PCM が復元でき、`sha256` が一致することを圧縮ジョブ内で検証してから WAV を削除する |
| 容量 | ローカルディスクではクラウドより容量圧が低く、優先度は低い。v4.0 §108 の「benchmark 後に判断」を維持 |

---

# 23. Phase 3 概要 ── 高度な復旧

| 障害 | Phase 2 までの挙動 | Phase 3 で追加 |
| --- | --- | --- |
| サーバー側 WAV ファイルの欠損（ディスク障害・誤削除） | finalize 検証で `save_status='missing'`、STT は `INVALID_AUDIO` | ブラウザ IndexedDB に Blob が残っていれば（Phase 1 §26 の 24 時間保持内）、`GET /chunks` の `missing` を見て自動再送する「逆同期」 |
| `minutes.sqlite` の破損 | 起動失敗 | 起動時に `PRAGMA integrity_check`。失敗時は `{dataDir}/backups/` の直近バックアップから復元。バックアップは `completed` 遷移ごとに `VACUUM INTO` で作成 |
| `audio_chunks` 行の欠損（ファイルはある） | 該当 Chunk が STT されない | `{dataDir}/recordings/` を走査し、`meeting.json` と WAV ヘッダから `audio_chunks` を再構築する `python -m minutes_local doctor --rebuild` |
| Phase 1 §29 の Blob 保持期間 | 既定 24 時間 | 逆同期の実績を見て延長・短縮を判断 |

---

# 24. Phase 3 概要 ── LAN 共有への拡張点

Phase 1 §3.1 で先送りした構成。Phase 2 の設計はこれを妨げない形にしてある。

| 項目 | Phase 2 での準備 | Phase 3 での変更 |
| --- | --- | --- |
| bind | `127.0.0.1` 固定 | `--bind 0.0.0.0` を明示指定時のみ許可。TLS 必須（自己署名証明書を `doctor` が生成） |
| 認証 | 単一トークン | ユーザー別トークン + `meetings.local_user_id` の実値化。RLS 相当は API 層で `local_user_id` フィルタ |
| ファイルパス | `recordings/{meetingId}/` | `recordings/{userId}/{meetingId}/`（Phase 1 §13） |
| GPU 競合 | 単一利用者のジョブ直列化（§5.2） | 複数利用者のジョブを同じ `processing_jobs` で `priority` + `created_at` 順に直列化。利用者間の公平性は Phase 3 で設計 |
| プロセス | 単一プロセス | §5.1 案 B（API とワーカー分離）。GPU マシンだけワーカーにする |
| CSP | `connect-src 127.0.0.1` | 配信元ホストを `'self'` で吸収（サーバーがアプリを配信する構成なら変更不要） |

---

# 25. Invariant 1〜10 の担保箇所（Phase 2）

Phase 1 §27 で「Phase 1 対象外」だった 2, 4, 5, 6 が Phase 2 で実体を持つ。

| Invariant | 内容 | Phase 2 での担保箇所 |
| --- | --- | --- |
| 1 | Live STT failure ≠ Recording failure | Phase 3（§20）。Phase 2 に Live STT はない。録音経路（Phase 1）はサーバーのジョブ状態を参照しない |
| 2 | AI failure ≠ Transcript loss | §12.5（検証失敗は `rejected` / `failed` で、`transcript_segments` に触れない）、§9.6（`summarizing → failed` でも `transcribed` の transcript は残る）、§15（`llm/` は `repo_segments` に書き込まない） |
| 3 | STT failure ≠ Recording loss | §10.1（STT はファイルを読むだけ）、§9.4（`INVALID_AUDIO` は `save_status='missing'` を記録するだけで削除しない）、§23（逆同期） |
| 4 | Queue failure ≠ Job metadata loss | §9（Queue が存在せず `processing_jobs` が唯一の Job Store。プロセス再起動は Sweeper で回収） |
| 5 | Duplicate Queue delivery ≠ Duplicate transcript | §9.3（lease_owner 検証）、§10.5（`UNIQUE (chunk_id, segment_index)` + `INSERT OR IGNORE`）、§8.5（部分一意インデックスでジョブ自体も 1 つ） |
| 6 | AI regeneration ≠ Manual note overwrite | §19（`meeting_notes` は利用者所有、ジョブは書かない）、§12.7（再生成は新 version 追加）、§8.7（`revision` 楽観ロック） |
| 7 | VAD false negative ≠ Original audio loss | §13.1（`has_voice=0` は `skipped` であり削除ではない）、§13.2（手動 STT で救済可能） |
| 8 | Browser tab hidden ≠ timer-based recording failure | Phase 1 §27 のまま。Phase 2 のブラウザ側変更（§16）は `pcm-chunker` を増やすだけでタイマー依存を持ち込まない |
| 9 | Speaker source ≠ Speaker identity | §11.4（mic/system は経路として統合）、§12.5 段 4（AI に担当者を推定させない）、§21（話者 ID はラベル、名前は利用者が付ける） |
| 10 | Queue ≠ Source of Truth | §4 の Source of Truth 順序（WAV → segments → summary → notes）。`processing_jobs` は進行管理であり、消えても WAV から再生成できる（§23 `--rebuild`） |

---

# 26. Definition of Done 対応（v4.0 §118〜§120 の読み替え）

## 26.1 STT（v4.0 §118）

| v4.0 項目 | ローカル読み替え | 担保箇所 |
| --- | --- | --- |
| Groq 正常処理 | faster-whisper 正常処理 | §10 |
| 429 retry | GPU OOM retry + ダウングレード | §9.4、§7.3 |
| 500 retry | ワーカークラッシュ → Sweeper → 再 lease | §9.3 |
| invalid audio no-retry | `INVALID_AUDIO` non-retryable | §9.4 |
| URL 方式 / multipart fallback | 該当なし（ローカルファイル直読み） | — |
| duplicate job | 部分一意インデックス | §8.5 |
| duplicate segment | `UNIQUE (chunk_id, segment_index)` | §8.6、§10.5 |
| DLQ | `failed` + UI 再試行 | §9.4 |

## 26.2 Queue（v4.0 §119）

| v4.0 項目 | ローカル読み替え | 担保箇所 |
| --- | --- | --- |
| Queue 送信失敗 / DB pending / Sweeper 再送 | Queue 不在。ジョブ生成はトランザクション内 | §9.5 |
| Consumer crash | lease 期限切れ → Sweeper | §9.3 |
| retry / DLQ | §9.4 | — |
| 24h backlog 想定 | 該当なし（SQLite に retention なし）。代わりに「サーバー停止中に溜まったジョブが起動時に一斉に走らない」ことを `maxConcurrentStt` で担保 | §7.2 |
| Queue operation usage 監視 | `usage_metrics` で STT 秒数・所要時間・OOM 回数 | §8.8 |

## 26.3 AI（v4.0 §120）

| v4.0 項目 | ローカル読み替え | 担保箇所 |
| --- | --- | --- |
| Gemini 正常 | Ollama 正常 | §12.2 |
| Gemini 429 | Ollama OOM / 未起動（`PROVIDER_UNREACHABLE` 無期限 retry） | §9.4 |
| Gemini timeout | `TIMEOUT` retry | §12.2 |
| Structured Output | `format` JSON Schema + Schema Validation | §12.4〜§12.5 |
| sourceSegmentIds 検証 | 段 3 | §12.5 |
| hallucinated assignee 検出 | 段 4 | §12.5 |
| AI 再生成 | 新 version | §12.7 |
| Manual Notes 保護 | §19 | — |

## 26.4 Phase 2 固有の追加項目

| 項目 | 検証方法 |
| --- | --- |
| System Audio 取得不可でも録音継続 | 共有ダイアログをキャンセルして 60 分録音 |
| Mic/System 同期誤差 | 同一音源を両系統に入れて P95/P99 を計測（v4.0 §123） |
| モデル未配置で起動・録音・finalize が成功 | `{dataDir}/models/` を空にして実行 |
| Ollama 停止中に transcript まで完了 | Ollama を止めて finalize。`transcribed` で止まり、起動後に `completed` |
| STT 中のプロセス kill → 再起動で再開 | `kill -9` 後に `pending` に戻ること |
| 外部通信ゼロ | サーバー側で `strace` / `lsof -i` を取り、`127.0.0.1` 以外の接続がないこと（モデルダウンロード操作時を除く） |
| Hallucination 除外 | `sourceSegmentIds` に偽 ID を含む LLM 応答をモックし、`rejected` に入ること |

---

# 27. 容量・性能見積もり

数値は断定しない（§6）。見積もり式と実測項目を示す。

| 項目 | 見積もり式・目安 | 実測で置き換える指標 |
| --- | --- | --- |
| STT 所要時間（1 時間会議、Mic のみ） | `60 min × (1 − skip率) × RTF`。RTF（実時間比）は `gpu_large` + large-v3 で 0.05〜0.1、`gpu_small` + small で 0.1〜0.3、`cpu_only` + base で 0.3〜1.0 程度が一般に報告される範囲 | `usage_metrics(stt_duration_ms) / stt_seconds` をモデル・区分別に集計 |
| STT 所要時間（Mic + System） | 上記 × 2（VAD スキップで削減） | 同上 |
| 要約所要時間 | transcript トークン数 / 生成速度 + Map-Reduce の窓数 × 出力トークン | `usage_metrics(llm_duration_ms)` |
| VRAM | §7.2 の表。STT（ワーカーの本数分）+ LLM 同時実行時は合算 | OOM 回数 |
| ディスク（録音） | Phase 1 §26 と同じ。1 時間 Mic+System 約 220 MiB | — |
| ディスク（モデル） | whisper large-v3 約 3 GB、medium 約 1.5 GB、small 約 0.5 GB、LLM 7B q4 約 4.5 GB、Silero 約 2 MB | — |
| SQLite | `transcript_segments` 1 時間会議で約 1,000〜3,000 行、数 MB | — |
| リサンプラ -40dB 基準（Phase 1 §3.3） | — | 同一会議を 48kHz 原音 → 16kHz の 2 経路（本リサンプラ / 参照実装 libsamplerate）で STT にかけ、WER 差が有意でないことを確認 |

---

# 28. 未解決事項と持ち越し

| 事項 | 持ち越し先 | 理由 |
| --- | --- | --- |
| Merger のしきい値（重なり率 0.5、類似度 0.8）の妥当性 | Phase 2 実装後の実測 | STT のセグメント境界の癖に依存（§6） |
| Mic/System ドリフト補正アルゴリズム | Phase 3 | 実測データが必要（§16.3） |
| エコー（system → mic 混入）の除去 | Phase 3（話者分離と同時） | §11.4、§21 |
| Live STT の有効化条件（ハードウェア区分） | Phase 3 | 録音との CPU/GPU 競合の実測が必要（§20） |
| Apple Silicon での GPU 利用（faster-whisper は CPU） | 実装時に whisper.cpp（Metal）への Provider 切替を評価 | §7.2 |
| `assignee` / `deadline` 検証の日本語表現辞書 | Phase 2 実装時 | §12.5 段 4〜5 の「出現」判定の網羅性 |
| モデルダウンロードの allowlist ホスト | Phase 2 実装時 | 配布元の CDN ホストが変わりうる（§7.4） |
| `synchronous=NORMAL` で失う直近トランザクションの範囲 | 運用で確認 | §8.1 |
| Reduce 段での `sourceSegmentIds` 保持率 | 実測 | 軽量 LLM が Map 出力の ID を落とす可能性（§12.3） |
| LAN 共有時の利用者間公平性 | Phase 3 | §24 |

---

# 29. 実装順序（v4.0 §115 Step 3〜8 の読み替え）

| Step | 内容 | 完了判定 |
| --- | --- | --- |
| 2-a | §8 DDL + `db/migrate` + Phase 1 §12 のサーバー実装（Phase 1 の `minutes_local/phase1.py` を本実装に置き換える。手順は詳細設計サーバー側 §1.2） | Phase 1 のサーバーテスト 12 件の内容を引き継いだテスト（詳細設計サーバー側 §23.3.1）と、Phase 1 のブラウザ側テストが通る。検証規則・CORS・トークン再生成を Phase 1 の実装から緩めない |
| 2-b | §7 HW 検出 + `/v1/health` v2 + `/v1/models` | `doctor` が区分とモデル候補を表示 |
| 2-c | §9 JobRunner + Sweeper + `vad_chunk`（§13） | finalize で全 Chunk に `has_voice` が付く。`kill -9` 後に再開 |
| 2-d | §10 `transcribe_chunk` + §14 `GET /transcript` + SSE | 1 時間会議の transcript が UI に出る。OOM ダウングレードを疑似的に検証 |
| 2-e | §11 Merger | Overlap 重複が `dup_of` で除外される。決定性テスト |
| 2-f | §12 要約 + 検証 + `rejected` UI | 偽 ID モックで `rejected` に入る。Ollama 停止で `transcribed` 止まり |
| 2-g | §19 BlockNote + notes API | 楽観ロック `409` |
| 2-h | §16 System Audio + ドリフト計測 | Mic-only フォールバック。P95/P99 表示 |
| 2-i | 耐久試験 | 2 時間会議（Mic + System）で finalize → completed。外部通信ゼロ確認 |

---

*本書は基本設計であり、§10〜§13 のアルゴリズムと §12.5 の検証規則は実装時に詳細設計（Phase 1 と同粒度のコード・テスト）へ展開する。v4.0 の「理論上動くことを Definition of Done にしない」方針を継承し、§26.4 と Step 2-i を通過したものだけを Phase 2 完了として認定する。*
