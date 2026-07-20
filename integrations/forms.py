from django import forms
from django.core.validators import URLValidator

from .models import CalendarFeed, NotionIntegration, WebhookConfig


class FeedForm(forms.ModelForm):
    # CharField para poder aceptar webcal:// y normalizarlo antes de validar
    ics_url = forms.CharField(label="URL ICS privada", max_length=500)

    class Meta:
        model = CalendarFeed
        fields = ["name", "kind", "ics_url"]

    def clean_ics_url(self):
        url = self.cleaned_data["ics_url"].strip()
        if url.startswith("webcal://"):
            url = "https://" + url[len("webcal://"):]
        elif not url.startswith(("http://", "https://")):
            url = "https://" + url
        URLValidator(schemes=["http", "https"])(url)
        return url


class NotionForm(forms.ModelForm):
    class Meta:
        model = NotionIntegration
        fields = ["token", "database_id"]
        widgets = {"token": forms.PasswordInput(render_value=True)}


class WebhookForm(forms.ModelForm):
    class Meta:
        model = WebhookConfig
        fields = ["kind", "url"]
        widgets = {"url": forms.TextInput(attrs={"placeholder": "https://hooks.slack.com/services/..."})}
