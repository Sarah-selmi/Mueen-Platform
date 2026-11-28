from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
import secrets

db = SQLAlchemy()

class User(db.Model, UserMixin):
    """User model for authentication and profile management"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='student')  # student, admin

    # Profile fields
    major = db.Column(db.String(120))
    major_en = db.Column(db.String(120))
    field_of_study = db.Column(db.String(120))
    education_level = db.Column(db.String(50))
    education_track = db.Column(db.String(50))

    # Onboarding status
    has_completed_onboarding = db.Column(db.Boolean, default=False)
    onboarding_completed_at = db.Column(db.DateTime)

    # Email verification
    email_verified = db.Column(db.Boolean, default=False)
    email_verification_token = db.Column(db.String(128), unique=True)
    email_verification_expires = db.Column(db.DateTime)

    # Password reset
    password_reset_token = db.Column(db.String(128), unique=True)
    password_reset_expires = db.Column(db.DateTime)

    # Language preference
    language = db.Column(db.String(2), default='en')  # 'en' or 'ar'

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    learning_style = db.relationship('LearningStyle', backref='user', uselist=False, cascade='all, delete-orphan')
    personality_traits = db.relationship('PersonalityTraits', backref='user', uselist=False, cascade='all, delete-orphan')
    interests = db.relationship('Interest', backref='user', uselist=False, cascade='all, delete-orphan')
    skills_profile = db.relationship('SkillProfile', backref='user', uselist=False, cascade='all, delete-orphan')
    recommendations = db.relationship('CareerRecommendation', backref='user', cascade='all, delete-orphan')
    assessment_attempts = db.relationship('AssessmentAttempt', backref='user', cascade='all, delete-orphan')

    def set_password(self, password):
        """Set password hash"""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Check password against hash"""
        return check_password_hash(self.password_hash, password)

    def generate_verification_token(self):
        """Generate email verification token"""
        self.email_verification_token = secrets.token_urlsafe(32)
        self.email_verification_expires = datetime.utcnow() + timedelta(hours=24)

    def generate_password_reset_token(self):
        """Generate password reset token"""
        self.password_reset_token = secrets.token_urlsafe(32)
        self.password_reset_expires = datetime.utcnow() + timedelta(hours=1)

    def is_verification_token_valid(self, token):
        """Check if verification token is valid"""
        return (self.email_verification_token == token and
                datetime.utcnow() < self.email_verification_expires)

    def is_password_reset_token_valid(self, token):
        """Check if password reset token is valid"""
        return (self.password_reset_token == token and
                datetime.utcnow() < self.password_reset_expires)

    def clear_verification_token(self):
        """Clear verification token"""
        self.email_verification_token = None
        self.email_verification_expires = None

    def clear_password_reset_token(self):
        """Clear password reset token"""
        self.password_reset_token = None
        self.password_reset_expires = None

    def get_id(self):
        """Return a Flask-Login compatible ID."""
        return f'user:{self.id}'

    def to_dict(self):
        """Convert user to dictionary"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'major': self.major,
            'major_en': self.major_en,
            'field_of_study': self.field_of_study,
            'education_level': self.education_level,
            'education_track': self.education_track,
            'has_completed_onboarding': self.has_completed_onboarding,
            'onboarding_completed_at': self.onboarding_completed_at.isoformat() if self.onboarding_completed_at else None,
            'email_verified': self.email_verified,
            'language': self.language,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'role': self.role
        }

    @property
    def is_admin(self):
        return (self.role or '').lower() == 'admin'

class LearningStyle(db.Model):
    """Learning style assessment results"""
    __tablename__ = 'learning_styles'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # VARK scores (0-100)
    visual_score = db.Column(db.Float, default=0.0)
    auditory_score = db.Column(db.Float, default=0.0)
    reading_writing_score = db.Column(db.Float, default=0.0)
    kinesthetic_score = db.Column(db.Float, default=0.0)

    # Deprecated fields (keeping for backward compatibility)
    logical_score = db.Column(db.Float, default=0.0)
    social_score = db.Column(db.Float, default=0.0)
    solitary_score = db.Column(db.Float, default=0.0)

    # Dominant style and secondary
    dominant_style = db.Column(db.String(50))
    secondary_style = db.Column(db.Text)  # Comma-separated

    assessment_date = db.Column(db.DateTime, default=datetime.utcnow)
    # Optional caching fields (nullable to handle existing databases)
    cached_recommendations = db.Column(db.Text, nullable=True)  # JSON string for AI recommendations
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'scores': {
                'visual': self.visual_score,
                'auditory': self.auditory_score,
                'reading_writing': self.reading_writing_score,
                'kinesthetic': self.kinesthetic_score
            },
            'dominant_style': self.dominant_style,
            'secondary_styles': self.secondary_style.split(',') if self.secondary_style else [],
            'assessment_date': self.assessment_date.isoformat() if self.assessment_date else None,
            'cached_recommendations': self.cached_recommendations,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }

class PersonalityTraits(db.Model):
    """Big Five personality traits assessment"""
    __tablename__ = 'personality_traits'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Big Five traits (0-100)
    openness = db.Column(db.Float, default=50.0)
    conscientiousness = db.Column(db.Float, default=50.0)
    extraversion = db.Column(db.Float, default=50.0)
    agreeableness = db.Column(db.Float, default=50.0)
    neuroticism = db.Column(db.Float, default=50.0)

    assessment_date = db.Column(db.DateTime, default=datetime.utcnow)
    # Optional caching fields (nullable to handle existing databases)
    cached_analysis = db.Column(db.Text, nullable=True)  # JSON string for AI analysis
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'traits': {
                'openness': self.openness,
                'conscientiousness': self.conscientiousness,
                'extraversion': self.extraversion,
                'agreeableness': self.agreeableness,
                'neuroticism': self.neuroticism
            },
            'assessment_date': self.assessment_date.isoformat() if self.assessment_date else None,
            'cached_analysis': self.cached_analysis,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }

class Interest(db.Model):
    """User interests assessment"""
    __tablename__ = 'interests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Store interests as JSON
    interests_data = db.Column(db.Text, nullable=False)  # JSON string
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Optional caching fields (nullable to handle existing databases)
    cached_suggestions = db.Column(db.Text, nullable=True)  # JSON string for AI suggestions
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    def set_interests(self, interests_dict):
        """Set interests from dictionary"""
        import json
        self.interests_data = json.dumps(interests_dict, ensure_ascii=False)

    def get_interests(self):
        """Get interests as dictionary"""
        import json
        return json.loads(self.interests_data) if self.interests_data else {}

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'interests': self.get_interests(),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'cached_suggestions': self.cached_suggestions,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }

class SkillProfile(db.Model):
    """User skills assessment"""
    __tablename__ = 'skill_profiles'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Store skills as JSON
    skills_data = db.Column(db.Text, nullable=False)  # JSON string
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Optional caching fields (nullable to handle existing databases)
    cached_analysis = db.Column(db.Text, nullable=True)  # JSON string for AI analysis
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    def set_skills(self, skills_dict):
        """Set skills from dictionary with levels support"""
        import json

        # Convert old format to new format if needed
        processed_skills = self.convert_skills_format(skills_dict)

        self.skills_data = json.dumps(processed_skills, ensure_ascii=False)

    def convert_skills_format(self, skills_dict):
        """Convert skills from old format to new format with levels"""
        processed = {}

        # Process hard skills
        hard_skills = skills_dict.get('hard_skills', [])
        if isinstance(hard_skills, list) and len(hard_skills) > 0:
            if isinstance(hard_skills[0], str):
                # Old format - convert to new format
                processed['hard_skills'] = [{'name': skill, 'level': 'intermediate'} for skill in hard_skills]
            else:
                # Already in new format
                processed['hard_skills'] = hard_skills
        else:
            processed['hard_skills'] = []

        # Process soft skills
        soft_skills = skills_dict.get('soft_skills', [])
        if isinstance(soft_skills, list) and len(soft_skills) > 0:
            if isinstance(soft_skills[0], str):
                # Old format - convert to new format
                processed['soft_skills'] = [{'name': skill, 'level': 'intermediate'} for skill in soft_skills]
            else:
                # Already in new format
                processed['soft_skills'] = soft_skills
        else:
            processed['soft_skills'] = []

        # Process additional skills
        additional_skills = skills_dict.get('additional_skills', [])
        if isinstance(additional_skills, list) and len(additional_skills) > 0:
            if isinstance(additional_skills[0], str):
                # Old format - convert to new format
                processed['additional_skills'] = [{'name': skill, 'level': 'intermediate'} for skill in additional_skills]
            else:
                # Already in new format
                processed['additional_skills'] = additional_skills
        else:
            processed['additional_skills'] = []

        # Copy other fields
        processed['analysis'] = skills_dict.get('analysis', {})
        processed['selected_at'] = skills_dict.get('selected_at', datetime.utcnow().isoformat())

        return processed

    def get_skills(self):
        """Get skills as dictionary with backward compatibility"""
        import json
        if not self.skills_data:
            return {}

        try:
            skills_data = json.loads(self.skills_data)

            # Ensure backward compatibility - convert new format to old format for some methods
            backward_compatible = {
                'hard_skills': [skill['name'] if isinstance(skill, dict) else skill for skill in skills_data.get('hard_skills', [])],
                'soft_skills': [skill['name'] if isinstance(skill, dict) else skill for skill in skills_data.get('soft_skills', [])],
                'additional_skills': [skill['name'] if isinstance(skill, dict) else skill for skill in skills_data.get('additional_skills', [])],
                'analysis': skills_data.get('analysis', {}),
                'selected_at': skills_data.get('selected_at')
            }

            return backward_compatible
        except:
            # Fallback for old format
            return json.loads(self.skills_data) if self.skills_data else {}

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'skills': self.get_skills(),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'cached_analysis': self.cached_analysis,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }

class QuizResponse(db.Model):
    """Store quiz responses for various assessments"""
    __tablename__ = 'quiz_responses'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    quiz_type = db.Column(db.String(50), nullable=False)  # learning_style, personality, skills, interests
    question_id = db.Column(db.String(50), nullable=False)
    response = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_responses(self, responses_dict):
        """Set responses from dictionary"""
        import json
        self.response = json.dumps(responses_dict, ensure_ascii=False)

    def get_responses(self):
        """Get responses as dictionary"""
        import json
        return json.loads(self.response) if self.response else {}


class AssessmentAttempt(db.Model):
    """Track assessment attempts per user"""
    __tablename__ = 'assessment_attempts'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    assessment_type = db.Column(db.String(50), nullable=False)
    attempted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class CareerRecommendation(db.Model):
    """Career recommendations for users"""
    __tablename__ = 'career_recommendations'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Recommendation data
    recommendation_data = db.Column(db.Text, nullable=False)  # JSON string
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_recommendation(self, rec_dict):
        """Set recommendation from dictionary"""
        import json
        self.recommendation_data = json.dumps(rec_dict, ensure_ascii=False)

    def get_recommendation(self):
        """Get recommendation as dictionary"""
        import json
        return json.loads(self.recommendation_data) if self.recommendation_data else {}

class Feedback(db.Model):
    """User feedback"""
    __tablename__ = 'feedback'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    feedback_type = db.Column(db.String(50), nullable=False)  # general, bug, feature_request
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, reviewed, resolved

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'feedback_type': self.feedback_type,
            'subject': self.subject,
            'message': self.message,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }


class StudyRecommendation(db.Model):
    """Study recommendations for users"""
    __tablename__ = 'study_recommendations'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Recommendation data
    recommendation_data = db.Column(db.Text, nullable=False)  # JSON string
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def set_recommendation(self, rec_dict):
        """Set recommendation from dictionary"""
        import json
        self.recommendation_data = json.dumps(rec_dict, ensure_ascii=False)

    def get_recommendation(self):
        """Get recommendation as dictionary"""
        import json
        return json.loads(self.recommendation_data) if self.recommendation_data else {}


class TokenBlocklist(db.Model):
    """Store revoked JWTs"""
    __tablename__ = 'token_blocklist'

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), nullable=False, index=True, unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    user_id = db.Column(db.Integer, nullable=True)
    token_type = db.Column(db.String(10), nullable=False, default='access')

    def __repr__(self):
        return f'<TokenBlocklist {self.jti}>'

class Admin(db.Model, UserMixin):
    """Admin users for system management"""
    __tablename__ = 'admins'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default='admin')  # admin, super_admin

    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    def set_password(self, password):
        """Set password hash"""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Check password against hash"""
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'role': self.role,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat(),
            'last_login': self.last_login.isoformat() if self.last_login else None
        }

    def get_id(self):
        """Return a Flask-Login compatible ID with admin prefix."""
        return f'admin:{self.id}'
