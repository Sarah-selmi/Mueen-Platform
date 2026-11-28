from flask import Blueprint, request, jsonify, session, url_for, redirect, flash, render_template
from flask_login import (
    login_user,
    logout_user,
    login_required,
    current_user
)
from flask_mail import Message
from models import db, User, Admin
from datetime import datetime
from email_service import (
    mail,
    send_verification_email as mail_send_verification_email,
    send_password_reset_email as mail_send_password_reset_email,
)
import secrets
from sqlalchemy import func

auth_bp = Blueprint('auth', __name__)


def send_verification_email(user):
    """Send verification email to user."""
    if (
        not user.email_verification_token
        or not user.email_verification_expires
        or datetime.utcnow() >= user.email_verification_expires
    ):
        user.generate_verification_token()

    return mail_send_verification_email(
        user.email,
        user.full_name,
        user.email_verification_token,
    )


def send_password_reset_email(user):
    """Send password reset email to user."""
    user.generate_password_reset_token()
    return mail_send_password_reset_email(
        user.email,
        user.full_name,
        user.password_reset_token,
    )

@auth_bp.route('/register', methods=['POST'])
def register():
    """
    UC-1: Sign-Up
    Allow new users to create an account by providing necessary personal information.
    """
    try:
        data = request.get_json() or {}

        required_fields = ['username', 'email', 'password', 'full_name']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'error': f'The field "{field}" is required.'}), 400

        username = data.get('username', '').strip()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        full_name = data.get('full_name', '').strip()

        # Validate password complexity
        if len(password) < 8:
            return jsonify({'error': 'Password must be at least 8 characters long.'}), 400
        if not any(char.isupper() for char in password):
            return jsonify({'error': 'Password must include at least one uppercase letter.'}), 400
        if not any(char.isdigit() for char in password):
            return jsonify({'error': 'Password must include at least one number.'}), 400
        if not any(char in '!@#$%^&*()_+-=[]{}|;:,.<>?/' for char in password):
            return jsonify({'error': 'Password must include at least one special character.'}), 400

        # Check for existing users
        username_lower = username.lower()
        email_lower = email.lower()

        if username_lower.startswith('admin'):
            return jsonify({'error': 'Username cannot start with the word "admin".'}), 400

        if User.query.filter(func.lower(User.username) == username_lower).first():
            return jsonify({'error': 'Username is already in use.'}), 400

        if User.query.filter(func.lower(User.email) == email_lower).first():
            return jsonify({'error': 'Email address is already in use.'}), 400

        # Create new user
        new_user = User(
            username=username,
            email=email_lower,
            full_name=full_name,
            major=data.get('major'),
            major_en=data.get('major_en'),
            field_of_study=data.get('field_of_study'),
            education_level=data.get('education_level'),
            education_track=data.get('education_track'),
            has_completed_onboarding=bool(data.get('has_completed_onboarding', False))
        )
        new_user.set_password(password)
        new_user.generate_verification_token()
        new_user.email_verified = False

        db.session.add(new_user)

        if not send_verification_email(new_user):
            db.session.rollback()
            return jsonify({'error': 'Failed to send verification email. Please try again later.'}), 500

        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Account created successfully. Please verify your email to activate the account.',
            'verification_required': True
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@auth_bp.route('/verify-email', methods=['GET'])
def verify_email():
    """Verify email using token sent via email."""
    token = request.args.get('token', '').strip()

    if not token:
        return redirect(url_for('login_page', verification='missing'))

    user = User.query.filter_by(email_verification_token=token).first()
    if not user:
        return redirect(url_for('login_page', verification='invalid'))

    if user.email_verification_expires and datetime.utcnow() > user.email_verification_expires:
        return redirect(url_for('login_page', verification='expired'))

    user.email_verified = True
    user.email_verification_token = None
    user.email_verification_expires = None
    db.session.commit()

    return render_template(
        'verify_email_success.html',
        user_name=user.full_name,
        email=user.email
    )

@auth_bp.route('/resend-verification', methods=['POST'])
def resend_verification():
    """Resend verification email to user."""
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()

    if not email:
        return jsonify({'error': 'Email address is required.'}), 400

    user = User.query.filter(func.lower(User.email) == email).first()

    if not user:
        # تجنب كشف وجود المستخدم
        return jsonify({'success': True, 'message': 'If the email is correct, a new verification link will be sent.'}), 200

    if user.email_verified:
        return jsonify({'success': False, 'error': 'This account is already verified. You can log in directly.'}), 400

    user.generate_verification_token()

    if not send_verification_email(user):
        db.session.rollback()
        return jsonify({'error': 'Failed to send verification email. Please try again later.'}), 500

    db.session.commit()

    return jsonify({'success': True, 'message': 'Verification link sent to your email address.'}), 200

