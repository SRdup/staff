from flask import Blueprint, request, jsonify
from src.models.user import db, User, Role, Permission, role_permissions
from werkzeug.security import generate_password_hash

setup_bp = Blueprint('setup', __name__)

@setup_bp.route('/initialize', methods=['POST'])
def initialize_system():
    """Inicializa o sistema com dados básicos"""
    try:
        # Verificar se já foi inicializado
        if User.query.first():
            return jsonify({'message': 'Sistema já foi inicializado'}), 400
        
        data = request.get_json()
        
        # Criar permissões básicas
        permissions_data = [
            {'name': 'manage_users', 'description': 'Gerenciar usuários'},
            {'name': 'manage_roles', 'description': 'Gerenciar cargos'},
            {'name': 'handle_reports', 'description': 'Processar denúncias'},
            {'name': 'view_stats', 'description': 'Visualizar estatísticas'},
            {'name': 'view_audit_logs', 'description': 'Visualizar logs de auditoria'},
            {'name': 'export_reports', 'description': 'Exportar relatórios'}
        ]
        
        permissions = []
        for perm_data in permissions_data:
            permission = Permission(
                name=perm_data['name'],
                description=perm_data['description']
            )
            db.session.add(permission)
            permissions.append(permission)
        
        db.session.flush()
        
        # Criar cargo Staff Geral com todas as permissões
        staff_general_role = Role(
            name='Staff Geral',
            description='Acesso total ao sistema'
        )
        staff_general_role.permissions = permissions
        db.session.add(staff_general_role)
        
        # Criar outros cargos básicos
        admin_leader_role = Role(
            name='Adm Líder',
            description='Administrador líder com permissões avançadas'
        )
        admin_leader_role.permissions = [p for p in permissions if p.name in ['handle_reports', 'view_stats', 'view_audit_logs']]
        db.session.add(admin_leader_role)
        
        admin_common_role = Role(
            name='Adm Comum',
            description='Administrador comum'
        )
        admin_common_role.permissions = [p for p in permissions if p.name in ['handle_reports', 'view_stats']]
        db.session.add(admin_common_role)
        
        db.session.flush()
        
        # Criar usuário Staff Geral
        admin_user = User(
            username=data.get('admin_username', 'admin'),
            email=data.get('admin_email', 'admin@sistema.com'),
            role_id=staff_general_role.id
        )
        admin_user.set_password(data.get('admin_password', 'admin123'))
        
        db.session.add(admin_user)
        db.session.commit()
        
        return jsonify({
            'message': 'Sistema inicializado com sucesso',
            'admin_user': admin_user.to_dict(),
            'roles_created': [
                staff_general_role.to_dict(),
                admin_leader_role.to_dict(),
                admin_common_role.to_dict()
            ]
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro ao inicializar sistema: {str(e)}'}), 500

@setup_bp.route('/status', methods=['GET'])
def system_status():
    """Verifica se o sistema foi inicializado"""
    try:
        user_count = User.query.count()
        role_count = Role.query.count()
        permission_count = Permission.query.count()
        
        return jsonify({
            'initialized': user_count > 0,
            'users': user_count,
            'roles': role_count,
            'permissions': permission_count
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro ao verificar status: {str(e)}'}), 500

