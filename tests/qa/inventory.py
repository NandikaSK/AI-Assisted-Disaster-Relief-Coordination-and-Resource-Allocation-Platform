"""Compile templates and verify statically named Flask endpoints in a disposable app."""
import ast
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from jinja2 import nodes
from app import create_app
from app.config import TestingConfig
from app.extensions import db


def main():
    with TemporaryDirectory() as directory:
        TestingConfig.UPLOAD_FOLDER = directory
        TestingConfig.SQLALCHEMY_DATABASE_URI = "sqlite://"
        app = create_app("testing")
        routes = {rule.endpoint for rule in app.url_map.iter_rules()}
        templates = app.jinja_env.list_templates()
        urls = set()
        for name in templates:
            app.jinja_env.get_template(name)
            source = app.jinja_env.loader.get_source(app.jinja_env, name)[0]
            for call in app.jinja_env.parse(source).find_all(nodes.Call):
                if getattr(call.node, "name", "") == "url_for" and call.args and isinstance(call.args[0],nodes.Const):
                    urls.add(call.args[0].value)
        assert urls <= routes, urls - routes
        paths = [p for root in ("app","ml_training","migrations","tests") for p in Path(root).rglob("*.py")]
        for path in paths:
            ast.parse(path.read_text(encoding="utf-8-sig"))
        with app.app_context():
            db.create_all()
            inspector = db.inspect(db.engine)
            tables = {name:{"primary_key":inspector.get_pk_constraint(name)["constrained_columns"],
                            "foreign_keys":len(inspector.get_foreign_keys(name)),
                            "check_constraints":len(inspector.get_check_constraints(name))}
                      for name in inspector.get_table_names()}
            assert all(t["primary_key"] for t in tables.values())
        result = dict(utc=datetime.now(timezone.utc).isoformat(), python_files=len(paths),
                      templates=len(templates), endpoints=len(routes), static_template_endpoints=len(urls), tables=tables)
        Path("docs/testing/results/inventory.json").write_text(json.dumps(result,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
