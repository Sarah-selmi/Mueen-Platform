"""
Skills Selection System - Direct Selection instead of Questions
"""
from flask import Blueprint, request, jsonify, render_template
from flask_login import login_required, current_user
from models import db, User, SkillProfile, QuizResponse
from data_loader import load_hard_skills, load_soft_skills, DataLoaderError
from services.gemini_service import generate_learning_resources
from assessment_limits import (
    get_attempt_status,
    ensure_within_limits,
    record_attempt,
    AssessmentLimitExceeded
)
import json
from datetime import datetime

skills_selection_bp = Blueprint('skills_selection', __name__)


class SkillsSelectionService:
    """Direct skills selection service"""

    def __init__(self):
        try:
            self.hard_skills = load_hard_skills()
            self.soft_skills = load_soft_skills()
        except DataLoaderError as exc:
            raise RuntimeError(str(exc)) from exc

        self.hard_lookup = {row.get('skill_name_en'): row for row in self.hard_skills}
        self.soft_lookup = {row.get('skill_name_en'): row for row in self.soft_skills}

    def get_grouped_skills(self):
        """Group skills by category"""
        hard_grouped = {}
        soft_grouped = {}

        for row in self.hard_skills:
            category = row.get('skill_category') or 'General'
            name = row.get('skill_name_en')
            if name:
                if category not in hard_grouped:
                    hard_grouped[category] = []
                hard_grouped[category].append(name)

        for row in self.soft_skills:
            category = row.get('skill_category') or 'General'
            name = row.get('skill_name_en')
            if name:
                if category not in soft_grouped:
                    soft_grouped[category] = []
                soft_grouped[category].append(name)

        return {
            'hard_skills': {k: sorted(set(v)) for k, v in hard_grouped.items()},
            'soft_skills': {k: sorted(set(v)) for k, v in soft_grouped.items()}
        }

    def analyze_skills_with_levels(self, hard_skills, soft_skills, additional_skills, language='en'):
        """Analyze selected skills with levels using Gemini"""
        all_skills = hard_skills + soft_skills + additional_skills

        if not all_skills:
            return self.get_empty_analysis(language)

        # Prepare skills data for AI
        skills_summary = {
            'hard_skills': hard_skills,
            'soft_skills': soft_skills,
            'additional_skills': additional_skills
        }

        is_arabic = language == 'ar'
        language_instruction = "Please provide all responses in Arabic language." if is_arabic else "Please provide all responses in English language."

        prompt = f"""
        Analyze the following skills with their proficiency levels for a student and provide detailed recommendations:

        Hard Skills: {', '.join([f"{skill['name']} ({skill['level']})" for skill in hard_skills])}
        Soft Skills: {', '.join([f"{skill['name']} ({skill['level']})" for skill in soft_skills])}
        Additional Skills: {', '.join([f"{skill['name']} ({skill['level']})" for skill in additional_skills])}

        Provide analysis in JSON format:
        {{
          "strengths": ["skill1", "skill2", ...],
          "weaknesses": ["skill1", "skill2", ...],
          "development_tips": ["tip1", "tip2", ...],
          "career_suggestions": ["suggestion1", "suggestion2", ...],
          "skill_level_insights": ["insight1", "insight2", ...],
          "summary": "overall analysis summary with level considerations"
        }}

        IMPORTANT: 
        - Consider skill levels (beginner, intermediate, advanced) in your analysis and provide level-specific advice.
        - {language_instruction}
        - Provide all responses in the requested language only.
        """

        try:
            result = generate_learning_resources(prompt)
            raw_text = result.get('raw_text', '')

            start = raw_text.find('{')
            end = raw_text.rfind('}')

            if start != -1 and end != -1:
                return json.loads(raw_text[start:end + 1])
        except:
            pass

        # Fallback analysis with level consideration
        return self.get_fallback_analysis_with_levels(hard_skills, soft_skills, additional_skills, language)

    def get_empty_analysis(self, language='en'):
        """Return empty analysis for no skills selected"""
        if language == 'ar':
            return {
                "strengths": [],
                "weaknesses": ["No skills selected"],
                "development_tips": ["Please select at least one skill to get personalized recommendations"],
                "career_suggestions": [],
                "skill_level_insights": [],
                "summary": "No skills selected for analysis."
            }
        else:
            return {
                "strengths": [],
                "weaknesses": ["No skills selected"],
                "development_tips": ["Please select at least one skill to get personalized recommendations"],
                "career_suggestions": [],
                "skill_level_insights": [],
                "summary": "No skills selected for analysis."
            }

    def get_fallback_analysis_with_levels(self, hard_skills, soft_skills, additional_skills, language='en'):
        """Enhanced fallback analysis considering skill levels"""

        # Count skills by level
        level_counts = {'beginner': 0, 'intermediate': 0, 'advanced': 0}
        for skill_list in [hard_skills, soft_skills, additional_skills]:
            for skill in skill_list:
                level = skill.get('level', 'intermediate')
                if level in level_counts:
                    level_counts[level] += 1

        if language == 'ar':
            # Generate level-specific insights in Arabic
            level_insights = []
            if level_counts['advanced'] > 0:
                level_insights.append(f"You have {level_counts['advanced']} advanced skills - excellent foundation for leadership roles")
            if level_counts['intermediate'] > 0:
                level_insights.append(f"You have {level_counts['intermediate']} intermediate skills - great potential for growth")
            if level_counts['beginner'] > 0:
                level_insights.append(f"You have {level_counts['beginner']} beginner skills - perfect starting point for development")

            return {
                "strengths": [skill['name'] for skill in hard_skills[:3]] + [skill['name'] for skill in soft_skills[:2]],
                "weaknesses": ["Advanced Project Management", "Data Analysis", "Technical Writing"],
                "development_tips": [
                    f"Focus on advancing your {level_counts['intermediate']} intermediate skills to expert level",
                    "Consider taking advanced courses in your strongest technical areas",
                    "Practice soft skills daily through team projects and presentations",
                    "Build a portfolio showcasing your advanced skills",
                    "Network with professionals in your field of expertise"
                ],
                "career_suggestions": [
                    "Senior Software Developer",
                    "Project Manager",
                    "Technical Lead",
                    "Data Analyst",
                    "Solutions Architect"
                ],
                "skill_level_insights": level_insights,
                "summary": f"Strong foundation with {level_counts['advanced']} advanced, {level_counts['intermediate']} intermediate, and {level_counts['beginner']} beginner skills. Focus on advancing intermediate skills and building expertise in specialized areas."
            }
        else:
            # Generate level-specific insights in English
            level_insights = []
            if level_counts['advanced'] > 0:
                level_insights.append(f"You have {level_counts['advanced']} advanced skills - excellent foundation for leadership roles")
            if level_counts['intermediate'] > 0:
                level_insights.append(f"You have {level_counts['intermediate']} intermediate skills - great potential for growth")
            if level_counts['beginner'] > 0:
                level_insights.append(f"You have {level_counts['beginner']} beginner skills - perfect starting point for development")

            return {
                "strengths": [skill['name'] for skill in hard_skills[:3]] + [skill['name'] for skill in soft_skills[:2]],
                "weaknesses": ["Advanced Project Management", "Data Analysis", "Technical Writing"],
                "development_tips": [
                    f"Focus on advancing your {level_counts['intermediate']} intermediate skills to expert level",
                    "Consider taking advanced courses in your strongest technical areas",
                    "Practice soft skills daily through team projects and presentations",
                    "Build a portfolio showcasing your advanced skills",
                    "Network with professionals in your field of expertise"
                ],
                "career_suggestions": [
                    "Senior Software Developer",
                    "Project Manager",
                    "Technical Lead",
                    "Data Analyst",
                    "Solutions Architect"
                ],
                "skill_level_insights": level_insights,
                "summary": f"Strong foundation with {level_counts['advanced']} advanced, {level_counts['intermediate']} intermediate, and {level_counts['beginner']} beginner skills. Focus on advancing intermediate skills and building expertise in specialized areas."
            }


service = SkillsSelectionService()
