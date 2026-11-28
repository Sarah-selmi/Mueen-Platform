import json
from datetime import datetime
from textwrap import dedent
from typing import Dict, List, Any

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User, LearningStyle, QuizResponse, SkillProfile, Interest

from data_loader import load_vark_questions, DataLoaderError
from assessment_limits import (
    ensure_within_limits,
    record_attempt,
    AssessmentLimitExceeded,
    get_attempt_status
)
from services.gemini_service import generate_learning_resources

learning_bp = Blueprint('learning', __name__)


STYLE_KEYS = {'visual', 'aural', 'read/write', 'kinesthetic'}


def _normalize_style(style: str) -> str:
    """Normalize style labels from the CSV file into internal keys."""
    if not style:
        return ''
    style = style.strip().lower().replace('-', '_').replace(' ', '_')
    mapping = {
        'visual': 'visual',
        'aural': 'aural',
        'auditory': 'aural',
        'reading_writing': 'read/write',
        'reading/_writing': 'read/write',
        'read_write': 'read/write',
        'read/write': 'read/write',
        'kinesthetic': 'kinesthetic',
        'physical': 'kinesthetic'
    }
    return mapping.get(style, style)


def _parse_scoring_key(raw_key: str) -> Dict[str, str]:
    """Parse scoring key strings like 'A=Visual, B=Kinesthetic'."""
    mapping: Dict[str, str] = {}
    if not raw_key:
        return mapping
    for part in raw_key.split(','):
        if '=' not in part:
            continue
        letter, value = part.split('=', 1)
        normalized = _normalize_style(value)
        if letter.strip():
            mapping[letter.strip().upper()] = normalized
    return mapping


