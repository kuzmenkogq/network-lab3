import sqlite3
from functools import wraps
from pathlib import Path

from flask import Flask, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False

DB_FILE = Path(__file__).resolve().parent / "shop.db"

FIELDS = {
    "name": str,
    "price": (int, float),
    "color": str,
    "weight": (int, float),
    "quantity": int,
}

DEFAULT_USERS = {
    "admin": "admin123",
    "student": "qwerty",
}

DEFAULT_ITEMS = [
    {"name": "T-shirt", "price": 450.0, "color": "white", "weight": 0.2, "quantity": 25},
    {"name": "Jeans", "price": 1200.0, "color": "blue", "weight": 0.7, "quantity": 10},
    {"name": "Sneakers", "price": 2500.0, "color": "black", "weight": 1.1, "quantity": 7},
    {"name": "Cap", "price": 300.0, "color": "red", "weight": 0.1, "quantity": 40},
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users (
               username      TEXT PRIMARY KEY,
               password_hash TEXT NOT NULL
           )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS items (
               id       INTEGER PRIMARY KEY AUTOINCREMENT,
               name     TEXT NOT NULL,
               price    REAL NOT NULL,
               color    TEXT NOT NULL,
               weight   REAL NOT NULL,
               quantity INTEGER NOT NULL DEFAULT 0
           )"""
    )
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            [(u, generate_password_hash(p)) for u, p in DEFAULT_USERS.items()],
        )
    if conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO items (name, price, color, weight, quantity) "
            "VALUES (:name, :price, :color, :weight, :quantity)",
            DEFAULT_ITEMS,
        )
    conn.commit()
    conn.close()


def error(status, message):
    response = jsonify({"error": message})
    response.status_code = status
    return response


def check_user(username, password):
    row = get_db().execute(
        "SELECT password_hash FROM users WHERE username = ?", (username,)
    ).fetchone()
    return row is not None and check_password_hash(row["password_hash"], password)


def auth_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_user(auth.username, auth.password):
            response = error(401, "Unauthorized")
            response.headers["WWW-Authenticate"] = 'Basic realm="Shop API"'
            return response
        return f(*args, **kwargs)
    return wrapper


def validate(data, partial=False):
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object"

    unknown = set(data) - set(FIELDS) - {"id"}
    if unknown:
        return None, f"Unknown fields: {', '.join(sorted(unknown))}"

    result = {}
    for field, types in FIELDS.items():
        if field not in data:
            if not partial and field != "quantity":
                return None, f"Field '{field}' is required"
            continue
        value = data[field]
        if isinstance(value, bool) or not isinstance(value, types):
            return None, f"Field '{field}' has wrong type"
        if field in ("price", "weight", "quantity") and value < 0:
            return None, f"Field '{field}' must be non-negative"
        if field in ("name", "color") and not value.strip():
            return None, f"Field '{field}' must not be empty"
        result[field] = value

    if partial and not result:
        return None, "Nothing to update"
    return result, None


def row_to_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "price": row["price"],
        "color": row["color"],
        "weight": row["weight"],
        "quantity": row["quantity"],
    }


def find_item(item_id):
    return get_db().execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()


def update_item_in_db(item_id, fields):
    sets = ", ".join(f"{k} = ?" for k in fields)
    get_db().execute(f"UPDATE items SET {sets} WHERE id = ?", (*fields.values(), item_id))


@app.route("/items", methods=["GET"])
@auth_required
def get_items():
    rows = get_db().execute("SELECT * FROM items ORDER BY id").fetchall()
    return jsonify([row_to_dict(r) for r in rows])


@app.route("/items", methods=["POST"])
@auth_required
def create_item():
    data, err = validate(request.get_json(silent=True))
    if err:
        return error(400, err)
    data.setdefault("quantity", 0)
    db = get_db()
    cursor = db.execute(
        "INSERT INTO items (name, price, color, weight, quantity) "
        "VALUES (:name, :price, :color, :weight, :quantity)",
        data,
    )
    db.commit()
    response = jsonify(row_to_dict(find_item(cursor.lastrowid)))
    response.status_code = 201
    response.headers["Location"] = f"/items/{cursor.lastrowid}"
    return response


@app.route("/items", methods=["PUT"])
@auth_required
def update_items():
    data = request.get_json(silent=True)
    if not isinstance(data, list) or not data:
        return error(400, "Request body must be a non-empty JSON array of items")

    updates = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            return error(400, "Every item must be an object with integer 'id'")
        if find_item(item["id"]) is None:
            return error(404, f"Item {item['id']} not found")
        fields, err = validate(item, partial=True)
        if err:
            return error(400, f"Item {item['id']}: {err}")
        updates.append((item["id"], fields))

    db = get_db()
    for item_id, fields in updates:
        update_item_in_db(item_id, fields)
    db.commit()
    return jsonify([row_to_dict(find_item(item_id)) for item_id, _ in updates])


@app.route("/items", methods=["DELETE"])
@auth_required
def delete_items():
    db = get_db()
    count = db.execute("DELETE FROM items").rowcount
    db.commit()
    return jsonify({"deleted": count})


@app.route("/items/<int:item_id>", methods=["GET"])
@auth_required
def get_item(item_id):
    row = find_item(item_id)
    if row is None:
        return error(404, f"Item {item_id} not found")
    return jsonify(row_to_dict(row))


@app.route("/items/<int:item_id>", methods=["PUT"])
@auth_required
def update_item(item_id):
    if find_item(item_id) is None:
        return error(404, f"Item {item_id} not found")
    fields, err = validate(request.get_json(silent=True), partial=True)
    if err:
        return error(400, err)
    db = get_db()
    update_item_in_db(item_id, fields)
    db.commit()
    return jsonify(row_to_dict(find_item(item_id)))


@app.route("/items/<int:item_id>", methods=["DELETE"])
@auth_required
def delete_item(item_id):
    if find_item(item_id) is None:
        return error(404, f"Item {item_id} not found")
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
    db.commit()
    return jsonify({"deleted": item_id})


@app.errorhandler(404)
def not_found(e):
    return error(404, "Not found")


@app.errorhandler(405)
def method_not_allowed(e):
    return error(405, "Method not allowed")


init_db()

if __name__ == "__main__":
    app.run(port=8000, debug=True)
