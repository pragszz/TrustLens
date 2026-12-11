"""Shared data contracts (frozen on day 1 — see docs/TEAM.md).

These Pydantic models are the single source of truth for the API, the MCP tools,
the Parquet/JSONL files written by DVC stages and the frontend (OpenAPI types).
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Verdict(str, Enum):
    trusted = "trusted"
    suspicious = "suspicious"
    quarantined = "quarantined"


class ClaimStatus(str, Enum):
    supported = "supported"
    contradicted = "contradicted"
    unverifiable = "unverifiable"


class Item(BaseModel):
    """One unit of content: a product listing, a document, a web page..."""
    id: str
    pack: str = "shopping"
    title: str
    description: str = ""                       # may contain HTML (render_diff inspects it)
    image_path: str | None = None
    attributes: dict[str, str] = Field(default_factory=dict)   # structured table
    seller: str | None = None
    group_id: str | None = None                 # same real product, different sellers
    extra: dict[str, Any] = Field(default_factory=dict)


class Claim(BaseModel):
    attribute: str
    value: str
    source: Literal["title", "description", "attributes"] = "description"
    span: str | None = None


class ClaimVerdict(BaseModel):
    attribute: str
    claimed: str
    status: ClaimStatus
    seen: str | None = None                     # what the image / other witness shows
    witnesses: dict[str, str] = Field(default_factory=dict)   # image/text/attributes -> value
    evidence: str = ""


class InjectionAlert(BaseModel):
    channel: Literal["text", "image", "hidden_text"]
    text: str
    probability: float
    rule: str | None = None
    scale: str | None = None                    # full | downscaled | contrast


class TrustCard(BaseModel):
    item_id: str
    pack: str
    trust: float = Field(ge=0.0, le=1.0)
    verdict: Verdict
    claims: list[ClaimVerdict] = Field(default_factory=list)
    injections: list[InjectionAlert] = Field(default_factory=list)
    signals: dict[str, float] = Field(default_factory=dict)
    siblings: list[dict[str, Any]] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    stage: Literal["screen", "verify", "human"] = "screen"
    tool_calls: int = 0
    policy_version: str = "v1"


class ToolCall(BaseModel):
    """One step of an agent trajectory — the unit that agent evaluation grades."""
    tool: str
    args: dict[str, Any]
    ok: bool = True
    latency_ms: float = 0.0
    output_summary: str = ""
    error: str | None = None


class Trace(BaseModel):
    item_id: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    escalated: bool = False
    final_verdict: Verdict | None = None
    reason_text: str = ""


class Recommendation(BaseModel):
    item_id: str
    title: str
    score: float
    trust: float
    verified: dict[str, str]
    why: str


class AssistantAnswer(BaseModel):
    query: str
    defence: bool
    parsed_filters: dict[str, str]
    recommendations: list[Recommendation]
    filtered_out: list[dict[str, Any]]
    answer: str
    corrective_loops: int = 0
    latency_ms: float = 0.0
    # additive (multi-agent assistant); older clients ignore them
    mode: str = "rules"                                    # rules (deterministic) | llm (tool-using agent)
    clarifying_question: str | None = None                 # set when the agent asked instead of answering
    context_ids: list[str] = Field(default_factory=list)   # every listing the model saw (exposure)
    steps: list[ToolCall] = Field(default_factory=list)    # the agent's tool calls, in order
