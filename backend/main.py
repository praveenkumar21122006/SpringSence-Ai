import csv
import io
import json
from datetime import datetime
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from backend.database.db import engine, get_db, ensure_schema_updates
from backend.database.models import Base, Project, Sprint, Task, Subtask, Dependency, SprintRevision, AgentExecution, AgentEvent
from backend.schemas import ProjectCreate, ProjectOut, TaskCreate, TaskUpdate, TaskOut, SprintCreate, PlanRequest, SettingsUpdate, DependencyCreate
from backend.agents.orchestrator import generate_plan, add_event
from backend.agents.progress_monitor import monitor
from backend.agents.report_agent import build_report
from backend.agents.sprint_planner import plan_sprint, build_alternative_plan
from backend.agents.dependency_analyzer import find_downstream_tasks, validate_dependencies

Base.metadata.create_all(bind=engine)
ensure_schema_updates()

app = FastAPI(title="SprintSense AI", version="1.0.0")
VALID_STATUSES = {"TODO", "IN_PROGRESS", "BLOCKED", "COMPLETED"}
VALID_PRIORITIES = {"Critical", "High", "Medium", "Low"}
SETTINGS_FILE = Path(__file__).resolve().parent.parent / "sprintsense_settings.json"
if not SETTINGS_FILE.exists():
    SETTINGS_FILE.write_text(json.dumps({"sprint_duration": 7, "daily_hours": 8, "default_estimation": 2}), encoding="utf-8")


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(__import__("sqlalchemy").text("SELECT 1"))
    return {"status": "ok", "database": "connected", "active_agent_engine": "Rule-Based Engine"}


@app.get("/api/projects", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.id.desc()).all()

@app.post("/api/projects", response_model=ProjectOut)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(422, "Project name is required")
    if payload.start_date and payload.end_date and payload.end_date < payload.start_date:
        raise HTTPException(422, "End date must be on or after start date")
    project = Project(
        name=name,
        description=payload.description.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        sprint_duration=payload.sprint_duration,
    )
    db.add(project); db.flush()
    if payload.start_date:
        duration = payload.sprint_duration
        sprint_end = payload.end_date or (payload.start_date + timedelta(days=duration - 1))
        sprint = Sprint(
            project_id=project.id,
            name=f"{name} - Initial Sprint",
            start_date=payload.start_date,
            end_date=sprint_end,
            capacity_hours=payload.sprint_duration * 8,
            status="PROPOSED",
        )
        db.add(sprint)
    db.commit(); db.refresh(project)
    return project

@app.get("/api/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project: raise HTTPException(404, "Project not found")
    return project

@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, confirmed: bool = Query(False), db: Session = Depends(get_db)):
    if not confirmed: raise HTTPException(400, "Destructive operation requires confirmation")
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project: raise HTTPException(404, "Project not found")
    db.delete(project); db.commit()
    return {"deleted": True}


@app.get("/api/projects/{project_id}/tasks", response_model=list[TaskOut])
def list_tasks(project_id: int, db: Session = Depends(get_db)):
    if not db.query(Project).filter(Project.id == project_id).first(): raise HTTPException(404, "Project not found")
    return db.query(Task).filter(Task.project_id == project_id).order_by(Task.id).all()

@app.get("/api/projects/{project_id}/dependencies")
def list_dependencies(project_id: int, db: Session = Depends(get_db)):
    if not db.query(Project).filter(Project.id == project_id).first():
        raise HTTPException(404, "Project not found")
    rows = db.query(Dependency).join(Task, Dependency.task_id == Task.id).filter(Task.project_id == project_id).all()
    affected = set()
    dependencies = [{"task_id": r.task_id, "depends_on_task_id": r.depends_on_task_id,
                     "reason": r.reason, "status": r.status} for r in rows]
    blocked = db.query(Task).filter(Task.project_id == project_id, Task.status == "BLOCKED").all()
    for task in blocked:
        affected.update(find_downstream_tasks(task.id, dependencies))
    return {"dependencies": dependencies, "blocked_task_ids": [task.id for task in blocked],
            "affected_task_ids": sorted(affected)}

