"""Persistence for Milestone 3 (workflow progress and reports). All database access for the supervisor
goes through here, which keeps the PostgreSQL migration to one file for this milestone."""
from __future__ import annotations

from typing import Optional

from app.models import RESEARCH_REPORTS, RESEARCH_TASKS, utcnow


class ResearchStore:
    def __init__(self, db):
        self.db = db

    def save_workflow(self, task_id, doc: dict) -> None:
        self.db[RESEARCH_TASKS].update_one({"_id": task_id}, {"$set": {"workflow": doc}})

    def get_workflow(self, task_id) -> Optional[dict]:
        task = self.db[RESEARCH_TASKS].find_one({"_id": task_id})
        return (task or {}).get("workflow")

    def finish_task(self, task_id, status: str) -> None:
        self.db[RESEARCH_TASKS].update_one({"_id": task_id}, {"$set": {"status": status, "completed_at": utcnow()}})

    def save_report(self, task_id, report: dict, markdown: str) -> None:
        """One report per task: running the research again replaces it (unique index on task_id)."""
        doc = {"task_id": task_id, "report_content": markdown, "summary": report["executive_summary"]["text"],
               "limitations": report["limitations"], "report_json": report, "created_at": utcnow(),
               "generated_by": report["executive_summary"]["generated_by"],
               "completeness": report["completeness"]}
        self.db[RESEARCH_REPORTS].replace_one({"task_id": task_id}, doc, upsert=True)

    def get_report(self, task_id) -> Optional[dict]:
        return self.db[RESEARCH_REPORTS].find_one({"task_id": task_id})
