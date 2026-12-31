from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm

from core.forms import StyledFormMixin

from .models import StudentProfile, User


class CustomAuthenticationForm(StyledFormMixin, AuthenticationForm):
    pass


class CustomPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].help_text = 'At least 8 characters, not entirely numeric, not a common password.'
        self.fields['new_password2'].help_text = ''


class UserRegistrationForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(required=True)
    student_id = forms.CharField(
        max_length=50,
        required=True,
        label='Student ID',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. EPI2024001'}),
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name', 'student_id', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].help_text = 'Letters, digits and @ . + - _ only.'
        self.fields['password1'].help_text = 'At least 8 characters, not entirely numeric, not a common password.'
        self.fields['password2'].help_text = ''
        self.fields['email'].widget.attrs['autocomplete'] = 'email'
        self.fields['first_name'].widget.attrs['autocomplete'] = 'given-name'
        self.fields['last_name'].widget.attrs['autocomplete'] = 'family-name'

    def clean_student_id(self):
        student_id = self.cleaned_data.get('student_id')
        if StudentProfile.objects.filter(student_id=student_id).exists():
            raise forms.ValidationError('This Student ID is already registered.')
        return student_id


class UserUpdateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']


class StudentProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ['student_id', 'programme', 'profile_picture', 'bio']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4, 'placeholder': 'What you study, what you can help with'}),
            'profile_picture': forms.FileInput(attrs={'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Once an admin has verified the student ID, the student cannot change it:
        # otherwise a verified account could swap in someone else's ID.
        if self.instance and self.instance.pk and self.instance.is_verified:
            self.fields['student_id'].disabled = True
            self.fields['student_id'].help_text = 'Verified. Contact an administrator to change it.'
