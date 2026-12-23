from django.urls import path

from . import recruit_views as r
from . import views as v

urlpatterns = [
    path('rh/equipe/', v.team, name='rh_team'),
    path('rh/equipe/nouveau/', v.employee_add, name='rh_employee_add'),
    path('rh/equipe/<int:pk>/', v.employee_detail, name='rh_employee'),
    path('rh/equipe/<int:pk>/modifier/', v.employee_edit, name='rh_employee_edit'),
    path('rh/equipe/<int:pk>/activer/', v.employee_toggle, name='rh_employee_toggle'),
    path('rh/equipe/<int:pk>/fin-de-contrat/', v.employee_release, name='rh_employee_release'),
    # recrutement (recruteur)
    path('recrutement/offres/', r.offers, name='recruit_offers'),
    path('recrutement/offres/nouvelle/', r.offer_form, name='recruit_offer_new'),
    path('recrutement/offres/<int:pk>/', r.offer_detail, name='recruit_offer'),
    path('recrutement/offres/<int:pk>/modifier/', r.offer_form, name='recruit_offer_edit'),
    path('recrutement/candidatures/<int:pk>/etape/', r.application_move, name='recruit_application_move'),
    path('recrutement/candidats/', r.talent, name='recruit_talent'),
    path('recrutement/candidats/<int:pk>/', r.candidate, name='recruit_candidate'),
    path('recrutement/candidats/<int:pk>/proposer/', r.proposal_new, name='recruit_proposal_new'),
    path('recrutement/propositions/', r.proposals_sent, name='recruit_proposals'),
    path('recrutement/propositions/<int:pk>/annuler/', r.proposal_cancel, name='recruit_proposal_cancel'),
    path('cv/<int:pk>/', r.cv_download, name='cv_download'),
    # offres d'emploi (publiques) et espace du candidat
    path('emplois/', r.job_board, name='job_board'),
    path('emplois/<int:pk>/', r.job_detail, name='job_detail'),
    path('mes-candidatures/', r.my_applications, name='my_applications'),
    path('mes-candidatures/<int:pk>/retirer/', r.application_withdraw, name='application_withdraw'),
    path('mes-propositions/', r.my_proposals, name='my_proposals'),
    path('mes-propositions/<int:pk>/<str:decision>/', r.proposal_answer, name='proposal_answer'),
    path('mon-profil-pro/', r.my_profile, name='my_profile'),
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
