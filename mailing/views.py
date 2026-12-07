from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import cache_page
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from mailing.forms import MailingForm, MessageForm, RecipientForm
from mailing.models import Mailing, MailingAttempt, Message, Recipient
from mailing.services import (
    get_cached_mailings,
    get_cached_recipients_count,
    invalidate_mailing_cache,
    send_mailing,
)


@method_decorator(cache_page(60 * 5), name="dispatch")
class HomeView(TemplateView):
    template_name = "mailing/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        mailings = Mailing.objects.all()
        for mailing in mailings:
            mailing.update_status()

        total_mailings = Mailing.objects.count()
        active_mailings = Mailing.objects.filter(
            start_time__lte=now,
            end_time__gte=now,
            status=Mailing.STATUS_RUNNING,
        ).count()
        unique_recipients = get_cached_recipients_count()

        attempts_qs = MailingAttempt.objects.all()
        user = self.request.user
        if user.is_authenticated and not user.is_staff and not user.has_perm("mailing.view_mailing"):
            attempts_qs = attempts_qs.filter(mailing__owner=user)

        success_attempts = attempts_qs.filter(status=MailingAttempt.STATUS_SUCCESS).count()
        failed_attempts = attempts_qs.filter(status=MailingAttempt.STATUS_FAILED).count()

        context.update(
            {
                "total_mailings": total_mailings,
                "active_mailings": active_mailings,
                "unique_recipients": unique_recipients,
                "success_attempts": success_attempts,
                "failed_attempts": failed_attempts,
                "total_sent_messages": success_attempts,
            }
        )
        return context


class OwnerQuerysetMixin(LoginRequiredMixin):
    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if user.is_superuser or user.has_perm("mailing.view_mailing"):
            return queryset
        return queryset.filter(owner=user)


class OwnerRequiredMixin(LoginRequiredMixin):
    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        user = self.request.user
        if not user.is_superuser and obj.owner != user:
            raise PermissionDenied("Управлять этим объектом может только его владелец.")
        return obj


# --- Получатели ---
class RecipientListView(OwnerQuerysetMixin, ListView):
    model = Recipient
    template_name = "mailing/recipient_list.html"
    context_object_name = "recipients"


class RecipientCreateView(LoginRequiredMixin, CreateView):
    model = Recipient
    form_class = RecipientForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:recipient_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Добавить получателя"
        return context

    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        invalidate_mailing_cache(self.request.user)
        return response


class RecipientUpdateView(OwnerRequiredMixin, UpdateView):
    model = Recipient
    form_class = RecipientForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:recipient_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Редактировать получателя"
        return context


class RecipientDeleteView(OwnerRequiredMixin, DeleteView):
    model = Recipient
    template_name = "mailing/confirm_delete.html"
    success_url = reverse_lazy("mailing:recipient_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        invalidate_mailing_cache(self.request.user)
        return response


# --- Сообщения ---
class MessageListView(OwnerQuerysetMixin, ListView):
    model = Message
    template_name = "mailing/message_list.html"
    context_object_name = "messages_list"


class MessageCreateView(LoginRequiredMixin, CreateView):
    model = Message
    form_class = MessageForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:message_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Создать сообщение"
        return context

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class MessageUpdateView(OwnerRequiredMixin, UpdateView):
    model = Message
    form_class = MessageForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:message_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Редактировать сообщение"
        return context


class MessageDeleteView(OwnerRequiredMixin, DeleteView):
    model = Message
    template_name = "mailing/confirm_delete.html"
    success_url = reverse_lazy("mailing:message_list")


# --- Рассылки ---
class MailingListView(OwnerQuerysetMixin, ListView):
    model = Mailing
    template_name = "mailing/mailing_list.html"
    context_object_name = "mailings"

    def get_queryset(self):
        mailings = get_cached_mailings(self.request.user)
        for mailing in mailings:
            mailing.update_status()
        return mailings


class MailingDetailView(OwnerQuerysetMixin, DetailView):
    model = Mailing
    template_name = "mailing/mailing_detail.html"
    context_object_name = "mailing"

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.update_status()
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["attempts"] = self.object.attempts.all()
        return context


class MailingCreateView(LoginRequiredMixin, CreateView):
    model = Mailing
    form_class = MailingForm
    template_name = "mailing/form.html"
    success_url = reverse_lazy("mailing:mailing_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Создать рассылку"
        return context

    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        self.object.update_status()
        invalidate_mailing_cache(self.request.user)
        return response


class MailingUpdateView(OwnerRequiredMixin, UpdateView):
    model = Mailing
    form_class = MailingForm
    template_name = "mailing/form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Редактировать рассылку"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        self.object.update_status()
        invalidate_mailing_cache(self.object.owner)
        return response

    def get_success_url(self):
        return reverse("mailing:mailing_detail", kwargs={"pk": self.object.pk})


class MailingDeleteView(OwnerRequiredMixin, DeleteView):
    model = Mailing
    template_name = "mailing/confirm_delete.html"
    success_url = reverse_lazy("mailing:mailing_list")

    def form_valid(self, form):
        owner = self.object.owner
        response = super().form_valid(form)
        invalidate_mailing_cache(owner)
        return response


class MailingSendView(LoginRequiredMixin, View):
    def post(self, request, pk):
        mailing = get_object_or_404(Mailing, pk=pk)
        if not request.user.is_superuser and mailing.owner != request.user:
            raise PermissionDenied("Запускать рассылку может только её владелец.")
        try:
            attempts = send_mailing(mailing)
            success_cnt = sum(1 for a in attempts if a.status == MailingAttempt.STATUS_SUCCESS)
            failed_cnt = len(attempts) - success_cnt
            messages.success(
                request,
                f"Рассылка выполнена. Успешно: {success_cnt}, не успешно: {failed_cnt}.",
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        return redirect("mailing:mailing_detail", pk=mailing.pk)


class MailingDisableView(LoginRequiredMixin, View):
    def post(self, request, pk):
        mailing = get_object_or_404(Mailing, pk=pk)
        if not request.user.has_perm("mailing.can_disable_mailing") and not request.user.is_superuser:
            raise PermissionDenied("У вас нет прав для отключения рассылки.")
        mailing.status = Mailing.STATUS_COMPLETED
        mailing.save(update_fields=["status"])
        invalidate_mailing_cache(mailing.owner)
        messages.info(request, f"Рассылка #{mailing.pk} отключена (статус: Завершена).")
        return redirect("mailing:mailing_detail", pk=mailing.pk)
