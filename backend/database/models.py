from datetime import datetime
from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .db import Base


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    sprint_duration = Column(Integer, default=14)
    created_at = Column(DateTime, default=datetime.utcnow)
    tasks = relationship("Task", back_populates="project", cascade="all, delete-orphan")
    sprints = relationship("Sprint", back_populates="project", cascade="all, delete-orphan")


class Sprint(Base):
    __tablename__ = "sprints"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    name = Column(String, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    capacity_hours = Column(Float, nullable=False)
    status = Column(String, default="PROPOSED")
    plan_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    project = relationship("Project", back_populates="sprints")
    tasks = relationship("Task", back_populates="sprint")
    revisions = relationship("SprintRevision", back_populates="sprint", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    sprint_id = Column(Integer, ForeignKey("sprints.id"), nullable=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    priority = Column(String, default="Medium")
    status = Column(String, default="TODO")
    block_reason = Column(Text, nullable=True)
    estimated_hours = Column(Float, default=2.0)
    due_date = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    project = relationship("Project", back_populates="tasks")
    sprint = relationship("Sprint", back_populates="tasks")
    subtasks = relationship("Subtask", back_populates="parent", cascade="all, delete-orphan")
    dependencies = relationship("Dependency", foreign_keys="Dependency.task_id", back_populates="task", cascade="all, delete-orphan")


class Subtask(Base):
    __tablename__ = "subtasks"
    id = Column(Integer, primary_key=True)
    parent_task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    acceptance_criteria = Column(Text, default="")
    status = Column(String, default="TODO")
    estimated_hours = Column(Float, default=1.0)
    parent = relationship("Task", back_populates="subtasks")


class Dependency(Base):
    __tablename__ = "dependencies"
    __table_args__ = (UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency"),)
    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    depends_on_task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    reason = Column(Text, default="")
    status = Column(String, default="CONFIRMED")
    task = relationship("Task", foreign_keys=[task_id], back_populates="dependencies")


class SprintRevision(Base):
    __tablename__ = "sprint_revisions"
    id = Column(Integer, primary_key=True)
    sprint_id = Column(Integer, ForeignKey("sprints.id"), nullable=False)
    previous_plan = Column(Text, default="{}")
    proposed_plan = Column(Text, default="{}")
    change_reason = Column(Text, default="")
    approval_status = Column(String, default="PENDING")
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)
    sprint = relationship("Sprint", back_populates="revisions")


class AgentExecution(Base):
    __tablename__ = "agent_executions"
    id = Column(Integer, primary_key=True)
    execution_type = Column(String, nullable=False)
    status = Column(String, default="PENDING")
    result_summary = Column(Text, default="")
    error_summary = Column(Text, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    events = relationship("AgentEvent", back_populates="execution", cascade="all, delete-orphan")


class AgentEvent(Base):
    __tablename__ = "agent_events"
    id = Column(Integer, primary_key=True)
    execution_id = Column(Integer, ForeignKey("agent_executions.id"), nullable=False)
    agent_name = Column(String, nullable=False)
    action = Column(String, nullable=False)
    input_summary = Column(Text, default="")
    output_summary = Column(Text, default="")
    status = Column(String, default="COMPLETED")
    created_at = Column(DateTime, default=datetime.utcnow)
    execution = relationship("AgentExecution", back_populates="events")

