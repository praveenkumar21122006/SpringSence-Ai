# SprintSense AI

**From scattered tasks to a smarter sprint.**

SprintSense AI is a local-first FastAPI application that turns unstructured developer requirements into explainable task plans, schedules and adaptive sprint revisions.

## Stack

- Python 3.12+
- FastAPI and Uvicorn
- SQLAlchemy 2.x
- SQLite
- Pydantic 2.x
- HTML, CSS and vanilla JavaScript
- Pytest

The default agent engine is deterministic and rule-based. No paid API or Ollama dependency is required.

## Windows setup

```powershell
py -m venv venv
. \venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m uvicorn backend.main:app --reload
```

Open http://127.0.0.1:8000 and Swagger at http://127.0.0.1:8000/docs.

DEMO LINK: https://drive.google.com/file/d/124Ggeh6cAx3tnkMbycEbqG9H8x0GADf_/view?usp=sharing

## Usage

1. Load the sample project.
2. Open AI Planner.
3. Enter natural-language developer work and generate a plan.
4. Review priorities, dependencies, schedule and capacity warnings.
5. Approve or reject the plan.
6. Change a task to BLOCKED on the task board to generate an adaptive replanning proposal.
7. Approve or reject the revision.
8. Generate daily or sprint reports.

## Tests

```powershell
py -m pytest -q
```

Tests use a separate temporary SQLite database.

## Limitations

Sprint planning uses transparent deterministic rules. It does not learn from historical data or provide enterprise-grade security. Ollama and other external LLM services are optional future integrations and are not part of the default runtime.
