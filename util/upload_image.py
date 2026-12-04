"""
Guarda as imagens enviadas pelos jogadores.

Se as variáveis de ambiente do armazenamento externo estiverem preenchidas, a imagem vai para lá
(qualquer serviço compatível com S3). Senão, fica na pasta static/uploads do próprio site.
Trocar de fornecedor é mudar só as variáveis de ambiente (ou o conteúdo de send_to_external_storage).

Variáveis: UPLOAD_ENDPOINT, UPLOAD_ACCESS_KEY, UPLOAD_SECRET_KEY, UPLOAD_BUCKET, UPLOAD_PUBLIC_URL.
"""
import hashlib
import hmac
import os
import secrets
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

CONTENT_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}


class UploadImage:

    def __init__(self, local_folder):
        self.local_folder = local_folder
        self.endpoint = os.environ.get('UPLOAD_ENDPOINT', '').rstrip('/')
        self.access_key = os.environ.get('UPLOAD_ACCESS_KEY', '')
        self.secret_key = os.environ.get('UPLOAD_SECRET_KEY', '')
        self.bucket = os.environ.get('UPLOAD_BUCKET', '')
        self.public_url = os.environ.get('UPLOAD_PUBLIC_URL', '').rstrip('/')

    def uses_external_storage(self):
        return all([self.endpoint, self.access_key, self.secret_key, self.bucket, self.public_url])

    def save(self, file_bytes, image_format, user_id):
        """Guarda a imagem e devolve o endereço público dela."""
        file_name = self.new_file_name(image_format, user_id)
        if self.uses_external_storage():
            self.send_to_external_storage(file_bytes, file_name, CONTENT_TYPES[image_format])
            return f"{self.public_url}/{file_name}"
        os.makedirs(self.local_folder, exist_ok=True)
        with open(os.path.join(self.local_folder, file_name), 'wb') as local_file:
            local_file.write(file_bytes)
        return f"/static/uploads/{file_name}"

    @staticmethod
    def new_file_name(image_format, user_id):
        """Nome gerado pelo site (nunca o nome que veio do usuário), com parte aleatória para não repetir."""
        moment = datetime.now().strftime('%Y%m%d%H%M%S')
        return f"{moment}_{int(user_id)}_{secrets.token_hex(4)}.{image_format}"

    # ─────────────────────────────────────────
    #  Envio para o armazenamento externo (PUT assinado no padrão AWS Signature V4)
    # ─────────────────────────────────────────

    def send_to_external_storage(self, file_bytes, file_name, content_type):
        url = f"{self.endpoint}/{self.bucket}/{file_name}"
        headers = self.signed_headers('PUT', url, file_bytes, content_type)
        request = urllib.request.Request(url, data=file_bytes, method='PUT', headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status not in (200, 201):
                raise RuntimeError(f"Armazenamento recusou a imagem (HTTP {response.status}).")

    def signed_headers(self, method, url, body, content_type):
        region = 'auto'
        service = 's3'
        now = datetime.now(timezone.utc)
        amz_date = now.strftime('%Y%m%dT%H%M%SZ')
        date_stamp = now.strftime('%Y%m%d')
        parsed_url = urlparse(url)
        body_hash = hashlib.sha256(body).hexdigest()

        headers_to_sign = {
            'content-type': content_type,
            'host': parsed_url.netloc,
            'x-amz-content-sha256': body_hash,
            'x-amz-date': amz_date,
        }
        signed_header_names = ';'.join(sorted(headers_to_sign))
        canonical_headers = ''.join(f"{name}:{headers_to_sign[name]}\n" for name in sorted(headers_to_sign))
        canonical_request = '\n'.join([
            method, parsed_url.path, '', canonical_headers, signed_header_names, body_hash])

        credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = '\n'.join([
            'AWS4-HMAC-SHA256', amz_date, credential_scope,
            hashlib.sha256(canonical_request.encode()).hexdigest()])

        signing_key = self.signing_key(date_stamp, region, service)
        signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()

        return {
            'Content-Type': content_type,
            'x-amz-content-sha256': body_hash,
            'x-amz-date': amz_date,
            'Authorization': (f"AWS4-HMAC-SHA256 Credential={self.access_key}/{credential_scope}, "
                              f"SignedHeaders={signed_header_names}, Signature={signature}"),
        }

    def signing_key(self, date_stamp, region, service):
        def sign(key, message):
            return hmac.new(key, message.encode(), hashlib.sha256).digest()
        key = sign(('AWS4' + self.secret_key).encode(), date_stamp)
        key = sign(key, region)
        key = sign(key, service)
        return sign(key, 'aws4_request')
