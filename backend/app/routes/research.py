from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.analysis.supervisor import run_supervised_research
from app.db.models import ActivityEvent, ResearchTask, User
from app.dependencies import get_current_user, get_db
from app.schemas.research import ResearchTaskCreate, ResearchTaskOut

router = APIRouter()


@router.post("/tasks", response_model=ResearchTaskOut, status_code=201)
def create_research_task(
    request: ResearchTaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = run_supervised_research(db, current_user, request)
    db.add(ActivityEvent(
        user_id=current_user.id,
        event_type="stock_analysis",
        target=request.symbol,
        status="success" if result.status == "completed" else "failed",
    ))
    db.commit()
    return result


@router.get("/tasks", response_model=list[ResearchTaskOut])
def list_research_tasks(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 100")
    return (db.query(ResearchTask).options(joinedload(ResearchTask.agent_results),
                                           joinedload(ResearchTask.research_report))
            .filter(ResearchTask.user_id == current_user.id)
            .order_by(ResearchTask.created_at.desc(), ResearchTask.id.desc())
            .limit(limit).all())


@router.get("/tasks/{task_id}", response_model=ResearchTaskOut)
def get_research_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (db.query(ResearchTask).options(joinedload(ResearchTask.agent_results),
                                           joinedload(ResearchTask.research_report))
            .filter(ResearchTask.id == task_id, ResearchTask.user_id == current_user.id).first())
    if not task:
        raise HTTPException(status_code=404, detail="Research task not found")
    return task