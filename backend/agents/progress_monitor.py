from datetime import date

def monitor(tasks):
    today = date.today()
    completed = sum(1 for task in tasks if task["status"] == "COMPLETED")
    in_progress = sum(1 for task in tasks if task["status"] == "IN_PROGRESS")
    pending = sum(1 for task in tasks if task["status"] != "COMPLETED")
    blocked = [task for task in tasks if task["status"] == "BLOCKED"]
    overdue = []
    for task in tasks:
        if task["due_date"] and task["status"] != "COMPLETED" and task["due_date"] < today:
            overdue.append(task)
    total = len(tasks)
    return {
        "total": total,
        "completed": completed,
        "in_progress": in_progress,
        "pending": pending,
        "blocked": len(blocked),
        "overdue": len(overdue),
        "completion_percentage": round((completed / total * 100) if total else 0, 1),
        "blocked_tasks": [{"id": t["id"], "title": t["title"]} for t in blocked],
        "overdue_tasks": [{"id": t["id"], "title": t["title"]} for t in overdue],
    }

