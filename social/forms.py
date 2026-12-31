from django import forms

from core.forms import StyledFormMixin

from .models import Comment, Post


class PostForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Post
        fields = ['content', 'is_anonymous']
        labels = {'content': 'Your question or tip', 'is_anonymous': 'Post anonymously'}
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 8,
                'placeholder': 'Say which course or topic it is about, and what you have already tried.',
            }),
        }


class CommentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Comment
        fields = ['content', 'is_anonymous']
        labels = {'content': 'Your reply', 'is_anonymous': 'Reply anonymously'}
        widgets = {
            'content': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Write a reply'}),
        }
