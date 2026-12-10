from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.debug import sensitive_post_parameters

from .forms import LoginForm, RegisterForm
from .models import Users
from .security import allow_attempt, clear_account_attempts


@sensitive_post_parameters('password', 'password_confirm')
@require_http_methods(['GET', 'POST'])
def register_view(request):
    form = RegisterForm(request.POST if request.method == 'POST' else None)
    status = 200
    if request.method == 'POST':
        if not allow_attempt(request, 'register'):
            messages.error(request, 'Muitas tentativas de cadastro. Aguarde 15 minutos para tentar novamente.')
            status = 429
        elif form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                form.add_error(None, 'Não foi possível cadastrar com os dados informados. Confira o e-mail e o CPF.')
            else:
                messages.success(request, 'Cadastro realizado com sucesso! Entre na sua conta.')
                return redirect('users:login')
    response = render(request, 'users/register.html', {'form': form}, status=status)
    response['Cache-Control'] = 'no-store'
    if status == 429:
        response['Retry-After'] = '900'
    return response


@sensitive_post_parameters('password')
@require_http_methods(['GET', 'POST'])
def login_view(request):
    form = LoginForm(request.POST if request.method == 'POST' else None)
    status = 200
    if request.method == 'POST':
        # Mesmo formulários inválidos consomem limite por IP.
        email = str(request.POST.get('email', ''))[:254].strip().lower()
        if not allow_attempt(request, 'login', email):
            messages.error(request, 'Muitas tentativas de login. Aguarde 15 minutos para tentar novamente.')
            status = 429
        elif form.is_valid():
            users = list(Users.objects.filter(email__iexact=form.cleaned_data['email'])[:2])
            user = users[0] if len(users) == 1 else None
            password = form.cleaned_data['password']
            valid = user.check_password(password) if user else False
            if user is None:
                # Reduz diferença de tempo entre e-mail existente e inexistente.
                make_password(password)
            if valid and user.is_active:
                clear_account_attempts(request, form.cleaned_data['email'])
                if request.session.get('user_id') not in (None, user.pk):
                    request.session.flush()
                else:
                    request.session.cycle_key()
                request.session['user_id'] = user.pk
                request.session['user_name'] = user.name
                request.session['store_auth_hash'] = user.get_session_auth_hash()
                request.session.set_expiry(8 * 60 * 60)
                rotate_token(request)
                messages.success(request, f'Bem-vindo(a), {user.name}!')
                return redirect('dashboard' if user.is_admin else 'store:index')
            messages.error(request, 'E-mail ou senha inválidos.')
        else:
            messages.error(request, 'E-mail ou senha inválidos.')
    response = render(request, 'users/login.html', {'form': form}, status=status)
    response['Cache-Control'] = 'no-store'
    if status == 429:
        response['Retry-After'] = '900'
    return response


def perfil_view(request):
    if not request.store_user:
        messages.info(request, 'Faça login para acessar o perfil.')
        return redirect('users:login')
    response = render(request, 'users/perfil.html', {'user': request.store_user})
    response['Cache-Control'] = 'no-store'
    return response


@require_POST
def logout_view(request):
    request.session.flush()
    messages.info(request, 'Você saiu da sua conta.')
    return redirect('users:login')


def home_view(request):
    return redirect('store:index')


def carrinho_view(request):
    return redirect('store:carrinho')


def sobre_nos_view(request):
    return render(request, 'users/sobre_nos.html')
