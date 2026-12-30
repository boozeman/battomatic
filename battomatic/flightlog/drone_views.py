from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Sum
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from .models import Drone


class DroneList(ListView):
    queryset = Drone.objects.annotate(
        flight_count=Count("sessions__flights"),
        total_flight_time=Sum("sessions__flights__flight_time"),
    ).order_by("name")


class DroneEditor(LoginRequiredMixin):
    model = Drone
    fields = ["name", "manufacturer", "brand", "model", "dry_weight_g", "motor_kv", "notes"]
    success_url = reverse_lazy("flightlog:drone-list")


class DroneCreate(DroneEditor, CreateView):
    pass


class DroneUpdate(DroneEditor, UpdateView):
    pass
