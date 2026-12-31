from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.validators import IMAGE_VALIDATORS, RandomFilename


def leads(user, club):
    """A lead whose student verification was withdrawn loses the role's rights."""
    if club is None or club.lead_id != user.pk:
        return False
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.is_verified)


class Club(models.Model):
    FIELD_CHOICES = [
        ('technology', 'Technology'),
        ('sport', 'Sport'),
        ('culture', 'Culture'),
        ('social', 'Social and environment'),
        ('industry', 'Industry'),
        ('other', 'Other'),
    ]

    name = models.CharField(max_length=100, unique=True)
    field = models.CharField('activity', max_length=20, choices=FIELD_CHOICES, default='other')
    description = models.TextField(max_length=2000)
    # The lead publishes the club's events and keeps this page up to date.
    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='clubs_led',
    )
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through='Membership', related_name='clubs')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def can_be_managed_by(self, user):
        return user.is_authenticated and (user.has_perm('campus.change_club') or leads(user, self))


class Membership(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='club_memberships')
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['joined_at']
        constraints = [models.UniqueConstraint(fields=['club', 'user'], name='one_membership_per_club')]

    def __str__(self):
        return f'{self.user} in {self.club}'


class EventQuerySet(models.QuerySet):
    def upcoming(self):
        """Not finished yet: events without an end count until they start."""
        now = timezone.now()
        return self.filter(Q(ends_at__gte=now) | Q(ends_at__isnull=True, starts_at__gte=now)).order_by('starts_at')

    def past(self):
        now = timezone.now()
        return self.filter(Q(ends_at__lt=now) | Q(ends_at__isnull=True, starts_at__lt=now)).order_by('-starts_at')


class Event(models.Model):
    KIND_CHOICES = [
        ('conference', 'Conference'),
        ('competition', 'Competition'),
        ('workshop', 'Workshop'),
        ('sport', 'Sport'),
        ('culture', 'Culture'),
        ('trip', 'Trip'),
        ('other', 'Other'),
    ]

    title = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default='other')
    description = models.TextField(max_length=4000)
    location = models.CharField(max_length=150)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    image = models.ImageField(
        upload_to=RandomFilename('events'), blank=True, null=True, validators=IMAGE_VALIDATORS,
    )
    # No club: the event is run by the school itself.
    club = models.ForeignKey(Club, on_delete=models.CASCADE, null=True, blank=True, related_name='events')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='events_created',
    )
    attendees = models.ManyToManyField(settings.AUTH_USER_MODEL, through='Attendance', related_name='events')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ['starts_at']
        indexes = [models.Index(fields=['starts_at'], name='event_starts_at')]

    def __str__(self):
        return self.title

    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({'ends_at': 'The end must be after the start.'})

    @property
    def is_over(self):
        return (self.ends_at or self.starts_at) < timezone.now()

    def can_be_managed_by(self, user):
        return user.is_authenticated and (user.has_perm('campus.change_event') or leads(user, self.club))


class Attendance(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='attendances')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='attendances')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        constraints = [models.UniqueConstraint(fields=['event', 'user'], name='one_place_per_student')]

    def __str__(self):
        return f'{self.user} at {self.event}'
