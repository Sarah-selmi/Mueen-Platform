import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user

from data_loader import (
    load_career_pathways,
    load_recommendation_rules,
    DataLoaderError,
)
from models import (
    db,
    User,
    LearningStyle,
    PersonalityTraits,
    SkillProfile,
    Interest,
    CareerRecommendation,
)

from services.gemini_service import generate_career_guidance

career_bp = Blueprint('career', __name__)

try:
    import google.generativeai as genai  # type: ignore
    GEMINI_AVAILABLE = True
except ImportError:
    genai = None
    GEMINI_AVAILABLE = False


def _parse_list(value: str) -> List[str]:
    if not value:
        return []
    tokens = []
    for token in value.replace(';', ',').split(','):
        cleaned = token.strip()
        if cleaned:
            tokens.append(cleaned)
    return tokens


def _format_salary(value: str) -> str:
    if not value:
        return 'Not available'
    value = value.replace(',', '').strip()
    try:
        amount = float(value)
        return f'SAR {amount:,.0f} / month (avg)'
    except ValueError:
        return value


def _education_rank(level: Optional[str]) -> int:
    if not level:
        return 0
    mapping = {
        'high school': 1,
        'secondary': 1,
        'diploma': 2,
        'associate': 2,
        'bachelor': 3,
        'undergraduate': 3,
        'master': 4,
        'postgraduate': 4,
        'phd': 5,
        'doctorate': 5
    }
    return mapping.get(level.strip().lower(), 0)


def _skill_matches(user_skill: str, career_skill: str) -> bool:
    """Loose matching that handles cases like 'Python Programming' vs 'Python'."""
    if not user_skill or not career_skill:
        return False
    us = user_skill.lower().strip()
    cs = career_skill.lower().strip()
    if us == cs:
        return True
    return us in cs or cs in us


class RecommendationRuleEngine:
    """Apply rule-based scoring for career recommendations."""

    def __init__(self):
        try:
            rules = load_recommendation_rules()
        except DataLoaderError as exc:
            raise RuntimeError(str(exc)) from exc

        self.rules = {rule['rule_id']: rule for rule in rules}
        self.gemini_rules: Set[str] = {
            rule_id for rule_id, rule in self.rules.items()
            if (rule.get('gemini_enhancement_trigger') or '').lower().startswith('yes')
        }

    def evaluate(self, user_profile: Dict, career: Dict) -> Dict:
        score = 0.0
        applied_rules: List[str] = []
        metadata: Dict[str, Optional[float]] = {}

        # RIASEC primary and secondary matching
        user_interests = user_profile.get('interests', {})
        top_interests = user_interests.get('top_interests', []) or []
        career_primary = [ri.lower() for ri in career.get('riasec_primary', [])]
        career_secondary = [ri.lower() for ri in career.get('riasec_secondary', [])]

        if top_interests:
            primary = top_interests[0].lower()
            if primary in career_primary:
                score += 40
                applied_rules.append('RL_001')
            elif primary in career_secondary:
                score += 20
                applied_rules.append('RL_002')

            secondary_matches = set(map(str.lower, top_interests[1:])) & (set(career_primary) | set(career_secondary))
            if secondary_matches:
                score += 20
                applied_rules.append('RL_002')

        # VARK dominant style alignment
        learning_style = user_profile.get('learning_style', {})
        dominant_style = (learning_style.get('dominant_style') or '').strip().lower()
        secondary_styles = [style.strip().lower() for style in learning_style.get('secondary_styles', []) or []]
        career_vark = [style.strip().lower() for style in career.get('vark_styles', [])]

        if dominant_style and dominant_style in career_vark:
            score += 15
            applied_rules.append('RL_003')
        elif secondary_styles and set(secondary_styles) & set(career_vark):
            score += 8
            applied_rules.append('RL_003')

        # Hard skills coverage
        user_skills = user_profile.get('skills', {})
        user_hard_list = user_skills.get('selected_hard_skills', []) or []
        career_hard_list = career.get('hard_skills', []) or []
        hard_match_ratio = 0.0
        if career_hard_list:
            matched = sum(
                1 for cskill in career_hard_list
                if any(_skill_matches(uskill, cskill) for uskill in user_hard_list)
            )
            hard_match_ratio = matched / len(career_hard_list)
            if hard_match_ratio >= 0.6:
                score += 30
                applied_rules.append('RL_004')
            elif hard_match_ratio >= 0.3:
                score += 15
                applied_rules.append('RL_004')
        metadata['hard_skill_match'] = round(hard_match_ratio, 2)

        # Soft skills coverage
        user_soft_list = user_skills.get('selected_soft_skills', []) or []
        career_soft_list = career.get('soft_skills', []) or []
        soft_match_ratio = 0.0
        if career_soft_list:
            matched = sum(
                1 for cskill in career_soft_list
                if any(_skill_matches(uskill, cskill) for uskill in user_soft_list)
            )
            soft_match_ratio = matched / len(career_soft_list)
            if soft_match_ratio >= 0.6:
                score += 20
                applied_rules.append('RL_005')
            elif soft_match_ratio >= 0.3:
                score += 10
                applied_rules.append('RL_005')
        metadata['soft_skill_match'] = round(soft_match_ratio, 2)

        # Combined skills readiness (RL_012)
        combined_score = 0.6 * hard_match_ratio + 0.4 * soft_match_ratio
        metadata['combined_skill_score'] = round(combined_score, 2)
        if combined_score < 0.6:
            score -= 10  # slight penalty for low combined readiness
            applied_rules.append('RL_012')

        # Demand level weighting (RL_011)
        demand_level = (career.get('demand_level') or '').lower()
        if 'very high' in demand_level:
            score += 10
            applied_rules.append('RL_011')
        elif 'high' in demand_level:
            score += 5
            applied_rules.append('RL_011')

        # Education feasibility (RL_007)
        user_education = _education_rank(user_profile.get('basic_info', {}).get('education_level'))
        required_education = _education_rank(career.get('education_level'))
        education_gap = required_education > 0 and user_education and user_education < required_education
        metadata['education_gap'] = education_gap
        if education_gap:
            score -= 20
            applied_rules.append('RL_007')

        # Clamp score between 0 and 100
        score = max(0.0, min(100.0, score))

        requires_gemini = any(rule_id in self.gemini_rules for rule_id in applied_rules)

        return {
            'score': round(score, 2),
            'applied_rules': sorted(set(applied_rules)),
            'requires_gemini': requires_gemini,
            'metadata': metadata
        }


