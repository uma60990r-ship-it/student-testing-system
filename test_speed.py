import sqlite3

conn = sqlite3.connect("testing.db")
conn.execute("PRAGMA foreign_keys = ON")

teacher_row = conn.execute(
    "SELECT id FROM users WHERE username = 'teacher'"
).fetchone()
teacher_id = teacher_row[0]

cur = conn.execute(
    """
    INSERT INTO tests (title, description, time_limit_min, pass_score, created_by, is_active)
    VALUES (?, ?, ?, ?, ?, 1)
    """,
    (
        "Основы Python (пробный тест)",
        "Лёгкий тест из 5 вопросов.",
        10,
        60,
        teacher_id,
    ),
)
test_id = cur.lastrowid

questions = [
    (
        "Какая функция выводит текст в консоль в Python?",
        [("echo()", 0), ("print()", 1), ("console.log()", 0), ("show()", 0)],
    ),
    (
        "С какого символа начинается комментарий в Python?",
        [("//", 0), ("/*", 0), ("#", 1), ("--", 0)],
    ),
    (
        "Какой тип данных используется для хранения целых чисел?",
        [("int", 1), ("str", 0), ("float", 0), ("bool", 0)],
    ),
    (
        "Какое расширение имеют файлы с кодом на Python?",
        [(".pt", 0), (".pyt", 0), (".html", 0), (".py", 1)],
    ),
    (
        "Какой фреймворк используется в этом проекте?",
        [("Django", 0), ("Flask", 1), ("FastAPI", 0), ("React", 0)],
    ),
]

for prompt, options in questions:
    q_id = conn.execute(
        "INSERT INTO questions (test_id, prompt, points) VALUES (?, ?, 1)",
        (test_id, prompt),
    ).lastrowid
    conn.executemany(
        "INSERT INTO answer_options (question_id, option_text, is_correct) VALUES (?, ?, ?)",
        [(q_id, text, is_correct) for text, is_correct in options],
    )

conn.commit()
conn.close()
print("Тест и 5 вопросов добавлены.")