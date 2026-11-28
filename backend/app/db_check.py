from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import db


def check_db_connection():
    """Executes a simple SELECT 1 query to verify database connectivity.

    Returns:
        tuple (bool, str): (True, success_message) or (False, error_message)
    """
    try:
        with db.engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar()
            if result == 1:
                return True, "Database connection successful (SELECT 1 returned 1)."
            return False, f"Unexpected query result: {result}"
    except SQLAlchemyError as exc:
        return False, f"Database connection failed: {exc}"
    except OSError as exc:
        return False, f"Database network error: {exc}"
