# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError


class TestInstanceHub(TransactionCase):

    def test_create_instance(self):
        """Creation d'une instance avec un nom."""
        instance = self.env['instance.hub'].create({'name': 'Client A'})
        self.assertEqual(instance.name, 'Client A')
        self.assertTrue(instance.active)

    def test_branch_display_name(self):
        """Le display_name d'une branche doit contenir le nom de l'instance."""
        instance = self.env['instance.hub'].create({'name': 'Hub Test'})
        branch = self.env['instance.hub.branch'].create({
            'name': 'Production',
            'instance_id': instance.id,
            'database_name': 'db_test',
            'url': 'https://test.odoo.com',
        })
        self.assertIn('Hub Test', branch.display_name)
        self.assertIn('Production', branch.display_name)

    def test_access_log_count(self):
        """Le nombre de logs doit etre calcule correctement."""
        instance = self.env['instance.hub'].create({'name': 'Log Test'})
        self.env['instance.hub.access.log'].create({
            'instance_id': instance.id,
            'user_id': self.env.user.id,
            'branch_name': 'main',
        })
        self.assertEqual(instance.access_log_count, 1)

    def test_remote_user_unique_constraint(self):
        """Un meme utilisateur distant ne peut exister qu'une fois par branche."""
        instance = self.env['instance.hub'].create({'name': 'Constraint Test'})
        branch = self.env['instance.hub.branch'].create({
            'name': 'Prod',
            'instance_id': instance.id,
            'database_name': 'db_c',
            'url': 'https://c.odoo.com',
        })
        self.env['instance.hub.remote.user'].create({
            'name': 'User',
            'login': 'user@test.com',
            'remote_user_id': 42,
            'branch_id': branch.id,
        })
        with self.assertRaises(ValidationError):
            self.env['instance.hub.remote.user'].create({
                'name': 'User2',
                'login': 'user2@test.com',
                'remote_user_id': 42,
                'branch_id': branch.id,
            })
