from django.urls import path # type: ignore
from . import views
from django.contrib.auth import views as auth_views # type: ignore

urlpatterns = [

    path('', views.landing, name='landing'),
    path('signup/', views.sign_up, name='signup'),
    path('login/', auth_views.LoginView.as_view(template_name='brews/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('history/', views.brew_history, name='brew_history'),
    path('batch/new/', views.batch_new, name='batch_new'),
    path('recipes/', views.recipe_list, name='recipe_list'),
    path('recipe/<int:pk>/', views.recipe_detail, name='recipe_detail'),
    path('recipe/new/', views.recipe_create, name='recipe_create'),
    path('recipe/<int:recipe_pk>/edit/', views.recipe_edit, name='recipe_edit'),
    path('recipe/estimate/', views.recipe_estimate, name='recipe_estimate'),
    path('recipe/<int:recipe_pk>/estimate/', views.recipe_estimate, name='recipe_estimate'),
    path('recipe/<int:recipe_pk>/delete/', views.recipe_delete, name='recipe_delete'),
    path('recipe/<int:recipe_pk>/session/new/', views.session_create, name='session_create'),
    path('session/<int:pk>/', views.session_detail, name='session_detail'),
    path('session/<int:pk>/edit/', views.session_edit, name='session_edit'),
    path('session/<int:pk>/delete/', views.session_delete, name='session_delete'),
    path('session/<int:pk>/status/', views.session_status, name='session_status'),
    path('hops/', views.hop_list, name='hop_list'),
    path('hops/<int:pk>/', views.hop_detail, name='hop_detail'),
    path('grains/', views.grain_list, name='grain_list'),
    path('yeasts/', views.yeast_list, name='yeast_list'),
]