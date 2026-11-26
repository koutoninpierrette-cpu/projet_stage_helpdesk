from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Utilisateur de l'application, avec un rôle métier."""

    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        AGENT = "AGENT", "Agent de support"
        SUPERVISOR = "SUPERVISOR", "Superviseur"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    def __str__(self):
        return self.get_full_name() or self.username

    def save(self, *args, **kwargs):
        # Un compte créé par `createsuperuser` reçoit le rôle Superviseur.
        if self.is_superuser and self.role == self.Role.CLIENT:
            self.role = self.Role.SUPERVISOR
        super().save(*args, **kwargs)

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT and not self.is_superuser

    @property
    def is_agent(self):
        return self.role == self.Role.AGENT

    @property
    def is_supervisor(self):
        return self.role == self.Role.SUPERVISOR or self.is_superuser

    @property
    def is_staff_member(self):
        """Agent ou superviseur : personne qui traite les tickets."""
        return self.is_agent or self.is_supervisor
