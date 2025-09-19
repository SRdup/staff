from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import jwt
from flask import current_app

db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey('role.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    
    # Relacionamentos
    role = db.relationship('Role', backref='users')
    reports_created = db.relationship('Report', foreign_keys='Report.reporter_id', backref='reporter')
    reports_handled = db.relationship('Report', foreign_keys='Report.handled_by_id', backref='handler')
    audit_logs = db.relationship('AuditLog', backref='user')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def generate_token(self):
        payload = {
            'user_id': self.id,
            'username': self.username,
            'role': self.role.name if self.role else None,
            'exp': datetime.utcnow().timestamp() + 86400  # 24 horas
        }
        return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')

    def has_permission(self, permission):
        if not self.role:
            return False
        return permission in [p.name for p in self.role.permissions]

    def is_staff_general(self):
        return self.role and self.role.name == 'Staff Geral'

    def __repr__(self):
        return f'<User {self.username}>'

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role.name if self.role else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'is_active': self.is_active
        }


class Role(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relacionamentos
    permissions = db.relationship('Permission', secondary='role_permissions', backref='roles')

    def __repr__(self):
        return f'<Role {self.name}>'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'permissions': [p.name for p in self.permissions],
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Permission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.Text)

    def __repr__(self):
        return f'<Permission {self.name}>'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description
        }


# Tabela de associação para many-to-many entre Role e Permission
role_permissions = db.Table('role_permissions',
    db.Column('role_id', db.Integer, db.ForeignKey('role.id'), primary_key=True),
    db.Column('permission_id', db.Integer, db.ForeignKey('permission.id'), primary_key=True)
)


class Report(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    player_name = db.Column(db.String(100), nullable=False)
    reason = db.Column(db.String(200), nullable=False)
    evidence_url = db.Column(db.Text)
    evidence_file = db.Column(db.String(255))
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pendente')  # pendente, aceita, recusada
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    handled_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    handled_at = db.Column(db.DateTime)
    handling_reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reporter_ip = db.Column(db.String(45))
    tags = db.Column(db.Text)  # JSON string para tags/categorias

    def __repr__(self):
        return f'<Report {self.id} - {self.player_name}>'

    def to_dict(self):
        return {
            'id': self.id,
            'player_name': self.player_name,
            'reason': self.reason,
            'evidence_url': self.evidence_url,
            'evidence_file': self.evidence_file,
            'description': self.description,
            'status': self.status,
            'reporter': self.reporter.username if self.reporter else None,
            'handled_by': self.handler.username if self.handler else None,
            'handled_at': self.handled_at.isoformat() if self.handled_at else None,
            'handling_reason': self.handling_reason,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'tags': self.tags
        }


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(100), nullable=False)
    target_type = db.Column(db.String(50))  # user, role, report, etc.
    target_id = db.Column(db.Integer)
    details = db.Column(db.Text)  # JSON string com detalhes da ação
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<AuditLog {self.id} - {self.action}>'

    def to_dict(self):
        return {
            'id': self.id,
            'user': self.user.username if self.user else None,
            'action': self.action,
            'target_type': self.target_type,
            'target_id': self.target_id,
            'details': self.details,
            'ip_address': self.ip_address,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

