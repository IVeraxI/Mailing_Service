from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from mailing.models import Mailing
from mailing.services import send_mailing


class Command(BaseCommand):
    help = "Запускает рассылку по её ID через командную строку"

    def add_arguments(self, parser):
        parser.add_argument("mailing_id", type=int, help="ID рассылки")

    def handle(self, *args, **options):
        mailing_id = options["mailing_id"]
        try:
            mailing = Mailing.objects.get(pk=mailing_id)
        except Mailing.DoesNotExist as exc:
            raise CommandError(f"Рассылка с ID={mailing_id} не найдена.") from exc

        try:
            attempts = send_mailing(mailing)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc

        success_count = sum(1 for a in attempts if a.status == "Успешно")
        failed_count = len(attempts) - success_count
        self.stdout.write(
            self.style.SUCCESS(
                f"Рассылка #{mailing.pk} завершена. Успешно: {success_count}, не успешно: {failed_count}."
            )
        )
