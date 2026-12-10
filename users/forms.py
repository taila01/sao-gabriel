import re
from datetime import date

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import Users


class RegisterForm(forms.ModelForm):
    email = forms.EmailField(max_length=50, label='E-mail')
    cpf = forms.CharField(max_length=14, label='CPF')
    password = forms.CharField(max_length=128, strip=False, widget=forms.PasswordInput(), label='Senha')
    password_confirm = forms.CharField(max_length=128, strip=False, widget=forms.PasswordInput(), label='Confirme a senha')

    class Meta:
        model = Users
        fields = ['name', 'birth', 'cpf', 'telephone', 'email', 'password']
        labels = {'name': 'Nome completo', 'birth': 'Data de nascimento', 'telephone': 'Telefone'}
        widgets = {'birth': forms.DateInput(attrs={'type': 'date'}), 'telephone': forms.TextInput(attrs={'type': 'tel', 'placeholder': 'DDD + número'})}

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if Users.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Já existe um cadastro com este e-mail.')
        return email

    def clean_cpf(self):
        raw = self.cleaned_data['cpf']
        if re.search(r'[^0-9.\-\s]', raw):
            raise forms.ValidationError('Informe um CPF válido.')
        cpf = re.sub(r'\D', '', raw)
        if len(cpf) != 11 or len(set(cpf)) == 1:
            raise forms.ValidationError('Informe um CPF válido.')
        for length in (9, 10):
            digit = (sum(int(cpf[index]) * (length + 1 - index) for index in range(length)) * 10 % 11) % 10
            if digit != int(cpf[length]):
                raise forms.ValidationError('Informe um CPF válido.')
        return cpf

    def clean_birth(self):
        birth = self.cleaned_data['birth']
        if birth > date.today():
            raise forms.ValidationError('A data de nascimento não pode estar no futuro.')
        return birth

    def clean_telephone(self):
        value = self.cleaned_data.get('telephone') or ''
        if not value:
            return value
        if re.search(r'[^0-9+()\-\s]', value):
            raise forms.ValidationError('Informe um telefone válido com DDD.')
        digits = re.sub(r'\D', '', value)
        if len(digits) in (12, 13) and digits.startswith('55'):
            digits = digits[2:]
        if len(digits) not in (10, 11):
            raise forms.ValidationError('Informe um telefone válido com DDD.')
        return digits

    def clean(self):
        data = super().clean()
        password = data.get('password')
        if password and password != data.get('password_confirm'):
            self.add_error('password_confirm', 'As senhas não coincidem.')
        if password:
            candidate = Users(name=data.get('name', ''), email=data.get('email', ''))
            try:
                validate_password(password, user=candidate)
            except ValidationError as error:
                self.add_error('password', error)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(max_length=50, label='E-mail')
    password = forms.CharField(max_length=128, strip=False, widget=forms.PasswordInput(), label='Senha')

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()
