from django.contrib import admin

from .models import Category, Intervention, SLAPolicy, Ticket


class InterventionInline(admin.TabularInline):
    model = Intervention
    extra = 0
    can_delete = False
    readonly_fields = ("created_at", "author", "action", "old_value", "new_value",
                       "comment", "is_internal")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "priority", "status", "client", "agent",
                    "resolution_due")
    list_filter = ("status", "priority", "category")
    search_fields = ("reference", "title", "description")
    readonly_fields = ("reference", "created_at", "response_due", "resolution_due",
                       "first_response_at", "resolved_at", "closed_at", "total_paused")
    inlines = [InterventionInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    filter_horizontal = ("agents",)


@admin.register(SLAPolicy)
class SLAPolicyAdmin(admin.ModelAdmin):
    list_display = ("priority", "response_hours", "resolution_hours")


@admin.register(Intervention)
class InterventionAdmin(admin.ModelAdmin):
    list_display = ("ticket", "action", "author", "created_at")
    list_filter = ("action",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
