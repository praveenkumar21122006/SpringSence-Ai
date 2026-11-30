from datetime import timedelta

def plan_sprint(tasks, start_date, duration_days, daily_hours, dependencies):
    priority_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    total_capacity = daily_hours * duration_days
    parents = {dep["task_id"]: dep["depends_on_task_id"] for dep in dependencies}
    ordered = sorted(tasks, key=lambda t: (t["status"] == "COMPLETED", priority_rank.get(t["priority"], 2), t["id"]))

    schedule = []
    used = 0.0
    day = 0
    remaining_hours = daily_hours
    unscheduled = []
    for task in ordered:
        parent_id = parents.get(task["id"])
        if task["status"] == "COMPLETED":
            schedule.append({"task_id": task["id"], "title": task["title"], "status": "COMPLETED", "date": str(start_date)})
            continue
        if task["status"] == "BLOCKED":
            unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Task is currently blocked"})
            continue
        if parent_id:
            parent = next((t for t in tasks if t["id"] == parent_id), None)
            if parent and parent["status"] in ("TODO", "IN_PROGRESS", "BLOCKED"):
                unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Waiting for prerequisite"})
                continue
        hours = float(task["estimated_hours"])
        if used + hours > total_capacity:
            unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Sprint capacity exceeded"})
            continue
        if remaining_hours < hours:
            day += 1
            remaining_hours = daily_hours
        if day >= duration_days:
            unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Outside sprint duration"})
            continue
        scheduled_date = start_date + timedelta(days=day)
        schedule.append({"task_id": task["id"], "title": task["title"], "status": task["status"], "date": str(scheduled_date), "hours": hours})
        used += hours
        remaining_hours -= hours
    return {
        "schedule": schedule,
        "unscheduled": unscheduled,
        "capacity_hours": total_capacity,
        "scheduled_hours": used,
        "capacity_warning": used > total_capacity,
        "explanation": "Tasks are ordered by priority while completed work is preserved and prerequisite-blocked work is held.",
    }

def build_alternative_plan(tasks, start_date, duration_days, daily_hours, dependencies, blocked_task_id):
    dependency_map = {}
    for dep in dependencies:
        dependency_map.setdefault(dep["task_id"], []).append(dep["depends_on_task_id"])

    completed = [task for task in tasks if task["status"] == "COMPLETED"]
    blocked_ids = {task["id"] for task in tasks if task["status"] == "BLOCKED"}
    affected_ids = set(blocked_ids)

    def prerequisite_status(task_id):
        for parent_id in dependency_map.get(task_id, []):
            parent = next((task for task in tasks if task["id"] == parent_id), None)
            if parent and parent["status"] != "COMPLETED":
                return parent
        return None

    eligible = []
    waiting = []
    completed_ids = {task["id"] for task in completed}
    for task in tasks:
        if task["id"] in completed_ids or task["id"] in blocked_ids:
            continue
        parent = prerequisite_status(task["id"])
        if parent:
            waiting.append({
                "task_id": task["id"],
                "title": task["title"],
                "reason": f"Waiting for prerequisite '{parent['title']}'",
                "parent_task_id": parent["id"],
            })
        else:
            eligible.append(task)

    priority_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    eligible.sort(key=lambda task: (
        priority_rank.get(task["priority"], 2),
        task.get("due_date") or "9999-12-31",
        -float(task["estimated_hours"]),
        task["id"],
    ))

    total_capacity = float(daily_hours) * int(duration_days)
    used = 0.0
    schedule = [{
        "task_id": task["id"],
        "title": task["title"],
        "status": "COMPLETED",
        "date": str(start_date),
        "hours": 0,
        "change": "unchanged",
    } for task in completed]
    unscheduled = []
    day = 0
    remaining = float(daily_hours)

    for task in eligible:
        hours = float(task["estimated_hours"])
        if used + hours > total_capacity:
            unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Sprint capacity exceeded"})
            continue
        if remaining < hours:
            day += 1
            remaining = float(daily_hours)
        if day >= duration_days:
            unscheduled.append({"task_id": task["id"], "title": task["title"], "reason": "Outside sprint duration"})
            continue
        schedule.append({
            "task_id": task["id"],
            "title": task["title"],
            "status": task["status"],
            "date": str(start_date + timedelta(days=day)),
            "hours": hours,
            "change": "alternative" if task["status"] in ("TODO", "IN_PROGRESS") else "unchanged",
        })
        used += hours
        remaining -= hours

    unscheduled.extend(waiting)
    blocked_task = next((task for task in tasks if task["id"] == blocked_task_id), None)
    blocked_reason = blocked_task.get("block_reason") if blocked_task else None
    return {
        "schedule": schedule,
        "unscheduled": unscheduled,
        "capacity_hours": total_capacity,
        "scheduled_hours": used,
        "capacity_warning": used > total_capacity,
        "eligible_task_ids": [task["id"] for task in eligible],
        "waiting_task_ids": [item["task_id"] for item in waiting],
        "alternative_tasks": [{
            "task_id": task["id"],
            "title": task["title"],
            "reason": "No incomplete dependency; priority and dependency availability make this work eligible.",
        } for task in eligible],
        "completed_task_ids": sorted(completed_ids),
        "blocked_task": {
            "task_id": blocked_task_id,
            "title": blocked_task["title"] if blocked_task else None,
            "reason": blocked_reason or "No blocking reason supplied",
        },
        "explanation": "Completed tasks are preserved; blocked and dependency-blocked work is held; eligible tasks are prioritized by priority, deadline and effort.",
    }

