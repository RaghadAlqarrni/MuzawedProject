from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views


app_name = 'accounts' 

urlpatterns = [
  path('password/reset/', views.ThrottledPasswordResetView.as_view(), name='password_reset'),
  path('password/reset/sent/', auth_views.PasswordResetDoneView.as_view(template_name='accounts/password/reset_done.html'), name='password_reset_done'),
  path('password/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
      template_name='accounts/password/reset_confirm.html', success_url=reverse_lazy('accounts:password_reset_complete')), name='password_reset_confirm'),
  path('password/reset/done/', auth_views.PasswordResetCompleteView.as_view(template_name='accounts/password/reset_complete.html'), name='password_reset_complete'),
  path('signup/', views.sign_up_beneficiary, name='sign_up_beneficiary'),
  path('signup/supplier/', views.sign_up_supplier, name='sign_up_supplier'),
  path('signin/', views.sign_in, name="sign_in"),
  path('logout/', views.log_out, name="log_out"),

  path('profile/<user_name>/', views.beneficiary_profile_view, name="beneficiary_profile_view"),
  path('update/profile', views.update_beneficiary_profile, name='update_beneficiary_profile'),
  
  path('profile/supplier/<user_name>/', views.supplier_profile_view, name='supplier_profile_view'),
  path('update/profile/supplier', views.update_supplier_profile, name='update_supplier_profile'),
  path('delete_supplier_account/', views.delete_supplier_account, name='delete_supplier_account'),




]
