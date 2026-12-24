"""Entrar com o Google (OpenID Connect), usando a biblioteca Authlib.

O Google só confirma quem é a pessoa. Quem pode entrar é decidido aqui:
apenas os e-mails da variável GOOGLE_EMAILS.
"""

from authlib.integrations.flask_client import OAuth

oauth = OAuth()


def iniciar(app):
    """O identificador e o segredo vêm de app.config (GOOGLE_CLIENT_ID e _SECRET)."""
    oauth.init_app(app)
    oauth.register(
        "google",
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
    )


def emails_liberados(config):
    return {e.strip().lower() for e in config["GOOGLE_EMAILS"].split(",") if e.strip()}


def ativo(config):
    """Só aparece quando as três variáveis existem."""
    return bool(config["GOOGLE_CLIENT_ID"] and config["GOOGLE_CLIENT_SECRET"]
                and emails_liberados(config))


def email_do_token(token, config):
    """E-mail confirmado pelo Google e liberado no app, ou None."""
    pessoa = token.get("userinfo") or {}
    email = str(pessoa.get("email", "")).lower()
    if pessoa.get("email_verified") is True and email in emails_liberados(config):
        return email
    return None
