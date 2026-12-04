from django.conf import settings

COMPANY_MODEL = getattr(settings, "GAME_COMPANY_MODEL", "companies.Company")
