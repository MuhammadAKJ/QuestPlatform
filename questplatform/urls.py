from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    path('', include(('app.urls', 'main'), namespace='main')),
    path('', include(('app.auth_urls', 'auth'), namespace='auth')),
    path('admin/', include(('app.admin_urls', 'admin'), namespace='admin')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
