"""
DoodhDost AI — Farm Data & Calculations (Part 2: logic.py)
----------------------------------------------------------
What this file does (in simple words):
1. Loads and saves daily milk records safely in `data.csv`.
2. Checks if any animal's milk dropped suddenly and estimates money lost.
3. Calculates the fair price of milk based on fat % and SNF % using Dec 2026
   Pakistan Bureau of Statistics (PBS) market rates.
4. Compares the fair milk price against a middleman (Dodhi) offer.
5. Builds a simple morning & evening feed plan that fits the farmer's budget.
6. Gives a quick summary (KPIs) for the dashboard and Urdu voice AI.

Important notes:
- Health alerts are warnings to check the animal — NOT a medical diagnosis.
- Feed plans are budget guides — NOT a vet-approved nutrition ration.
"""

from __future__ import annotations

import math
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd


# File paths and column names for our CSV database
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_PATH = BASE_DIR / "data.csv"

DEFAULT_COLUMNS = [
    "date", "animal", "breed", "litres",
    "fat_percent", "snf_percent", "temp_c",
]

# Sample herd data (3 animals across 7 days) so the app works immediately on first run.
# Notice: Rani's milk drops on Dec 13 and Dec 14 so the app can demonstrate a CRITICAL alert.
DEFAULT_ROWS = [
    ["2026-12-08", "Rani", "Nili-Ravi Buffalo", 13.6, 6.8, 8.9, 22.0],
    ["2026-12-09", "Rani", "Nili-Ravi Buffalo", 13.5, 6.8, 8.9, 22.0],
    ["2026-12-10", "Rani", "Nili-Ravi Buffalo", 13.7, 6.9, 9.0, 23.0],
    ["2026-12-11", "Rani", "Nili-Ravi Buffalo", 13.4, 6.7, 8.8, 23.0],
    ["2026-12-12", "Rani", "Nili-Ravi Buffalo", 13.5, 6.8, 8.9, 22.0],
    ["2026-12-13", "Rani", "Nili-Ravi Buffalo", 11.8, 6.4, 8.5, 24.0],
    ["2026-12-14", "Rani", "Nili-Ravi Buffalo", 10.8, 6.1, 8.3, 24.0],
    ["2026-12-08", "Gori", "Sahiwal Cow", 10.4, 4.6, 7.8, 22.0],
    ["2026-12-09", "Gori", "Sahiwal Cow", 10.5, 4.7, 7.9, 22.0],
    ["2026-12-10", "Gori", "Sahiwal Cow", 10.6, 4.6, 7.8, 23.0],
    ["2026-12-11", "Gori", "Sahiwal Cow", 10.5, 4.7, 7.9, 23.0],
    ["2026-12-12", "Gori", "Sahiwal Cow", 10.7, 4.8, 8.0, 22.0],
    ["2026-12-13", "Gori", "Sahiwal Cow", 10.6, 4.7, 7.9, 24.0],
    ["2026-12-14", "Gori", "Sahiwal Cow", 10.8, 4.8, 8.0, 24.0],
    ["2026-12-08", "Heera", "Kundi Buffalo", 12.2, 7.0, 9.0, 22.0],
    ["2026-12-09", "Heera", "Kundi Buffalo", 12.3, 7.1, 9.0, 22.0],
    ["2026-12-10", "Heera", "Kundi Buffalo", 12.1, 7.0, 8.9, 23.0],
    ["2026-12-11", "Heera", "Kundi Buffalo", 12.4, 7.1, 9.0, 23.0],
    ["2026-12-12", "Heera", "Kundi Buffalo", 12.3, 7.1, 9.1, 22.0],
    ["2026-12-13", "Heera", "Kundi Buffalo", 12.2, 7.0, 9.0, 24.0],
    ["2026-12-14", "Heera", "Kundi Buffalo", 12.4, 7.1, 9.0, 24.0],
]

