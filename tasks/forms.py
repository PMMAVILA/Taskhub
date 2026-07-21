from django import forms

from .models import Tag, Task


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "description", "priority", "status", "due_date", "recurrence", "tags"]
        widgets = {
            "due_date": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 3}),
            "tags": forms.CheckboxSelectMultiple(),
        }
        labels = {"recurrence": "Repetir", "tags": "Etiquetas"}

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
                ordered = reports.order_by("first_name", "username")
                self.fields["owner"] = forms.ModelChoiceField(
                    queryset=ordered, initial=user.pk, label="Responsable principal",
                    help_text="A quién se le asigna esta tarea")
                self.fields["also_assign_to"] = forms.ModelMultipleChoiceField(
                    queryset=ordered, required=False, label="Tarea conjunta también con",
                    widget=forms.CheckboxSelectMultiple,
                    help_text="Se crea una copia para cada persona marcada; si alguien la "
                             "completa, se completa para todos")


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
