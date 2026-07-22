from django import forms

from notifications.reminders import REMINDER_CHOICES

from .models import Tag, Task, TaskTemplate


class TaskForm(forms.ModelForm):
    reminder_minutes = forms.TypedChoiceField(
        choices=REMINDER_CHOICES, coerce=int, empty_value=None, required=False,
        label="Recordarme")

    class Meta:
        model = Task
        fields = ["title", "description", "priority", "status", "start_date", "due_date",
                  "recurrence", "tags", "reminder_minutes", "depends_on"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "due_date": forms.DateTimeInput(attrs={"type": "datetime-local"},
                                            format="%Y-%m-%dT%H:%M"),
            "description": forms.Textarea(attrs={"rows": 3}),
            "tags": forms.CheckboxSelectMultiple(),
            "depends_on": forms.CheckboxSelectMultiple(),
        }
        labels = {"recurrence": "Repetir", "tags": "Etiquetas", "start_date": "Fecha de inicio",
                 "depends_on": "Depende de (debe completarse primero)"}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_date"].input_formats = ["%Y-%m-%dT%H:%M"]
        # El estado "propuesta" no se elige manualmente
        self.fields["status"].choices = [
            (v, l) for v, l in self.fields["status"].choices if v != Task.Status.PROPUESTA]
        # Las dependencias solo tienen sentido entre tareas del mismo responsable
        # y ya existentes (una tarea recién creada aún no puede depender de nada).
        if self.instance.pk:
            self.fields["depends_on"].queryset = Task.objects.filter(
                owner_id=self.instance.owner_id).exclude(pk=self.instance.pk)
        else:
            self.fields["depends_on"].queryset = Task.objects.none()
            self.fields["depends_on"].help_text = "Guarda la tarea primero para poder enlazar dependencias."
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

    def clean_depends_on(self):
        selected = self.cleaned_data.get("depends_on")
        if self.instance.pk and selected:
            stack, visited = list(selected), set()
            while stack:
                node = stack.pop()
                if node.pk == self.instance.pk:
                    raise forms.ValidationError(
                        "Dependencia circular: una de las tareas elegidas depende "
                        "(directa o indirectamente) de esta misma tarea.")
                if node.pk in visited:
                    continue
                visited.add(node.pk)
                stack.extend(node.depends_on.all())
        return selected

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("status")
        depends_on = cleaned.get("depends_on")
        if status in (Task.Status.EN_PROGRESO, Task.Status.COMPLETADA) and depends_on:
            unmet = [t for t in depends_on if t.status != Task.Status.COMPLETADA]
            if unmet:
                names = ", ".join(t.title for t in unmet)
                raise forms.ValidationError(
                    f"No puedes avanzar el estado: depende de {names}.")
        return cleaned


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


class TaskTemplateForm(forms.ModelForm):
    items_text = forms.CharField(
        label="Checklist (un punto por línea)", required=False,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Paso 1\nPaso 2\nPaso 3"}))

    class Meta:
        model = TaskTemplate
        fields = ["name", "description", "priority"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}
        labels = {"name": "Nombre de la plantilla"}
