"""Request fields shared by browser intake and the persistence service."""

from flask_wtf import FlaskForm
from app.ml.priority import ACCESS, LABELS
from flask_wtf.file import FileField, FileRequired
from wtforms import (BooleanField, DecimalField, IntegerField, SelectField, SelectMultipleField, StringField,
                     TextAreaField)
from wtforms.validators import (DataRequired, InputRequired, Length, NumberRange,
                                Optional, Regexp, ValidationError)

DISTRICTS = ("Alappuzha Ernakulam Idukki Kannur Kasaragod Kollam Kottayam Kozhikode "
             "Malappuram Palakkad Pathanamthitta Thiruvananthapuram Thrissur Wayanad").split()
NEEDS = {"food": "Food (meals)", "water": "Water (litres)", "medical": "Medical aid (people)",
         "shelter": "Shelter (places)", "rescue": "Rescue (people)"}


def short_text(label, limit, field=StringField):
    return field(label, filters=[lambda s: s.strip() if s else s],
                 validators=[DataRequired(), Length(max=limit)])


def count(label, minimum=0):
    return IntegerField(label, default=minimum,
                        validators=[InputRequired(), NumberRange(min=minimum, max=2147483647)])


def coordinate(label, bound):
    def check(form, field):
        value = field.data
        if value is None or not value.is_finite() or not -bound <= value <= bound:
            raise ValidationError(f"Enter a number from {-bound} to {bound}.")
    return DecimalField(label, places=6, validators=[Optional(), check],
                        render_kw={"step": "any"})


class RequestForm(FlaskForm):
    affected_person_name = short_text("Affected person's name", 120)
    contact_number = StringField("Contact number", validators=[
        DataRequired(), Regexp(r"^\+?[0-9]{7,15}\Z", message="Use 7–15 digits, optionally starting with +.")])
    disaster_type = SelectField("Disaster type", choices=["Flood", "Landslide", "Storm", "Fire", "Other"])
    description = TextAreaField("Describe the emergency (or record a message)", validators=[Length(max=4000)])
    district = SelectField("District", choices=["", *DISTRICTS], validators=[DataRequired()])
    location_description = short_text("Place and nearest landmark", 255)
    accessibility = SelectField("Access to this location", choices=list(ACCESS), default="Unknown")
    latitude = coordinate("Latitude (if known)", 90)
    longitude = coordinate("Longitude (if known)", 180)
    people_affected = count("People affected", 1)
    trapped_count = count("People trapped")
    children_count = count("Children")
    elderly_count = count("Elderly people")
    other_vulnerable_count = count("Other vulnerable people (excluding children and elderly)")
    has_medical_emergency = BooleanField("Medical emergency")
    reported_severity = SelectField("Reported severity", choices=["", "Low", "Moderate", "High", "Critical"],
                                    validators=[DataRequired()])
    required_assistance = TextAreaField("Assistance details (or include in your recording)", validators=[Length(max=2000)])
    food = count(NEEDS["food"])
    water = count(NEEDS["water"])
    medical = count(NEEDS["medical"])
    shelter = count(NEEDS["shelter"])
    rescue = count(NEEDS["rescue"])
    image = FileField("Optional photo (JPEG or PNG)")
    voice = FileField("Voice message (PCM WAV, up to 60 seconds)", render_kw={"accept": ".wav,audio/wav"})

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        for field in (self.description, self.required_assistance):
            field.data = (field.data or "").strip()
            if not field.data and not self.voice.data:
                field.errors.append("Enter details here or attach a voice message.")
        if (self.latitude.data is None) != (self.longitude.data is None):
            self.latitude.errors.append("Supply both coordinates or leave both blank.")
        if self.trapped_count.data > self.people_affected.data:
            self.trapped_count.errors.append("Cannot exceed the number of people affected.")
        if self.children_count.data + self.elderly_count.data + self.other_vulnerable_count.data > self.people_affected.data:
            self.other_vulnerable_count.errors.append("The three demographic counts exceed the total.")
        if not any(self[key].data for key in NEEDS):
            self.food.errors.append("Enter a positive quantity for at least one assistance category.")
        return not self.errors


class ReviewForm(FlaskForm):
    status = SelectField("Next status", validators=[DataRequired()])
    note = TextAreaField("Reason or update for the reporter", filters=[lambda s: (s or "").strip()],
                         validators=[Length(max=1000)])

    def validate_note(self, field):
        if self.status.data in ("verified", "rejected") and not field.data:
            raise ValidationError("Enter a reason for the verification decision.")


class VoiceReportForm(FlaskForm):
    voice = FileField("Choose a WAV recording", validators=[FileRequired("Record or attach a voice message.")],
                      render_kw={"accept": ".wav,audio/wav"})
    latitude = coordinate("Latitude (optional)", 90)
    longitude = coordinate("Longitude (optional)", 180)

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators)
        if (self.latitude.data is None) != (self.longitude.data is None):
            self.latitude.errors.append("Supply both coordinates or leave both blank.")
            return False
        return valid


class VoiceNeedsForm(FlaskForm):
    categories = SelectMultipleField("Assistance heard in the recording",
                                     choices=list(NEEDS), validators=[DataRequired()])


class PriorityForm(FlaskForm):
    final_priority = SelectField("Priority to approve", choices=["", *LABELS], validators=[DataRequired()])
