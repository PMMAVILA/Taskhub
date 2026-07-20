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
        # El estado "propuesta" no se elige manualmente
        self.fields["status"].choices = [
            (v, l) for v, l in self.fields["status"].choices if v != Task.Status.PROPUESTA]
        # Solo se asigna directo a los reportes directos (superior directo);
        # para el resto existe el flujo de tareas propuestas desde su perfil
        if user is not None:
            from django.contrib.auth.models import User
            from django.db.models import Q
            reports = User.objects.filter(
                Q(pk=user.pk) | Q(profile__manager=user), is_active=True)
            if reports.count() > 1:
                self.fields["owner"] = forms.ModelChoiceField(
                    queryset=reports.order_by("first_name", "username"),
                    initial=user.pk, label="Responsable",
                    help_text="A quién se le asigna esta tarea")


class ProposeForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "description", "priority", "due_date"]
        widgets = {
            "due_date": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_date"].input_formats = ["%Y-%m-%dT%H:%M"]
