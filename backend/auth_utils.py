from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt


def role_required(rol):
    """Only let the request through when the token has the given role."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            # no token or an invalid token -> flask-jwt-extended returns 401 for us
            verify_jwt_in_request()

            # the role was put in the token at login (additional_claims)
            if get_jwt().get("rol") != rol:
                return jsonify({"error": "Geen toegang"}), 403

            return fn(*args, **kwargs)
        return wrapper
    return decorator
