from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
import sqlite3
from datetime import datetime, date, timedelta
import os
import hashlib
import secrets
import string

DB_PATH = os.getenv("EXPENSES_DB", "expenses.db")

app = FastAPI(title="Smart Budget Tracker Backend (SQLite)")

# Allow Streamlit (and others during dev) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Pydantic models -----------------------------------------------------------------
class ExpenseIn(BaseModel):
    date: str = Field(..., description="ISO date string YYYY-MM-DD or datetime")
    category: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    description: Optional[str] = Field("", max_length=1000)

    @validator("date")
    def check_date(cls, v):
        try:
            # accept YYYY-MM-DD or full ISO
            _ = datetime.fromisoformat(v)
            return v
        except Exception:
            try:
                datetime.strptime(v, "%Y-%m-%d")
                return v
            except Exception:
                raise ValueError("date must be ISO format 'YYYY-MM-DD' or 'YYYY-MM-DDTHH:MM:SS'")


class ExpenseOut(ExpenseIn):
    id: int
    created_at: str


class CategoryIn(BaseModel):
    name: str = Field(..., min_length=1)


class BudgetIn(BaseModel):
    category: str = Field(..., min_length=1)
    year: int = Field(..., ge=2000)
    month: int = Field(..., ge=1, le=12)
    amount: float = Field(..., ge=0)


# --- Auth models -----------------------------------------------------------------------
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=100)
    password: str = Field(..., min_length=6, max_length=100)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class AuthStatus(BaseModel):
    authenticated: bool
    username: Optional[str] = None



# --- DB helpers ----------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL COLLATE NOCASE,
            email TEXT UNIQUE NOT NULL COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """
    )

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS categories (
            name TEXT PRIMARY KEY COLLATE NOCASE
        )
        """
    )

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT,
            created_at TEXT,
            FOREIGN KEY(category) REFERENCES categories(name)
        )
        """
    )

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            amount REAL NOT NULL,
            UNIQUE(category, year, month)
        )
        """
    )

    # Ensure columns exist for migrations (safe ALTERs for older DBs)
    try:
        c.execute("PRAGMA table_info('expenses')")
        cols = [r[1] for r in c.fetchall()]
        if 'description' not in cols:
            try:
                c.execute("ALTER TABLE expenses ADD COLUMN description TEXT")
            except Exception:
                pass
        if 'created_at' not in cols:
            try:
                c.execute("ALTER TABLE expenses ADD COLUMN created_at TEXT")
            except Exception:
                pass
    except Exception:
        # If PRAGMA fails for any reason, continue — table may be empty/new
        pass

    # default categories if none
    c.execute("SELECT COUNT(1) as cnt FROM categories")
    row = c.fetchone()
    if row and row["cnt"] == 0:
        defaults = [
            "Food",
            "Transport",
            "Groceries",
            "Rent",
            "Utilities",
            "Entertainment",
            "Health",
            "Other",
        ]
        c.executemany("INSERT INTO categories (name) VALUES (?)", [(d,) for d in defaults])

    conn.commit()
    conn.close()


init_db()


def row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


# --- Auth helpers ---------------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hash password with salt."""
    salt = secrets.token_hex(8)
    pwd_hash = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}${pwd_hash}"


def verify_password(password: str, hash_stored: str) -> bool:
    """Verify password against stored hash."""
    try:
        salt, pwd_hash = hash_stored.split("$")
        computed = hashlib.sha256((salt + password).encode()).hexdigest()
        return computed == pwd_hash
    except Exception:
        return False


def generate_token() -> str:
    """Generate a secure random token."""
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(32))


def verify_token(token: str) -> Optional[str]:
    """Verify token and return username if valid."""
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT u.username FROM users u JOIN tokens t ON u.id = t.user_id WHERE t.token = ?",
            (token,),
        )
        row = c.fetchone()
        return row["username"] if row else None
    finally:
        conn.close()



# --- Utility functions ---------------------------------------------------------------
def normalize_date_to_iso(d: str) -> str:
    # Return YYYY-MM-DD portion of given ISO date/datetime
    try:
        dt = datetime.fromisoformat(d)
        return dt.date().isoformat()
    except Exception:
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            return dt.date().isoformat()
        except Exception:
            raise ValueError("Invalid date format")


def month_key_from_date_iso(iso_date: str) -> str:
    # iso_date expected YYYY-MM-DD
    d = datetime.fromisoformat(iso_date)
    return d.strftime("%Y-%m")


def sql_month_range(year: int, month: int) -> tuple[str, str]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


# --- Endpoints ----------------------------------------------------------------------


@app.get("/health")
def health():
    return {"status": "ok", "db": DB_PATH}


