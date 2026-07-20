from django.core.management.base import BaseCommand

from integrations import services
from integrations.models import CalendarFeed, NotionIntegration


class Command(BaseCommand):
    help = "Sincroniza todos los calendarios externos (ICS y Notion) de todos los usuarios"

    def handle(self, *args, **options):
        for feed in CalendarFeed.objects.select_related("owner"):
            created = services.sync_feed(feed)
            status = feed.last_error or f"{created} eventos"
            self.stdout.write(f"{feed.owner.username} / {feed.name}: {status}")
        for notion in NotionIntegration.objects.select_related("owner"):
            created = services.sync_notion(notion)
            status = notion.last_error or f"{created} elementos"
            self.stdout.write(f"{notion.owner.username} / Notion: {status}")
