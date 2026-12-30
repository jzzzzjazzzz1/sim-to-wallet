from django.contrib import admin

from .models import DemoSim, DemoWallet, Transfer


@admin.register(Transfer)
class TransferAdmin(admin.ModelAdmin):
    list_display = ("created", "provider", "sim_number", "amount", "net", "status")


admin.site.register([DemoSim, DemoWallet])
