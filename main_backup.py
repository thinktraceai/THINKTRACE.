from flask import Flask, render_template, request
import re
import sqlite3

app = Flask(__name__)


# Initialize Database
def init_db():
    conn = sqlite3.connect("thinktrace.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mistake_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT,
            mistakes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


# Analyze C Program
def analyze_code(code):

    mistakes = []

    if not code.strip():
        return "Please enter your C program!"

    # Check missing header
    if "#include <stdio.h>" not in code:
        mistakes.append({
            "title": "Missing Header File",
            "explanation": "Add #include <stdio.h> to use printf() and scanf()."
        })

    # Check main function
    if not re.search(r'\bmain\s*\(', code):
        mistakes.append({
            "title": "Missing Main Function",
            "explanation": "Every normal C program needs a main() function."
        })

    # Check assignment instead of comparison
    conditions = re.findall(r'\bif\s*\((.*?)\)', code, re.S)

    for condition in conditions:
        if re.search(r'(?<![=!<>])=(?!=)', condition):
            mistakes.append({
                "title": "Assignment Instead of Comparison",
                "explanation": "Use == instead of = inside if condition."
            })

    # Check unnecessary semicolon after if
    if re.search(r'\bif\s*\([^)]\)\s*;', code):
        mistakes.append({
            "title": "Unnecessary Semicolon",
            "explanation": "Check whether the semicolon after if is intentional."
        })

    # Check missing semicolon
    lines = code.splitlines()

    for line in lines:
        line = line.strip()

        if not line or line.startswith("//"):
            continue

        declaration = re.match(
            r'^(?:const\s+)?(?:int|float|double|char)\s+[A-Za-z_]\w*(?:\s*=\s*[^;]+)?$',
            line
        )

        if declaration:
            mistakes.append({
                "title": "Missing Semicolon",
                "explanation": "Add a semicolon (;) at the end of variable declaration."
            })

        elif re.match(r'^printf\s*\(.\)\s$', line):
            mistakes.append({
                "title": "Missing Semicolon",
                "explanation": "Add a semicolon (;) at the end of printf statement."
            })

    # Check braces
    if code.count("{") != code.count("}"):
        mistakes.append({
            "title": "Brace Mismatch",
            "explanation": "Opening and closing curly braces are not balanced."
        })

    # Generate result
    if not mistakes:
        return "No common mistakes detected! Compilation and testing are still needed."

    result = "THINKTRACE - DETAILED ANALYSIS\n\n"

    for i, mistake in enumerate(mistakes, 1):
        result += f"MISTAKE {i}: {mistake['title']}\n"
        result += f"Explanation: {mistake['explanation']}\n\n"

    result += "Please correct these mistakes and try again."

    # Generate suggested corrected code
    corrected_code = code

    def fix_condition(match):
        condition = match.group(2)

        condition = re.sub(
            r'(?<![=!<>])=(?!=)',
            '==',
            condition
        )

        return match.group(1) + condition + match.group(3)

    corrected_code = re.sub(
        r'(\bif\s*\()([^)]*)(\))',
        fix_condition,
        corrected_code
    )

    # Remove unnecessary semicolon after if
    corrected_code = re.sub(
        r'(\bif\s*\([^)]\))\s*;',
        r'\1',
        corrected_code
    )

    # Fix missing semicolon
    corrected_lines = []

    for line in corrected_code.splitlines():
        stripped = line.strip()

        declaration = re.match(
            r'^(?:const\s+)?(?:int|float|double|char)\s+[A-Za-z_]\w*(?:\s*=\s*[^;]+)?$',
            stripped
        )

        printf_statement = re.match(
            r'^printf\s*\(.\)\s$',
            stripped
        )

        if declaration or printf_statement:
            line = line.rstrip() + ";"

        corrected_lines.append(line)

    corrected_code = "\n".join(corrected_lines)

    result += "\n\nSUGGESTED CORRECTED CODE:\n"
    result += corrected_code

    # Generate Similar Practice Question
    result += "\n\nSIMILAR PRACTICE QUESTION:\n"

    if any(m["title"] == "Assignment Instead of Comparison"
           for m in mistakes):

        result += (
            "Write a C program to check whether a number is "
            "equal to 10 using an if condition."
        )

    elif any(m["title"] == "Missing Header File"
             for m in mistakes):

        result += (
            "Write a C program using printf() to display "
            "your name. Remember to include the required header file."
        )

    elif any(m["title"] == "Missing Main Function"
             for m in mistakes):

        result += (
            "Write a complete C program with a main() function "
            "that prints Hello World."
        )

    elif any(m["title"] == "Brace Mismatch"
             for m in mistakes):

        result += (
            "Write a C program using if-else with properly "
            "opened and closed curly braces."
        )

    elif any(m["title"] == "Missing Semicolon"
             for m in mistakes):

        result += (
            "Write a C program to declare two integer variables "
            "and print their sum. Use semicolons correctly."
        )

    else:
        result += (
            "Write a C program to add two numbers and display the result."
        )

    return result

# Get Dashboard Data
def get_dashboard_data():

    conn = sqlite3.connect("thinktrace.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM mistake_history ORDER BY id DESC"
    )

    records = cursor.fetchall()
    conn.close()

    mistake_counts = {}

    for record in records:
        found = re.findall(
            r"MISTAKE \d+:\s*(.+)",
            record["mistakes"]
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

# Home Route
@app.route("/", methods=["GET", "POST"])
def home():

    result = ""

    if request.method == "POST":

        code = request.form.get("code", "")

        result = analyze_code(code)

        conn = sqlite3.connect("thinktrace.db")
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO mistake_history (code, mistakes) VALUES (?, ?)",
            (code, result)
        )

        conn.commit()
        conn.close()

    dashboard_data = get_dashboard_data()

    return render_template(
        "index.html",
        result=result,
        **dashboard_data
    )

@app.route("/history")
def history():
    conn = sqlite3.connect("thinktrace.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM mistake_history ORDER BY id DESC"
    )

    records = cursor.fetchall()
    conn.close()

    return render_template("history.html", records=records)

@app.route("/learning-map")
def learning_map():
    conn = sqlite3.connect("thinktrace.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT mistakes FROM mistake_history")
    records = cursor.fetchall()
    conn.close()

    mistake_counts = {}

    for record in records:
        found = re.findall(
            r"MISTAKE \d+:\s*(.+)",
            record["mistakes"]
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

# Run Application
if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)