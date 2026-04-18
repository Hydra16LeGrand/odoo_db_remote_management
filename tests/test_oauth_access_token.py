# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError
import time


class TestOAuthAccessToken(TransactionCase):

    def test_token_creation(self):
        """Creation simple d'un jeton avec les champs requis."""
        token = self.env['oauth.access.token'].create({
            'token': 'test-token-123',
            'user_id': self.env.user.id,
            'instance_id': self.env['instance.hub'].create({'name': 'Test'}).id,
            'expires_at': time.time() + 600,
        })
        self.assertTrue(token)
        self.assertEqual(token.used, False)

    def test_token_expiration_cleanup(self):
        """Le cron doit supprimer les jetons expires."""
        expired = self.env['oauth.access.token'].create({
            'token': 'expired-token',
            'user_id': self.env.user.id,
            'instance_id': self.env['instance.hub'].create({'name': 'Test2'}).id,
            'expires_at': time.time() - 1,
        })
        self.assertTrue(expired.exists())
        self.env['oauth.access.token'].cleanup_expired_tokens()
        self.assertFalse(expired.exists())

    def test_token_unique_constraint(self):
        """Deux jetons identiques doivent lever une erreur."""
        instance = self.env['instance.hub'].create({'name': 'Test'})
        self.env['oauth.access.token'].create({
            'token': 'unique-token',
            'user_id': self.env.user.id,
            'instance_id': instance.id,
            'expires_at': time.time() + 600,
        })
        with self.assertRaises(ValidationError):
            self.env['oauth.access.token'].create({
                'token': 'unique-token',
                'user_id': self.env.user.id,
                'instance_id': instance.id,
                'expires_at': time.time() + 600,
            })
