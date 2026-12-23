from django.urls import path

from . import views as v

urlpatterns = [
    path('rh/equipe/', v.team, name='rh_team'),
    path('rh/equipe/nouveau/', v.employee_add, name='rh_employee_add'),
    path('rh/equipe/<int:pk>/', v.employee_detail, name='rh_employee'),
    path('rh/equipe/<int:pk>/modifier/', v.employee_edit, name='rh_employee_edit'),
    path('rh/equipe/<int:pk>/activer/', v.employee_toggle, name='rh_employee_toggle'),
    path('rh/paie/', v.payroll, name='rh_payroll'),
    path('rh/paie/preparer/', v.payroll_generate, name='rh_payroll_generate'),
    path('rh/paie/tout-payer/', v.payroll_pay_all, name='rh_payroll_pay_all'),
    path('rh/paie/<int:pk>/', v.payslip_edit, name='rh_payslip_edit'),
    path('rh/paie/<int:pk>/payer/', v.payslip_pay, name='rh_payslip_pay'),
    path('rh/paie/<int:pk>/imprimer/', v.payslip_print, name='rh_payslip_print'),
    path('rh/conges/', v.leaves, name='rh_leaves'),
    path('rh/conges/<int:pk>/<str:decision>/', v.leave_decide, name='rh_leave_decide'),
    path('mon-espace/', v.my_space, name='rh_my_space'),
    path('mon-espace/conges/<int:pk>/annuler/', v.my_leave_cancel, name='rh_my_leave_cancel'),
]
