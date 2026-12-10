# External accounts and business registration

Suggested order: sandboxes first (free, they unblock development), business registration in parallel, production accounts only close to launch.

## 1. Business registration (MEI)

Crochet qualifies for MEI: the occupation is **crocheteiro(a) independente**, CNAE 1422-3/00. In 2026 the monthly DAS is around R$ 82 and the revenue limit is R$ 81,000 a year.

1. Create or recover your **gov.br** account (silver or gold level).
2. Open the MEI on the Portal do Empreendedor, choosing the occupation above.
3. Before selling, take these questions to an accountant:
   - Does the activity require an **Inscrição Estadual** in SP? (it's an industrial activity and pays ICMS in the DAS)
   - Do shipments through Correios/carriers need an **NF-e**, or can I use a declaração de conteúdo? Melhor Envio only accepts the declaration for individuals and companies that are **not** ICMS taxpayers.
   - How do I issue an NF-e when needed (SEFAZ's free issuer or an ERP)?
   - Can the site, under the MEI's name, have a domain and business accounts at Asaas and Melhor Envio without issues?

## 2. Asaas (card payments)

The customer types the card on Asaas's own payment page: the store never sees the card number. Without the API key, checkout only offers Pix (which needs no Asaas: it goes straight to the store's account).

1. Create an account at **https://sandbox.asaas.com** to test (it's separate from the real account; test data is fine). In the sandbox, Asaas lists test card numbers in its docs.
2. In the menu, open **Integrações → Chaves de API** and generate a key. It's shown **only once**: copy it right away.
3. Store it with `bash infra/configurar-segredos.sh` in CloudShell:
   - `ASAAS_BASE_URL`: `https://api-sandbox.asaas.com/v3` (later, for real sales: `https://api.asaas.com/v3`)
   - `ASAAS_API_KEY`: the key you copied

   The script prints the **webhook token** at the end: copy it.
4. **Integrações → Webhooks → Adicionar** (in the sandbox account):
   - URL: `https://d2ab108d7u9pzi.cloudfront.net/pagamentos/asaas/` (later the custom domain)
   - Token de autenticação: the token the script printed
   - Events: *Cobrança confirmada* (`PAYMENT_CONFIRMED`), *Cobrança recebida* (`PAYMENT_RECEIVED`), plus the refund and chargeback ones so they show up in the logs
   - Queue: on (sequential), API version v3
5. Run the deploy again (Actions → Deploy to AWS → Run workflow). The card option appears in checkout.
6. Test: buy something with card, pay with a test card on Asaas's page, and check that the order changes to *Pagamento aprovado* within seconds. If it doesn't, Asaas shows each call and its answer under **Integrações → Logs de Webhooks**.

What the store does with Asaas: it creates the customer (name, email and CPF, asked at checkout) with Asaas's own notifications off, creates the charge (or the installment plan) when the customer clicks to pay, and when an order is cancelled it deletes the open charge, or refunds the card if it was already paid. A refund that fails is logged, and can be done by hand in the Asaas dashboard.

Optional: after registering the store's domain in **Minha conta → Informações**, set `ASAAS_VOLTAR_PARA_LOJA=true` so Asaas sends the customer back to the order page after paying. Asaas only accepts a return address on that domain.

Docs: https://docs.asaas.com (Cobranças via cartão de crédito, Webhooks, Eventos para cobranças).

## 3. Melhor Envio (shipping quotes)

With the token set, the bag, the product page and checkout show real Correios prices and lead times. Without it, or when Melhor Envio doesn't answer within 5 seconds, they use the estimate table in `apps/pedidos/frete.py`, so a sale is never blocked.

1. Create an account at **https://sandbox.melhorenvio.com.br** (it starts with fake balance for test labels).
2. Register the store's origin address (where the pieces ship from).
3. Generate a token: **Integrações → Permissões de acesso → Gerar novo token**, with at least the *shipping-calculate* permission (add the cart and label ones to buy labels later). For a single store, the account's own token is enough.
4. Store it with `bash infra/configurar-segredos.sh`:
   - `MELHOR_ENVIO_BASE_URL`: `https://sandbox.melhorenvio.com.br` (later `https://melhorenvio.com.br`)
   - `MELHOR_ENVIO_TOKEN`: the token
   - `MELHOR_ENVIO_USER_AGENT`: `Arcana Crochet (the store's email)`, required by Melhor Envio
   - `LOJA_CEP_ORIGEM`: the CEP the pieces ship from
5. Run the deploy again.

Each piece is quoted with the package size and weight registered in `/gestao/` (fields *peso da embalagem*, *altura*, *largura*, *comprimento*), so keep them right. The services quoted are PAC, SEDEX and Mini Envios (`MELHOR_ENVIO_SERVICOS=1,2,17`); one working day to pack and post is added to the lead time (`MELHOR_ENVIO_DIAS_PARA_POSTAR`). Free shipping (above `LOJA_FRETE_GRATIS_A_PARTIR_CENTAVOS`, or with a free-shipping coupon) applies to the cheapest option.

Labels are bought in the Melhor Envio dashboard for now: the order page in `/gestao/` shows the service the customer picked.

Docs: https://docs.melhorenvio.com.br

## 4. AWS and domain

The complete walkthrough (AWS account, secrets, deploy through GitHub, database and custom domain) is in [deploy.md](deploy.md). The database (Aurora DSQL) is created by the stack itself: there is no external database account.

Domain: register the `.com.br` at **Registro.br** (requires a CPF or CNPJ). You can publish and test before that on the `*.cloudfront.net` address.

## 5. Transactional email

Without email configured, nobody can sign up on the published store (sign-up requires confirming the email). Create an account at **Resend** or **Brevo**, verify the domain (they show the SPF/DKIM records to paste into the DNS) and store the SMTP credential in the `EMAIL_URL` parameter with `infra/configurar-segredos.sh`:

```
EMAIL_URL=smtp+tls://<user>:<password-or-api-key>@<smtp-server>:587
```

## 6. Sign in with Google

The "Continuar com o Google" button appears on the login, sign-up and checkout pages once the Google credentials are set. It only asks Google for the name and email; the person's Google tokens are not stored.

1. Open https://console.cloud.google.com with the store's Google account and create a project called `Arcana Crochet`.
2. **APIs & Services → OAuth consent screen** (Google Auth Platform → Branding): app name *Arcana Crochet*, support email, the store logo and the site address. Audience: **External**. A privacy policy page is required before publishing (step 5); the store doesn't have one yet.
3. **Clients → Create client** → *Web application*:
   - **Authorized JavaScript origins:** `https://d2ab108d7u9pzi.cloudfront.net` (later also `https://arcanacrochet.com.br`).
   - **Authorized redirect URIs:** `https://d2ab108d7u9pzi.cloudfront.net/conta/google/login/callback/` (later also `https://arcanacrochet.com.br/conta/google/login/callback/`).
   - For local tests, add `http://localhost:8000` and `http://localhost:8000/conta/google/login/callback/`.
4. Copy the **Client ID** and **Client secret** and store them with `bash infra/configurar-segredos.sh` (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`), then run the deploy again. For local tests, put them in `.env`.
5. While the app is in **Testing**, only the Google accounts listed under *Audience → Test users* can sign in. Before launch, click **Publish app**: with only name and email (no sensitive scopes) Google doesn't require a review, but it does ask for the custom domain in *Authorized domains*, so do this once `arcanacrochet.com.br` is set up.

Someone who already has an account with the same email signs in to that account with Google (Google confirms the email). New people get an account created with their Google name and email, already verified.

## 7. Production accounts (close to launch)

With the CNPJ in hand: a **business** account at Asaas and at Melhor Envio, with balance for labels. Run `bash infra/configurar-segredos.sh` again with the production URLs (`https://api.asaas.com/v3`, `https://melhorenvio.com.br`) and keys, register the webhook again in the production Asaas account (same URL and token), and run the deploy. Never use a production key in your computer's `.env`.
