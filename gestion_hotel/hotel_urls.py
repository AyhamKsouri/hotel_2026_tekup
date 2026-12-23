from django.urls import path

from . import client_views as c
from . import hotel_views as v
from . import manage_views as m
from . import review_views as rv

urlpatterns = [
    # espace client
    path('browse/', c.client_hotels, name='client_hotels'),
    path('browse/<int:pk>/', c.client_hotel_detail, name='client_hotel_detail'),
    path('browse/<int:pk>/book/', c.client_hotel_book, name='client_hotel_book'),
    path('browse/<int:pk>/chambres/<slug:category>/', c.client_room_type, name='client_room_type'),
    # espace admin
    path('', v.hotel_list, name='hotel_list'),
    path('new/', v.hotel_new, name='hotel_new'),
    path('<int:pk>/', m.hotel_detail, name='hotel_detail'),
    path('<int:pk>/informations/', m.hotel_info, name='hotel_info'),
    path('<int:pk>/chambres/', m.hotel_rooms, name='hotel_rooms'),
    path('<int:pk>/formules/', m.hotel_plans, name='hotel_plans'),
    path('<int:pk>/equipements/', m.hotel_amenities, name='hotel_amenities'),
    path('<int:pk>/verification/', rv.hotel_verify, name='hotel_verify'),
    path('<int:pk>/verification/envoyer/', rv.hotel_submit, name='hotel_submit'),
    path('<int:pk>/verification/document/<int:doc_pk>/supprimer/', rv.hotel_doc_delete, name='hotel_doc_delete'),
    path('document/<int:doc_pk>/', rv.hotel_doc, name='hotel_doc'),
    # super-administrateur : vérification des hôtels
    path('validation/', rv.review_queue, name='review_queue'),
    path('validation/<int:pk>/', rv.review_detail, name='review_detail'),
    path('validation/<int:pk>/decision/', rv.review_decide, name='review_decide'),
    path('<int:pk>/step/<int:step>/', v.hotel_step, name='hotel_step'),
    path('<int:pk>/images/add/', v.hotel_image_add, name='hotel_image_add'),
    path('<int:pk>/images/<int:image_pk>/delete/', v.hotel_image_delete, name='hotel_image_delete'),
    path('<int:pk>/delete/', v.hotel_delete, name='hotel_delete'),
]
