"""
Forms for the order app.
"""

from django import forms
from datetime import date
import calendar
from .models import Order, OrderItem, OrderItemAddOn, OrderItemDesignImage, DesignWork, OrderService
from customer.models import Customer
from garment.models import GarmentType
from measurement.models import CustomerMeasurement


def _one_month_from_today():
    today = date.today()
    year = today.year + (1 if today.month == 12 else 0)
    month = 1 if today.month == 12 else today.month + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(today.day, last_day)
    return date(year, month, day)


class OrderCreateForm(forms.ModelForm):
    """
    Form for creating a new order.
    Only customer and notes — everything else is auto-generated.
    """

    class Meta:
        model = Order
        fields = ["customer", "notes"]
        widgets = {
            "customer": forms.Select(attrs={"class": "form-select"}),
            "notes": forms.Textarea(
                attrs={"class": "form-textarea", "placeholder": "Order notes (optional)...", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["customer"].queryset = Customer.objects.filter(is_deleted=False)


class OrderUpdateForm(forms.ModelForm):
    """
    Form for updating an existing order.
    Status and notes can be changed. Invoice number and total are read-only.
    """

    class Meta:
        model = Order
        fields = ["status", "notes"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-select"}),
            "notes": forms.Textarea(
                attrs={"class": "form-textarea", "placeholder": "Order notes...", "rows": 3}
            ),
        }


class OrderItemForm(forms.ModelForm):
    """Form for creating and updating order items."""

    # ── Extra fields for design work (not on OrderItem model) ──
    has_design_work = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "checkbox-input"}),
        label="Enable Design Work",
    )
    design_work_type = forms.ChoiceField(
        required=False,
        choices=[("", "---------")] + list(DesignWork.WorkType.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Work Type",
    )
    design_image = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={"class": "form-input"}),
        label="Design Image",
    )
    design_amount = forms.DecimalField(
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}),
        label="Design Amount",
        max_digits=10, decimal_places=2,
        initial=0
    )

    class Meta:
        model = OrderItem
        fields = [
            "garment_type", "base_measurement", "is_sample_given", "sample_image",
            "price", "is_urgent", "urgency_surcharge",
            "delivery_date", "trial_date", "function_date",
            "cloth_image",
            "special_notes", "style_notes", "voice_note",
        ]
        widgets = {
            "garment_type": forms.Select(attrs={"class": "form-select"}),
            "base_measurement": forms.Select(attrs={"class": "form-select"}),
            "is_sample_given": forms.CheckboxInput(attrs={"class": "checkbox-input"}),
            "sample_image": forms.ClearableFileInput(attrs={"class": "form-input"}),
            "price": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "is_urgent": forms.CheckboxInput(attrs={"class": "checkbox-input"}),
            "urgency_surcharge": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "delivery_date": forms.DateInput(
                format="%d-%m-%Y",
                attrs={"class": "form-input js-date", "type": "text", "placeholder": "DD-MM-YYYY"}
            ),
            "trial_date": forms.DateInput(
                format="%d-%m-%Y",
                attrs={"class": "form-input js-date", "type": "text", "placeholder": "DD-MM-YYYY"}
            ),
            "function_date": forms.DateInput(
                format="%d-%m-%Y",
                attrs={"class": "form-input js-date", "type": "text", "placeholder": "DD-MM-YYYY"}
            ),
            "cloth_image": forms.ClearableFileInput(attrs={"class": "form-input"}),
            "special_notes": forms.Textarea(
                attrs={"class": "form-textarea", "placeholder": "Tailor instructions...", "rows": 2}
            ),
            "style_notes": forms.Textarea(
                attrs={"class": "form-textarea", "placeholder": "Design/style notes...", "rows": 2}
            ),
            "voice_note": forms.ClearableFileInput(attrs={"class": "form-input", "accept": "audio/*", "capture": "microphone"}),
        }

    def __init__(self, *args, **kwargs):
        self.order = kwargs.pop("order", None)
        super().__init__(*args, **kwargs)
        self.fields["garment_type"].queryset = GarmentType.objects.filter(is_deleted=False)
        self.fields["delivery_date"].input_formats = ["%d-%m-%Y", "%Y-%m-%d"]
        self.fields["trial_date"].input_formats = ["%d-%m-%Y", "%Y-%m-%d"]
        self.fields["function_date"].input_formats = ["%d-%m-%Y", "%Y-%m-%d"]

        if self.order:
            self.fields["base_measurement"].queryset = CustomerMeasurement.objects.filter(
                is_deleted=False, customer=self.order.customer
            )

        # Pre-fill design work fields when editing an item that has design work
        if self.instance and self.instance.pk:
            try:
                dw = self.instance.design_work
                self.fields["has_design_work"].initial = True
                self.fields["design_work_type"].initial = dw.work_type
                self.fields["design_amount"].initial = dw.amount
            except DesignWork.DoesNotExist:
                pass

    def clean(self):
        cleaned_data = super().clean()
        has_dw = cleaned_data.get("has_design_work")
        dw_type = cleaned_data.get("design_work_type")
        dw_image = cleaned_data.get("design_image")
        price = cleaned_data.get("price")
        delivery_date = cleaned_data.get("delivery_date")

        if price is not None and price <= 0:
            self.add_error("price", "Price must be greater than 0.")
        if not delivery_date:
            cleaned_data["delivery_date"] = _one_month_from_today()

        if has_dw:
            if not dw_type:
                self.add_error("design_work_type", "Work type is required when Design Work is enabled.")
            # On create, require image. On update, allow keeping existing.
            if not dw_image:
                if self.instance and self.instance.pk:
                    # Update: check if existing DesignWork already has an image
                    try:
                        existing_dw = self.instance.design_work
                        if not existing_dw.design_image:
                            self.add_error("design_image", "Design image is required.")
                    except DesignWork.DoesNotExist:
                        self.add_error("design_image", "Design image is required.")
                else:
                    # Create: no existing image possible, so require upload
                    self.add_error("design_image", "Design image is required.")
        return cleaned_data


