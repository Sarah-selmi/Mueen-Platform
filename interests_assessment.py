from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User, Interest, QuizResponse
from datetime import datetime

from data_loader import load_interests_questions, DataLoaderError
from assessment_limits import (
    ensure_within_limits,
    record_attempt,
    AssessmentLimitExceeded,
    get_attempt_status
)

interests_bp = Blueprint('interests', __name__)


def _normalize_category(code: str) -> str:
    return (code or '').strip().lower()


class InterestsAssessmentService:
    """Interests assessment service (RIASEC) backed by curated CSV data."""

    def __init__(self):
        try:
            self.dataset = load_interests_questions()
        except DataLoaderError as exc:
            raise RuntimeError(str(exc)) from exc

        if not self.dataset:
            raise RuntimeError('Interests dataset is empty. Please review the CSV source.')

        self.questions = self._build_questions()
        self.categories = self._build_categories()
        self.question_map = {str(item['id']): item for item in self.questions}

    def _build_questions(self):
        questions = []
        for row in self.dataset:
            category = _normalize_category(row.get('category'))
            question_id = row.get('question_id') or f'RIASEC_{len(questions) + 1}'
            question_en = (row.get('question_en') or '').strip()
            question_ar = (row.get('question_ar') or '').strip()

            questions.append({
                'id': question_id,
                'category': category,
                'question': question_en or question_ar,
                'question_ar': question_ar,
                'type': 'likert',
                'metadata': {
                    'dimension': row.get('dimension_en'),
                    'core_theme': row.get('core_theme_en'),
                    'saudi_context_note': row.get('saudi_context_note')
                }
            })

        return questions

    def _build_categories(self):
        categories = {}
        for row in self.dataset:
            category = _normalize_category(row.get('category'))
            entry = categories.setdefault(category, {
                'name': category.title(),
                'description': None,
                'careers': [],
                'example_dimensions': set(),
                'core_themes': set(),
                'saudi_context_notes': []
            })

            dimension = (row.get('dimension_en') or '').strip()
            core_theme = (row.get('core_theme_en') or '').strip()
            context_note = (row.get('saudi_context_note') or '').strip()

            if dimension:
                entry['example_dimensions'].add(dimension)
            if core_theme:
                entry['core_themes'].add(core_theme)
            if context_note:
                entry['saudi_context_notes'].append(context_note)

        # enrich with canonical descriptions and sample careers
        canonical_info = {
            'realistic': ('Realistic', 'Prefers practical, hands-on work and tangible results.',
                          ['Mechanical Engineer', 'Technician', 'Construction Supervisor', 'Field Engineer']),
            'investigative': ('Investigative', 'Enjoys research, analysis, and solving complex problems.',
                              ['Scientist', 'Research Analyst', 'Data Scientist', 'University Researcher']),
            'artistic': ('Artistic', 'Prefers creative expression and working without rigid rules.',
                        ['Graphic Designer', 'Content Creator', 'Writer', 'Musician']),
            'social': ('Social', 'Enjoys helping people, teaching, and collaborative environments.',
                      ['Teacher', 'Counselor', 'Healthcare Professional', 'Community Organizer']),
            'enterprising': ('Enterprising', 'Prefers leadership roles, entrepreneurship, and persuasive tasks.',
                             ['Entrepreneur', 'Marketing Manager', 'Sales Lead', 'Project Director']),
            'conventional': ('Conventional', 'Enjoys structured tasks, organization, and working with data.',
                             ['Accountant', 'Compliance Officer', 'Office Administrator', 'Data Specialist'])
        }

        for code, entry in categories.items():
            name, description, careers = canonical_info.get(code, (code.title(), None, []))
            entry['name'] = name
            entry['description'] = description
            entry['careers'] = careers
            entry['example_dimensions'] = sorted(entry['example_dimensions'])
            entry['core_themes'] = sorted(entry['core_themes'])
            entry['saudi_context_notes'] = entry['saudi_context_notes'][:3]

        return categories

    def score_responses(self, responses):
        """Calculate RIASEC scores from Likert responses."""
        totals = {category: 0 for category in self.categories.keys()}
        counts = {category: 0 for category in self.categories.keys()}

        for question_id, value in responses.items():
            question = self.question_map.get(str(question_id))
            if question:
                category = question['category']
                try:
                    numeric_value = int(value)
                except (TypeError, ValueError):
                    continue

                totals[category] += numeric_value
                counts[category] += 1

        # حساب النسب المئوية
        scores = {}
        for category, total in totals.items():
            count = counts[category]
            if count > 0:
                scores[category] = round((total / (count * 5)) * 100, 2)
            else:
                scores[category] = 0.0

        # تحديد الاهتمامات المهيمنة
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        top_interests = [category for category, score in sorted_scores[:3]]

        return {
            'scores': scores,
            'top_interests': top_interests,
            'sorted_scores': sorted_scores
        }

    def analyze_free_text(self, text):
        """Extract indicative interest themes from a free-text description."""
        if not text or not text.strip():
            return {
                'technical': [],
                'creative': [],
                'social': [],
                'analytical': [],
                'confidence_score': 0.0
            }

        keywords = {
            'technical': ['برمجة', 'كمبيوتر', 'تقنية', 'هندسة', 'علوم', 'رياضيات', 'ذكاء اصطناعي', 'برمجيات',
                          'programming', 'engineering', 'coding', 'technology', 'robotics', 'ai', 'software'],
            'creative': ['فن', 'رسم', 'موسيقى', 'كتابة', 'تصميم', 'إبداع', 'شعر', 'قصة', 'تمثيل',
                         'art', 'design', 'music', 'writing', 'creative', 'storytelling', 'fashion'],
            'social': ['مساعدة', 'تعليم', 'خدمة', 'مجتمع', 'أشخاص', 'اجتماعي', 'تطوع', 'تعليم',
                       'help', 'teach', 'community', 'people', 'volunteer', 'counsel', 'coach'],
            'analytical': ['تحليل', 'بحث', 'دراسة', 'إحصاء', 'اقتصاد', 'تخطيط', 'استراتيجية', 'علم',
                           'analysis', 'research', 'data', 'statistics', 'economics', 'strategy', 'science']
        }

        text_lower = text.lower()
        results = {}

        for category, words in keywords.items():
            matches = [word for word in words if word in text_lower]
            results[category] = matches[:5]  # أول 5 تطابقات

        total_keywords = sum(len(words) for words in keywords.values())
        matched_keywords = sum(len(matches) for matches in results.values())
        confidence_score = min(1.0, matched_keywords / max(1, len(text.split()) / 10))  # تقدير بسيط

        results['confidence_score'] = round(confidence_score * 100, 2)

        return results

    def generate_career_suggestions(self, top_interests):
        """Provide sample careers for the highest-ranked RIASEC codes."""
        suggestions = {
            'realistic': [
                'Mechanical Engineer',
                'Electrical Technician',
                'Field Operations Specialist',
                'Construction Supervisor'
            ],
            'investigative': [
                'Scientific Researcher',
                'University Lecturer',
                'Data Analyst',
                'Medical Research Specialist'
            ],
            'artistic': [
                'Visual Artist',
                'Graphic Designer',
                'Author or Poet',
                'Performer or Musician'
            ],
            'social': [
                'Teacher or Instructor',
                'Guidance Counselor',
                'Social Worker',
                'Community Trainer'
            ],
            'enterprising': [
                'Project Manager',
                'Entrepreneur',
                'Business Development Lead',
                'Public Affairs Manager'
            ],
            'conventional': [
                'Accountant',
                'Banking Specialist',
                'Records Officer',
                'Compliance Coordinator'
            ],
            'technical': [
                'Software Developer',
                'Systems Administrator',
                'IT Support Specialist',
                'Network Engineer'
            ],
            'creative': [
                'Creative Director',
                'UX/UI Designer',
                'Content Creator',
                'Marketing Specialist'
            ],
            'analytical': [
                'Business Analyst',
                'Financial Analyst',
                'Research Scientist',
                'Data Scientist'
            ]
        }

        career_suggestions = []
        
        # If top_interests is empty or None, provide general suggestions
        if not top_interests:
            career_suggestions = list(suggestions.get('investigative', [])[:2]) + \
                                list(suggestions.get('social', [])[:2])
        else:
            for interest in top_interests:
                # Normalize interest name for matching
                interest_normalized = str(interest).lower().strip()
                if interest_normalized in suggestions:
                    career_suggestions.extend(suggestions[interest_normalized][:3])

        return sorted(set(career_suggestions)) if career_suggestions else \
               ['Career Counselor', 'Human Resources Specialist', 'Education Coordinator', 'Project Coordinator']

