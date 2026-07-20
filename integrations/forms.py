from django import forms

from .models import CalendarFeed, NotionIntegration


class FeedForm(forms.ModelForm):
    class Meta:
        model = CalendarFeed
        fields = ["name", "kind", "ics_url"]


class NotionForm(forms.ModelForm):
    class Meta:
        model = NotionIntegration
        fields = ["token", "database_id"]
        widgets = {"token": forms.PasswordInput(render_value=True)}
