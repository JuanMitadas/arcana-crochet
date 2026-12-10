# Privacy and LGPD

How the store handles personal data, and what to do when a customer asks about theirs. The customer-facing text is the privacy policy at `/privacidade/` (`templates/core/privacidade.html`); keep both in step, and change `LOJA["TERMOS_VERSAO"]` in `config/settings.py` when the policy or the terms change.

This is the developer's summary of what the code does. It is not legal advice: the policy and terms are marked as provisional until a lawyer reviews them.

## Data inventory

| Data | Where | Why (legal basis, LGPD art. 7) | Kept for |
| --- | --- | --- | --- |
| Email, password hash (Argon2), name, display name | `contas.Usuario` | Account and orders (contract) | While the account exists |
| CPF | `Usuario.cpf`, and at Asaas | Card charges require it (contract) | While the account exists |
| Delivery addresses and phone | `contas.Endereco` | Shipping (contract) | While the account exists |
| Orders: items, amounts, delivery address copy | `pedidos.Pedido`, `PedidoItem` | Delivery, returns, tax and consumer law (contract, legal obligation) | 5 years, even after account deletion |
| Reviews | `avaliacoes.Avaliacao` | Published at the customer's request (contract) | Until the customer deletes them or the account |
| Terms version accepted and when | `Usuario.termos_versao`, `termos_aceitos_em` | Proof of acceptance (legal obligation) | While the account exists |
| Access records: date, time, IP, account id, method, path, status | CloudWatch Logs (`RegistroAcessoMiddleware`) | Marco Civil art. 15 (legal obligation), security (legitimate interest) | 180 days |
| Database snapshots | AWS Backup | Recovery | 30 days |

No analytics, advertising cookies or third-party scripts: fonts, CSS and JS are served by the store. Cookies are only the session, CSRF and the bag.

## Who else gets data

| Service | What | Where |
| --- | --- | --- |
| AWS (Lambda, Aurora DSQL, S3, CloudWatch, Backup) | Everything above | São Paulo (sa-east-1) |
| Asaas | Name, email, CPF, order amount (card payments only) | Brazil |
| Melhor Envio | Destination CEP and package sizes for quotes; full address once labels are bought | Brazil |
| Email provider (Gmail now, Resend later) | Email address, name, order details in the emails | Outside Brazil |
| Google sign-in | Name and email, only for customers who choose it | Outside Brazil |

Sending data abroad (email provider, Google) is an international transfer (LGPD art. 33). Since 23 August 2025 it needs the ANPD standard contractual clauses or another approved mechanism (Resolução CD/ANPD 19/2024). Check with the lawyer whether the providers' terms cover it.

## Customer requests (LGPD art. 18)

Customers do most of it themselves at `/minha-conta/dados/` (`apps/contas/views.py`):

- **Correct:** name, display name and CPF there; email, password and addresses on their own pages.
- **Copy and portability:** "Baixar meus dados" downloads a JSON file with the account, addresses, orders and reviews (`privacidade.exportar`).
- **Deletion:** "Excluir minha conta" (`privacidade.excluir`). Blocked while an order is in progress. Without orders the account is deleted; with orders, the orders stay and everything else is erased (email, name, CPF, addresses, reviews, Google link, MFA, password).

For a request that arrives by email, confirm it comes from the account's own email address, then run the same functions:

```bash
python manage.py shell -c "
from apps.contas.models import Usuario
from apps.contas import privacidade
u = Usuario.objects.get(email='cliente@example.com')
print(privacidade.pode_excluir(u))
privacidade.excluir(u)"
```

Answer within 15 days (LGPD art. 19). The store's channel for data subjects is `LOJA_EMAIL_ATENDIMENTO`. As an MEI the store counts as a small processing agent and doesn't have to appoint a data protection officer (encarregado), as long as it offers that channel (Resolução CD/ANPD 2/2022, art. 11).

Asaas keeps its own copy of card customers (name, email, CPF) under financial regulations; deleting the account here doesn't delete it there.

## Access records

`RegistroAcessoMiddleware` (`apps/core/middleware.py`) writes one line per request to the Lambda log:

```
acesso ip=203.0.113.7 usuario=01a2... metodo=GET caminho=/loja/ status=200
```

The IP comes from the `X-Arcana-Ip` header the CloudFront Function sets. Query strings are left out (they can carry password reset tokens). The log group keeps 180 days (`infra/template.yaml`). Only people with access to the AWS account can read them; hand them over only with a court order (Marco Civil art. 10 and 15).

CloudFront doesn't give the visitor's source port to the Lambda. If a court ever asks for it, CloudFront standard logs (to an S3 bucket) include it; turning them on is a separate change.

## Security incident

If personal data may have leaked (for example, a leaked AWS credential, the database exposed, a wrong email sent to many customers):

1. Contain it: revoke the credential, rotate secrets with `infra/configurar-segredos.sh`, run the deploy.
2. Write down what happened, when, which data and how many customers.
3. If it can bring relevant risk or harm to the customers, tell the ANPD and the affected customers. The ANPD regulation on incident reporting (Resolução CD/ANPD 15/2024) sets the deadline in business days; check it with the lawyer when it happens.

## Open items

- Lawyer review of the privacy policy, terms of use and returns policy.
- Contractual clauses for international transfers with the email provider.
- Orders older than 5 years are not deleted automatically yet; the store has no orders that old.
