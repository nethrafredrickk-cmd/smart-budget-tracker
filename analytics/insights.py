import pandas as pd
def forecast_expenses(df):
    """Forecast next month's spending using 3-month moving average."""
    df['date'] = pd.to_datetime(df['date'])
    monthly = df.groupby(df['date'].dt.to_period("M"))['amount'].sum()
    if len(monthly) < 3:
        return monthly.mean()  # fallback if not enough data
    forecast = monthly.rolling(window=3).mean().iloc[-1]
    return forecast

def detect_overspending(df, threshold=0.3):
    """Detect categories exceeding threshold % of total spending."""
    total = df['amount'].sum()
    category_totals = df.groupby("category")['amount'].sum()
    overspending = category_totals[category_totals > threshold * total]
    return overspending