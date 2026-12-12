import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordResetView
from django.urls import reverse_lazy
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from main.security import client_ip, hit, is_limited, reset
from notification.models import Notification
from .forms import BeneficiarySignUpForm, ProfileUpdateForm, SignUpForm
from .models import ProfileBeneficiary, SupplierProfile

logger = logging.getLogger("muzawed.auth")


def _show_form_errors(request, form):
    for field, errors in form.errors.items():
        for error in errors:
            messages.error(request, error, "alert-danger")


def _create_account(form, profile_model, **profile_fields):
    data = form.cleaned_data
    with transaction.atomic():
        user = User.objects.create_user(
            username=data["username"], password=data["password"], email=data["email"],
            first_name=data["first_name"], last_name=data["last_name"],
        )
        profile_model.objects.create(user=user, name=user.get_full_name(), contact_info=data["contact_info"], **profile_fields)
    return user


def sign_up_beneficiary(request: HttpRequest):
    if request.user.is_authenticated:
        return redirect("main:index_view")
    form = BeneficiarySignUpForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = _create_account(form, ProfileBeneficiary, city=form.cleaned_data["city"])
            Notification.objects.create(recipient=user, notification_type="alert",
                                        message="مرحبًا بك في مزود! 🎉 تم إنشاء حسابك كمستفيد بنجاح.")
            login(request, user)
            messages.success(request, "مرحبًا بك! تم إنشاء حسابك.", "alert-success")
            return redirect("main:index_view")
        _show_form_errors(request, form)
    return render(request, "accounts/beneficiary/signup.html", {"form": form})


def sign_in(request: HttpRequest):
    """Sign in with a lockout after repeated failures, counted per username and per IP."""
    if request.user.is_authenticated:
        return redirect("main:index_view")

    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        ip = client_ip(request)
        limit, window = settings.LOGIN_FAILURE_LIMIT, settings.LOGIN_LOCKOUT_SECONDS
        if is_limited("login-user", username.lower(), limit=limit) or is_limited("login-ip", ip, limit=limit * 4):
            messages.error(request, "محاولات كثيرة غير ناجحة. انتظر ١٥ دقيقة ثم حاول مرة أخرى.", "alert-danger")
            return render(request, "accounts/signin.html", {"username": username}, status=429)

        user = authenticate(request, username=username, password=password) if username and password else None
        if user:
            reset("login-user", username.lower())
            login(request, user)
            if user.is_staff:
                return redirect("administration:dashboard")
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("main:index_view")

        hit("login-user", username.lower(), window=window)
        hit("login-ip", ip, window=window)
        logger.warning("failed sign-in username=%r ip=%s", username[:150], ip)
        messages.error(request, "اسم المستخدم أو كلمة المرور غير صحيحة", "alert-danger")
        return render(request, "accounts/signin.html", {"username": username})

    return render(request, "accounts/signin.html")


def beneficiary_profile_view(request: HttpRequest, user_name):
    
    try:
        user = User.objects.get(username=user_name)
        if request.user != user or not ProfileBeneficiary.objects.filter(user=user).exists():
            messages.error(request, "لا يحق لك مشاهدة هذا الملف الشخصي.")
            return redirect('accounts:sign_in')
        
        
        profile = ProfileBeneficiary.objects.filter(user=user).first()
        if not profile:
            return render(request, '404.html', status=404)

        return render(request, 'accounts/beneficiary/beneficiary_profile.html', {
            'user': user,
            'profile': profile
        })

    except Exception as e:
        print(e)
        return render(request, '404.html', status=404)






@login_required
def update_beneficiary_profile(request: HttpRequest):
    profile = ProfileBeneficiary.objects.filter(user=request.user).first()
    if profile is None:
        messages.error(request, "هذه الصفحة لحسابات المشاريع الغذائية فقط.", "alert-danger")
        return redirect("main:index_view")
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, user=request.user)
        if form.is_valid():
            with transaction.atomic():
                user = request.user
                user.first_name = form.cleaned_data["first_name"]
                user.last_name = form.cleaned_data["last_name"]
                user.email = form.cleaned_data["email"]
                user.save(update_fields=["first_name", "last_name", "email"])
                profile.contact_info = form.cleaned_data["contact_info"]
                profile.name = user.get_full_name()
                profile.save(update_fields=["contact_info", "name", "updated_at"])
            messages.success(request, "تم تحديث الملف الشخصي بنجاح", "alert-success")
            return redirect("accounts:beneficiary_profile_view", user_name=request.user.username)
        _show_form_errors(request, form)
    return render(request, "accounts/beneficiary/update_beneficiary_profile.html", {"profile": profile})