def _determine_learning_modality(dominant_style: str) -> str:
    style = (dominant_style or '').lower()
    mapping = {
        'visual': 'interactive video + infographics',
        'aural': 'live cohort discussions and podcasts',
        'read/write': 'guided reading plans with reflective journals',
        'kinesthetic': 'project-based sprints and labs'
    }
    return mapping.get(style, 'blended self-paced modules')


def build_course_recommendations(user_profile: Dict, recommendations: List[Dict]) -> List[Dict]:
    courses: List[Dict] = []

    learning_style = user_profile.get('learning_style', {})
    dominant_style = learning_style.get('dominant_style')
    modality = _determine_learning_modality(dominant_style)

    skills_data = user_profile.get('skills', {})
    hard_skills = skills_data.get('selected_hard_skills', []) or []
    soft_skills = skills_data.get('selected_soft_skills', []) or []
    skill_gaps = skills_data.get('skill_gaps', []) or []

    def _course_entry(title: str, focus: str, description: str) -> Dict:
        return {
            'title': title,
            'delivery_mode': modality,
            'focus': focus,
            'description': description
        }

    for skill in hard_skills[:3]:
        courses.append(
            _course_entry(
                f"Advanced {skill} Lab",
                'hard_skill',
                f'Apply {skill} in real Saudi case studies using {modality} learning.'
            )
        )

    for gap in skill_gaps[:2]:
        courses.append(
            _course_entry(
                f"Skill Accelerator: {gap}",
                'skill_gap',
                f'Bridge your {gap} gap through targeted practice and mentor feedback.'
            )
        )

    if not courses and soft_skills:
        courses.append(
            _course_entry(
                f"Leadership in {user_profile.get('basic_info', {}).get('major', 'Your Field')}",
                'soft_skill',
                'Strengthen collaboration, communication, and stakeholder engagement.'
            )
        )

    if recommendations:
        top_career = recommendations[0]
        courses.append(
            _course_entry(
                f"Career On-Ramp: {top_career.get('name', 'Target Role')}",
                'career_alignment',
                'Structured roadmap covering industry tools, Saudi market trends, and certification prep.'
            )
        )

    major = user_profile.get('basic_info', {}).get('major')
    if major:
        courses.append(
            _course_entry(
                f"Vision 2030 Projects for {major}",
                'industry',
                'Design impact projects aligned with Vision 2030 initiatives and national priorities.'
            )
        )

    # Remove duplicates while preserving order
    seen_titles = set()
    unique_courses = []
    for course in courses:
        if course['title'] not in seen_titles:
            seen_titles.add(course['title'])
            unique_courses.append(course)

    return unique_courses[:5]