# Instantiate service
interests_service = InterestsAssessmentService()

@interests_bp.route('/questions', methods=['GET'])
@login_required
def get_interests_questions():
    """Get interests assessment questions"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        return jsonify({
            'success': True,
            'questions': interests_service.questions,
            'categories': interests_service.categories,
            'likert_scale': {
                '1': 'Strongly disagree',
                '2': 'Disagree',
                '3': 'Neutral',
                '4': 'Agree',
                '5': 'Strongly agree'
            },
            'attempt_status': get_attempt_status(user.id, 'interests')
        }), 200
    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@interests_bp.route('/submit', methods=['POST'])
@login_required
def submit_interests_assessment():
    """Submit interests assessment and save results."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        try:
            ensure_within_limits(user.id, 'interests')
        except AssessmentLimitExceeded as exc:
            return jsonify({
                'error': 'Assessment attempt limit reached.',
                'status': exc.status
            }), 429

        data = request.get_json()
        responses = data.get('responses', {})
        free_text = data.get('interests_text', '').strip()

        interest_profile = {}

        if responses:
            assessment_results = interests_service.score_responses(responses)
            interest_profile.update({
                'mode': 'structured',
                'scores': assessment_results['scores'],
                'top_interests': assessment_results['top_interests'],
                'responses': responses
            })
        elif free_text:
            text_analysis = interests_service.analyze_free_text(free_text)
            interest_profile.update({
                'mode': 'free_text',
                'parsed_interests': text_analysis,
                'original_text': free_text
            })
        else:
            return jsonify({'error': 'Please submit questionnaire responses or describe your interests.'}), 400

        # For free_text mode, generate career suggestions from parsed interests
        if interest_profile.get('mode') == 'free_text':
            # Extract categories with matches for career suggestions
            parsed_interests = interest_profile.get('parsed_interests', {})
            top_interests = [cat for cat, items in parsed_interests.items() 
                           if isinstance(items, list) and len(items) > 0][:3]
        else:
            top_interests = interest_profile.get('top_interests', [])
        
        career_suggestions = interests_service.generate_career_suggestions(top_interests)
        interest_profile['career_suggestions'] = career_suggestions

        if responses:
            for question_id, response_value in responses.items():
                quiz_response = QuizResponse(
                    user_id=user.id,
                    quiz_type='interests',
                    question_id=question_id,
                    response=str(response_value)
                )
                db.session.add(quiz_response)

        interests = Interest.query.filter_by(user_id=user.id).first()
        if not interests:
            interests = Interest(user_id=user.id)

        interests.set_interests(interest_profile)
        db.session.add(interests)
        record_attempt(user.id, 'interests')
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Interests assessment saved successfully.',
            'interest_profile': interest_profile,
            'attempt_status': get_attempt_status(user.id, 'interests')
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@interests_bp.route('/attempt-status', methods=['GET'])
@login_required
def get_interests_attempt_status():
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()
        status = get_attempt_status(user.id, 'interests')
        return jsonify({
            'success': True,
            'status': status
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@interests_bp.route('/retake', methods=['POST'])
@login_required
def retake_interests_assessment():
    """Clear cached results and allow retaking the assessment"""
    if not isinstance(current_user._get_current_object(), User):
        return jsonify({'error': 'Unauthorized access.'}), 403

    user = current_user._get_current_object()

    try:
        # Check if retake is allowed
        attempt_status = get_attempt_status(user.id, 'interests')
        if not attempt_status.get('can_attempt', False):
            return jsonify({
                'error': 'Cannot retake assessment',
                'reason': 'Limit reached or not enough time since last attempt'
            }), 429

        return jsonify({
            'success': True,
            'message': 'You can now retake the assessment',
            'attempt_status': attempt_status
        }), 200

    except Exception as e:
        return jsonify({'error': f'Error resetting assessment: {str(e)}'}), 500


@interests_bp.route('/results', methods=['GET'])
@login_required
def get_interests_results():
    """Fetch the most recent interests assessment results."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        interests = Interest.query.filter_by(user_id=user.id).first()

        if not interests:
            return jsonify({'error': 'No interests assessment found yet.'}), 404

        results = interests.get_interests()

        return jsonify({
            'success': True,
            'interest_profile': results
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500