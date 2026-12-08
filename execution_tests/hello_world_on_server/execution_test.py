import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import zmq
import socket
from spine_engine.server.engine_server import EngineServer, ServerSecurityModel
from spine_items.tool.utils import find_last_output_files
from spinetoolbox.config import PROJECT_ZIP_FILENAME
import faulthandler

faulthandler.enable()
faulthandler.dump_traceback_later(120, repeat=True)


class RunHelloWorldOnServer(unittest.TestCase):
    _root_path = Path(__file__).parent
    _tool_output_path = _root_path / ".spinetoolbox" / "items" / "simple_tool" / "output"
    _output_fname = "output_file.txt"
    _output_fpath = _root_path / _output_fname
    _zip_fname = PROJECT_ZIP_FILENAME + ".zip"
    _zip_fpath = _root_path.parent / _zip_fname
    _server_secfolder_path = _root_path / "server_secfolder"

    def make_cfg_file(self):
        """TODO: Make another one for the security enabled test."""
        cfg_text = f"""127.0.0.1
        {self.port}
        off
        ./some/path/that/does/not/matter
        """
        self.temp_cfg = self._root_path / "server_temp.cfg"
        with open(self.temp_cfg, "w") as f:
            f.write(cfg_text)

    def make_security_cfg_file(self):
        # Same as above but with different file name
        pass

    def setUp(self):
        """These tests fail intermittently on Windows at line

        frontend.bind(self.protocol + "://*:" + str(self.port))

        with error

        zmq.error.ZMQError: Address in use (addr='tcp://*:50002')

        """
        # TODO: To fix this. Get a free port and bind to it
        # self.port = self.get_free_port()
        # self.service = EngineServer("tcp",self.port, ServerSecurityModel.NONE,"")

        # TODO: Then also make a cfg file for the EngineClient that contains this port
        self.make_cfg_file()
        # TODO: Make another one for the security case
        self.make_security_cfg_file()
        # TODO: Update the cfg files that EngineClient reads

        print(f"setUp start: {self.id()}", flush=True)
        # Test if port 50002 is already bound by something else before we make an EngineServer() here
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", 50002))
            print("Port 50002 is free", flush=True)
        except OSError as e:
            print(f"Port 50002 already in use: {e}", flush=True)
        finally:
            s.close()

        test_name = self.id().split(".")[-1]
        if test_name == "test_execution_with_stonehouse_security":
            print("[security] before EngineServer", flush=True)
            try:
                self.service = EngineServer("tcp", 50002, ServerSecurityModel.STONEHOUSE, str(self._server_secfolder_path))
            except Exception:
                import traceback
                traceback.print_exc()
                raise
            print("[security] after EngineServer", flush=True)
        else:
            print("before EngineServer", flush=True)
            try:
                self.service = EngineServer("tcp", 50002, ServerSecurityModel.NONE, "")
            except Exception:
                import traceback
                traceback.print_exc()
                raise
            print("after EngineServer", flush=True)
        print("creating zmq context", flush=True)
        self.context = zmq.Context()
        print("creating dealer socket", flush=True)
        self.socket = self.context.socket(zmq.DEALER)
        self.socket.identity = "Worker1".encode("ascii")
        print("connecting dealer socket", flush=True)
        self.socket.connect("tcp://localhost:50002")
        print("creating pull socket", flush=True)
        self.pull_socket = self.context.socket(zmq.PULL)
        print("creating poller socket", flush=True)
        self.poller = zmq.Poller()
        print("registering poller to sockers", flush=True)
        self.poller.register(self.socket, zmq.POLLIN)
        self.poller.register(self.pull_socket, zmq.POLLIN)

    def tearDown(self):
        print("tearDown: service.close()", flush=True)
        self.service.close()
        print("tearDown: close dealer", flush=True)
        if not self.socket.closed:
            self.socket.setsockopt(zmq.LINGER, 0)
            self.socket.close()
        print("tearDown: close pull", flush=True)
        if not self.pull_socket.closed:
            self.pull_socket.setsockopt(zmq.LINGER, 0)
            self.pull_socket.close()
        print("tearDown: context.term()", flush=True)
        if not self.context.closed:
            self.context.term()
        print("tearDown: cleanup files", flush=True)
        if self._zip_fpath.exists():
            os.remove(self._zip_fpath)
        if self._output_fpath.exists():
            os.remove(self._output_fpath)
        if self._tool_output_path.exists():
            shutil.rmtree(self._tool_output_path)
        print("tearDown: complete", flush=True)

    def get_free_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def _run_execution(self, cfg_file):
        print("starting subprocess", flush=True)
        try:
            completed = subprocess.run(
                (
                    sys.executable,
                    "-m",
                    "spinetoolbox",
                    "--execute-only",
                    "--execute-remotely",
                    cfg_file,
                    str(self._root_path),
                ),
                timeout=60,
                capture_output=True,
                text=True,
            )
            print(f"subprocess finished rc={completed.returncode}")
        except subprocess.TimeoutExpired as e:
            self.fail(f"hello_world_on_server timeout after {e.timeout}s\n"
                      f"stdout:\n{e.stdout}\nstderr:\n{e.stderr}")
        if completed.returncode != 0:
            print("SUBPROCESS STDOUT:", flush=True)
            print(completed.stdout, flush=True)
            print("SUBPROCESS STDERR:", flush=True)
            print(completed.stderr, flush=True)
        self.assertEqual(
            completed.returncode,0, msg=f"\nSTDOUT:\n{completed.stdout}\n\nSTDERR:\n{completed.stderr}",
        )

    def test_execution(self):
        print(f"[test_execution] before _run_execution", flush=True)
        self._run_execution("server.cfg")
        print(f"[test_execution] before check_output_file_contents", flush=True)
        self.check_output_file_contents()
        print(f"[test_execution] test body complete", flush=True)

    def test_execution_with_stonehouse_security(self):
        print(f"[test_execution_with_stonehouse_security] before _run_execution", flush=True)
        self._run_execution("server_secure.cfg")
        print(f"[test_execution_with_stonehouse_security] before check_output_file_contents", flush=True)
        self.check_output_file_contents()
        print(f"[test_execution_with_stonehouse_security] test body complete", flush=True)

    def check_output_file_contents(self):
        """Finds the directory where the output file has been downloaded from the server and checks the contents."""
        a = find_last_output_files([self._output_fname], str(self._tool_output_path))
        output_fpath = a[self._output_fname][0]
        with open(output_fpath) as ofile:
            lines = ofile.readlines()
        text = ""
        for l in lines:
            text += l.strip() + " "
        text = text.strip()
        self.assertEqual("Hello! World!", text)


if __name__ == "__main__":
    unittest.main()
