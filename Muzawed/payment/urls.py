from django.urls import path

from . import views

app_name = 'payment'

urlpatterns = [
    path('pay/<int:order_id>/', views.payment_page, name='payment_page'),
    path('callback/<int:order_id>/', views.moyasar_callback, name='moyasar_callback'),
]
