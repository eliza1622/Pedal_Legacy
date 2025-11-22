import sqlite3
from contextlib import contextmanager
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = "users.db"

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

@contextmanager
def db_cursor():
    conn = get_db()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with db_cursor() as cur:
        cur.execute("PRAGMA foreign_keys = ON")
        # users table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                first_name TEXT,
                last_name TEXT,
                age TEXT,
                address TEXT,
                zip_code TEXT,
                country TEXT,
                email TEXT UNIQUE,
                password TEXT
            )
        """)
        # products table (kept because cart and orders rely on it)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                description TEXT,
                price REAL,
                image TEXT
            )
        """)
        # cart table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS cart (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                product_id INTEGER,
                quantity INTEGER DEFAULT 1,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(product_id) REFERENCES products(id)
            )
        """)
        # orders table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                total_price REAL,
                created_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        # order_items table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                product_id INTEGER,
                quantity INTEGER,
                price REAL,
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(product_id) REFERENCES products(id)
            )
        """)
        # logs table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT,
                timestamp TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

# -------------- USER FUNCTIONS --------------

def create_user(first_name, last_name, age, address, zip_code, country, email, password_plain):
    hashed = generate_password_hash(password_plain)
    try:
        with db_cursor() as cur:
            cur.execute("""
                INSERT INTO users (first_name, last_name, age, address, zip_code, country, email, password)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (first_name, last_name, age, address, zip_code, country, email, hashed))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        return None

def get_user_by_email(email):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        return dict(row) if row else None

def verify_user(email, password_plain):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        if not row:
            return None
        if check_password_hash(row["password"], password_plain):
            return dict(row)
        return None

# -------------- CART FUNCTIONS --------------

def add_to_cart(user_id, product_id, quantity=1):
    with db_cursor() as cur:
        cur.execute("SELECT id, quantity FROM cart WHERE user_id=? AND product_id=?", (user_id, product_id))
        row = cur.fetchone()
        if row:
            new_q = row["quantity"] + quantity
            cur.execute("UPDATE cart SET quantity=? WHERE id=?", (new_q, row["id"]))
            return row["id"]
        else:
            cur.execute("INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, ?)", (user_id, product_id, quantity))
            return cur.lastrowid

def update_cart_item(cart_id, quantity):
    with db_cursor() as cur:
        if quantity <= 0:
            cur.execute("DELETE FROM cart WHERE id = ?", (cart_id,))
        else:
            cur.execute("UPDATE cart SET quantity = ? WHERE id = ?", (quantity, cart_id))

def remove_cart_item(cart_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM cart WHERE id = ?", (cart_id,))

def get_cart_for_user(user_id):
    with db_cursor() as cur:
        cur.execute("""
            SELECT c.id as cart_id, p.id as product_id, p.name, p.description, p.price, p.image, c.quantity
            FROM cart c JOIN products p ON c.product_id = p.id
            WHERE c.user_id = ?
        """, (user_id,))
        rows = cur.fetchall()
        return [dict(r) for r in rows]

def clear_cart_for_user(user_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))

# -------------- ORDERS FUNCTIONS --------------

def create_order_from_cart(user_id):
    items = get_cart_for_user(user_id)
    if not items:
        return None

    total = sum(item["price"] * item["quantity"] for item in items)
    created_at = datetime.utcnow().isoformat()

    with db_cursor() as cur:
        cur.execute("INSERT INTO orders (user_id, total_price, created_at) VALUES (?, ?, ?)", (user_id, total, created_at))
        order_id = cur.lastrowid
        for item in items:
            cur.execute("""
                INSERT INTO order_items (order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
            """, (order_id, item["product_id"], item["quantity"], item["price"]))
        cur.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
    return order_id

def get_orders_for_user(user_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
        orders = [dict(r) for r in cur.fetchall()]
        for ord in orders:
            cur.execute("SELECT oi.*, p.name FROM order_items oi JOIN products p ON oi.product_id = p.id WHERE oi.order_id = ?", (ord["id"],))
            ord["items"] = [dict(x) for x in cur.fetchall()]
        return orders

# -------------- LOGS FUNCTIONS --------------

def log_action(user_id, action):
    ts = datetime.utcnow().isoformat()
    with db_cursor() as cur:
        cur.execute("INSERT INTO logs (user_id, action, timestamp) VALUES (?, ?, ?)", (user_id, action, ts))

def get_logs(limit=100):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in cur.fetchall()]

# Initialize DB automatically on import
init_db()
