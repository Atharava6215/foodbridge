from datetime import date

from flask_wtf import FlaskForm
from wtforms import DateField, DecimalField, IntegerField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError


class WastageForm(FlaskForm):
    record_date = DateField("Date", default=date.today, validators=[DataRequired()])
    meal_name = StringField("Meal name", validators=[DataRequired(), Length(min=2, max=120)])
    meals_prepared = IntegerField("Meals prepared", validators=[DataRequired(), NumberRange(min=0, max=100000)])
    meals_served = IntegerField("Meals served", validators=[DataRequired(), NumberRange(min=0, max=100000)])
    leftover_qty = DecimalField("Leftover quantity", places=2, default=0, validators=[NumberRange(min=0, max=100000)])
    discarded_qty = DecimalField("Discarded quantity", places=2, default=0, validators=[NumberRange(min=0, max=100000)])
    unit = SelectField("Unit", choices=[("kg", "kg"), ("litres", "litres"), ("plates", "plates")])
    reason = StringField("Reason for wastage", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save record")

    def validate_record_date(self, field):
        if field.data > date.today():
            raise ValidationError("Date cannot be in the future.")

    def validate_meals_served(self, field):
        prepared = self.meals_prepared.data
        if prepared is not None and field.data is not None and field.data > prepared:
            raise ValidationError("Meals served cannot be more than meals prepared.")