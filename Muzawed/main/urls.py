from django.urls import path
from . import views

app_name = 'main'

urlpatterns = [
    path('', views.index_view, name='index_view'),
    path('contact/', views.contact_view, name='contact_view'),
    path('about/', views.about_view, name='about_view'),
    path('photo-credits/', views.credits_view, name='credits_view'),
    path('supplier/', views.index_view, name='supplier_home'),
    path('store-status-handler/', views.store_status_handler, name='store_status_handler'),
    path('our-suppliers/', views.our_suppliers_view, name='our_suppliers'),
]
