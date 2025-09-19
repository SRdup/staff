from flask import Blueprint, request, jsonify
from src.models.user import db, User, Role, Permission, AuditLog, role_permissions
from src.routes.auth import token_required, permission_required
from datetime import datetime
import json

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/users', methods=['GET'])
@token_required
@permission_required('manage_users')
def list_users(current_user):
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))
        
        users = User.query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        
        return jsonify({
            'users': [user.to_dict() for user in users.items],
            'total': users.total,
            'pages': users.pages,
            'current_page': page,
            'per_page': per_page
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/users', methods=['POST'])
@token_required
@permission_required('manage_users')
def create_user(current_user):
    try:
        data = request.get_json()
        
        required_fields = ['username', 'email', 'password']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'message': f'Campo {field} é obrigatório'}), 400
        
        # Verificar se usuário já existe
        if User.query.filter_by(username=data['username']).first():
            return jsonify({'message': 'Username já existe'}), 400
        
        if User.query.filter_by(email=data['email']).first():
            return jsonify({'message': 'Email já existe'}), 400
        
        # Criar novo usuário
        user = User(
            username=data['username'],
            email=data['email']
        )
        user.set_password(data['password'])
        
        # Atribuir cargo se fornecido
        if data.get('role_id'):
            role = Role.query.get(data['role_id'])
            if role:
                user.role_id = role.id
        
        db.session.add(user)
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='create_user',
            target_type='user',
            target_id=user.id,
            details=json.dumps({
                'username': user.username,
                'email': user.email,
                'role': user.role.name if user.role else None
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        return jsonify({
            'message': 'Usuário criado com sucesso',
            'user': user.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/users/<int:user_id>', methods=['PUT'])
@token_required
@permission_required('manage_users')
def update_user(current_user, user_id):
    try:
        user = User.query.get_or_404(user_id)
        data = request.get_json()
        
        old_data = user.to_dict()
        
        # Atualizar campos
        if 'username' in data:
            if User.query.filter(User.username == data['username'], User.id != user_id).first():
                return jsonify({'message': 'Username já existe'}), 400
            user.username = data['username']
        
        if 'email' in data:
            if User.query.filter(User.email == data['email'], User.id != user_id).first():
                return jsonify({'message': 'Email já existe'}), 400
            user.email = data['email']
        
        if 'password' in data and data['password']:
            user.set_password(data['password'])
        
        if 'role_id' in data:
            if data['role_id']:
                role = Role.query.get(data['role_id'])
                if not role:
                    return jsonify({'message': 'Cargo não encontrado'}), 404
                user.role_id = role.id
            else:
                user.role_id = None
        
        if 'is_active' in data:
            user.is_active = data['is_active']
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='update_user',
            target_type='user',
            target_id=user.id,
            details=json.dumps({
                'old_data': old_data,
                'new_data': user.to_dict()
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        return jsonify({
            'message': 'Usuário atualizado com sucesso',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@token_required
@permission_required('manage_users')
def delete_user(current_user, user_id):
    try:
        user = User.query.get_or_404(user_id)
        
        # Não permitir deletar a si mesmo
        if user.id == current_user.id:
            return jsonify({'message': 'Não é possível deletar seu próprio usuário'}), 400
        
        # Log de auditoria antes de deletar
        audit_log = AuditLog(
            user_id=current_user.id,
            action='delete_user',
            target_type='user',
            target_id=user.id,
            details=json.dumps(user.to_dict()),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.delete(user)
        db.session.commit()
        
        return jsonify({'message': 'Usuário deletado com sucesso'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/roles', methods=['GET'])
@token_required
@permission_required('manage_roles')
def list_roles(current_user):
    try:
        roles = Role.query.all()
        return jsonify({
            'roles': [role.to_dict() for role in roles]
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/roles', methods=['POST'])
@token_required
@permission_required('manage_roles')
def create_role(current_user):
    try:
        data = request.get_json()
        
        if not data.get('name'):
            return jsonify({'message': 'Nome do cargo é obrigatório'}), 400
        
        # Verificar se cargo já existe
        if Role.query.filter_by(name=data['name']).first():
            return jsonify({'message': 'Cargo já existe'}), 400
        
        # Criar novo cargo
        role = Role(
            name=data['name'],
            description=data.get('description', '')
        )
        
        db.session.add(role)
        db.session.flush()  # Para obter o ID
        
        # Adicionar permissões
        if data.get('permission_ids'):
            permissions = Permission.query.filter(Permission.id.in_(data['permission_ids'])).all()
            role.permissions = permissions
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='create_role',
            target_type='role',
            target_id=role.id,
            details=json.dumps({
                'name': role.name,
                'description': role.description,
                'permissions': [p.name for p in role.permissions]
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        return jsonify({
            'message': 'Cargo criado com sucesso',
            'role': role.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/roles/<int:role_id>', methods=['PUT'])
@token_required
@permission_required('manage_roles')
def update_role(current_user, role_id):
    try:
        role = Role.query.get_or_404(role_id)
        data = request.get_json()
        
        old_data = role.to_dict()
        
        # Atualizar campos
        if 'name' in data:
            if Role.query.filter(Role.name == data['name'], Role.id != role_id).first():
                return jsonify({'message': 'Nome do cargo já existe'}), 400
            role.name = data['name']
        
        if 'description' in data:
            role.description = data['description']
        
        # Atualizar permissões
        if 'permission_ids' in data:
            permissions = Permission.query.filter(Permission.id.in_(data['permission_ids'])).all()
            role.permissions = permissions
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='update_role',
            target_type='role',
            target_id=role.id,
            details=json.dumps({
                'old_data': old_data,
                'new_data': role.to_dict()
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        return jsonify({
            'message': 'Cargo atualizado com sucesso',
            'role': role.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/roles/<int:role_id>', methods=['DELETE'])
@token_required
@permission_required('manage_roles')
def delete_role(current_user, role_id):
    try:
        role = Role.query.get_or_404(role_id)
        
        # Verificar se há usuários com este cargo
        if role.users:
            return jsonify({'message': 'Não é possível deletar cargo que possui usuários'}), 400
        
        # Log de auditoria antes de deletar
        audit_log = AuditLog(
            user_id=current_user.id,
            action='delete_role',
            target_type='role',
            target_id=role.id,
            details=json.dumps(role.to_dict()),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.delete(role)
        db.session.commit()
        
        return jsonify({'message': 'Cargo deletado com sucesso'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/permissions', methods=['GET'])
@token_required
@permission_required('manage_roles')
def list_permissions(current_user):
    try:
        permissions = Permission.query.all()
        return jsonify({
            'permissions': [permission.to_dict() for permission in permissions]
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@admin_bp.route('/audit-logs', methods=['GET'])
@token_required
@permission_required('view_audit_logs')
def list_audit_logs(current_user):
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
        action = request.args.get('action')
        user_id = request.args.get('user_id')
        
        query = AuditLog.query
        
        if action:
            query = query.filter(AuditLog.action.ilike(f'%{action}%'))
        
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        
        logs = query.order_by(AuditLog.created_at.desc()).paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        
        return jsonify({
            'logs': [log.to_dict() for log in logs.items],
            'total': logs.total,
            'pages': logs.pages,
            'current_page': page,
            'per_page': per_page
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

