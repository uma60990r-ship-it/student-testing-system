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


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for("login"))
            if user["role"] not in roles:
                flash("Недостаточно прав для этого действия.")
                return redirect(url_for("index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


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

    sql = """
        SELECT t.id, t.title, t.description, t.time_limit_min, t.pass_score, t.is_active,
               (SELECT COUNT(*) FROM questions q WHERE q.test_id = t.id) AS question_count
        FROM tests t
        WHERE 1=1
    """
    params = []

    if current_user()["role"] == "student":
        sql += " AND t.is_active = 1"
    else:
        if status == "active":
            sql += " AND t.is_active = 1"
        elif status == "inactive":
            sql += " AND t.is_active = 0"

    if q:
        sql += " AND t.title LIKE ?"
        params.append(f"%{q}%")

    order_map = {
        "id_desc": "t.id DESC",
        "title_asc": "t.title ASC",
        "pass_desc": "t.pass_score DESC",
    }
    sql += f" ORDER BY {order_map.get(sort, 't.id DESC')}"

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


@app.route("/tests/new", methods=["GET", "POST"])
@login_required
@role_required("admin", "teacher")
def create_test():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        time_limit_min = max(1, int(request.form.get("time_limit_min", 30) or 30))
        pass_score = min(100, max(0, int(request.form.get("pass_score", 60) or 60)))
        is_active = 1 if request.form.get("is_active") == "on" else 0

        if not title:
            flash("Введите название теста.")
        else:
            with get_connection() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO tests (title, description, time_limit_min, pass_score, created_by, is_active)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (title, description, time_limit_min, pass_score, current_user()["id"], is_active),
                )
                test_id = cur.lastrowid
            flash("Тест создан. Теперь добавьте вопросы.")
            return redirect(url_for("manage_test", test_id=test_id))

    return render_template("test_form.html", user=current_user(), test=None)


@app.route("/tests/<int:test_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("admin", "teacher")
def edit_test(test_id):
    with get_connection() as conn:
        test = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        if not test:
            flash("Тест не найден.")
            return redirect(url_for("index"))

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            time_limit_min = max(1, int(request.form.get("time_limit_min", 30) or 30))
            pass_score = min(100, max(0, int(request.form.get("pass_score", 60) or 60)))
            is_active = 1 if request.form.get("is_active") == "on" else 0

            if not title:
                flash("Введите название теста.")
            else:
                conn.execute(
                    """
                    UPDATE tests
                    SET title = ?, description = ?, time_limit_min = ?, pass_score = ?, is_active = ?
                    WHERE id = ?
                    """,
                    (title, description, time_limit_min, pass_score, is_active, test_id),
                )
                flash("Тест обновлён.")
                return redirect(url_for("manage_test", test_id=test_id))

    return render_template("test_form.html", user=current_user(), test=test)


@app.route("/tests/<int:test_id>/delete", methods=["POST"])
@login_required
@role_required("admin", "teacher")
def delete_test(test_id):
    with get_connection() as conn:
        conn.execute("DELETE FROM tests WHERE id = ?", (test_id,))
    flash("Тест удалён.")
    return redirect(url_for("index"))


@app.route("/tests/<int:test_id>/manage", methods=["GET", "POST"])
@login_required
@role_required("admin", "teacher")
def manage_test(test_id):
    with get_connection() as conn:
        test = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        if not test:
            flash("Тест не найден.")
            return redirect(url_for("index"))

        if request.method == "POST":
            prompt = request.form.get("prompt", "").strip()
            points = max(1, int(request.form.get("points", 1) or 1))
            options = [
                request.form.get("opt1", "").strip(),
                request.form.get("opt2", "").strip(),
                request.form.get("opt3", "").strip(),
                request.form.get("opt4", "").strip(),
            ]
            correct_idx = int(request.form.get("correct_opt", 1) or 1) - 1

            filled = [(i, text) for i, text in enumerate(options) if text]
            if not prompt or len(filled) < 2:
                flash("Введите текст вопроса и минимум 2 варианта ответа.")
            else:
                cur = conn.execute(
                    "INSERT INTO questions (test_id, prompt, points) VALUES (?, ?, ?)",
                    (test_id, prompt, points),
                )
                q_id = cur.lastrowid
                for i, text in filled:
                    conn.execute(
                        "INSERT INTO answer_options (question_id, option_text, is_correct) VALUES (?, ?, ?)",
                        (q_id, text, 1 if i == correct_idx else 0),
                    )
                flash("Вопрос добавлен.")
                return redirect(url_for("manage_test", test_id=test_id))

        questions = conn.execute(
            "SELECT id, prompt, points FROM questions WHERE test_id = ? ORDER BY id ASC",
            (test_id,),
        ).fetchall()
        options_by_q = {}
        for q in questions:
            options_by_q[q["id"]] = conn.execute(
                "SELECT id, option_text, is_correct FROM answer_options WHERE question_id = ? ORDER BY id ASC",
                (q["id"],),
            ).fetchall()

    return render_template(
        "manage_test.html",
        user=current_user(),
        test=test,
        questions=questions,
        options_by_q=options_by_q,
    )


@app.route("/questions/<int:question_id>/delete", methods=["POST"])
@login_required
@role_required("admin", "teacher")
def delete_question(question_id):
    with get_connection() as conn:
        q = conn.execute("SELECT test_id FROM questions WHERE id = ?", (question_id,)).fetchone()
        if q:
            conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
            flash("Вопрос удалён.")
            return redirect(url_for("manage_test", test_id=q["test_id"]))
    return redirect(url_for("index"))


@app.route("/tests/<int:test_id>/take", methods=["GET", "POST"])
@login_required
def take_test(test_id):
    with get_connection() as conn:
        test = conn.execute("SELECT * FROM tests WHERE id = ?", (test_id,)).fetchone()
        if not test or (not test["is_active"] and current_user()["role"] == "student"):
            flash("Тест недоступен.")
            return redirect(url_for("index"))

        questions = conn.execute(
            "SELECT id, prompt, points FROM questions WHERE test_id = ? ORDER BY id ASC",
            (test_id,),
        ).fetchall()
        if not questions:
            flash("В этом тесте пока нет вопросов.")
            return redirect(url_for("index"))

        options_by_q = {}
        for q in questions:
            options_by_q[q["id"]] = conn.execute(
                "SELECT id, option_text, is_correct FROM answer_options WHERE question_id = ? ORDER BY id ASC",
                (q["id"],),
            ).fetchall()

        if request.method == "POST":
            total_points = sum(q["points"] for q in questions)
            earned_points = 0

            cur = conn.execute(
                "INSERT INTO attempts (test_id, student_id) VALUES (?, ?)",
                (test_id, current_user()["id"]),
            )
            attempt_id = cur.lastrowid

            for q in questions:
                selected_id = request.form.get(f"q_{q['id']}")
                selected_opt_id = int(selected_id) if selected_id else None
                is_correct = 0
                if selected_opt_id:
                    opt = conn.execute(
                        "SELECT is_correct FROM answer_options WHERE id = ? AND question_id = ?",
                        (selected_opt_id, q["id"]),
                    ).fetchone()
                    if opt and opt["is_correct"] == 1:
                        is_correct = 1
                        earned_points += q["points"]

                conn.execute(
                    """
                    INSERT INTO attempt_answers (attempt_id, question_id, selected_option_id, is_correct)
                    VALUES (?, ?, ?, ?)
                    """,
                    (attempt_id, q["id"], selected_opt_id, is_correct),
                )

            score_pct = round((earned_points / total_points) * 100, 1) if total_points else 0.0
            passed = 1 if score_pct >= test["pass_score"] else 0

            conn.execute(
                """
                UPDATE attempts
                SET finished_at = CURRENT_TIMESTAMP, score_pct = ?, passed = ?
                WHERE id = ?
                """,
                (score_pct, passed, attempt_id),
            )
            flash(f"Тест завершён. Результат: {score_pct}% ({'Сдан' if passed else 'Не сдан'}).")
            return redirect(url_for("results"))

    return render_template(
        "take_test.html",
        user=current_user(),
        test=test,
        questions=questions,
        options_by_q=options_by_q,
    )


@app.route("/results")
@login_required
def results():
    with get_connection() as conn:
        if current_user()["role"] in ("admin", "teacher"):
            rows = conn.execute(
                """
                SELECT a.id, a.score_pct, a.passed, a.finished_at,
                       u.full_name AS student_name, t.title AS test_title
                FROM attempts a
                JOIN users u ON u.id = a.student_id
                JOIN tests t ON t.id = a.test_id
                ORDER BY a.id DESC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.id, a.score_pct, a.passed, a.finished_at,
                       u.full_name AS student_name, t.title AS test_title
                FROM attempts a
                JOIN users u ON u.id = a.student_id
                JOIN tests t ON t.id = a.test_id
                WHERE a.student_id = ?
                ORDER BY a.id DESC
                """,
                (current_user()["id"],),
            ).fetchall()

    return render_template("results.html", user=current_user(), rows=rows)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)