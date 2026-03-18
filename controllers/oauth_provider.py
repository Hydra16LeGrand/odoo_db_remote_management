# -*- coding: utf-8 -*-
import logging
import time
import json
from odoo import http, fields
from odoo.http import request

_logger = logging.getLogger(__name__)


class OAuthProviderController(http.Controller):
    """Fournisseur OAuth 2.0 - Flux Implicite pour authentification instance distante"""

    @http.route('/oauth/userinfo', type='http', auth='none', csrf=False, methods=['GET'])
    def userinfo(self, **kwargs):
        """
        Endpoint OAuth UserInfo.
        Retourne les informations utilisateur basées sur le jeton d'accès fourni dans le header Authorization.
        
        Ce endpoint est appelé par l'instance Odoo distante (client OAuth)
        après que l'utilisateur ait été redirigé avec un access_token.
        """
        try:
            # Assurer que la base de données est sélectionnée (critique pour auth='none')
            from odoo.addons.web.controllers.utils import ensure_db
            db = request.httprequest.args.get('db') or request.httprequest.form.get('db')
            
            if not db:
                # Essayer d'obtenir la base de données par défaut
                from odoo.http import db_list
                dbs = db_list(force=True)
                if dbs:
                    db = dbs[0]
                    _logger.info(f"Selected database from db_list: {db}")
            
            
            if not db:
                _logger.error("Aucune base de données spécifiée pour le endpoint OAuth userinfo")
                return request.make_json_response(
                    {'error': 'invalid_request', 'error_description': 'Paramètre Base de données requis'},
                    status=400
                )
            
            # Assurer que la base de données est correctement définie
            ensure_db(db=db)
            
            # Obtenir le jeton depuis le header Authorization OU la query string
            token = None
            
            # Essayer Authorization header d'abord (préféré)
            auth_header = request.httprequest.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                token = auth_header[7:].strip()
            
            # Repli sur la query string (Odoo auth_oauth l'envoie ainsi par défaut)
            if not token:
                token = request.httprequest.args.get('access_token', '').strip()
            
            if not token:
                _logger.warning("Requête UserInfo sans jeton")
                headers = {'WWW-Authenticate': 'Bearer realm="Odoo", error="invalid_request", error_description="Jeton d\'accès manquant"'}
                return request.make_json_response(
                    {'error': 'invalid_request', 'error_description': 'Jeton d\'accès manquant'},
                    status=401, headers=headers
                )
            
            _logger.info(f"Requête UserInfo avec jeton : {token[:16]}...")
            
            # Vérifier si le token est valide
            oauth_token = request.env['oauth.access.token'].sudo().search([
                ('token', '=', token),
                ('expires_at', '>', time.time()),
                ('used', '=', False)
            ], limit=1)
            
            if not oauth_token:
                _logger.warning(f"Jeton invalide ou expiré : {token[:16]}...")
                headers = {'WWW-Authenticate': 'Bearer realm="Odoo", error="invalid_token", error_description="Le jeton est invalide ou expiré"'}
                return request.make_json_response(
                    {'error': 'invalid_token', 'error_description': 'Le jeton est invalide ou expiré'},
                    status=401, headers=headers
                )
            
            # Marquer le jeton comme utilisé (usage unique)
            oauth_token.write({'used': True})
            
            # Obtenir informations utilisateur
            user = oauth_token.user_id
            
            _logger.info(f"Token validated successfully for user: {user.login}")
            
            # Utiliser login_override si présent (Usurpation d'identité distante)
            login_to_return = oauth_token.login_override or user.login
            
            # Retourner les infos utilisateur au format attendu par auth_oauth
            user_info = {
                'user_id': login_to_return,  # Identifiant unique
                'email': login_to_return,     # Email (utilisé comme login)
                'name': user.name if not oauth_token.login_override else login_to_return,       
                'sub': login_to_return,     # Sujet (DOIT correspondre à oauth_uid sur le client, qui est défini sur le login)
            }
            
            return request.make_json_response(user_info)
            
        except Exception as e:
            _logger.exception("Erreur dans le endpoint OAuth userinfo")
            return request.make_json_response(
                {'error': 'server_error', 'error_description': str(e)},
                status=500
            )

    @http.route('/hub/session/disconnect_callback', type='json', auth='none', csrf=False, methods=['POST'])
    def disconnect_callback(self, **kwargs):
        """
        Endpoint appelé par les instances clientes pour signaler une déconnexion.
        Met à jour le log d'accès correspondant sur le Hub.
        """
        try:
            from odoo.addons.web.controllers.utils import ensure_db
            db = request.httprequest.args.get('db')
            if not db:
                from odoo.http import db_list
                dbs = db_list(force=True)
                if dbs:
                    db = dbs[0]
            if not db:
                return {'error': 'Base de données introuvable'}
            ensure_db(db=db)

            params = request.get_json_data().get('params', {})
            log_id = params.get('log_id')
            reason = params.get('reason', 'duration')
            session_duration = params.get('session_duration_minutes', 0)

            if not log_id:
                return {'error': 'log_id manquant'}

            access_log = request.env['instance.hub.access.log'].sudo().browse(int(log_id))
            if not access_log.exists():
                _logger.warning("Callback déconnexion : log_id %s introuvable.", log_id)
                return {'error': 'Log introuvable'}

            access_log.write({
                'disconnected_at': fields.Datetime.now(),
                'disconnect_reason': reason,
                'session_duration_minutes': session_duration,
            })
            _logger.info("Callback déconnexion reçu pour log #%s (raison: %s, durée: %s min).",
                         log_id, reason, session_duration)
            return {'success': True}

        except Exception as e:
            _logger.exception("Erreur callback déconnexion")
            return {'error': str(e)}

