"""Measure individual services on actual, isolated, populated Flask/SQLAlchemy paths."""
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from sqlalchemy import event

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import EmergencyRequest
from app.resources.services import recommendations, requirements, committed_quantities
from app.volunteers.matching import ranked_matches
from tests.integration.test_resources import users, request_emergency, stock_fields
from tests.integration.test_volunteers import profile_fields


def main():
    with TemporaryDirectory() as folder:
        TestingConfig.SQLALCHEMY_DATABASE_URI = "sqlite:///"+(Path(folder)/"bench.db").as_posix()
        TestingConfig.UPLOAD_FOLDER = str(Path(folder)/"uploads")
        app = create_app("testing")
        with app.app_context():
            db.create_all()
        accounts = users(app)
        request_emergency(app.test_client())
        accounts["ngo"].post("/resources/new", data=stock_fields())
        accounts["volunteer"].post("/volunteers/profile", data=profile_fields())
        results = {"utc": datetime.now(timezone.utc).isoformat(), "samples_per_operation": 20}
        with app.app_context():
            engine = db.engine
            costs = []

            def before(conn, cursor, statement, parameters, context, executemany):
                context.qa_start = perf_counter()

            def after(conn, cursor, statement, parameters, context, executemany):
                costs.append(1000*(perf_counter()-context.qa_start))

            event.listen(engine, "before_cursor_execute", before)
            event.listen(engine, "after_cursor_execute", after)
            try:
                report = db.session.scalar(db.select(EmergencyRequest))
                def measure(name, fn):
                    durations, queries, sql = [], [], []
                    for _ in range(20):
                        costs.clear()
                        start = perf_counter()
                        assert fn()
                        durations.append(1000*(perf_counter()-start))
                        queries.append(len(costs))
                        sql.append(sum(costs))
                    results[name] = dict(median_elapsed_ms=median(durations), median_sql_ms=median(sql),
                                         median_sql_statements=median(queries))

                measure("eligible_volunteer_ranking", lambda: ranked_matches(report))
                measure("stock_recommendation", lambda: recommendations(report, requirements(report), committed_quantities(report)))
                measure("authority_dashboard_html", lambda: accounts["authority"].get("/dashboard/authority").status_code == 200)
            finally:
                event.remove(engine, "after_cursor_execute", after)
                event.remove(engine, "before_cursor_execute", before)
                db.session.remove()
                engine.dispose()
        Path("docs/testing/results/operations.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
