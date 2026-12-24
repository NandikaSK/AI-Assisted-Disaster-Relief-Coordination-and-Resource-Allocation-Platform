"""Reusable server-side role authorization helpers."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from flask import abort
from flask_login import current_user

from app.extensions import login_manager
from app.models.user import Role


P = ParamSpec("P")
R = TypeVar("R")


def roles_required(*roles: Role | str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Require an authenticated user with one of the allowed roles."""
    permitted_roles = {role.value if isinstance(role, Role) else role for role in roles}

    def decorator(view: Callable[P, R]) -> Callable[P, R]:
        @wraps(view)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if not current_user.has_role(*permitted_roles):
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
