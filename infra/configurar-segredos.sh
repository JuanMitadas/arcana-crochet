#!/usr/bin/env bash
# Creates or updates the store's secrets in SSM Parameter Store (/arcana/<environment>/).
#
# Run it in AWS CloudShell (it ships with the AWS CLI), in the sa-east-1 region:
#   bash infra/configurar-segredos.sh            # prod environment
#
# SECRET_KEY and ORIGEM_SEGREDO are generated the first time and kept afterwards. The
# other values are asked for; leave one blank to keep it as it is. The database needs
# no secret: the Lambda connects to Aurora DSQL with an IAM token.
set -euo pipefail

ambiente="${1:-prod}"
prefixo="/arcana/${ambiente}"
regiao="${AWS_REGION:-sa-east-1}"

existe() {
  aws ssm get-parameter --region "$regiao" --name "$prefixo/$1" >/dev/null 2>&1
}

gravar() { # name value type
  aws ssm put-parameter --region "$regiao" --name "$prefixo/$1" --value "$2" \
    --type "$3" --overwrite >/dev/null
  echo "  ✓ $prefixo/$1"
}

gerar() {
  python3 -c "import secrets; print(secrets.token_urlsafe(50))"
}

perguntar() { # name description type
  local valor
  read -r -s -p "$2 (Enter to skip): " valor
  echo
  if [[ -n "$valor" ]]; then
    gravar "$1" "$valor" "$3"
  fi
}

echo "Secrets in $prefixo (region $regiao)"

existe SECRET_KEY || gravar SECRET_KEY "$(gerar)" SecureString
# String (not SecureString) because CloudFormation has to read the value to set the
# X-Arcana-Origem header on CloudFront.
existe ORIGEM_SEGREDO || gravar ORIGEM_SEGREDO "$(gerar)" String
# Asaas sends this token back on every webhook call; paste it in the Asaas dashboard
# when registering the webhook (docs/external-accounts.md, section 2).
if ! existe ASAAS_WEBHOOK_TOKEN; then
  gravar ASAAS_WEBHOOK_TOKEN "$(gerar)" SecureString
fi

perguntar EMAIL_URL "SMTP for emails, e.g. smtp+tls://resend:<api-key>@smtp.resend.com:587" SecureString
perguntar DEFAULT_FROM_EMAIL "Sender, e.g. Arcana Crochet <nao-responda@arcanacrochet.com.br>" String
perguntar ADMIN_URL "Admin path, e.g. painel-x7k2/ (end it with /)" String
perguntar GOOGLE_CLIENT_ID "Google sign-in: OAuth client ID (ends with .apps.googleusercontent.com)" String
perguntar GOOGLE_CLIENT_SECRET "Google sign-in: OAuth client secret" SecureString
perguntar LOJA_PIX_CHAVE "Pix key that receives the payments (CPF/CNPJ digits, email, +55 phone or random key)" SecureString
perguntar LOJA_PIX_RECEBEDOR "Account holder's name, as the bank shows it (up to 25 characters)" String
perguntar LOJA_PIX_CIDADE "Account holder's city, e.g. Cotia (up to 15 characters)" String
perguntar SITE_URL "Store address for links in emails, e.g. https://d2ab108d7u9pzi.cloudfront.net" String
perguntar LOJA_EMAIL_PEDIDOS "Email that gets new-order alerts" String
perguntar LOJA_CEP_ORIGEM "CEP the pieces ship from (8 digits)" String
perguntar ASAAS_BASE_URL "Asaas API: https://api-sandbox.asaas.com/v3 (tests) or https://api.asaas.com/v3" String
perguntar ASAAS_API_KEY "Asaas API key (turns card payment on)" SecureString
perguntar MELHOR_ENVIO_BASE_URL "Melhor Envio: https://sandbox.melhorenvio.com.br or https://melhorenvio.com.br" String
perguntar MELHOR_ENVIO_TOKEN "Melhor Envio token (turns real shipping quotes on)" SecureString
perguntar MELHOR_ENVIO_USER_AGENT "Melhor Envio User-Agent, e.g. Arcana Crochet (contato@arcanacrochet.com.br)" String

echo
echo "Asaas webhook token (paste it in Asaas → Integrações → Webhooks → Token de autenticação):"
aws ssm get-parameter --region "$regiao" --name "$prefixo/ASAAS_WEBHOOK_TOKEN" \
  --with-decryption --query Parameter.Value --output text
echo
echo "Done. Current parameters:"
aws ssm get-parameters-by-path --region "$regiao" --path "$prefixo" \
  --query "Parameters[].Name" --output text | tr '\t' '\n'
