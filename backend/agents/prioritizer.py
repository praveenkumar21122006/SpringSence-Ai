def prioritize(task, index=0):
    title = task["title"].lower()
    score = 20
    factors = []
    if any(word in title for word in ("fix", "bug", "critical", "security")):
        score += 35; factors.append("User-impacting fix or defect")
    if any(word in title for word in ("test", "testing")):
        score += 15; factors.append("Supports verification")
    if any(word in title for word in ("login", "password", "payment")):
        score += 20; factors.append("Core workflow")
    if task.get("deadline"):
        score += 15; factors.append("Explicit deadline")
    if len(title) > 60:
        score += 5; factors.append("Complex task")
    priority = "Critical" if score >= 75 else "High" if score >= 55 else "Medium" if score >= 35 else "Low"
    return {"priority": priority, "score": score, "explanation": "; ".join(factors) or "No urgency factors detected", "factors": factors}

