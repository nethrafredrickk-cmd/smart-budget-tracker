import sys
from pathlib import Path
from typing import Optional, List, Dict, Any
import streamlit as st
import pandas as pd
import requests
from datetime import datetime, date
try:
    import altair as alt
except Exception:
    alt = None
try:
    import plotly.express as px
    import plotly.graph_objects as go
    _plotly_available = True
except Exception:
    px = None
    go = None
    _plotly_available = False

# Project root for imports
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from analytics.insights import forecast_expenses, detect_overspending

# --- Configuration ---
API_BASE_URL = "http://127.0.0.1:8000"
CURRENCY_SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€"}

# Design tokens - modern, professional palette
PRIMARY = "#0B5FFF"
SECONDARY = "#6366F1"
POSITIVE = "#16A34A"
NEGATIVE = "#E02424"
WARNING = "#F59E0B"
SURFACE = "#F6F8FA"
CARD_BG = "#FFFFFF"
TEXT = "#0B1220"
MUTED = "#6B7280"
BORDER = "#E5E7EB"

# Page config
st.set_page_config(
    page_title="Smart Budget Tracker",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Custom CSS for better styling
st.markdown(
    f"""
    <style>
    :root {{
        --primary: {PRIMARY};
        --secondary: {SECONDARY};
        --positive: {POSITIVE};
        --negative: {NEGATIVE};
        --warning: {WARNING};
        --surface: {SURFACE};
        --card-bg: {CARD_BG};
        --text: {TEXT};
        --muted: {MUTED};
        --border: {BORDER};
    }}
    
    * {{
        margin: 0;
        padding: 0;
        box-sizing: border-box;
    }}
    
    body {{
        background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    }}
    
    .stApp {{
        background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
    }}
    
    .auth-container {{
        max-width: 450px;
        margin: 60px auto;
        padding: 40px;
        background: white;
        border-radius: 20px;
        box-shadow: 0 20px 60px rgba(0, 0, 0, 0.1);
    }}
    
    .auth-header {{
        text-align: center;
        margin-bottom: 30px;
    }}
    
    .auth-header h1 {{
        color: {PRIMARY};
        font-size: 32px;
        font-weight: 700;
        margin-bottom: 10px;
    }}
    
    .auth-header p {{
        color: {MUTED};
        font-size: 14px;
    }}
    
    .stButton > button {{
        width: 100%;
        padding: 12px 20px;
        border: none;
        border-radius: 10px;
        font-weight: 600;
        font-size: 14px;
        transition: all 0.3s ease;
    }}
    
    .stButton > button:first-child {{
        background: linear-gradient(135deg, {PRIMARY} 0%, {SECONDARY} 100%);
        color: white;
    }}
    
    .stButton > button:first-child:hover {{
        transform: translateY(-2px);
        box-shadow: 0 10px 25px rgba(11, 95, 255, 0.3);
    }}
    
    .metric-card {{
        background: white;
        padding: 20px;
        border-radius: 15px;
        border-left: 4px solid {PRIMARY};
        box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05);
        transition: all 0.3s ease;
    }}
    
    .metric-card:hover {{
        transform: translateY(-4px);
        box-shadow: 0 10px 25px rgba(0, 0, 0, 0.1);
    }}
    
    .toggle-container {{
        display: flex;
        gap: 10px;
        margin-bottom: 20px;
        justify-content: center;
    }}
    
    .toggle-btn {{
        padding: 8px 16px;
        border: 2px solid {BORDER};
        background: white;
        border-radius: 8px;
        cursor: pointer;
        font-weight: 500;
        transition: all 0.3s ease;
        color: {MUTED};
    }}
    
    .toggle-btn.active {{
        border-color: {PRIMARY};
        background: {PRIMARY};
        color: white;
    }}
    
    .divider {{
        margin: 30px 0;
        border-bottom: 2px solid {BORDER};
    }}
    
    .success-message {{
        padding: 15px 20px;
        background: rgba(22, 163, 74, 0.1);
        border-left: 4px solid {POSITIVE};
        border-radius: 8px;
        color: {POSITIVE};
        margin-bottom: 20px;
    }}
    
    .error-message {{
        padding: 15px 20px;
        background: rgba(224, 36, 36, 0.1);
        border-left: 4px solid {NEGATIVE};
        border-radius: 8px;
        color: {NEGATIVE};
        margin-bottom: 20px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# --- Session State Management ---
def init_session_state():
    """Initialize session state variables."""
    if "auth_token" not in st.session_state:
        st.session_state.auth_token = None
    if "username" not in st.session_state:
        st.session_state.username = None
    if "page" not in st.session_state:
        st.session_state.page = "dashboard"
    if "auth_mode" not in st.session_state:
        st.session_state.auth_mode = "login"  # login or register


init_session_state()


# --- API Helpers ---
def api_get(endpoint: str, params: Optional[Dict[str, Any]] = None, token: Optional[str] = None) -> Dict[str, Any]:
    """GET request to API."""
    try:
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = requests.get(f"{API_BASE_URL}{endpoint}", params=params, headers=headers, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"API error: {e}")
        return {}


def api_post(endpoint: str, data: Dict[str, Any], token: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """POST request to API."""
    try:
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = requests.post(f"{API_BASE_URL}{endpoint}", json=data, headers=headers, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.HTTPError as e:
        try:
            error_detail = e.response.json().get("detail", str(e))
        except:
            error_detail = str(e)
        st.error(f"API error: {error_detail}")
        return None
    except Exception as e:
        st.error(f"API error: {e}")
        return None


def api_delete(endpoint: str, token: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """DELETE request to API."""
    try:
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        resp = requests.delete(f"{API_BASE_URL}{endpoint}", headers=headers, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"API error: {e}")
        return None


# --- Auth Functions ---
def register_user(username: str, email: str, password: str) -> bool:
    """Register a new user."""
    result = api_post(
        "/auth/register",
        {"username": username, "email": email, "password": password},
    )
    if result and "access_token" in result:
        st.session_state.auth_token = result["access_token"]
        st.session_state.username = result["username"]
        st.success("✓ Registration successful! Welcome aboard!")
        return True
    return False


def login_user(username: str, password: str) -> bool:
    """Login user."""
    result = api_post("/auth/login", {"username": username, "password": password})
    if result and "access_token" in result:
        st.session_state.auth_token = result["access_token"]
        st.session_state.username = result["username"]
        st.success("✓ Login successful! Welcome back!")
        return True
    return False


def logout_user():
    """Logout user."""
    st.session_state.auth_token = None
    st.session_state.username = None
    st.session_state.page = "dashboard"
    st.success("✓ Logged out successfully!")


# --- Data Loaders ---
def load_dashboard() -> Dict[str, Any]:
    """Fetch dashboard stats from API."""
    return api_get("/dashboard", token=st.session_state.auth_token) or {}


def load_analytics_monthly() -> List[Dict[str, Any]]:
    """Fetch monthly totals from API."""
    return api_get("/analytics/monthly_totals", token=st.session_state.auth_token) or []


def load_analytics_category_totals(year: Optional[int] = None, month: Optional[int] = None) -> List[Dict[str, Any]]:
    """Fetch category totals from API."""
    params = {}
    if year and month:
        params["year"] = year
        params["month"] = month
    return api_get("/analytics/category_totals", params=params, token=st.session_state.auth_token) or []


def load_analytics_overspending(year: Optional[int] = None, month: Optional[int] = None) -> Dict[str, Any]:
    """Fetch overspending data from API."""
    params = {}
    if year and month:
        params["year"] = year
        params["month"] = month
    return api_get("/analytics/overspending", params=params, token=st.session_state.auth_token) or {}


def load_forecast() -> Dict[str, Any]:
    """Fetch forecast from API."""
    return api_get("/forecast?months=6", token=st.session_state.auth_token) or {}


def load_expenses(start_date: Optional[str] = None, end_date: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetch expenses from API."""
    params = {"limit": 100}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    if category:
        params["category"] = category
    return api_get("/expenses", params=params, token=st.session_state.auth_token) or []


def load_categories() -> List[str]:
    """Fetch categories from API."""
    return api_get("/categories", token=st.session_state.auth_token) or []


def load_budgets(year: Optional[int] = None, month: Optional[int] = None) -> List[Dict[str, Any]]:
    """Fetch budgets from API."""
    params = {}
    if year and month:
        params["year"] = year
        params["month"] = month
    return api_get("/budgets", params=params, token=st.session_state.auth_token) or []


# --- Chart Helpers ---
def _plotly_line(df: pd.DataFrame, x: str, y: str, title: str) -> go.Figure:
    """Create Plotly line chart."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df[x],
            y=df[y],
            mode="lines+markers",
            line=dict(color=PRIMARY, width=3),
            marker=dict(size=8, color=PRIMARY),
            fill="tozeroy",
            fillcolor=f"rgba(11, 95, 255, 0.1)",
        )
    )
    fig.update_layout(
        title={"text": title, "font": {"size": 16, "color": TEXT}},
        xaxis_title="",
        yaxis_title="",
        hovermode="x unified",
        margin=dict(l=0, r=0, t=40, b=0),
        plot_bgcolor=SURFACE,
        paper_bgcolor="white",
        font=dict(family="Segoe UI", color=TEXT),
    )
    return fig


def _plotly_bar(df: pd.DataFrame, x: str, y: str, title: str) -> go.Figure:
    """Create Plotly bar chart."""
    fig = go.Figure()
    colors = [PRIMARY if val == df[y].max() else SECONDARY for val in df[y]]
    fig.add_trace(
        go.Bar(
            x=df[x],
            y=df[y],
            marker=dict(color=colors),
        )
    )
    fig.update_layout(
        title={"text": title, "font": {"size": 16, "color": TEXT}},
        xaxis_title="",
        yaxis_title="",
        hovermode="x",
        margin=dict(l=0, r=0, t=40, b=0),
        plot_bgcolor=SURFACE,
        paper_bgcolor="white",
        font=dict(family="Segoe UI", color=TEXT),
        showlegend=False,
    )
    return fig


def render_chart(df: pd.DataFrame, chart_type: str, x: str, y: str, title: str):
    """Render chart with fallback."""
    if _plotly_available and px and go:
        try:
            if chart_type == "line":
                fig = _plotly_line(df, x, y, title)
            elif chart_type == "bar":
                fig = _plotly_bar(df, x, y, title)
            else:
                raise ValueError(f"Unknown chart_type: {chart_type}")
            st.plotly_chart(fig, use_container_width=True)
        except Exception as e:
            st.warning(f"Chart rendering unavailable: {e}")
            st.dataframe(df, use_container_width=True)
    else:
        st.dataframe(df, use_container_width=True)


# --- Auth Pages ---
def login_page():
    """Display login page."""
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.markdown(
            """
            <div class="auth-container">
                <div class="auth-header">
                    <h1>💰 Smart Budget</h1>
                    <p>Take control of your finances</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        
        # Toggle between login and register
        col_login, col_register = st.columns(2)
        with col_login:
            if st.button("📝 Login", use_container_width=True, key="btn_login"):
                st.session_state.auth_mode = "login"
                st.rerun()
        with col_register:
            if st.button("✨ Register", use_container_width=True, key="btn_register"):
                st.session_state.auth_mode = "register"
                st.rerun()
        
        st.markdown("<div class='divider'></div>", unsafe_allow_html=True)
        
        if st.session_state.auth_mode == "login":
            st.markdown("### Login to Your Account")
            username = st.text_input("Username", placeholder="Enter your username", key="login_username")
            password = st.text_input("Password", type="password", placeholder="Enter your password", key="login_password")
            
            if st.button("🔓 Sign In", use_container_width=True, key="submit_login"):
                if not username or not password:
                    st.error("Please fill in all fields")
                else:
                    if login_user(username, password):
                        st.session_state.page = "dashboard"
                        st.rerun()
        else:
            st.markdown("### Create Your Account")
            username = st.text_input("Username", placeholder="Choose a username (min 3 chars)", key="register_username")
            email = st.text_input("Email", placeholder="Enter your email", key="register_email")
            password = st.text_input("Password", type="password", placeholder="Create a password (min 6 chars)", key="register_password")
            password_confirm = st.text_input("Confirm Password", type="password", placeholder="Confirm your password", key="register_password_confirm")
            
            if st.button("✨ Create Account", use_container_width=True, key="submit_register"):
                if not username or not email or not password or not password_confirm:
                    st.error("Please fill in all fields")
                elif len(username) < 3:
                    st.error("Username must be at least 3 characters")
                elif len(password) < 6:
                    st.error("Password must be at least 6 characters")
                elif password != password_confirm:
                    st.error("Passwords don't match")
                else:
                    if register_user(username, email, password):
                        st.session_state.page = "dashboard"
                        st.rerun()


# --- Dashboard Page ---
def dashboard_page():
    """Display main dashboard page."""
    # Header with logout
    col1, col2 = st.columns([1, 4])
    with col2:
        st.markdown(f"## 💰 Welcome, {st.session_state.username}!")
    with col1:
        if st.button("🚪 Logout", use_container_width=True):
            logout_user()
            st.rerun()
    
    st.markdown("---")
    
    # Navigation tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📊 Dashboard", "📈 Analytics", "💸 Expenses", "📋 Budgets", "🔮 Forecast"])
    
    with tab1:
        dashboard_tab()
    with tab2:
        analytics_tab()
    with tab3:
        expenses_tab()
    with tab4:
        budgets_tab()
    with tab5:
        forecast_tab()


def dashboard_tab():
    """Dashboard tab content."""
    st.subheader("Overview")
    
    data = load_dashboard()
    if not data:
        st.info("No data available yet. Start adding expenses!")
        return
    
    # Key metrics
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Current Month",
            f"₹{data.get('total_current_month', 0):.2f}",
            delta=f"{data.get('pct_change_vs_prev_month', 0):.1f}%" if data.get('pct_change_vs_prev_month') else None,
        )
    
    with col2:
        st.metric(
            "Average/Month",
            f"₹{data.get('average_per_month', 0):.2f}",
        )
    
    with col3:
        st.metric(
            "Categories",
            len(data.get('categories_exceeding_30pct', [])),
        )
    
    with col4:
        st.metric(
            "Month",
            data.get('current_month', 'N/A'),
        )
    
    st.markdown("---")
    st.subheader("Recent Activity")
    
    # Recent expenses
    expenses = load_expenses()
    if expenses:
        df_expenses = pd.DataFrame(expenses[:10])
        df_expenses['date'] = pd.to_datetime(df_expenses['date'])
        df_expenses = df_expenses.sort_values('date', ascending=False)
        
        cols = st.columns(len(df_expenses[:5]))
        for idx, (i, row) in enumerate(df_expenses[:5].iterrows()):
            with cols[idx]:
                st.metric(
                    f"{row['category']}",
                    f"₹{row['amount']:.2f}",
                    delta=row['date'].strftime("%m/%d"),
                )
    else:
        st.info("No expenses recorded yet.")


def analytics_tab():
    """Analytics tab content."""
    st.subheader("Financial Analytics")
    
    col1, col2 = st.columns([1, 4])
    
    with col1:
        analysis_type = st.radio("Select Analysis", ["Monthly Trend", "Category Breakdown", "Overspending"])
    
    with col2:
        if analysis_type == "Monthly Trend":
            monthly = load_analytics_monthly()
            if monthly:
                df_m = pd.DataFrame(monthly)
                df_m['month'] = pd.to_datetime(df_m['month'])
                render_chart(df_m, "line", "month", "total", "Monthly Spending Trend")
            else:
                st.info("No monthly data available.")
        
        elif analysis_type == "Category Breakdown":
            categories = load_analytics_category_totals()
            if categories:
                df_c = pd.DataFrame(categories)
                render_chart(df_c, "bar", "category", "total", "Spending by Category")
                
                # Pie chart alternative
                if _plotly_available and px:
                    try:
                        fig = px.pie(df_c, values="total", names="category", title="Category Distribution")
                        st.plotly_chart(fig, use_container_width=True)
                    except:
                        pass
            else:
                st.info("No category data available.")
        
        elif analysis_type == "Overspending":
            data = load_analytics_overspending()
            if data:
                st.write(f"**Month:** {data['year']}-{data['month']:02d}")
                
                if data.get('exceed_30pct'):
                    st.warning("⚠️ Categories exceeding 30% of total:")
                    df_exceed = pd.DataFrame(data['exceed_30pct'])
                    st.dataframe(df_exceed, use_container_width=True)
                
                if data.get('overspent_by_budget'):
                    st.error("🚨 Categories over budget:")
                    df_over = pd.DataFrame(data['overspent_by_budget'])
                    st.dataframe(df_over, use_container_width=True)
                
                if not data.get('exceed_30pct') and not data.get('overspent_by_budget'):
                    st.success("✓ All spending is within limits!")
            else:
                st.info("No overspending data available.")


def expenses_tab():
    """Expenses tab content."""
    st.subheader("Manage Expenses")
    
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.write("**Add New Expense**")
        exp_date = st.date_input("Date", key="expense_date")
        exp_category = st.selectbox("Category", load_categories() or ["Food", "Transport", "Other"], key="expense_category")
        exp_amount = st.number_input("Amount (₹)", min_value=0.0, step=1.0, key="expense_amount")
        exp_desc = st.text_area("Description (optional)", key="expense_description")
        
        if st.button("✅ Add Expense", use_container_width=True):
            result = api_post(
                "/expenses",
                {
                    "date": exp_date.isoformat(),
                    "category": exp_category,
                    "amount": exp_amount,
                    "description": exp_desc,
                },
                token=st.session_state.auth_token,
            )
            if result:
                st.success("Expense added!")
                st.rerun()
    
    with col2:
        st.write("**Expense History**")
        expenses = load_expenses()
        if expenses:
            df_exp = pd.DataFrame(expenses)
            df_exp['date'] = pd.to_datetime(df_exp['date'])
            df_exp = df_exp.sort_values('date', ascending=False)
            st.dataframe(df_exp[['date', 'category', 'amount', 'description']], use_container_width=True)
        else:
            st.info("No expenses recorded.")


def budgets_tab():
    """Budgets tab content."""
    st.subheader("Manage Budgets")
    
    today = date.today()
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.write("**Set Budget**")
        budget_category = st.selectbox("Category", load_categories() or ["Food", "Transport", "Other"], key="budget_category")
        
        # Month and year selection
        month_year_options = []
        for m in range(1, 13):
            month_year_options.append(f"{today.year}-{m:02d}")
        current_month_str = f"{today.year}-{today.month:02d}"
        selected_month_str = st.selectbox("Month-Year", month_year_options, index=month_year_options.index(current_month_str) if current_month_str in month_year_options else 0, key="budget_month_year")
        budget_year, budget_month = map(int, selected_month_str.split("-"))
        
        budget_amount = st.number_input("Budget (₹)", min_value=0.0, step=100.0, key="budget_amount")
        
        if st.button("💾 Save Budget", use_container_width=True):
            result = api_post(
                "/budgets",
                {
                    "category": budget_category,
                    "year": budget_year,
                    "month": budget_month,
                    "amount": budget_amount,
                },
                token=st.session_state.auth_token,
            )
            if result:
                st.success("Budget saved!")
                st.rerun()
    
    with col2:
        st.write("**Current Budgets**")
        budgets = load_budgets(today.year, today.month)
        if budgets:
            df_budgets = pd.DataFrame(budgets)
            st.dataframe(df_budgets[['category', 'amount']], use_container_width=True)
        else:
            st.info("No budgets set for this month.")


def forecast_tab():
    """Forecast tab content."""
    st.subheader("Spending Forecast")
    
    data = load_forecast()
    if data and data.get('monthly_forecasts'):
        df_forecast = pd.DataFrame(data['monthly_forecasts'])
        df_forecast['month'] = pd.to_datetime(df_forecast['month'])
        
        render_chart(df_forecast, "line", "month", "forecast", "6-Month Spending Forecast")
        
        st.info(f"*Forecast based on last {data['based_on_months']} months of spending*")
    else:
        st.info("Not enough data to generate forecast yet.")


# --- Main App Logic ---
def main():
    """Main application logic."""
    if not st.session_state.auth_token:
        login_page()
    else:
        dashboard_page()


if __name__ == "__main__":
    main()
