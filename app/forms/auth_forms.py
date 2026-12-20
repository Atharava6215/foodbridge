"""Registration and login forms (Flask-WTF). Validation happens on the server."""
from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import (DataRequired, Email, EqualTo, Length, Optional,
                                Regexp, ValidationError)

from app.models import User

PHONE_RE = r"^[0-9+\-\s]{7,20}$"


class RegisterForm(FlaskForm):
    role = SelectField(
        "I am registering as",
        choices=[("donor", "Donor (I want to donate food)"),
                 ("beneficiary", "Beneficiary (I receive meals)"),
                 ("ngo", "NGO (organisation)")],
        validators=[DataRequired()],
    )
    full_name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=100)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )

    # Donor fields
    phone = StringField("Phone", validators=[Optional(), Regexp(PHONE_RE, message="Invalid phone number.")])
    address = StringField("Address", validators=[Optional(), Length(max=255)])

    # NGO fields
    org_name = StringField("Organisation name", validators=[Optional(), Length(max=150)])
    registration_no = StringField("Registration number", validators=[Optional(), Length(max=60)])
    city = StringField("City", validators=[Optional(), Length(max=80)])

    # Beneficiary field: filled in the route with approved NGOs
    ngo_id = SelectField("Your NGO", coerce=int, choices=[], validators=[Optional()])

    submit = SubmitField("Create account")

    def validate_email(self, field):
        email = field.data.strip().lower()
        if User.query.filter_by(email=email).first():
            raise ValidationError("This email is already registered.")

    def validate_password(self, field):
        pw = field.data or ""
        if not (any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)):
            raise ValidationError("Password must contain at least one letter and one digit.")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators=extra_validators)
        if not ok:
            return False
        if self.role.data == "ngo":
            if not (self.org_name.data or "").strip():
                self.org_name.errors.append("Organisation name is required for NGOs.")
                ok = False
            if not (self.phone.data or "").strip():
                self.phone.errors.append("Phone is required for NGOs.")
                ok = False
        if self.role.data == "beneficiary" and not self.ngo_id.data:
            self.ngo_id.errors.append("Please choose your NGO.")
            ok = False
        return ok

        

class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")