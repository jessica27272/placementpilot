"""initial schema: all 11 tables (incl. unique(student_id, topic) on student_weak_topics)

Written to create tables from the SQLAlchemy models so models and DB can never drift in this
student project. For later changes run: alembic revision --autogenerate -m "your change"
"""
from alembic import op

from app import models  # noqa: F401
from app.db import Base

revision = "0001"
down_revision = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
