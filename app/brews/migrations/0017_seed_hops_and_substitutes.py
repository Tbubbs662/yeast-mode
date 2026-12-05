"""Seed European, Australian and NZ hops and common hop substitutes (issue #129).

New hops are matched by name: missing ones are created, and on one that already
exists only blank fields are filled. Substitute links are only ever added, so
links set in the admin survive; a pair whose hop is missing is skipped.
Safe to re-run.
"""

from decimal import Decimal

from django.db import migrations

# name: (alpha_min, alpha_max, origin, purpose, description)
HOPS = {
    'Perle': ('3', '11', 'Germany', 'dual', 'Minty, floral German hop for late additions or bittering.'),
    'Hallertau Blanc': ('8', '12.9', 'Germany', 'aroma', 'White grape and gooseberry notes, for dry hopping.'),
    'Huell Melon': ('4.9', '9.5', 'Germany', 'aroma', 'Honeydew and strawberry notes.'),
    'Mandarina Bavaria': (None, '12.1', 'Germany', 'aroma', 'Tangerine and citrus notes, good in pale ales.'),
    'Herkules': ('12.4', '22.9', 'Germany', 'bittering', 'High-alpha German bittering hop.'),
    'Hersbrucker': ('1.3', '5.9', 'Germany', 'aroma', 'Mild, spicy and floral noble-style hop.'),
    'Spalt': (None, '6.2', 'Germany', 'aroma', 'Soft, spicy noble-style hop.'),
    'Saphir': ('1.7', '5.5', 'Germany', 'aroma', 'Gentle hop with light citrus and spice.'),
    'Hallertau Tradition': ('3.6', '9.1', 'Germany', 'aroma', 'Hardy Hallertau-type hop, floral and grassy.'),
    'Polaris': ('14.7', '24.4', 'Germany', 'dual', 'Very high-alpha hop with a cool, minty note.'),
    'Challenger': ('6.5', '9', 'United Kingdom', 'dual', 'Spicy, fruity English hop for any addition.'),
    'Target': ('8.5', '13.5', 'United Kingdom', 'bittering', 'Robust English bittering hop.'),
    'Admiral': ('13', '16', 'United Kingdom', 'bittering', 'High-alpha English bittering hop.'),
    'Bramling Cross': ('6', '8', 'United Kingdom', 'aroma', 'Blackcurrant and spice notes.'),
    'First Gold': ('5.6', '10', 'United Kingdom', 'dual', 'Dwarf English hop with orange and spice.'),
    'Styrian Golding': ('1.9', '6.5', 'Slovenia', 'aroma', 'Earthy, gentle hop also sold as Celeia.'),
    'Vic Secret': ('17.6', '21.6', 'Australia', 'aroma', 'Pineapple and pine notes.'),
    'Ella': ('15.5', '18.4', 'Australia', 'dual', 'Floral when used early, tropical when dry hopped.'),
    'Enigma': ('16', '19.5', 'Australia', 'aroma', 'Red berry and white wine notes.'),
    'Topaz': ('17.1', '20.6', 'Australia', 'dual', 'Earthy bitterness, tropical in the dry hop.'),
    'Nelson Sauvin': ('10', '13', 'New Zealand', 'dual', 'White wine and gooseberry character.'),
    'Nectaron': ('10', '14', 'New Zealand', 'aroma', 'Pineapple, passion fruit and stone fruit.'),
}

# Substitute pairs, each linked both ways.
PAIRS = [
    ('Cascade', 'Centennial'), ('Cascade', 'Amarillo'),
    ('Centennial', 'Columbus (CTZ)'),
    ('Citra', 'Galaxy'), ('Citra', 'Mosaic'),
    ('Mosaic', 'Simcoe'),
    ('Simcoe', 'Chinook'),
    ('Amarillo', 'Mandarina Bavaria'),
    ('Chinook', 'Columbus (CTZ)'),
    ('Magnum', 'Herkules'), ('Magnum', 'Target'),
    ('Galaxy', 'Vic Secret'), ('Galaxy', 'Ella'), ('Galaxy', 'Nectaron'),
    ('Saaz', 'Tettnang'), ('Saaz', 'Styrian Golding'), ('Saaz', 'Spalt'),
    ('Hallertau Mittelfrüh', 'Hersbrucker'), ('Hallertau Mittelfrüh', 'Hallertau Tradition'), ('Hallertau Mittelfrüh', 'Tettnang'), ('Hallertau Mittelfrüh', 'Saphir'),
    ('Tettnang', 'Spalt'),
    ('East Kent Goldings', 'Fuggle'), ('East Kent Goldings', 'Styrian Golding'), ('East Kent Goldings', 'First Gold'),
    ('Fuggle', 'Styrian Golding'),
    ('Perle', 'Hallertau Tradition'), ('Perle', 'Challenger'),
    ('Hallertau Blanc', 'Nelson Sauvin'),
    ('Huell Melon', 'Mandarina Bavaria'),
    ('Herkules', 'Polaris'),
    ('Hersbrucker', 'Hallertau Tradition'), ('Hersbrucker', 'Saphir'),
    ('Challenger', 'Target'), ('Challenger', 'First Gold'),
    ('Target', 'Admiral'),
    ('Vic Secret', 'Enigma'),
    ('Enigma', 'Nelson Sauvin'),
]
FIELDS = ('alpha_acid_min', 'alpha_acid_max', 'origin', 'purpose', 'description')


def seed_hops(apps, schema_editor):
    Hop = apps.get_model('brews', 'Hop')
    for name, raw in HOPS.items():
        values = [Decimal(v) if v is not None else None for v in raw[:2]] + list(raw[2:])
        hop, created = Hop.objects.get_or_create(name=name, defaults=dict(zip(FIELDS, values)))
        if created:
            continue
        fields = dict(zip(FIELDS, values))
        changed = [f for f, v in fields.items() if getattr(hop, f) in (None, '') and v not in (None, '')]
        for field in changed:
            setattr(hop, field, fields[field])
        if changed:
            hop.save(update_fields=changed)

    hops = Hop.objects.in_bulk({name for pair in PAIRS for name in pair}, field_name='name')
    for a, b in PAIRS:
        if a in hops and b in hops:
            # Both ways explicitly: the historical model may not know the link is symmetrical.
            hops[a].substitutes.add(hops[b])
            hops[b].substitutes.add(hops[a])


class Migration(migrations.Migration):

    dependencies = [
        ('brews', '0016_hop_substitutes'),
    ]

    operations = [
        migrations.RunPython(seed_hops, migrations.RunPython.noop),
    ]