# --- Auth endpoints ------------------------------------------------------------------
@app.post("/auth/register", response_model=TokenResponse)
def register(req: RegisterRequest):
    """Register a new user and return auth token."""
    conn = get_conn()
    try:
        c = conn.cursor()
        
        # Check if user/email already exists
        c.execute("SELECT id FROM users WHERE username = ? OR email = ?", (req.username, req.email))
        if c.fetchone():
            raise HTTPException(status_code=400, detail="Username or email already exists")
        
        # Create user
        pwd_hash = hash_password(req.password)
        now = datetime.utcnow().isoformat()
        c.execute(
            "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (req.username, req.email, pwd_hash, now),
        )
        conn.commit()
        user_id = c.lastrowid
        
        # Create token
        token = generate_token()
        c.execute(
            "INSERT INTO tokens (user_id, token, created_at) VALUES (?, ?, ?)",
            (user_id, token, now),
        )
        conn.commit()
        
        return TokenResponse(access_token=token, username=req.username)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Registration failed: {e}")
    finally:
        conn.close()


@app.post("/auth/login", response_model=TokenResponse)
def login(req: LoginRequest):
    """Login user and return auth token."""
    conn = get_conn()
    try:
        c = conn.cursor()
        
        # Find user
        c.execute("SELECT id, password_hash FROM users WHERE username = ?", (req.username,))
        row = c.fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        # Verify password
        if not verify_password(req.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        user_id = row["id"]
        
        # Create new token
        token = generate_token()
        now = datetime.utcnow().isoformat()
        c.execute(
            "INSERT INTO tokens (user_id, token, created_at) VALUES (?, ?, ?)",
            (user_id, token, now),
        )
        conn.commit()
        
        return TokenResponse(access_token=token, username=req.username)
    finally:
        conn.close()


@app.post("/auth/verify")
def verify(token: str = Query(...)):
    """Verify if token is valid."""
    username = verify_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token")
    return AuthStatus(authenticated=True, username=username)


@app.get("/auth/status")
def auth_status(token: Optional[str] = Query(None)):
    """Check authentication status."""
    if not token:
        return AuthStatus(authenticated=False)
    username = verify_token(token)
    if not username:
        return AuthStatus(authenticated=False)
    return AuthStatus(authenticated=True, username=username)



@app.post("/admin/reset")
def admin_reset(confirm: bool = Query(False, description="Set to true to perform reset")):
    if not confirm:
        raise HTTPException(status_code=400, detail="Set `confirm=true` to reset the database")
    conn = get_conn()
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS expenses")
    c.execute("DROP TABLE IF EXISTS categories")
    c.execute("DROP TABLE IF EXISTS budgets")
    conn.commit()
    conn.close()
    init_db()
    return {"status": "reset", "message": "Database reset and reinitialized with default categories."}


# Expenses: create
@app.post("/expenses", response_model=ExpenseOut)
def create_expense(exp: ExpenseIn):
    try:
        iso_date = normalize_date_to_iso(exp.date)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    created_at = datetime.utcnow().isoformat()

    conn = get_conn()
    try:
        c = conn.cursor()
        # ensure category exists
        c.execute("SELECT 1 FROM categories WHERE name = ?", (exp.category,))
        if c.fetchone() is None:
            # insert category automatically
            c.execute("INSERT INTO categories (name) VALUES (?)", (exp.category,))

        c.execute(
            "INSERT INTO expenses (date, category, amount, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (iso_date, exp.category, exp.amount, exp.description, created_at),
        )
        conn.commit()
        last_id = c.lastrowid
        return {
            "id": last_id,
            "date": iso_date,
            "category": exp.category,
            "amount": exp.amount,
            "description": exp.description,
            "created_at": created_at,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create expense: {e}")
    finally:
        conn.close()


# Expenses: get list with filters
@app.get("/expenses")
def list_expenses(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    min_amount: Optional[float] = Query(None),
    max_amount: Optional[float] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    q = "SELECT id, date, category, amount, description, created_at FROM expenses WHERE 1=1"
    params: List[Any] = []
    if start_date:
        try:
            s = normalize_date_to_iso(start_date)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid start_date")
        q += " AND date >= ?"
        params.append(s)
    if end_date:
        try:
            e = normalize_date_to_iso(end_date)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid end_date")
        q += " AND date <= ?"
        params.append(e)
    if category:
        q += " AND category = ?"
        params.append(category)
    if min_amount is not None:
        q += " AND amount >= ?"
        params.append(min_amount)
    if max_amount is not None:
        q += " AND amount <= ?"
        params.append(max_amount)

    q += " ORDER BY date DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(q, params)
        rows = c.fetchall()
        return [row_to_dict(r) for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list expenses: {e}")
    finally:
        conn.close()


@app.get("/expenses/{expense_id}")
def get_expense(expense_id: int):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT id, date, category, amount, description, created_at FROM expenses WHERE id = ?",
            (expense_id,),
        )
        row = c.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Expense not found")
        return row_to_dict(row)
    finally:
        conn.close()


@app.delete("/expenses/{expense_id}")
def delete_expense(expense_id: int):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        conn.commit()
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Expense not found")
        return {"status": "deleted", "id": expense_id}
    finally:
        conn.close()


# Categories
@app.get("/categories")
def list_categories():
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("SELECT name FROM categories ORDER BY name COLLATE NOCASE")
        rows = c.fetchall()
        return [r["name"] for r in rows]
    finally:
        conn.close()


@app.post("/categories")
def add_category(cat: CategoryIn):
    conn = get_conn()
    try:
        c = conn.cursor()
        try:
            c.execute("INSERT INTO categories (name) VALUES (?)", (cat.name,))
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="Category already exists")
        return {"status": "created", "name": cat.name}
    finally:
        conn.close()


# Budgets
@app.post("/budgets")
def set_budget(b: BudgetIn):
    conn = get_conn()
    try:
        c = conn.cursor()
        # ensure category exists
        c.execute("SELECT 1 FROM categories WHERE name = ?", (b.category,))
        if c.fetchone() is None:
            c.execute("INSERT INTO categories (name) VALUES (?)", (b.category,))

        try:
            c.execute(
                "INSERT INTO budgets (category, year, month, amount) VALUES (?, ?, ?, ?)",
                (b.category, b.year, b.month, b.amount),
            )
        except sqlite3.IntegrityError:
            # update existing
            c.execute(
                "UPDATE budgets SET amount = ? WHERE category = ? AND year = ? AND month = ?",
                (b.amount, b.category, b.year, b.month),
            )
        conn.commit()
        return {"status": "ok", "category": b.category, "year": b.year, "month": b.month, "amount": b.amount}
    finally:
        conn.close()


@app.get("/budgets")
def get_budgets(year: Optional[int] = None, month: Optional[int] = None):
    q = "SELECT id, category, year, month, amount FROM budgets"
    params: List[Any] = []
    if year is not None and month is not None:
        q += " WHERE year = ? AND month = ?"
        params.extend([year, month])
    q += " ORDER BY category COLLATE NOCASE"
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(q, params)
        rows = c.fetchall()
        return [row_to_dict(r) for r in rows]
    finally:
        conn.close()


@app.get("/budgets/compare")
def compare_budgets(year: int = Query(...), month: int = Query(...)):
    # For each budgeted category return budget, spent, overspent boolean
    start, end = sql_month_range(year, month)
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT category, amount FROM budgets WHERE year = ? AND month = ?",
            (year, month),
        )
        budgets = {r["category"]: r["amount"] for r in c.fetchall()}

        results = []
        for cat, bud_amount in budgets.items():
            c.execute(
                "SELECT COALESCE(SUM(amount),0) as spent FROM expenses WHERE category = ? AND date BETWEEN ? AND ?",
                (cat, start, end),
            )
            spent = c.fetchone()["spent"]
            results.append({"category": cat, "budget": bud_amount, "spent": spent, "overspent": spent > bud_amount})

        return {"year": year, "month": month, "results": results}
    finally:
        conn.close()


# Dashboard statistics
@app.get("/dashboard")
def dashboard():
    today = date.today()
    current_ym = today.strftime("%Y-%m")
    prev_month_date = (today.replace(day=1) - timedelta(days=1))
    prev_ym = prev_month_date.strftime("%Y-%m")

    conn = get_conn()
    try:
        c = conn.cursor()
        # total current month
        c.execute("SELECT COALESCE(SUM(amount),0) as total FROM expenses WHERE strftime('%Y-%m', date) = ?", (current_ym,))
        current_total = float(c.fetchone()["total"])

        # previous month total
        c.execute("SELECT COALESCE(SUM(amount),0) as total FROM expenses WHERE strftime('%Y-%m', date) = ?", (prev_ym,))
        prev_total = float(c.fetchone()["total"])

        # average spending per month
        c.execute(
            "SELECT AVG(month_total) as avg FROM (SELECT strftime('%Y-%m', date) as m, SUM(amount) as month_total FROM expenses GROUP BY m)"
        )
        avg_per_month = c.fetchone()["avg"] or 0.0

        # categories exceeding 30% of current month
        categories_exceeding = []
        if current_total > 0:
            c.execute(
                "SELECT category, SUM(amount) as total FROM expenses WHERE strftime('%Y-%m', date) = ? GROUP BY category HAVING total > ? ORDER BY total DESC",
                (current_ym, current_total * 0.3),
            )
            for r in c.fetchall():
                categories_exceeding.append({"category": r["category"], "amount": r["total"], "pct": r["total"] / current_total})

        pct_change = None
        if prev_total is not None:
            try:
                pct_change = ((current_total - prev_total) / prev_total) * 100 if prev_total != 0 else None
            except Exception:
                pct_change = None

        return {
            "current_month": current_ym,
            "total_current_month": current_total,
            "average_per_month": float(avg_per_month),
            "pct_change_vs_prev_month": pct_change,
            "categories_exceeding_30pct": categories_exceeding,
        }
    finally:
        conn.close()


# Analytics
@app.get("/analytics/monthly_totals")
def analytics_monthly_totals(limit: int = Query(24, ge=1, le=120)):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT strftime('%Y-%m', date) as month, SUM(amount) as total FROM expenses GROUP BY month ORDER BY month DESC LIMIT ?",
            (limit,),
        )
        rows = c.fetchall()
        # return in chronological order ascending
        items = [{"month": r["month"], "total": r["total"]} for r in reversed(rows)]
        return items
    finally:
        conn.close()


