from django import forms
from django.db.models.expressions import DatabaseDefault

from .models import Cafe, MenuItem


class CafeForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("public_phone", "public_email"):
            if isinstance(self.initial.get(field), DatabaseDefault):
                self.initial[field] = ""

    class Meta:
        model = Cafe
        fields = (
            "name", "price_range", "description", "address", "city",
            "public_phone", "public_email",
        )
        help_texts = {
            "public_email": "Optional. Explorers can see this on the published listing.",
            "public_phone": "Optional. Explorers can see this on the published listing.",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class HoursForm(forms.Form):
    opens_at = forms.TimeField(required=False, widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))
    closes_at = forms.TimeField(required=False, widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}))

    def clean(self):
        cleaned = super().clean()
        if {"opens_at", "closes_at"} <= cleaned.keys():
            opens, closes = cleaned["opens_at"], cleaned["closes_at"]
            if (opens is None) != (closes is None):
                raise forms.ValidationError("Enter both times or leave both blank for a closed day.")
            if opens is not None and opens == closes:
                raise forms.ValidationError("Opening and closing times must be different.")
        return cleaned


WeeklyHoursFormSet = forms.formset_factory(
    HoursForm, extra=0, min_num=7, max_num=7, validate_min=True, validate_max=True, absolute_max=7,
)


class CatalogForm(forms.Form):
    display_name = forms.CharField(max_length=100, label="Drink name")
    description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))
    price = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, label="Price (₱)")
    status = forms.ChoiceField(
        choices=[(MenuItem.Status.AVAILABLE, "Available"), (MenuItem.Status.UNAVAILABLE, "Unavailable")],
    )

    def clean_display_name(self):
        label = " ".join(self.cleaned_data["display_name"].split())
        if len(label) < 2:
            raise forms.ValidationError("Drink name must be at least 2 characters.")
        return label
