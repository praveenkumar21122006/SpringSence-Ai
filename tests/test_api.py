def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["active_agent_engine"] == "Rule-Based Engine"

def test_project_task_and_approval_workflow(client):
    project = client.post("/api/projects", json={"name":"Test Portal","description":"Test"}).json()
    task = client.post(f"/api/projects/{project['id']}/tasks", json={"title":"Fix login","status":"TODO","priority":"High","estimated_hours":2}).json()
    assert client.get(f"/api/projects/{project['id']}/tasks").status_code == 200

    plan = client.post("/api/agent/plan", json={
        "project_id":project["id"], "text":"Fix login validation, implement password reset",
        "start_date":"2026-12-01", "duration_days":7, "daily_hours":8
    })
    assert plan.status_code == 200
    sprint_id = plan.json()["sprint_id"]
    sprint = client.get(f"/api/sprints/{sprint_id}").json()
    assert sprint["status"] == "PROPOSED"
    assert client.post(f"/api/sprints/{sprint_id}/approve").status_code == 200
    assert client.get(f"/api/sprints/{sprint_id}").json()["status"] == "APPROVED"

def test_invalid_task_status(client):
    project = client.post("/api/projects", json={"name":"Test","description":""}).json()
    response = client.post(f"/api/projects/{project['id']}/tasks", json={"title":"Task","status":"DONE"})
    assert response.status_code == 422

def test_create_project_with_dates_and_list_multiple(client):
    first = client.post("/api/projects", json={
        "name":"Alpha Portal","description":"First project",
        "start_date":"2026-12-01","end_date":"2026-12-14","sprint_duration":14
    })
    assert first.status_code == 200
    first_project = first.json()
    assert first_project["start_date"] == "2026-12-01"
    assert first_project["end_date"] == "2026-12-14"
    assert first_project["sprint_duration"] == 14

    second = client.post("/api/projects", json={"name":"Beta Portal","description":"Second"})
    assert second.status_code == 200
    projects = client.get("/api/projects").json()
    assert {project["name"] for project in projects} >= {"Alpha Portal","Beta Portal"}

    empty = client.post("/api/projects", json={"name":"  ","description":"Invalid"})
    assert empty.status_code == 422

    invalid_dates = client.post("/api/projects", json={
        "name":"Bad Dates","start_date":"2026-12-20","end_date":"2026-12-10","sprint_duration":14
    })
    assert invalid_dates.status_code == 422

def test_eight_task_completion_progress_and_revision(client):
    project = client.post("/api/projects", json={"name":"Progress Portal","description":"Test"}).json()
    task_ids = []
    for index in range(8):
        task = client.post(
            f"/api/projects/{project['id']}/tasks",
            json={"title":f"Task {index+1}", "status":"TODO", "priority":"Medium", "estimated_hours":2},
        ).json()
        task_ids.append(task["id"])

    sprint = client.post("/api/sprints", json={
        "project_id": project["id"], "name":"Progress Sprint",
        "start_date":"2026-12-01", "duration_days":7, "capacity_hours":40
    }).json()

    for task_id in task_ids[:2]:
        response = client.patch(f"/api/tasks/{task_id}", json={"status":"COMPLETED"})
        assert response.status_code == 200
    report = client.get(f"/api/reports/sprint/{sprint['id']}").json()
    assert report["summary"]["completed"] == 2
    assert report["summary"]["completion_percentage"] == 25.0

    assert client.patch(f"/api/tasks/{task_ids[2]}", json={"status":"COMPLETED"}).status_code == 200
    report = client.get(f"/api/reports/sprint/{sprint['id']}").json()
    assert report["summary"]["completed"] == 3
    assert report["summary"]["completion_percentage"] == 37.5
    repeated = client.get(f"/api/reports/sprint/{sprint['id']}").json()
    assert repeated["summary"] == report["summary"]

    assert client.post("/api/projects", json={"name":"Unused","description":""}).status_code == 200
    assert client.patch(f"/api/tasks/{task_ids[3]}", json={
        "status":"BLOCKED","block_reason":"External dependency unavailable"
    }).status_code == 200
    revisions = client.post(f"/api/sprints/{sprint['id']}/replan")
    assert revisions.status_code == 200
    revision = revisions.json()
    assert revision["approval_status"] == "PENDING"

    rejected = client.post(
        f"/api/sprints/{sprint['id']}/revisions/{revision['revision_id']}/reject"
    )
    assert rejected.status_code == 200
    assert rejected.json()["rejected"] is True

    assert client.patch(f"/api/tasks/{task_ids[3]}", json={"status":"TODO"}).status_code == 200
    assert client.patch(f"/api/tasks/{task_ids[3]}", json={
        "status":"BLOCKED","block_reason":"External dependency unavailable"
    }).status_code == 200
    pending = client.post(f"/api/sprints/{sprint['id']}/replan").json()
    approved = client.post(
        f"/api/sprints/{sprint['id']}/revisions/{pending['revision_id']}/approve"
    )
    assert approved.status_code == 200
    assert approved.json()["approved"] is True

