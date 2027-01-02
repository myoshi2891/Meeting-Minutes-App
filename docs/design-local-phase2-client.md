# 議事録Webアプリケーション Phase 2 詳細設計書 ── ブラウザ側（TypeScript）

**対象:** Phase 1 詳細設計書（`docs/design-local-phase1.md`）のブラウザ側コードを前提に、Phase 2 で追加・変更するファイルの実装コードとテストコード。
**上位文書:** Phase 2 基本設計書（`docs/design-local-phase2.md`）§14・§16〜§19。
**対となる文書:** Phase 2 詳細設計書 ── サーバー側（`docs/design-local-phase2-server.md`）。API 契約はそちらの §21 と 1 対 1。
**配置:** `docs/design-local-phase2-client.md`（2026-11-12 にリポジトリ直下から `docs/` 配下へ移行）。
**制約:** ブラウザ標準 API（`MediaStream` / `AudioContext` / `AudioWorklet` / `IndexedDB` / `fetch` / `EventSource`）と TypeScript のみ。UI フレームワークは本書で選定せず、状態モデル（§11）をフレームワーク非依存の reducer として定義する。
**検証状態:** 本書の全 `typescript` コードブロック（20 ファイル）を Phase 1 の現行ソースへ上書き・追加した状態で、`tsc --noEmit`（strict）と Vitest 32 ファイル 722 件が全件通過することを確認している（2026-12-28）。詳細と再現手順は §1.2。**アプリへの組み込み（`app.ts`・`main.ts`）のコードは本書に含まない**（§15）。

---

# 1. 目的と範囲、Phase 1 ファイルの変更一覧

Phase 2 のブラウザ側の責務は次の 3 つである。

1. System Audio を 2 系統目の `pcm-chunker` として録音し、Mic と同じ経路で保存する（基本設計 §16）
2. サーバーの処理結果（transcript / summary / jobs）を SSE と型付き fetch で受け取り、UI 状態に反映する（基本設計 §14・§18）
3. 利用者所有の手動ノートを、サーバー未起動時も失わずに保存する（基本設計 §19）

## 1.1 Phase 1 ファイルの変更一覧（基本設計 §17 の確定版）

| ファイル | 種別 | 内容 | 本書 |
| --- | --- | --- | --- |
| `src/types/recording.ts` | 変更（追加のみ） | `DegradedReason` に 2 値追加、`ChunkTimingMetadata.frameClockDriftMs?` 追加 | §2 |
| `src/recording/recording-controller.ts` | 変更 | `source` をコンストラクタ引数化。`start()` に会議登録の有無を渡す。`frameClockDriftMs` をメタデータに載せる | §4 |
| `src/recording/finalizer.ts` | 変更 | mic / system の両方を検証し、`expectedChunkCounts.system` に実数を入れる | §7 |
| `src/api/contracts.ts` | 変更なし | Phase 1 §12 の契約は不変 | — |
| `src/api/contracts-phase2.ts` | 新規 | 基本設計 §7.1・§14 の型 | §3 |
| `src/api/contracts-summary.ts` | 新規 | 基本設計 §12.4 の型 | §3 |
| `src/recording/system-audio.ts` | 新規 | `getDisplayMedia` と track 監視 | §5 |
| `src/recording/multi-source-recorder.ts` | 新規 | 2 Controller の束ねとドリフト差の計測 | §6 |
| `src/api/events.ts` | 新規 | SSE クライアント（`fetch` + `ReadableStream` で Bearer 認証。`EventSource` は使わない） | §8 |
| `src/api/phase2-client.ts` | 新規 | 型付き fetch | §9 |
| `src/notes/notes-store.ts` | 新規 | ノートの Autosave | §10 |
| `src/notes/idb-draft-store.ts` | 新規 | 下書きの保存先（`settings` ストア。比べてから書く） | §10.1 |
| `src/ui/state.ts` | 新規 | UI 状態 reducer | §11 |
| `src/worklet/pcm-chunker.worklet.ts`、`src/audio/wav.ts`、`src/storage/idb.ts`、`src/api/local-saver.ts`、`src/api/meeting-registrar.ts`、`src/recording/local-save-scheduler.ts`、`src/api/backend-health-monitor.ts` | 変更なし | Phase 1 の会議登録を Mic/System の双方で共用 | — |

変更禁止の根拠は基本設計 §2（WAV 生成・IndexedDB スキーマ・Phase 1 API 契約の不変）である。`src/storage/idb.ts` の `DB_VERSION` は 1 のままとする。

上の表は「単体でテストできる部品」の一覧である。部品をアプリに組み込む作業（`src/app/app.ts`・`src/main.ts`・`index.html`・`src/ui/recording-view.ts` の変更）は §15 にまとめる。§15 には、実装着手前に利用者の判断が要る未決事項（画面の描画方式とノートのエディタ）がある。

## 1.2 検証状態

本書の `// src/...` と `// test/...` のコードブロックを Phase 1 の現行ソース（2026-12-28 時点）へ上書き・追加した状態で、`npm run typecheck` が通り、Vitest 32 ファイル 722 件が全件通過することを確認している（Phase 1 の 24 ファイルを含む。Phase 1 側の変更は §7 に記した `test/app.test.ts` の 1 か所）。確認の手順は `scripts/verify-design-docs.sh`。実ブラウザ（`getDisplayMedia`・SSE の実接続）では実行していない。

Phase 1 のファイルを全文で載せているブロック（`recording-controller.ts`・`finalizer.ts`・`types/recording.ts`）は、**Phase 1 の現行ソースに Phase 2 の差分を当てたもの**である。Phase 1 側を直したら、同じ修正を本書のブロックにも当てて上の検証をやり直す（CLAUDE.md ルール 3）。

---

# 2. `src/types/recording.ts` の差分

Phase 1 §7 のファイル全体のうち、変更は 2 箇所である。抽出可能なように全文を再掲し、変更箇所に `// Phase 2:` コメントを付す。

```typescript
// src/types/recording.ts
// Phase 1 の型定義一式に Phase 2 の追加を加えたもの。変更箇所は「Phase 2:」コメントの 2 行のみ。

export interface AudioPipelineConfig {
  readonly targetSampleRate: 16000;
  readonly channels: 1;
  readonly bitDepth: 16;
  readonly chunkDurationMs: 30000;
  readonly samplesPerChunk: 480000;
}

export const AUDIO_PIPELINE_CONFIG: AudioPipelineConfig = {
  targetSampleRate: 16000,
  channels: 1,
  bitDepth: 16,
  chunkDurationMs: 30000,
  samplesPerChunk: 480000,
};

export interface SessionClock {
  readonly sessionStartEpochMs: number;
  readonly performanceTimeOrigin: number;
  readonly sessionStartPerformanceMs: number;
  readonly audioContextStartTime: number;
  readonly nativeSampleRate: number;
  audioFrameCount: number;
}

export type AudioSource = "mic" | "system";

export interface ChunkTimingMetadata {
  readonly meetingId: string;
  readonly source: AudioSource;
  readonly sequenceNo: number;
  readonly startFrame: number;
  readonly endFrame: number;
  readonly startOffsetMs: number;
  readonly endOffsetMs: number;
  readonly wallClockStartEpochMs: number;
  readonly sampleRate: 16000;
  readonly channels: 1;
  readonly durationMs: number;
  readonly sampleCount: number;
  readonly vadScore: number;
  readonly hasVoice: boolean;
  readonly sha256: string;
  readonly sizeBytes: number;
  /** Phase 2: Chunk 生成時点の音声時計と performance 時計の差（基本設計 §16.3）。Phase 1 サーバーは無視する。 */
  readonly frameClockDriftMs?: number;
}

export interface VADConfig {
  readonly threshold: number;
  readonly minSpeechMs: number;
  readonly hangoverMs: number;
  readonly floorDbfs: number;
}

export const DEFAULT_VAD_CONFIG: VADConfig = {
  threshold: 0.15,
  minSpeechMs: 200,
  hangoverMs: 300,
  floorDbfs: -60,
};

export interface VADResult {
  readonly score: number;
  readonly hasVoice: boolean;
  readonly voicedSamples: number;
}

export interface RecordingHealth {
  lastAudioFrameAt: number;
  lastChunkAt: number;
  lastSuccessfulLocalSaveAt: number;
  lastBackendHealthCheckAt: number;
  frameClockDriftMs: number;
  storagePersisted: boolean | null;
  storageUsageRatio: number | null;
  pendingChunkCount: number;
  audioContextState: AudioContextState;
  degradedReasons: ReadonlyArray<DegradedReason>;
}

export type DegradedReason =
  | "AUDIO_CONTEXT_SUSPENDED"
  | "AUDIO_CONTEXT_CLOSED"
  | "NO_AUDIO_FRAMES"
  | "BACKEND_UNREACHABLE"
  | "BACKEND_DEGRADED"
  | "BACKEND_UNAUTHORIZED"
  | "IDB_QUOTA_WARNING"
  | "IDB_QUOTA_EXHAUSTED"
  | "IDB_WRITE_FAILED"
  | "STORAGE_NOT_PERSISTED"
  | "MIC_TRACK_ENDED"
  /** Phase 2: System Audio 系統の終了・取得不可。録音（Mic）は継続する。 */
  | "SYSTEM_TRACK_ENDED"
  | "SYSTEM_UNAVAILABLE";

export type LocalSaveStatus =
  | "GENERATED"
  | "IDB_STORED"
  | "LOCAL_SAVE_PENDING"
  | "SAVING"
  | "SAVED"
  | "DB_REGISTERED"
  | "LOCAL_SAVE_FAILED"
  | "RETRYING"
  | "BACKEND_UNAVAILABLE";

export type SavedVia = "api" | "fsa";

export interface LocalSaveState {
  status: LocalSaveStatus;
  savedVia: SavedVia | null;
  attempts: number;
  nextRetryAt: number | null;
  lastError: LocalSaveError | null;
  serverPath: string | null;
  updatedAt: number;
}

export interface LocalSaveError {
  readonly kind: LocalSaveErrorKind;
  readonly message: string;
  readonly httpStatus: number | null;
  readonly at: number;
}

export type LocalSaveErrorKind =
  | "NETWORK"
  | "TIMEOUT"
  | "UNAUTHORIZED"
  | "CONFLICT"
  | "HASH_MISMATCH"
  | "SERVER"
  | "STORAGE_FULL"
  | "VALIDATION"
  | "UNKNOWN";

export type LocalBackendStatus = "UNKNOWN" | "HEALTHY" | "DEGRADED" | "UNREACHABLE";

export interface LocalBackendHealth {
  status: LocalBackendStatus;
  lastCheckedAt: number;
  lastHealthyAt: number | null;
  latencyMs: number | null;
  consecutiveFailures: number;
  capabilities: LocalBackendCapabilities | null;
  unauthorized: boolean;
}

export interface LocalBackendCapabilities {
  readonly service: "minutes-local";
  readonly version: string;
  readonly dataDir: string;
  readonly freeDiskBytes: number;
  readonly gpu: { readonly available: boolean; readonly name: string | null; readonly vramBytes: number | null };
  readonly cpuCores: number;
  readonly totalMemoryBytes: number;
  readonly sttModel: string | null;
  readonly llmModel: string | null;
  readonly maxConcurrentStt: number;
}

export interface LocalStorageQuota {
  readonly usageBytes: number;
  readonly quotaBytes: number;
  readonly ratio: number;
  readonly checkedAt: number;
}

export type MeetingStatus = "created" | "recording" | "stop_requested" | "finalizing" | "finalized" | "abandoned";

export type RecordingStopReason = "manual" | "mic_ended";

export interface MeetingRecord {
  readonly meetingId: string;
  title: string;
  status: MeetingStatus;
  readonly sessionClock: SessionClock;
  readonly consentConfirmedAt: number;
  createdAt: number;
  updatedAt: number;
  endedAt: number | null;
  stopReason?: RecordingStopReason;
  stopDetectedAtEpochMs?: number;
  finalChunkCount: number | null;
}

export interface AudioChunkRecord {
  readonly chunkKey: string;
  readonly meta: ChunkTimingMetadata;
  save: LocalSaveState;
  wav: Blob | null;
  readonly createdAt: number;
}

export type WorkletCommand =
  | { readonly type: "configure"; readonly vad: VADConfig }
  | { readonly type: "start" }
  /** requestId は flushed で同じ値が返る（Phase 1 §7）。 */
  | { readonly type: "flush"; readonly requestId: number }
  | { readonly type: "stop"; readonly requestId: number };

export type WorkletEvent =
  | { readonly type: "ready"; readonly nativeSampleRate: number; readonly renderQuantum: number }
  | {
      readonly type: "chunk";
      readonly pcm: ArrayBuffer;
      readonly sampleCount: number;
      readonly startFrame: number;
      readonly endFrame: number;
      readonly vad: VADResult;
      readonly partial: boolean;
    }
  | { readonly type: "heartbeat"; readonly audioFrameCount: number; readonly currentTime: number }
  | { readonly type: "flushed"; readonly requestId: number; readonly audioFrameCount: number };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isVADResult(value: unknown): value is VADResult {
  return (
    isRecord(value) &&
    typeof value.score === "number" &&
    typeof value.hasVoice === "boolean" &&
    typeof value.voicedSamples === "number"
  );
}

/** type だけでなく各バリアントの必須フィールドまで確かめる。欠けたイベントを通すと handler 側で例外になる。 */
export function isWorkletEvent(value: unknown): value is WorkletEvent {
  if (!isRecord(value)) return false;
  switch (value.type) {
    case "ready":
      return typeof value.nativeSampleRate === "number" && typeof value.renderQuantum === "number";
    case "chunk":
      return (
        value.pcm instanceof ArrayBuffer &&
        typeof value.sampleCount === "number" &&
        typeof value.startFrame === "number" &&
        typeof value.endFrame === "number" &&
        isVADResult(value.vad) &&
        typeof value.partial === "boolean"
      );
    case "heartbeat":
      return typeof value.audioFrameCount === "number" && typeof value.currentTime === "number";
    case "flushed":
      return typeof value.requestId === "number" && typeof value.audioFrameCount === "number";
    default:
      return false;
  }
}
```

---

# 3. Phase 2 契約型 `src/api/contracts-phase2.ts` / `src/api/contracts-summary.ts`

基本設計 §7.1・§12.4・§14 を統合した確定版。サーバー側 §21 のレスポンスと 1 対 1。

**型だけでなく、エンドポイントごとのデコーダ（`decodeMeetingDetail` など）をここに置く。** サーバー応答は外部入力なので、`Phase2Client`（§9）は成功応答を `as T` で通さず、必ずデコーダに通す（形が違えば `MALFORMED`）。デコーダは、会議に属する応答について `meetingId` が要求と一致することまで確かめる。応答の型を足す・変えるときは、デコーダと §12.4.1 のテスト（サーバーの実応答をフィクスチャにしている）を同じ作業の中で直す。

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
  /** 引用元セグメント本文からの逐語引用。サーバー側で位置と逐語一致を検証済み（v4.0 §66.2）。 */
  readonly quote: string;
  readonly evidenceSpan: EvidenceSpan;
}

export interface SummaryDecision {
  readonly text: string;
  readonly sourceSegmentIds: ReadonlyArray<string>;
  readonly quote: string;
  readonly evidenceSpan: EvidenceSpan;
}

export interface MeetingSummaryDraft {
  readonly summary: string;
  readonly topics: ReadonlyArray<SummaryTopic>;
  readonly decisions: ReadonlyArray<SummaryDecision>;
  readonly actionItems: ReadonlyArray<SummaryActionItem>;
}

export type RejectionReason =
  | "SEGMENT_ID_NOT_FOUND"
  | "SEGMENT_ID_EMPTY"
  | "ASSIGNEE_NOT_IN_TRANSCRIPT"
  | "DEADLINE_NOT_IN_TRANSCRIPT"
  | "DUPLICATE"
  | "QUOTE_NOT_VERBATIM"
  | "EVIDENCE_SPAN_MISMATCH"
  | "CLAIM_NOT_SUPPORTED";

export interface RejectedItem {
  readonly kind: "topic" | "decision" | "actionItem";
  readonly item: SummaryTopic | SummaryDecision | SummaryActionItem;
  readonly reasons: ReadonlyArray<RejectionReason>;
}

export interface MeetingSummary extends MeetingSummaryDraft {
  readonly rejected: ReadonlyArray<RejectedItem>;
  readonly modelName: string;
  readonly promptVersion: string;
  readonly transcriptVersion: number;
  readonly generatedAt: number;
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

export function isMeetingSummary(value: unknown): value is MeetingSummary {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  // 描画と reducer が .map / .filter / .length で触る配列は、すべて配列であることまで確かめる
  return typeof v.summary === "string" && typeof v.modelName === "string" && typeof v.transcriptVersion === "number"
    && Array.isArray(v.topics) && Array.isArray(v.decisions) && Array.isArray(v.actionItems)
    && Array.isArray(v.rejected) && Array.isArray(v.modelCaveats);
}
```

```typescript
// src/api/contracts-phase2.ts
import type { LocalBackendCapabilities } from "../types/recording";
import { isMeetingSummary, type MeetingSummary, type SummaryValidationReport } from "./contracts-summary";

export type HardwareTier = "gpu_large" | "gpu_medium" | "gpu_small" | "cpu_only";

export interface SttModelInfo {
  readonly name: string;
  readonly computeType: "float16" | "int8_float16" | "int8";
  readonly estimatedMemoryBytes: number;
  readonly installed: boolean;
}

export interface LlmModelInfo {
  readonly name: string;
  readonly parameterSizeB: number | null;
  readonly quantization: string | null;
  readonly estimatedMemoryBytes: number | null;
}

export interface LocalBackendCapabilitiesV2 extends LocalBackendCapabilities {
  readonly tier: HardwareTier;
  readonly availableSttModels: ReadonlyArray<SttModelInfo>;
  readonly availableLlmModels: ReadonlyArray<LlmModelInfo>;
  readonly ollamaReachable: boolean;
  readonly allowConcurrentSttAndLlm: boolean;
}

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
  /** ジョブを作った順の番号。作り直したジョブ（別の jobId）の番号は、消えた前のジョブより必ず大きい（時刻と違い、時計が戻っても逆転しない） */
  readonly creationSeq: number;
  /** 知らない種別もある（Phase 3 のサーバーはジョブ種別を増やす）。種別ごとに分けるときは isJobType で確かめる */
  readonly jobType: string;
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

export type SttStatus = "pending" | "queued" | "processing" | "completed" | "skipped" | "failed";

export interface MeetingDetailResponse {
  readonly meetingId: string;
  readonly title: string;
  readonly status: MeetingStatusV2;
  readonly chunkCounts: Readonly<Record<"mic" | "system", number>>;
  readonly sttStatusCounts: Readonly<Record<SttStatus, number>>;
  readonly transcriptVersion: number;
  readonly latestSummaryVersion: number | null;
  readonly sttModelUsed: string | null;
  readonly llmModelUsed: string | null;
  readonly syncDriftMs: { readonly p95: number; readonly p99: number } | null;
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
  readonly speakerId: string | null;
}

export interface TranscriptGap {
  readonly source: "mic" | "system";
  readonly startMs: number;
  readonly endMs: number;
}

export interface TranscriptResponse {
  readonly meetingId: string;
  readonly transcriptVersion: number;
  readonly segments: ReadonlyArray<TranscriptSegmentView>;
  readonly gaps: ReadonlyArray<TranscriptGap>;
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

/** モデル取得（POST /v1/models/download）の状態。サーバー側 §10.2 `ModelDownloads`。結果は GET /v1/models を取り直して見る */
export interface ModelDownload {
  readonly name: string;
  readonly status: "running" | "completed" | "failed";
  readonly error: string | null;
}

export interface ModelsResponse {
  readonly stt: ReadonlyArray<{ readonly name: string; readonly installed: boolean; readonly selected: boolean; readonly recommended: boolean }>;
  readonly llm: ReadonlyArray<{ readonly name: string; readonly selected: boolean; readonly recommended: boolean }>;
  readonly ollamaReachable: boolean;
  readonly downloads: ReadonlyArray<ModelDownload>;
}

export type MeetingEvent =
  | { readonly type: "job"; readonly job: JobSummary }
  /** 会議の今のジョブの全件。手元のジョブをこの一覧で置き換える（一覧に無い id は、STT の再実行などで作り直されて消えた） */
  | { readonly type: "jobs"; readonly jobs: ReadonlyArray<JobSummary> }
  | { readonly type: "meeting_status"; readonly status: MeetingStatusV2 }
  | { readonly type: "transcript_version"; readonly transcriptVersion: number }
  | { readonly type: "summary_version"; readonly version: number }
  | { readonly type: "progress"; readonly jobType: JobType; readonly done: number; readonly total: number };

const JOB_TYPES: ReadonlyArray<string> = ["vad_chunk", "transcribe_chunk", "merge_transcript", "synthesize_minutes"];

/** この画面が件数を分けて出す種別か。 */
export function isJobType(value: string): value is JobType {
  return JOB_TYPES.includes(value);
}

const MEETING_STATUSES: ReadonlyArray<string> = [
  "created", "recording", "finalizing", "finalized",
  "transcribing", "transcribed", "summarizing", "completed", "failed",
];

/**
 * 判別子だけでなく、その種別が必要とするフィールドまで検証する。
 * SSE は外部入力であり、type だけ見て通すと `{ type: "job" }` が reducer に届いて
 * applyEvent が `event.job.jobId` で落ちる。型述語は「検証済み」の宣言なので中身まで見る。
 */
export function isMeetingEvent(value: unknown): value is MeetingEvent {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  switch (v.type) {
    case "job":
      return typeof v.job === "object" && v.job !== null && typeof (v.job as { jobId?: unknown }).jobId === "string";
    case "jobs":
      return Array.isArray(v.jobs) && v.jobs.every(isJobSummary);
    case "meeting_status":
      return typeof v.status === "string" && MEETING_STATUSES.includes(v.status);
    case "transcript_version":
      return typeof v.transcriptVersion === "number";
    case "summary_version":
      return typeof v.version === "number";
    case "progress":
      return typeof v.jobType === "string" && JOB_TYPES.includes(v.jobType)
        && typeof v.done === "number" && typeof v.total === "number";
    default:
      return false;
  }
}

/**
 * エンドポイント別のデコーダ。Phase2Client.request() は成功応答を `as T` で通さず、必ずここを経由する（§9）。
 * サーバー応答は外部入力（CLAUDE.md「既知の落とし穴」）。形の違う応答を値として返すと、失敗が reducer や描画の
 * .map / .filter まで先送りされて TypeError になる。検証するのは後段が触るフィールドで、失敗は null（呼び出し側が MALFORMED）。
 * meetingId は「要求した会議のものであること」まで確かめる（会議の切り替え中に遅れて届いた前の会議の応答を通さない）。
 * jobType は列挙で絞らない（Phase 3 のサーバーはジョブ種別を増やす）。
 */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isForMeeting(value: Record<string, unknown>, expectedMeetingId: string): boolean {
  return typeof value.meetingId === "string" && value.meetingId === expectedMeetingId;
}

function isNullOr(value: unknown, type: "string" | "number"): boolean {
  return value === null || typeof value === type;
}

const JOB_STATUSES: ReadonlyArray<string> = ["pending", "leased", "processing", "retrying", "completed", "failed", "cancelled"];
const STT_STATUSES: ReadonlyArray<string> = ["pending", "queued", "processing", "completed", "skipped", "failed"];

function hasCounts(value: unknown, keys: ReadonlyArray<string>): boolean {
  return isRecord(value) && keys.every((k) => typeof value[k] === "number");
}

function isSource(value: unknown): value is "mic" | "system" {
  return value === "mic" || value === "system";
}

export function isJobSummary(value: unknown): value is JobSummary {
  if (!isRecord(value)) return false;
  return typeof value.jobId === "string" && typeof value.creationSeq === "number" && typeof value.jobType === "string"
    && typeof value.status === "string" && JOB_STATUSES.includes(value.status)
    && isNullOr(value.chunkId, "string") && typeof value.attempts === "number"
    && isNullOr(value.errorClass, "string") && isNullOr(value.lastError, "string") && isNullOr(value.modelName, "string")
    && isNullOr(value.durationMs, "number") && typeof value.updatedAt === "number";
}

function isTranscriptSegmentView(value: unknown): value is TranscriptSegmentView {
  if (!isRecord(value)) return false;
  return typeof value.id === "string" && isSource(value.source)
    && typeof value.startMs === "number" && typeof value.endMs === "number" && typeof value.text === "string"
    && isNullOr(value.confidence, "number") && isNullOr(value.language, "string")
    && typeof value.chunkSequenceNo === "number" && isNullOr(value.speakerId, "string");
}

function isTranscriptGap(value: unknown): value is TranscriptGap {
  return isRecord(value) && isSource(value.source) && typeof value.startMs === "number" && typeof value.endMs === "number";
}

export function decodeMeetingDetail(value: unknown, expectedMeetingId: string): MeetingDetailResponse | null {
  if (!isRecord(value) || !isForMeeting(value, expectedMeetingId)) return null;
  if (typeof value.title !== "string" || typeof value.status !== "string" || !MEETING_STATUSES.includes(value.status)) return null;
  if (!hasCounts(value.chunkCounts, ["mic", "system"]) || !hasCounts(value.sttStatusCounts, STT_STATUSES)) return null;
  if (typeof value.transcriptVersion !== "number" || !isNullOr(value.latestSummaryVersion, "number")) return null;
  if (!isNullOr(value.sttModelUsed, "string") || !isNullOr(value.llmModelUsed, "string")) return null;
  if (!(value.syncDriftMs === null || hasCounts(value.syncDriftMs, ["p95", "p99"]))) return null;
  return value as unknown as MeetingDetailResponse;
}

export function decodeTranscript(value: unknown, expectedMeetingId: string): TranscriptResponse | null {
  if (!isRecord(value) || !isForMeeting(value, expectedMeetingId) || typeof value.transcriptVersion !== "number") return null;
  if (!Array.isArray(value.segments) || !value.segments.every(isTranscriptSegmentView)) return null;
  if (!Array.isArray(value.gaps) || !value.gaps.every(isTranscriptGap)) return null;
  return value as unknown as TranscriptResponse;
}

export function decodeSummary(value: unknown, expectedMeetingId: string): SummaryResponse | null {
  if (!isRecord(value) || !isForMeeting(value, expectedMeetingId) || typeof value.version !== "number") return null;
  if (!isMeetingSummary(value.summary)) return null;
  const report = value.validation;
  if (!isRecord(report) || typeof report.schemaValid !== "boolean" || !Array.isArray(report.unresolvedSegmentIds)) return null;
  if (!hasCounts(report, ["schemaRetries", "mapWindows", "totalItems", "rejectedItems"])) return null;
  return value as unknown as SummaryResponse;
}

export function decodeJobList(value: unknown, expectedMeetingId: string): JobListResponse | null {
  if (!isRecord(value) || !isForMeeting(value, expectedMeetingId)) return null;
  if (!Array.isArray(value.jobs) || !value.jobs.every(isJobSummary) || !hasCounts(value.counts, JOB_STATUSES)) return null;
  return value as unknown as JobListResponse;
}

/** blocknoteJson は不透明な値（§10）。キーがあることだけを確かめる */
export function decodeNotes(value: unknown, expectedMeetingId: string): NotesResponse | null {
  if (!isRecord(value) || !isForMeeting(value, expectedMeetingId) || !("blocknoteJson" in value)) return null;
  if (typeof value.revision !== "number" || !isNullOr(value.lastAppliedSummaryVersion, "number")) return null;
  return value as unknown as NotesResponse;
}

function isModelDownload(value: unknown): value is ModelDownload {
  return isRecord(value) && typeof value.name === "string" && isNullOr(value.error, "string")
    && (value.status === "running" || value.status === "completed" || value.status === "failed");
}

/** downloads は後から足したフィールド。ない応答は空の一覧として読む */
export function decodeModels(value: unknown): ModelsResponse | null {
  if (!isRecord(value) || typeof value.ollamaReachable !== "boolean") return null;
  const flags = (item: unknown, keys: ReadonlyArray<string>): boolean =>
    isRecord(item) && typeof item.name === "string" && keys.every((k) => typeof item[k] === "boolean");
  if (!Array.isArray(value.stt) || !value.stt.every((m) => flags(m, ["installed", "selected", "recommended"]))) return null;
  if (!Array.isArray(value.llm) || !value.llm.every((m) => flags(m, ["selected", "recommended"]))) return null;
  const downloads = value.downloads === undefined ? [] : value.downloads;
  if (!Array.isArray(downloads) || !downloads.every(isModelDownload)) return null;
  return { ...(value as unknown as ModelsResponse), downloads };
}

export function decodeJobRetry(value: unknown): { jobId: string; status: string } | null {
  if (!isRecord(value) || typeof value.jobId !== "string" || typeof value.status !== "string") return null;
  return { jobId: value.jobId, status: value.status };
}

export function decodeExcluded(value: unknown): { excluded: number } | null {
  return isRecord(value) && typeof value.excluded === "number" ? { excluded: value.excluded } : null;
}

export function decodeJobId(value: unknown): { jobId: string | null } | null {
  if (!isRecord(value) || !(typeof value.jobId === "string" || value.jobId === null)) return null;
  return { jobId: value.jobId };
}

export function decodeJobsCreated(value: unknown): { jobsCreated: number } | null {
  return isRecord(value) && typeof value.jobsCreated === "number" ? { jobsCreated: value.jobsCreated } : null;
}

export function decodeUpdated(value: unknown): { updated: string[] } | null {
  if (!isRecord(value) || !Array.isArray(value.updated)) return null;
  const updated = value.updated.filter((k): k is string => typeof k === "string");
  return updated.length === value.updated.length ? { updated } : null;
}

/**
 * サーバー側 §13.2：JobRunner が publish する job は snake_case の DB 行なので、ここで camelCase に変換する。
 * REST の応答（decodeJobList）と同じ isJobSummary で検査し、形の違う行は null にする。値は既定値で補わずに検査へ渡す
 * （補うと検査を通り、壊れた行が今の行を上書きする）。値の無い列をサーバーは null で送るので、列が無い行も壊れた行として扱う。
 * ?? で選ぶと null の列を「無い」とみなし、欠けた列（undefined）と区別できない
 */
export function jobFromServerRow(row: Record<string, unknown>): JobSummary | null {
  const column = (snake: string, camel: string): unknown => (row[snake] !== undefined ? row[snake] : row[camel]);
  const job = {
    jobId: column("id", "jobId"),
    creationSeq: column("creation_seq", "creationSeq"),
    jobType: column("job_type", "jobType"),
    status: row.status,
    chunkId: column("chunk_id", "chunkId"),
    attempts: row.attempts,
    errorClass: column("error_class", "errorClass"),
    lastError: column("last_error", "lastError"),
    modelName: column("model_name", "modelName"),
    durationMs: column("duration_ms", "durationMs"),
    updatedAt: column("updated_at", "updatedAt"),
  };
  return isJobSummary(job) ? job : null;
}
```

サーバー側 §13.2 の `JobRunner._publish_job` は `job.model_dump()`（snake_case）をそのまま publish し（全件を流す `jobs` イベントの各行も同じ形。サーバー §21.4 `jobs_event`）、REST の `GET /jobs` は `job_view`（camelCase）を返す。この不一致は SSE クライアント（§8）が `jobFromServerRow` で吸収する（変換した行は REST と同じ `isJobSummary` で検査し、形の違う行は捨てる。サーバーは値の無い列を `null` で送るので、列が無い行も形の違う行として捨てる。全件の `jobs` に 1 行でも混ざれば、一覧ごと捨てる。Phase 3 の `events.ts` も同じ関数を使う）。サーバー側で統一する方が望ましいが、Phase 1 API 契約と同様に「追加のみ」の原則を守るため、ブラウザ側の変換で対応する（**基本設計 §14 からの補足**）。

---

# 4. `src/recording/recording-controller.ts` の変更

変更点は 4 つ。(1) `source` をコンストラクタ引数に、(2) `start()` に `registerMeeting` を追加（System 側は会議レコードを作らない）、(3) `start()` に `timelineOriginEpochMs` を追加し、`startOffsetMs` / `endOffsetMs` を会議タイムライン（Mic の `sessionStartEpochMs`）基準へ正規化する（基本設計 §16.2）、(4) `frameClockDriftMs` をメタデータに載せる。それ以外は Phase 1 §15 と同一（`requestId` による `flushed` の対応付けとタイムアウト、書き込み失敗時のメモリ待機、`drainMemoryBacklog()` のサーバーへの直接送信、`exportMemoryBacklog()` による WAV の書き出し、確定を中止した会議の `discardMemoryBacklog()`（drain と直列、録音中は拒否。App の `SessionController` が使う）、`start()` の準備中は drain・破棄が空で終わってもロックを解放しないこと、`stop_requested` の保存に失敗しても末尾を Chunk にしてから Worklet を切り離すこと、メモリ待機が残る間と Mic の最終保存に失敗したときは stop 後も会議ロックを保持し `takeMeetingLock()` で App へ渡すこと（最終保存の失敗で保持したロックは drain で空になっても解放せず、渡すまで同じインスタンスの `start()` を拒否する）を含む）。会議ロックは Mic の Controller だけが持つ。そこで Mic または System のどちらかのメモリ待機が残る間は、Mic の stop 後もロックを持ち続け、両方が空になってから解放する。Mic のメモリ待機だけを見ると、Mic が空で System に末尾が残るときに Mic の `stop()` がロックを手放し、別タブの Barrier が System の末尾を数えられないまま確定しうるためである。配線は次のとおり。

1. Mic の Controller にだけ `otherSourceBacklogCount: () => systemController.memoryBacklogCount` を渡す。Mic の `stop()` の最後と、`drainMemoryBacklog()`・`discardMemoryBacklog()` が空にしたときの解放は、自身のメモリ待機に加えてこの値も 0 のときだけロックを解放する。
2. 停止は `DualRecorder.stop()`（§6）のとおり System を先に止め、完了してから Mic を止める。System の末尾 Chunk がメモリ待機に入るか確定した後で、Mic がロックを手放すか決めるためである。System の停止が失敗しても Mic は止めて停止理由を永続化し、その後で System の失敗を投げる。Mic の停止も失敗したときは、Mic の失敗を先頭（停止状態の復旧に使う主たる失敗）、System の失敗を 2 番目にした `AggregateError` で両方を投げる。録音中に `dropSystem()` で System だけ止めた場合も、App はその System Controller を保持し続け、`otherSourceBacklogCount` と合計件数に数える（null にした後もメモリ待機は残りうる）。
3. App は Mic の `stop()` の直後に `takeMeetingLock()` でロックを受け取り（Phase 1 §31 の `heldLocks`）、`memoryBacklogCount(meetingId)` と `releaseHeldLockIfDrained()` は Mic と System の件数の合計で判定する。合計が 0 になるまでロックを解放しない。
4. 確定中止後の破棄（`App.discardMemoryBacklog()`、Phase 1 §31）は Mic と System の両方の Controller で `discardMemoryBacklog()` を呼ぶ。ロックは 3. で App が受け取っているので、両方を空にした後の `releaseHeldLockIfDrained()`（合計 0 で解放）で手放す。Controller 側の解放判定も `otherSourceBacklogCount` を数えるので、片方だけ空にしてもロックは外れない。
5. System 側の drain も Mic 側と同じく App の drain 関数で包む。空になったら `releaseHeldLockIfDrained()` を呼び、確定の再試行（`onChunkSaved`）を起こす。サーバー復帰時（`onBackendAvailable`）は Mic と System の両方を drain してから確定を再試行する。Finalizer の `unpersistedChunkCount` も両方の合計を渡す（§7）。`retryFinalize()` が Barrier の前に行う drain（サーバーが使えなければ IDB への書き戻しだけ。送信中のトークン変更で送れなければ drain を終えてから送り直す。Phase 1 §31）も、Mic と System の両方を対象にする。共有の IDB 保存警告を外す判定（`otherMeetingsBacklogCount`）には、他の会議に加えて同じ会議のもう一方の source の Controller も数える。Phase 1 で追加した `onMeetingCreated` は Mic 側で維持し、IDB 障害時の直接送信用の会議情報を保持する。System 側は既存の Mic 会議を使う。

`stop()` の最後の会議レコード保存だけは Phase 1 と形が違う。Phase 1 は Controller が会議レコードを保持し、その `sessionClock` が Controller の時計と同じオブジェクトなので、保存し直すだけで最終 `audioFrameCount` が残る。Phase 2 は `registerMeeting` のため会議レコードを IndexedDB から読み直すので、別オブジェクトになる。そこで Mic 側は、最終 Chunk の書き込み完了後に会議レコードを読み直し、Controller の `SessionClock` を写した新しいオブジェクトとして保存する。`sessionClock` は `readonly` なので、書き換えずに置き換える。最初の読み取り（`meetingStore.get`）に失敗した場合も書き込み失敗と同じく扱い、`requestFlush("stop")` で末尾を Chunk にしてから Worklet を切り離す。最後の保存では `status: "stop_requested"` と、未記録なら最初の停止理由・検出時刻も書く。最初の読み書きに失敗したまま会議が `recording` で残り、停止が完了したことにならないようにするためである。最後の読み取りがエラーなしで会議を見つけられなかった場合は、最初の読み書きが成功していても、最終の `audioFrameCount` と停止状態を書く先がないので `stop()` を reject する（読み書きの失敗は従来どおり `statusError` で扱い、会議の欠落とは区別する）。完了として返すと、App が最終の停止状態のないまま確定へ進むためである。System 側は会議レコードを持たないので何もしない。

```typescript
// src/recording/recording-controller.ts
import {
  AUDIO_PIPELINE_CONFIG,
  DEFAULT_VAD_CONFIG,
  isWorkletEvent,
  type AudioChunkRecord,
  type AudioSource,
  type ChunkTimingMetadata,
  type MeetingRecord,
  type RecordingHealth,
  type RecordingStopReason,
  type SessionClock,
  type WorkletCommand,
  type WorkletEvent,
} from "../types/recording";
import { computeFrameClockDriftMs, createSessionClock, frameToOffsetMs } from "./session-clock";
import { buildStandaloneWav } from "../audio/wav";
import { ChunkStore, MeetingStore, isQuotaExceeded, isValidStopDetectedAt } from "../storage/idb";
import { tryAcquireMeetingLock, type MeetingLockManager } from "./meeting-lock";
import type { SaveOutcome } from "../api/local-saver";

/** Chunk を保存 State Machine に投入する口。LocalSaveScheduler が構造的に満たす（テストでは差し替える）。Phase 1 §15 と同じ */
export interface ChunkEnqueuer {
  enqueue(chunkKey: string): Promise<void>;
}

/** IDB を経由せずサーバーへ Chunk を送る口。LocalSaver が構造的に満たす（Phase 1 §15 と同じ） */
export interface DirectChunkSaver {
  put(record: AudioChunkRecord): Promise<SaveOutcome>;
}

/** メモリ待機中の Chunk を利用者の手元へ書き出すためのファイル（Phase 1 §15 と同じ） */
export interface MemoryBacklogFile {
  readonly fileName: string;
  readonly wav: Blob;
  readonly meta: ChunkTimingMetadata;
}

export interface RecordingControllerDeps {
  readonly audioContext: AudioContext;
  readonly mediaStream: MediaStream;
  readonly chunkStore: ChunkStore;
  readonly meetingStore: MeetingStore;
  readonly scheduler: ChunkEnqueuer;
  readonly health: RecordingHealth;
  readonly workletModuleUrl: string;
  readonly onError: (error: Error) => void;
  /** mic の ended だけを上位へ通知する（Phase 1 T12-b）。system 終了では mic を止めない。 */
  readonly onMicEnded?: () => void;
  /** flush / stop の応答待ちタイムアウト用。既定は setTimeout（Phase 1 §15 と同じ） */
  readonly setTimer?: (fn: () => void, ms: number) => unknown;
  /** 録音中の会議ロック（本番は navigator.locks、Phase 1 §15 と同じ）。会議レコードを作る側（Mic）だけが取る */
  readonly locks: MeetingLockManager;
  /** IDB に書けない Chunk をサーバーへ直接送る（Phase 1 §15 と同じ）。省略時は直接送らない */
  readonly directSaver?: DirectChunkSaver;
  /** Phase 1: IDB 障害時の直接送信用に開始時の会議情報を保持する。Mic 側だけが通知する。 */
  readonly onMeetingCreated?: (meeting: MeetingRecord) => void;
  /** Mic 側だけに渡す System Controller の memoryBacklogCount。0 でない間は stop 後も会議ロックを解放しない（§4） */
  readonly otherSourceBacklogCount?: () => number;
  /** このタブの他の Controller（他の会議と、同じ会議のもう一方の source）のメモリ待機件数。0 になるまで共有の IDB 保存警告を外さない（Phase 1 §15） */
  readonly otherMeetingsBacklogCount?: () => number;
}

/** Worklet が flush / stop に応答しないときに待機を打ち切るまでの時間（Phase 1 §15 と同じ） */
const FLUSH_TIMEOUT_MS = 5_000;

export interface StartOptions {
  /** Phase 2: System 側は false。会議レコードは Mic 側が 1 回だけ作る。 */
  readonly registerMeeting?: boolean;
  /**
   * 会議タイムラインの原点（= Mic の sessionStartEpochMs）。基本設計 §16.2。
   * System 側は Mic の値を受け取り、start/end オフセットを Mic 基準へ揃える。
   * 未指定なら自身の sessionStartEpochMs を原点とする（Mic 側。Phase 1 と同じ値になる）。
   */
  readonly timelineOriginEpochMs?: number;
}

export function makeChunkKey(meetingId: string, source: AudioSource, sequenceNo: number): string {
  return `${meetingId}:${source}:${sequenceNo.toString().padStart(6, "0")}`;
}

/**
 * createMediaStreamSource が使う音声トラック（Phase 1 §15 と同じ）。Web Audio の仕様では、id をコード単位順に並べて最初のトラックだけを使う。
 * 監視するトラックをこれと揃える（別のトラックの終了を、録音中のトラックの切断と取り違えない）
 */
export function selectSourceTrack(mediaStream: Pick<MediaStream, "getAudioTracks">): MediaStreamTrack | undefined {
  let selected: MediaStreamTrack | undefined;
  for (const track of mediaStream.getAudioTracks()) {
    if (selected === undefined || track.id < selected.id) selected = track;
  }
  return selected;
}

export async function sha256Hex(data: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

export class RecordingController {
  private node: AudioWorkletNode | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private clock: SessionClock | null = null;
  private meetingId: string | null = null;
  private timelineOriginEpochMs = 0;
  private nextSequenceNo = 0;
  private readonly memoryBacklog: AudioChunkRecord[] = [];
  private chunkQueue: Promise<void> = Promise.resolve();
  /** requestId → flushed 待機（Phase 1 §15 と同じ） */
  private readonly flushWaiters = new Map<number, () => void>();
  private nextRequestId = 0;
  /** 会議ロックの解放。registerMeeting の start で取得し、stop の完了で解放する（Phase 1 §15 と同じ） */
  private releaseLock: (() => void) | null = null;
  /** Mic の stop の最終保存に失敗したか。drain で空になってもロックを解放せず、takeMeetingLock で渡すまで持つ（Phase 1 §15 と同じ） */
  private finalStopUnsaved = false;
  /** この録音で切断を処理済みか。health は録音をまたいで共有されるので、degradedReasons では判定しない（Phase 1 §15 と同じ） */
  private trackEndedHandled = false;
  /** drainMemoryBacklog の直列化 */
  private drainQueue: Promise<unknown> = Promise.resolve();
  /** 実行中の stop。重なった stop はこれを待ち、完了までは次の録音を始めない（Phase 1 §15 と同じ） */
  private stopping: Promise<void> | null = null;
  /** start の準備中か。node はまだ null なので、この間に drain・破棄が空で終わっても会議ロックを解放しない（Phase 1 §15 と同じ） */
  private starting = false;
  /** トラックの ended リスナーの解除用。stop で abort する（Phase 1 §15 と同じ） */
  private trackListeners: AbortController | null = null;

  constructor(private readonly deps: RecordingControllerDeps, readonly source: AudioSource = "mic") {}

  get sessionClock(): SessionClock | null {
    return this.clock;
  }

  get chunkCount(): number {
    return this.nextSequenceNo;
  }

  async start(meetingId: string, title: string, consentConfirmedAt: number, options: StartOptions = {}): Promise<void> {
    if (this.stopping !== null) throw new Error("previous recording is still stopping");
    // 前の録音のメモリ待機が残るうちは始めない（Phase 1 §15。保持中のロックの解放手段を上書きし、別会議の Chunk も混ざる）
    if (this.memoryBacklog.length > 0) throw new Error("memory backlog from the previous recording remains");
    // 最終保存の失敗で保持したロックも、呼び出し元が takeMeetingLock で受け取るまでは上書きしない（Phase 1 §15）
    if (this.releaseLock !== null) throw new Error("meeting lock from the previous recording is still held");
    if (options.registerMeeting !== false) {
      // recording を書く前にロックを取る（Phase 1 §15）。System 側は Mic のロックに乗る
      const release = await tryAcquireMeetingLock(this.deps.locks, meetingId);
      if (release === null) throw new Error(`meeting ${meetingId} is already being recorded`);
      this.releaseLock = release;
    }
    this.starting = true;
    try {
      await this.setUp(meetingId, title, consentConfirmedAt, options);
    } catch (error) {
      this.unlock();
      throw error;
    } finally {
      this.starting = false;
    }
  }

  private async setUp(meetingId: string, title: string, consentConfirmedAt: number, options: StartOptions): Promise<void> {
    const { audioContext, mediaStream, workletModuleUrl } = this.deps;
    try {
      await audioContext.audioWorklet.addModule(workletModuleUrl);
      this.clock = createSessionClock(audioContext);
      this.meetingId = meetingId;
      // 連番は会議ごと（Phase 1 §15 と同じ）。chunkCount も会議ごとの数になる
      this.nextSequenceNo = 0;
      // Mic は自身が原点。System は Mic の原点を受け取り、両 source の start_offset_ms を
      // 同じ基準に揃える（§11.4 の start_ms 順マージが成立する前提、基本設計 §16.2）。
      this.timelineOriginEpochMs = options.timelineOriginEpochMs ?? this.clock.sessionStartEpochMs;

      if (options.registerMeeting !== false) {
        const meeting: MeetingRecord = {
          meetingId,
          title,
          status: "recording",
          sessionClock: this.clock,
          consentConfirmedAt,
          createdAt: Date.now(),
          updatedAt: Date.now(),
          endedAt: null,
          finalChunkCount: null,
        };
        this.deps.onMeetingCreated?.(meeting);
        await this.deps.meetingStore.put(meeting);
      }
    } catch (error) {
      // recording はまだ保存されていないので会議は巻き戻さない。stop() は Worklet がないと何もしないため、
      // マイク／画面共有トラックだけここで止める（Phase 1 §15 と同じ）。ロックは start() の catch が解放する
      for (const track of mediaStream.getAudioTracks()) track.stop();
      this.meetingId = null;
      this.clock = null;
      throw error;
    }

    /** 録音に使うトラック。切断の監視はこのトラックだけにする（使っていないトラックの終了で録音を止めない） */
    let sourceTrack: MediaStreamTrack | undefined;
    try {
      const node = new AudioWorkletNode(audioContext, "pcm-chunker", {
        numberOfInputs: 1,
        numberOfOutputs: 0,
        channelCount: 1,
        channelCountMode: "explicit",
      });
      node.port.onmessage = (event: MessageEvent<unknown>) => {
        if (!isWorkletEvent(event.data)) return;
        this.handleWorkletEvent(event.data);
      };
      this.node = node;
      sourceTrack = selectSourceTrack(mediaStream);
      this.sourceNode = audioContext.createMediaStreamSource(mediaStream);
      this.sourceNode.connect(node);

      this.post({ type: "configure", vad: DEFAULT_VAD_CONFIG });
      this.post({ type: "start" });
    } catch (error) {
      await this.rollBackStart(meetingId, options);
      throw error;
    }

    this.trackEndedHandled = false;
    // 前の録音の切断を、この録音の不健全として表示しない（Phase 1 §15 と同じ）
    this.deps.health.degradedReasons = this.deps.health.degradedReasons.filter((r) => r !== this.endedReason);
    this.trackListeners = new AbortController();
    if (sourceTrack !== undefined) {
      sourceTrack.addEventListener("ended", () => this.handleTrackEnded(), { signal: this.trackListeners.signal });
      // 登録前に終了したトラックには ended が届かない（Phase 1 §15 と同じ）
      if (sourceTrack.readyState === "ended") this.handleTrackEnded();
    }
  }

  private get endedReason(): "MIC_TRACK_ENDED" | "SYSTEM_TRACK_ENDED" {
    return this.source === "mic" ? "MIC_TRACK_ENDED" : "SYSTEM_TRACK_ENDED";
  }

  /** トラックの切断を録音ごとに 1 回だけ処理する。 */
  private handleTrackEnded(): void {
    // stop 後（node === null）に届いた ended は次の録音の健全性判定を汚すため無視する（Phase 1 §15 と同じ）
    if (this.node === null || this.trackEndedHandled) return;
    this.trackEndedHandled = true;
    // SYSTEM_TRACK_ENDED は SystemCapture 側の addReason でも追加されるので重複させない
    if (!this.deps.health.degradedReasons.includes(this.endedReason)) {
      this.deps.health.degradedReasons = [...this.deps.health.degradedReasons, this.endedReason];
    }
    if (this.source === "mic") this.deps.onMicEnded?.();
  }

  /**
   * recording を保存した後の start 失敗を巻き戻す（Phase 1 §15 と同じ）。Worklet を切り離し、
   * このインスタンスが登録した会議だけを created に戻す。巻き戻しの保存失敗は onError に通知する。
   * stop() は Worklet がないと何もしないため、マイク／画面共有トラックもここで止める。
   */
  private async rollBackStart(meetingId: string, options: StartOptions): Promise<void> {
    this.sourceNode?.disconnect();
    this.sourceNode = null;
    if (this.node !== null) this.node.port.onmessage = null;
    this.node = null;
    for (const track of this.deps.mediaStream.getAudioTracks()) track.stop();
    this.meetingId = null;
    this.clock = null;
    if (options.registerMeeting === false) return;
    try {
      const meeting = await this.deps.meetingStore.get(meetingId);
      if (meeting !== undefined) await this.deps.meetingStore.put({ ...meeting, status: "created", updatedAt: Date.now() });
    } catch (rollbackError) {
      this.deps.onError(rollbackError instanceof Error ? rollbackError : new Error(String(rollbackError)));
    }
  }

  async flush(): Promise<void> {
    if (this.node === null) return;
    await this.requestFlush("flush");
    await this.chunkQueue;
  }

  /** 重なった呼び出しは実行中の停止を共有する（Phase 1 §15 と同じ） */
  stop(reason: RecordingStopReason = "manual", detectedAtEpochMs = Date.now()): Promise<void> {
    if (this.stopping !== null) return this.stopping;
    if (this.node === null || this.meetingId === null) return Promise.resolve();
    const run = this.stopOnce(reason, detectedAtEpochMs).finally(() => {
      this.stopping = null;
    });
    this.stopping = run;
    return run;
  }

  private async stopOnce(reason: RecordingStopReason, detectedAtEpochMs: number): Promise<void> {
    if (this.node === null || this.meetingId === null) return;
    let statusError: unknown = null;
    let finalSaved = false;
    /** 最終の読み取りがエラーなしで会議を見つけられなかった（最終の audioFrameCount と stop_requested を書く先がない） */
    let finalMissing = false;
    try {
      if (this.source === "mic") {
        // 読み取りに失敗しても下の requestFlush まで進み、末尾を Chunk にしてから Worklet を切り離す（書き込み失敗と同じ扱い）
        let meeting: MeetingRecord | undefined;
        try {
          meeting = await this.deps.meetingStore.get(this.meetingId);
        } catch (error) {
          statusError = error;
        }
        if (meeting !== undefined) {
          // サーバーが受け付けない検出時刻は記録せず、未観測として扱う（Phase 1 §15 と同じ）
          if (meeting.stopReason === undefined && isValidStopDetectedAt(detectedAtEpochMs)) {
            meeting.stopReason = reason;
            meeting.stopDetectedAtEpochMs = detectedAtEpochMs;
          }
          meeting.status = "stop_requested";
          // 保存に失敗しても Worklet を切り離す前に末尾を Chunk にする（Phase 1 §15 と同じ）
          try {
            await this.deps.meetingStore.put(meeting);
          } catch (error) {
            statusError = error;
          }
        }
      }
      await this.requestFlush("stop");
      await this.chunkQueue;
      if (this.source === "mic" && this.clock !== null) {
        // flush 後の最終 audioFrameCount を永続化する（Finalizer が totalAudioFrames として送る値、Phase 1 §15）。
        // 会議レコードは IDB から読み直した別オブジェクトなので、Controller の SessionClock を写して保存し直す
        const meeting = await this.deps.meetingStore.get(this.meetingId);
        if (meeting !== undefined) {
          // 最初の読み書きに失敗していても、ここで stop_requested と最初の停止理由を書く（recording のまま停止を完了させない）
          const firstStop = meeting.stopReason === undefined && isValidStopDetectedAt(detectedAtEpochMs) ? { stopReason: reason, stopDetectedAtEpochMs: detectedAtEpochMs } : {};
          await this.deps.meetingStore.put({ ...meeting, ...firstStop, status: "stop_requested", sessionClock: { ...this.clock }, updatedAt: Date.now() });
          finalSaved = true;
        } else finalMissing = true;
      }
      // 最終保存で stop_requested も書けていれば停止は完了。最初の失敗は通知だけにし、App を確定へ進める（Phase 1 §15）
      if (statusError !== null && finalSaved) this.deps.onError(statusError instanceof Error ? statusError : new Error(String(statusError)));
      else if (statusError !== null) throw statusError;
      // 最終の読み取りで会議がない。最初の保存が済んでいても最終の停止状態は保存できていないので、完了として App を確定へ進めない
      // （読み取り・書き込みの失敗は上の statusError で扱い、ここでは会議の欠落だけを判定する）
      else if (finalMissing) throw new Error(`meeting ${this.meetingId} not found; stop state not saved`);
    } finally {
      // 途中で reject してもマイク／画面共有トラックと Worklet を解放する（Phase 1 §15 と同じ）
      this.sourceNode?.disconnect();
      if (this.node !== null) this.node.port.onmessage = null;
      this.node = null;
      this.trackListeners?.abort();
      this.trackListeners = null;
      for (const track of this.deps.mediaStream.getAudioTracks()) track.stop();
      // メモリ待機が残るうちはロックを持ち続ける（Phase 1 §15。別タブの Barrier はこのタブのメモリ待機を数えられない）。System 側の分も数える
      // Mic の最終保存（最終の audioFrameCount）に失敗したときも、別タブが古い値で確定しないよう保持する（Phase 1 §15）
      this.finalStopUnsaved = this.source === "mic" && !finalSaved;
      if (this.memoryBacklog.length === 0 && (this.deps.otherSourceBacklogCount?.() ?? 0) === 0 && !this.finalStopUnsaved) this.unlock();
    }
  }

  /** stop 後もメモリ待機のために保持しているロックを呼び出し元へ渡す（Phase 1 §15 と同じ）。保持していなければ null */
  takeMeetingLock(): (() => void) | null {
    if (this.node !== null) return null;
    const release = this.releaseLock;
    this.releaseLock = null;
    this.finalStopUnsaved = false;
    return release;
  }

  private unlock(): void {
    this.releaseLock?.();
    this.releaseLock = null;
  }

  /** クォータ以外の失敗はサーバーへ直接送る。直接送信も失敗したら元の例外を投げ、メモリ待機に残す（Phase 1 §15 と同じ） */
  drainMemoryBacklog(): Promise<number> {
    // 並行させない。先頭を読んでから外すまでに別の drain が先頭を外すと、送っていない Chunk を外してしまう（Phase 1 §15 と同じ）
    const run = this.drainQueue.then(() => this.drainSerially());
    this.drainQueue = run.catch(() => undefined);
    return run;
  }

  private async drainSerially(): Promise<number> {
    let drained = 0;
    while (this.memoryBacklog.length > 0) {
      const record = this.memoryBacklog[0];
      try {
        await this.deps.chunkStore.putChunk(record);
      } catch (error) {
        // クォータ超過は空きを待つ。ただし停止後は空きを作る保存が続かないので、サーバーに登録できれば直接送る（Phase 1 §15）
        if (isQuotaExceeded(error)) {
          if (!(await this.sendDirect(record))) break;
          this.memoryBacklog.shift();
          drained++;
          continue;
        }
        if (!(await this.sendDirect(record))) throw error;
        this.memoryBacklog.shift();
        drained++;
        continue;
      }
      this.memoryBacklog.shift();
      record.save.status = "IDB_STORED";
      await this.deps.scheduler.enqueue(record.chunkKey);
      drained++;
    }
    if (this.memoryBacklog.length === 0) this.onMemoryBacklogEmptied();
    return drained;
  }

  /**
   * 停止後のメモリ待機を捨てる。確定を中止した会議で、利用者が書き出した WAV の保存を確かめた後だけ呼ぶ（Phase 1 §15・§31 と同じ）。
   * drain と並行させない。録音中は捨てない（採番済みの Chunk を捨てると欠番になる）。App は Mic と System の両方の Controller で呼ぶ
   */
  discardMemoryBacklog(): Promise<number> {
    const run = this.drainQueue.then(() => {
      if (this.node !== null) throw new Error("cannot discard memory backlog while recording");
      const discarded = this.memoryBacklog.length;
      this.memoryBacklog.length = 0;
      this.onMemoryBacklogEmptied();
      return discarded;
    });
    this.drainQueue = run.catch(() => undefined);
    return run;
  }

  private onMemoryBacklogEmptied(): void {
    // IDB の劣化理由は「メモリ待機がクラッシュで失われうる」ことの警告。このタブの全 Controller のメモリ待機が空になったら外す（Phase 1 §15）
    if ((this.deps.otherMeetingsBacklogCount?.() ?? 0) === 0) {
      this.deps.health.degradedReasons = this.deps.health.degradedReasons.filter(
        (r) => r !== "IDB_QUOTA_EXHAUSTED" && r !== "IDB_WRITE_FAILED",
      );
    }
    // stop 後に保持していたロック（takeMeetingLock で渡していなければ）を解放する。System 側のメモリ待機が残るうち、
    // Mic の最終保存に失敗したとき、start の準備中は持ち続ける（Phase 1 §15）
    if (this.node === null && !this.starting && (this.deps.otherSourceBacklogCount?.() ?? 0) === 0 && !this.finalStopUnsaved) this.unlock();
  }

  get memoryBacklogCount(): number {
    return this.memoryBacklog.length;
  }

  /** メモリ待機中の Chunk を WAV として書き出す。書き出してもメモリ待機からは外さない（Phase 1 §15 と同じ） */
  exportMemoryBacklog(): MemoryBacklogFile[] {
    const files: MemoryBacklogFile[] = [];
    for (const record of this.memoryBacklog) {
      if (record.wav === null) continue;
      const { meetingId, source, sequenceNo } = record.meta;
      // chunkKey の ":" はファイル名に使えない OS があるため、"_" で区切る
      files.push({ fileName: `${meetingId}_${source}_${sequenceNo.toString().padStart(6, "0")}.wav`, wav: record.wav, meta: record.meta });
    }
    return files;
  }

  private async sendDirect(record: AudioChunkRecord): Promise<boolean> {
    if (this.deps.directSaver === undefined) return false;
    const outcome = await this.deps.directSaver.put(record);
    // Scheduler の PUT 成功と同じく、サーバーに書けたら（DB 未登録でも）保存の成功時刻を進める（Phase 1 §15 と同じ）
    if (outcome.ok) this.deps.health.lastSuccessfulLocalSaveAt = performance.now();
    // DB 未登録（registered: false）は成功にしない。IDB にもないので外すと Finalizer が埋められない欠番になる
    return outcome.ok && outcome.registered;
  }

  /** flush / stop を送り、同じ requestId の flushed を待つ。応答がなければタイムアウトで onError を通知して打ち切る（Phase 1 §15 と同じ）。 */
  private requestFlush(type: "flush" | "stop"): Promise<void> {
    const requestId = ++this.nextRequestId;
    const setTimer = this.deps.setTimer ?? ((fn: () => void, ms: number) => setTimeout(fn, ms));
    return new Promise<void>((resolve) => {
      this.flushWaiters.set(requestId, resolve);
      setTimer(() => {
        if (!this.flushWaiters.delete(requestId)) return;
        this.deps.onError(new Error(`${this.source} worklet did not respond to ${type} within ${FLUSH_TIMEOUT_MS}ms`));
        resolve();
      }, FLUSH_TIMEOUT_MS);
      this.post({ type, requestId });
    });
  }

  private post(cmd: WorkletCommand): void {
    this.node?.port.postMessage(cmd);
  }

  private handleWorkletEvent(event: WorkletEvent): void {
    const now = performance.now();
    switch (event.type) {
      case "ready":
        if (this.clock !== null && this.clock.nativeSampleRate !== event.nativeSampleRate) {
          this.deps.onError(new Error(`sampleRate mismatch: main=${this.clock.nativeSampleRate} worklet=${event.nativeSampleRate}`));
        }
        break;
      case "heartbeat":
        this.deps.health.lastAudioFrameAt = now;
        if (this.clock !== null) this.clock.audioFrameCount = event.audioFrameCount;
        break;
      case "chunk":
        this.deps.health.lastAudioFrameAt = now;
        if (this.clock !== null) this.clock.audioFrameCount = event.endFrame;
        this.chunkQueue = this.chunkQueue
          .then(() => this.persistChunk(event))
          .catch((error: unknown) => this.deps.onError(error instanceof Error ? error : new Error(String(error))));
        break;
      case "flushed":
        if (this.clock !== null) this.clock.audioFrameCount = event.audioFrameCount;
        // 要求した requestId の待機だけを解放する（Phase 1 §15 と同じ）
        this.chunkQueue = this.chunkQueue.then(() => {
          const resolve = this.flushWaiters.get(event.requestId);
          this.flushWaiters.delete(event.requestId);
          resolve?.();
        });
        break;
    }
  }

  private async persistChunk(event: Extract<WorkletEvent, { type: "chunk" }>): Promise<void> {
    if (this.meetingId === null || this.clock === null) throw new Error("recording not started");

    const sequenceNo = this.nextSequenceNo++;
    const pcm = new Int16Array(event.pcm, 0, event.sampleCount);
    const wavBuffer = buildStandaloneWav(pcm);
    const sha256 = await sha256Hex(wavBuffer);

    // source ごとに SessionClock が別なので、原点差を足して会議タイムラインへ揃える。
    // Mic は originShiftMs === 0 となり Phase 1 と同じ値になる。durationMs は差分なので影響を受けない。
    const originShiftMs = this.clock.sessionStartEpochMs - this.timelineOriginEpochMs;
    const startOffsetMs = frameToOffsetMs(event.startFrame) + originShiftMs;
    const endOffsetMs = frameToOffsetMs(event.endFrame) + originShiftMs;
    const meta: ChunkTimingMetadata = {
      meetingId: this.meetingId,
      source: this.source,
      sequenceNo,
      startFrame: event.startFrame,
      endFrame: event.endFrame,
      startOffsetMs,
      endOffsetMs,
      wallClockStartEpochMs: this.timelineOriginEpochMs + startOffsetMs,
      sampleRate: AUDIO_PIPELINE_CONFIG.targetSampleRate,
      channels: AUDIO_PIPELINE_CONFIG.channels,
      durationMs: endOffsetMs - startOffsetMs,
      sampleCount: event.sampleCount,
      vadScore: event.vad.score,
      hasVoice: event.vad.hasVoice,
      sha256,
      sizeBytes: wavBuffer.byteLength,
      frameClockDriftMs: computeFrameClockDriftMs(this.clock, performance.now()),
    };

    const record: AudioChunkRecord = {
      chunkKey: makeChunkKey(meta.meetingId, meta.source, sequenceNo),
      meta,
      save: { status: "GENERATED", savedVia: null, attempts: 0, nextRetryAt: null, lastError: null, serverPath: null, updatedAt: performance.now() },
      wav: new Blob([wavBuffer], { type: "audio/wav" }),
      createdAt: Date.now(),
    };

    try {
      await this.deps.chunkStore.putChunk(record);
    } catch (error) {
      // 失敗理由を問わずメモリ待機に残す。sequenceNo は採番済みなので、捨てると欠番になる（Phase 1 §15）
      this.memoryBacklog.push(record);
      // メモリ待機はクラッシュで失われるため、理由を問わず UI に出す（Phase 1 §15）
      const reason = isQuotaExceeded(error) ? "IDB_QUOTA_EXHAUSTED" : "IDB_WRITE_FAILED";
      if (!this.deps.health.degradedReasons.includes(reason)) {
        this.deps.health.degradedReasons = [...this.deps.health.degradedReasons, reason];
      }
      if (reason === "IDB_QUOTA_EXHAUSTED") return;
      throw error;
    }

    record.save.status = "IDB_STORED";
    await this.deps.chunkStore.updateSaveState(record.chunkKey, (r) => {
      r.save.status = "IDB_STORED";
    });
    this.deps.health.lastChunkAt = performance.now();
    await this.deps.scheduler.enqueue(record.chunkKey);
  }
}
```

---

# 5. System Audio 取得 `src/recording/system-audio.ts`

```typescript
// src/recording/system-audio.ts
// getDisplayMedia による System Audio 取得。取得可否はブラウザ・OS・共有対象に依存し、失敗は Mic-only 継続の契機にする。
import type { RecordingHealth } from "../types/recording";

export type SystemAudioResult =
  | { readonly ok: true; readonly stream: MediaStream; readonly stop: () => void }
  | { readonly ok: false; readonly reason: SystemAudioFailure };

export type SystemAudioFailure =
  | "UNSUPPORTED"          // getDisplayMedia が存在しない
  | "DENIED"               // 利用者がキャンセル / 権限拒否
  | "NO_AUDIO_TRACK"       // 共有ダイアログで音声を外した、または OS が音声を提供しない
  | "ERROR";

export interface SystemAudioDeps {
  readonly getDisplayMedia: (constraints: DisplayMediaStreamOptions) => Promise<MediaStream>;
  readonly health: RecordingHealth;
  readonly onEnded: () => void;
}

export function defaultSystemAudioDeps(health: RecordingHealth, onEnded: () => void): SystemAudioDeps | null {
  const md = navigator.mediaDevices;
  if (md === undefined || typeof md.getDisplayMedia !== "function") return null;
  return { getDisplayMedia: (c) => md.getDisplayMedia(c), health, onEnded };
}

function addReason(health: RecordingHealth, reason: "SYSTEM_UNAVAILABLE" | "SYSTEM_TRACK_ENDED"): void {
  if (!health.degradedReasons.includes(reason)) {
    health.degradedReasons = [...health.degradedReasons, reason];
  }
}

/**
 * user activation 内で呼ぶこと（同意ダイアログの「開始」クリックと同一のイベント内）。
 * video は取得直後に停止し、audio トラックだけを含む MediaStream を返す。
 */
export async function acquireSystemAudio(deps: SystemAudioDeps | null): Promise<SystemAudioResult> {
  if (deps === null) {
    return { ok: false, reason: "UNSUPPORTED" };
  }
  let display: MediaStream;
  try {
    display = await deps.getDisplayMedia({ video: true, audio: true });
  } catch (error) {
    const name = error instanceof DOMException ? error.name : "";
    addReason(deps.health, "SYSTEM_UNAVAILABLE");
    return { ok: false, reason: name === "NotAllowedError" || name === "AbortError" ? "DENIED" : "ERROR" };
  }
  for (const v of display.getVideoTracks()) v.stop();
  const audioTracks = display.getAudioTracks();
  if (audioTracks.length === 0) {
    addReason(deps.health, "SYSTEM_UNAVAILABLE");
    return { ok: false, reason: "NO_AUDIO_TRACK" };
  }
  const stream = new MediaStream(audioTracks);
  for (const t of audioTracks) {
    t.addEventListener("ended", () => {
      addReason(deps.health, "SYSTEM_TRACK_ENDED");
      deps.onEnded();
    });
  }
  return {
    ok: true,
    stream,
    stop: () => {
      for (const t of audioTracks) t.stop();
    },
  };
}
```

`video: true` を同時に要求するのは、`audio` のみの `getDisplayMedia` を多くのブラウザが拒否するためである（基本設計 §16.1）。この挙動は仕様上の保証ではなく、実装時に対象ブラウザで確認する。

---

# 6. 複数ソース録音 `src/recording/multi-source-recorder.ts`

停止理由・検出時刻の永続化は Phase 1 §12 を継承する。組み立て層は最初の停止要求の理由と epoch ms を確定して `MultiSourceRecorder.stop(reason, detectedAtEpochMs)` に渡し、System の終了を待っている間にも上書きしない。System単独の共有終了は会議の停止理由にしない。

T12-b の mic 切断通知を組み立て層へ接続するときは、このコーディネータ全体の停止を一度だけ呼び、system 終了とは区別する。T12-d の `abandoned` はブラウザ内だけの状態であり、サーバーの `MeetingStatusV2` へ追加しない。

Mic と System の 2 つの `RecordingController` を束ね、共有 `LocalSaveScheduler` に流し、ドリフト差を計測する。Controller の生成は依存として注入し、テストでは Fake を使う。

```typescript
// src/recording/multi-source-recorder.ts
import type { AudioSource, RecordingHealth, RecordingStopReason, SessionClock } from "../types/recording";
import { computeFrameClockDriftMs } from "./session-clock";

/** RecordingController のうち本クラスが使う面だけを切り出した契約。テストで Fake に差し替える。 */
export interface SourceController {
  readonly source: AudioSource;
  readonly sessionClock: SessionClock | null;
  readonly chunkCount: number;
  start(meetingId: string, title: string, consentConfirmedAt: number, options: { registerMeeting: boolean; timelineOriginEpochMs?: number }): Promise<void>;
  stop(reason?: RecordingStopReason, detectedAtEpochMs?: number): Promise<void>;
  flush(): Promise<void>;
}

export interface MultiSourceDeps {
  readonly createController: (source: AudioSource, stream: MediaStream) => SourceController;
  readonly acquireMic: () => Promise<MediaStream>;
  /** null を返したら System なし（Mic-only mode）。 */
  readonly acquireSystem: () => Promise<MediaStream | null>;
  readonly health: RecordingHealth;
  readonly now: () => number;
}

export interface DriftSample {
  readonly atMs: number;
  readonly micDriftMs: number;
  readonly systemDriftMs: number;
  /** mic − system。正なら Mic の音声時計が System より遅れている。 */
  readonly deltaMs: number;
}

export interface DriftStats {
  readonly count: number;
  readonly p95: number;
  readonly p99: number;
  readonly max: number;
}

export function percentile(sorted: ReadonlyArray<number>, p: number): number {
  if (sorted.length === 0) return 0;
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1));
  return sorted[idx];
}

export function driftStats(samples: ReadonlyArray<DriftSample>): DriftStats {
  const abs = samples.map((s) => Math.abs(s.deltaMs)).sort((a, b) => a - b);
  return { count: abs.length, p95: percentile(abs, 95), p99: percentile(abs, 99), max: abs[abs.length - 1] ?? 0 };
}

export class MultiSourceRecorder {
  private mic: SourceController | null = null;
  private system: SourceController | null = null;
  private readonly samples: DriftSample[] = [];

  constructor(private readonly deps: MultiSourceDeps) {}

  get hasSystem(): boolean {
    return this.system !== null;
  }

  get driftSamples(): ReadonlyArray<DriftSample> {
    return this.samples;
  }

  /** user activation 内で呼ぶ。System の取得失敗は Mic-only で継続する（v4.0 §13）。 */
  async start(meetingId: string, title: string, consentConfirmedAt: number): Promise<{ readonly systemEnabled: boolean }> {
    const micStream = await this.deps.acquireMic();
    this.mic = this.deps.createController("mic", micStream);
    // getDisplayMedia は transient user activation を要求する。mic.start() は addModule と
    // IndexedDB 書き込みを待つため、その後で呼ぶと activation が切れて取得に失敗しうる。
    // 呼び出しだけ先に出し、await は mic の初期化後に行う。
    // 生成直後に catch を付けるのは、await するまでの間に reject しても unhandled にしないため。
    const systemPromise = this.deps.acquireSystem().catch(() => null);
    await this.mic.start(meetingId, title, consentConfirmedAt, { registerMeeting: true });

    const systemStream = await systemPromise;
    if (systemStream !== null) {
      this.system = this.deps.createController("system", systemStream);
      await this.system.start(meetingId, title, consentConfirmedAt, {
        registerMeeting: false,
        // System のオフセットを Mic の原点へ揃える（基本設計 §16.2）。
        timelineOriginEpochMs: this.mic.sessionClock?.sessionStartEpochMs,
      });
    }
    return { systemEnabled: this.system !== null };
  }

  /** 30 秒ごと（Chunk 生成時）に呼ぶ。System がなければ何もしない。 */
  sampleDrift(): DriftSample | null {
    if (this.mic === null || this.system === null) return null;
    const micClock = this.mic.sessionClock;
    const sysClock = this.system.sessionClock;
    if (micClock === null || sysClock === null) return null;
    const now = this.deps.now();
    const micDrift = computeFrameClockDriftMs(micClock, now);
    const sysDrift = computeFrameClockDriftMs(sysClock, now);
    const sample: DriftSample = { atMs: now, micDriftMs: micDrift, systemDriftMs: sysDrift, deltaMs: micDrift - sysDrift };
    this.samples.push(sample);
    return sample;
  }

  stats(): DriftStats {
    return driftStats(this.samples);
  }

  async flush(): Promise<void> {
    await Promise.all([this.mic?.flush(), this.system?.flush()]);
  }

  /**
   * System を先に止め、最後に Mic を止める（Mic 側が meeting.status を stop_requested にする）。
   * 検出時刻の既定値は epoch ms（Date.now）。deps.now はドリフト計測用の performance 時計なので使わない。
   * System の停止が失敗しても Mic は止め、停止理由を永続化してから System の失敗を投げる（マイクを取得したまま残さない）。
   * 両方失敗したら、Mic の失敗を errors[0]（停止状態の復旧に使う主たる失敗）、System の失敗を errors[1] にした AggregateError を投げる。
   */
  async stop(reason: RecordingStopReason = "manual", detectedAtEpochMs = Date.now()): Promise<{ readonly mic: number; readonly system: number }> {
    let systemError: unknown = null;
    try {
      if (this.system !== null) await this.system.stop();
    } catch (error) {
      systemError = error;
    }
    try {
      if (this.mic !== null) await this.mic.stop(reason, detectedAtEpochMs);
    } catch (micError) {
      // Mic の失敗だけを投げると System の失敗が報告されずに消える
      if (systemError === null) throw micError;
      throw new AggregateError([micError, systemError], "mic and system stop failed");
    }
    if (systemError !== null) throw systemError;
    return { mic: this.mic?.chunkCount ?? 0, system: this.system?.chunkCount ?? 0 };
  }

  /** System 系統だけを止める（共有停止時）。Mic は継続。 */
  async dropSystem(): Promise<void> {
    if (this.system === null) return;
    await this.system.stop();
    this.system = null;
  }
}
```

`sequenceNo` は Controller ごとに 0 から採番され、`chunkKey` が `source` を含むため IndexedDB 上で衝突しない（基本設計 §16.2）。

---

# 7. `src/recording/finalizer.ts` の変更

mic / system の両方を検証する。System なしの会議は `expectedChunkCounts.system = 0`。会議の状態の検査（`finalized` なら POST せず成功を返す、`stop_requested` / `finalizing` 以外は `verify` で失敗させる）と、`GET /chunks` の応答を `isChunkListResponse` に通し `meetingId` の一致を確かめる検査は Phase 1 §22 と同じ。連続性検査をサーバー一覧の取得後に行い、IndexedDB にない連番でもサーバーに登録済みなら揃っているとみなす点（source ごとに判定）、確定に成功したら末尾の欠けを `missingTailMs` で返す点も Phase 1 §22 と同じ。会議登録の後の `GET /chunks`・`POST /finalize` が 401/403 を返したら、`unauthorized` で返す前に `onBackendUnauthorized` で Monitor へ伝える点も Phase 1 §22 と同じ。末尾の欠けは Mic だけで判定する。`totalAudioFrames` は Mic の時計で、System の `audioFrameCount` は会議レコードに残らないためである。

**このファイルは「Phase 1 の現行 `src/recording/finalizer.ts` に、下表の差分だけを当てたもの」である。** 実装時は Phase 1 のファイルを書き直さず、差分を当てる。Phase 1 の Finalizer はレビュー修正を重ねており（会議登録、認証・ネットワークの分類、停止理由、直接送信した Chunk）、書き直すとそれらが抜ける。

| 差分 | Phase 1 | Phase 2 |
| --- | --- | --- |
| IDB から読む Chunk | `listByMeeting(id, "mic")` | mic と system を別々に読み、未登録の検査・サーバー照合は両方に行う |
| 連番の連続性 | mic の 1 系列 | source ごとに判定（連番は source ごとに 0 から振る） |
| `expectedChunkCounts` | `{ mic: n, system: 0 }` | `{ mic: n, system: m }` |
| `finalChunkCount` | mic の件数 | mic と system の合計 |
| 失敗の文言 | `sequence gap at 3` / `server mismatch at seq 3, 5` | mic は同じ。system だけ `system: sequence gap at 3` / `server mismatch at seq system/3` |
| `unpersistedChunkCount` | Mic の Controller の件数 | 呼び出し側が Mic と System の合計を渡す（§4） |
| `FinalizeResult` | 変更なし | **変更なし**（型・`reason`・既定タイムアウト 30 秒も Phase 1 のまま） |

`FinalizeResult` を変えないので、Phase 1 の `test/finalizer.test.ts`・`test/pending-actions.test.ts`・`test/recording-view.test.ts` はそのまま通る。Phase 1 のテストで直す必要があるのは 1 か所だけである：`test/app.test.ts` の「照合不一致による再送完了で確定と再送を繰り返さない」は `chunkStore.listByMeeting` の呼び出し回数を数えているので、`source === "mic"` の呼び出しだけを数えるようにする（Phase 2 は 1 回の確定で mic と system の 2 回読む）。

```typescript
// src/recording/finalizer.ts
import { isValidStopObservation, type ChunkStore, type MeetingStore } from "../storage/idb";
import type { LocalSaveScheduler } from "./local-save-scheduler";
import { isChunkListResponse, type FinalizeRequest } from "../api/contracts";
import { assertLocalHost } from "../api/local-saver";
import type { RegistrationOutcome } from "../api/meeting-registrar";
import type { AudioChunkRecord, AudioSource } from "../types/recording";
import { frameToOffsetMs } from "./session-clock";

export interface FinalizerDeps {
  readonly chunkStore: ChunkStore;
  readonly meetingStore: MeetingStore;
  readonly scheduler: LocalSaveScheduler;
  readonly baseUrl: string;
  readonly token: string;
  readonly fetchImpl?: typeof fetch;
  /** GET /chunks と POST /finalize それぞれのタイムアウト。既定 30000ms */
  readonly timeoutMs?: number;
  readonly onBackendUnauthorized?: () => void;
  /** IDB に書けずメモリ待機中の Chunk 数。mic / system 両 Controller の memoryBacklogCount の合計を渡す。0 でない限り Barrier を通さない。 */
  readonly unpersistedChunkCount: () => number;
  /** 照合の前に会議をサーバーへ登録する（MeetingRegistrar.ensure）。Chunk を 1 件も PUT できていない会議は一覧・確定が 404 になるため */
  readonly ensureMeeting?: (meetingId: string) => Promise<RegistrationOutcome>;
  /** IDB にない Mic の Chunk（このタブが直接送信した分）の endFrame。末尾を直接送ったときも末尾の欠けを測るために使う */
  readonly offIdbEndFrame?: (sequenceNo: number) => number | undefined;
}

const DEFAULT_TIMEOUT_MS = 30_000;

export type FinalizeResult =
  /** missingTailMs：Mic の末尾の Chunk が欠けたまま確定した長さ（ms）。欠けがなければ省く（T1-e）。System は録音の長さの正を持たないので測らない */
  | { readonly ok: true; readonly missingTailMs?: number }
  /**
   * reason：失敗の分類。"unauthorized" はトークン未設定・サーバーの 401/403 で、UI はトークンの確認を案内する。
   * "network" はサーバーへの要求が応答を得られなかった（接続失敗・タイムアウト）。ヘルス状態が変わらないこともあるので、呼び出し元が時間をおいて再試行する。
   * detail はサーバー由来の文字列を含みうるので、分類には使わない
   */
  | { readonly ok: false; readonly stage: "waiting_local_save" | "verify" | "finalize"; readonly detail: string; readonly reason?: "unauthorized" | "network" };

/**
 * Finalization Barrier：
 *   1. 最終 Chunk が IDB にある（呼び出し前提：RecordingController.stop() 完了）かつメモリ待機中の Chunk がない
 *   2. IDB 上の全 Chunk が DB_REGISTERED（SAVED はサーバー一覧で登録確認できれば DB_REGISTERED に進める）
 *   3. 会議がサーバーに登録済み（ensureMeeting。再試行のたびに通し、失敗したら一覧を取らない）
 *   4. サーバーの一覧と件数・sha256 が一致（IDB にない連番は、サーバーに登録済みなら揃っているとみなす）
 *   5. POST /finalize
 * 1〜4 を満たさない限り finalizing へ遷移しない。
 * Phase 2：2・4 は mic / system の両方に対して行う。System を録っていない会議は system が 0 件で、Phase 1 と同じ結果になる。
 */
const SOURCES: ReadonlyArray<AudioSource> = ["mic", "system"];

export function finalizeMeeting(deps: FinalizerDeps, meetingId: string): Promise<FinalizeResult> {
  // 同じ会議への呼び出しが重なると、両方が stop_requested を読んで二重に POST し、
  // 後から失敗した側が finalized を stop_requested で上書きしうる。実行中の Promise を共有して 1 本にする
  const running = inProgress.get(meetingId);
  if (running !== undefined) return running;
  const promise = finalizeMeetingOnce(deps, meetingId).finally(() => inProgress.delete(meetingId));
  inProgress.set(meetingId, promise);
  return promise;
}

/** meetingId → 実行中の finalize。同じタブ内の重複呼び出しだけを束ねる */
const inProgress = new Map<string, Promise<FinalizeResult>>();

async function finalizeMeetingOnce(deps: FinalizerDeps, meetingId: string): Promise<FinalizeResult> {
  const fetchImpl = deps.fetchImpl ?? fetch;
  const timeoutMs = deps.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const meeting = await deps.meetingStore.get(meetingId);
  if (meeting === undefined) return { ok: false, stage: "verify", detail: "meeting not found" };
  // 二重に POST /finalize して endedAt を書き換えない
  if (meeting.status === "finalized") return { ok: true };
  // recording 中は最終 Chunk が IDB にある前提（stop() 完了）を満たさない。finalizing は POST 中に中断された会議の再試行
  if (meeting.status !== "stop_requested" && meeting.status !== "finalizing") {
    return { ok: false, stage: "verify", detail: `meeting status is ${meeting.status}` };
  }

  // 末尾の Chunk がメモリ待機中だと IDB 上は欠番なしに見えるため、件数不足のまま finalize しないよう先に弾く
  const unpersisted = deps.unpersistedChunkCount();
  if (unpersisted > 0) {
    return { ok: false, stage: "waiting_local_save", detail: `${unpersisted} chunks not persisted to IDB` };
  }

  const bySource: Record<AudioSource, AudioChunkRecord[]> = {
    mic: await deps.chunkStore.listByMeeting(meetingId, "mic"),
    system: await deps.chunkStore.listByMeeting(meetingId, "system"),
  };
  const chunks = [...bySource.mic, ...bySource.system];
  // SAVED（ファイル保存済み・DB 未登録）は再送しても registered: false が続きうるため、サーバー一覧で確認する
  const notRegistered = chunks.filter((c) => c.save.status !== "DB_REGISTERED" && c.save.status !== "SAVED");
  if (notRegistered.length > 0) {
    await deps.scheduler.resumeAll();
    return { ok: false, stage: "waiting_local_save", detail: `${notRegistered.length} chunks not registered` };
  }

  // 再試行でも毎回通す。登録に失敗したら一覧を取らない（401/403 は MeetingRegistrar が Monitor へ報告済み）
  if (deps.ensureMeeting !== undefined) {
    const registration = await deps.ensureMeeting(meetingId);
    if (!registration.ok) {
      const kind = registration.error.kind;
      const reason = kind === "UNAUTHORIZED" ? { reason: "unauthorized" as const } : kind === "NETWORK" || kind === "TIMEOUT" ? { reason: "network" as const } : {};
      return { ok: false, stage: "verify", detail: `meeting registration failed: ${registration.error.message}`, ...reason };
    }
  }

  const listUrl = new URL(`/v1/meetings/${encodeURIComponent(meetingId)}/chunks`, deps.baseUrl);
  assertLocalHost(listUrl);
  // タイムアウトで abort すると fetch / json() が reject し、既存のエラー経路で Result になる
  const listAbort = new AbortController();
  const listTimer = setTimeout(() => listAbort.abort(), timeoutMs);
  let listRes: Response;
  let list: unknown;
  try {
    listRes = await fetchImpl(listUrl, { headers: { Authorization: `Bearer ${deps.token}` }, credentials: "omit", redirect: "error", signal: listAbort.signal });
    // サーバー応答は外部入力。型ガードを通してから使う（壊れた JSON も Result で返す）
    // null（壊れた応答）にするのは JSON の構文エラーだけ。本文の読み取り中の abort（タイムアウト）や
    // 通信エラーは network として下の catch へ流す
    list = listRes.ok
      ? await listRes.json().catch((error: unknown) => {
        if (error instanceof SyntaxError && !listAbort.signal.aborted) return null;
        throw error;
      })
      : null;
  } catch (error) {
    return { ok: false, stage: "verify", detail: `list request failed: ${errorMessage(error)}`, reason: "network" };
  } finally {
    clearTimeout(listTimer);
  }
  if (listRes.status === 401 || listRes.status === 403) {
    deps.onBackendUnauthorized?.();
    return { ok: false, stage: "verify", detail: `list HTTP ${listRes.status}`, reason: "unauthorized" };
  }
  if (!listRes.ok) return { ok: false, stage: "verify", detail: `list HTTP ${listRes.status}` };
  if (!isChunkListResponse(list)) return { ok: false, stage: "verify", detail: "malformed ChunkListResponse" };
  // 別会議の一覧で照合すると、同一内容（無音など）の Chunk を誤って DB_REGISTERED にしうる
  if (list.meetingId !== meetingId) return { ok: false, stage: "verify", detail: `list meetingId mismatch: ${list.meetingId}` };

  // sequenceNo の連続性（欠番なし）。IDB に書けずサーバーへ直接送った Chunk（§15 drainMemoryBacklog）は IDB に残らないので、
  // IDB にない連番はサーバーに登録済みなら揃っているとみなす。IDB の件数で送ると、サーバーは件数不一致の 409 を返し続ける
  // 連番は source ごとに 0 から振られるので、source ごとに判定する
  const counts: Record<AudioSource, number> = { mic: 0, system: 0 };
  for (const source of SOURCES) {
    const localSeqs = new Set(bySource[source].map((c) => c.meta.sequenceNo));
    const serverOnlySeqs = new Set(
      list.chunks.filter((c) => c.source === source && c.registered && !localSeqs.has(c.sequenceNo)).map((c) => c.sequenceNo),
    );
    counts[source] = Math.max(-1, ...localSeqs, ...serverOnlySeqs) + 1;
    for (let i = 0; i < counts[source]; i++) {
      if (!localSeqs.has(i) && !serverOnlySeqs.has(i)) {
        // mic の文言は Phase 1 と同じ（Phase 1 のテストと UI がそのまま通る）。system だけ接頭辞を付ける
        return { ok: false, stage: "verify", detail: `${source === "mic" ? "" : "system: "}sequence gap at ${i}` };
      }
    }
  }

  const serverByKey = new Map(list.chunks.map((c) => [`${c.source}:${c.sequenceNo}`, c]));
  // 不一致を 1 件ずつ直すと Barrier の再試行が件数分かかるため、すべて洗い出してから一度に再投入する
  const mismatched: string[] = [];
  for (const c of chunks) {
    const s = serverByKey.get(`${c.meta.source}:${c.meta.sequenceNo}`);
    if (s === undefined || s.sha256 !== c.meta.sha256 || !s.registered) {
      await deps.chunkStore.updateSaveState(c.chunkKey, (r) => {
        r.save.status = "LOCAL_SAVE_PENDING";
      });
      mismatched.push(c.meta.source === "mic" ? String(c.meta.sequenceNo) : `system/${c.meta.sequenceNo}`);
      continue;
    }
    if (c.save.status === "SAVED") {
      await deps.chunkStore.updateSaveState(c.chunkKey, (r) => {
        r.save.status = "DB_REGISTERED";
      });
    }
  }
  if (mismatched.length > 0) {
    await deps.scheduler.resumeAll();
    return { ok: false, stage: "verify", detail: `server mismatch at seq ${mismatched.join(", ")}` };
  }

  // finalizing へ進める前の値を控える。POST が失敗・タイムアウトしたら status と一緒にここへ戻す
  const before = { finalChunkCount: meeting.finalChunkCount };
  const restore = async (): Promise<void> => {
    meeting.status = "stop_requested";
    meeting.finalChunkCount = before.finalChunkCount;
    await deps.meetingStore.put(meeting);
  };

  meeting.status = "finalizing";
  // mic と system の合計。件数の内訳は確定要求の expectedChunkCounts が持つ
  meeting.finalChunkCount = counts.mic + counts.system;
  // 再試行で終了時刻を書き換えない（前回の POST がサーバーに届いていた場合と値を揃える）
  meeting.endedAt ??= Date.now();
  await deps.meetingStore.put(meeting);

  const body: FinalizeRequest = {
    expectedChunkCounts: { mic: counts.mic, system: counts.system },
    endedAtEpochMs: meeting.endedAt,
    totalAudioFrames: meeting.sessionClock.audioFrameCount,
    // 保存済みの値がサーバーの制約を満たさなければ両方省略する（未観測）。422 で確定が止まり続けないようにし、録音は残す
    ...(isValidStopObservation(meeting) ? { stopReason: meeting.stopReason, stopDetectedAtEpochMs: meeting.stopDetectedAtEpochMs } : {}),
  };
  const finUrl = new URL(`/v1/meetings/${encodeURIComponent(meetingId)}/finalize`, deps.baseUrl);
  assertLocalHost(finUrl);
  const finAbort = new AbortController();
  const finTimer = setTimeout(() => finAbort.abort(), timeoutMs);
  let finRes: Response;
  try {
    finRes = await fetchImpl(finUrl, {
      method: "POST",
      headers: { Authorization: `Bearer ${deps.token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
      credentials: "omit",
      // リダイレクト先は assertLocalHost を通らないため追従しない（§4.4）
      redirect: "error",
      signal: finAbort.signal,
    });
  } catch (error) {
    // finalizing のまま残さない。次回の Barrier 再試行は stop_requested から行う
    await restore();
    return { ok: false, stage: "finalize", detail: `finalize request failed: ${errorMessage(error)}`, reason: "network" };
  } finally {
    clearTimeout(finTimer);
  }
  const finUnauthorized = finRes.status === 401 || finRes.status === 403;
  if (finUnauthorized) deps.onBackendUnauthorized?.();
  if (!finRes.ok) {
    await restore();
    return { ok: false, stage: "finalize", detail: `finalize HTTP ${finRes.status}`, ...(finUnauthorized ? { reason: "unauthorized" as const } : {}) };
  }
  meeting.status = "finalized";
  await deps.meetingStore.put(meeting);
  // 欠けた音声は取り戻せないので確定は止めず、UI が警告できるよう長さを返す（T1-e）
  // 録音の長さ（audioFrameCount）は Mic の Worklet が数えた値なので、Mic の Chunk とだけ比べる
  const missingTailMs = measureMissingTailMs(meeting.sessionClock.audioFrameCount, bySource.mic, counts.mic, deps.offIdbEndFrame);
  return missingTailMs > 0 ? { ok: true, missingTailMs } : { ok: true };
}

/**
 * 末尾の欠け（ms）。stop() が Worklet の応答を待てずに打ち切ると、最終の部分 Chunk がないまま会議が確定する。
 * audioFrameCount は heartbeat（1 秒ごと）でも進むので、最後の Chunk の endFrame より大きければ末尾が欠けている
 * （最後の heartbeat より後の 1 秒未満の欠けは検出できない）。
 * 最後の連番が IDB にない（サーバーへ直接送った）ときは offIdbEndFrame の値を使い、それも分からなければ 0 を返す。
 * Chunk が 1 件もなければ（chunkCount === 0）終わりを 0 とし、audioFrameCount 全体を欠けとして返す。
 */
export function measureMissingTailMs(
  audioFrameCount: number,
  chunks: ReadonlyArray<AudioChunkRecord>,
  chunkCount: number,
  offIdbEndFrame?: (sequenceNo: number) => number | undefined,
): number {
  const lastSeq = chunkCount - 1;
  const last = chunks.length > 0 ? chunks[chunks.length - 1] : undefined;
  // Chunk が 1 件もなければ録音した長さ全体が欠けている
  const endFrame = chunkCount === 0 ? 0 : last?.meta.sequenceNo === lastSeq ? last.meta.endFrame : offIdbEndFrame?.(lastSeq);
  if (endFrame === undefined) return 0;
  return frameToOffsetMs(Math.max(0, audioFrameCount - endFrame));
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
```

---

# 8. SSE クライアント `src/api/events.ts`

SSE は `fetch` + `ReadableStream` で読む。`EventSource` はリクエストヘッダを付けられず、トークンが IndexedDB にある本設計（Phase 1 §4.3）では認証できないためである。自動再接続は失われるので指数バックオフで自前に持ち、接続（応答ヘッダ）の期限と無通信の監視（サーバーの keep-alive 15 秒の 3 回分）を持ち、止まった接続は中断して再接続する。購読前と切断中に取りこぼしたイベントは、初回接続と再接続の `open` のたびに `GET /meetings/{id}` と `GET /jobs` で補完する（基本設計 §14）。補完中に届いた live イベントは保留し、補完の後に届いた順で流す（接続時点の補完の値が、新しい live の値を上書きしないため）。ただし、ジョブの一覧を要求するより前に保留した `job`・`jobs` は、読んだ一覧より古いので流さずに捨てる（流すと、古い全件が、その後に作られたジョブを画面から消す）。捨てるのは一覧を `onEvent` に渡し終えた後で、`onEvent` が投げたら捨てずに流し、補完を取り直す（先に捨てると、一覧も保留した分も画面に届かない）。一覧を要求した後・応答の前に届いた分は、下の規則で並べる。補完が終わらないうちに再接続したら、前の接続の保留は新しい補完を始める前に流す（捨てると補完に含まれない `progress` や、新しい補完も失敗したときの status を失う）。バックオフは応答ヘッダ（200）だけでは初期値へ戻さず、`SSE_STABLE_MS`（30 秒）切れずに続き、その間にデータ（keep-alive を含む）を 1 回以上受け取った接続の後で戻す（200 を返してすぐ切れるサーバーに 1 秒間隔で再接続し続けない）。

**一覧の要求と重なったジョブのイベント（規則。実装の方法は決めていない）**

ジョブの一覧を要求した後・応答の前に届いた全件（`jobs`）は、サーバーが一覧を読む前のものか後のものか、届いた順からは分からない。一覧の後にそのまま流すと、一覧より古い全件が、一覧にある作り直した merge を画面から消す。まとめて捨てると、一覧より新しい全件が伝える merge の削除が画面に反映されない。次の 3 つを満たすこと。

1. 一覧より古い全件は、一覧にあるジョブを消さない。
2. 一覧より新しい全件は、一覧の後に消えたジョブを消す。
3. 同じ間に届いた `job` も、一覧との前後に従う。一覧より前に消えたジョブを戻さない（全件だけを捨てて `job` を流すと、消えた merge が戻る）。

前後は、行の `creationSeq` だけでは決まらない。一覧にある merge が全件に無く、その番号が全件のどの行よりも大きいとき、「全件の後に作られた」のか「一番新しかった merge が消えた」のかが、同じ形になる。

実装の候補：

- (a) 要求の間に `job` か `jobs` を受けたら、その一覧も、保留した `job`・`jobs` も流さず、一覧を取り直す。保留した分は取り直しの要求より前に届いているので、取り直した一覧より古い。`job` だけのときも取り直す：`job` が伝えたジョブがその後に消え、一覧はそれを反映しているのに、消えたことを伝える全件が一覧の応答より後に届く・届かないことがある。一覧の後に `job` を流すと、消えたジョブが戻る（規則 3）。ブラウザだけで済む。処理中は `job` が続けて届くので、取り直しの上限と、超えたときの扱いを決める。
- (b) サーバーが、発番済みの最大の `creation_seq`（残っている行の最大ではない）を、行と同じトランザクションで読み、全件と一覧の両方に付ける。番号は使い回さないので、片方に載っていない行は、その番号が片方の値以下なら消えた、超えていれば後から作られた、と行ごとに決まる。イベントと `GET /jobs` の形が変わる。

下のコード（`backfill`）は、まだこの規則を満たさない：要求の後に届いた分を、前後を見ずに一覧の後に流す。作り直した merge の `job` が後から届けば画面に戻るが、その配信が失敗していると、次の更新かつなぎ直しまで出ない。実装するときは、上の 1〜3 をそれぞれテストで確かめる。

```typescript
// src/api/events.ts
import { assertLocalHost } from "./local-saver";
import { isMeetingEvent, jobFromServerRow, type JobListResponse, type JobSummary, type MeetingDetailResponse, type MeetingEvent } from "./contracts-phase2";

/** EventSource のうち使う面だけ。テストで Fake に差し替える。 */
export interface EventSourceLike {
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void): void;
  addEventListener(type: "open" | "error", listener: () => void): void;
  close(): void;
}

export interface EventsClientDeps {
  readonly baseUrl: string;
  /** IndexedDB の settings ストアに入っているトークン（Phase 1 §4.3）。 */
  readonly token: string;
  readonly createEventSource: (url: URL, token: string) => EventSourceLike;
  /**
   * 再接続後の補完用。失敗は無視せず onError に渡す。
   * 期限（Phase2Client の timeoutMs）までに必ず resolve か reject すること。終わらないと補完中に保留したイベントが流れない
   */
  readonly fetchJobs: () => Promise<JobListResponse>;
  /** 再接続後の補完用。会議の status と各版を取り戻す。fetchJobs と同じく期限までに必ず resolve か reject すること */
  readonly fetchMeeting: () => Promise<MeetingDetailResponse>;
  readonly onEvent: (event: MeetingEvent) => void;
  readonly onError: (error: Error) => void;
}

const EVENT_TYPES = ["job", "jobs", "meeting_status", "transcript_version", "summary_version", "progress"] as const;

/** ジョブのイベント（job・jobs）か。壊れた JSON は false（保留に残り、handle() が onError に渡す） */
function isJobPayload(data: string): boolean {
  try {
    const value: unknown = JSON.parse(data);
    return typeof value === "object" && value !== null && "type" in value && (value.type === "job" || value.type === "jobs");
  } catch {
    return false;
  }
}

export class MeetingEventsClient {
  private source: EventSourceLike | null = null;
  /** 補完中に届いたイベント。補完の後に、届いた順で流す。null は補完中でない */
  private held: string[] | null = null;
  /** 補完の世代。補完の開始と close のたびに進め、古い補完の結果を捨てる */
  private generation = 0;
  /** 補完に失敗した後の取り直しの予約。補完を始め直すときと close で取り消す */
  private backfillRetry: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly deps: EventsClientDeps, private readonly meetingId: string) {}

  connect(): void {
    if (this.source !== null) return;
    const url = new URL(`/v1/meetings/${encodeURIComponent(this.meetingId)}/events`, this.deps.baseUrl);
    assertLocalHost(url);
    const es = this.deps.createEventSource(url, this.deps.token);
    this.source = es;

    // 初回接続も補完する。確定から購読開始までに出たイベントは SSE に乗らない。
    // 再接続は transport 側に任せ、再接続の open で同じ補完を行う
    es.addEventListener("open", () => void this.backfill());
    for (const type of EVENT_TYPES) {
      es.addEventListener(type, (event: MessageEvent<string>) => this.receive(event.data));
    }
  }

  close(): void {
    this.source?.close();
    this.source = null;
    this.generation++;
    this.held = null;
    this.cancelBackfillRetry();
  }

  /**
   * 補完中は保留し、補完の後に流す。補完は接続時点の状態なので、先に届いた live の値（新しい status・版）の後に
   * 流すと古い値で上書きしてしまう。購読は補完の要求より先に始まっているので、保留分を後から流せば最新に追いつく。
   */
  private receive(data: string): void {
    if (this.held !== null) {
      this.held.push(data);
      return;
    }
    this.handle(data);
  }

  /** テストと再接続補完で使う。JSON を MeetingEvent に変換して通知する。 */
  handle(data: string): void {
    let parsed: unknown;
    try {
      parsed = JSON.parse(data);
    } catch (error) {
      this.deps.onError(error instanceof Error ? error : new Error("invalid SSE payload"));
      return;
    }
    const normalized = normalizeEvent(parsed);
    if (normalized === null) return;
    this.deps.onEvent(normalized);
  }

  /**
   * 切断中に落ちたイベントを取り戻す。jobs だけでは meeting_status と各版が復元されず、
   * UI が古い status を表示し続ける。MeetingDetailResponse が 3 つとも持っているので 1 リクエストで足りる。
   * transcript / summary の本文は取りに行かない。版だけ流せば §11 の staleTranscriptVersion /
   * staleSummaryVersion が立ち、UI が必要になった時点で本文を取得する（再接続のたびに全文を引かない）。
   */
  private async backfill(attempt = 0): Promise<void> {
    this.cancelBackfillRetry();
    const generation = ++this.generation;
    // 前の接続の補完が終わらないうちに再接続した。前の接続で保留した分は、この補完を始める前に流す。
    // 捨てると、補完に含まれない progress と、この補完も失敗したときの status・job を失う。
    // 新しい補完の後に流すと古い status で巻き戻すが、前に流せば「前の保留 → 新しい補完 → 新しい保留」と時間の順に並ぶ
    const previous = this.held ?? [];
    this.held = null;
    this.replay(previous);
    this.held = [];
    let failed = false;
    try {
      const meeting = await this.deps.fetchMeeting();
      // 補完中に再接続・close した。保留分は新しい接続の補完が始める前に流す（close なら捨てる）
      if (generation !== this.generation) return;
      this.deps.onEvent({ type: "meeting_status", status: meeting.status });
      this.deps.onEvent({ type: "transcript_version", transcriptVersion: meeting.transcriptVersion });
      if (meeting.latestSummaryVersion !== null) {
        this.deps.onEvent({ type: "summary_version", version: meeting.latestSummaryVersion });
      }
      // ここまでに保留した job・jobs は、これから要求する一覧より古い（サーバーはコミットの後に流し、一覧は要求の後に読む）。一覧の後に流すと、
      // 古い全件が、その後に作られたジョブを消し、古い行が、その後に消えたジョブを戻す。一覧を渡し終えたら捨てる（読めない・渡した先が投げたときは残し、従来どおり流す）
      const older = this.held?.length ?? 0;
      const list = await this.deps.fetchJobs();
      if (generation !== this.generation) return;
      // 会議のジョブの全件なので、1 件ずつではなくまとめて流し、手元のジョブを置き換えさせる。切断中に作り直されて消えた id を残さない
      this.deps.onEvent({ type: "jobs", jobs: list.jobs });
      this.held = (this.held ?? []).filter((data, i) => i >= older || !isJobPayload(data));
    } catch (error) {
      if (generation !== this.generation) return;
      // 先に失敗を記録する。onError 自体が投げても、下の保留の解放と取り直しの予約を飛ばさない
      failed = true;
      try {
        this.deps.onError(error instanceof Error ? error : new Error(String(error)));
      } catch (callbackError) {
        // 呼び出し側の不具合。投げ直すと void で呼ばれた補完の未処理の reject になるだけなので、記録して続ける
        console.error("[MeetingEventsClient] onError threw:", callbackError);
      }
    }
    // 補完に失敗しても保留分は流す（live を失わない）
    const held = this.held ?? [];
    this.held = null;
    this.replay(held);
    // 接続が開いたままだと次の open は来ず、切断中の変化（確定した status など）が戻らない。
    // 同じ接続のまま有限回だけ取り直す。取り直しも保留からやり直すので、先に流した live を古い値で巻き戻さない
    const delay = BACKFILL_RETRY_DELAYS_MS[attempt];
    if (!failed || delay === undefined) return;
    this.backfillRetry = setTimeout(() => {
      this.backfillRetry = null;
      if (generation === this.generation) void this.backfill(attempt + 1);
    }, delay);
  }

  /**
   * 保留したイベントを順に流す。onEvent などのコールバックが 1 件で投げても、残りのイベントと、
   * その後の補完の要求・取り直しの予約を飛ばさない（void で呼ばれた補完の未処理の reject になるだけなので、記録して続ける）
   */
  private replay(items: readonly string[]): void {
    for (const data of items) {
      try {
        this.handle(data);
      } catch (callbackError) {
        console.error("[MeetingEventsClient] event callback threw:", callbackError);
      }
    }
  }

  private cancelBackfillRetry(): void {
    if (this.backfillRetry !== null) clearTimeout(this.backfillRetry);
    this.backfillRetry = null;
  }
}

/** サーバーの job・jobs イベントは snake_case 行なので camelCase に変換する（§3）。 */
export function normalizeEvent(value: unknown): MeetingEvent | null {
  if (typeof value !== "object" || value === null) return null;
  const v = value as Record<string, unknown>;
  if (v.type === "job" && typeof v.job === "object" && v.job !== null) {
    const job = jobFromServerRow(v.job as Record<string, unknown>);
    return job === null ? null : { type: "job", job };
  }
  if (v.type === "jobs" && Array.isArray(v.jobs)) {
    // 一覧に無い id は「消えた」と読まれる。読めない行だけを除いて通すと、実在するジョブを画面から消すので、全体を捨てる
    const jobs: JobSummary[] = [];
    for (const row of v.jobs as unknown[]) {
      const job = typeof row === "object" && row !== null ? jobFromServerRow(row as Record<string, unknown>) : null;
      if (job === null) return null;
      jobs.push(job);
    }
    return { type: "jobs", jobs };
  }
  return isMeetingEvent(value) ? value : null;
}

const INITIAL_RETRY_MS = 1_000;
const MAX_RETRY_MS = 30_000;
/** 補完に失敗した後、同じ接続のまま取り直すまでの間隔。要素数が取り直しの上限回数 */
export const BACKFILL_RETRY_DELAYS_MS: readonly number[] = [1_000, 5_000, 15_000];
/** 応答ヘッダが届くまでの期限 */
export const SSE_CONNECT_TIMEOUT_MS = 10_000;
/** 無通信の許容時間。サーバーは無通信が 15 秒続くと keep-alive コメントを送る（サーバー側 api/sse.py の KEEPALIVE_S）ので、3 回分待つ */
export const SSE_IDLE_TIMEOUT_MS = 45_000;
/**
 * バックオフを初期値へ戻すまでの接続の継続時間。応答ヘッダ（200）だけでは戻さない。200 を返してすぐ切れるサーバー・
 * 経路で 1 秒間隔の再接続を繰り返さないためである。この時間（keep-alive 2 回分）切れずに続き、かつその間にデータ
 * （keep-alive を含む）を 1 回以上受け取った接続だけを健全とみなして戻す
 */
export const SSE_STABLE_MS = 30_000;

/**
 * SSE を fetch + ReadableStream で読む。`EventSource` を使わない理由は 2 つある。
 * (1) `EventSource` は Authorization ヘッダを付けられない。トークンは IndexedDB にあり、
 *     Phase 1 §4.3 の `Set-Cookie` は「してもよい」という任意扱いなので Cookie は当てにできない。
 * (2) Phase 3 のマルチユーザーは利用者ごとに別トークンで、Cookie 1 本では表現できない。
 * 代償として `EventSource` の自動再接続が失われるため、指数バックオフの再接続を自前で持つ。
 * `open` / `error` の発火タイミングは `EventSource` と揃えてあり、MeetingEventsClient 側は変わらない。
 */
export class FetchEventSource implements EventSourceLike {
  private readonly listeners = new Map<string, Array<(event: MessageEvent<string>) => void>>();
  private controller: AbortController | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private retryMs = INITIAL_RETRY_MS;
  private closed = false;

  constructor(private readonly url: URL, private readonly token: string, private readonly fetchImpl: typeof fetch = fetch) {
    void this.run();
  }

  addEventListener(type: string, listener: (event: MessageEvent<string>) => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.closed = true;
    this.controller?.abort();
    this.controller = null;
    if (this.retryTimer !== null) clearTimeout(this.retryTimer);
    this.retryTimer = null;
  }

  private emit(type: string, data: string): void {
    for (const listener of this.listeners.get(type) ?? []) listener({ data } as MessageEvent<string>);
  }

  /**
   * 再接続の途中で error を出す。ここは run() の try の外なので、listener の例外を通すと run() が reject して
   * waitBeforeRetry() に進まず、再接続が止まる。listener ごとに例外を受け、残りの listener も呼ぶ
   */
  private emitError(): void {
    for (const listener of this.listeners.get("error") ?? []) {
      try {
        listener({ data: "" } as MessageEvent<string>);
      } catch (error) {
        console.error("[FetchEventSource] error listener threw:", error);
      }
    }
  }

  private async run(): Promise<void> {
    while (!this.closed) {
      const controller = new AbortController();
      this.controller = controller;
      // 接続やストリームが止まったまま（スリープ復帰・経路の切断）だと read() が返らず再接続しない。
      // 期限を過ぎたら abort して下の catch → error → 再接続（MeetingEventsClient の補完）へ流す
      let watchdog = setTimeout(() => controller.abort(), SSE_CONNECT_TIMEOUT_MS);
      const kick = (): void => {
        clearTimeout(watchdog);
        watchdog = setTimeout(() => controller.abort(), SSE_IDLE_TIMEOUT_MS);
      };
      // 健全さの判定（SSE_STABLE_MS）。タイマーは finally で必ず止め、切れた接続が後からバックオフを戻さないようにする
      let stableTimer: ReturnType<typeof setTimeout> | null = null;
      let stable = false;
      let received = false;
      const resetBackoffIfHealthy = (): void => {
        if (stable && received) this.retryMs = INITIAL_RETRY_MS;
      };
      try {
        // ブラウザの fetch はメソッドとして呼ぶと Illegal invocation になるため、取り出してから呼ぶ
        const fetchImpl = this.fetchImpl;
        const res = await fetchImpl(this.url, {
          headers: { Authorization: `Bearer ${this.token}`, Accept: "text/event-stream" },
          credentials: "omit",
          redirect: "error",
          signal: controller.signal,
        });
        if (!res.ok || res.body === null) throw new Error(`SSE HTTP ${res.status}`);
        kick();
        stableTimer = setTimeout(() => {
          stable = true;
          resetBackoffIfHealthy();
        }, SSE_STABLE_MS);
        this.emit("open", "");
        await this.pump(res.body, () => {
          kick();
          received = true;
          resetBackoffIfHealthy();
        });
      } catch {
        // 中断も切断も同じ扱い。close() 済みならこの下で抜ける。
        // listener の例外で抜けた場合は接続が開いたまま残るので中断する（pump は読み取り中のストリームを取り消して抜ける）。
        // 中断・切断の後の abort は何もしない
        controller.abort();
      } finally {
        clearTimeout(watchdog);
        if (stableTimer !== null) clearTimeout(stableTimer);
      }
      this.controller = null;
      if (this.closed) return;
      this.emitError();
      await this.waitBeforeRetry();
    }
  }

  /** onData は読み取りのたびに呼ぶ（keep-alive コメントも含めて無通信の監視を延ばす） */
  private async pump(body: ReadableStream<Uint8Array>, onData: () => void): Promise<void> {
    // TextDecoderStream を pipeThrough で繋ぐと、DOM 型定義の writable（BufferSource）と Uint8Array の不一致で型が通らない。
    // 同じ結果になる TextDecoder の stream モードで、マルチバイト文字が読み取り単位をまたいでも壊れないように復号する
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) return;
        onData();
        buffer += decoder.decode(value, { stream: true });
        // イベントは空行区切り。LF / CRLF の両方を受ける。
        for (;;) {
          const match = /\r?\n\r?\n/.exec(buffer);
          if (match === null) break;
          const block = buffer.slice(0, match.index);
          buffer = buffer.slice(match.index + match[0].length);
          this.dispatchBlock(block);
        }
      }
    } catch (error) {
      // listener の例外・読み取りの失敗で途中でやめる。ストリームを取り消して読み取りを止め、元の例外を run() へ返す
      // （中断・切断で既に壊れたストリームの取り消しは reject しうるが、伝えるべきは元の例外なので待つだけにする）
      await reader.cancel(error).then(() => undefined, () => undefined);
      throw error;
    }
  }

  /** 1 イベントぶんのブロックを解釈する。`event:` の省略時は SSE 既定の "message"。 */
  private dispatchBlock(block: string): void {
    let type = "message";
    const dataLines: string[] = [];
    for (const line of block.split(/\r?\n/)) {
      if (line === "" || line.startsWith(":")) continue;      // コメント行（keep-alive）は捨てる
      const colon = line.indexOf(":");
      const field = colon === -1 ? line : line.slice(0, colon);
      const raw = colon === -1 ? "" : line.slice(colon + 1);
      const value = raw.startsWith(" ") ? raw.slice(1) : raw;
      if (field === "event") type = value;
      else if (field === "data") dataLines.push(value);
    }
    if (dataLines.length > 0) this.emit(type, dataLines.join("\n"));
  }

  private waitBeforeRetry(): Promise<void> {
    const delay = this.retryMs;
    this.retryMs = Math.min(this.retryMs * 2, MAX_RETRY_MS);
    return new Promise((resolve) => {
      this.retryTimer = setTimeout(() => {
        this.retryTimer = null;
        resolve();
      }, delay);
    });
  }
}

export function defaultCreateEventSource(url: URL, token: string): EventSourceLike {
  return new FetchEventSource(url, token);
}
```

---

# 9. 型付き fetch `src/api/phase2-client.ts`

```typescript
// src/api/phase2-client.ts
import { assertLocalHost } from "./local-saver";
import {
  decodeExcluded, decodeJobId, decodeJobList, decodeJobRetry, decodeJobsCreated, decodeMeetingDetail, decodeModels,
  decodeNotes, decodeSummary, decodeTranscript, decodeUpdated,
} from "./contracts-phase2";
import type {
  JobListResponse, MeetingDetailResponse, ModelsResponse, NotesResponse, SummaryResponse, TranscriptResponse,
} from "./contracts-phase2";

export type ApiResult<T> =
  | { readonly ok: true; readonly value: T; readonly status: number }
  | { readonly ok: false; readonly status: number; readonly code: string; readonly message: string };

export interface Phase2ClientConfig {
  readonly baseUrl: string;
  readonly token: string;
  readonly timeoutMs: number;
}

export class Phase2Client {
  private readonly base: URL;

  constructor(private readonly config: Phase2ClientConfig, private readonly fetchImpl: typeof fetch = fetch) {
    this.base = new URL(config.baseUrl);
    assertLocalHost(this.base);
  }

  // デコーダには要求した meetingId を束ねて渡す。応答の meetingId が要求と違えば、形が正しくても MALFORMED（§3）
  getMeeting(meetingId: string): Promise<ApiResult<MeetingDetailResponse>> {
    return this.request("GET", `/v1/meetings/${enc(meetingId)}`, (v) => decodeMeetingDetail(v, meetingId));
  }

  getTranscript(meetingId: string, version?: number): Promise<ApiResult<TranscriptResponse>> {
    const q = version === undefined ? "" : `?version=${version}`;
    return this.request("GET", `/v1/meetings/${enc(meetingId)}/transcript${q}`, (v) => decodeTranscript(v, meetingId));
  }

  getSummary(meetingId: string, version?: number): Promise<ApiResult<SummaryResponse>> {
    const q = version === undefined ? "" : `?version=${version}`;
    return this.request("GET", `/v1/meetings/${enc(meetingId)}/summary${q}`, (v) => decodeSummary(v, meetingId));
  }

  getJobs(meetingId: string): Promise<ApiResult<JobListResponse>> {
    return this.request("GET", `/v1/meetings/${enc(meetingId)}/jobs`, (v) => decodeJobList(v, meetingId));
  }

  retryJob(jobId: string): Promise<ApiResult<{ jobId: string; status: string }>> {
    return this.request("POST", `/v1/jobs/${enc(jobId)}/retry`, decodeJobRetry);
  }

  excludeFailed(meetingId: string): Promise<ApiResult<{ excluded: number }>> {
    return this.request("POST", `/v1/meetings/${enc(meetingId)}/jobs/exclude-failed`, decodeExcluded);
  }

  regenerateSummary(meetingId: string): Promise<ApiResult<{ jobId: string | null }>> {
    return this.request("POST", `/v1/meetings/${enc(meetingId)}/summary/regenerate`, decodeJobId);
  }

  /** 確定前の会議・未配置のモデルは 422（サーバー側 §21.3）。 */
  rerunTranscript(meetingId: string, sttModel: string | null): Promise<ApiResult<{ jobsCreated: number }>> {
    return this.request("POST", `/v1/meetings/${enc(meetingId)}/transcript/rerun`, decodeJobsCreated, { sttModel });
  }

  /** 対象は無音判定（skipped）の Chunk だけ。それ以外と merge 前の会議は 422（サーバー側 §21.3）。 */
  transcribeSilentChunk(meetingId: string, source: "mic" | "system", seq: number): Promise<ApiResult<{ jobId: string | null }>> {
    return this.request("POST", `/v1/meetings/${enc(meetingId)}/chunks/${source}/${seq}/transcribe`, decodeJobId);
  }

  getNotes(meetingId: string): Promise<ApiResult<NotesResponse>> {
    return this.request("GET", `/v1/meetings/${enc(meetingId)}/notes`, (v) => decodeNotes(v, meetingId));
  }

  /** If-Match に revision を載せる。不一致は status 409 の失敗として返る。 */
  putNotes(meetingId: string, blocknoteJson: unknown, revision: number, lastAppliedSummaryVersion: number | null): Promise<ApiResult<NotesResponse>> {
    return this.request("PUT", `/v1/meetings/${enc(meetingId)}/notes`, (v) => decodeNotes(v, meetingId),
      { blocknoteJson, lastAppliedSummaryVersion }, { "If-Match": String(revision) });
  }

  /** 取得（POST /v1/models/download）の進行と結果も `downloads` に入る。設定画面はこれを取り直して見る。 */
  getModels(): Promise<ApiResult<ModelsResponse>> {
    return this.request("GET", "/v1/models", decodeModels);
  }

  /** sttModel / llmModel の空文字は「指定を外して自動選定に戻す」。値の検査に通らなければ 422（サーバー側 §21.1）。 */
  putSettings(values: { language?: string; sttModel?: string; llmModel?: string }): Promise<ApiResult<{ updated: string[] }>> {
    return this.request("PUT", "/v1/settings", decodeUpdated, values);
  }

  /**
   * 成功応答は `json as T` で通さず、エンドポイントごとのデコーダ（必須引数）に通す。形が違えば MALFORMED。
   * エラー応答の本文は検証しない（code と error を文字列のときだけ使う）。
   */
  private async request<T>(method: string, path: string, decode: (value: unknown) => T | null, body?: unknown,
    extraHeaders: Record<string, string> = {}): Promise<ApiResult<T>> {
    const url = new URL(path, this.base);
    assertLocalHost(url);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.config.timeoutMs);
    try {
      const headers: Record<string, string> = { Authorization: `Bearer ${this.config.token}`, ...extraHeaders };
      if (body !== undefined) headers["Content-Type"] = "application/json";
      // ブラウザの fetch はメソッドとして呼ぶと Illegal invocation になるため、取り出してから呼ぶ
      const fetchImpl = this.fetchImpl;
      const res = await fetchImpl(url, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
        credentials: "omit",
        redirect: "error",
      });
      let json: unknown = null;
      if (res.status !== 204) {
        try {
          json = await res.json();
        } catch (error) {
          // エラー応答の本文は補足にすぎない。壊れていても読み取りが中断・通信断で失敗しても、本文なしとして status で返す
          // （401 / 503 などの status を TIMEOUT / NETWORK に変えると、呼び出し側の判断が変わる）
          if (res.ok) {
            // 成功応答の本文の読み取り中の中断（タイムアウト）・通信断は外の catch で TIMEOUT / NETWORK にする（成功扱いにしない）
            if (!(error instanceof SyntaxError)) throw error;
            // 壊れた本文。null を値として返さず MALFORMED
            return { ok: false, status: res.status, code: "MALFORMED", message: `malformed body for ${method} ${path}` };
          }
        }
      }
      if (res.ok) {
        const value = decode(json);
        if (value === null) return { ok: false, status: res.status, code: "MALFORMED", message: `malformed body for ${method} ${path}` };
        return { ok: true, value, status: res.status };
      }
      const err = (typeof json === "object" && json !== null ? json : {}) as { code?: unknown; error?: unknown };
      return {
        ok: false,
        status: res.status,
        code: typeof err.code === "string" ? err.code : "UNKNOWN",
        message: typeof err.error === "string" ? err.error : `HTTP ${res.status}`,
      };
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return { ok: false, status: 0, code: "TIMEOUT", message: `timeout after ${this.config.timeoutMs}ms` };
      }
      return { ok: false, status: 0, code: "NETWORK", message: error instanceof Error ? error.message : String(error) };
    } finally {
      clearTimeout(timer);
    }
  }
}

function enc(s: string): string {
  return encodeURIComponent(s);
}
```

---

# 10. ノートの Autosave `src/notes/notes-store.ts`

基本設計 §19。debounce 1〜2 秒で `PUT /notes`、同時に IndexedDB `settings` ストアへ一時保存し、サーバー未起動時の編集を失わない。`409` は上書きせず差分 UI に委ねる。IndexedDB への書き込み（編集の下書き・保存後の控え）は発行順に 1 本ずつ流す。`DraftStore` は完了順を保証しないので、並行に書くと、後から終わった保存後の控え（古い内容）がその間の編集の下書きを上書きし、作り直したインスタンスの `load()` が編集を黙って失う。

エディタは、渡された内容（`state.json`）のオブジェクトをその場で書き換えることがある。`NotesStore` は受け付けた内容の控え（`accepted`）を別に持ち、下書き・`PUT`・保存後の控え・`dispose()` の戻り値はどれもそこから作る。退避分を取り込んだ後に項目を消してよいか（取り込んだ内容がまだ今の内容か）も、表示中の `state.json` ではなくそこと比べる。エディタへ渡したオブジェクトから作ると、まだ返していない（取り消すかもしれない）編集が、鎖に並んだ下書きや、`IdbDraftStore` が読んで判定してから書くまでの下書きに入り、IndexedDB かサーバーに残る。

保存に付ける `revision` は、ノートがまだ無いときもサーバーの `GET` の値を使う。ふつうは 0 だが、同じ ID の会議を前に削除していれば 0 ではない（サーバー §21.3）。「`revision` が 0 より大きければノートがある」とは限らないが、`NotesStore` が `revision > 0` を見る箇所はどれも、空にした編集を未送信と扱う側（置き換える前に確かめる側）に倒れるので、ノートが無くても失うものは無い。

```typescript
// src/notes/notes-store.ts
import type { ApiResult } from "../api/phase2-client";
import type { NotesResponse } from "../api/contracts-phase2";

export type NotesSyncStatus = "idle" | "dirty" | "saving" | "saved" | "offline" | "conflict";

/**
 * NotesStore.importHeldDraft の結果。removed：取り込み、退避先の項目を消した。kept：項目を残した（取り込まなかった・書けなかった・
 * 選んだ後に書き直された・作り直しが始まった）。unsent：今の内容に未送信の編集があるので取り込んでいない（UI が確かめてから呼び直す）
 */
export type HeldImportResult = "removed" | "kept" | "unsent";

/**
 * dispose() の戻り値。新しいインスタンスの load() に渡す。
 * pendingRestore は退避先へ戻せなかった取り込みの項目（NotesStore.pendingRestore）。下書きには書かない（load() が外す）
 */
export interface DraftCarry extends Draft {
  readonly pendingRestore?: { readonly tabId: string; readonly draft: Draft };
}

export interface NotesState {
  readonly meetingId: string;
  readonly json: unknown;
  readonly revision: number;
  readonly lastAppliedSummaryVersion: number | null;
  readonly sync: NotesSyncStatus;
  /** conflict のときサーバー側の最新 */
  readonly serverNotes: NotesResponse | null;
  /**
   * 別タブが退避した未送信の下書き（DraftGuard。load() が読む）。閉じた・落ちたタブの編集もここに残る。
   * このタブの書き込みが別タブの下書きを上書きして退避先へ移したときも、書けた時点で足す（writeDraft。読み込み直さない）。
   * 自動では採用しない。UI が一覧に出し、利用者が中身を見てノートへ取り込む（§15.1 W13）
   */
  readonly heldDrafts: ReadonlyArray<{ readonly tabId: string; readonly draft: Draft }>;
}

/**
 * 判定付きの書き込み。判定と書き込み・退避は 1 つの readwrite トランザクションで行う（別タブの書き込みが間に入らない）。
 * keep が true なら key に書かない。key に書くときは、上書きされる値（stored）を evict が返す項目に移す（null なら移さない）。
 * 退避先（holdKey のオブジェクト）の holdId の項目は、書かなかったうえで holdIfKept なら value にし、
 * それ以外（書いた・保存済みの控えで退避が要らない）は消す。
 * その前に、holdId の項目に値があれば relocateOwn を呼び、返した項目へ移す（null なら移さない）。keep・evict より先に呼ぶ
 */
export interface DraftGuard {
  readonly keep: (stored: unknown) => boolean;
  /** key を上書きするときに呼ぶ。held は同じトランザクションで読んだ退避先の内容（relocateOwn で移した後）。holdId は返さない */
  readonly evict: (stored: unknown, held: Readonly<Record<string, unknown>>) => string | null;
  /**
   * holdId の項目に値があるときに呼ぶ。その値を置き換える・消す前に移す項目を返す（null なら移さない）。holdId は返さない。
   * holdId の項目には、このタブの書かなかった内容（holdIfKept）のほか、別タブが上書きした、このタブの下書き（evict が書いたタブの項目へ移す）が入る。
   * 後者を書いたのが同じ tabId の前のインスタンスなら、その内容はこのインスタンスに無いので、消さずに移す（NotesStore.guardFor）
   */
  readonly relocateOwn: (current: unknown, held: Readonly<Record<string, unknown>>) => string | null;
  readonly holdKey: string;
  readonly holdId: string;
  readonly holdIfKept: boolean;
}

/** IndexedDB の settings ストアのうち使う面。本番は §10.1 の IdbDraftStore。 */
export interface DraftStore {
  get(key: string): Promise<unknown>;
  /**
   * guard を渡したときは DraftGuard のとおりに書く。key に書いたら true、書かなかったら false。
   * NotesStore は常に guard を渡す。guard なし（そのまま書く）はテストの準備用で、戻り値を見ない
   */
  set(key: string, value: unknown, guard?: DraftGuard): Promise<boolean | void>;
  /**
   * 退避先（holdKey のオブジェクト）の holdId の項目を、matches が true のときだけ消す（他の項目には触らない）。
   * 読み取り・判定・書き込みは 1 つの readwrite トランザクション（別タブの退避が間に入らない）。消したら true
   */
  consumeHeld(holdKey: string, holdId: string, matches: (current: unknown) => boolean): Promise<boolean>;
  /**
   * 退避先（holdKey のオブジェクト）へ value を戻す。項目は place が今の退避先を見て選ぶ（他の項目には触らない）。
   * 読み取り・選択・書き込みは 1 つの readwrite トランザクション（別タブの退避が間に入らない）。戻した項目の id を返す
   */
  restoreHeld(holdKey: string, value: unknown, place: (held: Readonly<Record<string, unknown>>) => string): Promise<string>;
}

export interface NotesStoreDeps {
  readonly getNotes: (meetingId: string) => Promise<ApiResult<NotesResponse>>;
  readonly putNotes: (meetingId: string, json: unknown, revision: number, lastApplied: number | null) => Promise<ApiResult<NotesResponse>>;
  readonly drafts: DraftStore;
  readonly debounceMs: number;
  readonly setTimer: (fn: () => void, ms: number) => unknown;
  readonly clearTimer: (handle: unknown) => void;
  readonly onChange: (state: NotesState) => void;
  /** このタブの識別子。ページを開いたときに 1 回作り（crypto.randomUUID()）、作り直したインスタンスにも同じ値を渡す（§15.1 W8） */
  readonly tabId: string;
  /**
   * 下書き・保存後の控え（IndexedDB）の書き込みの失敗。状態は変えない（保存後の控えならサーバーには保存済み。
   * 編集の下書きなら、メモリ上の編集はこのインスタンスの debounce の保存でサーバーへ送る）。
   * 保存の前に dispose() すると debounce の保存は止まるので、書けなかった下書きは dispose() の戻り値で
   * 新しいインスタンスの load() へ渡す（§15.1 W8）
   */
  readonly onError?: (error: Error) => void;
}

export interface Draft {
  readonly json: unknown;
  readonly revision: number;
  readonly lastAppliedSummaryVersion: number | null;
  readonly savedAt: number;
  /**
   * この revision の内容をサーバーへ送信済みか。true は「保存済みの控え」、
   * false と未設定は「未送信の編集」。optional なのは、このフィールドを持たない
   * 旧ビルドの下書きを isDraft で弾いて未送信の編集を失わないため（未設定は未送信として扱う）。
   */
  readonly saved?: boolean;
  /** 書いたタブ（NotesStoreDeps.tabId）。未設定は旧ビルドの下書き（別タブのものとして扱う） */
  readonly writer?: string;
  /**
   * 書き込みごとに一意な識別子（nextWriteId）。同じタブが同じ revision・同じミリ秒に書いた 2 つの下書きを見分ける（sameDraft）。
   * 未設定は旧ビルドの下書き
   */
  readonly writeId?: string;
  /**
   * 書いた時点で、最初のノートを作る PUT が届いたか分からなかったか（NotesStore.creatingNotes）。未送信の編集の下書きだけに付ける。
   * 作り直した・読み込み直したインスタンスの load() がサーバーに届かないとき、これを見て creatingNotes を戻す（hasUnsentEdits）。
   * 下書きのキーの値のほか、このタブの退避先の項目（書かなかった印付きの書き込み・別タブが移した前のインスタンスの下書き。印を保つ）も見る。
   * ページを読み込み直して tabId が変わると前のページの項目を見分けられないので、下書きを開いたとき・読み込み中に編集が入ったときは
   * 退避先のどの項目の印も見る。
   * 下書きのキー・退避先のどちらかを読み直しても読めなければ、読めなかった値に印があったかもしれないので、値を見ずに戻す。
   * 読み込みに失敗してから読み直しの結果が分かるまで（失敗を知らせる onError の中を含む）に書いた下書きにも付ける（NotesStore.readUnsettled）。
   * その下書きを書いたインスタンスも、読み直しで印の無い値を読んだ後まで creatingNotes を立てたままにする（NotesStore.settleRead）。
   * 付けないと、新しいインスタンスは空にした編集（revision 0）を失うもののない内容とみなす
   */
  readonly creatingNotes?: boolean;
}

function isDraft(v: unknown): v is Draft {
  return typeof v === "object" && v !== null && "json" in v && typeof (v as { revision?: unknown }).revision === "number";
}

/**
 * IndexedDB の下書きが carry より新しいか。下書きのキーは会議ごとに 1 つで、別タブも同じキーに書く。
 * revision が進んでいるか、同じ revision で後から書かれていれば新しい（同じ時刻は新しくない＝自分の前のインスタンスの古い下書きは上書きする）
 */
function isNewerDraft(stored: unknown, carry: Draft): boolean {
  if (!isDraft(stored)) return false;
  if (stored.revision !== carry.revision) return stored.revision > carry.revision;
  return typeof stored.savedAt === "number" && stored.savedAt > carry.savedAt;
}

/** 書き込みの通し番号。ページ（モジュール）で 1 つなので、同じ tabId で作り直したインスタンスどうしでも重ならない */
let writeSeq = 0;

/** 書き込みごとに一意な識別子。tabId はページごとに一意なので、タブをまたいでも重ならない */
function nextWriteId(tabId: string): string {
  writeSeq += 1;
  return `${tabId}:${writeSeq}`;
}

/** 下書きの書き込みの識別。値で比べる（IndexedDB は読むたびに別のオブジェクトを返す） */
interface DraftIdentity {
  readonly writer: string | undefined;
  readonly writeId: string | undefined;
  readonly revision: number;
  readonly savedAt: number;
}

function identityOf(draft: Draft): DraftIdentity {
  return { writer: draft.writer, writeId: draft.writeId, revision: draft.revision, savedAt: draft.savedAt };
}

/** 同じ書き込みか。writeId まで比べる（別タブが同じ revision・同じ時刻に書き直した下書きを、採用・選択した下書きと取り違えない） */
function sameDraft(stored: Draft, id: DraftIdentity): boolean {
  return stored.writer === id.writer && stored.writeId === id.writeId && stored.revision === id.revision && stored.savedAt === id.savedAt;
}

/**
 * ノートの内容が同じか（importHeldDraft が、取り込んだ内容が後の編集で置き換わっていないかを見る）。
 * JSON として比べ、オブジェクトのキーの順序は見ない（エディタが読み込んだ内容を作り直して返すと順序が変わりうる）。配列の順序は見る。
 * それ以外の違い（既定値の補完・ブロック ID の振り直し）は別の内容とみなす。迷ったら項目を残す側に倒し、重複は出ても内容は失わない
 */
function sameContent(a: unknown, b: unknown): boolean {
  return contentKey(a) === contentKey(b);
}

/**
 * sameContent が比べる値（キーを並べ替えた JSON）。applyDraft のエコーの判定が、エディタに渡した内容を渡した時点で控えるのにも使う。
 * undefined などの JSON にならない値は undefined になる（その値どうしは同じ内容とみなす）
 */
function contentKey(value: unknown): string | undefined {
  return JSON.stringify(value, sortKeys);
}

/** JSON.stringify の replacer。配列以外のオブジェクトのキーを並べ替える（戻した値の中も同じ replacer で書き出される） */
function sortKeys(_key: string, value: unknown): unknown {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return value;
  return Object.fromEntries(Object.entries(value).sort(([x], [y]) => (x < y ? -1 : x > y ? 1 : 0)));
}

/**
 * writer の無い旧ビルドの下書きを退避する項目（の先頭）。tabId は crypto.randomUUID() なので、この文字列と重ならない。
 * 旧ビルドの下書きはどのタブが書いたか分からないので、別の下書きは別の項目（legacyHoldId）に移す
 */
const LEGACY_HOLD_ID = "legacy";
/** load() が読めなかった自分のタブの下書きを退避する項目の接尾辞（evictionHoldId の includeOwn）。一覧では別タブの項目と同じに出る */
const UNREAD_HOLD_SUFFIX = ":unread";

/**
 * 下書きのキーを上書きするとき、上書きされる値を退避先のどの項目に移すか（移さないなら null）。
 * 別タブの未送信の下書きは、revision・時刻が carry や新しい編集より古く見えても、その編集が他のどこにも無いことがある
 * （別の版の上で独立に編集して、送る前にタブが落ちた）。順序では捨てず、書いたタブの項目に移す。
 * 移さないのは、内容がこのインスタンスに入っていると分かっている下書きと、保存済みの控え（saved: true。サーバーにある）。
 * 前者は自分のタブの下書き（前のインスタンスのものを含め、内容はメモリ上の最新か carry に入っている。load() が読んで採用する前の
 * 前のインスタンスの下書きは除く。下の includeOwn）と、
 * load() が採用した下書き（adopted。別のタブ・前のページの下書きを、このインスタンスがエディタに読み込んで送る。識別に加えて内容と
 * 要約の版も比べる。isAdoptedDraft）。
 * adopted を移さないのは、書いたタブが閉じたと分かるからではない（開いたままかもしれない）。採用は load() の早期リターン
 * （dispose・読み込み中の編集）の後でだけ記録し、その後のどの分岐も下書きの内容をエディタに入れるので、上書きされるその値は
 * このインスタンスが持っている。書いたタブが開いたままなら、その内容はそのタブのメモリにもあり、そのタブの後の書き込みは
 * 別の writeId になって sameDraft に当たらず、上書きするときは退避先へ移す。両方から消えるのは、利用者が差分 UI で
 * 採用した内容を捨てたときだけ（明示の操作）。
 * adopted を移すと、書いたタブが閉じていれば項目を消す者がおらず、取り込み済みの内容が以後の heldDrafts に出続ける。
 * 同じタブの項目に後から書かれた退避分があれば、それを残して上書きされる値は移さない。上書きされる値の方が後の書き込みでも、
 * 前の退避分の内容を含むとは限らない（同じ tabId で作り直したインスタンスは採用するまで前の内容を持たない）ので、
 * 重ねるのは内容と要約の版が同じとき（sameBody）だけで、違えば空いている次の項目へ移して両方を残す
 * （順序は同じタブの中だけで、writeId の通し番号で比べる。writeOrder。時刻は時計の巻き戻しで逆転しうるので比べない。
 * タブをまたいだ順序では内容の包含は分からない。writeId が無いなど順序が分からなければ、どちらも捨てずに別の項目へ移す。
 * writer の無い旧ビルドの下書きはどのタブのものか分からないので比べず、下書きごとに別の項目へ移す。legacyHoldId）
 * includeOwn は load() が下書きのキーの読み込みに一度でも失敗したとき（draftUnread。読み直しが成功しても、書けるまで続ける）。自分のタブの下書き（前のインスタンスが書いたもの）も、
 * 内容がこのインスタンスに入っている根拠が無いので移す。load() が読んだがまだ採用していない下書き（loadedDraft。読み込み中に編集が入ると
 * 採用しない）を上書きするときも、その下書きに限って includeOwn にする（作り直したインスタンスは空で始まり、採用するまで内容を持たない）。
 * 移す先は自分のタブの項目（holdId）とは別の項目（UNREAD_HOLD_SUFFIX）。
 * 自分のタブの項目は、書けた書き込みが同じトランザクションで消す（DraftGuard.holdIfKept）ので、そこへ移すとすぐに消える
 */
function evictionHoldId(stored: unknown, tabId: string, held: Readonly<Record<string, unknown>>, adopted: Draft | null, includeOwn = false): string | null {
  if (!isDraft(stored) || stored.saved === true || (stored.writer === tabId && !includeOwn)) return null;
  if (isAdoptedDraft(stored, adopted)) return null;
  if (stored.writer === undefined) return legacyHoldId(stored, held);
  const id = stored.writer === tabId ? `${tabId}${UNREAD_HOLD_SUFFIX}` : stored.writer;
  const existing = held[id];
  if (!isDraft(existing)) return id;
  const order = writeOrder(existing, stored);
  // 順序が分からなければ、どちらかを捨てずに空いている次の項目へ移す（id:1, id:2, ...）
  if (order === null) return vacantHoldId(id, stored, held);
  // 退避分の方が後なら上書きされる値は移さない。同じタブの項目は、そのタブの書き込み（holdIfKept）か、より後の値の退避で
  // 置き換わるので、退避分より前の値が下書きのキーに残っている経路は無い
  if (order > 0) return null;
  // 後の書き込みでも、前の退避分の内容を含むとは限らない（同じ tabId で作り直したインスタンスは、採用するまで前の内容を持たない）。
  // 重ねるのは内容と要約の版が同じとき（重ねても失うものが無い）だけ。違えば空いている次の項目へ移して両方を残す
  return sameBody(existing, stored) ? id : vacantHoldId(id, stored, held);
}

/**
 * 同じタブの 2 つの書き込みのどちらが後か（正なら a が後、0 は同じ書き込み）。writeId の通し番号（nextWriteId）で比べる。
 * savedAt（Date.now()）は時計の巻き戻し・調整で逆転しうるので使わない。通し番号はページ（tabId）ごとに単調に増える。
 * 書いたタブが違う、または writeId が無い・読めない（writeId の無いビルドの下書き）ときは順序が分からないので null
 */
function writeOrder(a: Draft, b: Draft): number | null {
  if (a.writer === undefined || a.writer !== b.writer) return null;
  const x = writeSeqOf(a);
  const y = writeSeqOf(b);
  if (x === null || y === null) return null;
  return x - y;
}

/** writeId（`${writer}:${通し番号}`）の通し番号。形が違えば null */
function writeSeqOf(draft: Draft): number | null {
  if (draft.writer === undefined || typeof draft.writeId !== "string") return null;
  const prefix = `${draft.writer}:`;
  if (!draft.writeId.startsWith(prefix)) return null;
  const seq = Number(draft.writeId.slice(prefix.length));
  return Number.isSafeInteger(seq) ? seq : null;
}

/**
 * 旧ビルドの下書き（writer が無い）を移す項目。別の旧ビルドの下書き（別タブのものかもしれない）が入っている項目には重ねず、
 * 空いている次の項目（legacy, legacy:1, ...）に移す。savedAt では比べない（同じタブのものと分からなければ、時刻の大小で内容の包含は分からない）。
 * 同じ下書き（書き込みの識別・内容・要約の版が同じ）が入っている項目があれば、その項目に移す（同じ内容を 2 件に増やさない）
 */
function legacyHoldId(stored: Draft, held: Readonly<Record<string, unknown>>): string {
  return vacantHoldId(LEGACY_HOLD_ID, stored, held);
}

/**
 * base から始まる項目（base, base:1, ...）のうち、stored を重ねずに移せる最初の項目。下書きが入っていない項目か、
 * 同じ下書き（書き込みの識別・内容・要約の版 lastAppliedSummaryVersion が同じ）が入っている項目を返す（legacyHoldId と、順序の分からない同じタブの下書き。evictionHoldId）。
 * 要約の版が違えば別の項目に移す（重ねると、退避分を取り込んだときに引き継ぐ版を失う。importHeldDraft）
 */
function vacantHoldId(base: string, stored: Draft, held: Readonly<Record<string, unknown>>): string {
  for (let n = 0; ; n += 1) {
    const id = n === 0 ? base : `${base}:${n}`;
    const existing = held[id];
    if (!isDraft(existing)) return id;
    if (sameDraft(existing, identityOf(stored)) && sameBody(existing, stored)) return id;
  }
}

/**
 * load() が採用した下書き（adopted）と同じ書き込みか。識別（sameDraft）に加え、内容と要約の版も比べる（vacantHoldId と同じ比較）。
 * writer・writeId の無い旧ビルドの下書きは識別が revision と時刻だけなので、別の旧ビルドのタブが同じ識別で書いた別の内容を
 * 採用した下書きと取り違えて、退避せずに上書きしてしまう
 */
function isAdoptedDraft(stored: Draft, adopted: Draft | null): boolean {
  return adopted !== null && sameDraft(stored, identityOf(adopted)) && sameBody(stored, adopted);
}

/** 内容（sameContent）と要約の版 lastAppliedSummaryVersion が同じか。書き込みの識別は見ない */
function sameBody(a: Draft, b: Draft): boolean {
  return sameContent(a.json, b.json) && a.lastAppliedSummaryVersion === b.lastAppliedSummaryVersion;
}

type HeldEntry = NotesState["heldDrafts"][number];

/**
 * 一覧（heldDrafts）に退避分を足す。同じ項目があれば後の書き込み（writeOrder）を残す。順序が分からなければ足した方にする
 * （evictionHoldId は順序の分からない下書きを別の項目へ移すので、同じ項目に来るのは退避先に書いた方）
 */
function withHeld(list: NotesState["heldDrafts"], entry: HeldEntry): NotesState["heldDrafts"] {
  const existing = list.find((h) => h.tabId === entry.tabId);
  if (existing === undefined) return [...list, entry];
  const order = writeOrder(existing.draft, entry.draft);
  if (order !== null && order > 0) return list;
  return list.map((h) => (h.tabId === entry.tabId ? entry : h));
}

/**
 * 書き込みに失敗した編集と、書かずに持った編集（writeDraft の hold）を書き直すまでの待ち時間。
 * この回数で止める（以後は次の編集か dispose() の引き継ぎに任せる）。書き直せたら、印の書き込みの失敗で止めた保存も再開する（retryHeldEdit）
 */
const HELD_EDIT_RETRY_DELAYS_MS: readonly number[] = [1_000, 5_000, 30_000];

/**
 * 最初のノートを作る PUT の前の印の書き込み（doSave）が続けて失敗したとき、保存を試す回数の上限。予約し直すのは書き込みを待つ間に編集
 * （失敗を知らせる onError の中の編集、エディタのエコーを含む）が入ったときだけで、入らなければ 1 回の失敗で offline にし、
 * 下書きの書き直し（scheduleHeldRetry。1・5・30 秒後で、onError は呼ばない）が成功したら再開する（retryHeldEdit が resume() を呼ぶ）。
 * 尽きたら印を書きにいかずに offline で止め、書き込みの失敗を知らせる onError の外の編集か resume()（書き直しの成功を含む）を待つ（その onError の中の編集と、今の内容をそのまま返したエディタのエコーでは試し直さない。
 * 尽きた後のエコーは何もしない（dirty にせず、知らせず、保存も予約しない）。markWriteFailures）。数えるのは、今の編集の世代（markWriteGeneration）で始めた書き込みの失敗だけ
 */
const MARK_WRITE_ATTEMPTS = 3;

/**
 * writeDraft の結果。"written" は下書きのキーに書けた。"held" は別タブの新しい下書きがあって下書きのキーには書かず、
 * 未送信の下書きとしてこのタブの退避先に書いた（IndexedDB に残る）。"unwritten" はどちらにも書いていない
 * （書き込みの失敗・書かずに持った hold・控え（saved: true）を書かなかったとき）。内容は unwrittenDraft にだけある
 */
type DraftWriteResult = "written" | "held" | "unwritten";

export class NotesStore {
  private state: NotesState;
  /**
   * エディタに渡した内容（state.json）の contentKey。state.json を置き換えるたびに、渡す前に控える（コンストラクタ・set()・applyDraft・acceptServer）。
   * applyDraft のエコーの判定は this.state.json ではなくこれと比べる。onChange で渡した state.json はこのインスタンスが持つ
   * オブジェクトそのもので、エディタがその場で書き換えると this.state.json も書き換わり、書き換えた後の内容を返す編集をエコーと取り違える
   */
  private shownContent: string | undefined;
  /**
   * 受け付けた最新の内容の控え。state.json と同じ内容の別のオブジェクトで、エディタにも UI にも渡さない（shownContent と同じところで置き換える）。
   * 下書き・控え・PUT・dispose() の戻り値の内容は、state.json ではなくここから取る（取り込んだ下書きがまだ今の内容かも、ここと比べる。holdsImported）。state.json から取ると、エディタがその場で書き換えて
   * まだ返していない（取り消すかもしれない）内容が、鎖に並んだ下書き・書き込み中の下書き・送信に入り、IndexedDB かサーバーに残る。
   * この値は書き換えずに置き換えるだけなので、書き込みごとに写し取る必要はない
   */
  private accepted: unknown = null;
  private timer: unknown = null;
  private inflight: Promise<void> | null = null;
  /**
   * 空でない内容で最初のノートを作る PUT（revision 0）を送り、サーバーにノートができたかがまだ分からないか。
   * 応答が返るまでに加え、成功以外の応答（NETWORK・TIMEOUT・5xx に加え 4xx も。4xx はその PUT を断っただけで、前の作成の PUT が
   * 届いたかは教えない）の後も true のまま。後の PUT が成功するか、load() が読んだサーバーの内容がノートのある revision（> 0）だったら false に戻す
   * （読んだ下書きが revision 0 のまま差分 UI になるときは戻さない。その下書きを空にした編集は、届いた作成の PUT が作ったノートを消す未送信の編集）。
   * load() が revision 0（ノートが無い）を読んでも下ろさない。届いたか分からない作成の PUT は、その読み込みの後に確定しうる（サーバーの処理が
   * 応答のタイムアウトより遅れたなど）。下ろすと、その後に空にした編集を失うもののない内容とみなす。
   * その間に内容を空（null）に戻した編集は、サーバーにできたかもしれない内容を取り消す未送信の編集になる（hasUnsentEdits）。
   * 立っている間に revision 0 の PUT を送るときは、送る前に今の内容の下書きを印付きで書き直し、書けなければ送らない（doSave）。
   * 立っている間に書いた未送信の下書き（carry を含む）にも Draft.creatingNotes を付け、作り直した・読み込み直したインスタンスの
   * load() はその下書きから戻し、サーバーがノートのある revision（> 0）を返したときだけ下ろす（届かなかった・revision 0 を返したとき、
   * revision 0 の下書きのまま差分 UI になったときは戻したまま。
   * revision 0 は作成の PUT が届かなかったことを教えない）。
   * 別タブの印の付いた退避分を取り込んだときも立てる（importHeldDraft）
   */
  private creatingNotes = false;
  /**
   * load() が下書きのキーか退避先の読み込みに失敗し、読み直しの結果がまだ分からない間 true（creatingMark・hasUnsentEdits は
   * creatingNotes と同じく扱う）。読み直しても読めなければ load() が creatingNotes を立てるが、それは失敗を知らせる onError の後になる。
   * onError の中の編集（setDraft(null) など）と読み直しを待つ間の編集の下書きに印が無いと、読み込み直した・作り直したインスタンスの
   * load() はその下書きから印を戻せず、空にした編集を失うもののない内容とみなす。失敗を onError に渡す前に立て、読み直しで読めたら下ろす
   * （読めた値で印を決める。下書きのキーを読み直す前にこのインスタンスの印付きの書き込みが入っていれば、その印も戻す。断る側に倒す）
   */
  private readUnsettled = false;
  /**
   * readUnsettled だけを理由に印を付けて下書きを書いたか（creatingMark）。読み込みの結果が分かったとき（settleRead）、
   * 立っていれば creatingNotes を立てる。その下書きは印付きでキーに残り、読み込み直した・作り直したインスタンスは印を戻して
   * 空にした編集を断る。読み直しで印の無い項目だけを読んだからと下ろすと、このインスタンスだけが確かめずに置き換え、結果が読み込み直すかで変わる
   */
  private markedWhileUnsettled = false;
  /**
   * 下書き・控えの書き込みを発行順に 1 本ずつ流す鎖。DraftStore は書き込みの完了順を保証しないので、
   * 保存後の控え（古い json）が後から終わって、その間に入った編集の下書きを上書きしないようにする。
   * 失敗は writeDraft の中で onError に渡すので、この鎖は reject しない
   */
  private draftWrites: Promise<void> = Promise.resolve();
  /** 鎖に残っている書き込みの数。0 のときは同期的に書き始める */
  private pendingDraftWrites = 0;
  /**
   * 最後に流した書き込みが失敗していれば、その下書き・控え（IndexedDB に入るはずだった内容）。成功すれば null に戻す。
   * 書き込みは発行順に流し、最後の書き込みは常にメモリ上の最新の状態を書くので、鎖が空になった時点で
   * 「IndexedDB に無い最新の内容」を表す。dispose() が返し、作り直したインスタンスの load() が引き継ぐ。
   * load(carry) で引き継いだ内容も、このインスタンスの書き込みが成功するまでここに持つ（その前にもう一度作り直されても失わない）
   */
  private unwrittenDraft: Draft | null = null;
  /**
   * 下書きの書き込みの失敗を onError に知らせている間の状態（知らせていなければ null）。"retry" は、前の失敗の onError の中で
   * 入った編集の書き込みも失敗したとき。その onError の中の編集は書かずにメモリ（unwrittenDraft）に持つ（applyDraft）。
   * 書くと、書き込みが失敗し続ける間、失敗 → onError → setDraft → 書き込み → 失敗 … の連鎖が止まらない
   */
  private reportingWriteFailure: "first" | "retry" | null = null;
  /** dispose() が返した後の編集を onError に知らせている間（applyDraft）。その onError の中の setDraft は知らせ直さない */
  private reportingDisposedEdit = false;
  /** 書き込みに失敗した・書かずに持った編集の書き直しの予約と、予約した回数（scheduleHeldRetry）。書けたとき・dispose() で予約を消す */
  private heldRetryTimer: unknown = null;
  private heldRetries = 0;
  /**
   * doSave の印の書き込みが続けて失敗した回数。MARK_WRITE_ATTEMPTS に達したら、doSave は印を書きにいかずに offline にする。
   * 印を書けた（"written"・"held"）か印の要らない保存に進んだら 0 に戻し、書き込みの失敗を知らせる onError の外の編集（applyDraft。今の内容と要約の版をそのまま返したエコーは除く）と
   * resume()（サーバーの復帰と、下書きの書き直しの成功で呼ぶ）でも 0 に戻す（後の利用者の編集・復帰・書き直しで、また保存を試す）。onError の中の編集では戻さない：その編集も保存を予約するので、
   * onError が毎回編集すると、書き込みが失敗し続ける間、印の書き込み → 失敗 → onError → 編集 → 保存 → 印の書き込み … が止まらない
   */
  private markWriteFailures = 0;
  /**
   * markWriteFailures を 0 に戻す編集・resume() のたびに進める世代。doSave は印の書き込みを始めるときの世代を控え、失敗が同じ世代のときだけ数える。
   * 書き込みを待つ間に入った編集が数え直した後、その前に始めた書き込みの失敗を数えると、後の編集が試せる回数を前の書き込みが使ってしまう
   */
  private markWriteGeneration = 0;
  /**
   * importHeldDraft が退避先の項目を消して確かめ直し、必要なら戻すまでの間（consumeHeld の呼び出しから restoreHeld の決着まで）。
   * 間に並んだ下書きの書き込みは、これが決着するまで書き始めない（writeDraft の run）。IndexedDB は先に作ったトランザクションから
   * 順に流すので、待たずに書き込みのトランザクションを作ると、項目を消した後・戻す前にこのタブの下書き（取り込んだ内容）を上書きし、
   * 戻すのが失敗すると取り込んだ内容は IndexedDB のどこにも残らない。
   * 取り込みは重なりうる（同じ内容の別の項目・続けて押した取り込み）ので、決着していない取り込みをすべて持ち、書き込みは全部の決着を待つ。
   * 1 つだけを持つと、後から始めた取り込みが先に決着した時点で、前の取り込みが消して戻す前の書き込みを通してしまう
   */
  private readonly heldSettling = new Set<Promise<void>>();
  /**
   * importHeldDraft が退避先へ戻せなかった項目（戻せていれば null）。取り込んだ内容は、まだこのタブの下書き（IndexedDB）に残っている。
   * 次の下書きの書き込みは、上書きする前に戻し直し、戻せなければ書かずに失敗として扱う（取り込んだ内容を下書きに残す）。
   * 戻せないまま作り直すときは dispose() の戻り値で引き継ぐ（DraftCarry）。引き継がないと、新しいインスタンスの load(carry) が
   * このタブの下書き（取り込んだ内容）を退避せずに上書きする
   */
  private pendingRestore: { readonly tabId: string; readonly draft: Draft } | null = null;
  /**
   * load(carry) で引き継いだ carry。以後このインスタンスの書き込みは、IndexedDB に別タブの carry より新しい下書きがあれば
   * 上書きせず、未送信の内容をこのタブの退避先に書く（guardFor）。引き継ぎがなければ null で、書き込みは常に上書きする
   * （上書きされる別タブの未送信の下書きは、どちらでも退避先に移す）
   */
  private protectBase: Draft | null = null;
  /**
   * load() が IndexedDB から読んでエディタに採用した下書き（carry が無いときだけ）。上書きしても退避先へ移さない（evictionHoldId）。
   * 別タブがその後に書き直していれば、値が変わるので移す。識別だけでなく内容と要約の版も持ち、照合する（isAdoptedDraft）。
   * writer・writeId の無い旧ビルドの下書きは識別が revision と時刻だけで、別の旧ビルドのタブが同じ識別で別の内容を書きうる。
   * load() が state に渡す json と同じ参照を持つと、エディタが書き換えたときに照合が外れるので、複製して持つ
   */
  private adoptedDraft: Draft | null = null;
  /**
   * load() が下書きのキーの読み込みに一度でも失敗した（失敗を onError へ知らせる前に立てる。読み直しが成功しても下ろさない）。
   * 読めなかった下書きは、どのタブのものでも未送信の内容でありうる。
   * 下書きのキーへ最初に書けるまで、上書きされる未送信の下書きを自分のタブのものも退避先へ移す（evictionHoldId の includeOwn）
   */
  private draftUnread = false;
  /**
   * load() が下書きのキーから読み、まだ採用していない下書き（carry が無いときだけ）。採用する（adoptedDraft）か、書けた書き込みが
   * 上書きして退避先へ移すまで、自分のタブの下書き（前のインスタンスが書いたもの）でも上書きするときに移す（evictionHoldId の includeOwn）。
   * 読み込み中に編集が入って採用しなかったとき、読んだ内容はこのインスタンスのメモリに無い（作り直したインスタンスは空で始まる）。
   * このインスタンスの書き込みが一度でも書けた後に読んだ値は記録しない（draftWritten。下書きのキーにはこのインスタンスの内容か、
   * 別タブの後の下書きがある。記録すると自分の書き込みを退避先へ重ねて出す）
   */
  private loadedDraft: DraftIdentity | null = null;
  private draftWritten = false;
  /**
   * このインスタンスが振る最初の書き込みの通し番号（nextWriteId）。通し番号はページで 1 つなので、これ以上の番号を持つ
   * このタブの下書きはこのインスタンスが書いた（内容はメモリ上の最新に入っている）。これより前は同じ tabId の前のインスタンスのもの（ownsDraft）
   */
  private readonly writeSeqFloor = writeSeq + 1;
  /**
   * load() の最初から一覧（heldDrafts）を組み立てるまで true。この間に書き込みが別タブの下書きを退避先へ移したら、
   * state は変えずに evictedWhileLoading に貯め、load() が一覧に足す。state を変えると load() が「読み込み中に編集が入った」と
   * みなし（changedWhileLoading）、carry もサーバーの内容も採用しない。load() が途中で投げたら true のままで、以後の退避は
   * 一覧に出ない（作り直したインスタンスの load() が退避先から読む）
   */
  private loading = false;
  private evictedWhileLoading: HeldEntry[] = [];
  private disposed = false;
  /** dispose() の開始後に入った編集がある。書き込みは鎖に足し（IndexedDB にも残す）、dispose() の戻り値でも引き継ぐ */
  private editedWhileDisposing = false;
  /** dispose() が戻り値を返した。以後の編集は誰にも引き継がれないので、受け付けずに onError へ知らせる */
  private handedOff = false;

  constructor(private readonly deps: NotesStoreDeps, meetingId: string) {
    this.state = { meetingId, json: null, revision: 0, lastAppliedSummaryVersion: null, sync: "idle", serverNotes: null, heldDrafts: [] };
    this.shownContent = contentKey(null);
  }

  get current(): NotesState {
    return this.state;
  }

  private draftKey(): string {
    return `notes:${this.state.meetingId}`;
  }

  /** 退避先。タブごとの項目（tabId → Draft）を持つ 1 つのオブジェクト */
  private heldKey(): string {
    return `notes:${this.state.meetingId}:held`;
  }

  /**
   * 書き込みの判定。すべての書き込み（protectBase が無い通常の setDraft・控えも）に付ける。
   * - protectBase があるとき：別タブ（writer が違う）の、carry より新しい下書き（isNewerDraft）は上書きしない。
   *   書かなかった未送信の内容は退避先へ、保存済みの控え（saved: true）はサーバーにあるので退避しない
   * - 上書きするとき：上書きされる別タブの未送信の下書き（別タブが load(carry) で書いた carry を含む）を、そのタブの項目に移す
   *   （evictionHoldId）。protectBase の有無も revision の大小も問わない。自分のタブの下書きは移さずに上書きする
   *   （load() が読めなかった・読んで採用していない下書きは、自分のタブのものでも移す。draftUnread・loadedDraft）
   */
  private guardFor(draft: Draft): DraftGuard {
    const base = this.protectBase;
    const tabId = this.deps.tabId;
    return {
      keep: (stored) => base !== null && isDraft(stored) && stored.writer !== tabId && isNewerDraft(stored, base),
      // draftUnread・loadedDraft はトランザクションの中で読む（書き込みは鎖で直列。最初の書き込みが成功して戻した後の書き込みは移さない）
      evict: (stored, held) => evictionHoldId(stored, tabId, held, this.adoptedDraft, this.draftUnread || this.isUnadoptedRead(stored)),
      // 自分のタブの項目にある、このインスタンスが内容を持たない下書きは、置き換える・消す前に {tabId}:unread へ移す（一覧に出す）。
      // 別タブが上書きした前のインスタンスの下書きがここに入る（evictionHoldId は書いたタブの項目へ移す）。消すと、作り直した
      // インスタンスはその内容を持たず、load() は自分のタブの項目を一覧に出さないので、どこにも残らない
      relocateOwn: (current, held) => (!isDraft(current) || this.ownsDraft(current) ? null : vacantHoldId(`${tabId}${UNREAD_HOLD_SUFFIX}`, current, held)),
      holdKey: this.heldKey(),
      holdId: tabId,
      holdIfKept: draft.saved !== true,
    };
  }

  /**
   * 下書きの内容がこのインスタンスのメモリ上の最新に入っているか（relocateOwn）。このタブの書き込みのうち、このインスタンスが書いたもの
   * （writeSeqFloor 以上の通し番号）、引き継いだ carry（protectBase）、load() が採用した下書き（adoptedDraft）。
   * 迷ったら false（移す側に倒す。重複は出ても内容は失わない）
   */
  private ownsDraft(draft: Draft): boolean {
    if (draft.writer !== this.deps.tabId) return false;
    const seq = writeSeqOf(draft);
    if (seq !== null && seq >= this.writeSeqFloor) return true;
    if (this.protectBase !== null && sameDraft(draft, identityOf(this.protectBase))) return true;
    return isAdoptedDraft(draft, this.adoptedDraft);
  }

  /** load() が読んで、まだ採用していない下書きか（loadedDraft） */
  private isUnadoptedRead(stored: unknown): boolean {
    return this.loadedDraft !== null && isDraft(stored) && sameDraft(stored, this.loadedDraft);
  }

  /**
   * 起動時：IndexedDB の下書きとサーバーの両方を見て、新しい方を採用する。
   * carry は作り直す前のインスタンスの dispose() の戻り値。IndexedDB に書けなかった最新の内容なので、IndexedDB の下書きより優先する
   */
  async load(handoff: DraftCarry | null = null): Promise<void> {
    let carry: Draft | null = null;
    if (handoff !== null) {
      const { pendingRestore, ...draftOnly } = handoff;
      carry = draftOnly;
      // 下の writeDraft(carry) より前に入れる。carry の書き込みも、戻せなかった項目を戻してから上書きする
      if (pendingRestore !== undefined) this.pendingRestore = pendingRestore;
    }
    // 読み込み中（下の await の間）に setDraft が入ったら、読んだ内容で上書きしない。set() は毎回新しい state を作るので参照で比べる。
    // 入った編集は setDraft が下書き（saved: false）に書いて保存を予約済み。revision が古ければ 409 → 差分 UI になり、編集は失われない
    const loadingFrom = this.state;
    const changedWhileLoading = (): boolean => this.state !== loadingFrom;
    this.loading = true;
    // 引き継いだ内容は IndexedDB に無い。下書き・控えの書き込みが成功するまで持ち、その前の dispose() が返せるようにする。
    // 最初の await より前に入れる（load の途中で dispose() されても返す）。carry が null なら触らない。
    // 同じく最初の await より前に IndexedDB へ書き始める。書かないと、編集もサーバーへの保存もないまま閉じたとき
    // 引き継いだ内容がどこにも残らない。成功すれば writeDraft が unwrittenDraft を null に戻し、失敗すれば carry のまま onError に渡す。
    // carry は作り直しを待つ間の古い内容で、その間に別タブが同じキーへ新しい下書きを書いていることがある。
    // 比べてから書く（guardFor。判定と書き込み・退避は DraftStore の 1 つのトランザクション）。新しい下書きがあれば上書きせず、
    // carry をこのタブの退避先に書く（タブが落ちても残る）。carry は unwrittenDraft にも持ったまま（dispose() が返す）。
    // 以下の判定も carry で行い、revision が古ければ conflict で差分 UI になる。以後の保存・控えの書き込みも同じ判定を通す
    if (carry !== null) {
      this.unwrittenDraft = carry;
      this.protectBase = carry;
      // carry の creatingNotes は書き始める前に戻す。drafts.set が同期的に投げると、onError の中の編集（setDraft）がこの中で
      // 書き込みを並べる。戻す前だと、その下書きに印が付かず、読み込み直したインスタンスは印を戻せない（下の下書きからの戻しと同じ条件）
      if (carry.saved !== true && carry.creatingNotes === true) this.creatingNotes = true;
      void this.writeDraft(carry);
    }
    // read が null なら下書きのキーを読めなかった（1 回読み直しても失敗した）。読み直しで読めた空の下書きとは分けて扱う（下の creatingNotes の戻し）
    const read = carry !== null ? { value: carry } : await this.readDraftForLoad();
    const draft = read !== null && isDraft(read.value) ? read.value : null;
    // 前のインスタンスが最初のノートを作る PUT の届いたかを確かめられないまま書いた下書き（carry を含む）なら、creatingNotes を戻す。
    // 退避先を読む前に戻す：この後の await の間の書き込み（退避先の読み込みの失敗を知らせる onError の中の編集、読み込み中の編集）も
    // 下書きに印を付け（creatingMark）、印の付いた下書きを印の無い下書きで上書きしない。戻さないと、空にした編集（revision 0）を
    // 失うもののない内容とみなし、importHeldDraft が確かめずに置き換える。読み込み中に編集が入って以下を適用しなかったとき
    // （changedWhileLoading）も戻したまま。下ろすのはサーバーの状態が分かったとき（下の res.ok でノートのある revision を読んだ後、doSave の成功）だけ。
    // carry は上で書き始める前に戻してある（ここでは同じ値をもう一度立てるだけ）
    if (draft !== null && draft.saved !== true && draft.creatingNotes === true) this.creatingNotes = true;
    // 下書きのキーを読めなかったとき（read が null）も、退避先の中身を問わずに戻す。読めなかった下書きは、前のインスタンス・別タブが
    // 印を付けて書いたものでありえる（空かも分からない）。退避先の項目の印だけを見ると、退避先が空か印の無い項目だけのとき、
    // 空にした編集（revision 0）を失うもののない内容とみなし、importHeldDraft が確かめずに置き換える。立てた creatingNotes は
    // hasUnsentEdits() が見て（importHeldDraft は replaceUnsent なしでは "unsent" を返す）、以後の下書きにも印を付ける（creatingMark。
    // 読み込み直したインスタンスも下書きから戻す）。退避先を読む前に立てる理由は上と同じ。代わりに、編集が無くてもオフラインで開いたときは
    // hasUnsentEdits() が true になり、最初の取り込みが確認を求める（退避先を読めなかったとき（heldUnread）と同じく、断る側に倒す）。
    // draftUnread では代えられない：最初の書き込みが成功すると下ろすので、空にした編集の書き込みが成功した時点で守りが消える。
    // 読み込みの失敗を知らせる onError の中の編集と、読み直しを待つ間の編集は、ここより前に書く。その下書きには readUnsettled
    // （失敗を onError に渡す前に立てる。readDraftForLoad）で印を付ける
    if (read === null) this.creatingNotes = true;
    // 退避先は別タブの分の一覧を出すためだけに読む。読めなくても下書き・サーバーの採用と保存の予約は止めない
    // （止めると carry や未送信の下書きがエディタに入らず、保存も予約されない）。失敗は onError に渡して 1 回だけ読み直し（下書きのキーと同じ）、
    // 読み直しも失敗したら一覧は空で進める。読めなかったこと（heldUnread）は空と読めたことと分けて、下の印の戻しで使う
    let heldRaw: unknown = undefined;
    let heldUnread = true;
    for (let attempt = 0; attempt < 2 && heldUnread; attempt++) {
      try {
        heldRaw = await this.deps.drafts.get(this.heldKey());
        heldUnread = false;
        // 読み直しで読めても、失敗から読めるまでに印を付けて書いた下書き（onError の中の編集など）があれば、印を立てたままにする
        // （settleRead。読めた項目に印が無くても下ろさない。その下書きは印付きでキーに残っている）
        this.settleRead();
      } catch (error) {
        // 読み直しても読めなければ下で creatingNotes を立てるが、onError の中の編集はその前に書く。印を付けるよう、渡す前に立てる（readDraftForLoad と同じ）
        this.readUnsettled = true;
        this.reportError(error);
      }
    }
    // 退避先の項目の印も戻す。印付きの書き込みが別タブの新しい下書きに阻まれて書いた項目（"held"）と、別タブが上書きして移した
    // 前のインスタンスの印付きの下書きが退避先に入り、下書きのキーには印の無い別タブの下書きが残る。戻さないと、空にした編集
    // （revision 0）を失うもののない内容とみなす。自分のタブの項目（{tabId}）は一覧に出さないので、取り込みからも戻らない。
    // ページを読み込み直すと tabId が変わり（§15.1 W8）、前のページの項目は別タブの項目と見分けられない。下書き（carry を含む）を
    // 開いたときは、どの項目の印からも戻す（どちらの経路でも下書きのキーには別タブの下書きが残っていて、それを空にする編集が起こりうる）。
    // 読み込み中に編集が入ったとき（changedWhileLoading）も同じく戻す。その編集の内容を空にする編集が起こりうる（前のページの作成の PUT が
    // ノートを作っていれば、空にした編集はそれを消す未送信の編集）。サーバーを読む間に入った編集は、下の changedWhileLoading() の分岐で戻す。
    // 下書きのキーを読めなかったときは、退避先の中身を問わずに上で立ててある。
    // 下書きが無く空の状態から始め（読めて空だったとき）、読み込み中の編集も無ければ、自分のタブの項目からだけ戻す。空にする対象が無く、
    // 別タブの印は取り込んだときに importHeldDraft が引き継ぐ。ここで戻すと、未送信の編集が無いのに最初の取り込みが確認を求める（"unsent"）。
    // 読み込み中の書き込みが下書きのキー・自分のタブの項目から移した印付きの下書きは、読んだかどうかを問わず showHeld が戻す（書き込みが終わるのが読み込みの後でも）。
    // 退避先を読み直しても読めなかったときは、どの項目にも印があったかもしれないので戻す（空の一覧として扱うと、後の編集の下書きに
    // 印が付かず、hasUnsentEdits() が空にした編集を未送信とみなさない）。下ろすのは他と同じく、サーバーの状態が分かったときだけ
    const heldMap = typeof heldRaw === "object" && heldRaw !== null ? (heldRaw as Record<string, unknown>) : {};
    const marked = (d: unknown): boolean => isDraft(d) && d.saved !== true && d.creatingNotes === true;
    if (heldUnread || marked(heldMap[this.deps.tabId]) || ((draft !== null || changedWhileLoading()) && Object.values(heldMap).some(marked))) this.creatingNotes = true;
    // 読み込みの結果は分かった（印があったかもしれなければ上で creatingNotes に移した）
    this.settleRead();
    // 下書き・退避先を読む間に dispose() されたら、GET を送らずに戻る（作り直したインスタンスが送る。古いトークンの要求を出さない）。
    // 戻り方は getNotes の後の確認と同じ
    if (this.disposed) {
      this.evictedWhileLoading = [];
      this.loading = false;
      return;
    }
    const res = await this.deps.getNotes(this.state.meetingId);
    // 読み込み中に dispose() された（初回の load の途中のトークン変更など）。dispose() は load() を待たず、作り直したインスタンスが
    // 読み直す。読んだ内容を適用せず、onChange も呼ばない（呼ぶと、置き換えた後の画面へ古いインスタンスの状態が届く）。
    // carry は unwrittenDraft に持ったまま dispose() が返している。この後に await は無いので、ここで一度だけ見れば足りる
    if (this.disposed) {
      this.evictedWhileLoading = [];
      this.loading = false;
      return;
    }
    // 別タブの退避分（自分のタブの項目は自分の内容なので出さない）
    const held = typeof heldRaw === "object" && heldRaw !== null ? Object.entries(heldRaw as Record<string, unknown>) : [];
    const stored = held.flatMap(([tabId, d]) => (tabId !== this.deps.tabId && isDraft(d) ? [{ tabId, draft: d }] : []));
    // 読み込み中の書き込み（carry など）が退避先へ移した分も足す。退避先を読む前に移した分は読んだ値にも入っているので、同じタブは 1 件にする
    const heldDrafts = this.evictedWhileLoading.reduce<NotesState["heldDrafts"]>(withHeld, stored);
    this.evictedWhileLoading = [];
    this.loading = false;
    // 以下の分岐はどれも json を置き換えるので、ここで一度だけ判定すれば足りる（この後に await は無い）。
    // 読み込み中に編集が入っても、退避分の一覧は出す
    if (changedWhileLoading()) {
      // サーバーを読む間に入った編集も、上の退避先の印の戻しと同じく扱う（退避先を読んだ時点ではまだ入っていなかった）
      if (Object.values(heldMap).some(marked)) this.creatingNotes = true;
      this.set({ heldDrafts });
      return;
    }
    // 通知は下の分岐の set() にまとめる
    this.state = { ...this.state, heldDrafts };
    // 以下の分岐は、下書きがあればどれもその内容をエディタに入れる（offline・dirty・saved・conflict）。
    // carry のときは draft が carry そのもので、IndexedDB の値ではないので記録しない
    if (carry === null && draft !== null) {
      this.adoptedDraft = structuredClone(draft);
      this.loadedDraft = null;
    }
    if (!res.ok) {
      // サーバー未起動：下書きがあればそれで開始。creatingNotes は上で下書きから戻したまま（後の保存が成功するか、
      // 次の load() がノートのある revision を読めたら下ろす）
      if (draft !== null) {
        this.set({ json: draft.json, revision: draft.revision, lastAppliedSummaryVersion: draft.lastAppliedSummaryVersion, sync: "offline" });
      } else {
        this.set({ sync: "offline" });
      }
      return;
    }
    const server = res.value;
    // サーバーにノートがある（revision > 0）。作成の PUT が届いたかは revision で分かるので、以後は creatingNotes で見分けない。
    // 前に削除した ID で作り直した会議は、ノートがまだ無くても revision > 0 で始まる（サーバー §21.3）。そのときも下ろしてよい：以後の保存は
    // revision 0 で送らず、空にした編集は hasUnsentEdits() が revision > 0 だけで未送信と扱う（断る側に倒れる）。
    // revision 0 では下ろさない：届いたか分からない作成の PUT がこの読み込みの後に確定しうる（下ろすと、空にした編集を確かめずに置き換える）。
    // 立てたままなら、未送信の編集の PUT（revision 0）は先に印を書いてから送り、成功で下ろす。作成の PUT が先に確定していれば 409 で差分 UI になる。
    // 読んだ下書き（carry を含む）が revision 0 のまま（下の差分 UI になる）なら、revision > 0 でも下ろさない。その下書きを空にした編集は
    // 届いた作成の PUT が作ったノートを消す未送信の編集で、hasUnsentEdits() は revision 0 の空の内容を creatingNotes でしか未送信と
    // 見分けない。下ろすと、取り込み（importHeldDraft）が確かめずに置き換え、差分 UI の間の編集の下書きにも印が付かず、サーバーに
    // 届かない読み込み直しが印を戻せない（409 の差分 UI と同じく、後の保存の成功か、revision 0 でない下書きで読んだ load() まで立てたまま）
    if (server.revision > 0 && !(draft !== null && draft.revision === 0)) this.creatingNotes = false;
    if (draft !== null && draft.revision === server.revision) {
      // 保存済みの控え（doSave / acceptServer が書いたもの）は未送信ではない。
      // ここで saved を見ないと、リロードのたびに同じ内容を PUT し続けることになる。
      if (draft.saved === true) {
        this.set({ json: draft.json, revision: server.revision, lastAppliedSummaryVersion: draft.lastAppliedSummaryVersion, sync: "saved" });
        return;
      }
      // 同じ版から編集した未送信の下書き → 下書きを優先し dirty として送る
      this.set({ json: draft.json, revision: server.revision, lastAppliedSummaryVersion: draft.lastAppliedSummaryVersion, sync: "dirty" });
      this.schedule();
      return;
    }
    if (draft !== null && draft.revision !== server.revision) {
      // 別タブ等でサーバーが進んでいる → 差分 UI に委ねる
      this.set({ json: draft.json, revision: draft.revision, lastAppliedSummaryVersion: draft.lastAppliedSummaryVersion, sync: "conflict", serverNotes: server });
      return;
    }
    this.set({ json: server.blocknoteJson, revision: server.revision, lastAppliedSummaryVersion: server.lastAppliedSummaryVersion, sync: "saved" });
  }

  /** エディタの変更ごとに呼ぶ。debounce して保存する。 */
  setDraft(json: unknown, lastAppliedSummaryVersion: number | null = this.state.lastAppliedSummaryVersion): void {
    void this.applyDraft(json, lastAppliedSummaryVersion);
  }

  /**
   * setDraft の本体。戻り値はこの編集の下書きを下書きのキーに書けたか（受け付けなかったときは false）。
   * importHeldDraft が、取り込んだ編集そのものの書き込みの成否を見るのに使う
   */
  private applyDraft(json: unknown, lastAppliedSummaryVersion: number | null): Promise<boolean> {
    // 呼んだ時点の内容に固定する。エディタが同じオブジェクトを後から書き換えても、並んだ書き込みと doSave の snapshot は変わらない。
    // オブジェクトは呼び出しごとに別のものになるので、doSave の stillSame（参照の比較）も編集の有無を見分けられる。
    // null などの値はクローンしても同じなので、doSave は要約の版も比べる。content は accepted に置き、state.json にはその写しを渡す
    const content = structuredClone(json);
    if (this.handedOff) {
      // onError の中で呼ばれた setDraft は知らせ直さない（知らせると onError → setDraft → reportError の再帰が止まらない）。
      // どちらの編集も受け付けない
      if (this.reportingDisposedEdit) return Promise.resolve(false);
      this.reportingDisposedEdit = true;
      try {
        this.reportError(new Error("NotesStore is disposed; the edit was not saved"));
      } finally {
        this.reportingDisposedEdit = false;
      }
      return Promise.resolve(false);
    }
    // 今の内容と要約の版をそのまま返した呼び出し（エディタのエコー。sameContent と同じ contentKey で比べる。作り直したオブジェクトは参照では見分けられない）。
    // 内容は this.state.json ではなく、エディタに渡した時点で控えた shownContent と比べる。エディタが渡された state.json をその場で書き換えて
    // 返すと this.state.json も書き換わっていて、新しい編集をエコーと取り違える（回数が尽きた後なら、下の早期リターンでその編集を捨てる）。
    // 状態を置き換える前に比べる
    const key = contentKey(content);
    const echo = key === this.shownContent && lastAppliedSummaryVersion === this.state.lastAppliedSummaryVersion;
    // 印の書き込みの回数が尽きて止まった後のエコー（doSave が offline を知らせた onChange の中でエディタが今の内容を返すなど）は何もしない
    // （下書きを書かず、知らせず、保存も予約しない。状態も、エディタがその場で書き換えた内容を戻すほかは変えない。戻り値は書いていないので false）。dirty にして予約すると、doSave の入口で止める →
    // offline を知らせる → エコー → … が止まらない。offline のまま知らせても、その通知の中のエコーがまた呼ばれて再帰が止まらない。
    // エコーは新しい内容を持ち込まず、今の内容の下書きは前の編集が書いた（書けなければ書き直し（scheduleHeldRetry）と dispose() の引き継ぎに任せてある）。
    // もう一度試すのは内容の違う編集と resume() に任せる（どちらも markWriteFailures を戻す）。importHeldDraft が今と同じ内容と版を取り込んだときも
    // 同じで、書かずに false を返すので、取り込みは "kept" になり項目は残る（失うものは無い。内容の違う編集・resume() の後に取り込み直せる）
    if (echo && this.markWriteFailures >= MARK_WRITE_ATTEMPTS) {
      // エディタが渡された state.json をその場で書き換えてから取り消し、作り直したオブジェクトで返すと、内容はエコーと同じでも this.state.json には
      // 取り消した編集が残っている。知らせずに、返された内容へ戻す（知らせないので再帰は起きない）。並んだ・書き込み中の下書き、書けずに
      // 持っている下書き（unwrittenDraft）、後の保存は accepted から作るので、取り消した編集は入っていない
      if (contentKey(this.state.json) !== key) this.state = { ...this.state, json: content };
      return Promise.resolve(false);
    }
    // 状態の更新 → 書き込みを鎖に並べる → onChange の順にする。set() で先に知らせると、onChange の中で呼ばれた setDraft の
    // 書き込み（後の編集）が先に並び、戻ってから並べるこの編集（前の編集）が下書きを上書きする
    this.state = { ...this.state, json: structuredClone(content), lastAppliedSummaryVersion, sync: this.state.sync === "conflict" ? "conflict" : "dirty" };
    this.accepted = content;
    this.shownContent = key;
    if (this.disposed) {
      // dispose() の待機中（handedOff の前）。dispose() が最新の状態を戻り値で引き継ぐ。
      // 書き込みも鎖に足す：待機中（送信中の PUT・前の書き込みの完了待ち）にページを閉じる・リロードすると、
      // 戻り値は誰にも渡らず、IndexedDB に無い編集を失う。dispose() は鎖が空になるまで待つ（後から足した書き込みも待つ）ので、
      // 返した後に書き込みが残って新しいインスタンスの load() と競合することはない。保存の予約は schedule() がしない
      this.editedWhileDisposing = true;
    }
    // 書き込みの失敗が続いている（前の失敗の onError の中の編集の書き込みも失敗した）ときの onError の中の編集は、書かずに
    // unwrittenDraft に持つ（dispose() が引き継ぐ）。書くと失敗 → onError → setDraft の連鎖が止まらない。onError の外の後の編集は書く。
    // 持った編集は、onError を呼ばない書き直しを回数を限って予約する（scheduleHeldRetry）。一時的な失敗なら次の編集を待たずに書ける
    const hold = this.reportingWriteFailure === "retry";
    // 書き込みの失敗を知らせる onError の外の編集は、印の書き込みが続けて失敗して止まった保存をもう一度試させる（markWriteFailures）。
    // エコーでは戻さない：doSave の set({ sync: "saving" }) を知らせた onChange の中でエディタが今の内容を返すと、保存のたびに数え直し、
    // 印の書き込みが失敗し続ける間、予約し直しが止まらない。内容の同じ編集は新しい内容を持ち込まないので、もう一度試すのは内容の違う編集と resume() に任せる。
    // 世代も進め、待っている前の書き込みの失敗をこの編集の回数に数えさせない（markWriteGeneration）
    if (this.reportingWriteFailure === null && !echo) {
      this.markWriteFailures = 0;
      this.markWriteGeneration++;
    }
    const written = this.writeDraft({ json: content, revision: this.state.revision, lastAppliedSummaryVersion, savedAt: Date.now(), writer: this.deps.tabId, writeId: nextWriteId(this.deps.tabId), saved: false, ...this.creatingMark() }, hold ? "hold" : "write");
    this.deps.onChange(this.state);
    if (this.state.sync !== "conflict") this.schedule();
    return written.then((result) => result === "written");
  }

  /**
   * W13：利用者が一覧（heldDrafts）から選んだ退避分をエディタへ取り込む（setDraft）。取り込んだ編集の下書きが IndexedDB に
   * 書けてから、その項目だけを退避先から消す（consumeHeld。判定と削除は 1 つのトランザクション）。
   * 消すのは、項目が選んだ時点と同じ書き込み（sameDraft。writeId まで比べる）のときだけ。別タブがその後に同じ項目を書き直していれば
   * （このタブの書き込みが追い出した下書きを含む）残し、次の load() の一覧に新しい内容が出る。他の項目には触らない。
   * 書けなかった・作り直しが始まったときは消さない（取り込んだ内容は、このインスタンスのメモリか dispose() の戻り値にしか無い）。
   * 見るのは取り込んだ編集そのものの書き込み。後の編集（onError の中の setDraft など）の書き込みが成功しても、それは取り込む前の
   * 内容のことがあるので、取り込んだ内容が IndexedDB にある根拠にならない。取り込みの書き込みが成功しても、書き込みを待つ間に
   * 後の編集が内容か要約の版を置き換えていれば（今の内容が sameContent で取り込んだ内容と違うか、lastAppliedSummaryVersion が
   * 取り込んだ下書きの版と違えば）消さない。下書きは後の編集で上書きされている。consumeHeld のトランザクションを待つ間の編集も
   * 同じく見る（消す判定 matches の中で確かめ直す。holdsImported）。判定の後・トランザクションの完了までに入った編集は判定で
   * 止められないので、完了の後にもう一度確かめ、取り込んだ内容がもう今の内容でなければ項目を退避先へ戻す（restoreHeld）。
   * 項目を一覧から除いた通知（onChange）の中の編集も同じで、通知の後にもう一度確かめる。
   * その編集の下書きの書き込みは、消す判定から戻すまでが決着するまで書き始めない（heldSettling。重なった取り込みはすべての決着を待つ）。戻せなかったときは、取り込んだ内容が
   * このタブの下書きに残ったまま、次の書き込みが上書きする前に戻し直す（pendingRestore。戻せなければその書き込みは失敗として書かない）。
   * 要約の版（lastAppliedSummaryVersion）は、取り込んだ下書きが持つ版を引き継ぐ（その内容が反映した版）。
   * 今の内容に未送信の編集（hasUnsentEdits）があれば、replaceUnsent を付けない呼び出しは何も変えずに "unsent" を返す。
   * 取り込みはエディタの内容を置き換え、このタブの下書きも上書きする（自分のタブの下書きは退避先へ移さない。evictionHoldId）ので、
   * その編集はどこにも残らない。UI は置き換えてよいかを利用者に確かめてから replaceUnsent: true で呼び直す
   */
  async importHeldDraft(
    entry: { readonly tabId: string; readonly draft: Draft },
    options: { readonly replaceUnsent?: boolean } = {},
  ): Promise<HeldImportResult> {
    if (this.handedOff) {
      this.reportError(new Error("NotesStore is disposed; the held draft was not imported"));
      return "kept";
    }
    if (options.replaceUnsent !== true && this.hasUnsentEdits()) return "unsent";
    // 別タブが最初のノートを作る PUT の届いたかを確かめられないまま書いた下書きなら、creatingNotes を引き継ぐ（load() の下書きからの
    // 戻しと同じ条件）。applyDraft の書き込みより前に立て、取り込んだ下書きにも印を付ける。引き継がないと、取り込んだ内容を空にした編集を
    // 失うもののない内容とみなし、次の取り込みが確かめずに置き換える。下ろすのはサーバーの状態が分かったとき（load() の res.ok・doSave の成功）だけ
    if (entry.draft.saved !== true && entry.draft.creatingNotes === true) this.creatingNotes = true;
    const selected = identityOf(entry.draft);
    // 要約の版は取り込んだ下書きのもの（その内容が反映した版）。今の状態の版を付けると、内容と版が食い違う
    const imported = this.applyDraft(entry.draft.json, entry.draft.lastAppliedSummaryVersion);
    while (this.pendingDraftWrites > 0) await this.draftWrites;
    if (!(await imported) || this.unwrittenDraft !== null || this.disposed) return "kept";
    // 後の編集（取り込みを知らせた onChange の中の setDraft など）が内容を置き換えていれば、取り込んだ内容は下書きにもメモリにも無い。
    // 消すのは、今の内容が取り込んだ内容と同じ（sameContent。エディタが読み込んだ内容をそのまま返したエコー）で、要約の版も
    // 同じときだけ。版だけを変えた編集でも、下書きは別の版で上書きされ、取り込んだ版は退避先にしか残っていない
    if (!this.holdsImported(entry.draft)) return "kept";
    // ここから項目を戻すかが決まるまで、後の編集の下書きの書き込みは書き始めない（writeDraft の run が待つ）
    let settle: () => void = () => {};
    const settling = new Promise<void>((resolve) => {
      settle = resolve;
    });
    this.heldSettling.add(settling);
    try {
      let removed: boolean;
      try {
        // consumeHeld のトランザクションが始まるのを待つ間にも編集は入る。項目を消す判定（matches）の中でもう一度確かめ、
        // その時点で取り込んだ内容がもう今の内容でなければ消さない（判定と削除は同じトランザクションなので、間に削除は割り込まない）
        removed = await this.deps.drafts.consumeHeld(
          this.heldKey(),
          entry.tabId,
          // writeId の無い下書き（旧ビルド）は識別（revision・savedAt）が重なりうるので、内容と要約の版も選んだ下書きと比べる
          (current) =>
            isDraft(current) &&
            sameDraft(current, selected) &&
            (current.writeId !== undefined || sameBody(current, entry.draft)) &&
            this.holdsImported(entry.draft),
        );
      } catch (error) {
        this.reportError(error);
        return "kept";
      }
      if (!removed) return "kept";
      // 消す判定（matches）の後・トランザクションの完了の通知までの間にも編集は入る。その編集の書き込みはこのタブの下書きを
      // 上書きするので、今の内容が取り込んだ内容でなければ項目を戻す。書き込みは待たせているので、下書きにはまだ取り込んだ内容がある。
      // 確かめるのは同期的に行い、置き換わっていなければ await せずに戻る。await を挟むと、確かめた後・書き込みを放す（finally）前に
      // マイクロタスクの編集が入り、戻さないまま待たせていた書き込みが取り込んだ内容を上書きする
      const restoreIfReplaced = (): Promise<void> | null => {
        if (this.holdsImported(entry.draft)) return null;
        return this.restoreHeld(entry).catch((error: unknown) => {
          // 戻せなかった。取り込んだ内容はこのタブの下書きに残っている。次の書き込みが上書きする前に戻し直す（writeDraft の run）
          this.pendingRestore = entry;
          this.reportError(error);
        });
      };
      const restoringAfterCommit = restoreIfReplaced();
      if (restoringAfterCommit !== null) {
        await restoringAfterCommit;
        return "kept";
      }
      this.set({ heldDrafts: this.state.heldDrafts.filter((h) => h.tabId !== entry.tabId) });
      // 一覧の更新を知らせた onChange の中の編集（setDraft）も、待たせている書き込みがこのタブの下書き（取り込んだ内容）を上書きする。
      // 書き込みを放す（finally）前に確かめ直し、置き換わっていれば項目を戻す（一覧にも戻す。restoreHeld）。置き換わっていなければ
      // 確かめてから finally で放すまで await しないので、その間に編集は入らない
      const restoringAfterNotify = restoreIfReplaced();
      if (restoringAfterNotify !== null) {
        await restoringAfterNotify;
        return "kept";
      }
      return "removed";
    } finally {
      this.heldSettling.delete(settling);
      settle();
    }
  }

  /**
   * importHeldDraft が消した項目を退避先へ戻す。置くのは元の項目が空いていればそこ、別タブが後から書き直していれば
   * 空いている別の項目（vacantHoldId。後から書いた内容を上書きしない）。別の項目へ置いたら、一覧（heldDrafts）の元の項目を
   * その項目へ移す（元の項目の今の内容は別タブが書いたもので、次の load() の一覧に出る）。
   * 戻せなければ reject する。呼び出し側（importHeldDraft・writeDraft の run）は pendingRestore に残し、取り込んだ内容が残っている
   * このタブの下書きを上書きしない。作り直しで引き継いだ項目（DraftCarry）は一覧に無いことがあるので、戻したら一覧にも出す
   */
  private async restoreHeld(entry: { readonly tabId: string; readonly draft: Draft }): Promise<void> {
    const placed = await this.deps.drafts.restoreHeld(this.heldKey(), entry.draft, (held) => vacantHoldId(entry.tabId, entry.draft, held));
    const selected = identityOf(entry.draft);
    // 読み込み中の一覧は load() が組み立てる（showHeld が貯める）。作り直した後は、元の項目に別タブの新しい内容が出ていることがあるので、
    // 元の項目を一覧から除くのは、戻した下書きそのもののときだけ
    const listed = this.state.heldDrafts.some((h) => h.tabId === entry.tabId && sameDraft(h.draft, selected));
    if (listed) {
      if (placed === entry.tabId) return;
      this.state = { ...this.state, heldDrafts: this.state.heldDrafts.filter((h) => h.tabId !== entry.tabId) };
    }
    this.showHeld({ tabId: placed, draft: entry.draft });
  }

  /**
   * 取り込んだ下書きの内容と要約の版が、まだ受け付けた最新のものか（importHeldDraft が項目を消す前に確かめる）。
   * 内容は state.json ではなく accepted と比べる。下書きに書いたのは accepted で、state.json はエディタがその場で書き換えうる
   * （後の編集を受け付けた後に、表示だけが取り込んだ内容と同じ形になることも、取り込んだ内容の表示だけが変わることもある）。
   * 作り直しが始まった・後の編集の書き込みが失敗したときも false（取り込んだ内容が IndexedDB の最新の下書きだと言えない）
   */
  private holdsImported(draft: Draft): boolean {
    if (this.disposed || this.unwrittenDraft !== null) return false;
    return sameContent(this.accepted, draft.json) && this.state.lastAppliedSummaryVersion === draft.lastAppliedSummaryVersion;
  }

  /**
   * サーバーに届いていない編集があるか（importHeldDraft が置き換える前に確かめる）。dirty・saving・offline・conflict の内容は
   * サーバーに無いか、届くかがまだ決まっていない。内容が null でも、サーバーにノートがある（revision > 0）なら、
   * 空にした編集そのものが未送信（置き換えると、サーバーの内容が残り、空にしたことが失われる）。
   * 内容が null でサーバーにもノートが無い（revision 0。サーバーに届かない load() で下書きも無いときを含む）なら失うものはない。
   * ただし空でない内容で最初のノートを作る PUT が送信中か、届いたか分からないまま失敗した（creatingNotes）なら、サーバーにノートが
   * できている（できる）かもしれない。空にした編集はその後に送るべき未送信の編集なので、後の保存が成功するか load() がノートのある
   * revision（> 0）を読むまで（4xx の応答と、revision 0 を読んだ load()、revision 0 の下書きのまま差分 UI になる load() では下ろさない）、revision 0 でも未送信として扱う。作り直し・読み込み直しをまたいでも、下書き・carry の
   * Draft.creatingNotes から戻す（load()。下書きのキーと退避先の項目から。ページを読み込み直して tabId が変わっても、下書きを開くか読み込み中に
   * 編集が入れば、退避先のどの項目の印からも戻す。下書きのキー・退避先のどちらかを読み直しても読めなければ、退避先の中身を問わず印があるものとして戻す。
   * 読み込み中の書き込みが下書きのキー・自分のタブの項目から退避先へ移した印付きの下書きからも、読んだかどうかを問わず戻す（showHeld。書き込みが終わるのが読み込みの後でも）。
   * 読み込みに失敗してから読み直しの結果が分かるまで（失敗を知らせる onError の中を含む）も同じく扱い（readUnsettled）、その間の編集の下書きにも印を付ける。印を付けて書いたら、読み直しで印の無い値を読んでも立てたままにする（settleRead））。別タブの印の付いた退避分を取り込んだときも引き継ぐ（importHeldDraft）
   */
  hasUnsentEdits(): boolean {
    const { sync, json, revision } = this.state;
    if (json === null && revision === 0 && !this.creatingNotes && !this.readUnsettled) return false;
    return sync === "dirty" || sync === "saving" || sync === "offline" || sync === "conflict";
  }

  /**
   * 未送信の編集の下書きに付ける creatingNotes（Draft.creatingNotes）。作り直し（dispose() → load(carry)）や読み込み直しで、
   * 下書き・carry と一緒に新しいインスタンスへ渡す。load() の読み込みの結果が分からない間（readUnsettled）も付ける。
   * どちらも立っていなければ何も付けない（旧ビルドの下書きと同じ形）
   */
  private creatingMark(): { readonly creatingNotes?: true } {
    if (!this.creatingNotes && this.readUnsettled) this.markedWhileUnsettled = true;
    return this.creatingNotes || this.readUnsettled ? { creatingNotes: true } : {};
  }

  /** load() の読み込みの結果が分かった。分からない間に印を付けて書いた下書きがあれば、その印に合わせて creatingNotes を立てる */
  private settleRead(): void {
    this.readUnsettled = false;
    if (this.markedWhileUnsettled) this.creatingNotes = true;
    this.markedWhileUnsettled = false;
  }

  /** 差分 UI で「サーバー版を採用」を選んだとき。 */
  acceptServer(): void {
    const s = this.state.serverNotes;
    if (s === null) return;
    // dispose() が戻り値を返した後は、控えを書くと新しいインスタンスの下書きを後から上書きする。setDraft と同じく受け付けない。
    // dispose() の待機中（handedOff の前）は受け付ける。dispose() は鎖が空になるまで待つので、この書き込みも待たれる
    if (this.handedOff) {
      this.reportError(new Error("NotesStore is disposed; the server version was not accepted"));
      return;
    }
    // dispose() の待機中に入った編集は、サーバー版の採用で捨てた。残すと dispose() がサーバー版を saved: false で引き継ぎ、
    // 新しいインスタンスが未保存として送り直す。
    // 状態の更新 → フラグの戻し → 控えの書き込み → onChange の順にする（setDraft と同じ）。
    // - 状態は書き込みより前に変える：drafts.set が同期的に投げると、writeDraft の中で catch → onError → setDraft が走る。
    //   後から状態を採用した版で上書きすると、その編集が消え、dispose() は採用した版を未保存として引き継ぐ
    // - onChange は最後に呼ぶ：その中の setDraft の書き込みを採用した版の後ろに並べ、待機中なら editedWhileDisposing を立て直させる。
    //   知らせるのはその時点の this.state（入れ子の setDraft が進めていれば、その編集を含む）
    this.state = { ...this.state, json: s.blocknoteJson, revision: s.revision, lastAppliedSummaryVersion: s.lastAppliedSummaryVersion, sync: "saved", serverNotes: null };
    this.accepted = structuredClone(s.blocknoteJson);
    this.shownContent = contentKey(s.blocknoteJson);
    this.editedWhileDisposing = false;
    void this.writeDraft({ json: this.accepted, revision: s.revision, lastAppliedSummaryVersion: s.lastAppliedSummaryVersion, savedAt: Date.now(), writer: this.deps.tabId, writeId: nextWriteId(this.deps.tabId), saved: true });
    this.deps.onChange(this.state);
  }

  /** 差分 UI で「自分の版で上書き」を選んだとき：サーバーの revision を採用して再送。 */
  overwriteServer(): void {
    const s = this.state.serverNotes;
    if (s === null) return;
    this.set({ revision: s.revision, sync: "dirty", serverNotes: null });
    this.schedule();
  }

  /** サーバー復帰時に呼ぶ。印の書き込みの失敗で offline にした保存を、下書きの書き直しが成功したときに再開するのにも使う（retryHeldEdit）。 */
  resume(): void {
    if (this.state.sync === "offline" || this.state.sync === "dirty") {
      // 印の書き込みが続けて失敗して止まった保存も、復帰でもう一度試す（markWriteFailures。待っている前の書き込みの失敗は数えない）
      this.markWriteFailures = 0;
      this.markWriteGeneration++;
      this.set({ sync: "dirty" });
      this.schedule();
    }
  }

  async flush(): Promise<void> {
    if (this.timer !== null) {
      this.deps.clearTimer(this.timer);
      this.timer = null;
    }
    await this.save();
  }

  /**
   * setToken で作り直す前に呼ぶ。保留中の debounce を止め、古いトークンの PUT が新しいインスタンスと競合しないようにする。
   * 未送信の編集は IndexedDB の下書き（saved: false）に残っており、新しいインスタンスの load() が dirty として拾い直す。
   * 下書きの書き込みが失敗していれば IndexedDB には無いので、書けなかった最新の内容を返す（書けていれば null）。
   * load(carry) で引き継いだ内容を、まだ一度も書けていなければ（別タブの新しい下書きがあって書かなかった場合も）、それも返す。
   * 呼んだ後（返すまで）の setDraft は書き込みを鎖に足して待ち（待機中に閉じても IndexedDB に残る）、最新の状態として戻り値でも引き継ぐ。
   * 返した後の setDraft は受け付けない。
   * 退避先へ戻せなかった取り込みの項目があれば、戻り値に付けて引き継ぐ（DraftCarry.pendingRestore）。戻せないまま書けなかった編集が
   * 必ず残っている（書けていれば戻せている）ので、戻り値が null で項目だけが残ることは、編集が無いときしかない。そのときは、
   * このタブの下書き（取り込んだ内容）を新しいインスタンスの load() が採用する。
   * 呼び出し側は戻り値を新しいインスタンスの load(carry) に渡す。渡さないと、debounce の保存は止めたので最新の編集を失う。
   * 送信中の PUT と、発行済みの下書き・控えの書き込みの完了と、取り込みの項目を消して戻すまでの決着を待って返る。新しいインスタンスの load() はこの完了を待ってから呼ぶ。
   * 待たずに load() すると、古い PUT が確定する前の revision と下書きを読み、確定後に送った編集が 409 で競合になる。
   */
  async dispose(): Promise<DraftCarry | null> {
    this.disposed = true;
    if (this.timer !== null) this.deps.clearTimer(this.timer);
    this.timer = null;
    this.clearHeldRetry();
    // doSave は失敗を Result で扱い reject しない。控え（新しい revision）の書き込みの完了まで待つ
    if (this.inflight !== null) await this.inflight;
    // 編集の下書きの書き込みは doSave の控えの後ろに並ぶことがあるので、鎖が空になるまで待つ（reject しない）。
    // 待っている間に足された書き込み（acceptServer など）も待つ。1 回の await だと、その時点の末尾までしか待たない
    // 取り込みの項目を消して戻すまでの決着（heldSettling）も待つ。待たずに返すと、新しいインスタンスの load() が、消えて戻っていない
    // 退避先を読み、戻せなかった項目（pendingRestore）も引き継げない。disposed の後に新しい決着待ちは始まらない（importHeldDraft）
    while (this.pendingDraftWrites > 0 || this.heldSettling.size > 0) {
      await (this.heldSettling.size > 0 ? Promise.all(this.heldSettling) : this.draftWrites);
    }
    const carry: Draft | null = this.editedWhileDisposing
      ? { json: this.accepted, revision: this.state.revision, lastAppliedSummaryVersion: this.state.lastAppliedSummaryVersion, savedAt: Date.now(), writer: this.deps.tabId, writeId: nextWriteId(this.deps.tabId), saved: false, ...this.creatingMark() }
      : this.unwrittenDraft;
    this.handedOff = true;
    if (carry !== null && this.pendingRestore !== null) return { ...carry, pendingRestore: this.pendingRestore };
    return carry;
  }

  /**
   * 下書き・控えを書く。内容は呼んだ時点で確定させ、書き込みは発行順に 1 本ずつ流す。呼び出し側は accepted（書き換えない控え）から作った
   * 内容を渡す。鎖に並ぶ間も、DraftStore が読んで判定してから書くまでの間も、エディタの書き換えは入らない。
   * 前の書き込みがなければ、この呼び出しの中で書き始める（IndexedDB のトランザクションを直後の load() より先に作る。
   * then で 1 回遅らせると、待たずに作り直したインスタンスの load() が書き込み前の下書きを読む）
   * mode の "hold" は IndexedDB に書かず、鎖の順番が来たら unwrittenDraft に持つだけにする（書き込みの失敗が続くときの onError の中の編集。
   * 鎖に並べるのは、先に並んだ書き込みの成功・失敗が、後から入ったこの編集を unwrittenDraft から消さないようにするため）。書き直しを予約する（scheduleHeldRetry）。
   * "retry" はその書き直し。失敗しても onError を呼ばない（最初の失敗で知らせてある。呼ぶと onError の中の編集が連鎖を再開する）。
   * "write" の書き込みが失敗したときも、onError に知らせる前に書き直しを予約する（scheduleHeldRetry。別タブの新しい下書きがあって
   * 書かなかったときは失敗ではないので予約しない）
   */
  private writeDraft(draft: Draft, mode: "write" | "hold" | "retry" = "write"): Promise<DraftWriteResult> {
    const key = this.draftKey();
    // 書き込みの失敗を知らせている間（onError の中）に並んだ書き込みか。これも失敗したら、その onError の中の編集は書かない
    const queuedOnFailure = this.reportingWriteFailure !== null;
    // 読み込み中に呼んだ書き込みか（読み込み中の編集・carry）。終わるのが読み込みの後でも、移した印付きの下書きから creatingNotes を戻す（showHeld）
    const issuedWhileLoading = this.loading;
    // 判定は呼んだ時点で決める（protectBase は load の最初の await より前に決まり、以後変わらない）
    const base = this.guardFor(draft);
    // 上書きで退避先へ移した別タブの下書き。書けたら一覧（heldDrafts）にも足す。足さないと、移した内容は
    // 読み込み直す（load）まで一覧に出ず、利用者が取り込めない。evict は同じトランザクションの中で呼ばれる
    const evicted: HeldEntry[] = [];
    const relocated: HeldEntry[] = [];
    const guard: DraftGuard = {
      ...base,
      evict: (stored, held) => {
        const id = base.evict(stored, held);
        if (id !== null && isDraft(stored)) evicted.push({ tabId: id, draft: stored });
        return id;
      },
      // 自分のタブの項目から移した下書きも一覧に足す。こちらは下書きのキーに書かなかったときも移す（holdIfKept の置き換えの前）
      relocateOwn: (current, held) => {
        const id = base.relocateOwn(current, held);
        if (id !== null && isDraft(current)) relocated.push({ tabId: id, draft: current });
        return id;
      },
    };
    // 戻り値はこの下書きをどこに書けたか（DraftWriteResult）
    const run = async (): Promise<DraftWriteResult> => {
      if (mode === "hold") {
        this.unwrittenDraft = draft;
        this.heldRetries = 0;
        this.scheduleHeldRetry();
        return "unwritten";
      }
      // 取り込みの項目を消して確かめ直している間（importHeldDraft）に並んだ書き込みは、それが決着してから書き始める。
      // 重なった取り込みはすべての決着を待つ。待つ間に始まった取り込みも待つ。待たなければ同期的に書き始める（空なら await しない）
      while (this.heldSettling.size > 0) await Promise.all(this.heldSettling);
      try {
        // 戻せなかった取り込みの項目は、このタブの下書き（取り込んだ内容）を上書きする前に戻し直す。戻せなければ書かずに失敗として扱う
        // （下の catch。この下書きは unwrittenDraft に持ち、取り込んだ内容は下書きのキーに残る）
        const restore = this.pendingRestore;
        if (restore !== null) {
          await this.restoreHeld(restore);
          if (this.pendingRestore === restore) this.pendingRestore = null;
        }
        const written = await this.deps.drafts.set(key, draft, guard);
        for (const entry of relocated) this.showHeld(entry, issuedWhileLoading);
        // 別タブの新しい下書きがあって書かなかった（未送信なら退避先には書いた）。メモリ上の最新として dispose() が返せるように持つ
        if (written === false) {
          this.clearHeldRetry();
          this.unwrittenDraft = draft;
          return draft.saved === true ? "unwritten" : "held";
        }
        this.clearHeldRetry();
        this.unwrittenDraft = null;
        // 下書きのキーにはこのインスタンスの内容が入った。読めなかった・採用していない下書きは、あれば上の evict で退避先へ移した
        this.draftUnread = false;
        this.loadedDraft = null;
        this.draftWritten = true;
        for (const entry of evicted) this.showHeld(entry, issuedWhileLoading);
        return "written";
      } catch (error) {
        // dispose() が返して新しいインスタンスへ引き継ぐ。後ろの書き込みが成功すれば null に戻る
        this.unwrittenDraft = draft;
        if (mode === "retry") {
          this.scheduleHeldRetry();
          return "unwritten";
        }
        // 通常の書き込みの失敗も、次の編集を待たずに書き直す（一時的な失敗なら、編集が止まっても IndexedDB に残る）。
        // 失敗ごとに回数を数え直す（前の失敗で使い切った回数のままだと予約されない）。onError より前に予約し、
        // onError の中の編集が書ければ、その成功（clearHeldRetry）が予約を消す
        this.heldRetries = 0;
        this.scheduleHeldRetry();
        // onError の中の setDraft が見る。前の失敗の onError の中で並んだ書き込みの失敗なら "retry"（その中の編集は書かない）
        const outer = this.reportingWriteFailure;
        this.reportingWriteFailure = queuedOnFailure ? "retry" : "first";
        try {
          this.reportError(error);
        } finally {
          this.reportingWriteFailure = outer;
        }
        return "unwritten";
      }
    };
    // 件数と鎖の末尾は run() を呼ぶ前に確定させる。drafts.set が同期的に投げると、catch → reportError → onError → setDraft が
    // run() の中で入れ子の writeDraft を呼ぶ。後から数えると、入れ子は書き込み中なのに 0 件と見て並行に書き始め、
    // その末尾を外側が上書きする。dispose() は件数が残るのに決着済みの末尾を待ち続けて抜けられない
    const startNow = this.pendingDraftWrites === 0;
    const prev = this.draftWrites;
    this.pendingDraftWrites++;
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    this.draftWrites = gate.finally(() => {
      this.pendingDraftWrites--;
    });
    // 前の書き込みがなければ同期的に書き始める。入れ子の呼び出しは上の gate の後ろに並ぶ（run は reject しない）
    const next = startNow ? run() : prev.then(run);
    void next.then(release);
    return next;
  }

  /**
   * 書き込みに失敗した・書かずに持った編集の書き直しを予約する。回数は HELD_EDIT_RETRY_DELAYS_MS まで（通常の書き込みの失敗と、編集を持つたびに数え直す）。
   * 書くのは発火した時点の unwrittenDraft（予約の後に入った編集の書き込みも失敗していれば、その編集）を、revision・要約の版・
   * writeId ごとそのまま。発行済みの書き込みを先に終わらせ、それが書けていれば何もしない
   */
  private scheduleHeldRetry(): void {
    if (this.heldRetryTimer !== null) this.deps.clearTimer(this.heldRetryTimer);
    this.heldRetryTimer = null;
    const delay = HELD_EDIT_RETRY_DELAYS_MS[this.heldRetries];
    if (this.disposed || delay === undefined) return;
    this.heldRetries++;
    this.heldRetryTimer = this.deps.setTimer(() => {
      this.heldRetryTimer = null;
      void this.retryHeldEdit();
    }, delay);
  }

  private async retryHeldEdit(): Promise<void> {
    while (this.pendingDraftWrites > 0) await this.draftWrites;
    // 待つ間に編集を持ち直していれば、その予約（heldRetryTimer）に任せる
    if (this.disposed || this.unwrittenDraft === null || this.heldRetryTimer !== null) return;
    const result = await this.writeDraft(this.unwrittenDraft, "retry");
    // 印の書き込みの失敗で止めた保存（doSave）は、書き直せたら再開する。IndexedDB だけが一時的に失敗したときは、サーバーは
    // 復帰していないので resume() が呼ばれず、ここで再開しないと次の編集まで送られない。印は doSave が送る前にまた書く（書けなければ送らない）。
    // offline だけでなく、保存の予約が残っている dirty でも呼ぶ：回数が尽きた後の予約より先に書き直せると（debounce は 1〜2 秒、書き直しは 1 秒後）、
    // 回数を戻しておかないと、その保存が doSave の入口で offline になり、再開するものが残らない（ほかの状態は resume() が無視する）。
    // PUT が届かなかった offline は、サーバーの復帰（resume()）に任せる。markWriteFailures は送る前に 0 に戻るので見分けられる
    if (this.disposed || result === "unwritten" || this.markWriteFailures === 0) return;
    this.resume();
  }

  private clearHeldRetry(): void {
    if (this.heldRetryTimer !== null) this.deps.clearTimer(this.heldRetryTimer);
    this.heldRetryTimer = null;
  }

  /**
   * load() が下書きのキーを読む。失敗したら onError に渡して 1 回だけ読み直す（一時的な失敗。トランザクションの中断など）。
   * 読み直しも失敗したら、下書きなしとして進める（投げると getNotes まで進まず、ノートが開けず保存も予約されない）。
   * 読めなかった下書きは消さない：draftUnread を立て、最初の書き込みが上書きするときに退避先へ移す（W13 の一覧に出て取り込める）。
   * draftUnread は onError を呼ぶ前に立てる。onError の中の setDraft が、読み直しより先に、まだ読めていない下書きを上書きすることがある。
   * readUnsettled も onError を呼ぶ前に立てる。読み直しも失敗すると load() が creatingNotes を立てるが、onError の中の編集（空にした編集を含む）と
   * 読み直しを待つ間の編集の下書きはその前に書くので、ここで印を付ける（creatingMark）。読めたら下ろす（読めた値で load() が印を決める）。
   * 読み直しが成功しても下ろさない（下ろすのは書けた書き込み）。読めた下書きは load() が採用すれば adoptedDraft で移さない対象になり、
   * 採用しなかった（読み込み中に編集が入った）ときは最初の書き込みが退避先へ移す。読み直さずに読めた下書きも同じで、
   * 読んだ下書きを loadedDraft に記録し、採用するまで自分のタブのものでも上書きするときに移す。
   * 戻り値は読めた値（空なら value が undefined）。読み直しも失敗したら null（load() が空の下書きと見分ける）
   */
  private async readDraftForLoad(): Promise<{ value: unknown } | null> {
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const value = await this.deps.drafts.get(this.draftKey());
        // 失敗から読めるまでに印を付けて書いた下書きがあれば、読めた値を問わず印を立てたままにする（settleRead。退避先と同じ）
        this.settleRead();
        if (!this.draftWritten && isDraft(value)) this.loadedDraft = identityOf(value);
        return { value };
      } catch (error) {
        this.draftUnread = true;
        this.readUnsettled = true;
        this.reportError(error);
      }
    }
    return null;
  }

  /**
   * 書き込みが退避先へ移した別タブの下書きを一覧に足す。読み込み中は load() に任せる（loading）。
   * 読み込み中の書き込み（読み込み中の編集・carry）が移した印付きの下書きからは、ここで creatingNotes を戻す。下書きのキーにあった
   * 印付きの下書きは load() が読めば戻し、自分のタブの項目（{tabId}）の印も退避先を読めば戻す。読んだ後に下書きのキーへ入った下書きと、
   * 退避先を読む前に {tabId}:unread へ移した下書き（relocateOwn）は、load() の判定から漏れる。読むのと書き込みの順序で結果を変えない
   * （戻さないと、下書きのキーが空と読めたとき、空にした編集を失うもののない内容とみなし、importHeldDraft が確かめずに置き換える）。
   * 読み込み中に呼んだ書き込み（issuedWhileLoading）が読み込みの後に終わって移した分も同じく戻す（一覧には直接足す）。
   * 終わる時点の loading だけを見ると、サーバーを読む間に始めた書き込みが getNotes の応答より後に終わったとき戻らない（終わる順序で結果を変えない）。
   * 読み込みの後に呼んだ書き込みが移した分からは戻さない（load() の判定は済んでいる。別タブの印は取り込んだときに importHeldDraft が引き継ぐ）。
   * 移したのは読み込み中の書き込みなので、未送信の編集はある（未送信の編集が無いのに取り込みが確認を求めることはない）
   */
  private showHeld(entry: HeldEntry, issuedWhileLoading = false): void {
    if (this.disposed) return;
    if ((this.loading || issuedWhileLoading) && entry.draft.saved !== true && entry.draft.creatingNotes === true) this.creatingNotes = true;
    if (this.loading) {
      this.evictedWhileLoading.push(entry);
      return;
    }
    this.set({ heldDrafts: withHeld(this.state.heldDrafts, entry) });
  }

  private reportError(error: unknown): void {
    try {
      this.deps.onError?.(error instanceof Error ? error : new Error(String(error)));
    } catch (callbackError) {
      // onError が投げても鎖を止めない（後ろの書き込みと dispose が進まなくなる）
      console.error("NotesStore onError threw", callbackError);
    }
  }

  private schedule(): void {
    // 送信中の保存が dispose の後に終わり、保存中の編集を送り直そうとしても予約しない（新しいインスタンスが下書きから送る）
    if (this.disposed) return;
    if (this.timer !== null) this.deps.clearTimer(this.timer);
    this.timer = this.deps.setTimer(() => {
      this.timer = null;
      void this.save();
    }, this.deps.debounceMs);
  }

  private async save(): Promise<void> {
    // dispose() の後（待機中に flush() から呼ばれた場合も含む）は送らない。古いトークンの PUT が新しいインスタンスと競合する。
    // 未送信の編集は下書き（saved: false）か dispose() の戻り値で新しいインスタンスへ引き継がれ、そちらが送る
    if (this.disposed) return;
    if (this.inflight !== null) {
      await this.inflight;
      // doSave の stillSame 判定の後（保存後の控えの書き込み中）に入った編集は doSave が予約しない。
      // ここで予約し直さないと dirty のまま取り残される（dispose 後は schedule が予約しない）
      if (this.state.sync === "dirty") this.schedule();
      return;
    }
    if (this.state.sync !== "dirty") return;
    // doSave を呼ぶ前に登録する。doSave の set({ sync: "saving" }) の onChange は doSave の同期部分の中で走るので、
    // 呼んだ後に登録すると、その中の dispose() は送信中の PUT を待たずに返り、flush() は保存の完了を待たない
    let finish: () => void = () => {};
    this.inflight = new Promise<void>((resolve) => {
      finish = resolve;
    });
    try {
      await this.doSave();
    } finally {
      this.inflight = null;
      finish();
    }
  }

  private async doSave(): Promise<void> {
    const snapshot = this.state;
    // 送る内容。snapshot.json はエディタが持つオブジェクトで、印の書き込みを待つ間に書き換わりうる（snapshot.json は編集の有無を参照で比べるのに使う）
    const content = this.accepted;
    // set() の onChange の中の編集（空に戻す編集を含む）より前に立てる
    // 前の作成の PUT が届いたか分からないままなら、空に戻した内容を送るときも立てたままにする（この PUT も届かなければ、まだ分からない）
    this.creatingNotes = this.creatingNotes || (snapshot.revision === 0 && snapshot.json !== null);
    // 印の書き込みが MARK_WRITE_ATTEMPTS 回続けて失敗し、その後に onError の外の編集（エコーは除く）も resume() も無ければ、印を書きにいかずに offline で止める。
    // 失敗を知らせる onError の中の編集は、下の dirty の判定と自分の schedule() の両方から保存を予約するので、ここで止めないと
    // 書き込みが失敗し続ける間、予約し直しが続く。止めた後の編集の下書きは、書き直し（scheduleHeldRetry）と dispose() の引き継ぎに任せる。
    // この offline を知らせる onChange の中のエコーは何もしない（applyDraft。dirty にせず、知らせず、予約もしない）
    if (this.creatingNotes && snapshot.revision === 0 && this.markWriteFailures >= MARK_WRITE_ATTEMPTS) {
      this.set({ sync: "offline" });
      return;
    }
    // 立っている間に revision 0 で送る PUT は、送る前に今の内容の下書きを印付きで書く。編集の下書きは立てる前に書いたので印が無く、
    // PUT が届いたか分からないままその後に編集が無ければ、読み込み直した・作り直したインスタンスの load() は印を戻せない
    // （空にした編集を失うもののない内容とみなす）。最初の 1 回だけでなく毎回書く：前の印の書き込みが失敗して送らなかった後の再送も、先に印を書く。
    // onChange の中の編集の書き込みがこの後ろに並ぶよう、set() より前に鎖へ並べる。失敗は writeDraft が onError に渡す。
    // 始めたときの世代を控える。待つ間に数え直した編集（・resume()）があれば、この書き込みの失敗はその編集の回数に数えない
    const markGeneration = this.markWriteGeneration;
    const marked = this.creatingNotes && snapshot.revision === 0
      ? this.writeDraft({ json: content, revision: snapshot.revision, lastAppliedSummaryVersion: snapshot.lastAppliedSummaryVersion, savedAt: Date.now(), writer: this.deps.tabId, writeId: nextWriteId(this.deps.tabId), saved: false, ...this.creatingMark() })
      : null;
    // drafts.set が同期的に投げると、印の書き込みの失敗を知らせる onError の中の setDraft が、ここまでに状態を変えている
    // （内容は後の編集、sync は dirty）。saving で上書きすると、下の "unwritten" の判定が dirty を見られずに offline にし、
    // その編集は次の編集か resume() まで送られない。状態が変わっていれば sync は dirty のまま残す（set() は毎回新しい state を作るので参照で比べる）
    if (this.state === snapshot) this.set({ sync: "saving" });
    // 待つ間に dispose() が始まっても送る（dispose() はこの保存＝inflight の完了を待つので、新しいインスタンスと競合しない）
    if (marked !== null && (await marked) === "unwritten") {
      // 印を IndexedDB に書けなかった。送ると、届いたのに応答を受けられない（TIMEOUT）まま読み込み直したとき、印を戻せない。送らずに offline にする。
      // 印付きの下書きは unwrittenDraft に持ち、書き直し（scheduleHeldRetry）と dispose() の引き継ぎ（load(carry) が印を戻す）に任せる。
      // 次の編集か resume()（書き直しが成功したら retryHeldEdit が呼ぶ）が保存を予約し直し、そのときも先に印を書く。creatingNotes は立てたまま（未送信の空にした編集を断る側に倒す）。
      // 別タブの新しい下書きがあって退避先に書いた（"held"）なら送る（IndexedDB には残る。止めると、その下書きがある間ずっと送れない）。
      // 退避先のこのタブの項目は印付きの下書きそのもの（creatingNotes を保つ）で、load() はそこからも印を戻す。
      // 待つ間に後の編集が入っていれば（印の書き込みの失敗を知らせる onError の中の setDraft など。sync が dirty に戻っている。
      // drafts.set が同期的に投げたときは、上で saving にせず dirty のまま）、
      // offline にせず保存を予約し直す。offline にすると、その編集は次の編集か resume() まで送られない。予約した保存もまた先に印を書き、書けてから送る。
      // 予約し直すのは続けて MARK_WRITE_ATTEMPTS 回の失敗まで（上の doSave の入口で止める。onError の外の編集（エコーは除く）が入っていれば数え直してある）。
      // 数えるのは、この書き込みを始めた後に数え直していないときだけ（世代が同じ）。待つ間に数え直した編集の回数を、前の内容の書き込みの失敗で使わない
      if (markGeneration === this.markWriteGeneration) this.markWriteFailures++;
      if (this.state.sync === "dirty") {
        this.schedule();
        return;
      }
      this.set({ sync: "offline" });
      return;
    }
    // 印を書けた（または要らない）。続けた失敗の数を戻す
    this.markWriteFailures = 0;
    const res = await this.deps.putNotes(snapshot.meetingId, content, snapshot.revision, snapshot.lastAppliedSummaryVersion);
    // 成功したら、サーバーの状態は revision で分かる。以後は creatingNotes で見分けない。
    // それ以外（NETWORK・TIMEOUT（status 0）・5xx・4xx）は立てたまま。4xx（409 を含む）はこの PUT を断っただけで、前の作成の PUT が
    // 届いてノートができたかは教えない（空にした編集を未送信として扱い続ける。409 の差分 UI で採用しても、後の保存の成功か load() まで立てたまま）
    if (res.ok) this.creatingNotes = false;
    if (res.ok) {
      // 内容（参照）と要約の版の両方で比べる。版だけを変えた編集（内容が null のままなど。null は structuredClone しても同じ値）を
      // 送ったものとみなすと、その版はサーバーに届かないまま saved になる
      const unchangedSince = (s: NotesState): boolean => s.json === snapshot.json && s.lastAppliedSummaryVersion === snapshot.lastAppliedSummaryVersion;
      const stillSame = unchangedSince(this.state);
      this.set({ revision: res.value.revision, sync: stillSame ? "saved" : "dirty" });
      if (!stillSame) this.schedule();
      // stillSame が false なら保存中に編集が入っている＝控えの内容はまだ未送信。
      // 書き込みの完了を待ってから返す。dispose() はこの完了を待つので、作り直したインスタンスの load() が
      // 古い revision の控えを読んで競合にしない（§15.1 W8）。失敗は writeDraft が onError に渡す。サーバーには保存済みで、
      // 控えが古いまま残っても次の load() は差分 UI（conflict）になるだけで編集は失われない。
      // saved は stillSame を使い回さず比べ直す。上の set() の onChange の中で setDraft が呼ばれると this.state.json は
      // 未送信の内容に変わっており、stillSame（true）のまま書くと送っていない編集を saved: true で控えてしまう
      const current = this.state;
      await this.writeDraft({ json: this.accepted, revision: res.value.revision, lastAppliedSummaryVersion: current.lastAppliedSummaryVersion, savedAt: Date.now(), writer: this.deps.tabId, writeId: nextWriteId(this.deps.tabId), saved: unchangedSince(current) });
      return;
    }
    if (res.status === 409) {
      const latest = await this.deps.getNotes(snapshot.meetingId);
      this.set({ sync: "conflict", serverNotes: latest.ok ? latest.value : null });
      return;
    }
    // NETWORK / TIMEOUT / 5xx：下書きは IndexedDB にある。復帰時に resume() で再送。
    this.set({ sync: "offline" });
  }

  private set(patch: Partial<NotesState>): void {
    this.state = { ...this.state, ...patch };
    // 控え直すのは内容を置き換えたときだけ。sync だけの更新で控え直すと、エディタがその場で書き換えた後の内容を控えてしまう。
    // エディタには写しを渡す（渡された値は accepted に置く。carry は unwrittenDraft も同じオブジェクトを指すので、そのまま渡すと書き換わる）
    if ("json" in patch) {
      this.accepted = patch.json;
      this.state = { ...this.state, json: structuredClone(patch.json) };
      this.shownContent = contentKey(patch.json);
    }
    this.deps.onChange(this.state);
  }
}
```

## 10.1 下書きの保存先 `src/notes/idb-draft-store.ts`

`NotesStore` の `DraftStore` の本番実装。Phase 1 の `SettingsStore`（`src/storage/idb.ts`、§1.1 で変更なし）と同じ `settings` ストア・同じレコード形（`SettingsRecord`）に読み書きし、`DraftGuard` の判定・書き込み・退避先の更新（書かなかった内容と、上書きで追い出した別タブの未送信の下書きの退避。自分のタブの項目を置き換える・消す前の `relocateOwn` の移し替えも含む）を同じ readwrite トランザクションの中で行う（書かなかった内容・追い出した下書きが、下書きにも退避先にも無い瞬間を作らない）。IndexedDB は範囲の重なる readwrite トランザクションをタブをまたいで作成順に 1 つずつ実行するので、判定から書き込みまでの間に別タブの書き込みは入らない（Web Locks で全タブの書き込みを囲む必要がない）。トランザクションは `set()` の呼び出しの中で同期的に作る。`load(carry)` の「最初の await より前に書き始める」は、作り直したインスタンスの読み込みより先にこのトランザクションができることで満たす。W8 で `NotesStore` を生成するとき、`drafts` にこれを渡す。

```typescript
// src/notes/idb-draft-store.ts
import { STORE_SETTINGS, type SettingsRecord } from "../storage/idb";
import type { DraftGuard, DraftStore } from "./notes-store";

function valueOf(record: unknown): unknown {
  return typeof record === "object" && record !== null && "value" in record ? (record as SettingsRecord).value : undefined;
}

export class IdbDraftStore implements DraftStore {
  constructor(private readonly db: IDBDatabase) {}

  get(key: string): Promise<unknown> {
    return new Promise((resolve, reject) => {
      const req = this.db.transaction(STORE_SETTINGS, "readonly").objectStore(STORE_SETTINGS).get(key);
      req.onsuccess = () => resolve(valueOf(req.result));
      req.onerror = () => reject(req.error ?? new Error("draft read failed"));
    });
  }

  set(key: string, value: unknown, guard?: DraftGuard): Promise<boolean> {
    return new Promise((resolve, reject) => {
      const tx = this.db.transaction(STORE_SETTINGS, "readwrite");
      const store = tx.objectStore(STORE_SETTINGS);
      let written = false;
      let failure: unknown = null;
      const put = (k: string, v: unknown): void => {
        const record: SettingsRecord = { key: k, value: v };
        store.put(record);
      };
      tx.oncomplete = () => resolve(written);
      tx.onerror = () => reject(tx.error ?? new Error("draft write failed"));
      // keep が投げたときは abort して、その例外で reject する（握りつぶさない）
      tx.onabort = () => reject(failure ?? tx.error ?? new Error("draft write aborted"));
      if (guard === undefined) {
        put(key, value);
        written = true;
        return;
      }
      // 下書きと退避先を読んでから判定する（上書きされる値を退避先へ移すため、書く前に両方要る）
      const req = store.get(key);
      const heldReq = store.get(guard.holdKey);
      heldReq.onsuccess = () => {
        const stored = valueOf(req.result);
        const current = valueOf(heldReq.result);
        const held: Record<string, unknown> = typeof current === "object" && current !== null ? { ...(current as Record<string, unknown>) } : {};
        let kept: boolean;
        let evictTo: string | null = null;
        try {
          // 自分の項目の値は、置き換える・消す前に移す（別タブが移した、このインスタンスに無い下書き。DraftGuard.relocateOwn）。
          // evict より先に移す（evict が空いている項目を選ぶときに、移した値を見る）
          const own = held[guard.holdId];
          const relocateTo = own === undefined ? null : guard.relocateOwn(own, held);
          if (relocateTo !== null) held[relocateTo] = own;
          kept = guard.keep(stored);
          if (!kept) evictTo = guard.evict(stored, held);
        } catch (error) {
          failure = error;
          tx.abort();
          return;
        }
        if (!kept) {
          if (evictTo !== null) held[evictTo] = stored;
          put(key, value);
          written = true;
        }
        if (kept && guard.holdIfKept) held[guard.holdId] = value;
        else delete held[guard.holdId];
        put(guard.holdKey, held);
      };
    });
  }

  consumeHeld(holdKey: string, holdId: string, matches: (current: unknown) => boolean): Promise<boolean> {
    return new Promise((resolve, reject) => {
      const tx = this.db.transaction(STORE_SETTINGS, "readwrite");
      const store = tx.objectStore(STORE_SETTINGS);
      let removed = false;
      let failure: unknown = null;
      tx.oncomplete = () => resolve(removed);
      tx.onerror = () => reject(tx.error ?? new Error("held draft consume failed"));
      // matches が投げたときは abort して、その例外で reject する（握りつぶさない）
      tx.onabort = () => reject(failure ?? tx.error ?? new Error("held draft consume aborted"));
      const req = store.get(holdKey);
      req.onsuccess = () => {
        const current = valueOf(req.result);
        if (typeof current !== "object" || current === null || !(holdId in current)) return;
        const held: Record<string, unknown> = { ...(current as Record<string, unknown>) };
        let ok: boolean;
        try {
          ok = matches(held[holdId]);
        } catch (error) {
          failure = error;
          tx.abort();
          return;
        }
        if (!ok) return;
        delete held[holdId];
        const record: SettingsRecord = { key: holdKey, value: held };
        store.put(record);
        removed = true;
      };
    });
  }

  restoreHeld(holdKey: string, value: unknown, place: (held: Readonly<Record<string, unknown>>) => string): Promise<string> {
    return new Promise((resolve, reject) => {
      const tx = this.db.transaction(STORE_SETTINGS, "readwrite");
      const store = tx.objectStore(STORE_SETTINGS);
      let placed: string | null = null;
      let failure: unknown = null;
      tx.oncomplete = () => (placed === null ? reject(new Error("held draft restore did not write")) : resolve(placed));
      tx.onerror = () => reject(tx.error ?? new Error("held draft restore failed"));
      // place が投げたときは abort して、その例外で reject する（握りつぶさない）
      tx.onabort = () => reject(failure ?? tx.error ?? new Error("held draft restore aborted"));
      const req = store.get(holdKey);
      req.onsuccess = () => {
        const current = valueOf(req.result);
        const held: Record<string, unknown> = typeof current === "object" && current !== null ? { ...(current as Record<string, unknown>) } : {};
        let id: string;
        try {
          id = place(held);
        } catch (error) {
          failure = error;
          tx.abort();
          return;
        }
        held[id] = value;
        const record: SettingsRecord = { key: holdKey, value: held };
        store.put(record);
        placed = id;
      };
    });
  }
}
```

---

# 11. UI 状態モデル `src/ui/state.ts`

フレームワーク非依存の reducer。基本設計 §18 の各ペインが必要とする状態をまとめる。

```typescript
// src/ui/state.ts
import type { LocalBackendHealth } from "../types/recording";
import type {
  JobSummary, JobType, MeetingDetailResponse, MeetingEvent, MeetingStatusV2, SummaryResponse, TranscriptResponse,
} from "../api/contracts-phase2";
import { isJobType } from "../api/contracts-phase2";
import type { RejectedItem } from "../api/contracts-summary";

export interface UiState {
  readonly meeting: MeetingDetailResponse | null;
  readonly status: MeetingStatusV2 | null;
  readonly transcript: TranscriptResponse | null;
  readonly summary: SummaryResponse | null;
  readonly jobs: ReadonlyMap<string, JobSummary>;
  /**
   * ジョブの全件（jobs イベント）で最後に置き換えたときまでに知っていた、creationSeq の最大。まだ全件を受けていなければ null。
   * これ以下の番号で jobs に無いジョブは、サーバーで消えている（番号は使い回されない）。会議ごとの値で、会議を切り替えたら null に戻す
   */
  readonly jobsListedSeq: number | null;
  readonly progress: Readonly<Partial<Record<JobType, { done: number; total: number }>>>;
  readonly backend: LocalBackendHealth | null;
  readonly showRejected: boolean;
  /** SSE で新しい版を知ったが未取得のもの */
  readonly staleTranscriptVersion: number | null;
  readonly staleSummaryVersion: number | null;
  readonly confidenceDimBelow: number;
}

export const INITIAL_UI_STATE: UiState = {
  meeting: null, status: null, transcript: null, summary: null, jobs: new Map(), jobsListedSeq: null, progress: {},
  backend: null, showRejected: false, staleTranscriptVersion: null, staleSummaryVersion: null, confidenceDimBelow: 0.4,
};

export type UiAction =
  | { readonly type: "meeting_loaded"; readonly meeting: MeetingDetailResponse }
  | { readonly type: "transcript_loaded"; readonly transcript: TranscriptResponse }
  | { readonly type: "summary_loaded"; readonly summary: SummaryResponse }
  /** meetingId は一覧を取得した会議（JobListResponse.meetingId）。表示中の会議と違えば捨てる */
  | { readonly type: "jobs_loaded"; readonly meetingId: string; readonly jobs: ReadonlyArray<JobSummary> }
  | { readonly type: "backend"; readonly backend: LocalBackendHealth }
  | { readonly type: "event"; readonly event: MeetingEvent }
  | { readonly type: "toggle_rejected" };

export function reduce(state: UiState, action: UiAction): UiState {
  switch (action.type) {
    case "meeting_loaded":
      // 別の会議を開いたら会議ごとの状態を捨てる（前の会議の transcript・jobs を表示しない。版の比較も持ち越さない）。
      // 表示設定（backend・showRejected・confidenceDimBelow）は残す。同じ会議の読み直しは会議ごとの状態を保つ
      if (state.meeting !== null && state.meeting.meetingId !== action.meeting.meetingId) {
        return {
          ...INITIAL_UI_STATE,
          backend: state.backend, showRejected: state.showRejected, confidenceDimBelow: state.confidenceDimBelow,
          meeting: action.meeting, status: action.meeting.status,
        };
      }
      return { ...state, meeting: action.meeting, status: action.meeting.status };
    // 取得の応答は要求順に解決するとは限らない。後着した古い版で新しい版を巻き戻さない
    // （stale の印は新しい版の取得で消えているので、巻き戻ると取り直されずに古い表示が残る）。同じ版の再取得は受け入れる。
    // 版の比較は同じ会議の中だけで行い、表示中の会議と違う会議の応答（切り替え前の要求の後着）は捨てる
    case "transcript_loaded":
      if (state.meeting !== null && action.transcript.meetingId !== state.meeting.meetingId) return state;
      if (state.transcript !== null && state.transcript.meetingId === action.transcript.meetingId
          && action.transcript.transcriptVersion < state.transcript.transcriptVersion) return state;
      return {
        ...state,
        transcript: action.transcript,
        staleTranscriptVersion: state.staleTranscriptVersion !== null && state.staleTranscriptVersion <= action.transcript.transcriptVersion ? null : state.staleTranscriptVersion,
      };
    case "summary_loaded":
      if (state.meeting !== null && action.summary.meetingId !== state.meeting.meetingId) return state;
      if (state.summary !== null && state.summary.meetingId === action.summary.meetingId
          && action.summary.version < state.summary.version) return state;
      return {
        ...state,
        summary: action.summary,
        staleSummaryVersion: state.staleSummaryVersion !== null && state.staleSummaryVersion <= action.summary.version ? null : state.staleSummaryVersion,
      };
    case "jobs_loaded": {
      // transcript_loaded と同じく、会議の切り替え前に出した要求の後着は捨てる（前の会議の jobs を混ぜない）
      if (state.meeting !== null && action.meetingId !== state.meeting.meetingId) return state;
      // 応答は、全件の置き換え（jobs イベント）より前に読んだ一覧かもしれない。そのとき消えていたジョブの行だけを除く（足すと戻ってしまう）。
      // 要求の前後だけで応答を丸ごと捨てない。置き換えより後に読んだ新しい行まで失い、取り直すきっかけも無い
      const listed = state.jobsListedSeq;
      const rows = listed === null ? action.jobs : action.jobs.filter((j) => j.creationSeq > listed || state.jobs.has(j.jobId));
      // applyEvent の job と同じ updatedAt 比較をかける。無条件に上書きすると、
      // SSE で先に届いた新しい状態を、後から解決した一覧取得の古い行が巻き戻す。
      const jobs = new Map(state.jobs);
      // 全件だが置き換えない（jobs イベントと違い、live のイベントとの前後が決まっていない。取得の後に作られたジョブを消してしまう）
      putJobs(jobs, rows);
      return { ...state, jobs };
    }
    case "backend":
      return { ...state, backend: action.backend };
    case "toggle_rejected":
      return { ...state, showRejected: !state.showRejected };
    case "event":
      return applyEvent(state, action.event);
  }
}

/** ジョブの種別と Chunk の組。サーバーはこの組ごとに 1 行しか持たない（種別に空白は入らない） */
function jobSlot(job: JobSummary): string {
  return `${job.jobType} ${job.chunkId ?? ""}`;
}

/**
 * rows を順に jobs に入れる。古い行（補完・一覧の取得の後着）は入れない。1 件でも入れたら true を返す。
 * サーバーのジョブは種別と Chunk の組（merge・要約は種別）ごとに 1 行だけ（サーバー §6 の一意制約）で、作り直すと id が変わる
 * （撮り直しの後の merge など）。1 件ずつの job イベントでは前の行が消えたことは知らされないので、作り直した行を受けたときに入れ替える。
 * 残すと、件数が合わず、作り直す前の失敗が再試行できないまま失敗の一覧に残る。
 * 前の行は、id（jobs のキー）と、種別と Chunk の組の索引で引く。1 行ごとに jobs 全体を探すと、長い会議の一覧（Chunk ごとに 2 件以上）で
 * 件数の 2 乗の比較になり、読み直すたびに画面が止まる
 */
function putJobs(jobs: Map<string, JobSummary>, rows: ReadonlyArray<JobSummary>): boolean {
  const idsBySlot = new Map<string, Set<string>>();
  const index = (job: JobSummary): void => {
    const ids = idsBySlot.get(jobSlot(job));
    if (ids === undefined) idsBySlot.set(jobSlot(job), new Set([job.jobId]));
    else ids.add(job.jobId);
  };
  for (const j of jobs.values()) index(j);
  let changed = false;
  for (const row of rows) {
    const same: JobSummary[] = [];
    for (const id of new Set([row.jobId, ...(idsBySlot.get(jobSlot(row)) ?? [])])) {
      const held = jobs.get(id);
      if (held !== undefined) same.push(held);
    }
    // 同じジョブは更新時刻で、作り直したジョブ（id が違う）は作った順の番号で比べる。更新時刻は、サーバーの時計が戻ると消えた前のジョブの方が新しくなる
    if (same.some((j) => (j.jobId === row.jobId ? j.updatedAt > row.updatedAt : j.creationSeq > row.creationSeq))) continue;
    // 入れ替えた行は索引からも消す（後の行が、消えた前の行と比べられないように）
    for (const j of same) {
      jobs.delete(j.jobId);
      idsBySlot.get(jobSlot(j))?.delete(j.jobId);
    }
    jobs.set(row.jobId, row);
    index(row);
    changed = true;
  }
  return changed;
}

function applyEvent(state: UiState, event: MeetingEvent): UiState {
  switch (event.type) {
    case "job": {
      const jobs = new Map(state.jobs);
      return putJobs(jobs, [event.job]) ? { ...state, jobs } : state;
    }
    // 全件。一覧に無い前のジョブは捨てる。同じ id の新しい行を既に受けていれば、それを残す
    case "jobs":
      return {
        ...state,
        // 手元にあったジョブの番号も数える。一番新しいジョブが作り直されずに消えると、その番号は一覧のどれよりも大きい
        jobsListedSeq: [...state.jobs.values(), ...event.jobs].reduce((max, j) => Math.max(max, j.creationSeq), state.jobsListedSeq ?? 0),
        jobs: new Map(event.jobs.map((j) => {
          const current = state.jobs.get(j.jobId);
          return [j.jobId, current !== undefined && current.updatedAt > j.updatedAt ? current : j] as const;
        })),
      };
    case "meeting_status":
      return { ...state, status: event.status };
    // 版の印は大きい方を残す。補完（接続時点の版）が live の新しい版の後に届いても、印を古い版へ戻さない
    case "transcript_version":
      return state.transcript !== null && state.transcript.transcriptVersion >= event.transcriptVersion
        ? state
        : { ...state, staleTranscriptVersion: Math.max(state.staleTranscriptVersion ?? 0, event.transcriptVersion) };
    case "summary_version":
      return state.summary !== null && state.summary.version >= event.version
        ? state
        : { ...state, staleSummaryVersion: Math.max(state.staleSummaryVersion ?? 0, event.version) };
    case "progress":
      return { ...state, progress: { ...state.progress, [event.jobType]: { done: event.done, total: event.total } } };
  }
}

// ---- セレクタ ----

/** Phase 2 の種別ごとの件数。知らない種別のジョブは数えない（失敗は failedJobs に出る）。 */
export function jobCounts(state: UiState): Record<JobType, Record<"done" | "failed" | "active" | "total", number>> {
  const out: Record<JobType, Record<"done" | "failed" | "active" | "total", number>> = {
    vad_chunk: { done: 0, failed: 0, active: 0, total: 0 },
    transcribe_chunk: { done: 0, failed: 0, active: 0, total: 0 },
    merge_transcript: { done: 0, failed: 0, active: 0, total: 0 },
    synthesize_minutes: { done: 0, failed: 0, active: 0, total: 0 },
  };
  for (const j of state.jobs.values()) {
    if (!isJobType(j.jobType)) continue;      // Phase 3 の種別（diarize_meeting など）。応答の検査は通すので、ここで除く（数えようとすると画面が落ちる）
    const c = out[j.jobType];
    c.total++;
    if (j.status === "completed") c.done++;
    else if (j.status === "failed") c.failed++;
    else if (j.status !== "cancelled") c.active++;
  }
  return out;
}

export function failedJobs(state: UiState): JobSummary[] {
  return [...state.jobs.values()].filter((j) => j.status === "failed");
}

/** confidence が閾値未満のセグメント ID（薄字表示、基本設計 §18）。 */
export function dimmedSegmentIds(state: UiState): ReadonlySet<string> {
  const ids = new Set<string>();
  if (state.transcript === null) return ids;
  for (const s of state.transcript.segments) {
    if (s.confidence !== null && s.confidence < state.confidenceDimBelow) ids.add(s.id);
  }
  return ids;
}

/** 引用先の segment が表示中の transcript にない要約の項目（基本設計 §12.7「transcript が進んだ後の引用」）。 */
export interface UnresolvedCitation {
  readonly kind: "topic" | "decision" | "actionItem";
  /** summary.topics / decisions / actionItems の添字 */
  readonly index: number;
  readonly missingSegmentIds: ReadonlyArray<string>;
  /** 決定事項・アクションは生成時に保存した逐語引用を出す（transcript へは飛ばない）。話題は引用を持たないので null */
  readonly quote: string | null;
}

/**
 * 要約の生成後に transcript の版が進むと（撮り直しの入れ替え・手動 STT など）、引用先の segment が消えていることがある。
 * 要約は書き換えないので（§12.7）、表示中の transcript と照合して、飛べない引用を項目ごとに返す。
 * evidenceSpan.segmentId はサーバーの検証で sourceSegmentIds のどれかに限られるので、sourceSegmentIds だけを見ればよい。
 * 同じ版でも照合する。サーバーは行の入れ替えを版を上げるのと同じトランザクションで行うので、同じ版なら引用先はそろっていて
 * 結果は変わらない（版の比較だけに頼らない）。transcript が要約より古い（取得待ち）ときだけ照合しない（取り直すと解消する）。
 * このときの空は「照合しなかった」で、引用がそろった意味ではない。描画は citationNotice の pending で見分ける
 */
export function unresolvedCitations(state: UiState): ReadonlyArray<UnresolvedCitation> {
  if (state.summary === null || state.transcript === null) return [];
  const summary = state.summary.summary;
  if (summary.transcriptVersion > state.transcript.transcriptVersion) return [];
  const present = new Set(state.transcript.segments.map((seg) => seg.id));
  const out: UnresolvedCitation[] = [];
  const check = (kind: UnresolvedCitation["kind"], index: number, ids: ReadonlyArray<string>, quote: string | null): void => {
    const missing = ids.filter((id) => !present.has(id));
    if (missing.length > 0) out.push({ kind, index, missingSegmentIds: missing, quote });
  };
  summary.topics.forEach((t, i) => check("topic", i, t.sourceSegmentIds, null));
  summary.decisions.forEach((d, i) => check("decision", i, d.sourceSegmentIds, d.quote));
  summary.actionItems.forEach((a, i) => check("actionItem", i, a.sourceSegmentIds, a.quote));
  return out;
}

/** 要約の項目ごとの、飛べない引用の代わりに出す文言（§15.1 W12）。 */
export interface CitationNotice {
  /**
   * 表示中の transcript が要約より古いか、まだ無い（取得待ち）。照合できないので items は空で、W12 はどの項目にも根拠リンクを出さない
   * （飛び先の行が要約の版のものか分からない）。transcript を取り直して要約と同じ版以降になると false になる
   */
  readonly pending: boolean;
  /** 要約欄の先頭に出す案内。飛べない引用がなければ null（このとき items は空） */
  readonly banner: string | null;
  /** 項目（kind と index）ごとに、根拠リンクの代わりに出す文言 */
  readonly items: ReadonlyArray<{ readonly kind: UnresolvedCitation["kind"]; readonly index: number; readonly text: string }>;
}

/**
 * 要約欄の描画用（基本設計 §12.7）。unresolvedCitations を項目ごとの文言にする。
 * 決定事項・アクションは保存した逐語引用を「生成時の引用」として出し、話題は「根拠の行は作り直されました」と出す。
 * 該当する項目では transcript へのリンクを出さない（描画側は kind と index で引く）。
 * transcript が要約より古い・まだ無いときは pending を返す（unresolvedCitations の空は「照合しなかった」で、引用がそろった意味ではない）
 */
export function citationNotice(state: UiState): CitationNotice {
  // unresolvedCitations は照合しないとき（取得待ち）も空を返すので、「飛べない引用が無い」と区別してここで判定する
  if (state.summary !== null && (state.transcript === null || state.summary.summary.transcriptVersion > state.transcript.transcriptVersion)) {
    return { pending: true, banner: null, items: [] };
  }
  const unresolved = unresolvedCitations(state);
  if (unresolved.length === 0) return { pending: false, banner: null, items: [] };
  return {
    pending: false,
    banner: "transcript が更新されました。必要なら再生成してください。",
    items: unresolved.map((u) => ({
      kind: u.kind,
      index: u.index,
      text: u.quote === null ? "根拠の行は作り直されました" : `生成時の引用：「${u.quote}」`,
    })),
  };
}

/** 折りたたみが開いているときだけ rejected を返す。 */
export function visibleRejected(state: UiState): ReadonlyArray<RejectedItem> {
  if (!state.showRejected || state.summary === null) return [];
  return state.summary.summary.rejected;
}

/** ヘッダ表示用。録音（Phase 1）とは独立した「保存・処理」の健全性。 */
export function backendBanner(state: UiState): string | null {
  const b = state.backend;
  if (b === null) return null;
  if (b.unauthorized) return "サーバーのトークンが無効です。設定を確認してください。";
  if (b.status === "UNREACHABLE") return state.status === "recording"
    ? "サーバー未接続 ── 録音は継続中。処理はサーバー起動後に再開します。"
    : "サーバー未接続 ── 処理はサーバー起動後に再開します。";
  if (b.status === "DEGRADED") return "サーバーが高負荷です。処理は継続中です。";
  return null;
}
```

---

# 12. テストコード

Phase 1 §24 のハーネス（`test/harness.ts`）をそのまま使い、以下を追加する。実行環境は Phase 1 と同じ（Vitest、Node、fake-indexeddb）。`MediaStream` と `EventSource` は Node に存在しないため、テスト内で最小限の Fake を定義する。

## 12.1 System Audio

```typescript
// test/system-audio.test.ts
import { describe, expect, it } from "vitest";
import { acquireSystemAudio, type SystemAudioDeps } from "../src/recording/system-audio";
import { createInitialHealth } from "../src/recording/recording-health-monitor";

class FakeTrack extends EventTarget {
  stopped = false;
  constructor(readonly kind: "audio" | "video") {
    super();
  }
  stop(): void {
    this.stopped = true;
  }
  end(): void {
    this.dispatchEvent(new Event("ended"));
  }
}

class FakeMediaStream {
  constructor(private readonly tracks: FakeTrack[]) {}
  getAudioTracks(): FakeTrack[] {
    return this.tracks.filter((t) => t.kind === "audio");
  }
  getVideoTracks(): FakeTrack[] {
    return this.tracks.filter((t) => t.kind === "video");
  }
}
(globalThis as Record<string, unknown>).MediaStream = FakeMediaStream;

function deps(impl: () => Promise<unknown>, onEnded = () => undefined): SystemAudioDeps & { health: ReturnType<typeof createInitialHealth> } {
  const health = createInitialHealth("running");
  return { getDisplayMedia: impl as SystemAudioDeps["getDisplayMedia"], health, onEnded };
}

describe("System Audio 取得", () => {
  it("getDisplayMedia がなければ UNSUPPORTED", async () => {
    const r = await acquireSystemAudio(null);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toBe("UNSUPPORTED");
  });

  it("利用者がキャンセルしたら DENIED、SYSTEM_UNAVAILABLE を記録し録音は続く", async () => {
    const d = deps(async () => {
      throw new DOMException("cancelled", "NotAllowedError");
    });
    const r = await acquireSystemAudio(d);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toBe("DENIED");
    expect(d.health.degradedReasons).toContain("SYSTEM_UNAVAILABLE");
    expect(d.health.degradedReasons).not.toContain("MIC_TRACK_ENDED");
  });

  it("音声トラックがなければ NO_AUDIO_TRACK", async () => {
    const d = deps(async () => new FakeMediaStream([new FakeTrack("video")]));
    const r = await acquireSystemAudio(d);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toBe("NO_AUDIO_TRACK");
  });

  it("成功時は video を止め audio だけを返し、共有停止で SYSTEM_TRACK_ENDED", async () => {
    const video = new FakeTrack("video");
    const audio = new FakeTrack("audio");
    let ended = 0;
    const d = deps(async () => new FakeMediaStream([video, audio]), () => {
      ended++;
    });
    const r = await acquireSystemAudio(d);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(video.stopped).toBe(true);
    expect(audio.stopped).toBe(false);
    expect((r.stream as unknown as FakeMediaStream).getAudioTracks()).toHaveLength(1);
    audio.end();
    expect(ended).toBe(1);
    expect(d.health.degradedReasons).toContain("SYSTEM_TRACK_ENDED");
    r.stop();
    expect(audio.stopped).toBe(true);
  });
});
```

## 12.2 複数ソース録音とドリフト集計

```typescript
// test/multi-source.test.ts
import { describe, expect, it } from "vitest";
import { MultiSourceRecorder, driftStats, percentile, type SourceController } from "../src/recording/multi-source-recorder";
import { createInitialHealth } from "../src/recording/recording-health-monitor";
import type { AudioSource, SessionClock } from "../src/types/recording";

class FakeController implements SourceController {
  sessionClock: SessionClock | null = null;
  chunkCount = 0;
  readonly calls: string[] = [];
  registerMeeting: boolean | null = null;
  /** stop に渡された引数。省略時は空配列のまま記録する */
  readonly stopArgs: unknown[][] = [];
  constructor(readonly source: AudioSource, private readonly startPerf: number) {}
  async start(_m: string, _t: string, _c: number, options: { registerMeeting: boolean }): Promise<void> {
    this.registerMeeting = options.registerMeeting;
    this.sessionClock = { sessionStartEpochMs: 0, performanceTimeOrigin: 0, sessionStartPerformanceMs: this.startPerf, audioContextStartTime: 0, nativeSampleRate: 48000, audioFrameCount: 0 };
    this.calls.push("start");
  }
  async stop(...args: unknown[]): Promise<void> {
    this.stopArgs.push(args);
    this.calls.push("stop");
  }
  async flush(): Promise<void> {
    this.calls.push("flush");
  }
}

function build(systemAvailable: boolean) {
  const controllers: FakeController[] = [];
  const order: string[] = [];
  let now = 1000;
  const rec = new MultiSourceRecorder({
    createController: (source) => {
      const c = new FakeController(source, now);
      controllers.push(c);
      return c;
    },
    acquireMic: async () => ({}) as MediaStream,
    acquireSystem: async () => (systemAvailable ? ({}) as MediaStream : null),
    health: createInitialHealth("running"),
    now: () => now,
  });
  return { rec, controllers, order, setNow: (v: number) => (now = v) };
}

describe("MultiSourceRecorder", () => {
  it("System 取得不可なら Mic-only で開始し、Mic だけが会議を登録する", async () => {
    const { rec, controllers } = build(false);
    const r = await rec.start("m", "t", 1);
    expect(r.systemEnabled).toBe(false);
    expect(rec.hasSystem).toBe(false);
    expect(controllers).toHaveLength(1);
    expect(controllers[0].registerMeeting).toBe(true);
    expect(rec.sampleDrift()).toBeNull();
    const counts = await rec.stop();
    expect(counts).toEqual({ mic: 0, system: 0 });
  });

  it("System ありなら 2 Controller、System は registerMeeting=false、停止は System → Mic の順", async () => {
    const { rec, controllers } = build(true);
    await rec.start("m", "t", 1);
    expect(controllers.map((c) => [c.source, c.registerMeeting])).toEqual([["mic", true], ["system", false]]);
    controllers[0].chunkCount = 3;
    controllers[1].chunkCount = 2;
    const stopOrder: string[] = [];
    for (const c of controllers) {
      const orig = c.stop.bind(c);
      c.stop = async () => {
        stopOrder.push(c.source);
        await orig();
      };
    }
    expect(await rec.stop()).toEqual({ mic: 3, system: 2 });
    expect(stopOrder).toEqual(["system", "mic"]);
  });

  it("停止理由と検出時刻を Mic の Controller へそのまま渡し、System には渡さない", async () => {
    // Arrange
    const { rec, controllers } = build(true);
    await rec.start("m", "t", 1);
    // Act
    await rec.stop("mic_ended", 123456);
    // Assert
    expect(controllers[0].stopArgs).toEqual([["mic_ended", 123456]]);
    expect(controllers[1].stopArgs).toEqual([[]]);
  });

  it("Mic と System の停止が両方失敗したら、Mic の失敗を先頭にした AggregateError で両方を報告する", async () => {
    // Arrange
    const { rec, controllers } = build(true);
    await rec.start("m", "t", 1);
    const micError = new Error("mic stop failed");
    const systemError = new Error("system stop failed");
    controllers[0].stop = async () => { throw micError; };
    controllers[1].stop = async () => { throw systemError; };
    // Act
    const error = await rec.stop().catch((e: unknown) => e);
    // Assert
    if (!(error instanceof AggregateError)) throw new Error("AggregateError expected");
    expect(error.errors).toEqual([micError, systemError]);
  });

  it("ドリフト差は mic − system で記録され、P95/P99 を返す", async () => {
    const { rec, controllers, setNow } = build(true);
    await rec.start("m", "t", 1);
    // 60 分ぶん、30 秒ごとに 120 サンプル。System の音声時計を少しずつ遅らせる。
    for (let i = 1; i <= 120; i++) {
      const t = 1000 + i * 30000;
      setNow(t);
      controllers[0].sessionClock!.audioFrameCount = i * 480000;                 // Mic はドリフトなし
      controllers[1].sessionClock!.audioFrameCount = i * 480000 - Math.round(i * 16 * 0.5); // System は 0.5ms/30s 遅れ
      rec.sampleDrift();
    }
    expect(rec.driftSamples).toHaveLength(120);
    const s = rec.stats();
    expect(s.count).toBe(120);
    expect(s.max).toBeLessThanOrEqual(61);
    expect(s.p95).toBeLessThan(100);   // v4.0 §123 の受入基準
    expect(s.p99).toBeLessThan(250);
  });

  it("percentile / driftStats の境界", () => {
    expect(percentile([], 95)).toBe(0);
    expect(percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95)).toBe(10);
    expect(percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50)).toBe(5);
    expect(driftStats([])).toEqual({ count: 0, p95: 0, p99: 0, max: 0 });
  });
});
```

## 12.3 2 系統の finalize

```typescript
// test/finalizer-two-sources.test.ts
import { describe, expect, it } from "vitest";
import { createHarness, makeChunkRecord, BASE_URL, TOKEN } from "./harness";
import { finalizeMeeting } from "../src/recording/finalizer";
import type { AudioChunkRecord, MeetingRecord } from "../src/types/recording";
import { makeChunkKey } from "../src/recording/recording-controller";

async function systemChunk(meetingId: string, seq: number): Promise<AudioChunkRecord> {
  const r = await makeChunkRecord(meetingId, seq);
  const meta = { ...r.meta, source: "system" as const };
  return { ...r, chunkKey: makeChunkKey(meetingId, "system", seq), meta };
}

describe("finalize（mic + system）", () => {
  it("両 source を検証し expectedChunkCounts に実数を入れる", async () => {
    const h = await createHarness();
    const meetingId = "m-two";
    const meeting: MeetingRecord = {
      meetingId, title: "t", status: "stop_requested",
      sessionClock: { sessionStartEpochMs: 0, performanceTimeOrigin: 0, sessionStartPerformanceMs: 0, audioContextStartTime: 0, nativeSampleRate: 48000, audioFrameCount: 960000 },
      consentConfirmedAt: 1, createdAt: 1, updatedAt: 1, endedAt: null, finalChunkCount: null,
    };
    await h.meetingStore.put(meeting);
    const records = [await makeChunkRecord(meetingId, 0), await makeChunkRecord(meetingId, 1), await systemChunk(meetingId, 0)];
    for (const r of records) {
      await h.chunkStore.putChunk(r);
      await h.scheduler.enqueue(r.chunkKey);
    }
    for (let i = 0; i < 10; i++) await h.advance(100);

    let finalizeBody: unknown = null;
    const fetchSpy: typeof fetch = async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (url.endsWith("/finalize") && init?.body) finalizeBody = JSON.parse(String(init.body));
      return h.server.fetch(input, init);
    };
    const result = await finalizeMeeting({ chunkStore: h.chunkStore, meetingStore: h.meetingStore, scheduler: h.scheduler, baseUrl: BASE_URL, token: TOKEN, fetchImpl: fetchSpy, unpersistedChunkCount: () => 0 }, meetingId);
    expect(result.ok).toBe(true);
    expect((finalizeBody as { expectedChunkCounts: unknown }).expectedChunkCounts).toEqual({ mic: 2, system: 1 });
    expect((await h.meetingStore.get(meetingId))?.status).toBe("finalized");
  });

  it("system 側が未登録なら waiting_local_save で止まる", async () => {
    const h = await createHarness();
    const meetingId = "m-wait";
    await h.meetingStore.put({
      meetingId, title: "t", status: "stop_requested",
      sessionClock: { sessionStartEpochMs: 0, performanceTimeOrigin: 0, sessionStartPerformanceMs: 0, audioContextStartTime: 0, nativeSampleRate: 48000, audioFrameCount: 0 },
      consentConfirmedAt: 1, createdAt: 1, updatedAt: 1, endedAt: null, finalChunkCount: null,
    });
    const mic = await makeChunkRecord(meetingId, 0);
    await h.chunkStore.putChunk(mic);
    await h.scheduler.enqueue(mic.chunkKey);
    for (let i = 0; i < 10; i++) await h.advance(100);
    h.backend.status = "UNREACHABLE";
    const sys = await systemChunk(meetingId, 0);
    await h.chunkStore.putChunk(sys);
    await h.scheduler.enqueue(sys.chunkKey);
    await h.advance(100);
    const result = await finalizeMeeting({ chunkStore: h.chunkStore, meetingStore: h.meetingStore, scheduler: h.scheduler, baseUrl: BASE_URL, token: TOKEN, fetchImpl: h.server.fetch, unpersistedChunkCount: () => 0 }, meetingId);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.stage).toBe("waiting_local_save");
  });

  it("finalize がタイムアウトしても会議を finalizing のまま残さない", async () => {
    const h = await createHarness();
    const meetingId = "m-fin-timeout";
    await h.meetingStore.put({
      meetingId, title: "t", status: "stop_requested",
      sessionClock: { sessionStartEpochMs: 0, performanceTimeOrigin: 0, sessionStartPerformanceMs: 0, audioContextStartTime: 0, nativeSampleRate: 48000, audioFrameCount: 960000 },
      consentConfirmedAt: 1, createdAt: 1, updatedAt: 1, endedAt: null, finalChunkCount: null,
    });
    const mic = await makeChunkRecord(meetingId, 0);
    await h.chunkStore.putChunk(mic);
    await h.scheduler.enqueue(mic.chunkKey);
    for (let i = 0; i < 10; i++) await h.advance(100);

    // finalize だけ応答しない fetch。abort シグナルを受けて初めて reject する。
    const hangingFetch: typeof fetch = (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if (!url.endsWith("/finalize")) return h.server.fetch(input, init);
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    };

    const result = await finalizeMeeting(
      { chunkStore: h.chunkStore, meetingStore: h.meetingStore, scheduler: h.scheduler, baseUrl: BASE_URL, token: TOKEN, timeoutMs: 20, fetchImpl: hangingFetch, unpersistedChunkCount: () => 0 },
      meetingId,
    );
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.stage).toBe("finalize");
      // 分類は detail の文字列でなく reason で行う（Phase 1 §22）。App はこれを見て時間をおいて再試行する
      expect(result.reason).toBe("network");
    }

    // finalizing 前の値へ戻っており、復帰後に再度 finalize を呼べる。endedAt は再試行で同じ値を送るため残す
    const after = await h.meetingStore.get(meetingId);
    expect(after?.status).toBe("stop_requested");
    expect(after?.endedAt).not.toBeNull();
    expect(after?.finalChunkCount).toBeNull();
  });
});
```

## 12.4 SSE クライアント

```typescript
// test/events.test.ts
import { describe, expect, it, vi } from "vitest";
import { BACKFILL_RETRY_DELAYS_MS, FetchEventSource, MeetingEventsClient, SSE_CONNECT_TIMEOUT_MS, SSE_IDLE_TIMEOUT_MS, SSE_STABLE_MS, normalizeEvent, type EventSourceLike } from "../src/api/events";
import type { JobListResponse, MeetingDetailResponse, MeetingEvent } from "../src/api/contracts-phase2";
import { Phase2Client } from "../src/api/phase2-client";

class FakeEventSource implements EventSourceLike {
  readonly listeners = new Map<string, Array<(e: MessageEvent<string>) => void>>();
  closed = false;
  addEventListener(type: string, listener: (e: MessageEvent<string>) => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }
  close(): void {
    this.closed = true;
  }
  emit(type: string, data?: string): void {
    for (const l of this.listeners.get(type) ?? []) l({ data } as MessageEvent<string>);
  }
}

// サーバーは値の無い列も null で送る（model_dump）
const serverJobRow = {
  creation_seq: 4, id: "j1", meeting_id: "m", chunk_id: null, job_type: "merge_transcript", status: "completed", priority: 200,
  attempts: 1, max_attempts: 5, model_name: null, error_class: null, last_error: null, duration_ms: null, updated_at: 10, created_at: 1,
};

const emptyJobs: JobListResponse = { meetingId: "m", jobs: [], counts: { pending: 0, leased: 0, processing: 0, retrying: 0, completed: 0, failed: 0, cancelled: 0 } };

const meetingDetail: MeetingDetailResponse = {
  meetingId: "m", title: "t", status: "transcribing",
  chunkCounts: { mic: 2, system: 0 },
  sttStatusCounts: { pending: 0, queued: 0, processing: 0, completed: 2, skipped: 0, failed: 0 },
  transcriptVersion: 3, latestSummaryVersion: 2,
  sttModelUsed: "small", llmModelUsed: null, syncDriftMs: null,
};

describe("MeetingEventsClient", () => {
  it("snake_case の job 行を camelCase に変換して通知する", () => {
    const ev = normalizeEvent({ type: "job", job: serverJobRow });
    expect(ev).toEqual({ type: "job", job: { jobId: "j1", creationSeq: 4, jobType: "merge_transcript", status: "completed", chunkId: null, attempts: 1, errorClass: null, lastError: null, modelName: null, durationMs: null, updatedAt: 10 } });
    expect(normalizeEvent({ type: "nope" })).toBeNull();
    expect(normalizeEvent({ type: "transcript_version", transcriptVersion: 2 })).toEqual({ type: "transcript_version", transcriptVersion: 2 });
  });

  it("ジョブの全件（jobs）は各行を変換して通知し、読めない行が混ざれば全体を捨てる", () => {
    // 一覧に無い id は「消えた」と読まれるので、読めない行だけを除いて渡すと、実在するジョブを画面から消す
    const row = { ...serverJobRow, id: "j2", chunk_id: "c", job_type: "vad_chunk", status: "pending" };
    const ev = normalizeEvent({ type: "jobs", jobs: [serverJobRow, row] });
    expect(ev?.type === "jobs" ? ev.jobs.map((j) => [j.jobId, j.jobType, j.chunkId]) : null).toEqual([["j1", "merge_transcript", null], ["j2", "vad_chunk", "c"]]);
    expect(normalizeEvent({ type: "jobs", jobs: [] })).toEqual({ type: "jobs", jobs: [] });
    expect(normalizeEvent({ type: "jobs", jobs: [serverJobRow, { id: 1 }] })).toBeNull();
    expect(normalizeEvent({ type: "jobs", jobs: [serverJobRow, null] })).toBeNull();
    expect(normalizeEvent({ type: "jobs", jobs: { j1: serverJobRow } })).toBeNull();
    expect(normalizeEvent({ type: "jobs" })).toBeNull();
  });

  it.each([
    ["知らない status", { status: "exploded" }],
    ["文字列でない chunk_id", { chunk_id: 7 }],
    ["数でない attempts", { attempts: "1" }],
    ["文字列でない error_class", { error_class: { code: "OOM" } }],
    ["数でない updated_at", { updated_at: "10" }],
    ["updated_at が無い", { updated_at: undefined }],
    ["creation_seq が無い", { creation_seq: undefined }],
    ["chunk_id が無い", { chunk_id: undefined }],
    ["error_class が無い", { error_class: undefined }],
    ["last_error が無い", { last_error: undefined }],
    ["model_name が無い", { model_name: undefined }],
    ["duration_ms が無い", { duration_ms: undefined }],
  ])("形の違うジョブの行は、既定値で補わずに捨てる（%s）", (_name, broken) => {
    // 補って通すと、壊れた行が今の行を上書きし、全件（jobs）なら一覧ごと置き換える
    const row = { ...serverJobRow, ...broken };
    expect(normalizeEvent({ type: "job", job: row })).toBeNull();
    expect(normalizeEvent({ type: "jobs", jobs: [serverJobRow, row] })).toBeNull();
  });

  it("種別ごとの必須フィールドが欠けたペイロードは捨てる", () => {
    // job が無い job イベントを通すと applyEvent が event.job.jobId で落ちる
    expect(normalizeEvent({ type: "job" })).toBeNull();
    expect(normalizeEvent({ type: "job", job: { id: 1 } })).toBeNull();
    expect(normalizeEvent({ type: "transcript_version" })).toBeNull();
    expect(normalizeEvent({ type: "summary_version", version: "2" })).toBeNull();
    expect(normalizeEvent({ type: "meeting_status", status: "bogus" })).toBeNull();
    expect(normalizeEvent({ type: "progress", jobType: "nope", done: 1, total: 2 })).toBeNull();
    expect(normalizeEvent({ type: "progress", jobType: "vad_chunk", done: 1 })).toBeNull();
    // 正しいものは通る
    expect(normalizeEvent({ type: "meeting_status", status: "transcribing" })).toEqual({ type: "meeting_status", status: "transcribing" });
    expect(normalizeEvent({ type: "progress", jobType: "vad_chunk", done: 1, total: 2 })).toEqual({ type: "progress", jobType: "vad_chunk", done: 1, total: 2 });
  });

  it("初回接続と再接続のたびに会議状態と jobs を補完する", async () => {
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    let jobsCount = 0;
    let meetingCount = 0;
    let passedToken: string | null = null;
    const jobs: JobListResponse = { meetingId: "m", jobs: [{ jobId: "j9", creationSeq: 9, jobType: "vad_chunk", status: "completed", chunkId: "c", attempts: 1, errorClass: null, lastError: null, modelName: null, durationMs: 5, updatedAt: 99 }], counts: { pending: 0, leased: 0, processing: 0, retrying: 0, completed: 1, failed: 0, cancelled: 0 } };
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: (url, token) => {
        expect(url.pathname).toBe("/v1/meetings/m/events");
        passedToken = token;                      // transport が Bearer に載せる（EventSource ではヘッダを付けられない）
        es = new FakeEventSource();
        return es;
      },
      fetchJobs: async () => {
        jobsCount++;
        return jobs;
      },
      fetchMeeting: async () => {
        meetingCount++;
        return meetingDetail;
      },
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    if (es === null) throw new Error("no es");
    const source: FakeEventSource = es;
    expect(passedToken).toBe("tok");
    // 初回：確定から購読開始までに出たイベントは SSE に乗らないので、初回も補完する
    source.emit("open");
    await new Promise((r) => setTimeout(r, 0));
    expect(meetingCount).toBe(1);
    expect(jobsCount).toBe(1);
    received.length = 0;
    source.emit("job", JSON.stringify({ type: "job", job: serverJobRow }));
    source.emit("summary_version", JSON.stringify({ type: "summary_version", version: 1 }));
    source.emit("jobs", JSON.stringify({ type: "jobs", jobs: [serverJobRow] }));
    expect(received.map((e) => e.type)).toEqual(["job", "summary_version", "jobs"]);

    received.length = 0;
    source.emit("error");
    source.emit("open");
    await new Promise((r) => setTimeout(r, 0));
    expect(meetingCount).toBe(2);
    expect(jobsCount).toBe(2);
    // 切断中に落ちた status と各版が戻る。jobs だけでは status が古いままになる。
    expect(received).toEqual([
      { type: "meeting_status", status: "transcribing" },
      { type: "transcript_version", transcriptVersion: 3 },
      { type: "summary_version", version: 2 },
      { type: "jobs", jobs: jobs.jobs },          // 全件なので置き換え。切断中に作り直されて消えた id も画面から消える
    ]);
    client.close();
    expect(source.closed).toBe(true);
  });

  it("補完中に届いた live イベントは補完の後に流し、古い補完の値で上書きしない", async () => {
    // Arrange: 補完の GET /meetings を止めておく
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    let resolveMeeting: (m: MeetingDetailResponse) => void = () => undefined;
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: () => new Promise((resolve) => (resolveMeeting = resolve)),
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    // Act: 補完の応答より先に、新しい live の値が届く
    source.emit("meeting_status", JSON.stringify({ type: "meeting_status", status: "completed" }));
    source.emit("transcript_version", JSON.stringify({ type: "transcript_version", transcriptVersion: 4 }));
    expect(received).toEqual([]);
    resolveMeeting(meetingDetail);                       // 補完は接続時点の transcribing / 版 3
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 補完の後に live を流すので、最後に残るのは live の値
    expect(received).toEqual([
      { type: "meeting_status", status: "transcribing" },
      { type: "transcript_version", transcriptVersion: 3 },
      { type: "summary_version", version: 2 },
      { type: "jobs", jobs: [] },
      { type: "meeting_status", status: "completed" },
      { type: "transcript_version", transcriptVersion: 4 },
    ]);
    // 補完の後は保留しない
    source.emit("summary_version", JSON.stringify({ type: "summary_version", version: 3 }));
    expect(received.at(-1)).toEqual({ type: "summary_version", version: 3 });
  });

  it("補完中に再接続したら、古い接続の補完の結果は捨てる", async () => {
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    const pending: Array<(m: MeetingDetailResponse) => void> = [];
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: () => new Promise((resolve) => pending.push(resolve)),
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    source.emit("error");
    source.emit("open");
    pending[1]({ ...meetingDetail, status: "completed", latestSummaryVersion: null });
    await new Promise((r) => setTimeout(r, 0));
    pending[0]({ ...meetingDetail, latestSummaryVersion: null });   // 古い接続の補完が遅れて返る
    await new Promise((r) => setTimeout(r, 0));
    expect(received).toEqual([
      { type: "meeting_status", status: "completed" },
      { type: "transcript_version", transcriptVersion: 3 },
      { type: "jobs", jobs: [] },
    ]);
  });

  it("一覧の要求より前に保留した job・jobs は、読んだ一覧で置き換えて流さない", async () => {
    // Arrange: 会議の補完を待つ間に、全件（jobs）と、その後に消えるジョブの行（job）が届く。一覧を読むまでに j2 が作られ、その配信は失敗している
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    let resolveMeeting: (m: MeetingDetailResponse) => void = () => undefined;
    const row = (id: string): Record<string, unknown> => ({ ...serverJobRow, id });
    const listed = ["j1", "j2"].map((id) => normalizeEvent({ type: "job", job: row(id) })).flatMap((e) => (e?.type === "job" ? [e.job] : []));
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchMeeting: () => new Promise((resolve) => { resolveMeeting = resolve; }),
      fetchJobs: async () => {
        // 一覧を要求した後に届いた行は、一覧より新しいことがあるので残す
        es?.emit("job", JSON.stringify({ type: "job", job: row("j3") }));
        return { ...emptyJobs, jobs: listed };
      },
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    const source = es as FakeEventSource | null;
    if (source === null) throw new Error("no es");
    source.emit("open");
    source.emit("jobs", JSON.stringify({ type: "jobs", jobs: [row("j1")] }));
    source.emit("job", JSON.stringify({ type: "job", job: row("j0") }));
    source.emit("progress", JSON.stringify({ type: "progress", jobType: "vad_chunk", done: 1, total: 2 }));
    // Act
    resolveMeeting(meetingDetail);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 古い全件が j2 を消さず、古い行が j0 を戻さない。ジョブ以外の保留は従来どおり流す
    const ids = received.flatMap((e): Array<string | string[]> => (e.type === "jobs" ? [e.jobs.map((j) => j.jobId)] : e.type === "job" ? [e.job.jobId] : e.type === "progress" ? ["progress"] : []));
    expect(ids).toEqual([["j1", "j2"], "progress", "j3"]);
    client.close();
  });

  it("一覧を渡した onEvent が投げたら、その前に保留した job・jobs を捨てずに流し、補完を取り直す", async () => {
    vi.useFakeTimers();
    try {
      // Arrange: 会議の補完を待つ間に job と jobs が届く。読んだ一覧は、最初の 1 回だけ画面に反映できない
      let es: FakeEventSource | null = null;
      let calls = 0;
      let resolveFirst: (m: MeetingDetailResponse) => void = () => undefined;
      const received: string[][] = [];
      const errors: Error[] = [];
      const row = (id: string): Record<string, unknown> => ({ ...serverJobRow, id });
      const client = new MeetingEventsClient({
        baseUrl: "http://127.0.0.1:43117",
        token: "tok",
        createEventSource: () => (es = new FakeEventSource()),
        fetchJobs: async () => emptyJobs,
        fetchMeeting: () => (++calls === 1 ? new Promise((resolve) => { resolveFirst = resolve; }) : Promise.resolve(meetingDetail)),
        onEvent: (e) => {
          if (e.type === "jobs" && e.jobs.length === 0 && calls === 1) throw new Error("callback bug");
          if (e.type === "jobs") received.push(e.jobs.map((j) => j.jobId));
          if (e.type === "job") received.push([e.job.jobId]);
        },
        onError: (e) => errors.push(e),
      }, "m");
      client.connect();
      const source = es as unknown as FakeEventSource;
      source.emit("open");
      source.emit("jobs", JSON.stringify({ type: "jobs", jobs: [row("j1"), row("j2")] }));
      source.emit("job", JSON.stringify({ type: "job", job: row("j3") }));
      // Act
      resolveFirst(meetingDetail);
      await vi.advanceTimersByTimeAsync(0);
      // Assert: 一覧は反映されていないので、保留した分が手元にある最新
      expect(errors.map((e) => e.message)).toEqual(["callback bug"]);
      expect(received).toEqual([["j1", "j2"], ["j3"]]);
      // Act / Assert: 取り直した一覧で置き換わる
      await vi.advanceTimersByTimeAsync(BACKFILL_RETRY_DELAYS_MS[0]);
      expect(calls).toBe(2);
      expect(received.at(-1)).toEqual([]);
      client.close();
    } finally {
      vi.useRealTimers();
    }
  });

  it("前の接続の補完中に保留した live イベントは、再接続後の補完の前に流し、後には流さない", async () => {
    // Arrange
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    const pending: Array<(m: MeetingDetailResponse) => void> = [];
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: () => new Promise((resolve) => pending.push(resolve)),
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    source.emit("meeting_status", JSON.stringify({ type: "meeting_status", status: "transcribing" }));   // 保留される
    // Act: 補完が返る前に切れて再接続し、再接続後の補完は completed
    source.emit("error");
    source.emit("open");
    pending[1]({ ...meetingDetail, status: "completed", latestSummaryVersion: null });
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 保留分は再接続後の補完より前に流れ、最後に残るのは補完の値
    expect(received.filter((e) => e.type === "meeting_status")).toEqual([
      { type: "meeting_status", status: "transcribing" },
      { type: "meeting_status", status: "completed" },
    ]);
  });

  it("再接続後の補完も失敗しても、前の接続で保留した status と progress を失わない", async () => {
    // Arrange: 1 回目の補完は返らず、2 回目の補完は失敗する
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    const errors: Error[] = [];
    const pending: Array<(m: MeetingDetailResponse) => void> = [];
    let calls = 0;
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: () => (++calls === 1 ? new Promise((resolve) => pending.push(resolve)) : Promise.reject(new Error("offline"))),
      onEvent: (e) => received.push(e),
      onError: (e) => errors.push(e),
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    source.emit("meeting_status", JSON.stringify({ type: "meeting_status", status: "transcribing" }));
    source.emit("progress", JSON.stringify({ type: "progress", jobType: "transcribe_chunk", done: 10, total: 10 }));
    // Act
    source.emit("error");
    source.emit("open");
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 補完に含まれない progress も、補完が失敗した status も届いている
    expect(received).toEqual([
      { type: "meeting_status", status: "transcribing" },
      { type: "progress", jobType: "transcribe_chunk", done: 10, total: 10 },
    ]);
    expect(errors.map((e) => e.message)).toEqual(["offline"]);
    client.close();
  });

  it("要約がまだ無い会議では summary_version を流さない", async () => {
    let es: FakeEventSource | null = null;
    const received: MeetingEvent[] = [];
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: async () => ({ ...meetingDetail, latestSummaryVersion: null }),
      onEvent: (e) => received.push(e),
      onError: (e) => {
        throw e;
      },
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    source.emit("error");
    source.emit("open");
    await new Promise((r) => setTimeout(r, 0));
    expect(received.map((e) => e.type)).toEqual(["meeting_status", "transcript_version", "jobs"]);
  });

  it("補完の失敗は onError に渡し、例外を漏らさない", async () => {
    let es: FakeEventSource | null = null;
    const errors: Error[] = [];
    const client = new MeetingEventsClient({
      baseUrl: "http://127.0.0.1:43117",
      token: "tok",
      createEventSource: () => (es = new FakeEventSource()),
      fetchJobs: async () => emptyJobs,
      fetchMeeting: async () => {
        throw new Error("server down");
      },
      onEvent: () => undefined,
      onError: (e) => errors.push(e),
    }, "m");
    client.connect();
    const source = es as unknown as FakeEventSource;
    source.emit("open");
    source.emit("error");
    source.emit("open");
    await new Promise((r) => setTimeout(r, 0));
    expect(errors.map((e) => e.message)).toEqual(["server down"]);
    client.close();
  });

  it("補完に失敗したら同じ接続のまま間隔を空けて取り直し、成功した状態を流す", async () => {
    vi.useFakeTimers();
    try {
      // Arrange: 1 回目の補完だけ失敗する
      let es: FakeEventSource | null = null;
      let calls = 0;
      const received: MeetingEvent[] = [];
      const errors: Error[] = [];
      const client = new MeetingEventsClient({
        baseUrl: "http://127.0.0.1:43117",
        token: "tok",
        createEventSource: () => (es = new FakeEventSource()),
        fetchJobs: async () => emptyJobs,
        fetchMeeting: async () => {
          if (++calls === 1) throw new Error("server down");
          return meetingDetail;
        },
        onEvent: (e) => received.push(e),
        onError: (e) => errors.push(e),
      }, "m");
      client.connect();
      (es as unknown as FakeEventSource).emit("open");
      await vi.advanceTimersByTimeAsync(0);
      expect(errors.map((e) => e.message)).toEqual(["server down"]);
      expect(received).toEqual([]);
      // Act: 再接続（open）を待たずに取り直す
      await vi.advanceTimersByTimeAsync(BACKFILL_RETRY_DELAYS_MS[0]);
      // Assert
      expect(calls).toBe(2);
      expect(received).toContainEqual({ type: "meeting_status", status: "transcribing" });
      client.close();
    } finally {
      vi.useRealTimers();
    }
  });

  it("onError が例外を投げても、補完中に保留した live イベントを流し、補完の取り直しを予約する", async () => {
    vi.useFakeTimers();
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      // Arrange: 1 回目の補完は失敗し、onError も投げる
      let es: FakeEventSource | null = null;
      let calls = 0;
      let rejectFirst: (error: Error) => void = () => undefined;
      const received: MeetingEvent[] = [];
      const client = new MeetingEventsClient({
        baseUrl: "http://127.0.0.1:43117",
        token: "tok",
        createEventSource: () => (es = new FakeEventSource()),
        fetchJobs: async () => emptyJobs,
        fetchMeeting: () => {
          if (++calls === 1) return new Promise<MeetingDetailResponse>((_, reject) => { rejectFirst = reject; });
          return Promise.resolve(meetingDetail);
        },
        onEvent: (e) => received.push(e),
        onError: () => { throw new Error("callback bug"); },
      }, "m");
      client.connect();
      const source = es as unknown as FakeEventSource;
      source.emit("open");
      source.emit("meeting_status", JSON.stringify({ type: "meeting_status", status: "completed" }));
      // Act
      rejectFirst(new Error("server down"));
      await vi.advanceTimersByTimeAsync(0);
      // Assert: 保留分は流れ、onError の例外は記録され、取り直しが予約されている
      expect(received).toEqual([{ type: "meeting_status", status: "completed" }]);
      expect(consoleError).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(BACKFILL_RETRY_DELAYS_MS[0]);
      expect(calls).toBe(2);
      expect(received).toContainEqual({ type: "meeting_status", status: "transcribing" });
      client.close();
    } finally {
      consoleError.mockRestore();
      vi.useRealTimers();
    }
  });

  it("保留分を流す onEvent が例外を投げても、残りの保留分を流し、次の補完と取り直しの予約を続ける", async () => {
    vi.useFakeTimers();
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      // Arrange: 1 回目の補完は再接続まで返らず、2 回目は失敗する。onEvent は completed で投げる
      let es: FakeEventSource | null = null;
      let calls = 0;
      const received: MeetingEvent[] = [];
      const client = new MeetingEventsClient({
        baseUrl: "http://127.0.0.1:43117",
        token: "tok",
        createEventSource: () => (es = new FakeEventSource()),
        fetchJobs: async () => emptyJobs,
        fetchMeeting: () => {
          calls++;
          if (calls === 1) return new Promise<MeetingDetailResponse>(() => undefined);
          if (calls === 2) return Promise.reject(new Error("server down"));
          return Promise.resolve(meetingDetail);
        },
        onEvent: (e) => {
          if (e.type === "meeting_status" && e.status === "completed") throw new Error("callback bug");
          received.push(e);
        },
        onError: () => undefined,
      }, "m");
      client.connect();
      const source = es as unknown as FakeEventSource;
      source.emit("open");
      const failed = JSON.stringify({ type: "meeting_status", status: "completed" });
      const transcribing = JSON.stringify({ type: "meeting_status", status: "transcribing" });
      source.emit("meeting_status", failed);
      source.emit("meeting_status", transcribing);
      // Act 1: 1 回目の補完が終わらないうちに再接続する（前の接続の保留分を流す経路）
      source.emit("open");
      source.emit("meeting_status", failed);
      source.emit("meeting_status", transcribing);
      await vi.advanceTimersByTimeAsync(0);
      // Assert 1: 2 回目の補完が走り、どちらの保留分も投げた 1 件の後ろが流れている
      expect(calls).toBe(2);
      expect(received).toEqual([
        { type: "meeting_status", status: "transcribing" },
        { type: "meeting_status", status: "transcribing" },
      ]);
      expect(consoleError).toHaveBeenCalledTimes(2);
      // Act 2 / Assert 2: 補完の失敗後の取り直しも予約されている
      await vi.advanceTimersByTimeAsync(BACKFILL_RETRY_DELAYS_MS[0]);
      expect(calls).toBe(3);
      client.close();
    } finally {
      consoleError.mockRestore();
      vi.useRealTimers();
    }
  });

  it("補完の取り直しは上限回数で止まり、close や再接続の後は古い接続の分を取り直さない", async () => {
    vi.useFakeTimers();
    try {
      // Arrange: 補完が常に失敗する
      let es: FakeEventSource | null = null;
      let calls = 0;
      const client = new MeetingEventsClient({
        baseUrl: "http://127.0.0.1:43117",
        token: "tok",
        createEventSource: () => (es = new FakeEventSource()),
        fetchJobs: async () => emptyJobs,
        fetchMeeting: async () => {
          calls++;
          throw new Error("server down");
        },
        onEvent: () => undefined,
        onError: () => undefined,
      }, "m");
      client.connect();
      const source = es as unknown as FakeEventSource;
      const total = BACKFILL_RETRY_DELAYS_MS.reduce((a, b) => a + b, 0);
      // Act 1: 上限まで取り直させる
      source.emit("open");
      await vi.advanceTimersByTimeAsync(total * 2);
      // Assert 1: 初回 + 取り直しの回数だけ
      expect(calls).toBe(1 + BACKFILL_RETRY_DELAYS_MS.length);
      // Act 2: 再接続の補完が失敗した直後に、もう一度再接続する（取り直しの予約は 1 つだけ残る）
      calls = 0;
      source.emit("open");
      await vi.advanceTimersByTimeAsync(0);
      source.emit("open");
      await vi.advanceTimersByTimeAsync(0);
      await vi.advanceTimersByTimeAsync(BACKFILL_RETRY_DELAYS_MS[0]);
      // Assert 2: 2 回の open と、最後の接続の取り直し 1 回だけ
      expect(calls).toBe(3);
      // Act 3: close の後は取り直さない
      client.close();
      await vi.advanceTimersByTimeAsync(total * 2);
      // Assert 3
      expect(calls).toBe(3);
    } finally {
      vi.useRealTimers();
    }
  });

  it("壊れた JSON は onError に渡し、例外にしない", () => {
    const errors: Error[] = [];
    const client = new MeetingEventsClient({ baseUrl: "http://127.0.0.1:43117", token: "tok", createEventSource: () => new FakeEventSource(), fetchJobs: async () => emptyJobs, fetchMeeting: async () => meetingDetail, onEvent: () => undefined, onError: (e) => errors.push(e) }, "m");
    client.handle("{broken");
    expect(errors).toHaveLength(1);
  });

  it("外部ホストの baseUrl は拒否する", () => {
    const client = new MeetingEventsClient({ baseUrl: "https://example.com", token: "tok", createEventSource: () => new FakeEventSource(), fetchJobs: async () => { throw new Error("x"); }, fetchMeeting: async () => { throw new Error("x"); }, onEvent: () => undefined, onError: () => undefined }, "m");
    expect(() => client.connect()).toThrow(/disallowed host/);
  });
});

/**
 * 止まったままの SSE。headers が false なら応答ヘッダも返さない。true なら keep-alive を 1 つ送った後に止まる。
 * 実際の fetch と同じく、signal の abort で fetch も本文の読み取りも失敗する。
 */
function stalledFetch(calls: { count: number }, headers: boolean): typeof fetch {
  return (_input, init) => {
    calls.count++;
    const signal = init?.signal;
    return new Promise((resolve, reject) => {
      if (!headers) {
        signal?.addEventListener("abort", () => reject(new Error("aborted")));
        return;
      }
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          controller.enqueue(new TextEncoder().encode(": keepalive\n\n"));
          signal?.addEventListener("abort", () => controller.error(new Error("aborted")));
        },
      });
      resolve(new Response(body, { status: 200 }));
    });
  };
}

describe("FetchEventSource の停止検知", () => {
  const url = new URL("http://127.0.0.1:43117/v1/meetings/m/events");

  it("応答ヘッダが期限内に届かなければ中断し、error を出して再接続する", async () => {
    vi.useFakeTimers();
    try {
      // Arrange
      const calls = { count: 0 };
      const es = new FetchEventSource(url, "tok", stalledFetch(calls, false));
      const seen: string[] = [];
      es.addEventListener("open", () => seen.push("open"));
      es.addEventListener("error", () => seen.push("error"));
      // Act / Assert
      await vi.advanceTimersByTimeAsync(SSE_CONNECT_TIMEOUT_MS - 1);
      expect(seen).toEqual([]);
      await vi.advanceTimersByTimeAsync(1);
      expect(seen).toEqual(["error"]);
      await vi.advanceTimersByTimeAsync(1_000);            // 初回のバックオフの後に再接続
      expect(calls.count).toBe(2);
      es.close();
    } finally {
      vi.useRealTimers();
    }
  });

  it("接続後に keep-alive も届かないまま許容時間を過ぎたら中断し、再接続する", async () => {
    vi.useFakeTimers();
    try {
      const calls = { count: 0 };
      const es = new FetchEventSource(url, "tok", stalledFetch(calls, true));
      const seen: string[] = [];
      es.addEventListener("open", () => seen.push("open"));
      es.addEventListener("error", () => seen.push("error"));
      await vi.advanceTimersByTimeAsync(SSE_IDLE_TIMEOUT_MS - 1);
      expect(seen).toEqual(["open"]);                      // 許容時間内は切らない
      await vi.advanceTimersByTimeAsync(1);
      expect(seen).toEqual(["open", "error"]);
      await vi.advanceTimersByTimeAsync(1_000);
      expect(calls.count).toBe(2);
      es.close();
    } finally {
      vi.useRealTimers();
    }
  });

  it("200 を返してすぐ切れる接続ではバックオフを戻さず、続いてデータを受けた接続の後で戻す", async () => {
    vi.useFakeTimers();
    try {
      // Arrange: 2 回はヘッダの直後に終わり、3 回目は keep-alive を送った後に止まる
      const calls = { count: 0 };
      const stalled = stalledFetch({ count: 0 }, true);
      const fetchImpl: typeof fetch = (input, init) => {
        calls.count++;
        if (calls.count <= 2) return Promise.resolve(new Response(new ReadableStream<Uint8Array>({ start: (c) => c.close() }), { status: 200 }));
        return stalled(input, init);
      };
      const es = new FetchEventSource(url, "tok", fetchImpl);
      // Act / Assert: 1 回目の後は 1 秒、2 回目の後は 2 秒待つ（200 だけでは初期値へ戻さない）
      await vi.advanceTimersByTimeAsync(1_000);
      expect(calls.count).toBe(2);
      await vi.advanceTimersByTimeAsync(1_999);
      expect(calls.count).toBe(2);
      await vi.advanceTimersByTimeAsync(1);
      expect(calls.count).toBe(3);
      // 3 回目は SSE_STABLE_MS を超えて続き、データも受けたので健全。無通信で切れた後は 1 秒で再接続する
      await vi.advanceTimersByTimeAsync(SSE_IDLE_TIMEOUT_MS);
      expect(calls.count).toBe(3);
      await vi.advanceTimersByTimeAsync(1_000);
      expect(calls.count).toBe(4);
      expect(SSE_STABLE_MS).toBeLessThan(SSE_IDLE_TIMEOUT_MS);
      es.close();
    } finally {
      vi.useRealTimers();
    }
  });

  it("error の listener が例外を投げても、残りの listener を呼び、再接続を続ける", async () => {
    vi.useFakeTimers();
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    try {
      // Arrange: 接続は毎回 503。1 つ目の error listener が投げる
      const calls = { count: 0 };
      const fetchImpl: typeof fetch = () => {
        calls.count++;
        return Promise.resolve(new Response(null, { status: 503 }));
      };
      const es = new FetchEventSource(url, "tok", fetchImpl);
      const seen: string[] = [];
      es.addEventListener("error", () => { throw new Error("listener bug"); });
      es.addEventListener("error", () => seen.push("error"));
      // Act
      await vi.advanceTimersByTimeAsync(0);
      // Assert: 2 つ目の listener も呼ばれ、例外は記録され、バックオフの後に再接続する
      expect(seen).toEqual(["error"]);
      expect(consoleError).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(1_000);
      expect(calls.count).toBe(2);
      expect(seen).toEqual(["error", "error"]);
      es.close();
    } finally {
      consoleError.mockRestore();
      vi.useRealTimers();
    }
  });

  it("listener が例外を投げたら接続を中断してストリームを取り消し、再接続する", async () => {
    vi.useFakeTimers();
    try {
      // Arrange: 応答は 1 イベントを送った後も開いたまま。job の listener が投げる
      const signals: AbortSignal[] = [];
      let cancelled = 0;
      const fetchImpl: typeof fetch = (_input, init) => {
        if (init?.signal) signals.push(init.signal);
        const body = new ReadableStream<Uint8Array>({
          start: (c) => c.enqueue(new TextEncoder().encode("event: job\ndata: {}\n\n")),
          cancel: () => { cancelled++; },
        });
        return Promise.resolve(new Response(body, { status: 200 }));
      };
      const es = new FetchEventSource(url, "tok", fetchImpl);
      const seen: string[] = [];
      es.addEventListener("job", () => { throw new Error("listener bug"); });
      es.addEventListener("error", () => seen.push("error"));
      // Act
      await vi.advanceTimersByTimeAsync(0);
      // Assert: 開いたままの接続を残さない
      expect(seen).toEqual(["error"]);
      expect(cancelled).toBe(1);
      expect(signals[0]?.aborted).toBe(true);
      await vi.advanceTimersByTimeAsync(1_000);
      expect(signals).toHaveLength(2);
      es.close();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Phase2Client の本文の読み取り", () => {
  const config = { baseUrl: "http://127.0.0.1:43117", token: "t", timeoutMs: 50 };

  it("成功応答の本文が壊れていたら成功扱いにせず MALFORMED、エラー応答の壊れた本文は status で返す", async () => {
    // Arrange
    const reply = (status: number) => new Phase2Client(config, async () => new Response("{broken", { status }));
    // Act
    const ok = await reply(200).getModels();
    const ng = await reply(500).getModels();
    // Assert
    expect(ok).toEqual({ ok: false, status: 200, code: "MALFORMED", message: "malformed body for GET /v1/models" });
    expect(ng).toEqual({ ok: false, status: 500, code: "UNKNOWN", message: "HTTP 500" });
  });

  it("本文の読み取り中に期限を過ぎたら TIMEOUT、読み取り中の通信断は NETWORK", async () => {
    // Arrange: ヘッダの後で本文が止まる（abort で読み取りが失敗する）応答と、本文の途中で切れる応答
    const stalled: typeof fetch = async (_input, init) => new Response(new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode("{"));
        init?.signal?.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError")));
      },
    }), { status: 200 });
    const broken: typeof fetch = async () => new Response(new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode("{"));
        c.error(new TypeError("network error"));
      },
    }), { status: 200 });
    const brokenError: typeof fetch = async () => new Response(new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode("{"));
        c.error(new TypeError("network error"));
      },
    }), { status: 503 });
    // Act
    const timeout = await new Phase2Client(config, stalled).getModels();
    const network = await new Phase2Client(config, broken).getModels();
    const errorStatus = await new Phase2Client(config, brokenError).getModels();
    // Assert: エラー応答は本文を読めなくても status を保って返す
    expect(timeout).toMatchObject({ ok: false, status: 0, code: "TIMEOUT" });
    expect(network).toMatchObject({ ok: false, status: 0, code: "NETWORK" });
    expect(errorStatus).toEqual({ ok: false, status: 503, code: "UNKNOWN", message: "HTTP 503" });
  });
});
```

### 12.4.1 型付き fetch の応答の検証

`fixtures` は、サーバー側設計書（§21）のコードを展開して起動し、各エンドポイントから実際に取得した応答である（2026-11-13。値は短くしてある）。サーバー側の応答の形を変えたら、ここも取り直す。

```typescript
// test/phase2-client.test.ts
import { describe, expect, it } from "vitest";
import { Phase2Client } from "../src/api/phase2-client";

const config = { baseUrl: "http://127.0.0.1:43117", token: "t", timeoutMs: 1000 };
const reply = (body: unknown, status = 200) => new Phase2Client(config, async () => new Response(JSON.stringify(body), { status }));

const fixtures = {
  meeting: {
    meetingId: "m-1", title: "t", status: "completed", chunkCounts: { mic: 1, system: 0 },
    sttStatusCounts: { pending: 0, queued: 0, processing: 0, completed: 1, skipped: 0, failed: 0 },
    transcriptVersion: 1, latestSummaryVersion: 1, sttModelUsed: "small", llmModelUsed: "fake-llm", syncDriftMs: null,
  },
  transcript: {
    meetingId: "m-1", transcriptVersion: 1,
    segments: [{ id: "13488271-c19b", source: "mic", startMs: 0, endMs: 5000, text: "small-seg0", confidence: 0.7778, language: "ja", chunkSequenceNo: 0, speakerId: null }],
    gaps: [],
  },
  summary: {
    meetingId: "m-1", version: 1,
    summary: {
      summary: "テスト会議の要約",
      topics: [{ title: "話題A", description: "説明", sourceSegmentIds: ["13488271-c19b"] }],
      decisions: [{ text: "small-seg0", sourceSegmentIds: ["13488271-c19b"], quote: "small-seg0", evidenceSpan: { segmentId: "13488271", start: 0, end: 10 } }],
      actionItems: [{ task: "small-seg0", assignee: null, deadline: null, sourceSegmentIds: ["13488271-c19b"], quote: "small-seg0", evidenceSpan: { segmentId: "13488271", start: 0, end: 10 } }],
      rejected: [], modelName: "fake-llm", promptVersion: "v1", transcriptVersion: 1, generatedAt: 1794500378275,
      modelCaveats: ["各項目の根拠（sourceSegmentIds）を必ず確認してください。"],
    },
    validation: { schemaValid: true, schemaRetries: 0, mapWindows: 1, totalItems: 3, rejectedItems: 0, unresolvedSegmentIds: [] },
  },
  jobs: {
    meetingId: "m-1",
    jobs: [{ jobId: "5914360f", creationSeq: 1, jobType: "vad_chunk", status: "completed", chunkId: "3c999eb0", attempts: 1, errorClass: null, lastError: null, modelName: null, durationMs: 6, updatedAt: 1794500378262 }],
    counts: { pending: 0, leased: 0, processing: 0, retrying: 0, completed: 4, failed: 0, cancelled: 0 },
  },
  notes: { meetingId: "m-1", blocknoteJson: [{ type: "paragraph" }], revision: 1, lastAppliedSummaryVersion: null },
  models: {
    stt: [{ name: "tiny", installed: false, selected: false, recommended: false }],
    llm: [{ name: "fake-llm", selected: true, recommended: true }],
    ollamaReachable: true,
    downloads: [{ name: "base", status: "failed", error: "download url not allowed: https://evil.example" }],
  },
};

describe("Phase2Client の応答の検証", () => {
  it("サーバーの実応答は、どのエンドポイントも検証を通る", async () => {
    // Act
    const results = [
      await reply(fixtures.meeting).getMeeting("m-1"),
      await reply(fixtures.transcript).getTranscript("m-1"),
      await reply(fixtures.summary).getSummary("m-1"),
      await reply(fixtures.jobs).getJobs("m-1"),
      await reply(fixtures.notes).getNotes("m-1"),
      await reply(fixtures.notes).putNotes("m-1", [], 0, null),
      await reply(fixtures.models).getModels(),
      await reply({ jobId: "j", status: "pending" }).retryJob("j"),
      await reply({ meetingId: "m-1", excluded: 0 }).excludeFailed("m-1"),
      await reply({ jobId: "8eddc5bf" }).regenerateSummary("m-1"),
      await reply({ jobsCreated: 1 }).rerunTranscript("m-1", null),
      await reply({ jobId: "j" }).transcribeSilentChunk("m-1", "mic", 0),
      await reply({ updated: ["language"] }).putSettings({ language: "ja" }),
    ];
    // Assert
    expect(results.map((r) => r.ok)).toEqual(results.map(() => true));
    expect(results[0]).toEqual({ ok: true, status: 200, value: fixtures.meeting });
  });

  it("形の違う成功応答は値として返さず MALFORMED にする", async () => {
    // Arrange: それぞれ、後段（reducer・描画）が .map / .filter / Map のキーに使うフィールドが壊れた応答
    const cases: ReadonlyArray<[string, () => Promise<{ ok: boolean }>]> = [
      ["会議の status が未知", () => reply({ ...fixtures.meeting, status: "weird" }).getMeeting("m-1")],
      ["segments が配列でない", () => reply({ ...fixtures.transcript, segments: null }).getTranscript("m-1")],
      ["segment の startMs が文字列", () => reply({ ...fixtures.transcript, segments: [{ ...fixtures.transcript.segments[0], startMs: "0" }] }).getTranscript("m-1")],
      ["summary の本体が欠落", () => reply({ meetingId: "m-1", version: 1, validation: fixtures.summary.validation }).getSummary("m-1")],
      ["summary.rejected が配列でない", () => reply({ ...fixtures.summary, summary: { ...fixtures.summary.summary, rejected: {} } }).getSummary("m-1")],
      ["job の status が未知", () => reply({ ...fixtures.jobs, jobs: [{ ...fixtures.jobs.jobs[0], status: "weird" }] }).getJobs("m-1")],
      ["notes の revision が文字列", () => reply({ ...fixtures.notes, revision: "1" }).getNotes("m-1")],
      ["models.stt が配列でない", () => reply({ ...fixtures.models, stt: {} }).getModels()],
      ["jobsCreated が欠落", () => reply({}).rerunTranscript("m-1", null)],
      ["本文が null", () => reply(null).getMeeting("m-1")],
    ];
    for (const [name, call] of cases) {
      // Act
      const result = await call();
      // Assert
      expect(result, name).toMatchObject({ ok: false, status: 200, code: "MALFORMED" });
    }
  });

  it("要求した会議と違う meetingId の応答は MALFORMED にする", async () => {
    // Arrange: 会議の切り替え中に遅れて届いた前の会議の応答・取り違えた応答
    const other = { meetingId: "m-2" };
    // Act
    const results = [
      await reply({ ...fixtures.meeting, ...other }).getMeeting("m-1"),
      await reply({ ...fixtures.transcript, ...other }).getTranscript("m-1"),
      await reply({ ...fixtures.summary, ...other }).getSummary("m-1"),
      await reply({ ...fixtures.jobs, ...other }).getJobs("m-1"),
      await reply({ ...fixtures.notes, ...other }).getNotes("m-1"),
    ];
    // Assert
    for (const r of results) expect(r).toMatchObject({ ok: false, code: "MALFORMED" });
  });

  it("エラー応答は本文の形を検証せず、code と status で返す", async () => {
    // Act
    const result = await reply({ error: "revision mismatch", code: "CONFLICT_HASH_MISMATCH" }, 409).putNotes("m-1", [], 3, null);
    // Assert
    expect(result).toEqual({ ok: false, status: 409, code: "CONFLICT_HASH_MISMATCH", message: "revision mismatch" });
  });

  it("downloads のない古い応答でも models は通る", async () => {
    // Arrange
    const { downloads: _unused, ...legacy } = fixtures.models;
    // Act
    const result = await reply(legacy).getModels();
    // Assert
    expect(result.ok && result.value.downloads).toEqual([]);
  });
});
```

## 12.5 ノートの Autosave

```typescript
// test/notes-store.test.ts
import { describe, expect, it } from "vitest";
import { NotesStore, type Draft, type NotesState, type NotesStoreDeps } from "../src/notes/notes-store";
import type { ApiResult } from "../src/api/phase2-client";
import type { NotesResponse } from "../src/api/contracts-phase2";

function build(opts: { serverRevision?: number; offline?: boolean } = {}) {
  let revision = opts.serverRevision ?? 0;
  let serverJson: unknown = revision > 0 ? ["server"] : null;
  let offline = opts.offline ?? false;
  const drafts = new Map<string, unknown>();
  const timers: Array<{ fn: () => void; id: number }> = [];
  let nextId = 1;
  const states: NotesState[] = [];
  const puts: Array<{ json: unknown; revision: number }> = [];
  const deps: NotesStoreDeps = {
    getNotes: async (): Promise<ApiResult<NotesResponse>> =>
      offline ? { ok: false, status: 0, code: "NETWORK", message: "down" } : { ok: true, status: 200, value: { meetingId: "m", blocknoteJson: serverJson, revision, lastAppliedSummaryVersion: null } },
    putNotes: async (_m, json, rev): Promise<ApiResult<NotesResponse>> => {
      puts.push({ json, revision: rev });
      if (offline) return { ok: false, status: 0, code: "NETWORK", message: "down" };
      if (rev !== revision) return { ok: false, status: 409, code: "CONFLICT_HASH_MISMATCH", message: "revision mismatch" };
      revision++;
      serverJson = json;
      return { ok: true, status: 200, value: { meetingId: "m", blocknoteJson: json, revision, lastAppliedSummaryVersion: null } };
    },
    // 判定・書き込み・退避は同期的に行う（本番の IdbDraftStore の 1 トランザクションに相当）
    drafts: {
      get: async (k) => drafts.get(k),
      set: async (k, v, guard) => {
        if (guard === undefined) {
          drafts.set(k, v);
          return true;
        }
        const stored = drafts.get(k);
        const held = { ...((drafts.get(guard.holdKey) ?? {}) as Record<string, unknown>) };
        const own = held[guard.holdId];
        const relocateTo = own === undefined ? null : guard.relocateOwn(own, held);
        if (relocateTo !== null) held[relocateTo] = own;
        const kept = guard.keep(stored);
        if (!kept) {
          const evictTo = guard.evict(stored, held);
          if (evictTo !== null) held[evictTo] = stored;
          drafts.set(k, v);
        }
        if (kept && guard.holdIfKept) held[guard.holdId] = v;
        else delete held[guard.holdId];
        drafts.set(guard.holdKey, held);
        return !kept;
      },
      consumeHeld: async (holdKey, holdId, matches) => {
        const current = drafts.get(holdKey);
        if (typeof current !== "object" || current === null || !(holdId in current)) return false;
        const held = { ...(current as Record<string, unknown>) };
        if (!matches(held[holdId])) return false;
        delete held[holdId];
        drafts.set(holdKey, held);
        return true;
      },
      restoreHeld: async (holdKey, value, place) => {
        const current = drafts.get(holdKey);
        const held: Record<string, unknown> = typeof current === "object" && current !== null ? { ...(current as Record<string, unknown>) } : {};
        const id = place(held);
        held[id] = value;
        drafts.set(holdKey, held);
        return id;
      },
    },
    tabId: "tab-A",
    debounceMs: 1000,
    setTimer: (fn) => {
      const id = nextId++;
      timers.push({ fn, id });
      return id;
    },
    clearTimer: (h) => {
      const i = timers.findIndex((t) => t.id === h);
      if (i >= 0) timers.splice(i, 1);
    },
    onChange: (s) => states.push(s),
  };
  const fire = async () => {
    const t = timers.shift();
    if (t) t.fn();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
  };
  return { deps, store: new NotesStore(deps, "m"), drafts, timers, states, puts, fire, setOffline: (v: boolean) => (offline = v), bumpServer: () => { revision++; serverJson = ["other-tab"]; } };
}

describe("NotesStore", () => {
  it("onChange の中で setDraft が呼ばれても、下書きは後の編集になる（書き込みは編集の順に並ぶ）", async () => {
    // Arrange: 最初の編集の通知の中で、エディタが続けて編集する
    const b = build();
    let reentered = false;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      onChange: (s) => {
        b.deps.onChange(s);
        if (!reentered && Array.isArray(s.json) && s.json[0] === "a") {
          reentered = true;
          store?.setDraft(["ab"]);
        }
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    // Act
    store.setDraft(["a"]);
    await store.dispose();                               // 鎖が空になるまで待つ
    // Assert
    expect(reentered).toBe(true);
    expect(store.current.json).toEqual(["ab"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["ab"], saved: false });
  });

  it("ノートがまだ無くても、サーバーが返した revision で最初の保存を送る（削除した ID で作り直した会議は 0 から始まらない）", async () => {
    // Arrange: ノートの無い会議が revision 4 で始まる
    const b = build({ serverRevision: 4 });
    const deps: NotesStoreDeps = {
      ...b.deps,
      getNotes: async () => ({ ok: true, status: 200, value: { meetingId: "m", blocknoteJson: null, revision: 4, lastAppliedSummaryVersion: null } }),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    // Assert: 開いただけでは未送信の編集は無い
    expect(store.current).toMatchObject({ json: null, revision: 4, sync: "saved" });
    expect(store.hasUnsentEdits()).toBe(false);
    // Act
    store.setDraft(["first"]);
    while (b.timers.length > 0) await b.fire();
    // Assert
    expect(b.puts).toEqual([{ json: ["first"], revision: 4 }]);
    expect(store.current).toMatchObject({ revision: 5, sync: "saved" });
  });

  it("dispose で保留中の保存を止め、作り直したインスタンスが load で未送信の編集を引き継いで 1 回だけ送る", async () => {
    // Arrange: 編集して debounce 待ちのまま、トークン変更で作り直す（§15.1 W8）
    const b = build();
    await b.store.load();
    b.store.setDraft(["edited"]);
    expect(b.timers).toHaveLength(1);
    // Act
    b.store.dispose();
    const next = new NotesStore(b.deps, "m");
    await next.load();
    while (b.timers.length > 0) await b.fire();
    // Assert: 古いインスタンスは送らず（送ると同じ revision の PUT が 2 回になり、後の方が 409）、新しいインスタンスが下書きから送る
    expect(b.puts).toEqual([{ json: ["edited"], revision: 0 }]);
    expect(next.current.sync).toBe("saved");
  });

  it("初回の load の途中でトークン変更で作り直しても、古いインスタンスは読んだ内容を適用せず onChange も呼ばない", async () => {
    // Arrange: 古いインスタンスの getNotes を応答前で止める
    const b = build({ serverRevision: 1 });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    const oldStates: NotesState[] = [];
    const deps: NotesStoreDeps = { ...b.deps, getNotes: async (...args) => { await gate; return b.deps.getNotes(...args); }, onChange: (s) => oldStates.push(s) };
    const store = new NotesStore(deps, "m");
    const loading = store.load();
    // Act: 読み込みの途中で作り直し（§15.1 W8）、新しいインスタンスの load の後に古い読み込みが再開する
    const carry = await store.dispose();
    const next = new NotesStore(b.deps, "m");
    await next.load(carry);
    release();
    await loading;
    // Assert: 古いインスタンスは通知せず状態も変えず、保存も予約しない。新しいインスタンスがサーバーの内容を採用する
    expect(oldStates).toEqual([]);
    expect(store.current.sync).toBe("idle");
    expect(b.timers).toHaveLength(0);
    expect(next.current).toMatchObject({ json: ["server"], revision: 1, sync: "saved" });
  });

  it("下書きを読む間に dispose されたら、古いインスタンスは GET を送らずに戻る", async () => {
    // Arrange: 古いインスタンスの退避先の読み込みを止め、GET の回数を数える
    const b = build({ serverRevision: 1 });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    let oldGets = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: async (k) => { await gate; return b.deps.drafts.get(k); } },
      getNotes: async (...args) => { oldGets += 1; return b.deps.getNotes(...args); },
    };
    const store = new NotesStore(deps, "m");
    const loading = store.load();
    // Act: 読み込みの途中で作り直し、その後に古い読み込みを再開する
    const carry = await store.dispose();
    release();
    await loading;
    // Assert: 古いインスタンスは GET を送らず、状態も変えない
    expect(oldGets).toBe(0);
    expect(store.current.sync).toBe("idle");
    const next = new NotesStore(b.deps, "m");
    await next.load(carry);
    expect(next.current).toMatchObject({ json: ["server"], revision: 1, sync: "saved" });
  });

  it("送信中に dispose したら送信の完了を待ってから作り直し、保存中の編集を競合にせず 1 回だけ送る", async () => {
    // Arrange: 古いインスタンスの PUT を応答前で止め、その間に編集する
    const b = build();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    const deps: NotesStoreDeps = { ...b.deps, putNotes: async (...args) => { await gate; return b.deps.putNotes(...args); } };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    b.timers.shift()?.fn();
    store.setDraft(["ab"]);
    // Act: 作り直す。古い PUT は新しいインスタンスの load の前に確定する
    const disposed = store.dispose();
    release();
    await disposed;
    const next = new NotesStore(deps, "m");
    await next.load();
    while (b.timers.length > 0) await b.fire();
    // Assert: 古い PUT で進んだ revision から編集を送り、競合にしない
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }, { json: ["ab"], revision: 1 }]);
    expect(next.current.sync).toBe("saved");
  });

  it("dispose は保存後の控え（新しい revision）の書き込みの完了まで待ち、作り直したインスタンスは競合にしない", async () => {
    // Arrange: 控えの書き込みを止めておく（実際の IndexedDB は PUT の応答より遅れて完了しうる）
    const b = build();
    let releaseDrafts: () => void = () => undefined;
    const draftGate = new Promise<void>((r) => (releaseDrafts = r));
    const deps: NotesStoreDeps = { ...b.deps, drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { await draftGate; await b.deps.drafts.set(k, v); } } };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    await b.fire();                                      // PUT は成功し、控えの書き込みが止まっている
    // Act
    let disposed = false;
    const disposing = store.dispose().then(() => (disposed = true));
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 控えを書き終えるまで dispose は終わらない
    expect(disposed).toBe(false);
    releaseDrafts();
    await disposing;
    const next = new NotesStore(b.deps, "m");
    await next.load();
    expect(next.current.sync).toBe("saved");
    expect(b.puts).toHaveLength(1);
  });

  it("保存後の控えの書き込みに失敗したら onError に渡し、dispose は reject しない", async () => {
    // Arrange: 保存済みの控え（saved: true）の書き込みだけが失敗する
    const b = build();
    const errors: Error[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { if ((v as { saved?: unknown }).saved === true) throw new Error("idb full"); await b.deps.drafts.set(k, v); } },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    await b.fire();
    // Act
    await store.dispose();
    // Assert: サーバーには保存済みなので状態は saved のまま。失敗は呼び出し側へ知らせる
    expect(store.current.sync).toBe("saved");
    expect(errors.map((e) => e.message)).toEqual(["idb full"]);
  });

  it("編集の下書きの書き込みに失敗した後、保存前に作り直しても、dispose の戻り値を load に渡せば最新の編集を 1 回だけ送る", async () => {
    // Arrange: 1 回目の編集の下書きは書け、2 回目（最新）の編集の下書きだけが失敗する
    const b = build();
    const errors: Error[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { if (JSON.stringify((v as { json?: unknown }).json) === JSON.stringify(["ab"])) throw new Error("idb full"); await b.deps.drafts.set(k, v); } },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    store.setDraft(["ab"]);
    // Act: debounce の保存の前にトークン変更で作り直す（§15.1 W8）
    const carry = await store.dispose();
    const next = new NotesStore(b.deps, "m");
    await next.load(carry);
    while (b.timers.length > 0) await b.fire();
    // Assert: IndexedDB には古い ["a"] しかないが、引き継いだ最新の編集を送る。失敗は呼び出し側へ知らせる
    expect(carry?.json).toEqual(["ab"]);
    expect(b.puts).toEqual([{ json: ["ab"], revision: 0 }]);
    expect(next.current.sync).toBe("saved");
    expect(errors.map((e) => e.message)).toEqual(["idb full"]);
  });

  it("引き継いだ編集を一度も書かないうちにもう一度作り直しても、dispose が引き継いだ内容を返し、最新の編集を 1 回だけ送る", async () => {
    // Arrange: 最新の編集の下書きだけが書けず、作り直したインスタンスに carry で引き継ぐ
    const b = build();
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { if (JSON.stringify((v as { json?: unknown }).json) === JSON.stringify(["ab"])) throw new Error("idb full"); await b.deps.drafts.set(k, v); } },
      onError: () => undefined,
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    store.setDraft(["ab"]);
    const first = await store.dispose();
    // 引き継いだインスタンスも ["ab"] を書けない（load(carry) は最初の await より前に書き始めるので、書ければ IndexedDB に残る）
    const middle = new NotesStore(deps, "m");
    await middle.load(first);
    // Act: 引き継いだインスタンスが保存（と控えの書き込み）をする前に、もう一度作り直す（§15.1 W8）
    const second = await middle.dispose();
    const last = new NotesStore(b.deps, "m");
    await last.load(second);
    while (b.timers.length > 0) await b.fire();
    // Assert: IndexedDB には古い ["a"] しかないが、2 回目の dispose も引き継いだ内容を返し、最新の編集を 1 回だけ送る
    expect(second?.json).toEqual(["ab"]);
    expect(b.puts).toEqual([{ json: ["ab"], revision: 0 }]);
    expect(last.current.sync).toBe("saved");
  });

  it("dispose の待機中に入った編集は IndexedDB にも書き、dispose の戻り値で引き継いで 1 回だけ送る。返した後の編集は受け付けない", async () => {
    // Arrange: 保存を始め、応答を止めたまま作り直しを始める
    const b = build();
    let releasePut: () => void = () => undefined;
    const putGate = new Promise<void>((r) => (releasePut = r));
    const writes: unknown[] = [];
    const errors: Error[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => { await putGate; return b.deps.putNotes(...args); },
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { writes.push((v as { json?: unknown }).json); await b.deps.drafts.set(k, v); } },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    b.timers.shift()?.fn();
    const disposing = store.dispose();
    // Act: dispose が送信の完了を待っている間に編集し、送信を終わらせる
    store.setDraft(["ab"]);
    await new Promise((r) => setTimeout(r, 0));          // 書き込みの鎖（["a"] の後ろ）が流れるまで。PUT は止めたまま
    const duringWait = b.drafts.get("notes:m");
    releasePut();
    const carry = await disposing;
    store.setDraft(["abc"]);
    const next = new NotesStore(b.deps, "m");
    await next.load(carry);
    while (b.timers.length > 0) await b.fire();
    // Assert: 待機中の編集は送信の完了を待たずに書く（ここでページを閉じても残る）。控えも書き、最新の版で引き継いで送る
    expect(duringWait).toMatchObject({ json: ["ab"], revision: 0, saved: false });
    // 2 つ目の ["a"] は最初のノートを作る PUT を送る前に書く creatingNotes の印
    expect(writes).toEqual([["a"], ["a"], ["ab"], ["ab"]]);
    expect(carry).toMatchObject({ json: ["ab"], revision: 1, saved: false });
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }, { json: ["ab"], revision: 1 }]);
    expect(errors.map((e) => e.message)).toEqual(["NotesStore is disposed; the edit was not saved"]);
  });

  it("dispose が返した後の編集を知らせる onError の中で setDraft を呼んでも、知らせるのは 1 回で再帰せず、どちらの編集も書かない", async () => {
    // Arrange: onError の中で、受け付けられなかった編集をもう一度入れ直す
    const b = build();
    const errors: Error[] = [];
    const writes: unknown[] = [];
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { writes.push((v as { json?: unknown }).json); await b.deps.drafts.set(k, v); } },
      onError: (e) => { errors.push(e); store?.setDraft(["retry"]); },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    await store.dispose();
    // Act
    store.setDraft(["late"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert
    expect(errors.map((e) => e.message)).toEqual(["NotesStore is disposed; the edit was not saved"]);
    expect(writes).toEqual([]);
  });

  it("setDraft は呼んだ時点の内容を写し取り、後からエディタが同じオブジェクトを書き換えても下書きと送信は変わらない", async () => {
    // Arrange
    const b = build();
    await b.store.load();
    const doc: string[] = ["a"];
    // Act: 渡した配列を、保存の前にその場で書き換える
    b.store.setDraft(doc);
    doc.push("mutated");
    while (b.timers.length > 0) await b.fire();
    // Assert
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }]);
    expect((b.drafts.get("notes:m") as { json?: unknown }).json).toEqual(["a"]);
  });

  it("送信中に編集して dispose したら、送信の完了後も古いインスタンスは送り直しを予約しない", async () => {
    // Arrange: 保存を始め、応答前に編集する
    const b = build();
    await b.store.load();
    b.store.setDraft(["a"]);
    b.timers.shift()?.fn();
    b.store.setDraft(["ab"]);
    // Act
    b.store.dispose();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 保存中の編集（stillSame=false）でも予約しない
    expect(b.timers).toHaveLength(0);
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }]);
  });

  it("保存後の控えの書き込み中に入った編集は、送信中の保存の完了を待った後に予約し直して送る", async () => {
    // Arrange: PUT は成功（stillSame=true で予約しない）し、保存済みの控えの書き込みだけを止める
    const b = build();
    let releaseDrafts: () => void = () => undefined;
    const draftGate = new Promise<void>((r) => (releaseDrafts = r));
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { if ((v as { saved?: unknown }).saved === true) await draftGate; await b.deps.drafts.set(k, v); } },
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    await b.fire();
    store.setDraft(["ab"]);                              // 控えの書き込み中＝送信中の保存の完了前に編集する
    await b.fire();                                      // debounce が切れても送信中の保存を待つだけで返る
    // Act
    releaseDrafts();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 編集が dirty のまま取り残されず、送り直しが予約されて送られる
    expect(b.timers).toHaveLength(1);
    await b.fire();
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }, { json: ["ab"], revision: 1 }]);
    expect(store.current.sync).toBe("saved");
  });

  it("保存後の控えの書き込みが編集の下書きより遅く終わっても、古い控えで上書きしない（作り直したインスタンスが編集を拾う）", async () => {
    // Arrange: 保存済みの控えの書き込みだけを止め、その間に編集する（DraftStore は書き込みの順序を保証しない）
    const b = build();
    let releaseDrafts: () => void = () => undefined;
    const draftGate = new Promise<void>((r) => (releaseDrafts = r));
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: async (k, v) => { if ((v as { saved?: unknown }).saved === true) await draftGate; await b.deps.drafts.set(k, v); } },
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    await b.fire();
    store.setDraft(["ab"]);
    // Act: 控えの書き込みが終わった直後に作り直す（setToken、§15.1 W8）
    releaseDrafts();
    await store.dispose();
    const next = new NotesStore(b.deps, "m");
    await next.load();
    // Assert: 編集は未送信の下書きとして残り、送り直す
    expect(next.current.json).toEqual(["ab"]);
    expect(next.current.sync).toBe("dirty");
    while (b.timers.length > 0) await b.fire();
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }, { json: ["ab"], revision: 1 }]);
  });

  it("debounce 後に 1 回だけ PUT し、revision が進む", async () => {
    const b = build();
    await b.store.load();
    b.store.setDraft(["a"]);
    b.store.setDraft(["ab"]);
    b.store.setDraft(["abc"]);
    expect(b.timers).toHaveLength(1);
    expect(b.store.current.sync).toBe("dirty");
    await b.fire();
    expect(b.puts).toEqual([{ json: ["abc"], revision: 0 }]);
    expect(b.store.current.sync).toBe("saved");
    expect(b.store.current.revision).toBe(1);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["abc"], revision: 1 });
  });

  it("別タブで進んだ revision は 409 → conflict になり、上書きしない", async () => {
    const b = build({ serverRevision: 1 });
    await b.store.load();
    b.bumpServer();
    b.store.setDraft(["mine"]);
    await b.fire();
    expect(b.store.current.sync).toBe("conflict");
    expect(b.store.current.serverNotes?.blocknoteJson).toEqual(["other-tab"]);
    b.store.overwriteServer();
    await b.fire();
    expect(b.store.current.sync).toBe("saved");
    expect(b.puts[b.puts.length - 1]).toEqual({ json: ["mine"], revision: 2 });
  });

  it("サーバー未起動でも IndexedDB に下書きが残り、復帰後に送られる", async () => {
    const b = build({ offline: true });
    await b.store.load();
    expect(b.store.current.sync).toBe("offline");
    b.store.setDraft(["offline-edit"]);
    await b.fire();
    expect(b.store.current.sync).toBe("offline");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["offline-edit"], revision: 0 });
    b.setOffline(false);
    b.store.resume();
    await b.fire();
    expect(b.store.current.sync).toBe("saved");
    expect(b.puts[b.puts.length - 1]).toEqual({ json: ["offline-edit"], revision: 0 });
  });

  it("起動時：同じ revision の下書きは dirty として再送、進んでいれば conflict", async () => {
    const a = build({ serverRevision: 2 });
    await a.drafts.set("notes:m", { json: ["draft"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 1 });
    await a.store.load();
    expect(a.store.current.sync).toBe("dirty");
    await a.fire();
    expect(a.store.current.sync).toBe("saved");

    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    await c.store.load();
    expect(c.store.current.sync).toBe("conflict");
    c.store.acceptServer();
    expect(c.store.current.json).toEqual(["server"]);
    expect(c.store.current.revision).toBe(3);
  });

  it("load(carry) は引き継いだ内容を最初の await より前に IndexedDB へ書き、書ければ dispose は null を返す", async () => {
    // Arrange: 前のインスタンスが IndexedDB に書けなかった最新の編集
    const b = build();
    const carry = { json: ["carried"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, saved: false };
    const store = new NotesStore(b.deps, "m");
    // Act: load の完了を待たずに IndexedDB を見る
    const loading = store.load(carry);
    const writtenBeforeAwait = b.drafts.get("notes:m");
    await loading;
    const handed = await store.dispose();
    // Assert: 編集も保存もせずに閉じても、引き継いだ内容は IndexedDB に残る
    expect(writtenBeforeAwait).toMatchObject({ json: ["carried"], saved: false });
    expect(handed).toBeNull();
  });

  it("load(carry) は別タブが書いた新しい下書きを上書きせず、carry をこのタブの退避先に残し、dispose で返す", async () => {
    // Arrange: 作り直しを待つ間に、別タブが revision 2 の上で編集した下書きを書き、サーバーも revision 2 に進んだ
    const b = build({ serverRevision: 2 });
    const other = { json: ["other tab"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", saved: false };
    await b.drafts.set("notes:m", other);
    const carry = { json: ["carried"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 9, writer: "tab-A", saved: false };
    const store = new NotesStore(b.deps, "m");
    // Act
    await store.load(carry);
    const handed = await store.dispose();
    // このタブが落ちた後に、別のタブが開く
    const later = new NotesStore({ ...b.deps, tabId: "tab-C" }, "m");
    await later.load();
    // Assert: 別タブの下書きは残り、引き継いだ編集は別の識別子（タブ）で IndexedDB に残る（どちらも失わない）
    expect(b.drafts.get("notes:m")).toEqual(other);
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A": carry });
    expect(store.current).toMatchObject({ json: ["carried"], revision: 1, sync: "conflict", heldDrafts: [] });
    expect(handed).toEqual(carry);
    expect(b.puts).toEqual([]);
    expect(later.current.heldDrafts).toEqual([{ tabId: "tab-A", draft: carry }]);
  });

  it("carry の書き込みを見送った後、carry の保存に成功しても、控えで別タブの新しい未送信の下書きを上書きしない", async () => {
    // Arrange: 同じ revision 2 の上で、別タブが carry より後に編集した未送信の下書き（そのタブは閉じた）
    const b = build({ serverRevision: 2 });
    const other = { json: ["other tab"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", saved: false };
    await b.drafts.set("notes:m", other);
    const carry = { json: ["carried"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 3, writer: "tab-A", saved: false };
    const store = new NotesStore(b.deps, "m");
    await store.load(carry);
    expect(store.current.sync).toBe("dirty");
    // Act: debounce の保存が成功する
    await b.fire();
    // Assert: 送ったのは carry。控え（saved: true）は別タブの下書きを上書きせず、サーバーにあるので退避先からも消す
    expect(b.puts).toEqual([{ json: ["carried"], revision: 2 }]);
    expect(store.current).toMatchObject({ revision: 3, sync: "saved" });
    expect(b.drafts.get("notes:m")).toEqual(other);
    expect(b.drafts.get("notes:m:held")).toEqual({});
  });

  it("carry を引き継いだ後でも、自分のタブの下書きは上書きし、carry より古い revision の別タブの未送信の下書きは退避先へ移して上書きする", async () => {
    // Arrange: 別タブの下書きは carry より古い revision 1 の上の独立した編集（送る前にタブが落ちた）
    const b = build({ serverRevision: 2 });
    const oldOther = { json: ["old other"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 9, writer: "tab-B", saved: false };
    await b.drafts.set("notes:m", oldOther);
    const carry = { json: ["carried"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 3, writer: "tab-A", saved: false };
    const store = new NotesStore(b.deps, "m");
    // Act
    await store.load(carry);
    store.setDraft(["edited"]);
    await Promise.resolve();
    // Assert: revision の大小では捨てない。別タブの編集は tab-B の項目に残り、次に開いたタブの heldDrafts に出る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edited"], writer: "tab-A", saved: false });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": oldOther });
  });

  it("carry の無い通常の書き込みも、別タブが書いた carry（未送信）を上書きするときは、そのタブの退避先へ移す", async () => {
    // Arrange: このタブが開いた後に、別タブ（tab-B）が作り直しで load(carry) し、carry を下書きのキーに書いた（そのタブはその後落ちた）
    const b = build();
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const otherCarry = { json: ["b carried"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", saved: false };
    await b.drafts.set("notes:m", otherCarry);
    // Act: このタブ（protectBase なし）が編集する
    store.setDraft(["mine"]);
    await Promise.resolve();
    const later = new NotesStore({ ...b.deps, tabId: "tab-C" }, "m");
    await later.load();
    // Assert: 新しい編集は下書きのキーに書き、別タブの carry は失わない
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["mine"], writer: "tab-A", saved: false });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": otherCarry });
    expect(later.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: otherCarry }]);
  });

  it("書き込みが別タブの未送信の下書きを退避先へ移したら、読み込み直さなくても heldDrafts に出る", async () => {
    // Arrange: 読み込んだ後に、別タブ（tab-B）が未送信の下書きを書いた
    const b = build();
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m", fromB);
    // Act: このタブの編集が tab-B の下書きを上書きする
    store.setDraft(["mine"]);
    await Promise.resolve();
    // Assert
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
  });

  it("別タブが自分のタブの項目へ移した前のインスタンスの下書きは、作り直したインスタンスの書き込みで消えずに別の項目へ移る", async () => {
    // Arrange: 別タブ（tab-B）が先に開く。その後、このタブの前のインスタンスが下書きを書いて閉じた（書けたので carry は無い）
    const b = build({ serverRevision: 1 });
    const tabB = new NotesStore({ ...b.deps, tabId: "tab-B" }, "m");
    await tabB.load();
    const first = new NotesStore(b.deps, "m");
    await first.load();
    first.setDraft(["a1"]);
    expect(await first.dispose()).toBeNull();
    const fromFirst = b.drafts.get("notes:m");
    // tab-B は前のインスタンスの下書きを採用していないので、上書きするときに書いたタブ（tab-A）の項目へ移す
    tabB.setDraft(["b1"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A": fromFirst });
    const fromB = b.drafts.get("notes:m");
    // 作り直したインスタンス（同じ tabId。前の内容を持たずに始まる）。読み込み中に編集が入り、読んだ下書きを採用しない
    let second: NotesStore | null = null;
    second = new NotesStore({ ...b.deps, getNotes: async (m) => {
      second?.setDraft(["a2 edit"]);
      return b.deps.getNotes(m);
    } }, "m");
    // Act: 読み込み中の編集の書き込みと、その後の書き込み
    await second.load();
    second.setDraft(["a2 later"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 前のインスタンスの下書きは自分のタブの書き込みで消えず、{tabId}:unread の項目に残って一覧に出る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["a2 later"], writer: "tab-A" });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": fromFirst, "tab-B": fromB });
    expect(second.current.heldDrafts).toContainEqual({ tabId: "tab-A:unread", draft: fromFirst });
  });

  it("別タブが自分のタブの項目へ移した、このインスタンスが書いた下書きは、次の書き込みで消す（内容はこのインスタンスにある）", async () => {
    // Arrange: このタブが書いた下書きを、採用していない別タブ（tab-B）が上書きして tab-A の項目へ移した
    const b = build({ serverRevision: 1 });
    const tabB = new NotesStore({ ...b.deps, tabId: "tab-B" }, "m");
    await tabB.load();
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const flush = async (): Promise<void> => {
      for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    };
    store.setDraft(["a1"]);
    await flush();
    tabB.setDraft(["b1"]);
    await flush();
    expect(b.drafts.get("notes:m:held")).toMatchObject({ "tab-A": { json: ["a1"] } });
    const fromB = b.drafts.get("notes:m");
    // Act
    store.setDraft(["a2"]);
    await flush();
    // Assert: 別の項目へ移さずに消す（このタブの一覧に自分の書き込みを出さない）
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
  });

  it("writer の無い旧ビルドの下書きが 2 つ上書きされたら、時刻で比べずに別々の項目へ移して両方を残す", async () => {
    // Arrange: 旧ビルドのタブ（どのタブか分からない）が書いた未送信の下書き
    const b = build();
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const first = { json: ["legacy 1"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5 };
    const second = { json: ["legacy 2"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 3 };
    await b.drafts.set("notes:m", first);
    store.setDraft(["mine 1"]);
    await Promise.resolve();
    // Act: 別の旧ビルドの下書き（時刻は 1 つ目より古い）を、このタブの次の編集が上書きする
    await b.drafts.set("notes:m", second);
    store.setDraft(["mine 2"]);
    for (let i = 0; i < 5; i += 1) await Promise.resolve();   // 鎖に並んだ 2 つ目の書き込みが終わるまで
    // Assert: どちらも退避先と一覧に残る
    expect(b.drafts.get("notes:m:held")).toEqual({ legacy: first, "legacy:1": second });
    expect(store.current.heldDrafts).toEqual([{ tabId: "legacy", draft: first }, { tabId: "legacy:1", draft: second }]);
  });

  it("writer の無い旧ビルドの下書きが内容・revision・時刻まで同じでも、要約の版が違えば別々の項目へ移す", async () => {
    // Arrange: 内容と識別（revision・savedAt）は同じで、反映した要約の版だけが違う旧ビルドの下書き
    const b = build();
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const first = { json: ["legacy"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5 };
    const second = { json: ["legacy"], revision: 0, lastAppliedSummaryVersion: 3, savedAt: 5 };
    await b.drafts.set("notes:m", first);
    store.setDraft(["mine 1"]);
    await Promise.resolve();
    // Act
    await b.drafts.set("notes:m", second);
    store.setDraft(["mine 2"]);
    for (let i = 0; i < 5; i += 1) await Promise.resolve();   // 鎖に並んだ 2 つ目の書き込みが終わるまで
    // Assert: 要約の版を失わないよう、両方を残す
    expect(b.drafts.get("notes:m:held")).toEqual({ legacy: first, "legacy:1": second });
  });

  it("load(carry) の書き込みが読み込み中に別タブの下書きを退避しても、carry を採用し、退避分を 1 件だけ heldDrafts に出す", async () => {
    // Arrange: 別タブの下書きは carry より古い revision の上の未送信の編集。carry の書き込みがそれを退避先へ移す
    const b = build({ serverRevision: 2 });
    const oldOther = { json: ["old other"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 9, writer: "tab-B", saved: false };
    await b.drafts.set("notes:m", oldOther);
    const carry = { json: ["carried"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 3, writer: "tab-A", saved: false };
    const store = new NotesStore(b.deps, "m");
    // Act
    await store.load(carry);
    // Assert: 退避の通知で「読み込み中に編集が入った」とみなさない（carry を採用する）
    expect(store.current).toMatchObject({ json: ["carried"], revision: 2, sync: "dirty" });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: oldOther }]);
  });

  it("load() が採用した閉じたタブの下書きは、保存して上書きしても退避先へ移さない（以後の heldDrafts に出し続けない）", async () => {
    // Arrange: 前のタブ（リロード前）が編集し、保存の前に閉じた。値は読むたびに別のオブジェクトにする（IndexedDB と同じ）
    const b = build();
    const closed = { json: ["before reload"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-OLD", saved: false };
    await b.drafts.set("notes:m", closed);
    const get = b.deps.drafts.get;
    const store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: async (k) => structuredClone(await get(k)) } }, "m");
    await store.load();
    expect(store.current.sync).toBe("dirty");
    // Act: 採用した下書きを送り、控えで上書きする
    await b.fire();
    const later = new NotesStore({ ...b.deps, tabId: "tab-C" }, "m");
    await later.load();
    // Assert
    expect(b.puts).toEqual([{ json: ["before reload"], revision: 0 }]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["before reload"], writer: "tab-A", saved: true });
    expect(b.drafts.get("notes:m:held")).toEqual({});
    expect(later.current.heldDrafts).toEqual([]);
  });

  it("採用した下書きと同じ revision・同じ時刻でも、別の書き込み（writeId が違う）なら上書きするとき退避先へ移す", async () => {
    // Arrange: 開いている別タブ（tab-B）の下書きを採用した後、そのタブが同じミリ秒にもう一度書いた
    const b = build({ serverRevision: 1 });
    const first = { json: ["b1"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m", first);
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const second = { ...first, json: ["b2"], writeId: "tab-B:2" };
    await b.drafts.set("notes:m", second);
    // Act
    store.setDraft(["mine"]);
    await Promise.resolve();
    // Assert: 採用していない 2 回目の書き込みは失わない
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": second });
  });

  it("退避分を取り込むと、下書きを書いてから、その項目が選んだときのままなら消す。他の項目は残す", async () => {
    // Arrange
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB, "tab-C": fromC });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    // Act
    const removed = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert
    expect(removed).toBe("removed");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"], writer: "tab-A", saved: false });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-C": fromC });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-C", draft: fromC }]);
  });

  it("選んだ後に別タブが同じ項目を書き直していたら、取り込んでもその項目を消さない", async () => {
    // Arrange: 一覧を出した後に、tab-B が同じ時刻・同じ revision で別の内容を退避した
    const b = build();
    const selected = { json: ["b1"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": selected });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const rewritten = { ...selected, json: ["b2"], writeId: "tab-B:2" };
    await b.drafts.set("notes:m:held", { "tab-B": rewritten });
    // Act
    const removed = await store.importHeldDraft({ tabId: "tab-B", draft: selected });
    // Assert: 取り込んだ内容は下書きに書き、書き直された項目は残す
    expect(removed).toBe("kept");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b1"], writer: "tab-A" });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": rewritten });
  });

  it("旧ビルドの項目が選んだ後に同じ revision・同じ時刻の別の内容に置き換わっていたら、取り込んでもその項目を消さない", async () => {
    // Arrange: writer・writeId の無い項目。一覧を出した後に、同じ識別（revision・savedAt）で別の内容に置き換わった
    const b = build();
    const selected = { json: ["l1"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, saved: false };
    await b.drafts.set("notes:m:held", { legacy: selected });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    const replaced = { ...selected, json: ["l2"] };
    await b.drafts.set("notes:m:held", { legacy: replaced });
    // Act
    const removed = await store.importHeldDraft({ tabId: "legacy", draft: selected });
    // Assert: 取り込んだ内容は下書きに書き、置き換わった項目は残す
    expect(removed).toBe("kept");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["l1"], writer: "tab-A" });
    expect(b.drafts.get("notes:m:held")).toEqual({ legacy: replaced });
  });

  it("取り込んだ編集の書き込みが失敗したら、その後の編集の書き込みが成功しても項目を消さない", async () => {
    // Arrange: 取り込みの書き込みだけが同期的に投げ、onError の中でエディタが取り込む前の内容を書き戻す
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const realSet = b.deps.drafts.set;
    let failNext = false;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: (key, value, guard) => {
          if (failNext) {
            failNext = false;
            throw new Error("QuotaExceededError");
          }
          return realSet(key, value, guard);
        },
      },
      onError: () => store?.setDraft(["before import"]),
    };
    store = new NotesStore(deps, "m");
    await store.load();
    failNext = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 取り込んだ内容は IndexedDB の下書きに無いので、退避先の項目を残す
    expect(result).toBe("kept");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["before import"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
  });

  it("退避分を取り込むと、その下書きが反映した要約の版（lastAppliedSummaryVersion）を引き継ぐ", async () => {
    // Arrange: 退避分は要約の版 3 を反映した内容。このタブはまだ要約を反映していない
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: 3, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 状態と下書きは、取り込んだ内容が反映した版を持つ
    expect(result).toBe("removed");
    expect(store.current.lastAppliedSummaryVersion).toBe(3);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"], lastAppliedSummaryVersion: 3 });
  });

  it("取り込んだ後の編集が内容を置き換えたら、書き込みが成功しても項目を消さない", async () => {
    // Arrange: 取り込みを知らせた onChange の中で、エディタが取り込む前の内容を一度だけ書き戻す
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let importing = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: () => {
      if (!importing) return;
      importing = false;
      store.setDraft(["before import"]);
    } }, "m");
    await store.load();
    importing = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 取り込んだ内容は下書きにもメモリにも無いので、退避先の項目を残す
    expect(result).toBe("kept");
    expect(store.current.json).toEqual(["before import"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["before import"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
  });

  it("consumeHeld のトランザクションを待つ間に編集が内容を置き換えたら、項目を消さない", async () => {
    // Arrange: consumeHeld が呼ばれてから判定するまでの間に、別の編集が入る
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store: NotesStore = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, consumeHeld: async (k, id, matches) => {
      store.setDraft(["edited during consume"]);
      return b.deps.drafts.consumeHeld(k, id, matches);
    } } }, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 取り込んだ内容は今の内容に無いので、退避先の項目を残す
    expect(result).toBe("kept");
    expect(store.current.json).toEqual(["edited during consume"]);
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
  });

  it("消す判定の後・トランザクションの完了までに編集が内容を置き換えたら、消した項目を戻す", async () => {
    // Arrange: 消す判定（matches）が true を返した直後、完了の通知の前に別の編集が入る
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store: NotesStore = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, consumeHeld: (k, id, matches) =>
      b.deps.drafts.consumeHeld(k, id, (current) => {
        const ok = matches(current);
        if (ok) store.setDraft(["edited after the check"]);
        return ok;
      }) } }, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 取り込んだ内容は今の内容にも下書きにも無いので、項目を元の場所へ戻し、一覧にも残す
    expect(result).toBe("kept");
    expect(store.current.json).toEqual(["edited after the check"]);
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
  });

  it("戻す前に別タブが同じ項目を書き直していれば、上書きせずに空いている項目へ戻し、一覧の項目もそこへ移す", async () => {
    // Arrange: 判定の後に編集が入り、消した後・戻す前に別タブが同じ項目へ新しい下書きを退避する
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const newerB = { json: ["b newer"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-B", writeId: "tab-B:2", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store: NotesStore = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, consumeHeld: async (k, id, matches) => {
      const removed = await b.deps.drafts.consumeHeld(k, id, (current) => {
        const ok = matches(current);
        if (ok) store.setDraft(["edited after the check"]);
        return ok;
      });
      await b.drafts.set("notes:m:held", { ...(b.drafts.get("notes:m:held") as Record<string, unknown>), "tab-B": newerB });
      return removed;
    } } }, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 別タブの新しい下書きは残し、取り込んだ下書きは別の項目に戻る
    expect(result).toBe("kept");
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": newerB, "tab-B:1": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B:1", draft: fromB }]);
  });

  it("項目を一覧から除いた通知（onChange）の中で編集が内容を置き換えたら、消した項目を戻してから後の編集を書く", async () => {
    // Arrange: 一覧から項目が消えた通知の中で、エディタが編集する。下書きの書き込みごとに、その時点の退避先を記録する
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const writes: { json: unknown; held: unknown }[] = [];
    let edited = false;
    let store: NotesStore | null = null;
    store = new NotesStore({
      ...b.deps,
      drafts: { ...b.deps.drafts, set: async (k, v, guard) => {
        if (k === "notes:m") writes.push({ json: (v as { json?: unknown }).json, held: structuredClone(b.drafts.get("notes:m:held")) });
        return b.deps.drafts.set(k, v, guard);
      } },
      onChange: (st) => {
        b.deps.onChange(st);
        if (!edited && st.heldDrafts.length === 0 && Array.isArray(st.json) && st.json[0] === "b") {
          edited = true;
          store?.setDraft(["edited in onChange"]);
        }
      },
    }, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    await store.dispose();
    // Assert: 項目は戻り、一覧にも残る。後の編集の書き込みは、項目を戻した後に流れる
    expect(edited).toBe(true);
    expect(result).toBe("kept");
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
    expect(writes.find((w) => Array.isArray(w.json) && w.json[0] === "edited in onChange")?.held).toEqual({ "tab-B": fromB });
  });

  it("取り込みが重なっても、一方が先に決着しただけでは、もう一方が消して戻すまで後の編集を書かない", async () => {
    // Arrange: 同じ内容の 2 つの項目（tab-B・tab-C）を続けて取り込む。決着待ちは C が先に、B が後に始める
    // （C の消す処理は B が決着待ちに入るまで待つ）。C の消す判定の直後に編集が入り、C の完了の通知を止めている間に B が決着する
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const fromC = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB, "tab-C": fromC });
    const writes: { json: unknown; held: unknown }[] = [];
    let startB: () => void = () => undefined;
    const bMayStart = new Promise<void>((r) => (startB = r));
    let finishC: () => void = () => undefined;
    const cMayFinish = new Promise<void>((r) => (finishC = r));
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts,
      set: async (k, v, guard) => {
        if (k === "notes:m") writes.push({ json: (v as { json?: unknown }).json, held: structuredClone(b.drafts.get("notes:m:held")) });
        return b.deps.drafts.set(k, v, guard);
      },
      consumeHeld: async (k, id, matches) => {
        if (id === "tab-B") {
          await bMayStart;
          return b.deps.drafts.consumeHeld(k, id, matches);
        }
        for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
        const removed = await b.deps.drafts.consumeHeld(k, id, (current) => {
          const ok = matches(current);
          if (ok) store?.setDraft(["edited after the check"]);
          return ok;
        });
        startB();
        await cMayFinish;
        return removed;
      },
    } }, "m");
    await store.load();
    // Act: B が決着してから C の完了を通知する
    const first = store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    const second = store.importHeldDraft({ tabId: "tab-C", draft: fromC }, { replaceUnsent: true });
    const firstResult = await first;
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    finishC();
    const secondResult = await second;
    await store.dispose();
    // Assert: C は戻り、後の編集の書き込みは C を戻した後に流れる（B の決着の時点では書かない）
    expect([firstResult, secondResult]).toEqual(["kept", "kept"]);
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB, "tab-C": fromC });
    expect(writes.find((w) => Array.isArray(w.json) && w.json[0] === "edited after the check")?.held).toEqual({ "tab-B": fromB, "tab-C": fromC });
  });

  it("消した項目を戻せなければ、後の編集の書き込みは取り込んだ下書きを上書きせず、戻せた後に書く", async () => {
    // Arrange: 判定の後に編集が入り、退避先へ戻す書き込みは失敗し続ける
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const errors: Error[] = [];
    // 2 つ目の失敗（後の編集の書き込みが、戻し直しに失敗して書かなかった）を待つ
    let editRejected: () => void = () => undefined;
    const editSettled = new Promise<void>((r) => (editRejected = r));
    let restoreFails = true;
    const store: NotesStore = new NotesStore({
      ...b.deps,
      onError: (e) => {
        errors.push(e);
        if (errors.length === 2) editRejected();
      },
      drafts: {
        ...b.deps.drafts,
        consumeHeld: (k, id, matches) =>
          b.deps.drafts.consumeHeld(k, id, (current) => {
            const ok = matches(current);
            if (ok) store.setDraft(["edited after the check"]);
            return ok;
          }),
        restoreHeld: async (k, value, place) => {
          if (restoreFails) throw new Error("restore failed");
          return b.deps.drafts.restoreHeld(k, value, place);
        },
      },
    }, "m");
    await store.load();
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    await editSettled;
    // Assert: 戻せなかった項目の内容は、このタブの下書きに残る（後の編集の書き込みは上書きせずに失敗として扱う）
    expect(result).toBe("kept");
    expect(errors.map((e) => e.message)).toEqual(["restore failed", "restore failed"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"] });
    expect(b.drafts.get("notes:m:held")).toEqual({});
    // Act: 戻せるようになってから次の編集が入る（dispose() で書き込みの完了を待つ）
    restoreFails = false;
    store.setDraft(["edited again"]);
    const carry = await store.dispose();
    // Assert: 先に項目を戻し、それから下書きを書く（書けたので引き継ぐ内容は無い）
    expect(carry).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edited again"] });
  });

  it("戻せなかった項目は作り直しでも引き継ぎ、carry の書き込みは取り込んだ下書きを上書きせず、戻せた後に書く", async () => {
    // Arrange: 判定の後に編集が入り、退避先へ戻す書き込みは失敗し続ける
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let restoreFails = true;
    const deps: NotesStoreDeps = {
      ...b.deps,
      onError: () => undefined,
      drafts: {
        ...b.deps.drafts,
        restoreHeld: async (k, value, place) => {
          if (restoreFails) throw new Error("restore failed");
          return b.deps.drafts.restoreHeld(k, value, place);
        },
      },
    };
    const store: NotesStore = new NotesStore({
      ...deps,
      drafts: {
        ...deps.drafts,
        consumeHeld: (k, id, matches) =>
          b.deps.drafts.consumeHeld(k, id, (current) => {
            const ok = matches(current);
            if (ok) store.setDraft(["edited after the check"]);
            return ok;
          }),
      },
    }, "m");
    await store.load();
    await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Act: 戻せないまま 2 回作り直す（§15.1 W8）
    const first = await store.dispose();
    const middle = new NotesStore(deps, "m");
    await middle.load(first);
    const second = await middle.dispose();
    // Assert: 取り込んだ内容はこのタブの下書きに残り、最新の編集は引き継がれる
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"] });
    expect(b.drafts.get("notes:m:held")).toEqual({});
    expect(second).toMatchObject({ json: ["edited after the check"], saved: false });
    // Act: 戻せるようになってから、もう一度作り直す
    restoreFails = false;
    const last = new NotesStore(deps, "m");
    await last.load(second);
    const carry = await last.dispose();
    // Assert: 項目を戻して一覧に出し、それから編集を書く。下書きに退避分（引き継ぎ用の情報）を混ぜない
    expect(carry).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(last.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edited after the check"] });
    expect(b.drafts.get("notes:m")).not.toHaveProperty("pendingRestore");
  });

  it("dispose は取り込みの項目を消して戻すまでの決着を待ってから返す", async () => {
    // Arrange: 項目を消すトランザクションは終わったが、完了の通知が届いていない
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let notify: () => void = () => undefined;
    const notified = new Promise<void>((r) => (notify = r));
    let consumed: () => void = () => undefined;
    const consuming = new Promise<void>((r) => (consumed = r));
    const store = new NotesStore({
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        consumeHeld: async (k, id, matches) => {
          const removed = await b.deps.drafts.consumeHeld(k, id, matches);
          consumed();
          await notified;
          return removed;
        },
      },
    }, "m");
    await store.load();
    const importing = store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    await consuming;
    // Act
    let disposed = false;
    const disposing = store.dispose().then((carry) => {
      disposed = true;
      return { carry, held: b.drafts.get("notes:m:held") };
    });
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    const disposedBeforeSettled = disposed;
    notify();
    const { carry, held } = await disposing;
    // Assert: 返した時点で、項目は退避先へ戻っている。下書きは書けているので引き継ぐ内容は無い
    expect(disposedBeforeSettled).toBe(false);
    expect(held).toEqual({ "tab-B": fromB });
    expect(carry).toBeNull();
    expect(await importing).toBe("kept");
  });

  it("作り直した後に項目を戻せるようになったら、読み込み直さずに一覧にも出す", async () => {
    // Arrange: 引き継いだ項目を、load() の間は戻せない
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    let restoreFails = true;
    const store = new NotesStore({
      ...b.deps,
      onError: () => undefined,
      drafts: {
        ...b.deps.drafts,
        restoreHeld: async (k, value, place) => {
          if (restoreFails) throw new Error("restore failed");
          return b.deps.drafts.restoreHeld(k, value, place);
        },
      },
    }, "m");
    await store.load({
      json: ["edit"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-A", writeId: "tab-A:1", saved: false,
      pendingRestore: { tabId: "tab-B", draft: fromB },
    });
    const listedBefore = store.current.heldDrafts;
    // Act
    restoreFails = false;
    store.setDraft(["edit 2"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert
    expect(listedBefore).toEqual([]);
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edit 2"] });
  });

  it("取り込んだ後の編集が要約の版だけを置き換えたら、内容が同じでも項目を消さない", async () => {
    // Arrange: 取り込みを知らせた onChange の中で、エディタが同じ内容を別の要約の版で一度だけ書き直す
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: 3, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let importing = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: () => {
      if (!importing) return;
      importing = false;
      store.setDraft(["b"], 4);
    } }, "m");
    await store.load();
    importing = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 下書きは版 4 で上書きされ、退避分の版 3 は退避先にしか無いので残す
    expect(result).toBe("kept");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"], lastAppliedSummaryVersion: 4 });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
  });

  it("退避先の読み込みが失敗しても、load() は退避分なしとして下書きの採用と保存の予約まで進め、失敗を onError に渡す", async () => {
    // Arrange: 同じ版から編集した未送信の下書きがある。退避先のキーの get だけが失敗する
    const b = build({ serverRevision: 1 });
    await b.drafts.set("notes:m", { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false });
    const errors: Error[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        get: async (k) => {
          if (k === "notes:m:held") throw new Error("held read failed");
          return b.drafts.get(k);
        },
      },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    // Act
    await store.load();
    // Assert
    expect(store.current).toMatchObject({ json: ["mine"], revision: 1, sync: "dirty", heldDrafts: [] });
    expect(b.timers).toHaveLength(1);
    expect(errors.map((e) => e.message)).toEqual(["held read failed", "held read failed"]);   // 1 回読み直してから進める
  });

  it("下書きのキーの読み込みが一度だけ失敗しても、load() は読み直して未送信の下書きを採用する", async () => {
    // Arrange: 同じ版から編集した未送信の下書きがある。下書きのキーの get が 1 回だけ失敗する
    const b = build({ serverRevision: 1 });
    await b.drafts.set("notes:m", { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false });
    const errors: Error[] = [];
    let failures = 1;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        get: async (k) => {
          if (k === "notes:m" && failures > 0) {
            failures--;
            throw new Error("draft read failed");
          }
          return b.drafts.get(k);
        },
      },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    // Act
    await store.load();
    // Assert
    expect(store.current).toMatchObject({ json: ["mine"], revision: 1, sync: "dirty" });
    expect(b.timers).toHaveLength(1);
    expect(errors.map((e) => e.message)).toEqual(["draft read failed"]);
  });

  it("下書きのキーが読めないままでも load() はサーバーの内容で開き、読めなかった下書きは最初の上書きで退避先へ移す", async () => {
    // Arrange: 前のインスタンス（同じタブ）が書いた未送信の下書きがある。下書きのキーの get が失敗し続ける
    const b = build({ serverRevision: 1 });
    const unread = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", unread);
    const errors: Error[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        get: async (k) => {
          if (k === "notes:m") throw new Error("draft read failed");
          return b.drafts.get(k);
        },
      },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    // Act
    await store.load();
    // Assert: 投げずにサーバーの内容で開く（読み直しを含め 2 回の失敗を知らせる）
    expect(store.current).toMatchObject({ json: ["server"], revision: 1, sync: "saved" });
    expect(errors.map((e) => e.message)).toEqual(["draft read failed", "draft read failed"]);
    // Act: 編集して下書きを書く（読めなかった下書きを上書きする）
    store.setDraft(["new"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));   // 下書きの書き込みを終わらせる
    // Assert: 読めなかった下書きは消えずに退避先へ移り、一覧に出る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["new"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": unread });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-A:unread", draft: unread }]);
  });

  it("下書きの読み込みの失敗を知らせた onError の中の編集は、まだ読めていない下書きを上書きせずに退避先へ移す", async () => {
    // Arrange: 前のインスタンス（同じタブ）が書いた未送信の下書きがある。下書きのキーの get が 1 回だけ失敗し、onError が編集する
    const b = build({ serverRevision: 1 });
    const unread = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", unread);
    let failures = 1;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        get: async (k) => {
          if (k === "notes:m" && failures > 0) {
            failures--;
            throw new Error("draft read failed");
          }
          return b.drafts.get(k);
        },
      },
      onError: () => store?.setDraft(["edit"]),
    };
    store = new NotesStore(deps, "m");
    // Act
    await store.load();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));   // 下書きの書き込みを終わらせる
    // Assert: onError の中の編集が書いても、読めていなかった下書きは消えずに退避先へ移り、一覧に出る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edit"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": unread });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-A:unread", draft: unread }]);
  });

  it("読み直しの前に書けたこのインスタンスの編集は、読み直しで読んでも採用前の下書きとして退避先へ移さない", async () => {
    // Arrange: 前のインスタンス（同じタブ）の未送信の下書きがある。下書きのキーの get が 1 回だけ失敗し、onError の編集が書けてから読み直す
    const b = build({ serverRevision: 1 });
    const unread = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", unread);
    let failures = 1;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        get: async (k) => {
          if (k === "notes:m" && failures > 0) {
            failures--;
            throw new Error("draft read failed");
          }
          if (k === "notes:m") for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));   // onError の編集の書き込みを先に終わらせる
          return b.drafts.get(k);
        },
      },
      onError: () => store?.setDraft(["edit"]),
    };
    store = new NotesStore(deps, "m");
    await store.load();
    // Act: 次の編集が、読み直しで読んだこのインスタンスの編集を上書きする
    store.setDraft(["edit2"]);
    await store.dispose();
    // Assert: 退避先には読めなかった下書きだけが残る（このインスタンスの編集で上書きしない）
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edit2"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": unread });
  });

  it("下書きを読めなかった後も、2 回目以降の書き込みは自分の前の書き込みを退避先へ移さない", async () => {
    // Arrange: 下書きのキーが読めず、最初の書き込みで読めなかった下書きを退避した
    const b = build({ serverRevision: 1 });
    const unread = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", unread);
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: async (k) => (k === "notes:m" ? Promise.reject(new Error("draft read failed")) : b.drafts.get(k)) },
      onError: () => {},
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    // Act
    store.setDraft(["new"]);
    store.setDraft(["newer"]);
    await store.dispose();
    // Assert: 退避先には読めなかった下書きだけが残る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["newer"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": unread });
  });

  it("load() が読んだ自分のタブの下書きは、採用する前に入った編集の書き込みが上書きしても退避先へ移す", async () => {
    // Arrange: 前のインスタンス（同じタブ）が書いた未送信の下書きがある。load() がそれを読んだ後、getNotes を待つ間に編集が入る
    const b = build({ serverRevision: 1 });
    const previous = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", previous);
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, getNotes: async (m) => {
      store?.setDraft(["edit"]);
      return b.deps.getNotes(m);
    } }, "m");
    // Act
    await store.load();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));   // 下書きの書き込みを終わらせる
    // Assert: 編集は採用されず（読み込み中の編集を優先）、読んだ下書きは消えずに退避先へ移り、一覧に出る
    expect(store.current.json).toEqual(["edit"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edit"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-A:unread": previous });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-A:unread", draft: previous }]);
  });

  it("load() が採用した自分のタブの下書きと、このインスタンスの書き込みは、上書きしても退避先へ移さない", async () => {
    // Arrange: 前のインスタンス（同じタブ）が書いた未送信の下書きを load() が採用する
    const b = build({ serverRevision: 1 });
    const previous = { json: ["mine"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-A", writeId: "tab-A:1", saved: false };
    await b.drafts.set("notes:m", previous);
    const store = new NotesStore(b.deps, "m");
    await store.load();
    // Act
    store.setDraft(["mine", "edit"]);
    store.setDraft(["mine", "edit2"]);
    await store.dispose();
    // Assert: 採用した下書きもこのインスタンスの前の書き込みも、内容はエディタにあるので移さない
    expect(store.current.json).toEqual(["mine", "edit2"]);
    expect(b.drafts.get("notes:m:held")).toEqual({});
    expect(store.current.heldDrafts).toEqual([]);
  });

  it("エディタが取り込んだ内容をキーの順序だけ変えて返したら、同じ内容として項目を消す", async () => {
    // Arrange: onChange の中で、エディタが読み込んだ内容を作り直したオブジェクト（キーの順序が違う）で一度だけ返す
    const b = build();
    const fromB = { json: [{ type: "paragraph", props: { level: 1, color: "red" } }], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let importing = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: () => {
      if (!importing) return;
      importing = false;
      store.setDraft([{ props: { color: "red", level: 1 }, type: "paragraph" }]);
    } }, "m");
    await store.load();
    importing = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 内容は失われていないので、一覧に重複を残さない
    expect(result).toBe("removed");
    expect(b.drafts.get("notes:m:held")).toEqual({});
  });

  it("取り込みの後の編集が内容を置き換えたら、エディタが表示中の内容を取り込んだ内容へ書き換えていても（返していない）、項目を消さない", async () => {
    // Arrange: 取り込みの書き込みの間に別の内容を受け付け、その後エディタが、渡された内容をその場で取り込んだ内容と同じ形に書き換える
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const shown: { doc: unknown } = { doc: null };
    let importing = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: (s) => {
      shown.doc = s.json;
      if (!importing) return;
      importing = false;
      store.setDraft(["later edit"]);
      if (!Array.isArray(shown.doc)) throw new Error("the editor holds no array");
      shown.doc.splice(0, 1, "b");                         // 表示だけを変え、setDraft では返さない
    } }, "m");
    await store.load();
    importing = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 受け付けた内容も下書きも後の編集なので、取り込んだ内容は退避先にしか無い。消すと失われる
    expect(result).toBe("kept");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["later edit"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-B", draft: fromB }]);
  });

  it("取り込んだ内容をエディタが表示の上だけで書き換えても（返していない）、取り込みは済んだものとして項目を消す", async () => {
    // Arrange
    const b = build();
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    let importing = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: (s) => {
      if (!importing || !Array.isArray(s.json)) return;
      importing = false;
      const blocks: unknown[] = s.json;
      blocks.push("typing");
    } }, "m");
    await store.load();
    importing = true;
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 取り込んだ内容はこのタブの下書きにある
    expect(result).toBe("removed");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["b"] });
    expect(b.drafts.get("notes:m:held")).toEqual({});
  });

  it("未送信の編集があるときは、replaceUnsent を付けない取り込みを断り、内容も退避分も変えない", async () => {
    // Arrange: サーバーに届いていない編集がある
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    store.setDraft(["mine"]);
    await Promise.resolve();
    // Act
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 置き換えずに断る（UI が確認してから replaceUnsent: true で呼び直す）
    expect(refused).toBe("unsent");
    expect(store.current.json).toEqual(["mine"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["mine"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act: 利用者が置き換えを確かめた
    const replaced = await store.importHeldDraft({ tabId: "tab-B", draft: fromB }, { replaceUnsent: true });
    // Assert
    expect(replaced).toBe("removed");
    expect(store.current.json).toEqual(["b"]);
    expect(b.drafts.get("notes:m:held")).toEqual({});
  });

  it("サーバーにあるノートを空にした未送信の編集も、replaceUnsent を付けない取り込みでは置き換えない", async () => {
    // Arrange: サーバーにノート（revision 1）があり、利用者が内容を空にした（まだ送っていない）
    const b = build({ serverRevision: 1 });
    const fromB = { json: ["b"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    store.setDraft(null);
    await Promise.resolve();
    // Act
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 空にした編集を黙って置き換えない
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
  });

  it("サーバーに届かず下書きも無い空のノートは、未送信の編集として扱わずに取り込む", async () => {
    // Arrange: サーバー未起動・下書きなし（内容は null、revision 0、sync は offline）
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    expect(store.current).toMatchObject({ json: null, revision: 0, sync: "offline" });
    // Act
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 失うものが無いので確かめずに取り込む
    expect(result).toBe("removed");
    expect(store.current.json).toEqual(["b"]);
  });

  it("最初のノートを作る PUT（revision 0 の空でない内容）の送信中に空にした編集は、replaceUnsent を付けない取り込みでは置き換えない", async () => {
    // Arrange: サーバーにノートは無い（revision 0）。空でない内容の PUT が送信中に、利用者が内容を空にした
    const b = build();
    let releasePut: () => void = () => {};
    const putGate = new Promise<void>((resolve) => {
      releasePut = resolve;
    });
    const store = new NotesStore({ ...b.deps, putNotes: async (...args) => { await putGate; return b.deps.putNotes(...args); } }, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → PUT（送信中で止まる）
    store.setDraft(null);
    await Promise.resolve();
    // Act
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 送信中の PUT はサーバーに ["first"] を置く。空にした編集はその後に送るべき未送信の編集で、黙って置き換えない
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    releasePut();
    await store.dispose();
  });

  it("最初のノートを作る PUT が届いたか分からないまま失敗した後に空にした編集は、後の保存が成功するまで replaceUnsent を付けない取り込みでは置き換えない", async () => {
    // Arrange: 空でない内容の最初の PUT はタイムアウトする（サーバーにノートができたかは分からない）。2 回目以降は届く
    const b = build();
    let puts = 0;
    const store = new NotesStore({
      ...b.deps,
      putNotes: async (...args) => {
        puts += 1;
        if (puts === 1) return { ok: false, status: 0, code: "TIMEOUT", message: "timeout" };
        return b.deps.putNotes(...args);
      },
    }, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → PUT（タイムアウト）
    await new Promise((r) => setTimeout(r, 0));
    expect(store.current.sync).toBe("offline");
    store.setDraft(null);
    await Promise.resolve();
    // Act
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: タイムアウトした PUT がサーバーに ["first"] を置いたかもしれない。空にした編集を黙って置き換えない
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act: 後の保存が成功すれば、サーバーの状態が分かる
    await b.fire();
    await new Promise((r) => setTimeout(r, 0));
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 保存済みになった後は、未送信の編集が無いので取り込む
    expect(puts).toBe(2);
    expect(result).toBe("removed");
    expect(store.current.json).toEqual(["b"]);
    await store.dispose();
  });

  it("最初のノートを作る PUT が届いたか分からないまま空にした編集は、作り直した後もサーバーに届かない間は replaceUnsent を付けない取り込みでは置き換えない", async () => {
    // Arrange: 空でない内容の最初の PUT はタイムアウトする。その後に空にし、サーバーに届かないまま作り直す
    const b = build();
    let puts = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        puts += 1;
        if (puts === 1) return { ok: false, status: 0, code: "TIMEOUT", message: "timeout" };
        return b.deps.putNotes(...args);
      },
    };
    const store = new NotesStore(deps, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → PUT（タイムアウト）
    await new Promise((r) => setTimeout(r, 0));
    store.setDraft(null);
    b.setOffline(true);
    const carry = await store.dispose();
    const second = new NotesStore(deps, "m");
    await second.load(carry);
    expect(second.current).toMatchObject({ json: null, revision: 0, sync: "offline" });
    // Act
    const refused = await second.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 前のインスタンスの PUT がサーバーに ["first"] を置いたかもしれない。作り直しても空にした編集を黙って置き換えない
    expect(refused).toBe("unsent");
    expect(second.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act: サーバーに届いた load() が revision 0 を読む
    b.setOffline(false);
    const third = new NotesStore(deps, "m");
    await second.dispose();
    await third.load();
    // Assert: タイムアウトした PUT はこの読み込みの後に確定しうるので、revision 0 を読んでも空にした編集は確かめずに置き換えない
    expect(third.current).toMatchObject({ json: null, revision: 0, sync: "dirty" });
    expect(await third.importHeldDraft({ tabId: "tab-B", draft: fromB })).toBe("unsent");
    // Act: 空にした編集の PUT が成功すると、サーバーの状態は revision で分かる
    await b.fire();
    // Assert: 未送信の編集が無くなり、確かめずに取り込める
    expect(third.current).toMatchObject({ json: null, revision: 1, sync: "saved" });
    expect(await third.importHeldDraft({ tabId: "tab-B", draft: fromB })).toBe("removed");
    await third.dispose();
  });

  it("revision 0 を読んだ load() の後に、届いたか分からなかった最初のノートを作る PUT が確定しても、空にした編集を確かめずに置き換えず、送ると差分 UI になる", async () => {
    // Arrange: 空でない内容の最初の PUT は応答がタイムアウトし、サーバーへの反映は後から起こる
    const b = build();
    const commitLate: Array<() => Promise<unknown>> = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        if (commitLate.length === 0) {
          commitLate.push(() => b.deps.putNotes(...args));
          return { ok: false, status: 0, code: "TIMEOUT", message: "timeout" };
        }
        return b.deps.putNotes(...args);
      },
    };
    const store = new NotesStore(deps, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → PUT（タイムアウト。まだサーバーに反映していない）
    await store.dispose();
    const reloaded = new NotesStore({ ...deps, tabId: "tab-R" }, "m");
    await reloaded.load();                               // サーバーは revision 0（ノートが無い）
    expect(reloaded.current).toMatchObject({ json: ["first"], revision: 0 });
    // Act: 読み込みの後にタイムアウトした PUT が確定し、その後に空にする
    await commitLate[0]?.();
    reloaded.setDraft(null);
    await Promise.resolve();
    const refused = await reloaded.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: サーバーには ["first"] がある。空にした編集は未送信なので確かめずに置き換えない
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toMatchObject({ "tab-B": fromB });
    // Act: 空にした編集を送る
    await b.fire();
    // Assert: 先に確定した作成の PUT と競合し、差分 UI で利用者が決める
    expect(reloaded.current.sync).toBe("conflict");
    await reloaded.dispose();
  });

  it("最初のノートを作る PUT は送る前に下書きへ creatingNotes を書き、その後に編集が無いまま読み込み直しても空にした編集を置き換えない", async () => {
    // Arrange: 空でない内容の最初の PUT はタイムアウトする。送った時点の下書きを控える
    const b = build();
    let markedAtSend: unknown = undefined;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async () => {
        const stored = b.drafts.get("notes:m");
        markedAtSend = typeof stored === "object" && stored !== null && "creatingNotes" in stored ? stored.creatingNotes : undefined;
        return { ok: false, status: 0, code: "TIMEOUT", message: "timeout" };
      },
    };
    const store = new NotesStore(deps, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    await b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    // Act: debounce → PUT（タイムアウト）。その後は編集しないまま、サーバーに届かない状態で読み込み直す
    await b.fire();
    b.setOffline(true);
    const reloaded = new NotesStore({ ...deps, tabId: "tab-R" }, "m");
    await reloaded.load();
    reloaded.setDraft(null);
    await Promise.resolve();
    const refused = await reloaded.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 送る前に印が下書きにあり、読み込み直したインスタンスもサーバーにノートがあるかもしれないとみなす
    expect(markedAtSend).toBe(true);
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toMatchObject({ "tab-B": fromB });
    await reloaded.dispose();
  });

  it("creatingNotes の付いた下書きを読んだ load() は、退避先を読む間の編集にも印を付け、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 前のインスタンスが最初の PUT の届いたかを確かめられないまま書いた下書き。サーバーには届かず、退避先の読み込みを止める
    const b = build({ offline: true });
    const marked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    b.drafts.set("notes:m", marked);
    b.drafts.set("notes:m:held", { "tab-B": fromB });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: async (k) => { if (k === "notes:m:held") await gate; return b.deps.drafts.get(k); } },
    };
    const store = new NotesStore(deps, "m");
    const loading = store.load();
    for (let i = 0; i < 5; i++) await Promise.resolve();
    // Act: 退避先を読む間に内容を空にする（読み込み中の編集なので load() は下書きを適用しない）
    store.setDraft(null);
    release();
    await loading;
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 空にした編集の下書きにも印が残り、サーバーにノートがあるかもしれないので取り込みは断る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    await store.dispose();
  });

  it("creatingNotes の付いた退避分を取り込んだ後に空にした編集は、印を残し、次の取り込みを確かめずに置き換えない", async () => {
    // Arrange: 別タブが最初の PUT の届いたかを確かめられないまま書いた下書きが退避先にある。このタブはサーバーに届かない
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false, creatingNotes: true };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m:held", { "tab-B": fromB, "tab-C": fromC });
    await b.store.load();
    expect(await b.store.importHeldDraft({ tabId: "tab-B", draft: fromB })).toBe("removed");
    // Act: 取り込んだ内容を空にしてから、別の退避分を取り込む
    b.store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await b.store.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: 取り込んだ下書きの印を引き継ぎ、空にした編集の下書きにも付く。サーバーにノートがあるかもしれないので断る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(refused).toBe("unsent");
    expect(b.store.current.json).toBeNull();
    await b.store.dispose();
  });

  it("creatingNotes の付いた revision 0 の空の下書きを読んだ load() は、サーバーにノート（revision > 0）があって差分 UI になっても印を下ろさず、取り込みを確かめる", async () => {
    // Arrange: 前のインスタンスが最初のノートを作る PUT の後に空にした下書き（印付き）。作成の PUT はサーバーに届いていた
    const b = build({ serverRevision: 1 });
    const emptied = { json: null, revision: 0, lastAppliedSummaryVersion: null, savedAt: 2, writer: "tab-A", writeId: "tab-A:2", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    b.drafts.set("notes:m", emptied);
    b.drafts.set("notes:m:held", { "tab-B": fromB });
    await b.store.load();
    expect(b.store.current).toMatchObject({ json: null, revision: 0, sync: "conflict" });
    // Act
    const refused = await b.store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 空にした編集はサーバーのノートを消す未送信の編集なので、確かめずに置き換えない
    expect(refused).toBe("unsent");
    expect(b.store.current.json).toBeNull();
    expect(b.drafts.get("notes:m:held")).toMatchObject({ "tab-B": fromB });
    await b.store.dispose();
  });

  it("revision 0 の空の下書きから差分 UI になった後の編集の下書きにも creatingNotes を付け、サーバーに届かない読み込み直しでも取り込みを確かめる", async () => {
    // Arrange: 印付きの revision 0 の空の下書きを読み、サーバーのノート（revision 1）と差分 UI になる
    const b = build({ serverRevision: 1 });
    const emptied = { json: null, revision: 0, lastAppliedSummaryVersion: null, savedAt: 2, writer: "tab-A", writeId: "tab-A:2", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    b.drafts.set("notes:m", emptied);
    b.drafts.set("notes:m:held", { "tab-B": fromB });
    await b.store.load();
    // Act: 差分 UI の間にもう一度空にしてから、サーバーに届かない状態で読み込み直す
    b.store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    await b.store.dispose();
    b.setOffline(true);
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-R" }, "m");
    await reloaded.load();
    const refused = await reloaded.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 差分 UI の間の編集の下書きにも印があり、読み込み直したインスタンスも空にした編集を未送信とみなす
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    await reloaded.dispose();
  });

  it("下書きのキーに印が無くても、このタブの退避先の項目に creatingNotes があれば load() は印を戻し、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 前のインスタンスの印付きの下書きは別タブの新しい下書きに上書きされ、このタブの項目へ移っている。サーバーには届かない
    const b = build({ offline: true });
    const ownMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m", fromB);
    b.drafts.set("notes:m:held", { "tab-A": ownMarked, "tab-C": fromC });
    await b.store.load();
    // Act: 内容を空にしてから、別タブの退避分を取り込む
    b.store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await b.store.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: サーバーにノートがあるかもしれないので断り、空にした編集の下書きにも印が付く
    expect(refused).toBe("unsent");
    expect(b.store.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await b.store.dispose();
  });

  it("退避先の読み込みが一度だけ失敗しても、load() は読み直してこのタブの項目の creatingNotes から印を戻す", async () => {
    // Arrange: 印付きの下書きはこのタブの項目にあり、下書きのキーには印の無い別タブの下書きがある。退避先の get が 1 回だけ失敗する
    const b = build({ offline: true });
    const ownMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m", fromB);
    b.drafts.set("notes:m:held", { "tab-A": ownMarked, "tab-C": fromC });
    let heldFailures = 1;
    const errors: Error[] = [];
    const flakyGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held" && heldFailures-- > 0) throw new Error("held read failed");
      return b.deps.drafts.get(k);
    };
    const store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: flakyGet }, onError: (e) => errors.push(e) }, "m");
    await store.load();
    // Act: 内容を空にしてから、別タブの退避分を取り込む
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: 読み直した退避先から印を戻し、一覧も出す
    expect(errors.map((e) => e.message)).toEqual(["held read failed"]);
    expect(refused).toBe("unsent");
    expect(store.current.heldDrafts.map((h) => h.tabId)).toContain("tab-C");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await store.dispose();
    await b.store.dispose();
  });

  it("退避先を読み直しても読めなければ、load() は印があるものとして扱い、空にした編集を未送信とみなして印を付ける", async () => {
    // Arrange: 印付きの下書きはこのタブの項目にあるが、退避先の get が失敗し続ける
    const b = build({ offline: true });
    const ownMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    b.drafts.set("notes:m", fromB);
    b.drafts.set("notes:m:held", { "tab-A": ownMarked });
    const errors: Error[] = [];
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held") throw new Error("held read failed");
      return b.deps.drafts.get(k);
    };
    const store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: failingGet }, onError: (e) => errors.push(e) }, "m");
    await store.load();
    // Act: 内容を空にする
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 読めなかった項目に印があったかもしれないので、空にした編集を未送信として扱い、その下書きにも印を付ける
    expect(errors.map((e) => e.message)).toEqual(["held read failed", "held read failed"]);
    expect(store.hasUnsentEdits()).toBe(true);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await store.dispose();
    await b.store.dispose();
  });

  it("ページを読み込み直して tabId が変わっても、前のページの退避先の項目の creatingNotes から印を戻し、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 前のページ（tab-A）の印付きの下書きは退避先の tab-A の項目にある。読み込み直したページは新しい tabId（tab-Z）で開く
    const b = build({ offline: true });
    const ownMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m", fromB);
    b.drafts.set("notes:m:held", { "tab-A": ownMarked, "tab-C": fromC });
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z" }, "m");
    await reloaded.load();
    // Act: 内容を空にしてから、別タブの退避分を取り込む
    reloaded.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await reloaded.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: サーバーにノートがあるかもしれないので断り、空にした編集の下書きにも印が付く
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("下書きのキーを読めなかったときも、前のページの退避先の項目の creatingNotes から印を戻し、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 前のページ（tab-A）の印付きの下書きは退避先にある。読み込み直したページ（tab-Z）は下書きのキーを 2 回とも読めない
    const b = build({ offline: true });
    const ownMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m:held", { "tab-A": ownMarked, "tab-C": fromC });
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m") throw new Error("idb read failed");
      return b.deps.drafts.get(k);
    };
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: failingGet } }, "m");
    await reloaded.load();
    // Act: 内容を空にしてから、別タブの退避分を取り込む
    reloaded.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await reloaded.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: 読めなかった下書きがあったかもしれず、サーバーにノートがあるかもしれないので断る
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("下書きのキーを読めず、退避先に印の付いた項目が無くても、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 退避先には印の無い別タブの項目だけがある。読み込み直したページ（tab-Z）は下書きのキーを 2 回とも読めない
    const b = build({ offline: true });
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m:held", { "tab-C": fromC });
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m") throw new Error("idb read failed");
      return b.deps.drafts.get(k);
    };
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: failingGet } }, "m");
    await reloaded.load();
    // Act: 内容を空にしてから、別タブの退避分を取り込む
    reloaded.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await reloaded.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: 読めなかった下書きに印があったかもしれないので断り、空にした編集の下書きにも印を付ける（読み込み直しても戻る）
    expect(refused).toBe("unsent");
    expect(reloaded.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("下書きのキーを読めず、退避先が空でも、空にした編集を未送信として扱い、その下書きに印を付ける", async () => {
    // Arrange: 退避先は空。読み込み直したページ（tab-Z）は下書きのキーを 2 回とも読めない
    const b = build({ offline: true });
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m") throw new Error("idb read failed");
      return b.deps.drafts.get(k);
    };
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: failingGet } }, "m");
    await reloaded.load();
    // Act: 内容を空にする
    reloaded.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 読めなかった下書きに印があったかもしれないので、空にした編集を未送信として扱い、その下書きにも印を付ける
    expect(reloaded.hasUnsentEdits()).toBe(true);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("下書きのキーの読み込みの失敗を知らせる onError の中で空にしても、その編集の下書きに印を付け、読み込み直しても未送信とみなす", async () => {
    // Arrange: 読み込み直したページ（tab-Z）は下書きのキーを 2 回とも読めず、失敗を知らせる onError の中で内容を空にする
    const b = build({ offline: true });
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m") throw new Error("idb read failed");
      return b.deps.drafts.get(k);
    };
    let reloaded: NotesStore | null = null;
    reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: failingGet }, onError: () => reloaded?.setDraft(null) }, "m");
    // Act: 読み込み、空にした編集の書き込みを待つ（保存の予約は進めない）。その後にもう一度読み込み直す
    await reloaded.load();
    await new Promise((r) => setTimeout(r, 0));
    const again = new NotesStore({ ...b.deps, tabId: "tab-Y" }, "m");
    await again.load();
    // Assert: onError の中の編集も、読めなかった下書きに印があったかもしれない間の書き込みなので印を付ける。読み込み直しても戻る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(again.hasUnsentEdits()).toBe(true);
    await again.dispose();
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("退避先の読み込みの失敗を知らせる onError の中で空にしても、その編集の下書きに印を付け、読み込み直しても未送信とみなす", async () => {
    // Arrange: 下書きのキーは読めて空。退避先は 2 回とも読めず、失敗を知らせる onError の中で内容を空にする
    const b = build({ offline: true });
    const failingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held") throw new Error("held read failed");
      return b.deps.drafts.get(k);
    };
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: failingGet }, onError: () => store?.setDraft(null) }, "m");
    // Act: 読み込み、空にした編集の書き込みを待つ（保存の予約は進めない）。その後に別のページで読み込み直す
    await store.load();
    await new Promise((r) => setTimeout(r, 0));
    const again = new NotesStore({ ...b.deps, tabId: "tab-Y" }, "m");
    await again.load();
    // Assert: 読めなかった退避先の項目に印があったかもしれない間の書き込みなので印を付ける。読み込み直しても戻る
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(again.hasUnsentEdits()).toBe(true);
    await again.dispose();
    await store.dispose();
    await b.store.dispose();
  });

  it("退避先の読み込みの失敗を知らせる onError の中で空にした後、読み直しで印の無い項目だけを読んでも、その編集を未送信とみなし続ける", async () => {
    // Arrange: 下書きのキーは読めて空。退避先は最初の 1 回だけ読めず、読み直すと印の無い別タブの項目だけがある。
    // 失敗を知らせる onError の中で内容を空にする（その下書きは結果が分からない間の書き込みなので印付き）
    const b = build({ offline: true });
    const fromC = { json: ["c"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    b.drafts.set("notes:m:held", { "tab-C": fromC });
    let heldFailures = 1;
    const flakyGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held" && heldFailures-- > 0) throw new Error("held read failed");
      return b.deps.drafts.get(k);
    };
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: flakyGet }, onError: () => store?.setDraft(null) }, "m");
    await store.load();
    await new Promise((r) => setTimeout(r, 0));
    // Act: 別タブの退避分を取り込む
    const refused = await store.importHeldDraft({ tabId: "tab-C", draft: fromC });
    // Assert: 下書きに付けた印と同じく、このインスタンスも空にした編集を未送信とみなして断る（読み込み直したインスタンスと同じ結果）
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    const again = new NotesStore({ ...b.deps, tabId: "tab-Y" }, "m");
    await again.load();
    expect(again.hasUnsentEdits()).toBe(true);
    await again.dispose();
    await store.dispose();
    await b.store.dispose();
  });

  it("読み直しで下書きのキーが空と読めたときは、別タブの退避先の項目の creatingNotes から印を戻さない", async () => {
    // Arrange: 最初の読み込みだけ失敗し、読み直しで空と分かる。退避先には別タブ（tab-A）の印付きの項目がある
    const b = build({ offline: true });
    const marked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    b.drafts.set("notes:m:held", { "tab-A": marked });
    let draftReads = 0;
    const flakyGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m" && draftReads++ === 0) throw new Error("idb read failed");
      return b.deps.drafts.get(k);
    };
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: flakyGet } }, "m");
    await reloaded.load();
    // Act: 内容は空のまま、別タブの退避分を取り込む
    const result = await reloaded.importHeldDraft({ tabId: "tab-A", draft: marked });
    // Assert: 未送信の編集は無いので確かめずに取り込む
    expect(result).not.toBe("unsent");
    expect(reloaded.current.json).toEqual(["first"]);
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("下書きのキーが空と読めた後に入った別タブの印付きの下書きを、退避先を読む間の編集が移したら、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 下書きのキーは空と読める。退避先を読む前に別タブ（tab-B）が最初のノートを作る印付きの下書きを書き、
    // このタブの読み込み中の編集がそれを上書きして tab-B の項目へ移す（読んだ退避先にはもう入っている）
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-B", writeId: "tab-B:1", saved: false, creatingNotes: true };
    let store: NotesStore | null = null;
    let heldReads = 0;
    const racingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held" && heldReads++ === 0) {
        b.drafts.set("notes:m", fromB);
        store?.setDraft(["a"]);
        for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
      }
      return b.deps.drafts.get(k);
    };
    store = new NotesStore({ ...b.deps, drafts: { ...b.deps.drafts, get: racingGet } }, "m");
    await store.load();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act: 内容を空にしてから、移した tab-B の退避分を取り込む
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 下書きのキーでその下書きを読んだときと同じく、空にした編集を未送信とみなして断る
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    await store.dispose();
    await b.store.dispose();
  });

  it("下書きのキーが空と読めた後に入った別タブの印付きの下書きを、サーバーを読む間の編集が移しても、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 退避先を読んだ後、サーバーを読む間に別タブ（tab-B）が印付きの下書きを書き、このタブの編集が tab-B の項目へ移す
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-B", writeId: "tab-B:1", saved: false, creatingNotes: true };
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, getNotes: async (m) => {
      b.drafts.set("notes:m", fromB);
      store?.setDraft(["a"]);
      for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
      return b.deps.getNotes(m);
    } }, "m");
    await store.load();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    await store.dispose();
    await b.store.dispose();
  });

  it("サーバーを読む間に始めた編集の書き込みが、読み込みの後に終わって別タブの印付きの下書きを一覧に足しても、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: サーバーを読む間に別タブ（tab-B）が印付きの下書きを書き、このタブの編集の書き込みが tab-B の項目へ移す。
    // その書き込みの完了は load() が終わるまで止める（移した項目を一覧に足すのは読み込みの後になる）
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-B", writeId: "tab-B:1", saved: false, creatingNotes: true };
    let releaseWrite: () => void = () => undefined;
    const writeHeld = new Promise<void>((r) => {
      releaseWrite = r;
    });
    let holdNextWrite = false;
    let store: NotesStore | null = null;
    store = new NotesStore({
      ...b.deps,
      getNotes: async (m) => {
        b.drafts.set("notes:m", fromB);
        holdNextWrite = true;
        store?.setDraft(["a"]);
        return b.deps.getNotes(m);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          const hold = holdNextWrite;
          holdNextWrite = false;
          const written = await b.deps.drafts.set(k, v, guard);
          if (hold) await writeHeld;
          return written;
        },
      },
    }, "m");
    await store.load();
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act: 読み込みが終わってから書き込みを終わらせ、内容を空にしてから、移した tab-B の退避分を取り込む
    releaseWrite();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    expect(store.current.heldDrafts.map((h) => h.tabId)).toEqual(["tab-B"]);
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 読み込み中に書き終えたときと同じく、空にした編集を未送信とみなして断る
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    await store.dispose();
    await b.store.dispose();
  });

  it("読み込みの後に始めた編集の書き込みが別タブの印付きの下書きを移しても、creatingNotes を戻さず、空にした内容への取り込みを確かめない", async () => {
    // Arrange: 読み込み（下書きのキーは空）が終わってから、別タブ（tab-B）が印付きの下書きを書き、このタブの編集が tab-B の項目へ移す
    const b = build({ offline: true });
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-B", writeId: "tab-B:1", saved: false, creatingNotes: true };
    const store = new NotesStore(b.deps, "m");
    await store.load();
    b.drafts.set("notes:m", fromB);
    store.setDraft(["a"]);
    await new Promise((r) => setTimeout(r, 0));
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-B": fromB });
    // Act
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const result = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 印を戻すのは読み込み中に始めた書き込みが移したときだけ（load() の判定から漏れる分）。空の内容には失うものが無い
    expect(result).not.toBe("unsent");
    expect(store.current.json).toEqual(["b"]);
    await store.dispose();
  });

  it("下書きのキーが空と読め、退避先を読む間に編集が入ったら、前のページの退避先の項目の creatingNotes から印を戻し、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 前のページ（tab-A）の印付きの下書きは退避先の tab-A の項目にあり、下書きのキーは空。読み込み直したページ（tab-Z）の
    // 退避先を読む間に編集が入る（空のキーへ書くので何も移さず、showHeld は呼ばれない）
    const b = build({ offline: true });
    const prevMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    b.drafts.set("notes:m:held", { "tab-A": prevMarked });
    let store: NotesStore | null = null;
    let heldReads = 0;
    const racingGet = async (k: string): Promise<unknown> => {
      if (k === "notes:m:held" && heldReads++ === 0) {
        store?.setDraft(["a"]);
        for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
      }
      return b.deps.drafts.get(k);
    };
    store = new NotesStore({ ...b.deps, tabId: "tab-Z", drafts: { ...b.deps.drafts, get: racingGet } }, "m");
    await store.load();
    // Act: 読み込み中の編集を空にしてから、前のページの退避分を取り込む
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-A", draft: prevMarked });
    // Assert: 下書きを開いたときと同じく、空にした編集を未送信とみなして断り、その下書きに印を付ける
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await store.dispose();
    await b.store.dispose();
  });

  it("下書きのキーが空と読め、サーバーを読む間に編集が入っても、前のページの退避先の項目の creatingNotes から印を戻し、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 退避先を読み終えた後（印の戻しを判定した後）、サーバーを読む間に編集が入る
    const b = build({ offline: true });
    const prevMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    b.drafts.set("notes:m:held", { "tab-A": prevMarked });
    let store: NotesStore | null = null;
    store = new NotesStore({ ...b.deps, tabId: "tab-Z", getNotes: async (m) => {
      store?.setDraft(["a"]);
      for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
      return b.deps.getNotes(m);
    } }, "m");
    await store.load();
    // Act
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-A", draft: prevMarked });
    // Assert
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await store.dispose();
    await b.store.dispose();
  });

  it("下書きのキーが空と読め、読み込み中に編集が無ければ、前のページの退避先の項目の creatingNotes から印を戻さず、取り込みを確かめない", async () => {
    // Arrange: 上の 2 件と同じ退避先で、読み込み中の編集は無い
    const b = build({ offline: true });
    const prevMarked = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    b.drafts.set("notes:m:held", { "tab-A": prevMarked });
    const reloaded = new NotesStore({ ...b.deps, tabId: "tab-Z" }, "m");
    await reloaded.load();
    // Act: 内容は空のまま、前のページの退避分を取り込む
    const result = await reloaded.importHeldDraft({ tabId: "tab-A", draft: prevMarked });
    // Assert: 空にする対象が無いので確かめずに取り込む（印は importHeldDraft が引き継ぐ）
    expect(result).not.toBe("unsent");
    expect(reloaded.current.json).toEqual(["first"]);
    await reloaded.dispose();
    await b.store.dispose();
  });

  it("load(carry) の書き込みが同期的に失敗し、onError の中で空にしても、空にした編集の下書きに carry の creatingNotes の印を付ける", async () => {
    // Arrange: 前のインスタンスが最初の PUT の届いたかを確かめられないまま引き継いだ carry。最初の書き込みは同期的に投げる
    const b = build({ offline: true });
    const carry = { json: ["first"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, writer: "tab-A", writeId: "tab-A:1", saved: false, creatingNotes: true };
    let failing = true;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: (k, v, guard) => {
          if (failing) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: () => {
        failing = false;
        store?.setDraft(null);
      },
    };
    store = new NotesStore(deps, "m");
    // Act
    await store.load(carry);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 読み込み直したインスタンスが印を戻せるよう、空にした編集の下書きにも印がある
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, revision: 0, saved: false, creatingNotes: true });
    await store.dispose();
  });

  it("最初のノートを作る PUT の前の印の書き込みが失敗したら PUT を送らず、印を書けてから送る", async () => {
    // Arrange: 印の付いた下書きの書き込みだけを失敗させる。送った時点の下書きを控える
    const b = build();
    let failMark = true;
    let markedAtSend: unknown = undefined;
    const errors: Error[] = [];
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        markedAtSend = isMarked(b.drafts.get("notes:m"));
        return b.deps.putNotes(...args);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // Act: debounce → 印の書き込みが失敗する
    await b.fire();
    // Assert: 届いたのに応答を受けられなかったとき、読み込み直したインスタンスが印を戻せない。送らずに offline にする
    expect(b.puts).toEqual([]);
    expect(store.current.sync).toBe("offline");
    expect(errors.map((e) => e.message)).toEqual(["idb down"]);
    // Act: 書けるようになってから復帰する
    failMark = false;
    store.resume();
    while (b.timers.length > 0) await b.fire();
    // Assert: 印を書いてから送る
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(markedAtSend).toBe(true);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みの失敗を知らせる onError の中の編集は offline で止めず、resume() を待たずに印を書けてから送る", async () => {
    // Arrange: 最初の印の書き込みだけを失敗させ、その onError の中で後の編集をする。送った時点の下書きを控える
    const b = build();
    let failMark = true;
    let markedAtSend: unknown = undefined;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        markedAtSend = isMarked(b.drafts.get("notes:m"));
        return b.deps.putNotes(...args);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: () => {
        failMark = false;
        store?.setDraft(["second"]);
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // Act: debounce → 印の書き込みが失敗し、onError の中で後の編集が入る。resume() は呼ばない
    while (b.timers.length > 0) await b.fire();
    // Assert: 後の編集は印を書いてから送られる
    expect(b.puts).toEqual([{ json: ["second"], revision: 0 }]);
    expect(markedAtSend).toBe(true);
    expect(store.current).toMatchObject({ json: ["second"], revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みが同期的に投げ、その onError の中で編集が入っても、saving で上書きせず、resume() を待たずに印を書けてから送る", async () => {
    // Arrange: 最初の印の書き込みだけを同期的に投げさせ（doSave の set({ sync: "saving" }) より前に onError が走る）、その中で後の編集をする
    const b = build();
    let failMark = true;
    let markedAtSend: unknown = undefined;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        markedAtSend = isMarked(b.drafts.get("notes:m"));
        return b.deps.putNotes(...args);
      },
      drafts: {
        ...b.deps.drafts,
        set: (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: () => {
        failMark = false;
        store?.setDraft(["second"]);
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // 編集の下書きの書き込みを終わらせておく（残っていると印の書き込みはその後ろに並び、同期的には始まらない）
    await new Promise((r) => setTimeout(r, 0));
    // Act: debounce → 印の書き込みが同期的に失敗し、onError の中で後の編集が入る。resume() は呼ばない
    while (b.timers.length > 0) await b.fire();
    // Assert: 後の編集は offline で止まらず、印を書いてから送られる
    expect(b.puts).toEqual([{ json: ["second"], revision: 0 }]);
    expect(markedAtSend).toBe(true);
    expect(store.current).toMatchObject({ json: ["second"], revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みが失敗し続け、失敗を知らせる onError の中で毎回編集が入っても、保存の予約し直しは回数で止まり、onError の外の編集でまた送る", async () => {
    // Arrange: 印の付いた下書きの書き込みを失敗させ続け、その失敗を知らせる onError の中で毎回編集する
    const b = build();
    let failMark = true;
    let markedAtSend: unknown = undefined;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    let reported = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        markedAtSend = isMarked(b.drafts.get("notes:m"));
        return b.deps.putNotes(...args);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: () => {
        reported++;
        store?.setDraft([`retry-${reported}`]);
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // Act: 予約を順に発火する（止まらなければ 50 回で打ち切る）
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 予約は尽き（書き直しの予約も回数で止まる）、送らずに offline で止まる
    expect(b.timers).toEqual([]);
    expect(store.current.sync).toBe("offline");
    expect(b.puts).toEqual([]);
    const stalledAt = reported;
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    expect(reported).toBe(stalledAt);
    // Act: 書けるようになってから、onError の外で編集する
    failMark = false;
    store.setDraft(["later"]);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 止まった後の編集でもまた保存を試し、印を書いてから送る
    expect(b.puts).toEqual([{ json: ["later"], revision: 0 }]);
    expect(markedAtSend).toBe(true);
    expect(store.current).toMatchObject({ json: ["later"], revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みが失敗し続けて保存の予約し直しが止まった後も、resume() でまた印を書いてから送る", async () => {
    // Arrange: 上と同じく、印の書き込みの失敗を知らせる onError の中で毎回編集し、予約が尽きるまで発火する
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    let reported = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: () => {
        reported++;
        store?.setDraft([`retry-${reported}`]);
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    expect(store.current.sync).toBe("offline");
    // Act: 書けるようになってから復帰する（編集はしない）
    failMark = false;
    store.resume();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 最後の onError の中の編集を送る
    expect(b.puts).toEqual([{ json: [`retry-${reported}`], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("保存が saving になった通知の中でエディタが今の内容を返しても、印の書き込みが失敗し続ければ保存の予約し直しは回数で止まり、内容の違う編集でまた試す", async () => {
    // Arrange: 印の付いた下書きの書き込みを失敗させ続け、sync が saving になった通知の中で、エディタが今の内容を作り直して返す（エコー）
    const b = build();
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync !== "saving") return;
        savings++;
        store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // Act: 予約を順に発火する（止まらなければ 50 回で打ち切る）
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: エコーでは数え直さない。保存は MARK_WRITE_ATTEMPTS（3）回試して、送らずに offline で止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(3);
    expect(store.current.sync).toBe("offline");
    expect(b.puts).toEqual([]);
    // Act: 内容の違う編集をする（書き込みはまだ失敗する）
    store.setDraft(["later"]);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 利用者の編集では数え直し、また 3 回試して止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(6);
    expect(store.current).toMatchObject({ json: ["later"], sync: "offline" });
    expect(b.puts).toEqual([]);
    await store.dispose();
  });

  it("印の書き込みが失敗し続けて offline で止まった通知の中でエディタが今の内容を返しても、保存を予約し直さず、内容の違う編集と resume() でまた試す", async () => {
    // Arrange: 印の付いた下書きの書き込みを失敗させ続け、sync が offline になった通知の中で、エディタが今の内容を作り直して返す（エコー）
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync === "saving") savings++;
        if (s.sync === "offline") store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // Act: 予約を順に発火する（止まらなければ 50 回で打ち切る）
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 3 回試した後の offline の通知のエコーでは dirty にせず、予約もしない
    expect(b.timers).toEqual([]);
    expect(savings).toBe(3);
    expect(store.current.sync).toBe("offline");
    expect(b.puts).toEqual([]);
    // Act: 内容の違う編集をする（書き込みはまだ失敗する）
    store.setDraft(["later"]);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 利用者の編集では数え直し、また 3 回試して止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(6);
    expect(store.current).toMatchObject({ json: ["later"], sync: "offline" });
    // Act: 書けるようになってから復帰する（編集はしない）
    failMark = false;
    store.resume();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 印を書いてから送る
    expect(b.puts).toEqual([{ json: ["later"], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みが失敗し続けて offline で止まった後に、エディタが渡された内容をその場で書き換えて返した編集は、エコーとみなさずに保存する", async () => {
    // Arrange: 印の付いた下書きの書き込みを失敗させ続け、offline の通知の中のエコー（作り直した今の内容）で回数を使い切って止める。
    // エディタは onChange で渡された内容（state.json）のオブジェクトを持ち続ける
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    const editor: { doc: unknown } = { doc: null };
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        editor.doc = s.json;
        if (s.sync === "saving") savings++;
        if (s.sync === "offline") store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    expect(savings).toBe(3);
    expect(store.current.sync).toBe("offline");
    // Act: 書けるようになってから、エディタが持っている内容をその場で書き換え、同じオブジェクトを返す
    failMark = false;
    const doc = editor.doc;
    if (!Array.isArray(doc)) throw new Error("the editor holds no array");
    const blocks: unknown[] = doc;
    blocks.push("typed");
    store.setDraft(blocks);
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 内容の違う編集として数え直し、印を書いてから送る
    expect(b.puts).toEqual([{ json: ["first", "typed"], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it.each([
    ["resume() の保存", "resume"],
    ["下書きの書き直しと、その成功で再開した保存", "retry"],
    ["dispose() の戻り値", "dispose"],
  ] as const)("offline で止まった後に、エディタがその場で書き換えてから取り消した編集は、エコーとして何も知らせず、%sにも残らない", async (_name, via) => {
    // Arrange: 印の書き込みが失敗し続けて offline で止まる。エディタは onChange で渡された内容（state.json）のオブジェクトを持ち続ける
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    const editor: { doc: unknown } = { doc: null };
    let store: NotesStore | null = null;
    let notified = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        notified++;
        editor.doc = s.json;
        if (s.sync === "offline") store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // 保存が止まるまで。下書きの書き直しの予約（scheduleHeldRetry）は残す
    for (let i = 0; i < 50 && store.current.sync !== "offline"; i++) await b.fire();
    expect(store.current.sync).toBe("offline");
    // Act: 持っている内容をその場で書き換え、取り消した内容は作り直したオブジェクトで返す（渡した時点と同じ内容）
    const doc = editor.doc;
    if (!Array.isArray(doc)) throw new Error("the editor holds no array");
    const blocks: unknown[] = doc;
    blocks.push("undone");
    const before = notified;
    store.setDraft(["first"]);
    // Assert: 知らせず、予約も増やさない（エコーの再帰を止める契約はそのまま）。今の内容は取り消した後のもの
    expect(notified).toBe(before);
    expect(store.current).toMatchObject({ json: ["first"], sync: "offline" });
    // Act / Assert: 取り消した編集は、後の保存・書き直し・引き継ぎのどれにも出ない
    if (via === "dispose") {
      expect(await store.dispose()).toMatchObject({ json: ["first"], saved: false, creatingNotes: true });
      return;
    }
    failMark = false;
    const written: unknown[] = [];
    const set = b.drafts.set.bind(b.drafts);
    b.drafts.set = (k, v) => {
      if (k === "notes:m") written.push(typeof v === "object" && v !== null && "json" in v ? v.json : v);
      return set(k, v);
    };
    if (via === "resume") store.resume();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(written.length).toBeGreaterThan(0);
    for (const json of written) expect(json).toEqual(["first"]);
    expect(store.current).toMatchObject({ json: ["first"], revision: 1, sync: "saved" });
    await store.dispose();
  });

  /** エディタの代わり：onChange で渡された内容（state.json）のオブジェクトを持ち、その場で書き換える */
  function inPlaceEditor() {
    const held: { doc: unknown } = { doc: null };
    return {
      held,
      type(text: string): void {
        if (!Array.isArray(held.doc)) throw new Error("the editor holds no array");
        const blocks: unknown[] = held.doc;
        blocks.push(text);
      },
    };
  }

  /** drafts.set を、止めている間は書き込まずに待たせる（本番の IdbDraftStore も、読んで判定してから後のコールバックで書く） */
  function gatedDrafts(b: ReturnType<typeof build>) {
    const written: unknown[] = [];
    let gate: Promise<void> | null = null;
    let release: () => void = () => undefined;
    const drafts: NotesStoreDeps["drafts"] = {
      ...b.deps.drafts,
      set: async (k, v, guard) => {
        if (gate !== null) await gate;
        written.push(structuredClone(typeof v === "object" && v !== null && "json" in v ? v.json : v));
        return b.deps.drafts.set(k, structuredClone(v), guard);
      },
    };
    return {
      drafts,
      written,
      hold: () => { gate = new Promise<void>((r) => (release = r)); },
      release: () => { gate = null; release(); },
    };
  }

  it("鎖に並んだ下書きと書き込み中の下書きは、エディタが渡された内容をその場で書き換えても変わらない", async () => {
    // Arrange: 1 件目の書き込みを止め、2 件目を後ろに並べる
    const b = build();
    const gated = gatedDrafts(b);
    const editor = inPlaceEditor();
    const store = new NotesStore({ ...b.deps, drafts: gated.drafts, onChange: (s) => { editor.held.doc = s.json; } }, "m");
    await store.load();
    gated.hold();
    store.setDraft(["a"]);
    editor.type("typing-1");                               // 書き込み中
    store.setDraft(["ab"]);
    editor.type("typing-2");                               // 並んでいる間
    // Act
    gated.release();
    await store.dispose();
    // Assert: 書くのは受け付けた編集の内容だけ
    expect(gated.written).toEqual([["a"], ["ab"]]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["ab"], saved: false });
  });

  it("offline で止まった後の書き直しの書き込み中に、その場で書き換えてから取り消した編集は、下書きにもサーバーにも残らない", async () => {
    // Arrange: 印の書き込みが失敗し続けて offline で止まる（書き直しの予約が残る）
    const b = build();
    const gated = gatedDrafts(b);
    const editor = inPlaceEditor();
    let failMark = true;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...gated.drafts,
        set: async (k, v, guard) => {
          if (failMark && typeof v === "object" && v !== null && "creatingNotes" in v) throw new Error("idb down");
          return gated.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        editor.held.doc = s.json;
        if (s.sync === "offline") store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    for (let i = 0; i < 50 && store.current.sync !== "offline"; i++) await b.fire();
    failMark = false;
    gated.written.length = 0;
    // Act: 書き直しの書き込みが終わる前に、書き換えて取り消す（取り消した内容は作り直したオブジェクトで返す）
    gated.hold();
    await b.fire();
    editor.type("undone");
    store.setDraft(["first"]);
    gated.release();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert
    expect(gated.written.length).toBeGreaterThan(0);
    for (const json of gated.written) expect(json).toEqual(["first"]);
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(store.current).toMatchObject({ json: ["first"], sync: "saved" });
    await store.dispose();
  });

  it("保存は受け付けた編集の内容を送り、送っていない書き換えを保存済みとして控えない", async () => {
    // Arrange: 送る前の印の書き込みを止める
    const b = build();
    const gated = gatedDrafts(b);
    const editor = inPlaceEditor();
    const puts: unknown[] = [];
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: gated.drafts,
      onChange: (s) => { editor.held.doc = s.json; },
      putNotes: async (m, json, rev, applied) => {
        puts.push(structuredClone(json));
        editor.type("typing-2");                           // 送信中
        return b.deps.putNotes(m, json, rev, applied);
      },
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    for (let i = 0; i < 3; i++) await Promise.resolve();
    gated.hold();
    b.timers.shift()?.fn();
    editor.type("typing-1");                               // 印の書き込み中
    // Act
    gated.release();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: エディタがまだ返していない書き換えは、送らず、控えにも入れない
    expect(puts).toEqual([["a"]]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["a"], revision: 1, saved: true });
    await store.dispose();
  });

  it("引き継ぐ内容（dispose() の戻り値と load(carry)）は、エディタが渡された内容をその場で書き換えても変わらない", async () => {
    // Arrange: 下書きの書き込みを待つ dispose() の間に編集が入る
    const b = build();
    const gated = gatedDrafts(b);
    const editor = inPlaceEditor();
    const first = new NotesStore({ ...b.deps, drafts: gated.drafts, onChange: (s) => { editor.held.doc = s.json; } }, "m");
    await first.load();
    gated.hold();
    first.setDraft(["a"]);
    const disposing = first.dispose();
    first.setDraft(["ab"]);
    editor.type("typing-1");
    gated.release();
    // Act
    const carry = await disposing;
    // Assert
    expect(carry).toMatchObject({ json: ["ab"], saved: false });
    // Arrange: 引き継いだ内容を書けないまま開く
    const failing: NotesStoreDeps["drafts"] = { ...b.deps.drafts, set: async () => { throw new Error("idb down"); } };
    const second = new NotesStore({ ...b.deps, drafts: failing, onChange: (s) => { editor.held.doc = s.json; } }, "m");
    await second.load(carry);
    expect(second.current.json).toEqual(["ab"]);
    // Act
    editor.type("typing-2");
    // Assert: まだ書けていない引き継ぎの内容も変わらない
    expect(await second.dispose()).toMatchObject({ json: ["ab"], saved: false });
  });

  it("印の書き込みを待つ間に入った内容の違う編集は、その前に始めた書き込みの失敗を数えず、エコーが予約し直す保存を自分の分として MARK_WRITE_ATTEMPTS 回試す", async () => {
    // Arrange: 最初の印の書き込みを止めておき、印の付いた書き込みはどれも失敗させる。saving の通知の中でエディタが今の内容を返す（エコー。数え直さない）
    const b = build();
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let releaseFirst: () => void = () => undefined;
    const firstGate = new Promise<void>((r) => (releaseFirst = r));
    let gated = false;
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (!isMarked(v)) return b.deps.drafts.set(k, v, guard);
          if (!gated) {
            gated = true;
            await firstGate;
          }
          throw new Error("idb down");
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync !== "saving") return;
        savings++;
        store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → 印の書き込み（止めたまま）
    expect(savings).toBe(1);
    // Act: 書き込みを待つ間に内容の違う編集をしてから、止めた書き込みを失敗させる
    store.setDraft(["later"]);
    releaseFirst();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 前の書き込みの失敗は後の編集の回数を使わない。後の編集の分として 3 回試してから止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(1 + 3);
    expect(store.current).toMatchObject({ json: ["later"], sync: "offline" });
    expect(b.puts).toEqual([]);
    await store.dispose();
  });

  it("エディタのエコーが無くても、印の書き込みを待つ間に入った内容の違う編集は、その前に始めた書き込みの失敗を数えず、onError の中の編集が予約し直す保存を自分の分として MARK_WRITE_ATTEMPTS 回試す", async () => {
    // Arrange: 最初の印の書き込みを止めておき、印の付いた書き込みはどれも失敗させる。エコーは返さず、失敗を知らせる onError の中で毎回編集する（数え直さない）
    const b = build();
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let releaseFirst: () => void = () => undefined;
    const firstGate = new Promise<void>((r) => (releaseFirst = r));
    let gated = false;
    let store: NotesStore | null = null;
    let savings = 0;
    let reported = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (!isMarked(v)) return b.deps.drafts.set(k, v, guard);
          if (!gated) {
            gated = true;
            await firstGate;
          }
          throw new Error("idb down");
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync === "saving") savings++;
      },
      onError: () => {
        reported++;
        store?.setDraft([`retry-${reported}`]);
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → 印の書き込み（止めたまま）
    expect(savings).toBe(1);
    // Act: 書き込みを待つ間に onError の外で内容の違う編集をしてから、止めた書き込みを失敗させる
    store.setDraft(["later"]);
    releaseFirst();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 前の書き込みの失敗は後の編集の回数を使わない（数えると 1 + 2 回で止まる）。後の編集の分として 3 回試してから止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(1 + 3);
    expect(store.current.sync).toBe("offline");
    expect(b.puts).toEqual([]);
    await store.dispose();
  });

  it("印の書き込みを待つ間に入った内容の違う編集は、前の書き込みの失敗では止まらずに自分の印の書き込みを試し、その後に予約し直す編集が無ければ 1 回の失敗で offline にし、下書きの書き直しも失敗し続ければ resume() を待つ", async () => {
    // Arrange: 最初の印の書き込みを止めておき、印の付いた書き込みを失敗させる。エコーも onError の中の編集も無い
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let releaseFirst: () => void = () => undefined;
    const firstGate = new Promise<void>((r) => (releaseFirst = r));
    let gated = false;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (!failMark || !isMarked(v)) return b.deps.drafts.set(k, v, guard);
          if (!gated) {
            gated = true;
            await firstGate;
          }
          throw new Error("idb down");
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync === "saving") savings++;
      },
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → 印の書き込み（止めたまま）
    // Act: 書き込みを待つ間に内容の違う編集をしてから、止めた書き込みを失敗させる
    store.setDraft(["later"]);
    releaseFirst();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 後の編集の印の書き込みを 1 回試し、待つ間に編集が無いので（最初の失敗と同じく）送らずに offline で止まる
    expect(b.timers).toEqual([]);
    expect(savings).toBe(1 + 1);
    expect(store.current).toMatchObject({ json: ["later"], sync: "offline" });
    expect(b.puts).toEqual([]);
    // Act: 書けるようになってから復帰する
    failMark = false;
    store.resume();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 印を書いてから後の編集を送る
    expect(b.puts).toEqual([{ json: ["later"], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みの失敗で offline になっても、下書きの書き直しが成功したら、編集も resume() も待たずに印を書いてから送る", async () => {
    // Arrange: 印の付いた下書きの書き込みだけを失敗させる。エコーも onError の中の編集も無い。送った時点の下書きを控える
    const b = build();
    let failMark = true;
    let markedAtSend: unknown = undefined;
    const errors: Error[] = [];
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        markedAtSend = isMarked(b.drafts.get("notes:m"));
        return b.deps.putNotes(...args);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onError: (e) => errors.push(e),
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → 印の書き込みが失敗する
    expect(store.current.sync).toBe("offline");
    expect(b.timers).toHaveLength(1);                    // 残るのは下書きの書き直しの予約だけ
    // Act: 1 回目の書き直しはまだ失敗し、2 回目で書ける
    await b.fire();
    expect(store.current.sync).toBe("offline");
    failMark = false;
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 失敗の通知は最初の 1 回だけで、印を書いてから 1 回だけ送る
    expect(errors.map((e) => e.message)).toEqual(["idb down"]);
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(markedAtSend).toBe(true);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("印の書き込みの回数が尽きて offline で止まった後も、下書きの書き直しが成功したら、また印を書いてから送る", async () => {
    // Arrange: saving の通知の中のエコーが保存を予約し直し、MARK_WRITE_ATTEMPTS（3）回失敗して止まる
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync !== "saving" || !failMark) return;
        savings++;
        store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    for (let i = 0; i < 50 && store.current.sync !== "offline"; i++) await b.fire();
    expect(savings).toBe(3);
    expect(b.puts).toEqual([]);
    // Act: 書けるようになった後、残っている書き直しの予約を発火する（編集も resume() もしない）
    failMark = false;
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("回数が尽きた後の保存の予約より先に下書きの書き直しが成功しても、その保存を offline で止めずに、印を書いてから送る", async () => {
    // Arrange: 保存の予約（b.timers）と書き直しの予約（retries）を ms で見分け、書き直しを先に発火できるようにする（debounce が書き直しの待ち時間より長いとき）
    const b = build();
    let failMark = true;
    const isMarked = (v: unknown): boolean => typeof v === "object" && v !== null && "creatingNotes" in v;
    const retries: Array<{ fn: () => void; id: object }> = [];
    let store: NotesStore | null = null;
    let savings = 0;
    const deps: NotesStoreDeps = {
      ...b.deps,
      debounceMs: 7,
      setTimer: (fn, ms) => {
        if (ms === 7) return b.deps.setTimer(fn, ms);
        const id = {};
        retries.push({ fn, id });
        return id;
      },
      clearTimer: (h) => {
        const i = retries.findIndex((r) => r.id === h);
        if (i >= 0) retries.splice(i, 1);
        else b.deps.clearTimer(h);
      },
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failMark && isMarked(v)) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync !== "saving" || !failMark) return;
        savings++;
        store?.setDraft(structuredClone(s.json));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["first"]);
    // MARK_WRITE_ATTEMPTS（3）回目の失敗の直後。エコーが保存を予約し直していて、sync はまだ dirty
    for (let i = 0; i < 50 && savings < 3; i++) await b.fire();
    expect(store.current.sync).toBe("dirty");
    expect(b.timers).toHaveLength(1);
    expect(retries).toHaveLength(1);
    // Act: 書けるようになった後、書き直し → 保存の順に発火する（編集も resume() もしない）
    failMark = false;
    retries.shift()?.fn();
    for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0));
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert
    expect(retries).toEqual([]);
    expect(b.puts).toEqual([{ json: ["first"], revision: 0 }]);
    expect(store.current).toMatchObject({ revision: 1, sync: "saved" });
    await store.dispose();
  });

  it("PUT が届かずに offline になった保存は、下書きの書き直しが成功しても送り直さず、resume() を待つ", async () => {
    // Arrange: 作成済みのノート（印の要らない保存）。編集の下書きの書き込みを失敗させ、サーバーにも届かない
    const b = build({ serverRevision: 1 });
    let failDraft = true;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts,
        set: async (k, v, guard) => {
          if (failDraft) throw new Error("idb down");
          return b.deps.drafts.set(k, v, guard);
        },
      },
    };
    const store = new NotesStore(deps, "m");
    await store.load();
    b.setOffline(true);
    store.setDraft(["edit"]);
    await b.fire();                                      // debounce → PUT が届かない
    expect(store.current.sync).toBe("offline");
    // Act: 書けるようになった後、書き直しの予約を発火する
    failDraft = false;
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert: 下書きは IndexedDB に残り、PUT は増えない（サーバーの復帰を待つ）
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["edit"], saved: false });
    expect(b.puts).toHaveLength(1);
    expect(store.current.sync).toBe("offline");
    // Act: サーバーが復帰する
    b.setOffline(false);
    store.resume();
    for (let i = 0; i < 50 && b.timers.length > 0; i++) await b.fire();
    // Assert
    expect(b.puts).toHaveLength(2);
    expect(store.current).toMatchObject({ revision: 2, sync: "saved" });
    await store.dispose();
  });

  it("保存中に要約の版だけを変えた編集（内容は null のまま）は、PUT の後も未送信として残し、控えを saved にしない", async () => {
    // Arrange: サーバーのノートを空にする PUT を応答前で止める
    const b = build({ serverRevision: 1 });
    let releasePut: () => void = () => undefined;
    const putGate = new Promise<void>((r) => (releasePut = r));
    const store = new NotesStore({ ...b.deps, putNotes: async (...args) => { await putGate; return b.deps.putNotes(...args); } }, "m");
    await store.load();
    store.setDraft(null);
    b.timers.shift()?.fn();                              // debounce → PUT（止めたまま）
    await Promise.resolve();
    // Act: 送信中に要約の版だけを変える（null は structuredClone しても同じ値なので、参照の比較では見分けられない）
    store.setDraft(null, 7);
    releasePut();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 版 7 はサーバーに送っていない
    expect(store.current).toMatchObject({ json: null, lastAppliedSummaryVersion: 7, revision: 2, sync: "dirty" });
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, lastAppliedSummaryVersion: 7, saved: false });
    await store.dispose();
  });

  it("採用した旧ビルドの下書きと識別（revision・時刻）が同じでも、内容の違う旧ビルドの下書きは上書きする前に退避先へ移す", async () => {
    // Arrange: writer・writeId の無い旧ビルドの下書きを採用する
    const b = build();
    const legacy = { json: ["legacy-a"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1 };
    b.drafts.set("notes:m", legacy);
    await b.store.load();
    expect(b.store.current.json).toEqual(["legacy-a"]);
    // Act: 旧ビルドの別タブが同じ revision・同じ時刻で別の内容を書き、その後にこのタブが編集する
    const other = { json: ["legacy-b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1 };
    b.drafts.set("notes:m", other);
    b.store.setDraft(["mine"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 採用した下書きと取り違えず、別タブの内容を退避先に残す
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["mine"] });
    expect(b.drafts.get("notes:m:held")).toEqual({ legacy: other });
    await b.store.dispose();
  });

  it("最初のノートを作る PUT が届いたか分からないまま、後の保存が 4xx で断られても、空にした編集を確かめずに置き換えない", async () => {
    // Arrange: 最初の PUT はタイムアウトし、次の PUT は 400 で断られる（どちらもサーバーにノートがあるかを確かめていない）
    const b = build();
    let puts = 0;
    const store = new NotesStore({
      ...b.deps,
      putNotes: async () => {
        puts += 1;
        return puts === 1
          ? { ok: false, status: 0, code: "TIMEOUT", message: "timeout" }
          : { ok: false, status: 400, code: "VALIDATION_ERROR", message: "bad request" };
      },
    }, "m");
    const fromB = { json: ["b"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 5, writer: "tab-B", writeId: "tab-B:1", saved: false };
    b.drafts.set("notes:m:held", { "tab-B": fromB });
    await store.load();
    store.setDraft(["first"]);
    await b.fire();                                      // debounce → PUT（タイムアウト）
    store.setDraft(["second"]);
    await b.fire();                                      // debounce → PUT（400）
    expect(puts).toBe(2);
    // Act
    store.setDraft(null);
    await new Promise((r) => setTimeout(r, 0));
    const refused = await store.importHeldDraft({ tabId: "tab-B", draft: fromB });
    // Assert: 4xx はサーバーにノートがあるかを教えない。最初の PUT が ["first"] を置いたかもしれないので断る
    expect(refused).toBe("unsent");
    expect(store.current.json).toBeNull();
    expect(b.drafts.get("notes:m")).toMatchObject({ json: null, creatingNotes: true });
    await store.dispose();
  });

  it("保存中（saving）の onChange の中で dispose() を呼んでも、送信中の PUT の完了を待ってから返る", async () => {
    // Arrange: PUT を応答前で止める。saving の通知の中で作り直しを始める
    const b = build();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((r) => (release = r));
    const order: string[] = [];
    let store: NotesStore | null = null;
    let disposing: Promise<unknown> | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      putNotes: async (...args) => {
        await gate;
        order.push("put");
        return b.deps.putNotes(...args);
      },
      onChange: (s) => {
        b.deps.onChange(s);
        if (s.sync === "saving" && disposing === null && store !== null) disposing = store.dispose().then(() => order.push("disposed"));
      },
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    // Act
    await b.fire();
    const beforeRelease = [...order];
    release();
    await disposing;
    const next = new NotesStore(deps, "m");
    await next.load();
    // Assert: dispose() は PUT の完了の後に返り、作り直したインスタンスは保存済みの revision を読む
    expect(disposing).not.toBeNull();
    expect(beforeRelease).toEqual([]);
    expect(order).toEqual(["put", "disposed"]);
    expect(next.current).toMatchObject({ json: ["a"], revision: 1, sync: "saved" });
  });

  it("上書きで退避先へ移すのは別タブの未送信の下書きだけ。保存済みの控えと、同じタブの後の退避分は残す", async () => {
    // Arrange: 別タブの保存済みの控え。tab-C は下書きのキーに書けずに後から退避した新しい内容を持つ
    const b = build({ serverRevision: 1 });
    const newerHeld = { json: ["c newer"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 8, writer: "tab-C", writeId: "tab-C:2", saved: false };
    await b.drafts.set("notes:m", { json: ["server"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 4, writer: "tab-B", saved: true });
    await b.drafts.set("notes:m:held", { "tab-C": newerHeld });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    // Act: 控えを上書きし、続けて tab-C の古い下書きを上書きする（書き込みの鎖が空くまで待ってから次を書く）
    store.setDraft(["mine"]);
    await new Promise((r) => setTimeout(r, 0));
    const heldAfterSaved = b.drafts.get("notes:m:held");
    await b.drafts.set("notes:m", { json: ["c older"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false });
    store.setDraft(["mine2"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert
    expect(heldAfterSaved).toEqual({ "tab-C": newerHeld });
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-C": newerHeld });
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["mine2"], writer: "tab-A" });
  });

  it("同じタブの下書きの前後は writeId の通し番号で決め、時計が巻き戻って savedAt が逆転しても後の書き込みを捨てない", async () => {
    // Arrange: tab-C の退避分（1 回目の書き込み）。その後 tab-C の時計が戻り、2 回目の書き込みの savedAt が小さい（内容は同じ）
    const b = build({ serverRevision: 1 });
    const earlier = { json: ["c"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 8, writer: "tab-C", writeId: "tab-C:1", saved: false };
    const later = { json: ["c"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:2", saved: false };
    await b.drafts.set("notes:m:held", { "tab-C": earlier });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    await b.drafts.set("notes:m", later);
    // Act: このタブの編集が tab-C の 2 回目の下書きを上書きする
    store.setDraft(["mine"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: 後の書き込み（通し番号が大きい方）が退避先に残る
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-C": later });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-C", draft: later }]);
  });

  it("同じタブの後の書き込みでも内容が前の退避分と違えば、前の退避分を上書きせずに別の項目へ移して両方を残す", async () => {
    // Arrange: tab-C の退避分と、通し番号が後で内容の違う tab-C の下書き（作り直したインスタンスが前の内容を採用せずに書いた）
    const b = build({ serverRevision: 1 });
    const earlier = { json: ["c 1"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", writeId: "tab-C:1", saved: false };
    const later = { json: ["c 2"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 8, writer: "tab-C", writeId: "tab-C:2", saved: false };
    await b.drafts.set("notes:m:held", { "tab-C": earlier });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    await b.drafts.set("notes:m", later);
    // Act
    store.setDraft(["mine"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: どちらも退避先と一覧に残る
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-C": earlier, "tab-C:1": later });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-C", draft: earlier }, { tabId: "tab-C:1", draft: later }]);
  });

  it("同じタブの下書きでも writeId が無く前後が分からなければ、時刻で比べずに別の項目へ移して両方を残す", async () => {
    // Arrange: writeId の無い tab-C の退避分と、同じく writeId の無い tab-C の下書き（時刻は退避分より古い）
    const b = build({ serverRevision: 1 });
    const heldC = { json: ["c held"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 8, writer: "tab-C", saved: false };
    const storedC = { json: ["c stored"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 6, writer: "tab-C", saved: false };
    await b.drafts.set("notes:m:held", { "tab-C": heldC });
    const store = new NotesStore(b.deps, "m");
    await store.load();
    await b.drafts.set("notes:m", storedC);
    // Act
    store.setDraft(["mine"]);
    await new Promise((r) => setTimeout(r, 0));
    // Assert: どちらも退避先と一覧に残る
    expect(b.drafts.get("notes:m:held")).toEqual({ "tab-C": heldC, "tab-C:1": storedC });
    expect(store.current.heldDrafts).toEqual([{ tabId: "tab-C", draft: heldC }, { tabId: "tab-C:1", draft: storedC }]);
  });

  it("load(carry) は同じ revision で前に書かれた自分の古い下書きなら上書きする", async () => {
    // Arrange: 前のインスタンスが書けた古い編集（savedAt 1）と、書けなかった最新の編集（carry、savedAt 2）
    const b = build();
    await b.drafts.set("notes:m", { json: ["a"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 1, saved: false });
    const carry = { json: ["ab"], revision: 0, lastAppliedSummaryVersion: null, savedAt: 2, saved: false };
    const store = new NotesStore(b.deps, "m");
    // Act
    await store.load(carry);
    // Assert
    expect(b.drafts.get("notes:m")).toEqual(carry);
    expect(await store.dispose()).toBeNull();
  });

  it("dispose が戻り値を返した後の acceptServer は控えを書かず、onError に知らせる", async () => {
    // Arrange: conflict の状態で作り直しを終える
    const errors: Error[] = [];
    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    const store = new NotesStore({ ...c.deps, onError: (e) => errors.push(e) }, "m");
    await store.load();
    await store.dispose();
    // Act
    store.acceptServer();
    await Promise.resolve();
    // Assert: 新しいインスタンスが読む下書きを古いインスタンスが上書きしない
    expect(c.drafts.get("notes:m")).toMatchObject({ json: ["draft"], revision: 1 });
    expect(store.current.sync).toBe("conflict");
    expect(errors.map((e) => e.message)).toEqual(["NotesStore is disposed; the server version was not accepted"]);
  });

  it("dispose の待機中に編集した後でサーバー版を採用したら、捨てた編集を引き継がず、dispose は null を返す", async () => {
    // Arrange: conflict の状態で、下書きの書き込みを止めたまま作り直しを始める
    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    let releaseSet: () => void = () => undefined;
    const setGate = new Promise<void>((r) => (releaseSet = r));
    const store = new NotesStore({ ...c.deps, drafts: { ...c.deps.drafts, get: c.deps.drafts.get, set: async (k, v) => { await setGate; await c.deps.drafts.set(k, v); } } }, "m");
    await store.load();
    store.setDraft(["mine"]);
    const disposing = store.dispose();
    // Act: 待機中に編集し、その後でサーバー版を採用する
    store.setDraft(["mine2"]);
    store.acceptServer();
    releaseSet();
    const carry = await disposing;
    // Assert: サーバー版を未保存として引き継がない（新しいインスタンスが送り直さない）
    expect(carry).toBeNull();
    expect(c.drafts.get("notes:m")).toMatchObject({ json: ["server"], revision: 3, saved: true });
  });

  it("dispose の待機中にサーバー版を採用した後の編集は、サーバーの版の上の未保存として引き継ぐ", async () => {
    // Arrange: 上と同じく、下書きの書き込みを止めたまま作り直しを始め、待機中にサーバー版を採用する
    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    let releaseSet: () => void = () => undefined;
    const setGate = new Promise<void>((r) => (releaseSet = r));
    const store = new NotesStore({ ...c.deps, drafts: { ...c.deps.drafts, get: c.deps.drafts.get, set: async (k, v) => { await setGate; await c.deps.drafts.set(k, v); } } }, "m");
    await store.load();
    store.setDraft(["mine"]);
    const disposing = store.dispose();
    store.setDraft(["mine2"]);
    store.acceptServer();
    // Act: 採用の後に編集する
    store.setDraft(["mine3"]);
    releaseSet();
    const carry = await disposing;
    // Assert: 採用で捨てたのは採用前の編集だけ
    expect(carry).toMatchObject({ json: ["mine3"], revision: 3, saved: false });
  });

  it("保存完了の通知の中で入った編集は、送っていないので控えに saved: true で書かない", async () => {
    // Arrange: PUT の成功（revision 1・saved）の通知の中で、エディタが続けて編集する
    const b = build();
    let edited = false;
    const store: NotesStore = new NotesStore({ ...b.deps, onChange: (s) => {
      if (edited || s.sync !== "saved" || s.revision !== 1) return;
      edited = true;
      store.setDraft(["ab"]);
    } }, "m");
    await store.load();
    store.setDraft(["a"]);
    // Act
    await b.fire();
    // Assert: 送ったのは ["a"] だけ。控えは未送信の ["ab"] を saved: false で持つ（再読み込みで送り直す）
    expect(b.puts).toEqual([{ json: ["a"], revision: 0 }]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["ab"], revision: 1, saved: false });
  });

  it("サーバー版の採用の通知の中で入った編集は、採用した版の控えに上書きされない", async () => {
    // Arrange: conflict の状態で、採用の通知の中でエディタが編集する
    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    let accepting = false;
    const store: NotesStore = new NotesStore({ ...c.deps, onChange: () => {
      if (!accepting) return;
      accepting = false;
      store.setDraft(["mine"]);
    } }, "m");
    await store.load();
    // Act
    accepting = true;
    store.acceptServer();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert: 後の編集の書き込みが採用した版の書き込みの後に並ぶ
    expect(c.drafts.get("notes:m")).toMatchObject({ json: ["mine"], revision: 3, saved: false });
  });

  it("dispose の待機中、採用した版の控えの書き込みが同期的に投げ、onError の中で入った編集は未保存として引き継ぐ", async () => {
    // Arrange: 保存の PUT が 409 になり、dispose() はその保存（inflight）を待っている。書き込みの鎖は空なので、
    // 採用した版の控えは acceptServer の中で同期的に書き始め、drafts.set がその場で投げる
    const b = build();
    let throwNext = false;
    let acceptOnConflict = false;
    let disposing: Promise<Draft | null> | null = null;
    const store: NotesStore = new NotesStore({
      ...b.deps,
      drafts: {
        ...b.deps.drafts, get: b.deps.drafts.get,
        set: (k, v) => {
          if (!throwNext) return b.deps.drafts.set(k, v);
          throwNext = false;
          throw new Error("quota exceeded");
        },
      },
      onError: () => store.setDraft(["mine"]),
      onChange: (s) => {
        if (!acceptOnConflict || s.sync !== "conflict" || disposing === null) return;
        acceptOnConflict = false;                       // 1 回だけ（入れ子の setDraft も conflict を知らせる）
        throwNext = true;
        store.acceptServer();
      },
    }, "m");
    await store.load();
    store.setDraft(["a"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));   // 編集の下書きの書き込みを終える
    b.bumpServer();                                     // 別タブが先に保存した（revision 1）
    acceptOnConflict = true;
    b.timers.shift()?.fn();                             // PUT → 409 → getNotes の途中
    // Act
    disposing = store.dispose();
    const carry = await disposing;
    // Assert: onError の中の編集は、採用したサーバーの版（revision 1）の上の未保存として引き継ぐ
    expect(carry).toMatchObject({ json: ["mine"], revision: 1, saved: false });
  });

  it("dispose の待機中、サーバー版の採用の通知の中で入った編集は、未保存として引き継ぐ", async () => {
    // Arrange: 下書きの書き込みを止めたまま作り直しを始める
    const c = build({ serverRevision: 3 });
    await c.drafts.set("notes:m", { json: ["draft"], revision: 1, lastAppliedSummaryVersion: null, savedAt: 1 });
    let releaseSet: () => void = () => undefined;
    const setGate = new Promise<void>((r) => (releaseSet = r));
    let accepting = false;
    const store: NotesStore = new NotesStore({
      ...c.deps,
      drafts: { ...c.deps.drafts, get: c.deps.drafts.get, set: async (k, v) => { await setGate; await c.deps.drafts.set(k, v); } },
      onChange: () => {
        if (!accepting) return;
        accepting = false;
        store.setDraft(["mine"]);
      },
    }, "m");
    await store.load();
    store.setDraft(["before"]);
    const disposing = store.dispose();
    // Act: 待機中に採用し、その通知の中で編集が入る
    accepting = true;
    store.acceptServer();
    releaseSet();
    const carry = await disposing;
    // Assert: 採用の後の編集なので、採用でフラグを下ろしても引き継ぎは消えない
    expect(carry).toMatchObject({ json: ["mine"], revision: 3, saved: false });
  });

  it("下書きの書き込みが同期的に投げ、onError の中で編集が入っても、書き込みを 1 本ずつ流し、dispose は入れ子の書き込みまで待つ", async () => {
    // Arrange: 最初の書き込みは同期的に投げ、onError の中で次の編集が入る。次の書き込みは止めておく
    const b = build();
    let releaseSet: () => void = () => undefined;
    const setGate = new Promise<void>((r) => (releaseSet = r));
    const writes: unknown[] = [];
    let calls = 0;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts, get: b.deps.drafts.get,
        set: (k, v) => {
          calls++;
          if (calls === 1) throw new Error("quota exceeded");
          writes.push((v as { json?: unknown }).json);
          return setGate.then(() => b.deps.drafts.set(k, v));
        },
      },
      onError: () => store?.setDraft(["nested"]),
    };
    store = new NotesStore(deps, "m");
    await store.load();
    // Act
    store.setDraft(["a"]);
    let settled = false;
    const disposing = store.dispose().then((carry) => {
      settled = true;
      return carry;
    });
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    const settledBeforeRelease = settled;
    releaseSet();
    const carry = await disposing;
    // Assert: 入れ子の書き込みが終わるまで dispose は返らず、書けた最新の編集が IndexedDB に残る
    expect(settledBeforeRelease).toBe(false);
    expect(writes).toEqual([["nested"]]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["nested"], saved: false });
    expect(carry).toBeNull();
  });

  it("下書きの書き込みが失敗し続けても、onError の中の編集で書き直しを繰り返さず、最新の編集を引き継ぎ、後の編集は書ける", async () => {
    // Arrange: 書き込みは失敗し続け、onError のたびにエディタが編集を入れる
    const b = build();
    let failing = true;
    let calls = 0;
    let edits = 0;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: {
        ...b.deps.drafts, get: b.deps.drafts.get,
        set: (k, v, g) => {
          calls++;
          return failing ? Promise.reject(new Error("quota exceeded")) : b.deps.drafts.set(k, v, g);
        },
      },
      onError: () => store?.setDraft([`e${++edits}`]),
    };
    store = new NotesStore(deps, "m");
    await store.load();
    // Act
    store.setDraft(["a"]);
    for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0));
    const callsWhileFailing = calls;
    failing = false;
    store.setDraft(["later"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    const written = b.drafts.get("notes:m");
    // Assert: 書き直しは onError の中の編集の 1 回まで。後の編集は書け、引き継ぐものは残らない
    expect(callsWhileFailing).toBe(2);
    expect(written).toMatchObject({ json: ["later"], saved: false });
    expect(await store.dispose()).toBeNull();
  });

  /**
   * 書き込みが失敗し続け、onError のたびに編集が入る NotesStore（editOnError が false なら onError の中で編集しない）。
   * 保存の予約と書き直しの予約を ms で見分ける
   */
  const buildHeldEdit = async (editOnError = true) => {
    const b = build();
    const state = { failing: true, calls: 0, errors: 0 };
    const retries: Array<{ fn: () => void; ms: number; id: object }> = [];
    let store: NotesStore | null = null;
    store = new NotesStore({
      ...b.deps,
      debounceMs: 7,
      setTimer: (fn, ms) => {
        if (ms === 7) return b.deps.setTimer(fn, ms);
        const id = {};
        retries.push({ fn, ms, id });
        return id;
      },
      clearTimer: (h) => {
        const i = retries.findIndex((r) => r.id === h);
        if (i >= 0) retries.splice(i, 1);
        else b.deps.clearTimer(h);
      },
      drafts: {
        ...b.deps.drafts,
        set: (k, v, g) => {
          state.calls++;
          return state.failing ? Promise.reject(new Error("quota exceeded")) : b.deps.drafts.set(k, v, g);
        },
      },
      onError: () => {
        state.errors++;
        if (editOnError) store?.setDraft([`e${state.errors}`], 3);
      },
    }, "m");
    await store.load();
    store.setDraft(["a"]);
    const settle = async () => {
      for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0));
    };
    await settle();
    const fireRetry = async () => {
      retries.shift()?.fn();
      await settle();
    };
    return { b, store, state, retries, fireRetry };
  };

  it("書かずに持った編集は、IndexedDB が直れば次の編集を待たずに書き直す", async () => {
    // Arrange
    const h = await buildHeldEdit();
    h.state.failing = false;
    // Act
    await h.fireRetry();
    // Assert: 最後に持った編集を要約の版ごと書き、onError は増えない。引き継ぐ内容も、残る予約も無い
    expect(h.b.drafts.get("notes:m")).toMatchObject({ json: ["e2"], lastAppliedSummaryVersion: 3, saved: false });
    expect(h.state.errors).toBe(2);
    expect(h.retries).toHaveLength(0);
    expect(await h.store.dispose()).toBeNull();
  });

  it("書かずに持った編集の書き直しは失敗が続いても上限の回数で止まり、onError を呼ばない", async () => {
    // Arrange
    const h = await buildHeldEdit();
    const callsBefore = h.state.calls;
    const delays: number[] = [];
    // Act: 上限が無ければ 20 回まで続く
    for (let i = 0; i < 20 && h.retries.length > 0; i++) {
      delays.push(h.retries[0]?.ms ?? 0);
      await h.fireRetry();
    }
    // Assert: 編集は引き継ぎ用に持ったまま
    expect(delays).toEqual([1_000, 5_000, 30_000]);
    expect(h.state.calls - callsBefore).toBe(3);
    expect(h.state.errors).toBe(2);
    expect(await h.store.dispose()).toMatchObject({ json: ["e2"], lastAppliedSummaryVersion: 3 });
  });

  it("onError の外の通常の編集の書き込みが失敗しても、次の編集を待たずに書き直し、書けたら引き継ぐものを残さない", async () => {
    // Arrange: 書き込みが一時的に失敗する。onError の中では編集しない
    const h = await buildHeldEdit(false);
    const scheduled = h.retries.map((r) => r.ms);
    h.state.failing = false;
    // Act
    await h.fireRetry();
    // Assert: 失敗した編集を書き、onError は最初の失敗の 1 回だけ
    expect(scheduled).toEqual([1_000]);
    expect(h.b.drafts.get("notes:m")).toMatchObject({ json: ["a"], saved: false });
    expect(h.state.errors).toBe(1);
    expect(h.retries).toHaveLength(0);
    expect(await h.store.dispose()).toBeNull();
  });

  it("通常の編集の書き込みの書き直しも、失敗が続けば上限の回数で止まり、編集は引き継ぎ用に持ったまま", async () => {
    // Arrange
    const h = await buildHeldEdit(false);
    const callsBefore = h.state.calls;
    const delays: number[] = [];
    // Act
    for (let i = 0; i < 20 && h.retries.length > 0; i++) {
      delays.push(h.retries[0]?.ms ?? 0);
      await h.fireRetry();
    }
    // Assert
    expect(delays).toEqual([1_000, 5_000, 30_000]);
    expect(h.state.calls - callsBefore).toBe(3);
    expect(h.state.errors).toBe(1);
    expect(await h.store.dispose()).toMatchObject({ json: ["a"] });
  });

  it("書き直しの前に次の編集が書けたら予約を消し、作り直したら書き直さない", async () => {
    // Arrange
    const edited = await buildHeldEdit();
    const disposed = await buildHeldEdit();
    const pending = disposed.retries[0];
    // Act
    edited.state.failing = false;
    edited.store.setDraft(["later"]);
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    const carry = await disposed.store.dispose();
    disposed.state.failing = false;
    pending?.fn();
    for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
    // Assert
    expect(edited.retries).toHaveLength(0);
    expect(edited.b.drafts.get("notes:m")).toMatchObject({ json: ["later"] });
    expect(pending).toBeDefined();
    expect(disposed.retries).toHaveLength(0);
    expect(carry).toMatchObject({ json: ["e2"] });
    expect(disposed.b.drafts.get("notes:m")).toBeUndefined();
  });

  it("下書きの書き込みが失敗し続けたまま作り直すと、onError の中の最新の編集を引き継ぐ", async () => {
    // Arrange
    const b = build();
    let edits = 0;
    let store: NotesStore | null = null;
    const deps: NotesStoreDeps = {
      ...b.deps,
      drafts: { ...b.deps.drafts, get: b.deps.drafts.get, set: () => Promise.reject(new Error("quota exceeded")) },
      onError: () => store?.setDraft([`e${++edits}`]),
    };
    store = new NotesStore(deps, "m");
    await store.load();
    store.setDraft(["a"]);
    for (let i = 0; i < 10; i++) await new Promise((r) => setTimeout(r, 0));
    // Act
    const carry = await store.dispose();
    // Assert: 書けなかった最新の編集（2 回目の失敗の onError の中の編集）を返す
    expect(edits).toBe(2);
    expect(carry).toMatchObject({ json: ["e2"], saved: false });
  });

  it("保存に成功した下書きは saved: true で控えられる", async () => {
    const b = build();
    await b.store.load();
    b.store.setDraft(["a"]);
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["a"], saved: false });
    await b.fire();
    expect(b.store.current.sync).toBe("saved");
    expect(b.drafts.get("notes:m")).toMatchObject({ json: ["a"], revision: 1, saved: true });
  });

  it("保存済みの控えはリロードで再送しない", async () => {
    const b = build({ serverRevision: 2 });
    await b.drafts.set("notes:m", { json: ["server"], revision: 2, lastAppliedSummaryVersion: null, savedAt: 1, saved: true });
    await b.store.load();
    expect(b.store.current.sync).toBe("saved");
    expect(b.timers).toHaveLength(0);      // 再送が予約されていない
    await b.fire();
    expect(b.puts).toHaveLength(0);
  });
});
```

```typescript
// test/idb-draft-store.test.ts
import "fake-indexeddb/auto";
import { IDBFactory } from "fake-indexeddb";
import { describe, expect, it } from "vitest";
import { IdbDraftStore } from "../src/notes/idb-draft-store";
import type { DraftGuard } from "../src/notes/notes-store";
import { SettingsStore, openDatabase } from "../src/storage/idb";

describe("IdbDraftStore", () => {
  it("Phase 1 の SettingsStore と同じレコードに読み書きする", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    // Act
    const written = await store.set("notes:m", { json: ["a"] });
    // Assert
    expect(written).toBe(true);
    expect(await new SettingsStore(db).get("notes:m")).toEqual({ json: ["a"] });
    expect(await store.get("notes:m")).toEqual({ json: ["a"] });
    expect(await store.get("missing")).toBeUndefined();
  });

  const guard = (keep: (stored: unknown) => boolean, holdIfKept = true, evict: DraftGuard["evict"] = () => null,
    relocateOwn: DraftGuard["relocateOwn"] = () => null): DraftGuard =>
    ({ keep, evict, relocateOwn, holdKey: "notes:m:held", holdId: "tab-A", holdIfKept });

  it("relocateOwn が返した項目へ、自分の項目の値を同じトランザクションで移してから置き換える・消す", async () => {
    // Arrange: 自分の項目に、別タブが移した下書きが入っている
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m:held", { "tab-A": { json: ["previous instance"] } });
    const seen: Array<[unknown, unknown]> = [];
    const relocate: DraftGuard["relocateOwn"] = (current, held) => { seen.push([current, { ...held }]); return "tab-A:unread"; };
    // Act: 書く（自分の項目を消す）
    const written = await store.set("notes:m", { json: ["a"] }, guard(() => false, true, () => null, relocate));
    // Assert: 消える前に移り、relocateOwn には自分の項目の値と退避先が渡る
    expect(written).toBe(true);
    expect(seen).toEqual([[{ json: ["previous instance"] }, { "tab-A": { json: ["previous instance"] } }]]);
    expect(await store.get("notes:m:held")).toEqual({ "tab-A:unread": { json: ["previous instance"] } });
  });

  it("keep が true なら書かずに false を返し、同じトランザクションで退避先に残す。書いたら退避先から消す", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m", { json: ["newer"] });
    await store.set("notes:m:held", { "tab-B": { json: ["b"] } });
    const seen: unknown[] = [];
    // Act
    const kept = await store.set("notes:m", { json: ["older"] }, guard((stored) => { seen.push(stored); return true; }));
    const heldAfterKeep = await store.get("notes:m:held");
    const overwritten = await store.set("notes:m", { json: ["latest"] }, guard(() => false));
    // Assert: 別のタブの退避分には触らない
    expect(kept).toBe(false);
    expect(seen).toEqual([{ json: ["newer"] }]);
    expect(heldAfterKeep).toEqual({ "tab-B": { json: ["b"] }, "tab-A": { json: ["older"] } });
    expect(overwritten).toBe(true);
    expect(await store.get("notes:m")).toEqual({ json: ["latest"] });
    expect(await store.get("notes:m:held")).toEqual({ "tab-B": { json: ["b"] } });
  });

  it("上書きするとき、evict が返した項目へ上書きされる値を同じトランザクションで移す", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m", { json: ["b unsent"] });
    await store.set("notes:m:held", { "tab-C": { json: ["c"] } });
    const seen: Array<[unknown, unknown]> = [];
    // Act
    const written = await store.set("notes:m", { json: ["a"] }, guard(() => false, true, (stored, held) => { seen.push([stored, { ...held }]); return "tab-B"; }));
    // Assert: evict には上書き前の値と退避先が渡る
    expect(written).toBe(true);
    expect(seen).toEqual([[{ json: ["b unsent"] }, { "tab-C": { json: ["c"] } }]]);
    expect(await store.get("notes:m")).toEqual({ json: ["a"] });
    expect(await store.get("notes:m:held")).toEqual({ "tab-C": { json: ["c"] }, "tab-B": { json: ["b unsent"] } });
  });

  it("consumeHeld は matches が true の項目だけを消し、他の項目と一致しない項目は残す", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m:held", { "tab-B": { json: ["b"] }, "tab-C": { json: ["c"] } });
    // Act
    const unchanged = await store.consumeHeld("notes:m:held", "tab-B", () => false);
    const missing = await store.consumeHeld("notes:m:held", "tab-X", () => true);
    const removed = await store.consumeHeld("notes:m:held", "tab-B", (current) => JSON.stringify(current) === JSON.stringify({ json: ["b"] }));
    // Assert
    expect([unchanged, missing, removed]).toEqual([false, false, true]);
    expect(await store.get("notes:m:held")).toEqual({ "tab-C": { json: ["c"] } });
  });

  it("restoreHeld は place が選んだ項目へ値を置き、他の項目は残す。place が投げれば何も書かずに reject する", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m:held", { "tab-B": { json: ["newer"] }, "tab-C": { json: ["c"] } });
    const seen: unknown[] = [];
    // Act
    const placed = await store.restoreHeld("notes:m:held", { json: ["b"] }, (held) => { seen.push({ ...held }); return "tab-B:1"; });
    const failed = store.restoreHeld("notes:m:held", { json: ["x"] }, () => { throw new Error("place failed"); });
    // Assert
    expect(placed).toBe("tab-B:1");
    expect(seen).toEqual([{ "tab-B": { json: ["newer"] }, "tab-C": { json: ["c"] } }]);
    await expect(failed).rejects.toThrow("place failed");
    expect(await store.get("notes:m:held")).toEqual({ "tab-B": { json: ["newer"] }, "tab-C": { json: ["c"] }, "tab-B:1": { json: ["b"] } });
  });

  it("holdIfKept が false なら、書かなかった内容を退避せず、前の退避分を消す", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m:held", { "tab-A": { json: ["unsent"] } });
    // Act
    const kept = await store.set("notes:m", { json: ["saved copy"] }, guard(() => true, false));
    // Assert
    expect(kept).toBe(false);
    expect(await store.get("notes:m")).toBeUndefined();
    expect(await store.get("notes:m:held")).toEqual({});
  });

  it("判定と書き込みの間に、別の接続（別タブ）の書き込みが入らない", async () => {
    // Arrange: 同じ DB を 2 つの接続で開く（タブ 2 つに相当）
    const factory = new IDBFactory();
    const tabA = new IdbDraftStore(await openDatabase(factory));
    const tabB = new IdbDraftStore(await openDatabase(factory));
    await tabA.set("notes:m", { revision: 1 });
    // Act: A の判定付き書き込みを先に作り、直後に B が書く。A の判定は B の書き込みより前の値を見る
    const seen: unknown[] = [];
    const a = tabA.set("notes:m", { revision: 2, from: "A" }, guard((stored) => { seen.push(stored); return false; }));
    const b = tabB.set("notes:m", { revision: 3, from: "B" });
    await Promise.all([a, b]);
    // Assert: A → B の順に 1 つずつ実行され、B の書き込みは A に上書きされない
    expect(seen).toEqual([{ revision: 1 }]);
    expect(await tabA.get("notes:m")).toEqual({ revision: 3, from: "B" });
  });

  it("keep が投げたら書かずに、その例外で reject する", async () => {
    // Arrange
    const db = await openDatabase(new IDBFactory());
    const store = new IdbDraftStore(db);
    await store.set("notes:m", { json: ["a"] });
    // Act
    const result = store.set("notes:m", { json: ["b"] }, guard(() => { throw new Error("bad keep"); }));
    // Assert
    await expect(result).rejects.toThrow("bad keep");
    expect(await store.get("notes:m")).toEqual({ json: ["a"] });
  });
});
```

## 12.6 UI 状態

```typescript
// test/ui-state.test.ts
import { describe, expect, it } from "vitest";
import { INITIAL_UI_STATE, backendBanner, citationNotice, dimmedSegmentIds, failedJobs, jobCounts, reduce, unresolvedCitations, visibleRejected } from "../src/ui/state";
import type { JobSummary, MeetingDetailResponse, SummaryResponse, TranscriptResponse } from "../src/api/contracts-phase2";

// Chunk は id ごとに別にする（サーバーのジョブは種別と Chunk の組ごとに 1 行だけ）。作った順の番号は id の末尾の数字にする（g2 は g1 の後）
const job = (id: string, status: JobSummary["status"], updatedAt = 1): JobSummary =>
  ({ jobId: id, creationSeq: Number(id.replace(/\D/g, "")), jobType: "transcribe_chunk", status, chunkId: `c-${id}`, attempts: 1, errorClass: status === "failed" ? "INVALID_AUDIO" : null, lastError: null, modelName: "small", durationMs: null, updatedAt });

describe("UI reducer", () => {
  it("job イベントは updatedAt が新しいものだけ採用する", () => {
    let s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [job("j1", "processing", 5)] });
    s = reduce(s, { type: "event", event: { type: "job", job: job("j1", "completed", 3) } });
    expect(s.jobs.get("j1")?.status).toBe("processing");
    s = reduce(s, { type: "event", event: { type: "job", job: job("j1", "completed", 6) } });
    expect(s.jobs.get("j1")?.status).toBe("completed");
    expect(jobCounts(s).transcribe_chunk).toEqual({ done: 1, failed: 0, active: 0, total: 1 });
  });

  it.each(["diarize_meeting", "live_transcribe_chunk", "compress_chunk", "constructor"])("知らない種別のジョブ（%s）があっても、件数を数えられる", (jobType) => {
    // Phase 3 のサーバーはジョブの種別を増やす。応答の検査（isJobSummary）は通すので、数える側で落ちると画面全体が描けない
    const s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [job("j1", "completed"), { ...job("j2", "failed"), jobType, chunkId: null }] });
    expect(jobCounts(s)).toEqual({
      vad_chunk: { done: 0, failed: 0, active: 0, total: 0 }, transcribe_chunk: { done: 1, failed: 0, active: 0, total: 1 },
      merge_transcript: { done: 0, failed: 0, active: 0, total: 0 }, synthesize_minutes: { done: 0, failed: 0, active: 0, total: 0 },
    });
    // 失敗の一覧には出す（再試行できる）
    expect(failedJobs(s).map((j) => j.jobId)).toEqual(["j2"]);
  });

  it("jobs_loaded も updatedAt が古い行では上書きしない", () => {
    // SSE の completed が先に届き、遅れて解決した一覧取得が古い processing を運んでくる状況
    let s = reduce(INITIAL_UI_STATE, { type: "event", event: { type: "job", job: job("j1", "completed", 9) } });
    s = reduce(s, { type: "jobs_loaded", meetingId: "m", jobs: [job("j1", "processing", 4), job("j2", "pending", 1)] });
    expect(s.jobs.get("j1")?.status).toBe("completed");
    expect(s.jobs.get("j2")?.status).toBe("pending");
    // 新しい行なら採用する
    s = reduce(s, { type: "jobs_loaded", meetingId: "m", jobs: [job("j1", "failed", 12)] });
    expect(s.jobs.get("j1")?.status).toBe("failed");
  });

  it("ジョブの全件（jobs）を受けたら、一覧に無い前のジョブを捨てる", () => {
    // Arrange: 前の実行の vad・transcribe・merge が完了している
    const vad = (id: string, chunkId: string, status: JobSummary["status"], updatedAt: number): JobSummary => ({ ...job(id, status, updatedAt), jobType: "vad_chunk", chunkId });
    const merge = (id: string, status: JobSummary["status"], updatedAt: number): JobSummary => ({ ...job(id, status, updatedAt), jobType: "merge_transcript", chunkId: null });
    let s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [vad("v1", "c1", "completed", 5), job("t1", "completed", 6), merge("g1", "completed", 7)] });
    // Act: STT の再実行がジョブを作り直した
    s = reduce(s, { type: "event", event: { type: "jobs", jobs: [vad("v2", "c1", "pending", 20)] } });
    // Assert: 前の id は残らず、件数も今のジョブだけを数える
    expect([...s.jobs.keys()]).toEqual(["v2"]);
    expect(jobCounts(s).vad_chunk).toEqual({ done: 0, failed: 0, active: 1, total: 1 });
    expect(jobCounts(s).transcribe_chunk.total + jobCounts(s).merge_transcript.total).toBe(0);
    // 一覧より新しい行を既に受けていれば（補完と live の順序）、その行を古い値へ戻さない
    s = reduce(s, { type: "event", event: { type: "job", job: vad("v2", "c1", "completed", 30) } });
    s = reduce(s, { type: "event", event: { type: "jobs", jobs: [vad("v2", "c1", "pending", 20)] } });
    expect(s.jobs.get("v2")?.status).toBe("completed");
  });

  it("ジョブの全件（jobs）の後に届いた一覧の応答は、消えたジョブの行だけを除いて取り込む", () => {
    // Arrange: STT の再実行がジョブを作り直し、全件が届いた
    const vad = (status: JobSummary["status"], updatedAt: number): JobSummary => ({ ...job("v3", status, updatedAt), jobType: "vad_chunk", chunkId: "c1" });
    const merge: JobSummary = { ...job("g2", "completed", 7), jobType: "merge_transcript", chunkId: null };
    const replaced = reduce(INITIAL_UI_STATE, { type: "event", event: { type: "jobs", jobs: [vad("pending", 20)] } });
    // Act 1: 再実行より前に読んだ一覧が、遅れて届く
    const stale = reduce(replaced, { type: "jobs_loaded", meetingId: "m", jobs: [job("t1", "completed", 6), merge] });
    // Assert 1: 消えたジョブを戻さない
    expect([...stale.jobs.keys()]).toEqual(["v3"]);
    // Act 2: 置き換えより先に要求したが、サーバーは後に読んだ一覧（進んだ行と、その後に作られたジョブがある）が届く
    const fresh = reduce(replaced, { type: "jobs_loaded", meetingId: "m", jobs: [vad("completed", 22), job("t4", "pending", 25)] });
    // Assert 2: 丸ごと捨てずに取り込む
    expect([...fresh.jobs.values()].map((j) => [j.jobId, j.status])).toEqual([["v3", "completed"], ["t4", "pending"]]);
  });

  it("一番新しいジョブが作り直されずに消えても、後着した一覧で戻さない", () => {
    // Arrange: 撮り直しの完了が merge（番号は一番大きい）を消し、ほかの Chunk を待つ間は作り直さない。その間の全件が届いた
    const merge: JobSummary = { ...job("g9", "completed", 7), jobType: "merge_transcript", chunkId: null };
    const rows = [job("t1", "completed", 6), merge];
    let s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: rows });
    s = reduce(s, { type: "event", event: { type: "jobs", jobs: [job("t1", "completed", 6)] } });
    // Act: 消える前に読んだ一覧が、遅れて届く
    s = reduce(s, { type: "jobs_loaded", meetingId: "m", jobs: rows });
    // Assert
    expect([...s.jobs.keys()]).toEqual(["t1"]);
  });

  it("作り直されたジョブを受けたら、同じ種別・同じ Chunk の前のジョブと入れ替える", () => {
    // Arrange: 撮り直しの完了は、サーバーで merge の行だけを消して作り直す（全件のイベントは流れない）
    const merge = (id: string, status: JobSummary["status"], updatedAt: number): JobSummary => ({ ...job(id, status, updatedAt), jobType: "merge_transcript", chunkId: null });
    let s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [merge("g1", "failed", 7), job("t1", "completed", 6), job("t2", "completed", 6)] });
    // Act
    s = reduce(s, { type: "event", event: { type: "job", job: merge("g2", "pending", 9) } });
    // Assert: 前の merge（失敗）は残らない。別の Chunk のジョブには触らない
    expect([...s.jobs.keys()].sort()).toEqual(["g2", "t1", "t2"]);
    expect(failedJobs(s)).toEqual([]);
    // 遅れて届いた前の行（live・一覧の取得）で、作り直したジョブを戻さない
    s = reduce(s, { type: "event", event: { type: "job", job: merge("g1", "failed", 7) } });
    s = reduce(s, { type: "jobs_loaded", meetingId: "m", jobs: [merge("g1", "failed", 7)] });
    expect([...s.jobs.keys()].sort()).toEqual(["g2", "t1", "t2"]);
  });

  it("作り直されたジョブは、更新時刻が前のジョブより古くても入れ替える", () => {
    // Arrange: 前の merge の更新の後で、サーバーの時計が戻った
    const merge = (id: string, status: JobSummary["status"], updatedAt: number): JobSummary => ({ ...job(id, status, updatedAt), jobType: "merge_transcript", chunkId: null });
    const before = reduce(INITIAL_UI_STATE, { type: "event", event: { type: "job", job: merge("g1", "failed", 100) } });
    // Act: 作り直した merge が、イベントか一覧の取得で届く
    const live = reduce(before, { type: "event", event: { type: "job", job: merge("g2", "pending", 40) } });
    const listed = reduce(before, { type: "jobs_loaded", meetingId: "m", jobs: [merge("g2", "pending", 40)] });
    // Assert: 前の merge（失敗）は残らない
    for (const s of [live, listed]) expect([...s.jobs.values()].map((j) => [j.jobId, j.status])).toEqual([["g2", "pending"]]);
    // 遅れて届いた前の行は、更新時刻が新しくても、作り直したジョブを戻さない
    let s = reduce(live, { type: "event", event: { type: "job", job: merge("g1", "failed", 100) } });
    s = reduce(s, { type: "jobs_loaded", meetingId: "m", jobs: [merge("g1", "failed", 100)] });
    expect([...s.jobs.keys()]).toEqual(["g2"]);
  });

  it("1 つの一覧に同じ種別・同じ Chunk の行が続けて来ても、新しい方だけを残す", () => {
    // Arrange: 作り直す前後の merge が、順不同で混ざった一覧
    const merge = (id: string, updatedAt: number): JobSummary => ({ ...job(id, "completed", updatedAt), jobType: "merge_transcript", chunkId: null });
    // Act
    const s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [merge("g1", 7), job("t1", "completed", 6), merge("g3", 9), merge("g2", 8)] });
    // Assert: 入れ替えた行は末尾に入る
    expect([...s.jobs.keys()]).toEqual(["t1", "g3"]);
  });

  it("一覧の取り込みは、1 行ごとに今のジョブ全部を見直さない", () => {
    // Arrange: 種別を読んだ回数を数える、Chunk 500 個分のジョブ
    let reads = 0;
    const counted = (id: string, updatedAt: number): JobSummary =>
      Object.defineProperty(job(id, "completed", updatedAt), "jobType", { get: () => { reads += 1; return "transcribe_chunk"; } });
    const rows = (updatedAt: number): JobSummary[] => Array.from({ length: 500 }, (_, i) => counted(`j${i}`, updatedAt));
    const first = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: rows(1) });
    reads = 0;
    // Act: 同じ会議の一覧を取り直す
    const again = reduce(first, { type: "jobs_loaded", meetingId: "m", jobs: rows(2) });
    // Assert: 読む回数は件数に比例する（総当たりなら 500 × 500 以上）
    expect(again.jobs.size).toBe(500);
    expect(reads).toBeLessThan(500 * 20);
  });

  it("新しい版の通知は stale に記録し、取得で解消する", () => {
    let s = reduce(INITIAL_UI_STATE, { type: "event", event: { type: "transcript_version", transcriptVersion: 2 } });
    expect(s.staleTranscriptVersion).toBe(2);
    const tr: TranscriptResponse = { meetingId: "m", transcriptVersion: 2, segments: [], gaps: [] };
    s = reduce(s, { type: "transcript_loaded", transcript: tr });
    expect(s.staleTranscriptVersion).toBeNull();
    s = reduce(s, { type: "event", event: { type: "transcript_version", transcriptVersion: 1 } });
    expect(s.staleTranscriptVersion).toBeNull();
  });

  it("後着した古い版の transcript / summary で新しい版を巻き戻さない", () => {
    // Arrange: v3 を表示済み（stale の印は消えている）
    const tr = (v: number): TranscriptResponse => ({ meetingId: "m", transcriptVersion: v, segments: [], gaps: [] });
    const sum = (v: number): SummaryResponse => ({
      meetingId: "m", version: v,
      summary: { summary: `v${v}`, topics: [], decisions: [], actionItems: [], rejected: [], modelName: "llm", promptVersion: "v1", transcriptVersion: 1, generatedAt: 0, modelCaveats: [] },
      validation: { schemaValid: true, schemaRetries: 0, mapWindows: 1, totalItems: 0, rejectedItems: 0, unresolvedSegmentIds: [] },
    });
    let s = reduce(INITIAL_UI_STATE, { type: "transcript_loaded", transcript: tr(3) });
    s = reduce(s, { type: "summary_loaded", summary: sum(3) });
    // Act: 先に投げた v2 の応答が後から届く
    s = reduce(s, { type: "transcript_loaded", transcript: tr(2) });
    s = reduce(s, { type: "summary_loaded", summary: sum(2) });
    // Assert
    expect(s.transcript?.transcriptVersion).toBe(3);
    expect(s.summary?.version).toBe(3);
    // 同じ版・新しい版は受け入れる
    s = reduce(s, { type: "transcript_loaded", transcript: tr(4) });
    expect(s.transcript?.transcriptVersion).toBe(4);
  });

  it("別の会議を開いたら会議ごとの状態を捨て、前の会議の後着した応答は採らない", () => {
    // Arrange: 会議 A の v3 を表示中
    const meetingOf = (id: string): MeetingDetailResponse => ({
      meetingId: id, title: "t", status: "transcribed", chunkCounts: { mic: 1, system: 0 },
      sttStatusCounts: { pending: 0, queued: 0, processing: 0, completed: 1, skipped: 0, failed: 0 },
      transcriptVersion: 1, latestSummaryVersion: null, sttModelUsed: null, llmModelUsed: null, syncDriftMs: null,
    });
    const trOf = (id: string, v: number): TranscriptResponse => ({ meetingId: id, transcriptVersion: v, segments: [], gaps: [] });
    let s = reduce(INITIAL_UI_STATE, { type: "meeting_loaded", meeting: meetingOf("a") });
    s = reduce(s, { type: "transcript_loaded", transcript: trOf("a", 3) });
    s = reduce(s, { type: "jobs_loaded", meetingId: "a", jobs: [job("j1", "completed")] });
    s = reduce(s, { type: "event", event: { type: "summary_version", version: 2 } });
    s = reduce(s, { type: "toggle_rejected" });
    // 同じ会議の読み直しは会議ごとの状態を保つ
    s = reduce(s, { type: "meeting_loaded", meeting: meetingOf("a") });
    expect(s.transcript?.transcriptVersion).toBe(3);
    // Act: 会議 B を開く
    s = reduce(s, { type: "meeting_loaded", meeting: meetingOf("b") });
    // Assert: A の状態は消え、表示設定は残る
    expect(s.transcript).toBeNull();
    expect(s.jobs.size).toBe(0);
    expect(s.staleSummaryVersion).toBeNull();
    expect(s.showRejected).toBe(true);
    // B の v1 は A の v3 と比べずに採る。A の応答が後から届いても採らない
    s = reduce(s, { type: "transcript_loaded", transcript: trOf("b", 1) });
    expect(s.transcript).toEqual(trOf("b", 1));
    s = reduce(s, { type: "transcript_loaded", transcript: trOf("a", 4) });
    expect(s.transcript).toEqual(trOf("b", 1));
    // jobs も同じ。切り替え前に出した A の一覧取得の後着は混ぜず、B の一覧は採る
    s = reduce(s, { type: "jobs_loaded", meetingId: "a", jobs: [job("j1", "completed")] });
    expect(s.jobs.size).toBe(0);
    s = reduce(s, { type: "jobs_loaded", meetingId: "b", jobs: [job("j2", "pending")] });
    expect([...s.jobs.keys()]).toEqual(["j2"]);
  });

  it("前の会議のジョブの全件（jobs）は、切り替えた会議の一覧の取り込みに影響しない", () => {
    // Arrange: 会議 A を表示中に、会議 B の詳細と一覧を並行して要求した。応答より先に A の全件が届く。番号は会議をまたいで振るので、A の方が大きい
    const meetingOf = (id: string): MeetingDetailResponse => ({
      meetingId: id, title: "t", status: "transcribed", chunkCounts: { mic: 1, system: 0 },
      sttStatusCounts: { pending: 0, queued: 0, processing: 0, completed: 1, skipped: 0, failed: 0 },
      transcriptVersion: 1, latestSummaryVersion: null, sttModelUsed: null, llmModelUsed: null, syncDriftMs: null,
    });
    let s = reduce(INITIAL_UI_STATE, { type: "meeting_loaded", meeting: meetingOf("a") });
    s = reduce(s, { type: "event", event: { type: "jobs", jobs: [job("j9", "pending")] } });
    // Act
    s = reduce(s, { type: "meeting_loaded", meeting: meetingOf("b") });
    s = reduce(s, { type: "jobs_loaded", meetingId: "b", jobs: [job("j2", "completed")] });
    // Assert: B の一覧を採る
    expect([...s.jobs.keys()]).toEqual(["j2"]);
    // A を開き直して全件を受けた後に、前に開いていたときの一覧が届いても、消えたジョブを戻さない
    s = reduce(s, { type: "meeting_loaded", meeting: meetingOf("a") });
    s = reduce(s, { type: "event", event: { type: "jobs", jobs: [job("j9", "completed", 2)] } });
    s = reduce(s, { type: "jobs_loaded", meetingId: "a", jobs: [job("j3", "completed"), job("j9", "pending")] });
    expect([...s.jobs.values()].map((j) => [j.jobId, j.status])).toEqual([["j9", "completed"]]);
  });

  it("未取得のまま古い版の通知が後から届いても、stale の印を戻さない", () => {
    let s = reduce(INITIAL_UI_STATE, { type: "event", event: { type: "transcript_version", transcriptVersion: 4 } });
    s = reduce(s, { type: "event", event: { type: "transcript_version", transcriptVersion: 3 } });
    expect(s.staleTranscriptVersion).toBe(4);
    s = reduce(s, { type: "event", event: { type: "summary_version", version: 2 } });
    s = reduce(s, { type: "event", event: { type: "summary_version", version: 1 } });
    expect(s.staleSummaryVersion).toBe(2);
  });

  it("confidence が閾値未満のセグメントだけ薄字にする", () => {
    const tr: TranscriptResponse = {
      meetingId: "m", transcriptVersion: 1, gaps: [],
      segments: [
        { id: "a", source: "mic", startMs: 0, endMs: 1, text: "x", confidence: 0.9, language: "ja", chunkSequenceNo: 0, speakerId: null },
        { id: "b", source: "mic", startMs: 1, endMs: 2, text: "y", confidence: 0.2, language: "ja", chunkSequenceNo: 0, speakerId: null },
        { id: "c", source: "mic", startMs: 2, endMs: 3, text: "z", confidence: null, language: "ja", chunkSequenceNo: 0, speakerId: null },
      ],
    };
    const s = reduce(INITIAL_UI_STATE, { type: "transcript_loaded", transcript: tr });
    expect([...dimmedSegmentIds(s)]).toEqual(["b"]);
  });

  it("rejected は折りたたみを開いたときだけ見える", () => {
    const summary: SummaryResponse = {
      meetingId: "m", version: 1,
      summary: { summary: "s", topics: [], decisions: [], actionItems: [], rejected: [{ kind: "topic", item: { title: "幻覚", description: "", sourceSegmentIds: [] }, reasons: ["SEGMENT_ID_EMPTY"] }], modelName: "llm", promptVersion: "v1", transcriptVersion: 1, generatedAt: 0, modelCaveats: ["注記"] },
      validation: { schemaValid: true, schemaRetries: 0, mapWindows: 1, totalItems: 1, rejectedItems: 1, unresolvedSegmentIds: [] },
    };
    let s = reduce(INITIAL_UI_STATE, { type: "summary_loaded", summary });
    expect(visibleRejected(s)).toEqual([]);
    s = reduce(s, { type: "toggle_rejected" });
    expect(visibleRejected(s)).toHaveLength(1);
  });

  it("transcript が同じ版か進んだ版で引用先が消えた項目だけを、保存済みの quote と合わせて返す（古い版なら照合しない）", () => {
    // Arrange: 版 1 の要約が seg-a（残る）と seg-b（撮り直しで置き換わる）を引用している
    const span = { segmentId: "seg-b", start: 0, end: 1 };
    const summary: SummaryResponse = {
      meetingId: "m", version: 1,
      summary: {
        summary: "s", rejected: [], modelName: "llm", promptVersion: "v1", transcriptVersion: 1, generatedAt: 0, modelCaveats: [],
        topics: [{ title: "話題", description: "", sourceSegmentIds: ["seg-a", "seg-b"] }],
        decisions: [{ text: "決定", sourceSegmentIds: ["seg-b"], quote: "旧い引用", evidenceSpan: span }],
        actionItems: [{ task: "作業", assignee: null, deadline: null, sourceSegmentIds: ["seg-a"], quote: "残る引用", evidenceSpan: { ...span, segmentId: "seg-a" } }],
      },
      validation: { schemaValid: true, schemaRetries: 0, mapWindows: 1, totalItems: 3, rejectedItems: 0, unresolvedSegmentIds: [] },
    };
    const seg = (id: string) => ({ id, source: "mic" as const, startMs: 0, endMs: 1, text: id, confidence: 0.9, language: "ja", chunkSequenceNo: 0, speakerId: null });
    const tr = (v: number, ids: string[]): TranscriptResponse => ({ meetingId: "m", transcriptVersion: v, gaps: [], segments: ids.map(seg) });
    const base = reduce(INITIAL_UI_STATE, { type: "summary_loaded", summary });
    // Act
    const older = unresolvedCitations(reduce(base, { type: "transcript_loaded", transcript: tr(0, ["seg-a"]) }));
    const sameIntact = unresolvedCitations(reduce(base, { type: "transcript_loaded", transcript: tr(1, ["seg-a", "seg-b"]) }));
    // 手動 STT が行を消した直後（次の版の merge の前）：版は 1 のまま seg-b が無い
    const sameVersion = unresolvedCitations(reduce(base, { type: "transcript_loaded", transcript: tr(1, ["seg-a"]) }));
    const advanced = unresolvedCitations(reduce(base, { type: "transcript_loaded", transcript: tr(2, ["seg-a", "seg-new"]) }));
    // Assert
    const missingB = [
      { kind: "topic", index: 0, missingSegmentIds: ["seg-b"], quote: null },
      { kind: "decision", index: 0, missingSegmentIds: ["seg-b"], quote: "旧い引用" },
    ];
    expect(older).toEqual([]);
    expect(sameIntact).toEqual([]);
    expect(sameVersion).toEqual(missingB);
    expect(advanced).toEqual(missingB);
    // 描画用の文言（§15.1 W12）：引用先がそろっていれば案内も項目の文言も出さない
    expect(citationNotice(reduce(base, { type: "transcript_loaded", transcript: tr(1, ["seg-a", "seg-b"]) }))).toEqual({ pending: false, banner: null, items: [] });
    expect(citationNotice(reduce(base, { type: "transcript_loaded", transcript: tr(2, ["seg-a", "seg-new"]) }))).toEqual({
      pending: false,
      banner: "transcript が更新されました。必要なら再生成してください。",
      items: [
        { kind: "topic", index: 0, text: "根拠の行は作り直されました" },
        { kind: "decision", index: 0, text: "生成時の引用：「旧い引用」" },
      ],
    });
    // 表示中の transcript が要約より古い・まだ無い（取得待ち）：照合できないので pending にし、根拠リンクを出させない
    expect(citationNotice(reduce(base, { type: "transcript_loaded", transcript: tr(0, ["seg-a", "seg-b"]) }))).toEqual({ pending: true, banner: null, items: [] });
    expect(citationNotice(base)).toEqual({ pending: true, banner: null, items: [] });
  });

  it("失敗ジョブとバナー", () => {
    let s = reduce(INITIAL_UI_STATE, { type: "jobs_loaded", meetingId: "m", jobs: [job("j1", "failed"), job("j2", "completed")] });
    expect(failedJobs(s).map((j) => j.jobId)).toEqual(["j1"]);
    expect(backendBanner(s)).toBeNull();
    s = reduce(s, { type: "backend", backend: { status: "UNREACHABLE", lastCheckedAt: 0, lastHealthyAt: null, latencyMs: null, consecutiveFailures: 3, capabilities: null, unauthorized: false } });
    expect(backendBanner(s)).not.toMatch(/録音は継続中/);
    expect(backendBanner({ ...s, status: "recording" })).toMatch(/録音は継続中/);
    s = reduce(s, { type: "backend", backend: { ...s.backend!, unauthorized: true } });
    expect(backendBanner(s)).toMatch(/トークン/);
  });
});
```

## 12.7 テストと基本設計 §26.4 の対応（ブラウザ側）

| 基本設計の項目 | テスト |
| --- | --- |
| System Audio 取得不可でも録音継続 | `system-audio.test.ts`、`multi-source.test.ts`（Mic-only） |
| Mic/System 同期誤差 P95/P99 | `multi-source.test.ts`（集計ロジック。実測は実機） |
| finalize の 2 source | `finalizer-two-sources.test.ts` |
| SSE 購読前・切断中の取りこぼし補完、補完中の live の保留（一覧より古いジョブのイベントは捨てる）、止まった接続の再接続 | `events.test.ts` |
| Manual Notes 保護・楽観ロック・オフライン下書き | `notes-store.test.ts` |
| Hallucination 除外項目の表示 | `ui-state.test.ts` |
| サーバー応答の検証（形の違う応答・別の会議の応答を値として返さない） | `phase2-client.test.ts` |
| 外部通信ゼロ（allowlist） | `events.test.ts`（外部ホスト拒否）。`Phase2Client` と `finalizer` は `assertLocalHost` を通る |
| Phase 1 の回帰 | Phase 1 §24 の 11 テストを同じツリーで実行 |

---

# 13. Invariant 1〜10 の担保箇所（ブラウザ側）

| Invariant | ブラウザ側での担保 |
| --- | --- |
| 1 Live STT failure ≠ Recording failure | Phase 3。Phase 2 のブラウザ側は STT 結果を表示するだけで、録音経路（§4・§6）は SSE / fetch の失敗を参照しない |
| 2 AI failure ≠ Transcript loss | §11 `summary_loaded` は `transcript` を触らない。`staleSummaryVersion` は通知のみ |
| 3 STT failure ≠ Recording loss | §11 `TranscriptResponse.gaps` を失敗区間として表示するだけ。IndexedDB の Chunk は Phase 1 §26 の保持期間まで残る |
| 4 Queue failure ≠ Job metadata loss | §8 接続・再接続時の補完は `GET /meetings/{id}`（status と各版）と `GET /jobs`（SQLite）から復元。ブラウザは進捗を SSE だけに依存しない |
| 5 Duplicate delivery ≠ Duplicate transcript | §11 `applyEvent` と `jobs_loaded` の両方が古い job 行を捨て（`putJobs`。同じジョブは `updatedAt`、作り直したジョブは `creationSeq` で比べる）、`jobs` は `jobId` キーの Map。SSE と一覧取得のどちらが先に解決しても巻き戻らない。作り直されて消えたジョブは、全件の `jobs` イベントでの置き換えと、同じ種別・同じ Chunk の作り直した行との入れ替えで残さない。置き換えの後に届いた一覧の応答からは、消えたジョブの行（番号が `jobsListedSeq` 以下で、手元に無い行）だけを除く。応答を丸ごとは捨てない |
| 6 AI regeneration ≠ Manual note overwrite | §10 `NotesStore` は AI 出力を書かない。`409` は `conflict` にして自動上書きしない |
| 7 VAD false negative ≠ Original audio loss | §9 `transcribeSilentChunk` で無音判定 Chunk を手動 STT できる。Chunk は削除されない |
| 8 Browser tab hidden ≠ timer-based recording failure | §4 は Phase 1 と同じくフレーム基準。§6 `sampleDrift` はタイマーではなく Chunk 生成イベントで呼ぶ。§10 の debounce タイマーは保存の遅延にしか影響しない |
| 9 Speaker source ≠ Speaker identity | §3 `TranscriptSegmentView.source` は経路、`speakerId` は Phase 3 まで null。UI は `[mic]` / `[system]` 表示に留める |
| 10 Queue ≠ Source of Truth | §7 finalize 前の IndexedDB とサーバーの sha256 照合。処理進捗（jobs）が失われても録音と transcript は残る |

---

# 14. Definition of Done 対応（ブラウザ側）

| 項目 | 状況 | 担保箇所 |
| --- | --- | --- |
| 共有ダイアログのキャンセルで Mic-only 継続 | 設計済・テスト済 | §5、§6、§12.1〜§12.2 |
| 共有停止（`track.ended`）で System のみ停止 | 設計済・テスト済 | §5（`SYSTEM_TRACK_ENDED`）、§6 `dropSystem` |
| 同意文言に System Audio を追加 | 設計済（UI 文言） | 基本設計 §16.1。`consentConfirmedAt` は Phase 1 と同じ |
| Mic/System ドリフトの 30 秒ごとの記録と P95/P99 表示 | 設計済・テスト済（集計）・実機（実測） | §6、`frameClockDriftMs` を `X-Chunk-Meta` に載せる（§4） |
| SSE で進捗を反映し、接続・再接続のたびに欠落を補完 | 設計済・テスト済 | §8（`fetchMeeting` で status と各版、`fetchJobs` で job）、§11 |
| transcript の薄字表示・失敗区間の表示・根拠リンク | 設計済（状態）・手動（描画） | §11 `dimmedSegmentIds`、`TranscriptResponse.gaps`、`sourceSegmentIds` |
| `rejected` の折りたたみ表示とモデル注記 | 設計済・テスト済 | §11 `visibleRejected`、`MeetingSummary.modelCaveats` |
| transcript が進んだ後の引用の表示（基本設計 §12.7） | 設計済・テスト済（文言）・手動（描画） | §11 `unresolvedCitations`・`citationNotice`、§15.1 W12 |
| AI 再生成が手動ノートを上書きしない | 設計済・テスト済（サーバー側 §23.5）・本書 §10（クライアントは AI 出力をノートに書かない） | Invariant 6 |
| サーバー未起動時のノート編集を失わない | 設計済・テスト済 | §10、§12.5 |
| 外部ホストへの通信ゼロ | 設計済・テスト済（allowlist）・手動（DevTools） | Phase 1 §4.4 の CSP、`assertLocalHost` |
| Phase 1 テストの回帰 | テスト済 | §12 |

---

*本書のコードは Node 上の vitest で検証済みだが、`getDisplayMedia` の実際の可否、`FetchEventSource` の長時間接続とバックオフ再接続の挙動、2 系統同時録音時の AudioWorklet 負荷は対象ブラウザの実機でのみ確認できる。基本設計 §26.4 の実機項目を通過したものだけを Phase 2 ブラウザ側の完了とする。*

---

# 15. アプリへの組み込み（配線）と未決事項

§2〜§11 は単体でテストできる部品である。Phase 1 のアプリ（`src/app/app.ts` の `createApp` / `RecordingSession`、`src/main.ts` の DOM 層、Phase 1 §31）へ組み込む作業をここにまとめる。**コードは本書に載せていない。** Phase 1 §31 と同じく、配線表を先に確定し、テスト（`test/app.test.ts` に追加）→ 実装の順で 1 行ずつ進める。

## 15.1 配線表

| # | 配線 | 変更するファイル | 根拠 | テストで確かめること |
| --- | --- | --- | --- | --- |
| W1 | 録音の開始・停止を `MultiSourceRecorder` 経由にする。System を使わない会議は Mic の Controller だけを持ち、Phase 1 と同じ経路になる | `app.ts` | §6 | System なしで Phase 1 の `app.test.ts` が通る。System ありで `PUT …/chunks/system/0` が届く |
| W2 | 停止は System → Mic の順。ロックを持つのは Mic の `RecordingController`（App が `MultiSourceDeps.createController("mic", …)` で生成したもの。`MultiSourceRecorder` と `SourceController` はロックを公開しない）。App は生成時にその参照を保持し、`recorder.stop()` を `try/finally` で囲んで `finally` で Mic Controller の `takeMeetingLock()` を呼ぶ。`stop()` が reject（System・Mic・両方の失敗）しても受け渡しを飛ばさない。Mic の `stop()` は失敗しても `finally` で Worklet を切り離すので、`takeMeetingLock()` は保持中のロックを返せる | `app.ts` | §4 の 2・3 | System の停止が失敗しても Mic が止まり、停止理由が IDB に残る。Mic か System のメモリ待機が残るとき、または Mic の最終保存に失敗したときは、`stop()` が reject（System の失敗・Mic の失敗のどちらでも）しても `takeMeetingLock()` が返したロックが App の `heldLocks` に入る。Mic が最終保存まで終え、両方のメモリ待機が空なら、Mic の `stop()` がロックを解放済みで `takeMeetingLock()` は `null` を返し、System の失敗で reject しても `heldLocks` には入らない（§4 の 1） |
| W3 | `memoryBacklogCount(meetingId)`・`releaseHeldLockIfDrained()`・離脱確認（`releaseLifecycleIfSettled`）は Mic と System の件数の合計で判定する | `app.ts` | §4 の 3 | System だけにメモリ待機が残る間、ロックと離脱確認が外れない |
| W4 | `finalizeMeeting` の `unpersistedChunkCount` に Mic と System の合計を渡す | `app.ts` | §7 | System のメモリ待機が残っていれば `waiting_local_save` |
| W5 | drain（サーバー復帰・`setToken`・確定再試行）と破棄・WAV 書き出しを Mic と System の両方の Controller に行う | `app.ts`・`main.ts` | §4 の 4、Phase 1 §31 | 確定中止後の書き出しに System の WAV も入る。破棄で両方が空になりロックが外れる |
| W6 | 起動時復旧（Phase 1 §23）。`recovery.ts` が `listByMeeting(id, "mic")` で読むのは `audioFrameCount` を補うためで、Mic の時計の値なので **mic のままでよい**。未送信 Chunk の再投入は保存状態の索引で拾うので source を問わない | 変更なし（テストを追加） | Phase 1 §23 | System の未送信 Chunk も再送される。`audioFrameCount` は System の Chunk の `endFrame` では補われない |
| W7 | 確定に成功した会議で `MeetingEvents`（§8）を開始し、`UiAction` に変換して `reduce`（§11）へ渡す。画面を離れたら `stop()`。別の会議を開くときは、前の会議の購読を止めてから新しい会議の `meeting_loaded` を渡し、新しい会議の購読はその後に始める（イベントは会議 ID を持たず、表示中の会議のものとして扱うので、順序が違うと別の会議のジョブ・版が混ざるか、切り替えで消える） | `app.ts` | §8・§11 | `transcript_version` を受けて `GET /transcript` を取り直す。初回接続でも `GET /meetings/{id}` と `GET /jobs` で状態を補完し（確定から購読開始までのイベントを失わない）、再接続でも同じく補完する |
| W8 | `Phase2Client`（§9）と `NotesStore`（§10）を、トークン・`baseUrl` を共有して生成する。`NotesStore` の `tabId` はページを開いたときに 1 回作り（`crypto.randomUUID()`）、作り直しても同じ値を渡す（変えると、前のインスタンスの下書きを別タブのものとみなして上書きしない）。`drafts` は §10.1 の `IdbDraftStore`。`setToken` で作り直す。作り直す前に古い `NotesStore` の `dispose()` で保留中の debounce を `deps.clearTimer` で止め（古いトークンの PUT を新しいインスタンスと競合させない）、`dispose()` の完了（送信中の PUT と、発行済みの下書き・控えの書き込みの完了、取り込みの項目を消して戻すまでの決着）を待ってから新しいインスタンスの `load()` を呼ぶ（待たないと古い PUT の確定前の revision を読み、保存中の編集が競合になる）。`dispose()` の戻り値（`DraftCarry`。IndexedDB に書けなかった最新の下書き。書けていれば `null`。退避先へ戻せなかった取り込みの項目 `pendingRestore` があれば付く）をそのまま `load(carry)` に渡す（渡さないと、下書きの書き込みが失敗した編集は止めた debounce の保存でも送られず失われる）。新しいインスタンスは `load()` を終えてから編集を受け付ける（未送信の編集は IndexedDB の下書き、または `carry` から引き継ぐ）。`setToken` の作り直しは直列に行い、前の作り直し（`dispose()` → 生成 → `load()`）が終わってから次を始める。作り直しの間に届いたトークンは最新の 1 つだけを持ち（新しいものが勝つ）、前の作り直しが終わったら最新のトークンで作り直す。途中のトークンではインスタンスを作らない。要求を送れるのは最新の `NotesStore` だけで、古いインスタンスは `dispose()` 済みで送らない（重ねて作り直すと、2 つのインスタンスが同じ `carry` を `load()` して送る）。`dispose()` は読み込み中の `load()` を待たない。`load()` は下書き・退避先を読んだ後（`getNotes` の前）と最後の await の後に `disposed` を見て、立っていれば GET を送らず（前の確認）、読んだ内容を適用せず `onChange` も呼ばずに戻る（初回の `load()` の途中でトークンが変わっても、古いインスタンスの状態が画面に届かない）。UI も、`onChange` を受けたインスタンスが今の `NotesStore` かを比べ（生成時の参照と、作り直しで差し替えた最新の参照）、置き換えた後のインスタンスからの通知は無視する | `app.ts` | §9・§10 | トークン変更後の要求が新しいトークンで出る。変更前の未送信の編集が 1 回だけ送られる。`setToken` が続けて呼ばれても、引き継いだ編集は最新のトークンで 1 回だけ送られる。初回の `load()` の途中でトークンが変わっても、古いインスタンスは状態を変えず通知もしない（`notes-store.test.ts`「初回の load の途中でトークン変更で作り直しても…」） |
| W9 | 同期誤差（`MultiSourceRecorder` の集計と `GET /meetings/{id}` の `syncDriftMs`）をヘッダに出す | `main.ts` | 基本設計 §16.3・§18 | 表示文言の純関数をテストする（Phase 1 の `recording-view.ts` と同じ方式） |
| W10 | System Audio の取得ボタンと、取得できなかったとき（拒否・音声トラックなし）の Mic のみへの切り替え表示 | `main.ts`・`index.html` | §5、基本設計 §16.1 | `DegradedReason` の 2 値（§2）ごとの文言 |
| W11 | 確定待ちの内訳（`main.ts` の `listByMeeting(id, "mic")` → `pendingCountsText`）に System の Chunk も含める | `main.ts`・`recording-view.ts` | Phase 1 §31.4 | System の未送信が残る会議で件数に出る。欠番・末尾の判定は source ごと |
| W12 | 要約欄の描画で `citationNotice(state)`（§11。中で `unresolvedCitations` を呼ぶ）を使う。`pending` が true（表示中の transcript が要約より古い・まだ無い）の間は、どの項目にも根拠リンクを出さない（照合できず、飛び先が要約の版の行か分からない）。transcript を取り直して `pending` が false になってから、下の規則でリンクを出す。`banner` が null でなければ要約欄の先頭に出す。項目ごとに `kind`・`index` で `items` を引き、該当する項目は根拠リンク（transcript へ飛ぶ）の代わりに `text` を出す（決定事項・アクションは保存した `quote`、話題は「根拠の行は作り直されました」）。該当しない項目は従来どおりリンクを出す | `main.ts` | 基本設計 §12.7、§11 | 文言は `ui-state.test.ts`（§12.6）で確かめる。描画は、transcript が要約と同じ版か進んだ版で引用先が消えた状態を `reduce` で作り、`main.ts` の要約欄の描画関数の出力に案内・`quote`・話題の文言が出て、該当項目に根拠リンクが無いことを `app.test.ts` で確かめる。transcript が要約より古い状態（`pending`）では、どの項目にも根拠リンクが無いことも確かめる |
| W13 | ノート欄に `NotesState.heldDrafts`（別タブが退避した未送信の下書き。閉じた・落ちたタブの分を含む。このタブの書き込みが別タブの下書きを上書きして退避先へ移した分も、書けた時点で `NotesStore` が足すので、読み込み直さずに一覧に出る。`load()` が下書きのキーを読めなかった（1 回読み直しても失敗した）ときは、サーバーの内容で開き、最初の書き込みが上書きする未送信の下書きを自分のタブのものも `{tabId}:unread` の項目へ移して一覧に出す。この扱いは最初の読み込みの失敗を `onError` に知らせる前から始め（`onError` の中の編集の書き込みも移す）、読み直しが成功しても下書きのキーへ書けるまで続ける。`load()` が読んだ自分のタブの下書き（前のインスタンスが書いたもの）を、読み込み中に編集が入って採用しなかったときも、その下書きを上書きする最初の書き込みが同じ `{tabId}:unread` の項目へ移す（作り直したインスタンスは空で始まり、採用するまでその内容を持たない）。別タブが上書きして自分のタブの項目（`{tabId}`）へ移した、同じ `tabId` の前のインスタンスの下書きも、作り直したインスタンスの書き込みはその項目を置き換える・消す前に `{tabId}:unread` の項目へ移して一覧に出す（`DraftGuard.relocateOwn`。`load()` は自分のタブの項目を一覧に出さないので、消すとどこにも残らない。このインスタンスが書いた・引き継いだ・採用した下書きは内容を持っているので移さずに消す）。writer の無い旧ビルドの下書きはどのタブのものか分からないので、時刻で比べずに下書きごとに別の項目（`legacy`・`legacy:1`…）へ移す（`load()` が採用した下書きは移さないが、採用した下書きかは識別に加えて内容と要約の版でも確かめる。旧ビルドの下書きは識別が revision と時刻だけで、別の旧ビルドのタブが同じ識別で別の内容を書きうる。同じ項目に重ねるのは、書き込みの識別・内容・要約の版 `lastAppliedSummaryVersion` がすべて同じ下書きだけ。版が違えば別の項目に残し、取り込みで引き継ぐ版を失わない）。同じタブの下書きの前後は `writeId` の通し番号で決め（`savedAt` は時計の巻き戻しで逆転しうるので使わない）、後の書き込みでも内容か要約の版が前の退避分と違えば上書きせずに別の項目（`{tabId}:1`…）へ移して両方を残し（同じ `tabId` で作り直したインスタンスは採用するまで前の内容を持たないので、後の書き込みが前の内容を含むとは限らない）、`writeId` が無いなど前後が分からなければ、どちらも捨てずに別の項目（`{tabId}:1`…）へ移す）を一覧で出す。項目ごとに書いたタブ・時刻・内容を見せ、利用者が選んだ内容をエディタへ取り込む（`NotesStore.importHeldDraft`。`setDraft` と同じ経路で取り込み、取り込んだ編集そのものの下書きを書けてから、その項目を退避先から消す。後の編集の書き込みの成功では消さない。書き込みを待つ間に後の編集が内容を置き換えたとき（今の内容が取り込んだ内容と違うとき。キーの順序だけの違いはエディタのエコーとして同じとみなす。それ以外の違いは残す側に倒す）も消さない。`consumeHeld` のトランザクションを待つ間の編集も、消す判定の中で確かめ直して同じく扱う。判定の後・トランザクションの完了までに入った編集は判定では止められないので、完了の後に確かめ直し、消した項目を退避先へ戻す（`DraftStore.restoreHeld`。別タブがその間に同じ項目を書き直していれば上書きせず、空いている項目へ戻し、一覧の項目もそこへ移す）。その編集の下書きの書き込みは、消す判定から戻すまでが決着するまで書き始めない（書くと、戻す前にこのタブの下書き＝取り込んだ内容を上書きする）。戻せなければ取り込んだ内容はこのタブの下書きに残り、次の書き込みが上書きする前に戻し直す（戻せなければその書き込みは失敗として書かず、`onError` に知らせる。戻せないまま作り直しても `dispose()` の戻り値で引き継ぎ、`load(carry)` の書き込みも先に戻す）。要約の版 `lastAppliedSummaryVersion` は取り込んだ下書きのものを引き継ぐ）。取り込みはエディタの内容とこのタブの下書きを置き換えるので、今の内容に未送信の編集（`hasUnsentEdits()`。サーバーにあるノートを空にした編集も含む。サーバーにノートが無く内容も空なら失うものが無いので含めない。ただし空でない内容で最初のノートを作る PUT が送信中か、届いたか分からないまま失敗した（NETWORK・TIMEOUT・5xx）後は、サーバーにノートがあるかもしれないので、後の保存が成功するか `load()` がノートのある revision（> 0）を読むまで、空にした編集も含める（後の保存が 4xx で断られても下ろさない。4xx は前の作成の PUT が届いたかを教えない。`load()` が revision 0 を読んでも下ろさない。届いたか分からない作成の PUT はその読み込みの後に確定しうる。読んだ下書きが revision 0 のまま差分 UI になる `load()` も、ノートのある revision を読んでも下ろさない。その下書きを空にした編集は、届いた作成の PUT が作ったノートを消す未送信の編集）。この PUT は送る前に今の内容の下書きを `Draft.creatingNotes` 付きで書き、書けなければ送らずに `offline` にする（次の編集か `resume()`、または下書きの書き直し（1・5・30 秒後。`onError` は呼ばない）の成功で、また印を書いてから送る。書き直しの成功で再開するのは印の書き込みの失敗で止めたときだけで、PUT が届かなかった `offline` はサーバーの復帰の `resume()` を待つ。印の書き込みを待つ間に後の編集が入っていれば（失敗を知らせる `onError` の中の編集など）、`offline` にせず保存を予約し直し、その保存も印を書けてから送る。予約し直すのは印の書き込みが続けて 3 回失敗するまで（`MARK_WRITE_ATTEMPTS`。`onError` が失敗のたびに編集しても止まる）で、尽きたら印を書きにいかずに `offline` で止め、`onError` の外の編集・`resume()`・下書きの書き直しの成功でまた試す。今の内容と要約の版をそのまま返したエディタのエコー（`saving` を知らせた `onChange` の中など）は編集として数え直さない（内容は `this.state.json` ではなく、エディタに渡した時点で控えた値と比べる。渡された内容のオブジェクトをエディタがその場で書き換えて返した編集はエコーとみなさない）。尽きた後のエコー（`offline` を知らせた `onChange` の中など）は何もしない（`dirty` にせず、知らせず、保存も予約しない。今と同じ内容と要約の版の退避分を取り込んでも同じで、書かずに `"kept"` を返して項目を残す）。数えるのは、数え直した編集・`resume()` の後に始めた印の書き込みの失敗だけで、その前に始めて待っていた書き込みの失敗は後の編集の回数を使わない（`markWriteGeneration`））。作り直し（`dispose()` → `load(carry)`）や読み込み直しをまたいでも、その間に書いた未送信の下書き・`carry` の `Draft.creatingNotes` から戻す（`carry` は書き始める前に戻す。下書きのキーが別タブの印の無い下書きでも、このタブの退避先の項目 `{tabId}`（印付きの書き込みが別タブの新しい下書きに阻まれて書いた項目と、別タブが移した前のインスタンスの下書き。どちらも印を保つ）に印があれば戻す。ページを読み込み直して `tabId` が変わると前のページの項目は別タブの項目と見分けられないので、下書きを開いたとき・読み込み中に編集が入ったとき（サーバーを読む間を含む）は、退避先のどの項目の印からも戻す（下書きのキーが空と読め、読み込み中の編集も無ければ、自分のタブの項目からだけ戻す。空にする対象が無いので、最初の取り込みは確かめない）。退避先を 1 回読み直しても読めなければ、どの項目にも印があったかもしれないので戻す。読み込み中の書き込み（読み込み中の編集・`carry`）が下書きのキー・このタブの退避先の項目から移した印付きの下書き（下書きのキーを読んだ後に別タブが書いた下書きを含む）からも、読んだかどうかを問わず戻す（`showHeld`。書き込みが終わるのが読み込みの後でも戻す。読み込みの後に始めた書き込みが移した分からは戻さない）。下書きのキーを 1 回読み直しても読めなければ、読めなかった下書きに印があったかもしれないので、退避先の中身を問わずに戻す。どちらも読み込みに失敗してから読み直しの結果が分かるまで（失敗を知らせる `onError` の中を含む）に書く下書きには印を付ける。印を付けて書いたら、読み直しで印の無い値だけを読んでも、このインスタンスも空にした編集を未送信とみなし続ける（下書きに残る印と同じ扱い。読み込み直すかで結果を変えない）。読み直しても読めなければ戻すが、それは `onError` の後になるので、その中の編集の下書きに印が無いと、読み込み直したときに戻せない）。別タブの印の付いた退避分を取り込んだときも引き継ぐ）があれば、`importHeldDraft` は何も変えずに `"unsent"` を返す。UI は置き換えてよいかを利用者に確かめ、了承されたら `{ replaceUnsent: true }` で呼び直す（確かめずに付けない）。消すのは `DraftStore.consumeHeld` の 1 つのトランザクションで、項目が選んだ時点と同じ書き込み（`writeId` まで比べる。`writeId` の無い旧ビルドの項目は識別が重なりうるので、内容と要約の版も比べる）のときだけ。選んだ後に書き直された項目は残し、他の項目には触らない。`setDraft` だけで取り込むと項目が消えず、取り込み済みの内容が以後の一覧に出続ける。自動では採用しない | `main.ts` | §10 `guardFor`・`DraftGuard`・`importHeldDraft`・`consumeHeld`・`restoreHeld` | `notes-store.test.ts`（退避した carry が別のタブの `load()` で `heldDrafts` に出る。このタブの書き込みが退避した分は読み込み直さずに出て、`load(carry)` の書き込みが読み込み中に退避しても carry を採用する。取り込むと選んだ項目だけ消え、書き直された項目は残る。取り込みの書き込みが失敗すれば後の書き込みが成功しても残る。後の編集が内容を置き換えれば残り（`consumeHeld` を待つ間の編集も同じ。消す判定の後・完了までの編集なら項目を戻し、別タブが同じ項目を書き直していれば空いている項目へ戻す。戻せなければ後の編集の書き込みは取り込んだ下書きを上書きせず、戻せてから書く。作り直しをまたいでも同じ）、キーの順序だけ違うエコーなら消える。同じタブの退避分の前後は `writeId` で決まり、`savedAt` が逆転しても後の書き込みを捨てない。後の書き込みでも内容が違えば前の退避分を上書きせずに両方を残す。旧ビルドの項目が選んだ後に同じ識別の別の内容へ置き換わっていれば消さない。`writeId` が無ければ両方を残す。旧ビルドの下書きは内容と識別が同じでも要約の版が違えば別の項目に残す。採用した旧ビルドの下書きと識別が同じでも内容が違う旧ビルドの下書きは退避先へ移す。取り込んだ下書きの要約の版を引き継ぐ。未送信の編集があれば `replaceUnsent` なしでは断る。ノートを空にした編集も断り、サーバーにも内容にも何も無ければ断らない（空でない内容で最初のノートを作る PUT が送信中か、届いたか分からないまま失敗した後なら、後の保存が成功するか `load()` がノートのある revision を読むまで、空にした編集は断る。後の保存が 4xx で断られても、`load()` が revision 0 を読んだ後でも断る。作り直した後もサーバーに届かない間は断り（下書きのキーに印が無くても、このタブの退避先の項目に印があれば断る）、`carry` の書き込みが同期的に失敗した `onError` の中の編集の下書きにも印が付く。印の付いた退避分を取り込んで空にしたときも断る。印の書き込みが失敗したら PUT を送らず、書けてから送る。編集も `resume()` も無くても、下書きの書き直しが成功すれば印を書いてから 1 回だけ送る（回数が尽きた後も、尽きた後の保存の予約より先に書き直せたときも同じ。`onError` は最初の失敗の 1 回だけ）。PUT が届かなかった `offline` は、書き直しが成功しても送り直さない。その失敗の `onError` の中の編集は `resume()` を待たずに印を書けてから送る。`onError` が失敗のたびに編集しても保存の予約し直しは回数で止まり、`onError` の外の編集・`resume()` でまた印を書いてから送る。`saving` を知らせた `onChange` の中でエディタが今の内容を返しても、予約し直しは回数で止まる。尽きて `offline` を知らせた `onChange` の中でエディタが今の内容を返しても `dirty` にならず予約もされず、内容の違う編集・`resume()` でまた試す（尽きた後に、エディタが渡された内容をその場で書き換えて返した編集もエコーとみなさずに送る）。印の書き込みを待つ間に入った内容の違う編集は、前の書き込みの失敗を数えない（エコーか `onError` の中の編集が予約し直す保存は、どちらか一方だけでも自分の分として 3 回試す。予約し直す編集が無ければ、最初の失敗と同じく自分の印の書き込みを 1 回試して `offline` で止まり、下書きの書き直しも失敗し続ければ `resume()` で送る）。退避先の読み込みが一度だけ失敗しても読み直して印を戻し、読み直しても読めなければ空にした編集を未送信とみなして印を付ける。下書きのキー・退避先の読み込みの失敗を知らせる `onError` の中で空にした編集の下書きにも印が付き、読み込み直しても未送信とみなす。退避先の読み直しで印の無い項目だけを読んでも、その編集を書いたインスタンスは断り続ける。下書きのキーが空と読めた後に別タブが書いた印付きの下書きを、退避先・サーバーを読む間の編集が移したときも断る（サーバーを読む間に始めた書き込みが読み込みの後に終わっても断る。読み込みの後に始めた編集が移したときは断らない））。`load()` が読んだ自分のタブの下書きは、採用前に入った編集が上書きしても `{tabId}:unread` へ移り、採用した下書きとこのインスタンスの書き込みは移さない。別タブが自分のタブの項目へ移した前のインスタンスの下書きは、作り直したインスタンスの読み込み中の編集とその後の書き込みで消えずに `{tabId}:unread` へ移り、このインスタンスが書いた下書きなら消える）。描画は空のとき何も出さず、1 件以上で一覧が出ることを `app.test.ts` で確かめる。`"unsent"` が返ったら確認を出し、了承したときだけ `{ replaceUnsent: true }` で呼び直し、断れば内容が変わらないことも `app.test.ts` で確かめる |

Phase 1 のソースで source を `"mic"` に固定している箇所は、`recording-controller.ts` のメタデータ（§4 で引数化）、`finalizer.ts`（§7）、`recovery.ts`（W6。変更不要）、`main.ts`（W11）の 4 つである。実装の最後に `grep -rn '"mic"' src` で、これ以外に増えていないことを確かめる。

Phase 1 から変えない規則：ローカル以外へ通信しない（URL は `assertLocalHost()` を通す）、サーバー応答は型ガードを通す、タイマーは依存注入、非同期の完了通知は要求と対応付ける（CLAUDE.md「既知の落とし穴」）。

## 15.2 未決事項（実装着手前に利用者の判断が要る）

次の 2 点は外部依存の追加を伴うため、本書では確定しない。決まるまで、依存しない部分（§15.1 の W1〜W8、サーバー側の全 Step）を先に進められる。

| # | 論点 | 選択肢 | 影響 |
| --- | --- | --- | --- |
| D1 | 画面の描画方式 | (a) Phase 1 と同じ素の DOM（`main.ts` が `UiState` を見て描く）／(b) UI フレームワークを導入 | (a) は依存を増やさず CSP（`script-src 'self'`）もそのまま。transcript が数千行になる会議では差分描画を自前で持つ必要がある。(b) は D2 で BlockNote を選ぶなら事実上必要 |
| D2 | ノートのエディタ | (a) BlockNote（基本設計 §19 の前提。React が必要）／(b) 素の `textarea`（Markdown）で始め、保存形式だけ BlockNote JSON と互換にする | (a) は React と BlockNote を devDependency ではなく実行時依存として追加する。バンドルは `'self'` から配信するので Zero External Data Egress は保てる。(b) は依存なしで §10 の Autosave・楽観ロックをそのまま検証できるが、リッチテキスト編集がない |

本書の推奨は **D1 (a)・D2 (b) で Step 2-g を通し、BlockNote は別 Step で差し替える**。§10 の `NotesStore` は `blocknoteJson: string` を不透明な文字列として扱うので、エディタを差し替えても保存経路は変わらない。

## 15.3 実装順序（ブラウザ側）

基本設計 §29 の Step 2-d〜2-h のブラウザ側を、Phase 1 §30 と同じ粒度に分ける。前の Step のテストが通ってから次に進む。

| Step | 内容 | 完了判定 |
| --- | --- | --- |
| 2-c1 | §2 型の追加、§3 契約型とデコーダ | 既存テストが通る。`isMeetingEvent` のテスト（正常・欠落・型違い）を追加。デコーダは 2-d1 の `phase2-client.test.ts` が通す |
| 2-c2 | §4 RecordingController の変更 | Phase 1 の `recording-controller.test.ts` が無変更で通る |
| 2-c3 | §7 Finalizer の差分 | `finalizer-two-sources.test.ts`。Phase 1 のテストは §7 の 1 か所だけ直して通る |
| 2-d1 | §8 SSE クライアント、§9 型付き fetch | `events.test.ts`、`phase2-client.test.ts`（§12.4.1）。Phase 2 サーバー（Step 2-d）に対する実接続で `job` / `progress` を受ける |
| 2-d2 | §10 NotesStore、§11 UI 状態、§15.1 W7・W8、transcript の表示 | `notes-store.test.ts`（別タブ編集で `409` → 上書きしない、W8 のトークン変更）・`ui-state.test.ts`。1 時間会議の transcript が画面に出る（基本設計 Step 2-d）。W8 が `NotesStore` を生成するので §10 をここで入れる。`blocknoteJson` は不透明な文字列なので D2 に依存しない（§15.2） |
| 2-f1 | 要約と `rejected` の表示、再生成、§15.1 W12 | 偽 ID を返すモックで `rejected` が折りたたみ表示される。transcript が進んだ後、消えた引用の項目に保存した引用・案内が出る（W12） |
| 2-g1 | ノートの編集 UI（§15.2 D2 の決定後。保存経路は 2-d2 の `NotesStore`） | 編集が autosave で保存される。別タブ編集の `409` で上書きせず競合を表示する |
| 2-h1 | §5 System Audio、§6 MultiSourceRecorder、§15.1 W1〜W6・W9〜W11 | `system-audio.test.ts`・`multi-source.test.ts`、W11 の確定待ちの内訳（System の未送信が件数に出る）。Mic のみへのフォールバック、P95/P99 の表示 |
