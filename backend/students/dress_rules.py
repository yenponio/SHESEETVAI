"""Dress-code rules that OSA can relax from System Settings.

Rainy Day Mode excuses footwear (the AI reports open footwear as "Slippers
detected"). It is on only for the local day it was switched on and turns off
by itself at midnight, so it can never be left on by accident.
"""
import re

from django.utils import timezone

from .models import SystemSetting

FOOTWEAR = re.compile(r"slipper|flip[\s-]?flop|sandal|footwear|open[\s-]?toe", re.IGNORECASE)


def rainy_mode_active(setting=None):
    setting = setting or SystemSetting.current()
    return setting.rainy_mode_date == timezone.localdate()


def split_excused(violations, rainy):
    """Return (counted, excused). In rainy mode footwear items are excused."""
    if not rainy:
        return list(violations), []
    counted = [item for item in violations if not FOOTWEAR.search(str(item))]
    excused = [item for item in violations if FOOTWEAR.search(str(item))]
    return counted, excused
