from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm

from mailing.forms import StyleFormMixin
from users.models import User


class UserRegisterForm(StyleFormMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ("email", "avatar", "phone", "country", "password1", "password2")


class UserLoginForm(StyleFormMixin, AuthenticationForm):
    username = forms.EmailField(label="Email")


class UserProfileForm(StyleFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("email", "first_name", "last_name", "avatar", "phone", "country")


class CustomPasswordResetForm(StyleFormMixin, PasswordResetForm):
    pass
