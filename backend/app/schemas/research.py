from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ResearchTaskCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    range_mode: Literal["since_year", "last_years", "current_year", "calendar_year", "month",
                        "today", "yesterday", "last_week", "last_month", "last_3_months"] = "since_year"
    start_year: int = Field(default=2015, ge=2010)
    years: int = Field(default=5, ge=1, le=100)
    year: int | None = Field(default=None, ge=2010)
    month: int | None = Field(default=None, ge=1, le=12)
    force_exchange: bool = False


class AgentResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    agent_name: str
    attempt: int
    status: str
    result_json: dict | None = None
    error_message: str | None = None


class ResearchReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    title: str
    executive_summary: str | None = None
    report_json: dict | None = None
    generated_at: datetime | None = None


class ResearchTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    symbol: str
    market: str | None = None
    currency: str | None = None
    range_mode: str
    start_date: date | None = None
    end_date: date | None = None
    status: str
    error_message: str | None = None
    created_at: datetime
    agent_results: list[AgentResultOut] = Field(default_factory=list)
    research_report: ResearchReportOut | None = None
