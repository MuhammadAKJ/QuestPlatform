from django.urls import path

from app.views import auth

urlpatterns = [
    path('register', auth.register, name='register'),
    path('login', auth.login_view, name='login'),
    path('logout', auth.logout_view, name='logout'),
]
