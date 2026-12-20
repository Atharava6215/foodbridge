from datetime import date

from flask_wtf import FlaskForm
from wtforms import DateField, DecimalField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

UNITS = ["kg", "litres", "plates", "packets", "pieces"]


class RequestForm(FlaskForm):
    category_id = SelectField("Type of food", coerce=int, choices=[], validators=[DataRequired()])
    item_name = StringField("Item needed", validators=[DataRequired(), Length(min=2, max=120)])
    quantity = DecimalField("Quantity", places=2, validators=[DataRequired(), NumberRange(min=0.01, max=100000)])
    unit = SelectField("Unit", choices=[(u, u) for u in UNITS])
    priority = SelectField("Priority", choices=[("low", "Low"), ("medium", "Medium"),
                                                ("high", "High"), ("urgent", "Urgent")])
    required_by = DateField("Required by", validators=[DataRequired()])
    notes = StringField("Notes (optional)", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Post request")

    def validate_required_by(self, field):
        if field.data < date.today():
            from wtforms.validators import ValidationError
            raise ValidationError("Required date cannot be in the past.")