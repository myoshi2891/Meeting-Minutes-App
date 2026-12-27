# minutes_local/llm/schema.py
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SummaryTopic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    description: str
    sourceSegmentIds: list[str] = Field(default_factory=list)


class EvidenceSpan(BaseModel):
    """quote が引用元セグメント本文のどこにあるかを示す半開区間 [start, end)（v4.0 §66.1）。"""
    model_config = ConfigDict(extra="ignore")
    segmentId: str
    start: int
    end: int


class SummaryDecision(BaseModel):
    """決定事項は主張単位。sourceSegmentIds だけでは「実在するIDを引きながら
    そのセグメントが述べていない決定」を止められないため、逐語引用と位置を必須にする（v4.0 §66.1）。"""
    model_config = ConfigDict(extra="ignore")
    text: str
    sourceSegmentIds: list[str] = Field(default_factory=list)
    quote: str
    evidenceSpan: EvidenceSpan


class SummaryActionItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    task: str
    assignee: str | None = None
    deadline: str | None = None
    sourceSegmentIds: list[str] = Field(default_factory=list)
    quote: str
    evidenceSpan: EvidenceSpan


class MeetingSummaryDraft(BaseModel):
    """LLM が生成する形。format に渡す JSON Schema はここから生成する。"""
    model_config = ConfigDict(extra="ignore")
    summary: str
    topics: list[SummaryTopic] = Field(default_factory=list)
    decisions: list[SummaryDecision] = Field(default_factory=list)
    actionItems: list[SummaryActionItem] = Field(default_factory=list)


RejectionReason = Literal[
    "SEGMENT_ID_NOT_FOUND", "SEGMENT_ID_EMPTY", "ASSIGNEE_NOT_IN_TRANSCRIPT", "DEADLINE_NOT_IN_TRANSCRIPT", "DUPLICATE",
    # v4.0 §66.2 段階2
    "QUOTE_NOT_VERBATIM",        # quote が引用元セグメント本文に逐語で存在しない
    "EVIDENCE_SPAN_MISMATCH",    # evidenceSpan が quote の位置と一致しない／引用元IDを指していない
    "CLAIM_NOT_SUPPORTED",       # claim（決定内容・タスク）が quote に裏付けられていない
]


class RejectedItem(BaseModel):
    kind: Literal["topic", "decision", "actionItem"]
    item: dict[str, Any]
    reasons: list[RejectionReason]


class MeetingSummary(MeetingSummaryDraft):
    rejected: list[RejectedItem] = Field(default_factory=list)
    modelName: str
    promptVersion: str
    transcriptVersion: int
    generatedAt: int
    modelCaveats: list[str] = Field(default_factory=list)


class SummaryValidationReport(BaseModel):
    schemaValid: bool
    schemaRetries: int
    mapWindows: int
    totalItems: int
    rejectedItems: int
    unresolvedSegmentIds: list[str] = Field(default_factory=list)


def draft_json_schema() -> dict[str, Any]:
    """quote / evidenceSpan は必須フィールドなので、生成される JSON Schema の
    required にも入る。LLM への指示（§19.3）と検証（§19.4）が同じ定義を出所とする。"""
    return MeetingSummaryDraft.model_json_schema()
