from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        from accounts import checks  # noqa
        from accounts.login_security import register_login_signal_handlers
        from project.reversion_registry import register_versioned_models

        register_login_signal_handlers()
        register_versioned_models()
