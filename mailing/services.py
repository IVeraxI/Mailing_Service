from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.utils import timezone

from mailing.models import Mailing, MailingAttempt, Recipient


def get_cached_recipients_count():
    if not settings.CACHE_ENABLED:
        return Recipient.objects.count()

    key = "recipients_count"
    count = cache.get(key)
    if count is None:
        count = Recipient.objects.count()
        cache.set(key, count, 60 * 10)
    return count


def get_cached_mailings(user):
    if not settings.CACHE_ENABLED:
        qs = Mailing.objects.select_related("message", "owner").prefetch_related("recipients")
        if user.is_authenticated and (user.is_superuser or user.has_perm("mailing.view_mailing")):
            return list(qs)
        if user.is_authenticated:
            return list(qs.filter(owner=user))
        return []

    role_key = "manager" if (user.is_authenticated and (user.is_superuser or user.has_perm("mailing.view_mailing"))) else f"user_{user.pk}"
    key = f"mailings_{role_key}"
    mailings = cache.get(key)
    if mailings is None:
        qs = Mailing.objects.select_related("message", "owner").prefetch_related("recipients")
        if user.is_authenticated and (user.is_superuser or user.has_perm("mailing.view_mailing")):
            mailings = list(qs)
        elif user.is_authenticated:
            mailings = list(qs.filter(owner=user))
        else:
            mailings = []
        cache.set(key, mailings, 60 * 10)
    return mailings


def invalidate_mailing_cache(user=None):
    if not settings.CACHE_ENABLED:
        return
    cache.delete("recipients_count")
    cache.delete("mailings_manager")
    if user and user.pk:
        cache.delete(f"mailings_user_{user.pk}")


def send_mailing(mailing: Mailing):
    now = timezone.now()
    if not (mailing.start_time <= now <= mailing.end_time):
        raise ValidationError(
            "Отправка рассылки доступна только в период между временем начала и окончания."
        )

    recipients = list(mailing.recipients.all())
    if not recipients:
        raise ValidationError("У рассылки нет ни одного получателя.")

    attempts = []
    for recipient in recipients:
        try:
            sent_count = send_mail(
                subject=mailing.message.subject,
                message=mailing.message.body,
                from_email=None,
                recipient_list=[recipient.email],
                fail_silently=False,
            )
            if sent_count > 0:
                attempts.append(
                    MailingAttempt(
                        mailing=mailing,
                        status=MailingAttempt.STATUS_SUCCESS,
                        server_response=f"Письмо успешно отправлено на {recipient.email}",
                    )
                )
            else:
                attempts.append(
                    MailingAttempt(
                        mailing=mailing,
                        status=MailingAttempt.STATUS_FAILED,
                        server_response=f"Почтовый сервер не принял письмо для {recipient.email}",
                    )
                )
        except Exception as exc:
            attempts.append(
                MailingAttempt(
                    mailing=mailing,
                    status=MailingAttempt.STATUS_FAILED,
                    server_response=str(exc)[:1000],
                )
            )

    MailingAttempt.objects.bulk_create(attempts)
    mailing.update_status()
    invalidate_mailing_cache(mailing.owner)
    return attempts
