
import json
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "twiggy_genie_v1"


def load_json(filename: str) -> Any:
    file_path = DATA_DIR / filename

    print(f"\nLOADING DATASET: {file_path}")

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {file_path}"
        )

    try:
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON in {filename}: {error}"
        ) from error

    if data is None:
        raise ValueError(
            f"Dataset is empty or contains null: {filename}"
        )

    print(f"DATASET LOADED: {filename}")
    print(f"DATA TYPE: {type(data).__name__}")

    return data


def extract_records(data: Any, filename: str) -> list:
    if isinstance(data, list):
        records = data

    elif isinstance(data, dict):
        records = None

        for key in (
            "restaurants",
            "dishes",
            "intents",
            "data",
            "items",
            "results"
        ):
            if isinstance(data.get(key), list):
                records = data[key]
                break

        if records is None:
            raise ValueError(
                f"{filename} must contain a list or a dictionary "
                "with a supported list key."
            )

    else:
        raise ValueError(
            f"Unexpected JSON structure in {filename}: "
            f"{type(data).__name__}"
        )

    print(f"RECORD COUNT ({filename}): {len(records)}")

    if records:
        print(
            f"FIRST RECORD KEYS ({filename}): "
            f"{list(records[0].keys()) if isinstance(records[0], dict) else 'Non-dictionary record'}"
        )

    return records


def load_restaurants():
    data = load_json("restaurants.json")
    return extract_records(data, "restaurants.json")


def load_dishes():
    data = load_json("dishes.json")
    return extract_records(data, "dishes.json")


def load_intents():
    data = load_json("intents.json")
    return extract_records(data, "intents.json")
