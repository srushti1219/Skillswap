"""
SkillSwap - Flask application.

Run:  python app.py        (then open http://127.0.0.1:5000)
"""

import os
import re
import secrets
from datetime import timedelta
from functools import wraps

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from markupsafe import escape
from mysql.connector import Error, IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from db_config import get_connection

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

ADMIN_NAME = "Administrator"
ADMIN_EMAIL = "admin@skillswap.com"
ADMIN_PASSWORD = "Admin@123"

PASSWORD_METHOD = "pbkdf2:sha256"  # portable on every Windows/Python build

CATEGORIES = [
    "Programming",
    "Design",
    "Music",
    "Languages",
    "Mathematics",
    "Science",
    "Business",
    "Writing",
    "Sports & Fitness",
    "Arts & Crafts",
    "Cooking",
    "Other",
]
SKILL_TYPES = ("teach", "learn")
MAX_SKILLS_PER_USER = 50
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Shared SQL fragments (constants only - no user data is ever interpolated)
SWAP_COLUMNS = (
    "sr.id, sr.status, sr.requester_id, sr.receiver_id, sr.created_at, sr.updated_at, "
    "ru.name AS requester_name, vu.name AS receiver_name, "
    "os.skill_name AS offered_skill_name, rs.skill_name AS requested_skill_name"
)
SWAP_JOINS = (
    "FROM swap_requests sr "
    "JOIN users ru ON ru.id = sr.requester_id "
    "JOIN users vu ON vu.id = sr.receiver_id "
    "JOIN skills os ON os.id = sr.offered_skill_id "
    "JOIN skills rs ON rs.id = sr.requested_skill_id"
)


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
def load_secret_key():
    """Use SECRET_KEY env var, else a key persisted in .secret_key."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_path = os.path.join(BASE_DIR, ".secret_key")
    try:
        with open(key_path, "r", encoding="utf-8") as fh:
            key = fh.read().strip()
            if key:
                return key
    except OSError:
        pass
    key = secrets.token_hex(32)
    try:
        with open(key_path, "w", encoding="utf-8") as fh:
            fh.write(key)
    except OSError:
        pass
    return key


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)


# ---------------------------------------------------------------------------
# Database helpers (all queries are parameterized with %s)
# ---------------------------------------------------------------------------
def db_fetchall(sql, params=()):
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return rows
    finally:
        conn.close()


def db_fetchone(sql, params=()):
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        row = cur.fetchone()
        cur.fetchall()  # drain any remaining rows
        cur.close()
        return row
    finally:
        conn.close()


def db_execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE. Returns (lastrowid, rowcount)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        result = (cur.lastrowid, cur.rowcount)
        cur.close()
        return result
    except Error:
        conn.rollback()
        raise
    finally:
        conn.close()


def db_count(sql, params=()):
    row = db_fetchone(sql, params)
    return int(row["c"]) if row else 0


def seed_admin():
    """Create the default admin account if it does not exist."""
    existing = db_fetchone("SELECT id FROM users WHERE email = %s", (ADMIN_EMAIL,))
    if existing is None:
        db_execute(
            "INSERT INTO users (name, email, password_hash, role, status) "
            "VALUES (%s, %s, %s, 'admin', 'active')",
            (
                ADMIN_NAME,
                ADMIN_EMAIL,
                generate_password_hash(ADMIN_PASSWORD, method=PASSWORD_METHOD),
            ),
        )
        print(f"[SkillSwap] Default admin created: {ADMIN_EMAIL}")


def init_database():
    try:
        seed_admin()
    except Error as exc:
        print(f"[SkillSwap] Could not seed the admin account: {exc}")
        print("[SkillSwap] Make sure MySQL is running, schema.sql has been imported,")
        print("[SkillSwap] and DB_USER / DB_PASSWORD are correct.")


init_database()


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def is_api_request():
    return request.path.startswith("/api/")


def to_int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def redirect_home(role):
    return redirect(url_for("admin_panel") if role == "admin" else url_for("dashboard"))


def error_page(code, message):
    if is_api_request():
        return jsonify(error=message), code
    body = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>SkillSwap - Error {code}</title></head>"
        "<body style=\"font-family:'Segoe UI',system-ui,Arial,sans-serif;"
        "text-align:center;padding:4rem 1rem;color:#1f2937;\">"
        f"<h1>{code}</h1><p>{escape(message)}</p>"
        f"<p><a href=\"{url_for('index')}\">Back to home</a></p></body></html>"
    )
    return body, code


def serialize_skill(row):
    return {
        "id": row["id"],
        "skill_name": row["skill_name"],
        "category": row["category"],
        "description": row["description"] or "",
    }


def serialize_message(row, uid):
    return {
        "id": row["id"],
        "sender_id": row["sender_id"],
        "sender_name": row["sender_name"],
        "message_text": row["message_text"],
        "created_at": row["created_at"].strftime("%d %b %Y, %H:%M"),
        "is_mine": row["sender_id"] == uid,
    }


# ---------------------------------------------------------------------------
# Request hooks: load user, block suspended accounts, CSRF
# ---------------------------------------------------------------------------
@app.before_request
def load_current_user():
    g.user = None
    if request.endpoint in (None, "static"):
        return None
    uid = session.get("user_id")
    if uid is None:
        return None

    user = db_fetchone(
        "SELECT id, name, email, role, status, college, bio, created_at "
        "FROM users WHERE id = %s",
        (uid,),
    )
    if user is None:
        session.clear()
        return None
    if user["status"] != "active":
        session.clear()
        if is_api_request():
            return jsonify(error="Your account has been suspended."), 403
        flash("Your account has been suspended. Please contact an administrator.", "error")
        return redirect(url_for("login"))
    g.user = user
    return None


def generate_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


@app.before_request
def csrf_protect():
    if request.method != "POST" or request.endpoint in (None, "static"):
        return None
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    expected = session.get("csrf_token") or ""
    if not expected or not sent or not secrets.compare_digest(sent, expected):
        return error_page(
            400,
            "Your session expired or the security token is invalid. "
            "Reload the page and try again.",
        )
    return None


@app.context_processor
def inject_template_globals():
    return {
        "csrf_token": generate_csrf_token,
        "current_user": g.get("user"),
        "categories": CATEGORIES,
    }


# ---------------------------------------------------------------------------
# Access-control decorators
# ---------------------------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if is_api_request():
                return jsonify(error="Authentication required."), 401
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user["role"] != role:
                if is_api_request():
                    return jsonify(error="Permission denied."), 403
                flash("You do not have permission to access that page.", "error")
                return redirect_home(g.user["role"])
            return view(*args, **kwargs)

        return login_required(wrapped)

    return decorator


student_required = role_required("student")
admin_required = role_required("admin")


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------
@app.errorhandler(400)
def handle_400(_exc):
    return error_page(400, "Bad request.")


@app.errorhandler(403)
def handle_403(_exc):
    return error_page(403, "You do not have permission to do that.")


@app.errorhandler(404)
def handle_404(_exc):
    return error_page(404, "Page not found.")


@app.errorhandler(405)
def handle_405(_exc):
    return error_page(405, "Method not allowed.")


@app.errorhandler(413)
def handle_413(_exc):
    return error_page(413, "Request is too large.")


@app.errorhandler(Error)
def handle_db_error(exc):
    app.logger.exception("Database error: %s", exc)
    return error_page(500, "A database error occurred. Please try again later.")


@app.errorhandler(500)
def handle_500(_exc):
    return error_page(500, "Something went wrong on our side.")


# ---------------------------------------------------------------------------
# Public + auth routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    if g.user:
        return redirect_home(g.user["role"])
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect_home(g.user["role"])

    form = {"name": "", "email": "", "college": ""}
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        college = request.form.get("college", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        form = {"name": name, "email": email, "college": college}

        errors = []
        if not 2 <= len(name) <= 100:
            errors.append("Name must be between 2 and 100 characters.")
        if len(email) > 150 or not EMAIL_RE.match(email):
            errors.append("Please enter a valid email address.")
        if len(college) > 150:
            errors.append("College name must be at most 150 characters.")
        if not 8 <= len(password) <= 128:
            errors.append("Password must be between 8 and 128 characters.")
        elif not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
            errors.append("Password must contain at least one letter and one number.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if not errors and db_fetchone("SELECT id FROM users WHERE email = %s", (email,)):
            errors.append("An account with this email already exists.")

        if not errors:
            try:
                db_execute(
                    "INSERT INTO users (name, email, password_hash, role, status, college) "
                    "VALUES (%s, %s, %s, 'student', 'active', %s)",
                    (
                        name,
                        email,
                        generate_password_hash(password, method=PASSWORD_METHOD),
                        college or None,
                    ),
                )
            except IntegrityError:
                errors.append("An account with this email already exists.")
            else:
                flash("Registration successful! Please log in.", "success")
                return redirect(url_for("login"))

        for message in errors:
            flash(message, "error")

    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect_home(g.user["role"])

    form = {"email": ""}
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        form = {"email": email}

        user = db_fetchone(
            "SELECT id, password_hash, role, status FROM users WHERE email = %s",
            (email,),
        )
        if (
            user is None
            or len(password) > 128
            or not check_password_hash(user["password_hash"], password)
        ):
            flash("Invalid email or password.", "error")
        elif user["status"] != "active":
            flash("Your account has been suspended. Please contact an administrator.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True
            return redirect_home(user["role"])

    return render_template("login.html", form=form)


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Student: dashboard, profile, skills
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@student_required
def dashboard():
    uid = g.user["id"]

    skills = db_fetchall(
        "SELECT id, skill_name, category, skill_type, description, created_at "
        "FROM skills WHERE user_id = %s ORDER BY created_at DESC, id DESC",
        (uid,),
    )
    teach_skills = [s for s in skills if s["skill_type"] == "teach"]
    learn_skills = [s for s in skills if s["skill_type"] == "learn"]

    swaps = db_fetchall(
        f"SELECT {SWAP_COLUMNS}, "
        "(SELECT COUNT(*) FROM reviews rv WHERE rv.swap_id = sr.id AND rv.reviewer_id = %s) "
        "AS has_reviewed "
        f"{SWAP_JOINS} "
        "WHERE sr.requester_id = %s OR sr.receiver_id = %s "
        "ORDER BY sr.created_at DESC, sr.id DESC",
        (uid, uid, uid),
    )
    incoming_swaps = [s for s in swaps if s["receiver_id"] == uid]
    outgoing_swaps = [s for s in swaps if s["requester_id"] == uid]

    rating_row = db_fetchone(
        "SELECT ROUND(AVG(rating), 1) AS avg_rating, COUNT(*) AS review_count "
        "FROM reviews WHERE reviewee_id = %s",
        (uid,),
    )
    avg_rating = float(rating_row["avg_rating"]) if rating_row["avg_rating"] is not None else None
    review_count = int(rating_row["review_count"])

    reviews = db_fetchall(
        "SELECT r.rating, r.comment, r.created_at, u.name AS reviewer_name "
        "FROM reviews r JOIN users u ON u.id = r.reviewer_id "
        "WHERE r.reviewee_id = %s ORDER BY r.created_at DESC, r.id DESC LIMIT 10",
        (uid,),
    )

    stats = {
        "teach_count": len(teach_skills),
        "learn_count": len(learn_skills),
        "pending_incoming": sum(1 for s in incoming_swaps if s["status"] == "pending"),
        "active_swaps": sum(1 for s in swaps if s["status"] in ("pending", "accepted")),
        "completed_swaps": sum(1 for s in swaps if s["status"] == "completed"),
    }

    return render_template(
        "dashboard.html",
        profile=g.user,
        teach_skills=teach_skills,
        learn_skills=learn_skills,
        incoming_swaps=incoming_swaps,
        outgoing_swaps=outgoing_swaps,
        reviews=reviews,
        avg_rating=avg_rating,
        review_count=review_count,
        stats=stats,
    )


@app.route("/profile/update", methods=["POST"])
@student_required
def update_profile():
    name = request.form.get("name", "").strip()
    college = request.form.get("college", "").strip()
    bio = request.form.get("bio", "").strip()

    errors = []
    if not 2 <= len(name) <= 100:
        errors.append("Name must be between 2 and 100 characters.")
    if len(college) > 150:
        errors.append("College name must be at most 150 characters.")
    if len(bio) > 1000:
        errors.append("Bio must be at most 1000 characters.")

    if errors:
        for message in errors:
            flash(message, "error")
    else:
        db_execute(
            "UPDATE users SET name = %s, college = %s, bio = %s WHERE id = %s",
            (name, college or None, bio or None, g.user["id"]),
        )
        flash("Profile updated.", "success")
    return redirect(url_for("dashboard"))


@app.route("/skills/add", methods=["POST"])
@student_required
def add_skill():
    uid = g.user["id"]
    skill_name = request.form.get("skill_name", "").strip()
    category = request.form.get("category", "").strip()
    skill_type = request.form.get("skill_type", "").strip()
    description = request.form.get("description", "").strip()

    errors = []
    if not 2 <= len(skill_name) <= 100:
        errors.append("Skill name must be between 2 and 100 characters.")
    if category not in CATEGORIES:
        errors.append("Please choose a valid category.")
    if skill_type not in SKILL_TYPES:
        errors.append("Skill type must be 'teach' or 'learn'.")
    if len(description) > 500:
        errors.append("Description must be at most 500 characters.")

    if not errors:
        if db_count("SELECT COUNT(*) AS c FROM skills WHERE user_id = %s", (uid,)) >= MAX_SKILLS_PER_USER:
            errors.append(f"You can have at most {MAX_SKILLS_PER_USER} skills.")
        elif db_fetchone(
            "SELECT id FROM skills WHERE user_id = %s AND skill_name = %s AND skill_type = %s",
            (uid, skill_name, skill_type),
        ):
            errors.append("You have already added that skill.")

    if errors:
        for message in errors:
            flash(message, "error")
    else:
        db_execute(
            "INSERT INTO skills (user_id, skill_name, category, skill_type, description) "
            "VALUES (%s, %s, %s, %s, %s)",
            (uid, skill_name, category, skill_type, description or None),
        )
        flash("Skill added.", "success")
    return redirect(url_for("dashboard"))


@app.route("/skills/<int:skill_id>/delete", methods=["POST"])
@student_required
def delete_skill(skill_id):
    uid = g.user["id"]
    skill = db_fetchone("SELECT id FROM skills WHERE id = %s AND user_id = %s", (skill_id, uid))
    if skill is None:
        flash("Skill not found.", "error")
        return redirect(url_for("dashboard"))

    in_use = db_count(
        "SELECT COUNT(*) AS c FROM swap_requests "
        "WHERE (offered_skill_id = %s OR requested_skill_id = %s) "
        "AND status IN ('pending', 'accepted')",
        (skill_id, skill_id),
    )
    if in_use:
        flash("This skill is part of an active swap and cannot be deleted yet.", "error")
    else:
        db_execute("DELETE FROM skills WHERE id = %s AND user_id = %s", (skill_id, uid))
        flash("Skill deleted.", "success")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# Student: explore + live-search API
# ---------------------------------------------------------------------------
@app.route("/explore")
@student_required
def explore():
    my_teach_skills = db_fetchall(
        "SELECT id, skill_name, category FROM skills "
        "WHERE user_id = %s AND skill_type = 'teach' ORDER BY skill_name ASC",
        (g.user["id"],),
    )
    return render_template(
        "explore.html",
        my_teach_skills=my_teach_skills,
        initial_q=request.args.get("q", "").strip()[:100],
        initial_category=request.args.get("category", "").strip(),
    )


@app.route("/api/explore")
@student_required
def api_explore():
    uid = g.user["id"]
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "").strip()

    sql = [
        "SELECT u.id, u.name, u.college, u.bio, "
        "(SELECT ROUND(AVG(r.rating), 1) FROM reviews r WHERE r.reviewee_id = u.id) AS avg_rating, "
        "(SELECT COUNT(*) FROM reviews r WHERE r.reviewee_id = u.id) AS review_count "
        "FROM users u "
        "WHERE u.role = 'student' AND u.status = 'active' AND u.id <> %s"
    ]
    params = [uid]

    teach_exists = (
        "EXISTS (SELECT 1 FROM skills s WHERE s.user_id = u.id AND s.skill_type = 'teach'"
    )
    if category:
        teach_exists += " AND s.category = %s"
        params.append(category)
    teach_exists += ")"
    sql.append("AND " + teach_exists)

    if q:
        like = "%" + escape_like(q) + "%"
        sql.append(
            "AND (u.name LIKE %s OR u.college LIKE %s OR EXISTS ("
            "SELECT 1 FROM skills s2 WHERE s2.user_id = u.id AND s2.skill_type = 'teach' "
            "AND (s2.skill_name LIKE %s OR s2.description LIKE %s)))"
        )
        params.extend([like, like, like, like])

    sql.append("ORDER BY u.name ASC LIMIT 100")
    users = db_fetchall(" ".join(sql), tuple(params))

    skills_by_user = {}
    if users:
        ids = [u["id"] for u in users]
        placeholders = ",".join(["%s"] * len(ids))
        skill_rows = db_fetchall(
            "SELECT id, user_id, skill_name, category, skill_type, description "
            f"FROM skills WHERE user_id IN ({placeholders}) ORDER BY skill_name ASC",
            tuple(ids),
        )
        for row in skill_rows:
            bucket = skills_by_user.setdefault(row["user_id"], {"teach": [], "learn": []})
            bucket[row["skill_type"]].append(serialize_skill(row))

    students = []
    for u in users:
        bucket = skills_by_user.get(u["id"], {"teach": [], "learn": []})
        students.append(
            {
                "id": u["id"],
                "name": u["name"],
                "college": u["college"] or "",
                "bio": u["bio"] or "",
                "avg_rating": float(u["avg_rating"]) if u["avg_rating"] is not None else None,
                "review_count": int(u["review_count"]),
                "teach_skills": bucket["teach"],
                "learn_skills": bucket["learn"],
            }
        )
    return jsonify(students=students, count=len(students))


# ---------------------------------------------------------------------------
# Student: swap requests
# ---------------------------------------------------------------------------
@app.route("/swaps/request", methods=["POST"])
@student_required
def request_swap():
    uid = g.user["id"]
    receiver_id = to_int(request.form.get("receiver_id"))
    offered_id = to_int(request.form.get("offered_skill_id"))
    requested_id = to_int(request.form.get("requested_skill_id"))

    if None in (receiver_id, offered_id, requested_id):
        flash("Please choose the skill you offer and the skill you want.", "error")
        return redirect(url_for("explore"))
    if receiver_id == uid:
        flash("You cannot swap skills with yourself.", "error")
        return redirect(url_for("explore"))

    receiver = db_fetchone(
        "SELECT id FROM users WHERE id = %s AND role = 'student' AND status = 'active'",
        (receiver_id,),
    )
    offered = db_fetchone(
        "SELECT id FROM skills WHERE id = %s AND user_id = %s AND skill_type = 'teach'",
        (offered_id, uid),
    )
    requested = db_fetchone(
        "SELECT id FROM skills WHERE id = %s AND user_id = %s AND skill_type = 'teach'",
        (requested_id, receiver_id),
    )
    if receiver is None or offered is None or requested is None:
        flash("Invalid swap request. Add a skill you can teach first, then try again.", "error")
        return redirect(url_for("explore"))

    duplicate = db_fetchone(
        "SELECT id FROM swap_requests WHERE requester_id = %s AND receiver_id = %s "
        "AND offered_skill_id = %s AND requested_skill_id = %s "
        "AND status IN ('pending', 'accepted')",
        (uid, receiver_id, offered_id, requested_id),
    )
    if duplicate:
        flash("You already have an open request for this exact swap.", "error")
        return redirect(url_for("dashboard"))

    db_execute(
        "INSERT INTO swap_requests "
        "(requester_id, receiver_id, offered_skill_id, requested_skill_id, status) "
        "VALUES (%s, %s, %s, %s, 'pending')",
        (uid, receiver_id, offered_id, requested_id),
    )
    flash("Swap request sent!", "success")
    return redirect(url_for("dashboard"))


def update_swap_status(swap_id, new_status, from_status, receiver_only):
    """Atomic status change; returns True only if exactly one row changed."""
    uid = g.user["id"]
    if receiver_only:
        sql = (
            "UPDATE swap_requests SET status = %s "
            "WHERE id = %s AND status = %s AND receiver_id = %s"
        )
        params = (new_status, swap_id, from_status, uid)
    else:
        sql = (
            "UPDATE swap_requests SET status = %s "
            "WHERE id = %s AND status = %s AND (requester_id = %s OR receiver_id = %s)"
        )
        params = (new_status, swap_id, from_status, uid, uid)
    _, changed = db_execute(sql, params)
    return changed == 1


@app.route("/swaps/<int:swap_id>/accept", methods=["POST"])
@student_required
def accept_swap(swap_id):
    if update_swap_status(swap_id, "accepted", "pending", receiver_only=True):
        flash("Swap accepted. You can now message each other.", "success")
    else:
        flash("This request can no longer be accepted.", "error")
    return redirect(url_for("dashboard"))


@app.route("/swaps/<int:swap_id>/reject", methods=["POST"])
@student_required
def reject_swap(swap_id):
    if update_swap_status(swap_id, "rejected", "pending", receiver_only=True):
        flash("Swap request rejected.", "success")
    else:
        flash("This request can no longer be rejected.", "error")
    return redirect(url_for("dashboard"))


@app.route("/swaps/<int:swap_id>/complete", methods=["POST"])
@student_required
def complete_swap(swap_id):
    if update_swap_status(swap_id, "completed", "accepted", receiver_only=False):
        flash("Swap marked as completed. Don't forget to leave a review!", "success")
    else:
        flash("Only accepted swaps can be marked as completed.", "error")
    return redirect(url_for("dashboard"))


def get_swap_for_participant(swap_id):
    uid = g.user["id"]
    return db_fetchone(
        "SELECT id, status, requester_id, receiver_id FROM swap_requests "
        "WHERE id = %s AND (requester_id = %s OR receiver_id = %s)",
        (swap_id, uid, uid),
    )


# ---------------------------------------------------------------------------
# Student: messaging (JSON API) and reviews
# ---------------------------------------------------------------------------
@app.route("/api/swaps/<int:swap_id>/messages", methods=["GET", "POST"])
@student_required
def api_swap_messages(swap_id):
    uid = g.user["id"]
    swap = get_swap_for_participant(swap_id)
    if swap is None:
        return jsonify(error="Swap not found."), 404

    if request.method == "POST":
        if swap["status"] not in ("accepted", "completed"):
            return jsonify(error="Messaging opens once a swap is accepted."), 400

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = request.form
        text = payload.get("message_text")
        text = text.strip() if isinstance(text, str) else ""
        if not text:
            return jsonify(error="Message cannot be empty."), 400
        if len(text) > 1000:
            return jsonify(error="Message must be at most 1000 characters."), 400

        message_id, _ = db_execute(
            "INSERT INTO messages (swap_id, sender_id, message_text) VALUES (%s, %s, %s)",
            (swap_id, uid, text),
        )
        row = db_fetchone(
            "SELECT m.id, m.sender_id, u.name AS sender_name, m.message_text, m.created_at "
            "FROM messages m JOIN users u ON u.id = m.sender_id WHERE m.id = %s",
            (message_id,),
        )
        return jsonify(message=serialize_message(row, uid)), 201

    after_id = to_int(request.args.get("after_id"), 0)
    rows = db_fetchall(
        "SELECT m.id, m.sender_id, u.name AS sender_name, m.message_text, m.created_at "
        "FROM messages m JOIN users u ON u.id = m.sender_id "
        "WHERE m.swap_id = %s AND m.id > %s ORDER BY m.id ASC LIMIT 200",
        (swap_id, after_id),
    )
    return jsonify(
        messages=[serialize_message(r, uid) for r in rows],
        swap_status=swap["status"],
    )


@app.route("/swaps/<int:swap_id>/review", methods=["POST"])
@student_required
def review_swap(swap_id):
    uid = g.user["id"]
    swap = get_swap_for_participant(swap_id)
    if swap is None:
        flash("Swap not found.", "error")
        return redirect(url_for("dashboard"))
    if swap["status"] != "completed":
        flash("You can only review a completed swap.", "error")
        return redirect(url_for("dashboard"))

    rating = to_int(request.form.get("rating"))
    comment = request.form.get("comment", "").strip()
    if rating is None or not 1 <= rating <= 5:
        flash("Please choose a rating from 1 to 5 stars.", "error")
        return redirect(url_for("dashboard"))
    if len(comment) > 500:
        flash("Comment must be at most 500 characters.", "error")
        return redirect(url_for("dashboard"))

    reviewee_id = swap["receiver_id"] if swap["requester_id"] == uid else swap["requester_id"]

    if db_fetchone(
        "SELECT id FROM reviews WHERE swap_id = %s AND reviewer_id = %s", (swap_id, uid)
    ):
        flash("You have already reviewed this swap.", "error")
        return redirect(url_for("dashboard"))

    try:
        db_execute(
            "INSERT INTO reviews (swap_id, reviewer_id, reviewee_id, rating, comment) "
            "VALUES (%s, %s, %s, %s, %s)",
            (swap_id, uid, reviewee_id, rating, comment or None),
        )
    except IntegrityError:
        flash("You have already reviewed this swap.", "error")
    else:
        flash("Thanks! Your review was submitted.", "success")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_panel():
    stats = {
        "total_students": db_count("SELECT COUNT(*) AS c FROM users WHERE role = 'student'"),
        "total_skills": db_count("SELECT COUNT(*) AS c FROM skills"),
        "active_swaps": db_count(
            "SELECT COUNT(*) AS c FROM swap_requests WHERE status IN ('pending', 'accepted')"
        ),
        "completed_swaps": db_count(
            "SELECT COUNT(*) AS c FROM swap_requests WHERE status = 'completed'"
        ),
    }

    users = db_fetchall(
        "SELECT u.id, u.name, u.email, u.college, u.status, u.created_at, "
        "(SELECT COUNT(*) FROM skills s WHERE s.user_id = u.id) AS skill_count, "
        "(SELECT COUNT(*) FROM swap_requests w "
        " WHERE w.requester_id = u.id OR w.receiver_id = u.id) AS swap_count "
        "FROM users u WHERE u.role = 'student' ORDER BY u.created_at DESC, u.id DESC"
    )
    skills = db_fetchall(
        "SELECT s.id, s.skill_name, s.category, s.skill_type, s.description, s.created_at, "
        "u.name AS owner_name, u.email AS owner_email "
        "FROM skills s JOIN users u ON u.id = s.user_id "
        "ORDER BY s.created_at DESC, s.id DESC LIMIT 500"
    )
    swaps = db_fetchall(
        f"SELECT {SWAP_COLUMNS} {SWAP_JOINS} "
        "ORDER BY sr.created_at DESC, sr.id DESC LIMIT 500"
    )
    return render_template("admin.html", stats=stats, users=users, skills=skills, swaps=swaps)


@app.route("/admin/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def admin_toggle_user(user_id):
    user = db_fetchone(
        "SELECT id, name, status FROM users WHERE id = %s AND role = 'student'", (user_id,)
    )
    if user is None:
        flash("Student not found.", "error")
    else:
        new_status = "suspended" if user["status"] == "active" else "active"
        db_execute(
            "UPDATE users SET status = %s WHERE id = %s AND role = 'student'",
            (new_status, user_id),
        )
        verb = "suspended" if new_status == "suspended" else "re-activated"
        flash(f"{user['name']} has been {verb}.", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_delete_user(user_id):
    _, deleted = db_execute("DELETE FROM users WHERE id = %s AND role = 'student'", (user_id,))
    if deleted:
        flash("Student account deleted.", "success")
    else:
        flash("Student not found.", "error")
    return redirect(url_for("admin_panel"))


@app.route("/admin/skills/<int:skill_id>/delete", methods=["POST"])
@admin_required
def admin_delete_skill(skill_id):
    _, deleted = db_execute("DELETE FROM skills WHERE id = %s", (skill_id,))
    if deleted:
        flash("Skill removed.", "success")
    else:
        flash("Skill not found.", "error")
    return redirect(url_for("admin_panel"))


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )