from importlib.metadata import PackageNotFoundError
import unittest
from unittest.mock import patch

import predictor


class ModelRuntimeTests(unittest.TestCase):
    def test_cpu_distribution_satisfies_the_xgboost_version_check(self):
        def distribution_version(name):
            if name == 'xgboost':
                raise PackageNotFoundError(name)
            self.assertEqual(name, 'xgboost-cpu')
            return predictor.xgboost.__version__
        with patch.object(predictor, 'version', side_effect=distribution_version):
            self.assertEqual(predictor._model_library_version('xgboost'), predictor.xgboost.__version__)

    def test_mismatched_module_and_distribution_are_rejected(self):
        with patch.object(predictor, 'version', return_value='0.0.0'):
            with self.assertRaisesRegex(RuntimeError, 'different versions'):
                predictor._model_library_version('xgboost')

    def test_missing_other_model_packages_are_not_hidden(self):
        with patch.object(predictor, 'version', side_effect=PackageNotFoundError('scikit-learn')):
            with self.assertRaises(PackageNotFoundError):
                predictor._model_library_version('scikit-learn')


if __name__ == '__main__':
    unittest.main()