class LearningStyleAssessor:
    """Service layer for converting learning style questions and scoring."""

    def __init__(self):
        try:
            self.questions = self._load_questions()
        except DataLoaderError as exc:
            raise RuntimeError(str(exc)) from exc

    def _load_questions(self) -> List[Dict]:
        """Load learning style questions from the curated CSV dataset."""
        questions_data = load_vark_questions()
        questions: List[Dict] = []

        for row in questions_data:
            scoring_map = _parse_scoring_key(row.get('scoring_key', ''))
            options = []
            for letter, column in zip(('A', 'B', 'C', 'D'),
                                      ('option_a', 'option_b', 'option_c', 'option_d')):
                option_text = (row.get(column) or '').strip()
                if not option_text:
                    continue
                style_key = scoring_map.get(letter)
                if not style_key or style_key not in STYLE_KEYS:
                    continue
                options.append({
                    'style': style_key,
                    'text': option_text
                })

            if not options:
                continue

            questions.append({
                'id': row.get('question_id') or f'VARK_{len(questions) + 1}',
                'question': (row.get('question_text_en') or '').strip(),
                'options': options,
                'metadata': {
                    'learning_style_hint': _normalize_style(row.get('learning_style', '')),
                    'target_age_group': row.get('target_age_group', ''),
                    'context': row.get('saudi_cultural_context', ''),
                    'category': row.get('category', ''),
                    'data_source': row.get('data_source', ''),
                    'license_status': row.get('license_status', ''),
                    'notes': row.get('notes', '')
                }
            })

        if not questions:
            raise DataLoaderError('No VARK questions could be loaded from dataset.')

        return questions

    def assess_learning_style(self, responses: Dict[str, str]):
        """Convert user answers into normalized percentages and style ranking."""
        scores = {style: 0 for style in STYLE_KEYS}

        for selected_style in responses.values():
            normalized = _normalize_style(selected_style)
            if normalized in scores:
                scores[normalized] += 1

        total_responses = len(responses)
        if total_responses > 0:
            normalized_scores = {
                style: round((count / total_responses) * 100, 2)
                for style, count in scores.items()
            }
        else:
            normalized_scores = {style: 25.0 for style in STYLE_KEYS}

        sorted_styles = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        dominant_style = sorted_styles[0][0]
        secondary_styles = [style for style, count in sorted_styles[1:] if count > 0]

        return normalized_scores, dominant_style, secondary_styles

    def generate_study_tips(self, dominant_style: str) -> List[str]:
        """Return localized study tips for a dominant learning style."""
        tips = {
            'visual': [
                'Transform lecture notes into mind maps, flowcharts, or slide decks that highlight Vision 2030 examples.',
                'Use Saudi education portals (Noor, Madrasati) to collect infographics and annotated diagrams.',
                'Color-code textbooks and create wall posters summarizing each unit or course module.'
            ],
            'aural': [
                'Record class discussions or teacher briefings (with permission) and replay them before exams.',
                'Form Arabic/English study circles to explain concepts aloud and debate real Saudi case studies.',
                'Convert written summaries into short voice notes and practice explaining the topic to a peer.'
            ],
            'read/write': [
                'Create structured outlines for every chapter, including Saudi examples, regulations, or statistics.',
                'Summarize lessons in bilingual (Arabic/English) notebooks and highlight keywords.',
                'Prepare Q&A sheets or mini quizzes that reinforce definitions, formulas, and policy details.'
            ],
            'kinesthetic': [
                'Simulate the lesson through lab work, role plays, or field observations in local organizations.',
                'Volunteer for hands-on projects (e.g., robotics clubs, entrepreneurship programs) to internalize theory.',
                'Break long study sessions with practical exercises tied to Saudi community challenges.'
            ]
        }
        return tips.get(dominant_style, [])

    def generate_learning_plan(self, dominant_style: str) -> List[str]:
        """Produce a three-step learning plan aligned with Saudi academic settings."""
        plans = {
            'visual': [
                'Step 1: Build a visual knowledge board for each subject that links to Vision 2030 priorities.',
                'Step 2: After every lecture, redraw the concept as a diagram and validate it with classmates.',
                'Step 3: Present your visual summary to a study group and refine it based on instructor feedback.'
            ],
            'aural': [
                'Step 1: Attend or organize discussion circles where you explain the topic to others.',
                'Step 2: Convert teacher notes into audio flashcards and review them during commutes.',
                'Step 3: Seek mentorship sessions with faculty or industry experts and record key insights.'
            ],
            'read/write': [
                'Step 1: Draft condensed study guides that merge textbook content with Saudi case examples.',
                'Step 2: Maintain a reflective journal after each class summarizing what you learned.',
                'Step 3: Publish short blog posts or discussion-board summaries to reinforce retention.'
            ],
            'kinesthetic': [
                'Step 1: Join project-based programs (TVTC workshops, university labs) to apply new material.',
                'Step 2: Design a mini project that addresses a real challenge in your community or campus.',
                'Step 3: Present your prototype or findings to peers and incorporate their practical feedback.'
            ]
        }
        return plans.get(dominant_style, [])


assessor = LearningStyleAssessor()


def _extract_json_payload(raw_text: str) -> Any:
    if not raw_text:
        return None
    start = raw_text.find('{')
    end = raw_text.rfind('}')
    if start == -1 or end == -1 or end <= start:
        return None
    snippet = raw_text[start:end + 1]
    try:
        return json.loads(snippet)
    except json.JSONDecodeError:
        return None


def _normalize_ai_payload(parsed: Any, raw_text: str, error: str | None = None) -> Dict[str, Any]:
    payload = {
        'summary': None,
        'learning_resources': [],
        'career_paths': [],
        'visualization': {},
        'actionable_guidance': [],
        'raw_text': raw_text or None,
        'error': error
    }

    if not isinstance(parsed, dict):
        return payload

    if isinstance(parsed.get('summary'), str):
        payload['summary'] = parsed['summary']

    learning_resources = parsed.get('learning_resources')
    if isinstance(learning_resources, list):
        payload['learning_resources'] = [item for item in learning_resources if isinstance(item, dict)]

    career_paths = parsed.get('career_paths')
    if isinstance(career_paths, list):
        payload['career_paths'] = [item for item in career_paths if isinstance(item, dict)]

    visualization = parsed.get('visualization')
    if isinstance(visualization, dict):
        payload['visualization'] = visualization

    actionable_guidance = parsed.get('actionable_guidance')
    if isinstance(actionable_guidance, list):
        payload['actionable_guidance'] = [item for item in actionable_guidance if isinstance(item, str)]

    return payload


