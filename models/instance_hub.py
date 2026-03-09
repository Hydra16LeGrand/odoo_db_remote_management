from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class InstanceHub(models.Model):
    _name = "instance.hub"
    _description = "Hub des instances"
    _order = "name asc"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    image_128 = fields.Image(max_width=128, max_height=128)
    oauth_provider_id = fields.Integer(
        string="OAuth Provider ID (Default)",
        help="ID par défaut du fournisseur OAuth sur l'instance distante (utilisé si non défini sur la branche)",
        default=0
    )
    active = fields.Boolean(default=True)
    branch_ids = fields.One2many(
        "instance.hub.branch",
        "instance_id",
        string="Branches",
    )
    user_ids = fields.Many2many(
        "res.users",
        "instance_hub_res_users_rel",
        "instance_id",
        "user_id",
        string="Utilisateurs autorisés (Défaut)",
        help="Utilisateurs pouvant accéder aux branches (utilisé si la liste d'utilisateurs de la branche est vide)",
    )
    access_log_ids = fields.One2many(
        "instance.hub.access.log",
        "instance_id",
        string="Journal d'accès",
    )
    access_log_count = fields.Integer(
        compute="_compute_access_log_count",
        store=False,
    )

    _sql_constraints = [
        ("instance_hub_name_uniq", "unique(name)", "Le nom doit être unique."),
    ]


    def _compute_access_log_count(self):
        counts = {}
        for group in self.env["instance.hub.access.log"].read_group(
            [("instance_id", "in", self.ids)],
            ["instance_id"],
            ["instance_id"],
        ):
            instance = group.get("instance_id")
            if instance:
                counts[instance[0]] = group.get("instance_id_count", 0)
        for record in self:
            record.access_log_count = counts.get(record.id, 0)


