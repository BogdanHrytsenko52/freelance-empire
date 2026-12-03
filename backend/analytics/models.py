from django.conf import settings
from django.db import models

COMPANY_MODEL = getattr(settings, "GAME_COMPANY_MODEL", "companies.Company")