def _invoke_gemini(prompt: str) -> Dict[str, Any]:
    try:
        result = generate_learning_resources(prompt)
        raw_text = result.get('raw_text') if isinstance(result, dict) else ''
        parsed = _extract_json_payload(raw_text)
        return _normalize_ai_payload(parsed, raw_text)
    except RuntimeError as exc:
        return _normalize_ai_payload(None, '', str(exc))
    except Exception as exc:
        message = str(exc)
        raw_text = ''
        if isinstance(exc, KeyError):
            raw_text = ''
        return _normalize_ai_payload(None, raw_text, message)


def _compose_learning_prompt(user: User, learning_style: LearningStyle, skill_profile: SkillProfile | None, interests: Interest | None) -> str:
    dominant = learning_style.dominant_style or 'Not specified'
    secondary = learning_style.secondary_style.split(',') if learning_style.secondary_style else []
    skills_data = skill_profile.get_skills() if skill_profile else {}
    interests_data = interests.get_interests() if interests else {}
    major = user.major or user.field_of_study or 'Not specified'
    profile_summary = {
        'major': major,
        'learning_style': dominant,
        'secondary_styles': secondary,
        'skills_profile': skills_data,
        'interests_profile': interests_data
    }
    serialized = json.dumps(profile_summary, ensure_ascii=False)
    lang = (getattr(user, 'language', None) or 'en').lower()
    requested_lang_name = 'Arabic' if lang == 'ar' else 'English'
    template = dedent(
        """
        You are an educational consultant in Saudi Arabia. Suggest reliable digital and in-person learning resources within the Kingdom of Saudi Arabia. Use the following student data in JSON format: {profile}
        Analyze the data and provide the response in JSON format only, without any other text, following the structure:
        {{
          "summary": "string",
          "major_specific": [
            {{
              "title": "string",
              "description": "string",
              "url": "valid_https_url",
              "provider": "string",
              "format": "string",
              "rationale": "string"
            }}
          ],
          "skills_interests": [
            {{
              "title": "string",
              "description": "string",
              "url": "valid_https_url",
              "provider": "string",
              "linked_skill_or_interest": "string",
              "rationale": "string"
            }}
          ],
          "actionable_guidance": ["string", ...]
        }}
        All links must be HTTPS and point to trusted Saudi entities, official initiatives, Saudi universities, or trusted Saudi platforms.
        IMPORTANT: Provide all responses and content in {requested_lang} only.
        """
    ).strip()
    return template.format(profile=serialized, requested_lang=requested_lang_name)


