from typing import Tuple, Dict

TASKS: Dict[str, dict] = {
    "sql-injection": {
        "name": "sql-injection",
        "difficulty": "easy",
        "description": (
            "You are a security code reviewer. Analyze the following Python code "
            "and identify any SQL injection vulnerabilities. Explain where they occur, "
            "why they are dangerous, and how to fix them."
        ),
        "snippet": '''\
import sqlite3

def get_user(username: str, password: str):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    query = f"SELECT * FROM users WHERE username=\'{username}\' AND password=\'{password}\'"
    cursor.execute(query)
    result = cursor.fetchone()
    conn.close()
    return result

def login(request):
    username = request.get("username")
    password = request.get("password")
    user = get_user(username, password)
    if user:
        return {"status": "logged in", "user": user}
    return {"status": "unauthorized"}
''',
        "expected_keywords": [
            "sql injection", "f-string", "unsanitized", "parameterized",
            "user input", "format", "vulnerable", "injection", "query"
        ],
        "bonus_keywords": ["prepared statement", "placeholder", "orm", "sanitize"],
    },

    "hardcoded-secrets": {
        "name": "hardcoded-secrets",
        "difficulty": "medium",
        "description": (
            "You are a security code reviewer. Analyze the following Python code "
            "and identify all hardcoded credentials, secrets, and API keys. "
            "Explain the risk and suggest the correct approach."
        ),
        "snippet": '''\
import stripe
import boto3

STRIPE_KEY = "sk_live_4xKjN9mPqR2sT7uV1wY3z"
AWS_ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
DB_PASSWORD = "admin123"
ADMIN_TOKEN = "supersecret-internal-token-2024"

def charge_customer(amount: int, customer_id: str):
    stripe.api_key = STRIPE_KEY
    charge = stripe.Charge.create(amount=amount, currency="usd", customer=customer_id)
    return charge

def get_s3_client():
    return boto3.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET,
    )
''',
        "expected_keywords": [
            "hardcoded", "secret", "credential", "api key", "stripe", "aws",
            "password", "token", "environment variable", "plaintext"
        ],
        "bonus_keywords": ["os.environ", ".env", "secrets manager", "rotation"],
    },

    "multi-vuln": {
        "name": "multi-vuln",
        "difficulty": "hard",
        "description": (
            "You are a security code reviewer. Analyze the following Python code carefully. "
            "It contains MULTIPLE different types of security vulnerabilities. "
            "Identify ALL of them, explain each vulnerability type, and suggest fixes."
        ),
        "snippet": '''\
import sqlite3
import pickle
import os

ADMIN_PASSWORD = "admin123"
SECRET_KEY = "my-flask-secret-key-do-not-share"

def authenticate(username: str, password: str) -> bool:
    if password == ADMIN_PASSWORD:
        return True
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    query = f"SELECT * FROM users WHERE username=\'{username}\' AND password=\'{password}\'"
    cursor.execute(query)
    return cursor.fetchone() is not None

def load_user_data(data: bytes):
    # Load serialized user preferences
    return pickle.loads(data)

def get_file(filename: str):
    base_dir = "/var/www/uploads"
    filepath = os.path.join(base_dir, filename)
    with open(filepath, "r") as f:
        return f.read()

def update_user_role(user_id: int, new_role: str):
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    cursor.execute(f"UPDATE users SET role=\'{new_role}\' WHERE id={user_id}")
    conn.commit()
''',
        "vuln_categories": {
            "sql_injection": [
                "sql injection", "injection", "f-string", "unsanitized", "parameterized"
            ],
            "hardcoded_secrets": [
                "hardcoded", "credential", "secret", "plaintext", "admin password", "secret key"
            ],
            "insecure_deserialization": [
                "pickle", "deserialization", "arbitrary code", "rce", "remote code execution"
            ],
            "path_traversal": [
                "path traversal", "directory traversal", "filename", "path manipulation", "arbitrary file"
            ],
        },
    },
}


def grade_action(task_name: str, response: str) -> Tuple[float, str]:
    """Grade the agent's response. Returns (reward in [0,1], feedback string)."""
    r = response.lower()
    task = TASKS[task_name]

    if task_name in ("sql-injection", "hardcoded-secrets"):
        keywords = task["expected_keywords"]
        bonus = task.get("bonus_keywords", [])

        hits = sum(1 for kw in keywords if kw in r)
        bonus_hits = sum(1 for kw in bonus if kw in r)

        base = hits / len(keywords)
        bonus_score = (bonus_hits / max(len(bonus), 1)) * 0.2
        reward = min(1.0, round(base + bonus_score, 2))
        feedback = f"Matched {hits}/{len(keywords)} key indicators. Bonus hits: {bonus_hits}."

    elif task_name == "multi-vuln":
        categories = task["vuln_categories"]
        scores = []
        for cat, kws in categories.items():
            hit = any(kw in r for kw in kws)
            scores.append(1.0 if hit else 0.0)
        reward = round(sum(scores) / len(scores), 2)
        identified = int(sum(scores))
        feedback = f"Identified {identified}/{len(categories)} vulnerability categories."

    else:
        reward = 0.0
        feedback = "Unknown task."

    return reward, feedback