def test_empty_project_and_no_sprint(client):
    project = client.post("/api/projects", json={"name":"Empty","description":"No tasks"}).json()
    daily = client.get("/api/reports/daily").json()
    assert daily["summary"]["total"] == 0
    assert daily["summary"]["completion_percentage"] == 0
    assert client.get(f"/api/projects/{project['id']}/tasks").json() == []

def test_failed_task_update_and_task_audit(client):
    response = client.patch("/api/tasks/999999", json={"status":"COMPLETED"})
    assert response.status_code == 404

    project = client.post("/api/projects", json={"name":"Audit","description":"Test"}).json()
    task = client.post(f"/api/projects/{project['id']}/tasks",
                       json={"title":"Audit task","status":"TODO","priority":"Low","estimated_hours":1}).json()
    assert client.patch(f"/api/tasks/{task['id']}", json={"status":"COMPLETED"}).status_code == 200
    events = client.get("/api/agent/events").json()
    audit = [event for event in events if event["action"] == "TASK_STATUS_CHANGED"]
    assert audit
    assert "TODO" in audit[0]["output_summary"]
    assert "COMPLETED" in audit[0]["output_summary"]

def test_block_reason_and_downstream_alternatives(client):
    project = client.post("/api/projects", json={
        "name":"Replanning Portal","description":"Test",
        "start_date":"2026-12-01","end_date":"2026-12-14","sprint_duration":14
    }).json()
    blocked = client.post(f"/api/projects/{project['id']}/tasks", json={
        "title":"Implement API","status":"TODO","priority":"High","estimated_hours":4
    }).json()
    dependent = client.post(f"/api/projects/{project['id']}/tasks", json={
        "title":"Test API","status":"TODO","priority":"High","estimated_hours":2
    }).json()
    alternative = client.post(f"/api/projects/{project['id']}/tasks", json={
        "title":"Improve documentation","status":"TODO","priority":"Medium","estimated_hours":2
    }).json()

    created_dependency = client.post(f"/api/projects/{project['id']}/dependencies", json={
        "task_id":dependent["id"],
        "depends_on_task_id":blocked["id"],
        "reason":"Testing requires the API implementation",
    })
    assert created_dependency.status_code == 200

    # Create dependency directly through a new API route is not exposed; test the analyzer.
    missing_reason = client.patch(f"/api/tasks/{blocked['id']}", json={"status":"BLOCKED"})
    assert missing_reason.status_code == 422

    blocked_response = client.patch(f"/api/tasks/{blocked['id']}", json={
        "status":"BLOCKED","block_reason":"API credentials are unavailable"
    })
    assert blocked_response.status_code == 200
    assert blocked_response.json()["block_reason"] == "API credentials are unavailable"
    assert blocked_response.json()["status"] == "BLOCKED"
    sprint = client.get("/api/sprints").json()[0]
    revision = client.post(f"/api/sprints/{sprint['id']}/replan")
    assert revision.status_code == 200
    proposal = revision.json()
    assert proposal["approval_status"] == "PENDING"
    assert proposal["proposed_plan"]["blocked_task"]["reason"] == "API credentials are unavailable"
    assert proposal["proposed_plan"]["affected_task_ids"]
    assert proposal["proposed_plan"]["alternative_tasks"]
