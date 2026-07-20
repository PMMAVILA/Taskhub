from django import forms

from .models import Task


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "description", "priority", "status", "due_date"]
        widgets = {
            "due_date": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_date"].input_formats = ["%Y-%m-%dT%H:%M"]
        # Los superiores pueden elegir a quién asignar la tarea
        if user is not None and user.profile.is_superior:
            self.fields["owner"] = forms.ModelChoiceField(
                queryset=user.profile.visible_users().order_by("first_name", "username"),
                initial=user.pk, label="Responsable",
                help_text="A quién se le asigna esta tarea")
