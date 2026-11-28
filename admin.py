from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import db, User, Admin, Feedback, LearningStyle, PersonalityTraits, SkillProfile, Interest, CareerRecommendation
from sqlalchemy import func
from datetime import datetime, timedelta

admin_bp = Blueprint('admin', __name__)


def _get_authenticated_admin():
    """Return the current authenticated admin user (role-based) or None."""
    if not current_user.is_authenticated:
        return None

    principal = current_user._get_current_object()

    if isinstance(principal, User) and getattr(principal, 'is_admin', False):
        return principal

    # Legacy Admin model fallback (pre-migration sessions)
    if isinstance(principal, Admin) and principal.is_active:
        mapped_user = User.query.filter(
            (func.lower(User.username) == principal.username.lower()) |
            (func.lower(User.email) == principal.email.lower())
        ).first()
        if mapped_user and getattr(mapped_user, 'is_admin', False):
            return mapped_user

    return None

@admin_bp.route('/dashboard', methods=['GET'])
@login_required
def admin_dashboard():
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You do not have permission to access this.'}), 403

        total_users = User.query.count()
        total_admins = User.query.filter(func.lower(User.role) == 'admin').count()

        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        active_users = User.query.filter(User.created_at >= thirty_days_ago).count()

        learning_assessments = LearningStyle.query.count()
        personality_assessments = PersonalityTraits.query.count()
        skills_assessments = SkillProfile.query.count()
        interests_assessments = Interest.query.count()
        career_recommendations_count = CareerRecommendation.query.count()

        total_assessments = learning_assessments + personality_assessments + skills_assessments + interests_assessments

        stats = {
            'total_users': total_users,
            'total_admins': total_admins,
            'active_users': active_users,
            'total_assessments': total_assessments,
            'total_recommendations': career_recommendations_count
        }

        return jsonify({
            'success': True,
            'stats': stats
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/users', methods=['GET'])
@login_required
def get_users():
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You do not have permission to access this.'}), 403

        page = int(request.args.get('page', 1))
        per_page = min(int(request.args.get('per_page', 20)), 100)
        search = request.args.get('search', '').strip()
        sort_by = request.args.get('sort_by', 'created_at')
        sort_order = request.args.get('sort_order', 'desc')
        role_filter = (request.args.get('role') or '').strip().lower()

        query = User.query

        if search:
            ilike_term = f"%{search}%"
            query = query.filter(
                (func.lower(User.username).like(func.lower(ilike_term))) |
                (func.lower(User.email).like(func.lower(ilike_term))) |
                (func.lower(User.full_name).like(func.lower(ilike_term)))
            )

        if role_filter in ('admin', 'student'):
            query = query.filter(func.lower(User.role) == role_filter)

        if sort_by == 'username':
            order_column = User.username
        elif sort_by == 'full_name':
            order_column = User.full_name
        elif sort_by == 'email':
            order_column = User.email
        else:
            order_column = User.created_at

        if sort_order == 'asc':
            query = query.order_by(order_column.asc())
        else:
            query = query.order_by(order_column.desc())

        users = query.paginate(page=page, per_page=per_page, error_out=False)

        users_list = []
        for user in users.items:
            assessments_completed = 0
            if LearningStyle.query.filter_by(user_id=user.id).first():
                assessments_completed += 1
            if PersonalityTraits.query.filter_by(user_id=user.id).first():
                assessments_completed += 1
            if SkillProfile.query.filter_by(user_id=user.id).first():
                assessments_completed += 1
            if Interest.query.filter_by(user_id=user.id).first():
                assessments_completed += 1

            progress_percentage = int((assessments_completed / 4) * 100)

            users_list.append({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'full_name': user.full_name,
                'role': user.role,
                'major': user.major,
                'education_level': user.education_level,
                'has_completed_onboarding': user.has_completed_onboarding,
                'email_verified': user.email_verified,
                'created_at': user.created_at.isoformat(),
                'assessments_completed': assessments_completed,
                'progress_percentage': progress_percentage
            })

        return jsonify({
            'success': True,
            'users': users_list,
            'pagination': {
                'page': users.page,
                'per_page': users.per_page,
                'total': users.total,
                'pages': users.pages,
                'has_next': users.has_next,
                'has_prev': users.has_prev
            }
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/users', methods=['POST'])
@login_required
def create_user():
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You do not have permission to access this.'}), 403

        data = request.get_json() or {}
        username = (data.get('username') or '').strip()
        email = (data.get('email') or '').strip().lower()
        full_name = (data.get('full_name') or '').strip()
        role = (data.get('role') or 'student').strip().lower()
        password = data.get('password') or ''

        if not username or not email or not full_name or not password:
            return jsonify({'error': 'Please fill in all required fields.'}), 400

        if role not in ('admin', 'student'):
            return jsonify({'error': 'Invalid role type.'}), 400

        if len(password) < 8:
            return jsonify({'error': 'Password must be at least 8 characters.'}), 400

        existing_username = User.query.filter(func.lower(User.username) == username.lower()).first()
        if existing_username:
            return jsonify({'error': 'Username already exists.'}), 400

        existing_email = User.query.filter(func.lower(User.email) == email).first()
        if existing_email:
            return jsonify({'error': 'Email already exists.'}), 400

        new_user = User(
            username=username,
            email=email,
            full_name=full_name,
            role=role,
            major=data.get('major'),
            education_level=data.get('education_level'),
            has_completed_onboarding=bool(data.get('has_completed_onboarding', False)),
            email_verified=bool(data.get('email_verified', False))
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        return jsonify({'success': True, 'user': new_user.to_dict()}), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/users/<int:user_id>', methods=['PUT'])
@login_required
def update_user(user_id):
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You do not have permission to access this.'}), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found.'}), 404

        data = request.get_json() or {}

        new_username = (data.get('username') or user.username).strip()
        new_email = (data.get('email') or user.email).strip().lower()
        new_full_name = (data.get('full_name') or user.full_name).strip()
        new_role = (data.get('role') or user.role).strip().lower()

        if new_role not in ('admin', 'student'):
            return jsonify({'error': 'Invalid role type.'}), 400

        if new_username.lower() != user.username.lower():
            if User.query.filter(func.lower(User.username) == new_username.lower(), User.id != user.id).first():
                return jsonify({'error': 'Username already exists.'}), 400

        if new_email != user.email:
            if User.query.filter(func.lower(User.email) == new_email, User.id != user.id).first():
                return jsonify({'error': 'Email already exists.'}), 400

        if user.is_admin and new_role != 'admin':
            remaining_admins = User.query.filter(func.lower(User.role) == 'admin', User.id != user.id).count()
            if remaining_admins == 0:
                return jsonify({'error': 'Cannot remove the last admin account.'}), 400

        user.username = new_username
        user.email = new_email
        user.full_name = new_full_name
        user.role = new_role
        user.major = data.get('major', user.major)
        user.education_level = data.get('education_level', user.education_level)
        user.has_completed_onboarding = bool(data.get('has_completed_onboarding', user.has_completed_onboarding))
        user.email_verified = bool(data.get('email_verified', user.email_verified))

        new_password = (data.get('password') or '').strip()
        if new_password:
            if len(new_password) < 8:
                return jsonify({'error': 'Password must be at least 8 characters.'}), 400
            user.set_password(new_password)

        db.session.commit()

        return jsonify({'success': True, 'user': user.to_dict()}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/users/<int:user_id>', methods=['GET'])
@login_required
def get_user_details(user_id):
    """Get detailed information about a specific user"""
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You are not authorized to access this.'}), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found.'}), 404

        user_data = user.to_dict()

        learning_style = LearningStyle.query.filter_by(user_id=user.id).first()
        if learning_style:
            user_data['learning_style'] = learning_style.to_dict()

        personality = PersonalityTraits.query.filter_by(user_id=user.id).first()
        if personality:
            user_data['personality'] = personality.to_dict()

        skills = SkillProfile.query.filter_by(user_id=user.id).first()
        if skills:
            user_data['skills'] = skills.get_skills()

        interests = Interest.query.filter_by(user_id=user.id).first()
        if interests:
            user_data['interests'] = interests.get_interests()

        career_rec = CareerRecommendation.query.filter_by(user_id=user.id)\
            .order_by(CareerRecommendation.created_at.desc()).first()
        if career_rec:
            user_data['latest_career_recommendation'] = career_rec.get_recommendation()

        feedback_count = Feedback.query.filter_by(user_id=user.id).count()
        user_data['stats'] = {
            'feedback_count': feedback_count,
            'account_age_days': (datetime.utcnow() - user.created_at).days
        }

        return jsonify({
            'success': True,
            'user': user_data
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@login_required
def delete_user(user_id):
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You do not have permission to access this.'}), 403

        user = User.query.get(user_id)
        if not user:
            return jsonify({'error': 'User not found.'}), 404

        if user.id == admin.id:
            return jsonify({'error': 'You cannot delete your own account.'}), 400

        if user.is_admin:
            remaining_admins = User.query.filter(func.lower(User.role) == 'admin', User.id != user.id).count()
            if remaining_admins == 0:
                return jsonify({'error': 'Cannot delete the last admin account.'}), 400

        db.session.delete(user)
        db.session.commit()

        return jsonify({'success': True}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/analytics', methods=['GET'])
@login_required
def get_analytics():
    """Detailed platform analytics"""
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You are not authorized to access this.'}), 403

        total_users = User.query.count()

        education_levels = db.session.query(
            User.education_level, db.func.count(User.id)
        ).filter(User.education_level.isnot(None)).group_by(User.education_level).all()

        majors = db.session.query(
            User.major, db.func.count(User.id)
        ).filter(User.major.isnot(None)).group_by(User.major).limit(10).all()

        daily_stats = []
        for i in range(30):
            date = datetime.utcnow() - timedelta(days=i)
            date_str = date.strftime('%Y-%m-%d')

            users_created = User.query.filter(
                db.func.date(User.created_at) == date_str
            ).count()

            assessments_done = LearningStyle.query.filter(
                db.func.date(LearningStyle.assessment_date) == date_str
            ).count()

            daily_stats.append({
                'date': date_str,
                'users_created': users_created,
                'assessments_done': assessments_done
            })

        total_assessments = {
            'learning_style': LearningStyle.query.count(),
            'personality': PersonalityTraits.query.count(),
            'skills': SkillProfile.query.count(),
            'interests': Interest.query.count(),
            'career_recommendations': CareerRecommendation.query.count()
        }

        completion_rates = {}
        for assessment_type, count in total_assessments.items():
            rate = (count / total_users * 100) if total_users > 0 else 0
            completion_rates[assessment_type] = round(rate, 2)

        analytics = {
            'user_demographics': {
                'total_users': total_users,
                'education_levels': dict(education_levels),
                'top_majors': dict(majors)
            },
            'activity_trends': daily_stats,
            'completion_rates': completion_rates,
            'engagement_metrics': {
                'avg_assessments_per_user': round(sum(total_assessments.values()) / total_users, 2) if total_users > 0 else 0,
                'most_popular_assessment': max(total_assessments.items(), key=lambda x: x[1])[0]
            }
        }

        return jsonify({
            'success': True,
            'analytics': analytics
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500


@admin_bp.route('/system-health', methods=['GET'])
@login_required
def system_health():
    """System health check"""
    try:
        admin = _get_authenticated_admin()
        if not admin:
            return jsonify({'error': 'You are not authorized to access this.'}), 403

        try:
            db.session.execute(db.text('SELECT 1'))
            db_status = 'healthy'
        except Exception as e:
            db_status = f'unhealthy: {str(e)}'

        health_data = {
            'database': {
                'status': db_status,
                'total_users': User.query.count(),
                'total_feedback': Feedback.query.count()
            },
            'system_load': {
                'uptime': 'N/A',
                'memory_usage': 'N/A'
            },
            'timestamp': datetime.utcnow().isoformat()
        }

        return jsonify({
            'success': True,
            'health': health_data
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500
