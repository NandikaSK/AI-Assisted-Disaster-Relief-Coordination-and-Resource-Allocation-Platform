"""Stock quantities and demand use a fixed unit for each category."""

from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import BooleanField, DecimalField, HiddenField, IntegerField, SelectField, StringField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Regexp, ValidationError
from wtforms.widgets import HiddenInput

from app.requests.forms import DISTRICTS, coordinate, short_text

CATALOG = {
    "food": ("Food", "meals"), "drinking_water": ("Drinking water", "litres"),
    "first_aid": ("First-aid kits", "kits"), "hygiene": ("Hygiene products", "kits"),
    "baby_supplies": ("Baby supplies", "packs"), "sanitary": ("Sanitary products", "packs"),
    "other": ("Other supplies", "items"),
    "medicines": ("Medicines", "packs"), "clothes": ("Clothes", "pieces"),
    "blankets": ("Blankets", "blankets"), "rescue_equipment": ("Rescue equipment", "items"),
    "shelter_materials": ("Temporary shelter materials", "kits"), "transportation": ("Transportation", "trips"),
}
SPECIFIC = {"first_aid", "hygiene", "baby_supplies", "sanitary", "other", "medicines", "clothes", "rescue_equipment", "shelter_materials", "transportation"}


def amount(label, minimum):
    def validate(form, field):
        value = field.data
        if (value is None or not value.is_finite() or not minimum <= value <= Decimal("9999999999.99")
                or value != value.quantize(Decimal("0.01"))):
            raise ValidationError("Enter a valid quantity with at most two decimal places.")
    return DecimalField(label, validators=[InputRequired(), validate], render_kw={"step": "0.01", "min": minimum})


class CategoryForm(FlaskForm):
    resource_type = SelectField("Category and unit", choices=[
        SelectChoice(kind, f"{label} ({unit})") for kind, (label, unit) in CATALOG.items()])
    specification = StringField("Item specification", filters=[lambda s: " ".join((s or "").casefold().split())],
                                validators=[Length(max=160)])

    def validate_specification(self, field):
        if self.resource_type.data in SPECIFIC and not field.data:
            raise ValidationError("Identify the item, pack size, kit contents or vehicle type.")
        if self.resource_type.data not in SPECIFIC:
            field.data = ""


class StockForm(FlaskForm):
    quantity = amount("Total quantity (including allocated stock)", 0)
    low_stock_threshold = amount("Low-stock threshold", 0)
    district = SelectField("Storage district", choices=[SelectChoice("", "Choose district"), *DISTRICTS],
                           validators=[DataRequired()])
    storage_location = short_text("Storage location or landmark", 255)
    latitude = coordinate("Latitude (optional)", 90)
    longitude = coordinate("Longitude (optional)", 180)
    offered = BooleanField("Available for allocation", default=True)

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators)
        # Optional coordinate fields skip inline validators when empty.
        if (self.latitude.data is None) != (self.longitude.data is None):
            self.longitude.errors = ["Enter both coordinates or leave both blank."]
            return False
        return valid


class RegisterStockForm(StockForm, CategoryForm):
    pass


class EditStockForm(StockForm):
    version = IntegerField(widget=HiddenInput(), validators=[InputRequired(), NumberRange(min=1)])


class NeedForm(CategoryForm):
    quantity = amount("Total quantity needed", 0)


class ConfirmForm(FlaskForm):
    quantity = amount("Quantity to allocate", Decimal("0.01"))
    operation_key = HiddenField(validators=[DataRequired(), Regexp(r"^[a-f0-9]{32}\Z")])
    expected_version = IntegerField(widget=HiddenInput(), validators=[InputRequired(), NumberRange(min=1)])
    expected_remaining = amount("Outstanding quantity", 0)
