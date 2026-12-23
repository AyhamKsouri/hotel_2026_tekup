from django.urls import path

from . import views as v

urlpatterns = [
    path('today/', v.menu_today, name='menu_today'),
    path('today/add/', v.menu_today_add, name='menu_today_add'),
    path('today/<int:pk>/edit/', v.menu_today_edit, name='menu_today_edit'),
    path('today/<int:pk>/delete/', v.menu_today_delete, name='menu_today_delete'),
    path('menus/', v.menu_list, name='menu_list'),
    path('menus/add/', v.menu_add, name='menu_add'),
    path('menus/<int:pk>/edit/', v.menu_edit, name='menu_edit'),
    path('menus/<int:pk>/delete/', v.menu_delete, name='menu_delete'),
    path('semaine/', v.menu_week, name='menu_week'),
    path('semaine/copier/', v.menu_copy_day, name='menu_copy_day'),
    path('stock/', v.stock_list, name='stock_list'),
    path('stock/<int:pk>/ajuster/', v.stock_adjust, name='stock_adjust'),
    path('courses/', v.shopping_list, name='shopping_list'),
    path('stock/add/', v.stock_add, name='stock_add'),
    path('stock/<int:pk>/edit/', v.stock_edit, name='stock_edit'),
    path('stock/<int:pk>/delete/', v.stock_delete, name='stock_delete'),
]
