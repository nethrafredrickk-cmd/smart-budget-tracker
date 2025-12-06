# Smart Budget Tracker

A production-ready expense tracking application with a **FastAPI backend** and **Streamlit frontend**.

## Architecture

- **Backend**: FastAPI + SQLite (`backend/main.py`)
- **Frontend**: Streamlit + Requests HTTP client (`frontend/app.py`)
- **Analytics**: Rule-based insights & 3-month moving-average forecast (`analytics/insights.py`)
- **Database**: Local SQLite file (`expenses.db`)

## Setup

### Prerequisites
- Python 3.10+ (tested on 3.14)
- Virtual environment (recommended)

### Installation

1. Create and activate virtual environment (Windows):
```powershell
python -m venv myenv
.\myenv\Scripts\Activate.ps1
```

2. Install dependencies:
```powershell
pip install -r requirements.txt
```

## Running the Application

### Terminal 1: Start the FastAPI Backend
```powershell
.\myenv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Server runs at: **http://127.0.0.1:8000**
- Interactive docs: http://127.0.0.1:8000/docs
- API health check: http://127.0.0.1:8000/health

### Terminal 2: Start the Streamlit Frontend
```powershell
.\myenv\Scripts\streamlit.exe run frontend/app.py
```

Frontend runs at: **http://localhost:8501**

## API Endpoints

### Expenses
- `POST /expenses` — Create expense
- `GET /expenses` — List expenses (filters: start_date, end_date, category, min_amount, max_amount, limit, offset)
- `GET /expenses/{expense_id}` — Get single expense
- `DELETE /expenses/{expense_id}` — Delete expense

### Categories
- `GET /categories` — List all categories
- `POST /categories` — Add new category (prevents duplicates)

### Budgets
- `POST /budgets` — Set monthly budget for category
- `GET /budgets` — List budgets (filters: year, month)
- `GET /budgets/compare?year=2025&month=12` — Compare budgets vs. actual spending

### Dashboard
- `GET /dashboard` — KPIs (current month total, average, % change, categories >30%)

### Analytics
- `GET /analytics/monthly_totals` — Monthly spending (limit: 1-120 months)
- `GET /analytics/category_totals` — Category breakdown (optional: year, month)
- `GET /analytics/overspending` — Categories exceeding 30% or over budget (optional: year, month)

### Forecast
- `GET /forecast?months=3` — 3-month moving-average forecast for next N months

### Health & Admin
- `GET /health` — API status
- `POST /admin/reset?confirm=true` — Reset database (destroys all data)

## Frontend Features

- **Dashboard**: KPI cards, monthly trend, category breakdown, recent expenses
- **Add Expense**: Form with date, category, amount, description
- **Analytics**: Monthly trends, category breakdown, overspending detection, forecast
- **Budgets**: Set and compare monthly budgets by category
- **Categories**: View and add new categories
- **Settings**: Currency preference (INR/USD/EUR), database reset

## Example Requests

### Create Expense
```bash
curl -X POST http://127.0.0.1:8000/expenses \
  -H "Content-Type: application/json" \
  -d '{"date":"2025-12-04","category":"Food","amount":15.50,"description":"Lunch"}'
```

### Get Dashboard
```bash
curl http://127.0.0.1:8000/dashboard
```

### Set Budget
```bash
curl -X POST http://127.0.0.1:8000/budgets \
  -H "Content-Type: application/json" \
  -d '{"category":"Food","year":2025,"month":12,"amount":500.0}'
```

### Get Forecast
```bash
curl http://127.0.0.1:8000/forecast?months=3
```

## Database Schema

### categories
- `name` (TEXT PRIMARY KEY, case-insensitive)

### expenses
- `id` (INTEGER PRIMARY KEY)
- `date` (TEXT, ISO format)
- `category` (TEXT, FOREIGN KEY)
- `amount` (REAL)
- `description` (TEXT)
- `created_at` (TEXT, ISO timestamp)

### budgets
- `id` (INTEGER PRIMARY KEY)
- `category` (TEXT)
- `year` (INTEGER)
- `month` (INTEGER)
- `amount` (REAL)
- UNIQUE(category, year, month)

## Analytics Logic

### Dashboard Stats
- **Total Current Month**: Sum of expenses in current month
- **Average/Month**: Average of last 12 months
- **% Change**: ((current - previous) / previous) * 100
- **Exceeding 30%**: Categories with amount > 30% of monthly total

### Forecast
- Uses last 3 months of historical spending
- Computes mean of last 3 months
- Returns forecast for next N months (default 3)
- **No ML libraries used** — pure rule-based calculation

### Overspending Detection
- Categories exceeding 30% of monthly total
- Categories exceeding set budget (if budget exists)

## File Structure
```
smart budget tracker/
├── backend/
│   ├── __init__.py
│   └── main.py                 # FastAPI app, endpoints, DB logic
├── frontend/
│   └── app.py                  # Streamlit UI, API calls
├── analytics/
│   ├── __init__.py
│   └── insights.py             # Forecast & overspending functions
├── expenses.db                 # SQLite database (auto-created)
├── requirements.txt            # Python dependencies
└── README.md                   # This file
```

## Troubleshooting

### "Backend not reachable"
- Ensure backend is running: `python -m uvicorn backend.main:app --reload`
- Check http://127.0.0.1:8000/health

### "No categories available"
- Database not initialized or corrupted
- Run `POST /admin/reset?confirm=true` to reset and recreate default categories

### Streamlit blank page / import errors
- Kill Streamlit process and restart: `streamlit run frontend/app.py`
- Check browser console for errors

### Port already in use
- Backend (8000): `netstat -ano | findstr :8000` (Windows) then kill process
- Streamlit (8501): Usually auto-increments, but can specify port: `streamlit run frontend/app.py --server.port=8502`

## Next Steps

- Add authentication (JWT tokens for API)
- Deploy backend on cloud (Railway, Render, Heroku)
- Deploy Streamlit on cloud (Streamlit Cloud)
- Add recurring expense templates
- Add expense export (CSV, PDF)
- Add multi-currency support with live exchange rates
- Add mobile app (React Native / Flutter)

## License

MIT
