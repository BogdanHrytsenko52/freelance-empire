from django.urls import path

from .views import ContractAcceptView, ContractDetailView, ContractListView

app_name = "contracts"

urlpatterns = [
    path("", ContractListView.as_view(), name="contract-list"),
    path("<int:pk>/", ContractDetailView.as_view(), name="contract-detail"),
    path("<int:pk>/accept/", ContractAcceptView.as_view(), name="contract-accept"),
]