# Milk market prices (PKR per litre at 6.0% base fat) from PBS Dec 2026 reports.
# Frontend (app.py) can use list(CITY_BENCHMARKS.keys()) for the city dropdown.
CITY_BENCHMARKS = {
    "National Average (PBS Dec 2026)": 221.0,
    "Karachi Retail / Mandi (PBS Dec 2026)": 244.0,
    "Lahore / Central Punjab (PBS Dec 2026)": 220.0,
    "Hyderabad / Jamshoro (PBS Dec 2026)": 220.0,
}
DEFAULT_BASE_RATE = 221.0

# Animal feed prices (PKR per kg) based on late-2026 mandi and shop rates.
# Wanda 40kg bag ~ Rs 4,400 (Rs 110/kg); Banola Khal 40kg bag ~ Rs 3,600 (Rs 90/kg).
FEED_PRICES = {
    "green_fodder": 10.0,
    "bhusa": 22.0,
    "wanda": 110.0,
    "banola_khal": 90.0,
    "mineral_mix": 120.0,
}


# ---------------------------------------------------------------------------
# HELPER FUNCTIONS (Internal checks to keep data clean and prevent crashes)
# ---------------------------------------------------------------------------

def _resolve_city_rate(city: Any) -> float:
    """Find the base milk price for a city name (even if typed loosely like 'Karachi')."""
    if not city:
        return DEFAULT_BASE_RATE
    city_str = str(city).strip()
    if city_str in CITY_BENCHMARKS:
        return CITY_BENCHMARKS[city_str]
    lower = city_str.lower()
    if "karachi" in lower:
        return 244.0
    if "lahore" in lower or "punjab" in lower:
        return 220.0
    if "hyderabad" in lower or "jamshoro" in lower or "sindh" in lower:
        return 220.0
    return DEFAULT_BASE_RATE


def _finite_number(value: Any, field_name: str) -> float:
    """Make sure an input is a real number (not text, NaN, or infinity)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number.")
    return number


def _validate_range(value: Any, field_name: str, minimum: float,
                    maximum: float | None = None) -> float:
    """Check that a number is inside a sensible min/max range."""
    number = _finite_number(value, field_name)
    if number < minimum or (maximum is not None and number > maximum):
        if maximum is None:
            raise ValueError(f"{field_name} must be at least {minimum}.")
        raise ValueError(f"{field_name} must be between {minimum} and {maximum}.")
    return number


def _parse_date(value: Any) -> str:
    """Convert any date input into a clean 'YYYY-MM-DD' string."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if value is None or pd.isna(value) or not str(value).strip():
        raise ValueError("A valid date is required.")
    raw = str(value).strip()
    parsed = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce")
    if pd.isna(parsed):
        parsed = pd.to_datetime(raw, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"Invalid date: {value!r}. Use YYYY-MM-DD.")
    return parsed.strftime("%Y-%m-%d")


def _atomic_write_csv(df: pd.DataFrame, csv_path: str | os.PathLike) -> None:
    """
    Save the CSV safely: write to a temporary file first, then replace the real file.
    This stops data from getting wiped out if the app crashes mid-save.
    """
    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".tmp", prefix=path.stem + "_",
            dir=path.parent, delete=False, newline="", encoding="utf-8"
        ) as temp_file:
            temp_name = temp_file.name
            df.to_csv(temp_file, index=False)
        os.replace(temp_name, path)
    except OSError as exc:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)
        raise OSError(f"Could not save farm data to {path}: {exc}") from exc


