from django import forms

from core.forms import StyledFormMixin

from .models import Item


class ItemForm(StyledFormMixin, forms.ModelForm):
    item_type = forms.ChoiceField(
        choices=[('lost', 'I lost something'), ('found', 'I found something')],
        widget=forms.RadioSelect,
        initial='lost',
    )

    class Meta:
        model = Item
        fields = ['title', 'description', 'image', 'location', 'date']
        labels = {'title': 'What is it?', 'image': 'Photo'}
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Black Casio calculator'}),
            'location': forms.TextInput(attrs={'placeholder': 'e.g. Block B, room 12'}),
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Colour, brand, marks, contents'}),
            'image': forms.FileInput(attrs={'accept': 'image/*'}),
        }


class ItemFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, widget=forms.SearchInput(attrs={'placeholder': 'Search items'}))
    status = forms.ChoiceField(required=False, choices=[('', 'All statuses')] + Item.STATUS_CHOICES)
