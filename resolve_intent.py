#!/usr/bin/env python3
"""
Deterministic value resolver for the Text-to-SQL pipeline.
Replaces the LLM-based Step 2a with schema-driven Python logic.
Reads intent.json, outputs resolved_intent.json.

Rule-based: covers all known user phrasings and data values.
"""
import json
import sqlite3
from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "data.db"

# DrugEye, DiagnosisEye: 1=Right, 2=Left, 3=Both, 0=Not specified (DiagnosisEye only)
# OD=oculus dexter, OS=oculus sinister, OU=oculus uterque
EYE_MAP = {
    "right eye": 1, "right": 1, "od": 1, "re": 1, "r": 1,
    "right eye only": 1, "only right eye": 1, "right eye alone": 1,
    "left eye": 2, "left": 2, "os": 2, "le": 2, "l": 2,
    "left eye only": 2, "only left eye": 2, "left eye alone": 2,
    "both eyes": 3, "both": 3, "ou": 3, "b": 3,
    "both eyes only": 3, "only both eyes": 3, "bilateral": 3,
}

# DiagnosisEye also has 0 (not specified / unknown)
EYE_MAP_WITH_ZERO = {**EYE_MAP, "0": 0, "zero": 0, "none": 0, "not specified": 0, "unknown": 0}

# deptname: data uses UPPERCASE except InjOT (mixed case)
# Map common inputs -> canonical form for LIKE matching
DEPTNAME_MAP = {
    "injot": "InjOT", "injection ot": "InjOT", "inj ot": "InjOT",
    "retina": "RETINA", "retina clinic": "RETINA CLINIC", "retina laser": "RETINA LASER",
    "glaucoma": "GLAUCOMA", "glaucoma clinic": "GLAUCOMA CLINIC",
    "uvea": "UVEA", "uvea clinic": "UVEA CLINIC",
    "iol": "IOL", "iol clinic": "IOL CLINIC",
    "ip block": "IP BLOCK",
}
DEPTNAME_COLUMNS = {"deptname"}

# Columns with numeric eye codes
EYE_COLUMNS = {"DrugEye", "DiagnosisEye"}

# WearGlasses: Yes, No, PG at Home (data has all three)
WEARGLASSES_MAP = {
    "yes": "Yes", "true": "Yes", "1": "Yes",
    "wears glasses": "Yes", "wear glasses": "Yes", "with glasses": "Yes",
    "glasses": "Yes", "spectacles": "Yes", "wearing glasses": "Yes",
    "no": "No", "false": "No", "0": "No",
    "doesn't wear glasses": "No", "without glasses": "No", "no glasses": "No",
    "pg at home": "PG at Home", "yes, pg at home": "PG at Home",
    "pg at home only": "PG at Home",
}
WEARGLASSES_COLUMNS = {"WearGlasses"}

# drugfreqdesc: user variations -> exact data format (from Data.csv)
DRUGFREQ_MAP = {
    # 4x/day (data has both "4 Time(s) a Day" and "4 Times a Day")
    "4 times a day": "4 Time(s) a Day", "4 times/day": "4 Time(s) a Day",
    "4x a day": "4 Time(s) a Day", "4x daily": "4 Time(s) a Day",
    "4 time(s) a day": "4 Time(s) a Day",
    "four times a day": "4 Time(s) a Day", "4 times daily": "4 Time(s) a Day",
    "qid": "4 Time(s) a Day", "4 times": "4 Time(s) a Day",
    # 3x/day
    "3 times a day": "Thrice a Day", "thrice a day": "Thrice a Day",
    "3x a day": "Thrice a Day", "tds": "Thrice a Day",
    "three times a day": "Thrice a Day", "3 times daily": "Thrice a Day",
    # 2x/day
    "2 times a day": "Twice a Day", "twice a day": "Twice a Day",
    "2x a day": "Twice a Day", "bid": "Twice a Day",
    "two times a day": "Twice a Day", "2 times daily": "Twice a Day",
    # 1x/day
    "1 time a day": "1 Time(s) a Day", "once a day": "Once a Day",
    "1x a day": "Once a Day", "daily": "Once a Day",
    "one time a day": "1 Time(s) a Day", "1 time daily": "1 Time(s) a Day",
    # time-of-day
    "morning only": "Morning Only", "morning": "Morning Only",
    "afternoon only": "Afternoon Only", "afternoon": "Afternoon Only",
    "night only": "Night Only", "night": "Night Only",
    "evening only": "Night Only", "evening": "Night Only",  # evening -> night
    # higher frequencies
    "5 times a day": "5 Time(s) a Day", "5x a day": "5 Time(s) a Day",
    "6 times a day": "6 Time(s) a Day", "6x a day": "6 Time(s) a Day",
    "8 times a day": "8 Time(s) a Day", "8x a day": "8 Time(s) a Day",
    # PRN / SOS
    "whenever required": "Whenever Required", "sos": "Whenever Required",
    "prn": "Whenever Required", "as needed": "Whenever Required",
    "when required": "Whenever Required",
    # alternate
    "once in 2 days": "Once in 2 Days", "every 2 days": "Once in 2 Days",
}
DRUGFREQ_COLUMNS = {"drugfreqdesc"}

