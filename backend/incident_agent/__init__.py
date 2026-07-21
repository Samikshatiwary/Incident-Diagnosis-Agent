# Import the Celery app so that @shared_task decorators are registered when
# Django starts. Without this, Celery tasks defined in apps won't be discovered.
from .celery import app as celery_app

__all__ = ("celery_app",)
