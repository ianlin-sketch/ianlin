"""Print the character-length distribution of Slide ID / Stain / Block as CSV.

ClickUp: https://app.clickup.com/t/86ey0xk02
For each of the three slide fields, count how many slides (from the last ~6
months) have a value of each character length 1..40, so a designer can decide
column widths from a real distribution. Only lengths and counts are printed --
no real values -- so there is no PII in the output.

Run against a production site by piping this file straight into the container's
python -- no need to copy it in. Django's setup log goes to stderr, so 2>/dev/null
leaves stdout as clean CSV that you redirect on the host:

    docker exec -i aetherslide.uwsgi python - < collect_field_length_distribution.py \
        2>/dev/null > dist.csv

(`shell` / `shell_plus` can't be used here: it prints an auto-import banner to
stdout that would corrupt the CSV.)
"""
import csv
import datetime
import sys

import django

# The container presets DJANGO_SETTINGS_MODULE; wire up the app registry before
# importing anything that touches models, so this works piped into bare python.
django.setup()

from configs import configs  # noqa: E402
from django.apps import apps  # noqa: E402
from django.db.models import Count  # noqa: E402
from django.db.models.functions import Length  # noqa: E402
from django.utils import timezone  # noqa: E402

# Field concept -> ORM lookup on the Slide model.
FIELDS = {
    'slide_id': 'name',                 # Slide.name, verbose "Slide ID"
    'stain': 'staining_method',         # Slide.staining_method, verbose "Stain"
    'block': 'block_label__name',       # Slide.block_label -> BlockLabel.name
}
MIN_LEN, MAX_LEN = 1, 40
MONTHS = 6

Slide = apps.get_model('viewer', 'Slide')
site = str(configs.SITE_NAME)
cutoff = timezone.now() - datetime.timedelta(days=round(MONTHS * 30.4))
base = (
    Slide.objects.filter(disabled=False, create_time__gte=cutoff)
    .exclude(status='deleted')
)

writer = csv.writer(sys.stdout)
writer.writerow(['site', 'field', 'length', 'slide_count'])
for field, lookup in FIELDS.items():
    # Length(NULL) is NULL in SQL, so slides with no value collapse into a
    # single _len=None group whose count is the null count -- one query.
    rows = base.annotate(_len=Length(lookup)).values('_len').annotate(_count=Count('pk'))
    by_length = {r['_len']: r['_count'] for r in rows}
    null_count = by_length.pop(None, 0)
    for length in range(MIN_LEN, MAX_LEN + 1):
        writer.writerow([site, field, length, by_length.get(length, 0)])
    writer.writerow([site, field, 'empty', by_length.get(0, 0)])
    writer.writerow([site, field, '>%d' % MAX_LEN,
                     sum(c for ln, c in by_length.items() if ln > MAX_LEN)])
    writer.writerow([site, field, 'null', null_count])
