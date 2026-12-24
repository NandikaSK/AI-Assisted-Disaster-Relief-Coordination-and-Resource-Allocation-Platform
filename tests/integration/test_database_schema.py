"""Database connectivity and required Phase 2 schema tests."""

from sqlalchemy import inspect, text

from app.extensions import db


def test_database_connectivity_and_required_tables(app):
    with app.app_context():
        assert db.session.execute(text("SELECT 1")).scalar_one() == 1
        tables = set(inspect(db.engine).get_table_names())

    assert {
        "users", "emergency_requests", "volunteers", "ngos", "donors", "resources",
        "volunteer_assignments", "resource_allocations", "request_status_history",
        "duplicate_flags", "notifications",
    }.issubset(tables)
