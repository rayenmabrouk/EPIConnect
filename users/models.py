from django.contrib.auth.models import AbstractUser
from django.db import models

from core.validators import IMAGE_VALIDATORS, RandomFilename

from .programmes import PROGRAMME_CHOICES, school_of


class User(AbstractUser):
    email = models.EmailField(unique=True)

    def __str__(self):
        return self.username


class StudentProfileQuerySet(models.QuerySet):
    def awaiting_review(self):
        """Active students who submitted an ID that nobody has verified yet."""
        return (
            self.filter(is_verified=False, user__is_active=True, student_id__isnull=False)
            .exclude(student_id='')
        )


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    student_id = models.CharField(max_length=50, unique=True, blank=True, null=True)
    profile_picture = models.ImageField(
        upload_to=RandomFilename('profiles'), blank=True, null=True, validators=IMAGE_VALIDATORS,
    )
    programme = models.CharField(max_length=40, blank=True, choices=PROGRAMME_CHOICES)
    bio = models.TextField(max_length=500, blank=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = StudentProfileQuerySet.as_manager()

    @property
    def school(self):
        """Name of the EPI school that teaches the programme, or ''."""
        return school_of(self.programme)

    def __str__(self):
        return f"Profile of {self.user.username}"