@app.get("/analytics/category_totals")
def analytics_category_totals(year: Optional[int] = None, month: Optional[int] = None):
    conn = get_conn()
    try:
        c = conn.cursor()
        if year and month:
            start, end = sql_month_range(year, month)
            c.execute(
                "SELECT category, SUM(amount) as total FROM expenses WHERE date BETWEEN ? AND ? GROUP BY category ORDER BY total DESC",
                (start, end),
            )
        else:
            c.execute(
                "SELECT category, SUM(amount) as total FROM expenses GROUP BY category ORDER BY total DESC"
            )
        rows = c.fetchall()
        total_all = sum([r["total"] for r in rows]) if rows else 0
        items = []
        for r in rows:
            pct = (r["total"] / total_all) if total_all > 0 else 0
            items.append({"category": r["category"], "total": r["total"], "pct": pct})
        return items
    finally:
        conn.close()


@app.get("/analytics/overspending")
def analytics_overspending(year: Optional[int] = None, month: Optional[int] = None):
    # Return categories overspending by budget and categories exceeding 30% rule for requested month (or current month)
    if year is None or month is None:
        today = date.today()
        year = today.year
        month = today.month

    start, end = sql_month_range(year, month)
    conn = get_conn()
    try:
        c = conn.cursor()
        # categories exceeding 30% of total
        c.execute("SELECT COALESCE(SUM(amount),0) as total FROM expenses WHERE date BETWEEN ? AND ?", (start, end))
        total = float(c.fetchone()["total"])
        exceed_30 = []
        if total > 0:
            c.execute(
                "SELECT category, SUM(amount) as total FROM expenses WHERE date BETWEEN ? AND ? GROUP BY category HAVING total > ? ORDER BY total DESC",
                (start, end, total * 0.3),
            )
            for r in c.fetchall():
                exceed_30.append({"category": r["category"], "amount": r["total"], "pct": r["total"] / total})

        # overspending vs budgets
        c.execute("SELECT category, amount FROM budgets WHERE year = ? AND month = ?", (year, month))
        budgets = {r["category"]: r["amount"] for r in c.fetchall()}
        overspent = []
        for cat, bud in budgets.items():
            c.execute(
                "SELECT COALESCE(SUM(amount),0) as spent FROM expenses WHERE category = ? AND date BETWEEN ? AND ?",
                (cat, start, end),
            )
            spent = float(c.fetchone()["spent"])
            if spent > bud:
                overspent.append({"category": cat, "budget": bud, "spent": spent, "over_by": spent - bud})

        return {"year": year, "month": month, "total": total, "exceed_30pct": exceed_30, "overspent_by_budget": overspent}
    finally:
        conn.close()


