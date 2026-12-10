import hmac
import logging

from django.conf import settings
from django.http import HttpResponseForbidden

# The warm-up ping and the Lambda Web Adapter readiness check call this path
# directly, without going through CloudFront.
CAMINHOS_LIVRES = ("/healthz/",)


class OrigemCloudFrontMiddleware:
    """Reject requests that didn't come through CloudFront.

    The Lambda URL is public. Without this check, someone could call it directly and
    bypass CloudFront (cache, the domain's HTTPS, the real-IP header). CloudFront
    sends the X-Arcana-Origem header with a secret only it knows. Disabled when
    ORIGEM_SEGREDO is empty (development and tests).
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.segredo = settings.ORIGEM_SEGREDO.encode()

    def __call__(self, request):
        if self.segredo and request.path not in CAMINHOS_LIVRES:
            recebido = request.headers.get("X-Arcana-Origem", "").encode()
            if not hmac.compare_digest(recebido, self.segredo):
                return HttpResponseForbidden("Acesso direto não permitido.")
        return self.get_response(request)


class CspPainelMiddleware:
    """Looser Content-Security-Policy for the admin only (settings.SECURE_CSP_ADMIN).

    Listed right after Django's CSP middleware, so it sees the response first and
    leaves the policy choice on it, the same way the ``csp_override`` decorator does.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefixo = "/" + settings.ADMIN_URL.lstrip("/")

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(self.prefixo):
            response._csp_config = settings.SECURE_CSP_ADMIN
        return response


registro_acesso = logging.getLogger("arcana.acesso")


class RegistroAcessoMiddleware:
    """One log line per request: date and time, IP, account, method, path and status.

    The Marco Civil da Internet (Lei 12.965/2014, art. 15) requires stores run by a
    company to keep these access records for 6 months, confidential and in a
    controlled environment: on AWS they go to CloudWatch Logs, kept for 180 days
    (infra/template.yaml). The query string is left out, since it can carry tokens
    (password reset links) and search terms that are not needed here.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.cabecalho_ip = settings.ALLAUTH_TRUSTED_CLIENT_IP_HEADER

    def __call__(self, request):
        response = self.get_response(request)
        if request.path not in CAMINHOS_LIVRES:
            ip = (
                request.headers.get(self.cabecalho_ip) if self.cabecalho_ip else None
            ) or request.META.get("REMOTE_ADDR", "-")
            usuario = getattr(request, "user", None)
            registro_acesso.info(
                "acesso ip=%s usuario=%s metodo=%s caminho=%s status=%s",
                ip,
                usuario.pk if usuario is not None and usuario.is_authenticated else "-",
                request.method,
                request.path,
                response.status_code,
            )
        return response
