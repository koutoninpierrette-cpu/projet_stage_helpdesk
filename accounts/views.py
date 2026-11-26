from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from .forms import SignUpForm


class LoginView(auth_views.LoginView):
    redirect_authenticated_user = True  # déjà connecté -> tableau de bord


class LogoutView(auth_views.LogoutView):
    """Déconnexion (POST uniquement) avec message de confirmation."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.info(request, "Vous êtes déconnecté.")
        return response


class PasswordResetView(auth_views.PasswordResetView):
    """Étape 1 : saisie de l'e-mail, envoi d'un lien de réinitialisation.

    Le message affiché est identique que l'adresse existe ou non, pour ne pas
    révéler quels e-mails sont inscrits.
    """
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"


class PasswordChangeView(auth_views.PasswordChangeView):
    """Changement de mot de passe : la session reste ouverte après la modification."""
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("tickets:dashboard")

    def form_valid(self, form):
        messages.success(self.request, "Votre mot de passe a été modifié.")
        return super().form_valid(form)


def signup(request):
    if request.user.is_authenticated:
        return redirect("tickets:dashboard")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Compte créé. Vous pouvez ouvrir votre premier ticket.")
            return redirect("tickets:dashboard")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})
