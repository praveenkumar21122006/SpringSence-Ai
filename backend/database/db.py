from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

def ensure_schema_updates():
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as connection:
        columns = connection.exec_driver_sql("PRAGMA table_info(subtasks)").fetchall()
        if columns and not any(column[1] == "acceptance_criteria" for column in columns):
            connection.exec_driver_sql(
                "ALTER TABLE subtasks ADD COLUMN acceptance_criteria TEXT DEFAULT ''"
            )
        project_columns = connection.exec_driver_sql("PRAGMA table_info(projects)").fetchall()
        if project_columns:
            existing = {column[1] for column in project_columns}
            if "start_date" not in existing:
                connection.exec_driver_sql("ALTER TABLE projects ADD COLUMN start_date DATE")
            if "end_date" not in existing:
                connection.exec_driver_sql("ALTER TABLE projects ADD COLUMN end_date DATE")
            if "sprint_duration" not in existing:
                connection.exec_driver_sql("ALTER TABLE projects ADD COLUMN sprint_duration INTEGER DEFAULT 14")
        task_columns = connection.exec_driver_sql("PRAGMA table_info(tasks)").fetchall()
        if task_columns and not any(column[1] == "block_reason" for column in task_columns):
            connection.exec_driver_sql("ALTER TABLE tasks ADD COLUMN block_reason TEXT")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

