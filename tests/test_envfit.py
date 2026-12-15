"""Envelope fit (Tools > Envelope Fit), e.g. hydrogen/deuterium exchange."""

import numpy
import pytest

from mspy.mod_envfit import envfit
from mspy.obj_compound import compound


def test_recovers_deuterium_exchange_mixture():
    # 60 % unlabelled, 30 % one deuterium, 10 % two deuteria
    mixture = {0: 0.6, 1: 0.3, 2: 0.1}

    # merge each isotope pattern into nominal-mass bins, as a low
    # resolution instrument would see it
    bins = {}
    for exchanged, weight in mixture.items():
        formula = 'C20H%dN5O6H{2}%d' % (30 - exchanged, exchanged) if exchanged else 'C20H30N5O6'
        for mz, intensity in compound(formula).pattern(fwhm=0.05, charge=1):
            key = round(mz)
            moment, total = bins.get(key, (0.0, 0.0))
            bins[key] = (moment + mz * weight * intensity, total + weight * intensity)
    points = numpy.array([(moment / total, total) for key, (moment, total) in sorted(bins.items())])

    fit = envfit('C20H30N5O6', charge=1, scales=[0, 1, 2, 3], loss='H', gain='H{2}')
    assert fit.topoints(points, fwhm=0.05)

    for exchanged, weight in mixture.items():
        assert fit.ncomposition[exchanged] == pytest.approx(weight, abs=0.01)
    assert fit.ncomposition[3] == pytest.approx(0.0, abs=0.01)
