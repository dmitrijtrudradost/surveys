import pytest
from app.extensions import db
from app.operations.ratelimit import redis_client
from sqlalchemy import delete


@pytest.fixture(autouse=True)
def clean_state(app):
    def reset():
        with app.app_context():
            for table in reversed(db.metadata.sorted_tables):
                db.session.execute(delete(table))
            db.session.commit()
            redis_client().flushdb()

    reset()
    yield
    reset()
