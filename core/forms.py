from django import forms


class StyledFormMixin:
    """Give every widget the design-system class for its type.

    Classes set explicitly on a widget are kept. aria-describedby and
    aria-invalid (which the stylesheet uses for the error state) are added by
    Django itself. Never read ``self.errors`` here: it would validate the form
    before a subclass has restricted its fields.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
                continue
            if isinstance(widget, forms.Select):
                css = 'input select'
            elif isinstance(widget, forms.Textarea):
                css = 'input textarea'
            else:
                css = 'input'
            widget.attrs.setdefault('class', css)
