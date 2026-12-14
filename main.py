from flask import Flask, render_template, request, redirect, url_for, session
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
import re
import os
import textwrap

# ==========================================
# THINKTRACE - SMART PROGRAMMING LOGIC ANALYZER
# ==========================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "thinktrace-development-key"
)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

csrf = CSRFProtect(app)

DATABASE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "thinktrace.db"
)


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mistake_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT,
                mistakes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                user_id INTEGER
            )
        """)

        cursor.execute("PRAGMA table_info(mistake_history)")

        columns = [
            column["name"]
            for column in cursor.fetchall()
        ]

        if "user_id" not in columns:
            cursor.execute(
                "ALTER TABLE mistake_history ADD COLUMN user_id INTEGER"
            )

        conn.commit()

    finally:
        conn.close()


# ==========================================
# LOGIN PROTECTION
# ==========================================

def login_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        return route_function(*args, **kwargs)

    return wrapper


# ==========================================
# STUDENT REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    error = ""

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            error = "Please fill in all fields."

        elif len(password) < 8:
            error = "Password must be at least 8 characters."

        elif len(username) > 50 or len(email) > 254:
            error = "Username or email is too long."

        else:

            conn = get_db_connection()

            try:
                password_hash = generate_password_hash(password)

                conn.execute(
                    """
                    INSERT INTO users
                    (username, email, password_hash)
                    VALUES (?, ?, ?)
                    """,
                    (username, email, password_hash)
                )

                conn.commit()

                return redirect(url_for("login"))

            except sqlite3.IntegrityError:
                error = "This email is already registered."

            finally:
                conn.close()

    return render_template("register.html", error=error)


# ==========================================
# STUDENT LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    error = ""

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db_connection()

        try:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        finally:
            conn.close()

        if user and check_password_hash(
            user["password_hash"],
            password
        ):

            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]

            return redirect(url_for("home"))

        error = "Invalid email or password."

    return render_template("login.html", error=error)


# ==========================================
# STUDENT LOGOUT
# ==========================================

@app.route("/logout", methods=["GET", "POST"])
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# REMOVE COMMENTS FOR BASIC ANALYSIS
# ==========================================

def remove_comments(code):

    pattern = (
        r'"(?:\\.|[^"\\])*"'
        r'|\'(?:\\.|[^\'\\])*\''
        r'|//[^\n]*'
        r'|/\*[\s\S]*?\*/'
    )

    def replace_comment(match):

        value = match.group(0)

        if value.startswith('"') or value.startswith("'"):
            return value

        return " "

    return re.sub(pattern, replace_comment, code)


# ==========================================
# C PROGRAM ANALYZER
# ==========================================

def analyze_code(code):

    mistakes = []
    quality_score = 100

    if not code.strip():
        return (
            "Please enter your C program!\n\n"
            "CODE QUALITY SCORE: Not Available"
        )

    clean_code = remove_comments(code)

    def add_mistake(title, explanation, deduction=10):

        nonlocal quality_score

        # Avoid duplicate mistake categories.
        if any(m["title"] == title for m in mistakes):
            return

        mistakes.append({
            "title": title,
            "explanation": explanation
        })

        quality_score -= deduction

    # Missing Header File
    has_header = bool(re.search(
        r'^\s*#\s*include\s*<stdio\.h>',
        clean_code,
        re.M
    ))

    if not has_header:
        add_mistake(
            "Missing Header File",
            "Add #include <stdio.h> to use printf() and scanf()."
        )

    # Missing Main Function
    has_main = bool(re.search(
        r'\bmain\s*\(',
        clean_code
    ))

    if not has_main:
        add_mistake(
            "Missing Main Function",
            "A normal C program needs a main() function."
        )

    # Assignment Instead of Comparison
    conditions = re.findall(
        r'\b(?:if|while)\s*\(([^()]*)\)',
        clean_code
    )

    for condition in conditions:

        if re.search(r'(?<![=!<>])=(?!=)', condition):

            add_mistake(
                "Assignment Instead of Comparison",
                "Use == instead of = inside a condition when comparing values."
            )

            break

# Unnecessary Semicolon After If
    if re.search(
        r'\bif\s*\([^)]*\)\s*;',
        clean_code
    ):

        add_mistake(
            "Unnecessary Semicolon",
            "Remove the unnecessary semicolon immediately after the if condition."
        )

    # Missing Semicolon
    for line in clean_code.splitlines():

        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            continue

        if re.search(r'\bif\s*\([^)]*\)\s*;', stripped):
            continue


        if re.match(
            r'^(if|else|for|while|switch)\b',
            stripped
        ):
            continue

        if stripped in ("{", "}", "};"):
            continue

        declaration = re.match(
            r'^(?:const\s+)?(?:int|float|double|char)\s+'
            r'[A-Za-z_]\w*(?:\s*=\s*[^;{}]+)?$',
            stripped
        )

        printf_statement = re.match(
            r'^printf\s*\(.\)\s$',
            stripped
        )

        scanf_statement = re.match(
            r'^scanf\s*\(.\)\s$',
            stripped
        )

        return_statement = re.match(
            r'^return\s+[^;{}]+$',
            stripped
        )

        if (
            declaration
            or printf_statement
            or scanf_statement
            or return_statement
        ):

            add_mistake(
                "Missing Semicolon",
                "Add a semicolon (;) at the end of this statement."
            )

    # Brace Mismatch
    if clean_code.count("{") != clean_code.count("}"):

        add_mistake(
            "Brace Mismatch",
            "Opening and closing curly braces are not balanced."
        )

    # Parenthesis Mismatch
    if clean_code.count("(") != clean_code.count(")"):

        add_mistake(
            "Parenthesis Mismatch",
            "Check whether all opening and closing parentheses are balanced."
        )

    quality_score = max(0, min(100, quality_score))

    # Analysis Result
    result = "THINKTRACE - DETAILED ANALYSIS\n\n"
    result += f"CODE QUALITY SCORE: {quality_score}/100\n\n"

    if not mistakes:

        result += "No common mistakes detected!\n\n"

        result += (
            "Note: This is a basic rule-based analysis. "
            "Compilation and testing are still required."
        )

        return result

    for index, mistake in enumerate(mistakes, 1):

        result += f"MISTAKE {index}: {mistake['title']}\n"
        result += f"Explanation: {mistake['explanation']}\n\n"

    result += "Please review these mistakes and correct your program."

    # ======================================
    # SUGGESTED CORRECTED CODE
    # ======================================

    corrected_code = code

    # Fix assignment instead of comparison
    def fix_condition(match):

        condition = match.group(2)

        condition = re.sub(
            r'(?<![=!<>])=(?!=)',
            '==',
            condition
        )

        return match.group(1) + condition + match.group(3)

    corrected_code = re.sub(
        r'(\b(?:if|while)\s*\()([^()]*)((?:\)))',
        fix_condition,
        corrected_code
    )

    # Remove unnecessary semicolon after if
    corrected_code = re.sub(
        r'(\bif\s*\([^)]*\))\s*;',
        r'\1',
        corrected_code
    )

    # Add missing semicolons to basic statements
    corrected_lines = []

    for line in corrected_code.splitlines():

        stripped = line.strip()

        declaration = re.match(
            r'^(?:const\s+)?(?:int|float|double|char)\s+'
            r'[A-Za-z_]\w*(?:\s*=\s*[^;{}]+)?$',
            stripped
        )

        printf_statement = re.match(
            r'^printf\s*\(.*\)\s*$',
            stripped
        )

        scanf_statement = re.match(
            r'^scanf\s*\(.*\)\s*$',
            stripped
        )

        return_statement = re.match(
            r'^return\s+[^;{}]+$',
            stripped
        )

        if (
            declaration
            or printf_statement
            or scanf_statement
            or return_statement
        ):

            line = line.rstrip() + ";"

        corrected_lines.append(line)

    corrected_code = "\n".join(corrected_lines)

    # Add missing stdio header
    if not re.search(
        r'^\s*#\s*include\s*<stdio\.h>',
        remove_comments(corrected_code),
        re.M
    ):

        corrected_code = (
            "#include <stdio.h>\n" + corrected_code.lstrip()
        )

    # Add basic main function if missing
    if not re.search(
        r'\bmain\s*\(',
        remove_comments(corrected_code)
    ):

        lines = corrected_code.splitlines()

        header_lines = [
            line for line in lines
            if line.strip().startswith("#")
        ]

        body_lines = [
            line for line in lines
            if not line.strip().startswith("#")
        ]

        body = "\n".join(body_lines).strip()

        if body:
            indented_body = textwrap.indent(body, "    ")

            corrected_code = (
                "\n".join(header_lines)
                + "\n\nint main(void)\n{\n"
                + indented_body
                + "\n    return 0;\n}\n"
            )

        else:
            corrected_code = (
                "\n".join(header_lines)
                + "\n\nint main(void)\n{\n"
                + "    return 0;\n"
                + "}\n"
            )

    result += "\n\nSUGGESTED CORRECTED CODE:\n"
    result += corrected_code

    # ======================================
    # SIMILAR PRACTICE QUESTION
    # ======================================

    mistake_titles = [
        mistake["title"]
        for mistake in mistakes
    ]

    result += "\n\nSIMILAR PRACTICE QUESTION:\n"

    if "Assignment Instead of Comparison" in mistake_titles:

        result += (
            "Write a C program to check whether a number "
            "is equal to 10 using an if condition."
        )

    elif "Unnecessary Semicolon" in mistake_titles:

        result += (
            "Write a C program using an if condition "
            "without an unnecessary semicolon."
        )

    elif "Missing Header File" in mistake_titles:

        result += (
            "Write a C program using printf() to display "
            "your name. Include the required header file."
        )

    elif "Missing Main Function" in mistake_titles:

        result += (
            "Write a complete C program with a main() "
            "function that prints Hello World."
        )

    elif "Brace Mismatch" in mistake_titles:

        result += (
            "Write a C program using if-else with "
            "properly matched curly braces."
        )

    elif "Parenthesis Mismatch" in mistake_titles:

        result += (
            "Write a C program using if conditions with "
            "correctly matched parentheses."
        )

    elif "Missing Semicolon" in mistake_titles:

        result += (
            "Write a C program to declare two integer "
            "variables and print their sum using correct semicolons."
        )

    else:

        result += (
            "Write a C program to add two numbers "
            "and display the result."
        )

    result += (
        "\n\nNote: Suggested corrections are basic "
        "pattern-based suggestions. Review and compile "
        "the corrected code before using it."
    )

    return result


# ==========================================
# GET DASHBOARD DATA
# ==========================================

def get_dashboard_data():

    conn = get_db_connection()

    try:

        records = conn.execute(
            """
            SELECT * FROM mistake_history
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (session["user_id"],)
        ).fetchall()

    finally:
        conn.close()

    mistake_counts = {}

    for record in records:

        found = re.findall(
            r"MISTAKE \d+:\s*(.+)",
            record["mistakes"] or ""
        )

        for mistake in found:

            mistake = mistake.strip()

            mistake_counts[mistake] = (
                mistake_counts.get(mistake, 0) + 1
            )

    return {
        "total_analyses": len(records),
        "recent_records": records[:5],
        "mistake_counts": mistake_counts
    }


