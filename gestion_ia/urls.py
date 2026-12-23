from django.urls import path

from . import views

urlpatterns = [
    path('ia/', views.ai_home, name='ai_home'),
    path('ia/groupe/', views.ai_group, name='ai_group'),
    path('ia/hotels/', views.ai_owner, name='ai_owner'),
    path('ia/hotels/<int:pk>/', views.ai_owner, name='ai_owner_hotel'),
    path('ia/equipe/', views.ai_hr, name='ai_hr'),
    path('ia/equipe/<int:pk>/', views.ai_hr, name='ai_hr_hotel'),
    path('ia/modeles/', views.ai_models, name='ai_models'),
]