def _compose_study_prompt(user: User, learning_style: LearningStyle | None, skill_profile: SkillProfile | None, interests: Interest | None) -> str:
    learning_summary = {
        'dominant_style': learning_style.dominant_style if learning_style else None,
        'secondary_styles': learning_style.secondary_style.split(',') if learning_style and learning_style.secondary_style else [],
        'scores': learning_style.to_dict().get('scores') if learning_style else {}
    }
    skills_data = skill_profile.get_skills() if skill_profile else {}
    interests_data = interests.get_interests() if interests else {}
    profile = {
        'student': {
            'full_name': user.full_name,
            'major': user.major or user.field_of_study or 'Not specified',
            'education_level': user.education_level,
            'learning_style': learning_summary,
            'skills_profile': skills_data,
            'interests_profile': interests_data
        },
        'constraints': {
            'region': 'Saudi Arabia',
            'language': ['Arabic', 'English'],
            'preferred_formats': ['online course', 'microlearning', 'bootcamp', 'official program'],
            'max_results_per_section': 6
        }
    }
    serialized = json.dumps(profile, ensure_ascii=False)
    lang = (getattr(user, 'language', None) or 'en').lower()
    requested_lang_name = 'Arabic' if lang == 'ar' else 'English'
    template = dedent(
        """
        You are an educational and career researcher in a Saudi platform. Analyze the following student data in JSON format: {profile}
        Provide the response in JSON format only, without any additional comments, following the strict structure:
        {{
          "summary": "string",
          "learning_resources": [
            {{
              "title": "string",
              "description": "string",
              "url": "valid_https_url",
              "provider": "string",
              "format": "one_of:[online course, workshop, bootcamp, MOOC, book, podcast, mentorship]",
              "duration": "string",
              "level": "one_of:[beginner, intermediate, advanced]",
              "alignment": {{
                "major": "string",
                "learning_style": "string",
                "skills": ["string", ...],
                "interests": ["string", ...]
              }},
              "rationale": "string"
            }}
          ],
          "career_paths": [
            {{
              "title": "string",
              "overview": "string",
              "skills_match": ["string", ...],
              "growth_outlook": "string",
              "job_market_sa": "string",
              "median_salary_sa": "string",
              "recommended_steps": ["string", ...],
              "relevance_score": "integer 0-100"
            }}
          ],
          "visualization": {{
            "learning_style_match": {{ "visual": "number", "aural": "number", "read/write": "number", "kinesthetic": "number" }},
            "skills_focus": [
              {{ "skill": "string", "score": "number" }}
            ],
            "interest_clusters": [
              {{ "interest": "string", "weight": "number" }}
            ]
          }},
          "actionable_guidance": ["string", ...]
        }}

        Requirements:
        - Each link must be HTTPS and certified (Saudi universities, government platforms, development funds, accredited training platforms).
        - Clearly link each educational resource to the skills, interests, or learning style mentioned in the "alignment" field.
        - Sort "career_paths" results in descending order based on relevance to the major and skills, and provide relevance scores in "relevance_score".
        - Mention Saudi job market data in "job_market_sa" with reference to a reliable source (e.g., Human Resources Observatory).
        - Adhere to the above structure and do not add additional fields.
        - IMPORTANT: Provide all responses and content in {requested_lang} only.
        """
    ).strip()
    return template.format(profile=serialized, requested_lang=requested_lang_name)


def _generate_learning_recommendations(user: User, learning_style: LearningStyle, skill_profile: SkillProfile | None, interests: Interest | None) -> Dict[str, Any]:
    prompt = _compose_learning_prompt(user, learning_style, skill_profile, interests)
    return _invoke_gemini(prompt)


def _generate_study_recommendations(user: User, learning_style: LearningStyle | None, skill_profile: SkillProfile | None, interests: Interest | None) -> Dict[str, Any]:
    prompt = _compose_study_prompt(user, learning_style, skill_profile, interests)
    return _invoke_gemini(prompt)


