from django import forms

from notifications.reminders import REMINDER_CHOICES

from .models import CalendarEvent


class EventForm(forms.ModelForm):
    reminder_minutes = forms.TypedChoiceField(
        choices=REMINDER_CHOICES, coerce=int, empty_value=None, required=False,
        label="Recordarme")

    class Meta:
        model = CalendarEvent
        fields = ["title", "start_at", "end_at", "reminder_minutes"]
        widgets = {
            "start_at": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "end_at": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                          format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["start_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["end_at"].input_formats = ["%Y-%m-%dT%H:%M"]
