from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reachlag.gates import EXAMPLE, FLAT, PEAK
from reachlag.workspace import Workbench, demonstration


class RiverCase(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.location = Path(sandbox.name) / 'warnings.json'
        self.work = Workbench(self.location)

    def install(self, document=EXAMPLE):
        return self.work.execute('load', deepcopy(document))

    def fit(self, survey='creek', lags=(1, 2, 3), name='spring'):
        return self.work.execute('fit', {'survey': survey, 'lags': list(lags), 'run': name})

    def fitted(self):
        self.install()
        return self.fit()

    def reserve(self, name='first-warning', **overrides):
        return self.work.execute('reserve', {'reservation': name, 'run': 'spring', **PEAK, **overrides})

    def start(self):
        return demonstration(self.work)

    def handover(self, key='morning'):
        return self.work.execute('handover', {'assignment': key})
