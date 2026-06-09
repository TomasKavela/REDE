# LinkedIn Post Distributor — Produção no Railway

## Deploy em 5 passos

### 1. Criar repositório e fazer push
```bash
git init
git add .
git commit -m "init"
gh repo create linkedin-distributor --private --push
```

### 2. Criar projeto no Railway
1. Acesse https://railway.app → **New Project → Deploy from GitHub**
2. Selecione o repositório `linkedin-distributor`
3. Railway detecta automaticamente o `Procfile` e sobe o serviço

### 3. Configurar variáveis de ambiente no Railway
No painel do Railway → seu serviço → aba **Variables**, adicione:

```
ENV                  = production
API_SECRET           = uma_chave_secreta_forte
ALLOWED_ORIGINS      = https://seusite.com
LINKEDIN_TOKEN_BR    = AQX...
LINKEDIN_URN_BR      = urn:li:person:12345678
LINKEDIN_TOKEN_PT    = AQX...
LINKEDIN_URN_PT      = urn:li:person:87654321
```

### 4. Obter domínio público
Railway → seu serviço → aba **Settings** → **Domains** → **Generate Domain**
Você receberá algo como: `linkedin-distributor-production.up.railway.app`

### 5. Testar em produção
```bash
curl https://SEU_DOMINIO.up.railway.app/health
```

Deve retornar:
```json
{ "status": "ok", "accounts_configured": ["BR", "PT"], "timestamp": "..." }
```

---

## Usar a API

### Publicar em múltiplos países
```bash
curl -X POST https://SEU_DOMINIO.up.railway.app/distribute \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sua_chave_secreta" \
  -d '{
    "text": "Olá mundo! 🌍",
    "countries": ["BR", "PT", "US"],
    "image_url": "https://exemplo.com/foto.jpg"
  }'
```

### Listar contas configuradas
```bash
curl https://SEU_DOMINIO.up.railway.app/accounts \
  -H "X-API-Key: sua_chave_secreta"
```

---

## Como obter tokens LinkedIn

1. Acesse https://www.linkedin.com/developers/apps → **Create app**
2. Em **Products**, ative **Share on LinkedIn**
3. Em **Auth**, adicione o redirect URI e gere o token OAuth 2.0
4. Escopos necessários: `w_member_social`, `r_liteprofile`
5. Para páginas de empresa: ative **Marketing Developer Platform** + escopo `w_organization_social`

### Descobrir seu person URN
```bash
curl -H "Authorization: Bearer SEU_TOKEN" https://api.linkedin.com/v2/me
# Retorna { "id": "12345678" } → urn:li:person:12345678
```

---

## Estrutura do projeto
```
linkedin-distributor/
├── main.py           # API FastAPI
├── requirements.txt  # Dependências Python
├── Procfile          # Comando de start (Railway)
├── railway.json      # Config do Railway
└── .env.example      # Variáveis de ambiente (não commitar o .env real)
```

## .gitignore recomendado
```
.env
__pycache__/
*.pyc
.venv/
```