# Forecast: simple 3-month moving average
@app.get("/forecast")
def forecast(months: int = Query(3, ge=1, le=12)):
    # Use last 3 months of spending to forecast next `months` months by moving average
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT strftime('%Y-%m', date) as month, SUM(amount) as total FROM expenses GROUP BY month ORDER BY month DESC LIMIT 3"
        )
        rows = c.fetchall()
        last_totals = [r["total"] for r in rows]
        if not last_totals:
            base = 0.0
        else:
            base = float(sum(last_totals) / len(last_totals))

        # forecast next `months` months starting from next calendar month
        today = date.today()
        start_month = today.replace(day=1)
        # move to next month
        if start_month.month == 12:
            start_month = start_month.replace(year=start_month.year + 1, month=1)
        else:
            start_month = start_month.replace(month=start_month.month + 1)

        results = []
        cur = start_month
        for i in range(months):
            results.append({"month": cur.strftime("%Y-%m"), "forecast": round(base, 2)})
            # advance one month
            if cur.month == 12:
                cur = cur.replace(year=cur.year + 1, month=1)
            else:
                cur = cur.replace(month=cur.month + 1)

        return {"based_on_months": len(last_totals), "monthly_forecasts": results}
    finally:
        conn.close()


@app.get("/")
def root():
    return {"message": "Smart Budget Tracker API. Visit /docs for API docs."}
