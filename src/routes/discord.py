from flask import Blueprint, request, jsonify, current_app
from src.models.user import db, AuditLog
from src.routes.auth import token_required, permission_required
import requests
import json

discord_bp = Blueprint('discord', __name__)

@discord_bp.route('/webhook/test', methods=['POST'])
@token_required
@permission_required('manage_roles')
def test_webhook(current_user):
    """Testa o webhook do Discord"""
    try:
        data = request.get_json()
        webhook_url = data.get('webhook_url')
        
        if not webhook_url:
            return jsonify({'message': 'URL do webhook é obrigatória'}), 400
        
        # Mensagem de teste
        test_embed = {
            "title": "🔧 Teste de Webhook",
            "description": "Este é um teste de conexão do sistema de punições.",
            "color": 0x00ffff,
            "fields": [
                {
                    "name": "Status",
                    "value": "✅ Webhook funcionando corretamente",
                    "inline": True
                },
                {
                    "name": "Testado por",
                    "value": current_user.username,
                    "inline": True
                }
            ],
            "footer": {
                "text": "Sistema de Punições - Teste de Conectividade"
            },
            "timestamp": "2025-09-16T17:59:00.000Z"
        }
        
        payload = {
            "embeds": [test_embed]
        }
        
        response = requests.post(webhook_url, json=payload, timeout=10)
        
        if response.status_code == 204:
            # Log de auditoria
            audit_log = AuditLog(
                user_id=current_user.id,
                action='test_discord_webhook',
                details=json.dumps({
                    'webhook_url': webhook_url[:50] + '...',
                    'status': 'success'
                }),
                ip_address=request.remote_addr
            )
            db.session.add(audit_log)
            db.session.commit()
            
            return jsonify({
                'message': 'Webhook testado com sucesso',
                'status': 'success'
            }), 200
        else:
            return jsonify({
                'message': f'Erro ao testar webhook: {response.status_code}',
                'status': 'error'
            }), 400
            
    except requests.exceptions.Timeout:
        return jsonify({
            'message': 'Timeout ao conectar com Discord',
            'status': 'error'
        }), 408
    except requests.exceptions.RequestException as e:
        return jsonify({
            'message': f'Erro de conexão: {str(e)}',
            'status': 'error'
        }), 400
    except Exception as e:
        return jsonify({
            'message': f'Erro interno: {str(e)}',
            'status': 'error'
        }), 500

@discord_bp.route('/webhook/configure', methods=['POST'])
@token_required
@permission_required('manage_roles')
def configure_webhook(current_user):
    """Configura o webhook do Discord no sistema"""
    try:
        data = request.get_json()
        webhook_url = data.get('webhook_url')
        
        if not webhook_url:
            return jsonify({'message': 'URL do webhook é obrigatória'}), 400
        
        # Validar formato da URL
        if not webhook_url.startswith('https://discord.com/api/webhooks/'):
            return jsonify({'message': 'URL do webhook inválida'}), 400
        
        # Atualizar configuração no app
        current_app.config['DISCORD_WEBHOOK_URL'] = webhook_url
        
        # Log de auditoria
        audit_log = AuditLog(
            user_id=current_user.id,
            action='configure_discord_webhook',
            details=json.dumps({
                'webhook_url': webhook_url[:50] + '...',
                'configured_by': current_user.username
            }),
            ip_address=request.remote_addr
        )
        db.session.add(audit_log)
        db.session.commit()
        
        return jsonify({
            'message': 'Webhook configurado com sucesso',
            'status': 'configured'
        }), 200
        
    except Exception as e:
        return jsonify({
            'message': f'Erro interno: {str(e)}',
            'status': 'error'
        }), 500

@discord_bp.route('/webhook/status', methods=['GET'])
@token_required
def get_webhook_status(current_user):
    """Verifica o status da configuração do webhook"""
    try:
        webhook_url = current_app.config.get('DISCORD_WEBHOOK_URL')
        
        return jsonify({
            'configured': bool(webhook_url),
            'webhook_url': webhook_url[:50] + '...' if webhook_url else None
        }), 200
        
    except Exception as e:
        return jsonify({
            'message': f'Erro interno: {str(e)}',
            'status': 'error'
        }), 500

def send_discord_notification(report, action, user, webhook_url=None):
    """Função utilitária para enviar notificações para o Discord"""
    if not webhook_url:
        webhook_url = current_app.config.get('DISCORD_WEBHOOK_URL')
    
    if not webhook_url:
        return False
    
    try:
        # Definir cores baseadas na ação
        colors = {
            'criada': 0xffaa00,    # Laranja
            'aceita': 0x00ff88,    # Verde
            'recusada': 0xff0055,  # Vermelho
            'pendente': 0x00ffff   # Ciano
        }
        
        color = colors.get(action, 0x00ffff)
        
        # Criar embed
        embed = {
            "title": f"🛡️ Denúncia {action.title()}",
            "color": color,
            "fields": [
                {
                    "name": "👤 Player",
                    "value": report.player_name,
                    "inline": True
                },
                {
                    "name": "⚠️ Motivo",
                    "value": report.reason,
                    "inline": True
                },
                {
                    "name": "📊 Status",
                    "value": report.status.title(),
                    "inline": True
                },
                {
                    "name": "👮 Responsável",
                    "value": user.username,
                    "inline": True
                },
                {
                    "name": "🆔 ID da Denúncia",
                    "value": f"#{report.id}",
                    "inline": True
                },
                {
                    "name": "📅 Data",
                    "value": f"<t:{int(report.created_at.timestamp())}:F>",
                    "inline": True
                }
            ],
            "footer": {
                "text": "Sistema de Punições • Painel Administrativo",
                "icon_url": "https://cdn.discordapp.com/emojis/1234567890123456789.png"
            },
            "timestamp": report.created_at.isoformat()
        }
        
        # Adicionar descrição se houver
        if report.description and len(report.description) > 0:
            description = report.description
            if len(description) > 500:
                description = description[:497] + "..."
            embed["description"] = f"**Descrição:** {description}"
        
        # Adicionar evidência se houver
        if report.evidence_url:
            embed["fields"].append({
                "name": "🔗 Evidência",
                "value": f"[Clique aqui para ver]({report.evidence_url})",
                "inline": False
            })
        
        payload = {
            "embeds": [embed],
            "username": "Sistema de Punições",
            "avatar_url": "https://cdn.discordapp.com/emojis/1234567890123456789.png"
        }
        
        response = requests.post(webhook_url, json=payload, timeout=10)
        return response.status_code == 204
        
    except Exception as e:
        print(f"Erro ao enviar notificação Discord: {e}")
        return False