class OrderItemAddOnForm(forms.ModelForm):
    """Form for adding an add-on charge to an order item."""

    class Meta:
        model = OrderItemAddOn
        fields = ["name", "amount", "notes"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "e.g. Lining, Piping..."}
            ),
            "amount": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "notes": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Optional details..."}
            ),
        }

    def clean_amount(self):
        amount = self.cleaned_data.get("amount")
        if amount is not None and amount <= 0:
            raise forms.ValidationError("Amount must be greater than 0.")
        return amount


class DesignImageForm(forms.ModelForm):
    """Form for uploading a design reference image."""

    class Meta:
        model = OrderItemDesignImage
        fields = ["image", "caption"]
        widgets = {
            "image": forms.ClearableFileInput(attrs={"class": "form-input"}),
            "caption": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Optional caption..."}
            ),
        }


class OrderServiceForm(forms.ModelForm):
    """Form for adding a simple flat service to an order."""

    class Meta:
        model = OrderService
        fields = ["service_type", "quantity", "unit_price", "delivery_date", "notes", "voice_note"]
        widgets = {
            "service_type": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(
                attrs={"class": "form-input", "min": "1"}
            ),
            "unit_price": forms.NumberInput(
                attrs={"class": "form-input", "placeholder": "0.00", "step": "0.01"}
            ),
            "delivery_date": forms.DateInput(
                format="%d-%m-%Y",
                attrs={"class": "form-input js-date", "type": "text", "placeholder": "DD-MM-YYYY"}
            ),
            "notes": forms.TextInput(
                attrs={"class": "form-input", "placeholder": "Optional details..."}
            ),
            "voice_note": forms.ClearableFileInput(
                attrs={"class": "form-input", "accept": "audio/*", "capture": "microphone"}
            ),
        }

    def __init__(self, *args, **kwargs):
        self.order = kwargs.pop("order", None)
        super().__init__(*args, **kwargs)
        from .models import ServiceType
        self.fields["service_type"].queryset = ServiceType.objects.filter(is_active=True)
        self.fields["delivery_date"].input_formats = ["%d-%m-%Y", "%Y-%m-%d"]

    def clean_unit_price(self):
        unit_price = self.cleaned_data.get("unit_price")
        if unit_price is not None and unit_price <= 0:
            raise forms.ValidationError("Amount must be greater than 0.")
        return unit_price

    def clean_quantity(self):
        quantity = self.cleaned_data.get("quantity")
        if quantity is not None and quantity < 1:
            raise forms.ValidationError("Quantity must be at least 1.")
        return quantity

    def clean(self):
        cleaned_data = super().clean()
        delivery_date = cleaned_data.get("delivery_date")

        if not delivery_date:
            cleaned_data["delivery_date"] = _one_month_from_today()

        return cleaned_data
