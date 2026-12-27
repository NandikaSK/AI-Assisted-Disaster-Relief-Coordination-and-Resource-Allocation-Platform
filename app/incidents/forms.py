"""Public-safe incident descriptions and attributed authority inputs."""

from datetime import datetime, timezone

from flask_wtf import FlaskForm
from wtforms import (
    DateTimeLocalField,
    IntegerField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import (
    InputRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from app.requests.forms import DISTRICTS, coordinate, short_text
from app.resources.forms import CATALOG, amount

SEVERITIES = ("critical", "high", "medium", "low")
IMPACT = {
    "affected": "People affected",
    "households": "Affected households",
    "injured": "People injured",
    "fatalities": "Confirmed fatalities",
    "missing": "Missing people",
    "stranded": "Stranded people",
    "rescue": "People requiring rescue",
    "rescued": "People rescued",
    "displaced": "Displaced people",
    "shelter": "People requiring temporary shelter",
    "children": "Children affected",
    "elderly": "Older people affected",
    "vulnerable": "Other vulnerable people",
}
from app.volunteers.matching import STAFF


class IncidentForm(FlaskForm):
    name = short_text("Incident name", 140)
    disaster_type = SelectField("Disaster type", choices=["Flood", "Landslide", "Storm", "Fire", "Other"])
    district = SelectField("District", choices=DISTRICTS)
    location = short_text("Public area or landmark", 160)
    latitude = coordinate("Incident latitude", 90)
    longitude = coordinate("Incident longitude", 180)
    description = short_text("Public incident description", 2000, TextAreaField)
    situation = short_text("Current situation", 1000, TextAreaField)
    accessibility = short_text("Area accessibility", 180)
    reported_at = DateTimeLocalField(
        "Reported at (UTC)", validators=[InputRequired()], default=lambda: datetime.now(timezone.utc)
    )
    severity = SelectField("Authority assessment of severity", choices=SEVERITIES)
    status = SelectField("Operational status", choices=["active", "monitoring", "resolved"])
    source = short_text("Public information source", 200)

    def validate_reported_at(self, field):
        if field.data and field.data.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc):
            raise ValidationError("Enter a reporting time in the past or present (UTC).")

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators)
        if (self.latitude.data is None) != (self.longitude.data is None):
            self.longitude.errors = ["Supply both coordinates or leave both blank."]
            return False
        return valid


class ImpactForm(FlaskForm):
    confidence = SelectField("Assessment status", choices=["reported", "verified"])
    source = short_text("Assessment source", 200)


for key, label in IMPACT.items():
    setattr(
        ImpactForm, key, IntegerField(label, validators=[Optional(), NumberRange(min=0, max=2147483647)])
    )


class SupplyForm(FlaskForm):
    category = SelectField(
        "Resource and unit",
        choices=[SelectChoice(key, f"{name} ({unit})") for key, (name, unit) in CATALOG.items()],
    )
    specification = StringField("Item specification", validators=[Length(max=160)])
    quantity = amount("Additional incident requirement (excluding linked requests)", 0)
    urgency = SelectField("Urgency", choices=SEVERITIES)


class StaffingForm(FlaskForm):
    category = SelectField("Volunteer category", choices=list(STAFF))
    quantity = IntegerField(
        "Required volunteers", validators=[InputRequired(), NumberRange(min=0, max=100000)]
    )
    urgency = SelectField("Urgency", choices=SEVERITIES)
