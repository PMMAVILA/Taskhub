from django import forms

from .models import Meeting


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["title", "description", "location", "video_call", "start_at", "end_at",
                 "attendees", "external_emails"]
        widgets = {
            "start_at": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "end_at": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                          format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 2}),
            "location": forms.TextInput(attrs={"placeholder": "Sala, oficina o enlace de videollamada"}),
            "external_emails": forms.TextInput(attrs={"placeholder": "correo1@empresa.com, correo2@ejemplo.com"}),
            "attendees": forms.CheckboxSelectMultiple(),
        }
        labels = {"attendees": "Asistentes internos", "external_emails": "Invitados externos",
                 "video_call": "📹 Generar videollamada de Google Meet"}

    def __init__(self, *args, organizer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["start_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["end_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        if organizer is not None:
            self.fields["attendees"].queryset = (
                organizer.profile.visible_users().exclude(pk=organizer.pk)
                .order_by("first_name", "username"))

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_at"), cleaned.get("end_at")
        if start and end and end <= start:
            self.add_error("end_at", "Debe ser posterior al inicio.")
        return cleaned
