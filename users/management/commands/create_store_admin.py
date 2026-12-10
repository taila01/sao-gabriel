import getpass
import warnings

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils import translation

from users.forms import RegisterForm
from users.models import Users


class Command(BaseCommand):
    help = 'Cria uma conta administrativa da loja com senha oculta e validação de cadastro.'
    requires_migrations_checks = True

    def handle(self, *args, **options):
        database = settings.DATABASES['default']
        self.stdout.write(f"Banco de destino: {database.get('HOST') or 'local'} / {database['NAME']}")
        try:
            name = input('Nome completo: ').strip()
            email = input('E-mail: ').strip().lower()
            if Users.objects.filter(email__iexact=email).exists():
                raise CommandError('Este e-mail já está cadastrado. Use set_store_admin para conceder a permissão.')
            data = {
                'name': name,
                'email': email,
                'cpf': input('CPF: ').strip(),
                'birth': input('Nascimento (AAAA-MM-DD): ').strip(),
                'telephone': input('Telefone com DDD (opcional): ').strip(),
            }
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                data['password'] = getpass.getpass('Senha: ')
                data['password_confirm'] = getpass.getpass('Confirme a senha: ')
        except (EOFError, KeyboardInterrupt):
            raise CommandError('Criação cancelada. Nenhuma conta foi criada.') from None
        except getpass.GetPassWarning:
            raise CommandError('Execute em um terminal interativo para ocultar a senha.') from None

        with translation.override('pt-br'):
            form = RegisterForm(data)
            if not form.is_valid():
                errors = []
                for field, messages in form.errors.items():
                    label = form.fields[field].label if field in form.fields else 'Cadastro'
                    errors.extend(f'{label}: {message}' for message in messages)
                raise CommandError('\n'.join(errors))
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.is_admin = True
                    user.save()
            except IntegrityError:
                raise CommandError('Já existe um cadastro com os dados informados. Nenhuma conta foi alterada.') from None
        self.stdout.write(self.style.SUCCESS('Conta administrativa criada com sucesso. Você já pode entrar na loja.'))