# ==========================================
# HOME / DASHBOARD
# ==========================================

@app.route("/", methods=["GET", "POST"])
@login_required
def home():

    result = ""

    if request.method == "POST":

        code = request.form.get("code", "")

        result = analyze_code(code)

        conn = get_db_connection()

        try:

            conn.execute(
                """
                INSERT INTO mistake_history
                (code, mistakes, user_id)
                VALUES (?, ?, ?)
                """,
                (
                    code,
                    result,
                    session["user_id"]
                )
            )

            conn.commit()

        finally:
            conn.close()

    dashboard_data = get_dashboard_data()

    return render_template(
        "index.html",
        result=result,
        **dashboard_data
    )


# ==========================================
# ANALYSIS HISTORY
# ==========================================

@app.route("/history")
@login_required
def history():

    conn = get_db_connection()

    try:

        records = conn.execute(
            """
            SELECT * FROM mistake_history
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (session["user_id"],)
        ).fetchall()

    finally:
        conn.close()

    return render_template(
        "history.html",
        records=records
    )


# ==========================================
# PERSONAL LEARNING MAP
# ==========================================

@app.route("/learning-map")
@login_required
def learning_map():

    conn = get_db_connection()

    try:

        records = conn.execute(
            """
            SELECT mistakes FROM mistake_history
            WHERE user_id = ?
            """,
            (session["user_id"],)
        ).fetchall()

    finally:
        conn.close()

    mistake_counts = {}

    for record in records:

        found = re.findall(
            r"MISTAKE \d+:\s*(.+)",
            record["mistakes"] or ""
        )

        for mistake in found:

            mistake = mistake.strip()

            mistake_counts[mistake] = (
                mistake_counts.get(mistake, 0) + 1
            )

    total_analyses = len(records)

    return render_template(
        "learning_map.html",
        mistake_counts=mistake_counts,
        total_analyses=total_analyses
    )


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    init_db()

    app.run(
        debug=os.environ.get("FLASK_DEBUG") == "1",
        port=int(os.environ.get("PORT", 5000))
    )