from functools import wraps
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from db import get_connection, init_db

app = Flask(__name__)
app.secret_key = "dev-secret-change-me"


def current_user():
    if "user_id" not in session:
        return None
    if not hasattr(g, "_user"):
        with get_connection() as conn:
            g._user = conn.execute(
                "SELECT id, username, full_name, role FROM users WHERE id = ?",
                (session["user_id"],),
            ).fetchone()
    return g._user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_connection() as conn:
            user = conn.execute(
                "SELECT id, username, password_hash, full_name, role FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
        flash("Неверный логин или пароль.")
    return render_template("login.html", user=current_user())


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "id_desc")

    sql = "SELECT id, title, description, time_limit_min, pass_score, is_active FROM tests WHERE 1=1"
    params = []

    if q:
        sql += " AND title LIKE ?"
        params.append(f"%{q}%")
    if status == "active":
        sql += " AND is_active = 1"
    elif status == "inactive":
        sql += " AND is_active = 0"

    order_map = {
        "id_desc": "id DESC",
        "title_asc": "title ASC",
        "pass_desc": "pass_score DESC",
    }
    sql += f" ORDER BY {order_map.get(sort, 'id DESC')}"

    with get_connection() as conn:
        tests = conn.execute(sql, params).fetchall()

    return render_template(
        "index.html",
        user=current_user(),
        tests=tests,
        q=q,
        status=status,
        sort=sort,
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)