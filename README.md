# Odoo Database Remote Management

**[Français](#francais) | [English](#english)**

---

<a name="francais"></a>
## Français

### Résumé

Ce module fournit un Hub centralise pour gerer et se connecter a des instances Odoo distantes depuis une base interne. Il resout le probleme d'acces aux bases clientes sur Odoo.SH sans necessiter de compte GitHub individuel pour chaque membre de l'equipe.

### Fonctionnalités

- **Gestion des instances et branches** : enregistrement des instances clientes avec leurs branches (Production, Recette, etc.)
- **Synchronisation des utilisateurs distants** : recuperation des utilisateurs via XML-RPC avec mise a jour automatique des champs `oauth_uid` et `oauth_provider_id`
- **Connexion securisee** : generation de jetons OAuth 2.0 a usage unique (validite 10 minutes) avec nettoyage automatique par cron
- **Usurpation d'identité controlee** : possibilite de se connecter en tant qu'utilisateur distant synchronise, avec tracabilite complete
- **Journal d'acces** : enregistrement de chaque connexion avec methode (standard ou usurpation), duree et raison de deconnexion
- **Controle d'acces** : deux groupes (Utilisateur et Responsable) avec regles d'enregistrement granulaires

### Installation

1. Installer le module `odoo_db_remote_management` sur la base Hub interne.
2. S'assurer que `auth_oauth` est installe sur le Hub ET sur les instances clientes.
3. Configurer le fournisseur OAuth sur les instances clientes pour pointer vers le Hub.

### Configuration

1. Ouvrir le menu **Instances Hub > Configuration > Instances**.
2. Creer une instance (ex: "Client A").
3. Ajouter une branche avec URL, nom de base de donnees et identifiants admin XML-RPC.
4. Cliquer sur **Synchroniser Utilisateurs** pour recuperer la liste distante.
5. Selectionner un utilisateur distant et se connecter.

### Architecture technique

#### Authentification distante via OAuth 2.0 (Flux Implicite)

Le module agit comme un **fournisseur OAuth 2.0** utilisant le **flux implicite** pour l'authentification automatique sur les instances distantes. Ce flux a ete choisi car il ne necessite pas de secret client et est adapte a un environnement de confiance interne.

Etapes du flux :

1. **Generation du jeton** : le Hub genere un jeton d'acces aleatoire (`secrets.token_urlsafe`) et le stocke dans le modele `oauth.access.token` avec une expiration de 10 minutes.
2. **Redirection** : l'utilisateur est redirige vers l'instance distante avec le jeton dans le fragment d'URL : `https://instance.com/auth_oauth/signin#access_token=...&token_type=Bearer&state=...`
3. **Validation** : l'instance distante (via son module `auth_oauth`) appelle le endpoint `/oauth/userinfo` du Hub en transmettant le jeton.
4. **Reponse** : le Hub valide le jeton (non expire, non utilise), le marque comme `used`, et retourne les informations utilisateur avec le champ `sub` correspondant au login distant.
5. **Authentification** : l'instance distante authentifie l'utilisateur en comparant `sub` avec le champ `oauth_uid` du modele `res.users`.

**Securite des jetons** :
- Duree de vie de 10 minutes
- Usage unique (marque `used` apres le premier appel)
- Nettoyage automatique des jetons expires par une tache planifiee quotidienne

### Securite

Le module definit deux niveaux d'acces :

- **Utilisateur Hub** : peut voir les instances, se connecter, et consulter ses propres journaux.
- **Responsable Hub** : acces complet (creation, modification, suppression) et visibilite de tous les journaux.

Des regles d'enregistrement (`ir.rule`) filtrent les branches et les utilisateurs distants en fonction des droits de l'utilisateur connecte.

### Modules compagnons

- [odoo_hub_session_control](https://github.com/amara-baradji/odoo_hub_session_control) : controle et limite des sessions sur les instances clientes
- [odoo_remote_backup](https://github.com/amara-baradji/odoo_remote_backup) : workflow de demande de sauvegardes

---

<a name="english"></a>
## English

### Summary

This module provides a centralized Hub to manage and connect to remote Odoo instances from an internal database. It solves the problem of accessing client databases on Odoo.SH without requiring an individual GitHub account for every team member.

### Features

- **Instance and branch management**: register client instances with their branches (Production, Staging, etc.)
- **Remote user synchronization**: fetch users via XML-RPC with automatic update of `oauth_uid` and `oauth_provider_id` fields
- **Secure connection**: generation of single-use OAuth 2.0 tokens (10-minute validity) with automatic cron cleanup
- **Controlled impersonation**: ability to log in as a synced remote user with full audit trail
- **Access logs**: record every connection with method (standard or impersonation), duration and disconnect reason
- **Access control**: two groups (User and Manager) with granular record rules

### Installation

1. Install the `odoo_db_remote_management` module on the internal Hub database.
2. Ensure `auth_oauth` is installed on the Hub AND on the client instances.
3. Configure the OAuth provider on client instances to point to the Hub.

### Configuration

1. Open the menu **Instance Hub > Configuration > Instances**.
2. Create an instance (e.g. "Client A").
3. Add a branch with URL, database name and admin XML-RPC credentials.
4. Click **Synchronize Users** to fetch the remote list.
5. Select a remote user and connect.

### Technical Architecture

#### Remote Authentication via OAuth 2.0 (Implicit Flow)

The module acts as an **OAuth 2.0 provider** using the **implicit flow** for automatic authentication on remote instances. This flow was chosen because it does not require a client secret and is suitable for an internal trusted environment.

Flow steps:

1. **Token generation**: the Hub generates a random access token (`secrets.token_urlsafe`) and stores it in the `oauth.access.token` model with a 10-minute expiration.
2. **Redirection**: the user is redirected to the remote instance with the token in the URL fragment: `https://instance.com/auth_oauth/signin#access_token=...&token_type=Bearer&state=...`
3. **Validation**: the remote instance (via its `auth_oauth` module) calls the Hub's `/oauth/userinfo` endpoint passing the token.
4. **Response**: the Hub validates the token (not expired, not used), marks it as `used`, and returns user info with the `sub` field matching the remote login.
5. **Authentication**: the remote instance authenticates the user by comparing `sub` with the `oauth_uid` field of the `res.users` model.

**Token security**:
- 10-minute lifetime
- Single-use (marked `used` after the first call)
- Automatic cleanup of expired tokens via a daily scheduled task

### Security

The module defines two access levels:

- **Hub User**: can view instances, connect, and browse their own logs.
- **Hub Manager**: full access (create, update, delete) and visibility on all logs.

Record rules (`ir.rule`) filter branches and remote users according to the connected user's permissions.

### Companion modules

- [odoo_hub_session_control](https://github.com/amara-baradji/odoo_hub_session_control): session control and limits on client instances
- [odoo_remote_backup](https://github.com/amara-baradji/odoo_remote_backup): backup request workflow

---

## License

LGPL-3

## Author

Amara Baradji
