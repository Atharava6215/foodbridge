from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields import DateTimeLocalField
from wtforms.validators import DataRequired, Length


class MenuForm(FlaskForm):
    title = StringField("Menu title", validators=[DataRequired(), Length(min=2, max=150)])
    menu_date = DateField("Menu date", validators=[DataRequired()])
    meal_type = SelectField("Meal", choices=[("breakfast", "Breakfast"), ("lunch", "Lunch"),
                                             ("dinner", "Dinner"), ("snack", "Snack")])
    poll_question = StringField("Poll question", default="What should tomorrow's menu be?",
                                validators=[DataRequired(), Length(max=255)])
    voting_start = DateTimeLocalField("Voting starts", validators=[DataRequired()])
    voting_end = DateTimeLocalField("Voting ends", validators=[DataRequired()])
    options_text = TextAreaField("Menu options (one per line)", validators=[DataRequired()])
    submit = SubmitField("Save menu")

    def option_list(self):
        seen, result = set(), []
        for line in (self.options_text.data or "").splitlines():
            name = line.strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                result.append(name)
        return result

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators=extra_validators)
        if not ok:
            return False
        if self.voting_end.data <= self.voting_start.data:
            self.voting_end.errors.append("Voting end must be after voting start.")
            ok = False
        options = self.option_list()
        if len(options) < 2:
            self.options_text.errors.append("Enter at least 2 different options.")
            ok = False
        elif len(options) > 10:
            self.options_text.errors.append("Maximum 10 options.")
            ok = False
        elif any(len(o) > 120 for o in options):
            self.options_text.errors.append("Each option must be 120 characters or less.")
            ok = False
        return ok