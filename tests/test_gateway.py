from email.message import Message
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
from threading import Thread
from urllib.request import Request, urlopen

from reachlag.gateway._requests import decode_document, parse_bind, read_data
from reachlag.gateway.service import handler_for, respond
from reachlag.gates import EXAMPLE
from case import RiverCase


class TestGateway(RiverCase):
    def test_http_roundtrip_writes_load_and_reads_query_number(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self.work)) as server:
            worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
            worker.start()
            try:
                origin = f'http://127.0.0.1:{server.server_port}'
                request = Request(origin + '/api/load', json.dumps(EXAMPLE).encode(), {'Content-Type':'application/json'})
                with urlopen(request, timeout=2) as connection:
                    self.assertEqual(json.load(connection)['coverage']['upstream']['recorded'], 4)
                with urlopen(origin + '/api/worksheet?survey=creek&station=upstream&first=2&last=3', timeout=2) as connection:
                    self.assertEqual(json.load(connection)['readings'], [[2, 14], [3, 5]])
            finally:
                server.shutdown()
                worker.join(2)
        self.assertTrue(self.location.is_file())

    def test_health_and_discovery_do_not_create_state(self):
        self.assertEqual(respond(self.work, 'GET', '/healthz').value, {'status':'ok','service':'reachlag'})
        available = respond(self.work, 'GET', '/routes?method=POST').value['paths']
        self.assertIn('/api/fit', available)
        self.assertNotIn('/api/trace', available)
        specific = respond(self.work, 'GET', '/routes?action=worksheet').value
        self.assertEqual(specific['numeric_query_fields'], ['first','last'])
        self.assertEqual(specific['payload'], 'query')
        self.assertFalse(self.location.exists())

    def test_write_and_read_arguments_cannot_be_ambiguously_mixed(self):
        wrong = respond(self.work, 'POST', '/api/load?survey=ignored', EXAMPLE)
        duplicate = respond(self.work, 'GET', '/api/worksheet?survey=creek&survey=flatbank')
        bad_numeric = respond(self.work, 'GET', '/api/worksheet?survey=creek&first=five')
        self.assertEqual([entry.status for entry in [wrong, duplicate, bad_numeric]], [400, 400, 400])
        self.assertIn('more than once', duplicate.value['error'])
        self.assertFalse(self.location.exists())

    def test_http_status_tracks_domain_and_method(self):
        self.assertEqual(respond(self.work, 'GET', '/api/load').status, 405)
        self.assertEqual(respond(self.work, 'GET', '/api/unknown').status, 404)
        self.assertEqual(respond(self.work, 'GET', '/api/worksheet?survey=missing').status, 404)
        self.install()
        changed = {**EXAMPLE, 'upstream': [[9, 1]]}
        self.assertEqual(respond(self.work, 'POST', '/api/load', changed).status, 409)

    def test_json_reader_respects_exact_byte_count_and_unicode(self):
        text = '{"name":"闸口"}'.encode()
        headers = Message()
        headers['Content-Length'] = str(len(text))
        headers['Content-Type'] = 'application/json; charset=utf-8'
        data = BytesIO(text + b'rest')
        self.assertEqual(read_data(headers, data), {'name':'闸口'})
        self.assertEqual(data.read(), b'rest')
        with self.assertRaisesRegex(ValueError, 'ended before'):
            read_data(headers, BytesIO(text[:-1]))
        with self.assertRaisesRegex(ValueError, 'more than once'):
            decode_document('{"minute":1,"minute":2}')

    def test_host_and_port_validation_guards_actual_bind(self):
        self.assertEqual(parse_bind('127.0.0.1', 42)[1], ('127.0.0.1', 42))
        self.assertNotEqual(parse_bind('::1', 42)[0], parse_bind('127.0.0.1', 42)[0])
        for host, port in (('', 42), ('with space', 42), ('localhost', -1), ('localhost', True)):
            with self.subTest(host=host, port=port), self.assertRaisesRegex(ValueError, 'listener'):
                parse_bind(host, port)
