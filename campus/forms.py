from django import forms
from django.utils import timezone

from core.forms import StyledFormMixin
from users.models import User

from .models import Club, Event

DATETIME_FORMAT = '%Y-%m-%dT%H:%M'


class LocalDateTimeInput(forms.DateTimeInput):
    input_type = 'datetime-local'

    def __init__(self, **kwargs):
        super().__init__(format=DATETIME_FORMAT, **kwargs)


class EventForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Event
        fields = ['title', 'kind', 'club', 'starts_at', 'ends_at', 'location', 'capacity', 'description', 'image']
        labels = {'kind': 'Type', 'club': 'Organised by', 'starts_at': 'Starts', 'ends_at': 'Ends',
                  'location': 'Where', 'capacity': 'Places', 'image': 'Photo'}
        widgets = {
            'starts_at': LocalDateTimeInput(),
            'ends_at': LocalDateTimeInput(),
            'location': forms.TextInput(attrs={'placeholder': 'e.g. Amphitheatre 1'}),
            'description': forms.Textarea(attrs={'rows': 6, 'placeholder': 'Programme, who it is for, what to bring'}),
            'capacity': forms.NumberInput(attrs={'min': 1, 'inputmode': 'numeric'}),
            'image': forms.FileInput(attrs={'accept': 'image/*'}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        club = self.fields['club']
        if user.has_perm('campus.add_event'):
            club.empty_label = 'EPI (no club)'
        else:
            # A club lead only publishes in the name of their own clubs.
            club.queryset = Club.objects.filter(lead=user)
            club.required = True
            club.empty_label = None

    def clean_starts_at(self):
        starts_at = self.cleaned_data['starts_at']
        if 'starts_at' in self.changed_data and starts_at < timezone.now():
            raise forms.ValidationError('Choose a time in the future.')
        return starts_at

    def clean_capacity(self):
        capacity = self.cleaned_data['capacity']
        if capacity and self.instance.pk:
            going = self.instance.attendances.count()
            if capacity < going:
                raise forms.ValidationError(f'{going} students are already going.')
        return capacity


class ClubForm(StyledFormMixin, forms.ModelForm):
    lead = forms.CharField(
        required=False, label='Lead', help_text='Username of a verified student. They can edit the club and publish its events.',
    )

    class Meta:
        model = Club
        fields = ['name', 'field', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'What the club does and when it meets'})}

    def __init__(self, *args, can_choose_lead, **kwargs):
        super().__init__(*args, **kwargs)
        if can_choose_lead:
            self.fields['lead'].initial = self.instance.lead.username if self.instance.lead else ''
        else:
            del self.fields['lead']

    def clean_lead(self):
        username = self.cleaned_data['lead'].strip()
        if not username:
            return None
        lead = User.objects.filter(username=username, is_active=True, profile__is_verified=True).first()
        if lead is None:
            raise forms.ValidationError('No verified student has this username.')
        return lead

    def save(self, commit=True):
        if 'lead' in self.cleaned_data:
            self.instance.lead = self.cleaned_data['lead']
        return super().save(commit)
