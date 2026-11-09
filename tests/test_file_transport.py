"""Transport checks with a simulated responder; these do not validate 1C."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "upstream-1c_mcp"))
from src.py_server.transport import FileTransport


class FileTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip_with_onec_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            transport = FileTransport(directory, poll_interval=0.01, timeout=2)

            async def responder():
                incoming = Path(directory) / "in"
                while not list(incoming.glob("*.json")):
                    await asyncio.sleep(0.01)
                request = next(incoming.glob("*.json"))
                payload = json.loads(request.read_text(encoding="utf-8"))
                response = {"jsonrpc": "2.0", "id": payload["id"], "result": {"text": "Номенклатура"}}
                (Path(directory) / "out" / request.name).write_text(
                    json.dumps(response, ensure_ascii=False), encoding="utf-8-sig"
                )
                request.unlink()

            async with asyncio.timeout(3):
                result, _ = await asyncio.gather(
                    transport.send('{"jsonrpc":"2.0","id":7,"method":"tools/list"}'),
                    responder(),
                )
            self.assertEqual(json.loads(result)["result"]["text"], "Номенклатура")
            self.assertFalse(list((Path(directory) / "out").glob("*.json")))

    async def test_missing_agent_times_out(self):
        with tempfile.TemporaryDirectory() as directory:
            transport = FileTransport(directory, poll_interval=0.01, timeout=0.05)
            with self.assertRaises(TimeoutError):
                await transport.send('{"jsonrpc":"2.0","id":8,"method":"tools/list"}')
            self.assertFalse(list((Path(directory) / "in").glob("*.json")))


if __name__ == "__main__":
    unittest.main()
