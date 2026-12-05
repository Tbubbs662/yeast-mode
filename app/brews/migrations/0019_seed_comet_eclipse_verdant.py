"""Add Comet and Eclipse hops and LalBrew Verdant IPA yeast (part of #21).

Matched by name: missing entries are created, and on one that already exists
only blank fields are filled. Substitute links are only added, never removed;
a link to a missing hop is skipped. Safe to re-run.
"""

from decimal import Decimal

from django.db import migrations

# name: (alpha_min, alpha_max, origin, purpose, description, substitutes)
HOPS = {
    # Yakima Chief variety page; substitute from its "Similar varieties" list
    'Comet': ('8', '10.5', 'United States', 'dual', 'Wild, grassy American hop with citrus and tropical notes.', {'Simcoe'}),
    # hops.com.au/eclipse; purpose and substitutes are our own calls
    'Eclipse': ('17.0', '19.1', 'Australia', 'aroma', 'Sweet mandarin, citrus peel and pine notes.', {'Galaxy', 'Vic Secret'}),
}
# name: (att_min, att_max, temp_min_F, temp_max_F, flocculation, alcohol_tolerance, form, description)
YEASTS = {
    # Lallemand technical data sheet; "moderate" flocculation -> medium
    'LalBrew Verdant IPA': ('75', '82', 64, 77, 'medium', '12', 'dry', 'Apricot and tropical esters that lift hop aroma.'),
}
HOP_FIELDS = ('alpha_acid_min', 'alpha_acid_max', 'origin', 'purpose', 'description')
YEAST_FIELDS = (
    'attenuation_min', 'attenuation_max', 'temp_min', 'temp_max',
    'flocculation', 'alcohol_tolerance', 'form', 'description',
)


def create_or_fill(model, name, fields):
    """Create the entry, or fill only the blank fields of an existing one."""
    obj, created = model.objects.get_or_create(name=name, defaults=fields)
    if created:
        return obj
    changed = [f for f in fields if getattr(obj, f) in (None, '')]
    for field in changed:
        setattr(obj, field, fields[field])
    if changed:
        obj.save(update_fields=changed)
    return obj


def seed(apps, schema_editor):
    Hop = apps.get_model('brews', 'Hop')
    Yeast = apps.get_model('brews', 'Yeast')
    for name, (amin, amax, origin, purpose, description, substitutes) in HOPS.items():
        values = (Decimal(amin), Decimal(amax), origin, purpose, description)
        hop = create_or_fill(Hop, name, dict(zip(HOP_FIELDS, values)))
        for other in Hop.objects.filter(name__in=substitutes):
            # Both ways explicitly: the historical model may not know the link is symmetrical.
            hop.substitutes.add(other)
            other.substitutes.add(hop)
    for name, (amin, amax, tmin, tmax, floc, alc, form, description) in YEASTS.items():
        values = (Decimal(amin), Decimal(amax), tmin, tmax, floc, Decimal(alc), form, description)
        create_or_fill(Yeast, name, dict(zip(YEAST_FIELDS, values)))


class Migration(migrations.Migration):

    dependencies = [
        ('brews', '0018_seed_common_grains'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
