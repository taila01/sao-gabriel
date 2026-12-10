from django.core.management.base import BaseCommand, CommandError
from users.models import Users


class Command(BaseCommand):
    help = 'Concede ou remove a permissão de administrador da loja por e-mail.'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('--revoke', action='store_true')

    def handle(self, *args, **options):
        users = Users.objects.filter(email__iexact=options['email'].strip())
        if users.count() != 1:
            raise CommandError('Informe o e-mail de uma única conta já cadastrada.')
        user = users.get()
        if not user.is_active and not options['revoke']:
            raise CommandError('Uma conta desativada não pode receber acesso administrativo.')
        user.is_admin = not options['revoke']
        user.save(update_fields=['is_admin'])
        self.stdout.write(self.style.SUCCESS('Permissão administrativa atualizada.'))
