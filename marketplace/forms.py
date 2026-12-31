from django import forms

from core.forms import StyledFormMixin

from .models import Listing


class ListingForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Listing
        fields = ['title', 'description', 'price', 'category', 'image']
        labels = {'price': 'Price (TND)', 'image': 'Photo'}
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Condition, edition, where to pick it up'}),
            'price': forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'inputmode': 'decimal'}),
            'image': forms.FileInput(attrs={'accept': 'image/*'}),
        }


class ListingFilterForm(StyledFormMixin, forms.Form):
    q = forms.CharField(required=False, widget=forms.SearchInput(attrs={'placeholder': 'Search listings'}))
    category = forms.ChoiceField(required=False, choices=[('', 'All categories')] + Listing.CATEGORY_CHOICES)
    sort = forms.ChoiceField(
        required=False,
        choices=[
            ('', 'Newest first'),
            ('price_asc', 'Price: low to high'),
            ('price_desc', 'Price: high to low'),
        ],
    )
