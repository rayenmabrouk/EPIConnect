from django.shortcuts import render, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.views import View
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from .forms import (
    CustomAuthenticationForm, CustomPasswordChangeForm, StudentProfileForm, UserRegistrationForm, UserUpdateForm,
)
from .models import User, StudentProfile
from auditlog.utils import log_action


@method_decorator(ratelimit(key='ip', rate='5/m', method='POST', block=True), name='post')
class RegisterView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect('core:home')
        form = UserRegistrationForm()
        return render(request, 'users/register.html', {'form': form})

    def post(self, request):
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # The post_save signal has already created an empty profile.
            profile, _ = StudentProfile.objects.get_or_create(user=user)
            profile.student_id = form.cleaned_data['student_id']
            profile.save(update_fields=['student_id'])
            log_action(request, 'register', user=user, details=f'New account: {user.username}')
            messages.success(request, 'Account created. You can sign in now.')
            return redirect('users:login')
        return render(request, 'users/register.html', {'form': form})


@method_decorator(ratelimit(key='ip', rate='10/m', method='POST', block=True), name='post')
class CustomLoginView(LoginView):
    template_name = 'users/login.html'
    redirect_authenticated_user = True
    form_class = CustomAuthenticationForm


class CustomLogoutView(LogoutView):
    next_page = 'core:home'


class ProfileView(View):
    def get(self, request, pk):
        from wallet.models import Badge, Wallet
        profile_user = get_object_or_404(User, pk=pk)
        profile, _ = StudentProfile.objects.get_or_create(user=profile_user)
        badges = Badge.objects.filter(user=profile_user)
        wallet = Wallet.objects.filter(user=profile_user).first()
        return render(request, 'users/profile.html', {
            'profile_user': profile_user,
            'profile': profile,
            'badges': badges,
            'wallet': wallet,
            'items': profile_user.lostfound_items.exclude(status='archived')[:5],
            'listings': profile_user.listings.all()[:5],
            # Anonymous posts are left out: listing them here would name their author.
            'posts': profile_user.posts.filter(is_anonymous=False)[:5],
        })


class DashboardView(LoginRequiredMixin, View):
    def get(self, request):
        user = request.user
        return render(request, 'users/dashboard.html', {
            'items': user.lostfound_items.all(),
            'listings': user.listings.all(),
            'posts': user.posts.annotate(
                comments_count=Count('comments', distinct=True), likes_count=Count('likes', distinct=True),
            ).order_by('-created_at'),
        })


class ProfileUpdateView(LoginRequiredMixin, View):
    def get(self, request):
        user_form = UserUpdateForm(instance=request.user)
        profile, _ = StudentProfile.objects.get_or_create(user=request.user)
        profile_form = StudentProfileForm(instance=profile)
        return render(request, 'users/profile_edit.html', {
            'user_form': user_form,
            'profile_form': profile_form,
        })

    def post(self, request):
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile, _ = StudentProfile.objects.get_or_create(user=request.user)
        profile_form = StudentProfileForm(request.POST, request.FILES, instance=profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            log_action(request, 'profile_update', details=f'Profile updated: {request.user.username}')
            messages.success(request, 'Profile saved.')
            return redirect('users:dashboard')
        return render(request, 'users/profile_edit.html', {
            'user_form': user_form,
            'profile_form': profile_form,
        })


@login_required
@require_POST
def remove_profile_picture(request):
    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    if profile.profile_picture:
        profile.profile_picture.delete(save=False)
        profile.profile_picture = None
        profile.save()
        log_action(request, 'profile_update', details='Profile picture removed')
        messages.success(request, 'Profile picture removed.')
    return redirect('users:profile_edit')


@method_decorator(ratelimit(key='user', rate='5/m', method='POST', block=True), name='post')
class PasswordUpdateView(LoginRequiredMixin, PasswordChangeView):
    template_name = 'users/password_change.html'
    form_class = CustomPasswordChangeForm
    success_url = reverse_lazy('users:profile_edit')

    def form_valid(self, form):
        response = super().form_valid(form)  # keeps this session, signs out the others
        log_action(self.request, 'password_change', details=f'Password changed: {self.request.user.username}')
        messages.success(self.request, 'Password changed. Other devices have been signed out.')
        return response


@login_required
@permission_required('users.change_studentprofile', raise_exception=True)
def verification_queue(request):
    """Students waiting for an administrator to check their ID."""
    return render(request, 'users/verification_queue.html', {
        'pending': StudentProfile.objects.awaiting_review().select_related('user').order_by('created_at'),
        'recent': StudentProfile.objects.filter(is_verified=True).select_related('user').order_by('-user__date_joined')[:10],
        'without_id': StudentProfile.objects.filter(is_verified=False, user__is_active=True)
        .filter(Q(student_id__isnull=True) | Q(student_id='')).count(),
    })


@login_required
@permission_required('users.change_studentprofile', raise_exception=True)
@require_POST
def set_verification(request, pk):
    """Verify a student, or withdraw a verification."""
    profile = get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)
    verified = request.POST.get('verified') == 'true'
    if verified and not profile.student_id:
        messages.error(request, f'{profile.user.username} has not submitted a student ID.')
        return redirect('users:verification')
    if profile.is_verified != verified:
        profile.is_verified = verified
        profile.save(update_fields=['is_verified'])
        log_action(
            request, 'student_verify' if verified else 'student_unverify',
            details=f'Student {profile.user.username} ({profile.student_id})',
        )
        if verified:
            from notifications.models import Notification
            Notification.objects.create(
                user=profile.user, type='alert', link='/users/dashboard/',
                content='Your student ID has been verified. You can now post, reply and sell.',
            )
        messages.success(request, f'{profile.user.username} {"verified" if verified else "is no longer verified"}.')
    return redirect('users:verification')
