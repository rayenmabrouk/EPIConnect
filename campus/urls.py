from django.urls import path

from . import views

app_name = 'campus'

urlpatterns = [
    path('events/', views.EventListView.as_view(), name='events'),
    path('events/create/', views.EventCreateView.as_view(), name='event_create'),
    path('events/<int:pk>/', views.EventDetailView.as_view(), name='event'),
    path('events/<int:pk>/edit/', views.EventUpdateView.as_view(), name='event_edit'),
    path('events/<int:pk>/cancel/', views.EventDeleteView.as_view(), name='event_delete'),
    path('events/<int:pk>/attend/', views.AttendView.as_view(), name='attend'),
    path('events/<int:pk>/calendar.ics', views.EventCalendarView.as_view(), name='event_ics'),
    path('clubs/', views.ClubListView.as_view(), name='clubs'),
    path('clubs/create/', views.ClubCreateView.as_view(), name='club_create'),
    path('clubs/<int:pk>/', views.ClubDetailView.as_view(), name='club'),
    path('clubs/<int:pk>/edit/', views.ClubUpdateView.as_view(), name='club_edit'),
    path('clubs/<int:pk>/membership/', views.MembershipView.as_view(), name='membership'),
    path('school/', views.SchoolView.as_view(), name='school'),
]
