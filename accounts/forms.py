from django import forms

from .models import Absence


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
