"""Fichiers privés : pièces justificatives des hôtels (registre de commerce, licence, CIN du propriétaire)
et CV des candidats. Ils ne sont PAS dans MEDIA_ROOT (servi publiquement) : on les lit uniquement à travers
une vue qui vérifie qui a le droit de les voir."""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Stockage hors de MEDIA_ROOT, sans URL publique. Le dossier suit settings.PRIVATE_MEDIA_ROOT
    à chaque accès (les tests le remplacent par un dossier temporaire)."""

    def __init__(self):
        super().__init__(base_url=None)

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        """Pas d'adresse publique : les vues `hotel_doc` et `cv_download` servent ces fichiers après contrôle."""
        return None


private_storage = PrivateStorage()

ALLOWED_DOC_EXT = ('.pdf', '.jpg', '.jpeg', '.png', '.webp')
MAX_DOC_MB = 8


def validate_private_doc(f):
    """PDF ou image, 8 Mo au plus."""
    from django.core.exceptions import ValidationError
    name = (getattr(f, 'name', '') or '').lower()
    if not name.endswith(ALLOWED_DOC_EXT):
        raise ValidationError('Format accepté : PDF, JPG, PNG ou WEBP.')
    if getattr(f, 'size', 0) > MAX_DOC_MB * 1024 * 1024:
        raise ValidationError(f'Fichier trop lourd (maximum {MAX_DOC_MB} Mo).')
