"""
Proteções usadas pelo site inteiro.

- CSRF: todo POST precisa trazer o token guardado na sessão de quem está logado. Assim, outro site
  não consegue fazer o navegador da pessoa enviar um formulário para cá em nome dela.
- Redirecionamento: o "?next=" do login só aceita endereço deste próprio site.
- Imagem enviada: confere pelos primeiros bytes do arquivo que é mesmo uma imagem, não só pela extensão.
"""
import hmac
import secrets

from flask import session, request, abort

CSRF_SESSION_KEY = 'csrf_token'
CSRF_FORM_FIELD = 'csrf_token'
CSRF_HEADER = 'X-CSRF-Token'
METHODS_THAT_CHANGE_DATA = ('POST', 'PUT', 'PATCH', 'DELETE')


def csrf_token():
    """Token da sessão atual (criado na primeira vez). Vai no <meta> do base.html."""
    if CSRF_SESSION_KEY not in session:
        session[CSRF_SESSION_KEY] = secrets.token_urlsafe(32)
    return session[CSRF_SESSION_KEY]


def check_csrf_token():
    """Roda antes de toda requisição: bloqueia POST sem o token certo."""
    if request.method not in METHODS_THAT_CHANGE_DATA:
        return
    expected_token = session.get(CSRF_SESSION_KEY)
    received_token = request.form.get(CSRF_FORM_FIELD) or request.headers.get(CSRF_HEADER)
    if not expected_token or not received_token:
        abort(400, description='Formulário expirado. Recarregue a página e tente de novo.')
    if not hmac.compare_digest(expected_token, received_token):
        abort(400, description='Formulário expirado. Recarregue a página e tente de novo.')


def safe_redirect_target(target, fallback):
    """Aceita só caminho interno ("/forum"), nunca outro site ("//site.com" ou "https://...")."""
    if not target or not target.startswith('/') or target.startswith('//') or '\\' in target:
        return fallback
    return target


# Primeiros bytes de cada formato de imagem aceito.
IMAGE_SIGNATURES = {
    'png': [b'\x89PNG\r\n\x1a\n'],
    'jpg': [b'\xff\xd8\xff'],
    'gif': [b'GIF87a', b'GIF89a'],
    'webp': [b'RIFF'],
}


def detect_image_format(file_storage):
    """Devolve 'png', 'jpg', 'gif' ou 'webp' lendo o começo do arquivo; None se não for imagem."""
    header = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    for image_format, signatures in IMAGE_SIGNATURES.items():
        for signature in signatures:
            if not header.startswith(signature):
                continue
            if image_format == 'webp' and header[8:12] != b'WEBP':
                continue
            return image_format
    return None
