import io
import logging

from django import forms
from django.core.exceptions import ValidationError
from django.shortcuts import render

from terrafab.models import Generation
from terrafab.osm_import import core
from terrafab.osm_import.validation import (
    StagingNotReady,
    build_ogr2ogr_command,
    fetch_staging_status,
    fetch_staging_summary,
    format_staging_summary,
    staging_not_ready_message,
)


class Form(forms.Form):
    commit = forms.BooleanField(
        label='Commit changes',
        help_text='Uncheck for a trial run that reports counts without saving.',
        required=False,
    )
    generation = forms.ModelChoiceField(
        queryset=Generation.objects.none(),
        required=False,
        help_text=(
            'Generation to import into. Imports require an inactive generation; '
            'create one below if the list is empty.'
        ),
    )
    new_generation_description = forms.CharField(
        required=False,
        help_text=(
            'Optional. Creates a new inactive generation when submitted '
            '(only if no inactive generation already exists).'
        ),
    )
    country_code = forms.CharField(
        required=False,
        help_text='Optional ISO country filter, e.g. KE.',
    )
    min_admin_level = forms.IntegerField(
        required=False,
        min_value=2,
        help_text='Optional minimum OSM admin level.',
    )
    max_admin_level = forms.IntegerField(
        required=False,
        min_value=2,
        help_text='Optional maximum OSM admin level.',
    )
    activate_generation = forms.BooleanField(
        required=False,
        help_text='Activate the selected generation after a successful committed import.',
    )
    replace_geometry = forms.BooleanField(
        initial=True,
        required=False,
        help_text='Replace geometry for matched areas during a committed import.',
    )
    validate_only = forms.BooleanField(
        label='Validate staging only',
        required=False,
        help_text='Report staging counts without importing.',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['generation'].queryset = Generation.objects.all().order_by('-id')
        self.fields['generation'].label_from_instance = _generation_label
        pending = Generation.objects.new()
        if pending is not None:
            self.fields['generation'].initial = pending.pk

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('activate_generation') and not cleaned.get('commit'):
            raise ValidationError('Activate generation requires commit to be enabled.')

        new_description = (cleaned.get('new_generation_description') or '').strip()
        generation = cleaned.get('generation')
        if new_description:
            existing_pending = Generation.objects.new()
            if existing_pending and (
                generation is None or generation.pk != existing_pending.pk
            ):
                raise ValidationError(
                    'An inactive generation already exists; select it or leave '
                    'the new description blank.'
                )
            if not existing_pending:
                generation = Generation.objects.create(
                    description=new_description,
                    active=False,
                )
                cleaned['generation'] = generation

        if not cleaned.get('validate_only') and cleaned.get('generation') is None:
            raise ValidationError(
                'Select a generation or provide a new generation description.'
            )

        if not cleaned.get('validate_only'):
            parameters = self.as_parameters()
            err = parameters.validate()
            if err:
                raise ValidationError(err)
        return cleaned

    def as_parameters(self):
        country_code = (self.cleaned_data.get('country_code') or '').strip().upper() or None
        return core.Parameters(
            commit=bool(self.cleaned_data.get('commit')),
            generation=self.cleaned_data.get('generation'),
            country_code=country_code,
            min_admin_level=self.cleaned_data.get('min_admin_level'),
            max_admin_level=self.cleaned_data.get('max_admin_level'),
            activate_generation=bool(self.cleaned_data.get('activate_generation')),
            replace_geometry=bool(self.cleaned_data.get('replace_geometry')),
        )


def _generation_label(generation):
    status = 'active' if generation.active else 'inactive'
    return 'Generation %s (%s) — %s' % (generation.pk, status, generation.description)


def stream_logger():
    stream = io.StringIO()
    logger = logging.getLogger('terrafab.osm_import')
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler(stream)
    logger.handlers = []
    logger.addHandler(handler)
    return stream, logger


def view(request):
    form = Form(request.POST or None)
    staging_summary = None
    error_message = None
    logs = ''

    if form.is_valid():
        parameters = form.as_parameters()
        stream, logger = stream_logger()
        try:
            if form.cleaned_data.get('validate_only'):
                staging_summary = fetch_staging_summary(
                    country_code=parameters.country_code,
                    min_admin_level=parameters.min_admin_level,
                    max_admin_level=parameters.max_admin_level,
                )
                logger.info(format_staging_summary(staging_summary))
            else:
                core.run(parameters, logger=logger)
        except (core.Error, StagingNotReady) as exc:
            error_message = str(exc)
        except Exception as exc:
            error_message = '%s: %s' % (type(exc).__name__, exc)
        logs = stream.getvalue()
        if not form.cleaned_data.get('validate_only'):
            return render(
                request,
                'terrafab/import-osm-africa/result.html',
                {
                    'parameters': str(parameters),
                    'logs': logs,
                    'error_message': error_message,
                    'trial_run': not parameters.commit,
                },
            )
        return render(
            request,
            'terrafab/import-osm-africa/result.html',
            {
                'parameters': 'validate_only=True',
                'logs': logs,
                'error_message': error_message,
                'trial_run': True,
                'staging_summary': staging_summary,
            },
        )

    staging_status = fetch_staging_status()
    return render(
        request,
        'terrafab/import-osm-africa/form.html',
        {
            'form': form,
            'staging_status': staging_status,
            'staging_setup_message': staging_not_ready_message(),
            'ogr2ogr_command': build_ogr2ogr_command('kenya-latest.osm.pbf'),
        },
    )