class InstanceHubBranch(models.Model):
    _name = "instance.hub.branch"
    _description = "Branches d'instance"
    _order = "sequence asc, id asc"

    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.instance_id.name} - {record.name}"

    @api.depends("instance_id.oauth_provider_id")
    def _compute_oauth_provider_id(self):
        for record in self:
            record.oauth_provider_id = record.instance_id.oauth_provider_id

    @api.depends("instance_id.user_ids")
    def _compute_user_ids(self):
        for record in self:
            record.user_ids = record.instance_id.user_ids

    instance_id = fields.Many2one(
        "instance.hub",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(string="Nom de la branche", required=True, help="Ex: Prod, Recette, Pré-prod...")
    database_name = fields.Char(
        string="Nom de la base de données",
        required=True,
        help="Nom de la base de données sur l'instance distante (nécessaire pour l'authentification XMLRPC/OAuth)",
    )
    oauth_provider_id = fields.Integer(
        string="OAuth Provider ID",
        help="Laissez vide pour utiliser la valeur de l'instance.",
        compute="_compute_oauth_provider_id",
        readonly=False,
        store=True,
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Utilisateurs autorisés",
        help="Laissez vide pour utiliser la liste par défaut de l'instance.",
        compute="_compute_user_ids",
        store=True,
        readonly=False,
    )
    url = fields.Char(string="URL", required=True)
    sequence = fields.Integer(default=10)
    session_max_duration = fields.Integer(string="Durée max session (minutes)", default=45, help="Temps avant déconnexion automatique sur l'instance cliente.")
    session_warn_before = fields.Integer(string="Avertissement avant (minutes)", default=5, help="Afficher un avertissement X minutes avant la déconnexion.")
    session_disconnect_enabled = fields.Boolean(string="Couvre-feu horaire", default=False, help="Activer la déconnexion automatique à une heure fixe.")
    session_disconnect_time = fields.Float(string="Heure de déconnexion", default=18.0, help="Heure à laquelle déconnecter automatiquement (ex: 18.0 = 18h00).")

    admin_login = fields.Char(string="Login Admin Distant")
    admin_password = fields.Char(string="Mot de passe Admin Distant")
    
    remote_user_ids = fields.One2many(
        "instance.hub.remote.user",
        "branch_id",
        string="Utilisateurs Distants",
    )
    
    selected_remote_user_id = fields.Many2one(
        "instance.hub.remote.user",
        string="Se connecter en tant que",
        domain="[('branch_id', '=', id)]",
        help="Sélectionnez un utilisateur distant pour vous connecter en tant que lui."
    )
        
    
    def _check_user_access(self):
        self.ensure_one()
        
        # 1. Les Responsables ont toujours accès
        if self.env.is_superuser() or self.env.user.has_group("odoo_db_remote_management.group_instance_hub_manager"):
            return True
            
        # 2. Déterminer la liste des utilisateurs autorisés
        # Si la branche a des utilisateurs spécifiques définis, on l'utilise.
        # Sinon, on utilise la liste de l'instance parente.
        allowed_users = self.user_ids or self.instance_id.user_ids
        
        # 3. Si aucune liste n'est définie (ni branche, ni instance) -> PERSONNE n'a accès (sauf manager)
        if not allowed_users:
             raise AccessError(_("Aucun utilisateur n'est configuré pour accéder à cette branche."))

        # 4. Vérifier si l'utilisateur courant est dans la liste
        if self.env.user in allowed_users:
            return True
            
        raise AccessError(_("Vous n'êtes pas autorisé à accéder à cette branche."))

    def action_connect(self, remote_user=None):
        self.ensure_one()
        if not self.url:
            raise UserError(_("URL de la branche non configurée."))

        # Check access with branch context
        self._check_user_access()
            
        if not self.url:
            raise UserError(_("URL de la branche non configurée."))
        
        # Rediriger vers le contrôleur qui gérera l'authentification
        # Route basée sur l'ID de la branche
        connect_url = f"/instance/connect_branch/{self.id}"
        
        # Helper pour ajouter les paramètres
        params = []
        if remote_user:
             params.append(f"remote_user_id={remote_user.id}")
             
        if params:
            connect_url += "?" + "&".join(params)
        
        return {
            "type": "ir.actions.act_url",
            "url": connect_url,
            "target": "new",
        }

    def action_connect_selected(self):
        """Action liée au bouton à côté du dropdown"""
        self.ensure_one()
        if not self.selected_remote_user_id:
            raise UserError(_("Veuillez sélectionner un utilisateur distant."))
        return self.action_connect(remote_user=self.selected_remote_user_id)

    def action_open_conf_popup(self):
        """Ouvre la vue formulaire de la branche dans une popup (dialogue)"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Configuration Branche'),
            'res_model': 'instance.hub.branch',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'flags': {'mode': 'edit'}, # Optionnel: ouvrir directement en édition si voulu
        }

    def test_connection(self):
        """Teste la connexion XML-RPC avec les identifiants Admin"""
        self.ensure_one()
        if not self.url or not self.admin_login or not self.admin_password:
             raise UserError(_("URL et identifiants administrateur requis pour le test."))

        import xmlrpc.client
        try:
             common = xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/common')
             uid = common.authenticate(self.database_name, self.admin_login, self.admin_password, {})
             if uid:
                 return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("Connexion Réussie"),
                        'message': _("Authentification XML-RPC valide ! (UID: %s)") % uid,
                        'sticky': False,
                        'type': 'success',
                    }
                }
             else:
                 raise UserError(_("Echec de l'authentification : Identifiants invalides ?"))
        except Exception as e:
             raise UserError(_("Erreur de connexion : %s") % str(e))


    def synchronyse_remote_users(self):
        """
        Synchronise les utilisateurs de l'instance distante avec l'instance locale.
        """
        self.ensure_one()
        if not self.url or not self.admin_login or not self.admin_password:
            raise UserError(_("URL et identifiants administrateur requis."))
        
        self._check_user_access()
        
        import xmlrpc.client
        
        try:
            # 1. Authentification
            common = xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/common')
            uid = common.authenticate(self.database_name, self.admin_login, self.admin_password, {})
            
            if not uid:
                 raise UserError(_("Authentification distante échouée."))

            # 2. Extraction des utilisateurs
            models = xmlrpc.client.ServerProxy(f'{self.url}/xmlrpc/2/object')
            
            domain = []
            if self.oauth_provider_id:
                domain = [('oauth_provider_id', '=', self.oauth_provider_id)]
            
            remote_users = models.execute_kw(
                self.database_name, uid, self.admin_password,
                'res.users', 'search_read',
                [domain],
                {'fields': ['id', 'name', 'login', 'image_128', 'oauth_provider_id', 'oauth_uid']}
            )
            
            # 3. Mettre à jour / Créer les enregistrements locaux
            RemoteUser = self.env['instance.hub.remote.user']
            existing_users = RemoteUser.search([('branch_id', '=', self.id)])
            existing_map = {u.remote_user_id: u for u in existing_users}
            
            seen_ids = set()
            
            target_provider_id = self.oauth_provider_id or self.instance_id.oauth_provider_id
            
            for r_user in remote_users:
                remote_id = r_user['id']
                login = r_user['login']
                seen_ids.add(remote_id)
                
                # Vérifier le provider actuel sur l'utilisateur distant
                # r_user['oauth_provider_id'] est [id, nom] ou False
                current_remote_provider_id = r_user.get('oauth_provider_id') and r_user.get('oauth_provider_id')[0] or False
                
                # Nous devons mettre à jour l'utilisateur distant si :
                # 1. oauth_uid n'est pas égal au login
                # 2. oauth_provider_id ne correspond pas à celui attendu
                needs_update = False
                vals_to_write = {}
                
                if r_user.get('oauth_uid') != login:
                    vals_to_write['oauth_uid'] = login
                    needs_update = True
                    
                if target_provider_id and current_remote_provider_id != target_provider_id:
                     vals_to_write['oauth_provider_id'] = target_provider_id
                     needs_update = True
                
                if needs_update:
                    try:
                        models.execute_kw(
                            self.database_name, uid, self.admin_password,
                            'res.users', 'write',
                            [[remote_id], vals_to_write]
                        )
                    except Exception as e:
                        # Logger l'erreur mais continuer
                         pass

                vals = {
                    'name': r_user['name'],
                    'login': login,
                    'remote_user_id': remote_id,
                    'image_128': r_user.get('image_128'),
                    'oauth_provider_id': r_user.get('oauth_provider_id') and r_user.get('oauth_provider_id')[0] or False,
                    'branch_id': self.id,
                }
                
                if remote_id in existing_map:
                    existing_map[remote_id].write(vals)
                else:
                    RemoteUser.create(vals)
            
            # 4. Nettoyage des utilisateurs supprimés ? (Optionnel, peut-être juste les garder)
            # Pour l'instant, supprimons ceux qui ne sont plus dans la liste s'ils appartiennent à cette branche
            to_delete = existing_users.filtered(lambda u: u.remote_user_id not in seen_ids)
            if to_delete:
                to_delete.unlink()
                
        except Exception as e:
            raise UserError(f"Erreur de synchronisation: {str(e)}")


class InstanceHubRemoteUser(models.Model):
    _name = 'instance.hub.remote.user'
    _description = 'Utilisateur distant synchronisé'
    _order = 'name'

    name = fields.Char(required=True)
    login = fields.Char(required=True)
    remote_user_id = fields.Integer(required=True, index=True)
    image_128 = fields.Image(max_width=128, max_height=128)
    oauth_provider_id = fields.Integer()
    
    branch_id = fields.Many2one(
        'instance.hub.branch',
        required=True,
        ondelete='cascade'
    )
    instance_id = fields.Many2one(
        'instance.hub',
        related='branch_id.instance_id',
        store=True,
        string="Instance",
        readonly=True
    )
    
    _sql_constraints = [
        ('branch_remote_user_uniq', 'unique(branch_id, remote_user_id)', 'Cet utilisateur distant existe déjà pour cette branche.')
    ]
    
    def action_connect_as(self):
        self.ensure_one()
        return self.branch_id.action_connect(remote_user=self)

class InstanceHubAccessLog(models.Model):
    _name = "instance.hub.access.log"
    _description = "Journal d'ouverture d'instances"
    _order = "create_date desc"

    instance_id = fields.Many2one(
        "instance.hub",
        required=True,
        ondelete="cascade",
    )
    user_id = fields.Many2one(
        "res.users",
        "Utilisateur",
        required=True,
        ondelete="restrict",
    )
    branch_name = fields.Char(string="Branche", required=True)
    opened_at = fields.Datetime(default=fields.Datetime.now, required=True)
    note = fields.Char()
    
    # Enhanced Logging Fields
    remote_user_login = fields.Char(string="Login Distant")
    remote_user_name = fields.Char(string="Nom Utilisateur Distant")
    connection_method = fields.Selection([
        ('standard', 'Connexion Standard (Profil Local)'),
        ('impersonation', 'Usurpation (Utilisateur Distant)'),
    ], string="Méthode", default='standard')

    # Champs de déconnexion (remplis par callback depuis l'instance cliente)
    disconnected_at = fields.Datetime(string="Déconnecté le")
    disconnect_reason = fields.Selection([
        ('duration', 'Durée max atteinte'),
        ('curfew', 'Couvre-feu horaire'),
        ('manual', 'Déconnexion manuelle'),
    ], string="Raison de déconnexion")
    session_duration_minutes = fields.Integer(string="Durée session (min)")
    session_status = fields.Selection([
        ('active', 'Active'),
        ('disconnected', 'Déconnectée'),
    ], string="Statut", default='active', compute='_compute_session_status', store=True)

    @api.depends('disconnected_at')
    def _compute_session_status(self):
        for rec in self:
            rec.session_status = 'disconnected' if rec.disconnected_at else 'active'


