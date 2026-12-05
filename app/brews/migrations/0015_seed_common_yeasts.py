"""Seed common yeast strains from the labs' published spec sheets (issue #128).

Strains are matched by name. New strains are created; on a strain that already
exists, a blank field is filled, and on the six seeded in 0006 a field still
holding its 0010 value is corrected. Anything a user edited is kept. Safe to re-run.
"""

from django.db import migrations

# name: (att_min, att_max, temp_min_F, temp_max_F, flocculation, alcohol_tolerance, form, description)
YEASTS = {
 # Fermentis (fermentis.com/en/product/...)  sedimentation fast/medium/slow -> high/medium/low
 'SafAle US-05': (78, 82, 64, 79, 'medium', 11, 'dry', 'Clean, neutral American ale strain.'),
 'SafAle S-04': (74, 82, 64, 79, 'high', 11, 'dry', 'English ale strain, drops clear quickly.'),
 'SafAle S-33': (68, 72, 64, 79, 'medium', 11, 'dry', 'Low-attenuating ale strain that leaves body.'),
 'SafAle T-58': (72, 78, 64, 79, 'medium', 11, 'dry', 'Belgian-style strain with spicy, peppery notes.'),
 'SafAle BE-256': (82, 86, 64, 79, 'high', 11, 'dry', 'Strong Belgian ale strain for abbey styles.'),
 'SafAle BE-134': (89, 93, 64, 79, 'low', 11, 'dry', 'Very dry saison strain.'),
 'SafAle K-97': (80, 84, 64, 79, 'low', 11, 'dry', 'German ale strain for Kölsch and Altbier.'),
 'SafAle WB-06': (86, 90, 64, 79, 'low', 11, 'dry', 'Wheat beer strain with banana and clove.'),
 'SafLager W-34/70': (80, 84, 54, 64, 'high', 11, 'dry', 'Classic German lager strain.'),
 'SafLager S-23': (80, 84, 54, 64, 'high', 11, 'dry', 'Lager strain with a fruitier finish.'),
 'SafLager S-189': (80, 84, 54, 64, 'high', 11, 'dry', 'Swiss lager strain, clean and malty.'),
 # White Labs (whitelabs.com/yeast-single?id=N)  tolerance: top of printed range
 'White Labs WLP001 California Ale': (73, 85, 64, 73, 'medium', 10, 'liquid', 'Clean, versatile American ale strain.'),
 'White Labs WLP002 English Ale': (63, 70, 65, 68, 'high', 10, 'liquid', 'Very flocculent English strain that leaves sweetness.'),
 'White Labs WLP004 Irish Ale': (69, 74, 65, 68, 'high', 10, 'liquid', 'Irish stout strain with light fruit.'),
 'White Labs WLP007 Crisp English Ale': (70, 80, 65, 70, 'high', 10, 'liquid', 'Dry-finishing English strain.'),
 'White Labs WLP029 Kölsch Ale': (72, 78, 65, 69, 'medium', 12, 'liquid', 'Crisp ale strain for Kölsch.'),
 'White Labs WLP051 California V Ale': (72, 78, 66, 70, 'high', 10, 'liquid', 'Fruity American ale strain with fuller body.'),
 'White Labs WLP090 San Diego Super Ale': (76, 83, 65, 68, 'high', 10, 'liquid', 'Fast, clean, highly attenuating ale strain.'),
 'White Labs WLP300 Hefeweizen Ale': (72, 76, 68, 72, 'low', 12, 'liquid', 'German wheat strain with banana and clove.'),
 'White Labs WLP500 Monastery Ale': (75, 80, 65, 72, 'low', 15, 'liquid', 'Trappist-style strain with fruit and spice.'),
 'White Labs WLP530 Abbey Ale': (75, 80, 66, 72, 'high', 12, 'liquid', 'Abbey strain for dubbels and tripels.'),
 'White Labs WLP565 Belgian Saison I': (65, 75, 68, 85, 'medium', 15, 'liquid', 'Classic earthy, spicy saison strain.'),
 'White Labs WLP066 London Fog Ale': (75, 82, 64, 72, 'low', 10, 'liquid', 'Hazy IPA strain that stays in suspension.'),
 'White Labs WLP830 German Lager': (74, 79, 50, 55, 'medium', 10, 'liquid', 'Widely used, clean German lager strain.'),
 'White Labs WLP833 German Bock Lager': (70, 76, 48, 55, 'medium', 10, 'liquid', 'Malty lager strain for bocks.'),
 'White Labs WLP940 Mexican Lager': (70, 78, 50, 55, 'medium', 10, 'liquid', 'Clean, crisp light lager strain.'),
 # Wyeast (wyeastlab.com/product/...)
 'Wyeast 1056 American Ale': (73, 77, 60, 72, 'low', 11, 'liquid', 'Clean, neutral American ale strain.'),
 'Wyeast 1084 Irish Ale': (71, 75, 62, 72, 'medium', 12, 'liquid', 'Dry stout strain, fruitier when warm.'),
 'Wyeast 1098 British Ale': (73, 75, 64, 72, 'medium', 10, 'liquid', 'Crisp, tart English ale strain.'),
 'Wyeast 1272 American Ale II': (72, 76, 60, 72, 'high', 10, 'liquid', 'Slightly fruity American ale strain.'),
 'Wyeast 1318 London Ale III': (71, 75, 64, 74, 'high', 10, 'liquid', 'Soft, fruity strain popular for hazy IPAs.'),
 'Wyeast 1335 British Ale II': (73, 76, 63, 75, 'high', 10, 'liquid', 'Crisp, malty English ale strain.'),
 "Wyeast 1450 Denny's Favorite 50": (74, 76, 60, 70, 'low', 10, 'liquid', 'Ale strain that keeps a full mouthfeel.'),
 'Wyeast 1968 London ESB Ale': (67, 71, 64, 72, 'high', 9, 'liquid', 'Malty English strain that drops very bright.'),
 'Wyeast 2124 Bohemian Lager': (73, 77, 45, 68, 'low', 9, 'liquid', 'Versatile, malty lager strain.'),
 'Wyeast 2206 Bavarian Lager': (73, 77, 46, 58, 'high', 9, 'liquid', 'Rich, malty lager strain for bocks.'),
 'Wyeast 2565 Kölsch': (73, 77, 56, 70, 'low', 10, 'liquid', 'Clean Kölsch strain with lager-like finish.'),
 'Wyeast 3068 Weihenstephan Weizen': (73, 77, 64, 75, 'low', 10, 'liquid', 'Classic hefeweizen strain, banana and clove.'),
 'Wyeast 3711 French Saison': (77, 83, 65, 77, 'low', 12, 'liquid', 'Very dry, peppery saison strain.'),
 'Wyeast 3724 Belgian Saison': (76, 80, 70, 95, 'low', 12, 'liquid', 'Traditional saison strain that likes heat.'),
 'Wyeast 3787 Belgian High Gravity': (74, 78, 64, 78, 'medium', 12, 'liquid', 'Trappist-style strain for strong ales.'),
 'Wyeast 3944 Belgian Witbier': (72, 76, 62, 75, 'medium', 12, 'liquid', 'Tart, spicy strain for witbier.'),
 # Imperial (imperialyeast.com/yeast-strains/...)
 'Imperial A01 House': (73, 75, 62, 70, 'high', 10, 'liquid', 'Clean English-style house ale strain.'),
 'Imperial A07 Flagship': (73, 77, 60, 72, 'low', 12, 'liquid', 'Clean, neutral American ale strain.'),
 'Imperial A09 Pub': (69, 74, 64, 70, 'high', 10, 'liquid', 'Very flocculent English pub ale strain.'),
 'Imperial A15 Independence': (72, 76, 60, 72, 'medium', 12, 'liquid', 'Clean American ale strain with mild fruit.'),
 'Imperial A20 Citrus': (73, 75, 67, 80, 'low', 10, 'liquid', 'Ale strain with bright citrus esters.'),
 'Imperial A24 Dry Hop': (73, 75, 64, 74, 'medium', 10, 'liquid', 'Blend that boosts hop aroma.'),
 'Imperial A38 Juice': (72, 76, 64, 74, 'medium', 10, 'liquid', 'Fruity strain for juicy, hazy IPAs.'),
 'Imperial A43 Loki': (75, 85, 65, 100, 'high', 10, 'liquid', 'Kveik strain that ferments clean when hot.'),
 'Imperial B45 Gnome': (74, 78, 65, 75, 'medium', 12, 'liquid', 'Belgian strain with fruit and light phenols.'),
 'Imperial B64 Napoleon': (77, 83, 65, 78, 'low', 12, 'liquid', 'Peppery, dry saison strain.'),
 'Imperial G03 Dieter': (73, 77, 60, 69, 'medium', 10, 'liquid', 'Crisp German ale strain for Kölsch.'),
 'Imperial L13 Global': (73, 77, 46, 56, 'low', 10, 'liquid', 'Clean, versatile lager strain.'),
 'Imperial L17 Harvest': (70, 74, 50, 60, 'medium', 10, 'liquid', 'Malty German lager strain.'),
}
FIELDS = (
    'attenuation_min', 'attenuation_max', 'temp_min', 'temp_max',
    'flocculation', 'alcohol_tolerance', 'form', 'description',
)

