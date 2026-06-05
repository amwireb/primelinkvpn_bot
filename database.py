import sqlite3
from datetime import datetime

DB_PATH = "primelink.db"

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self._create_tables()

    def _create_tables(self):
        c = self.conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                joined_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                plan_key TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT
            )
        """)
        self.conn.commit()

    def add_user(self, user_id, username, full_name):
        c = self.conn.cursor()
        c.execute("""
            INSERT OR IGNORE INTO users (user_id, username, full_name, joined_at)
            VALUES (?, ?, ?, ?)
        """, (user_id, username, full_name, datetime.now().strftime("%Y-%m-%d %H:%M")))
        self.conn.commit()

    def create_order(self, user_id, plan_key, price):
        c = self.conn.cursor()
        c.execute("""
            INSERT INTO orders (user_id, plan_key, status, created_at)
            VALUES (?, ?, 'pending', ?)
        """, (user_id, plan_key, datetime.now().strftime("%Y-%m-%d %H:%M")))
        self.conn.commit()
        return c.lastrowid

    def update_order_status(self, order_id, status):
        c = self.conn.cursor()
        c.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
        self.conn.commit()

    def get_user_orders(self, user_id):
        c = self.conn.cursor()
        c.execute("""
            SELECT id, user_id, plan_key, status, created_at
            FROM orders WHERE user_id=? ORDER BY id DESC
        """, (user_id,))
        return c.fetchall()

    def get_stats(self):
        c = self.conn.cursor()
        from config import PLANS
        c.execute("SELECT COUNT(*) FROM users")
        users = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM orders")
        orders = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM orders WHERE status='approved'")
        approved = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM orders WHERE status='pending'")
        pending = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM orders WHERE status='rejected'")
        rejected = c.fetchone()[0]

        # محاسبه درآمد
        c.execute("SELECT plan_key FROM orders WHERE status='approved'")
        revenue = sum(PLANS.get(row[0], {}).get("price", 0) for row in c.fetchall())

        return {
            "users": users, "orders": orders,
            "approved": approved, "pending": pending,
            "rejected": rejected, "revenue": revenue
        }