def sign_up_supplier(request: HttpRequest):
    if request.user.is_authenticated:
        return redirect("main:index_view")
    form = SignUpForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = _create_account(form, SupplierProfile)
            Notification.objects.create(recipient=user, notification_type="alert",
                                        message="مرحبًا بك في مزود! 🎉 تم إنشاء حسابك كمورد بنجاح.")
            login(request, user)
            messages.success(request, "تم إنشاء حسابك. أكمل بيانات متجرك وأرسل طلب التوثيق.", "alert-success")
            return redirect("supplier:supplier_details")
        _show_form_errors(request, form)
    return render(request, "accounts/supplier/supplier_signup.html", {"form": form})


def supplier_profile_view(request: HttpRequest, user_name):
    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول لمشاهدة الملف الشخصي.")
        return redirect('accounts:sign_in')

    try:
        user = User.objects.get(username=user_name)

        if request.user != user:
            messages.error(request, "لا يحق لك مشاهدة هذا الملف الشخصي.")
            return redirect('accounts:sign_in')

        profile = SupplierProfile.objects.filter(user=user).first()
        if profile is None:
            messages.error(request, "هذا الحساب ليس حساب مورد.")
            return redirect('main:index_view')

        return render(request, 'accounts/supplier/supplier_profile.html', {
            'user': user,
            'profile': profile
        })

    except User.DoesNotExist:
        messages.error(request, "المستخدم غير موجود.")
        return redirect('main:index_view')

    except Exception as e:
        print(e)
        return render(request, '404.html', status=404)




@login_required
def update_supplier_profile(request: HttpRequest):
    profile = SupplierProfile.objects.filter(user=request.user).first()
    if profile is None:
        messages.error(request, "هذه الصفحة لحسابات الموردين فقط.", "alert-danger")
        return redirect("main:index_view")
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, user=request.user)
        if form.is_valid():
            with transaction.atomic():
                user = request.user
                user.first_name = form.cleaned_data["first_name"]
                user.last_name = form.cleaned_data["last_name"]
                user.email = form.cleaned_data["email"]
                user.save(update_fields=["first_name", "last_name", "email"])
                profile.contact_info = form.cleaned_data["contact_info"]
                profile.name = user.get_full_name()
                profile.save(update_fields=["contact_info", "name"])
            messages.success(request, "تم تحديث الملف الشخصي بنجاح", "alert-success")
            return redirect("accounts:supplier_profile_view", user_name=request.user.username)
        _show_form_errors(request, form)
    return render(request, "accounts/supplier/update_profile.html", {"profile": profile})


@login_required
@require_POST
def delete_supplier_account(request: HttpRequest):
    """Delete the signed-in supplier's account. POST only, and the password must be re-entered."""
    profile = SupplierProfile.objects.filter(user=request.user).first()
    if profile is None:
        messages.error(request, "حساب المورد غير موجود.", "alert-danger")
        return redirect("main:index_view")
    if not request.user.check_password(request.POST.get("password", "")):
        messages.error(request, "كلمة المرور غير صحيحة، لم يُحذف الحساب.", "alert-danger")
        return redirect("accounts:supplier_profile_view", user_name=request.user.username)
    user = request.user
    logout(request)
    user.delete()
    messages.success(request, "تم حذف حسابك بنجاح.", "alert-success")
    return redirect("main:index_view")


@require_POST
def log_out(request: HttpRequest):
    logout(request)
    messages.success(request, "تم تسجيل الخروج بنجاح", "alert-success")
    return redirect("main:index_view")



class ThrottledPasswordResetView(PasswordResetView):
    """Password reset limited to 5 requests per IP per hour. The page looks the
    same whether or not the email belongs to an account."""

    template_name = "accounts/password/reset_form.html"
    email_template_name = "accounts/password/reset_email.txt"
    subject_template_name = "accounts/password/reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def post(self, request, *args, **kwargs):
        ip = client_ip(request)
        if is_limited("password-reset", ip, limit=5):
            messages.error(request, "طلبات كثيرة. حاول مرة أخرى لاحقًا.", "alert-danger")
            return redirect("accounts:password_reset")
        hit("password-reset", ip, window=3600)
        return super().post(request, *args, **kwargs)
