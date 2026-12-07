from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand

from mailing.models import Mailing, Recipient
from users.models import User


class Command(BaseCommand):
    help = "Создаёт группу 'Менеджер' и назначает ей необходимые права"

    def handle(self, *args, **options):
        manager_group, _ = Group.objects.get_or_create(name="Менеджер")

        mailing_ct = ContentType.objects.get_for_model(Mailing)
        recipient_ct = ContentType.objects.get_for_model(Recipient)
        user_ct = ContentType.objects.get_for_model(User)

        permissions = [
            Permission.objects.get(codename="view_mailing", content_type=mailing_ct),
            Permission.objects.get(codename="can_disable_mailing", content_type=mailing_ct),
            Permission.objects.get(codename="view_recipient", content_type=recipient_ct),
            Permission.objects.get(codename="view_user", content_type=user_ct),
            Permission.objects.get(codename="can_block_user", content_type=user_ct),
        ]

        manager_group.permissions.set(permissions)
        manager_group.save()
        self.stdout.write(self.style.SUCCESS("Группа 'Менеджер' успешно создана и настроена."))