def ensure_data_file(csv_path: str | os.PathLike = DEFAULT_CSV_PATH) -> None:
    """Create `data.csv` with sample rows only if the file does not exist yet."""
    path = Path(csv_path)
    if not path.exists():
        sample = pd.DataFrame(DEFAULT_ROWS, columns=DEFAULT_COLUMNS)
        _atomic_write_csv(sample, path)


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Clean column names, check required fields, fill defaults, and sort records."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("Farm data must be a pandas DataFrame.")
    if df.empty:
        return pd.DataFrame(columns=DEFAULT_COLUMNS)

    result = df.copy()
    result.columns = result.columns.astype(str).str.strip().str.lower()

    required = {"date", "animal", "litres"}
    missing = required - set(result.columns)
    if missing:
        raise ValueError("Missing required CSV columns: " + ", ".join(sorted(missing)))

    # Add optional columns with safe default values if missing
    optional_defaults = {
        "breed": "Unknown",
        "fat_percent": 6.0,
        "snf_percent": 8.5,
        "temp_c": 23.0,
    }
    for column, default in optional_defaults.items():
        if column not in result.columns:
            result[column] = default

    result["animal"] = result["animal"].astype("string").str.strip()
    result["breed"] = result["breed"].fillna("Unknown").astype(str).str.strip()
    if result["animal"].isna().any() or result["animal"].eq("").any():
        raise ValueError("Every record must have an animal name.")

    result["date"] = result["date"].apply(_parse_date)

    # Check that all numeric columns contain valid values in realistic ranges
    numeric_ranges = {
        "litres": (0.0, 200.0),
        "fat_percent": (0.0, 15.0),
        "snf_percent": (0.0, 20.0),
        "temp_c": (-10.0, 60.0),
    }
    for column, (low, high) in numeric_ranges.items():
        converted = pd.to_numeric(result[column], errors="coerce")
        if converted.isna().any():
            raise ValueError(f"Column '{column}' contains missing or non-numeric values.")
        if not converted.map(math.isfinite).all():
            raise ValueError(f"Column '{column}' contains non-finite values.")
        if ((converted < low) | (converted > high)).any():
            raise ValueError(f"Column '{column}' must be between {low} and {high}.")
        result[column] = converted.astype(float)

    # Keep animal names capitalized consistently and remove duplicate entries for the same day
    result["animal"] = result["animal"].str.strip().str.title()
    result = result.drop_duplicates(subset=["animal", "date"], keep="last")
    return result.sort_values(["animal", "date"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# MAIN FUNCTIONS (Teammates import these into app.py and ai.py)
# ---------------------------------------------------------------------------

def load_data(csv_path: str | os.PathLike = DEFAULT_CSV_PATH) -> pd.DataFrame:
    """
    Load all farm milk records from `data.csv`.
    - If `data.csv` does not exist, creates it with sample data.
    - If `data.csv` is broken or empty, raises an error instead of deleting farmer data.
    """
    ensure_data_file(csv_path)
    path = Path(csv_path)
    if path.stat().st_size == 0:
        raise ValueError(f"{path.name} is empty. Restore it or add valid records.")
    try:
        raw = pd.read_csv(path)
    except (pd.errors.ParserError, UnicodeDecodeError, OSError) as exc:
        raise ValueError(f"Could not read {path.name}: {exc}") from exc
    if raw.empty:
        raise ValueError(f"{path.name} has no records.")
    return _clean_dataframe(raw)


def add_animal_record(
    date: Any,
    animal: str,
    breed: str,
    litres: float,
    fat_percent: float,
    snf_percent: float = 8.5,
    temp_c: float = 23.0,
    csv_path: str | os.PathLike = DEFAULT_CSV_PATH,
) -> pd.DataFrame:
    """
    Save a daily milk entry for one animal.
    If that animal already has a record on the same date, it updates that row.
    """
    clean_date = _parse_date(date)
    if not isinstance(animal, str) or not animal.strip():
        raise ValueError("Animal name is required.")
    clean_animal = animal.strip().title()
    clean_breed = breed.strip() if isinstance(breed, str) and breed.strip() else "Unknown"

    row = {
        "date": clean_date,
        "animal": clean_animal,
        "breed": clean_breed,
        "litres": _validate_range(litres, "litres", 0, 200),
        "fat_percent": _validate_range(fat_percent, "fat_percent", 0, 15),
        "snf_percent": _validate_range(snf_percent, "snf_percent", 0, 20),
        "temp_c": _validate_range(temp_c, "temp_c", -10, 60),
    }

    path = Path(csv_path)
    if path.exists():
        df = load_data(path)
    else:
        df = pd.DataFrame(columns=DEFAULT_COLUMNS)

    # Update existing row if animal + date already exists; otherwise add a new row
    mask = (df["animal"] == clean_animal) & (df["date"] == clean_date)
    if mask.any():
        for column, value in row.items():
            df.loc[mask, column] = value
    else:
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)

    df = _clean_dataframe(df)
    _atomic_write_csv(df, path)
    return df


def check_yield_drop(df: pd.DataFrame, threshold_pct: float = 12.0,
                     history_days: int = 7, min_history: int = 3) -> list[dict]:
    """
    Check every animal to see if its latest milk output dropped compared to recent days.
    - Drop of 12% to 17.9% = MODERATE alert
    - Drop of 18% or more  = CRITICAL alert
    Returns a list of simple dictionaries ready for Streamlit charts or AI prompts.
    """
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    required = {"animal", "date", "litres"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError("check_yield_drop requires: " + ", ".join(sorted(required)))

    threshold = _validate_range(threshold_pct, "threshold_pct", 0, 100)
    if not isinstance(history_days, int) or history_days < 1:
        raise ValueError("history_days must be a positive integer.")
    if not isinstance(min_history, int) or min_history < 1 or min_history > history_days:
        raise ValueError("min_history must be between 1 and history_days.")

    work = _clean_dataframe(df)
    alerts = []
    for animal, group in work.groupby("animal", sort=False):
        group = group.sort_values("date").reset_index(drop=True)
        # Need enough past days to build a fair average
        if len(group) < min_history + 1:
            continue

        latest = group.iloc[-1]
        history = group.iloc[:-1].tail(history_days)
        if len(history) < min_history:
            continue

        baseline = float(history["litres"].mean())
        current = float(latest["litres"])
        if baseline <= 0:
            continue

        drop_pct = ((baseline - current) / baseline) * 100.0
        if drop_pct + 1e-9 < threshold:
            continue

        # Look for simple clues (high heat or falling fat %)
        baseline_fat = float(history["fat_percent"].mean())
        current_fat = float(latest["fat_percent"])
        fat_drop = baseline_fat - current_fat
        temp_c = float(latest["temp_c"])

        possible_factors = []
        if temp_c >= 29:
            possible_factors.append("High recorded temperature may contribute to heat stress.")
        if fat_drop >= 0.5:
            possible_factors.append("Fat percentage also decreased; check feed and animal health.")
        if not possible_factors:
            possible_factors.append("Cause is not established by the available data.")

        # Estimate money lost per day and per month from the missing milk
        litres_lost = max(0.0, baseline - current)
        estimated_loss_rs = round(
            litres_lost * _milk_rate_per_litre(baseline_fat, 8.5, DEFAULT_BASE_RATE), 2
        )

        alerts.append({
            "animal": str(animal),
            "breed": str(latest["breed"]),
            "severity": "CRITICAL" if drop_pct >= 18 else "MODERATE",
            "baseline_litres": round(baseline, 2),
            "baseline_days": int(len(history)),
            "latest_litres": round(current, 2),
            "drop_percent": round(drop_pct, 1),
            "fat_percent": round(current_fat, 2),
            "snf_percent": round(float(latest["snf_percent"]), 2),
            "temp_c": round(temp_c, 1),
            "possible_factors": possible_factors,
            "probable_cause": " / ".join(possible_factors),
            "recommended_action": (
                "Recheck the milk entry, ensure clean water and shade, and observe the animal. "
                "Contact a certified veterinarian for fever, udder swelling, pain, or abnormal milk."
            ),
            "daily_loss_rs": estimated_loss_rs,
            "monthly_loss_rs": round(estimated_loss_rs * 30, 2),
        })

    # Show the biggest milk drops first
    return sorted(alerts, key=lambda item: item["drop_percent"], reverse=True)


def _milk_rate_per_litre(fat_percent: float, snf_percent: float,
                         base_6_fat_rate: float) -> float:
    """
    Calculate the price of 1 litre of milk based on quality:
    - +Rs. 24 for every +1% fat above 6.0% (and -Rs. 24 below)
    - +Rs. 10 for every +1% SNF above 8.5% (and -Rs. 10 below)
    """
    rate = base_6_fat_rate + ((fat_percent - 6.0) * 24.0) + ((snf_percent - 8.5) * 10.0)
    return max(0.0, rate)


def calc_fair_rate(litres: float, fat_percent: float, snf_percent: float = 8.5,
                   base_6_fat_rate: float = DEFAULT_BASE_RATE) -> float:
    """Return the TOTAL fair value of a milk batch in PKR."""
    quantity = _validate_range(litres, "litres", 0, 10000)
    fat = _validate_range(fat_percent, "fat_percent", 0, 15)
    snf = _validate_range(snf_percent, "snf_percent", 0, 20)
    base = _validate_range(base_6_fat_rate, "base_6_fat_rate", 0.01, 100000)
    if quantity == 0:
        return 0.0
    return round(quantity * _milk_rate_per_litre(fat, snf, base), 2)


def get_rate_details(
    litres: float,
    fat_percent: float,
    offered_rate_per_litre: float,
    snf_percent: float = 8.5,
    city: str = "National Average (PBS Dec 2026)",
) -> dict:
    """
    Compare what the milk is really worth vs. what a Dodhi/buyer is offering.
    Shows exact daily loss, monthly loss, and % underpaid.
    If the buyer pays MORE than fair value, daily_loss_rs is safely 0.0.
    """
    quantity = _validate_range(litres, "litres", 0, 10000)
    offer = _validate_range(offered_rate_per_litre, "offered_rate_per_litre", 0, 100000)
    fat = _validate_range(fat_percent, "fat_percent", 0, 15)
    snf = _validate_range(snf_percent, "snf_percent", 0, 20)
    base = _resolve_city_rate(city)

    fair_per_litre = _milk_rate_per_litre(fat, snf, base)
    fair_total = round(quantity * fair_per_litre, 2)
    offered_total = round(quantity * offer, 2)
    difference = round(fair_total - offered_total, 2)
    underpaid_percent = (
        round((difference / fair_total) * 100, 1) if fair_total > 0 else 0.0
    )

    return {
        "city_benchmark": str(city),
        "benchmark_is_demo_assumption": False,
        "fair_rate_per_litre": round(fair_per_litre, 2),
        "fair_total_rs": fair_total,
        "offered_total_rs": offered_total,
        "daily_loss_rs": max(0.0, difference),
        "monthly_loss_rs": round(max(0.0, difference) * 30, 2),
        "buyer_offer_is_higher": difference < 0,
        "difference_rs": difference,
        "underpaid_percent": max(0.0, underpaid_percent),
    }


def recommend_feed_plan(
    litres: float,
    breed: str = "Nili-Ravi Buffalo",
    daily_budget_rs: float = 1050.0,
) -> dict:
    """
    Create a simple daily feed budget split into morning and evening portions.
    - Buffaloes get more green fodder & bhusa than cows.
    - Wanda and banola khal scale down automatically if the budget is tight.
    """
    milk = _validate_range(litres, "litres", 0, 100)
    budget = _validate_range(daily_budget_rs, "daily_budget_rs", 0, 10000000)
    if not isinstance(breed, str) or not breed.strip():
        raise ValueError("breed must be a non-empty string.")

    # Base roughage (fodder, straw, minerals) depends on animal type
    is_buffalo = "buffalo" in breed.lower()
    green = 25.0 if is_buffalo else 20.0
    bhusa = 5.5 if is_buffalo else 4.5
    mineral = 0.10

    base_cost = (
        green * FEED_PRICES["green_fodder"]
        + bhusa * FEED_PRICES["bhusa"]
        + mineral * FEED_PRICES["mineral_mix"]
    )

    # Extra feed (wanda + khal) scales with how much milk the animal gives
    concentrate_total = max(0.0, round(milk * 0.42, 1))
    wanda = round(concentrate_total * 0.65, 2)
    khal = round(concentrate_total * 0.35, 2)
    concentrate_cost = (
        wanda * FEED_PRICES["wanda"] + khal * FEED_PRICES["banola_khal"]
    )

    # Trim wanda and khal if total cost would exceed the farmer's daily budget
    available_for_concentrate = max(0.0, budget - base_cost)
    if concentrate_cost > available_for_concentrate and concentrate_cost > 0:
        scale = available_for_concentrate / concentrate_cost
        wanda = round(wanda * scale, 2)
        khal = round(khal * scale, 2)

    total_cost = round(
        green * FEED_PRICES["green_fodder"]
        + bhusa * FEED_PRICES["bhusa"]
        + mineral * FEED_PRICES["mineral_mix"]
        + wanda * FEED_PRICES["wanda"]
        + khal * FEED_PRICES["banola_khal"], 2
    )
    within_budget = total_cost <= budget + 0.01

    # Split each item into equal morning and evening servings
    def halves(value: float) -> tuple[float, float]:
        morning = round(value / 2, 2)
        evening = round(value - morning, 2)
        return morning, evening

    green_am, green_pm = halves(green)
    bhusa_am, bhusa_pm = halves(bhusa)
    wanda_am, wanda_pm = halves(wanda)
    khal_am, khal_pm = halves(khal)
    mineral_am, mineral_pm = halves(mineral)

    return {
        "green_fodder_kg": green,
        "bhusa_kg": bhusa,
        "wanda_kg": wanda,
        "banola_khal_kg": khal,
        "mineral_mix_kg": mineral,
        "morning_green_fodder_kg": green_am,
        "evening_green_fodder_kg": green_pm,
        "morning_bhusa_kg": bhusa_am,
        "evening_bhusa_kg": bhusa_pm,
        "morning_wanda_kg": wanda_am,
        "evening_wanda_kg": wanda_pm,
        "morning_khal_kg": khal_am,
        "evening_khal_kg": khal_pm,
        "morning_mineral_mix_kg": mineral_am,
        "evening_mineral_mix_kg": mineral_pm,
        "total_daily_cost_rs": total_cost,
        "daily_budget_rs": round(budget, 2),
        "budget_shortfall_rs": round(max(0.0, total_cost - budget), 2),
        "within_budget": bool(within_budget),
        "feed_prices_are_demo_assumptions": False,
        "nutrition_warning": (
            "Illustrative cost estimate only. Not a veterinary or nutritionist-approved ration. "
            "Confirm quantities for the animal's weight, lactation stage, health, and local feed quality."
        ),
    }


def get_herd_summary(df: pd.DataFrame) -> dict:
    """
    Return the top dashboard KPIs for the latest date in the CSV:
    total animals, total milk today, average fat %, active alerts, and monthly Rs. at risk.
    """
    empty_result = {
        "latest_date": "N/A",
        "total_animals": 0,
        "latest_total_litres": 0.0,
        "avg_fat": 0.0,
        "active_alerts": 0,
        "at_risk_monthly_rs": 0.0,
    }
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return empty_result.copy()

    clean = _clean_dataframe(df)
    if clean.empty:
        return empty_result.copy()

    latest_date = clean["date"].max()
    latest_df = clean[clean["date"] == latest_date]
    alerts = check_yield_drop(clean)
    return {
        "latest_date": str(latest_date),
        "total_animals": int(clean["animal"].nunique()),
        "latest_total_litres": round(float(latest_df["litres"].sum()), 2),
        "avg_fat": round(float(latest_df["fat_percent"].mean()), 2),
        "active_alerts": int(len(alerts)),
        "at_risk_monthly_rs": round(
            float(sum(alert["monthly_loss_rs"] for alert in alerts)), 2
        ),
    }


# Quick test run when you execute: python logic.py
if __name__ == "__main__":
    data = load_data()
    print("Herd summary:", get_herd_summary(data))
    print("Milk alerts:", check_yield_drop(data))
    print("Fair milk total (35 L, 6.8% fat):", calc_fair_rate(35, 6.8))
    print("Dodhi comparison (Hyderabad):", get_rate_details(35, 6.8, 185, city="Hyderabad / Jamshoro (PBS Dec 2026)"))
    print("Illustrative feed cost:", recommend_feed_plan(13.5, "Nili-Ravi Buffalo", 1050))