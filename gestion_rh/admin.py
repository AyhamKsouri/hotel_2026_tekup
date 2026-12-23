from django.contrib import admin

from .models import Contract, Leave, Payslip

admin.site.register(Contract)
admin.site.register(Payslip)
admin.site.register(Leave)
