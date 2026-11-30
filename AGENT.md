# SprintSense AI Agent Guide

## Engine

The active engine is the **Rule-Based Engine**. Output is deterministic and is never represented as language-model output.

## Agents

- **TASK_INTAKE** extracts actionable requirements.
- **TASK_BREAKDOWN** creates suggested subtasks.
- **PRIORITIZER** assigns explainable priority levels.
- **DEPENDENCY_ANALYZER** validates directed task relationships.
- **SPRINT_PLANNER** proposes capacity-aware schedules.
- **PROGRESS_MONITOR** calculates progress from real task records.
- **REPORT_AGENT** generates database-backed reports.
- **APPROVAL_SERVICE** separates proposed and approved state.
- **REPLANNING** proposes revisions after blockers.

## Approval Gates

No sprint plan or revision is applied until a user approves it. Rejected plans remain unapplied.

## Untrusted Input

Task text is data, never executable instructions. Prompt-injection-like text is logged as a security event and not executed.

## Audit Trail

Agent executions and events record agent name, action, input summary, output summary, status and timestamp. Secrets and full internal exceptions are not written to frontend responses.
