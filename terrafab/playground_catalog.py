PLAYGROUND_ENDPOINT_GROUPS = [
    {
        'id': 'quota',
        'title': 'Quota',
        'endpoints': [
            {
                'id': 'quota',
                'title': 'Current usage',
                'description': 'Does not count against your limit.',
                'method': 'GET',
                'path': '/quota',
                'fields': [],
                'quick': True,
            },
        ],
    },
    {
        'id': 'metadata',
        'title': 'Metadata',
        'endpoints': [
            {
                'id': 'generations',
                'title': 'List generations',
                'method': 'GET',
                'path': '/generations',
                'fields': [],
                'quick': True,
            },
            {
                'id': 'types',
                'title': 'List types',
                'method': 'GET',
                'path': '/types',
                'fields': [],
                'quick': True,
            },
        ],
    },
    {
        'id': 'postcode',
        'title': 'Postcode',
        'endpoints': [
            {
                'id': 'postcode',
                'title': 'Lookup postcode',
                'method': 'GET',
                'path': '/postcode/{postcode}',
                'fields': [
                    {'name': 'postcode', 'label': 'Postcode', 'placeholder': '00100', 'sample': 'postcode'},
                ],
                'note': 'Use HTML or .map.html format to see the postcode on a map.',
            },
            {
                'id': 'postcode-partial',
                'title': 'Partial postcode',
                'method': 'GET',
                'path': '/postcode/partial/{postcode}',
                'fields': [
                    {'name': 'postcode', 'label': 'Partial postcode', 'placeholder': '001', 'sample': 'postcode_partial'},
                ],
            },
            {
                'id': 'nearest',
                'title': 'Nearest postcode to point',
                'method': 'GET',
                'path': '/nearest/{srid}/{x},{y}',
                'fields': [
                    {'name': 'srid', 'label': 'SRID', 'placeholder': '4326', 'default': '4326', 'sample': 'srid'},
                    {'name': 'x', 'label': 'X / longitude', 'placeholder': '36.8219', 'sample': 'x'},
                    {'name': 'y', 'label': 'Y / latitude', 'placeholder': '-1.2921', 'sample': 'y'},
                ],
            },
        ],
    },
    {
        'id': 'area',
        'title': 'Area',
        'endpoints': [
            {
                'id': 'area',
                'title': 'Area by ID',
                'method': 'GET',
                'path': '/area/{area_id}',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
                'note': 'Use HTML or .map.html to see the area on a map (polygon or linked postcode).',
            },
            {
                'id': 'area-example-postcode',
                'title': 'Example postcode for area',
                'method': 'GET',
                'path': '/area/{area_id}/example_postcode',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
                'note': 'Use HTML or .map.html to show the area boundary and example postcode on a map.',
            },
            {
                'id': 'area-geometry',
                'title': 'Area geometry summary',
                'method': 'GET',
                'path': '/area/{area_id}/geometry',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-geojson',
                'title': 'Area polygon (GeoJSON)',
                'method': 'GET',
                'path': '/area/{area_id}.geojson',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
                'fixed_format': True,
            },
            {
                'id': 'area-kml',
                'title': 'Area polygon (KML)',
                'method': 'GET',
                'path': '/area/{area_id}.kml',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
                'fixed_format': True,
            },
            {
                'id': 'area-wkt',
                'title': 'Area polygon (WKT)',
                'method': 'GET',
                'path': '/area/{area_id}.wkt',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
                'fixed_format': True,
            },
            {
                'id': 'area-children',
                'title': 'Child areas',
                'method': 'GET',
                'path': '/area/{area_id}/children',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-covers',
                'title': 'Areas covered by this area',
                'method': 'GET',
                'path': '/area/{area_id}/covers',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-covered',
                'title': 'Areas covering this area',
                'method': 'GET',
                'path': '/area/{area_id}/covered',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-touches',
                'title': 'Touching areas',
                'method': 'GET',
                'path': '/area/{area_id}/touches',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-overlaps',
                'title': 'Overlapping areas',
                'method': 'GET',
                'path': '/area/{area_id}/overlaps',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-coverlaps',
                'title': 'Coverlapping areas',
                'method': 'GET',
                'path': '/area/{area_id}/coverlaps',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
            {
                'id': 'area-intersects',
                'title': 'Intersecting areas',
                'method': 'GET',
                'path': '/area/{area_id}/intersects',
                'fields': [
                    {'name': 'area_id', 'label': 'Area ID', 'placeholder': '123', 'sample': 'area_id'},
                ],
            },
        ],
    },
    {
        'id': 'point',
        'title': 'Point',
        'endpoints': [
            {
                'id': 'point-latlon',
                'title': 'Point lookup (lat/lon)',
                'method': 'GET',
                'path': '/point/latlon/{lat},{lon}',
                'fields': [
                    {'name': 'lat', 'label': 'Latitude', 'placeholder': '-1.2921', 'sample': 'lat'},
                    {'name': 'lon', 'label': 'Longitude', 'placeholder': '36.8219', 'sample': 'lon'},
                    {'name': 'box', 'label': 'Include bounding box', 'type': 'checkbox', 'suffix': '/box'},
                ],
            },
            {
                'id': 'point-srid',
                'title': 'Point lookup (SRID)',
                'method': 'GET',
                'path': '/point/{srid}/{x},{y}',
                'fields': [
                    {'name': 'srid', 'label': 'SRID', 'placeholder': '4326', 'default': '4326', 'sample': 'srid'},
                    {'name': 'x', 'label': 'X', 'placeholder': '36.8219', 'sample': 'x'},
                    {'name': 'y', 'label': 'Y', 'placeholder': '-1.2921', 'sample': 'y'},
                    {'name': 'box', 'label': 'Include bounding box', 'type': 'checkbox', 'suffix': '/box'},
                ],
            },
            {
                'id': 'point-osgb',
                'title': 'Point lookup (OSGB)',
                'method': 'GET',
                'path': '/point/osgb/{e},{n}',
                'fields': [
                    {'name': 'e', 'label': 'Easting', 'placeholder': '400000'},
                    {'name': 'n', 'label': 'Northing', 'placeholder': '300000'},
                    {'name': 'box', 'label': 'Include bounding box', 'type': 'checkbox', 'suffix': '/box'},
                ],
            },
        ],
    },
    {
        'id': 'areas',
        'title': 'Areas',
        'endpoints': [
            {
                'id': 'areas-by-type',
                'title': 'Areas by type',
                'method': 'GET',
                'path': '/areas/{type}',
                'fields': [
                    {'name': 'type', 'label': 'Type code', 'placeholder': 'CTY', 'sample': 'type'},
                ],
            },
            {
                'id': 'areas-by-ids',
                'title': 'Areas by IDs',
                'method': 'GET',
                'path': '/areas/{area_ids}',
                'fields': [
                    {'name': 'area_ids', 'label': 'Area IDs (comma-separated)', 'placeholder': '1,2,3', 'sample': 'area_ids'},
                ],
            },
            {
                'id': 'areas-geometry',
                'title': 'Geometry summary for areas',
                'method': 'GET',
                'path': '/areas/{area_ids}/geometry',
                'fields': [
                    {'name': 'area_ids', 'label': 'Area IDs (comma-separated)', 'placeholder': '1,2,3', 'sample': 'area_ids'},
                ],
            },
            {
                'id': 'areas-geojson',
                'title': 'Areas polygon (GeoJSON)',
                'method': 'GET',
                'path': '/areas/{area_ids}.geojson',
                'fields': [
                    {'name': 'area_ids', 'label': 'Area IDs (comma-separated)', 'placeholder': '1,2,3', 'sample': 'area_ids'},
                ],
                'fixed_format': True,
            },
            {
                'id': 'areas-by-name',
                'title': 'Areas by name prefix',
                'method': 'GET',
                'path': '/areas/{name}',
                'fields': [
                    {'name': 'name', 'label': 'Name prefix', 'placeholder': 'Nairobi', 'sample': 'name'},
                ],
            },
        ],
    },
    {
        'id': 'code',
        'title': 'Code',
        'endpoints': [
            {
                'id': 'code-lookup',
                'title': 'Area by code',
                'method': 'GET',
                'path': '/code/{code_type}/{code_value}',
                'fields': [
                    {'name': 'code_type', 'label': 'Code type', 'placeholder': 'osm_rel', 'sample': 'code_type'},
                    {'name': 'code_value', 'label': 'Code value', 'placeholder': '12345', 'sample': 'code_value'},
                ],
                'note': 'Redirects to the matching area URL.',
            },
        ],
    },
]

PLAYGROUND_QUERY_PARAMS = [
    {'name': 'generation', 'label': 'Generation', 'input': 'generation'},
    {'name': 'min_generation', 'label': 'Min generation', 'input': 'generation'},
    {'name': 'max_generation', 'label': 'Max generation', 'input': 'generation'},
    {'name': 'type', 'label': 'Type filter', 'placeholder': 'CTY,WRD'},
    {'name': 'country', 'label': 'Country', 'placeholder': 'KE'},
    {'name': 'within', 'label': 'Within (distance)', 'placeholder': ''},
]