@app.post("/api/projects/{project_id}/dependencies")
def create_dependency(project_id: int, payload: DependencyCreate, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    task = db.query(Task).filter(Task.id == payload.task_id, Task.project_id == project_id).first()
    parent = db.query(Task).filter(Task.id == payload.depends_on_task_id, Task.project_id == project_id).first()
    if not task or not parent:
        raise HTTPException(404, "Dependency task not found in this project")
    existing = db.query(Dependency).join(Task, Dependency.task_id == Task.id).filter(Task.project_id == project_id).all()
    dependencies = [{
        "task_id": row.task_id,
        "depends_on_task_id": row.depends_on_task_id,
    } for row in existing]
    dependencies.append({"task_id": payload.task_id, "depends_on_task_id": payload.depends_on_task_id})
    task_ids = {row.id for row in db.query(Task).filter(Task.project_id == project_id).all()}
    try:
        validate_dependencies(dependencies, task_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    duplicate = db.query(Dependency).filter(
        Dependency.task_id == payload.task_id,
        Dependency.depends_on_task_id == payload.depends_on_task_id,
    ).first()
    if duplicate:
        raise HTTPException(409, "Dependency already exists")
    dependency = Dependency(
        task_id=payload.task_id,
        depends_on_task_id=payload.depends_on_task_id,
        reason=payload.reason.strip(),
        status="CONFIRMED",
    )
    db.add(dependency); db.commit(); db.refresh(dependency)
    return {"id": dependency.id, "task_id": dependency.task_id,
            "depends_on_task_id": dependency.depends_on_task_id,
            "reason": dependency.reason, "status": dependency.status}

@app.post("/api/projects/{project_id}/tasks", response_model=TaskOut)
def create_task(project_id: int, payload: TaskCreate, db: Session = Depends(get_db)):
    if not db.query(Project).filter(Project.id == project_id).first(): raise HTTPException(404, "Project not found")
    if payload.status not in VALID_STATUSES: raise HTTPException(422, "Invalid task status")
    if payload.priority not in VALID_PRIORITIES: raise HTTPException(422, "Invalid priority")
    task = Task(project_id=project_id, **payload.model_dump())
    db.add(task); db.commit(); db.refresh(task)
    return task

@app.get("/api/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(404, "Task not found")
    return task

@app.patch("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(404, "Task not found")
    previous_status = task.status
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in VALID_STATUSES: raise HTTPException(422, "Invalid task status")
    if changes.get("status") == "BLOCKED":
        reason = (changes.get("block_reason") or "").strip()
        if not reason:
            raise HTTPException(422, "A blocking reason is required")
    elif "status" in changes:
        task.block_reason = None
    if "priority" in changes and changes["priority"] not in VALID_PRIORITIES: raise HTTPException(422, "Invalid priority")
    if "sprint_id" in changes:
        sprint = db.query(Sprint).filter(Sprint.id == changes["sprint_id"], Sprint.project_id == task.project_id).first()
        if changes["sprint_id"] is not None and not sprint: raise HTTPException(404, "Sprint not found in project")
    for key, value in changes.items():
        setattr(task, key, value)
    task.updated_at = datetime.utcnow()
    db.commit(); db.refresh(task)

    status_changed = "status" in changes and previous_status != task.status
    if status_changed:
        execution = AgentExecution(execution_type="TASK_STATUS_CHANGE", status="COMPLETED",
                                   result_summary=f"{task.title}: {previous_status} -> {task.status}",
                                   completed_at=datetime.utcnow())
        db.add(execution); db.flush()
        db.add(AgentEvent(
            execution_id=execution.id,
            agent_name="AUDIT_SERVICE",
            action="TASK_STATUS_CHANGED",
            input_summary=f"Task {task.id}",
            output_summary=(
                f"Previous status: {previous_status}; New status: {task.status}"
                + (f"; Blocking reason: {task.block_reason}" if task.status == "BLOCKED" else "")
            ),
            status="COMPLETED",
        ))
        db.commit()

    if status_changed and task.status == "BLOCKED":
        sprint = db.query(Sprint).filter(
            Sprint.project_id == task.project_id
        ).order_by(Sprint.id.desc()).first()
        if sprint:
            existing_pending = db.query(SprintRevision).filter(
                SprintRevision.sprint_id == sprint.id,
                SprintRevision.approval_status == "PENDING",
            ).count()
            if existing_pending:
                return task
            previous = json.loads(sprint.plan_json or "{}")
            tasks = db.query(Task).filter(Task.project_id == task.project_id).all()
            deps = [
                {"task_id": d.task_id, "depends_on_task_id": d.depends_on_task_id}
                for d in db.query(Dependency)
                .join(Task, Dependency.task_id == Task.id)
                .filter(Task.project_id == task.project_id)
                .all()
            ]
            affected_ids = find_downstream_tasks(task.id, deps)
            affected_tasks = [t.title for t in tasks if t.id in affected_ids]
            task_dicts = [{
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "estimated_hours": t.estimated_hours,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "block_reason": t.block_reason,
            } for t in tasks]
            duration = (sprint.end_date - sprint.start_date).days + 1
            daily_hours = sprint.capacity_hours / duration
            proposed = build_alternative_plan(
                task_dicts,
                sprint.start_date,
                duration,
                daily_hours,
                deps,
                task.id,
            )
            alternative_tasks = proposed["alternative_tasks"]
            proposed["affected_task_ids"] = affected_ids
            proposed["affected_tasks"] = affected_tasks
            proposed["alternative_tasks"] = alternative_tasks
            revision = SprintRevision(sprint_id=sprint.id, previous_plan=json.dumps(previous), proposed_plan=json.dumps(proposed),
                                      change_reason=f"Task '{task.title}' became blocked; {len(affected_ids)} downstream task(s) may be affected. Continue with alternative unblocked work.",
                                      approval_status="PENDING")
            db.add(revision); db.flush()
            replan_execution = AgentExecution(execution_type="ADAPTIVE_REPLANNING", status="WAITING_FOR_APPROVAL",
                                              result_summary=f"Proposed revision for blocked task {task.id}")
            db.add(replan_execution); db.flush()
            db.add(AgentEvent(
                execution_id=replan_execution.id,
                agent_name="ADAPTIVE_REPLANNING",
                action="CREATED_REVISION",
                input_summary=f"Blocked task {task.id}",
                output_summary=f"Affected tasks: {affected_tasks or 'none'}; alternatives: {alternative_tasks}",
                status="WAITING_FOR_APPROVAL",
            ))
            db.commit()
    return task

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int, confirmed: bool = Query(False), db: Session = Depends(get_db)):
    if not confirmed: raise HTTPException(400, "Destructive operation requires confirmation")
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task: raise HTTPException(404, "Task not found")
    db.delete(task); db.commit()
    return {"deleted": True}


@app.post("/api/agent/plan")
def agent_plan(payload: PlanRequest, db: Session = Depends(get_db)):
    try:
        return generate_plan(db, payload.project_id, payload.text, payload.start_date, payload.duration_days, payload.daily_hours)
    except LookupError as exc: raise HTTPException(404, str(exc))
    except ValueError as exc: raise HTTPException(422, str(exc))

@app.get("/api/agent/executions")
def executions(db: Session = Depends(get_db)):
    rows = db.query(AgentExecution).order_by(AgentExecution.id.desc()).all()
    return [{"id": r.id, "execution_type": r.execution_type, "status": r.status, "result_summary": r.result_summary,
             "error_summary": r.error_summary, "started_at": r.started_at, "completed_at": r.completed_at} for r in rows]

@app.get("/api/agent/executions/{execution_id}")
def execution_detail(execution_id: int, db: Session = Depends(get_db)):
    row = db.query(AgentExecution).filter(AgentExecution.id == execution_id).first()
    if not row: raise HTTPException(404, "Execution not found")
    return {"id": row.id, "execution_type": row.execution_type, "status": row.status,
            "result_summary": row.result_summary, "error_summary": row.error_summary,
            "started_at": row.started_at, "completed_at": row.completed_at}

@app.get("/api/agent/executions/{execution_id}/events")
def execution_events(execution_id: int, db: Session = Depends(get_db)):
    rows = db.query(AgentEvent).filter(AgentEvent.execution_id == execution_id).order_by(AgentEvent.created_at).all()
    return [{"id": r.id, "agent_name": r.agent_name, "action": r.action, "input_summary": r.input_summary,
             "output_summary": r.output_summary, "status": r.status, "created_at": r.created_at} for r in rows]

@app.get("/api/agent/events")
def all_agent_events(db: Session = Depends(get_db)):
    rows = db.query(AgentEvent).order_by(AgentEvent.created_at.desc()).limit(100).all()
    return [{"id": r.id, "execution_id": r.execution_id, "agent_name": r.agent_name,
             "action": r.action, "input_summary": r.input_summary,
             "output_summary": r.output_summary, "status": r.status,
             "created_at": r.created_at} for r in rows]


@app.get("/api/sprints")
def list_sprints(db: Session = Depends(get_db)):
    rows = db.query(Sprint).order_by(Sprint.id.desc()).all()
    return [{"id": r.id, "project_id": r.project_id, "name": r.name, "start_date": r.start_date,
             "end_date": r.end_date, "capacity_hours": r.capacity_hours, "status": r.status,
             "plan": json.loads(r.plan_json or "{}")} for r in rows]

@app.post("/api/sprints")
def create_sprint(payload: SprintCreate, db: Session = Depends(get_db)):
    if not db.query(Project).filter(Project.id == payload.project_id).first(): raise HTTPException(404, "Project not found")
    sprint = Sprint(project_id=payload.project_id, name=payload.name, start_date=payload.start_date,
                    end_date=payload.start_date + timedelta(days=payload.duration_days - 1),
                    capacity_hours=payload.capacity_hours, status="PROPOSED")
    db.add(sprint); db.commit(); db.refresh(sprint)
    return {"id": sprint.id, "project_id": sprint.project_id, "name": sprint.name, "status": sprint.status}

@app.get("/api/sprints/{sprint_id}")
def get_sprint(sprint_id: int, db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    tasks = db.query(Task).filter(Task.sprint_id == sprint_id).all()
    return {"id": sprint.id, "project_id": sprint.project_id, "name": sprint.name, "start_date": sprint.start_date,
            "end_date": sprint.end_date, "capacity_hours": sprint.capacity_hours, "status": sprint.status,
            "plan": json.loads(sprint.plan_json or "{}"), "tasks": [{"id": t.id, "title": t.title, "status": t.status} for t in tasks]}

@app.post("/api/sprints/{sprint_id}/approve")
def approve_sprint(sprint_id: int, db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    if sprint.status == "APPROVED": raise HTTPException(409, "Sprint is already approved")
    plan = json.loads(sprint.plan_json or "{}")
    for item in plan.get("schedule", []):
        task = db.query(Task).filter(Task.id == item["task_id"]).first()
        if task:
            task.sprint_id = sprint.id
    sprint.status = "APPROVED"; db.commit()
    exec = db.query(AgentExecution).order_by(AgentExecution.id.desc()).first()
    if exec:
        add_event(db, exec.id, "APPROVAL_SERVICE", "Approved plan", f"Sprint {sprint_id}", "Approved plan applied")
        exec.status = "COMPLETED"; exec.completed_at = __import__("datetime").datetime.utcnow(); db.commit()
    return {"approved": True, "sprint_id": sprint_id}

@app.post("/api/sprints/{sprint_id}/reject")
def reject_sprint(sprint_id: int, db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    if sprint.status == "APPROVED": raise HTTPException(409, "Approved sprint cannot be rejected")
    sprint.status = "REJECTED"; db.commit()
    return {"rejected": True, "sprint_id": sprint_id}

@app.post("/api/sprints/{sprint_id}/replan")
def replan_sprint(sprint_id: int, db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    revision = db.query(SprintRevision).filter(SprintRevision.sprint_id == sprint_id, SprintRevision.approval_status == "PENDING").order_by(SprintRevision.id.desc()).first()
    if not revision:
        raise HTTPException(409, "No pending revision is available")
    return {"revision_id": revision.id, "previous_plan": json.loads(revision.previous_plan),
            "proposed_plan": json.loads(revision.proposed_plan), "change_reason": revision.change_reason,
            "approval_status": revision.approval_status}


@app.post("/api/sprints/{sprint_id}/revisions/{revision_id}/approve")
def approve_revision(sprint_id: int, revision_id: int, db: Session = Depends(get_db)):
    revision = db.query(SprintRevision).filter(SprintRevision.id == revision_id, SprintRevision.sprint_id == sprint_id).first()
    if not revision: raise HTTPException(404, "Revision not found")
    if revision.approval_status != "PENDING": raise HTTPException(409, "Revision is no longer pending")
    revision.approval_status = "APPROVED"
    revision.approved_at = __import__("datetime").datetime.utcnow()
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if sprint:
        sprint.plan_json = revision.proposed_plan
        sprint.status = "APPROVED"
        proposed = json.loads(revision.proposed_plan)
        for scheduled in proposed.get("schedule", []):
            task = db.query(Task).filter(Task.id == scheduled["task_id"], Task.project_id == sprint.project_id).first()
            if task:
                task.sprint_id = sprint.id
    execution = AgentExecution(execution_type="APPROVAL_SERVICE", status="COMPLETED",
                               result_summary=f"Revision {revision_id} approved",
                               completed_at=datetime.utcnow())
    db.add(execution); db.flush()
    db.add(AgentEvent(execution_id=execution.id, agent_name="APPROVAL_SERVICE",
                      action="APPROVED_REVISION", input_summary=f"Revision {revision_id}",
                      output_summary="Revision persisted and proposed plan applied",
                      status="COMPLETED"))
    db.commit()
    return {"approved": True, "revision_id": revision_id}

@app.post("/api/sprints/{sprint_id}/revisions/{revision_id}/reject")
def reject_revision(sprint_id: int, revision_id: int, db: Session = Depends(get_db)):
    revision = db.query(SprintRevision).filter(SprintRevision.id == revision_id, SprintRevision.sprint_id == sprint_id).first()
    if not revision: raise HTTPException(404, "Revision not found")
    if revision.approval_status != "PENDING": raise HTTPException(409, "Revision is no longer pending")
    revision.approval_status = "REJECTED"
    execution = AgentExecution(execution_type="APPROVAL_SERVICE", status="COMPLETED",
                               result_summary=f"Revision {revision_id} rejected",
                               completed_at=datetime.utcnow())
    db.add(execution); db.flush()
    db.add(AgentEvent(execution_id=execution.id, agent_name="APPROVAL_SERVICE",
                      action="REJECTED_REVISION", input_summary=f"Revision {revision_id}",
                      output_summary="Revision rejected; existing plan remains unchanged",
                      status="COMPLETED"))
    db.commit()
    return {"rejected": True, "revision_id": revision_id}


@app.get("/api/reports/daily")
def daily_report(db: Session = Depends(get_db)):
    project = db.query(Project).order_by(Project.id.desc()).first()
    if not project: return build_report([], None)
    tasks = db.query(Task).filter(Task.project_id == project.id).all()
    sprint = db.query(Sprint).filter(Sprint.project_id == project.id).order_by(Sprint.id.desc()).first()
    return build_report([{"id": t.id, "title": t.title, "status": t.status, "due_date": t.due_date, "updated_at": t.updated_at.isoformat() if t.updated_at else None} for t in tasks],
                        {"id": sprint.id, "name": sprint.name} if sprint else None)

@app.get("/api/reports/sprint/{sprint_id}")
def sprint_report(sprint_id: int, db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    tasks = db.query(Task).filter(Task.sprint_id == sprint_id).all()
    if not tasks:
        tasks = db.query(Task).filter(Task.project_id == sprint.project_id).all()
    return build_report([{"id": t.id, "title": t.title, "status": t.status, "due_date": t.due_date, "updated_at": t.updated_at.isoformat() if t.updated_at else None} for t in tasks],
                        {"id": sprint.id, "name": sprint.name})

@app.get("/api/reports/export/{sprint_id}")
def export_report(sprint_id: int, format: str = Query("json"), db: Session = Depends(get_db)):
    sprint = db.query(Sprint).filter(Sprint.id == sprint_id).first()
    if not sprint: raise HTTPException(404, "Sprint not found")
    tasks = db.query(Task).filter(Task.sprint_id == sprint_id).all()
    if not tasks:
        tasks = db.query(Task).filter(Task.project_id == sprint.project_id).all()
    report = build_report([{"id": t.id, "title": t.title, "status": t.status, "due_date": t.due_date, "updated_at": t.updated_at.isoformat() if t.updated_at else None} for t in tasks],
                          {"id": sprint.id, "name": sprint.name})
    if format.lower() == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["type", "id", "title", "status"])
        for row in report["completed_tasks"]:
            writer.writerow(["completed", row["id"], row["title"], "COMPLETED"])
        for row in report["pending_tasks"]:
            writer.writerow(["pending", row["id"], row["title"], row["status"]])
        buffer.seek(0)
        return StreamingResponse(io.StringIO(buffer.getvalue()), media_type="text/csv",
                                 headers={"Content-Disposition": f"attachment; filename=sprint-{sprint_id}-report.csv"})
    if format.lower() != "json": raise HTTPException(400, "Format must be json or csv")
    return report


@app.get("/api/settings")
def get_settings():
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))

@app.put("/api/settings")
def update_settings(payload: SettingsUpdate):
    SETTINGS_FILE.write_text(json.dumps(payload.model_dump()), encoding="utf-8")
    return payload.model_dump()


@app.post("/api/sample/load")
def load_sample(db: Session = Depends(get_db)):
    existing = db.query(Project).filter(Project.name == "Student Portal Development").first()
    if existing:
        return {"loaded": False, "project_id": existing.id, "message": "Sample project already exists"}
    project = Project(name="Student Portal Development", description="Development of a student portal.")
    db.add(project); db.flush()
    names = [
        ("Fix login validation", "TODO", "High", 3),
        ("Implement password reset", "TODO", "High", 5),
        ("Improve dashboard loading speed", "TODO", "Medium", 4),
        ("Add student profile editing", "TODO", "Medium", 4),
        ("Test login and registration", "TODO", "High", 3),
        ("Fix mobile layout", "TODO", "Medium", 3),
        ("Add profile picture upload", "TODO", "Low", 3),
        ("Validate student information", "TODO", "Medium", 2),
    ]
    tasks = []
    for title, status, priority, hours in names:
        task = Task(project_id=project.id, title=title, description=title + ".", status=status, priority=priority, estimated_hours=hours)
        db.add(task); db.flush(); tasks.append(task)
    dependencies = [
        (tasks[4].id, tasks[0].id, "Login testing follows login implementation."),
        (tasks[4].id, tasks[1].id, "Registration testing also covers password reset."),
        (tasks[6].id, tasks[3].id, "Profile upload builds on profile editing."),
    ]
    for task_id, parent_id, reason in dependencies:
        db.add(Dependency(task_id=task_id, depends_on_task_id=parent_id, reason=reason))
    db.commit()
    return {"loaded": True, "project_id": project.id}


@app.get("/api/dashboard/{project_id}")
def dashboard(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project: raise HTTPException(404, "Project not found")
    tasks = db.query(Task).filter(Task.project_id == project_id).all()
    sprint = db.query(Sprint).filter(Sprint.project_id == project_id).order_by(Sprint.id.desc()).first()
    events = db.query(AgentEvent).order_by(AgentEvent.created_at.desc()).limit(8).all()
    task_rows = [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority,
                  "estimated_hours": t.estimated_hours, "due_date": t.due_date,
                  "updated_at": t.updated_at.isoformat() if t.updated_at else None} for t in tasks]
    return {
        "project": {"id": project.id, "name": project.name},
        "sprint": {"id": sprint.id, "name": sprint.name, "status": sprint.status} if sprint else None,
        "metrics": monitor(task_rows),
        "recent_events": [{"agent_name": e.agent_name, "action": e.action, "status": e.status, "created_at": e.created_at} for e in events],
    }


frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

