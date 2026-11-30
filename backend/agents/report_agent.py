def build_report(tasks, sprint=None):
    from .progress_monitor import monitor
    status_rows = monitor(tasks)
    report = {
        "sprint": sprint,
        "summary": status_rows,
        "completed_tasks": [{"id": t["id"], "title": t["title"]} for t in tasks if t["status"] == "COMPLETED"],
        "pending_tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in tasks if t["status"] != "COMPLETED"],
        "blocked_tasks": [{"id": t["id"], "title": t["title"]} for t in tasks if t["status"] == "BLOCKED"],
        "overdue_tasks": status_rows["overdue_tasks"],
        "in_progress_tasks": [{"id": t["id"], "title": t["title"]} for t in tasks if t["status"] == "IN_PROGRESS"],
        "recent_task_changes": sorted(
            [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "status": t["status"],
                    "updated_at": t.get("updated_at"),
                }
                for t in tasks
                if t.get("updated_at")
            ],
            key=lambda item: str(item["updated_at"]),
            reverse=True,
        )[:10],
        "recommended_next_actions": (
            ["Resolve blocked tasks before dependent work starts."]
            if status_rows["blocked"]
            else ["Continue the highest-priority unblocked task."]
        ) + (
            ["Review overdue deadlines and update estimates."]
            if status_rows["overdue"]
            else []
        ),
    }
    return report

