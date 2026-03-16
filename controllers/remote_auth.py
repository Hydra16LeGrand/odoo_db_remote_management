import logging
from urllib.parse import urlparse

from odoo import http
from odoo.http import request
from odoo.exceptions import UserError, AccessError

_logger = logging.getLogger(__name__)


class RemoteAuthController(http.Controller):
    """Contrôleur pour gérer l'authentification automatique sur les instances distantes."""

    @http.route('/test/ping', type='http', auth='public')
    def test_ping(self):
        """Route de test simple pour vérifier que le contrôleur est chargé."""
        return "PONG - Le contrôleur est chargé!"

    @http.route(
        "/instance/connect_branch/<int:branch_id>",
        type="http",
        auth="user",
        website=False,
    )
    def connect_to_branch(self, branch_id, **kwargs):
        """
        Authentifie l'utilisateur sur une branche spécifique.
        Routes basée sur l'ID de la branche (robuste aux changements de nom).
        """
        # Récupérer la branche
        branch_record = request.env["instance.hub.branch"].browse(branch_id)
        if not branch_record.exists():
            raise UserError("Branche introuvable.")
        
        instance = branch_record.instance_id
        
        # Vérifier les droits d'accès
        branch_record._check_user_access()

        if not branch_record.url:
            raise UserError(f"URL de la branche '{branch_record.name}' non configurée.")

        # Vérifier que le nom de la base de données est configuré sur LA BRANCHE
        if not branch_record.database_name:
            raise UserError(
                f"Le nom de la base de données n'est pas configuré pour la branche '{branch_record.name}'."
            )

        # Analyser l'URL pour obtenir le domaine
        parsed_url = urlparse(branch_record.url)
        base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"

        # Déterminer pour quel utilisateur générer le jeton
        target_user = request.env.user
        login_override = False
        
        remote_user_id = kwargs.get('remote_user_id')
        remote_user_name_log = False
        remote_user_login_log = False
        connection_method = 'standard'
        
        if remote_user_id:
            # Usurpation d'identité d'un utilisateur distant
            remote_user = request.env['instance.hub.remote.user'].browse(int(remote_user_id))
            if remote_user.exists():
                login_override = remote_user.login
                remote_user_name_log = remote_user.name
                remote_user_login_log = remote_user.login
                
                # On considère une usurpation uniquement si les logins diffèrent
                if remote_user.login != request.env.user.login:
                    connection_method = 'impersonation'
                    _logger.info(f"Usurpation utilisateur DISTANT {remote_user.login}")
                else:
                    connection_method = 'standard'
                    _logger.info(f"Connexion en tant que SOI-MÊME (explicite) {remote_user.login}")

        # Logger l'accès (Après avoir déterminé le contexte)
        access_log = request.env["instance.hub.access.log"].create(
            {
                "instance_id": instance.id,
                "user_id": request.env.user.id,
                "branch_name": branch_record.name,
                "opened_at": http.request.env.cr.now(),
                "remote_user_name": remote_user_name_log,
                "remote_user_login": remote_user_login_log,
                "connection_method": connection_method,
            })

        # === OAuth 2.0 Flux Implicite ===
        # Générer le jeton d'accès directement (pas de code d'autorisation nécessaire)
        import secrets
        import time
        import json
        
        access_token = secrets.token_urlsafe(64)
        
        _logger.info(f"Génération du jeton d'accès OAuth pour l'utilisateur {target_user.name}")
        
        # Stocker le jeton d'accès pour l'utilisateur CIBLE
        request.env['oauth.access.token'].create({
            'token': access_token,
            'user_id': target_user.id,
            'instance_id': instance.id,
            'login_override': login_override, 
            'expires_at': time.time() + 600  # 10 minutes
        })
        
        # Récupérer l'ID du fournisseur OAuth
        # 1. De l'utilisateur distant (si usurpation d'identité)
        # 2. De la branche (si configuré)
        # 3. De l'instance (par défaut)
        oauth_provider_id = 0
        
        if remote_user_id and target_user == request.env.user: 
            # Note: target_user est request.env.user initialement
            pass
        
        # Refetcher l'utilisateur distant si nécessaire ou utiliser la logique ci-dessus
        current_oauth_provider_id = branch_record.oauth_provider_id or instance.oauth_provider_id
        
        if remote_user_id:
             remote_user = request.env['instance.hub.remote.user'].browse(int(remote_user_id))
             if remote_user.exists() and remote_user.oauth_provider_id:
                 current_oauth_provider_id = remote_user.oauth_provider_id
        
        if not current_oauth_provider_id:
            # Avertissement de repli si non configuré
            _logger.warning(f"ID Fournisseur OAuth non configuré pour l'instance {instance.name} (branche {branch_record.name}). Valeur par défaut 0.")
            current_oauth_provider_id = 0
        
        # Construire le paramètre state (requis par auth_oauth)
        state = json.dumps({
            'd': branch_record.database_name,  # Nom de la base de données de la BRANCHE
            'p': int(current_oauth_provider_id),        # ID du provider sur l'instance distante
            'r': '/web?hub_managed=1'
                f'&session_max_duration={branch_record.session_max_duration or 45}'
                f'&session_warn_before={branch_record.session_warn_before or 5}'
                + (f'&session_disconnect_time={branch_record.session_disconnect_time}'
                   if branch_record.session_disconnect_enabled else '')
                + f'&hub_log_id={access_log.id}'
                + f'&hub_url={request.httprequest.url_root.rstrip("/")}'
        })
        
        # Construire l'URL de redirection avec le jeton dans le FRAGMENT (#)
        # Le state JSON contient des & (dans le param 'r'), il FAUT l'encoder
        # sinon le & est interprété comme séparateur de fragment et le JSON est tronqué.
        import urllib.parse
        redirect_url = (
            f"{base_url}/auth_oauth/signin"
            f"#access_token={access_token}"
            f"&token_type=Bearer"
            f"&state={urllib.parse.quote(state)}"
        )
        
        _logger.info(f"Redirection vers OAuth signin sur {instance.name}")
        
        # Redirect to remote instance
        from werkzeug.utils import redirect as werkzeug_redirect
        return werkzeug_redirect(redirect_url, code=302)
