from django.urls import path
from .views import CurrentMarketView, MarketHistoryListView, MarketCompetitionView

urlpatterns = [
    path("market/current/", CurrentMarketView.as_view(), name="market-current"),
    path("market/history/", MarketHistoryListView.as_view(), name="market-history"),
    path("market/competition/", MarketCompetitionView.as_view(), name="market-competition"),
]