# What 0010 seeded for the strains above that already existed; copied from 0010.
OLD_SEED = {
    'SafAle US-05': (78, 82, 64, 72, 'medium', 11, 'dry'),
    'SafAle S-04': (72, 78, 59, 68, 'high', 11, 'dry'),
    'White Labs WLP001 California Ale': (73, 80, 68, 73, 'medium', 12, 'liquid'),
    'Wyeast 1056 American Ale': (73, 77, 60, 72, 'medium', 11, 'liquid'),
    'SafLager W-34/70': (80, 84, 48, 59, 'high', 11, 'dry'),
    'SafAle WB-06': (86, 90, 64, 75, 'low', 11, 'dry'),
}


def seed_yeasts(apps, schema_editor):
    Yeast = apps.get_model('brews', 'Yeast')
    for name, values in YEASTS.items():
        yeast, created = Yeast.objects.get_or_create(name=name, defaults=dict(zip(FIELDS, values)))
        if created:
            continue
        old = OLD_SEED.get(name)
        changed = []
        # The six strains seeded before keep their description, so stop before it.
        for i, (field, value) in enumerate(zip(FIELDS[:len(old)] if old else FIELDS, values)):
            current = getattr(yeast, field)
            if current in (None, '') or (old and current == old[i]):
                if current != value:
                    setattr(yeast, field, value)
                    changed.append(field)
        if changed:
            yeast.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('brews', '0014_recipe_boil_time'),
    ]

    operations = [
        migrations.RunPython(seed_yeasts, migrations.RunPython.noop),
    ]
