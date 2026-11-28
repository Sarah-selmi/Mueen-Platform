"""
Major Selection System for New Students
Helps students choose their major based on GPA, skills, interests, and university requirements
"""
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User
from services.gemini_service import generate_learning_resources
import json
from textwrap import dedent

major_selection_bp = Blueprint('major_selection', __name__)


def _compose_major_selection_prompt(student_data: dict) -> str:
    """
    Compose prompt for Gemini to suggest suitable majors based on student data
    """
    serialized = json.dumps(student_data, ensure_ascii=False)
    template = dedent(
        """
        You are an academic advisor for Saudi universities. Analyze the following student data and suggest suitable majors.
        
        Student Data: {profile}
        
        Based on Saudi university admission requirements, provide your response in JSON format ONLY:
        {{
          "recommended_majors": [
            {{
              "major_name_en": "string",
              "major_name_ar": "string",
              "match_percentage": "number 0-100",
              "reasoning": "string explaining why this major suits the student",
              "required_gpa": "string",
              "required_qudurat": "string (if applicable)",
              "required_tahsili": "string (if applicable)",
              "suitable_universities": [
                {{
                  "university_name": "string",
                  "admission_requirements": "string",
                  "location": "string"
                }}
              ],
              "career_prospects": "string",
              "skills_alignment": ["string", ...]
            }}
          ],
          "analysis_summary": "string providing overall analysis",
          "additional_recommendations": ["string", ...]
        }}
        
        Requirements:
        - Suggest 3-5 majors ranked by suitability
        - Consider GPA, Qudurat, Tahsili scores against actual Saudi university requirements
        - Match student skills and interests with major requirements
        - Only suggest majors that the student qualifies for based on their scores
        - Provide specific Saudi universities that accept these scores
        - IMPORTANT: Provide all responses in English only
        - Be strict and accurate with admission requirements
        """
    ).strip()
    return template.format(profile=serialized)


@major_selection_bp.route('/assess', methods=['POST'])
@login_required
def assess_major_suitability():
    """
    Assess suitable majors for a student based on their academic performance and preferences
    """
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403
        
        user = current_user._get_current_object()
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['gpa', 'education_level']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        # Build student profile
        student_data = {
            'full_name': user.full_name,
            'education_level': data.get('education_level'),
            'gpa': data.get('gpa'),
            'gpa_scale': data.get('gpa_scale', '5.0'),
            'qudurat_score': data.get('qudurat_score'),
            'tahsili_score': data.get('tahsili_score'),
            'education_track': data.get('education_track'),
            'preferred_fields': data.get('preferred_fields', []),
            'skills': data.get('skills', []),
            'interests': data.get('interests', []),
            'career_goals': data.get('career_goals', ''),
            'location_preference': data.get('location_preference', [])
        }
        
        # Generate recommendations using Gemini
        prompt = _compose_major_selection_prompt(student_data)
        result = generate_learning_resources(prompt)
        
        # Extract JSON from response
        raw_text = result.get('raw_text', '')
        start = raw_text.find('{')
        end = raw_text.rfind('}')
        
        if start == -1 or end == -1:
            return jsonify({
                'error': 'Failed to generate recommendations',
                'raw_response': raw_text
            }), 500
        
        try:
            recommendations = json.loads(raw_text[start:end + 1])
        except json.JSONDecodeError:
            return jsonify({
                'error': 'Failed to parse recommendations',
                'raw_response': raw_text
            }), 500
        
        return jsonify({
            'success': True,
            'recommendations': recommendations,
            'student_data': student_data
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@major_selection_bp.route('/save-major', methods=['POST'])
@login_required
def save_selected_major():
    """
    Save the student's selected major to their profile
    """
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403
        
        user = current_user._get_current_object()
        data = request.get_json()
        
        if not data.get('major'):
            return jsonify({'error': 'Major is required'}), 400
        
        # Update user profile
        user.major = data.get('major')
        user.major_en = data.get('major_en', data.get('major'))
        user.field_of_study = data.get('field_of_study')
        user.education_level = data.get('education_level')
        user.education_track = data.get('education_track')
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Major saved successfully',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@major_selection_bp.route('/check-status', methods=['GET'])
@login_required
def check_major_selection_status():
    """
    Check if user has completed major selection
    """
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403
        
        user = current_user._get_current_object()
        
        has_major = bool(user.major or user.field_of_study)
        
        return jsonify({
            'success': True,
            'has_major': has_major,
            'major': user.major,
            'field_of_study': user.field_of_study,
            'education_level': user.education_level
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500