@auth_bp.route('/login', methods=['POST'])
def login():
    """Unified login endpoint for users and admins."""
    try:
        data = request.get_json() or {}

        if not data.get('username') or not data.get('password'):
            return jsonify({'error': 'Username and password are required.'}), 400

        username = data.get('username', '').strip()
        password = data.get('password', '')
        username_lower = username.lower()

        user = User.query.filter(func.lower(User.username) == username_lower).first()

        if user and user.check_password(password):
            login_user(user)
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role

            if user.is_admin:
                session['admin_id'] = user.id
                session['admin_username'] = user.username

            return jsonify({
                'success': True,
                'message': 'Login successful.',
                'user': user.to_dict()
            }), 200

        return jsonify({'error': 'Invalid username or password.'}), 401

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@auth_bp.route('/refresh-token', methods=['GET'])
def refresh_token_from_session():
    """Maintain compatibility for legacy clients expecting refresh endpoint."""
    if current_user.is_authenticated:
        return jsonify({'success': True, 'user': current_user.to_dict()}), 200
    return jsonify({'error': 'Session expired. Please log in again.'}), 401

@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    """Initiate password reset process."""
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()

    if not email:
        return jsonify({'error': 'Email address is required.'}), 400

    user = User.query.filter(func.lower(User.email) == email).first()

    if not user:
        return jsonify({'success': True, 'message': 'If the email is correct, a password reset link will be sent.'}), 200

    if not user.email_verified:
        return jsonify({'success': False, 'error': 'Please verify your email before requesting a password reset.'}), 400

    if not send_password_reset_email(user):
        db.session.rollback()
        return jsonify({'error': 'Failed to send password reset link. Please try again later.'}), 500

    db.session.commit()

    return jsonify({'success': True, 'message': 'Password reset link sent to your email address.'}), 200

