from datetime import timedelta
from functools import wraps

from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import AuthRateLimit, Users


class StoreAuthenticationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.store_user = None
        user_id = request.session.get('user_id')
        if user_id is not None:
            valid_id = isinstance(user_id, int) and not isinstance(user_id, bool) and 0 < user_id < 2**63
            user = Users.objects.filter(pk=user_id, is_active=True).first() if valid_id else None
            signature = request.session.get('store_auth_hash', '')
            if user and isinstance(signature, str) and constant_time_compare(signature, user.get_session_auth_hash()):
                request.store_user = user
            else:
                # Sessões antigas sem assinatura precisam autenticar de novo.
                request.session.flush()
        response = self.get_response(request)
        if request.store_user:
            response['Cache-Control'] = 'private, no-store'
        return response


def store_admin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.store_user:
            return redirect('users:login')
        if not request.store_user.is_admin:
            return HttpResponseForbidden('Acesso restrito à administração.')
        return view(request, *args, **kwargs)
    return wrapped


def attempt_key(scope, value):
    return salted_hmac('sao_gabriel.auth.throttle', scope + ':' + value, algorithm='sha256').hexdigest()


def allow_attempt(request, scope, email=''):
    """Reservas atômicas por IP e por IP/e-mail, compartilhadas entre workers."""
    ip = request.META.get('REMOTE_ADDR', '')
    limits = [(attempt_key(scope + ':ip', ip), 30 if scope == 'login' else 8)]
    if email:
        limits.append((attempt_key(scope + ':account', ip + ':' + email), 5))
    now = timezone.now()
    with transaction.atomic():
        # Remoção periódica e limitada de registros já expirados.
        expired = list(AuthRateLimit.objects.filter(expires_at__lte=now).values_list('key', flat=True)[:50])
        if expired:
            AuthRateLimit.objects.filter(key__in=expired, expires_at__lte=now).delete()
        rows = []
        for key, limit in limits:
            AuthRateLimit.objects.get_or_create(key=key, defaults={'expires_at': now + timedelta(minutes=15)})
            row = AuthRateLimit.objects.select_for_update().get(key=key)
            if row.expires_at <= now:
                row.attempts = 0
                row.expires_at = now + timedelta(minutes=15)
            if row.attempts >= limit:
                return False
            rows.append(row)
        for row in rows:
            row.attempts += 1
            row.save(update_fields=['attempts', 'expires_at'])
    return True


def clear_account_attempts(request, email):
    ip = request.META.get('REMOTE_ADDR', '')
    AuthRateLimit.objects.filter(key=attempt_key('login:account', ip + ':' + email)).delete()
