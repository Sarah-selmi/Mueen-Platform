from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User, LearningStyle, PersonalityTraits, SkillProfile, Interest, CareerRecommendation
from datetime import datetime

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/summary', methods=['GET'])
@login_required
def get_dashboard_summary():
    """Get dashboard summary"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        # Progress statistics
        progress_stats = {
            'learning_style_completed': LearningStyle.query.filter_by(user_id=user.id).first() is not None,
            'personality_completed': PersonalityTraits.query.filter_by(user_id=user.id).first() is not None,
            'skills_completed': SkillProfile.query.filter_by(user_id=user.id).first() is not None,
            'interests_completed': Interest.query.filter_by(user_id=user.id).first() is not None,
            'career_recommendations_completed': CareerRecommendation.query.filter_by(user_id=user.id).first() is not None
        }

        completed_assessments = sum(progress_stats.values())
        total_assessments = len(progress_stats)
        progress_percentage = int((completed_assessments / total_assessments) * 100)

        # Recent activities
        recent_activities = []

        # Add learning style activity
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        if learning_style:
            recent_activities.append({
                'type': 'learning_style',
                'title': 'Learning Style Assessment',
                'description': f'Your dominant style: {learning_style.dominant_style}',
                'date': learning_style.assessment_date.isoformat(),
                'icon': 'fas fa-brain'
            })

        # Add personality activity
        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        if personality:
            recent_activities.append({
                'type': 'personality',
                'title': 'Personality Assessment',
                'description': 'Personality traits assessed (Big Five model)',
                'date': personality.assessment_date.isoformat(),
                'icon': 'fas fa-user-friends'
            })

        # Add skills activity
        skills = SkillProfile.query.filter_by(user_id=user.id).first()
        if skills:
            skills_data = skills.get_skills()
            dominant_skills = skills_data.get('dominant', [])
            recent_activities.append({
                'type': 'skills',
                'title': 'Skills Assessment',
                'description': f'Your dominant skills: {", ".join(dominant_skills[:2])}',
                'date': skills.created_at.isoformat(),
                'icon': 'fas fa-tools'
            })

        # Add interests activity
        interests = Interest.query.filter_by(user_id=user.id).first()
        if interests:
            interests_data = interests.get_interests()
            top_interests = interests_data.get('top_interests', [])
            recent_activities.append({
                'type': 'interests',
                'title': 'Interests Assessment',
                'description': f'Your top interests: {", ".join(top_interests[:2])}',
                'date': interests.created_at.isoformat(),
                'icon': 'fas fa-heart'
            })

        # Add career recommendations activity
        career_rec = CareerRecommendation.query.filter_by(user_id=user.id)\
            .order_by(CareerRecommendation.created_at.desc()).first()
        if career_rec:
            rec_data = career_rec.get_recommendation()
            recommendations = rec_data.get('recommendations', [])
            if recommendations:
                top_career = recommendations[0]['name']
                recent_activities.append({
                    'type': 'career',
                    'title': 'Career Recommendations',
                    'description': f'Career suggestion: {top_career}',
                    'date': career_rec.created_at.isoformat(),
                    'icon': 'fas fa-briefcase'
                })

        # Sort activities by date
        recent_activities.sort(key=lambda x: x['date'], reverse=True)
        recent_activities = recent_activities[:5]  # Last 5 activities

        # Suggested next steps
        next_steps = []

        if not progress_stats['learning_style_completed']:
            next_steps.append({
                'title': 'Learning Style Assessment',
                'description': 'Discover your ideal learning style',
                'action': '/learning-quiz',
                'icon': 'fas fa-brain'
            })

        if not progress_stats['personality_completed']:
            next_steps.append({
                'title': 'Personality Assessment',
                'description': 'Assess your personality traits using Big Five model',
                'action': '/personality-test',
                'icon': 'fas fa-user-friends'
            })

        if not progress_stats['skills_completed']:
            next_steps.append({
                'title': 'Skills Assessment',
                'description': 'Identify your strengths and weaknesses',
                'action': '/skills-selection',
                'icon': 'fas fa-tools'
            })

        if not progress_stats['interests_completed']:
            next_steps.append({
                'title': 'Interests Assessment',
                'description': 'Explore your career interests and inclinations',
                'action': '/interests-assessment',
                'icon': 'fas fa-heart'
            })

        if progress_stats['learning_style_completed'] and progress_stats['personality_completed'] and \
           progress_stats['skills_completed'] and progress_stats['interests_completed'] and \
           not progress_stats['career_recommendations_completed']:
            next_steps.append({
                'title': 'Career Recommendations',
                'description': 'Get personalized career recommendations',
                'action': '/career-recommendations',
                'icon': 'fas fa-briefcase'
            })

        return jsonify({
            'success': True,
            'user': {
                'full_name': user.full_name,
                'username': user.username,
                'email': user.email,
                'major': user.major,
                'education_level': user.education_level
            },
            'progress': {
                'completed': completed_assessments,
                'total': total_assessments,
                'percentage': progress_percentage,
                'assessments': progress_stats
            },
            'recent_activities': recent_activities,
            'next_steps': next_steps[:3]  # First 3 suggested steps
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@dashboard_bp.route('/stats', methods=['GET'])
@login_required
def get_detailed_stats():
    """Get detailed statistics"""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        stats = {
            'account_created': user.created_at.isoformat(),
            'last_login': user.updated_at.isoformat(),
            'assessments_count': 0,
            'recommendations_count': 0
        }

        # Number of completed assessments
        assessments = [
            LearningStyle.query.filter_by(user_id=user.id).first(),
            PersonalityTraits.query.filter_by(user_id=user.id).first(),
            SkillProfile.query.filter_by(user_id=user.id).first(),
            Interest.query.filter_by(user_id=user.id).first()
        ]
        stats['assessments_count'] = sum(1 for assessment in assessments if assessment is not None)

        # Number of career recommendations
        stats['recommendations_count'] = CareerRecommendation.query.filter_by(user_id=user.id).count()

        # Detailed statistics for each assessment
        detailed_stats = {}

        # Learning style statistics
        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        if learning_style:
            detailed_stats['learning_style'] = {
                'dominant_style': learning_style.dominant_style,
                'secondary_styles': learning_style.secondary_style.split(',') if learning_style.secondary_style else [],
                'scores': {
                    'visual': learning_style.visual_score,
                    'aural': learning_style.auditory_score,
                    'read/write': learning_style.reading_writing_score,
                    'kinesthetic': learning_style.kinesthetic_score
                },
                'completed_at': learning_style.assessment_date.isoformat()
            }

        # Personality statistics
        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        if personality:
            detailed_stats['personality'] = {
                'traits': {
                    'openness': personality.openness,
                    'conscientiousness': personality.conscientiousness,
                    'extraversion': personality.extraversion,
                    'agreeableness': personality.agreeableness,
                    'neuroticism': personality.neuroticism
                },
                'completed_at': personality.assessment_date.isoformat()
            }

        return jsonify({
            'success': True,
            'stats': stats,
            'detailed_stats': detailed_stats
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500
