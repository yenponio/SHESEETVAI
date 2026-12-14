from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .academic_periods import period_for_new_record
from .models import AccessAttempt, AIInspection, EntryLog, Violation, ViolationReport


@receiver(pre_save, sender=AccessAttempt)
@receiver(pre_save, sender=AIInspection)
@receiver(pre_save, sender=ViolationReport)
@receiver(pre_save, sender=Violation)
def tag_academic_period(sender, instance, raw=False, **kwargs):
    """New semester-specific records belong to the active academic period
    (or their parent record's period). Existing rows are never re-tagged here."""
    if raw or instance.pk is not None or instance.academic_period_id is not None:
        return
    instance.academic_period_id = period_for_new_record(instance)


@receiver(post_save, sender=AccessAttempt)
def create_logs(sender, instance, created, **kwargs):
    if instance.entered:
        EntryLog.objects.get_or_create(
            attempt=instance,
            defaults={"status": "Access Granted"},
        )
    # Final violations are saved only by gate.save_violation after both
    # OSA confirmation and entry; this signal must not duplicate reports.
