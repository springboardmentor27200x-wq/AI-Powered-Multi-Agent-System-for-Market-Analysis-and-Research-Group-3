import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


ALLOWED_INTENTS = (
    "METRIC_EXPLANATION",
    "FUNDAMENTAL_EXPLANATION",
    "TECHNICAL_EXPLANATION",
    "NEWS_SENTIMENT_EXPLANATION",
    "RISK_EXPLANATION",
    "COMPREHENSIVE_REPORT_SUMMARY",
    "REPORT_COMPARISON",
    "HISTORICAL_RESEARCH_RETRIEVAL",
    "COMPANY_COMPARISON",
    "RECENT_FINANCIAL_INFO",
    "GENERAL_TERMINOLOGY",
    "APP_NAVIGATION",
    "FOLLOW_UP",
    "UNSUPPORTED_OR_AMBIGUOUS",
)

IntentLiteral = Literal[
    "METRIC_EXPLANATION",
    "FUNDAMENTAL_EXPLANATION",
    "TECHNICAL_EXPLANATION",
    "NEWS_SENTIMENT_EXPLANATION",
    "RISK_EXPLANATION",
    "COMPREHENSIVE_REPORT_SUMMARY",
    "REPORT_COMPARISON",
    "HISTORICAL_RESEARCH_RETRIEVAL",
    "COMPANY_COMPARISON",
    "RECENT_FINANCIAL_INFO",
    "GENERAL_TERMINOLOGY",
    "APP_NAVIGATION",
    "FOLLOW_UP",
    "UNSUPPORTED_OR_AMBIGUOUS",
]


class AssistantContextHint(BaseModel):
    page_id: Optional[str] = Field(default="overview", max_length=64)
    stock_id: Optional[int] = Field(default=None, ge=1)
    comparison_stock_id: Optional[int] = Field(default=None, ge=1)
    exchange: Optional[str] = Field(default=None, max_length=16)
    analysis_period: Optional[str] = Field(default="1y", max_length=16)
    workflow_id: Optional[str] = Field(default=None, max_length=64)
    secondary_workflow_id: Optional[str] = Field(default=None, max_length=64)
    result_id: Optional[int] = Field(default=None, ge=1)
    metric_id: Optional[str] = Field(default=None, max_length=64)
    document_id: Optional[int] = Field(default=None, ge=1)
    is_historical: bool = Field(default=False)


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=180)
    context: Optional[AssistantContextHint] = None


class MessageCreateRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    context: Optional[AssistantContextHint] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    allow_external_refresh: bool = Field(default=False)


class IntentClassificationSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: IntentLiteral
    rationale: str = Field(..., min_length=3, max_length=240)
    target_metric_or_term: Optional[str] = Field(default=None, max_length=80)
    comparison_target: Optional[str] = Field(default=None, max_length=80)


class AssistantGeminiOutputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_text: str = Field(..., min_length=20, max_length=3200)
    suggested_followups: List[str] = Field(default_factory=list, max_length=4)


class EvidenceReferenceItem(BaseModel):
    evidence_id: str
    source_type: str
    label: str
    timestamp: Optional[str] = None
    url: Optional[str] = None


class AssistantResponseContract(BaseModel):
    answer_text: str
    resolved_intent: str
    authoritative_context: Dict[str, Any]
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    source_timestamps: Dict[str, Optional[str]] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    model_name: str = "None"
    ai_available: bool = False
    execution_status: str = "COMPLETED"
    suggested_followups: List[str] = Field(default_factory=list)
    tools_executed: List[Dict[str, Any]] = Field(default_factory=list)
    execution_duration_ms: Optional[int] = None
    timing_breakdown: Optional[Dict[str, int]] = None
    fast_path_used: bool = False
    fast_path_reason: Optional[str] = None
    token_usage: Optional[Dict[str, Optional[int]]] = None
    fallback_used: bool = False
    error_category: Optional[str] = None


class ConversationSummarySchema(BaseModel):
    conversation_uid: str
    title: str
    stock_id: Optional[int] = None
    last_intent: Optional[str] = None
    message_count: int = 0
    created_at: datetime.datetime
    updated_at: datetime.datetime


class MessageRecordSchema(BaseModel):
    id: int
    role: str
    content: str
    resolved_intent: Optional[str] = None
    context_snapshot: Optional[Dict[str, Any]] = None
    evidence_references: Optional[List[Dict[str, Any]]] = None
    execution_metadata: Optional[Dict[str, Any]] = None
    status: str
    created_at: datetime.datetime


class ConversationDetailSchema(BaseModel):
    conversation_uid: str
    title: str
    stock_id: Optional[int] = None
    last_intent: Optional[str] = None
    created_at: datetime.datetime
    updated_at: datetime.datetime
    messages: List[MessageRecordSchema] = Field(default_factory=list)
