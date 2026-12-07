from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from users.forms import (
    CustomPasswordResetForm,
    UserLoginForm,
    UserProfileForm,
    UserRegisterForm,
)
from users.models import User


class RegisterView(CreateView):
    model = User
    form_class = UserRegisterForm
    template_name = "users/register.html"
    success_url = reverse_lazy("users:login")

    def form_valid(self, form):
        user = form.save(commit=False)
        user.is_active = False
        user.save()

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        activation_url = self.request.build_absolute_uri(
            reverse("users:activate", kwargs={"uidb64": uid, "token": token})
        )

        send_mail(
            subject="Подтверждение регистрации в сервисе рассылок",
            message=(
                f"Здравствуйте!\n\n"
                f"Для подтверждения вашей почты перейдите по ссылке:\n{activation_url}\n\n"
                f"Если вы не регистрировались на сайте, просто проигнорируйте это письмо."
            ),
            from_email=None,
            recipient_list=[user.email],
            fail_silently=False,
        )

        messages.info(
            self.request,
            "Мы отправили письмо с ссылкой для подтверждения email. Проверьте почту.",
        )
        return redirect(self.success_url)


class ActivateAccountView(View):
    def get(self, request, uidb64, token):
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            user = None

        if user is not None and default_token_generator.check_token(user, token):
            user.is_active = True
            user.save(update_fields=["is_active"])
            login(request, user)
            messages.success(request, "Email успешно подтверждён! Добро пожаловать.")
            return redirect("mailing:home")

        messages.error(request, "Ссылка подтверждения недействительна или устарела.")
        return redirect("users:login")


class UserLoginView(LoginView):
    form_class = UserLoginForm
    template_name = "users/login.html"


class UserLogoutView(LogoutView):
    next_page = reverse_lazy("mailing:home")


class ProfileView(LoginRequiredMixin, UpdateView):
    model = User
    form_class = UserProfileForm
    template_name = "users/profile.html"
    success_url = reverse_lazy("users:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Профиль обновлён.")
        return super().form_valid(form)


class UserPasswordResetView(PasswordResetView):
    form_class = CustomPasswordResetForm
    template_name = "users/password_reset_form.html"
    email_template_name = "users/password_reset_email.html"
    success_url = reverse_lazy("users:password_reset_done")


class UserPasswordResetDoneView(PasswordResetDoneView):
    template_name = "users/password_reset_done.html"


class UserPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "users/password_reset_confirm.html"
    success_url = reverse_lazy("users:password_reset_complete")


class UserPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "users/password_reset_complete.html"


class UserListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    model = User
    template_name = "users/user_list.html"
    context_object_name = "users_list"
    permission_required = "users.view_user"


class UserToggleActiveView(LoginRequiredMixin, View):
    def post(self, request, pk):
        if not request.user.has_perm("users.can_block_user") and not request.user.is_superuser:
            raise PermissionDenied("У вас нет прав для блокировки пользователей.")
        target_user = get_object_or_404(User, pk=pk)
        if target_user == request.user or target_user.is_superuser:
            messages.warning(request, "Нельзя заблокировать самого себя или суперпользователя.")
            return redirect("users:user_list")

        target_user.is_active = not target_user.is_active
        target_user.save(update_fields=["is_active"])
        status_text = "разблокирован" if target_user.is_active else "заблокирован"
        messages.success(request, f"Пользователь {target_user.email} {status_text}.")
        return redirect("users:user_list")
