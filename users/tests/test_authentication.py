from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from users.forms import RegisterForm
from users.models import AuthRateLimit, Users


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class StoreAuthenticationTests(TestCase):
    password = 'UmCafeForte!2026'

    def create_user(self, **kwargs):
        values = dict(name='Pessoa de Teste', birth='1990-01-01', cpf='52998224725',
                      telephone='11999999999', email='pessoa@example.invalid')
        values.update(kwargs)
        user = Users(**values)
        user.set_password(self.password)
        user.save()
        return user

    def login(self, client=None, **kwargs):
        return (client or self.client).post('/users/login/', {
            'email': kwargs.get('email', 'pessoa@example.invalid'),
            'password': kwargs.get('password', self.password),
        })

    def registration(self, **kwargs):
        values = dict(name='Outra Pessoa', birth='1995-05-06', cpf='529.982.247-25',
                      telephone='(11) 99999-9999', email='Outra@Example.Invalid',
                      password=self.password, password_confirm=self.password)
        values.update(kwargs)
        return values

    def test_registration_hashes_password_and_ignores_privilege_fields(self):
        data = self.registration(is_admin='true', is_active='false')
        with patch('builtins.print') as output:
            response = self.client.post('/users/register/', data)
        self.assertRedirects(response, '/users/login/')
        user = Users.objects.get()
        self.assertEqual(user.email, 'outra@example.invalid')
        self.assertEqual(user.cpf, '52998224725')
        self.assertNotEqual(user.password, self.password)
        self.assertTrue(user.check_password(self.password))
        self.assertFalse(user.is_admin)
        self.assertTrue(user.is_active)
        output.assert_not_called()

    def test_rejects_weak_and_invalid_registration(self):
        for values in [dict(password='1', password_confirm='1'), dict(cpf='00000000000'),
                       dict(email='email-invalido'), dict(cpf='52998224724'),
                       dict(birth='2999-01-01'), dict(telephone='123'),
                       dict(password_confirm='outra-senha')]:
            with self.subTest(values=list(values)):
                self.assertFalse(RegisterForm(self.registration(**values)).is_valid())

    def test_rejects_duplicate_email_ignoring_case(self):
        self.create_user(email='Pessoa@Example.Invalid')
        self.assertFalse(RegisterForm(self.registration(email='pessoa@example.invalid')).is_valid())

    def test_valid_login_rotates_key_preserves_guest_cart_and_hashes_session(self):
        user = self.create_user()
        session = self.client.session
        session['carrinho'] = {'1': {'quantidade': 1}}
        session.save()
        previous_key = session.session_key
        response = self.login(email='PESSOA@EXAMPLE.INVALID')
        self.assertRedirects(response, '/')
        self.assertNotEqual(previous_key, self.client.session.session_key)
        self.assertEqual(self.client.session['carrinho'], {'1': {'quantidade': 1}})
        self.assertEqual(self.client.session['store_auth_hash'], user.get_session_auth_hash())
        self.assertEqual(self.client.get('/users/perfil/').status_code, 200)

    def test_unknown_user_and_wrong_password_receive_same_message(self):
        self.create_user()
        responses = [self.login(email='desconhecido@example.invalid'), self.login(password='errada')]
        for response in responses:
            self.assertContains(response, 'E-mail ou senha inválidos.')
            self.assertNotIn('user_id', self.client.session)

    def test_fifth_failure_blocks_the_next_attempt_until_window_expires(self):
        self.create_user()
        for _ in range(5):
            self.assertEqual(self.login(password='errada').status_code, 200)
        self.assertEqual(self.login().status_code, 429)
        AuthRateLimit.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.login().status_code, 302)

    def test_throttle_is_shared_by_different_clients_with_same_ip(self):
        self.create_user()
        for _ in range(5):
            self.login(password='errada')
        self.assertEqual(self.login(client=Client()).status_code, 429)

    def test_success_clears_only_the_account_counter(self):
        self.create_user()
        for _ in range(4):
            self.login(password='errada')
        self.assertEqual(self.login().status_code, 302)
        self.client.post('/users/logout/')
        self.assertEqual(self.login().status_code, 302)

    def test_registration_is_rate_limited(self):
        for _ in range(8):
            self.assertEqual(self.client.post('/users/register/', {}).status_code, 200)
        self.assertEqual(self.client.post('/users/register/', {}).status_code, 429)

    def test_first_registered_user_has_no_admin_access(self):
        user = self.create_user()
        self.assertFalse(user.is_admin)
        self.login()
        for url in ['/app_admin/dashboard/', '/app_admin/products/', '/app_admin/products/create/',
                    '/app_admin/products/edit/1/', '/app_admin/products/delete/1/']:
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {}).status_code, 403)

    def test_anonymous_admin_request_redirects_instead_of_500(self):
        self.assertRedirects(self.client.get('/app_admin/dashboard/'), '/users/login/')

    def test_explicit_admin_can_access_dashboard(self):
        self.create_user(is_admin=True)
        self.assertRedirects(self.login(), '/app_admin/dashboard/')
        self.assertEqual(self.client.get('/app_admin/dashboard/').status_code, 200)

    def test_revoked_admin_permission_takes_effect_without_new_login(self):
        user = self.create_user(is_admin=True)
        self.login()
        Users.objects.filter(pk=user.pk).update(is_admin=False)
        self.assertEqual(self.client.get('/app_admin/dashboard/').status_code, 403)

    def test_admin_privilege_can_be_explicitly_granted_and_revoked_by_command(self):
        user = self.create_user()
        call_command('set_store_admin', user.email, stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.is_admin)
        call_command('set_store_admin', user.email, revoke=True, stdout=StringIO())
        user.refresh_from_db()
        self.assertFalse(user.is_admin)

    def test_unsigned_legacy_session_cannot_access_profile_or_admin(self):
        user = self.create_user(is_admin=True)
        session = self.client.session
        session['user_id'] = user.pk
        session.save()
        self.assertRedirects(self.client.get('/users/perfil/'), '/users/login/')
        self.assertNotIn('user_id', self.client.session)

    def test_password_change_invalidates_session(self):
        user = self.create_user()
        self.login()
        user.set_password('NovaSenhaForte!2026')
        user.save()
        self.assertRedirects(self.client.get('/users/perfil/'), '/users/login/')

    def test_disabled_account_cannot_login_and_existing_session_is_invalidated(self):
        user = self.create_user()
        self.login()
        Users.objects.filter(pk=user.pk).update(is_active=False)
        self.assertRedirects(self.client.get('/users/perfil/'), '/users/login/')
        self.assertNotIn('user_id', self.client.session)
        self.assertContains(self.login(), 'E-mail ou senha inválidos.')

    def test_logout_requires_post_and_clears_session(self):
        self.create_user()
        self.login()
        self.assertEqual(self.client.get('/users/logout/').status_code, 405)
        self.client.post('/users/logout/')
        self.assertNotIn('user_id', self.client.session)

    def test_csrf_is_required_for_login_registration_logout_and_admin_delete(self):
        client = Client(enforce_csrf_checks=True)
        for url in ['/users/login/', '/users/register/', '/users/logout/']:
            self.assertEqual(client.post(url, {}).status_code, 403)
        user = self.create_user(is_admin=True)
        session = client.session
        session['user_id'] = user.pk
        session['store_auth_hash'] = user.get_session_auth_hash()
        session.save()
        self.assertEqual(client.post('/app_admin/products/delete/1/').status_code, 403)
        self.assertEqual(client.get('/app_admin/products/delete/1/').status_code, 405)

    def test_login_rotates_csrf_token(self):
        self.create_user()
        self.client.get('/users/login/')
        previous = self.client.cookies['csrftoken'].value
        self.login()
        self.assertNotEqual(previous, self.client.cookies['csrftoken'].value)

    def test_private_pages_are_not_cacheable(self):
        self.create_user()
        self.login()
        self.assertIn('no-store', self.client.get('/users/perfil/')['Cache-Control'])

    def test_corrupted_session_id_is_rejected_without_500(self):
        session = self.client.session
        session['user_id'] = 'invalid'
        session['store_auth_hash'] = 'invalid'
        session.save()
        self.assertRedirects(self.client.get('/users/perfil/'), '/users/login/')

    def test_admin_can_return_from_store_to_panel_without_customer_cart(self):
        self.create_user(is_admin=True)
        self.login()
        response = self.client.get('/')
        self.assertContains(response, 'Painel administrativo')
        self.assertContains(response, 'href="/app_admin/products/create/"')
        self.assertNotContains(response, 'aria-label="Minha sacola"')
        self.assertNotContains(response, 'href="/carrinho/"')
        profile = self.client.get('/users/perfil/')
        self.assertContains(profile, 'Voltar ao painel')
        self.assertNotContains(profile, 'Minhas assinaturas')

    def test_customer_navigation_keeps_cart_without_admin_shortcuts(self):
        self.create_user()
        self.login()
        response = self.client.get('/')
        self.assertContains(response, 'aria-label="Minha sacola"')
        self.assertNotContains(response, 'sg-admin-return"')
        self.assertNotContains(response, 'href="/app_admin/products/create/"')

    def test_admin_product_preview_has_management_instead_of_purchase_actions(self):
        from product.models import Product
        product = Product.objects.create(name='Café de teste', description='Em grãos', price=35, fk_category_id=1)
        self.create_user(is_admin=True)
        self.login()
        detail = self.client.get(f'/products/{product.pk}/')
        self.assertContains(detail, 'Gerenciar produtos')
        self.assertNotContains(detail, 'href="/carrinho/')
        catalog = self.client.get('/products/')
        self.assertContains(catalog, 'Ver detalhes')
        self.assertNotContains(catalog, 'href="/carrinho/')
