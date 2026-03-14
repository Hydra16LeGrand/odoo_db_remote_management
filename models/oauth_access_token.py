# -*- coding: utf-8 -*-
from odoo import models, fields, api
import time


class OAuthAccessToken(models.Model):
    _name = 'oauth.access.token'
    _description = "Jeton d'accès OAuth"
    _order = 'create_date desc'

    token = fields.Char(string='Jeton', required=True, index=True)
    user_id = fields.Many2one('res.users', string='Utilisateur', required=True, ondelete='cascade')
    instance_id = fields.Many2one('instance.hub', string='Instance', required=True, ondelete='cascade')
    expires_at = fields.Float(string='Expire à (timestamp)', required=True)
    used = fields.Boolean(string='Utilisé', default=False)
    login_override = fields.Char(string='Login Surchargé', help="Login à retourner dans userinfo (pour l'usurpation d'identité distante)")
    
    _sql_constraints = [
        ('token_unique', 'UNIQUE(token)', "Le jeton d'accès doit être unique !")
    ]
    
    @api.model
    def cleanup_expired_tokens(self):
        """Tâche planifiée pour nettoyer les jetons expirés"""
        expired_tokens = self.search([
            ('expires_at', '<', time.time())
        ])
        expired_tokens.unlink()
        return True
