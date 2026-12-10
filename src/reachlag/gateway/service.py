"""Serve shift workbench actions over local HTTP."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..ledger.contracts import Collision, Missing
from ._requests import parse_bind, query_numbers, read_data, route_target
from .contracts import Response


def respond(workbench, method, target, body=None):
    try:
        path, query = route_target(target)
        if path == '/healthz' and method == 'GET' and not query:
            return Response(200, {'status': 'ok', 'service': 'reachlag'})
        if path == '/routes' and method == 'GET':
            return Response(200, describe(workbench, query))
        rule = next((rule for rule in workbench.endpoints if rule.path == path), None)
        if rule is None:
            return Response(404, {'error': 'unknown station endpoint'})
        if rule.method != method:
            return Response(405, {'error': f'use {rule.method}'})
        if method == 'POST' and query:
            raise ValueError('write arguments belong in the JSON body')
        payload = query_numbers(query, rule.integers) if method == 'GET' else body
        return Response(200, workbench.execute(rule.name, payload))
    except Collision as error:
        return Response(409, {'error': str(error)})
    except Missing as error:
        return Response(404, {'error': str(error)})
    except (ValueError, UnicodeError) as error:
        return Response(400, {'error': str(error)})


def handler_for(workbench):
    class ShiftHandler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return None

        def dispatch(self):
            try:
                body = read_data(self.headers, self.rfile) if self.command == 'POST' else None
                answer = respond(workbench, self.command, self.path, body)
            except (ValueError, UnicodeError) as error:
                answer = Response(400, {'error': str(error)})
            data = answer.json()
            self.send_response(answer.status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = dispatch

    return ShiftHandler


def listen(workbench, host, port):
    family, address = parse_bind(host, port)

    class BoundNotebook(ThreadingHTTPServer):
        address_family = family

    with BoundNotebook(address, handler_for(workbench)) as server:
        server.serve_forever(poll_interval=0.1)


def routes_for_method(workbench, method):
    return {
        'method': method,
        'paths': [rule.path for rule in workbench.endpoints if rule.method == method],
    }


def describe(workbench, target):
    if set(target) == {'method'}:
        if target['method'] not in ('GET', 'POST'):
            raise ValueError('route filter must be GET or POST')
        return routes_for_method(workbench, target['method'])
    if set(target) == {'action'}:
        for rule in workbench.endpoints:
            if target['action'] == rule.name:
                return {
                    **rule.document(),
                    'numeric_query_fields': list(rule.integers),
                    'payload': 'query' if rule.method == 'GET' else 'json',
                }
        raise Missing('no such notebook action')
    if target:
        raise ValueError('select a method or a single notebook action')
    return {'routes': [rule.document() for rule in workbench.endpoints]}