# drugmealsdesc: Before Meals, After Meals (from Data.csv)
DRUGMEALS_MAP = {
    "before meals": "Before Meals", "before food": "Before Meals",
    "bf": "Before Meals", "empty stomach": "Before Meals",
    "on empty stomach": "Before Meals", "ac": "Before Meals",
    "after meals": "After Meals", "after food": "After Meals",
    "af": "After Meals", "with meals": "After Meals",
    "with food": "After Meals", "pc": "After Meals",
}
DRUGMEALS_COLUMNS = {"drugmealsdesc"}

# Semicolon-separated: preserve value for contains (DiagnosisName, etc.)
CONTAINS_COLUMNS = {
    "DiagnosisName", "Drugname", "complaintName", "investicationName",
    "drugdaysdescription", "drugdosagedesc",
}


def resolve_filter_value(column: str, operator: str, value) -> any:
    """Resolve a single filter value to storage format."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return value

    val_str = str(value).strip()
    val_lower = val_str.lower()

    if column in EYE_COLUMNS:
        eye_map = EYE_MAP_WITH_ZERO if column == "DiagnosisEye" else EYE_MAP
        if val_lower in eye_map:
            return eye_map[val_lower]
        if val_str.isdigit() and int(val_str) in (0, 1, 2, 3):
            return int(val_str)
        return value

    if column in DEPTNAME_COLUMNS:
        return DEPTNAME_MAP.get(val_lower, val_str.upper())

    if column in WEARGLASSES_COLUMNS:
        return WEARGLASSES_MAP.get(val_lower, value)

    if column in DRUGFREQ_COLUMNS:
        return DRUGFREQ_MAP.get(val_lower, value)

    if column in DRUGMEALS_COLUMNS:
        return DRUGMEALS_MAP.get(val_lower, value)

    if column in CONTAINS_COLUMNS or operator == "contains":
        return val_str

    return value


def resolve_filter_value_or_list(column: str, operator: str, value) -> any:
    """Resolve value; for operator 'in' with list, resolve each element."""
    if operator == "in" and isinstance(value, list):
        return [resolve_filter_value(column, "equals", v) for v in value]
    return resolve_filter_value(column, operator, value)


def resolve_intent(intent: dict) -> dict:
    """Resolve all filter values in intent to storage format."""
    resolved = {
        "columns": intent.get("columns", []),
        "filters": [],
        "aggregation": intent.get("aggregation"),
    }
    for f in intent.get("filters", []):
        col = f.get("column", "")
        op = f.get("operator", "contains")
        val = f.get("value")
        resolved_val = resolve_filter_value_or_list(col, op, val)
        resolved["filters"].append({
            "column": col,
            "operator": op,
            "value": resolved_val,
        })
    return resolved


def main():
    intent_path = BASE / "intent.json"
    output_path = BASE / "resolved_intent.json"
    intent = json.loads(intent_path.read_text())
    resolved = resolve_intent(intent)
    output_path.write_text(json.dumps(resolved, indent=2))


if __name__ == "__main__":
    main()
