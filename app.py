import os
import time
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, g, current_app
from flask_cors import CORS
from flask_login import LoginManager, login_required, current_user
from dotenv import load_dotenv
from sqlalchemy import func, text, inspect

# Load environment variables
load_dotenv()

# Import configuration and models
from config import config
from models import db, User, Admin

# Import blueprints
from auth import auth_bp
from learning_styles import learning_bp
from personality_analyzer import personality_bp
from interests_assessment import interests_bp
from career_recommendations import career_bp
from dashboard import dashboard_bp
from feedback import feedback_bp
from admin import admin_bp
from major_selection import major_selection_bp
from skills_selection import skills_selection_bp

# Import email service
from email_service import mail

def create_app(config_name=None):
    """Create and configure Flask application"""
    app = Flask(__name__)

    # Determine environment
    config_name = config_name or os.environ.get('FLASK_ENV', 'default')
    app.config.from_object(config[config_name])

    # Configure CORS
    CORS(app, supports_credentials=True)

    # Initialize extensions
    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = 'login_page'
    login_manager.session_protection = 'strong'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        if not user_id:
            return None
        try:
            prefix, raw_id = user_id.split(':', 1)
        except ValueError:
            return None

        if prefix == 'user':
            try:
                return User.query.get(int(raw_id))
            except (TypeError, ValueError):
                return None
        if prefix == 'admin':
            try:
                return Admin.query.get(int(raw_id))
            except (TypeError, ValueError):
                return None
        return None

    mail.init_app(app)
    if not app.config.get('MAIL_DEFAULT_SENDER'):
        app.config['MAIL_DEFAULT_SENDER'] = app.config.get('MAIL_USERNAME')
    # Register blueprints
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(learning_bp, url_prefix='/api/learning')
    app.register_blueprint(personality_bp, url_prefix='/api/personality')
    app.register_blueprint(interests_bp, url_prefix='/api/interests')
    app.register_blueprint(career_bp, url_prefix='/api/career')
    app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')
    app.register_blueprint(feedback_bp, url_prefix='/api/feedback')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')
    app.register_blueprint(major_selection_bp, url_prefix='/api/major-selection')
    app.register_blueprint(skills_selection_bp, url_prefix='/api/skills-selection')

    # Create tables on app startup
    with app.app_context():
        db.create_all()

        inspector = inspect(db.engine)
        user_columns = [col['name'] for col in inspector.get_columns('users')]

        # Add language column if it doesn't exist
        if 'language' not in user_columns:
            with db.engine.begin() as connection:
                connection.execute(text("ALTER TABLE users ADD COLUMN language VARCHAR(2) DEFAULT 'en'"))

        if 'role' not in user_columns:
            with db.engine.begin() as connection:
                connection.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'student'"))
                connection.execute(text("UPDATE users SET role='student' WHERE role IS NULL OR role=''"))

        # Migrate legacy Admin records into User table with role=admin
        legacy_admins = Admin.query.all()

        for legacy in legacy_admins:
            username = (legacy.username or 'Admin').strip() or 'Admin'
            email = (legacy.email or 'admin@mueen.com').strip().lower() or 'admin@mueen.com'

            existing_user = User.query.filter(func.lower(User.username) == username.lower()).first()

            # Resolve email conflicts if necessary
            normalized_email = email
            conflict_user = User.query.filter(func.lower(User.email) == email, User.username != username).first()
            if conflict_user:
                normalized_email = f"admin_{legacy.id or 'legacy'}@example.com"

            if existing_user:
                existing_user.email = normalized_email
                existing_user.full_name = legacy.full_name or 'System Administrator'
                existing_user.role = 'admin'
                if not existing_user.check_password('AdminPass!123'):
                    existing_user.set_password('AdminPass!123')
            else:
                new_admin_user = User(
                    username=username,
                    email=normalized_email,
                    full_name=legacy.full_name or 'System Administrator',
                    role='admin',
                    has_completed_onboarding=True,
                    email_verified=True
                )
                new_admin_user.set_password('AdminPass!123')
                db.session.add(new_admin_user)

        # Ensure at least one default admin exists
        default_admin = User.query.filter(func.lower(User.username) == 'admin').first()
        if not default_admin:
            default_admin = User(
                username='Admin',
                email='admin@mueen.com',
                full_name='System Administrator',
                role='admin',
                has_completed_onboarding=True,
                email_verified=True
            )
            default_admin.set_password('AdminPass!123')
            db.session.add(default_admin)

        # Ensure all users have a role value
        User.query.filter((User.role == None) | (func.trim(User.role) == '')).update({'role': 'student'}, synchronize_session=False)

        db.session.commit()

    # Set language and direction before each request
    @app.before_request
    def set_language_and_direction():
        # Get language from user preference, session, or default to English
        if current_user and current_user.is_authenticated:
            g.lang = current_user.language or 'en'
        else:
            g.lang = session.get('language', 'en')
        
        # Set direction based on language
        g.dir = 'rtl' if g.lang == 'ar' else 'ltr'

    @app.context_processor
    def inject_asset_version():
        return {
            'asset_version': current_app.config.get('ASSET_VERSION', '20251018'),
            'auth_bypass_enabled': current_app.config.get('DISABLE_JWT_AUTH', False)
        }

    # API endpoints for language preferences
    @app.route('/api/user/language', methods=['POST'])
    @login_required
    def save_user_language():
        """Save user's language preference."""
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()
        data = request.get_json()

        if not data or 'language' not in data:
            return jsonify({'error': 'Language is required.'}), 400

        language = data['language']
        if language not in ['en', 'ar']:
            return jsonify({'error': 'Invalid language. Must be "en" or "ar".'}), 400

        try:
            # Update user's language preference in database
            user.language = language
            db.session.commit()

            return jsonify({
                'success': True,
                'message': 'Language preference saved.',
                'language': language
            }), 200

        except Exception as exc:
            db.session.rollback()
            return jsonify({'error': f'Failed to save language preference: {str(exc)}'}), 500

    @app.route('/api/user/language', methods=['GET'])
    @login_required
    def get_user_language():
        """Get user's language preference."""
        if not isinstance(current_user._get_current_object(), User):
            return jsonify({'error': 'Unauthorized access.'}), 403

        user = current_user._get_current_object()

        try:
            language = user.language or 'en'  # Default to English if not set
            return jsonify({
                'success': True,
                'language': language
            }), 200

        except Exception as exc:
            return jsonify({'error': f'Failed to get language preference: {str(exc)}'}), 500

    # Main Routes
    @app.route('/')
    def index():
        """Home page"""
        return render_template('index.html')

    @app.route('/login')
    def login_page():
        """Login page"""
        return render_template('login.html')

    @app.route('/register')
    def register_page():
        """Registration page"""
        return render_template('register.html')

    @app.route('/verify-email-pending')
    def verify_email_pending_page():
        """Verification pending page"""
        email = request.args.get('email', '')
        return render_template('verify_email_pending.html', email=email)

    @app.route('/forgot-password')
    def forgot_password_page():
        """Forgot password page"""
        return render_template('forgot_password.html')

    @app.route('/reset-password')
    def reset_password_page():
        """Reset password page"""
        token = request.args.get('token', '')
        return render_template('reset_password.html', token=token)

    @app.route('/dashboard')
    def dashboard():
        """User dashboard"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('dashboard.html')

    @app.route('/admin')
    def admin_page():
        """Admin dashboard page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))

        if session.get('role', '').lower() != 'admin':
            return redirect(url_for('dashboard'))

        return render_template('admin.html')

    @app.route('/learning-quiz')
    def learning_quiz_page():
        """Learning style assessment page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('learning_style_quiz.html')

    @app.route('/personality-test')
    def personality_test_page():
        """Personality assessment page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('personality_test.html')

    @app.route('/skills-selection')
    def skills_selection_page():
        """New skills selection page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('skills_selection.html')

    @app.route('/interests-assessment')
    def interests_page():
        """Interests assessment page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('interests_assessment.html')

    @app.route('/career-recommendations')
    def career_recommendations_page():
        """Career recommendations page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('career_recommendations.html')

    @app.route('/profile')
    def profile_page():
        """User profile page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('profile.html')

    @app.route('/study-tips')
    def study_tips_page():
        """Personalized study tips page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('study_tips.html')

    @app.route('/testing-dashboard')
    def testing_dashboard_page():
        """Testing dashboard page"""
        if 'user_id' not in session:
            return redirect(url_for('login_page'))
        return render_template('testing_dashboard.html')

    @app.route('/i18n-test')
    def i18n_test_page():
        """i18n testing page"""
        return render_template('i18n_test.html')

    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Page not found'}), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return jsonify({'error': 'Internal server error'}), 500

    return app

# Create the application
app = create_app()

if __name__ == '__main__':
    # Run the application in development mode
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'False').lower() in ['true', '1', 'yes']

    print("=== Mueen Platform ===")
    print(f"Running the application on port: {port}")
    print(f"Debug mode: {'enabled' if debug else 'disabled'}")
    print("Application can be accessed at: http://localhost:5000")
    print("=" * 50)

    app.run(host='0.0.0.0', port=port, debug=debug)
