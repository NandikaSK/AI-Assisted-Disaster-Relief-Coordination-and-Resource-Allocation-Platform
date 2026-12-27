"""Validated web forms for account registration and sign-in."""

from __future__ import annotations

import re

from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp, ValidationError

from app.models.user import Role


PUBLIC_ROLE_CHOICES = (
    SelectChoice(Role.VOLUNTEER.value, "Volunteer"),
    SelectChoice(Role.NGO.value, "NGO Representative"),
    SelectChoice(Role.DONOR.value, "Donor"),
)


class RegistrationForm(FlaskForm):
    """Register public roles without allowing self-assigned authority access."""

    full_name = StringField("Full name", filters=[lambda value: (value or "").strip()],
                            validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField(
        "Contact number",
        validators=[
            DataRequired(),
            Regexp(r"^[0-9+() -]{7,20}$", message="Enter a valid contact number."),
        ],
    )
    role = SelectField("I am registering as", choices=PUBLIC_ROLE_CHOICES, validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=12, max=128)])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    submit = SubmitField("Create account")

    def validate_password(self, field: PasswordField) -> None:
        """Require a reasonably resilient password without storing it in the form."""
        value = field.data or ""
        if not re.search(r"[A-Z]", value) or not re.search(r"[a-z]", value) or not re.search(r"\d", value):
            raise ValidationError("Use uppercase, lowercase, and at least one number.")

    def validate_phone(self, field: StringField) -> None:
        digits = re.sub(r"[\s()-]", "", field.data or "")
        if not re.fullmatch(r"\+?[0-9]{7,15}", digits):
            raise ValidationError("Enter 7–15 digits with an optional leading +.")


class LoginForm(FlaskForm):
    """Sign in using a normalized email address and password."""

    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    remember_me = BooleanField("Keep me signed in on this device")
    submit = SubmitField("Sign in")
