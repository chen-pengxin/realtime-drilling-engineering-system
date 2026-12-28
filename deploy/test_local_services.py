import importlib.util
import base64
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("local_services.py")
SPEC = importlib.util.spec_from_file_location("rdes_local_services", MODULE_PATH)
local_services = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local_services)


class ConnectorCredentialKeyTest(unittest.TestCase):
    def test_local_sqlite_roots_survive_start_without_replacing_existing_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime=Path(temp);published=runtime/'published';published.mkdir()
            path=runtime/'connector-sqlite-roots.json'
            import json
            path.write_text(json.dumps([str(published)]))
            env={'DRILLING_SQLITE_ROOT':str(runtime/'uploads'),'DRILLING_SQLITE_EXTRA_ROOTS':str(runtime/'other')}
            local_services.connector_sqlite_roots(env,runtime)
            self.assertEqual(str(runtime/'uploads'),env['DRILLING_SQLITE_ROOT'])
            self.assertEqual([str(runtime/'other'),str(published.resolve())],env['DRILLING_SQLITE_EXTRA_ROOTS'].split(os.pathsep))
            for invalid in (['/'],[str(runtime/'absent')],'invalid',[1]):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):local_services.connector_sqlite_roots({},runtime)

    def test_split_roles_keep_state_owners_and_direct_planning_to_collision(self):
        source={'DRILLING_SERVICE_TOKEN':'private-test','TRAINING_STATE_FILE':'training.json',
                'PREDICTION_STATE_FILE':'prediction.json','TRAINING_QUEUE_ENABLED':'true'}
        rows=local_services.role_commands(source)
        self.assertEqual(6,len(rows))
        self.assertEqual(6,len({row[1][-1] for row in rows}))
        self.assertEqual('training.json',source['TRAINING_STATE_FILE'])
        for name,command,cwd,signature,env in rows:
            role=env['DRILLING_SERVICE_ROLE']
            self.assertEqual('http://127.0.0.1:8000',env['DRILLING_COLLISION_URL'])
            self.assertEqual(role=='training',bool(env['TRAINING_STATE_FILE']))
            self.assertEqual(role=='prediction',bool(env['PREDICTION_STATE_FILE']))
            self.assertEqual(source['DRILLING_SERVICE_TOKEN'],env['DRILLING_SERVICE_TOKEN'])
            self.assertTrue(cwd.is_relative_to(local_services.ROOT))
        with self.assertRaises(ValueError):local_services.role_commands(source,{'collision':8000,'planning':8000})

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


class ManagedServiceRestartTest(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix', 'managed process groups require POSIX')
    def test_worker_restarts_a_service_after_it_exits(self):
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / 'starts.txt'
            log_path = Path(temp) / 'service.log'
            command = [
                sys.executable,
                '-c',
                "from pathlib import Path; import sys,time; p=Path(sys.argv[1]); "
                "p.write_text(p.read_text()+'x' if p.exists() else 'x'); time.sleep(.1)",
                str(marker),
            ]
            config = base64.urlsafe_b64encode(json.dumps({
                'command': command,
                'cwd': temp,
                'log': str(log_path),
            }).encode()).decode()
            worker = subprocess.Popen(
                [sys.executable, str(MODULE_PATH), 'worker', config],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if marker.exists() and len(marker.read_text()) >= 2:
                        break
                    time.sleep(.1)
                self.assertTrue(marker.exists())
                self.assertGreaterEqual(len(marker.read_text()), 2)
            finally:
                if worker.poll() is None:
                    os.killpg(worker.pid, signal.SIGTERM)
                    worker.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
