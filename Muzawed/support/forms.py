from django import forms
from .models import Report

class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ['category', 'subject', 'description', 'attachment']



    def clean_description(self):
        description = (self.cleaned_data.get("description") or "").strip()
        if len(description) < 20:
            raise forms.ValidationError("اكتب وصفًا من 20 حرفًا على الأقل.")
        if len(description) > 3000:
            raise forms.ValidationError("الوصف طويل جدًا.")
        return description
