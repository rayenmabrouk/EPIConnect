from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import ListView

from .models import Notification


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = 'notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 30

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.GET.get('show') == 'unread':
            qs = qs.filter(is_read=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['show'] = self.request.GET.get('show', '')
        return ctx


class NotificationReadView(LoginRequiredMixin, View):
    """Mark a single notification as read and redirect to its link."""

    def get(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        notification.is_read = True
        notification.save(update_fields=['is_read'])
        # Only follow internal links (defence in depth against open redirects)
        if notification.link and url_has_allowed_host_and_scheme(
            notification.link, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(notification.link)
        return redirect('notifications:list')


class MarkAllReadView(LoginRequiredMixin, View):
    """Mark all notifications as read."""

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return redirect('notifications:list')


class NotificationDropdownView(LoginRequiredMixin, View):
    """AJAX endpoint: return latest unread notifications for the navbar dropdown."""

    def get(self, request):
        notifications = (
            Notification.objects
            .filter(user=request.user)
            .order_by('-created_at')[:10]
        )
        data = []
        for n in notifications:
            data.append({
                'id': n.pk,
                'type': n.type,
                'content': n.content,
                'link': f"/notifications/{n.pk}/read/",
                'is_read': n.is_read,
                'time': n.created_at.strftime('%b %d, %H:%M'),
            })
        return JsonResponse({'notifications': data})
