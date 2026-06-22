from django.contrib import admin
from .models import Shop


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "phone_number", "email", "printer_ip", "created_at")
    search_fields = ("name", "city", "phone_number", "email")
    list_filter = ("city", "created_at")
    ordering = ("-created_at",)