@learning_bp.route('/quiz-questions', methods=['GET'])
@login_required
def get_quiz_questions():
    """Return the curated VARK question set."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        return jsonify({
            'success': True,
            'questions': assessor.questions,
            'metadata': {
                'total_questions': len(assessor.questions),
                'style_keys': sorted(STYLE_KEYS)
            },
            'attempt_status': get_attempt_status(user.id, 'learning_style')
        }), 200
    except Exception as exc:
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@learning_bp.route('/submit-quiz', methods=['POST'])
@login_required
def submit_learning_quiz():
    """Store quiz responses, calculate the learning style, and persist results."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        try:
            attempt_status = ensure_within_limits(user.id, 'learning_style')
        except AssessmentLimitExceeded as exc:
            return jsonify({
                'error': 'Assessment attempt limit reached.',
                'status': exc.status
            }), 429

        data = request.get_json()
        responses = data.get('responses', {})

        if not responses:
            return jsonify({'error': 'No quiz responses submitted.'}), 400

        for question_id, selected_style in responses.items():
            quiz_response = QuizResponse(
                user_id=user.id,
                quiz_type='learning_style',
                question_id=str(question_id),
                response=_normalize_style(selected_style)
            )
            db.session.add(quiz_response)

        scores, dominant_style, secondary_styles = assessor.assess_learning_style(responses)

        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        if not learning_style:
            learning_style = LearningStyle(user_id=user.id)

        learning_style.visual_score = scores.get('visual', 0)
        learning_style.auditory_score = scores.get('aural', 0)
        learning_style.reading_writing_score = scores.get('read/write', 0)
        learning_style.kinesthetic_score = scores.get('kinesthetic', 0)
        learning_style.dominant_style = dominant_style
        learning_style.secondary_style = ','.join(secondary_styles) if secondary_styles else None
        learning_style.assessment_date = datetime.utcnow()

        db.session.add(learning_style)
        record_attempt(user.id, 'learning_style')
        db.session.commit()

        study_tips = assessor.generate_study_tips(dominant_style)
        learning_plan = assessor.generate_learning_plan(dominant_style)
        skill_profile = SkillProfile.query.filter_by(user_id=user.id).first()
        interests = Interest.query.filter_by(user_id=user.id).first()
        ai_recommendations = _generate_learning_recommendations(user, learning_style, skill_profile, interests)

        normalized_scores = {
            'visual': scores.get('visual', 0),
            'aural': scores.get('aural', 0),
            'read/write': scores.get('read/write', 0),
            'kinesthetic': scores.get('kinesthetic', 0)
        }

        return jsonify({
            'success': True,
            'message': 'Learning style assessment completed successfully.',
            'results': {
                'scores': normalized_scores,
                'dominant_style': dominant_style,
                'secondary_styles': secondary_styles,
                'study_tips': study_tips,
                'learning_plan': learning_plan,
                'ai_recommendations': ai_recommendations
            },
            'attempt_status': get_attempt_status(user.id, 'learning_style')
        }), 200

    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@learning_bp.route('/results', methods=['GET'])
@login_required
def get_learning_results():
    """Fetch stored learning style results - NO AUTO REFRESH"""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()

        if not learning_style:
            return jsonify({'error': 'Learning style assessment has not been completed yet.'}), 404

        scores = {
            'visual': learning_style.visual_score,
            'aural': learning_style.auditory_score,
            'read/write': learning_style.reading_writing_score,
            'kinesthetic': learning_style.kinesthetic_score
        }

        secondary_styles = learning_style.secondary_style.split(',') if learning_style.secondary_style else []
        study_tips = assessor.generate_study_tips(learning_style.dominant_style)
        learning_plan = assessor.generate_learning_plan(learning_style.dominant_style)

        # Check if we have cached AI recommendations (safe check for database compatibility)
        cached_recommendations = getattr(learning_style, 'cached_recommendations', None)
        if cached_recommendations:
            try:
                ai_recommendations = json.loads(cached_recommendations)
            except:
                ai_recommendations = None
        else:
            ai_recommendations = None

        # Only generate new recommendations if not cached
        if not ai_recommendations:
            skill_profile = SkillProfile.query.filter_by(user_id=user.id).first()
            interests = Interest.query.filter_by(user_id=user.id).first()
            ai_recommendations = _generate_learning_recommendations(user, learning_style, skill_profile, interests)

            # Cache the recommendations (safe update)
            try:
                learning_style.cached_recommendations = json.dumps(ai_recommendations)
                learning_style.last_updated = datetime.utcnow()
                db.session.commit()
            except Exception as e:
                # If caching fails, just continue without caching
                print(f"Warning: Could not cache recommendations: {e}")
                db.session.rollback()

        # Get attempt status
        attempt_status = get_attempt_status(user.id, 'learning_style')

        return jsonify({
            'success': True,
            'learning_style': learning_style.to_dict(),
            'scores': scores,
            'dominant_style': learning_style.dominant_style,
            'secondary_styles': secondary_styles,
            'study_tips': study_tips,
            'learning_plan': learning_plan,
            'ai_recommendations': ai_recommendations,
            'last_assessment_date': learning_style.assessment_date.isoformat() if learning_style.assessment_date else None,
            'last_updated': learning_style.last_updated.isoformat() if learning_style.last_updated else None,
            'can_retake': attempt_status.get('can_attempt', False),
            'attempts_remaining': attempt_status.get('remaining_attempts', 0),
            'attempt_status': attempt_status
        }), 200

    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@learning_bp.route('/attempt-status', methods=['GET'])
