from datetime import datetime
from typing import Dict, List, Optional

from flask import current_app

from models import db, AssessmentAttempt


def _get_limits(assessment_type: str) -> Dict[str, int]:
    config_limits = current_app.config.get('ASSESSMENT_LIMITS', {})
    defaults = config_limits.get('defaults', {'monthly': 4, 'yearly': 12})
    type_limits = config_limits.get(assessment_type, {})
    return {
        'monthly': type_limits.get('monthly', defaults.get('monthly', 4)),
        'yearly': type_limits.get('yearly', defaults.get('yearly', 12))
    }


def _next_month_start(reference: datetime) -> datetime:
    if reference.month == 12:
        return datetime(reference.year + 1, 1, 1)
    return datetime(reference.year, reference.month + 1, 1)


def _next_year_start(reference: datetime) -> datetime:
    return datetime(reference.year + 1, 1, 1)


def _format_reset_label(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.strftime('%b %d, %Y')


def _min_positive(values: List[Optional[int]]) -> Optional[int]:
    filtered = [value for value in values if isinstance(value, int)]
    if not filtered:
        return None
    return max(min(filtered), 0)


def _first_non_none(values: List[Optional[int]]) -> Optional[int]:
    for value in values:
        if value is not None:
            return value
    return None

def get_attempt_status(user_id: int, assessment_type: str) -> Dict[str, str]:
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)
    year_start = datetime(now.year, 1, 1)

    base_query = AssessmentAttempt.query.filter_by(user_id=user_id, assessment_type=assessment_type)

    monthly_used = base_query.filter(AssessmentAttempt.attempted_at >= month_start).count()
    yearly_used = base_query.filter(AssessmentAttempt.attempted_at >= year_start).count()

    last_attempt = base_query.order_by(AssessmentAttempt.attempted_at.desc()).first()

    limits = _get_limits(assessment_type)

    monthly_remaining = max(limits['monthly'] - monthly_used, 0) if limits['monthly'] is not None else None
    yearly_remaining = max(limits['yearly'] - yearly_used, 0) if limits['yearly'] is not None else None

    remaining_attempts = _min_positive([monthly_remaining, yearly_remaining])
    can_attempt = True if remaining_attempts is None else remaining_attempts > 0

    # استخدام strftime لعرض التواريخ بالإنجليزية
    monthly_reset_label = _next_month_start(month_start).strftime('%b %d, %Y') if limits['monthly'] is not None else None
    yearly_reset_label = _next_year_start(year_start).strftime('%b %d, %Y') if limits['yearly'] is not None else None
    last_completed_at = last_attempt.attempted_at.strftime('%b %d, %Y') if last_attempt else None
    status_generated_at = now.strftime('%b %d, %Y')

    return {
        'monthly_limit': limits['monthly'],
        'monthly_used': monthly_used,
        'monthly_remaining': monthly_remaining,
        'yearly_limit': limits['yearly'],
        'yearly_used': yearly_used,
        'yearly_remaining': yearly_remaining,
        'remaining_attempts': remaining_attempts if remaining_attempts is not None else _first_non_none([monthly_remaining, yearly_remaining]),
        'can_attempt': can_attempt,
        'monthly_reset_label': monthly_reset_label,
        'yearly_reset_label': yearly_reset_label,
        'last_completed_at': last_completed_at,
        'status_generated_at': status_generated_at
    }



def ensure_within_limits(user_id: int, assessment_type: str) -> Dict[str, int]:
    status = get_attempt_status(user_id, assessment_type)

    if status['monthly_limit'] is not None and status['monthly_limit'] <= status['monthly_used']:
        raise AssessmentLimitExceeded(status)

    if status['yearly_limit'] is not None and status['yearly_limit'] <= status['yearly_used']:
        raise AssessmentLimitExceeded(status)

    return status


def record_attempt(user_id: int, assessment_type: str) -> AssessmentAttempt:
    attempt = AssessmentAttempt(
        user_id=user_id,
        assessment_type=assessment_type
    )
    db.session.add(attempt)
    return attempt


class AssessmentLimitExceeded(Exception):
    def __init__(self, status: Dict[str, int]):
        super().__init__('Assessment attempt limit exceeded.')
        self.status = status
