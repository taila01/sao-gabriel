from django.contrib.auth.hashers import make_password, check_password
from django.db import models

class Users(models.Model):
    id_users = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    birth = models.DateField() 
    cpf = models.CharField(max_length=11, unique=True)
    telephone = models.CharField(max_length=20, null=True, blank=True)
    email = models.CharField(max_length=50, unique=True)
    password = models.CharField(max_length=200)

    is_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    def get_session_auth_hash(self):
        from django.utils.crypto import salted_hmac
        return salted_hmac('sao_gabriel.store.session', self.password, algorithm='sha256').hexdigest()

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    class Meta:
        db_table = 'users'

class AuthRateLimit(models.Model):
    # O identificador é um HMAC; não guardamos IP ou e-mail em texto aberto.
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
