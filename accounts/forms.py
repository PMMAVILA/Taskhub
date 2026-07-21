from django import forms

from .models import Absence, PulseCheckIn


class AbsenceForm(forms.ModelForm):
    class Meta:
        model = Absence
        fields = ["start_date", "end_date", "note"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "note": forms.TextInput(attrs={"placeholder": "Vacaciones, incapacidad, etc. (opcional)"}),
        }
        labels = {"start_date": "Desde", "end_date": "Hasta", "note": "Motivo"}


class PulseCheckInForm(forms.ModelForm):
    class Meta:
        model = PulseCheckIn
        fields = ["mood", "workload", "note"]
        widgets = {"note": forms.TextInput(
            attrs={"placeholder": "Algo que quieras compartir (opcional)"})}
        labels = {"mood": "¿Cómo te sientes esta semana?",
                 "workload": "¿Cómo sientes tu carga de trabajo?", "note": "Comentario"}
