from flask import Blueprint, request, jsonify, current_app
from src.models.user import db, User, Report, AuditLog
from src.routes.auth import token_required, permission_required
from datetime import datetime
import os
import json
from src.routes.discord import send_discord_notification
from werkzeug.utils import secure_filename

reports_bp = Blueprint('reports', __name__)

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'mp4', 'avi', 'mov'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@reports_bp.route('/create', methods=['POST'])
@token_required
def create_report(current_user):
    try:
        data = request.form.to_dict()
        
        # Validação dos campos obrigatórios
        required_fields = ['player_name', 'reason', 'description']
        for field in required_fields:
            if not data.get(field):
                return jsonify({'message': f'Campo {field} é obrigatório'}), 400
        
        # Criar nova denúncia
        report = Report(
            player_name=data['player_name'],
            reason=data['reason'],
            description=data['description'],
            evidence_url=data.get('evidence_url', ''),
            reporter_id=current_user.id,
            reporter_ip=request.remote_addr,
            tags=data.get('tags', '')
        )
        
        # Upload de arquivo de evidência
        if 'evidence_file' in request.files:
            file = request.files['evidence_file']
            if file and file.filename and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S_')
                filename = timestamp + filename
                
                upload_path = os.path.join(current_app.root_path, 'static', UPLOAD_FOLDER)
                os.makedirs(upload_path, exist_ok=True)
                
                file_path = os.path.join(upload_path, filename)
                file.save(file_path)
                report.evidence_file = filename
        
        db.session.add(report)
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='create_report',
            target_type='report',
            target_id=report.id,
            details=json.dumps({
                'player_name': report.player_name,
                'reason': report.reason
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        # Enviar notificação Discord
        send_discord_notification(report, 'criada', current_user)
        
        return jsonify({
            'message': 'Denúncia criada com sucesso',
            'report': report.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@reports_bp.route('/list', methods=['GET'])
@token_required
def list_reports(current_user):
    try:
        # Parâmetros de filtro
        status = request.args.get('status')
        player_name = request.args.get('player_name')
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))
        
        # Query base
        query = Report.query
        
        # Aplicar filtros
        if status:
            query = query.filter(Report.status == status)
        
        if player_name:
            query = query.filter(Report.player_name.ilike(f'%{player_name}%'))
        
        # Se não for Staff Geral, mostrar apenas suas próprias denúncias
        if not current_user.is_staff_general():
            query = query.filter(Report.reporter_id == current_user.id)
        
        # Ordenar por data de criação (mais recentes primeiro)
        query = query.order_by(Report.created_at.desc())
        
        # Paginação
        reports = query.paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        return jsonify({
            'reports': [report.to_dict() for report in reports.items],
            'total': reports.total,
            'pages': reports.pages,
            'current_page': page,
            'per_page': per_page
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@reports_bp.route('/<int:report_id>', methods=['GET'])
@token_required
def get_report(current_user, report_id):
    try:
        report = Report.query.get_or_404(report_id)
        
        # Verificar permissões
        if not current_user.is_staff_general() and report.reporter_id != current_user.id:
            return jsonify({'message': 'Acesso negado'}), 403
        
        return jsonify({'report': report.to_dict()}), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@reports_bp.route('/<int:report_id>/handle', methods=['POST'])
@token_required
@permission_required('handle_reports')
def handle_report(current_user, report_id):
    try:
        data = request.get_json()
        
        if not data or not data.get('action') or not data.get('reason'):
            return jsonify({'message': 'Ação e motivo são obrigatórios'}), 400
        
        action = data['action']
        if action not in ['aceitar', 'recusar']:
            return jsonify({'message': 'Ação inválida'}), 400
        
        report = Report.query.get_or_404(report_id)
        
        if report.status != 'pendente':
            return jsonify({'message': 'Denúncia já foi processada'}), 400
        
        # Atualizar denúncia
        report.status = 'aceita' if action == 'aceitar' else 'recusada'
        report.handled_by_id = current_user.id
        report.handled_at = datetime.utcnow()
        report.handling_reason = data['reason']
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action=f'{action}_report',
            target_type='report',
            target_id=report.id,
            details=json.dumps({
                'player_name': report.player_name,
                'action': action,
                'reason': data['reason']
            }),
            ip_address=request.remote_addr
        )
        
        db.session.add(audit_log)
        db.session.commit()
        
        # Enviar notificação Discord
        send_discord_notification(report, report.status, current_user)
        
        return jsonify({
            'message': f'Denúncia {action}a com sucesso',
            'report': report.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

@reports_bp.route('/stats', methods=['GET'])
@token_required
@permission_required('view_stats')
def get_stats(current_user):
    try:
        total_reports = Report.query.count()
        pending_reports = Report.query.filter_by(status='pendente').count()
        accepted_reports = Report.query.filter_by(status='aceita').count()
        rejected_reports = Report.query.filter_by(status='recusada').count()
        
        return jsonify({
            'total': total_reports,
            'pending': pending_reports,
            'accepted': accepted_reports,
            'rejected': rejected_reports
        }), 200
        
    except Exception as e:
        return jsonify({'message': f'Erro interno: {str(e)}'}), 500

