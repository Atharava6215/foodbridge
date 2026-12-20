from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length


class ComplaintForm(FlaskForm):
    subject = StringField("Subject", validators=[DataRequired(), Length(min=3, max=150)])
    body = TextAreaField("Describe the problem", validators=[DataRequired(), Length(min=10, max=2000)])
    submit = SubmitField("Send")