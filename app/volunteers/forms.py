from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, SelectField, SelectMultipleField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, Regexp, ValidationError
from wtforms.fields.choices import SelectChoice

from app.requests.forms import DISTRICTS, coordinate, short_text
from .matching import GEAR, PROFILE_SKILLS, supported_categories


class ProfileForm(FlaskForm):
    full_name = short_text("Full name", 120)
    phone = StringField("Contact phone", validators=[DataRequired(), Regexp(
        r"^\+?[0-9]{7,15}\Z", message="Enter 7–15 digits with an optional leading +.")])
    district = SelectField("District", choices=["", *DISTRICTS], validators=[DataRequired()])
    location_description = short_text("Current location or landmark", 255)
    latitude = coordinate("Latitude (if known)", 90)
    longitude = coordinate("Longitude (if known)", 180)
    skills = SelectMultipleField("Skills", choices=sorted(set(PROFILE_SKILLS.values())))
    other_skills = TextAreaField("Additional service skills (one per line)", validators=[Length(max=1000)])
    assistance_categories = SelectMultipleField("Assistance categories", choices=[
        SelectChoice(key, f"{key.title()} — {skill}") for key, skill in PROFILE_SKILLS.items()],
                                               validators=[DataRequired()])
    experience_years = IntegerField("Years of experience", default=0,
                                    validators=[InputRequired(), NumberRange(min=0, max=100)])
    vehicle_information = StringField("Available vehicle (leave blank for none)",
                                      filters=[lambda s: s.strip() if s else None],
                                      validators=[Optional(), Length(max=255)])
    equipment = SelectMultipleField("Available equipment", choices=sorted(set(GEAR.values()) - {"Transport vehicle"}))
    is_available = BooleanField("Available for new assignments")
    workload_limit = IntegerField("Maximum simultaneous assignments", default=3,
                                  validators=[InputRequired(), NumberRange(min=1, max=20)])

    def additional_skills(self):
        return list(dict.fromkeys(line.strip() for line in (self.other_skills.data or "").splitlines()
                                  if line.strip()))

    def validate_other_skills(self, field):
        extra = self.additional_skills()
        if not self.skills.data and not extra:
            raise ValidationError("Choose a skill or enter an additional service skill.")
        if len(extra) > 12 or any(len(skill) > 80 for skill in extra):
            raise ValidationError("Enter up to 12 additional skills of at most 80 characters each.")

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators)
        if (self.longitude.data is None) != (self.latitude.data is None):
            self.longitude.errors.append("Enter both coordinates or leave both blank.")
            return False
        if (self.is_available.data and self.skills.data and self.assistance_categories.data
                and not supported_categories(self.skills.data, self.assistance_categories.data)):
            self.assistance_categories.errors.append("Select at least one assistance category that matches your skills.")
            return False
        return valid


class UpdateForm(FlaskForm):
    note = TextAreaField("Progress note", validators=[Length(max=1000)])
