from collections.abc import Callable
from functools import wraps

from flask import jsonify
from flask_login import current_user


def role_required(*allowed_roles: str) -> Callable:
    """Decorator to enforce role-based access control on routes.

    Reuses Flask-Login's current_user.
    - If the user is unauthenticated, returns HTTP 401 with structured JSON.
    - If the authenticated user's server-side role is not in allowed_roles,
      returns HTTP 403 with structured JSON.
    - Server-side role is strictly retrieved from the database via current_user;
      client-supplied roles are completely ignored.
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return (
                    jsonify(
                        {
                            "error": "Unauthorized",
                            "message": "Authentication required.",
                        }
                    ),
                    401,
                )
            if current_user.role not in allowed_roles:
                return (
                    jsonify(
                        {
                            "error": "Forbidden",
                            "message": "Insufficient permissions.",
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def librarian_required(fn: Callable | None = None) -> Callable:
    """Decorator restricting route access strictly to users with the 'librarian' role.

    Supports both @librarian_required and @librarian_required().
    """
    decorator = role_required("librarian")
    if fn is None:
        return decorator
    return decorator(fn)


def member_required(fn: Callable | None = None) -> Callable:
    """Decorator restricting route access strictly to users with the 'member' role.

    Supports both @member_required and @member_required().
    """
    decorator = role_required("member")
    if fn is None:
        return decorator
    return decorator(fn)