def generate_gemini_enhancements(user_profile: Dict, recommendations: List[Dict]) -> Optional[Dict]:
    if not GEMINI_AVAILABLE or not recommendations:
        return None

    api_key = os.environ.get('GEMINI_API_KEY')
    if not api_key:
        return None

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-pro')

        payload = {
            'user_profile': {
                'basic_info': user_profile.get('basic_info', {}),
                'learning_style': user_profile.get('learning_style', {}),
                'skills': user_profile.get('skills', {}),
                'interests': user_profile.get('interests', {})
            },
            'top_recommendations': [
                {
                    'name': rec.get('name'),
                    'match_score': rec.get('match_score'),
                    'required_skills': rec.get('required_skills'),
                    'sector': rec.get('sector'),
                    'job_market': rec.get('job_market')
                }
                for rec in recommendations[:3]
            ]
        }

        prompt = (
            "You are a Saudi career guidance mentor. Using the input JSON, "
            "produce a concise JSON object with the following keys: "
            "'enhanced_careers' (list of up to 3 items, each with 'name', 'summary', 'saudi_alignment', 'first_steps' array), "
            "'skills_to_develop' (array of 3 bullet points), and 'mindset_tips' (array of 2 bullet points). "
            "Keep advice culturally relevant and actionable. Return ONLY valid JSON with those keys.\n\n"
            f"Input JSON:\n{json.dumps(payload, ensure_ascii=False)}"
        )

        response = model.generate_content(prompt)
        response_text = (response.text or '').strip()

        start = response_text.find('{')
        end = response_text.rfind('}') + 1
        if start != -1 and end > start:
            json_text = response_text[start:end]
            return json.loads(json_text)

    except Exception as exc:
        print(f"Gemini enhancement error: {exc}")

    return None


class CareerRecommendationEngine:
    """Generate career recommendations using dataset-driven matching."""

    def __init__(self):
        try:
            self.career_database = self._load_career_database()
        except DataLoaderError as exc:
            raise RuntimeError(str(exc)) from exc

        self.rule_engine = RecommendationRuleEngine()

    def _load_career_database(self) -> List[Dict]:
        careers_data = load_career_pathways()
        careers: List[Dict] = []

        for row in careers_data:
            hard_skills = _parse_list(row.get('key_hard_skills', ''))
            soft_skills = _parse_list(row.get('key_soft_skills', ''))
            riasec_primary = _parse_list(row.get('riasec_primary', ''))
            riasec_secondary = _parse_list(row.get('riasec_secondary', ''))
            vark_styles = _parse_list(row.get('vark_suitable', ''))

            description = row.get('saudi_localization_notes') or 'Localization notes not provided.'
            job_market = row.get('demand_level') or ''
            saudization = row.get('saudization_priority')
            if saudization:
                job_market = f"{job_market} | Saudization: {saudization}".strip()

            required_skills = hard_skills[:2] + soft_skills[:2]

            careers.append({
                'id': row.get('occupation_id'),
                'name': row.get('occupation_name_en'),
                'description': description,
                'sector': row.get('vision_2030_sector'),
                'education_level': row.get('education_required'),
                'salary_range': _format_salary(row.get('avg_salary_saudi_sar_monthly')),
                'job_market': job_market or 'Labor market data unavailable',
                'hard_skills': hard_skills,
                'soft_skills': soft_skills,
                'required_skills': required_skills,
                'riasec_primary': riasec_primary or [],
                'riasec_secondary': riasec_secondary or [],
                'vark_styles': vark_styles or [],
                'data_source': row.get('data_source'),
                'license_status': row.get('license_status'),
                'demand_level': row.get('demand_level') or '',
                'saudization_priority': row.get('saudization_priority') or '',
                'ssco_code': row.get('ssco_code'),
                'onet_soc_code': row.get('onet_soc_code')
            })

        if not careers:
            raise DataLoaderError('Career dataset is empty.')

        return careers

    def generate_recommendations(self, user_profile: Dict) -> List[Dict]:
        recommendations: List[Dict] = []

        for career in self.career_database:
            evaluation = self.rule_engine.evaluate(user_profile, career)
            career_copy = career.copy()
            career_copy['match_score'] = evaluation['score']
            career_copy['applied_rules'] = evaluation['applied_rules']
            career_copy['requires_gemini'] = evaluation['requires_gemini']
            career_copy['evaluation_metadata'] = evaluation['metadata']
            career_copy['education_warning'] = evaluation['metadata'].get('education_gap', False)
            recommendations.append(career_copy)

        recommendations.sort(key=lambda item: item['match_score'], reverse=True)
        return recommendations[:5]

    def get_career_details(self, career_id: str) -> Optional[Dict]:
        for career in self.career_database:
            if career.get('id') == career_id:
                return career
        return None


