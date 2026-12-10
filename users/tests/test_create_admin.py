from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from users.models import Users


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CreateStoreAdminTests(TestCase):
    def run_command(self, password='CafeSeguro!2026', cpf='52998224725'):
        output = StringIO()
        with patch('builtins.input', side_effect=['Pessoa de Teste', 'admin@example.invalid', cpf, '1990-01-01', '11999999999']), patch('getpass.getpass', side_effect=[password, password]):
            call_command('create_store_admin', stdout=output)
        return output.getvalue()

    def test_creates_explicit_admin_with_hashed_password_without_printing_it(self):
        output = self.run_command()
        user = Users.objects.get()
        self.assertTrue(user.is_admin)
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password('CafeSeguro!2026'))
        self.assertNotIn('CafeSeguro!2026', output)
        self.assertNotIn('52998224725', output)

    def test_invalid_cpf_creates_no_account(self):
        with self.assertRaises(CommandError):
            self.run_command(cpf='00000000000')
        self.assertFalse(Users.objects.exists())

    def test_weak_password_creates_no_account(self):
        with self.assertRaises(CommandError):
            self.run_command(password='1')
        self.assertFalse(Users.objects.exists())

    def test_existing_customer_is_not_modified(self):
        self.run_command()
        user = Users.objects.get()
        user.is_admin = False
        user.save()
        original = user.password
        with self.assertRaises(CommandError):
            self.run_command(password='OutraSenha!2026')
        user.refresh_from_db()
        self.assertFalse(user.is_admin)
        self.assertEqual(user.password, original)
        self.assertEqual(Users.objects.count(), 1)
