"""Authentification de bout en bout : connexion, déconnexion, inscription,
mot de passe oublié et changement de mot de passe."""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "essi", email="essi@exemple.tg", password="AncienMdp!2026", first_name="Essi")

    def login(self, password):
        return self.client.post(reverse("login"), {"username": "essi", "password": password})

    def test_login_success_failure_and_redirects(self):
        # Page protégée -> redirection vers la connexion
        r = self.client.get(reverse("tickets:list"))
        self.assertRedirects(r, reverse("login") + "?next=" + reverse("tickets:list"))
        # Mauvais mot de passe
        r = self.login("faux")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Identifiant ou mot de passe incorrect")
        # Bon mot de passe, avec retour à la page demandée
        r = self.client.post(reverse("login") + "?next=/tickets/",
                             {"username": "essi", "password": "AncienMdp!2026", "next": "/tickets/"})
        self.assertRedirects(r, "/tickets/")
        # Déjà connecté : la page de connexion et l'inscription renvoient au tableau de bord
        self.assertRedirects(self.client.get(reverse("login")), reverse("tickets:dashboard"))
        self.assertRedirects(self.client.get(reverse("signup")), reverse("tickets:dashboard"))

    def test_logout(self):
        self.client.force_login(self.user)
        # GET n'est pas accepté (protection contre la déconnexion forcée)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        r = self.client.post(reverse("logout"), follow=True)
        self.assertRedirects(r, reverse("login"))
        self.assertContains(r, "Vous êtes déconnecté.")
        self.assertRedirects(self.client.get(reverse("tickets:dashboard")),
                             reverse("login") + "?next=/")

    def test_signup_requires_unique_email(self):
        r = self.client.post(reverse("signup"), {
            "username": "autre", "first_name": "A", "last_name": "B",
            "email": "ESSI@exemple.tg", "phone": "",
            "password1": "MotDePasse!2026", "password2": "MotDePasse!2026",
        })
        self.assertContains(r, "Un compte utilise déjà cette adresse e-mail.")
        self.assertFalse(User.objects.filter(username="autre").exists())

    def test_password_reset_full_flow(self):
        r = self.client.get(reverse("password_reset"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(self.client.get(reverse("login")), reverse("password_reset"))

        # 1. Demande : e-mail envoyé avec un lien
        r = self.client.post(reverse("password_reset"), {"email": "essi@exemple.tg"})
        self.assertRedirects(r, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["essi@exemple.tg"])
        link = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)

        # 2. Le lien redirige vers le formulaire de nouveau mot de passe
        r = self.client.get(link, follow=True)
        self.assertContains(r, "Nouveau mot de passe")
        form_url = r.redirect_chain[-1][0]

        # 3. Mots de passe différents refusés, puis nouveau mot de passe accepté
        r = self.client.post(form_url, {"new_password1": "NouveauMdp!2026",
                                        "new_password2": "Autre!2026xx"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(form_url, {"new_password1": "NouveauMdp!2026",
                                        "new_password2": "NouveauMdp!2026"})
        self.assertRedirects(r, reverse("password_reset_complete"))

        # 4. L'ancien mot de passe ne marche plus, le nouveau oui
        self.assertEqual(self.login("AncienMdp!2026").status_code, 200)
        self.assertRedirects(self.login("NouveauMdp!2026"), reverse("tickets:dashboard"))

        # 5. Le lien ne peut pas être réutilisé
        self.client.post(reverse("logout"))
        r = self.client.get(link, follow=True)
        self.assertContains(r, "Lien invalide")

    def test_password_reset_unknown_email_reveals_nothing(self):
        r = self.client.post(reverse("password_reset"), {"email": "inconnu@exemple.tg"})
        self.assertRedirects(r, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_password_change(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("tickets:dashboard")),
                            reverse("password_change"))
        r = self.client.post(reverse("password_change"), {
            "old_password": "faux", "new_password1": "NouveauMdp!2026",
            "new_password2": "NouveauMdp!2026"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse("password_change"), {
            "old_password": "AncienMdp!2026", "new_password1": "NouveauMdp!2026",
            "new_password2": "NouveauMdp!2026"}, follow=True)
        self.assertRedirects(r, reverse("tickets:dashboard"))
        self.assertContains(r, "Votre mot de passe a été modifié.")  # toujours connecté
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NouveauMdp!2026"))
