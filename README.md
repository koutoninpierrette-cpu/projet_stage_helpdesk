# HelpDesk – Système de gestion des tickets de support

Application web Django de gestion des demandes d'assistance client :
création et attribution des tickets, gestion des priorités, suivi des délais
de traitement (SLA) et historique complet des interventions.

**Technologies :** Python 3.11+, Django 5.1, PostgreSQL, HTML/CSS/JavaScript.

---

## 1. Fonctionnalités

| Besoin du sujet | Réalisation |
|---|---|
| Création des tickets | Formulaire client ; référence unique `TCK-AAAA-NNNNN` |
| Attribution | Automatique (agent compétent pour la catégorie et le moins chargé) ou manuelle par le superviseur |
| Gestion des priorités | Matrice impact × urgence → Critique / Haute / Moyenne / Basse ; modifiable par un agent |
| Suivi des SLA | Échéances de 1re réponse et de résolution, compte à rebours, états « à risque » (≥ 75 %) et « dépassé », pause pendant l'attente client, alertes e-mail |
| Historique | Table `Intervention` immuable : création, attribution, statut, priorité, commentaires, notes internes, alertes SLA |

Rôles : **Client** (ses tickets), **Agent** (tickets qui lui sont attribués),
**Superviseur** (tous les tickets, attribution, administration).

## 2. Installation (Windows / VS Code)

```bash
# 1. Cloner ou décompresser le projet, puis ouvrir le dossier dans VS Code
cd helpdesk

# 2. Environnement virtuel
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

# 3. Dépendances
pip install -r requirements.txt
```

### Base PostgreSQL

Dans **pgAdmin** ou **psql**, créer la base :

```sql
CREATE DATABASE helpdesk;
```

Copier `.env.example` en `.env` et renseigner le mot de passe PostgreSQL :

```
DB_NAME=helpdesk
DB_USER=postgres
DB_PASSWORD=votre_mot_de_passe
```

### Initialisation

```bash
python manage.py migrate        # crée les tables
python manage.py init_demo      # données de démonstration (facultatif)
python manage.py runserver
```

Ouvrir http://127.0.0.1:8000 dans Chrome ou Firefox.

Comptes de démonstration (mot de passe `Demo2026!`) :

| Identifiant | Rôle |
|---|---|
| `superviseur` | Superviseur |
| `kofi`, `ama`, `yao` | Agents |
| `client1`, `client2` | Clients |
| `admin` | Superviseur + accès à `/admin` |

Pour créer votre propre administrateur : `python manage.py createsuperuser`
puis lui donner le rôle « Superviseur » dans `/admin`.

## 3. Surveillance des SLA

La commande suivante détecte les tickets à risque ou en dépassement,
l'enregistre dans l'historique et envoie une alerte (affichée dans la console
en développement) :

```bash
python manage.py check_sla
```

À planifier toutes les 5 minutes : **Planificateur de tâches** sous Windows,
ou `cron` sous Linux :

```
*/5 * * * * cd /chemin/helpdesk && venv/bin/python manage.py check_sla
```

## 4. Tests

```bash
python manage.py test
```

18 tests couvrent la matrice de priorité, le calcul et la pause des SLA,
l'attribution automatique, les transitions interdites, l'immuabilité de
l'historique, les droits d'accès par rôle et un parcours complet de bout en bout
(inscription, création, attribution, traitement, attente client, clôture).

## 5. Git et GitHub

```bash
git init
git add .
git commit -m "Version initiale du système de gestion des tickets"
git branch -M main
git remote add origin https://github.com/VOTRE_COMPTE/helpdesk.git
git push -u origin main
```

Le fichier `.env` (mots de passe) est exclu par `.gitignore` : ne le publiez jamais.

## 6. Structure du projet

```
helpdesk/
├── config/               Paramètres et URLs du projet
├── accounts/             Utilisateur personnalisé (rôles), connexion, inscription
├── tickets/
│   ├── models.py         Ticket, Categorie, PolitiqueSLA, Intervention
│   ├── services/
│   │   ├── workflow.py   Règles métier : création, attribution, statuts, priorité
│   │   └── sla.py        Surveillance des SLA et alertes
│   ├── views.py          Tableau de bord, liste, détail, actions
│   ├── management/commands/  check_sla, init_demo
│   └── tests/            Tests automatisés
├── templates/            Pages HTML
├── static/               CSS et JavaScript
└── docs/uml/             Diagrammes UML (sources PlantUML + images PNG)
```

## 7. Diagrammes UML

Dans `docs/uml/` : cas d'utilisation, classes, séquence (création d'un ticket,
surveillance SLA), états-transitions, activité et déploiement.
Les fichiers `.puml` se modifient dans VS Code avec l'extension **PlantUML**
(Alt+D pour l'aperçu) ; les `.png` sont prêts à insérer dans le rapport.
