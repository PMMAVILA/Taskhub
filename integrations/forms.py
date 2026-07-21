from django import forms
from django.core.validators import URLValidator

from notifications.models import Notification, CRITICAL_KINDS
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
    notify_kinds = forms.MultipleChoiceField(
        choices=Notification.Kind.choices, required=False,
        widget=forms.CheckboxSelectMultiple, label="Avisar por webhook cuando...")

    class Meta:
        model = WebhookConfig
        fields = ["kind", "url", "notify_kinds"]
        widgets = {"url": forms.TextInput(attrs={"placeholder": "https://hooks.slack.com/services/..."})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            stored = self.instance.notify_kinds.split(",") if self.instance.notify_kinds else \
                [k.value for k in CRITICAL_KINDS]
            self.fields["notify_kinds"].initial = stored
        else:
            self.fields["notify_kinds"].initial = [k.value for k in CRITICAL_KINDS]

    def clean_notify_kinds(self):
        return ",".join(self.cleaned_data.get("notify_kinds") or [])
