from django.test import TestCase # type: ignore
import io
from django.core.management import call_command # type: ignore
from django.core.management.base import CommandError # type: ignore
from django.test import override_settings # type: ignore
import importlib
from datetime import date
from django.urls import reverse # type: ignore

from django.apps import apps as django_apps # type: ignore
from decimal import Decimal

from django.core.exceptions import ValidationError # type: ignore
from django.db import IntegrityError, connection, transaction # type: ignore
from django.test.utils import CaptureQueriesContext # type: ignore
from django.db.models import ProtectedError # type: ignore
from brews.models import ( # type: ignore
    Adjunct, BrewSession, Grain, Hop, Recipe, RecipeAdjunct, RecipeGrain, RecipeHop, Yeast,
)
from django.contrib.auth.models import User # type: ignore


# Create your tests here.

class RecipeModelTest(TestCase):
    def setUp(self):
        demoUser = User.objects.create_user(username='demoUser', password='demoUser123', email='demoUser@yeastmode.com')
        self.recipe = Recipe.objects.create(name='Saison', brew_type='beer', target_gravity='1.060', target_final_gravity='1.012', style='Saison', description='This is a mild saison.', owner=demoUser) 
        
    def test_fields(self):
        self.assertEqual(self.recipe.name, 'Saison')
        self.assertEqual(self.recipe.brew_type, 'beer')
        self.assertEqual(self.recipe.target_gravity, '1.060')
        self.assertEqual(self.recipe.target_final_gravity, '1.012')
        self.assertEqual(self.recipe.style, 'Saison') 
        self.assertEqual(self.recipe.description, 'This is a mild saison.')         
            
    def test_abv(self):
        "Testing to make sure that the abv is calculated correctly for the recipe"
        self.assertEqual(self.recipe.abv, 6.3)

    def test_string(self):
        self.assertEqual(str(self.recipe), 'Saison')


class BrewSessionModelTest(TestCase):
    def setUp(self):
        demoUser = User.objects.create_user(username='demoUser', password='demoUser123', email='demoUser@yeastmode.com')
        self.recipe = Recipe.objects.create(name='Saison', brew_type='beer', target_gravity='1.060', target_final_gravity='1.012', style='Saison', description='This is a mild saison.', owner=demoUser)
        self.session = BrewSession.objects.create(recipe=self.recipe, batch_number='1', status='conditioning', brew_date='2026-07-14', original_gravity='1.058', final_gravity='1.012')

    def test_fields(self):
        self.assertEqual(self.session.recipe, self.recipe)
        self.assertEqual(self.session.batch_number, '1')
        self.assertEqual(self.session.status, 'conditioning')
        self.assertEqual(self.session.brew_date, '2026-07-14')
        self.assertEqual(self.session.original_gravity, '1.058') 
        self.assertEqual(self.session.final_gravity, '1.012')

    def test_abv(self):
        "Testing the abv calculation on the BrewSession."
        self.assertEqual(self.session.abv, 6.04)

    def test_string(self):
        self.assertEqual(str(self.session), 'Saison - Batch #1')

class RecipeViewTest(TestCase):
    def setUp(self):
        demoUser = User.objects.create_user(username='demoUser', password='demoUser123', email='demoUser@yeastmode.com')
        self.recipe = Recipe.objects.create(name='Saison', brew_type='beer', target_gravity='1.060', target_final_gravity='1.012', style='Saison', description='This is a mild saison.', owner=demoUser) 
        self.demoUser2 = User.objects.create_user(username='demoUser2', password='demoUser123', email='demoUser2@yeastmode.com')

    def test_authentication(self):
        response = self.client.get('/dashboard/')
        self.assertRedirects(response, '/login/?next=/dashboard/', status_code=302, target_status_code=200)

    def test_data_isolation(self):
        logged_in = self.client.login(username='demoUser2', password='demoUser123')
        self.assertTrue(logged_in)

        response = self.client.get(f'/recipe/{self.recipe.pk}/')
        self.assertEqual(response.status_code, 404)

class IngredientSeedTest(TestCase):
    """The 0006_seed_ingredients migration runs when the test DB is built."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0006_seed_ingredients')
        self.tables = [
            (Grain, self.migration.GRAINS),
            (Hop, self.migration.HOPS),
            (Yeast, self.migration.YEASTS),
            (Adjunct, self.migration.ADJUNCTS),
        ]

    def test_seed_populates_all_tables(self):
        for model, items in self.tables:
            with self.subTest(model=model.__name__):
                names = set(model.objects.values_list('name', flat=True))
                self.assertTrue(items)
                self.assertTrue({name for name, _ in items} <= names)

    def test_includes_mead_and_cider_ingredients(self):
        self.assertTrue(Yeast.objects.filter(name='Lalvin EC-1118').exists())
        self.assertTrue(Adjunct.objects.filter(name='Honey').exists())
        self.assertTrue(Adjunct.objects.filter(name='Apple Juice').exists())

    def test_seed_is_idempotent(self):
        before = [model.objects.count() for model, _ in self.tables]
        self.migration.seed_ingredients(django_apps, None)
        after = [model.objects.count() for model, _ in self.tables]
        self.assertEqual(before, after)

    def test_seed_keeps_existing_descriptions(self):
        Hop.objects.filter(name='Cascade').update(description='My notes')
        self.migration.seed_ingredients(django_apps, None)
        self.assertEqual(Hop.objects.get(name='Cascade').description, 'My notes')

    def test_ingredient_names_are_unique(self):
        for model, items in self.tables:
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(name=items[0][0])

    def test_ingredients_ordered_by_name(self):
        names = list(Hop.objects.values_list('name', flat=True))
        self.assertEqual(names, sorted(names))


class IngredientPropertiesTest(TestCase):
    """The brewing property fields and the 0010 data migration that fills them."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0010_seed_ingredient_properties')

    def test_properties_are_optional(self):
        for model in (Hop, Grain, Yeast, Adjunct):
            with self.subTest(model=model.__name__):
                ingredient = model(name='My custom ingredient')
                ingredient.full_clean()
                ingredient.save()

    def test_seed_fills_typical_values(self):
        cascade = Hop.objects.get(name='Cascade')
        self.assertEqual((cascade.alpha_acid_min, cascade.alpha_acid_max), (Decimal('4.5'), Decimal('7.0')))
        self.assertEqual(cascade.purpose, Hop.AROMA)
        two_row = Grain.objects.get(name='2-Row Pale Malt')
        self.assertEqual(two_row.potential_gravity, Decimal('1.037'))
        self.assertEqual(two_row.grain_type, Grain.BASE)
        us05 = Yeast.objects.get(name='SafAle US-05')
        self.assertEqual(us05.form, Yeast.DRY)
        self.assertEqual(us05.attenuation_min, Decimal('78'))
        self.assertIs(Adjunct.objects.get(name='Lactose').fermentable, False)
        self.assertIs(Adjunct.objects.get(name='Honey').fermentable, True)

    def test_seed_covers_every_seeded_ingredient(self):
        seed = importlib.import_module('brews.migrations.0006_seed_ingredients')
        for seeded, values in [
            (seed.HOPS, self.migration.HOPS), (seed.GRAINS, self.migration.GRAINS),
            (seed.YEASTS, self.migration.YEASTS), (seed.ADJUNCTS, self.migration.ADJUNCTS),
        ]:
            self.assertEqual({name for name, _ in seeded}, set(values))

    def test_seed_keeps_existing_values(self):
        Hop.objects.filter(name='Cascade').update(alpha_acid_min=Decimal('5.8'), origin='')
        self.migration.fill_properties(django_apps, None)
        cascade = Hop.objects.get(name='Cascade')
        self.assertEqual(cascade.alpha_acid_min, Decimal('5.8'))
        self.assertEqual(cascade.origin, 'United States')

    def test_seed_keeps_user_set_false(self):
        Adjunct.objects.filter(name='Honey').update(fermentable=False)
        self.migration.fill_properties(django_apps, None)
        self.assertIs(Adjunct.objects.get(name='Honey').fermentable, False)

    def test_seed_ignores_unknown_ingredients(self):
        Hop.objects.create(name='Homegrown')
        self.migration.fill_properties(django_apps, None)
        self.assertIsNone(Hop.objects.get(name='Homegrown').alpha_acid_min)

    def test_percent_out_of_range_is_invalid(self):
        with self.assertRaises(ValidationError):
            Hop(name='Bad', alpha_acid_max=Decimal('101')).full_clean()


