def analyze_tasks(tasks):
    relationships = []
    implementation_terms = ("implement", "fix", "add", "improve")
    testing_tasks = [t for t in tasks if "test" in t["title"].lower()]
    for test in testing_tasks:
        low = test["title"].lower()
        candidates = [
            t for t in tasks
            if t["id"] != test["id"] and any(term in t["title"].lower() for term in implementation_terms)
            and any(word in test["title"].lower() and word in t["title"].lower()
                    for word in ("login", "password", "profile", "registration", "mobile", "dashboard"))
        ]
        for candidate in candidates:
            relationships.append({"task_id": test["id"], "depends_on_task_id": candidate["id"], "reason": "Testing should follow implementation.", "status": "CONFIRMED"})
    return relationships

def validate_dependencies(dependencies, task_ids):
    for dep in dependencies:
        if dep["task_id"] == dep["depends_on_task_id"]:
            raise ValueError("A task cannot depend on itself.")
        if dep["task_id"] not in task_ids or dep["depends_on_task_id"] not in task_ids:
            raise ValueError("Dependency references a task outside the project.")
    graph = {task_id: [] for task_id in task_ids}
    for dep in dependencies:
        graph[dep["task_id"]].append(dep["depends_on_task_id"])
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting:
            raise ValueError("Circular dependency detected.")
        if node in visited:
            return
        visiting.add(node)
        for parent in graph[node]:
            visit(parent)
        visiting.remove(node); visited.add(node)
    for task_id in task_ids:
        visit(task_id)
    return True

def find_downstream_tasks(blocked_task_id, dependencies):
    children = {}
    for dep in dependencies:
        children.setdefault(dep["depends_on_task_id"], []).append(dep["task_id"])
    affected = []
    stack = [blocked_task_id]
    visited = set()
    while stack:
        task_id = stack.pop()
        if task_id in visited:
            continue
        visited.add(task_id)
        affected.extend(children.get(task_id, []))
        stack.extend(children.get(task_id, []))
    return sorted(set(affected))

