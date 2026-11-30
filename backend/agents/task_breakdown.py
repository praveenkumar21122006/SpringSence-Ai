def breakdown_task(task):
    title = task["title"]
    low = title.lower()
    if any(word in low for word in ("fix", "implement", "add", "build")):
        subtasks = [
            ("Understand the requirement", "Clarify inputs and expected behavior.", 0.5),
            (f"Implement {title}", "Make the implementation changes.", 1.5),
            ("Validate the change", "Run relevant positive and negative checks.", 1.0),
        ]
    else:
        subtasks = [
            ("Review the requirement", "Confirm scope and acceptance criteria.", 0.5),
            ("Complete the work", "Perform the required development work.", 1.5),
            ("Verify the result", "Check the result against the requirement.", 0.5),
        ]
    return [
        {
            "title": name,
            "description": description,
            "estimated_hours": hours,
            "acceptance_criteria": f"Verified that '{name}' is complete and matches the stated requirement.",
        }
        for name, description, hours in subtasks
    ]

