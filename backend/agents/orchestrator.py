import json
from datetime import date, timedelta
from sqlalchemy.orm import Session

from backend.database.models import Project, Sprint, Task, Subtask, Dependency, AgentExecution, AgentEvent
from .task_intake import extract_tasks
from .task_breakdown import breakdown_task
from .prioritizer import prioritize
from .dependency_analyzer import analyze_tasks, validate_dependencies
from .sprint_planner import plan_sprint


def add_event(db: Session, execution_id: int, agent: str, action: str, input_summary: str, output_summary: str, status="COMPLETED"):
    db.add(AgentEvent(
        execution_id=execution_id,
        agent_name=agent,
        action=action,
        input_summary=input_summary[:1000],
        output_summary=output_summary[:2000],
        status=status,
    ))

def generate_plan(db: Session, project_id: int, text: str, start_date: date, duration_days: int, daily_hours: float):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise LookupError("Project not found.")

    execution = AgentExecution(execution_type="SPRINT_PLAN", status="RUNNING")
    db.add(execution)
    db.commit()
    db.refresh(execution)

    try:
        extracted = extract_tasks(text)
        add_event(db, execution.id, "TASK_INTAKE", "Extracted tasks",
                  text[:500], f"Extracted {len(extracted['tasks'])} tasks")
        if extracted["security_event"]:
            add_event(db, execution.id, "SECURITY", "Logged untrusted instruction",
                      "Prompt-injection-like text detected", "No destructive instruction was executed")

        sprint = Sprint(
            project_id=project_id,
            name=f"Sprint {start_date}",
            start_date=start_date,
            end_date=start_date + timedelta(days=duration_days - 1),
            capacity_hours=daily_hours * duration_days,
            status="PROPOSED",
        )
        db.add(sprint)
        db.flush()

        created_tasks = []
        for index, item in enumerate(extracted["tasks"]):
            priority = prioritize(item, index)
            task = Task(
                project_id=project_id,
                sprint_id=None,
                title=item["title"],
                description=item["description"],
                priority=priority["priority"],
                status="TODO",
                estimated_hours=item["estimated_hours"],
            )
            db.add(task)
            db.flush()
            item["id"] = task.id
            created_tasks.append(task)
            for sub in breakdown_task(item):
                db.add(Subtask(
                    parent_task_id=task.id,
                    title=sub["title"],
                    description=sub["description"],
                    estimated_hours=sub["estimated_hours"],
                    acceptance_criteria=sub["acceptance_criteria"],
                ))

            add_event(db, execution.id, "TASK_BREAKDOWN", "Created subtasks",
                      task.title, "Suggested subtasks; no subtasks marked completed")
            add_event(db, execution.id, "PRIORITIZER", "Assigned priority",
                      task.title, f"{priority['priority']} ({priority['score']}): {priority['explanation']}")

        dependency_objects = analyze_tasks([{"id": t.id, "title": t.title} for t in created_tasks])
        validate_dependencies(dependency_objects, [t.id for t in created_tasks])
        for dep in dependency_objects:
            db.add(Dependency(
                task_id=dep["task_id"],
                depends_on_task_id=dep["depends_on_task_id"],
                reason=dep["reason"],
                status=dep["status"],
            ))

        task_dicts = [{
            "id": t.id, "title": t.title, "status": t.status,
            "priority": t.priority, "estimated_hours": t.estimated_hours,
        } for t in created_tasks]
        plan = plan_sprint(task_dicts, start_date, duration_days, daily_hours, dependency_objects)
        sprint.plan_json = json.dumps(plan)

        add_event(db, execution.id, "DEPENDENCY_ANALYZER", "Analyzed dependencies",
                  f"{len(created_tasks)} tasks", f"Found {len(dependency_objects)} confirmed dependencies")
        add_event(db, execution.id, "SPRINT_PLANNER", "Generated proposed schedule",
                  f"{duration_days}-day sprint", f"{len(plan['schedule'])} scheduled, {len(plan['unscheduled'])} unscheduled")
        add_event(db, execution.id, "APPROVAL_SERVICE", "Waiting for approval",
                  "Generated plan", "The plan has not been applied")

        execution.status = "WAITING_FOR_APPROVAL"
        execution.result_summary = json.dumps({"sprint_id": sprint.id, "task_count": len(created_tasks), "plan": plan})
        db.commit()
        db.refresh(sprint)
        return {"execution_id": execution.id, "sprint_id": sprint.id, "tasks": task_dicts, "plan": plan}
    except Exception as exc:
        execution.status = "FAILED"
        execution.error_summary = str(exc)
        db.commit()
        raise
