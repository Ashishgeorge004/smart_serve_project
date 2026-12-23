from urllib.parse import urljoin

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.encoding import filepath_to_uri


class DatabaseStorage(Storage):
    """Keeps uploaded photos in the database.

    Render's free plan clears the website's disk on every restart, so photos
    saved there are lost. The database keeps them.
    """

    @property
    def files(self):
        from .models import StoredFile  # models are not loaded yet when settings are read
        return StoredFile.objects

    def _open(self, name, mode="rb"):
        content = self.files.filter(name=name).values_list("content", flat=True).first()
        if content is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(content), name=name)

    def _save(self, name, content):
        name = name.replace("\\", "/")  # Windows uses backslashes in paths
        content.seek(0)
        self.files.create(name=name, content=content.read(), size=content.size)
        return name

    def exists(self, name):
        return self.files.filter(name=name.replace("\\", "/")).exists()

    def delete(self, name):
        self.files.filter(name=name).delete()

    def size(self, name):
        size = self.files.filter(name=name).values_list("size", flat=True).first()
        if size is None:
            raise FileNotFoundError(name)
        return size

    def url(self, name):
        return urljoin(settings.MEDIA_URL, filepath_to_uri(name))