class SeedCommonYeastsTest(TestCase):
    """The 0015 data migration that seeds common yeast strains."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0015_seed_common_yeasts')

    def test_existing_yeast_keeps_edits_and_corrects_old_seed(self):
        # 0010 seeded S-04 as 72-78 %, 59-68 °F; the spec sheet says 74-82 %, 64-79 °F.
        Yeast.objects.filter(name='SafAle S-04').update(
            attenuation_min=Decimal('70'), temp_min=None, temp_max=68, description='My notes')
        self.migration.seed_yeasts(django_apps, None)
        s04 = Yeast.objects.get(name='SafAle S-04')
        self.assertEqual(s04.attenuation_min, Decimal('70'))
        self.assertEqual((s04.temp_min, s04.temp_max), (64, 79))
        self.assertEqual(s04.description, 'My notes')

    def test_hand_made_yeast_with_new_name_keeps_its_values(self):
        Yeast.objects.filter(name='Imperial A01 House').update(
            description='Mine', temp_min=61, flocculation='')
        self.migration.seed_yeasts(django_apps, None)
        house = Yeast.objects.get(name='Imperial A01 House')
        self.assertEqual((house.description, house.temp_min), ('Mine', 61))
        self.assertEqual(house.flocculation, Yeast.HIGH)

    def test_missing_yeast_is_created(self):
        Yeast.objects.filter(name='Imperial L17 Harvest').delete()
        self.migration.seed_yeasts(django_apps, None)
        harvest = Yeast.objects.get(name='Imperial L17 Harvest')
        self.assertEqual((harvest.temp_min, harvest.form), (50, Yeast.LIQUID))
        self.assertEqual(harvest.description, 'Malty German lager strain.')


class RecipeIngredientAmountTest(TestCase):
    def setUp(self):
        owner = User.objects.create_user(username='brewer', password='brewer123')
        self.recipe = Recipe.objects.create(name='Pale Ale', owner=owner)
        self.cascade = Hop.objects.get(name='Cascade')
        self.two_row = Grain.objects.get(name='2-Row Pale Malt')
        self.honey = Adjunct.objects.get(name='Honey')

    def test_hop_addition(self):
        bittering = RecipeHop.objects.create(recipe=self.recipe, hop=self.cascade, amount=Decimal('1.00'), time=60)
        dry_hop = RecipeHop.objects.create(recipe=self.recipe, hop=self.cascade, amount=Decimal('2.5'), use=RecipeHop.DRY_HOP, time=3)
        flameout = RecipeHop.objects.create(recipe=self.recipe, hop=self.cascade, amount=Decimal('1'), use=RecipeHop.WHIRLPOOL)
        self.assertEqual(str(bittering), '1 oz Cascade (Boil, 60 min)')
        self.assertEqual(str(dry_hop), '2.5 oz Cascade (Dry hop, 3 days)')
        self.assertEqual(str(flameout), '1 oz Cascade (Whirlpool)')
        # The same hop can be added more than once, in the order entered.
        self.assertEqual(list(self.recipe.hop_additions.all()), [bittering, dry_hop, flameout])

    def test_grain_bill(self):
        grain = RecipeGrain.objects.create(recipe=self.recipe, grain=self.two_row, amount=Decimal('10'))
        self.assertEqual(str(grain), '10 lb 2-Row Pale Malt')
        self.assertEqual(list(self.recipe.grain_bill.all()), [grain])

    def test_adjunct_addition(self):
        adjunct = RecipeAdjunct.objects.create(recipe=self.recipe, adjunct=self.honey, amount=Decimal('3'), added_when=RecipeAdjunct.SECONDARY)
        self.assertEqual(str(adjunct), '3 lb Honey (Secondary)')
        self.assertEqual(list(self.recipe.adjunct_additions.all()), [adjunct])

    def test_yeast_and_amount(self):
        self.recipe.yeast = Yeast.objects.get(name='SafAle US-05')
        self.recipe.yeast_amount = Decimal('2')
        self.recipe.full_clean()
        self.recipe.save()
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.yeast.name, 'SafAle US-05')
        self.assertEqual(self.recipe.yeast_amount, Decimal('2'))

    def test_amounts_must_be_positive(self):
        for line in (
            RecipeHop(recipe=self.recipe, hop=self.cascade, amount=Decimal('0')),
            RecipeGrain(recipe=self.recipe, grain=self.two_row, amount=Decimal('-1')),
            RecipeAdjunct(recipe=self.recipe, adjunct=self.honey, amount=Decimal('0')),
        ):
            with self.subTest(line=type(line).__name__):
                with self.assertRaises(ValidationError):
                    line.full_clean()
        self.recipe.yeast_amount = Decimal('0')
        with self.assertRaises(ValidationError):
            self.recipe.full_clean()

    def test_ingredient_in_use_cannot_be_deleted(self):
        RecipeHop.objects.create(recipe=self.recipe, hop=self.cascade, amount=Decimal('1'))
        RecipeGrain.objects.create(recipe=self.recipe, grain=self.two_row, amount=Decimal('10'))
        RecipeAdjunct.objects.create(recipe=self.recipe, adjunct=self.honey, amount=Decimal('1'))
        for ingredient in (self.cascade, self.two_row, self.honey):
            with self.subTest(ingredient=str(ingredient)):
                with self.assertRaises(ProtectedError):
                    ingredient.delete()

    def test_deleting_recipe_removes_its_line_items(self):
        RecipeHop.objects.create(recipe=self.recipe, hop=self.cascade, amount=Decimal('1'))
        RecipeGrain.objects.create(recipe=self.recipe, grain=self.two_row, amount=Decimal('10'))
        RecipeAdjunct.objects.create(recipe=self.recipe, adjunct=self.honey, amount=Decimal('1'))
        self.recipe.delete()
        self.assertEqual(RecipeHop.objects.count(), 0)
        self.assertEqual(RecipeGrain.objects.count(), 0)
        self.assertEqual(RecipeAdjunct.objects.count(), 0)
        self.assertTrue(Hop.objects.filter(pk=self.cascade.pk).exists())

    def test_admin_recipe_page_shows_ingredient_inlines(self):
        admin_user = User.objects.create_superuser(username='admin', password='admin123')
        self.client.force_login(admin_user)
        response = self.client.get(f'/admin/brews/recipe/{self.recipe.pk}/change/')
        self.assertEqual(response.status_code, 200)
        for prefix in ('grain_bill', 'hop_additions', 'adjunct_additions', 'yeast_amount'):
            self.assertContains(response, prefix)


class RecipeFormPostMixin:
    """Builds POST data for the recipe form and its three ingredient formsets."""

    def post_data(self, hops=(), initial=0, grains=(), adjuncts=(), grain_initial=0, adjunct_initial=0, **recipe_fields):
        data = {
            'name': 'Pale Ale', 'brew_type': 'beer', 'style': '', 'target_gravity': '',
            'target_final_gravity': '', 'batch_size': '', 'batch_unit': 'gal', 'efficiency': '72',
            'description': '', 'notes': '',
        }
        data.update(recipe_fields)
        for prefix, rows, initial_forms in (
            ('hops', hops, initial),
            ('grains', grains, grain_initial),
            ('adjuncts', adjuncts, adjunct_initial),
        ):
            data.update({
                f'{prefix}-TOTAL_FORMS': str(len(rows)), f'{prefix}-INITIAL_FORMS': str(initial_forms),
                f'{prefix}-MIN_NUM_FORMS': '0', f'{prefix}-MAX_NUM_FORMS': '1000',
            })
            for i, row in enumerate(rows):
                for key, value in row.items():
                    data[f'{prefix}-{i}-{key}'] = value
        return data


class GravityValidationTest(RecipeFormPostMixin, TestCase):
    """Gravities must be 0.990-1.200, and FG can't be higher than OG."""

    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)

    def recipe_with(self, og=None, fg=None):
        return Recipe(name='Test', owner=self.owner, target_gravity=og, target_final_gravity=fg)

    def session_with(self, og=None, fg=None):
        return BrewSession(recipe=self.recipe, brew_date=date(2026, 11, 1),
                           original_gravity=og, final_gravity=fg)

    def test_out_of_range_gravity_is_rejected(self):
        for build in (self.recipe_with, self.session_with):
            for value in ('60', '0.5', '0.989', '1.201'):
                for field, kwargs in (('og', {'og': Decimal(value)}), ('fg', {'fg': Decimal(value)})):
                    with self.subTest(build=build.__name__, value=value, field=field):
                        with self.assertRaises(ValidationError):
                            build(**kwargs).full_clean()

    def test_range_limits_are_allowed(self):
        for build in (self.recipe_with, self.session_with):
            with self.subTest(build=build.__name__):
                build(og=Decimal('1.200'), fg=Decimal('0.990')).full_clean()

    def test_fg_higher_than_og_is_rejected_on_fg(self):
        for build, fg_field in ((self.recipe_with, 'target_final_gravity'), (self.session_with, 'final_gravity')):
            with self.subTest(build=build.__name__):
                with self.assertRaises(ValidationError) as raised:
                    build(og=Decimal('1.010'), fg=Decimal('1.060')).full_clean()
                self.assertIn(fg_field, raised.exception.message_dict)

    def test_equal_or_partial_gravities_are_allowed(self):
        for build in (self.recipe_with, self.session_with):
            for kwargs in ({'og': Decimal('1.050'), 'fg': Decimal('1.050')},
                           {'og': Decimal('1.050')}, {'fg': Decimal('1.010')}, {}):
                with self.subTest(build=build.__name__, **{k: str(v) for k, v in kwargs.items()}):
                    build(**kwargs).full_clean()

    def test_recipe_form_rejects_fg_above_og(self):
        response = self.client.post('/recipe/new/', self.post_data(
            name='Backwards', target_gravity='1.010', target_final_gravity='1.060'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('target_final_gravity'))
        self.assertFalse(Recipe.objects.filter(name='Backwards').exists())

    def test_session_form_rejects_fg_above_og(self):
        response = self.client.post(f'/recipe/{self.recipe.pk}/session/new/', {
            'batch_number': '1', 'status': 'fermenting', 'brew_date': '2026-11-01',
            'original_gravity': '1.010', 'final_gravity': '1.060', 'notes': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('final_gravity'))
        self.assertFalse(BrewSession.objects.filter(recipe=self.recipe).exists())


class RecipeHopFormViewTest(RecipeFormPostMixin, TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.cascade = Hop.objects.get(name='Cascade')
        self.citra = Hop.objects.get(name='Citra')

    def test_form_pages_render_hop_formset(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        for url in ('/recipe/new/', f'/recipe/{recipe.pk}/edit/'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'name="hops-TOTAL_FORMS"')
                self.assertContains(response, 'data-formset-empty')
                self.assertContains(response, 'Cascade')

    def test_session_form_has_no_hop_section(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        response = self.client.get(f'/recipe/{recipe.pk}/session/new/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'hops-TOTAL_FORMS')

    def test_create_recipe_with_hops(self):
        response = self.client.post('/recipe/new/', self.post_data([
            {'hop': self.cascade.pk, 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '60'},
            {'hop': self.citra.pk, 'amount': '2', 'unit': 'oz', 'use': 'dry_hop', 'time': '3'},
        ]))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(recipe.owner, self.owner)
        self.assertEqual(
            [str(h) for h in recipe.hop_additions.all()],
            ['1 oz Cascade (Boil, 60 min)', '2 oz Citra (Dry hop, 3 days)'],
        )

    def test_blank_extra_row_is_ignored(self):
        response = self.client.post('/recipe/new/', self.post_data([
            {'hop': '', 'amount': '', 'unit': 'oz', 'use': 'boil', 'time': ''},
        ]))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(recipe.hop_additions.count(), 0)

    def test_invalid_hop_row_saves_nothing(self):
        response = self.client.post('/recipe/new/', self.post_data([
            {'hop': self.cascade.pk, 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '60'},
            {'hop': self.citra.pk, 'amount': '0', 'unit': 'oz', 'use': 'boil', 'time': ''},
        ]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Amount: Ensure this value is greater than or equal to 0.01.')
        self.assertFalse(Recipe.objects.exists())
        self.assertFalse(RecipeHop.objects.exists())

    def test_edit_updates_adds_and_removes_hops(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        keep = RecipeHop.objects.create(recipe=recipe, hop=self.cascade, amount=Decimal('1'), time=60)
        remove = RecipeHop.objects.create(recipe=recipe, hop=self.citra, amount=Decimal('1'), time=10)
        response = self.client.post(f'/recipe/{recipe.pk}/edit/', self.post_data([
            {'id': keep.pk, 'hop': self.cascade.pk, 'amount': '1.5', 'unit': 'oz', 'use': 'boil', 'time': '45'},
            {'id': remove.pk, 'hop': self.citra.pk, 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '10', 'DELETE': 'on'},
            {'hop': self.citra.pk, 'amount': '28', 'unit': 'g', 'use': 'whirlpool', 'time': ''},
        ], initial=2))
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(
            [str(h) for h in recipe.hop_additions.all()],
            ['1.5 oz Cascade (Boil, 45 min)', '28 g Citra (Whirlpool)'],
        )

    def test_cannot_edit_another_recipes_hop_row(self):
        other_owner = User.objects.create_user(username='other', password='other123')
        other_recipe = Recipe.objects.create(name='Theirs', owner=other_owner)
        their_hop = RecipeHop.objects.create(recipe=other_recipe, hop=self.cascade, amount=Decimal('1'))
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        response = self.client.post(f'/recipe/{recipe.pk}/edit/', self.post_data([
            {'id': their_hop.pk, 'hop': self.citra.pk, 'amount': '5', 'unit': 'oz', 'use': 'boil', 'time': ''},
        ], initial=1))
        # Django ignores rows whose id isn't part of this recipe.
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(recipe.hop_additions.count(), 0)
        their_hop.refresh_from_db()
        self.assertEqual(their_hop.recipe, other_recipe)
        self.assertEqual(their_hop.hop, self.cascade)
        self.assertEqual(their_hop.amount, Decimal('1'))


class RecipeGrainAdjunctFormViewTest(RecipeFormPostMixin, TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.two_row = Grain.objects.get(name='2-Row Pale Malt')
        self.crystal = Grain.objects.get(name='Crystal 40L')
        self.honey = Adjunct.objects.get(name='Honey')
        self.orange_peel = Adjunct.objects.get(name='Orange Peel')
        self.cascade = Hop.objects.get(name='Cascade')

    def test_form_renders_all_sections_in_brewing_order(self):
        response = self.client.get('/recipe/new/')
        html = response.content.decode()
        for prefix in ('grains', 'hops', 'adjuncts'):
            self.assertIn(f'name="{prefix}-TOTAL_FORMS"', html)
        self.assertLess(html.index('data-formset="grains"'), html.index('data-formset="hops"'))
        self.assertLess(html.index('data-formset="hops"'), html.index('data-formset="adjuncts"'))
        self.assertContains(response, 'Add grain')
        self.assertContains(response, 'Add adjunct')

    def test_create_recipe_with_all_ingredient_types(self):
        response = self.client.post('/recipe/new/', self.post_data(
            grains=[
                {'grain': self.two_row.pk, 'amount': '10', 'unit': 'lb'},
                {'grain': self.crystal.pk, 'amount': '8', 'unit': 'oz'},
            ],
            hops=[{'hop': self.cascade.pk, 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '60'}],
            adjuncts=[{'adjunct': self.honey.pk, 'amount': '2', 'unit': 'lb', 'added_when': 'secondary'}],
        ))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual([str(g) for g in recipe.grain_bill.all()], ['10 lb 2-Row Pale Malt', '8 oz Crystal 40L'])
        self.assertEqual([str(h) for h in recipe.hop_additions.all()], ['1 oz Cascade (Boil, 60 min)'])
        self.assertEqual([str(a) for a in recipe.adjunct_additions.all()], ['2 lb Honey (Secondary)'])

    def test_blank_extra_rows_are_ignored(self):
        response = self.client.post('/recipe/new/', self.post_data(
            grains=[{'grain': '', 'amount': '', 'unit': 'lb'}],
            adjuncts=[{'adjunct': '', 'amount': '', 'unit': 'lb', 'added_when': 'boil'}],
        ))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(recipe.grain_bill.count(), 0)
        self.assertEqual(recipe.adjunct_additions.count(), 0)

    def test_invalid_row_in_any_section_saves_nothing(self):
        response = self.client.post('/recipe/new/', self.post_data(
            grains=[{'grain': self.two_row.pk, 'amount': '10', 'unit': 'lb'}],
            hops=[{'hop': self.cascade.pk, 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '60'}],
            adjuncts=[{'adjunct': self.honey.pk, 'amount': '', 'unit': 'lb', 'added_when': 'boil'}],
        ))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Amount: This field is required.')
        self.assertFalse(Recipe.objects.exists())
        self.assertFalse(RecipeGrain.objects.exists())
        self.assertFalse(RecipeHop.objects.exists())

    def test_errors_show_in_every_invalid_section(self):
        response = self.client.post('/recipe/new/', self.post_data(
            grains=[{'grain': self.two_row.pk, 'amount': '0', 'unit': 'lb'}],
            adjuncts=[{'adjunct': self.honey.pk, 'amount': '', 'unit': 'lb', 'added_when': 'boil'}],
        ))
        self.assertContains(response, 'Amount: Ensure this value is greater than or equal to 0.01.')
        self.assertContains(response, 'Amount: This field is required.')

    def test_edit_updates_adds_and_removes_grains_and_adjuncts(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        grain = RecipeGrain.objects.create(recipe=recipe, grain=self.two_row, amount=Decimal('10'))
        adjunct = RecipeAdjunct.objects.create(recipe=recipe, adjunct=self.honey, amount=Decimal('1'))
        response = self.client.post(f'/recipe/{recipe.pk}/edit/', self.post_data(
            grains=[
                {'id': grain.pk, 'grain': self.two_row.pk, 'amount': '11', 'unit': 'lb'},
                {'grain': self.crystal.pk, 'amount': '1', 'unit': 'lb'},
            ],
            grain_initial=1,
            adjuncts=[
                {'id': adjunct.pk, 'adjunct': self.honey.pk, 'amount': '1', 'unit': 'lb', 'added_when': 'boil', 'DELETE': 'on'},
                {'adjunct': self.orange_peel.pk, 'amount': '1', 'unit': 'oz', 'added_when': 'boil'},
            ],
            adjunct_initial=1,
        ))
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual([str(g) for g in recipe.grain_bill.all()], ['11 lb 2-Row Pale Malt', '1 lb Crystal 40L'])
        self.assertEqual([str(a) for a in recipe.adjunct_additions.all()], ['1 oz Orange Peel (Boil)'])


class RecipeYeastFormViewTest(RecipeFormPostMixin, TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.us05 = Yeast.objects.get(name='SafAle US-05')

    def test_yeast_section_comes_after_ingredients(self):
        response = self.client.get('/recipe/new/')
        html = response.content.decode()
        self.assertContains(response, 'No yeast chosen yet')
        self.assertContains(response, 'Lalvin EC-1118')
        self.assertLess(html.index('data-formset="adjuncts"'), html.index('name="yeast"'))
        self.assertLess(html.index('name="notes"'), html.index('name="yeast"'))

    def test_session_form_has_no_yeast_section(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        response = self.client.get(f'/recipe/{recipe.pk}/session/new/')
        self.assertNotContains(response, 'name="yeast"')
        self.assertContains(response, 'name="batch_number"')

    def test_create_recipe_with_yeast(self):
        response = self.client.post('/recipe/new/', self.post_data(yeast=self.us05.pk, yeast_amount='2'))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertEqual(recipe.yeast, self.us05)
        self.assertEqual(recipe.yeast_amount, Decimal('2'))

    def test_yeast_is_optional(self):
        response = self.client.post('/recipe/new/', self.post_data(yeast='', yeast_amount=''))
        recipe = Recipe.objects.get(name='Pale Ale')
        self.assertRedirects(response, f'/recipe/{recipe.pk}/')
        self.assertIsNone(recipe.yeast)

    def test_amount_without_yeast_is_rejected(self):
        response = self.client.post('/recipe/new/', self.post_data(yeast='', yeast_amount='1'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Yeast: Choose a yeast for this amount.')
        self.assertFalse(Recipe.objects.exists())

    def test_edit_changes_and_clears_yeast(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner, yeast=self.us05, yeast_amount=Decimal('1'))
        response = self.client.get(f'/recipe/{recipe.pk}/edit/')
        self.assertContains(response, f'<option value="{self.us05.pk}" selected>SafAle US-05</option>', html=True)

        ec1118 = Yeast.objects.get(name='Lalvin EC-1118')
        self.client.post(f'/recipe/{recipe.pk}/edit/', self.post_data(yeast=ec1118.pk, yeast_amount='1.5'))
        recipe.refresh_from_db()
        self.assertEqual((recipe.yeast, recipe.yeast_amount), (ec1118, Decimal('1.5')))

        self.client.post(f'/recipe/{recipe.pk}/edit/', self.post_data(yeast='', yeast_amount=''))
        recipe.refresh_from_db()
        self.assertEqual((recipe.yeast, recipe.yeast_amount), (None, None))


class RecipeDetailIngredientsTest(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.recipe = Recipe.objects.create(name='Pale Ale', owner=self.owner)
        self.url = f'/recipe/{self.recipe.pk}/'

    def add_ingredients(self, count):
        hops = list(Hop.objects.all()[:count])
        grains = list(Grain.objects.all()[:count])
        adjuncts = list(Adjunct.objects.all()[:count])
        for hop, grain, adjunct in zip(hops, grains, adjuncts):
            RecipeHop.objects.create(recipe=self.recipe, hop=hop, amount=Decimal('1'), time=30)
            RecipeGrain.objects.create(recipe=self.recipe, grain=grain, amount=Decimal('5'))
            RecipeAdjunct.objects.create(recipe=self.recipe, adjunct=adjunct, amount=Decimal('1'))

    def test_shows_all_ingredients(self):
        RecipeGrain.objects.create(recipe=self.recipe, grain=Grain.objects.get(name='2-Row Pale Malt'), amount=Decimal('10'))
        RecipeHop.objects.create(recipe=self.recipe, hop=Hop.objects.get(name='Cascade'), amount=Decimal('1.5'), time=60)
        RecipeAdjunct.objects.create(recipe=self.recipe, adjunct=Adjunct.objects.get(name='Honey'), amount=Decimal('2'), added_when=RecipeAdjunct.SECONDARY)
        self.recipe.yeast = Yeast.objects.get(name='SafAle US-05')
        self.recipe.yeast_amount = Decimal('1')
        self.recipe.save()

        response = self.client.get(self.url)
        self.assertContains(response, '<span class="qty">10 lb</span><span class="name">2-Row Pale Malt</span>', html=True)
        cascade = Hop.objects.get(name='Cascade')
        self.assertContains(response, f'<span class="qty">1.5 oz</span><span class="name"><a href="/hops/{cascade.pk}/">Cascade</a></span><span class="meta">Boil, 60 min</span>', html=True)
        self.assertContains(response, '<span class="qty">2 lb</span><span class="name">Honey</span><span class="meta">Secondary</span>', html=True)
        self.assertContains(response, '<span class="qty">1 pack</span><span class="name">SafAle US-05</span>', html=True)
        self.assertNotContains(response, 'added yet')
        self.assertNotContains(response, 'No yeast chosen yet.')

    def test_empty_sections_show_placeholders(self):
        response = self.client.get(self.url)
        for text in ('No grains added yet.', 'No hops added yet.', 'No adjuncts added yet.', 'No yeast chosen yet.'):
            self.assertContains(response, text)

    def test_hop_schedule_order(self):
        cascade = Hop.objects.get(name='Cascade')
        for use, time in ((RecipeHop.DRY_HOP, 3), (RecipeHop.BOIL, 15), (RecipeHop.WHIRLPOOL, None), (RecipeHop.BOIL, 60), (RecipeHop.BOIL, None)):
            RecipeHop.objects.create(recipe=self.recipe, hop=cascade, amount=Decimal('1'), use=use, time=time)
        response = self.client.get(self.url)
        self.assertEqual(
            [hop.schedule for hop in response.context['hop_schedule']],
            ['Boil, 60 min', 'Boil, 15 min', 'Boil', 'Whirlpool', 'Dry hop, 3 days'],
        )

    def test_quantity_formatting(self):
        vanilla = RecipeAdjunct(recipe=self.recipe, adjunct=Adjunct.objects.get(name='Vanilla Bean'), amount=Decimal('2.00'), unit='each')
        juice = RecipeAdjunct(recipe=self.recipe, adjunct=Adjunct.objects.get(name='Apple Juice'), amount=Decimal('5'), unit='l')
        self.assertEqual(vanilla.quantity, '2')
        self.assertEqual(juice.quantity, '5 L')
        self.recipe.yeast_amount = Decimal('1.50')
        self.assertEqual(self.recipe.yeast_quantity, '1.5 packs')
        self.recipe.yeast_amount = None
        self.assertEqual(self.recipe.yeast_quantity, '')

    def test_yeast_without_amount(self):
        self.recipe.yeast = Yeast.objects.get(name='Lalvin 71B')
        self.recipe.save()
        response = self.client.get(self.url)
        self.assertContains(response, '<span class="qty">—</span><span class="name">Lalvin 71B</span>', html=True)

    def test_batches_listed_in_number_order(self):
        for n in (2, 10, 1, 3):
            BrewSession.objects.create(recipe=self.recipe, batch_number=n, brew_date=date(2026, 1, 1))
        first = BrewSession.objects.get(recipe=self.recipe, batch_number=1)
        first.notes = 'edited'
        first.save()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.url)
        html = response.content.decode()
        positions = [html.index(f'Batch #{n}<') for n in (1, 2, 3, 10)]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(sum('FROM "brews_brewsession"' in q['sql'] for q in queries), 1)

    def test_query_count_does_not_grow_with_ingredients(self):
        self.add_ingredients(1)
        with CaptureQueriesContext(connection) as one_each:
            self.client.get(self.url)
        self.add_ingredients(3)
        with CaptureQueriesContext(connection) as four_each:
            self.client.get(self.url)
        self.assertEqual(len(one_each), len(four_each))


class HopSubstitutesTest(TestCase):
    """Hop substitutes, the hop page, and substitutes on the recipe page."""

    def setUp(self):
        self.owner = User.objects.create_user(username='brewer', password='brewer123')
        self.client.force_login(self.owner)
        self.citra = Hop.objects.get(name='Citra')
        self.galaxy = Hop.objects.get(name='Galaxy')
        self.mosaic = Hop.objects.get(name='Mosaic')
        self.citra.substitutes.add(self.galaxy, self.mosaic)

    def test_substitutes_work_both_ways(self):
        self.assertIn(self.citra, self.galaxy.substitutes.all())
        self.assertNotIn(Hop.objects.get(name='Saaz'), self.citra.substitutes.all())

    def test_admin_edits_substitutes(self):
        from brews.admin import HopAdmin
        self.assertIn('substitutes', HopAdmin.filter_horizontal)

    def test_hop_page_shows_details_and_substitutes(self):
        response = self.client.get(reverse('hop_detail', args=[self.citra.pk]))
        self.assertContains(response, '<h1>Citra</h1>', html=True)
        self.assertContains(response, 'United States')
        self.assertContains(response, '11–13%')
        self.assertContains(response, f'<a href="/hops/{self.galaxy.pk}/">Galaxy</a>', html=True)
        self.assertContains(response, 'Australia')
        self.assertNotContains(response, 'No substitutes listed.')

    def test_hop_page_without_substitutes(self):
        response = self.client.get(reverse('hop_detail', args=[Hop.objects.create(name='Homegrown').pk]))
        self.assertContains(response, 'No substitutes listed.')

    def test_unknown_hop_is_404(self):
        self.assertEqual(self.client.get('/hops/999999/').status_code, 404)

    def test_recipe_page_links_hops_and_substitutes(self):
        recipe = Recipe.objects.create(name='IPA', owner=self.owner)
        RecipeHop.objects.create(recipe=recipe, hop=self.citra, amount=Decimal('1'))
        RecipeHop.objects.create(recipe=recipe, hop=Hop.objects.create(name='Homegrown'), amount=Decimal('1'))
        response = self.client.get(f'/recipe/{recipe.pk}/')
        self.assertContains(response, f'<a href="/hops/{self.citra.pk}/">Citra</a>', html=True)
        self.assertContains(response, 'Substitutes:', count=1)
        self.assertContains(response, f'<a href="/hops/{self.galaxy.pk}/">Galaxy</a>', html=True)

    def test_recipe_page_query_count_does_not_grow_with_substitutes(self):
        recipe = Recipe.objects.create(name='IPA', owner=self.owner)
        RecipeHop.objects.create(recipe=recipe, hop=self.citra, amount=Decimal('1'))
        with CaptureQueriesContext(connection) as one:
            self.client.get(f'/recipe/{recipe.pk}/')
        RecipeHop.objects.create(recipe=recipe, hop=self.galaxy, amount=Decimal('1'))
        RecipeHop.objects.create(recipe=recipe, hop=self.mosaic, amount=Decimal('1'))
        with CaptureQueriesContext(connection) as three:
            self.client.get(f'/recipe/{recipe.pk}/')
        self.assertEqual(len(one), len(three))


class SeedHopsAndSubstitutesTest(TestCase):
    """The 0017 data migration that seeds more hops and substitute pairs."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0017_seed_hops_and_substitutes')

    def test_hand_made_hop_with_new_name_keeps_its_values(self):
        Hop.objects.filter(name='Ella').update(origin='Tasmania', description='', alpha_acid_min=None)
        self.migration.seed_hops(django_apps, None)
        self.assertEqual(Hop.objects.filter(name='Ella').count(), 1)
        ella = Hop.objects.get(name='Ella')
        self.assertEqual(ella.origin, 'Tasmania')
        self.assertEqual(ella.alpha_acid_min, Decimal('15.5'))
        self.assertEqual(ella.description, 'Floral when used early, tropical when dry hopped.')

    def test_user_links_survive_and_missing_hops_are_skipped(self):
        cascade, saaz = Hop.objects.get(name='Cascade'), Hop.objects.get(name='Saaz')
        cascade.substitutes.add(saaz)
        # Fuggle is in three pairs; the migration doesn't recreate old seeded hops.
        Hop.objects.filter(name='Fuggle').delete()
        self.migration.seed_hops(django_apps, None)
        self.assertIn(saaz, cascade.substitutes.all())
        self.assertIn(Hop.objects.get(name='Amarillo'), cascade.substitutes.all())
        self.assertFalse(Hop.objects.filter(name='Fuggle').exists())

    def test_rerun_changes_nothing(self):
        def snapshot():
            return (
                list(Hop.objects.order_by('pk').values_list('pk', 'name', 'alpha_acid_min', 'alpha_acid_max', 'origin', 'purpose', 'description')),
                sorted(Hop.substitutes.through.objects.values_list('from_hop', 'to_hop')),
            )
        before = snapshot()
        self.migration.seed_hops(django_apps, None)
        self.assertEqual(snapshot(), before)


class SeedCommonGrainsTest(TestCase):
    """The 0018 data migration that seeds common grains."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0018_seed_common_grains')

    def test_hand_made_grain_with_new_name_keeps_its_values(self):
        Grain.objects.filter(name='Honey Malt').update(color_lovibond=Decimal('25'), potential_gravity=None, description='')
        self.migration.seed_grains(django_apps, None)
        self.assertEqual(Grain.objects.filter(name='Honey Malt').count(), 1)
        honey = Grain.objects.get(name='Honey Malt')
        self.assertEqual(honey.color_lovibond, Decimal('25'))
        self.assertEqual(honey.potential_gravity, Decimal('1.037'))
        self.assertEqual(honey.description, 'Intensely sweet, honey-like malt.')

    def test_rerun_changes_nothing(self):
        def snapshot():
            return list(Grain.objects.order_by('pk').values_list(
                'pk', 'name', 'color_lovibond', 'potential_gravity', 'grain_type', 'description'))
        before = snapshot()
        self.migration.seed_grains(django_apps, None)
        self.assertEqual(snapshot(), before)

    def test_rice_hulls_and_acidulated_malt_keep_an_og_estimate(self):
        from brews.calculations import recipe_estimates # type: ignore
        owner = User.objects.create_user(username='brewer', password='brewer123')

        def og(*extra):
            recipe = Recipe.objects.create(name='Pils', owner=owner, batch_size=Decimal('5'), batch_unit='gal', efficiency=Decimal('75'))
            for name in ('2-Row Pale Malt',) + extra:
                RecipeGrain.objects.create(recipe=recipe, grain=Grain.objects.get(name=name), amount=Decimal('10' if name == '2-Row Pale Malt' else '1'))
            return recipe_estimates(recipe)['og']

        base = og()
        self.assertIsNotNone(base)
        self.assertEqual(og('Rice Hulls'), base)  # no extract, so no change
        self.assertGreater(og('Acidulated Malt'), base)


class SeedCometEclipseVerdantTest(TestCase):
    """The 0019 data migration that adds Comet, Eclipse and LalBrew Verdant IPA."""

    def setUp(self):
        self.migration = importlib.import_module('brews.migrations.0019_seed_comet_eclipse_verdant')

    def test_hand_made_entries_keep_their_values(self):
        Hop.objects.filter(name='Comet').update(origin='Yakima', alpha_acid_min=None, description='')
        Yeast.objects.filter(name='LalBrew Verdant IPA').update(temp_max=70, flocculation='')
        self.migration.seed(django_apps, None)
        self.assertEqual(Hop.objects.filter(name='Comet').count(), 1)
        comet = Hop.objects.get(name='Comet')
        self.assertEqual((comet.origin, comet.alpha_acid_min), ('Yakima', Decimal('8')))
        self.assertEqual(comet.description, 'Wild, grassy American hop with citrus and tropical notes.')
        verdant = Yeast.objects.get(name='LalBrew Verdant IPA')
        self.assertEqual((verdant.temp_max, verdant.flocculation), (70, Yeast.MEDIUM))

    def test_user_links_survive_and_missing_hops_are_skipped(self):
        eclipse, citra = Hop.objects.get(name='Eclipse'), Hop.objects.get(name='Citra')
        eclipse.substitutes.add(citra)
        Hop.objects.filter(name='Vic Secret').delete()
        self.migration.seed(django_apps, None)
        self.assertEqual(set(eclipse.substitutes.values_list('name', flat=True)), {'Citra', 'Galaxy'})

    def test_rerun_changes_nothing(self):
        def snapshot():
            return (
                list(Hop.objects.order_by('pk').values_list('pk', 'name', 'alpha_acid_min', 'alpha_acid_max', 'origin', 'purpose', 'description')),
                list(Yeast.objects.order_by('pk').values()),
                sorted(Hop.substitutes.through.objects.values_list('from_hop', 'to_hop')),
            )
        before = snapshot()
        self.migration.seed(django_apps, None)
        self.assertEqual(snapshot(), before)


class IngredientListPagesTest(TestCase):
    """The hop, grain and yeast list pages."""

    def setUp(self):
        self.client.force_login(User.objects.create_user(username='brewer', password='brewer123'))

    def test_pages_require_login(self):
        self.client.logout()
        for url in ['/hops/', f'/hops/{Hop.objects.first().pk}/', '/grains/', '/yeasts/']:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f'/login/?next={url}', fetch_redirect_response=False)

    def test_hop_list_links_each_hop(self):
        response = self.client.get(reverse('hop_list'))
        cascade = Hop.objects.get(name='Cascade')
        self.assertContains(response, f'<a href="/hops/{cascade.pk}/">Cascade</a>', html=True)
        self.assertContains(response, '4.5–7%')

    def test_grain_list(self):
        response = self.client.get(reverse('grain_list'))
        self.assertContains(response, '2-Row Pale Malt')
        self.assertContains(response, '1.037')

    def test_yeast_list_shows_blank_values_as_dash(self):
        response = self.client.get(reverse('yeast_list'))
        self.assertContains(response, 'Imperial A38 Juice')
        self.assertContains(response, '72–76%')
        # Wine yeasts have no attenuation or flocculation.
        self.assertContains(response, '—')

    def test_tabs_link_the_three_lists(self):
        for url in ['/hops/', '/grains/', '/yeasts/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                for target in ['/hops/', '/grains/', '/yeasts/']:
                    self.assertContains(response, f'href="{target}"')

    def test_navbar_ingredients_link_active_on_ingredient_pages(self):
        ingredients_link = '<a class="nav-link active" href="/hops/">'
        self.assertNotContains(self.client.get('/dashboard/'), ingredients_link)
        self.assertContains(self.client.get('/dashboard/'), 'href="/hops/"')
        for url in ['/hops/', f'/hops/{Hop.objects.first().pk}/', '/grains/', '/yeasts/']:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), ingredients_link)


class CacheBustingStaticFilesStorageTest(TestCase):
    """Development static URLs carry the file's modified time so browsers refetch changed files."""

    def setUp(self):
        from yeastmode.storage import CacheBustingStaticFilesStorage # type: ignore
        self.storage = CacheBustingStaticFilesStorage()

    def test_url_includes_modified_time(self):
        from unittest import mock
        with mock.patch('yeastmode.storage.os.path.getmtime', return_value=1732400000.7):
            url = self.storage.url('brews/css/app.css')
        self.assertTrue(url.endswith('brews/css/app.css?v=1732400000'))

    def test_url_changes_when_file_changes(self):
        from unittest import mock
        with mock.patch('yeastmode.storage.os.path.getmtime', return_value=1000):
            before = self.storage.url('brews/css/app.css')
        with mock.patch('yeastmode.storage.os.path.getmtime', return_value=2000):
            after = self.storage.url('brews/css/app.css')
        self.assertNotEqual(before, after)

    def test_missing_file_gets_plain_url(self):
        self.assertTrue(self.storage.url('brews/css/does-not-exist.css').endswith('brews/css/does-not-exist.css'))


class CancelLinkTest(TestCase):
    """Every form's Cancel button links to a real page instead of the browser history."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.recipe = Recipe.objects.create(name='Saison', brew_type='beer', owner=self.user)
        self.session = BrewSession.objects.create(
            recipe=self.recipe, batch_number='1', status='fermenting', brew_date='2026-07-14',
        )

    def assertCancelLinksTo(self, page_url, expected_url):
        response = self.client.get(page_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<a href="{expected_url}" class="btn btn-ghost">Cancel</a>', html=True)
        self.assertNotContains(response, 'history.back')

    def test_logged_in_pages(self):
        self.client.force_login(self.user)
        recipe_page = self.reverse('recipe_detail', args=[self.recipe.pk])
        session_page = self.reverse('session_detail', args=[self.session.pk])
        cases = [
            (self.reverse('recipe_create'), self.reverse('recipe_list')),
            (self.reverse('recipe_edit', args=[self.recipe.pk]), recipe_page),
            (self.reverse('recipe_delete', args=[self.recipe.pk]), recipe_page),
            (self.reverse('session_create', args=[self.recipe.pk]), recipe_page),
            (self.reverse('session_edit', args=[self.session.pk]), session_page),
            (self.reverse('session_delete', args=[self.session.pk]), session_page),
        ]
        for page_url, expected_url in cases:
            with self.subTest(page=page_url):
                self.assertCancelLinksTo(page_url, expected_url)

    def test_auth_pages_cancel_to_landing(self):
        for name in ('login', 'signup'):
            with self.subTest(page=name):
                self.assertCancelLinksTo(self.reverse(name), self.reverse('landing'))

    def test_cancel_link_survives_failed_save(self):
        """After a failed save, Cancel still leaves the form instead of reloading it."""
        self.client.force_login(self.user)
        response = self.client.post(self.reverse('session_edit', args=[self.session.pk]), {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'<a href="{self.reverse("session_detail", args=[self.session.pk])}" class="btn btn-ghost">Cancel</a>',
            html=True,
        )


class RecipeListFilterTest(TestCase):
    """Search, brew-type filter and sort on the recipe list, all driven by the query string."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.url = reverse('recipe_list')
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)

        make = lambda **kw: Recipe.objects.create(owner=self.user, **kw)
        self.ipa = make(name='Hazy IPA', style='New England IPA', brew_type='beer',
                        target_gravity='1.065', target_final_gravity='1.012')  # 6.96%
        self.stout = make(name='Oatmeal Stout', style='Stout', brew_type='beer',
                          target_gravity='1.055', target_final_gravity='1.015')  # 5.25%
        self.mead = make(name='Orange Blossom', style='Traditional', brew_type='mead',
                         target_gravity='1.110', target_final_gravity='1.010')  # 13.13%
        self.cider = make(name='apple Cider', brew_type='cider')  # no ABV
        for n in range(2):
            BrewSession.objects.create(recipe=self.stout, batch_number=str(n), brew_date='2026-07-14')
        BrewSession.objects.create(recipe=self.cider, batch_number='1', brew_date='2026-07-14')

        # Someone else's recipe never shows up.
        other = User.objects.create_user(username='other', password='other-pass-123')
        Recipe.objects.create(owner=other, name='Other IPA', style='IPA')

    def names(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return [r.name for r in response.context['recipes']]

    def test_search_matches_name_and_style_case_insensitively(self):
        self.assertEqual(self.names(q='ipa'), ['Hazy IPA'])
        self.assertEqual(self.names(q='stout'), ['Oatmeal Stout'])
        self.assertEqual(self.names(q='TRADITIONAL'), ['Orange Blossom'])

    def test_filter_by_brew_type(self):
        self.assertCountEqual(self.names(type='beer'), ['Hazy IPA', 'Oatmeal Stout'])
        self.assertEqual(self.names(type='mead'), ['Orange Blossom'])
        self.assertEqual(self.names(type='other'), [])

    def test_search_and_type_combine(self):
        self.assertEqual(self.names(q='o', type='mead'), ['Orange Blossom'])

    def test_sort_by_name(self):
        self.assertEqual(self.names(sort='name'), ['apple Cider', 'Hazy IPA', 'Oatmeal Stout', 'Orange Blossom'])

    def test_sort_by_abv_puts_missing_abv_last(self):
        self.assertEqual(self.names(sort='abv'), ['Orange Blossom', 'Hazy IPA', 'Oatmeal Stout', 'apple Cider'])

    def test_sort_by_most_brewed(self):
        self.assertEqual(self.names(sort='brewed')[:2], ['Oatmeal Stout', 'apple Cider'])

    def test_default_sort_is_recently_updated(self):
        self.stout.notes = 'Bumped'
        self.stout.save()
        self.assertEqual(self.names()[0], 'Oatmeal Stout')

    def test_unknown_values_fall_back(self):
        response = self.client.get(self.url, {'type': 'wine', 'sort': 'bogus'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['recipes']), 4)
        self.assertEqual(response.context['sort'], 'updated')
        self.assertFalse(response.context['is_filtered'])

    def test_form_reflects_current_filters(self):
        response = self.client.get(self.url, {'q': 'stout', 'type': 'beer', 'sort': 'abv'})
        self.assertContains(response, 'value="stout"')
        self.assertContains(response, '<option value="beer" selected>Beer</option>', html=True)
        self.assertContains(response, '<option value="abv" selected>Sort: ABV</option>', html=True)
        self.assertContains(response, '1 of 4 recipes')

    def test_no_matches_state_links_to_cleared_list(self):
        response = self.client.get(self.url, {'q': 'lager', 'sort': 'name'})
        self.assertContains(response, 'No matching recipes')
        self.assertContains(response, f'href="{self.url}?sort=name"')
        self.assertNotContains(response, 'No recipes yet')

    def test_brand_new_user_sees_first_recipe_prompt_without_filters(self):
        newbie = User.objects.create_user(username='newbie', password='newbie-pass-123')
        self.client.force_login(newbie)
        response = self.client.get(self.url)
        self.assertContains(response, 'No recipes yet')
        self.assertNotContains(response, 'id="recipe-filters"')

    def test_card_shows_abv_once_without_percent_icon(self):
        response = self.client.get(self.url)
        self.assertContains(response, '6.96% ABV')
        self.assertNotContains(response, 'bi-percent')

    def test_batch_counts_do_not_add_queries_per_recipe(self):
        with CaptureQueriesContext(connection) as ctx:
            self.client.get(self.url)
        baseline = len(ctx)
        for n in range(3):
            r = Recipe.objects.create(owner=self.user, name=f'Extra {n}')
            BrewSession.objects.create(recipe=r, batch_number='1', brew_date='2026-07-14')
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(self.url)
        self.assertEqual(len(ctx), baseline)
        self.assertContains(response, '2 batches')


class SiteChromeTest(TestCase):
    """Favicon links and the site footer appear on every page."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')

    def assertChrome(self, response):
        self.assertEqual(response.status_code, 200)
        # static() gives the right URL for whichever storage is active
        # (?v= stamps in dev, hashed filenames when DEBUG is off).
        from django.templatetags.static import static # type: ignore
        self.assertContains(response, f'rel="icon" href="{static("brews/img/favicon.svg")}"')
        self.assertContains(response, f'rel="icon" href="{static("brews/img/favicon-32.png")}"')
        self.assertContains(response, f'rel="apple-touch-icon" href="{static("brews/img/apple-touch-icon.png")}"')
        self.assertContains(response, '<footer class="site-footer">')
        self.assertContains(response, 'href="https://github.com/Tbubbs662/yeast-mode"')

    def test_logged_out_pages(self):
        for name in ('landing', 'login', 'signup'):
            with self.subTest(page=name):
                self.assertChrome(self.client.get(self.reverse(name)))

    def test_logged_in_pages(self):
        self.client.force_login(self.user)
        for name in ('dashboard', 'recipe_list'):
            with self.subTest(page=name):
                self.assertChrome(self.client.get(self.reverse(name)))

    def test_favicon_ico_redirects_to_static_icon(self):
        response = self.client.get('/favicon.ico')
        self.assertEqual(response.status_code, 302)
        from django.templatetags.static import static # type: ignore
        self.assertEqual(response['Location'], static('brews/img/favicon.ico'))

    def test_icon_files_exist(self):
        from django.contrib.staticfiles import finders # type: ignore
        for path in ('favicon.svg', 'favicon-32.png', 'favicon.ico', 'apple-touch-icon.png'):
            with self.subTest(file=path):
                self.assertIsNotNone(finders.find(f'brews/img/{path}'))


class StatusChangedAtTest(TestCase):
    """BrewSession.status_changed_at follows status changes and nothing else."""

    def setUp(self):
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.recipe = Recipe.objects.create(name='Saison', brew_type='beer', owner=self.user)
        self.session = BrewSession.objects.create(
            recipe=self.recipe, batch_number=1, status='fermenting', brew_date='2026-07-14',
        )

    def backdate(self):
        from django.utils import timezone # type: ignore
        import datetime
        past = timezone.now() - datetime.timedelta(days=30)
        BrewSession.objects.filter(pk=self.session.pk).update(status_changed_at=past)
        self.session.refresh_from_db()
        return past

    def test_set_on_create(self):
        self.assertIsNotNone(self.session.status_changed_at)

    def test_changing_status_updates_it(self):
        past = self.backdate()
        self.session.status = 'conditioning'
        self.session.save()
        self.session.refresh_from_db()
        self.assertGreater(self.session.status_changed_at, past)

    def test_editing_other_fields_leaves_it(self):
        past = self.backdate()
        self.session.notes = 'Smells great'
        self.session.original_gravity = Decimal('1.060')
        self.session.save()
        self.session.refresh_from_db()
        self.assertEqual(self.session.status_changed_at, past)

    def test_update_fields_status_also_saves_timestamp(self):
        past = self.backdate()
        self.session.status = 'ready'
        self.session.save(update_fields=['status'])
        self.session.refresh_from_db()
        self.assertGreater(self.session.status_changed_at, past)

    def test_edit_form_status_change_updates_it(self):
        past = self.backdate()
        self.client.force_login(self.user)
        self.client.post(f'/session/{self.session.pk}/edit/', {
            'batch_number': 1, 'status': 'conditioning', 'brew_date': '2026-07-14',
        })
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, 'conditioning')
        self.assertGreater(self.session.status_changed_at, past)


class StatusChangedAtBackfillTest(TestCase):
    """The 0008 data migration's best guesses for existing batches."""

    def test_backfill(self):
        import datetime
        from django.utils import timezone # type: ignore
        migration = importlib.import_module('brews.migrations.0008_brewsession_status_changed_at')
        user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        recipe = Recipe.objects.create(name='Saison', owner=user)
        fermenting = BrewSession.objects.create(recipe=recipe, batch_number=1, status='fermenting', brew_date='2026-07-14')
        ready = BrewSession.objects.create(recipe=recipe, batch_number=2, status='ready', brew_date='2026-07-14')

        migration.backfill_status_changed_at(django_apps, None)

        fermenting.refresh_from_db()
        ready.refresh_from_db()
        self.assertEqual(fermenting.status_changed_at,
                         datetime.datetime(2026, 7, 14, tzinfo=timezone.get_current_timezone()))
        self.assertEqual(ready.status_changed_at, ready.updated_at)


class NeedsAttentionTest(TestCase):
    """The dashboard's attention rules and the strip that shows them."""

    def setUp(self):
        import datetime
        from django.utils import timezone # type: ignore
        self.today = timezone.localdate()
        self.days_ago = lambda n: self.today - datetime.timedelta(days=n)
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.recipe = Recipe.objects.create(name='Hazy IPA', owner=self.user)

    def make(self, status, brewed_days_ago, status_days_ago=None):
        import datetime
        from django.utils import timezone # type: ignore
        session = BrewSession.objects.create(
            recipe=self.recipe, batch_number=self.recipe.next_batch_number,
            status=status, brew_date=self.days_ago(brewed_days_ago),
        )
        if status_days_ago is not None:
            changed = datetime.datetime.combine(
                self.days_ago(status_days_ago), datetime.time(12), tzinfo=timezone.get_current_timezone(),
            )
            BrewSession.objects.filter(pk=session.pk).update(status_changed_at=changed)
            session.refresh_from_db()
        return session

    def attention(self, *sessions):
        from brews.attention import needs_attention # type: ignore
        return [(item.session, item.kind, item.days) for item in needs_attention(sessions, today=self.today)]

    def test_fermenting_threshold(self):
        early = self.make('fermenting', 13)
        due = self.make('fermenting', 14)
        self.assertEqual(self.attention(early, due), [(due, 'check_gravity', 14)])

    def test_fermenting_counts_from_brew_day_even_if_logged_later(self):
        logged_late = self.make('fermenting', 20)  # status_changed_at is "now"
        self.assertEqual(self.attention(logged_late), [(logged_late, 'check_gravity', 20)])

    def test_conditioning_threshold_uses_status_change(self):
        early = self.make('conditioning', 60, status_days_ago=20)
        due = self.make('conditioning', 60, status_days_ago=21)
        self.assertEqual(self.attention(early, due), [(due, 'probably_ready', 21)])

    def test_ready_and_archived_never_flagged(self):
        self.assertEqual(self.attention(
            self.make('ready', 90, status_days_ago=60),
            self.make('archived', 90, status_days_ago=60),
        ), [])

    def test_longest_waiting_first(self):
        a = self.make('fermenting', 15)
        b = self.make('conditioning', 60, status_days_ago=30)
        c = self.make('fermenting', 20)
        self.assertEqual([s for s, _, _ in self.attention(a, b, c)], [b, c, a])

    def test_dashboard_strip(self):
        self.make('fermenting', 14)
        self.make('conditioning', 60, status_days_ago=22)
        self.client.force_login(self.user)
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'Needs attention')
        self.assertContains(response, '<strong>day 14</strong> of fermentation')
        self.assertContains(response, 'conditioning for 3 weeks')

    def test_dashboard_hides_strip_when_nothing_needs_attention(self):
        self.make('fermenting', 2)
        self.client.force_login(self.user)
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Needs attention')


class BrewCardTest(TestCase):
    """Day counts, next status, the "Move to" action and the board cards."""

    def setUp(self):
        import datetime
        from django.urls import reverse # type: ignore
        from django.utils import timezone # type: ignore
        self.reverse = reverse
        self.today = timezone.localdate()
        self.days_ago = lambda n: self.today - datetime.timedelta(days=n)
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.recipe = Recipe.objects.create(name='Hazy IPA', style='NEIPA', owner=self.user)
        self.client.force_login(self.user)

    def make(self, status='fermenting', brewed_days_ago=9, **fields):
        fields.setdefault('batch_number', self.recipe.next_batch_number)
        session = BrewSession.objects.create(
            recipe=self.recipe, status=status, brew_date=self.days_ago(brewed_days_ago), **fields,
        )
        session.refresh_from_db()
        return session

    def test_day_counts(self):
        import datetime
        from django.utils import timezone # type: ignore
        session = self.make(brewed_days_ago=9)
        self.assertEqual(session.days_since_brewed(self.today), 9)
        self.assertEqual(session.brew_day, 9)
        self.assertEqual(self.make(brewed_days_ago=0).brew_day, 0)
        self.assertEqual(self.make(brewed_days_ago=-3).brew_day, -3)

        changed = timezone.now() - datetime.timedelta(days=5)
        BrewSession.objects.filter(pk=session.pk).update(status_changed_at=changed)
        session.refresh_from_db()
        self.assertEqual(session.status_days, 5)

    def test_next_status(self):
        expected = [
            ('fermenting', 'conditioning', 'Conditioning'),
            ('conditioning', 'ready', 'Ready'),
            ('ready', 'archived', 'Archived'),
            ('archived', None, ''),
        ]
        for status, next_status, label in expected:
            with self.subTest(status=status):
                session = BrewSession(status=status)
                self.assertEqual(session.next_status, next_status)
                self.assertEqual(session.next_status_label, label)

    def test_card_content(self):
        self.make(brewed_days_ago=9, original_gravity='1.065', final_gravity='1.012')
        response = self.client.get(self.reverse('dashboard'))
        self.assertContains(response, '<strong class="brew-day">Day 9</strong>', html=True)
        self.assertContains(response, f'title="Brewed {self.days_ago(9).strftime("%A, %B")}')
        self.assertContains(response, 'OG 1.065')
        self.assertContains(response, '6.96% ABV')
        self.assertContains(response, 'Move to Conditioning')

    def test_card_leaves_out_missing_data(self):
        self.make(status='fermenting', brewed_days_ago=0)
        response = self.client.get(self.reverse('dashboard'))
        self.assertContains(response, 'Brew day')
        self.assertNotContains(response, 'OG ')
        self.assertNotContains(response, '% ABV')

    def test_days_in_status_shown_after_fermenting(self):
        self.make(status='conditioning', brewed_days_ago=30)
        response = self.client.get(self.reverse('dashboard'))
        self.assertContains(response, '0d conditioning')

    def test_move_to_next_status(self):
        session = self.make()
        response = self.client.post(self.reverse('session_status', args=[session.pk]), {'status': 'conditioning'})
        self.assertRedirects(response, self.reverse('dashboard'))
        session.refresh_from_db()
        self.assertEqual(session.status, 'conditioning')

    def test_move_rejects_bad_requests(self):
        session = self.make()
        url = self.reverse('session_status', args=[session.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {'status': 'bottled'}).status_code, 400)
        self.assertEqual(self.client.post(url, {}).status_code, 400)

        other = User.objects.create_user(username='other', password='other-pass-123')
        self.client.force_login(other)
        self.assertEqual(self.client.post(url, {'status': 'ready'}).status_code, 404)

        session.refresh_from_db()
        self.assertEqual(session.status, 'fermenting')

    def test_move_requires_login(self):
        session = self.make()
        self.client.logout()
        response = self.client.post(self.reverse('session_status', args=[session.pk]), {'status': 'ready'})
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.status, 'fermenting')

    def test_dashboard_query_count_does_not_grow_with_batches(self):
        def count_queries():
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(self.client.get(self.reverse('dashboard')).status_code, 200)
            return len(ctx)

        for status in ('fermenting', 'conditioning', 'ready', 'archived'):
            self.make(status=status)
        baseline = count_queries()
        for status in ('fermenting', 'conditioning', 'ready', 'archived'):
            other = Recipe.objects.create(name=f'Other {status}', owner=self.user)
            for n in range(3):
                BrewSession.objects.create(recipe=other, status=status, brew_date=self.today, batch_number=n + 1)
        self.assertEqual(count_queries(), baseline)


class BrewHistoryTest(TestCase):
    """The brew history page and the dashboard's archived link."""

    def setUp(self):
        import datetime
        from django.urls import reverse # type: ignore
        self.url = reverse('brew_history')
        self.dashboard = reverse('dashboard')
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)
        self.ipa = Recipe.objects.create(name='Hazy IPA', brew_type='beer', owner=self.user)
        self.mead = Recipe.objects.create(name='Orange Blossom', brew_type='mead', owner=self.user)
        make = lambda recipe, n, status, date: BrewSession.objects.create(
            recipe=recipe, batch_number=n, status=status, brew_date=date)
        self.ipa1 = make(self.ipa, 1, 'archived', datetime.date(2025, 3, 1))
        self.ipa2 = make(self.ipa, 2, 'ready', datetime.date(2026, 6, 1))
        self.mead1 = make(self.mead, 1, 'archived', datetime.date(2026, 1, 15))
        self.ipa3 = make(self.ipa, 3, 'fermenting', datetime.date(2026, 11, 1))

        other = User.objects.create_user(username='other', password='other-pass-123')
        theirs = Recipe.objects.create(name='Hazy IPA', owner=other)
        make(theirs, 1, 'archived', datetime.date(2024, 5, 5))

    def batches(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return list(response.context['page'].object_list)

    def test_lists_only_own_batches_newest_first(self):
        self.assertEqual(self.batches(), [self.ipa3, self.ipa2, self.mead1, self.ipa1])

    def test_filters(self):
        self.assertEqual(self.batches(q='hazy'), [self.ipa3, self.ipa2, self.ipa1])
        self.assertEqual(self.batches(status='archived'), [self.mead1, self.ipa1])
        self.assertEqual(self.batches(type='mead'), [self.mead1])
        self.assertEqual(self.batches(year='2025'), [self.ipa1])
        self.assertEqual(self.batches(q='hazy', status='archived', year='2025'), [self.ipa1])

    def test_unknown_filter_values_are_ignored(self):
        response = self.client.get(self.url, {'status': 'bottled', 'type': 'wine', 'year': '2024'})
        self.assertEqual(len(response.context['page'].object_list), 4)
        self.assertFalse(response.context['is_filtered'])

    def test_year_options_are_own_brewing_years(self):
        response = self.client.get(self.url)
        self.assertEqual(response.context['years'], [2026, 2025])

    def test_pagination_keeps_filters(self):
        from brews import views # type: ignore
        for n in range(views.HISTORY_PAGE_SIZE):
            BrewSession.objects.create(recipe=self.ipa, batch_number=10 + n, status='archived', brew_date='2026-02-01')
        response = self.client.get(self.url, {'status': 'archived'})
        page = response.context['page']
        self.assertEqual(page.paginator.count, views.HISTORY_PAGE_SIZE + 2)
        self.assertEqual(len(page.object_list), views.HISTORY_PAGE_SIZE)
        self.assertContains(response, 'href="?status=archived&amp;page=2"')

        response = self.client.get(self.url, {'status': 'archived', 'page': 2})
        self.assertEqual(list(response.context['page'].object_list), [self.mead1, self.ipa1])
        self.assertContains(response, 'href="?status=archived&amp;page=1"')

        # An out-of-range page shows the last page instead of an error.
        response = self.client.get(self.url, {'page': 99})
        self.assertEqual(response.status_code, 200)

    def test_no_matches_and_empty_states(self):
        response = self.client.get(self.url, {'q': 'lager'})
        self.assertContains(response, 'No matching batches')

        newbie = User.objects.create_user(username='newbie', password='newbie-pass-123')
        self.client.force_login(newbie)
        response = self.client.get(self.url)
        self.assertContains(response, 'No batches yet')
        self.assertNotContains(response, 'id="history-filters"')

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_dashboard_folds_archived_into_link(self):
        response = self.client.get(self.dashboard)
        self.assertNotContains(response, 'label="Archived"')
        self.assertNotContains(response, '<span class="dot dot-archived"></span>Archived', html=True)
        self.assertContains(response, f'href="{self.url}?status=archived"')
        self.assertContains(response, '2 archived batches')

    def test_dashboard_with_only_archived_batches(self):
        BrewSession.objects.exclude(status='archived').delete()
        response = self.client.get(self.dashboard)
        self.assertNotContains(response, 'No batches yet')
        self.assertContains(response, '2 archived batches')

    def test_navbar_links_to_history(self):
        response = self.client.get(self.dashboard)
        self.assertContains(response, f'href="{self.url}"')



class LogoutTest(TestCase):
    """Logging out is a POST from the navbar form; a plain GET can't log anyone out."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)

    def is_logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_post_logs_out_and_goes_to_landing(self):
        response = self.client.post(self.reverse('logout'))
        self.assertRedirects(response, self.reverse('landing'))
        self.assertFalse(self.is_logged_in())

    def test_get_does_not_log_out(self):
        response = self.client.get(self.reverse('logout'))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(self.is_logged_in())

    def test_navbar_uses_a_form_with_csrf_token(self):
        from django.test import Client # type: ignore
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.get(self.reverse('dashboard'))
        self.assertContains(response, f'<form method="post" action="{self.reverse("logout")}" class="nav-logout">')
        self.assertNotContains(response, f'href="{self.reverse("logout")}"')

        # The token in the form is accepted (cookie + hidden field, as a browser sends it).
        token = response.context['csrf_token']
        response = client.post(self.reverse('logout'), {'csrfmiddlewaretoken': str(token)})
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('_auth_user_id', client.session)

    def test_post_without_csrf_token_is_rejected(self):
        from django.test import Client # type: ignore
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.reverse('logout')).status_code, 403)
        self.assertIn('_auth_user_id', client.session)


class SettingsSafetyTest(TestCase):
    """settings.py fails safe when DEBUG or SECRET_KEY aren't set.

    Each case imports the settings in a fresh Python process with a controlled
    environment, since settings are read once at startup.
    """

    def load_settings(self, **env):
        import os
        import subprocess
        import sys
        from django.conf import settings # type: ignore
        base_env = {
            key: value for key, value in os.environ.items()
            if key not in ('DEBUG', 'SECRET_KEY')
        }
        base_env.update(env)
        return subprocess.run(
            [sys.executable, '-c',
             'import yeastmode.settings as s; print(f"DEBUG={s.DEBUG} KEY={s.SECRET_KEY}")'],
            cwd=settings.BASE_DIR, env=base_env, capture_output=True, text=True,
        )

    def test_debug_defaults_to_off(self):
        result = self.load_settings(SECRET_KEY='a-real-production-secret')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('DEBUG=False', result.stdout)

    def test_production_requires_a_secret_key(self):
        for env in ({}, {'DEBUG': 'False'}, {'DEBUG': 'False', 'SECRET_KEY': '   '}):
            with self.subTest(env=env):
                result = self.load_settings(**env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ImproperlyConfigured', result.stderr)
                self.assertIn('Set the SECRET_KEY environment variable', result.stderr)

    def test_production_rejects_the_public_dev_key(self):
        result = self.load_settings(DEBUG='False', SECRET_KEY='dev-secret-key-change-in-production')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ImproperlyConfigured', result.stderr)

    def test_development_may_use_the_dev_key(self):
        result = self.load_settings(DEBUG='True')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('DEBUG=True KEY=dev-secret-key-change-in-production', result.stdout)

    def test_production_uses_the_given_key(self):
        result = self.load_settings(DEBUG='False', SECRET_KEY='a-real-production-secret')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('DEBUG=False KEY=a-real-production-secret', result.stdout)


class NewBatchTest(TestCase):
    """The New Batch recipe picker, next batch number default and Log batch buttons."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.url = reverse('batch_new')
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)
        make = lambda name, **kw: Recipe.objects.create(owner=self.user, name=name, **kw)
        self.ipa = make('Hazy IPA', style='NEIPA')
        self.stout = make('Oatmeal Stout', style='Stout')
        self.saison = make('saison', style='Farmhouse')
        self.cider = make('Apple Cider')
        BrewSession.objects.create(recipe=self.ipa, batch_number=1, brew_date='2026-03-01')
        BrewSession.objects.create(recipe=self.ipa, batch_number=4, brew_date='2026-05-01')
        BrewSession.objects.create(recipe=self.stout, batch_number=1, brew_date='2026-09-01')

        other = User.objects.create_user(username='other', password='other-pass-123')
        Recipe.objects.create(owner=other, name='Not Mine')

    def sections(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return [(title, [r.name for r in rows]) for title, rows in response.context['sections']]

    def test_recent_first_then_alphabetical(self):
        self.assertEqual(self.sections(), [
            ('Recently brewed', ['Oatmeal Stout', 'Hazy IPA']),
            ('Other recipes', ['Apple Cider', 'saison']),
        ])

    def test_rows_link_to_logging_a_session(self):
        response = self.client.get(self.url)
        self.assertContains(response, f'href="{self.reverse("session_create", args=[self.ipa.pk])}"')
        self.assertContains(response, 'Last brewed May 1, 2026')
        self.assertContains(response, '2 batches')
        self.assertContains(response, 'Not brewed yet')
        self.assertNotContains(response, 'Not Mine')

    def test_search_filters_name_and_style(self):
        self.assertEqual(self.sections(q='stout'), [('Recently brewed', ['Oatmeal Stout'])])
        self.assertEqual(self.sections(q='farmhouse'), [('Other recipes', ['saison'])])
        response = self.client.get(self.url, {'q': 'lager'})
        self.assertEqual(response.context['sections'], [])
        self.assertContains(response, 'No matching recipes')
        self.assertNotContains(response, 'id="picker-empty" hidden')

    def test_no_recipes_prompts_to_create_one(self):
        Recipe.objects.filter(owner=self.user).delete()
        response = self.client.get(self.url)
        self.assertContains(response, 'No recipes yet')
        self.assertContains(response, f'href="{self.reverse("recipe_create")}"')

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_dashboard_new_batch_opens_picker(self):
        response = self.client.get(self.reverse('dashboard'))
        self.assertContains(response, f'<a href="{self.url}" class="btn btn-primary">')

    def test_next_batch_number_default(self):
        cases = [(self.ipa, 5), (self.stout, 2), (self.cider, 1)]
        for recipe, expected in cases:
            with self.subTest(recipe=recipe.name):
                self.assertEqual(recipe.next_batch_number, expected)
                response = self.client.get(self.reverse('session_create', args=[recipe.pk]))
                self.assertEqual(response.context['form'].initial['batch_number'], expected)
                self.assertContains(response, f'value="{expected}"')

    def test_batch_number_can_still_be_changed(self):
        self.client.post(self.reverse('session_create', args=[self.cider.pk]), {
            'batch_number': 7, 'status': 'fermenting', 'brew_date': '2026-11-01',
        })
        self.assertEqual(self.cider.sessions.get().batch_number, 7)

    def test_recipe_cards_have_log_batch_button(self):
        response = self.client.get(self.reverse('recipe_list'))
        for recipe in (self.ipa, self.stout, self.saison, self.cider):
            self.assertContains(response, f'href="{self.reverse("session_create", args=[recipe.pk])}" class="btn btn-ghost btn-sm card-action ms-auto"')


class BoardTabsTest(TestCase):
    """Markup for the phone board tabs (behaviour lives in board-tabs.js)."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.url = reverse('dashboard')
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)
        recipe = Recipe.objects.create(name='Hazy IPA', owner=self.user)
        for n, status in enumerate(['fermenting', 'fermenting', 'conditioning', 'archived']):
            BrewSession.objects.create(recipe=recipe, batch_number=n + 1, status=status, brew_date='2026-11-01')

    def test_tabs_with_counts_control_matching_columns(self):
        response = self.client.get(self.url)
        self.assertContains(response, '<div class="board-tabs" role="tablist" aria-label="Batch status" hidden>')
        for status, label, count in (('fermenting', 'Fermenting', 2), ('conditioning', 'Conditioning', 1), ('ready', 'Ready', 0)):
            with self.subTest(status=status):
                self.assertContains(response, f'id="tab-{status}" data-status="{status}"')
                self.assertContains(response, f'aria-controls="column-{status}"')
                self.assertContains(response, f'<section class="board-column" id="column-{status}" data-status="{status}"')
                self.assertRegex(
                    response.content.decode(),
                    rf'id="tab-{status}"[^>]*>\s*<span class="dot dot-{status}" aria-hidden="true"></span>{label}\s*<span class="count">{count}</span>',
                )
        self.assertNotContains(response, 'id="tab-archived"')

    def test_tab_script_is_loaded_from_static(self):
        from django.templatetags.static import static # type: ignore
        response = self.client.get(self.url)
        self.assertContains(response, f'<script src="{static("brews/js/board-tabs.js")}"></script>')

    def test_no_tabs_without_batches(self):
        BrewSession.objects.all().delete()
        response = self.client.get(self.url)
        self.assertContains(response, 'No batches yet')
        self.assertNotContains(response, 'role="tablist"')


class BoardDragDropTest(TestCase):
    """The JSON side of session_status used by drag and drop, and the board markup it relies on."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)
        self.recipe = Recipe.objects.create(name='Hazy IPA', owner=self.user)
        self.session = BrewSession.objects.create(recipe=self.recipe, batch_number=3, status='fermenting', brew_date='2026-11-01')
        self.url = reverse('session_status', args=[self.session.pk])

    def move(self, status, client=None, **extra):
        return (client or self.client).post(self.url, {'status': status}, HTTP_ACCEPT='application/json', **extra)

    def test_json_move_returns_fresh_card(self):
        response = self.move('conditioning')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'conditioning')
        self.assertEqual(data['message'], 'Hazy IPA batch 3 moved to Conditioning.')
        self.assertIn(f'data-session="{self.session.pk}"', data['card'])
        self.assertIn('Move to Ready', data['card'])
        self.assertIn('csrfmiddlewaretoken', data['card'])  # its Move form still works
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, 'conditioning')

    def test_json_move_updates_status_changed_at(self):
        import datetime
        from django.utils import timezone # type: ignore
        past = timezone.now() - datetime.timedelta(days=10)
        BrewSession.objects.filter(pk=self.session.pk).update(status_changed_at=past)
        self.move('ready')
        self.session.refresh_from_db()
        self.assertGreater(self.session.status_changed_at, past)

    def test_json_move_leaves_no_flash_message(self):
        self.move('ready')
        response = self.client.get(self.reverse('dashboard'))
        self.assertNotContains(response, 'moved to Ready')

    def test_json_errors(self):
        response = self.move('bottled')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'error': 'Unknown status.'})

        other = User.objects.create_user(username='other', password='other-pass-123')
        self.client.force_login(other)
        self.assertEqual(self.move('ready').status_code, 404)

        self.session.refresh_from_db()
        self.assertEqual(self.session.status, 'fermenting')

    def test_json_move_requires_csrf_token(self):
        from django.test import Client # type: ignore
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(self.move('ready', client=client).status_code, 403)

        page = client.get(self.reverse('dashboard'))
        token = str(page.context['csrf_token'])
        self.assertEqual(self.move('ready', client=client, HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_form_post_still_redirects_with_message(self):
        response = self.client.post(self.url, {'status': 'conditioning'}, follow=True)
        self.assertRedirects(response, self.reverse('dashboard'))
        self.assertContains(response, 'Hazy IPA batch 3 moved to Conditioning.')

    def test_form_post_to_same_status_shows_no_message(self):
        response = self.client.post(self.url, {'status': 'fermenting'}, follow=True)
        self.assertNotContains(response, 'moved to')

    def test_board_markup_for_dragging(self):
        from django.templatetags.static import static # type: ignore
        response = self.client.get(self.reverse('dashboard'))
        self.assertContains(response, f'data-session="{self.session.pk}" data-status-url="{self.url}"')
        for status in ('fermenting', 'conditioning', 'ready'):
            self.assertContains(response, f'<div class="board-cards" data-status="{status}">')
        self.assertContains(response, 'sortablejs@1.15.6/Sortable.min.js')
        self.assertContains(response, 'integrity="sha384-')
        self.assertContains(response, f'<script src="{static("brews/js/board-drag.js")}"></script>')
        # Brewed 3+ weeks ago, so it's in Needs attention, tagged for removal after a move.
        self.assertContains(response, f'<li data-session="{self.session.pk}">', count=1)
        self.assertContains(response, 'id="board-live" role="status"')

    def test_empty_columns_keep_a_placeholder_drop_target(self):
        response = self.client.get(self.reverse('dashboard'))
        content = response.content.decode()
        self.assertIn('<div class="board-empty">Nothing here yet</div>', content)        # conditioning, ready
        self.assertIn('<div class="board-empty" hidden>Nothing here yet</div>', content)  # fermenting


class DashboardStatsTest(TestCase):
    """Stat tile numbers and the monthly activity series (brews/stats.py), and how the dashboard shows them."""

    def setUp(self):
        import datetime
        self.date = datetime.date
        self.today = datetime.date(2026, 11, 24)
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        make_recipe = lambda name, t: Recipe.objects.create(owner=self.user, name=name, brew_type=t)
        self.ipa = make_recipe('Hazy IPA', 'beer')
        self.stout = make_recipe('Stout', 'beer')
        self.mead = make_recipe('Mead', 'mead')
        self.batch = lambda recipe, date, og=None, fg=None: BrewSession.objects.create(
            recipe=recipe, batch_number=recipe.next_batch_number, brew_date=date,
            original_gravity=og, final_gravity=fg)

        other = User.objects.create_user(username='other', password='other-pass-123')
        theirs = Recipe.objects.create(owner=other, name='Not mine', brew_type='cider')
        BrewSession.objects.create(recipe=theirs, brew_date=self.today, original_gravity='1.100', final_gravity='1.000')

    def stats(self):
        from brews.stats import dashboard_stats # type: ignore
        return dashboard_stats(self.user, today=self.today)

    def activity(self):
        from brews.stats import monthly_activity # type: ignore
        return monthly_activity(self.user, today=self.today)

    def test_batches_this_year_and_total(self):
        self.batch(self.ipa, self.date(2026, 1, 1))
        self.batch(self.ipa, self.date(2026, 11, 24))
        self.batch(self.stout, self.date(2025, 12, 31))
        self.batch(self.stout, self.date(2026, 12, 5))  # planned, not brewed yet
        stats = self.stats()
        self.assertEqual(stats['batches_this_year'], 2)
        self.assertEqual(stats['batches_total'], 3)

    def test_average_abv_uses_only_batches_with_both_gravities(self):
        self.batch(self.ipa, self.date(2026, 5, 1), Decimal('1.060'), Decimal('1.010'))   # 6.5625
        self.batch(self.ipa, self.date(2026, 6, 1), Decimal('1.050'), Decimal('1.010'))   # 5.25
        self.batch(self.stout, self.date(2026, 7, 1), Decimal('1.070'))                   # no FG
        stats = self.stats()
        self.assertEqual(stats['average_abv'], 5.9)
        self.assertEqual(stats['abv_batch_count'], 2)

    def test_average_abv_is_none_without_data(self):
        self.batch(self.ipa, self.date(2026, 5, 1), Decimal('1.060'))
        self.assertIsNone(self.stats()['average_abv'])

    def test_recipe_breakdown(self):
        stats = self.stats()
        self.assertEqual(stats['recipe_count'], 3)
        self.assertEqual(stats['recipe_types'], [('Beer', 2), ('Mead', 1)])

    def test_monthly_activity_covers_twelve_months_with_zeros(self):
        self.batch(self.ipa, self.date(2025, 12, 1))   # first month in the window
        self.batch(self.ipa, self.date(2026, 3, 10))
        self.batch(self.stout, self.date(2026, 3, 28))
        self.batch(self.mead, self.date(2026, 11, 2))  # current month
        self.batch(self.mead, self.date(2025, 11, 30))  # just before the window
        activity = self.activity()
        self.assertEqual(len(activity), 12)
        self.assertEqual(activity[0], (self.date(2025, 12, 1), 1))
        self.assertEqual(activity[-1], (self.date(2026, 11, 1), 1))
        self.assertEqual(dict(activity)[self.date(2026, 3, 1)], 2)
        self.assertEqual(sum(count for _, count in activity), 4)

    def test_monthly_activity_window_crosses_year_start(self):
        from brews.stats import monthly_activity # type: ignore
        months = [m for m, _ in monthly_activity(self.user, today=self.date(2026, 2, 15))]
        self.assertEqual(months[0], self.date(2025, 3, 1))
        self.assertEqual(months[-1], self.date(2026, 2, 1))

    def test_dashboard_shows_tiles_and_activity(self):
        from django.utils import timezone # type: ignore
        today = timezone.localdate()
        self.batch(self.ipa, today, Decimal('1.060'), Decimal('1.010'))
        self.client.force_login(self.user)
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'Batches this year')
        self.assertContains(response, '<span class="stat-value">6.6%</span>', html=True)
        self.assertContains(response, '2 beer · 1 mead')
        self.assertContains(response, 'Brewing activity')
        self.assertContains(response, 'id="activity-data"')
        from django.templatetags.static import static # type: ignore
        self.assertContains(response, f'<script src="{static("brews/js/dashboard-activity.js")}"></script>')
        self.assertContains(response, '<summary>Show as table</summary>', html=True)
        self.assertNotContains(response, 'Brews by status')
        self.assertNotContains(response, 'Recipes by type')

    def test_dashboard_hides_abv_tile_without_data(self):
        from django.utils import timezone # type: ignore
        self.batch(self.ipa, timezone.localdate())
        self.client.force_login(self.user)
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'Batches this year')
        self.assertNotContains(response, 'Average ABV')

    def test_no_recent_activity_shows_message_not_chart(self):
        self.batch(self.ipa, self.date(2020, 5, 1))
        self.client.force_login(self.user)
        response = self.client.get('/dashboard/')
        self.assertContains(response, 'No batches brewed in the last 12 months.')
        self.assertNotContains(response, 'id="activity-chart"')
        self.assertNotContains(response, 'chart.umd.min.js')


class TimeZoneTest(TestCase):
    def test_today_is_eastern_not_utc(self):
        import datetime
        from unittest import mock
        from django.utils import timezone # type: ignore
        # 01:00 UTC on Jul 15 is still 9pm on Jul 14 for an Eastern brewer.
        late_evening = datetime.datetime(2026, 7, 15, 1, tzinfo=datetime.timezone.utc)
        with mock.patch('django.utils.timezone.now', return_value=late_evening):
            self.assertEqual(timezone.localdate(), date(2026, 7, 14))


class SeedDataCommandTest(TestCase):
    @override_settings(DEBUG=False)
    def test_refuses_to_run_without_debug(self):
        with self.assertRaises(CommandError):
            call_command('create_seed_data')
        self.assertFalse(User.objects.filter(username='demoUser').exists())

    @override_settings(DEBUG=True)
    def test_creates_demo_user_with_debug(self):
        call_command('create_seed_data', stdout=io.StringIO())
        self.assertTrue(User.objects.filter(username='demoUser').exists())


class BatchNumberUniqueTest(TestCase):
    """A recipe can't have two batches with the same number (#102)."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)
        self.ipa = Recipe.objects.create(owner=self.user, name='Hazy IPA')
        self.stout = Recipe.objects.create(owner=self.user, name='Stout')
        self.first = BrewSession.objects.create(recipe=self.ipa, batch_number=1, brew_date='2026-03-01')
        self.second = BrewSession.objects.create(recipe=self.ipa, batch_number=2, brew_date='2026-04-01')

    def post_data(self, batch_number):
        return {'batch_number': batch_number, 'status': 'fermenting', 'brew_date': '2026-11-01'}

    def test_create_duplicate_shows_error(self):
        response = self.client.post(self.reverse('session_create', args=[self.ipa.pk]), self.post_data(1))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].errors['batch_number'],
                         ['Batch #1 already exists for this recipe. The next free number is 3.'])
        self.assertEqual(BrewSession.objects.count(), 2)

    def test_edit_to_duplicate_shows_error(self):
        response = self.client.post(self.reverse('session_edit', args=[self.second.pk]), self.post_data(1))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].errors['batch_number'],
                         ['Batch #1 already exists for this recipe. The next free number is 3.'])
        self.second.refresh_from_db()
        self.assertEqual(self.second.batch_number, 2)
        self.assertEqual(self.second.status, 'fermenting')
        self.assertEqual(str(self.second.brew_date), '2026-04-01')

    def test_edit_keeping_own_number_works(self):
        data = self.post_data(2) | {'status': 'ready'}
        response = self.client.post(self.reverse('session_edit', args=[self.second.pk]), data)
        self.assertRedirects(response, self.reverse('session_detail', args=[self.second.pk]))
        self.second.refresh_from_db()
        self.assertEqual((self.second.batch_number, self.second.status), (2, 'ready'))

    def test_same_number_on_other_recipe_allowed(self):
        response = self.client.post(self.reverse('session_create', args=[self.stout.pk]), self.post_data(1))
        self.assertRedirects(response, self.reverse('recipe_detail', args=[self.stout.pk]))
        self.assertEqual(self.stout.sessions.get().batch_number, 1)

    def test_database_rejects_duplicate(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BrewSession.objects.create(recipe=self.ipa, batch_number=1, brew_date='2026-05-01')


class IngredientValidationTest(TestCase):
    """Max can't be below min on hop and yeast ranges (#95)."""

    def errors(self, obj):
        with self.assertRaises(ValidationError) as caught:
            obj.clean()
        return caught.exception.message_dict

    def test_hop_alpha_acid_min_above_max(self):
        hop = Hop(alpha_acid_min=Decimal('7'), alpha_acid_max=Decimal('4.5'))
        self.assertEqual(self.errors(hop), {'alpha_acid_max': ['Max alpha acid can’t be lower than min.']})

    def test_yeast_attenuation_min_above_max(self):
        yeast = Yeast(attenuation_min=Decimal('80'), attenuation_max=Decimal('70'))
        self.assertEqual(self.errors(yeast), {'attenuation_max': ['Max attenuation can’t be lower than min.']})

    def test_yeast_temp_min_above_max(self):
        yeast = Yeast(temp_min=70, temp_max=60)
        self.assertEqual(self.errors(yeast), {'temp_max': ['Max temperature can’t be lower than min.']})

    def test_min_equal_to_max_is_fine(self):
        Hop(alpha_acid_min=Decimal('5'), alpha_acid_max=Decimal('5')).clean()
        Yeast(attenuation_min=Decimal('75'), attenuation_max=Decimal('75'), temp_min=65, temp_max=65).clean()

    def test_one_side_blank_is_fine(self):
        Hop(alpha_acid_min=Decimal('5')).clean()
        Hop(alpha_acid_max=Decimal('5')).clean()
        Yeast(attenuation_min=Decimal('75'), temp_max=60).clean()
        Yeast(attenuation_max=Decimal('75'), temp_min=60).clean()

    def test_seeded_ingredients_are_valid(self):
        for model in (Hop, Grain, Yeast, Adjunct):
            rows = model.objects.all()
            self.assertGreater(rows.count(), 0, model.__name__)
            for row in rows:
                with self.subTest(model=model.__name__, name=row.name):
                    row.full_clean()


class RecipeBatchSizeTest(RecipeFormPostMixin, TestCase):
    """Batch size, unit and brewhouse efficiency on recipes (#37)."""

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        self.client.force_login(self.user)

    def field_errors(self, **values):
        recipe = Recipe(name='x', owner=self.user, **values)
        try:
            recipe.full_clean()
        except ValidationError as e:
            return set(e.message_dict)
        return set()

    def tile(self, value):
        return f'<span class="stat-label">Batch size</span><span class="stat-value">{value}</span>'

    def test_new_recipe_defaults(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.user)
        recipe.refresh_from_db()
        self.assertIsNone(recipe.batch_size)
        self.assertEqual(recipe.batch_unit, 'gal')
        self.assertEqual(recipe.efficiency, Decimal('72'))

    def test_zero_batch_size_rejected(self):
        self.assertEqual(self.field_errors(batch_size=Decimal('0')), {'batch_size'})

    def test_efficiency_range(self):
        for value, errors in (('0', {'efficiency'}), ('101', {'efficiency'}), ('1', set()), ('100', set())):
            with self.subTest(efficiency=value):
                self.assertEqual(self.field_errors(efficiency=Decimal(value)), errors)

    def test_create_view_saves_size_unit_and_efficiency(self):
        self.client.post(self.reverse('recipe_create'), self.post_data(
            batch_size='19', batch_unit='L', efficiency='65.5'))
        recipe = Recipe.objects.get(owner=self.user)
        self.assertEqual((recipe.batch_size, recipe.batch_unit, recipe.efficiency),
                         (Decimal('19'), 'L', Decimal('65.5')))

    def test_detail_shows_batch_size_tile(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.user, batch_size=Decimal('5'), batch_unit='gal')
        response = self.client.get(self.reverse('recipe_detail', args=[recipe.pk]))
        self.assertContains(response, self.tile('5 gal'), html=True)

    def test_detail_shows_dash_without_batch_size(self):
        recipe = Recipe.objects.create(name='Pale Ale', owner=self.user)
        response = self.client.get(self.reverse('recipe_detail', args=[recipe.pk]))
        self.assertContains(response, self.tile('—'), html=True)


class RecipeEstimatesTest(TestCase):
    """OG, FG, ABV, IBU and SRM estimates for a recipe (#38)."""

    REFERENCE = {'og': Decimal('1.061'), 'fg': Decimal('1.015'), 'abv': 6.04, 'ibu': 36, 'srm': Decimal('8.2')}

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        grain = lambda name, **kw: Grain.objects.create(name=name, **kw)
        cls.two_row = grain('Test Two-row', potential_gravity=Decimal('1.037'), color_lovibond=Decimal('2'))
        cls.c40 = grain('Test Crystal 40', potential_gravity=Decimal('1.034'), color_lovibond=Decimal('40'))
        cls.no_color = grain('Test No color', potential_gravity=Decimal('1.037'))
        cls.no_potential = grain('Test No potential', color_lovibond=Decimal('2'))
        cls.hop_a = Hop.objects.create(name='Test Hop A', alpha_acid_min=Decimal('9'), alpha_acid_max=Decimal('11'))
        cls.hop_b = Hop.objects.create(name='Test Hop B', alpha_acid_min=Decimal('5.5'), alpha_acid_max=Decimal('6.5'))
        cls.hop_no_alpha = Hop.objects.create(name='Test Hop no alpha')
        cls.yeast = Yeast.objects.create(name='Test Yeast', attenuation_min=Decimal('74'), attenuation_max=Decimal('78'))
        cls.yeast_none = Yeast.objects.create(name='Test Yeast no attenuation')
        cls.honey = Adjunct.objects.create(name='Test Honey', fermentable=True)

    def estimates(self, metric=False, grains=None, hops=None, adjuncts=(), **recipe_fields):
        from brews.calculations import recipe_estimates # type: ignore
        fields = dict(name='Ref', owner=self.user, batch_size=Decimal('5'), batch_unit='gal',
                      efficiency=Decimal('75'), boil_time=60, yeast=self.yeast)
        if metric:
            fields.update(batch_size=Decimal('18.93'), batch_unit='L')
        fields.update(recipe_fields)
        recipe = Recipe.objects.create(**fields)
        if grains is None:
            grains = ([(self.two_row, '4.54', 'kg'), (self.c40, '453.59', 'g')] if metric
                      else [(self.two_row, '10', 'lb'), (self.c40, '16', 'oz')])
        if hops is None:
            hops = ([(self.hop_a, '28.35', 'g', 'boil', 60), (self.hop_b, '14.17', 'g', 'boil', 15)] if metric
                    else [(self.hop_a, '1', 'oz', 'boil', 60), (self.hop_b, '0.5', 'oz', 'boil', 15)])
        for g, amount, unit in grains:
            RecipeGrain.objects.create(recipe=recipe, grain=g, amount=Decimal(amount), unit=unit)
        for h, amount, unit, use, time in hops:
            RecipeHop.objects.create(recipe=recipe, hop=h, amount=Decimal(amount), unit=unit, use=use, time=time)
        for a in adjuncts:
            RecipeAdjunct.objects.create(recipe=recipe, adjunct=a, amount=Decimal('1'), unit='lb')
        return recipe_estimates(recipe)

    def expect(self, got, **changes):
        self.assertEqual(got, {**self.REFERENCE, **changes})

    def base_hops(self):
        return [(self.hop_a, '1', 'oz', 'boil', 60), (self.hop_b, '0.5', 'oz', 'boil', 15)]

    def test_reference_recipe_imperial(self):
        got = self.estimates()
        self.expect(got)
        self.assertIsInstance(got['og'], Decimal)
        self.assertIsInstance(got['fg'], Decimal)
        self.assertIsInstance(got['srm'], Decimal)
        self.assertIsInstance(got['ibu'], int)

    def test_reference_recipe_metric(self):
        self.expect(self.estimates(metric=True))

    def test_whirlpool_and_dry_hop_add_nothing(self):
        self.expect(self.estimates(hops=self.base_hops() + [
            (self.hop_a, '2', 'oz', 'whirlpool', 20), (self.hop_b, '2', 'oz', 'dry_hop', 3)]))

    def test_boil_hop_without_time_uses_boil_time(self):
        self.expect(self.estimates(hops=[(self.hop_a, '1', 'oz', 'boil', None), (self.hop_b, '0.5', 'oz', 'boil', 15)]))

    def test_no_hops_gives_zero_ibu(self):
        self.expect(self.estimates(hops=[]), ibu=0)

    # None rules
    def test_no_batch_size_gives_all_none(self):
        self.assertEqual(self.estimates(batch_size=None), dict.fromkeys(self.REFERENCE))

    def test_no_efficiency(self):
        self.expect(self.estimates(efficiency=None), og=None, fg=None, abv=None, ibu=None)

    def test_no_grains(self):
        self.expect(self.estimates(grains=[]), og=None, fg=None, abv=None, ibu=None, srm=None)

    def test_grain_without_potential(self):
        got = self.estimates(grains=[(self.two_row, '10', 'lb'), (self.no_potential, '1', 'lb')])
        self.assertEqual([got[k] for k in ('og', 'fg', 'abv', 'ibu')], [None] * 4)
        self.assertIsNotNone(got['srm'])

    def test_fermentable_adjunct(self):
        self.expect(self.estimates(adjuncts=[self.honey]), og=None, fg=None, abv=None, ibu=None)

    def test_no_yeast(self):
        self.expect(self.estimates(yeast=None), fg=None, abv=None)

    def test_yeast_without_attenuation(self):
        self.expect(self.estimates(yeast=self.yeast_none), fg=None, abv=None)

    def test_boil_hop_without_alpha(self):
        self.expect(self.estimates(hops=self.base_hops() + [(self.hop_no_alpha, '1', 'oz', 'boil', 60)]), ibu=None)

    def test_no_hop_time_and_no_boil_time(self):
        self.expect(self.estimates(boil_time=None, hops=[(self.hop_a, '1', 'oz', 'boil', None)]), ibu=None)

    def test_grain_without_color(self):
        got = self.estimates(grains=[(self.two_row, '10', 'lb'), (self.no_color, '1', 'lb')])
        self.assertIsNone(got['srm'])
        self.assertNotIn(None, [got[k] for k in ('og', 'fg', 'abv', 'ibu')])


class RecipeEstimatesDetailTest(TestCase):
    """The estimates row on the recipe detail page (#38)."""

    HINT = ('— means some data is missing: a batch size, grains, a yeast, or ingredient properties. '
            'Recipes with honey, sugar or other fermentable adjuncts can’t be estimated yet.')

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        cls.two_row = Grain.objects.create(name='Test Two-row', potential_gravity=Decimal('1.037'), color_lovibond=Decimal('2'))
        cls.c40 = Grain.objects.create(name='Test Crystal 40', potential_gravity=Decimal('1.034'), color_lovibond=Decimal('40'))
        cls.hop_a = Hop.objects.create(name='Test Hop A', alpha_acid_min=Decimal('9'), alpha_acid_max=Decimal('11'))
        cls.hop_b = Hop.objects.create(name='Test Hop B', alpha_acid_min=Decimal('5.5'), alpha_acid_max=Decimal('6.5'))
        cls.yeast = Yeast.objects.create(name='Test Yeast', attenuation_min=Decimal('74'), attenuation_max=Decimal('78'))
        cls.honey = Adjunct.objects.create(name='Test Honey', fermentable=True)

    def setUp(self):
        self.client.force_login(self.user)

    def detail_url(self, hops=True, adjunct=False, **fields):
        from django.urls import reverse # type: ignore
        recipe = Recipe.objects.create(**{
            'name': 'Ref', 'owner': self.user, 'batch_size': Decimal('5'), 'batch_unit': 'gal',
            'efficiency': Decimal('75'), 'boil_time': 60, 'yeast': self.yeast, **fields,
        })
        RecipeGrain.objects.create(recipe=recipe, grain=self.two_row, amount=Decimal('10'), unit='lb')
        RecipeGrain.objects.create(recipe=recipe, grain=self.c40, amount=Decimal('1'), unit='lb')
        if hops:
            RecipeHop.objects.create(recipe=recipe, hop=self.hop_a, amount=Decimal('1'), unit='oz', use='boil', time=60)
            RecipeHop.objects.create(recipe=recipe, hop=self.hop_b, amount=Decimal('0.5'), unit='oz', use='boil', time=15)
        if adjunct:
            RecipeAdjunct.objects.create(recipe=recipe, adjunct=self.honey, amount=Decimal('1'), unit='lb')
        return reverse('recipe_detail', args=[recipe.pk])

    def assertTile(self, response, label, value):
        self.assertContains(response, f'<div class="stat"><span class="stat-label">{label}</span>'
                                      f'<span class="stat-value">{value}</span></div>', html=True)

    def test_complete_recipe_shows_all_estimates_and_no_hint(self):
        response = self.client.get(self.detail_url())
        self.assertContains(response, 'Estimated from ingredients')
        for label, value in [('Est. OG', '1.061'), ('Est. FG', '1.015'), ('Est. ABV', '6.04%'),
                             ('Est. IBU', '36'), ('Est. Color', '8.2 SRM')]:
            with self.subTest(label=label):
                self.assertTile(response, label, value)
        self.assertNotContains(response, self.HINT)

    def test_zero_ibu_shows_zero(self):
        response = self.client.get(self.detail_url(hops=False))
        self.assertTile(response, 'Est. IBU', '0')
        self.assertNotContains(response, self.HINT)

    def test_fermentable_adjunct_shows_dashes_and_hint(self):
        response = self.client.get(self.detail_url(adjunct=True))
        for label in ('Est. OG', 'Est. FG', 'Est. ABV', 'Est. IBU'):
            with self.subTest(label=label):
                self.assertTile(response, label, '—')
        self.assertTile(response, 'Est. Color', '8.2 SRM')
        self.assertContains(response, self.HINT)

    def test_missing_batch_size_shows_dashes_and_hint(self):
        response = self.client.get(self.detail_url(batch_size=None))
        for label in ('Est. OG', 'Est. FG', 'Est. ABV', 'Est. IBU', 'Est. Color'):
            with self.subTest(label=label):
                self.assertTile(response, label, '—')
        self.assertContains(response, self.HINT)

    def test_estimates_add_no_queries(self):
        from unittest import mock
        url = self.detail_url()
        with CaptureQueriesContext(connection) as real:
            self.client.get(url)
        with mock.patch('brews.views.recipe_estimates', return_value=dict.fromkeys(['og', 'fg', 'abv', 'ibu', 'srm'])), \
                CaptureQueriesContext(connection) as stubbed:
            self.client.get(url)
        self.assertEqual(len(real), len(stubbed))


class RecipeEstimatesLiveTest(RecipeFormPostMixin, TestCase):
    """Live estimates on the recipe form and its estimate endpoint (#38)."""

    REFERENCE = ('1.061', '1.015', '6.04%', '36', '8.2 SRM')
    DASHES = ('—',) * 5

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='brewer', password='brewer-pass-123')
        cls.two_row = Grain.objects.create(name='Test Two-row', potential_gravity=Decimal('1.037'), color_lovibond=Decimal('2'))
        cls.c40 = Grain.objects.create(name='Test Crystal 40', potential_gravity=Decimal('1.034'), color_lovibond=Decimal('40'))
        cls.hop_a = Hop.objects.create(name='Test Hop A', alpha_acid_min=Decimal('9'), alpha_acid_max=Decimal('11'))
        cls.hop_b = Hop.objects.create(name='Test Hop B', alpha_acid_min=Decimal('5.5'), alpha_acid_max=Decimal('6.5'))
        cls.yeast = Yeast.objects.create(name='Test Yeast', attenuation_min=Decimal('74'), attenuation_max=Decimal('78'))

    def setUp(self):
        from django.urls import reverse # type: ignore
        self.reverse = reverse
        self.new_url = reverse('recipe_estimate')
        self.client.force_login(self.user)

    def grains(self, amount='10'):
        return [{'grain': str(self.two_row.pk), 'amount': amount, 'unit': 'lb'},
                {'grain': str(self.c40.pk), 'amount': '1', 'unit': 'lb'}]

    def hops(self):
        return [{'hop': str(self.hop_a.pk), 'amount': '1', 'unit': 'oz', 'use': 'boil', 'time': '60'},
                {'hop': str(self.hop_b.pk), 'amount': '0.5', 'unit': 'oz', 'use': 'boil', 'time': '15'}]

    def data(self, grains=None, hops=None, **fields):
        recipe_fields = {'batch_size': '5', 'batch_unit': 'gal', 'efficiency': '75', 'boil_time': '60',
                         'yeast': str(self.yeast.pk), 'yeast_amount': '', **fields}
        return self.post_data(grains=self.grains() if grains is None else grains,
                              hops=self.hops() if hops is None else hops, **recipe_fields)

    def assertTiles(self, response, values):
        for label, value in zip(('Est. OG', 'Est. FG', 'Est. ABV', 'Est. IBU', 'Est. Color'), values):
            with self.subTest(label=label):
                self.assertContains(response, f'<div class="stat"><span class="stat-label">{label}</span>'
                                              f'<span class="stat-value">{value}</span></div>', html=True)

    def counts(self):
        return (Recipe.objects.count(), RecipeGrain.objects.count(), RecipeHop.objects.count(),
                list(RecipeGrain.objects.order_by('pk').values_list('amount', flat=True)))

    def saved_recipe(self, owner=None):
        recipe = Recipe.objects.create(name='Saved', owner=owner or self.user, batch_size=Decimal('5'),
                                       batch_unit='gal', efficiency=Decimal('75'), boil_time=60, yeast=self.yeast)
        rows = [RecipeGrain.objects.create(recipe=recipe, grain=self.two_row, amount=Decimal('10'), unit='lb'),
                RecipeGrain.objects.create(recipe=recipe, grain=self.c40, amount=Decimal('1'), unit='lb'),
                RecipeHop.objects.create(recipe=recipe, hop=self.hop_a, amount=Decimal('1'), unit='oz', use='boil', time=60),
                RecipeHop.objects.create(recipe=recipe, hop=self.hop_b, amount=Decimal('0.5'), unit='oz', use='boil', time=15)]
        return recipe, rows

    def test_new_data_gives_reference_values_and_writes_nothing(self):
        before = self.counts()
        response = self.client.post(self.new_url, self.data())
        self.assertEqual(response.status_code, 200)
        self.assertTiles(response, self.REFERENCE)
        self.assertEqual(self.counts(), before)

    def test_blank_name_still_estimates(self):
        self.assertTiles(self.client.post(self.new_url, self.data(name='')), self.REFERENCE)

    def test_invalid_row_gives_dashes(self):
        grains = self.grains() + [{'grain': str(self.two_row.pk), 'amount': 'abc', 'unit': 'lb'}]
        self.assertTiles(self.client.post(self.new_url, self.data(grains=grains)), self.DASHES)

    def test_invalid_batch_size_gives_dashes(self):
        self.assertTiles(self.client.post(self.new_url, self.data(batch_size='abc')), self.DASHES)

    def test_edit_uses_changed_amount_and_ignores_deleted_row(self):
        recipe, (g1, g2, h1, h2) = self.saved_recipe()
        grains = [{'id': str(g1.pk), **self.grains(amount='12')[0]}, {'id': str(g2.pk), **self.grains()[1]}]
        hops = [{'id': str(h1.pk), **self.hops()[0]}, {'id': str(h2.pk), **self.hops()[1], 'DELETE': 'on'}]
        before = self.counts()
        response = self.client.post(self.reverse('recipe_estimate', args=[recipe.pk]),
                                    self.data(grains=grains, hops=hops, initial=2, grain_initial=2))
        self.assertEqual(response.status_code, 200)
        self.assertTiles(response, ('1.072', '1.017', '7.22%', '28', '8.6 SRM'))
        self.assertEqual(self.counts(), before)

    def test_other_users_recipe_is_404(self):
        other = User.objects.create_user(username='other', password='other-pass-123')
        recipe, _ = self.saved_recipe(owner=other)
        response = self.client.post(self.reverse('recipe_estimate', args=[recipe.pk]), self.data())
        self.assertEqual(response.status_code, 404)

    def test_get_is_405(self):
        self.assertEqual(self.client.get(self.new_url).status_code, 405)

    def test_login_required(self):
        self.client.logout()
        response = self.client.post(self.new_url, self.data())
        self.assertRedirects(response, f"{self.reverse('login')}?next={self.new_url}", fetch_redirect_response=False)

    def test_create_form_shows_dashes_and_endpoint(self):
        response = self.client.get(self.reverse('recipe_create'))
        self.assertContains(response, f'data-estimate-url="{self.new_url}"')
        self.assertContains(response, 'data-estimates')
        from django.templatetags.static import static # type: ignore
        self.assertContains(response, f'<script src="{static("brews/js/recipe-estimates.js")}"></script>')
        self.assertTiles(response, self.DASHES)

    def test_edit_form_shows_saved_estimates_and_endpoint(self):
        recipe, _ = self.saved_recipe()
        response = self.client.get(self.reverse('recipe_edit', args=[recipe.pk]))
        self.assertContains(response, f'data-estimate-url="{self.reverse("recipe_estimate", args=[recipe.pk])}"')
        self.assertTiles(response, self.REFERENCE)

    def test_failed_save_shows_submitted_estimates(self):
        response = self.client.post(self.reverse('recipe_create'), self.data(name=''))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Recipe.objects.exists())
        self.assertTiles(response, self.REFERENCE)
