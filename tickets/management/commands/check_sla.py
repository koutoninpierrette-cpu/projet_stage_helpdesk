from django.core.management.base import BaseCommand

from tickets.services.sla import check_sla


class Command(BaseCommand):
    help = "Vérifie les SLA des tickets ouverts et envoie les alertes."

    def handle(self, *args, **options):
        at_risk, breached = check_sla()
        self.stdout.write(self.style.SUCCESS(
            f"Vérification terminée : {at_risk} ticket(s) à risque, {breached} dépassé(s)."
        ))