@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    """Reset password using provided token."""
    data = request.get_json() or {}
    token = (data.get('token') or '').strip()
    new_password = data.get('password') or ''
    confirm_password = data.get('confirm_password') or ''

    if not token:
        return jsonify({'error': 'Password reset token is required.'}), 400

    if not new_password or not confirm_password:
        return jsonify({'error': 'Please enter and confirm the new password.'}), 400

    if new_password != confirm_password:
        return jsonify({'error': 'Passwords do not match.'}), 400

    user = User.query.filter_by(password_reset_token=token).first()

    if not user:
        return jsonify({'error': 'Invalid password reset token.'}), 400

    if user.password_reset_expires and datetime.utcnow() > user.password_reset_expires:
        return jsonify({'error': 'Password reset link has expired.'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters long.'}), 400
    if not any(char.isupper() for char in new_password):
        return jsonify({'error': 'Password must include at least one uppercase letter.'}), 400
    if not any(char.isdigit() for char in new_password):
        return jsonify({'error': 'Password must include at least one number.'}), 400
    if not any(char in '!@#$%^&*()_+-=[]{}|;:,.<>?/' for char in new_password):
        return jsonify({'error': 'Password must include at least one special character.'}), 400

    user.set_password(new_password)
    user.password_reset_token = None
    user.password_reset_expires = None
    db.session.commit()

    return jsonify({'success': True, 'message': 'Password reset successfully. You can now log in.'}), 200


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    """
    UC-5: Logout
    Allow users to securely log out of their accounts.
    """
    try:
        # Check for active processes (simplified check)
        session_keys_to_clear = ['user_id', 'username', 'email', 'full_name', 'language', 'active_processes']
        for key in session_keys_to_clear:
            session.pop(key, None)

        session.clear()
        logout_user()

        return jsonify({
            'success': True,
            'message': 'Logged out successfully.',
            'redirect_url': '/'
        }), 200

    except Exception as e:
        current_app.logger.error(f"Logout error: {e}")

        return jsonify({
            'success': False,
            'error': 'Logout failed.',
            'message': 'Logout will be completed on the client side.',
            'redirect_url': '/'
        }), 500

@auth_bp.route('/profile', methods=['GET'])
@login_required
def get_profile():
    """
    Get user profile information.
    """
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        # Gather profile data with assessments
        profile_data = current_user.to_dict()

        if current_user.learning_style:
            profile_data['learning_style'] = current_user.learning_style.to_dict()

        if current_user.skills_profile:
            profile_data['skills_profile'] = current_user.skills_profile.to_dict()

        if current_user.interests:
            profile_data['interests'] = current_user.interests.to_dict()

        # Latest recommendation
        if current_user.recommendations:
            latest_recommendation = current_user.recommendations[-1]
            profile_data['latest_recommendation'] = latest_recommendation.get_recommendation()

        return jsonify({
            'success': True,
            'user': profile_data
        }), 200

    except Exception as e:
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@auth_bp.route('/profile', methods=['PUT'])
@login_required
def update_profile():
    """
    Update user profile information.
    """
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        data = request.get_json()

        # Update allowed fields
        if data.get('full_name'):
            current_user.full_name = data.get('full_name').strip()

        if data.get('email'):
            new_email = data.get('email').strip()
            new_email_lower = new_email.lower()
            existing_user = User.query.filter(
                func.lower(User.email) == new_email_lower,
                User.id != current_user.id
            ).first()

            if existing_user:
                return jsonify({'error': 'Email address is already in use by another account.'}), 400

            current_user.email = new_email_lower

        # Update academic fields
        if data.get('major'):
            current_user.major = data.get('major').strip()

        if data.get('major_en'):
            current_user.major_en = data.get('major_en').strip()

        if data.get('field_of_study'):
            current_user.field_of_study = data.get('field_of_study').strip()

        if data.get('education_level'):
            current_user.education_level = data.get('education_level').strip()

        if data.get('education_track'):
            current_user.education_track = data.get('education_track').strip()

        if data.get('has_completed_onboarding') is not None:
            current_user.has_completed_onboarding = bool(data.get('has_completed_onboarding'))
            if current_user.has_completed_onboarding and not current_user.onboarding_completed_at:
                current_user.onboarding_completed_at = datetime.utcnow()

        # Password change
        if data.get('new_password'):
            if not data.get('current_password'):
                return jsonify({'error': 'Current password is required.'}), 400

            if not current_user.check_password(data.get('current_password')):
                return jsonify({'error': 'Current password is incorrect.'}), 400

            # Validate new password
            new_password = data.get('new_password')
            if len(new_password) < 8:
                return jsonify({'error': 'New password must be at least 8 characters long.'}), 400

            if not any(char.isupper() for char in new_password):
                return jsonify({'error': 'New password must contain at least one uppercase letter.'}), 400

            if not any(char.isdigit() for char in new_password):
                return jsonify({'error': 'New password must contain at least one number.'}), 400

            if not any(char in '!@#$%^&*()_+-=[]{}|;:,.<>?/' for char in new_password):
                return jsonify({'error': 'New password must contain at least one special character.'}), 400

            # Send confirmation email
            try:
                msg = Message(
                    subject='Password Changed - Mueen Platform',
                    recipients=[current_user.email],
                    html=f'''
                    <h2>Password Changed Successfully</h2>
                    <p>Hello {current_user.full_name},</p>

                    <p>Your password for Mueen Platform has been changed successfully.</p>
                    <p>If you did not request this change, please contact support immediately.</p>
                    <p>Best regards,<br/>Mueen Platform Team</p>
                    '''
                )
                mail.send(msg)
            except Exception as email_error:
                print(f"Error sending password change confirmation: {email_error}")

            current_user.set_password(data.get('new_password'))

        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Profile updated successfully.',
            'user': current_user.to_dict()
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

@auth_bp.route('/delete-account', methods=['DELETE'])
@login_required
def delete_account():
    """Delete the authenticated user account after confirming their password."""
    try:
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        payload = request.get_json() or {}
        password = (payload.get('password') or '').strip()

        if not password:
            return jsonify({'error': 'Password is required to delete account.'}), 400

        user = current_user._get_current_object()

        if not user.check_password(password):
            return jsonify({'error': 'Password is incorrect.'}), 401

        db.session.delete(user)
        db.session.commit()

        session_keys_to_clear = ['user_id', 'username', 'email', 'full_name', 'language', 'active_processes']
        for key in session_keys_to_clear:
            session.pop(key, None)
        session.clear()
        logout_user()

        return jsonify({
            'success': True,
            'message': 'Account deleted successfully.',
            'redirect_url': '/login'
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'An error occurred: {str(e)}'}), 500

# Admin authentication routes
@auth_bp.route('/admin/login', methods=['POST'])
def admin_login():
    """Deprecated admin login; unified login is at /api/auth/login."""
    return jsonify({'error': 'Use /api/auth/login for all accounts.'}), 410