@login_required
def get_learning_attempt_status():
    """Provide the current attempt status for the learning style assessment."""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        status = get_attempt_status(user.id, 'learning_style')
        return jsonify({'success': True, 'status': status}), 200
    except Exception as exc:
        return jsonify({'error': f'Failed to load attempt status: {str(exc)}'}), 500


@learning_bp.route('/retake', methods=['POST'])
@login_required
def retake_learning_assessment():
    """Clear cached results and allow retaking the assessment"""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        # Check if retake is allowed
        attempt_status = get_attempt_status(user.id, 'learning_style')
        if not attempt_status.get('can_attempt', False):
            return jsonify({
                'error': 'Cannot retake assessment',
                'reason': 'Limit reached or not enough time since last attempt'
            }), 429

        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()

        # Clear cached recommendations (safe update)
        if learning_style:
            try:
                learning_style.cached_recommendations = None
                learning_style.last_updated = datetime.utcnow()
                db.session.commit()
            except Exception as e:
                # If updating cache fails, just rollback and continue
                print(f"Warning: Could not clear cache: {e}")
                db.session.rollback()

        return jsonify({
            'success': True,
            'message': 'You can now retake the assessment',
            'attempt_status': attempt_status
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error resetting assessment: {str(e)}'}), 500


@learning_bp.route('/study-recommendations', methods=['GET'])
@login_required
def get_study_recommendations():
    """Get saved study recommendations or generate new ones"""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        # Import StudyRecommendation model
        from models import StudyRecommendation
        
        # Check if we have saved recommendations
        saved_rec = StudyRecommendation.query.filter_by(user_id=user.id).first()
        
        if saved_rec:
            # Return saved recommendations
            return jsonify({
                'success': True,
                'recommendations': saved_rec.get_recommendation(),
                'cached': True,
                'last_updated': saved_rec.updated_at.isoformat() if saved_rec.updated_at else None
            }), 200
        
        # No saved recommendations, generate new ones
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        skill_profile = SkillProfile.query.filter_by(user_id=user.id).first()
        interests = Interest.query.filter_by(user_id=user.id).first()
        
        recommendations = _generate_study_recommendations(user, learning_style, skill_profile, interests)
        
        # Save recommendations to database
        new_rec = StudyRecommendation(user_id=user.id)
        new_rec.set_recommendation(recommendations)
        db.session.add(new_rec)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'recommendations': recommendations,
            'cached': False
        }), 200
    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500


@learning_bp.route('/study-recommendations/regenerate', methods=['POST'])
@login_required
def regenerate_study_recommendations():
    """Force regenerate study recommendations"""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        from models import StudyRecommendation
        
        # Generate new recommendations
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        skill_profile = SkillProfile.query.filter_by(user_id=user.id).first()
        interests = Interest.query.filter_by(user_id=user.id).first()
        
        recommendations = _generate_study_recommendations(user, learning_style, skill_profile, interests)
        
        # Update or create recommendations
        saved_rec = StudyRecommendation.query.filter_by(user_id=user.id).first()
        if saved_rec:
            saved_rec.set_recommendation(recommendations)
            saved_rec.updated_at = datetime.utcnow()
        else:
            saved_rec = StudyRecommendation(user_id=user.id)
            saved_rec.set_recommendation(recommendations)
            db.session.add(saved_rec)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'recommendations': recommendations,
            'message': 'Recommendations regenerated successfully'
        }), 200
    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(exc)}'}), 500
