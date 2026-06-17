import doctest
import terrafab.management.command_utils


def load_tests(loader, tests, ignore):
    tests.addTests(doctest.DocTestSuite(terrafab.management.command_utils))
    return tests
