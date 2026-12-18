# DoodhDost AI — Data & Farm Logic

## Files
- `logic.py`: data validation, milk-drop alerts, price calculation, feed-cost estimate, herd summary.
- `data.csv`: 7-day sample herd records (21 rows across 3 animals).
- `test_logic.py`: automated tests.
- `requirements.txt`: Python dependency.

## Install (Linux Mint)
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python logic.py
```

## Install (Windows PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m unittest -v
py logic.py
```

## Existing app.py function contract
```python
from logic import (
    load_data, check_yield_drop, calc_fair_rate,
    get_rate_details, recommend_feed_plan,
    get_herd_summary, add_animal_record,
)
```

`calc_fair_rate(litres, fat_percent)` continues to return the **total value in PKR**.
Optional `snf_percent` and `base_6_fat_rate` parameters are supported.

## Important assumptions to disclose
1. The supplied sample records are demonstration data, not actual farm measurements.
2. The seven sample rows per animal provide six prior records when the latest row is assessed.
   The alert output therefore reports `baseline_days=6`. Once an eighth date is added,
   the rolling baseline can use seven prior records.
3. Price benchmarks and coefficients are demo assumptions, not verified mandi/PBS rates.
4. Feed quantities/prices are illustrative cost estimates, not a validated animal ration.
5. Milk-drop alerts identify a production change; they do not diagnose disease or its cause.
6. CSV is suitable for a single-user demo. Concurrent multi-user writes need a database
   such as SQLite with appropriate transaction handling, or a hosted database.
