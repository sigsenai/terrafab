from setuptools import setup, find_packages
from functools import reduce
import os
import sys

file_dir = os.path.abspath(os.path.dirname(__file__))


static_dir = os.path.join(file_dir, 'terrafab', 'static', 'terrafab')
sass_dir = os.path.join(static_dir, 'sass')
sass_mtime = reduce(max, (os.stat(os.path.join(root, f)).st_mtime
                    for root, dirs, files in os.walk(sass_dir)
                    for f in files))
css_file = os.path.join(static_dir, 'css', 'terrafab.css')
try:
    css_mtime = os.stat(css_file).st_mtime
except OSError:
    css_mtime = 0

packaging = 0
for arg in sys.argv:
    if arg == 'sdist' or 'bdist' in arg:
        packaging = 1
    if arg == 'upload':
        packaging = 2
        break

if css_mtime < sass_mtime and packaging:
    if packaging > 1:
        raise Exception("Make sure the CSS is up-to-date and compiled before packaging.")
    print("** Make sure the CSS is up-to-date and compiled before packaging. **")


def read_file(filename):
    filepath = os.path.join(file_dir, filename)
    return open(filepath).read()


setup(
    name='django-terrafab',
    version='3.0',
    description=(
        'A web service for mapping postcodes and points to current or past '
        'administrative area information and polygons.'),
    long_description=read_file('README.rst'),
    author='mySociety',
    author_email='terrafab@mysociety.org',
    url='https://github.com/mysociety/terrafab',
    license='LICENSE.txt',
    packages=find_packages(exclude=['project']),
    scripts=['bin/terrafab_make_css'],
    include_package_data=True,
    install_requires=[
        'Django >= 4.2, <6.0',
        'celery[redis] >= 5.3',
        'django-allauth[mfa] >= 65.0, <66.0',
        'django-reversion >= 6.3, <7.0',
        'dj-stripe >= 2.9',
        'libsass >= 0.13.3',
        'PyJWT >= 2.0',
        'pylibmc',
        'psycopg2',
        'PyYAML',
        'Shapely',
        'stripe',
        'uk-postcode-utils',
    ],
    classifiers=[
        'Development Status :: 5 - Production/Stable',
        'Environment :: Web Environment',
        'Framework :: Django',
        'License :: OSI Approved :: GNU Affero General Public License v3',
        'Intended Audience :: Developers',
        'Programming Language :: Python',
        'Programming Language :: Python :: 2',
        'Programming Language :: Python :: 3',
        'Topic :: Database :: Front-Ends',
        'Topic :: Internet :: WWW/HTTP',
        'Topic :: Scientific/Engineering :: GIS',
    ],

    zip_safe=False,  # So that easy_install doesn't make an egg
)
