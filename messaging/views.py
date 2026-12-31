from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from .forms import MessageForm
from .models import Conversation, Message
from users.models import User


def conversation_list(user):
    """Conversations of ``user`` with the other participant, last message and unread count."""
    latest = Message.objects.filter(conversation=OuterRef('pk')).order_by('-timestamp')
    conversations = (
        Conversation.objects
        .filter(participants=user)
        .annotate(
            last_msg_time=Subquery(latest.values('timestamp')[:1]),
            last_msg_content=Subquery(latest.values('content')[:1]),
            last_msg_sender=Subquery(latest.values('sender_id')[:1]),
            unread_count=Count(
                'messages', distinct=True,
                filter=Q(messages__is_read=False) & ~Q(messages__sender=user),
            ),
        )
        .order_by(F('last_msg_time').desc(nulls_last=True))
        .prefetch_related('participants__profile')
    )
    return [
        {
            'conversation': conversation,
            'other_user': next((p for p in conversation.participants.all() if p.pk != user.pk), None),
        }
        for conversation in conversations
    ]


class InboxView(LoginRequiredMixin, View):
    def get(self, request):
        return render(request, 'messaging/conversation_list.html', {'conv_data': conversation_list(request.user)})


class ConversationDetailView(LoginRequiredMixin, View):
    def get(self, request, pk):
        conversation = get_object_or_404(Conversation, pk=pk)
        if not conversation.participants.filter(pk=request.user.pk).exists():
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied

        # Mark unread messages as read
        conversation.messages.filter(is_read=False).exclude(
            sender=request.user
        ).update(is_read=True)

        messages_qs = conversation.messages.select_related('sender').order_by('timestamp')
        other_user = conversation.participants.exclude(pk=request.user.pk).first()

        return render(request, 'messaging/conversation_detail.html', {
            'conversation': conversation,
            'chat_messages': messages_qs,
            'other_user': other_user,
            'conv_data': conversation_list(request.user),
        })


class StartConversationView(LoginRequiredMixin, View):
    """Create or get a conversation with another user, then redirect to it."""

    def get(self, request):
        other_user_pk = request.GET.get('user')
        if not other_user_pk:
            return redirect('messaging:inbox')

        other_user = get_object_or_404(User, pk=other_user_pk)
        if other_user == request.user:
            return redirect('messaging:inbox')

        # Find existing conversation between these two users
        conversation = (
            Conversation.objects
            .filter(participants=request.user)
            .filter(participants=other_user)
            .first()
        )

        if not conversation:
            conversation = Conversation.objects.create()
            conversation.participants.add(request.user, other_user)

        return redirect('messaging:detail', pk=conversation.pk)


@method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True), name='post')
class SendMessageView(LoginRequiredMixin, View):
    """AJAX endpoint: send a message to a conversation."""

    def post(self, request, pk):
        conversation = get_object_or_404(Conversation, pk=pk)
        if not conversation.participants.filter(pk=request.user.pk).exists():
            return JsonResponse({'error': 'Forbidden'}, status=403)

        form = MessageForm(request.POST, request.FILES)
        if not form.is_valid():
            errors = [e for errs in form.errors.values() for e in errs]
            return JsonResponse({'error': errors[0] if errors else 'Invalid message'}, status=400)

        msg = form.save(commit=False)
        msg.conversation = conversation
        msg.sender = request.user
        msg.save()

        # Update conversation timestamp
        conversation.save()

        # Create notification for the other participant(s)
        from notifications.models import Notification
        recipients = conversation.participants.exclude(pk=request.user.pk)
        for recipient in recipients:
            Notification.objects.create(
                user=recipient,
                type='message',
                content=f"New message from {request.user.username}",
                link=f"/messaging/{conversation.pk}/",
            )

        return JsonResponse({
            'id': msg.pk,
            'content': msg.content,
            'image_url': msg.image.url if msg.image else None,
            'sender': msg.sender.username,
            'sender_id': msg.sender.pk,
            'timestamp': msg.timestamp.strftime('%b %d, %H:%M'),
            'sent_at': msg.timestamp.isoformat(),
            'is_mine': True,
        })


class FetchMessagesView(LoginRequiredMixin, View):
    """AJAX endpoint: fetch messages after a given message ID."""

    def get(self, request, pk):
        conversation = get_object_or_404(Conversation, pk=pk)
        if not conversation.participants.filter(pk=request.user.pk).exists():
            return JsonResponse({'error': 'Forbidden'}, status=403)

        after_id = request.GET.get('after', 0)
        try:
            after_id = int(after_id)
        except (ValueError, TypeError):
            after_id = 0

        new_messages = (
            conversation.messages
            .filter(pk__gt=after_id)
            .select_related('sender')
            .order_by('timestamp')
        )

        # Mark incoming messages as read
        new_messages.filter(is_read=False).exclude(
            sender=request.user
        ).update(is_read=True)

        data = []
        for msg in new_messages:
            data.append({
                'id': msg.pk,
                'content': msg.content,
                'image_url': msg.image.url if msg.image else None,
                'sender': msg.sender.username,
                'sender_id': msg.sender.pk,
                'timestamp': msg.timestamp.strftime('%b %d, %H:%M'),
                'sent_at': msg.timestamp.isoformat(),
                'is_mine': msg.sender == request.user,
            })

        return JsonResponse({'messages': data})
