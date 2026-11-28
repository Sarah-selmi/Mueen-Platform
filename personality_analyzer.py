from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User, PersonalityTraits, QuizResponse
from datetime import datetime
from assessment_limits import (
    ensure_within_limits,
    record_attempt,
    AssessmentLimitExceeded,
    get_attempt_status
)

# Try importing Gemini
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    print("Warning: google-generativeai library not available. Using basic analysis instead.")

personality_bp = Blueprint('personality', __name__)

class PersonalityAnalyzer:
    """Big Five Personality Analyzer"""

    def __init__(self):
        self.questions = self._load_questions()

    def _load_questions(self):
        """Load personality assessment questions"""
        return [
            {
                'id': 1,
                'question': 'I feel comfortable meeting new people',
                'trait': 'extraversion',
                'reverse': False
            },
            {
                'id': 2,
                'question': 'I tend to focus on small details',
                'trait': 'conscientiousness',
                'reverse': False
            },
            {
                'id': 3,
                'question': 'I easily feel anxious in new situations',
                'trait': 'neuroticism',
                'reverse': False
            },
            {
                'id': 4,
                'question': 'I enjoy helping and supporting others',
                'trait': 'agreeableness',
                'reverse': False
            },
            {
                'id': 5,
                'question': 'I like exploring new ideas and concepts',
                'trait': 'openness',
                'reverse': False
            },
            {
                'id': 6,
                'question': 'I prefer working alone rather than in groups',
                'trait': 'extraversion',
                'reverse': True
            },
            {
                'id': 7,
                'question': 'I tend to neglect boring tasks',
                'trait': 'conscientiousness',
                'reverse': True
            },
            {
                'id': 8,
                'question': 'I stay calm in stressful situations',
                'trait': 'neuroticism',
                'reverse': True
            },
            {
                'id': 9,
                'question': 'I often argue with others about their opinions',
                'trait': 'agreeableness',
                'reverse': True
            },
            {
                'id': 10,
                'question': 'I prefer sticking to familiar routines and habits',
                'trait': 'openness',
                'reverse': True
            }
        ]

    def analyze_personality_basic(self, responses):
        """Basic personality analysis without AI"""
        scores = {
            'openness': 50,
            'conscientiousness': 50,
            'extraversion': 50,
            'agreeableness': 50,
            'neuroticism': 50
        }

        # Simple scoring based on responses
        for question_id, value in responses.items():
            question = next((q for q in self.questions if str(q['id']) == str(question_id)), None)
            if question:
                trait = question['trait']
                reverse = question.get('reverse', False)
                numeric_value = int(value)

                # Reverse the score if the question is reversed
                if reverse:
                    numeric_value = 6 - numeric_value

                # Add to the trait score
                scores[trait] += (numeric_value - 3) * 5

        # Ensure values are between 0 and 100
        for trait in scores:
            scores[trait] = max(0, min(100, scores[trait]))

        return scores

    def analyze_with_gemini(self, responses):
        """Personality analysis using Gemini AI"""
        if not GEMINI_AVAILABLE:
            return self.analyze_personality_basic(responses)

        try:
            import os
            api_key = os.environ.get('GEMINI_API_KEY')
            if not api_key:
                return self.analyze_personality_basic(responses)

            genai.configure(api_key=api_key)
            model = genai.GenerativeModel('gemini-pro')

            # Prepare text for analysis
            responses_text = []
            for question_id, response_value in responses.items():
                question = next((q for q in self.questions if q['id'] == question_id), None)
                if question:
                    responses_text.append(f"Question: {question['question']}")
                    responses_text.append(f"Answer: {response_value} (from 1 to 5)")
                    responses_text.append("")

            prompt = f"""
            Based on the following responses to the personality assessment questions, evaluate personality according to the Big Five model:

            Responses:
            {chr(10).join(responses_text)}

            Provide a score from 0 to 100 for each of the five traits:
            1. Openness: openness to new experiences
            2. Conscientiousness: organization and commitment
            3. Extraversion: sociability and activity
            4. Agreeableness: cooperation and trust
            5. Neuroticism: emotional stability

            Provide the result in JSON format only, for example:
            {{
                "openness": 75,
                "conscientiousness": 82,
                "extraversion": 65,
                "agreeableness": 78,
                "neuroticism": 30
            }}
            """

            response = model.generate_content(prompt)
            response_text = response.text.strip()

            # Extract JSON
            start = response_text.find('{')
            end = response_text.rfind('}') + 1
            if start != -1 and end > start:
                import json
                json_text = response_text[start:end]
                result = json.loads(json_text)
                return result

        except Exception as e:
            print(f"Error analyzing personality with Gemini: {e}")

        return self.analyze_personality_basic(responses)

