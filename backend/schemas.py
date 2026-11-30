from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    sprint_duration: int = Field(default=14, ge=1, le=30)

class ProjectOut(BaseModel):
    id: int
    name: str
    description: str
    created_at: datetime
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    sprint_duration: int = 14
    model_config = {"from_attributes": True}

class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10000)
    priority: str = "Medium"
    status: str = "TODO"
    estimated_hours: float = Field(default=2.0, ge=0.25, le=500)
    due_date: Optional[date] = None

class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=10000)
    priority: Optional[str] = None
    status: Optional[str] = None
    estimated_hours: Optional[float] = Field(default=None, ge=0.25, le=500)
    due_date: Optional[date] = None
    sprint_id: Optional[int] = None
    block_reason: Optional[str] = Field(default=None, max_length=2000)

class TaskOut(BaseModel):
    id: int
    project_id: int
    sprint_id: Optional[int]
    title: str
    description: str
    priority: str
    status: str
    estimated_hours: float
    due_date: Optional[date]
    created_at: datetime
    updated_at: datetime
    block_reason: Optional[str] = None
    model_config = {"from_attributes": True}

class SprintCreate(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=200)
    start_date: date
    duration_days: int = Field(default=7, ge=1, le=30)
    capacity_hours: float = Field(default=40, ge=1, le=500)

class PlanRequest(BaseModel):
    project_id: int
    text: str = Field(min_length=3, max_length=10000)
    start_date: date
    duration_days: int = Field(default=7, ge=1, le=30)
    daily_hours: float = Field(default=8, ge=1, le=24)

class SettingsUpdate(BaseModel):
    sprint_duration: int = Field(default=7, ge=1, le=30)
    daily_hours: float = Field(default=8, ge=1, le=24)
    default_estimation: float = Field(default=2, ge=0.25, le=24)

class DependencyCreate(BaseModel):
    task_id: int
    depends_on_task_id: int
    reason: str = Field(default="", max_length=2000)
