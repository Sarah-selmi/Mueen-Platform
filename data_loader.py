import csv
import os
from functools import lru_cache
from typing import Dict, List

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')


class DataLoaderError(Exception):
    """Raised when required data files are missing or malformed."""


def _resolve_path(filename: str) -> str:
    path = os.path.join(DATA_DIR, filename)
    if not os.path.isfile(path):
        raise DataLoaderError(f'Data file not found: {path}')
    return path


def _read_csv(filename: str) -> List[Dict[str, str]]:
    path = _resolve_path(filename)
    with open(path, 'r', encoding='utf-8-sig', newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        rows = []
        for row in reader:
            cleaned = {key: (value.strip() if isinstance(value, str) else value)
                       for key, value in row.items()}
            rows.append(cleaned)
        return rows


@lru_cache(maxsize=None)
def load_vark_questions() -> List[Dict[str, str]]:
    return _read_csv('vark_learning_style_questions_saudi.csv')


@lru_cache(maxsize=None)
def load_hard_skills() -> List[Dict[str, str]]:
    return _read_csv('hard_skills_assessment_framework_saudi.csv')


@lru_cache(maxsize=None)
def load_soft_skills() -> List[Dict[str, str]]:
    return _read_csv('soft_skills_assessment_framework_saudi.csv')


@lru_cache(maxsize=None)
def load_career_pathways() -> List[Dict[str, str]]:
    return _read_csv('career_pathways_reference_saudi.csv')


@lru_cache(maxsize=None)
def load_recommendation_rules() -> List[Dict[str, str]]:
    return _read_csv('recommendation_logic_rules.csv')


@lru_cache(maxsize=None)
def load_dataset_documentation() -> List[Dict[str, str]]:
    return _read_csv('dataset_documentation_summary.csv')


@lru_cache(maxsize=None)
def load_interests_questions() -> List[Dict[str, str]]:
    return _read_csv('riasec_interests_questions_saudi.csv')
