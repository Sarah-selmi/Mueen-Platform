from flask import current_app
from flask_mail import Mail, Message

mail = Mail()

def init_mail(app):
    """Initialize mail service"""
    mail.init_app(app)

def send_verification_email(user_email, user_name, verification_token):
    """Send email verification link"""
    try:
        from flask import url_for

        verification_url = url_for('auth.verify_email', token=verification_token, _external=True)
        sender = current_app.config.get('MAIL_DEFAULT_SENDER') or current_app.config.get('MAIL_USERNAME')

        msg = Message(
            subject='Email Verification - Mueen Platform',
            recipients=[user_email],
            sender=sender,
            html=f'''
            <div dir="rtl" style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #007bff;">Email Verification</h2>
                <p>Hello {user_name},</p>
                <p>Thank you for signing up in Mueen Platform.</p>
                <p>Please click the link below to verify your email:</p>
                <p style="text-align: center; margin: 30px 0;">
                    <a href="{verification_url}"
                       style="background-color: #007bff; color: white; padding: 12px 24px;
                              text-decoration: none; border-radius: 5px; display: inline-block;">
                        Verify Email
                    </a>
                </p>
                <p>If you did not request this email, you can ignore it.</p>
                <p>Best regards,<br/>Mueen Platform Team</p>
            </div>
            '''
        )

        mail.send(msg)
        return True

    except Exception as e:
        if current_app.config.get('MAIL_SUPPRESS_SEND'):
            print(f"Email verification suppressed (MAIL_SUPPRESS_SEND): {e}")
            return True
        print(f"Error sending verification email: {e}")
        return False

def send_password_reset_email(user_email, user_name, reset_token):
    """Send password reset link"""
    try:
        from flask import url_for

        reset_url = url_for('auth.reset_password', token=reset_token, _external=True)
        sender = current_app.config.get('MAIL_DEFAULT_SENDER') or current_app.config.get('MAIL_USERNAME')

        msg = Message(
            subject='Password Reset - Mueen Platform',
            recipients=[user_email],
            sender=sender,
            html=f'''
            <div dir="rtl" style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #dc3545;">Password Reset</h2>
                <p>Hello {user_name},</p>
                <p>You have requested to reset your password in Mueen Platform.</p>
                <p>Please click the link below to create a new password:</p>
                <p style="text-align: center; margin: 30px 0;">
                    <a href="{reset_url}"
                       style="background-color: #dc3545; color: white; padding: 12px 24px;
                              text-decoration: none; border-radius: 5px; display: inline-block;">
                        Reset Password
                    </a>
                </p>
                <p><strong>Warning:</strong> This link is valid for one hour only.</p>
                <p>If you did not request password reset, you can ignore this email.</p>
                <p>Best regards,<br/>Mueen Platform Team</p>
            </div>
            '''
        )

        mail.send(msg)
        return True

    except Exception as e:
        if current_app.config.get('MAIL_SUPPRESS_SEND'):
            print(f"Password reset email suppressed (MAIL_SUPPRESS_SEND): {e}")
            return True
        print(f"Error sending password reset email: {e}")
        return False

def send_welcome_email(user_email, user_name):
    """Send welcome email after successful registration"""
    try:
        sender = current_app.config.get('MAIL_DEFAULT_SENDER') or current_app.config.get('MAIL_USERNAME')

        msg = Message(
            subject='Welcome to Mueen Platform',
            recipients=[user_email],
            sender=sender,
            html=f'''
            <div dir="rtl" style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #28a745;">Welcome to Mueen Platform!</h2>
                <p>Hello {user_name},</p>
                <p>Thank you for joining Mueen Platform, the academic and career guidance platform.</p>
                <p>With Mueen Platform, you can:</p>
                <ul>
                    <li>Discover personalized learning methods</li>
                    <li>Assess your personal traits</li>
                    <li>Get personalized career recommendations</li>
                    <li>Receive effective educational advice</li>
                </ul>
                <p>Start your educational and career journey today!</p>
                <p>Best regards,<br/>Mueen Platform Team</p>
            </div>
            '''
        )

        mail.send(msg)
        return True

    except Exception as e:
        print(f"Error sending welcome email: {e}")
        return False
