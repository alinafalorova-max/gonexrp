# ============================================================
# database.py — работа с SQLite
# ============================================================
import sqlite3
from datetime import datetime
from config import DB_PATH, DEFAULT_BALANCE

def db():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = db(); c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100, last_daily TEXT DEFAULT NULL, weekly_msgs INTEGER DEFAULT 0, weekly_reset TEXT DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS factions (name TEXT PRIMARY KEY, balance INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS warns (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, mod_id INTEGER, reason TEXT, active BOOLEAN DEFAULT 1, created_at TEXT DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS contracts (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, reward INTEGER, taken_by INTEGER DEFAULT NULL, message_id INTEGER DEFAULT NULL, completed BOOLEAN DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS wars (id INTEGER PRIMARY KEY AUTOINCREMENT, leader1 INTEGER, leader2 INTEGER, territory TEXT DEFAULT NULL, active BOOLEAN DEFAULT 1)')
    c.execute('CREATE TABLE IF NOT EXISTS ticket_counter (id INTEGER PRIMARY KEY, last_number INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, user_id INTEGER, number INTEGER, status TEXT, accepted_by INTEGER DEFAULT NULL, created_at TEXT DEFAULT NULL, escalated_to INTEGER DEFAULT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS user_faction_info (id INTEGER PRIMARY KEY, name TEXT DEFAULT \'Пользовательская фракция\', description TEXT DEFAULT \'Описание не задано.\')')
    c.execute('CREATE TABLE IF NOT EXISTS ticket_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER, author_id INTEGER, note TEXT, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_ratings (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, user_id INTEGER, ticket_id INTEGER, rating INTEGER, comment TEXT, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS duty_log (id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER, started_at TEXT, ended_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER, admin_id INTEGER, reason TEXT, status TEXT DEFAULT \'open\', created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS faction_events (id INTEGER PRIMARY KEY AUTOINCREMENT, faction TEXT, creator_id INTEGER, name TEXT, active BOOLEAN DEFAULT 1, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS faction_event_participants (id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER, user_id INTEGER, joined_at TEXT, UNIQUE(event_id, user_id))')
    c.execute('CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, actor_id INTEGER, target_id INTEGER, details TEXT, created_at TEXT)')
    
    c.execute('''CREATE TABLE IF NOT EXISTS admin_warns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        mod_id INTEGER,
        reason TEXT,
        active BOOLEAN DEFAULT 1,
        created_at TEXT DEFAULT NULL
    )''')
    
    # --- НОВОЕ: кланы (пользовательские фракции) ---
    c.execute('''CREATE TABLE IF NOT EXISTS custom_factions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT DEFAULT 'Описание не задано.',
        leader_id INTEGER DEFAULT NULL,
        deputy_id INTEGER DEFAULT NULL,
        balance INTEGER DEFAULT 0,
        warns INTEGER DEFAULT 0,
        created_at TEXT DEFAULT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS faction_invites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        faction_id INTEGER,
        user_id INTEGER,
        invited_by INTEGER,
        created_at TEXT,
        UNIQUE(faction_id, user_id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS custom_faction_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        faction_id INTEGER,
        user_id INTEGER,
        joined_at TEXT,
        UNIQUE(faction_id, user_id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS captured_points (
        point TEXT PRIMARY KEY,
        faction_type TEXT,
        faction_id INTEGER,
        faction_key TEXT,
        captured_at TEXT,
        last_reward TEXT
    )''')
    # --- НОВОЕ: захваченные точки ---
    c.execute('''CREATE TABLE IF NOT EXISTS captured_points (
        point TEXT PRIMARY KEY,
        faction_type TEXT,
        faction_id INTEGER,
        captured_at TEXT,
        last_reward TEXT
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS admin_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER,
        assigned_by INTEGER,
        task TEXT,
        status TEXT DEFAULT 'active',
        deadline TEXT DEFAULT NULL,
        created_at TEXT DEFAULT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS admin_duty (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER,
        started_at TEXT,
        ended_at TEXT
    )''')
    
        c.execute('''CREATE TABLE IF NOT EXISTS as_warehouse (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item TEXT UNIQUE,
        amount INTEGER DEFAULT 0
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS user_drugs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        drug TEXT,
        grams INTEGER DEFAULT 0,
        UNIQUE(user_id, drug)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS active_drugs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        drug TEXT,
        started_at TEXT,
        ends_at TEXT,
        active BOOLEAN DEFAULT 1
    )''')
    
        c.execute('''CREATE TABLE IF NOT EXISTS leader_warns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        mod_id INTEGER,
        reason TEXT,
        active BOOLEAN DEFAULT 1,
        created_at TEXT DEFAULT NULL
    )''')

    def _cols(t):
        c.execute(f"PRAGMA table_info({t})")
        return {r[1] for r in c.fetchall()}
    def _add(t, col, sql):
        if col not in _cols(t):
            try: c.execute(sql)
            except Exception as e: print(f"[MIGRATE] {t}.{col}: {e}")

    _add("tickets", "created_at",   "ALTER TABLE tickets ADD COLUMN created_at TEXT DEFAULT NULL")
    _add("tickets", "accepted_by",  "ALTER TABLE tickets ADD COLUMN accepted_by INTEGER DEFAULT NULL")
    _add("tickets", "status",       "ALTER TABLE tickets ADD COLUMN status TEXT DEFAULT 'open'")
    _add("tickets", "number",       "ALTER TABLE tickets ADD COLUMN number INTEGER DEFAULT 0")
    _add("tickets", "user_id",      "ALTER TABLE tickets ADD COLUMN user_id INTEGER DEFAULT 0")
    _add("tickets", "escalated_to", "ALTER TABLE tickets ADD COLUMN escalated_to INTEGER DEFAULT NULL")
    _add("contracts", "completed",  "ALTER TABLE contracts ADD COLUMN completed BOOLEAN DEFAULT 0")
    _add("users", "last_daily",     "ALTER TABLE users ADD COLUMN last_daily TEXT DEFAULT NULL")
    _add("users", "weekly_msgs",    "ALTER TABLE users ADD COLUMN weekly_msgs INTEGER DEFAULT 0")
    _add("users", "weekly_reset",   "ALTER TABLE users ADD COLUMN weekly_reset TEXT DEFAULT NULL")
    _add("warns", "created_at",     "ALTER TABLE warns ADD COLUMN created_at TEXT DEFAULT NULL")
    _add("custom_factions", "warns", "ALTER TABLE custom_factions ADD COLUMN warns INTEGER DEFAULT 0")
    _add("captured_points", "faction_type", "ALTER TABLE captured_points ADD COLUMN faction_type TEXT")
    _add("captured_points", "faction_key", "ALTER TABLE captured_points ADD COLUMN faction_key TEXT")

    try: c.execute("UPDATE tickets SET number = 0 WHERE number IS NULL")
    except: pass

    conn.commit(); conn.close()
    print("[DB] Инициализация OK")

def audit(typ, actor_id, target_id=None, details=""):
    try:
        conn = db(); c = conn.cursor()
        c.execute("INSERT INTO audit_log (type, actor_id, target_id, details, created_at) VALUES (?, ?, ?, ?, ?)",
                  (typ, actor_id, target_id, details, datetime.utcnow().isoformat()))
        conn.commit(); conn.close()
    except Exception as e: print(f"[AUDIT] {e}")

def get_balance(u):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (u, DEFAULT_BALANCE))
    c.execute("SELECT balance FROM users WHERE user_id = ?", (u,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_balance(u, a):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (u, DEFAULT_BALANCE))
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (a, u))
    conn.commit(); conn.close()

def get_faction_balance(n):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("SELECT balance FROM factions WHERE name = ?", (n,))
    r = c.fetchone()[0]; conn.commit(); conn.close(); return r

def update_faction_balance(n, a):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO factions (name, balance) VALUES (?, 0)", (n,))
    c.execute("UPDATE factions SET balance = balance + ? WHERE name = ?", (a, n))
    conn.commit(); conn.close()

def get_user_faction_info():
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO user_faction_info (id) VALUES (1)")
    c.execute("SELECT name, description FROM user_faction_info WHERE id = 1")
    r = c.fetchone(); conn.commit(); conn.close(); return r

def set_user_faction_info(name=None, description=None):
    conn = db(); c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO user_faction_info (id) VALUES (1)")
    if name is not None: c.execute("UPDATE user_faction_info SET name = ? WHERE id = 1", (name,))
    if description is not None: c.execute("UPDATE user_faction_info SET description = ? WHERE id = 1", (description,))
    conn.commit(); conn.close()