from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from database import get_db

student_bp = Blueprint("student", __name__)


def current_user_id():
    # the user id comes from the token (set at login), never from the request
    return int(get_jwt_identity())


def is_student():
    return get_jwt().get("rol") == "student"


def check_project_access(conn, project_id, allow_docent=False):
    """Return (project, None) when allowed, or (None, error_response) when not."""
    project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()

    if not project:
        return None, (jsonify({"error": "Project not found"}), 404)

    # a docent may look at any project (only where allow_docent=True)
    if allow_docent and get_jwt().get("rol") == "docent":
        return project, None

    # a student may only touch his own projects
    if not is_student() or project["student_id"] != current_user_id():
        return None, (jsonify({"error": "Geen toegang"}), 403)

    return project, None


@student_bp.route("/api/student/projects", methods=["GET"])
@jwt_required()
def get_projects():
    if not is_student():
        return jsonify({"error": "Geen toegang"}), 403

    student_id = current_user_id()

    # the frontend still sends ?student_id=...; it must be your own id
    asked_id = request.args.get("student_id")
    if asked_id is not None and asked_id != str(student_id):
        return jsonify({"error": "Geen toegang"}), 403

    conn = get_db()

    projects = conn.execute(
        "SELECT * FROM projects WHERE student_id = ?",
        (student_id,)
    ).fetchall()
    conn.close()
    return jsonify([dict(p) for p in projects]), 200


@student_bp.route("/api/student/projects", methods=["POST"])
@jwt_required()
def create_project():
    if not is_student():
        return jsonify({"error": "Geen toegang"}), 403

    data = request.get_json()

    # always use the id from the token, ignore any student_id in the body
    student_id = current_user_id()
    onderwerp = data.get("onderwerp")
    leerdoelen = data.get("leerdoelen")
    startdatum = data.get("startdatum")
    einddatum = data.get("einddatum")

    if not onderwerp:
        return jsonify({"error": "onderwerp is required"}), 400

    conn = get_db()

    cursor = conn.execute(
        "INSERT INTO projects (student_id, onderwerp, leerdoelen, startdatum, einddatum, status) VALUES (?, ?, ?, ?, ?, 'Concept')",
        (student_id, onderwerp, leerdoelen, startdatum, einddatum)
    )
    project_id = cursor.lastrowid 

    conn.execute(
        """INSERT INTO work_processes
        (project_id, b1_k1_w1, b1_k1_w2, b1_k1_w3, b1_k1_w4, b1_k1_w5, b1_k2_w1, b1_k2_w2, b1_k2_w3)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            project_id,
            1 if data.get("b1_k1_w1") else 0,
            1 if data.get("b1_k1_w2") else 0,
            1 if data.get("b1_k1_w3") else 0,
            1 if data.get("b1_k1_w4") else 0,
            1 if data.get("b1_k1_w5") else 0,
            1 if data.get("b1_k2_w1") else 0,
            1 if data.get("b1_k2_w2") else 0,
            1 if data.get("b1_k2_w3") else 0,
        )
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "Project created", "project_id": project_id}), 201


@student_bp.route("/api/student/projects/<int:project_id>", methods=["GET"])
@jwt_required()
def get_project(project_id):
    conn = get_db()

    project, error = check_project_access(conn, project_id, allow_docent=True)
    if error:
        conn.close()
        return error

    work = conn.execute(
        "SELECT * FROM work_processes WHERE project_id = ?",
        (project_id,)
    ).fetchone()

    conn.close()

    return jsonify({
        "project": dict(project),
        "work_processes": dict(work) if work else {}
    }), 200


@student_bp.route("/api/student/projects/<int:project_id>/complete", methods=["PUT"])
@jwt_required()
def complete_project(project_id):
    conn = get_db()

    project, error = check_project_access(conn, project_id)
    if error:
        conn.close()
        return error

    conn.execute(
        "UPDATE projects SET status = 'Completed' WHERE id = ?",
        (project_id,)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Project marked as completed"}), 200


@student_bp.route("/api/student/projects/<int:project_id>", methods=["PUT"])
@jwt_required()
def update_project(project_id):
    data = request.get_json()

    conn = get_db()

    project, error = check_project_access(conn, project_id)
    if error:
        conn.close()
        return error

    # only update the fields that are really in the request
    # (the column names come from these fixed lists, never from the user)
    project_fields = ["onderwerp", "leerdoelen", "reflectie", "eigen_beoordeling",
                      "feed_forward", "opmerkingen", "startdatum", "einddatum"]
    work_fields = ["b1_k1_w1", "b1_k1_w2", "b1_k1_w3", "b1_k1_w4", "b1_k1_w5",
                   "b1_k2_w1", "b1_k2_w2", "b1_k2_w3"]

    for field in project_fields:
        if field in data:
            conn.execute(f"UPDATE projects SET {field} = ? WHERE id = ?",
                         (data[field], project_id))

    for field in work_fields:
        if field in data:
            conn.execute(f"UPDATE work_processes SET {field} = ? WHERE project_id = ?",
                         (1 if data[field] else 0, project_id))

    conn.commit()
    conn.close()

    return jsonify({"message": "Project updated"}), 200
