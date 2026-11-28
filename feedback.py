from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from models import Feedback, User, db
from datetime import datetime

feedback_bp = Blueprint('feedback', __name__)


@feedback_bp.route('/submit', methods=['POST'])
@login_required
def submit_feedback():
    """Submit feedback from authenticated users."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        data = request.get_json() or {}
        feedback_type = data.get('feedback_type')
        subject = (data.get('subject') or '').strip()
        message = (data.get('message') or '').strip()

        # Validate basic fields
        if not feedback_type or feedback_type not in ['general', 'bug', 'feature_request', 'improvement']:
            return jsonify({'error': 'Invalid feedback type.'}), 400

        if not subject or len(subject) < 5:
            return jsonify({'error': 'Subject must be at least 5 characters.'}), 400

        if not message or len(message) < 10:
            return jsonify({'error': 'Message must be at least 10 characters.'}), 400

        # Create feedback record
        feedback = Feedback(
            user_id=user.id,
            feedback_type=feedback_type,
            subject=subject,
            message=message,
            status='pending'
        )

        db.session.add(feedback)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Thank you! Your feedback has been submitted successfully.',
            'feedback_id': feedback.id
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500


@feedback_bp.route('/my-feedback', methods=['GET'])
@login_required
def get_user_feedback():
    """List feedback submitted by the current user."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))

        feedback_query = Feedback.query.filter_by(user_id=user.id)
        feedback_items = feedback_query.paginate(page=page, per_page=per_page, error_out=False)

        feedback_list = []
        for fb in feedback_items.items:
            feedback_list.append({
                'id': fb.id,
                'feedback_type': fb.feedback_type,
                'subject': fb.subject,
                'message': fb.message,
                'status': fb.status,
                'created_at': fb.created_at.isoformat(),
                'updated_at': fb.updated_at.isoformat()
            })

        return jsonify({
            'success': True,
            'feedback': feedback_list,
            'pagination': {
                'page': feedback_items.page,
                'per_page': feedback_items.per_page,
                'total': feedback_items.total,
                'pages': feedback_items.pages,
                'has_next': feedback_items.has_next,
                'has_prev': feedback_items.has_prev
            }
        }), 200

    except Exception as e:
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500


@feedback_bp.route('/types', methods=['GET'])
def get_feedback_types():
    """Get supported feedback types and labels."""
    try:
        feedback_types = {
            'general': {
                'label': 'General',
                'description': 'General feedback about the platform',
                'icon': 'fas fa-comment'
            },
            'bug': {
                'label': 'Bug Report',
                'description': 'Report an error or malfunction',
                'icon': 'fas fa-bug'
            },
            'feature_request': {
                'label': 'Feature Request',
                'description': 'Suggest a new feature or enhancement',
                'icon': 'fas fa-lightbulb'
            },
            'improvement': {
                'label': 'Improvement',
                'description': 'Propose improvements to existing features',
                'icon': 'fas fa-wrench'
            }
        }

        return jsonify({
            'success': True,
            'feedback_types': feedback_types
        }), 200

    except Exception as e:
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500


# Admin routes for feedback management
@feedback_bp.route('/admin/all', methods=['GET'])
@login_required
def get_all_feedback():
    """Admin: Get all user feedback (paginated)."""
    try:
        admin_obj = current_user._get_current_object()
        if not isinstance(admin_obj, User) or not getattr(admin_obj, 'is_admin', False):
            return jsonify({'error': 'Only admins can access this endpoint.'}), 403

        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
        status_filter = request.args.get('status')
        type_filter = request.args.get('type')

        query = Feedback.query

        if status_filter:
            query = query.filter_by(status=status_filter)
        if type_filter:
            query = query.filter_by(feedback_type=type_filter)

        feedback_items = query.order_by(Feedback.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)

        feedback_list = []
        for fb in feedback_items.items:
            user = User.query.get(fb.user_id)
            feedback_list.append({
                'id': fb.id,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'full_name': user.full_name,
                    'email': user.email
                } if user else None,
                'feedback_type': fb.feedback_type,
                'subject': fb.subject,
                'message': fb.message,
                'status': fb.status,
                'created_at': fb.created_at.isoformat(),
                'updated_at': fb.updated_at.isoformat()
            })

        return jsonify({
            'success': True,
            'feedback': feedback_list,
            'pagination': {
                'page': feedback_items.page,
                'per_page': feedback_items.per_page,
                'total': feedback_items.total,
                'pages': feedback_items.pages,
                'has_next': feedback_items.has_next,
                'has_prev': feedback_items.has_prev
            }
        }), 200

    except Exception as e:
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500


@feedback_bp.route('/admin/<int:feedback_id>/status', methods=['PUT'])
@login_required
def update_feedback_status(feedback_id):
    """Admin: Update feedback status."""
    try:
        admin_obj = current_user._get_current_object()
        if not isinstance(admin_obj, User) or not getattr(admin_obj, 'is_admin', False):
            return jsonify({'error': 'Only admins can access this endpoint.'}), 403

        data = request.get_json() or {}
        new_status = data.get('status')

        if new_status not in ['pending', 'reviewed', 'resolved']:
            return jsonify({'error': 'Invalid status value.'}), 400

        feedback = Feedback.query.get(feedback_id)
        if not feedback:
            return jsonify({'error': 'Feedback not found.'}), 404

        feedback.status = new_status
        feedback.updated_at = datetime.utcnow()
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Feedback status updated successfully.',
            'feedback': {
                'id': feedback.id,
                'status': feedback.status,
                'updated_at': feedback.updated_at.isoformat()
            }
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500


@feedback_bp.route('/admin/stats', methods=['GET'])
@login_required
def get_feedback_stats():
    """Admin: Aggregate feedback stats."""
    try:
        admin_obj = current_user._get_current_object()
        if not isinstance(admin_obj, User) or not getattr(admin_obj, 'is_admin', False):
            return jsonify({'error': 'Only admins can access this endpoint.'}), 403

        total_feedback = Feedback.query.count()
        pending = Feedback.query.filter_by(status='pending').count()
        reviewed = Feedback.query.filter_by(status='reviewed').count()
        resolved = Feedback.query.filter_by(status='resolved').count()

        feedback_by_type = {
            'general': Feedback.query.filter_by(feedback_type='general').count(),
            'bug': Feedback.query.filter_by(feedback_type='bug').count(),
            'feature_request': Feedback.query.filter_by(feedback_type='feature_request').count(),
            'improvement': Feedback.query.filter_by(feedback_type='improvement').count()
        }

        return jsonify({
            'success': True,
            'stats': {
                'total_feedback': total_feedback,
                'pending': pending,
                'reviewed': reviewed,
                'resolved': resolved,
                'feedback_by_type': feedback_by_type
            }
        }), 200

    except Exception as e:
        return jsonify({'error': f'Unexpected server error: {str(e)}'}), 500