# Create analyzer instance
analyzer = PersonalityAnalyzer()

@personality_bp.route('/questions', methods=['GET'])
@login_required
def get_personality_questions():
    """Get personality assessment questions"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        return jsonify({
            'success': True,
            'questions': analyzer.questions,
            'likert_scale': {
                '1': 'Strongly disagree',
                '2': 'Disagree',
                '3': 'Neutral',
                '4': 'Agree',
                '5': 'Strongly agree'
            },
            'attempt_status': get_attempt_status(user.id, 'personality')
        }), 200
    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@personality_bp.route('/submit', methods=['POST'])
@login_required
def submit_personality_assessment():
    """Submit personality assessment and save results"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        try:
            ensure_within_limits(user.id, 'personality')
        except AssessmentLimitExceeded as exc:
            return jsonify({
                'error': 'Assessment attempt limit reached.',
                'status': exc.status
            }), 429

        data = request.get_json()
        responses = data.get('responses', {})

        if not responses:
            return jsonify({'error': 'No responses submitted.'}), 400

        # Save responses
        for question_id, response_value in responses.items():
            quiz_response = QuizResponse(
                user_id=user.id,
                quiz_type='personality',
                question_id=question_id,
                response=str(response_value)
            )
            db.session.add(quiz_response)

        # Analyze personality
        personality_scores = analyzer.analyze_with_gemini(responses)

        # Save results
        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        if not personality:
            personality = PersonalityTraits(user_id=user.id)

        personality.openness = personality_scores.get('openness', 50)
        personality.conscientiousness = personality_scores.get('conscientiousness', 50)
        personality.extraversion = personality_scores.get('extraversion', 50)
        personality.agreeableness = personality_scores.get('agreeableness', 50)
        personality.neuroticism = personality_scores.get('neuroticism', 50)
        personality.assessment_date = datetime.utcnow()

        db.session.add(personality)
        record_attempt(user.id, 'personality')
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Personality assessment saved successfully.',
            'personality_scores': personality_scores,
            'trait_names': {
                'openness': 'Openness to Experience',
                'conscientiousness': 'Conscientiousness',
                'extraversion': 'Extraversion',
                'agreeableness': 'Agreeableness',
                'neuroticism': 'Emotional Stability'
            },
            'attempt_status': get_attempt_status(user.id, 'personality')
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@personality_bp.route('/attempt-status', methods=['GET'])
@login_required
def get_personality_attempt_status():
    """Get personality assessment attempt status"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()
        status = get_attempt_status(user.id, 'personality')
        return jsonify({
            'success': True,
            'status': status
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@personality_bp.route('/results', methods=['GET'])
@login_required
def get_personality_results():
    """Get saved personality assessment results"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()
        
        # Fetch saved results
        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        
        if not personality:
            return jsonify({'error': 'No results found'}), 404
        
        # Prepare data
        personality_scores = {
            'openness': personality.openness,
            'conscientiousness': personality.conscientiousness,
            'extraversion': personality.extraversion,
            'agreeableness': personality.agreeableness,
            'neuroticism': personality.neuroticism
        }
        
        return jsonify({
            'success': True,
            'personality_scores': personality_scores,
            'trait_names': {
                'openness': 'Openness to Experience',
                'conscientiousness': 'Conscientiousness',
                'extraversion': 'Extraversion',
                'agreeableness': 'Agreeableness',
                'neuroticism': 'Emotional Stability'
            },
            'attempt_status': get_attempt_status(user.id, 'personality'),
            'assessment_date': personality.assessment_date.isoformat() if personality.assessment_date else None
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500
