import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("local_services.py")
SPEC = importlib.util.spec_from_file_location("rdes_local_services", MODULE_PATH)
local_services = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local_services)


class ConnectorCredentialKeyTest(unittest.TestCase):
    def test_generates_private_stable_key_and_reuses_it(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            env = {}
            first = local_services.connector_credential_key(env, runtime)
            second_env = {}
            second = local_services.connector_credential_key(second_env, runtime)

            self.assertRegex(first, r"^[0-9a-f]{64}$")
            self.assertEqual(first, second)
            self.assertEqual(first, env["DRILLING_CONNECTOR_CREDENTIAL_KEY"])
            self.assertEqual(first, second_env["DRILLING_CONNECTOR_CREDENTIAL_KEY"])
            if os.name == "posix":
                self.assertEqual(0o600, (runtime / "connector-credential-key").stat().st_mode & 0o777)

    def test_valid_external_key_is_used_without_persisting_it(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            env = {"DRILLING_CONNECTOR_CREDENTIAL_KEY": "A" * 64}

            key = local_services.connector_credential_key(env, runtime)

            self.assertEqual("a" * 64, key)
            self.assertFalse((runtime / "connector-credential-key").exists())

    def test_matching_external_key_repairs_saved_file_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            saved = runtime / "connector-credential-key"
            saved.write_text("a" * 64)
            if os.name == "posix":
                saved.chmod(0o644)

            local_services.connector_credential_key(
                {"DRILLING_CONNECTOR_CREDENTIAL_KEY": "a" * 64}, runtime
            )

            if os.name == "posix":
                self.assertEqual(0o600, saved.stat().st_mode & 0o777)

    def test_invalid_or_changed_key_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp)
            with self.assertRaises(RuntimeError):
                local_services.connector_credential_key({"DRILLING_CONNECTOR_CREDENTIAL_KEY": "bad"}, runtime)

            local_services.connector_credential_key({}, runtime)
            with self.assertRaises(RuntimeError):
                local_services.connector_credential_key(
                    {"DRILLING_CONNECTOR_CREDENTIAL_KEY": "f" * 64}, runtime
                )


if __name__ == "__main__":
    unittest.main()