recommendation_engine = CareerRecommendationEngine()


@career_bp.route('/generate-recommendations', methods=['POST'])
@login_required
def generate_career_recommendations():
    """Aggregate user assessments, run the recommendation engine, and persist results."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        # Check prerequisites
        prerequisites = {
            'learning_style': False,
            'skills': False,
            'major': False
        }

        # Check learning style
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        if learning_style and learning_style.dominant_style:
            prerequisites['learning_style'] = True

        # Check skills (new skills selection system)
        skills = SkillProfile.query.filter_by(user_id=user.id).first()
        if skills:
            skills_data = skills.get_skills()
            if skills_data.get('hard_skills') or skills_data.get('soft_skills'):
                prerequisites['skills'] = True

        # Check major
        if user.major or user.field_of_study:
            prerequisites['major'] = True

        # Check if all prerequisites are met
        missing_prerequisites = [k for k, v in prerequisites.items() if not v]

        if missing_prerequisites:
            return jsonify({
                'error': 'Prerequisites not met',
                'missing': missing_prerequisites,
                'message': 'Please complete the following assessments before generating career recommendations',
                'prerequisites': prerequisites
            }), 400

        user_profile = {
            'user_id': user.id,
            'basic_info': {
                'major': user.major,
                'education_level': user.education_level,
                'field_of_study': user.field_of_study,
            }
        }

        if learning_style:
            learning_dict = learning_style.to_dict()
            user_profile['learning_style'] = {
                'dominant_style': learning_style.dominant_style,
                'secondary_styles': learning_style.secondary_style.split(',') if learning_style.secondary_style else [],
                'scores': learning_dict.get('scores', {})
            }

        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        if personality:
            user_profile['personality'] = personality.to_dict().get('traits', {})

        if skills:
            skills_data = skills.get_skills()
            user_profile['skills'] = skills_data

        interests = Interest.query.filter_by(user_id=user.id).first()
        if interests:
            user_profile['interests'] = interests.get_interests()

        recommendations = recommendation_engine.generate_recommendations(user_profile)

        course_recommendations = build_course_recommendations(user_profile, recommendations)
        # Respect user's language for Gemini output
        lang = (getattr(current_user, 'language', None) or 'en').lower()
        gemini_summary = generate_career_guidance(user_profile, recommendations, language=lang)

        career_rec = CareerRecommendation(user_id=user.id)
        career_rec.set_recommendation({
            'recommendations': recommendations,
            'generated_at': datetime.utcnow().isoformat(),
            'user_profile': user_profile,
            'course_recommendations': course_recommendations,
            'gemini_summary': gemini_summary
        })
        db.session.add(career_rec)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Career recommendations generated successfully.',
            'recommendations': recommendations,
            'user_profile': user_profile,
            'course_recommendations': course_recommendations,
            'gemini_summary': gemini_summary
        }), 200

    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@career_bp.route('/recommendations', methods=['GET'])
@login_required
def get_user_recommendations():
    """Retrieve the latest stored recommendations for the authenticated user."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        latest_rec = (
            CareerRecommendation.query.filter_by(user_id=user.id)
            .order_by(CareerRecommendation.created_at.desc())
            .first()
        )

        if not latest_rec:
            return jsonify({'error': 'No career recommendations found. Generate new recommendations first.'}), 404

        recommendations_data = latest_rec.get_recommendation()

        return jsonify({
            'success': True,
            'recommendations': recommendations_data
        }), 200

    except Exception as exc:
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@career_bp.route('/career/<career_id>', methods=['GET'])
@login_required
def get_career_details(career_id):
    """Provide detailed information for a single occupation."""
    try:
        career_details = recommendation_engine.get_career_details(career_id)

        if not career_details:
            return jsonify({'error': 'Career not found.'}), 404

        return jsonify({
            'success': True,
            'career': career_details
        }), 200

    except Exception as exc:
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500
