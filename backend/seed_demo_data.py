from datetime import datetime
from app.db.database import SessionLocal
from app.models.models import (
    User, ResearchTask, AgentResult,
    SourceDocument, ResearchReport, SavedStock
)

db = SessionLocal()

try:
    user = db.query(User).filter(
        User.email == "demo@example.com"
    ).first()

    if not user:
        user = User(
            email="demo@example.com",
            password_hash="DEMO_ONLY_NOT_A_REAL_PASSWORD"
        )
        db.add(user)
        db.flush()

    task = db.query(ResearchTask).filter(
        ResearchTask.user_id == user.user_id,
        ResearchTask.ticker == "RELIANCE.NS"
    ).first()

    if not task:
        task = ResearchTask(
            user_id=user.user_id,
            ticker="RELIANCE.NS",
            market="NSE",
            requested_period="1y",
            status="demo"
        )
        db.add(task)
        db.flush()

    agents = [
        "Fundamental Analysis Agent",
        "Technical Analysis Agent",
        "News and Sentiment Agent",
        "Risk Analysis Agent"
    ]

    for name in agents:
        exists = db.query(AgentResult).filter(
            AgentResult.task_id == task.task_id,
            AgentResult.agent_name == name
        ).first()

        if not exists:
            db.add(AgentResult(
                task_id=task.task_id,
                agent_name=name,
                status="demo_placeholder",
                output_json={
                    "note": "DEMO DATA - AI agent not implemented yet"
                }
            ))

    source = db.query(SourceDocument).filter(
        SourceDocument.task_id == task.task_id
    ).first()

    if not source:
        db.add(SourceDocument(
            task_id=task.task_id,
            source_type="data_provider",
            title="Yahoo Finance - Demo Source",
            source_url="https://finance.yahoo.com/",
            content_hash="demo-placeholder"
        ))

    report = db.query(ResearchReport).filter(
        ResearchReport.task_id == task.task_id
    ).first()

    if not report:
        db.add(ResearchReport(
            task_id=task.task_id,
            report_content="DEMO DATA - Sample research report. No AI-generated analysis has been performed.",
            summary="Demonstration record for RELIANCE.NS.",
            limitations="Placeholder only. AI agents are planned for future milestones."
        ))

    saved = db.query(SavedStock).filter(
        SavedStock.user_id == user.user_id,
        SavedStock.ticker == "RELIANCE.NS"
    ).first()

    if not saved:
        db.add(SavedStock(
            user_id=user.user_id,
            ticker="RELIANCE.NS"
        ))

    db.commit()

    print("Demo records inserted successfully!")
    print("Users:", db.query(User).count())
    print("Research tasks:", db.query(ResearchTask).count())
    print("Agent results:", db.query(AgentResult).count())
    print("Source documents:", db.query(SourceDocument).count())
    print("Research reports:", db.query(ResearchReport).count())
    print("Saved stocks:", db.query(SavedStock).count())

except Exception:
    db.rollback()
    raise
finally:
    db.close()
