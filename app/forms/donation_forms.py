from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import BooleanField, DecimalField, SelectField, StringField, SubmitField
from wtforms.fields import DateTimeLocalField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.extensions import db
from app.models import FoodCategory
from app.services import donation_service

STORAGE = ["Room temperature", "Hot holding", "Refrigerated", "Frozen"]
UNITS = ["plates", "kg", "litres", "packets", "pieces"]


class DonationForm(FlaskForm):
    food_name = StringField("Food name", validators=[DataRequired(), Length(min=2, max=120)])
    category_id = SelectField("Category", coerce=int, choices=[], validators=[DataRequired()])
    food_type = SelectField("Food type", choices=[("Veg", "Veg"), ("Non-veg", "Non-veg")])
    quantity = DecimalField("Quantity", places=2, validators=[DataRequired(), NumberRange(min=0.01, max=10000)])
    unit = SelectField("Unit", choices=[(u, u) for u in UNITS])
    prepared_at = DateTimeLocalField("Preparation date and time", validators=[DataRequired()])
    pickup_deadline = DateTimeLocalField("Pickup deadline (food must be collected by)", validators=[DataRequired()])
    storage_condition = SelectField("Storage condition", choices=[(s, s) for s in STORAGE])
    allergen_info = StringField("Allergen information, if known", validators=[Optional(), Length(max=255)])
    packaging_info = StringField("Packaging information", validators=[Optional(), Length(max=255)])
    pickup_address = StringField("Pickup address", validators=[DataRequired(), Length(min=5, max=255)])
    pickup_from = DateTimeLocalField("Pickup window starts", validators=[DataRequired()])
    pickup_to = DateTimeLocalField("Pickup window ends", validators=[DataRequired()])
    image = FileField("Food photo (optional, max 2 MB)",
                      validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WEBP).")])
    confirm_safety = BooleanField(
        "I confirm this food is fresh, was stored as described above and is safe to eat.",
        validators=[DataRequired(message="You must confirm this before listing food.")])
    submit = SubmitField("List donation")

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators=extra_validators):
            return False
        category = db.session.get(FoodCategory, self.category_id.data)
        name = category.name if category else ""
        ok = True
        problems = donation_service.validate_times(
            self.prepared_at.data, self.pickup_deadline.data,
            self.pickup_from.data, self.pickup_to.data, name)
        for field_name, message in problems:
            field = getattr(self, field_name)
            field.errors = list(field.errors) + [message]
            ok = False
        return ok