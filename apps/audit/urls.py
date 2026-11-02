from django.urls import path

from apps.audit.views import audit_list

urlpatterns = [path("", audit_list, name="audit_list")]
