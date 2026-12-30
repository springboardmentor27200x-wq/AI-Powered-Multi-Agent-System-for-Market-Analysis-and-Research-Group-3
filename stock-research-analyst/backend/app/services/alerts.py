"""On-demand alert checks against the latest daily bar (which may still be trading). There is no scheduler and nothing is live."""
from __future__ import annotations

from datetime import timedelta

from app.models import ALERT_EVENTS, ALERT_RULES, utcnow

MAX_AGE = timedelta(days=7)


def is_met(condition: str, threshold: float, close: float, previous: float) -> bool:
    if condition == "price_above":
        return close >= threshold
    if condition == "price_below":
        return close <= threshold
    change = round((close / previous - 1) * 100, 6)
    return change >= threshold if condition == "rise_pct" else change <= -threshold


def check_rules(db, svc, user_id) -> dict:
    checked = triggered = failed = 0
    for rule in list(db[ALERT_RULES].find({"user_id": user_id, "active": True})):
        now = utcnow()
        try:
            data = svc.collect_history(rule["ticker"], rule["market"], "1mo", "1d").validation.data
            close, previous = float(data["Close"].iloc[-1]), float(data["Close"].iloc[-2])
            day = data.index[-1].date()
            if now.date() - day > MAX_AGE:
                raise ValueError("stale")
        except Exception:  # one bad symbol must not stop the other checks
            failed += 1
            db[ALERT_RULES].update_one({"_id": rule["_id"]}, {"$set": {"last_checked_at": now, "last_error": "No recent price available."}})
            continue
        checked += 1
        met = is_met(rule["condition"], rule["threshold"], close, previous)
        update = {"last_checked_at": now, "last_error": None, "last_price_date": day.isoformat(), "active": not met}
        # Matching on active=True means two simultaneous checks cannot both record the alert.
        won = db[ALERT_RULES].update_one({"_id": rule["_id"], "active": True}, {"$set": update}).modified_count
        if met and won:
            triggered += 1
            db[ALERT_EVENTS].insert_one({
                "user_id": user_id, "ticker": rule["ticker"], "condition": rule["condition"], "threshold": rule["threshold"],
                "close": round(close, 2), "change_pct": round((close / previous - 1) * 100, 2),
                "price_date": day.isoformat(), "triggered_at": now})
    return {"checked": checked, "triggered": triggered, "failed": failed}
