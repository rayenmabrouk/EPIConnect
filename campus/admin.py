from django.contrib import admin

from .models import Attendance, Club, Event, Membership


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    raw_id_fields = ('user',)


class AttendanceInline(admin.TabularInline):
    model = Attendance
    extra = 0
    raw_id_fields = ('user',)


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ('name', 'field', 'lead')
    list_filter = ('field',)
    search_fields = ('name', 'description')
    raw_id_fields = ('lead',)
    inlines = [MembershipInline]


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'club', 'starts_at', 'location')
    list_filter = ('kind', 'starts_at')
    search_fields = ('title', 'description', 'location')
    raw_id_fields = ('created_by',)
    inlines = [AttendanceInline]
