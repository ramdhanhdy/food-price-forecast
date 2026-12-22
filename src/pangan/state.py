"""The request sent to the decision model: the facts for one food on one date, and its yes/no questions."""
import hashlib
import json

from .config import FOODS, HORIZON_DAYS, THRESHOLDS


def request_key(request: dict, model: str) -> str:
    """Fingerprint of everything the model saw. An answer belongs to a request only when the fingerprints match."""
    seen = {"model": model, "state": request["state"], "questions": request["questions"]}
    return hashlib.sha256(json.dumps(seen, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def build_state(food: str, origin: str, price: dict, festive: dict, rain: dict | None, varieties: dict, usual: dict) -> dict:
    name, label, group, crop = FOODS[food]
    state = {
        "food": {"name": label, "local_name": name, "market": "Indonesia, national average, traditional markets", "unit": "rupiah per kg"},
        "question_date": origin,
        "horizon_days": HORIZON_DAYS,
        "price": price,
        "calendar": festive,
        "usual_rate": usual,
    }
    if varieties:
        state["varieties"] = varieties
    if rain is not None:
        state["rain_in_growing_regions"] = rain
    else:
        state["rain_in_growing_regions"] = "not used for this food"
    return state


def build_model_questions(food: str) -> dict:
    label, group = FOODS[food][1], FOODS[food][2]
    out = {}
    for key, threshold in THRESHOLDS[group].items():
        pct = f"{abs(threshold):.0%}"
        direction = "higher" if threshold > 0 else "lower"
        out[key] = {
            "type": "noul",
            "instructions": {
                "question": f"Will the national average price of {label} be at least {pct} {direction} "
                            f"{HORIZON_DAYS} days after `question_date` than `price.price`?",
                "use": "Judge from `price`, `calendar`, `rain_in_growing_regions` and `usual_rate` only.",
                "usual_rate_for_this_question": f"`usual_rate.{key}`",
            },
            "criteria": {
                "true": f"The price {HORIZON_DAYS} days later is at least {pct} {direction} than the price on the question date.",
                "false": f"The price {HORIZON_DAYS} days later is less than {pct} {direction}, unchanged, or moved the other way.",
            },
        }
    return out
